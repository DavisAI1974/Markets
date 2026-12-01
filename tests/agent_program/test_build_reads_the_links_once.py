"""Ticket 20, G4 (builder run 910): one build of the graph's text reads the standing merges and the dispositions' links ONCE.

Seen on the running program: `resolve.canonical` called `_standing_merges`, which read every link of the graph, once for each of the 18,808
MENTIONS links (`context._reach`), and `verify.dispositions_of` read every EVALUATES link again for each claim. Real record: the graph of
markets-data at 9a224bdb into a scratch copy. The old rules are written out here as they were (the oracle), and the answers of the new code
are laid against them for EVERY surface form and EVERY claim of the graph; the number of times the links are read is counted. (The text itself,
byte for byte, is compared on the whole graph by the two builds named in the hand-back, a task and no task.)"""

import subprocess

import pytest

from tools.kgraph import resolve, verify
from tools.kgraph.store import GraphStore

from .realrecords import data_root

CLEAN = "9a224bdb"


@pytest.fixture(scope="module")
def graph(tmp_path_factory):
    d = tmp_path_factory.mktemp("g4")
    tar = subprocess.run(["git", "-C", str(data_root()), "archive", CLEAN, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {CLEAN} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return GraphStore(d, graph_dir=d / "graph")


def old_standing_merges(store):
    by = {}
    for e in store.edges("RESOLVED_TO"):
        by.setdefault(e["src"], []).append(e)
    for v in by.values():
        v.sort(key=lambda e: (e["written_at"], e["id"]))
    return by


def old_canonical(by, node_id):
    seen = set()
    while node_id in by and node_id not in seen:
        seen.add(node_id)
        node_id = by[node_id][0]["dst"]
    return node_id


def old_dispositions_of(store, ev, claim_id):
    return [e for e in (store.node(x["src"]) for x in ev if x["dst"] == claim_id) if e and e["attrs"].get("rubric") == verify.DISPOSITION_RUBRIC]


class Counting(GraphStore):
    def __init__(self, store):
        self.__dict__.update(store.__dict__)
        self.reads = []

    def edges(self, etype=None, *, withdrawn=False):
        self.reads.append(etype)
        return GraphStore.edges(self, etype, withdrawn=withdrawn)


def test_g4_every_canonical_name_and_every_claims_dispositions_are_as_before_and_the_links_are_read_once(graph):
    store = Counting(graph)
    names = sorted({e["dst"] for e in store.edges("MENTIONS")} | {e["src"] for e in store.edges("RESOLVED_TO")} | {e["dst"] for e in store.edges("RESOLVED_TO")})
    assert len(names) > 1000 and store.edges("RESOLVED_TO")                                    # the real graph holds many names and merges
    store.reads.clear()
    got = {n: resolve.canonical(store, n) for n in names}
    assert store.reads.count("RESOLVED_TO") == 1, store.reads.count("RESOLVED_TO")              # the merges are read once, not once for each name
    store.reads.clear()
    claims = [c["id"] for c in store.nodes("Claim")]
    disp = {c: verify.dispositions_of(store, c) for c in claims}
    assert store.reads.count("EVALUATES") <= 1, store.reads.count("EVALUATES")
    plain = GraphStore(graph.data_root, graph_dir=graph.dir)
    by = old_standing_merges(plain)                                                            # (the oracle reads the links once too: it is only the answer)
    assert got == {n: old_canonical(by, n) for n in names}                                     # every name, as the old rule gave it
    ev = plain.edges("EVALUATES")
    assert disp == {c: old_dispositions_of(plain, ev, c) for c in claims}                      # every claim, as the old rule gave it


def test_g4_a_write_puts_the_new_links_in_the_answers(graph, tmp_path):
    from tools.kgraph.sources import link
    import shutil
    g = tmp_path / "graph"
    shutil.copytree(graph.dir, g)
    store = GraphStore(graph.data_root, graph_dir=g)
    a, b = "entity:g4-check-a", "entity:g4-check-b"
    assert resolve.canonical(store, a) == a                                                   # read once: nothing merges it
    store.write(nodes=[{"id": a, "type": "Entity", "attrs": {"name": "g4 check a", "entity_kind": "surface"}},
                       {"id": b, "type": "Entity", "attrs": {"name": "g4 check b", "entity_kind": "component"}}],
                edges=[link("RESOLVED_TO", a, b, alias="g4 check a", rule="a check", evidence="a check", confidence="exact")], written_by="code:test+g4")
    assert resolve.canonical(store, a) == b                                                   # the write is seen: the memo is not stale
