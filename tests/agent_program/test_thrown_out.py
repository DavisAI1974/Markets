"""Ticket 28, E3 (Greg, 2026-11-30: "Don't leave anything out"): every claim the loader refuses is kept whole beside its read and listed, and a
named exact test admits again the ones it can. Real records only: the graph of markets-data at G (87b3647b: every refusal the loader ever kept
is a `task:thrown-out:` Task of it, 342 of them) and the answers and pieces files of graph/reads at G, read from git into scratch copies.
Nothing is written into markets-data."""

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from tools.kgraph import extract, read_driver, schema
from tools.kgraph.sources import says_commit_not_held
from tools.kgraph.store import GraphStore

from .realrecords import data_root, piece_commit_held

G = "87b3647b"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("thrown")
    tar = subprocess.run(["git", "-C", str(root), "archive", G, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {G} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    raw = [json.loads(l) for l in subprocess.run(["git", "-C", str(root), "show", f"{G}:graph/nodes/Task.jsonl"], capture_output=True, text=True).stdout.splitlines() if l.strip()]
    last = {}
    for t in raw:
        last[t["id"]] = t
    tasks = [t for i, t in last.items() if i.startswith("task:thrown-out:")]
    return {"root": root, "g": d / "graph", "tasks": tasks, "d": d}


@pytest.fixture()
def scratch(world, tmp_path):
    g = tmp_path / "graph"
    shutil.copytree(world["g"], g, ignore=shutil.ignore_patterns("reads", "reviews", "evaluations", "MANIFEST.json"))
    reads = tmp_path / "reads"
    reads.mkdir()
    root = world["root"]
    for n in subprocess.run(["git", "-C", str(root), "ls-tree", "--name-only", f"{G}:graph/reads/"], capture_output=True, text=True).stdout.split():
        if n.endswith(".pieces.json"):
            (reads / n).write_bytes(subprocess.run(["git", "-C", str(root), "show", f"{G}:graph/reads/{n}"], capture_output=True).stdout)
    return GraphStore(root, graph_dir=g), extract.repo_dirs(root, None, None), reads, g


def test_the_listing_counts_every_claim_ever_thrown_out_by_reason_by_run_and_by_piece(world, scratch):
    store, dirs, reads, _ = scratch
    recs = read_driver.thrown_out_records(reads, store)
    rep = read_driver.thrown_out_report(store, dirs, recs)
    assert rep["total"] == len(recs) == len(world["tasks"]) >= 300                       # the 342 refusals the loader kept, none lost
    assert sum(rep["by_reason"].values()) == sum(rep["by_run"].values()) == sum(rep["by_piece"].values()) == rep["total"]
    oracle = Counter(t["attrs"]["reason"][:25] for t in world["tasks"])                  # the raw reasons of the raw lines, grouped by their first words
    assert Counter(r["reason"][:25] for r in recs) == oracle
    assert None not in rep["by_run"]                                                    # every refusal is tied to the run that returned it


def test_write_files_places_each_claim_beside_its_read_whole_and_a_second_run_adds_nothing(world, scratch):
    store, dirs, reads, _ = scratch
    recs = read_driver.thrown_out_records(reads, store)
    stems = {(int(p.name.split("-")[1]), json.loads(p.read_text(encoding="utf-8"))[0]["piece"]) for p in reads.glob("run-*.pieces.json")}
    placeable = [r for r in recs if (r["run"], r["piece"]) in stems]
    assert read_driver.main(["--data", str(world["root"]), "--graph-dir", str(scratch[3]), "thrown-out", "--reads", str(reads), "--from-graph", "--write-files"]) == 0
    files = sorted(reads.glob("*.thrown-out.json"))
    got = [x for f in files for x in json.loads(f.read_text(encoding="utf-8"))["thrown_out"]]
    unplaced = json.loads((reads / "thrown-out-unplaced.json").read_text(encoding="utf-8")) if (reads / "thrown-out-unplaced.json").exists() else []
    assert len(got) == len(placeable) and len(got) + len(unplaced) == len(recs)          # placed or listed as unplaced: none dropped
    returned = {json.dumps(t["attrs"]["returned"], sort_keys=True) for t in world["tasks"]}
    assert all(json.dumps(x["claim"], sort_keys=True) in returned for x in got)         # the whole JSON of the claim, as the reader returned it
    before = {f.name: f.read_bytes() for f in reads.glob("*.json")}
    assert read_driver.main(["--data", str(world["root"]), "--graph-dir", str(scratch[3]), "thrown-out", "--reads", str(reads), "--from-graph", "--write-files"]) == 0
    assert {f.name: f.read_bytes() for f in reads.glob("*.json")} == before             # nothing is written over, nothing is added


def _words(s):
    return re.findall(r"\w+", s)


def _on_lines(claim, lines):
    """The check's own test: the quote's words, whole and in a row, on lines a..b of the piece (a different code from the loader's)."""
    q = _words(claim["quote"])
    toks = [t for n in range(claim["line_start"], claim["line_end"] + 1) for t in _words(lines[n - 1])]
    return any(toks[i:i + len(q)] == q for i in range(len(toks) - len(q) + 1))


def test_the_named_test_admits_only_a_quote_that_is_on_the_pieces_lines_word_for_word_and_loading_it_writes_new_claims_and_says_which_test(world, scratch):
    store, dirs, reads, g = scratch
    recs = read_driver.thrown_out_records(reads, store)
    rep = read_driver.thrown_out_report(store, dirs, recs)
    admitted = [r for r in recs if r["test"]]
    assert rep["would_load"]["relocated"] == len(admitted) > 0 and set(rep["tests"]) == {"relocated"}
    for r in admitted:
        pp = extract._prepare_piece(dirs, {"piece": r["piece"]})
        new, name = extract.retry_claim(r["claim"], pp["lines"], pp["first"], pp["last"])
        assert name == "relocated" and pp["first"] <= new["line_start"] <= new["line_end"] <= pp["last"] and _on_lines(new, pp["lines"])
        assert extract.check_claim(r["claim"], pp["lines"], pp["first"], pp["last"])          # it was refused by the loader as returned
        assert extract.check_claim(new, pp["lines"], pp["first"], pp["last"]) is None        # and passes the loader's own checks as relocated
    # a claim refused for another reason is not admitted
    checked, passed = 0, []
    for r in [r for r in recs if not r["test"]]:
        try:
            pp = extract._prepare_piece(dirs, {"piece": r["piece"]})
        except schema.Refused as e:
            # a piece cut at a commit this checkout lacks: listed with its reason, not tested here. No other refusal is passed over.
            assert says_commit_not_held(str(e)) and not piece_commit_held(dirs, r["piece"]), (r["piece"], str(e))
            passed.append((r["piece"], str(e)))
            continue
        assert extract.retry_claim(r["claim"], pp["lines"], pp["first"], pp["last"]) is None
        checked += 1
    print(f"claims passed over for a commit this checkout lacks: {len(passed)} of {len(recs) - len(admitted)}: {passed}")
    assert checked > 0 and checked + len(passed) == len(recs) - len(admitted)
    n0 = len(store.nodes("Claim"))
    lines = read_driver.retry_thrown_out(store, dirs, recs, reads)
    skipped = [x for x in lines if x["state"] != "loaded"]
    print(f"pieces not retried: {len(skipped)} of {len(lines)} lines: {skipped}")
    # a piece cut at a commit this checkout lacks is listed with its reason; no other piece is left unloaded
    assert all(says_commit_not_held(x["reason"]) and not piece_commit_held(dirs, x["piece"]) for x in skipped), skipped
    assert sum(x["admitted"] for x in lines if x["state"] == "loaded") == len(admitted)
    after = GraphStore(world["root"], graph_dir=g)
    new_claims = [c for c in after.nodes("Claim") if c["attrs"].get("admitted_by_test")]
    assert new_claims and len(after.nodes("Claim")) - n0 == len(new_claims) <= len(admitted) and {c["attrs"]["admitted_by_test"] for c in new_claims} == {"relocated"}
    written = json.loads((reads / "retried.json").read_text(encoding="utf-8"))
    assert len(written["admitted"]) == len(admitted) and {x["test"] for x in written["admitted"]} == {"relocated"}
    assert after.check_all() == []
