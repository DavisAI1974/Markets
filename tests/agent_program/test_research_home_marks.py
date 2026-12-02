"""G-ONE (builder run 910; Greg, 2026-12-01: "Do your graph plan."): the one research file in the graph.

Real record: markets-data at d83c0398 (the one file, ALL_RESEARCH_IN_ONE_PLACE.md, as committed there; the five documents with the head line; the
decisions file) and its graph, in a scratch copy; nothing is written into markets-data or the real graph. The one file has NOT been read into the real
graph yet, so the check that needs its claims builds them in the separated section: three claims of the one file with their quotes taken from its own
real lines by code (`# change:` below), loaded as a read of it by the loader."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import context, extract, grounding, research_home, schema
from tools.kgraph.sources import source_node
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root, scratch_markets_data

AT = "d83c0398"
PLATFORM = "/home/user/paper-trading-platform"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("home")
    root = scratch_markets_data(base, AT, (WORK, "graph"))
    g = base / "graphcopy"
    shutil.copytree(root / "graph", g)
    store = GraphStore(root, graph_dir=g)
    dirs = extract.repo_dirs(root, None, PLATFORM if Path(PLATFORM).exists() else None)
    return store, dirs, root


def stand_in_read(store, dirs):
    """change: the one file read into the scratch graph: three claims whose quotes are copied by code from the one file's own lines 88 to 90 (entry S-06),
    loaded by the loader as a read of that piece under run:0018 (an AgentRun of the real graph)"""
    home = source_node("markets-data", dirs["markets-data"], research_home.HOME)
    lines = (dirs["markets-data"] / research_home.HOME).read_text(encoding="utf-8").splitlines()
    pid = f"{home['id']}@{home['attrs']['commit'][:10]}#L88-L90"
    claims = []
    for n in (88, 89, 90):
        claims.append({"line_start": n, "line_end": n, "quote": " ".join(lines[n - 1].split()[:12]), "text": f"Entry S-06 of the one file, line {n}.",
                       "statement_kind": "measurement", "inference": False, "said_by": None, "said_on": None, "mentions": []})
    listed = [{"piece": pid, "repo": "markets-data", "path": research_home.HOME, "first": 88, "last": 90, "source_id": home["id"]}]
    return extract.load_result(store, dirs, {"pieces": [{"piece": pid, "claims": claims}]}, "run:0018", listed)


def test_g_one_the_mark_refuses_until_the_one_file_is_read_into_the_graph_and_writes_nothing(world):
    store, dirs, root = world
    before = store.counts()
    with pytest.raises(schema.Refused) as e:
        research_home.mark(store, dirs)
    assert "has not been read into the graph at its current commit" in str(e.value)
    assert GraphStore(root, graph_dir=store.dir).counts() == before


def test_g_one_the_counts_marked_and_left_by_document_and_nothing_of_greg_is_marked(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    docs = d["documents"]
    assert docs[f"{WORK}/root-redesign-20261116/FURTHER_RESEARCH_LIST.md"] > 0 and docs[f"{WORK}/strategy-20261123-claude/EVIDENCE.md"] > 0
    assert docs[f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"] > 0
    claims = {c["id"]: c for c in store.nodes("Claim")}
    assert d["marks"] and all((claims[m["claim"]]["attrs"].get("said_by") or "") != "Greg" for m in d["marks"])
    assert d["greg"] and all(claims[g["claim"]]["attrs"].get("said_by") == "Greg" for g in d["greg"])        # his words: left, listed with the reason
    assert not {m["claim"] for m in d["marks"]} & {g["claim"] for g in d["greg"]}
    assert all(m["entries"] for m in d["marks"] if m["document"].endswith("ROOT_GAMEPLAN_DECISIONS.md"))   # each DEC mark names the entry its range stands in
    assert d["home"]["dec_commit"] == "81ea0221" and d["home"]["pointers"] >= 40
    assert {x["why"].split(" (")[0][:40] for x in d["not_located"]} <= {"its quote is not in the decisions file as it stood at 81ea0221"[:40],
                                                                       "its quote stands in more than one place of the decisions file as it stood at 81ea0221"[:40]}
    print({k: v for k, v in docs.items()}, "greg left", len(d["greg"]), "not located", len(d["not_located"]))


@pytest.fixture(scope="module")
def marked(world, tmp_path_factory):
    """The graph with the one file read (stand-in) and the marks made, ONCE for the file: the sample of grounding answers before, the mark, the mark again, the
    two texts. (It ran each of them inside one check, and the text was built several times.) The checks below read what it holds; they run after the two
    above, which ask what is true BEFORE the read."""
    store, dirs, root = world
    rep = stand_in_read(store, dirs)
    d = research_home.due(store, dirs)
    sample = [m["claim"] for i, m in enumerate(d["marks"]) if i % 25 == 0][:60]
    before = {c: grounding.check_claim(store, c, dirs) for c in sample}
    lists = tmp_path_factory.mktemp("lists")
    r = research_home.mark(store, dirs, lists)
    n_lines = store.counts()["edge_lines"]
    files = sorted(lists.glob("*.jsonl"))
    r2 = research_home.mark(store, dirs, lists)
    return {"rep": rep, "d": d, "sample": sample, "before": before, "r": r, "r2": r2, "n_lines": n_lines, "files": files, "lists": lists,
            "after_lines": store.counts()["edge_lines"], "files_after": sorted(lists.glob("*.jsonl"))}


def test_g_one_marks_are_one_link_each_to_the_one_files_node_and_the_command_run_twice_writes_nothing_the_second_time(world, marked):
    store, dirs, root = world
    d, r, r2 = marked["d"], marked["r"], marked["r2"]
    assert marked["rep"]["claims_written"] == 3
    assert r["marked"] == len(d["marks"]) and sum(r["by_document"].values()) == r["marked"]
    kept = research_home.kept(store)
    assert set(kept) == {m["claim"] for m in d["marks"]}
    one = next(x for x in store.edges("MEMBER_OF") if x["src"] in kept and x["attrs"].get("kept_in"))
    assert one["dst"] == source_node("markets-data", dirs["markets-data"], research_home.HOME)["id"]
    assert research_home.RULE in one["attrs"]["rule"] and "kept_in" in one["attrs"]
    assert r2["written"] == {"new": 0, "revised": 0, "unchanged": r["marked"]} and marked["after_lines"] == marked["n_lines"]     # no link written again
    assert marked["files_after"] == marked["files"] and len(marked["files"]) == 1                                                    # no new list either


def test_g_one_every_marked_claim_is_still_followed_by_grounding_to_its_file_and_line(world, marked):
    store, dirs, root = world
    sample, before = marked["sample"], marked["before"]
    after = {c: grounding.check_claim(store, c, dirs) for c in sample}
    # the mark changes nothing grounding says of a claim: the whole answer is the same, claim for claim; those that had a path to their file and line still have it
    assert after == before and any(a["supporting_paths"] for a in after.values())
    assert all(bool(after[c]["supporting_paths"]) == bool(before[c]["supporting_paths"]) for c in sample)


def test_g_one_the_text_writes_no_marked_claim_as_a_line_and_names_their_count_by_document_at_the_foot(world, marked):
    store, dirs, root = world
    kept = research_home.kept(store)
    out = context.build(store, None, dirs=dirs)                                      # built once here
    text = out["text"]
    assert not any(f"[c:{c.split(':', 1)[1]} |" in text for c in kept)
    assert set(out["kept_in_the_one_file"]) == set(kept) and len(out["included"]) + len(out["not_reached"]) == store.counts()["nodes"]["Claim"]
    foot = [l for l in text.splitlines() if "research results kept in ALL_RESEARCH_IN_ONE_PLACE.md" in l]
    assert sum(int(re.match(r"- (\d+) claims", l).group(1)) for l in foot) == len(kept) and len(foot) == len(marked["r"]["by_document"])
    assert "each is addressable by its id" in foot[0]


def test_g_one_a_text_for_a_task_that_reaches_marked_claims_holds_none_of_them_as_lines_and_names_their_count(world, marked):
    store, dirs, root = world
    kept = research_home.kept(store)
    for task in ("the dipole and the exhaustion line", "the decisions file of the thirty-eighth session", "paper runs"):
        t = context.build(store, task, dirs=dirs)
        if t["kept_in_the_one_file"]:
            assert not any(f"[c:{c.split(':', 1)[1]} |" in t["text"] for c in kept)
            assert sum(int(re.match(r"- (\d+) claims", l).group(1)) for l in t["text"].splitlines() if "research results kept in" in l) == len(t["kept_in_the_one_file"])
            return
    pytest.skip("none of the three tasks reaches a marked claim in this graph")


# ---- the one file's pieces for the readers: the tables (G-ONE, point 4) ----
def test_g_one_every_table_row_of_the_one_file_can_carry_a_quote_and_the_tables_are_cut_between_rows_with_their_heads_shown(world, tmp_path):
    store, dirs, root = world
    lines = (dirs["markets-data"] / research_home.HOME).read_text(encoding="utf-8").splitlines()
    rows = [(n, l) for n, l in enumerate(lines, 1) if l.startswith("|") and not re.fullmatch(r"\|[\s:\-|]+", l)]
    assert len(rows) > 600
    for n, l in rows:        # the loader's own test (six words as it counts them, the quote on its line word for word): every row passes
        c = {"line_start": n, "line_end": n, "quote": l, "text": "a row", "statement_kind": "measurement", "inference": False}
        assert extract.check_claim(c, lines, 1, len(lines)) is None, (n, l)
    from tools.kgraph import read_driver
    res = read_driver.plan_read(store, dirs, f"markets-data:{research_home.HOME}", 6000, tmp_path / "deal", None, 900, pieces_per_reader=3)
    got = [(p["first"], p["last"]) for p in res["pieces"]]
    assert got[0][0] == 1 and got[-1][1] == len(lines) and all(got[i][1] + 1 == got[i + 1][0] for i in range(len(got) - 1))     # no line lost, none twice
    assert max(sum(len(lines[i - 1].encode()) + 1 for i in range(a, b + 1)) for a, b in got) < 12000                         # no table is one piece of 36,000 bytes
    inside = [(a, b) for a, b in got if a > 1 and lines[a - 1].startswith("|") and lines[a - 2].startswith("|")]
    assert inside                                                                                                           # pieces that begin inside a table
    for a, b in inside:
        brief = next(Path(p["brief"]) for p in res["pieces"] if p["first"] == a).read_text(encoding="utf-8")
        shown = [l for l in brief.splitlines() if "| [shown] " in l]
        assert any(l.endswith(lines[a - 1 - 1 - 0][:0] + "|---|---:|---:|---:|") or "|---" in l for l in shown) and "begins inside a table" in brief
    assert not [l for a, b in got for l in (lines[a - 1],) if re.fullmatch(r"\|[\s:\-|]+", l)]                                # no piece begins on a table's rule line
