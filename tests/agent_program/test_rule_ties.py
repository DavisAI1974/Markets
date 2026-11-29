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

from tools.kgraph import extract, rule_ties
from tools.kgraph.store import GraphStore

GIVEN = os.environ.get("RULE_TIES_GRAPH")
EVIDENCE_CL = "tasks/family-research-20261022/research-union-current/strategy-20261123-claude/EVIDENCE.md"
VERSIONS_CL = "tasks/family-research-20261022/research-union-current/strategy-20261123-claude/VERSIONS.md"
EVIDENCE_CX = "tasks/family-research-20261022/research-union-current/strategy-20261123-codex/EVIDENCE.md"
RV = "rulever:platform:"


def _need_graph():
    if not GIVEN or not (Path(GIVEN) / "nodes").is_dir():
        pytest.skip("RULE_TIES_GRAPH is not set (or has no nodes/): the real record these checks read is not named yet")


@pytest.fixture(scope="module")
def dirs():
    _need_graph()
    root = os.environ.get("MARKETS_DATA") or "/home/user/markets-data"
    d = extract.repo_dirs(Path(root), None, None)
    if "paper-trading-platform" not in d:
        pytest.skip("no paper-trading-platform checkout beside Markets")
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
