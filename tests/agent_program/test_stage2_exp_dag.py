"""Stage 2: the experiment record, checked on the real kept runs of our own platform (paper-runs/<id> branches of markets-data,
the stored tape of trade day 2023-10-02; read with git, loaded through tools.kgraph.ingest_platform). A run that cannot be
fetched is skipped with the reason."""

import json
import sqlite3

import pytest

from tools.exp_dag import ExpDag, Refused
from tools.kgraph import ingest_platform as ipf
from tools.kgraph.store import GraphStore

from .realrecords import data_root

RUNS = ("036ed57524584afdaeb0bc60be6aaa71", "06ce6b90c0384057997e17a22d7a4624",
        "064df1c2b58f46999f0276304c10d49e", "058313bbf2304bb0bb14aaed3315ab0e")


@pytest.fixture()
def loaded(tmp_path):
    root = data_root()
    dag = ExpDag(root, exp_dir=tmp_path / "experiments")
    store = GraphStore(root, graph_dir=tmp_path / "graph")
    reports = {}
    for r in RUNS:
        try:
            reports[r] = ipf.load_run(store, dag, root, r)
        except RuntimeError as e:
            pytest.skip(f"paper-runs/{r} cannot be fetched: {e}")
    ids = [reports[r]["trial"] for r in RUNS]
    return root, dag, ids, reports


def test_one_trial_for_each_run_and_each_figure_is_the_runs(loaded):
    root, dag, ids, reports = loaded
    assert len(ids) == len(set(ids)) == len(RUNS) == len(dag.latest())
    for r in RUNS:
        trial = [t for t in dag.latest().values() if t["key"] == f"platform-run:{r}"]
        assert len(trial) == 1
        fig = {m["name"]: m["value"] for m in trial[0]["metrics"]}
        assert fig == reports[r]["figures"]
        assert trial[0]["change"]["commit"] == ipf.read_run(root, r)["start"]["code_commit"]
        assert trial[0]["status"] == "recorded"   # not scored: no keep or revert was decided


def test_loading_twice_adds_nothing(loaded):
    root, dag, ids, reports = loaded
    before = dag.record.read_bytes()
    store = GraphStore(root, graph_dir=dag.dir.parent / "graph")
    again = [ipf.load_run(store, dag, root, r)["trial"] for r in RUNS]
    assert again == ids and dag.record.read_bytes() == before


def _chain(dag, ids):
    """The later runs' own trials put under the first one (the trial's own fields as stored; only its parent is set)."""
    latest = dag.latest()
    for tid in ids[1:]:
        t = latest[tid]
        dag.push(hypothesis=t["hypothesis"], status=t["status"], parent=ids[0], change=t["change"], metrics=t["metrics"],
                 environment=t["environment"], note=t["note"], key=t["key"], written_by="code:test")


def test_the_verbs(loaded):
    _, dag, ids, _ = loaded
    first = ids[0]
    _chain(dag, ids)
    kids = dag.children(first)
    assert {k["id"] for k in kids} == set(ids[1:])
    assert {l["id"] for l in dag.leaves()} == set(ids[1:])
    assert [l["id"] for l in dag.lineage(ids[-1])] == [ids[-1], first]
    assert dag.fetch(first)[0]["rev"] == 1 and dag.fetch(ids[-1])[-1]["rev"] == 2
    d = dag.diff(ids[0], ids[-1])
    assert any(m["a"] != m["b"] for m in d["metrics"])


def test_a_reverted_and_a_crashed_trial_stay_in_the_record(loaded):
    _, dag, ids, _ = loaded
    lines_before = len(dag.lines())
    dag.set_status(ids[1], "reverted", note="check of the record only: status put back below", written_by="code:test")
    dag.set_status(ids[1], "crash", note="check of the record only", written_by="code:test")
    hist = dag.fetch(ids[1])
    assert [h["status"] for h in hist] == ["recorded", "reverted", "crash"]
    assert len(dag.lines()) == lines_before + 2        # nothing was rewritten or removed
    out = dag.rebuild()
    db = sqlite3.connect(out)
    assert db.execute("select count(*) from trial").fetchone()[0] == len(dag.lines())
    assert db.execute("select status from trial where id=? and is_latest=1", (ids[1],)).fetchone()[0] == "crash"
    assert db.execute("select count(*) from metric").fetchone()[0] == sum(len(l["metrics"]) for l in dag.lines())


def test_what_is_refused(loaded):
    _, dag, ids, _ = loaded
    with pytest.raises(Refused):
        dag.push(hypothesis="x", status="winner", written_by="code:test")          # no such status
    with pytest.raises(Refused):
        dag.push(hypothesis="x", status="kept", parent="exp-notthere", written_by="code:test")
    with pytest.raises(Refused):
        dag.push(hypothesis="", status="kept", written_by="code:test")
