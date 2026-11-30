"""Ticket 28, D1 to D3 (Greg, 2026-11-30: "Later date claims are fine for this ... Later date claims work for earlier days and earlier claims
work for later dates"): the consolidation brief's rule and what a pair carries, on the real graph of markets-data at G (94d8b942: the
claims of reads 478 to 482 and the 96 links their consolidation applied), read from git into a scratch copy. Nothing is written into
markets-data. Cases the real graph does not hold sit apart at the foot with their `# change:` line."""

import shutil
import subprocess

import pytest

from tools.kgraph import consolidate, resolve, schema
from tools.kgraph.store import GraphStore

from .realrecords import data_root

G = "94d8b942"


@pytest.fixture(scope="module")
def graph_src(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("g94")
    tar = subprocess.run(["git", "-C", str(root), "archive", G, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {G} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return root, d / "graph"


@pytest.fixture()
def scratch(graph_src, tmp_path):
    root, src = graph_src
    g = tmp_path / "graph"
    shutil.copytree(src, g, ignore=shutil.ignore_patterns("reads", "reviews", "evaluations", "MANIFEST.json"))
    return root, g, GraphStore(root, graph_dir=g)


def test_d3_a_pair_of_one_file_and_one_date_whose_other_claim_stands_at_the_higher_line_is_not_printed_as_later_over_earlier(scratch):
    _, _, store = scratch
    added, pairs = consolidate.candidates(store, "run:0481")
    assert len(pairs) == 559                                                    # nothing is dropped: the brief holds as many pairs as before
    lower = [p for p in pairs if p[3] == "lower"]
    assert len(lower) == 25 and not [p for p in pairs if p[3] == "same" and _inverted(store, p)]
    for p in lower:
        a, b = store.node(p[0])["attrs"], store.node(p[1])["attrs"]
        assert a["source"] == b["source"] and b["line_start"] > a["line_start"]


def _inverted(store, p):
    a, b = store.node(p[0])["attrs"], store.node(p[1])["attrs"]
    return a["source"] == b["source"] and b["line_start"] > a["line_start"]


def test_d3_the_brief_prints_those_pairs_in_their_own_section_and_its_head_says_which_and_why(scratch):
    _, _, store = scratch
    text, st = consolidate.brief(store, "run:0481")
    assert st["lower"] == 25 and st["pairs"] == 559
    assert "PAIRS OF ONE FILE AND ONE DATE WHERE THE READ'S CLAIM STANDS AT THE LOWER LINE" in text
    head = text.split("\n## ", 1)[0]
    assert "the higher line is the later" in head and "25 of one file" in head


def _earlier_and_later_claim(store):
    """Two real claims of the graph, the first dated before the second, not linked to each other."""
    dated = [(resolve._when(store, n, None)[0], n["id"]) for n in store.nodes("Claim")]
    dated = sorted(x for x in dated if x[0])
    linked = {(e["src"], e["dst"]) for e in store.edges("SUPERSEDES")}
    a, b = dated[0], dated[-1]
    assert a[0] < b[0] and (a[1], b[1]) not in linked and (b[1], a[1]) not in linked
    return a[1], b[1]


def test_d2_a_correction_may_carry_the_earlier_date_a_state_pair_may_not_and_the_link_records_the_kind(scratch):
    _, _, store = scratch
    early, late = _earlier_and_later_claim(store)                           # `early` is dated before `late`
    run = "run:0096"
    for kind in (None, "state"):
        with pytest.raises(schema.Refused, match="only a later claim"):
            resolve.supersede(store, early, late, "the early claim corrects the late one", run, None, kind=kind)
    with pytest.raises(schema.Refused, match="kind"):
        resolve.supersede(store, early, late, "x", run, None, kind="neither")
    edge = resolve.supersede(store, early, late, "the early claim corrects the late one", run, None, kind="correction")
    e = next(x for x in store.edges("SUPERSEDES") if x["id"] == edge)
    assert e["src"] == early and e["dst"] == late and e["attrs"]["kind"] == "correction"
    # the reverse of a standing link is still refused, whatever its kind
    with pytest.raises(schema.Refused, match="never both applied"):
        resolve.supersede(store, late, early, "the reverse", run, None, kind="correction")


def test_d2_a_state_pair_in_the_right_order_is_linked_with_its_kind_and_a_link_without_one_is_as_before(scratch):
    _, _, store = scratch
    early, late = _earlier_and_later_claim(store)
    edge = resolve.supersede(store, late, early, "the later statement overtakes the earlier", "run:0096", None, kind="state")
    assert next(x for x in store.edges("SUPERSEDES") if x["id"] == edge)["attrs"]["kind"] == "state"
