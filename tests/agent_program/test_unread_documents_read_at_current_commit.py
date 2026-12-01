"""Ticket 28, H4 (reviewer 911, read_driver `unread_documents`): a document read at its CURRENT commit is still checked for the lines no claim
cites; each such range is offered, or listed with its reason (a stretch of blank lines, or of fewer than six words), never passed over.

Real record: markets-data 40467cc7, the graph at it and NEXT_SESSION_HANDOFF_20261124V.md, whose claims were read at the commit the file stands
at (148 lines; the lines claims cite are 22 of them), into a scratch copy."""

import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract, read_driver
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root, scratch_markets_data

COMMIT = "40467cc7"
DOC = f"{WORK}/NEXT_SESSION_HANDOFF_20261124V.md"


def test_h4_a_document_read_at_its_current_commit_offers_the_lines_no_claim_cites_and_lists_what_it_leaves_out(tmp_path):
    root = scratch_markets_data(tmp_path, COMMIT, (DOC,))
    tar = subprocess.run(["git", "-C", str(data_root()), "archive", COMMIT, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {COMMIT} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=tar.stdout, check=True)
    store = GraphStore(root, graph_dir=tmp_path / "graph")
    dirs = extract.repo_dirs(root, None, None)
    src = extract.source_node("markets-data", dirs["markets-data"], DOC)
    text = (dirs["markets-data"] / DOC).read_text(encoding="utf-8").splitlines()
    claims = [c for c in store.nodes("Claim") if c["attrs"].get("source") == src["id"]]
    assert claims and any(str(c["attrs"].get("source_commit", "")) == src["attrs"]["commit"] for c in claims)      # read at its current commit
    cited, _ = read_driver._located_lines(store, src["id"], src["attrs"]["commit"], text)
    un = read_driver.unread_documents(store, dirs)
    doc = next(d for d in un["documents"] if d["path"] == DOC)
    assert doc["state"].startswith("read, ")
    offered = {n for r in un["specs"] if DOC in r for n in range(*(lambda a, b: (a, b + 1))(*[int(x) for x in r.rsplit("#L", 1)[1].split("-L")]))}
    left = {n for l in doc["left_out"] for n in range(l["first"], l["last"] + 1)}
    uncited = set(range(1, len(text) + 1)) - cited
    assert offered and offered.isdisjoint(cited) and offered | left == uncited and not offered & left      # every uncited line offered or listed
    assert doc["lines"] == len(offered)
