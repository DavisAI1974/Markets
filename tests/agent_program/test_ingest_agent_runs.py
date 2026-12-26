"""Ticket 44, reviewer 1021's point 3: a line of the run record that already stands as a revision of its run, in order, is
not given again, so a second load of the same record writes nothing.

Real records only: markets-data at COMMIT, its `agent-runs.jsonl` and the graph beside it, copied into a scratch folder;
the real graph is read and never written. Run 244's early history stands twice there (71 revisions for its 6 lines), and
every load wrote 8 more lines for it."""

import json
import shutil
import subprocess

import pytest

from tools.kgraph import ingest_agent_runs
from tools.kgraph.ingest_agent_runs import RUNS_FILE, run_id
from tools.kgraph.store import GraphStore

from .realrecords import data_root, scratch_markets_data

COMMIT = "b84ee018"      # markets-data: the record and the graph read
TWICE = 244              # the run whose early history stands twice in that graph


def _lines(d, run):
    """The record's line numbers of one run."""
    return [n for n, t in enumerate((d / RUNS_FILE).read_text(encoding="utf-8").splitlines(), 1)
            if t.strip() and json.loads(t)["run"] == run]


def test_a_second_load_of_the_same_record_on_a_copy_of_the_real_graph_writes_nothing(tmp_path):
    d = scratch_markets_data(tmp_path, COMMIT, (RUNS_FILE, "graph"))
    shutil.move(d / "graph", tmp_path / "graph")
    store = GraphStore(d, graph_dir=tmp_path / "graph")
    held = len(store.history(run_id(TWICE)))
    assert held > len(_lines(d, TWICE)) == 6                       # the case: more revisions on record than lines
    ingest_agent_runs.agent_runs(store)                            # what the graph lacks of this record is written once
    after_first = len(store.history(run_id(TWICE)))
    again = ingest_agent_runs.agent_runs(store)
    assert again["new"] == 0 and again["revised"] == 0, again
    assert after_first == held == len(store.history(run_id(TWICE)))   # every line of run 244 already stood
    last = {}
    for n, t in enumerate((d / RUNS_FILE).read_text(encoding="utf-8").splitlines(), 1):
        if t.strip():
            last[json.loads(t)["run"]] = n
    for run, n in last.items():                                    # and each run's newest revision is its newest line
        assert store.node(run_id(run))["attrs"]["line_start"] == n, run


# ---- the one separated section: a real record with exactly the named thing changed ------------------------------
def test_the_newest_revision_is_brought_back_to_the_newest_line_and_an_older_record_takes_nothing_back(tmp_path):
    d = scratch_markets_data(tmp_path, COMMIT, (RUNS_FILE,))
    store = GraphStore(d, graph_dir=tmp_path / "graph")
    ingest_agent_runs.agent_runs(store)
    lines = _lines(d, TWICE)
    nid = run_id(TWICE)
    assert [h["attrs"]["line_start"] for h in store.history(nid)] == lines
    # change: the revision of the run's first line is written once more, so the newest revision is not the newest line
    store.write([{k: store.history(nid)[0][k] for k in ("id", "type", "attrs")}], written_by="run:0307")
    ingest_agent_runs.agent_runs(store)
    assert store.node(nid)["attrs"]["line_start"] == lines[-1]
    assert ingest_agent_runs.agent_runs(store)["revised"] == 0
    # change: the same real record without the run's last line (blanked, so every other line keeps its number), committed
    text = (d / RUNS_FILE).read_text(encoding="utf-8").split("\n")
    text[lines[-1] - 1] = ""
    (d / RUNS_FILE).write_text("\n".join(text), encoding="utf-8")
    for args in (["read-tree", "HEAD"], ["add", "--", RUNS_FILE], ["-c", "user.name=scratch", "-c",
                 "user.email=scratch@example.invalid", "commit", "-q", "-m", "an older record"]):
        subprocess.run(["git", "-C", str(d), *args], check=True, capture_output=True)
    held = len(store.history(nid))
    ingest_agent_runs.agent_runs(store)
    assert len(store.history(nid)) == held and store.node(nid)["attrs"]["line_start"] == lines[-1]
