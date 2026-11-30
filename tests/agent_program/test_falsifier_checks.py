"""Tickets 05 and 11: the checks after a trial for the second decider's registered falsifiers.

Real records only: the graph and the trial's kept files are read from git at markets-data 532abd56; writes go to a scratch folder.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess

import pytest

from tools.decider import falsifier_checks as fc
from tools.kgraph import defend, verify
from tools.kgraph.store import GraphStore

from .realrecords import data_root, graph_at_commit

COMMIT = "532abd56"
RUN = "run:0382"


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("fc")
    g = graph_at_commit(root, d, COMMIT)
    res = fc.run_all(root, g, COMMIT, RUN, d / "scratch", d / "handover", True)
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
