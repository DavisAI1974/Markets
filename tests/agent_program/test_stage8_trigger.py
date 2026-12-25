"""Ticket 36 (stage 8d): Frankie's own events post a task with its subgraph and budget; BUILT SWITCHED OFF.

Real records only: the graph of markets-data as it stood at GRAPH_COMMIT (read from git into a scratch folder), the
real run plan of builder run 468 for the eight budget figures (markets-data at PLAN_COMMIT), and one real stored row
of the exhaustion peaks (`calc-flow_peak-20231002-part000.parquet` of the daily files of trade day 2023-10-02;
skipped with the reason when that folder is not on this machine). Nothing is sent, no model is called.
"""

import builtins
import io
import json
import math
import re
import socket
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import context
from tools.kgraph.store import GraphStore
from tools.token_test import trigger as T

from .realrecords import PAPER, data_root, graph_at_commit

PLAN_COMMIT = "e07ff8a4"      # markets-data: the commit that holds run-0468.json (its limits, written before the run)
DAILY = Path("/home/user/out/rows/20231002")
FLOW_PEAK = DAILY / "calc-flow_peak-20231002-part000.parquet"
EVENT_ID = "dipole:dip-19632-1696206142"      # the event the packet loop's control file already names
PEAK_ID = "peak:2023-10-02:535"
EIGHT = ("max_model_calls", "max_sub_agents", "max_concurrent_workers", "max_tool_calls", "max_tokens",
         "max_wall_clock_s", "max_retries", "max_graph_writes")


@pytest.fixture(scope="module")
def graph_dir(tmp_path_factory):
    root = data_root()
    return graph_at_commit(root, tmp_path_factory.mktemp("graph"))


@pytest.fixture(scope="module")
def store(graph_dir):
    return GraphStore(graph_dir.parent, graph_dir=graph_dir)


@pytest.fixture(scope="module")
def budget():
    root = data_root()
    r = subprocess.run(["git", "-C", str(root), "show", f"{PLAN_COMMIT}:{PAPER}/run-plans/run-0468.json"],
                       capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"markets-data commit {PLAN_COMMIT} is not in {root}")
    plan = json.loads(r.stdout)
    return {k: plan[k] for k in EIGHT}


@pytest.fixture(scope="module")
def exhaustion_row():
    if not FLOW_PEAK.is_file():
        pytest.skip(f"the daily files of trade day 2023-10-02 are not on this machine ({FLOW_PEAK})")
    import pandas as pd
    df = pd.read_parquet(FLOW_PEAK)
    row = df[df.peak_high_position == 535.0].iloc[0]
    return {k: (None if (isinstance(v, float) and math.isnan(v)) else (v.item() if hasattr(v, "item") else v))
            for k, v in row.items()}


@pytest.fixture(scope="module")
def tasks(store, budget, exhaustion_row):
    """One task of each kind, built once (the context of the real graph takes about a minute to build)."""
    return {k: T.build_task(k, *(_case(k, exhaustion_row)[:1]), store=store, budget=budget, 
                            graph_commit="a0609d36", row=_case(k, exhaustion_row)[1])
            for k in ("event", "birth", "peak", "exhaustion")}


def _case(kind, exhaustion_row):
    return (EVENT_ID, None) if kind in ("event", "birth") else (PEAK_ID, exhaustion_row if kind == "exhaustion" else None)


@pytest.mark.parametrize("kind", ["event", "birth", "peak", "exhaustion"])
def test_a_task_from_one_real_stored_event_of_each_kind(kind, store, graph_dir, budget, exhaustion_row, tasks):
    ref, row = _case(kind, exhaustion_row)
    task = tasks[kind]
    assert task["event"]["kind"] == kind and task["event"]["id"] == ref
    assert task["asked"] and ref in task["asked"]
    assert task["budget"] == budget and set(task["budget"]) == set(EIGHT)
    sg = task["subgraph"]
    assert sg["graph_commit"] == "a0609d36" and sg["tokens_estimated"] == context.estimate_tokens(sg["text"])
    # every edge exists in the graph at the named commit (read again, on its own)
    again = {e["id"]: e for e in GraphStore(graph_dir.parent, graph_dir=graph_dir).edges()}
    assert sg["edges"], "the event's own link to its trade day at least"
    for e in sg["edges"]:
        real = again[e["id"]]
        assert (real["type"], real["src"], real["dst"]) == (e["type"], e["src"], e["dst"])
    ids = {n for n in sg["nodes"]}
    assert ref in ids and all(e["src"] in ids and e["dst"] in ids for e in sg["edges"])
    assert any(e["type"] == "PINNED_AT" and e["src"] == ref for e in sg["edges"])
    json.dumps(task)                                           # a plain record


@pytest.mark.parametrize("kind", ["event", "birth", "peak", "exhaustion"])
def test_every_claim_reached_for_the_event_stands_in_the_posted_task_at_any_size(kind, store, tasks):
    """Greg: no token budget applies to the build, and the posted task is the build's text. The claims reached for the task
    are read again from the context builder, and each written claim's own words and id must stand in the task's text and
    its node among the task's nodes; a claim the one research file keeps is the only other kind, and the text says so."""
    task = tasks[kind]
    sg = task["subgraph"]
    claims = {c["id"]: c["attrs"]["text"] for c in store.nodes("Claim")}
    r = context.build(store, task["asked"])
    assert r["reached"] and sorted(r["included"]) == r["reached"]
    assert sorted(n for n in sg["nodes"] if n.startswith("claim:")) == sorted(r["included"])
    for c in r["included"]:
        assert f"{claims[c]} [c:{c.split(':', 1)[1]} | " in sg["text"], c
    assert "NOT IN THIS TEXT" in sg["text"]                               # the build's foot: what it does not hold, and why
    assert r["text"].split("\n", 2)[2] in sg["text"]                     # the build's text whole, past the line that says when
    assert "context_cut" in sg and sg["context_cut"] == [] and "budget_tokens" not in sg


def test_what_is_known_afterwards_is_not_in_the_task(tasks):
    ev, pk, bi = tasks["event"], tasks["peak"], tasks["birth"]
    rec = ev["event"]["record"]
    assert "seconds_to_dipole_after" not in rec and "render" not in rec and "native_polarity" not in rec
    assert {"seconds_to_dipole_after", "render"} <= set(ev["event"]["held_back"])
    assert "story_ended_by" not in pk["event"]["record"] and "story_ended_by" in pk["event"]["held_back"]
    assert "ticks_in_birth_second" in bi["event"]["record"] and "our_flow_bought_20s_before" not in bi["event"]["record"]


def test_switch_off_writes_one_file_in_the_named_folder_and_sends_nothing(tmp_path, store, budget, exhaustion_row, monkeypatch):
    folder = tmp_path / "posted"
    writes, sockets = [], []
    real_open = io.open

    def spy(file, mode="r", *a, **k):
        if any(c in mode for c in "wax+") and not isinstance(file, int):
            writes.append(Path(file).resolve())
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: sockets.append(a) or (_ for _ in ()).throw(AssertionError("network")))
    monkeypatch.setenv("TRIGGER_POSTING", "1")                 # an environment setting is never read
    monkeypatch.setenv("POSTING", "on")
    path = T.trigger("exhaustion", PEAK_ID, store=store, budget=budget, graph_commit="a0609d36", folder=folder, row=exhaustion_row)
    assert sockets == []
    assert path.parent == folder.resolve() and sorted(p.name for p in folder.iterdir()) == [path.name]
    assert writes and all(folder.resolve() in w.parents for w in writes), writes
    assert json.loads(path.read_text())["event"]["id"] == PEAK_ID


def test_switch_on_refuses_before_anything_is_built_and_writes_nothing(tmp_path, store, budget, monkeypatch):
    folder = tmp_path / "posted"
    entered = []
    monkeypatch.setattr(T, "build_task", lambda *a, **k: entered.append((a, k)) or (_ for _ in ()).throw(
        AssertionError("build_task was entered with posting switched on")))
    monkeypatch.setattr(T.FilePoster, "post", lambda *a, **k: entered.append("post") or (_ for _ in ()).throw(
        AssertionError("the poster was called with posting switched on")))
    with pytest.raises(T.PostingRefused) as e:
        T.trigger("peak", PEAK_ID, store=store, budget=budget, graph_commit="a0609d36", folder=folder, posting=True)
    assert entered == []
    assert "no real poster" in str(e.value) and "Greg" in str(e.value)
    assert not folder.exists()


def test_every_task_says_its_claims_are_not_checked_for_the_trade_day_they_were_drawn_from(tasks):
    for kind, task in tasks.items():
        line = task["event"]["held_back"].get("claims_in_the_context")
        assert line and "not checked" in line and "trade day" in line, kind


def test_the_switch_is_off_by_default_and_never_read_from_the_environment():
    import inspect
    assert inspect.signature(T.trigger).parameters["posting"].default is False
    src = Path(T.__file__).read_text(encoding="utf8")
    for word in ("os.environ", "getenv", "import socket", "urllib", "requests", "http.client", "anthropic", "boto3",
                 "subprocess", "openai"):
        assert word not in src, word


def test_a_folder_is_required_and_an_unknown_event_is_refused(tmp_path, store, budget):
    with pytest.raises(T.TriggerRefused):
        T.build_task("peak", EVENT_ID, store=store, budget=budget, graph_commit="a0609d36")
    with pytest.raises(T.TriggerRefused):
        T.build_task("event", "dipole:not-there", store=store, budget=budget, graph_commit="a0609d36")
    with pytest.raises(T.TriggerRefused):
        T.build_task("hunch", EVENT_ID, store=store, budget=budget, graph_commit="a0609d36")
    with pytest.raises(T.TriggerRefused):
        T.build_task("exhaustion", PEAK_ID, store=store, budget=budget, graph_commit="a0609d36")


# ---- the one separated section: a real record with exactly the named thing changed ------------------------------
def test_a_budget_missing_a_figure_or_holding_a_bad_one_is_refused(store, budget):
    short = {k: v for k, v in budget.items() if k != "max_retries"}     # change: the real plan's figures minus max_retries
    with pytest.raises(T.TriggerRefused, match="max_retries"):
        T.build_task("peak", PEAK_ID, store=store, budget=short, graph_commit="a0609d36")
    bad = {**budget, "max_tokens": None}                                # change: the real plan's figures with max_tokens None
    with pytest.raises(T.TriggerRefused, match="max_tokens"):
        T.build_task("peak", PEAK_ID, store=store, budget=bad, graph_commit="a0609d36")
