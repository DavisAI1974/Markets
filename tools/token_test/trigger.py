"""Stage 8d: Frankie's own events post a task with its subgraph and budget. BUILT SWITCHED OFF.

Nothing here is run by anything. It calls no model, no API and no agent, opens no network connection, and reads no
environment setting. The one poster that exists, `FilePoster`, writes the task as one JSON file under a folder the
caller names. The switch `posting` is a parameter of the call, off by default; with it on, and no real poster built,
`trigger` refuses with a plain message before it builds or writes anything. Turning it on for real is Greg's
decision, and it needs a real poster written first.

THE EVENTS, as the stored records hold them (the records the graph already reads):
  event       a DipoleEvent node (`dipole:<id>`): its columns known at its moment (tools/kgraph/packet.py SHOWN)
  birth       the same node, only what its birth second holds (packet.SHOWN columns counted on the birth second)
  peak        a Peak node (`peak:<trade day>:<position>`): side, time and position of the high, bought minus sold
  exhaustion  the row of the daily files' `calc-flow_peak-<trade day>-part*.parquet` at which an exhaustion peak
              becomes known, given whole as `row`; its Peak node is the one at its `peak_high_position`

WHAT IS LEFT OUT AND SAID SO (`held_back`): what is known only afterwards (the seconds to the next dipole, the
picture, how a peak's story ended) and what Native works out later (packet.HELD_BACK). A trigger for a LIVE
deciding must not hand a decider what it could not know at the moment.

THE SUBGRAPH: the event's node, the nodes it is tied to, the claims `tools/kgraph/context.py` builds for the task
(its own budget: the context is rebuilt smaller until the whole subgraph text fits `context_tokens`), and
every graph link between those nodes, each with its id, type and ends as stored. Nothing
is invented: a link is listed only when it is in the graph. Claims the context cut are named under `context_cut`.

THE BUDGET is the plan's eight figures (tools/swarm/plan.py BUDGET_KEYS), all of them, from the caller; none has a
default and none is changed here.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from tools.kgraph import context, packet
from tools.swarm.plan import BUDGET_KEYS

EVENT_KINDS = ("event", "birth", "peak", "exhaustion")
PEAK_AFTERWARDS = {"story_ended_by": "how the peak's story ended is later than the peak"}
EXHAUSTION_HEAD = ("peak_side", "peak_size", "peak_high_position", "peak_high_received_time_ns", "peak_highest_for_ns",
                   "peak_highest_since_open", "peak_since_previous_peak_ns", "position_on_tape", "flow_20s")
NO_POSTER = ("posting is switched on but no real poster is built: nothing was built or written. Turning posting on "
             "needs a real poster, and that is Greg's decision.")


class TriggerRefused(ValueError):
    pass


class PostingRefused(RuntimeError):
    pass


def _clean(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    return v.item() if hasattr(v, "item") else v


def _budget(budget) -> dict:
    if not isinstance(budget, dict):
        raise TriggerRefused("the budget must be the plan's eight figures, a mapping")
    for k in BUDGET_KEYS:
        v = budget.get(k)
        if k not in budget or isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise TriggerRefused(f"the budget lacks a figure or holds a bad one: {k} = {budget.get(k)!r}")
    extra = sorted(set(budget) - set(BUDGET_KEYS))
    if extra:
        raise TriggerRefused(f"the budget holds figures that are not of the plan's eight: {extra}")
    return {k: budget[k] for k in BUDGET_KEYS}


def _record(kind, node, row):
    """-> (record known at the event's moment, held_back {name: why}, trade day)."""
    a = node["attrs"]
    day = a["trade_day"]
    if kind in ("event", "birth"):
        pinned = a["pinned"]
        if kind == "event":
            keep = list(packet.SHOWN)
        else:
            keep = [c for c, why in packet.SHOWN.items() if why == packet._BIRTH or why == packet._OWN]
        rec = {c: pinned[c] for c in keep if c in pinned}
        rec["birth_ns"] = a["birth_ns"]
        held = {**{c: w for c, w in packet.AFTERWARDS.items() if c in pinned},
                **{c: w for c, w in packet.HELD_BACK.items() if c in pinned}}
        if kind == "birth":
            held.update({c: "not counted on the birth second (the event's other columns)" for c in packet.SHOWN
                         if c in pinned and c not in rec})
        return rec, held, day
    pinned = a["pinned"]
    rec = {k: v for k, v in pinned.items() if k not in PEAK_AFTERWARDS}
    rec["position_on_tape"] = a["position_on_tape"]
    held = {k: w for k, w in PEAK_AFTERWARDS.items() if k in pinned}
    held["time_the_peak_became_known"] = "the graph does not hold it; the row of the exhaustion kind does"
    if kind == "exhaustion":
        if not isinstance(row, dict) or int(_clean(row.get("peak_high_position", -1)) or -1) != int(pinned["peak_high_position"]):
            raise TriggerRefused("an exhaustion needs its stored row of calc-flow_peak, at this peak's high position")
        rec = {k: _clean(row[k]) for k in EXHAUSTION_HEAD if k in row}
        held = dict(PEAK_AFTERWARDS)
    return rec, held, day


def build_task(kind, ref, *, store, budget, context_tokens, graph_commit, row=None) -> dict:
    if kind not in EVENT_KINDS:
        raise TriggerRefused(f"kind {kind!r} is not one of {EVENT_KINDS}")
    fig = _budget(budget)
    if not isinstance(context_tokens, int) or isinstance(context_tokens, bool) or context_tokens < 200:
        raise TriggerRefused("context_tokens, the subgraph's token budget, must be a whole number of at least 200")
    node = store.node(ref)
    want = "DipoleEvent" if kind in ("event", "birth") else "Peak"
    if node is None or node["type"] != want:
        raise TriggerRefused(f"{ref} is not a {want} of the graph; a {kind} is read from one")
    record, held, day = _record(kind, node, row)
    held["claims_in_the_context"] = ("the claims in this task's context are not checked for the trade day they were "
                                     "drawn from: a claim may rest on that trade day's own results")
    asked = (f"Frankie's own state posted a {kind}: {ref}, trade day {day}. Say what the event is and what a decider "
             f"should look at, from the record and the subgraph below, and nothing known only afterwards.")

    all_edges = [e for e in store.edges()]
    by_node: dict[str, list[dict]] = {}
    for e in all_edges:
        by_node.setdefault(e["src"], []).append(e)
        by_node.setdefault(e["dst"], []).append(e)
    own = by_node.get(ref, [])

    head_lines = [f"EVENT {kind} {ref} | trade day {day} | graph at {graph_commit}",
                  "RECORD: " + "; ".join(f"{k}={record[k]}" for k in record),
                  "HELD BACK (not shown): " + "; ".join(sorted(held))]

    def assemble(ctx_tokens):
        ctx = context.build(store, asked, ctx_tokens)           # about a minute on the real graph: built as few times as it can be
        claims = list(ctx["included"])
        nodes = [ref] + sorted({x for e in own for x in (e["src"], e["dst"]) if x != ref}) + claims
        held_nodes = set(nodes)
        edges = [e for e in all_edges if e["src"] in held_nodes and e["dst"] in held_nodes]
        edge_lines = [f"{e['id']} {e['type']} {e['src']} -> {e['dst']}" for e in sorted(edges, key=lambda e: e["id"])]
        text = "\n".join(head_lines + ["LINKS:"] + edge_lines + ["CONTEXT:", ctx["text"]]) + "\n"
        return ctx, nodes, edges, text

    own_lines = [f"{e['id']} {e['type']} {e['src']} -> {e['dst']}" for e in own]
    fixed = context.estimate_tokens("\n".join(head_lines + ["LINKS:"] + own_lines + ["CONTEXT:"]))
    ctx_tokens = max(1, context_tokens - fixed - context_tokens // 10)       # a first guess; the links among the claims come on top
    for _ in range(6):
        ctx, nodes, edges, text = assemble(ctx_tokens)
        over = context.estimate_tokens(text) - context_tokens
        if over <= 0:
            break
        ctx_tokens -= over + 1
        if ctx_tokens < 1:
            raise TriggerRefused("the event's own record and links do not fit the subgraph's token budget")
    else:
        raise TriggerRefused("the subgraph could not be fitted to its token budget")
    return {
        "made_by": "tools.token_test.trigger (stage 8d), posting switched off by default",
        "asked": asked,
        "event": {"kind": kind, "id": ref, "trade_day": day, "record": record, "held_back": held},
        "subgraph": {"graph_commit": graph_commit, "budget_tokens": context_tokens, "context_budget_used": ctx_tokens,
                     "tokens_estimated": context.estimate_tokens(text), "text": text, "nodes": nodes,
                     "edges": [{"id": e["id"], "type": e["type"], "src": e["src"], "dst": e["dst"]} for e in edges],
                     "context_cut": ctx["cut"]},
        "budget": fig,
    }


class FilePoster:
    """The only poster there is: one JSON file under `folder`. It sends nothing anywhere."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()

    def post(self, task) -> Path:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", f"task-{task['event']['kind']}-{task['event']['id']}") + ".json"
        path = (self.folder / name).resolve()
        if path.parent != self.folder:
            raise TriggerRefused("the task's file would fall outside the named folder")
        self.folder.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(task, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
        return path


def trigger(kind, ref, *, store, budget, context_tokens, graph_commit, folder, row=None, posting: bool = False) -> Path:
    """Build the task of one event and hand it to the poster. `posting` is the switch: off, the file poster writes
    the task under `folder`; on, there is no real poster and this refuses before anything is built or written."""
    if posting:
        raise PostingRefused(NO_POSTER)
    task = build_task(kind, ref, store=store, budget=budget, context_tokens=context_tokens,
                      graph_commit=graph_commit, row=row)
    return FilePoster(folder).post(task)
