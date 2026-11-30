"""Ticket 28, point 3: the consolidation brief in numbered parts (`consolidate brief --max-bytes N`) and `apply` taking the parts' answers one
at a time or together, the read counted "through the step" only when every part has its answer.

Every check works on a scratch copy of the REAL graph of markets-data as it stood at GRAPH_COMMIT (read from git, never from the working
copy): the five reads of this session (runs 478 to 482) with their claims, links and merges. Nothing is written into markets-data.
An empty pairs file is a real answer ("the reader found none"). The one case the real graph does not hold sits apart at the foot."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import consolidate, extract, resolve, schema
from tools.kgraph.store import GraphStore

from .realrecords import data_root
from .test_consolidate import PLATFORM, run_cmd

GRAPH_COMMIT = "e987663f"       # markets-data: the graph with the five reads of the thirty-seventh session (run:0478 to run:0482) loaded
APPLIER = "run:0096"            # a real AgentRun of the graph
N = 40000
READS = ("run:0482", "run:0478")      # the smallest and the largest of the five by claims (137 and 307)


@pytest.fixture(scope="module")
def graph_src(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("at")
    tar = subprocess.run(["git", "-C", str(root), "archive", GRAPH_COMMIT, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {GRAPH_COMMIT} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return root, d / "graph"


@pytest.fixture()
def scratch(graph_src, tmp_path):
    root, src = graph_src
    g = tmp_path / "graph"
    shutil.copytree(src, g, ignore=shutil.ignore_patterns("reads", "reviews", "evaluations", "MANIFEST.json"))
    return root, g


def pairs_of(text):
    """(section, the two claim ids as written) of every pair block of a brief or of a part."""
    out = []
    for blk in re.split(r"\n(?=### pair )", text)[1:]:
        ids = re.findall(r"^(?:later|earlier|one|other): (claim:\w+) \|", blk, re.M)
        assert len(ids) == 2
        out.append((blk.splitlines()[1].startswith("order not settled"), tuple(ids)))
    return out


def parts_written(printed, out):
    return sorted(out.parent.glob(out.stem + ".part-*-of-*" + out.suffix)), printed


@pytest.mark.parametrize("read", READS)
def test_the_parts_together_hold_exactly_the_pairs_of_the_whole_brief_each_pair_in_exactly_one_part(scratch, capsys, tmp_path, read):
    root, g = scratch
    whole, parts_dir = tmp_path / "whole.txt", tmp_path / "p"
    parts_dir.mkdir()
    assert run_cmd(consolidate, root, g, "brief", "--read", read, "--out", str(whole)) == 0
    capsys.readouterr()
    out = parts_dir / "brief.txt"
    assert run_cmd(consolidate, root, g, "brief", "--read", read, "--out", str(out), "--max-bytes", str(N)) == 0
    printed = capsys.readouterr().out
    files, _ = parts_written(printed, out)
    k = len(files)
    assert k > 1                                                    # the real brief of this read is bigger than N
    assert [f.name for f in files] == [f"brief.part-{i:03d}-of-{k:03d}.txt" for i in range(1, k + 1)]
    wtext = whole.read_text(encoding="utf-8")
    head = wtext.split("\n## ", 1)[0].rstrip()
    want = pairs_of(wtext)
    got = []
    for i, f in enumerate(files, 1):
        t = f.read_text(encoding="utf-8")
        assert t.startswith(head)                                   # the brief's own head, whole, at the top of every part
        assert f"PART {i:03d} OF {k:03d}" in t
        ps = pairs_of(t)
        assert ps and (len(t.encode()) <= N or len(ps) == 1)        # at most N bytes, unless one whole pair does not fit
        got += ps
        assert str(f) in printed
    assert sorted(got) == sorted(want) and len(set(got)) == len(got) == len(want) >= 100     # every pair, once
    foot = wtext[wtext.index("## LEFT OUT BY THE NARROWED RULE"):]
    assert all(foot in f.read_text(encoding="utf-8") for f in files)          # the same foot in every part
    cut = json.loads((parts_dir / "brief.cut.json").read_text(encoding="utf-8"))   # the stored cut: each part's pairs, by id
    assert cut["read"] == read and cut["max_bytes"] == N and len(cut["parts"]) == k
    assert [(x["new"], x["old"]) for part in cut["parts"] for x in part] == [(x["new"], x["old"]) for part in cut["parts"] for x in part] and \
        sorted(frozenset(ids) for part in cut["parts"] for ids in [(x["new"], x["old"]) for x in part]) == sorted(frozenset(ids) for _, ids in got)


def status_line(root, g, capsys, read):
    assert run_cmd(consolidate, root, g, "status") == 0
    return next(l for l in capsys.readouterr().out.splitlines() if l.startswith(read + " |"))


def make_parts(root, g, capsys, tmp_path, read, n=N, name="brief.txt"):
    out = tmp_path / name
    run_cmd(consolidate, root, g, "brief", "--read", read, "--out", str(out), "--max-bytes", str(n))
    capsys.readouterr()
    return len(list(tmp_path.glob(out.stem + ".part-*"))), str(out.with_name(out.stem + ".cut.json"))


def empty(tmp_path):
    f = tmp_path / "none.json"
    f.write_text(json.dumps({"pairs": []}), encoding="utf-8")
    return str(f)


def load_cut(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_the_read_is_through_the_step_only_when_every_part_has_its_answer_one_at_a_time(scratch, capsys, tmp_path):
    root, g = scratch
    read = READS[0]
    k, cut = make_parts(root, g, capsys, tmp_path, read)
    assert k >= 3
    na = empty(tmp_path)
    assert "| not yet |" in status_line(root, g, capsys, read)
    for i in range(1, k):
        assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut, "--part", f"{i}:{na}") == 0
        res = json.loads(capsys.readouterr().out)
        assert res["parts_answered"] == i and res["parts"] == k and res.get("task") is None
        line = status_line(root, g, capsys, read)
        assert "| not yet" in line and "through the step" not in line and f"{i} of {k} parts answered" in line
    with pytest.raises(schema.Refused, match="part 1 .* already has its answer"):
        consolidate.apply_parts(GraphStore(root, graph_dir=g), read, {1: []}, APPLIER, load_cut(cut))
    assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut, "--part", f"{k}:{na}") == 0
    res = json.loads(capsys.readouterr().out)
    assert res["parts_answered"] == k and res["applied"] == [] and res["refused"] == []
    assert "| through the step |" in status_line(root, g, capsys, read)
    store = GraphStore(root, graph_dir=g)
    task = store.node(res["task"])
    whole = consolidate.candidates(store, read)[1]
    assert task["attrs"]["candidate_pairs"] == len(whole) == sum(len(x) for x in load_cut(cut)["parts"]) >= 100 and task["attrs"]["claims"] == 137
    assert (task["attrs"]["pairs_applied"], task["attrs"]["pairs_refused"]) == (0, 0)
    with pytest.raises(schema.Refused, match="already been through the step"):
        consolidate.apply_parts(store, read, {1: []}, APPLIER, load_cut(cut))
    assert store.check_all() == []


def test_the_answers_of_all_the_parts_taken_together_give_the_same_task_as_the_whole_brief(scratch, capsys, tmp_path):
    root, g = scratch
    read = READS[0]
    k, cut = make_parts(root, g, capsys, tmp_path, read)
    na = empty(tmp_path)
    g2 = tmp_path / "graph2"
    shutil.copytree(g, g2)
    args = ["apply", "--read", read, "--run", APPLIER, "--cut", cut]
    for i in range(1, k + 1):
        args += ["--part", f"{i}:{na}"]
    assert run_cmd(consolidate, root, g, *args) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["parts_answered"] == k and "| through the step |" in status_line(root, g, capsys, read)
    parts_task = GraphStore(root, graph_dir=g).node(res["task"])["attrs"]
    # the whole answer ({"pairs": []}) on the other scratch copy of the same graph, made before any part was answered
    capsys.readouterr()
    run_cmd(consolidate, root, g2, "apply", "--read", read, "--pairs", na, "--run", APPLIER)
    whole_task = GraphStore(root, graph_dir=g2).node(res["task"])["attrs"]
    for key in ("read", "claims", "claim_ids", "candidate_pairs", "pairs_applied", "pairs_refused", "refused", "no_candidate"):
        assert parts_task[key] == whole_task[key], key


def test_a_part_missing_from_a_call_leaves_the_read_not_yet_and_a_part_outside_the_cut_or_of_another_cut_is_refused(scratch, capsys, tmp_path):
    root, g = scratch
    read = READS[0]
    k, cut = make_parts(root, g, capsys, tmp_path, read)
    na = empty(tmp_path)
    assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut,
                   *[x for i in range(2, k + 1) for x in ("--part", f"{i}:{na}")]) == 0      # all but part 1
    json.loads(capsys.readouterr().out)
    assert "through the step" not in status_line(root, g, capsys, read)
    store = GraphStore(root, graph_dir=g)
    with pytest.raises(schema.Refused, match=f"there are {k} parts"):
        consolidate.apply_parts(store, read, {k + 1: []}, APPLIER, load_cut(cut))
    k2, cut2 = make_parts(root, g, capsys, tmp_path, read, N + 1000, "other.txt")      # another cut of the same read
    with pytest.raises(schema.Refused, match="another cut"):
        consolidate.apply_parts(store, read, {1: []}, APPLIER, load_cut(cut2))


def test_r5_a_part_number_given_twice_is_refused(scratch, capsys, tmp_path):
    root, g = scratch
    k, cut = make_parts(root, g, capsys, tmp_path, READS[0])
    na = empty(tmp_path)
    with pytest.raises(SystemExit, match="a part number is given twice: 1"):
        run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--run", APPLIER, "--cut", cut, "--part", f"1:{na}", "--part", f"1:{na}")
    assert part_count(root, g) == 0


def test_t5_part_numbers_are_compared_as_numbers_so_1_and_01_are_a_repeat_and_a_non_number_is_refused(scratch, capsys, tmp_path):
    root, g = scratch
    k, cut = make_parts(root, g, capsys, tmp_path, READS[0])
    na = empty(tmp_path)
    with pytest.raises(SystemExit, match="a part number is given twice: 1"):
        run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--run", APPLIER, "--cut", cut, "--part", f"1:{na}", "--part", f"01:{na}")
    with pytest.raises(SystemExit, match="not a number"):
        run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--run", APPLIER, "--cut", cut, "--part", f"one:{na}")
    assert part_count(root, g) == 0


def part_count(root, g):
    return len(consolidate.part_tasks(GraphStore(root, graph_dir=g), READS[0]))


def test_r7_a_whole_brief_answer_is_refused_while_any_part_of_the_read_is_answered(scratch, capsys, tmp_path):
    root, g = scratch
    k, cut = make_parts(root, g, capsys, tmp_path, READS[0])
    na = empty(tmp_path)
    assert run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--run", APPLIER, "--cut", cut, "--part", f"1:{na}") == 0
    capsys.readouterr()
    with pytest.raises(schema.Refused, match="parts of the brief of run:0482 have been answered"):
        run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--pairs", na, "--run", APPLIER)
    assert GraphStore(root, graph_dir=g).node(consolidate.task_id(READS[0])) is None


def test_r6_without_the_stored_cut_or_with_an_altered_one_apply_is_refused(scratch, capsys, tmp_path):
    root, g = scratch
    k, cut = make_parts(root, g, capsys, tmp_path, READS[0])
    store = GraphStore(root, graph_dir=g)
    with pytest.raises(schema.Refused, match="stored cut .* is missing"):
        consolidate.apply_parts(store, READS[0], {1: []}, APPLIER, None)
    with pytest.raises(SystemExit):                                                   # no --cut given
        run_cmd(consolidate, root, g, "apply", "--read", READS[0], "--run", APPLIER, "--part", f"1:{empty(tmp_path)}")
    with pytest.raises(schema.Refused, match="another read's, or altered"):
        consolidate.apply_parts(store, READS[1], {1: []}, APPLIER, load_cut(cut))
    altered = load_cut(cut)
    altered["parts"][0].pop()                                                         # change: the real stored cut with one pair of part 1 taken out
    with pytest.raises(schema.Refused, match="another read's, or altered"):
        consolidate.apply_parts(store, READS[0], {1: []}, APPLIER, altered)
    edited = load_cut(cut)
    edited["claims"] = edited["claims"][:-1]                                          # change: the real stored cut with the last claim of its claims list taken out
    with pytest.raises(schema.Refused, match="another read's, or altered"):
        consolidate.apply_parts(store, READS[0], {1: []}, APPLIER, edited)
    assert part_count(root, g) == 0


# ==== THE CASES THE REAL GRAPH DOES NOT HOLD (a real pair of the real brief with exactly the named thing changed) ====

def test_a_pair_answered_for_a_part_it_is_not_in_is_refused_printed_and_counted_never_applied(scratch, capsys, tmp_path):
    root, g = scratch
    read = READS[0]
    k, cut = make_parts(root, g, capsys, tmp_path, read)
    first = pairs_of((tmp_path / f"brief.part-001-of-{k:03d}.txt").read_text(encoding="utf-8"))
    (_, (a, b)), = first[:1]
    # change: the first real pair of part 1 (as the brief prints it) is answered for part 2; the reason is this check's own words
    wrong = {"new": a, "old": b, "why": "this check answers a pair of part 1 as part 2"}
    f = tmp_path / "wrong.json"
    f.write_text(json.dumps({"pairs": [wrong]}), encoding="utf-8")
    before = len(GraphStore(root, graph_dir=g).edges("SUPERSEDES"))
    assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut, "--part", f"2:{f}") == 0
    res = json.loads(capsys.readouterr().out)
    assert res["applied"] == [] and len(GraphStore(root, graph_dir=g).edges("SUPERSEDES")) == before
    assert len(res["refused"]) == 1 and "not a pair of part 2" in res["refused"][0]["refusal"]


def test_r6_a_link_landing_between_two_parts_answers_does_not_move_the_cut(scratch, capsys, tmp_path):
    root, g = scratch
    read = READS[0]
    k, cut = make_parts(root, g, capsys, tmp_path, read)
    stored = Path(cut).read_bytes()
    na = empty(tmp_path)
    assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut, "--part", f"1:{na}") == 0
    capsys.readouterr()
    store = GraphStore(root, graph_dir=g)
    last = load_cut(cut)["parts"][-1]
    pair = next(x for x in last if x["kind"] != "order")
    # change: a real pair of the real last part has a link set over it between the answers (the reason is this check's own words)
    resolve.supersede(store, pair["new"], pair["old"], "this check lands a link between two parts' answers", APPLIER, extract.repo_dirs(root, None, PLATFORM))
    assert Path(cut).read_bytes() == stored                                          # the stored cut does not move
    again = consolidate.brief_parts(GraphStore(root, graph_dir=g), read, N)[1]       # a cut made again now would differ from the stored one
    assert [len(x) for x in again] != [len(x) for x in load_cut(cut)["parts"]] or sum(len(x) for x in again) < sum(len(x) for x in load_cut(cut)["parts"])
    for i in range(2, k + 1):
        assert run_cmd(consolidate, root, g, "apply", "--read", read, "--run", APPLIER, "--cut", cut, "--part", f"{i}:{na}") == 0
        res = json.loads(capsys.readouterr().out)
    task = GraphStore(root, graph_dir=g).node(res["task"])["attrs"]
    assert task["candidate_pairs"] == sum(len(x) for x in load_cut(cut)["parts"])      # the pairs the readers were shown, none dropped
    assert "| through the step |" in status_line(root, g, capsys, read)
