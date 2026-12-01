"""Tickets 07 and 08: the ties. Each of the 30 rule versions of the own platform is tied, by fixed code, to the claims
read from the document it points at, inside the sections whose heading names it; the first decider's divergence
condition names the claim ids its cited lines of CLAUDE.md give.

THE REAL RECORD these checks read is the graph in the folder named by RULE_TIES_GRAPH (the graph as given, never written
to here: a check that writes copies it first). Until a markets-data commit is named for it, a check that needs it SKIPS,
saying so; it is never a pass. The rule files are read from the platform checkout and the documents from markets-data,
both at the commits the rule versions name. No claim, document or rule version is made up: a case the real record does
not hold is a real record with exactly the named thing changed, in the one separated section at the end.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract, rule_ties, sources
from tools.kgraph.store import GraphStore

GRAPH_AT = "94d4f788"      # the markets-data commit whose graph (the second write: the fourteen reads, no tie, no revision 2) is read
GIVEN = None               # set by the `dirs` fixture: the graph of GRAPH_AT read from git into a scratch folder
# RULE_TIES_GRAPH, when set, overrides GRAPH_AT with a folder of a graph (a scratch graph); said here, off by default.
EVIDENCE_CL = "tasks/family-research-20261022/research-union-current/strategy-20261123-claude/EVIDENCE.md"
VERSIONS_CL = "tasks/family-research-20261022/research-union-current/strategy-20261123-claude/VERSIONS.md"
EVIDENCE_CX = "tasks/family-research-20261022/research-union-current/strategy-20261123-codex/EVIDENCE.md"
RV = "rulever:platform:"


@pytest.fixture(scope="module")
def dirs(tmp_path_factory):
    global GIVEN
    root = Path(os.environ.get("MARKETS_DATA") or "/home/user/markets-data")
    d = extract.repo_dirs(root, None, None)
    if "paper-trading-platform" not in d:
        pytest.skip("no paper-trading-platform checkout beside Markets")
    if os.environ.get("RULE_TIES_GRAPH"):
        GIVEN = os.environ["RULE_TIES_GRAPH"]
        return d
    if subprocess.run(["git", "-C", str(root), "cat-file", "-e", GRAPH_AT + "^{commit}"]).returncode != 0:
        pytest.skip(f"markets-data commit {GRAPH_AT} is not in the checkout {root}: the real record is not there")
    work = tmp_path_factory.mktemp("graphat")
    arc = subprocess.run(["git", "-C", str(root), "archive", GRAPH_AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(work)], input=arc.stdout, check=True)
    GIVEN = str(work / "graph")
    return d


@pytest.fixture(scope="module")
def given(dirs):
    return GraphStore(dirs["markets-data"], graph_dir=GIVEN)


def _platform_versions(store):
    return sorted((e for e in store.nodes("Entity") if e["id"].startswith(RV)), key=lambda e: e["id"])


# ---- 07 [1]: the document a rule version points at ------------------------------------------------------------------

def test_07_1_each_rule_version_points_at_the_document_its_link_and_its_rule_file_name(given, dirs):
    versions = _platform_versions(given)
    assert len(versions) == 30
    seen = {}
    for rv in versions:
        d = rule_ties.document_of(given, rv["id"], dirs["paper-trading-platform"])
        rule = rv["attrs"]["rule"]
        seen[rule] = d
        assert d["repo"] == "markets-data" and len(d["commit"]) == 40
        assert d["field_url"] == d["link_url"] and d["differs"] is False      # the real record: the two agree
    assert {r: (seen[r]["path"], seen[r]["commit"][:8]) for r in seen} == {
        **{f"CL{n:02d}": (EVIDENCE_CL, "46199c5f") for n in range(1, 16)},
        "CL16": (VERSIONS_CL, "af2a0efa"), "CL17": (VERSIONS_CL, "af2a0efa"),
        **{f"CX{n:02d}": (EVIDENCE_CX, "ad109214") for n in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14)}}


def test_07_1_where_the_rule_file_and_the_link_differ_it_is_said_and_the_rule_files_field_is_used():
    # change: the rule file's `evidence` field of CL01 is replaced by the real url CL16 names (VERSIONS.md at af2a0efa);
    # the link is CL01's real one. Nothing else changed.
    link = ("https://github.com/DavisAI1974/markets-data/blob/46199c5f4af03fde341535a7aff6a0396300cc73/"
            + EVIDENCE_CL)
    field = ("https://github.com/DavisAI1974/markets-data/blob/af2a0efa" + "0" * 32 + "/" + VERSIONS_CL)
    d = rule_ties.compare_document(link, field)
    assert d["differs"] is True and d["path"] == VERSIONS_CL and d["commit"].startswith("af2a0efa")
    assert "differ" in d["said"]


# ---- 07 [2]: a document that is not read into claims gives no tie, and the reason ---------------------------------

def test_07_2_the_thirteen_cx_versions_get_no_tie_and_the_reason_the_cl_versions_have_claims_to_look_in(given, dirs):
    cx, cl = [], []
    for rv in _platform_versions(given):
        p = rule_ties.plan_version(given, dirs, rv["id"])
        (cx if rv["attrs"]["rule"].startswith("CX") else cl).append(p)
    assert len(cx) == 13 and len(cl) == 17
    for p in cx:
        assert p["document_claims"] == 0 and p["tied"] == []
        assert p["reason"] == "the document it points at is not read into claims"
    by = {p["rule"]: p["document_claims"] for p in cl}
    assert {by[f"CL{n:02d}"] for n in range(1, 16)} == {259} and by["CL16"] == by["CL17"] == 626


# ---- 07 [3]: the rule's own sections, at the commit the rule names -----------------------------------------------------

def _sections_of(given, dirs, rule):
    rv = next(e for e in _platform_versions(given) if e["attrs"]["rule"] == rule)
    p = rule_ties.plan_version(given, dirs, rv["id"])
    return p, [(s["line"], s["end"]) for s in p["sections"]]


def test_07_3_every_heading_that_names_the_rule_is_a_section_to_the_line_before_the_next_heading_of_its_level_or_higher(given, dirs):
    # the real headings of EVIDENCE.md at 46199c5f (12) and VERSIONS.md at af2a0efa (37), read with grep -n '^#' by the
    # builder; each end is the line before the next heading, the last runs to the end of the file (388 / 785 lines)
    ev = {"CL01": [(24, 102)], "CL02": [(24, 102)], "CL03": [(103, 130)], "CL04": [(103, 130)],
          "CL09": [(103, 130), (206, 262)], "CL05": [(131, 186)], "CL06": [(187, 205)],
          "CL07": [(206, 262)], "CL08": [(206, 262)], "CL10": [(263, 298)], "CL11": [(263, 298)],
          "CL12": [(299, 319)], "CL13": [(320, 335)], "CL14": [(336, 367)], "CL15": [(368, 388)]}
    for rule, want in ev.items():
        assert _sections_of(given, dirs, rule)[1] == want, rule
    # VERSIONS.md holds two sections for a rule: both are taken, none chosen over the other
    assert _sections_of(given, dirs, "CL16")[1] == [(270, 289)]
    assert _sections_of(given, dirs, "CL17")[1] == [(290, 305)]              # ends before "# THE FIRST PROPOSALS" (level 1)


def test_07_3_a_document_with_two_sections_for_a_rule_takes_both_and_a_heading_inside_a_code_fence_is_not_one(dirs):
    lines = rule_ties.document_lines(dirs, "markets-data",
                                     "46199c5f4af03fde341535a7aff6a0396300cc73", EVIDENCE_CL)
    assert len(lines) == 388 and lines[0].startswith("# The evidence behind each version")
    # change: CL12's real text of a heading-like line is not changed; a code fence line pair is put into a copy of the
    # real lines after line 300 ("```", "## CL12 not a heading", "```") and nothing else; the copy is not written anywhere
    fenced = lines[:300] + ["```", "## CL12 not a heading", "```"] + lines[300:]
    real = rule_ties.sections(lines, "CL12")
    assert [(s["line"], s["end"]) for s in real] == [(299, 319)]
    again = rule_ties.sections(fenced, "CL12")
    assert [(s["line"], s["end"]) for s in again] == [(299, 322)]


def test_07_3_no_heading_names_the_rule_no_tie_and_the_reason(dirs):
    lines = rule_ties.document_lines(dirs, "markets-data",
                                     "46199c5f4af03fde341535a7aff6a0396300cc73", EVIDENCE_CL)
    # change: the rule id asked for is CL16, which EVIDENCE.md at 46199c5f has no heading for; nothing else is changed
    assert rule_ties.sections(lines, "CL16") == []
    assert rule_ties.NO_HEADING == "no heading of the document names the rule"


# ---- 07 [4]: the claims whose quote stands inside the rule's sections ---------------------------------------------------

import re as _re


def _toks(text):
    return _re.findall(r"\w+", text)


def _stands_in(quote, section_lines):
    """The check's own reading of 'the quote stands in the section': the quote's words as whole words in a row, found by
    string search on the section's space-joined words (not by extract.locate_quote)."""
    return (" " + " ".join(_toks(quote)) + " ") in (" " + " ".join(_toks("\n".join(section_lines))) + " ")


@pytest.fixture(scope="module")
def plans(given, dirs):
    return {e["attrs"]["rule"]: rule_ties.plan_version(given, dirs, e["id"])
            for e in _platform_versions(given) if e["attrs"]["rule"].startswith("CL")}


def test_07_4_each_cl_version_is_tied_to_exactly_the_claims_whose_quote_stands_in_a_section_that_names_it(given, dirs, plans):
    assert sorted(plans) == [f"CL{n:02d}" for n in range(1, 18)]
    for rule, p in plans.items():
        doc = p["document"]
        lines = rule_ties.document_lines(dirs, doc["repo"], doc["commit"], doc["path"])
        assert doc["commit"][:8] == ("af2a0efa" if rule in ("CL16", "CL17") else "46199c5f")      # the commit the rule names
        heads = [h for h in (_re.findall(r"^(#+ .*)$", "\n".join(lines), _re.M)) if _re.search(rf"\b{rule}\b", h)]
        assert len(heads) == len(p["sections"]) >= 1, rule                                   # a heading names it
        claims = [c for c in given.nodes("Claim") if c["attrs"].get("source") == p["source"]]
        want = set()
        for s in p["sections"]:
            want |= {c["id"] for c in claims if _stands_in(c["attrs"]["quote"], lines[s["line"] - 1:s["end"]])}
        # a claim of a closed scope (tastytrade platform issue) cannot be rested on: it is set aside, counted, never dropped
        set_aside = {t["claim"] for t in p["closed_scope"]}
        assert {t["claim"] for t in p["tied"]} | set_aside == want and not {t["claim"] for t in p["tied"]} & set_aside
        assert len(p["tied"]) + len(set_aside) == len(want) > 0, rule
        assert set_aside <= set(given.closed_scope_members()) and not (set(given.closed_scope_members()) & {t["claim"] for t in p["tied"]})
        for t in p["tied"]:                                 # the lines the quote stands on, at the rule's commit
            a, b = t["quote_lines"]
            sec = next(s for s in p["sections"] if s["line"] == t["section_line"])
            assert sec["line"] <= a <= b <= sec["end"]
            assert _stands_in(given.node(t["claim"])["attrs"]["quote"], lines[a - 1:b])


def test_07_4_a_claim_of_the_document_outside_every_such_section_is_not_tied(given, dirs, plans):
    # the real claims of VERSIONS.md that stand in "What holds for all fifteen" (lines 28-60 at af2a0efa) name no rule
    p = plans["CL16"]
    doc = p["document"]
    lines = rule_ties.document_lines(dirs, doc["repo"], doc["commit"], doc["path"])
    general = [c["id"] for c in given.nodes("Claim") if c["attrs"].get("source") == p["source"]
               and _stands_in(c["attrs"]["quote"], lines[27:60])
               and not any(_stands_in(c["attrs"]["quote"], lines[s["line"] - 1:s["end"]]) for s in p["sections"])]
    assert len(general) > 0
    for rule in ("CL16", "CL17"):
        tied = {t["claim"] for t in plans[rule]["tied"]}
        assert not tied & set(general)
        assert set(general) <= set(plans[rule]["outside_every_section"])


def test_07_4_the_real_record_holds_no_claim_whose_quote_is_not_in_the_text_at_the_rules_commit(plans):
    # said, not assumed: the counts of the real record (the case that needs a changed claim is in the last section)
    assert {r: len(p["not_found"]) for r, p in plans.items()} == {r: 0 for r in plans}


# ---- the changed-record cases (each a real record with exactly the named thing changed) -----------------------------------

def test_07_4_changed_a_claim_whose_quote_is_not_in_the_text_at_the_rules_commit_is_counted_and_not_tied(given, dirs, plans):
    p = plans["CL01"]
    doc = p["document"]
    lines = rule_ties.document_lines(dirs, doc["repo"], doc["commit"], doc["path"])
    real = given.node(p["tied"][0]["claim"])
    # change: ONE real claim of EVIDENCE.md (the first one CL01 is tied to), a deep copy of the node, with ONLY its
    # `quote` replaced by the real quote of a claim of Markets CLAUDE.md (another document); id, source, lines unchanged
    other = next(c for c in given.nodes("Claim") if c["attrs"].get("source") == "src:Markets:CLAUDE.md")
    changed = json.loads(json.dumps(real))
    changed["attrs"]["quote"] = other["attrs"]["quote"]
    secs = rule_ties.sections(lines, "CL01")
    tied, outside, not_found = rule_ties.place_claims([changed], lines, secs)
    assert tied == [] and outside == [] and not_found == [real["id"]]
    tied, outside, not_found = rule_ties.place_claims([real], lines, secs)          # the unchanged real claim is tied
    assert [t["claim"] for t in tied] == [real["id"]] and outside == [] and not_found == []


# ---- 07 [5]: the tie: one DERIVED_FROM link from the rule version to each claim; the second run writes nothing new ---------

@pytest.fixture(scope="module")
def tied_copy(given, dirs, tmp_path_factory):
    """The graph as given copied once, `tie` run on the copy twice (the report of each is kept)."""
    dst = tmp_path_factory.mktemp("tied") / "graph"
    shutil.copytree(GIVEN, dst)
    store = GraphStore(dirs["markets-data"], graph_dir=dst)
    first = rule_ties.tie(store, dirs, "run:0368", "code:tools.kgraph.rule_ties@test")
    again = GraphStore(dirs["markets-data"], graph_dir=dst)                 # read back from the files
    second = rule_ties.tie(again, dirs, "run:0368", "code:tools.kgraph.rule_ties@test")
    return dst, first, second


def test_07_5_every_claim_of_every_cl_rules_sections_is_tied_with_the_attributes_the_plan_names(given, dirs, tied_copy):
    dst, first, _ = tied_copy
    store = GraphStore(dirs["markets-data"], graph_dir=dst)
    want = {(p["rv"], t["claim"]) for p in first["plans"] for t in p["tied"]}
    have = {(e["src"], e["dst"]): e for e in store.edges("DERIVED_FROM")
            if e["src"].startswith(RV) and (store.node(e["dst"]) or {}).get("type") == "Claim"}
    assert set(have) == want and len(want) == sum(len(p["tied"]) for p in first["plans"]) > 0
    assert first["written"]["new"] == len(want)
    for p in first["plans"]:
        for t in p["tied"]:
            a = have[(p["rv"], t["claim"])]["attrs"]
            assert a["document"] == p["source"] and a["rule_commit"] == p["document"]["commit"]
            assert a["heading_line"] == t["section_line"] and a["heading_text"] == t["heading"]
            assert a["quote_lines"] == t["quote_lines"] and a["claim_read_at"] == given.node(t["claim"])["attrs"]["source_commit"]
            assert a["run"] == "run:0368"
    assert not {s for s, _ in have if "CX" in s}                                  # the thirteen CX: nothing


def test_07_5_the_second_run_writes_nothing_new(tied_copy):
    _, first, second = tied_copy
    assert second["written"] == {"new": 0, "revised": 0, "unchanged": first["written"]["new"]}


def test_07_5_nothing_of_the_graph_as_given_is_changed_or_removed(tied_copy):
    dst, first, _ = tied_copy
    grown = {}
    for f in sorted(Path(GIVEN).rglob("*.jsonl")):
        rel = f.relative_to(GIVEN)
        old, new = f.read_text().splitlines(keepends=True), (dst / rel).read_text().splitlines(keepends=True)
        assert new[:len(old)] == old, f"{rel}: a line of the graph as given is changed or gone"
        if len(new) > len(old):
            grown[str(rel)] = len(new) - len(old)
    assert grown == {"edges/DERIVED_FROM.jsonl": first["written"]["new"]}        # only the new ties were added
    assert {p.relative_to(GIVEN) for p in Path(GIVEN).rglob("*") if p.is_file()} <= \
           {p.relative_to(dst) for p in dst.rglob("*") if p.is_file()}


def test_07_5_claims_of_a_closed_scope_are_set_aside_with_their_ids_and_the_scope_and_are_not_tied(plans):
    # the real record: five claims of each of CL16 and CL17's sections are in the tastytrade closed scope
    assert {r: len(p["closed_scope"]) for r, p in plans.items() if p["closed_scope"]} == {"CL16": 5, "CL17": 5}
    for r in ("CL16", "CL17"):
        for t in plans[r]["closed_scope"]:
            assert t["scope"].startswith("the tastytrade platform") and t["claim"].startswith("claim:")


# ---- 07 [6]: what it prints, and the grounding check on record --------------------------------------------------------

from tools.kgraph import rule_versions


def test_07_6_tie_prints_each_rule_versions_own_line_and_the_counts_beside_each_other(given, dirs, tied_copy, capsys):
    dst, first, _ = tied_copy
    rc = rule_ties.main(["tie", "--run", "run:0368", "--data", str(dirs["markets-data"]),
                         "--platform", str(dirs["paper-trading-platform"]), "--graph-dir", str(dst)])
    out = capsys.readouterr().out
    assert rc == 0
    lines = [l for l in out.splitlines() if l.startswith(RV)]
    assert len(lines) == 30 and [l.split(":", 3)[2] for l in lines] == sorted(l.split(":", 3)[2] for l in lines)
    for l in lines:
        if "CX" in l.split("@")[0]:
            assert l.endswith("no tie: " + rule_ties.NOT_READ), l
        else:
            assert " ties " in l and "outside every section" in l and "not found" in l and "set aside" in l, l
    summary = json.loads(out[out.index("{"):])
    assert summary["rule_versions"] == 30 and summary["with_ties"] == 17 and summary["without_ties"] == 13
    assert summary["without_ties_by_reason"] == {rule_ties.NOT_READ: 13}
    assert summary["ties"] == sum(len(p["tied"]) for p in first["plans"])
    assert summary["written"] == {"new": 0, "revised": 0, "unchanged": summary["ties"]}       # the copy was tied before
    assert summary["not_found"] == 0 and summary["set_aside_closed_scope"] == 10
    assert set(summary) >= {"rule_versions", "with_ties", "without_ties", "ties", "written", "not_found", "outside_every_section_total"}


CLAUDE_DIR = "tasks/family-research-20261022/research-union-current/strategy-20261123-claude"


@pytest.fixture(scope="module")
def dirs_at(dirs, tmp_path_factory):
    """`dirs` with markets-data standing for the documents AT GRAPH_AT, not the working tree: grounding reads the file as
    it stands now, so the check names the commit its two documents are read at (94d4f788: the graph's own commit)."""
    if os.environ.get("RULE_TIES_GRAPH"):
        return dirs                                   # the override names a scratch graph, with no commit to read at
    work = tmp_path_factory.mktemp("docsat")
    arc = subprocess.run(["git", "-C", str(dirs["markets-data"]), "archive", GRAPH_AT, CLAUDE_DIR],
                         capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(work)], input=arc.stdout, check=True)
    return {**dirs, "markets-data": work}


def test_07_6_the_grounding_check_gives_the_two_counts_of_the_own_platform_apart_from_the_old_runner(dirs, dirs_at, tied_copy):
    dst, _, _ = tied_copy
    store = GraphStore(dirs["markets-data"], graph_dir=dst)
    out = rule_versions.check(store, dirs_at, "run:0368", "run:0368", record=False)
    own, old = out["own_platform"], out["old_runner"]
    assert own["checked"] == 30 and old["checked"] == 30 == out["checked"] - own["checked"]
    assert own["need_evidence"] + own["have_a_path"] == own["checked"]
    assert old["need_evidence"] + old["have_a_path"] == old["checked"]
    assert own["need_evidence"] + old["need_evidence"] == out["need_evidence"]
    assert old["need_evidence"] == 30 and old["have_a_path"] == 0                  # the old runner's 30 stay asking
    # The existing grounding check, unchanged, reads a rule version as asking when ANY claim it rests on itself lacks a
    # path (a claim of the document marked as a reading, an inference; or one whose words are no longer in the file
    # the checkout holds). Every claim of the sections is tied, so those rule versions ask still. The 13 CX ask for
    # want of a tie; the 17 CL have claims, and of them these seven still ask for the reason named.
    asking = {e["rule_version"].split(":")[2].split("@")[0]: e["reason"] for e in out["each"]
              if e["decision"] == "revise" and e["rule_version"].startswith(RV)}
    assert sorted(r for r in asking if r.startswith("CX")) == [f"CX{n:02d}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14)]
    assert sorted(r for r in asking if r.startswith("CL")) == ["CL01", "CL02", "CL06", "CL13", "CL14", "CL16", "CL17"]
    assert all("which itself lacks a path" in asking[r] for r in asking if r.startswith("CL"))
    assert own["need_evidence"] == 20 and own["have_a_path"] == 10


# ---- 08 [1]: cited-claims: the claims of the graph that stand in the cited lines of a claim file -------------------------

COND4 = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/claims-20261124/decider_v1/"
         "condition-4.json")
COND4_AT = "297dc0f5"        # the markets-data commit this check reads the first decider's divergence claim file at


@pytest.fixture(scope="module")
def cond4(dirs, tmp_path_factory):
    r = subprocess.run(["git", "-C", str(dirs["markets-data"]), "show", f"{COND4_AT}:{COND4}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"markets-data commit {COND4_AT} (condition-4.json) is not in the checkout: {r.stderr.decode()[:100]}")
    f = tmp_path_factory.mktemp("c4") / "condition-4.json"
    f.write_bytes(r.stdout)
    return f


def test_08_1_cited_claims_gives_the_ids_whose_quote_stands_in_the_cited_lines_at_the_cited_commit(given, dirs, cond4):
    out = rule_ties.cited_claims(given, dirs, cond4)
    assert [(g["line_start"], g["line_end"], g["commit"]) for g in out] == [(381, 382, "b134dc4"), (386, 386, "b134dc4")]
    lines = rule_ties.document_lines(dirs, "Markets", "b134dc4", "CLAUDE.md")
    assert [[c["claim"] for c in g["claims"]] for g in out] == [["claim:846735cb6005", "claim:ad245738bc92"],
                                                                 ["claim:a7602c88940d"]]      # in order of id
    for g in out:
        for c in g["claims"]:
            a, b = c["lines"]
            assert g["line_start"] <= a <= b <= g["line_end"]                       # its lines, at the cited commit
            assert _stands_in(given.node(c["claim"])["attrs"]["quote"], lines[a - 1:b])
            assert c["how"] == "its quote stands inside the cited lines"
    # the registered claims whose quote stands there are set aside with their reason, and the claim file's own claim
    # is named as itself (a claim does not rest on its own earlier revision)
    aside = {s["claim"]: s["reason"] for s in out[0]["set_aside"]}
    assert set(aside) == {"claim:reg-0a407e8e67f2", "claim:reg-3359f1f1bb0f"}
    assert "this claim file's own claim" in aside["claim:reg-0a407e8e67f2"]
    assert "registered claim" in aside["claim:reg-3359f1f1bb0f"]
    assert out[1]["set_aside"] == []


def test_08_1_a_claim_that_holds_the_cited_quote_is_found_though_the_cited_lines_do_not_hold_it(given, dirs, cond4, tmp_path):
    # change: the real condition-4.json with ONLY its first cited ground changed: line_start/line_end 381-382 -> 100-101
    # (lines that hold none of it) and the quote -> the first six words of the real claim claim:846735cb6005's quote
    # ("~65% reversal, temporally stable, consistent 6/7 cells."); nothing else of the file is changed
    d = json.loads(cond4.read_text())
    g = d["rests_on"][0]
    g["line_start"], g["line_end"], g["quote"] = 100, 101, "65% reversal, temporally stable, consistent 6"
    f = tmp_path / "changed.json"
    f.write_text(json.dumps(d))
    out = rule_ties.cited_claims(given, dirs, f)
    hold = [c for c in out[0]["claims"] if c["claim"] == "claim:846735cb6005"]
    assert len(hold) == 1 and hold[0]["how"] == "its quote holds the cited quote"
    assert all(c["how"] in ("its quote holds the cited quote", "its quote stands inside the cited lines")
               for c in out[0]["claims"])


def test_08_1_the_command_prints_each_cited_ground_with_its_ids_and_lines(dirs, cond4, capsys):
    rc = rule_ties.main(["cited-claims", "--claim-file", str(cond4), "--data", str(dirs["markets-data"]),
                         "--graph-dir", GIVEN])
    out = capsys.readouterr().out
    assert rc == 0 and out.count("cited ground rests_on[") == 2
    assert "claim:846735cb6005: lines 382-382" in out and "claim:a7602c88940d: lines 386-386" in out
    assert "set aside claim:reg-0a407e8e67f2: this claim file's own claim" in out and "counts: claims 2, set aside 2" in out


# ---- 08 [2]: the revised claim file: the first file with the claim grounds added to rests_on, nothing else -----------------

import difflib


def test_08_2_the_revised_file_differs_from_the_first_only_in_the_added_claim_grounds(given, dirs, cond4, tmp_path):
    out = tmp_path / "condition-4.json"
    rc = rule_ties.main(["cited-claims", "--claim-file", str(cond4), "--write-revised", str(out),
                         "--data", str(dirs["markets-data"]), "--graph-dir", GIVEN])
    assert rc == 0 and out.exists()
    old, new = json.loads(cond4.read_text()), json.loads(out.read_text())
    added = [{"kind": "claim", "id": i} for i in ("claim:846735cb6005", "claim:ad245738bc92", "claim:a7602c88940d")]
    assert {k: v for k, v in new.items() if k != "rests_on"} == {k: v for k, v in old.items() if k != "rests_on"}
    assert new["rests_on"][:len(old["rests_on"])] == old["rests_on"]            # the cited and rule grounds stay, in order
    assert new["rests_on"][len(old["rests_on"]):] == added
    assert len(old["rests_on"]) == 9 and sum(g["kind"] == "cited" for g in new["rests_on"]) == 2
    assert new["falsifiers"] == old["falsifiers"]      # the falsifiers stay
    # as text: no line of the first file is removed or changed; the second only has lines added (a comma line after the
    # last old ground, and the three grounds)
    diff = [l for l in difflib.unified_diff(cond4.read_text().splitlines(), out.read_text().splitlines(), lineterm="", n=0)
            if l[:1] in "+-" and l[:3] not in ("+++", "---")]
    assert [l for l in diff if l[0] == "-"] == []
    assert [l[1:] for l in diff] == ["  },"] + ["  {", '   "kind": "claim",', '   "id": "claim:846735cb6005"', "  },"] + \
        ["  {", '   "kind": "claim",', '   "id": "claim:ad245738bc92"', "  },"] + \
        ["  {", '   "kind": "claim",', '   "id": "claim:a7602c88940d"']
    assert out.read_text().endswith("\n") and rule_ties.revised_text(old, added) == out.read_text()


def test_08_2_a_file_the_command_writes_to_the_place_of_its_input_is_refused(given, dirs, cond4):
    rc = rule_ties.main(["cited-claims", "--claim-file", str(cond4), "--write-revised", str(cond4),
                         "--data", str(dirs["markets-data"]), "--graph-dir", GIVEN])
    assert rc == 2 and json.loads(cond4.read_text())["rests_on"][-1]["kind"] == "rule"      # the first is kept as it is


# ---- 08 [3]: register takes the revised file as revision 2; what grounding then shows -----------------------------------

from tools.kgraph import defend, grounding

CID = "claim:reg-0a407e8e67f2"


@pytest.fixture(scope="module")
def registered(given, dirs, cond4, tmp_path_factory):
    work = tmp_path_factory.mktemp("reg")
    revised = work / "condition-4.json"
    assert rule_ties.main(["cited-claims", "--claim-file", str(cond4), "--write-revised", str(revised),
                           "--data", str(dirs["markets-data"]), "--graph-dir", GIVEN]) == 0
    dst = work / "graph"
    shutil.copytree(GIVEN, dst)
    before = GraphStore(dirs["markets-data"], graph_dir=dst)
    assert before.node(CID)["rev"] == 1
    paths_before = grounding.check_node(before, CID, dirs)["supporting_paths"]
    out = defend.register(before, revised, "run:0119", dirs)                 # run:0119 first registered the claim
    after = GraphStore(dirs["markets-data"], graph_dir=dst)
    return dst, out, after, paths_before


def test_08_3_register_takes_the_revised_file_as_revision_2_with_the_claim_grounds_named(registered):
    dst, out, after, _ = registered
    assert out["claim"] == CID and out["revised"] == 1
    n = after.node(CID)
    assert n["rev"] == 2 and len(after.history(CID)) == 2
    assert [g["id"] for g in n["attrs"]["rests_on"] if g["kind"] == "claim"] == \
        ["claim:846735cb6005", "claim:ad245738bc92", "claim:a7602c88940d"]
    ties = {e["dst"] for e in after.edges("DERIVED_FROM") if e["src"] == CID and (after.node(e["dst"]) or {}).get("type") == "Claim"}
    assert ties == {"claim:846735cb6005", "claim:ad245738bc92", "claim:a7602c88940d"}
    assert after.history(CID)[0]["attrs"]["hypothesis"] == n["attrs"]["hypothesis"]       # revision 1 is kept, same words


def test_08_3_grounding_a_claim_that_is_not_an_inference_does_not_walk_its_derived_from_ties(scratch, tmp_path):
    # Put back after 8b2f66b deleted the whole check (it stood on the claim line that names [figure deleted]). Now it stands
    # on claims of the real graph at markets-data 7a076b93 that are not inferences and whose quotes stand in CLAUDE.md.
    store, d, graph = scratch
    dst = tmp_path / "graph"
    shutil.copytree(graph, dst)
    s = GraphStore(d["markets-data"], graph_dir=dst)
    subject, ground = "claim:a7602c88940d", "claim:846735cb6005"
    for cid in (subject, ground):
        assert s.node(cid)["attrs"]["inference"] is False                        # claims that are not inferences
    before = grounding.check_claim(s, subject, d)
    assert before["decision"] is None and before["supporting_paths"]  # a path is shown: the SUPPORTS link from CLAUDE.md
    s.write(edges=[sources.link("DERIVED_FROM", subject, ground, what="a tie added by the check, in its own copy")],
            written_by="code:tests.agent_program.test_rule_ties")
    after_store = GraphStore(d["markets-data"], graph_dir=dst)
    assert any(e["src"] == subject and e["dst"] == ground for e in after_store.edges("DERIVED_FROM"))   # the new tie is in the graph
    after = grounding.check_claim(after_store, subject, d)
    assert after["decision"] is None and after["supporting_paths"]
    # What grounding does NOT do (characterised, so that it trips the day grounding follows a claim's DERIVED_FROM to
    # claims for a claim that is not an inference): the path it shows is the one it showed before, the SUPPORTS link from
    # CLAUDE.md; the new tie is in the graph but is not walked for a non-inference claim.
    assert after["supporting_paths"] == before["supporting_paths"]

# ---- review points ---------------------------------------------------------------------------------------------------

def test_07_5_a_claim_standing_in_two_sections_that_name_the_rule_carries_every_section_on_its_edge(given, dirs, tied_copy):
    dst, first, _ = tied_copy
    store = GraphStore(dirs["markets-data"], graph_dir=dst)
    two = [(p["rv"], t) for p in first["plans"] for t in p["tied"] if t["also_in_sections"]]
    assert [rv for rv, _ in two] == ["rulever:platform:CL09@1757145fa7"]               # the real record: one such claim
    heads = {s["line"]: s["heading"] for s in first["plans"][8]["sections"]}
    for rv, t in two:
        e = next(e for e in store.edges("DERIVED_FROM") if e["src"] == rv and e["dst"] == t["claim"])
        assert e["attrs"]["also_in_sections"] == [{"line": 206, "heading": heads[206]}] and e["attrs"]["heading_line"] == 103
    one = next(e for e in store.edges("DERIVED_FROM") if e["src"].startswith(RV + "CL01") and e["dst"].startswith("claim:"))
    assert one["attrs"]["also_in_sections"] == []


def test_07_6_the_asks_follow_the_document_as_it_stands_one_changed_word_makes_a_version_ask(dirs, dirs_at, tied_copy, tmp_path):
    dst, first, _ = tied_copy
    store = GraphStore(dirs["markets-data"], graph_dir=dst)
    plan = next(p for p in first["plans"] if p["rule"] == "CL15")
    t = plan["tied"][0]
    # change: a COPY of the two documents at 94d4f788 (never the working tree) in which ONE word, the first word of the
    # quote of CL15's first tied claim, is replaced by XQZ on the line the quote starts on; nothing else is changed
    arc = subprocess.run(["git", "-C", str(dirs["markets-data"]), "archive", GRAPH_AT, CLAUDE_DIR], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=arc.stdout, check=True)
    f = tmp_path / EVIDENCE_CL
    lines = f.read_text().splitlines(keepends=True)
    word = _toks(store.node(t["claim"])["attrs"]["quote"])[0]
    n = extract.locate_quote(store.node(t["claim"])["attrs"]["quote"], [l.rstrip("\n") for l in lines], 1, len(lines))[0] - 1
    # (the line is looked for again in the document as it stands at 94d4f788: the rule's commit 46199c5f numbers it differently)
    lines[n] = _re.sub(rf"\b{_re.escape(word)}\b", "XQZ", lines[n], count=1)
    f.write_text("".join(lines))
    out = rule_versions.check(store, {**dirs, "markets-data": tmp_path}, "run:0368", "run:0368", record=False)
    base = rule_versions.check(store, dirs_at, "run:0368", "run:0368", record=False)
    ask = lambda o: {e["rule_version"] for e in o["each"] if e["decision"] == "revise"}
    new = ask(out) - ask(base)
    assert base["own_platform"]["need_evidence"] == 20 and RV + "CL15@1757145fa7" in new
    # every version that newly asks has a tied claim whose quote stands on the changed line
    plain = [l.rstrip("\n") for l in (dirs_at["markets-data"] / EVIDENCE_CL).read_text().splitlines(keepends=True)]
    on_line = {p["rv"] for p in first["plans"] for x in p["tied"]
               if (w := extract.locate_quote(store.node(x["claim"])["attrs"]["quote"], plain, n + 1, n + 1))}
    assert new <= on_line and out["own_platform"]["need_evidence"] == 20 + len(new)


# ---- the page beside the document (Greg, 2026-11-29, D1): where the page a rule version points at names no rule in a ---
# ---- heading, the VERSIONS.md beside it at the same commit is used ----------------------------------------------------
# These read the REAL record: the graph of markets-data commit 7a076b93 (the real write of ticket 07, which adds the three
# reads of Codex and the 591 ties). Where the commit is not in the markets-data checkout the checks SKIP, saying so.

SCRATCH_AT = "7a076b93"
SCRATCH_ROOT = Path(os.environ.get("MARKETS_DATA") or "/home/user/markets-data")
PLATFORM = Path(os.environ.get("RULE_TIES_PLATFORM") or "/home/user/paper-trading-platform")
VERSIONS_CX = "tasks/family-research-20261022/research-union-current/strategy-20261123-codex/VERSIONS.md"
CX_COMMIT = "ad10921479e49678dd228b0f6b144dca3e610a0d"


@pytest.fixture(scope="module")
def scratch(tmp_path_factory):
    if subprocess.run(["git", "-C", str(SCRATCH_ROOT), "cat-file", "-e", SCRATCH_AT + "^{commit}"],
                      capture_output=True).returncode != 0:
        pytest.skip(f"SKIPPED, NOT PASSED: markets-data commit {SCRATCH_AT} (the real write of ticket 07) is not in {SCRATCH_ROOT}")
    if not PLATFORM.exists():
        pytest.skip(f"SKIPPED, NOT PASSED: no paper-trading-platform checkout at {PLATFORM}")
    work = tmp_path_factory.mktemp("scratchgraph")
    arc = subprocess.run(["git", "-C", str(SCRATCH_ROOT), "archive", SCRATCH_AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(work)], input=arc.stdout, check=True)
    d = extract.repo_dirs(SCRATCH_ROOT, None, str(PLATFORM))
    return GraphStore(d["markets-data"], graph_dir=work / "graph"), d, work / "graph"


@pytest.fixture(scope="module")
def cx_commit():
    """The markets-data commit the Codex rule versions' page was read at. A commit that is not in the checkout is a SKIP THAT SAYS SO, never a
    failure and never a pass (the checkout holds no such commit: `git cat-file -e` fails)."""
    if subprocess.run(["git", "-C", str(SCRATCH_ROOT), "cat-file", "-e", CX_COMMIT + "^{commit}"], capture_output=True).returncode != 0:
        pytest.skip(f"SKIPPED, NOT PASSED: markets-data commit {CX_COMMIT} (the Codex strategy page, VERSIONS.md) is not in {SCRATCH_ROOT}")
    return CX_COMMIT


def _whole_word(rule, text):
    return _re.search(rf"(?<![A-Za-z0-9_]){rule}(?![A-Za-z0-9_])", text) is not None


def test_page_beside_each_cx_version_is_tied_to_the_claims_of_its_own_sections_of_versions_md(cx_commit, scratch):
    store, d, _ = scratch
    lines = rule_ties.document_lines(d, "markets-data", CX_COMMIT, VERSIONS_CX)
    cx = [e for e in _platform_versions(store) if e["attrs"]["rule"].startswith("CX")]
    assert len(cx) == 13
    for rv in cx:
        p = rule_ties.plan_version(store, d, rv["id"])
        rule = rv["attrs"]["rule"]
        assert p["document"]["path"] == EVIDENCE_CX                       # what the rule points at is not changed
        assert p["through"]["path"] == VERSIONS_CX and p["through"]["commit"] == CX_COMMIT
        assert p["reason"] is None and p["tied"], rule
        assert p["sections"] and all(_whole_word(rule, s["heading"]) for s in p["sections"])
        assert p["source"] == "src:markets-data:" + VERSIONS_CX
        for t in p["tied"]:
            c = store.node(t["claim"])["attrs"]
            assert c["source"] == p["source"]
            assert any(_stands_in(c["quote"], lines[s["line"] - 1:s["end"]]) for s in p["sections"])


def test_page_beside_a_version_whose_document_names_the_rule_is_tied_as_before_and_names_no_page(scratch):
    store, d, _ = scratch
    for rv in _platform_versions(store):
        if rv["attrs"]["rule"].startswith("CL"):
            assert rule_ties.plan_version(store, d, rv["id"])["through"] is None


def test_page_beside_the_tie_says_in_its_own_fields_the_document_and_the_page_it_was_tied_through(cx_commit, scratch, tmp_path):
    store, d, graph = scratch
    dst = tmp_path / "graph"
    shutil.copytree(graph, dst)
    s = GraphStore(d["markets-data"], graph_dir=dst)
    res = rule_ties.tie(s, d, "run:0368", "code:tools.kgraph.rule_ties@test")
    edges = {(e["src"], e["dst"]): e["attrs"] for e in GraphStore(d["markets-data"], graph_dir=dst).edges("DERIVED_FROM")}
    n = 0
    for p in res["plans"]:
        for t in p["tied"]:
            a = edges[(p["rv"], t["claim"])]
            if p["rule"].startswith("CX"):
                n += 1
                assert a["points_at"] == "src:markets-data:" + EVIDENCE_CX
                assert a["tied_through"] == "src:markets-data:" + VERSIONS_CX and a["document"] == a["tied_through"]
                assert "VERSIONS.md" in a["tied_through_words"] and "EVIDENCE.md" in a["tied_through_words"]
            else:
                assert "points_at" not in a and "tied_through" not in a
    assert n > 0


def test_page_beside_no_page_in_the_folder_at_the_commit_is_no_page_and_no_heading_in_it_is_no_tie(cx_commit, scratch):
    store, d, _ = scratch
    # change: the document asked about is a folder that holds no VERSIONS.md at the commit; nothing else is changed
    assert rule_ties.page_beside(d, {"repo": "markets-data", "commit": CX_COMMIT, "path": "nothing-here/EVIDENCE.md"}) is None
    page = rule_ties.page_beside(d, {"repo": "markets-data", "commit": CX_COMMIT, "path": EVIDENCE_CX})
    assert page[0] == VERSIONS_CX and rule_ties.sections(page[1], "CX99") == []     # a rule the page has no heading for


# ---- the command run by the main session: --session in place of --run (reviewer 426, point 7) -------------------------

SESSION = "session_017eY1WQLVjVycxk3Y7SBxSZ"


def _tie_cli(dirs, graph, *who):
    return rule_ties.main(["tie", *who, "--data", str(dirs["markets-data"]),
                           "--platform", str(dirs["paper-trading-platform"]), "--graph-dir", str(graph)])


def test_session_the_tie_carries_made_by_the_main_session_and_no_run_and_the_writer_stays_the_codes_stamp(given, dirs, tmp_path, capsys):
    dst = tmp_path / "graph"
    shutil.copytree(GIVEN, dst)
    assert _tie_cli(dirs, dst, "--session", SESSION) == 0
    capsys.readouterr()
    ties = [e for e in GraphStore(dirs["markets-data"], graph_dir=dst).edges("DERIVED_FROM")
            if e["src"].startswith(RV) and e["id"].startswith("e:") and e["attrs"].get("what", "").startswith("the claim's quote stands")]
    assert len(ties) == 503
    for e in ties:
        assert e["attrs"]["made_by"] == f"the main session, {SESSION}" and "run" not in e["attrs"]
        assert e["written_by"].startswith("code:tools.kgraph.rule_ties@")


def test_session_run_stays_for_an_agent_run_and_exactly_one_of_the_two_is_required(given, dirs, tmp_path, capsys):
    dst = tmp_path / "graph"
    shutil.copytree(GIVEN, dst)
    for who in ((), ("--run", "run:0430", "--session", SESSION)):
        with pytest.raises(SystemExit) as x:
            _tie_cli(dirs, dst, *who)
        assert x.value.code == 2
    assert _tie_cli(dirs, dst, "--run", "run:0430") == 0
    capsys.readouterr()
    ties = [e for e in GraphStore(dirs["markets-data"], graph_dir=dst).edges("DERIVED_FROM")
            if e["attrs"].get("what", "").startswith("the claim's quote stands")]
    assert len(ties) == 503 and all(e["attrs"]["run"] == "run:0430" and "made_by" not in e["attrs"] for e in ties)


# ---- what the real graph at 7a076b93 gives with the rule ------------------------------------------------------------------
# The graph of that commit already holds all 591 ties (503 of the seventeen CL versions and 88 of the thirteen CX ones), so
# a tie run on a copy of it finds every one unchanged and writes nothing new. (The split 503 unchanged / 88 new was the state of
# a scratch copy that was never pushed; the real write made both sets at once.)

CX_TIES_ON_SCRATCH = {"CX01": 7, "CX02": 6, "CX03": 7, "CX04": 6, "CX05": 8, "CX06": 7, "CX07": 8, "CX08": 7,
                      "CX10": 6, "CX11": 7, "CX12": 7, "CX13": 6, "CX14": 6}


def test_real_before_7a076b93_the_rule_makes_503_ties_new_from_none_and_the_thirteen_cx_versions_have_none_yet(tmp_path):
    # The commit used is 7a076b93^ (markets-data 214034f4): 7a076b93 is the only commit that ever wrote DERIVED_FROM ties of
    # the rule versions (0 such lines at its parent), and it wrote all 591 in ONE write, together with the three reads of Codex.
    # At the parent the Codex claims are not in the graph yet, so the thirteen CX versions cannot be tied there: 503 new, not 591.
    root = SCRATCH_ROOT
    if subprocess.run(["git", "-C", str(root), "cat-file", "-e", SCRATCH_AT + "^{commit}"], capture_output=True).returncode != 0:
        pytest.skip(f"SKIPPED, NOT PASSED: markets-data commit {SCRATCH_AT} (and so its parent) is not in {root}")
    if not PLATFORM.exists():
        pytest.skip(f"SKIPPED, NOT PASSED: no paper-trading-platform checkout at {PLATFORM}")
    arc = subprocess.run(["git", "-C", str(root), "archive", SCRATCH_AT + "^", "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=arc.stdout, check=True)
    d = extract.repo_dirs(root, None, str(PLATFORM))
    first = rule_ties.tie(GraphStore(d["markets-data"], graph_dir=tmp_path / "graph"), d, None,
                          "code:tools.kgraph.rule_ties@test", session="session_017eY1WQLVjVycxk3Y7SBxSZ")
    s = rule_ties.summary(first)
    assert (s["rule_versions"], s["with_ties"], s["without_ties"], s["ties"]) == (30, 17, 13, 503)
    assert s["written"] == {"new": 503, "revised": 0, "unchanged": 0} and s["not_found"] == 0
    assert s["without_ties_by_reason"] == {"the document it points at is not read into claims": 13}
    got = {p["rule"]: len(p["tied"]) for p in first["plans"]}
    assert {r: n for r, n in got.items() if r.startswith("CL")} == CL_TIES_ON_REAL
    assert {r: n for r, n in got.items() if r.startswith("CX")} == dict.fromkeys(CX_TIES_ON_SCRATCH, 0)


def test_real_7a076b93_a_tie_run_on_the_graph_finds_all_thirty_with_591_ties_each_unchanged_and_a_second_run_writes_nothing(cx_commit, scratch, tmp_path):
    _, d, graph = scratch
    dst = tmp_path / "graph"
    shutil.copytree(graph, dst)
    first = rule_ties.tie(GraphStore(d["markets-data"], graph_dir=dst), d, None, "code:tools.kgraph.rule_ties@test", session="session_017eY1WQLVjVycxk3Y7SBxSZ")
    second = rule_ties.tie(GraphStore(d["markets-data"], graph_dir=dst), d, None, "code:tools.kgraph.rule_ties@test", session="session_017eY1WQLVjVycxk3Y7SBxSZ")
    s = rule_ties.summary(first)
    assert (s["rule_versions"], s["with_ties"], s["without_ties"], s["ties"]) == (30, 30, 0, 591)
    assert s["written"] == {"new": 0, "revised": 0, "unchanged": 591}
    assert rule_ties.summary(second)["written"] == {"new": 0, "revised": 0, "unchanged": 591}
    assert s["not_found"] == 0 and s["set_aside_closed_scope"] == 10
    got = {p["rule"]: len(p["tied"]) for p in first["plans"] if p["rule"].startswith("CX")}
    assert got == CX_TIES_ON_SCRATCH and sum(got.values()) == 88
    assert sum(len(p["tied"]) for p in first["plans"] if p["rule"].startswith("CL")) == 503
    for p in first["plans"]:                                  # CX09 and CX15 have no rule version: not among the 30
        assert p["rule"] not in ("CX09", "CX15")


# ---- the REAL record at markets-data 7a076b93: the real write of ticket 07 (rule `--session`, the page beside) -----------
# The graph of that commit is read from git into the check's own scratch folder (never written to). Not in the checkout:
# a SKIP that says so, never a pass. The pins on 94d4f788 above stand: that commit still says what it said.

REAL_WRITE_AT = "7a076b93"
SESSION_MADE = "the main session, session_017eY1WQLVjVycxk3Y7SBxSZ"
CL_TIES_ON_REAL = {"CL01": 57, "CL02": 57, "CL03": 26, "CL04": 26, "CL05": 43, "CL06": 12, "CL07": 41, "CL08": 41,
                   "CL09": 66, "CL10": 24, "CL11": 24, "CL12": 12, "CL13": 6, "CL14": 22, "CL15": 17, "CL16": 19, "CL17": 10}


@pytest.fixture(scope="module")
def real_write(tmp_path_factory):
    root = Path(os.environ.get("MARKETS_DATA") or "/home/user/markets-data")
    if subprocess.run(["git", "-C", str(root), "cat-file", "-e", REAL_WRITE_AT + "^{commit}"],
                      capture_output=True).returncode != 0:
        pytest.skip(f"SKIPPED, NOT PASSED: markets-data commit {REAL_WRITE_AT} (the real write of ticket 07) is not in {root}")
    work = tmp_path_factory.mktemp("realwrite")
    arc = subprocess.run(["git", "-C", str(root), "archive", REAL_WRITE_AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(work)], input=arc.stdout, check=True)
    return GraphStore(root, graph_dir=work / "graph"), root


def _real_ties(store):
    return [e for e in store.edges("DERIVED_FROM")
            if e["src"].startswith(RV) and e["attrs"].get("what", "").startswith("the claim's quote stands")]


def test_real_7a076b93_thirty_of_thirty_tie_591_ties_each_with_its_own_count(real_write):
    store, _ = real_write
    ties = _real_ties(store)
    per = {}
    for e in ties:
        rule = store.node(e["src"])["attrs"]["rule"]
        per[rule] = per.get(rule, 0) + 1
    assert len(_platform_versions(store)) == 30 and len(per) == 30 and len(ties) == 591
    assert {r: n for r, n in per.items() if r.startswith("CL")} == CL_TIES_ON_REAL and sum(CL_TIES_ON_REAL.values()) == 503
    assert {r: n for r, n in per.items() if r.startswith("CX")} == CX_TIES_ON_SCRATCH and sum(CX_TIES_ON_SCRATCH.values()) == 88


def test_real_7a076b93_every_tie_carries_made_by_the_main_session_and_no_run(real_write):
    store, _ = real_write
    ties = _real_ties(store)
    assert len(ties) == 591
    for e in ties:
        assert e["attrs"]["made_by"] == SESSION_MADE and "run" not in e["attrs"] and e["rev"] == 1
        assert e["written_by"].startswith("code:tools.kgraph.rule_ties@")


def test_real_7a076b93_a_cx_tie_names_the_document_it_points_at_and_the_page_it_was_tied_through(real_write):
    store, _ = real_write
    n = 0
    for e in _real_ties(store):
        a, rule = e["attrs"], store.node(e["src"])["attrs"]["rule"]
        if rule.startswith("CX"):
            n += 1
            assert a["points_at"] == "src:markets-data:" + EVIDENCE_CX
            assert a["tied_through"] == a["document"] == "src:markets-data:" + VERSIONS_CX
            assert a["rule_commit"] == CX_COMMIT and "VERSIONS.md" in a["tied_through_words"]
        else:
            assert "points_at" not in a and "tied_through" not in a
    assert n == 88
