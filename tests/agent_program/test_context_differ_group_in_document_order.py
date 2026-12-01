"""Ticket 20, H11 (reviewer 911, context.py:234-239): a group of claims that differ ("these differ; both stand") is written at the place of its
FIRST member in the documents' own order, not before every document.

Real record: the graph of markets-data at 9a224bdb into a scratch copy. The real graph holds no CONTRADICTS link between two claims, so the
separated section writes one on the scratch copy: between a claim at place 1000 and a claim at place 5000 of the documents' own order
(`# change:` below). Everything else is the real graph."""

import re
import subprocess

import pytest

from tools.kgraph import context
from tools.kgraph.sources import link
from tools.kgraph.store import GraphStore

from .realrecords import data_root

CLEAN = "9a224bdb"


def test_h11_a_differ_group_stands_at_its_first_members_place_and_nothing_else_moves(tmp_path):
    r = subprocess.run(["git", "-C", str(data_root()), "archive", CLEAN, "graph"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {CLEAN} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=r.stdout, check=True)
    store = GraphStore(tmp_path, graph_dir=tmp_path / "graph")
    claims = {c["id"]: c for c in store.nodes("Claim")}

    def pos(cid):
        a = claims[cid]["attrs"]
        src = a.get("source") or ""
        return ((src.split(":", 2)[2] if src.count(":") >= 2 else (src or "no source")), a.get("line_start") or 0, cid)

    order = sorted(claims, key=pos)
    a, b = order[1000], order[5000]
    assert pos(a)[0] != pos(b)[0] or pos(a)[1] != pos(b)[1]
    plain = context.build(store, None, dirs=None)["text"].splitlines()
    # change: one CONTRADICTS link between the real claims a (place 1000) and b (place 5000), written on the scratch copy
    store.write([], [link("CONTRADICTS", b, a)], written_by="code:test+h11")
    lines = context.build(store, None, dirs=None)["text"].splitlines()
    cid_of = lambda l: ("claim:" + re.search(r"\[c:([\w-]+) \|", l).group(1)) if l.startswith("- ") and " [c:" in l else None
    head = lines.index("## these differ; both stand")
    before = [cid_of(l) for l in lines[:head] if cid_of(l)]
    assert before and all(pos(c) < pos(a) for c in before)                                    # only claims placed before its first member
    group = [cid_of(l) for l in lines[head + 1:head + 3]]
    assert group == [a, b]                                                                   # the pair, each whole, in the documents' own order
    after = [cid_of(l) for l in lines[head + 3:] if cid_of(l) and cid_of(l) not in (a, b)]
    assert after and all(pos(c) > pos(a) for c in after[:-0 or None])                         # every other claim after it is placed after its first member
    assert sorted(c for c in before + after) == sorted(c for c in (cid_of(l) for l in plain if cid_of(l)) if c not in (a, b))   # none moved out, none lost
