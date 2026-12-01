"""Ticket 20, G5 (builder run 910): there is no ranking in grounding.py's candidates, and context.py's words about calling a claim last are gone.

Real record: the graph of markets-data at 9a224bdb (the commit after the main session took every claim-over-claim link out), read into a
scratch copy. The candidates `check_text` lists for a sentence stand in the documents' own order (a source document, then its lines, then the
claim id, as context.py writes its text); none is set first for carrying more of the sentence's words, none is last for being tied to the
tastytrade platform, and none is left out of the list for a count (`top`)."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import grounding
from tools.kgraph.store import GraphStore

from .realrecords import data_root

CLEAN = "9a224bdb"
CONTEXT = Path(__file__).resolve().parents[2] / "tools" / "kgraph" / "context.py"


@pytest.fixture(scope="module")
def graph(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("g5")
    tar = subprocess.run(["git", "-C", str(root), "archive", CLEAN, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {CLEAN} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return GraphStore(d, graph_dir=d / "graph")


def position(store, cand):
    a = store.node(cand["claim"])["attrs"]
    src = a.get("source") or ""
    return (src.split(":", 2)[2] if src.count(":") >= 2 else (src or "no source"), a.get("line_start") or 0, cand["claim"])


def test_g5_the_candidates_stand_in_the_documents_own_order_not_by_how_many_of_the_sentences_words_they_carry(graph):
    claims = sorted(graph.nodes("Claim"), key=lambda c: c["id"])
    differs, seen = 0, 0
    for c in claims[:: max(1, len(claims) // 60)]:                      # every 176th real claim's own sentence (the graph holds 10,598)
        r = grounding.check_text(graph, c["attrs"]["text"], None)
        cands = r["supporting_candidates"]
        if len(cands) < 2:
            continue
        seen += 1
        assert [position(graph, x) for x in cands] == sorted(position(graph, x) for x in cands), c["id"]
        assert r["candidates_not_shown"] == 0                             # nothing is left out of the list for a count
        n = [len(x["words_carried"]) for x in cands]
        differs += n != sorted(n, reverse=True)                           # the old order (most words first) would have been another order
    assert seen >= 10 and differs >= 2, (seen, differs)                   # the real record holds many sentences where the two orders differ


def test_g5_a_candidate_tied_to_the_tastytrade_platform_is_not_put_last(graph):
    from tools.kgraph import platform_scope
    tied = platform_scope.members(graph)
    for cid in sorted(tied)[:60]:
        a = graph.node(cid)["attrs"]
        cands = grounding.check_text(graph, a["text"], None)["supporting_candidates"]
        if any(x["platform_issue"] for x in cands) and any(not x["platform_issue"] for x in cands):
            assert [position(graph, x) for x in cands] == sorted(position(graph, x) for x in cands)
            return
    pytest.skip("no sentence of the first 60 platform-tied claims has candidates of both kinds in this graph")


def test_g5_context_py_has_no_words_calling_a_claim_last():
    text = CONTEXT.read_text(encoding="utf-8")
    assert not re.search(r"called (a claim )?last|calls a claim last|claim last", text, re.I)
