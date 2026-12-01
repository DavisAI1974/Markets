"""Ticket 28, point 6: the reading of a whole document as one kept driver (`tools/kgraph/read_driver.py`): plan-read, take-all, load-all.

Real records only, read at named markets-data commits into scratch clones: the decisions file as it stood at dec328955c (the wording runs 478
to 482 were cut from), the kept transcripts of those five reading scouts and the graph with their claims, at e987663f. Everything written goes
to a scratch folder or a scratch copy of the graph. The one thing the real record does not hold (the deal the main session made by hand
differs from the one `plan-read` makes) sits apart at the foot."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract, ingest_agent_runs, read_driver
from tools.kgraph.store import GraphStore

from .realrecords import PAPER, WORK, data_root, scratch_markets_data

CUT = "dec328955c"          # markets-data: the decisions file as runs 478 to 482 were given it (their pieces name this commit)
AT = "e987663f"             # markets-data: their transcripts, their runs, and the graph with their claims
DOC = f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
FIRST, LAST, N = 10627, 11345, 15500
RUNS = (478, 479, 480, 481, 482)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = data_root()
    base = tmp_path_factory.mktemp("rd")
    (base / "a").mkdir()
    (base / "b").mkdir()
    cut = scratch_markets_data(base / "a", CUT, (DOC,))
    at = scratch_markets_data(base / "b", AT, (f"{PAPER}/agent-runs.jsonl", DOC))
    tr = base / "transcripts"
    tr.mkdir()
    for r in RUNS:
        raw = subprocess.run(["git", "-C", str(root), "show", f"{AT}:{PAPER}/transcripts/run-{r:04d}.jsonl.gz"], capture_output=True)
        if raw.returncode:
            pytest.skip(f"run {r}'s transcript is not at markets-data commit {AT}")
        (tr / f"run-{r:04d}.jsonl.gz").write_bytes(raw.stdout)
    real = subprocess.run(["git", "-C", str(root), "show", f"{AT}:graph/nodes/Claim.jsonl"], capture_output=True, text=True).stdout
    return {"cut": cut, "at": at, "tr": tr, "claims": [json.loads(l) for l in real.splitlines() if l.strip()], "base": base}


def planned(world, tmp_path, only_unread=False, graph=None, readers=5, rng=(FIRST, LAST)):
    store = GraphStore(world["cut"], graph_dir=graph or tmp_path / "g")
    dirs = extract.repo_dirs(world["cut"], None, None)
    out = tmp_path / "deal"
    res = read_driver.plan_read(store, dirs, f"markets-data:{DOC}#L{rng[0]}-L{rng[1]}", N, out, readers, 478, only_unread)
    return out, res


def test_the_deal_covers_every_line_of_the_range_once_in_order_to_the_readers(world, tmp_path, capsys):
    out, res = planned(world, tmp_path)
    cuts = [(p["first"], p["last"]) for p in res["pieces"]]
    assert cuts[0][0] == FIRST and cuts[-1][1] == LAST and len(cuts) == 9                       # the nine pieces cut by hand at 15,500 bytes
    assert all(b + 1 == a2 for (_, b), (a2, _) in zip(cuts, cuts[1:]))                           # no line lost, none twice
    lists = {}
    for f in sorted(out.glob("reader-run-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        assert f.name == f"reader-run-{r['run']:04d}.json"
        assert [p["first"] for p in r["pieces"]] == sorted(p["first"] for p in r["pieces"])      # each reader's list is in the document's order
        assert all(Path(p["brief"]).exists() and Path(p["pieces_file"]).exists() for p in r["pieces"])
        lists[r["run"]] = [(p["first"], p["last"]) for p in r["pieces"]]
    assert sorted(lists) == list(RUNS)
    assert sorted(c for v in lists.values() for c in v) == cuts                                  # every piece dealt to exactly one reader
    assert [len(v) for _, v in sorted(lists.items())] == [2, 2, 2, 2, 1]
    assert read_driver.main(["--data", str(world["cut"]), "--graph-dir", str(tmp_path / "g2"), "plan-read", "--doc", f"markets-data:{DOC}#L{FIRST}-L{LAST}",
                             "--max-bytes", str(N), "--out", str(tmp_path / "deal2"), "--readers", "5", "--first-run", "478"]) == 0
    said = capsys.readouterr().out
    assert "9 pieces" in said and f"L{FIRST}-L10740" in said and "run:0478:" in said
    assert read_driver.main(["--data", str(world["cut"]), "--graph-dir", str(tmp_path / "g2"), "plan-read", "--doc", f"markets-data:{DOC}#L{FIRST}-L{LAST}",
                             "--max-bytes", str(N), "--out", str(tmp_path / "deal2"), "--readers", "5", "--first-run", "478"]) == 2     # nothing is overwritten


def real_graph_scratch(world, tmp_path):
    """The real graph's nodes at AT, copied to a scratch folder (the claims of runs 478 to 482 are in it)."""
    root = data_root()
    d = tmp_path / "realgraph"
    d.mkdir()
    tar = subprocess.run(["git", "-C", str(root), "archive", AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return d / "graph"


def _text_lines(world):
    return (world["cut"] / DOC).read_text(encoding="utf-8").splitlines()


def test_only_unread_offers_again_every_line_no_claim_cites_and_names_the_blank_and_rule_ranges_it_skips(world, tmp_path, capsys):
    g = real_graph_scratch(world, tmp_path)
    _, res = planned(world, tmp_path, only_unread=True, graph=g)
    text = _text_lines(world)
    store = GraphStore(world["cut"], graph_dir=g)
    src = extract.source_node("markets-data", world["cut"], DOC)
    cited = {i for a, b in read_driver._held_lines(store, src["id"], src["attrs"]["commit"]) for i in range(a, b + 1)}
    offered = {i for p in res["pieces"] for i in range(p["first"], p["last"] + 1)}
    skipped = {i for x in res["left_out"] for i in range(x["first"], x["last"] + 1)}
    uncited = set(range(FIRST, LAST + 1)) - cited
    assert uncited and uncited <= offered | skipped                              # nothing is left out in silence
    # G3 (builder run 910): what is skipped is a blank or rule line, or a line of a stretch of fewer than six words in all (kept on record, named)
    short = {i for x in res["left_out"] if x.get("kind") == "short" for i in range(x["first"], x["last"] + 1)}
    assert all(not text[i - 1].strip() or read_driver._RULE.fullmatch(text[i - 1]) or i in short for i in skipped)
    assert all(sum(len(text[i - 1].split()) for i in range(x["first"], x["last"] + 1)) < extract.MIN_QUOTE_WORDS for x in res["left_out"] if x.get("kind") == "short")
    assert not {i for i in uncited if text[i - 1].strip() and not read_driver._RULE.fullmatch(text[i - 1])} - offered - short      # every other uncited line is offered
    capsys.readouterr()
    # at another commit nothing is held: every line is dealt
    store = GraphStore(world["at"], graph_dir=g)
    dirs = extract.repo_dirs(world["at"], None, None)
    other = read_driver.plan_read(store, dirs, f"markets-data:{DOC}#L{FIRST}-L{LAST}", N, tmp_path / "other", 5, 478, True)
    src = extract.source_node("markets-data", dirs["markets-data"], DOC)
    assert not src["attrs"]["commit"].startswith(CUT)
    assert other["left_out"] == [] and len(other["pieces"]) == 9


# ==== THE CASE THE REAL RECORD DOES NOT HOLD ====
def reassign(out, runs_of_first):
    """change: the deal as the main session made it by hand for runs 478 to 482 (L11111 to run 481, L11300 to run 482, L11028 to run 482 alone)
    in place of the round-robin deal of plan-read; the pieces and their files are exactly the real ones"""
    pieces = {}
    for f in out.glob("reader-run-*.json"):
        for p in json.loads(f.read_text(encoding="utf-8"))["pieces"]:
            pieces[p["first"]] = p
        f.unlink()
    lists = {}
    for first, p in pieces.items():
        lists.setdefault(runs_of_first[first], []).append(p)
    for run, ps in lists.items():
        (out / f"reader-run-{run:04d}.json").write_text(json.dumps({"run": run, "pieces": sorted(ps, key=lambda p: p["first"])}), encoding="utf-8")


HAND = {10627: 478, 10741: 479, 10844: 480, 10944: 481, 11028: 482, 11111: 481, 11186: 479, 11254: 480, 11300: 482}


def test_take_all_lists_run_482s_lost_piece_as_refused_and_takes_the_rest_then_load_all_writes_the_real_claim_ids(world, tmp_path, capsys):
    out, res = planned(world, tmp_path)
    reassign(out, HAND)
    reads = tmp_path / "reads"
    taken = read_driver.take_all(out, [str(world["tr"])], reads)
    refused = [x for x in taken if x["state"] != "taken"]
    assert len(taken) == 9 and len(refused) == 1
    assert refused[0]["run"] == 482 and "L11028-11110" in refused[0]["piece"] and "no message" in refused[0]["reason"]      # the lost piece
    assert len(list(reads.glob("run-*.json"))) == 8
    capsys.readouterr()
    assert read_driver.main(["--data", str(world["cut"]), "--graph-dir", str(tmp_path / "gx"), "take-all", "--dir", str(out),
                             "--transcripts", str(world["tr"]), "--out", str(tmp_path / "reads2")]) == 0           # the command line: lines, never stops
    said = capsys.readouterr().out
    assert said.count("TAKEN ") == 8 and said.count("REFUSED ") == 1 and "to be read again: ROOT_GAMEPLAN_DECISIONS" in said and "L11028-11110" in said
    # load-all on a scratch graph, data root = the record at AT (the runs are recorded there)
    gd = tmp_path / "scratch-graph"
    store = GraphStore(world["at"], graph_dir=gd)
    ingest_agent_runs.agent_runs(store)
    dirs = extract.repo_dirs(world["at"], None, None)
    lines = read_driver.load_all(store, dirs, out, reads)
    assert [x["state"] for x in lines].count("loaded") == 8 and [x["state"] for x in lines].count("not loaded") == 1
    assert "L11028-11110" in next(x for x in lines if x["state"] != "loaded")["piece"]
    mine = {n["id"]: n["attrs"]["extracted_by"] for n in store.nodes("Claim")}
    want = {}
    for run, p in read_driver._dealt(out):
        if p["first"] == 11028:
            continue
        for c in world["claims"]:
            a = c["attrs"]
            if (a.get("extracted_by") == f"run:{run:04d}" and str(a.get("source", "")).endswith("ROOT_GAMEPLAN_DECISIONS.md")
                    and str(a.get("source_commit", "")).startswith(CUT) and p["first"] <= a["line_start"] and a["line_end"] <= p["last"]):
                want[c["id"]] = a["extracted_by"]
    extra, gone = set(mine) - set(want), set(want) - set(mine)
    # An id is made from the document and the quoted words. The real graph also holds the claims of the piece L11028 (run 478 answered it), the
    # piece run 482 lost; a quote that is on both that piece and another gets its plain id from whichever was loaded first. So the two sets may
    # differ only in claims whose quote is also quoted in the lost piece, and only in which id such a claim carries.
    norm = lambda q: " ".join(q.split())
    lost = {norm(c["attrs"]["quote"]) for c in world["claims"] if c["attrs"].get("extracted_by") == "run:0478" and 11028 <= c["attrs"]["line_start"] <= 11110
            and str(c["attrs"].get("source_commit", "")).startswith(CUT)}
    byid = {c["id"]: c["attrs"] for c in world["claims"]}
    assert len(extra) == len(gone) <= 3
    assert all(norm(store.node(i)["attrs"]["quote"]) in lost for i in extra) and all(norm(byid[i]["quote"]) in lost for i in gone)
    assert set(mine) - extra == set(want) - gone and len(mine) > 1000
    assert all(mine[i] == want[i] for i in set(mine) & set(want))          # under the same runs
    assert sum(x["claims_written"] for x in lines if x["state"] == "loaded") == len(mine)
    assert len(mine) == 1201
    capsys.readouterr()
    again = read_driver.load_all(store, dirs, out, reads)         # a second load adds nothing
    assert {n["id"] for n in store.nodes("Claim")} == set(mine)
    assert store.check_all() == []


def test_t2_a_piece_that_fails_with_any_error_is_listed_not_loaded_with_the_errors_words_and_the_load_goes_on(world, tmp_path, capsys):
    out, _ = planned(world, tmp_path)
    reassign(out, HAND)
    reads = tmp_path / "reads"
    read_driver.take_all(out, [str(world["tr"])], reads)
    bad = next(reads.glob("run-0481-*L10944*.json"))
    # change: the real taken file of run 481's piece L10944-L11027 cut off half way (a malformed reads file); the other seven are the real ones
    bad.write_text(bad.read_text(encoding="utf-8")[:300], encoding="utf-8")
    gd = tmp_path / "scratch-graph"
    store = GraphStore(world["at"], graph_dir=gd)
    ingest_agent_runs.agent_runs(store)
    dirs = extract.repo_dirs(world["at"], None, None)
    lines = read_driver.load_all(store, dirs, out, reads)
    states = {x["piece"]: x for x in lines}
    broken = next(x for x in lines if "L10944-10944" in x["piece"] or "L10944" in x["piece"])
    assert broken["state"] == "not loaded" and "JSONDecodeError" in broken["reason"]
    assert [x["state"] for x in lines].count("loaded") == 7 and [x["state"] for x in lines].count("not loaded") == 2      # the lost piece and this one
    capsys.readouterr()
    assert read_driver.main(["--data", str(world["at"]), "--graph-dir", str(tmp_path / "g3"), "load-all", "--dir", str(out), "--reads", str(reads)]) == 0
    said = capsys.readouterr().out
    assert "NOT LOADED" in said and "JSONDecodeError" in said and said.strip().splitlines()[-1].startswith("still not loaded: ") and "L10944" in said.strip().splitlines()[-1]


# ==== E5: many documents as one deal; E4: nothing left out ====
BRIEF_DOC = f"{PAPER}/BRIEF_STANDING_20261124.md"


@pytest.fixture(scope="module")
def two_docs(tmp_path_factory):
    base = tmp_path_factory.mktemp("e5")
    return scratch_markets_data(base, AT, (DOC, BRIEF_DOC))


def _pieces_of(res):
    return [(p["piece"].split("#")[0], p["first"], p["last"]) for p in res["pieces"]]


def test_e5_whole_documents_and_ranges_in_one_deal_every_line_in_exactly_one_piece_a_readers_pieces_of_different_documents(two_docs, tmp_path, capsys):
    store = GraphStore(two_docs, graph_dir=tmp_path / "g")
    dirs = extract.repo_dirs(two_docs, None, None)
    brief_lines = len((two_docs / BRIEF_DOC).read_text(encoding="utf-8").splitlines())
    f = tmp_path / "docs.txt"
    f.write_text(f"markets-data:{BRIEF_DOC}\nmarkets-data:{DOC}#L{FIRST}-L{LAST}\n", encoding="utf-8")
    assert read_driver.main(["--data", str(two_docs), "--graph-dir", str(tmp_path / "g"), "plan-read", "--docs-file", str(f), "--max-bytes", str(N),
                             "--out", str(tmp_path / "deal"), "--pieces-per-reader", "3", "--first-run", "600"]) == 0
    said = capsys.readouterr().out
    deal = sorted((tmp_path / "deal").glob("reader-run-*.json"))
    readers = [json.loads(x.read_text(encoding="utf-8")) for x in deal]
    pieces = [(p["piece"].split("#")[0].split("@")[0], p["first"], p["last"]) for r in readers for p in r["pieces"]]
    mine = [x for x in pieces if x[0].endswith("BRIEF_STANDING_20261124.md")]
    other = [x for x in pieces if x[0].endswith("ROOT_GAMEPLAN_DECISIONS.md")]
    assert mine and other and mine[0][1] == 1 and mine[-1][2] == brief_lines                          # the whole document
    assert all(b + 1 == a2 for (_, _, b), (_, a2, _) in zip(mine, mine[1:])) and all(b + 1 == a2 for (_, _, b), (_, a2, _) in zip(other, other[1:]))     # each line once
    assert other[0][1] <= FIRST and other[-1][2] >= LAST                                                # the range (widened to whole entries)
    assert all(len(r["pieces"]) <= 3 for r in readers) and [r["run"] for r in readers] == list(range(600, 600 + len(readers)))
    assert any(len({p["piece"].split("#")[0] for p in r["pieces"]}) == 2 for r in readers)           # a reader holds pieces of two documents
    assert f"{len(pieces)} pieces" in said and f"{len(readers)} readers" in said


def test_e5_all_unread_writes_the_docs_file_from_the_coverage_rule_and_prints_the_counts(two_docs, tmp_path, capsys):
    root = data_root()
    gdir = tmp_path / "g"
    tar = subprocess.run(["git", "-C", str(root), "archive", AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=tar.stdout, check=True)
    shutil.move(str(tmp_path / "graph"), gdir)
    store = GraphStore(two_docs, graph_dir=gdir)
    dirs = extract.repo_dirs(two_docs, None, None)                                                       # as the command line builds it
    un = read_driver.unread_documents(store, dirs)
    by = {x["path"]: x for x in un["documents"]}
    claims = store.nodes("Claim")
    for d in extract.documents(dirs):                                                                   # the oracle: coverage's own three states
        try:
            src = extract.source_node(d["repo"], dirs[d["repo"]], d["path"])
        except RuntimeError:
            assert any(x["path"] == d["path"] for x in un["not_committed"])                              # listed, not dropped
            continue
        cl = [c for c in claims if c["attrs"].get("source") == src["id"]]
        if not cl:
            assert by[d["path"]]["state"] == "not read" and by[d["path"]]["lines"] == d["lines"]          # a document not read: whole
        elif any(c["attrs"].get("source_commit") == src["attrs"]["commit"] for c in cl):
            # read at its current commit: absent when every line is cited; else (H4) its uncited lines are offered or listed with a reason
            assert d["path"] not in by or (by[d["path"]]["state"].startswith("read, ") and (by[d["path"]]["lines"] > 0 or by[d["path"]]["left_out"]))
        else:
            assert by[d["path"]]["state"] == "changed since read" and 0 <= by[d["path"]]["lines"] <= d["lines"]
    assert extract.coverage is not None and un["specs"]
    capsys.readouterr()
    assert read_driver.main(["--data", str(two_docs), "--graph-dir", str(gdir), "plan-read", "--all-unread", "--max-bytes", str(N), "--out", str(tmp_path / "deal"),
                             "--pieces-per-reader", "3", "--first-run", "700"]) == 0
    said = capsys.readouterr().out
    assert (tmp_path / "deal" / "docs-unread.txt").read_text(encoding="utf-8").split() == un["specs"]
    assert f"{len(un['documents'])} documents" in said and " pieces," in said and " readers; lines offered " in said
    assert read_driver.main(["--data", str(two_docs), "--graph-dir", str(gdir), "plan-read", "--all-unread", "--max-bytes", str(N), "--out", str(tmp_path / "deal"),
                             "--pieces-per-reader", "3", "--first-run", "700"]) == 2                    # nothing is overwritten


def test_e3_load_all_writes_every_claim_it_refuses_beside_its_read_whole_and_a_second_load_writes_nothing_new(world, tmp_path):
    out, _ = planned(world, tmp_path)
    reassign(out, HAND)
    reads = tmp_path / "reads"
    read_driver.take_all(out, [str(world["tr"])], reads)
    store = GraphStore(world["at"], graph_dir=tmp_path / "scratch-graph")
    ingest_agent_runs.agent_runs(store)
    dirs = extract.repo_dirs(world["at"], None, None)
    lines = read_driver.load_all(store, dirs, out, reads)
    loaded = [x for x in lines if x["state"] == "loaded"]
    files = sorted(reads.glob("*.thrown-out.json"))
    got = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    assert sum(x["thrown_out"] for x in loaded) == sum(len(g["thrown_out"]) for g in got)         # the count and the kept claims agree: none only counted
    assert len(files) == len([x for x in loaded if x["thrown_out"]])
    for g in got:
        assert g["run"] in RUNS and g["piece"].startswith("src:markets-data:") and all(x["reason"] and "quote" in x["claim"] or x["reason"] for x in g["thrown_out"])
        returned = json.loads((reads / g["read_file"]).read_text(encoding="utf-8"))["pieces"][0]["claims"]
        assert all(returned[x["index"]] == x["claim"] for x in g["thrown_out"])                    # the whole JSON, as the reader returned it
    before = {f.name: f.read_bytes() for f in reads.glob("*.thrown-out*.json")}
    read_driver.load_all(store, dirs, out, reads)
    assert {f.name: f.read_bytes() for f in reads.glob("*.thrown-out*.json")} == before


# ==== E6: no line of a document is offered to a reader twice ====
CLEAN = "9a224bdb"          # markets-data: the decisions file as it stands, its claims read at earlier commits (a changed document), the graph beside it
STRETCH = (2000, 6000)      # a small real stretch of it: its unread ranges there overlap when widened (e.g. L2213-L2289 and L2252-L2415 on the old code)


@pytest.fixture(scope="module")
def clean_world(tmp_path_factory):
    base = tmp_path_factory.mktemp("e6")
    root = scratch_markets_data(base, CLEAN, (DOC,))
    tar = subprocess.run(["git", "-C", str(data_root()), "archive", CLEAN, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {CLEAN} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(base)], input=tar.stdout, check=True)
    return root, base / "graph"


def _docs_file(tmp_path, ranges):
    f = tmp_path / "docs.txt"
    f.write_text("\n".join(ranges) + "\n", encoding="utf-8")
    return f


def test_e6_the_pieces_of_a_document_share_no_unshown_line_and_cover_every_unread_range_and_the_sums_are_printed(clean_world, tmp_path, capsys):
    root, g = clean_world
    store = GraphStore(root, graph_dir=g)
    dirs = extract.repo_dirs(root, None, None)
    un = read_driver.unread_documents(store, dirs)
    ranges = []
    for r in un["specs"]:
        if DOC in r:
            a, b = (int(x) for x in re.search(r"#L(\d+)-L(\d+)", r).groups())
            if STRETCH[0] <= a and b <= STRETCH[1]:
                ranges.append(r)
    assert len(ranges) >= 2                                                                  # a stretch with many unread ranges
    out = tmp_path / "deal"
    res = read_driver.plan_read(store, dirs, ranges, N, out, None, 900, only_unread=False, pieces_per_reader=3)
    seen, total_shown = {}, 0
    for p in res["pieces"]:
        brief = Path(p["brief"]).read_text(encoding="utf-8")
        for n in range(p["first"], p["last"] + 1):
            shown = re.search(rf"^{n}\| \[shown\] ", brief, re.M) is not None
            total_shown += shown
            if not shown:
                assert n not in seen, f"line {n} is offered in two pieces ({seen[n]} and {(p['first'], p['last'])})"      # no line twice
                seen[n] = (p["first"], p["last"])
    want = {n for r in ranges for n in range(*(lambda a, b: (a, b + 1))(*(int(x) for x in re.search(r"#L(\d+)-L(\d+)", r).groups())))}
    assert want <= set(seen)                                                                  # every unread range is covered, nothing left out
    assert res["lines_offered"] == len(seen) and res["lines_unread"] == len(want)
    assert set(seen) == want                                                                  # and nothing but the unread lines is offered
    capsys.readouterr()
    assert read_driver.main(["--data", str(root), "--graph-dir", str(g), "plan-read", "--docs-file", str(_docs_file(tmp_path, ranges)), "--max-bytes", str(N),
                             "--out", str(tmp_path / "deal2"), "--pieces-per-reader", "3", "--first-run", "900"]) == 0
    assert f"lines offered {res['lines_offered']} beside lines unread {res['lines_unread']}" in capsys.readouterr().out
