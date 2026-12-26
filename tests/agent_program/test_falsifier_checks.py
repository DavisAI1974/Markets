"""Tickets 05 and 11: the checks after a trial for the second decider's registered falsifiers.

Real records only: the graph and the trial's kept files are read from git at markets-data 532abd56; writes go to a scratch folder.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess

import pytest

from tools.decider import falsifier_checks as fc
from tools.kgraph import defend, research_home, verify
from tools.kgraph.store import GraphStore

from .realrecords import data_root, graph_at_commit

COMMIT = "532abd56"
RUN = "run:0382"


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("fc")
    g = graph_at_commit(root, d, COMMIT)
    res = fc.run_all(root, g, COMMIT, RUN, "the check file", d / "scratch", d / "handover", True)
    return dict(root=root, graph=g, res=res, d=d)


def test_every_registered_falsifier_has_its_check_line_in_three_plain_fields(done):
    s = GraphStore(done["root"], graph_dir=done["graph"])
    claims = fc.claims_of(s)
    assert len(claims) == 16
    n = 0
    for cid in claims:
        want = [f["observation"] for f in s.node(cid)["attrs"]["falsifiers"]]
        ev = verify.checks_of(s, cid)
        assert sorted(e["attrs"]["falsifier"] for e in ev) == sorted(want)
        for e in ev:
            a = e["attrs"]
            assert a["reviewer"] == RUN
            assert a["what_was_checked"] and a["what_was_observed"] and a["what_remains_open"]
            assert a["observations"] and all(o["seen"] in (True, False) for o in a["observations"])
            n += 1
    assert n == sum(len(s.node(c)['attrs']['falsifiers']) for c in claims) == 23


def test_inputs_are_hashed_from_the_kept_files_at_the_commit(done):
    s = GraphStore(done["root"], graph_dir=done["graph"])
    e = verify.checks_of(s, fc.claims_of(s)[0])[0]["attrs"]
    assert {i["path"].rsplit("/", 1)[1] for i in e["inputs"]} == set(fc.FILES)
    for i in e["inputs"]:
        raw = subprocess.run(["git", "-C", str(done["root"]), "show", f"{i['commit']}:{i['path']}"], capture_output=True).stdout
        assert i["sha256"] == hashlib.sha256(raw).hexdigest()


def test_event_falsifiers_have_one_line_for_each_of_the_217_instants(done):
    s = GraphStore(done["root"], graph_dir=done["graph"])
    c4 = next(c for c in fc.claims_of(s) if s.node(c)["attrs"]["claim_key"] == "decider_v2/condition-4")
    first = next(e for e in verify.checks_of(s, c4) if e["attrs"]["falsifier_index"] == 0)["attrs"]
    assert len(first["observations"]) == 217 and len({o["event"] for o in first["observations"]}) == 217
    third = next(e for e in verify.checks_of(s, c4) if e["attrs"]["falsifier_index"] == 2)["attrs"]
    assert len(third["observations"]) == 1 and "missing" in third["observations"][0]["event"]


def test_a_second_write_adds_nothing_to_release(done):
    s = GraphStore(done["root"], graph_dir=done["graph"])
    c = fc.claims_of(s)[0]
    from tools.kgraph import outcome
    assert len(outcome.releases_of(s, c)) == 1


def test_the_inputs_are_marked_by_what_each_file_is():
    assert fc.OUTCOME == {"signals.jsonl.gz": False, "events.jsonl.gz": True, "afterwards.jsonl.gz": True}


def test_the_reviewer_and_the_maker_are_named_where_the_check_has_a_place_for_each(done):
    s = GraphStore(done["root"], graph_dir=done["graph"])
    a = verify.checks_of(s, fc.claims_of(s)[0])[0]["attrs"]
    assert a["reviewer"] == RUN and "made by the check file" in a["method"]


# --- the one separated section: a case the real record does not hold ---------------------------------------------------------
# change: the real instants of run 9c738b13 are read as they are, and in ONE instant (the first skip tagged [divergence-at-tick])
# the 20-second line is set to 0, so the falsifier of condition-4 is present there; nothing else is changed. The kept files hold
# no instant where a falsifier is present.
def test_an_instant_where_the_falsifier_is_present_still_gets_its_line_with_the_kept_line_quoted(tmp_path):
    root = data_root()
    g = graph_at_commit(root, tmp_path, COMMIT)

    def change(I):
        k = next(x for x in I if x["tag"] == "divergence-at-tick")
        k["ex"] = 0
        return I
    fc.run_all(root, g, COMMIT, RUN, "the check file", tmp_path / "scratch", tmp_path / "handover", True, change)
    s = GraphStore(root, graph_dir=g)
    c4 = next(c for c in fc.claims_of(s) if s.node(c)["attrs"]["claim_key"] == "decider_v2/condition-4")
    a = next(e for e in verify.checks_of(s, c4) if e["attrs"]["falsifier_index"] == 0)["attrs"]
    line = next(o for o in a["what_was_observed"] if o.startswith("PRESENT at sequence"))
    assert "sha256" in line and "as it reads unpacked: {" in line and "instants where the falsifier's observation is present: 1" in "".join(a["what_was_observed"])
    assert any("PRESENT HERE" in o["event"] for o in a["observations"])
    assert any(t["attrs"].get("verb") == "check" for t in s.nodes("Task"))      # the refusal of the structured line is kept


def test_a_marked_claim_gets_no_check_lines_is_named_by_id_and_its_words_are_not_written(tmp_path, monkeypatch):
    """change: the mark is answered for one of the sixteen claims; nothing else is changed."""
    root = data_root()
    g = graph_at_commit(root, tmp_path, COMMIT)
    store = GraphStore(root, graph_dir=g)
    cid = fc.claims_of(store)[0]
    monkeypatch.setattr(research_home, "kept", lambda s: {cid: {}})
    res = fc.run_all(root, g, COMMIT, RUN, "the check file", tmp_path / "scratch", tmp_path / "handover", True)
    row = [r for r in res if r["claim"] == cid]
    assert row == [{"claim": cid, "kept_out": research_home.KEPT_OUT}] and len(res) == 16
    assert not list((tmp_path / "scratch" / "check-files").glob(cid.split(":", 1)[1] + "*"))
    assert not verify.checks_of(GraphStore(root, graph_dir=g), cid)
    built = fc.build(store, cid, RUN, [], {}, marks=store)
    assert built == {"inputs": [], "checks": [], "kept_out": research_home.KEPT_OUT}
