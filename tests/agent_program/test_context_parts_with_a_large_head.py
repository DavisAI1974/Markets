"""Ticket 20 (builder run 910): a text cut into parts is not cut into thousands of parts when its head is large.

The head of every part holds every registered claim and every open conflict WHOLE (the limits on them are lifted, 2026-12-01); it can be larger than the
part size by itself. The parts were cut to `part_bytes` minus the head: no room left, so one claim a part (over 1,100 parts of a text of 20,000 claims, the
head worked out afresh for each: more than 40 minutes for one build). A part now holds `part_bytes` bytes of claims after its head, and the head is worked
out once for the build. Real record: the graph of markets-data at 40467cc7 (102 registered claims), into a scratch copy, built with the default part size."""

import re
import subprocess

import pytest

from tools.kgraph import context
from tools.kgraph.store import GraphStore

from .realrecords import data_root

AT = "40467cc7"


def test_the_default_parts_hold_part_bytes_of_claims_each_every_claim_once_and_the_same_head(tmp_path):
    r = subprocess.run(["git", "-C", str(data_root()), "archive", AT, "graph"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {AT} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=r.stdout, check=True)
    store = GraphStore(tmp_path, graph_dir=tmp_path / "graph")
    out = context.build(store, None, dirs=None)
    parts, whole = out["parts"], out["text"]
    # about one part for each part_bytes of text, not one claim a part (the size of a claim counts its document's heading, so a part holds somewhat less than part_bytes: up to twice the parts)
    assert 1 < len(parts) <= 2 * (len(whole.encode()) // context.PART_BYTES) + 2, len(parts)
    ids = [m for p in parts for m in re.findall(r"^- .*? \[c:([\w-]+) \|", p, re.M)]
    assert len(ids) == len(set(ids)) and set(ids) == {m for m in re.findall(r"^- .*? \[c:([\w-]+) \|", whole, re.M)}      # every claim is in exactly one part
    head = lambda p: [l for l in p.split("## ", 1)[0].splitlines() if not l.startswith("No token budget applies")]
    assert all(head(p) == head(parts[0]) for p in parts)                                          # the same head in every part
