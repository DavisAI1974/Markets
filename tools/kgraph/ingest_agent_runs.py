"""Agent runs into the graph (the first load of stage 4, named in handoff X). No model is used: every value is read
from a saved record.

  python3 -m tools.kgraph.ingest_agent_runs [--data <markets-data checkout>]

Reads, in markets-data tasks/family-research-20261022/research-union-current/paper-trading-20261123/:
  agent-runs.jsonl                one AgentRun node for each line, tied to the file and its line

The harness reports one token figure for a run (input and output together); it is stored as `tokens_reported`.
Lines written from run 107 on also carry input_tokens and output_tokens, read from the run's own transcript
(tools/kgraph/run_record.py). Earlier lines hold the harness's one total only: their input and output stay
empty because they were never given.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .sources import code_stamp, link, source_node
from .store import GraphStore

WORK = "tasks/family-research-20261022/research-union-current"
PAPER = f"{WORK}/paper-trading-20261123"
RUNS_FILE = f"{PAPER}/agent-runs.jsonl"


def run_id(n: int) -> str:
    return f"run:{int(n):04d}"


def agent_runs(store: GraphStore) -> dict:
    root = store.data_root
    src = source_node("markets-data", root, RUNS_FILE)
    nodes, edges, seen = [src], [], {}
    required = ("role", "model", "task", "outcome")
    with (root / RUNS_FILE).open(encoding="utf-8") as f:
        rows = [(line_no, json.loads(raw)) for line_no, raw in enumerate(f, 1) if raw.strip()]
    # a run's NEWEST line is the one the graph takes. An earlier line that a later correcting line of the same run
    # follows, and that lacks a field the graph requires (the case: run 179's line as first written, model ""), is
    # not loaded as a node; the newest line names it (earlier_lines_not_loaded), and the line stays in the file.
    newest = {}
    for line_no, d in rows:
        newest[d["run"]] = line_no
    not_loaded = {}
    for line_no, d in rows:
        missing = [k for k in required if d.get(k) in (None, "")]
        if missing and line_no != newest[d["run"]]:
            nxt = next(x for n, x in rows if n > line_no and x["run"] == d["run"])
            if "corrects" in nxt and nxt.get("session") is not None and nxt.get("session") == d.get("session"):
                not_loaded.setdefault(d["run"], []).append({"line": line_no, "missing": missing})
    skipped = {x["line"] for v in not_loaded.values() for x in v}
    for line_no, d in rows:
        if line_no in skipped:
            continue
        attrs = {
            "run": d["run"], "role": d["role"], "model": d["model"], "task": d["task"],
            "outcome": d["outcome"], "stage": d.get("stage"), "session": d.get("session"),
            "tokens_reported": d.get("tokens_reported"), "tokens_note": d.get("tokens_note"),
            "input_tokens": d.get("input_tokens"), "output_tokens": d.get("output_tokens"),
            "tool_calls": d.get("tool_calls"), "wall_clock_ms": d.get("wall_clock_ms"),
            "budget_tokens": d.get("budget_tokens"),
            "source": src["id"], "line_start": line_no, "line_end": line_no,
        }
        # anything else the line carries is kept as it is
        for k, v in d.items():
            attrs.setdefault(k, v)
        if d["run"] in not_loaded and line_no == newest[d["run"]]:
            attrs["earlier_lines_not_loaded"] = not_loaded[d["run"]]
        nid = run_id(d["run"])
        if nid in seen:
            first_line, first_session = seen[nid]
            # a line that says what it corrects, from the same session, is the run's NEXT REVISION:
            # the earlier line stays on record (a changed line is its next revision). Anything else
            # means one id would stand for two runs.
            same_session = d.get("session") is not None and d.get("session") == first_session
            if not ("corrects" in d and same_session):
                raise ValueError(f"{RUNS_FILE}: lines {first_line} and {line_no} both say run {d['run']}; "
                                 "renumber the later one before it is loaded")
        seen[nid] = (line_no, d.get("session"))
        nodes.append({"id": nid, "type": "AgentRun", "attrs": attrs})
        edges.append(link("DERIVED_FROM", nid, src["id"], line=line_no))
    nodes, edges = _not_standing(store, nodes), _not_standing(store, edges)
    return store.write(nodes, edges, written_by=code_stamp("tools.kgraph.ingest_agent_runs"))


def _not_standing(store: GraphStore, items: list) -> list:
    """A run's lines make one id with a revision for each line, so a second load meets the revisions it already
    wrote. The store compares a line only with the newest revision and would add every earlier one again: the
    k-th line of an id that is the k-th revision on record, the same in every field, is left out (it stands)."""
    seen, out = {}, []
    for it in items:
        k = seen[it["id"]] = seen.get(it["id"], -1) + 1
        hist = store.history(it["id"])
        if k < len(hist) and all(json.dumps(hist[k].get(f), sort_keys=True) == json.dumps(it.get(f), sort_keys=True)
                                 for f in ("type", "src", "dst", "attrs")):
            continue
        out.append(it)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    a = ap.parse_args(argv)
    store = GraphStore(a.data)
    print("agent runs:", agent_runs(store))
    print("graph:", store.counts())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
