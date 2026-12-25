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
NOW = "b8d37514"          # the commit reviewer 994 and 1000 read the graph at: their counts of the table rows under a head that names the test day are of this graph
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


def test_a_quote_that_runs_over_a_line_end_is_found_and_no_claim_is_given_a_reason_that_is_not_known(world):
    """Reviewer 994, section 3. The exact search stays first; only a quote that is nowhere by it is looked for with every run of white space one space (as
    grounding reads a quote). In this graph (d83c0398) the exact search finds 843 of the decisions file's quotes nowhere: 88 not there, 736 there once, 19 more
    than once; of the 736, 87 inside a range the one file names: 32 measurements to be marked, 18 his or naming him, 37 of other kinds (reviewer 1000)."""
    store, dirs, root = world
    d = research_home.due(store, dirs)
    dec_text = extract.git_text(root, "81ea0221", research_home.DEC)
    dec = source_node("markets-data", root, research_home.DEC)["id"]
    nowhere = {c["id"] for c in store.nodes("Claim") if c["attrs"].get("source") == dec and not str(c["attrs"].get("source_commit", "")).startswith("81ea0221")
               and c["attrs"]["quote"] not in dec_text}
    assert len(nowhere) == 843
    lost = {x["claim"]: x["why"] for x in d["not_located"]}
    not_there = [c for c in nowhere if lost.get(c) == "its quote is not in the decisions file as it stood at 81ea0221, by the exact search or with white space collapsed"]
    several = [c for c in nowhere if re.fullmatch(r"its quote stands in \d+ places of the decisions file as it stood at 81ea0221, so its place there is not told",
                                                  lost.get(c, ""))]
    assert (len(not_there), len(nowhere) - len(lost.keys() & nowhere), len(several)) == (88, 736, 19)
    left = {x["claim"]: x["left_for"] for x in d["left"]}
    marked = {m["claim"] for m in d["marks"]} | {c for c, why in left.items() if why == "result"}     # passed his name and the kinds
    assert all(m.get("kept_for") == "test_day" for m in d["marks"])                                   # no result mark
    assert (len(marked & nowhere), sum(1 for c in nowhere if left.get(c) in ("said_by_greg", "names_greg")),
            sum(1 for c in nowhere if left.get(c) in ("decision", "kind"))) == (32, 18, 37)
    assert {"claim:e04c81af7e3d", "claim:289af0302c5e"} <= marked
    assert not any("written after" in w for w in lost.values())
    print("marked", len(d["marks"]), "left", len(d["left"]), "not located", len(lost))


@pytest.fixture(scope="module")
def now(tmp_path_factory):
    base = tmp_path_factory.mktemp("now")
    root = scratch_markets_data(base, NOW, (WORK, "graph"))
    g = base / "graphcopy"
    shutil.copytree(root / "graph", g)
    return GraphStore(root, graph_dir=g), extract.repo_dirs(root, None, PLATFORM if Path(PLATFORM).exists() else None), root


def _head_names_the_day(a: dict, dirs: dict, seen: dict) -> bool:
    """The check's own reading: the claim's first line, in its source as it stood at its commit, is a row of a table (it begins with "|") and the first line of
    the unbroken run of such lines names trade day 2023-10-18."""
    parts = (a.get("source") or "").split(":", 2)
    if len(parts) != 3 or parts[1] not in dirs:
        return False
    key = (parts[1], parts[2], a.get("source_commit"))
    if key not in seen:
        r = subprocess.run(["git", "-C", str(dirs[key[0]]), "show", f"{key[2]}:{key[1]}"], capture_output=True)
        seen[key] = r.stdout.decode("utf-8", errors="replace").splitlines() if r.returncode == 0 else []
    lines, k = seen[key], a.get("line_start", 0) - 1
    if not 0 <= k < len(lines) or not lines[k].lstrip().startswith("|"):
        return False
    while k > 0 and lines[k - 1].lstrip().startswith("|"):
        k -= 1
    return bool(TEST_DAY_WRITTEN.search(lines[k]))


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
    results = {x["document"] for x in d["left"] if x["left_for"] == "result"}
    assert f"{WORK}/strategy-20261123-claude/EVIDENCE.md" in results            # the old rule marked its results: they are reached, and left
    assert docs.get(f"{WORK}/root-redesign-20261116/FURTHER_RESEARCH_LIST.md", 0) == 0      # M2: its claims are plans, questions and the like: none is a result
    assert docs[f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"] > 0 and f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md" in results
    claims = {c["id"]: c for c in store.nodes("Claim")}
    assert d["marks"] and all(m.get("kept_for") == "test_day" for m in d["marks"])                                   # no result mark is written
    assert all((research_home.left_reason(claims[m["claim"]]["attrs"]) or ("kind",))[0] == "kind" for m in d["marks"])     # his and decisions: never, test day or not
    assert d["left"] and d["greg"]
    for g in d["greg"]:                                                                                                # his: left, each with its reason
        at = claims[g["claim"]]["attrs"]
        assert re.search(r"\bGreg\b", " ".join(str(at.get(k) or "") for k in ("said_by", "text", "quote"))) and g["left_why"]
    assert not {m["claim"] for m in d["marks"]} & {g["claim"] for g in d["left"]}
    dec_left = [x for x in d["left"] if x["document"].endswith("ROOT_GAMEPLAN_DECISIONS.md")]
    assert all(m["entries"] for m in [*d["marks"], *dec_left] if m["document"].endswith("ROOT_GAMEPLAN_DECISIONS.md"))   # each names the entry its range stands in
    assert d["home"]["dec_commit"] == "81ea0221" and d["home"]["pointers"] >= 40
    assert all(re.fullmatch(r"its quote is not in the decisions file as it stood at 81ea0221, by the exact search or with white space collapsed|"
                            r"its quote stands in \d+ places of the decisions file as it stood at 81ea0221, so its place there is not told", x["why"]) for x in d["not_located"])
    print({k: v for k, v in docs.items()}, "left", len(d["left"]), "not located", len(d["not_located"]))


REGISTERED = ("claim:reg-a8a7513e5206", "claim:reg-cf84e8fe0ed3", "claim:reg-7462ce3792e0", "claim:reg-c10adfa966f0")


def _nested_said_by(a: dict) -> list[str]:
    return [r.get("said_by") or "" for r in (a.get("rests_on") or []) + ((a.get("claim_file") or {}).get("rests_on") or [])]


def test_m1_on_the_real_graph_no_claim_whose_said_by_names_greg_is_marked(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    marked = {m["claim"] for m in d["marks"]}
    named = [c for c, a in claims.items() if re.search(r"\bGreg\b", a.get("said_by") or "")]
    assert named and not marked & set(named)
    # "Greg Davis ..." and "Markets CLAUDE.md ... quotes Greg ..." (the forms the reviewer named) stand in NO claim's own said_by, so that set is empty, said here;
    # they stand in the rests_on of four registered claims, and those four are what is asked about.
    assert [c for c, a in claims.items() if (a.get("said_by") or "").startswith(("Greg Davis", "Markets CLAUDE.md"))] == []
    for cid in REGISTERED:
        assert re.search(r"\bGreg\b", " ".join(_nested_said_by(claims[cid]))), cid
        assert claims[cid]["statement_kind"] == "state" and cid not in marked, cid


def test_m2_only_a_claim_of_a_result_kind_is_marked_and_every_kind_is_counted_with_its_reason(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    assert [m for m in d["marks"] if "kept_for" not in m] == []
    assert {claims[x["claim"]]["statement_kind"] for x in d["left"] if x["left_for"] == "result"} == set(research_home.RESULT_KINDS)
    kinds = {}
    for x in d["left"]:
        if x["left_for"] == "kind":
            kinds[x["statement_kind"]] = kinds.get(x["statement_kind"], 0) + 1
    assert set(kinds) <= {"state", "plan", "rule", "definition", "open_question", "slip"} and kinds       # each left for its kind, none unnamed
    assert all(x["why"] and x["left_why"] and x["left_for"] in ("said_by_greg", "names_greg", "decision", "kind", "result") for x in d["left"])
    print("left for kind:", kinds, "marked:", len(d["marks"]), "left:", len(d["left"]))


def test_a_left_claim_keeps_why_it_was_reached_and_in_its_own_field_why_it_is_left(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    dec = [x for x in d["left"] if x["document"].endswith("ROOT_GAMEPLAN_DECISIONS.md")]
    other = [x for x in d["left"] if not x["document"].endswith("ROOT_GAMEPLAN_DECISIONS.md")]
    assert dec and other
    assert all(re.match(r"its lines \d+-\d+ \(of 81ea0221\) fall inside a range", x["why"]) for x in dec)                    # reached by (b), with the lines
    assert all(x["why"] == "its document carries the head line " + research_home.HEAD_LINE for x in other)                 # reached by (a)
    assert all((x["left_for"], x["left_why"]) == research_home.left_reason(claims[x["claim"]]) for x in d["left"] if x["left_for"] != "result")
    results = [x for x in d["left"] if x["left_for"] == "result"]
    assert results and all(research_home.left_reason(claims[x["claim"]]) is None and x["left_why"] == research_home.RESULT_WHY for x in results)


def _passed_over(store, dirs, home):
    """The Sources of the graph whose path is not there in the checked out repositories, each with its count of claims: counted here, not asked of the code."""
    claims = {}
    for c in store.nodes("Claim"):
        claims[c["attrs"].get("source")] = claims.get(c["attrs"].get("source"), 0) + 1
    out = {}
    for src in store.nodes("Source"):
        parts, path = src["id"].split(":", 2), src["attrs"].get("path")
        if len(parts) == 3 and path and parts[1] in dirs and src["id"] != home and not (Path(dirs[parts[1]]) / path).exists():
            out[src["id"]] = claims.get(src["id"], 0)
    return out


def test_a_document_whose_path_is_gone_has_a_line_of_its_own_printed_by_list_and_mark(world, monkeypatch, capsys):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    want = _passed_over(store, dirs, d["home"]["source"])
    gone = {x["source"]: x["claims"] for x in d["gone_documents"]}
    assert want and gone == want and len(gone) == len(d["gone_documents"]) and d["skipped_documents"] == []
    assert all(x["why"] and x["document"] for x in d["gone_documents"])
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: {"by_document": {}, "left_by_document": {}, "marked": 0, "not_located": 0, "written": {}, "list": None,
                                                         "left_by_reason": {k: 0 for k in research_home.LEFT_CODES},
                                                         "skipped_documents": d["skipped_documents"], "gone_documents": d["gone_documents"],
                                                         "outside_ranges": d["outside_ranges"], "home": d["home"],
                                                         "unchecked_repositories": d["unchecked_repositories"], "no_source": d["no_source"],
                                                         "test_day": 0})
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        for x in d["gone_documents"]:
            assert sum(1 for l in out if l.startswith(f"path not there  {x['source']} ({x['claims']} claims)")) == 1, (verb, x["document"])
        assert f"0 documents skipped, {len(gone)} whose path is not there" in out
    real = [x for x in d["gone_documents"] if x["source"].startswith("src:markets-data:")
            and subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{AT}:{x['document']}"], capture_output=True).returncode != 0]
    print("path not there:", len(gone), "of them not in markets-data at", AT, len(real), "with claims", sum(x["claims"] for x in real))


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


def test_the_list_file_holds_a_line_for_each_document_passed_over(world, marked):
    store, dirs, root = world
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    got = {x["source"]: x["claims"] for x in lines if x.get("passed_over") == "path not there"}
    assert got and got == _passed_over(store, dirs, marked["d"]["home"]["source"])
    assert marked["r"]["gone_documents"] == marked["d"]["gone_documents"] and marked["r"]["skipped_documents"] == []


def test_the_claims_located_outside_every_range_are_counted_printed_and_listed(world, marked, monkeypatch, capsys):
    """Reviewer 1000, point 3: a claim of the decisions file that is located and lies in no range the one file names is not reached; how many, is said."""
    store, dirs, root = world
    d = marked["d"]
    dec = source_node("markets-data", root, research_home.DEC)["id"]
    reached = sum(1 for k in ("marks", "left", "not_located") for x in d[k] if x["document"] == research_home.DEC)
    n = sum(1 for c in store.nodes("Claim") if c["attrs"].get("source") == dec) - reached
    assert n > 0 and d["outside_ranges"] == n and marked["r"]["outside_ranges"] == n
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    assert [(x["document"], x["claims"]) for x in lines if x.get("passed_over") == "outside every range"] == [(research_home.DEC, n)]
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: marked["r"])
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        assert sum(1 for l in out if l.startswith(f"outside every range  {research_home.DEC} ({n} claims): ")) == 1, verb
    print("outside every range:", n)


def _unchecked(store, dirs):
    """The Sources whose repository is not checked out, by repository (the root-rows and paper-runs branch names of markets-data as one), each with its count of
    sources and of claims: counted here, not asked of the code."""
    claims = {}
    for c in store.nodes("Claim"):
        claims[c["attrs"].get("source")] = claims.get(c["attrs"].get("source"), 0) + 1
    out = {}
    for src in store.nodes("Source"):
        repo = src["id"].split(":", 2)[1]
        if repo not in dirs:
            name = "markets-data@..." if repo.startswith("markets-data@") else repo
            n, m = out.get(name, (0, 0))
            out[name] = (n + 1, m + claims.get(src["id"], 0))
    return out


def test_every_source_of_a_repository_not_checked_out_and_every_claim_with_no_source_has_a_line(world, marked, monkeypatch, capsys):
    store, dirs, root = world
    without = {k: v for k, v in dirs.items() if k != "paper-trading-platform"}          # as the program runs where no platform is found
    d = research_home.due(store, without)
    want = _unchecked(store, without)
    assert {"paper-trading-platform", "markets-data@...", "link"} <= set(want) and want["paper-trading-platform"][1] > 0
    assert {x["repository"]: (x["sources"], x["claims"]) for x in d["unchecked_repositories"]} == want and len(d["unchecked_repositories"]) == len(want)
    sources = {s["id"] for s in store.nodes("Source")}
    assert all(c["attrs"].get("source") in sources for c in store.nodes("Claim") if c["attrs"].get("source"))      # a claim's source is a Source, or it has none
    none = sum(1 for c in store.nodes("Claim") if not c["attrs"].get("source"))
    assert none > 0 and d["no_source"] == none
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    at_mark = _unchecked(store, dirs)
    assert {x["repository"]: (x["sources"], x["claims"]) for x in lines if x.get("passed_over") == "repository not checked out"} == at_mark
    assert [x["claims"] for x in lines if x.get("passed_over") == "no source"] == [none]
    assert marked["r"]["unchecked_repositories"] == marked["d"]["unchecked_repositories"] and marked["r"]["no_source"] == none
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: {**marked["r"], "unchecked_repositories": d["unchecked_repositories"]})
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        for name, (n, m) in want.items():
            assert sum(1 for l in out if l.startswith(f"repository not checked out  {name} ({n} sources, {m} claims): ")) == 1, (verb, name)
        assert sum(1 for l in out if l.startswith(f"no source  ({none} claims): ")) == 1, verb
    print("not checked out:", want, "no source:", none)


def test_g_one_every_marked_claim_is_still_followed_by_grounding_to_its_file_and_line(world, marked):
    store, dirs, root = world
    sample, before = marked["sample"], marked["before"]
    after = {c: grounding.check_claim(store, c, dirs) for c in sample}
    # the mark changes nothing grounding says of a claim: the whole answer is the same, claim for claim; those that had a path to their file and line still have it
    assert after == before and any(a["supporting_paths"] for a in after.values())
    assert all(bool(after[c]["supporting_paths"]) == bool(before[c]["supporting_paths"]) for c in sample)


@pytest.fixture(scope="module")
def text_of_all(world, marked):
    store, dirs, root = world
    return context.build(store, None, dirs=dirs)


ONE_FILE_LINE = re.compile(r"- (\d+) claims of (.+) are research results kept in ALL_RESEARCH_IN_ONE_PLACE\.md and are not written here; each is addressable by its id "
                           r"\(`python3 -m tools\.kgraph\.grounding claim claim:<id>` follows it to its file and line\), and the result is read in the one file\.")
TEST_DAY_LINE = re.compile(r"- (\d+) claims of (.+) name the test trade day and are kept out of every text: (.+)\.")


def _foot(text: str, shape) -> dict:
    """{document: (count, *the rest of the line)} for the foot's lines of one shape; a document with two lines of a shape fails here."""
    found = [shape.fullmatch(l) for l in text.split("## NOT IN THIS TEXT")[1].splitlines()]
    out = {m.group(2): (int(m.group(1)), *m.groups()[2:]) for m in found if m}
    assert len(out) == sum(1 for m in found if m)
    return out


def test_g_one_the_text_writes_no_marked_claim_as_a_line_and_names_their_count_by_document_at_the_foot(world, marked, text_of_all):
    store, dirs, root = world
    kept = research_home.kept(store)
    out = text_of_all
    text = out["text"]
    assert not any(f"[c:{c.split(':', 1)[1]} |" in text for c in kept)
    assert set(out["kept_in_the_one_file"]) == set(kept) and len(out["included"]) + len(out["not_reached"]) == store.counts()["nodes"]["Claim"]
    one_file, test_day = _foot(text, ONE_FILE_LINE), _foot(text, TEST_DAY_LINE)
    assert one_file == {} and "the result is read in the one file" not in text            # nothing is said to be a result left out
    assert sum(n for n, _ in test_day.values()) == len(kept)                              # every claim kept out is counted, once
    results = [x["claim"] for x in marked["d"]["left"] if x["left_for"] == "result"]
    assert results and all(f"[c:{c.split(':', 1)[1]} |" in text for c in results)         # every result the old rules reach is written as a line


def test_the_foot_counts_the_claims_of_the_test_trade_day_apart_and_says_their_own_reason(world, marked, text_of_all):
    """Point 11: a claim kept out for naming trade day 2023-10-18 is not said to be a result read in the one file."""
    test = [m for m in marked["d"]["marks"] if m.get("kept_for") == "test_day"]
    lines = _foot(text_of_all["text"], TEST_DAY_LINE)
    assert test and len(lines) == len({m["document"] for m in test})
    assert {d: n for d, (n, _) in lines.items()} == {d: sum(1 for m in test if m["document"] == d) for d in lines}
    assert {why for _, why in lines.values()} == {research_home.TEST_DAY_WHY}
    print("foot:", "\n".join(l for l in text_of_all["text"].split("## NOT IN THIS TEXT")[1].splitlines() if "claims of" in l), sep="\n")


def test_g_one_a_text_for_a_task_that_reaches_marked_claims_holds_none_of_them_as_lines_and_names_their_count(world, marked):
    store, dirs, root = world
    kept = research_home.kept(store)
    for task in ("the dipole and the exhaustion line", "the decisions file of the thirty-eighth session", "paper runs", "trade day 2023-10-18, the test"):
        t = context.build(store, task, dirs=dirs)
        if t["kept_in_the_one_file"]:
            assert not any(f"[c:{c.split(':', 1)[1]} |" in t["text"] for c in kept)
            assert _foot(t["text"], ONE_FILE_LINE) == {}
            assert sum(v[0] for v in _foot(t["text"], TEST_DAY_LINE).values()) == len(t["kept_in_the_one_file"])
            return
    raise AssertionError("no one of these tasks reaches a marked claim in this graph")


def test_every_command_of_the_docstring_is_one_the_program_accepts(monkeypatch):
    """Each command line of research_home's docstring, its placeholders taken as written and its brackets as given, is read by the program's own parser."""
    class Read(Exception):
        pass

    def stop(*a, **k):
        raise Read

    monkeypatch.setattr(research_home, "GraphStore", stop)
    lines = [l.strip() for l in research_home.__doc__.splitlines() if l.strip().startswith("python3 -m tools.kgraph.research_home")]
    assert len(lines) == 3
    for l in lines:
        command = re.split(r"\s{3,}", l)[0].replace("[", " ").replace("]", " ")          # what follows three spaces is a remark, not the command
        with pytest.raises(Read):
            research_home.main(command.split()[3:])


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


# ---- separated section: cases the real record does not hold today, each a real record with exactly the named thing changed ----
@pytest.mark.parametrize("error", [RuntimeError, IsADirectoryError])
def test_a_document_that_cannot_be_read_is_printed_as_skipped(world, monkeypatch, capsys, error):
    """change: source_node raises for one real document (EVIDENCE.md of strategy-20261123-claude), as it does for a file git does not hold (RuntimeError) and for
    a folder where its file is expected (IsADirectoryError); nothing else is changed."""
    store, dirs, root = world
    path = f"{WORK}/strategy-20261123-claude/EVIDENCE.md"
    real = research_home.source_node

    def refuses(repo, repo_dir, p):
        if p == path:
            raise error("change: not readable")
        return real(repo, repo_dir, p)

    monkeypatch.setattr(research_home, "source_node", refuses)
    d = research_home.due(store, dirs)
    n = sum(1 for c in store.nodes("Claim") if c["attrs"].get("source") == f"src:markets-data:{path}")
    assert n and [(x["document"], x["why"], x["claims"]) for x in d["skipped_documents"]] == [(path, "change: not readable", n)]
    assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), "list"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert f"skipped, not read for the head line  src:markets-data:{path} ({n} claims): change: not readable" in out
    assert any(l.startswith("1 documents skipped, ") for l in out)


def test_m1_his_words_are_never_marked_in_each_form_of_his_name_the_graph_holds(world):
    """M1 (reviewer 911): the exemption was an exact match on said_by == "Greg". A claim is left where its said_by names him in any form that holds the word Greg, or its
    text or quote names him, or its kind is a decision. The base is a real record of the graph, claim:289af0302c5e (a measurement said by Claude), which may be marked.
    The said_by strings are the graph's own, read from it here: "Greg" (a claim's own said_by) and those of the four registered claims' rests_on that name him (no claim's
    own said_by). Each case is that base with exactly the one thing named changed."""
    store, dirs, root = world
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    base = claims["claim:289af0302c5e"]
    assert base["said_by"] == "Claude" and base["statement_kind"] == "measurement" and base["text"] and base["quote"]
    assert research_home.left_reason(base) is None
    nested = sorted({s for cid in REGISTERED for s in _nested_said_by(claims[cid]) if re.search(r"\bGreg\b", s)})
    assert any(s.startswith("Greg Davis, 2026-11-29, as recorded in the questionnaire file line 173") for s in nested)
    assert any(s.startswith("Markets CLAUDE.md as committed; the bullet quotes Greg on 2026-11-23") for s in nested)
    assert any(a.get("said_by") == "Greg" for a in claims.values())
    for said in ["Greg", *nested]:
        assert research_home.left_reason({**base, "said_by": said})[0] == "said_by_greg", said          # change: said_by, to a real string of the graph
    assert research_home.left_reason({**base, "text": "Greg: " + base["text"]})[0] == "names_greg"      # change: the text, his name put before it
    assert research_home.left_reason({**base, "quote": "Greg: " + base["quote"]})[0] == "names_greg"    # change: the quote, his name put before it
    assert research_home.left_reason({**base, "statement_kind": "decision"})[0] == "decision"           # change: the kind
    assert research_home.left_reason({**base, "said_by": None}) is None                                 # change: said_by, to none
    assert research_home.left_reason({**base, "said_by": "Gregory"}) is None                            # change: said_by, to another name


def test_m1_his_name_is_read_in_capitals_and_in_small_letters(world):
    """Reviewer 1000, point 10: the graph holds "GREG" and "greg" in its own strings. The base is the real record claim:289af0302c5e; its text is changed to a real
    string of another claim of the graph that holds the one form and no "Greg"."""
    store, dirs, root = world
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    base = claims["claim:289af0302c5e"]
    assert research_home.left_reason(base) is None
    for form in ("GREG", "greg"):
        real = sorted(a[k] for a in claims.values() for k in ("text", "quote")
                      if re.search(rf"\b{form}\b", a.get(k) or "") and not re.search(r"\bGreg\b", a.get(k) or ""))
        assert real, form
        got = [(research_home.left_reason({**base, "text": s}) or ("marked",))[0] for s in real]                  # change: the text, to a real string of the graph
        assert got == ["names_greg"] * len(real), form
        assert research_home.left_reason({**base, "said_by": form})[0] == "said_by_greg", form                    # change: said_by, to that form


# ---- point 7: a claim is marked only when its figures are in the one file ----
def test_the_figures_of_a_claim_are_read_without_its_dates_and_rule_names_and_with_or_without_the_comma(world):
    """Real quotes of the graph: the figures of two digits or more, dates and rule names taken out, a thousands comma not making another figure."""
    store, dirs, root = world
    q = {c["id"]: c["attrs"].get("quote") for c in store.nodes("Claim")}
    for cid, want in (("claim:25995e5e57dd", ["359"]),                              # "on 2023-10-02 all 359 ... for CX14": the date and the rule name are out
                      ("claim:17ffd8ccc3c0", []),                                   # "CL11 ... on 2023-10-02 and 2023-10-17 ... 2023-10-03": no figure
                      ("claim:289af0302c5e", ["1794", "1895", "1672"]),             # "1,794 / 1,895 / 1,672"
                      ("claim:a617ee7ed46b", ["72059", "32738"])):
        assert research_home.figures(q[cid]) == want, cid
    # a date written on as ", -03, -17" is still a date, and a time of day is one figure, not two
    assert q["claim:d4f911bcaa4f"].endswith("2023-10-02, -03, -17)")
    assert research_home.figures(q["claim:d4f911bcaa4f"]) == ["58", "97", "47", "120", "48", "100"]
    assert "2023-10-17, started 03:54 UTC" in q["claim:03b5e560a14c"] and research_home.figures(q["claim:03b5e560a14c"]) == ["03:54"]


def test_no_result_mark_is_written_on_the_real_claims_the_figure_rule_marked(world, marked):
    """Greg, 2026-12-25: no result mark is written by a rule on digits. The claims the old rule marked (reached, a measurement, not his, every figure of two
    digits or more in the one file) are counted by the check itself: none is due, none is marked, and each stays in the graph unmarked."""
    store, dirs, root = world
    d = marked["d"]
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    held = set(research_home.figures((root / research_home.HOME).read_text(encoding="utf-8")))
    figs = lambda cid: research_home.figures(claims[cid]["text"] + " \n " + claims[cid]["quote"])
    old = {x["claim"] for x in d["left"] if x["left_for"] == "result" and figs(x["claim"]) and set(figs(x["claim"])) <= held}
    assert len(old) > 100 and not old & {m["claim"] for m in d["marks"]} and not old & set(research_home.kept(store))
    assert all(a.get("kept_for") == "test_day" for a in research_home.kept(store).values())
    assert not {"held_reason", "owed_test_day"} & (set(dir(research_home)) | set(d))
    print("claims the figure rule marked, now left in every text:", len(old))


# ---- point 8: a claim that names trade day 2023-10-18, the test, is kept out of a text under its own reason. No file of that trade day is opened; no
# claim's words are printed here. ----
TEST_DAY_WRITTEN = re.compile(r"2023-10-18|20231018|\bOct(?:ober)? 18\b")          # the forms counted in the claims the two rules reach


def _names_test_day(a: dict) -> bool:
    return bool(TEST_DAY_WRITTEN.search((a.get("text") or "") + " \n " + (a.get("quote") or "")))


def test_a_claim_naming_the_test_trade_day_is_marked_under_its_own_reason_unless_it_is_his(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    why = ("it names trade day 2023-10-18, the test, and may carry a figure of it; such a figure is not copied into the one file and stays unseen until Greg "
           "says; reachable by its id")
    marks = {m["claim"]: m for m in d["marks"]}
    left = {x["claim"]: x for x in d["left"]}
    seen = {}
    named = [c for c in [*marks, *left] if _names_test_day(claims[c]) or _head_names_the_day(claims[c], dirs, seen)]
    assert named
    for c in named:
        his = research_home.left_reason(claims[c]) or ("", "")
        if his[0] in ("said_by_greg", "names_greg", "decision"):
            assert left[c]["left_for"] == his[0] and c not in marks, c                                  # his words are never marked
        else:
            assert (marks[c]["kept_for"], marks[c]["kept_why"]) == ("test_day", why), c               # whatever its kind, its figures in the one file or not
    assert all("kept_for" not in m for c, m in marks.items() if c not in named)
    assert "owed_test_day" not in d and not any("owed" in x or "figures_not_found" in x for k in ("marks", "left") for x in d[k])
    print("name the test trade day:", len(named), "marked under its reason:", sum(1 for c in named if c in marks))


def test_the_marks_of_the_test_trade_day_say_so_on_their_links_in_the_list_and_in_both_printouts(world, marked, monkeypatch, capsys):
    store, dirs, root = world
    d = marked["d"]
    test = {m["claim"] for m in d["marks"] if m.get("kept_for") == "test_day"}
    assert test and {c for c, a in research_home.kept(store).items() if a.get("kept_for") == "test_day"} == test
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    assert [x["claim"] for x in lines if x.get("kept_for") == "test_day"] == [m["claim"] for m in d["marks"]]
    assert not [x for x in lines if "owed" in x] and marked["r"]["test_day"] == len(test)
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: marked["r"])
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        assert sum(1 for l in out if l.startswith(f"trade day 2023-10-18  {len(test)} of the marked claims name it")) == 1, verb


# ---- point 9: the mark holds nothing back from paper trading: it is read only where a session's text is built ----
MARK_NAMES = re.compile(r"\bresearch_home\b|\bkept_in\b|\bKEPT_IN\b|\bkept_for\b|\bkept_why\b")
CONTEXT_CALL = re.compile(r"\bfrom tools\.kgraph import [^\n#]*\bcontext\b|\bfrom \. import [^\n#]*\bcontext\b|\bfrom (?:tools\.kgraph|\.)\.?context import\b|\btools\.kgraph\.context\b")


def _program_files(repo: Path) -> dict[str, str]:
    """Every Python file git tracks in a tree, its tests apart: {path: its words}."""
    names = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "*.py"], capture_output=True, text=True, check=True).stdout.split("\0")
    return {n: (repo / n).read_text(encoding="utf-8", errors="replace") for n in names
            if n and not n.startswith("tests/") and not Path(n).name.startswith("test_") and (repo / n).is_file()}


def test_the_mark_is_read_only_where_a_sessions_text_is_built_and_by_nothing_that_offers_to_a_decider():
    """A file that names the mark, reads MEMBER_OF links or calls the text builder is named here; a new one fails this check until it is looked at and named."""
    code = _program_files(Path(__file__).resolve().parents[2])
    assert any(n.startswith("tools/decider/") for n in code) and "tools/kgraph/defend.py" in code
    assert {n for n, t in code.items() if MARK_NAMES.search(t)} == {
        "tools/kgraph/research_home.py",       # makes the mark
        "tools/kgraph/context.py"}             # builds a session's text: the one reader
    assert {n for n, t in code.items() if re.search(r"\bMEMBER_OF\b", t)} == {
        "tools/kgraph/research_home.py", "tools/kgraph/schema.py",      # makes the mark; names the link type
        "tools/kgraph/ingest_det.py",                                  # writes a manifest's own links, reads none
        "tools/kgraph/platform_scope.py", "tools/kgraph/store.py"}       # read the links to the platform-scope node only
    reads = [l.strip() for n in ("tools/kgraph/platform_scope.py", "tools/kgraph/store.py") for l in code[n].splitlines() if 'edges("MEMBER_OF")' in l]
    assert len(reads) == 2 and all("SCOPE_ID" in l or "in scopes" in l for l in reads)
    assert {n for n, t in code.items() if CONTEXT_CALL.search(t) and n != "tools/kgraph/context.py"} == {
        "tools/ratchet/proposer.py", "tools/ratchet/file_proposer.py",      # build a text for the proposer of a change
        "tools/token_test/trigger.py"}                                      # builds a text for the token test
    if Path(PLATFORM).exists():
        assert not [n for n, t in _program_files(Path(PLATFORM)).items() if MARK_NAMES.search(t) or re.search(r"\bMEMBER_OF\b", t)]


def test_a_reason_the_foot_does_not_know_is_still_counted_with_its_own_words(world, marked, monkeypatch):
    """change: kept() answers one real mark's claim with kept_for and kept_why changed to values the foot does not know; nothing else is changed."""
    store, dirs, root = world
    real = research_home.kept(store)
    one = sorted(real)[0]
    monkeypatch.setattr(research_home, "kept", lambda s: {**real, one: {**real[one], "kept_for": "change: another", "kept_why": "change: its own words"}})
    out = context.build(store, None, dirs=dirs)
    foot = out["text"].split("## NOT IN THIS TEXT")[1].splitlines()
    mine = [l for l in foot if "change: its own words" in l]
    assert len(mine) == 1 and re.fullmatch(r"- 1 claims of .+ are kept out of this text \(change: another\): change: its own words\.", mine[0])
    assert _foot(out["text"], ONE_FILE_LINE) == {}
    assert sum(v[0] for v in _foot(out["text"], TEST_DAY_LINE).values()) + 1 == len(out["kept_in_the_one_file"]) == len(real)


# ---- point 12: the claims that name the test trade day and stay in a text are counted, not changed; none of their words or figures is printed ----
def test_the_two_facts_of_a_claim_that_names_the_test_day_are_read_from_its_real_words(world):
    store, dirs, root = world
    q = {c["id"]: c["attrs"].get("quote") for c in store.nodes("Claim")}
    for cid, want in (("claim:279bf1bed1f4", (False, False)),          # names the day, no other figure, no research day beside it
                      ("claim:d0b94fec1063", (False, True)),           # a table's head: the four trade days in a row
                      ("claim:c7b0d7a75c8b", (True, False))):          # a table's row of figures
        assert research_home.test_day_facts(q[cid]) == want, cid


ROW = re.compile(r"(claim:[0-9a-z-]+) \| (\w+) \| (src:[^|]+:\d+|no source) \| (not reached by the rules|not located|left: \w+) "
                 r"\| other figure: (yes|no) \| research trade day beside it: (yes|no)")
COUNT = re.compile(r"(\d+ claims name trade day 2023-10-18 and stay in a text|by (group|kind|other figure|research trade day beside it|source document|table head)  .+: \d+)")


def test_the_claims_naming_the_test_day_that_stay_in_a_text_are_printed_a_line_each_with_no_word_or_figure_of_theirs(world, capsys):
    store, dirs, root = world
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    marked = {m["claim"] for m in research_home.due(store, dirs)["marks"]}
    seen = {}
    want = {c for c, a in claims.items() if c not in marked
            and (research_home.TEST_DAY.search((a.get("text") or "") + " \n " + (a.get("quote") or "")) or _head_names_the_day(a, dirs, seen))}
    before = store.counts()
    platform = ["--platform", PLATFORM] if Path(PLATFORM).exists() else []
    assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), *platform, "test-day"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert store.counts() == before
    rows = [ROW.fullmatch(l) for l in out if l.startswith("claim:")]
    assert want and all(rows) and sorted(m.group(1) for m in rows) == sorted(want)
    assert all(COUNT.fullmatch(l) for l in out if not l.startswith("claim:"))             # nothing else is printed: no text, no quote
    assert f"{len(want)} claims name trade day 2023-10-18 and stay in a text" in out
    for m in rows:
        a = claims[m.group(1)]
        assert m.group(2) == a["statement_kind"] and (m.group(3) == "no source") == (not a.get("source"))
        yes = research_home.test_day_facts((a.get("text") or "") + " \n " + (a.get("quote") or ""))
        assert (m.group(5), m.group(6)) == tuple("yes" if v else "no" for v in yes)
    for i, name in ((2, "kind"), (4, "group"), (5, "other figure"), (6, "research trade day beside it")):
        for v in {m.group(i) for m in rows}:
            assert f"by {name}  {v}: {sum(1 for m in rows if m.group(i) == v)}" in out
    print(*[l for l in out if l.startswith("by ") and not l.startswith("by source")], sep="\n")


# ---- point 14: a claim that is a row of a table whose head names the test trade day is a test-day claim. No word or figure of such a claim is printed ----
def test_a_row_of_a_table_whose_head_names_the_test_day_is_a_test_day_claim(now):
    store, dirs, root = now
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    seen, found = {}, {}
    for c, a in claims.items():
        if not _names_test_day(a) and _head_names_the_day(a, dirs, seen):
            found.setdefault(a["source"].rsplit("/", 1)[-1], set()).add(c)
    counts, handoff = {k: len(v) for k, v in found.items()}, "NEXT_SESSION_HANDOFF_20261118Q.md"
    assert counts == {"EVIDENCE_COUNTS.md": 47, "EVIDENCE.md": 4, handoff: 30}, counts
    d = research_home.due(store, dirs)
    marks = {m["claim"]: m for m in d["marks"]}
    for c in found["EVIDENCE_COUNTS.md"] | found["EVIDENCE.md"]:                  # reached by the head line of their document, none of them his
        assert marks[c].get("kept_for") == "test_day", c
    assert "claim:c4c1720c0c10" in found["EVIDENCE_COUNTS.md"]
    rows = {r["claim"]: r["group"] for r in research_home.test_day_left(store, d, dirs)}
    assert all(rows.get(c) == "not reached by the rules" for c in found[handoff])          # they stay in a text and are listed, not marked
    assert "claim:06563d3cfd8e" in found[handoff]


def test_the_18th_written_alone_names_the_test_day(now):
    """Reviewer 1000: "the 18th" stands for the test trade day in two claims of the graph (both `state`, neither reached by the old rules). Their words are not
    printed; they are asked about by id."""
    store, dirs, root = now
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    rows = {r["claim"] for r in research_home.test_day_left(store, research_home.due(store, dirs), dirs)}
    for cid in ("claim:4305b714e447", "claim:b65c326f103f"):
        a = claims[cid]
        words = a.get("text", "") + " \n " + a.get("quote", "")
        assert not TEST_DAY_WRITTEN.search(words) and research_home.TEST_DAY.search(words) and cid in rows, cid
