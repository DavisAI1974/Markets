"""Ticket 28, piece C1: the consolidation of many reads as kept commands (`tools/kgraph/consolidate_driver.py`): plan, take-all, apply-all.

Real records only, read at a named markets-data commit into a scratch copy of the graph: the graph with the five reads of the thirty-seventh
session (run:0478 to run:0482) at AT (fa540c53). The plan is the real plan for run:0482 (4 parts at 40,000 bytes). Nothing is written into
markets-data or the real graph.

The one thing the real record does not hold sits apart at the foot: a reader's TRANSCRIPT of answers to the parts of a stored cut (the readers
of 2026-11-29 answered whole briefs, not parts of a stored cut). Those messages are built here from the real parts of the real cut (the real
claim ids of the pairs of each part), the "why" being a plain sentence of the check's, and are applied to the scratch graph only."""

import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import consolidate, consolidate_driver, extract
from tools.kgraph.store import GraphStore

from .realrecords import data_root
from .test_consolidate import PLATFORM

AT = "fa540c53"          # markets-data: the graph with the reads of runs 478 to 482 loaded
READ = "run:0482"        # the smallest of the five: 4 parts at 40,000 bytes
N = 40000


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("cd")
    tar = subprocess.run(["git", "-C", str(root), "archive", AT, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {AT} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    src = d / "graph"
    ro = d / "ro"
    shutil.copytree(src, ro, ignore=shutil.ignore_patterns("reads", "reviews", "evaluations", "MANIFEST.json"))
    plan = d / "deal"
    res = consolidate_driver.plan(GraphStore(root, graph_dir=ro), [READ], N, 3, plan, 478)
    return {"root": root, "src": src, "ro": ro, "plan": plan, "res": res}


@pytest.fixture()
def scratch(world, tmp_path):
    g = tmp_path / "graph"
    shutil.copytree(world["src"], g, ignore=shutil.ignore_patterns("reads", "reviews", "evaluations", "MANIFEST.json"))
    return g


def argv(world, g, *a):
    plat = ["--platform", str(PLATFORM)] if PLATFORM else []
    return ["--data", str(world["root"]), "--graph-dir", str(g), *plat, *a]


def cut_of(world):
    return json.loads(next(world["plan"].glob("*.cut.json")).read_text(encoding="utf-8"))


def test_the_plan_for_run_0482_covers_every_pair_of_its_cut_once_in_readers_of_one_read_at_most_three_parts_each(world, tmp_path, capsys):
    cut = cut_of(world)
    assert cut["read"] == READ and len(cut["parts"]) == 4
    store = GraphStore(world["root"], graph_dir=world["ro"])
    texts, groups, _ = consolidate.brief_parts(store, READ, N)                       # consolidate's own brief, made again
    assert [[{"new": p[0], "old": p[1], "kind": p[3]} for p in g] for g in groups] == cut["parts"]
    pairs = [(x["new"], x["old"]) for part in cut["parts"] for x in part]
    assert len(pairs) == len(set(pairs)) == sum(len(g) for g in groups) >= 100          # every pair of the brief, in exactly one part
    readers = sorted(world["plan"].glob("reader-run-*.json"))
    assert [f.name for f in readers] == ["reader-run-0478.json", "reader-run-0479.json"]
    seen = []
    for f in readers:
        r = json.loads(f.read_text(encoding="utf-8"))
        assert r["read"] == READ and len(r["parts"]) <= 3 and Path(r["cut"]).exists()
        for p in r["parts"]:
            assert Path(p["brief"]).read_text(encoding="utf-8") == texts[p["part"] - 1] and p["pairs"] == len(cut["parts"][p["part"] - 1])
            seen.append(p["part"])
    assert seen == [1, 2, 3, 4]
    # the same plan from the command line; a second plan into the same folder overwrites nothing
    out = tmp_path / "deal2"
    g = tmp_path / "g2"
    shutil.copytree(world["ro"], g)
    assert consolidate_driver.main(argv(world, g, "plan", "--reads", READ, "--max-bytes", str(N), "--parts-per-reader", "3", "--out", str(out), "--first-run", "478")) == 0
    said = capsys.readouterr().out
    assert "2 readers" in said and "4 parts" in said and "reader-run-0478.json" in said
    before = sorted((p.name, p.stat().st_mtime_ns) for p in out.iterdir())
    assert consolidate_driver.main(argv(world, g, "plan", "--reads", READ, "--max-bytes", str(N), "--parts-per-reader", "3", "--out", str(out), "--first-run", "478")) == 2
    assert sorted((p.name, p.stat().st_mtime_ns) for p in out.iterdir()) == before


def test_a_reader_is_never_given_parts_of_two_reads(world, tmp_path):
    out = tmp_path / "two"
    res = consolidate_driver.plan(GraphStore(world["root"], graph_dir=world["ro"]), [READ, "run:0481"], N, 5, out, 478)
    for f in out.glob("reader-run-*.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        assert len({Path(p["brief"]).name.split(".part-")[0] for p in r["parts"]}) == 1
    assert len(res["readers"]) >= 2 and [x["read"] for x in res["readers"]][:1] == [READ]


# ==== THE CASE THE REAL RECORD DOES NOT HOLD: a reader's transcript of answers to parts of a stored cut, built from the real cut ====
def msg(text, stop="end_turn", i=[0]):
    i[0] += 1
    return {"type": "assistant", "message": {"role": "assistant", "id": f"msg_{i[0]}", "stop_reason": stop,
                                             "content": [{"type": "text", "text": text}]}}


def answer(world, part, n=3, key=True, pairs=None, cut=False, fence=False):
    ps = pairs if pairs is not None else [{"new": x["new"], "old": x["old"], "why": "the later claim settles what the earlier one leaves open."}
                                          for x in cut_of(world)["parts"][part - 1][:n]]
    d = ({"part": part} if key else {}) | {"pairs": ps}
    text = json.dumps(d)
    text = "```json\n" + text + "\n```" if fence else text
    return msg(text[:len(text) // 2], "max_tokens") if cut else msg(text)


def transcript(path, messages):
    first = {"type": "user", "message": {"role": "user", "content": "You are reader. Read your list."}}
    path.write_text("\n".join(json.dumps(r) for r in [first, *messages]) + "\n", encoding="utf-8")
    return path


def take(world, tmp_path, t478, t479=None, capsys=None):
    tr = tmp_path / "tr"
    tr.mkdir(exist_ok=True)
    transcript(tr / "run-0478.jsonl", t478)
    if t479 is not None:
        transcript(tr / "run-0479.jsonl", t479)
    reads = tmp_path / "reads"
    return consolidate_driver.take_all(world["plan"], [str(tr)], reads), reads


def states(lines):
    return {x["part"]: x for x in lines}


def test_take_all_ties_each_message_to_its_part_by_its_key_whatever_the_order_and_refuses_a_cut_off_one_for_its_part_only(world, tmp_path):
    lines, reads = take(world, tmp_path, [answer(world, 2), answer(world, 1, fence=True), answer(world, 3, cut=True)], [answer(world, 4, key=False, n=2)])
    st = states(lines)
    assert [st[i]["state"] for i in (1, 2, 3, 4)] == ["taken", "taken", "refused", "taken"]
    assert "cut off at the output limit" in st[3]["reason"] and st[1]["pairs"] == 3 and st[4]["pairs"] == 2     # part 4: no key, one message, one part: by order
    f = reads / "run-0478-consolidation-run-0482-part-001.json"
    got = json.loads(f.read_text(encoding="utf-8"))
    assert list(got) == ["pairs"] and [(p["new"], p["old"]) for p in got["pairs"]] == [(x["new"], x["old"]) for x in cut_of(world)["parts"][0][:3]]
    assert sorted(p.name for p in reads.glob("*.json")) == [f"run-0478-consolidation-run-0482-part-00{i}.json" for i in (1, 2)] + ["run-0479-consolidation-run-0482-part-004.json"]
    again = states(consolidate_driver.take_all(world["plan"], [str(tmp_path / "tr")], reads))            # nothing is written over a file
    assert all(again[i]["state"] == "refused" and "not overwriting" in again[i]["reason"] for i in (1, 2, 4))


def test_a_message_holding_pairs_of_another_part_is_refused_for_the_part_it_names_and_the_others_are_still_taken(world, tmp_path):
    wrong = answer(world, 1, pairs=[{"new": x["new"], "old": x["old"], "why": "w"} for x in cut_of(world)["parts"][1][:2]])      # keyed 1, holds part 2's pairs
    lines, reads = take(world, tmp_path, [wrong, answer(world, 2), answer(world, 3, n=0)], [answer(world, 4)])
    st = states(lines)
    assert st[1]["state"] == "refused" and "wrong part" in st[1]["reason"] and "part 2" in st[1]["reason"]
    assert [st[i]["state"] for i in (2, 3, 4)] == ["taken"] * 3 and st[3]["pairs"] == 0                  # an empty list is a real answer
    assert not (reads / "run-0478-consolidation-run-0482-part-001.json").exists()


def test_a_message_without_a_key_is_tied_by_order_only_when_the_messages_are_as_many_as_the_parts_dealt(world, tmp_path):
    lines, _ = take(world, tmp_path, [answer(world, 1, key=False), answer(world, 2, key=False)], [answer(world, 4, key=False)])
    st = states(lines)
    assert st[4]["state"] == "taken"                                                                   # reader 479: one message, one part
    assert [st[i]["state"] for i in (1, 2, 3)] == ["refused"] * 3 and "cannot tell which part" in st[1]["reason"]     # reader 478: 2 messages, 3 parts
    (tmp_path / "ok").mkdir()
    lines, reads = take(world, tmp_path / "ok", [answer(world, 1, key=False), answer(world, 2, key=False), answer(world, 3, key=False)])
    assert [x["state"] for x in lines if x["run"] == 478] == ["taken"] * 3
    got = json.loads((reads / "run-0478-consolidation-run-0482-part-003.json").read_text(encoding="utf-8"))
    assert [(p["new"], p["old"]) for p in got["pairs"]] == [(x["new"], x["old"]) for x in cut_of(world)["parts"][2][:3]]


def test_a_part_with_no_message_is_listed_refused_and_the_command_line_prints_a_line_a_part(world, tmp_path, capsys):
    tr = tmp_path / "tr"
    tr.mkdir()
    transcript(tr / "run-0478.jsonl", [answer(world, 1), answer(world, 2)])
    g = tmp_path / "g"
    shutil.copytree(world["ro"], g)
    assert consolidate_driver.main(argv(world, g, "take-all", "--dir", str(world["plan"]), "--transcripts", str(tr), "--out", str(tmp_path / "reads"))) == 0
    said = capsys.readouterr().out
    assert said.count("TAKEN ") == 2 and said.count("REFUSED ") == 2 and "no answer" in said and "to be read again" in said


def test_apply_all_applies_each_taken_part_against_the_stored_cut_goes_on_past_an_error_and_a_second_apply_all_adds_nothing(world, scratch, tmp_path, capsys):
    lines, reads = take(world, tmp_path, [answer(world, 1), answer(world, 2), answer(world, 3, cut=True)], [answer(world, 4, key=False, n=2)])
    store = GraphStore(world["root"], graph_dir=scratch)
    bad = reads / "run-0478-consolidation-run-0482-part-002.json"
    good = bad.read_text(encoding="utf-8")
    bad.write_text(good[:40], encoding="utf-8")                                                      # change: a taken file cut short (a malformed reads file)
    res = consolidate_driver.apply_all(store, consolidate.repo_dirs(world["root"], None, PLATFORM), world["plan"], reads)
    st = states(res["parts"])
    assert st[1]["state"] == "applied" and st[4]["state"] == "applied" and st[2]["state"] == "error" and "JSONDecodeError" in st[2]["reason"]
    assert st[3]["state"] == "unanswered" and sorted(u["part"] for u in res["unanswered"]) == [2, 3]
    tasks = consolidate.part_tasks(store, READ)
    assert sorted(tasks) == [1, 4] and all(t["attrs"]["cut_sha"] == cut_of(world)["cut_sha"] for t in tasks.values())
    assert any("2 of 4 parts answered" in l for l in res["status"]) and store.node(consolidate.task_id(READ)) is None
    n = len(store.nodes("Task")), len(store.edges("SUPERSEDES"))
    res2 = consolidate_driver.apply_all(store, consolidate.repo_dirs(world["root"], None, PLATFORM), world["plan"], reads)
    assert (len(store.nodes("Task")), len(store.edges("SUPERSEDES"))) == n and states(res2["parts"])[1]["state"] == "already applied"
    # the two missing parts answered: the read goes through the step, once
    bad.write_text(good, encoding="utf-8")
    tr = tmp_path / "tr2"
    tr.mkdir()
    transcript(tr / "run-0478.jsonl", [answer(world, 3, pairs=[])])
    consolidate_driver.take_all(world["plan"], [str(tr)], reads)
    capsys.readouterr()
    g = scratch
    assert consolidate_driver.main(argv(world, g, "apply-all", "--dir", str(world["plan"]), "--reads", str(reads))) == 0
    said = capsys.readouterr().out
    assert "STILL UNANSWERED: none" in said and f"{READ} | " in said and "through the step" in said
    assert GraphStore(world["root"], graph_dir=scratch).node(consolidate.task_id(READ)) is not None
