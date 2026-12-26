"""The packet for one opening signal of a paper run: what an answerer is given, from the graph and from the
run's own journal AS IT STOOD BEFORE that signal.

  python3 -m tools.kgraph.signal_packet --data <markets-data> (--run <run id> [--at <commit>] |
        --journal <events.jsonl> [--start <start.json>]) --sequence <journal sequence of an opening signal>
        [--budget <tokens>] [--platform <paper-trading-platform checkout>] [--graph-dir D] [--json]
  python3 -m tools.kgraph.signal_packet ... --all-opens --out <file>      one line a signal, nothing else
  build(journal_rows, sequence, budget=None, *, store, platform_dir, question=None) -> {"text", "tokens_estimated",
        "lines", "cut", "not_in_packet", "moment_ns", "sha256", ...}

WITH A QUESTION (the platform's own question.json for this signal, Greg 2026-11-24: "all of data depth back in"):
the packet also holds `state` (the question's state, whole and unchanged), `flow_lines` (the question's `lines`: the
dipole and exhaustion lines, each value and width in seconds; named flow_lines because `lines` is the packet's own list
of text lines) and `exchange_ns`, and its text gains two sections BEFORE the signal's: "the data at the signal" and
"the two lines at this run's earlier signals". Every `state:` line is known at the signal's own tick; every `q:` line
at its own earlier tape time. The real shape of a real state is not known until one pass of the tape has been taken:
everything here reads the shape the platform's code and its own checks describe, and a name that is not there is
counted in the foot, never made up. Without a question the packet is exactly what it was.

The journal comes from one of two places by one small reader (`journal_from_branch`, `journal_from_file`):
a run's record branch at a commit (default the tip), or a local `events.jsonl` as it stands (a trial keeps its
journal there). Everything after the reader sees only rows. Rows at or after the signal's own sequence are
dropped before anything is read from them, so a file that already holds later rows gives the same packet.
Tokens are counted at 4 characters a token as `context.py` and `packet.py` count them.

THE ONE RULE (extends `packet.py`'s): every line in a packet has a KNOWN-AT time, and it is no later than the
signal's own tape receive time (`received`, ns). A thing with no known-at time is not in a packet.
  IN, with why it is known:
   - the signal itself: its own row, decided on the tape message received at the moment.
   - the rule: id, version commit and `specification` text of `paper_platform/rules/<rule>.json` as committed
     at the row's `rule_commit`. This is the ONE line whose known-at is not a tape time: the rule is fixed
     before the run starts and is the engine's input from its first message, as it would be before a live
     day. Its basis is "fixed before the run began", and `leakage_check` verifies the commit's date is
     earlier than the wall time the run's first journal row was recorded.
   - the earlier rows of this run (signal, paper order, fill), each its own line, newest first, each known at
     its own tape receive time (a fill: its `fill_received_ns`); once for the signal's rule and, separately,
     for the other rules (so the two sections together are every rule, no line twice).
   - the trades of this run already closed before the moment (net contracts back to zero over fills with a
     lower sequence), each its own line with its own fills' prices: no sum, no average, no count of wins.
   - the dipole events of the trade day made known before the moment, through `packet.py`'s own functions
     and its SHOWN allow-list.
  OUT, each named in the packet's foot with its count:
   - every other run of the same tape (they hold this stretch's future);
   - every Peak (the graph holds the time of a peak's high, not when it became known);
   - every Claim whose known-at (its `knowledge_time`, else `said_on`: the date its source file was written)
     is later than the moment, or is missing. On the 2023 tape that is every claim today; on a live day the
     claims made before that day would come in by the same rule;
   - the trials of the experiment record made on this tape;
   - `open_profit` and `highest_open_profit`: ingest_platform leaves them out of the graph, and this
     packet shows no row's value; later rows are never read;
   - rows with a lower sequence whose known-at is later than the moment (a count; none is expected).
NOTHING LATER THAN THE TICK IS NAMED OR COUNTED (tickets 44 and 50, reviewer run 1018): no path and no layer of a
file stored under afterwards/ that is not placed in the packet, no picture numbered by an event of the trade day, and no
figure of the whole trade day (a layer's row count, the Peaks, the dipole events still to come, the orders and fills of
other runs, the claims and trials written later). The packet says only that they exist and where they are named: the
afterwards file (`afterwards_layers`, `plane_afterwards`), which a decider never reads.
Row fields shown are an allow-list per row kind (ROW_FIELDS); prices are the journal's own stored integers,
bid and ask side by side, no mid, no cost, nothing scored.

`leakage_check(packet)` verifies a built packet: the text is what its lines and frame render to, every
line's known-at is at or before the moment, every journal line's sequence is below the signal's, no line
comes from another run, every dipole line is that event's own allowed cell, the budget holds. With the
journal rows (and the store) passed in, each journal line is also compared with its row.
WHAT IT CANNOT SEE: whether a stored value was itself worked out with later ticks (that is checked where the
value is made, in the platform and in ROOT), and that the rule texts were written with these four trade days
already seen (the rule commits are dated 2026-11, the tape is 2023-10).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from . import known_at as ka
from . import packet as dp
from .store import GraphStore

PATH_NAME = "signal_v1"
NS = 10**9
ET = ZoneInfo("America/New_York")
SECTIONS = ("signal", "rule", "same_rule", "trades", "dipoles", "other_rules")
VARIABLE = ("same_rule", "trades", "dipoles", "other_rules")
HEADINGS = {
    "signal": "THE SIGNAL:",
    "rule": "THE RULE (fixed before the run began):",
    "same_rule": "EARLIER ROWS OF THIS RUN FOR THIS RULE, NEWEST FIRST:",
    "trades": "TRADES OF THIS RUN CLOSED BEFORE THE MOMENT, NEWEST FIRST:",
    "dipoles": "DIPOLE EVENTS OF THE TRADE DAY MADE KNOWN BEFORE THE MOMENT, NEWEST FIRST:",
    "other_rules": "EARLIER ROWS OF THIS RUN FOR THE OTHER RULES, NEWEST FIRST:",
}
ROW_FIELDS = {
    "signal": ("rule", "action", "side", "reason", "conditions", "trade_id", "bid", "ask", "received"),
    "paper order": ("rule", "action", "order_side", "quantity", "placement", "limit_price", "trade_id",
                    "order_id", "bid", "ask", "received"),
    "fill": ("rule", "action", "side", "quantity", "fill_price", "liquidity", "trade_id", "fill_id",
             "bid", "ask", "fill_received_ns"),
}
LEFT_OUT = ("open_profit", "highest_open_profit")

# The two sections a question adds, in the order they stand in the text (before the signal's own).
QUESTION_SECTIONS = ("data_at_signal", "earlier_q", "state_layers")
HEADINGS["data_at_signal"] = ("THE DATA AT THE SIGNAL (the engine's own values at the signal's tick; prices and sizes are the "
                     "tape's integer units as stored; nothing derived):")
HEADINGS["earlier_q"] = "THE TWO LINES AT THIS RUN'S EARLIER SIGNALS, NEWEST FIRST:"
HEADINGS["planes"] = ("ROOT'S STORED PLANES KNOWN BY THE MOMENT, ONE LAYER A LINE (its newest row known at the moment; how many rows "
                      "it holds at or before the moment; the rows since the previous question are in planes_since.json):")
HEADINGS["state_layers"] = ("THE REST OF THE STATE, LAYER BY LAYER (each layer: its name, how many lines it holds in all, "
                            "its head; the whole of every layer is in state.json beside this brief):")
# ENGINEERING CHOICE, not a finding: the part of the room left for the variable sections (after the fixed head, signal,
# rule and foot) that the two question sections may use between them. The rest goes to the journal's sections.
STATE_SHARE = 0.5
ROW_CHARS = 400          # a list or dict longer than this is split into its parts; a scalar is given whole, however long
LEG_NAMES = ("leg_number", "direction", "first_trade_position", "start_price", "furthest_price", "steps")


# ---- the journal, from one of two places ------------------------------------------------------------------

def journal_from_branch(data, run: str, at: str | None = None, ref: str | None = None) -> list[dict]:
    from . import live
    root = GraphStore(data).data_root
    commit = live.resolve_commit(root, run, at=at, ref=ref)
    return live.read_at(root, run, commit)["rows"]


def journal_from_file(path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


# ---- small helpers -------------------------------------------------------------------------------------

def trade_day_of(ns: int) -> str:
    """The trade day an instant belongs to: 18:00 ET the evening before to 17:00 ET on the named date.
    The halt hour (17:00 to 18:00 ET) belongs to neither; it is given to the next trade day here and the
    packet never sees it (no signal is placed in it)."""
    t = dt.datetime.fromtimestamp(ns / NS, ET)
    return (t.date() + dt.timedelta(days=1 if t.hour >= 17 else 0)).isoformat()


def known_at(row: dict):
    if row["kind"] == "fill":
        return row.get("fill_received_ns", row.get("received"))
    return row.get("received")


def _fmt(row: dict, fields) -> str:
    def one(v):
        return json.dumps(v, sort_keys=True, ensure_ascii=False) if isinstance(v, (dict, list)) else v
    return "; ".join(f"{k}={one(row[k])}" for k in fields if k in row and row[k] is not None)


def row_line(row: dict, run: str) -> dict:
    seq, kind = row["sequence"], row["kind"]
    if kind == "paper order":
        src = f"porder:{row['order_id']}"
    elif kind == "fill":
        src = f"pfill:{run}:{seq}"
    else:
        src = f"journal#{seq}"
    text = f"{src} | seq={seq}; kind={kind}; {_fmt(row, ROW_FIELDS[kind])}"
    return {"section": None, "text": text, "source": src, "sequence": seq, "run": row["run"],
            "known_at_ns": known_at(row), "basis": "tape receive time", "row_kind": kind}


def _git_show(repo, commit, path):
    r = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def rule_line(rule: str, commit: str, platform_dir, first_recorded_ns: int):
    """(line or None, reason when None)."""
    if not platform_dir:
        return None, "no paper-trading-platform checkout was given"
    raw = _git_show(platform_dir, commit, f"paper_platform/rules/{rule}.json")
    if raw is None:
        return None, f"{rule} is not in {commit[:10]} of {platform_dir}"
    spec = json.loads(raw).get("specification")
    if not spec:
        return None, f"{rule} at {commit[:10]} has no specification text"
    date = subprocess.run(["git", "-C", str(platform_dir), "log", "-1", "--format=%cI", commit],
                          capture_output=True, text=True).stdout.strip()
    committed_ns = int(dt.datetime.fromisoformat(date).timestamp() * NS)
    src = f"rule:{rule}@{commit[:10]}"
    text = f"{src} | rule={rule}; version_commit={commit}; specification={json.dumps(spec, ensure_ascii=False)}"
    return {"section": "rule", "text": text, "source": src, "sequence": None, "run": None,
            "known_at_ns": None, "basis": "fixed before the run began", "committed_ns": committed_ns,
            "committed_at": date, "run_first_recorded_ns": first_recorded_ns}, None


# ---- per-store caches (a store does not change while packets are built from it) ----------------------------

_CACHE: dict = {}


def _cached(store, key, fn):
    k = (id(store), key)
    if k not in _CACHE or _CACHE[k][0] is not store:     # the store is held, so its id is not reused
        _CACHE[k] = (store, fn())
    return _CACHE[k][1]


def _day_dipoles(store, day):
    def make():
        of_day = [n for n in store.nodes("DipoleEvent") if n["attrs"]["trade_day"] == day]
        return of_day, dp._before_by_birth(of_day)
    return _cached(store, ("dipoles", day), make)


def _order_runs(store):
    """run id -> {trade days of its orders, orders, fills}: from the graph."""
    def make():
        out = {}
        for typ, key in (("Order", "orders"), ("Fill", "fills")):
            for n in store.nodes(typ):
                a = n["attrs"]
                o = out.setdefault(a["run"], {"days": set(), "orders": 0, "fills": 0})
                o[key] += 1
                if a.get("received") is not None:
                    o["days"].add(trade_day_of(a["received"]))
        return out
    return _cached(store, "runs", make)


def _claim_known_ns(store):
    def make():
        out = []
        for c in store.nodes("Claim"):
            raw = c["attrs"].get("knowledge_time") or c["attrs"].get("said_on")
            try:
                out.append(int(dt.datetime.fromisoformat(str(raw)).replace(tzinfo=dt.timezone.utc).timestamp() * NS))
            except (TypeError, ValueError):
                out.append(None)
        return out
    return _cached(store, "claims", make)


def _trials(store):
    def make():
        from tools.exp_dag import ExpDag
        return ExpDag(store.data_root).log()
    return _cached(store, "trials", make)


# ---- the data at the signal (only when a question is given) --------------------------------------------------

def _v(x):
    """A value as given, in one piece of text."""
    return "null" if x is None else json.dumps(x, sort_keys=True, ensure_ascii=False)


def _g(d, *path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


# Mirrored from the platform (paper_platform/session.py: WALL_CLOCK_FIELDS :125, _without_wall_clock :128, the digest :668), not
# imported: this digest is made where no platform checkout is named (serve.question_facts, the packet's own leak check). The
# check tests/agent_program/test_signal_packet_state_hash.py holds the mirror to the platform's own function.
WALL_CLOCK_FIELDS = ("received_by_replay_ns", "received_by_capture_ns")


def _without_wall_clock(value):
    """A copy of `value` with every key named in WALL_CLOCK_FIELDS removed, at any depth."""
    if isinstance(value, dict):
        return {k: _without_wall_clock(v) for k, v in value.items() if k not in WALL_CLOCK_FIELDS}
    if isinstance(value, list):
        return [_without_wall_clock(v) for v in value]
    return value


def state_sha256(state) -> str:
    """The platform's own digest of a state: canonical JSON, sorted keys, no spaces, the replay's wall-clock stamps left out
    at every depth (session.py `_ask_decider`). The state itself keeps them."""
    return hashlib.sha256(json.dumps(_without_wall_clock(state), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _flow_text(name, question, state):
    """One flow line as given: its value and width from the question's `lines`, else from the tick; the bought and
    sold sizes behind it from the inputs' own flow when the state has them."""
    ln = _g(question, "lines", name)
    tick = _g(state, "inputs", "tick") or {}
    flow = _g(state, "inputs", "strategy_inputs", name) or {}
    if isinstance(ln, dict):
        value, width = ln.get("value"), ln.get("width_s")
    else:
        value = tick.get(name) if isinstance(tick, dict) else None
        w = flow.get("width") if isinstance(flow, dict) else None
        width = w // NS if isinstance(w, int) else None
    parts = [f"value={'empty' if value is None else _v(value)}", f"width_s={_v(width)}"]
    size = flow.get("size") if isinstance(flow, dict) else None
    if isinstance(size, list) and len(size) == 2:
        parts += [f"bought={_v(size[0])}", f"sold={_v(size[1])}"]
    return f"{name}; " + "; ".join(parts)


def _fact_name(i, fact, taken):
    base = f"{fact.get('quote')}:{fact.get('fact')}".replace(" ", "_") if isinstance(fact, dict) and (
        fact.get("quote") is not None or fact.get("fact") is not None) else f"no_name_{i}"
    name, n = base, 1
    while name in taken:
        n += 1
        name = f"{base}#{n}"
    taken.add(name)
    return name


STATE_BASIS = "the state's own known_at_tape_ns"


def state_known_at(state):
    """The time a state says it is known at (its own known_at_tape_ns), None when it holds none. A line of the state takes
    this time, never the signal's moment handed in: the leak check then compares two different things."""
    t = _g(state, "known_at_tape_ns")
    return t if type(t) is int else None


def state_lines(question, moment):
    """(lines in priority order, {"book_bid": n, "book_ask": n, "left_out": [...]}) from a question's state."""
    state = question.get("state")
    out = []
    known = state_known_at(state)

    def add(src, body):
        out.append({"section": "data_at_signal", "text": f"{src} | {body}", "source": src, "sequence": None, "run": None,
                    "known_at_ns": known, "basis": STATE_BASIS, "row_kind": "state"})
    tick = _g(state, "inputs", "tick") or {}
    tick = tick if isinstance(tick, dict) else {}
    add("state:dipole", _flow_text("dipole", question, state))
    add("state:exhaustion", _flow_text("exhaustion", question, state))
    add("state:tick", "; ".join(f"{k}={_v(tick.get(k))}" for k in ("bid", "ask", "trade", "price", "aggressor",
                                                                     "settlement") if k in tick))
    add("state:before", "; ".join(f"{k}={_v(tick.get(k))}" for k in ("dipole_before", "exhaustion_before",
                                                                      "exhaustion_prior_read") if k in tick))
    taken = set()
    for i, fact in enumerate(tick.get("quote_facts") or []):
        body = "; ".join(f"{k}={_v(v)}" for k, v in sorted(fact.items())) if isinstance(fact, dict) else _v(fact)
        add(f"state:fact:{_fact_name(i, fact, taken)}", body)
    leg = tick.get("leg")
    if isinstance(leg, list) and len(leg) == len(LEG_NAMES):
        add("state:leg", "; ".join(f"{n}={_v(x)}" for n, x in zip(LEG_NAMES, leg)))
    elif "leg" in tick:
        add("state:leg", f"leg={_v(leg)}")
    book = state.get("book") if isinstance(state, dict) else None
    sides = {s: (book.get(s) if isinstance(book, dict) and isinstance(book.get(s), list) else []) for s in ("bid", "ask")}
    for level in range(max(len(sides["bid"]), len(sides["ask"]))):
        for s in ("bid", "ask"):
            if level < len(sides[s]):
                lv = sides[s][level]
                lv = lv if isinstance(lv, dict) else {}
                add(f"state:book:{s}:{level + 1}", f"side={s}; level={level + 1}; price={_v(lv.get('price'))}; "
                    f"size={_v(lv.get('size'))}; orders={_v(lv.get('orders'))}")
    left = state.get("left_out") if isinstance(state, dict) and isinstance(state.get("left_out"), list) else []
    return out, {"book_bid": len(sides["bid"]), "book_ask": len(sides["ask"]), "book_given": book is not None,
                 "left_out": [x.get("name") if isinstance(x, dict) else x for x in left]}


def state_layer_list(state):
    """[(layer name, value)] by the state's own top-level and second-level keys, so a layer the platform adds later
    is passed through and listed without a change here. A top-level dict whose values are all dicts or lists is
    split by its second-level keys; anything else is one layer."""
    out = []
    for k1, v in state.items():
        if isinstance(v, dict) and v and all(isinstance(x, (dict, list)) for x in v.values()):
            out += [(f"{k1}.{k2}", x) for k2, x in v.items()]
        else:
            out.append((k1, v))
    return out


def _leaves(v, path=""):
    """(path, value) rows of a layer: scalars, and any list or dict short enough to read as one row; a longer one is
    split into its parts. Lazy, so a count never holds the rows."""
    if isinstance(v, (dict, list)) and v:
        if len(json.dumps(v, sort_keys=True, ensure_ascii=False)) <= ROW_CHARS:
            yield path, v
        elif isinstance(v, dict):
            for k, x in v.items():
                yield from _leaves(x, f"{path}.{k}" if path else str(k))
        else:
            for i, x in enumerate(v):
                yield from _leaves(x, f"{path}[{i}]")
    else:
        yield path, v


def state_row_id(layer, path):
    return f"state.{layer}/{path}"


def state_row_text(layer, path, value):
    t = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return f"{state_row_id(layer, path)} | {t}"


def resolve_state_id(state, id_):
    """True when `id_` (state.<layer>/<path>) names a row that is in the state."""
    import re
    if not isinstance(id_, str) or not id_.startswith("state.") or "/" not in id_ or not isinstance(state, dict):
        return False
    layer, _, path = id_[6:].partition("/")
    cur = state
    for k in layer.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return False
        cur = cur[k]
    for m in re.finditer(r"\.?([^.\[\]]+)|\[(\d+)\]", path):
        if m.group(2) is not None:
            i = int(m.group(2))
            if not isinstance(cur, list) or i >= len(cur):
                return False
            cur = cur[i]
        else:
            if not isinstance(cur, dict) or m.group(1) not in cur:
                return False
            cur = cur[m.group(1)]
    return True


def state_layer_of(state, id_):
    """The layer name an id of a state row belongs to, or None."""
    if resolve_state_id(state, id_):
        return "state." + id_[6:].partition("/")[0]
    return None


class PacketIds:
    """Every id a decision may name: the explicit rows of every layer, shown in the text or not, and every row of the
    state by its address. `in` asks the whole packet, not the text."""

    def __init__(self, layer_of: dict, state=None, planes=None):
        self.layer_of, self.state, self.planes = dict(layer_of), state, planes or {}

    def __contains__(self, id_):
        return id_ in self.layer_of or resolve_state_id(self.state, id_) or plane_id_ok(self.planes, id_)

    def layer(self, id_):
        if plane_id_ok(self.planes, id_) and id_ not in self.layer_of:
            return "plane:" + id_[6:].rsplit(":", 1)[0]
        return self.layer_of.get(id_) or state_layer_of(self.state, id_)


def layer_of_map(pk) -> dict:
    """id -> layer name for every explicit row of a built packet (text lines and the layers' whole rows)."""
    out = {l["source"]: l.get("layer") or l["section"] for l in pk["lines"]}
    for name, lay in (pk.get("layers") or {}).items():
        for r in lay.get("rows", []):
            out.setdefault(r["source"], name)
    return out


PLANE_FILE_REASONS = (
    ("peaks-by-place", "built on Peaks: Peaks stay out (the graph holds the time of a peak's high, not when it became known)"),
    ("old-defs-on-peaks", "built on Peaks: Peaks stay out (the time a peak became known is not held)"),
    ("peak-lives", "built on Peaks: Peaks stay out (the time a peak became known is not held)"),
    ("flow-60s-before-and-after", "holds the flow AFTER each event, an AFTERWARDS column (what happened after)"),
)


def planes_named(store, day, platform_dir):
    """Every stored layer of the trade day that this packet does not hold, each with its reason: [(layer, rows, reason)].
    Nothing is read from a file; the graph's CalcOutput nodes, the file names under markets-data and the READS of the
    rule texts are listed. Where a layer's rows have a time it cannot be verified here, no time is guessed."""
    out, calcs, columns = [], set(), set()
    for n in store.nodes("CalcOutput"):
        a = n["attrs"]
        if a.get("trade_day") != day:
            continue
        calcs.add(a["calc"])
        columns |= set(a.get("columns") or [])
        out.append((f"calc-{a['calc']}", (a.get("receipt") or {}).get("rows"),
                    f"stored per tick (every row carries its tick's position and time); its parquet parts are on branch "
                    f"{a.get('branch')} of markets-data, which is not in the checkout: not read, no row placed"))
    ymd = day.replace("-", "")
    root = Path(store.data_root)
    for f in sorted(root.glob(f"tasks/**/research-union-current/**/*{ymd}*.parquet")):
        why = next((r for k, r in PLANE_FILE_REASONS if f.name.startswith(k)), None) or \
            "a research file of the trade day whose rows carry no known-at time this packet can verify: not read, no time guessed"
        out.append((f.name, None, why))
    if platform_dir:
        import re
        reads = set()
        for f in sorted(Path(platform_dir).glob("paper_platform/rules/*.json")):
            try:
                spec = json.loads(f.read_text(encoding="utf-8")).get("specification", "")
            except (OSError, ValueError) as e:
                out.append((f"rule file {f.name}", None, f"could not be read ({type(e).__name__}: {e}): the names its READS line gives are not listed"))
                continue
            for line in spec.split("\n"):
                if line.lstrip().startswith("- READS"):
                    reads |= set(re.findall(r"`([^`]+)`", line))
        have = {n for n, _, _ in out}
        for name in sorted(reads):
            base = name[5:].split("-facts")[0] if name.startswith("calc-") else name
            if name in have or base in calcs or f"calc-{base}" in have:
                continue
            if name in columns or name in ("exhaustion_20s", "dipole_60s"):
                out.append((name, None, "a column of calc-research_columns (stored per tick, parquet not in the checkout): not read"))
            else:
                out.append((name, None, "named in a rule text's READS; no file of this trade day is in the graph or the checkout"))
    return out


# ---- ROOT's stored planes, read from the record branch of the trade day -----------------------------------------
# One layer is one stored file (its parts together). Each layer is placed as tools/kgraph/known_at.py says (the table of ticket
# 38, one entry for each group of columns): a row is handed to a decider only when it is of one of the four trade days, from 18:00
# Eastern the evening before, and at or before the SIGNAL'S OWN TICK: its time first, the tape position breaking a tie (the rule
# of root/research_threads.py:157-169); a group the table marks strict only when its instant is before the signal's nanosecond.
# Every column of a layer is read, a part at a time and a batch of columns at a time, so memory never holds more than one part.
# A layer keyed only by a position on the tape gets its time from the stored rows at that position. The rows of the Sunday
# start-up and of the 17:00 to 18:00 stretch are named, never handed over. A question's folder holds, for the rows made known
# since the previous question, every column of the group that goes to the packet (`planes_since.json`); the groups the table sends
# to the afterwards layer are in the afterwards file; those made with the program's fill rule or its fees are in neither.

EPOCH_LO, EPOCH_HI = 10**18, 25 * 10**17
FOUR_TRADE_DAYS = ("2023-10-02", "2023-10-03", "2023-10-17", "2023-10-18")
PLANE_OUT_WHY = ("made with the crypto and ng program's fill rule or its fees: in neither the packet nor the afterwards file")
PLANE_AFTERWARDS_WHY = ("known only afterwards or at no time the row holds (known_at.py, ticket 38): kept whole in the afterwards "
                        "file, joined to every decision, never in this packet")
PLANE_STRETCH_WHY = ("rows of the Sunday start-up and of the 17:00 to 18:00 Eastern stretch are named and never handed over (only "
                     "the four trade days enter, from 18:00 Eastern the evening before to the signal's tick), in these layers")
PLANE_RECEIPTS = (".json", ".log", ".md", ".png")
# a picture whose name carries the number of an event of the trade day (a dipole, a leg, a trade): the name says the event
# is there and the last number says how many there are, whether or not it has happened at the tick
# a picture numbered by an event of the trade day, and any receipt or picture named by the number of a trade or of a stretch
NUMBERED_PICTURE = re.compile(r"((-render-20\d{6}-\d+|-trade\d+)\.png|-(trade|stretch)-\d+[^/]*)$")
AFTERWARDS_DIR = "afterwards/"
NAMED_ELSEWHERE = ("files of the trade day stored in the daily files' folder of what is known afterwards, and receipts and pictures numbered by "
                   "the day's events, exist; each is named by its path in the afterwards file, which a decider never reads")


def under_afterwards(path: str) -> bool:
    return path.startswith(AFTERWARDS_DIR)


def not_for_the_packet(path: str) -> bool:
    """A receipt or picture path the packet never names (the afterwards file names every one)."""
    return under_afterwards(path) or NUMBERED_PICTURE.search(path) is not None
AFTERWARDS_COPY_ROWS = 5000        # a layer of at most this many rows has its afterwards columns copied into the afterwards file


def plane_key(path: str) -> str:
    base = path.rsplit("/", 1)[-1]
    base = re.sub(r"\.(parquet|jsonl\.gz)$", "", base)
    base = re.sub(r"-part\d+$", "", base)
    return re.sub(r"-20\d{6}", "", base)


class PlaneSource:
    """A git dir that holds the record branch `root-rows-<yyyymmdd>` of markets-data (a checkout's own .git, or a bare
    mirror of the branch). Nothing is written to it; a blob is read through `git show` into memory. It refuses a branch of
    any trade day but the four."""

    def __init__(self, git_dir):
        self.git_dir = str(git_dir)

    def _git(self, *a):
        return subprocess.run(["git", "--git-dir", self.git_dir, *a], capture_output=True)

    def commit(self, day):
        if day not in FOUR_TRADE_DAYS:
            raise ValueError(f"root-rows-{day.replace('-', '')}: not one of the four trade days {', '.join(FOUR_TRADE_DAYS)}; "
                             "the plane source reads no other branch")
        ymd = day.replace("-", "")
        for ref in (f"refs/remotes/origin/root-rows-{ymd}", f"refs/heads/root-rows-{ymd}", f"root-rows-{ymd}"):
            r = self._git("rev-parse", "--verify", "-q", ref + "^{commit}")
            if r.returncode == 0:
                return r.stdout.decode().strip()
        return None

    def names(self, commit):
        return self._git("ls-tree", "-r", "--name-only", commit).stdout.decode().splitlines()

    def blob(self, commit, path):
        r = self._git("show", f"{commit}:{path}")
        if r.returncode:
            raise OSError(f"{path} is not readable at {commit[:10]}")
        return r.stdout


_PLANES: dict = {}
_ROWS: dict = {}
COLUMN_BATCH = 48


def _plain(v):
    """A stored cell as JSON holds it: a not-a-number is the empty cell it stands for."""
    import math
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    return v if isinstance(v, (int, float, str, bool)) or v is None else str(v)


def _ranges(mask):
    """[[start, end), ...] of the runs of True in a boolean array."""
    import numpy as np
    m = np.concatenate(([False], np.asarray(mask, dtype=bool), [False]))
    d = np.flatnonzero(m[1:] != m[:-1])
    return [[int(a), int(b)] for a, b in zip(d[0::2], d[1::2])]


def _in_ranges(ranges, n):
    from bisect import bisect_right
    i = bisect_right([a for a, _ in ranges], n) - 1
    return i >= 0 and n < ranges[i][1]


class RowsPlane:
    """The stored rows of the trade day, read for the place and time of every tick only (three columns, a part at a time):
    what a layer keyed by a position on the tape needs to be placed by that tick, and which ticks are of the trade day."""

    def __init__(self, src, commit, paths):
        import io
        import numpy as np
        import pyarrow.parquet as pq
        pos, recv, day = [], [], []
        for p in paths:
            t = pq.ParquetFile(io.BytesIO(src.blob(commit, p))).read(columns=["position_on_tape", "received_time_ns", "row_label"])
            pos.append(t.column("position_on_tape").to_numpy())
            recv.append(t.column("received_time_ns").to_numpy())
            day.append(np.asarray(t.column("row_label").to_pylist(), dtype=object) == "trade day")
        self.pos, self.recv, self.in_day = np.concatenate(pos), np.concatenate(recv), np.concatenate(day)
        self.n = len(self.pos)
        self.direct = bool((self.pos == np.arange(self.n)).all())
        first = int(np.argmax(self.in_day))
        d = dt.date.fromisoformat(trade_day_of(int(self.recv[first])))
        self.start_ns = int(dt.datetime.combine(d - dt.timedelta(days=1), dt.time(18, 0), ET).timestamp()) * NS
        self.end_ns = int(dt.datetime.combine(d, dt.time(17, 0), ET).timestamp()) * NS

    def index_of(self, p):
        """The row number of each tape position (-1 where there is none)."""
        import numpy as np
        p = np.asarray(p, dtype=np.int64)
        if self.direct:
            return np.where((p >= 0) & (p < self.n), p, -1)
        j = np.clip(np.searchsorted(self.pos, p), 0, self.n - 1)
        return np.where(self.pos[j] == p, j, -1)


def rows_plane(src, commit):
    ck = (src.git_dir, commit)
    if ck not in _ROWS:
        paths = sorted(p for p in src.names(commit) if p.endswith(".parquet") and plane_key(p) == "rows")
        _ROWS[ck] = RowsPlane(src, commit, paths)
    return _ROWS[ck]


def _whole(key, column, value) -> int:
    if value != int(value):
        raise ValueError(f"{key}.{column}: not a whole number")
    return int(value)


class PlaneLayer:
    """One stored layer: its placing arrays (the time, the tape position, whether the row is of the trade day) and its footer.
    The rows' own cells are read on demand (`rows_at`), a part at a time."""

    def __init__(self, src, commit, key, paths, rp):
        import gzip
        import hashlib as h
        import io
        import numpy as np
        import pyarrow.parquet as pq
        self.src, self.commit, self.key, self.paths, self.rp = src, commit, key, list(paths), rp
        digest, names, self.part_rows, self.docs, raws = h.sha256(), None, [], None, []
        for p in self.paths:
            raw = src.blob(commit, p)
            digest.update(p.encode() + h.sha256(raw).digest())
            if p.endswith(".parquet"):
                f = pq.ParquetFile(io.BytesIO(raw))
                cols = list(f.schema_arrow.names)
                self.part_rows.append(f.metadata.num_rows)
                raws.append(f)
            else:
                self.docs = (self.docs or []) + [json.loads(l) for l in gzip.decompress(raw).decode().splitlines()]
                cols = []
                for d in self.docs:
                    cols += [k for k in d if k not in cols]
                self.part_rows = [len(self.docs)]
            if names is not None and cols != names:
                raise ValueError(f"{key}: the parts of one layer hold different columns")
            names = cols
        self.sha256 = digest.hexdigest()
        self.all_columns = names
        self.n = sum(self.part_rows)
        by = ka.split(key, names)                      # raises, naming the layer and the column, for a column no entry names
        packet = set(by["tick"] + by["known"] + by["moment"] + by["end"])
        self.columns = [c for c in names if c in packet]
        self.columns_afterwards, self.columns_out = by["afterwards"], by["out"]
        self.entry = ka.placing_entry(key)
        self._t = self.pos = self.eligible = self.stored = None
        self.no_time_rows = self.excluded_rows = 0
        self._rowcache: dict = {}
        if self.entry is not None:
            self._place(raws)

    def _place(self, parts):
        import numpy as np
        e, rp = self.entry, self.rp
        tcols, later, pcols = ka.placing_columns(e)
        need = list(tcols) + list(later) + list(pcols)
        got = {c: [] for c in need}
        if self.docs is not None:
            for c in need:
                got[c] = [np.array([-1 if d.get(c) is None else _whole(self.key, c, d[c]) for d in self.docs], dtype=np.int64)]
        else:
            for f in parts:
                t = f.read(columns=need)
                for c in need:
                    col = t.column(c)
                    if str(col.type) == "int64":
                        got[c].append(col.fill_null(-1).to_numpy())
                    elif str(col.type) == "double" and c in pcols:        # a place stored as a decimal: whole numbers only
                        v = col.to_numpy(zero_copy_only=False)
                        empty = np.isnan(v)
                        if (v[~empty] != np.floor(v[~empty])).any():
                            raise ValueError(f"{self.key}.{c}: a place that is not a whole number")
                        got[c].append(np.where(empty, -1, np.where(empty, 0, v)).astype(np.int64))
                    else:
                        raise ValueError(f"{self.key}.{c}: not whole nanoseconds or positions (type {col.type})")
        arr = {c: np.concatenate(v) for c, v in got.items()}
        pos = None
        for c in pcols:                     # two places: the later of the two; one of them empty: no place
            pos = arr[c] if pos is None else np.where((pos >= 0) & (arr[c] >= 0), np.maximum(pos, arr[c]), -1)
        t = None
        for c in tcols:
            t = arr[c] if t is None else np.where((t >= 0) & (arr[c] >= 0), np.maximum(t, arr[c]), -1)
        for c in later:                     # the later of the two where it is filled; an empty cell leaves the first time standing
            t = np.where((t >= 0) & (arr[c] > t), arr[c], t)
        if pos is not None:
            self.pos = pos.astype(np.int32) if pos.max(initial=0) < 2**31 else pos
        if e["via_rows"]:
            idx = rp.index_of(pos)
            valid = idx >= 0
            day = np.where(valid, rp.in_day[np.maximum(idx, 0)], False)
            self._t = None
        else:
            self._t = t
            valid = t >= 0
            if pos is not None:
                idx = rp.index_of(pos)
                day = np.where(idx >= 0, rp.in_day[np.maximum(idx, 0)], (t >= rp.start_ns) & (t < rp.end_ns))
            else:
                day = (t >= rp.start_ns) & (t < rp.end_ns)
        self.eligible = valid & day
        self.no_time_rows = int((~valid).sum())
        self.excluded_rows = int((valid & ~day).sum())
        self._number_by_known()

    def _number_by_known(self):
        """A layer's row numbers are the order its rows become known (the time, then the tape position, a row with none after
        those of its nanosecond, then the stored order), the rows never placed after them: so an id handed at a tick is below the
        count placed at it, and tells nothing of where the row lies in the stored file. `stored` is row number -> stored row."""
        import numpy as np
        ok = self.eligible
        t = np.where(ok, self.known, 0)
        place = np.zeros(self.n, np.int64)
        if self.pos is not None:
            place = np.where(ok, np.where(self.pos >= 0, self.pos, np.iinfo(np.int64).max), 0)
        order = np.lexsort((np.arange(self.n), place, t, ~ok))
        if np.array_equal(order, np.arange(self.n)):
            return
        self.stored = order
        self.eligible = ok[order]
        if self._t is not None:
            self._t = self._t[order]
        if self.pos is not None:
            self.pos = self.pos[order]
        self._tvia = None

    @property
    def known(self):
        """The time each row is placed by (int64 nanoseconds; -1 where the row holds none)."""
        import numpy as np
        if self._t is not None:
            return self._t
        if getattr(self, "_tvia", None) is None:
            idx = self.rp.index_of(self.pos)
            self._tvia = np.where(idx >= 0, self.rp.recv[np.maximum(idx, 0)], -1)
        return self._tvia

    def placed_mask(self, moment, position=None):
        """The rows at or before the signal's own tick: the time first, the tape position breaking a tie (the rule the stored
        reads use, root/research_threads.py:157-169). A group marked strict is placed only before the signal's nanosecond. With
        no position given the time alone decides: at or before the moment. A row with no position is placed only when strictly
        earlier. Only rows of the trade day, from 18:00 Eastern the evening before, are placed."""
        if self.entry is None:
            import numpy as np
            return np.zeros(self.n, dtype=bool)
        t, m = self.known, int(moment)
        if self.entry["strict"]:
            return self.eligible & (t < m)
        if position is None:
            return self.eligible & (t <= m)
        if self.pos is None:
            return self.eligible & (t < m)
        return self.eligible & ((t < m) | ((t == m) & (self.pos >= 0) & (self.pos <= int(position))))

    def rows_at(self, idx, columns=None):
        """The rows with these row numbers, each a dict of the cells of the packet's columns (or of `columns`), read a part at a
        time and a batch of columns at a time; in the order asked."""
        import io
        import numpy as np
        import pyarrow as pa
        import pyarrow.parquet as pq
        cols = self.columns if columns is None else list(columns)
        idx = [int(i) for i in idx]
        if self.stored is not None:                   # the row numbers asked for -> where the stored files hold them
            idx = [int(self.stored[i]) for i in idx]
        out: list = [None] * len(idx)
        if self.docs is not None:
            for k, i in enumerate(idx):
                out[k] = {c: _plain(self.docs[i][c]) for c in cols if c in self.docs[i]}
            return out
        lo = 0
        for path, rows in zip(self.paths, self.part_rows):
            sel = [(k, i - lo) for k, i in enumerate(idx) if lo <= i < lo + rows]
            lo += rows
            if not sel:
                continue
            if getattr(self, "_blobpath", None) != path:       # the part last read is kept: a question's chunks come one after another
                self._blobbytes, self._blobpath = self.src.blob(self.commit, path), path
            f = pq.ParquetFile(io.BytesIO(self._blobbytes))
            loc = pa.array([x for _, x in sel], type=pa.int64())
            cells = {}
            for b in range(0, len(cols), COLUMN_BATCH):
                chunk = cols[b:b + COLUMN_BATCH]
                taken = f.read(columns=chunk).take(loc)
                for c in chunk:
                    cells[c] = taken.column(c).to_pylist()
            for j, (k, _) in enumerate(sel):
                out[k] = {c: _plain(cells[c][j]) for c in cols}
        return out

    def row(self, i):
        i = int(i)
        if i not in self._rowcache:
            if len(self._rowcache) > 512:
                self._rowcache.clear()
            self._rowcache[i] = self.rows_at([i])[0]
        return self._rowcache[i]


RECEIPT_WHY = ("a receipt or a picture of the build (a .json, .log, .md or .png file, or a render), not rows: named by its "
               "path, not read")


def plane_catalog(src: PlaneSource, day: str):
    """(commit, {layer key: [paths]}, [receipt/picture paths]) of the trade day's branch, or (None, {}, [])."""
    commit = src.commit(day)
    if commit is None:
        return None, {}, []
    groups, other = {}, []
    for p in src.names(commit):
        if p.endswith(PLANE_RECEIPTS) or "/dipole-render-" in p or "/leg-render-" in p:
            other.append(p)
            continue
        groups.setdefault(plane_key(p), []).append(p)
    return commit, {k: sorted(v) for k, v in groups.items()}, other


def plane_layer(src, commit, key, paths):
    """The layer read once and kept; None for a file that is not rows (named, never read)."""
    ck = (src.git_dir, commit, key)
    if ck in _PLANES:
        return _PLANES[ck]
    if not all(p.endswith((".parquet", ".jsonl.gz")) for p in paths):
        _PLANES[ck] = None
        return None
    _PLANES[ck] = PlaneLayer(src, commit, key, paths, rows_plane(src, commit))
    return _PLANES[ck]


def plane_order(key):
    """The sheet's order: the stored rows (sections A to E and G), then each calculation, then the lines."""
    return (0 if key == "rows" else 1 if key.startswith("calc-") else 2, key)


def row_sections_text():
    return ", ".join(f"{sec.split('.')[0]} {len(cols)}" for sec, cols in ka.ROW_SECTIONS.items())


def plane_state(src: PlaneSource, day: str, moment: int, position: int | None = None):
    """What the planes hold for one signal's tick (`moment`, and `position` its place on the tape): {"commit", "layers":
    {key: info}, "not_placed": [(key, rows, reason)], "receipts": n}. Each placed layer's info: count (rows placed), ranges (the
    placed row numbers as [start, end) runs), newest (the placed row of latest time), the sha256 of the layer's bytes and
    paths, the columns of the packet / the afterwards layer / the program's own trades, and the rows named as of the start-up
    and stretches. Nothing here is a number made from rows."""
    import numpy as np
    commit, groups, other = plane_catalog(src, day)
    if commit is None:
        return None
    layers, not_placed = {}, []
    apart = sorted(k for k, ps_ in groups.items() if any(under_afterwards(p) for p in ps_))
    for key, paths in sorted(groups.items(), key=lambda kv: plane_order(kv[0])):
        lay = plane_layer(src, commit, key, paths)
        if lay is None:
            not_placed.append((key, None, "not a parquet file of rows (" + ", ".join(sorted({
                p.rsplit("/", 1)[-1].split(".", 1)[-1] if "." in p.rsplit("/", 1)[-1] else "no extension" for p in paths}))
                + "): kept as recorded, not read"))
            continue
        if lay.entry is None:
            not_placed.append((key, lay.n, PLANE_OUT_WHY if lay.columns_out and not lay.columns_afterwards
                               else PLANE_AFTERWARDS_WHY))
            continue
        mask = lay.placed_mask(moment, position)
        count = int(mask.sum())
        info = {"count": count, "ranges": _ranges(mask), "sha256": lay.sha256, "paths": paths, "columns": lay.columns,
                "columns_afterwards": lay.columns_afterwards, "columns_out": lay.columns_out,
                "excluded_rows": lay.excluded_rows, "no_time_rows": lay.no_time_rows,
                "excluded_rows_by_the_moment": int((~lay.eligible & (lay.known >= 0) & (lay.known <= moment)).sum()),
                "placing": {k: lay.entry[k] for k in ("kind", "time", "pos", "strict")}}
        if count:
            idx = np.flatnonzero(mask)
            t = lay.known[idx]
            order = np.lexsort((lay.pos[idx] if lay.pos is not None else idx, idx, t))
            top = int(idx[order[-1]])
            info["newest"], info["newest_known_at_ns"] = top, int(lay.known[top])
        layers[key] = info
    return {"commit": commit, "layers": layers, "not_placed": not_placed, "receipts": len(other), "receipt_paths": sorted(other),
            "under_afterwards": apart, "n_layers_in_tree": len(groups)}


def reads_unmatched(platform_dir, ps):
    """[(name, None, reason)] for every name a rule text's READS line gives that is no layer of the branch (each layer
    of the branch is already placed or named)."""
    if not platform_dir:
        return []
    have = set(ps["layers"]) | {k for k, _, _ in ps["not_placed"]}
    reads, unreadable = set(), []
    for f in sorted(Path(platform_dir).glob("paper_platform/rules/*.json")):
        try:
            spec = json.loads(f.read_text(encoding="utf-8")).get("specification", "")
        except (OSError, ValueError) as e:
            unreadable.append((f"rule file {f.name}", None, f"could not be read ({type(e).__name__}: {e}): the names its READS line gives are not listed"))
            continue
        for line in spec.split("\n"):
            if line.lstrip().startswith("- READS"):
                reads |= set(re.findall(r"`([^`]+)`", line))
    return unreadable + [(n, None, "named in a rule text's READS and not a layer of the trade day's record branch (a column of a "
                                   "layer, or a name with no file of its own): nothing to place")
                         for n in sorted(reads) if n not in have]


def plane_id(key, n):
    return f"plane:{key}:{n}"


def _stored_runs(lay):
    """Row number -> stored row of a layer, as runs [first row number, its stored row, how many in step]."""
    import numpy as np
    if lay.stored is None:
        return [[0, 0, lay.n]] if lay.n else []
    s = lay.stored
    starts = np.flatnonzero(np.concatenate(([True], np.diff(s) != 1)))
    lengths = np.diff(np.append(starts, len(s)))
    return [[int(a), int(s[a]), int(n)] for a, n in zip(starts, lengths)]


def plane_row_text(lay, key, n):
    row = lay.row(n)
    t = "; ".join(f"{k}={_v(v)}" for k, v in row.items() if v is not None)
    return f"{plane_id(key, n)} | {t}"


def plane_lines(src, day, moment, ps):
    """One text line a placed layer, in the sheet's order (the stored rows, then each calculation, then the lines): id, how
    many rows it holds at the moment, the head, and where the rest is. Known at the row's own time."""
    out = []
    for key, info in ps["layers"].items():
        if not info["count"]:
            out.append({"section": "planes", "source": f"plane:{key}", "sequence": None, "run": None,
                        "known_at_ns": moment, "basis": "no row of this layer at or before the signal's own tick",
                        "row_kind": "plane", "layer": f"plane:{key}", "plane": key, "plane_row": None,
                        "text": f"plane:{key} | 0 rows placed"})
            continue
        lay = plane_layer(src, ps["commit"], key, info["paths"])
        n = info["newest"]
        body = plane_row_text(lay, key, n).split(" | ", 1)[1]
        out.append({"section": "planes", "source": plane_id(key, n), "sequence": None, "run": None,
                    "known_at_ns": info["newest_known_at_ns"], "basis": "the row's own time (known_at.py)",
                    "row_kind": "plane", "layer": f"plane:{key}", "plane": key, "plane_row": n,
                    "text": f"{plane_id(key, n)} | {info['count']} rows placed; newest: {body}; rest: planes_since.json"})
    return out


def plane_id_ok(planes, id_):
    """True when `id_` is `plane:<layer>:<n>` and row n is one of the placed rows of that layer at the signal's tick."""
    if not isinstance(id_, str) or not id_.startswith("plane:") or not planes:
        return False
    m = re.fullmatch(r"plane:(.+):(\d+)", id_)
    if not m or m.group(1) not in planes:
        return False
    info = planes[m.group(1)]
    return _in_ranges(info["ranges"], int(m.group(2)))


SINCE_CELLS = 2_000_000


def plane_since_layer(src, ps, key, prev_moment, moment, position=None, prev_position=None, chunk=None):
    """Yields lists of {"id", "known_at_ns", "row"}: the placed rows of one layer made known after the previous question's tick
    and at or before this one (all of them when prev_moment is None), in time order, `chunk` rows at a time, every column of the
    layer's packet group. The one function that writes plane rows to a question's folder."""
    import numpy as np
    info = ps["layers"][key]
    lay = plane_layer(src, ps["commit"], key, info["paths"])
    mask = lay.placed_mask(moment, position)
    if prev_moment is not None:
        mask &= ~lay.placed_mask(prev_moment, prev_position)       # exactly what the earlier file held: a row is in one file only
    idx = np.flatnonzero(mask)
    t = lay.known[idx]
    idx = idx[np.lexsort((idx, t))]
    chunk = chunk or max(500, SINCE_CELLS // max(1, len(lay.columns)))          # about two million cells in memory at a time
    for b in range(0, len(idx), chunk):
        part = idx[b:b + chunk]
        rows = lay.rows_at(part)
        yield [{"id": plane_id(key, int(i)), "known_at_ns": int(lay.known[i]), "row": r} for i, r in zip(part, rows)]


def plane_since(src, day, prev_moment, moment, ps, only=None, position=None, prev_position=None):
    """{layer key: [{"id", "known_at_ns", "row"}]}: `plane_since_layer` for every placed layer, whole in memory (for a question
    whose rows are few; the door writes them a chunk at a time)."""
    return {key: [r for ch in plane_since_layer(src, ps, key, prev_moment, moment, position, prev_position) for r in ch]
            for key in ps["layers"] if not only or key in only}


def plane_afterwards(src, day, moment, ps, position=None):
    """For the afterwards file, one entry for each stored layer that has anything in the afterwards layer, each id
    `afterwards:plane:<layer>:<n>`: the rows not placed at the signal's tick (later, or with no time, or of the start-up and
    stretches) as [start, end) runs, the columns of the layer's afterwards group (for EVERY row of the layer), and, where the
    layer is small, those cells copied; where copying would be large, the branch, the stored file and the rows by position
    instead, and it says so. Columns made with the program's fill rule or its fees are named in the foot."""
    import numpy as np
    out = {}

    def reference(lay, why):
        return {"branch": f"root-rows-{pk_day(ps)}", "commit": ps["commit"], "stored_file": lay.paths, "sha256": lay.sha256,
                "rows_by_position": "stored_rows gives the stored file's row of each row number in row_ranges and in afterwards:plane ids",
                "why": why}

    for key, info in ps["layers"].items():
        lay = plane_layer(src, ps["commit"], key, info["paths"])
        mask = lay.placed_mask(moment, position)
        after = np.flatnonzero(~mask)
        rng = _ranges(~mask)
        known_after = lay.known[after]
        e = {"id_prefix": f"afterwards:plane:{key}:", "rows_after": int(len(after)),
             "row_numbers": None, "row_range": rng[0] if len(rng) == 1 else None, "row_ranges": rng,
             "first_known_at_ns": int(known_after[known_after >= 0].min()) if (known_after >= 0).any() else None,
             "rows_not_placed_because": {"later_than_the_signals_tick_or_not_placed_by_its_time": int(len(after)) - lay.no_time_rows
                                         - lay.excluded_rows, "no_time_on_the_row": lay.no_time_rows,
                                         "of_the_start_up_or_a_stretch": lay.excluded_rows},
             "columns_in_the_packet": lay.columns, "columns_afterwards_for_every_row": lay.columns_afterwards,
             "stored_rows": _stored_runs(lay),     # [row number, stored row, rows in step]: every id stays addressable in the file
             "source": {"commit": ps["commit"], "paths": info["paths"], "sha256": info["sha256"]}}
        if lay.columns_afterwards:
            if lay.n <= AFTERWARDS_COPY_ROWS:
                rows = lay.rows_at(range(lay.n), columns=lay.columns_afterwards)
                e["rows"] = [{"id": f"afterwards:plane:{key}:{i}", "row": r} for i, r in enumerate(rows)]
            else:
                e["by_reference"] = reference(lay, f"{lay.n} rows by {len(lay.columns_afterwards)} afterwards columns: kept in the "
                                                   "stored file, not copied; named by branch, file and row position")
        out[key] = e
    for key, rows, why in ps["not_placed"]:
        lay = plane_layer(src, ps["commit"], key, [p for p in () ] or _paths_of(src, ps, key)) if rows is not None else None
        if why == PLANE_OUT_WHY:
            continue                                     # the program's fill rule or fees: in neither place, named in the foot
        e = {"id_prefix": f"afterwards:plane:{key}:", "rows_after": rows, "row_numbers": None, "row_range": None,
             "row_ranges": [[0, rows]] if rows else [], "first_known_at_ns": None, "why_not_placed": why,
             "source": {"commit": ps["commit"]}}
        if lay is not None:
            e["columns_afterwards_for_every_row"] = lay.columns_afterwards
            e["source"] = {"commit": ps["commit"], "paths": lay.paths, "sha256": lay.sha256}
            e["stored_rows"] = _stored_runs(lay)
            if lay.n <= AFTERWARDS_COPY_ROWS:
                rr = lay.rows_at(range(lay.n), columns=lay.columns_afterwards)
                e["rows"] = [{"id": f"afterwards:plane:{key}:{i}", "row": r} for i, r in enumerate(rr)]
            else:
                e["by_reference"] = reference(lay, f"{lay.n} rows: kept in the stored file, not copied; named by branch, file "
                                                   "and row position")
        out[key] = e
    for p in ps["receipt_paths"]:        # each receipt and picture of the branch, by its path
        out[p] = {"id_prefix": f"afterwards:plane:{p}:", "rows_after": None, "row_numbers": None, "row_range": None,
                  "first_known_at_ns": None, "why_not_placed": RECEIPT_WHY, "source": {"commit": ps["commit"], "path": p}}
    return out


def pk_day(ps):
    """The yyyymmdd of the branch a plane state was read from (from the paths of its layers)."""
    for info in ps["layers"].values():
        m = re.search(r"-(20\d{6})", info["paths"][0])
        if m:
            return m.group(1)
    return "?"


def _paths_of(src, ps, key):
    return [p for p in src.names(ps["commit"]) if plane_key(p) == key]


def _is_range(a):
    return len(a) and int(a[-1]) - int(a[0]) + 1 == len(a)


AFTERWARDS_NOTICE = ("nothing in this file may be given to a decider at the instant it decides; it is for learning after "
                     "the fact")


def afterwards_layers(store, day, moment, planes=(), plane_after=None, journal_rows=None, sequence=None):
    """What ROOT stores for the trade day that is AFTER the moment or became known only after it, for learning after the
    fact (Greg, 2026-11-24). NEVER read into a brief, NEVER passed to a decider's `decide`: it is written beside a
    question and nowhere else. Each row has its own id (all start `afterwards:`, so none can pass as an id of a packet)
    and its time where the store holds one. `planes` is `planes_named`'s list: a stored plane's rows later than the
    moment cannot be split here while its parquet is not in the checkout, and each is named with that reason."""
    of_day, _ = _day_dipoles(store, day)
    cells = {"AFTERWARDS": [], "HELD_BACK": []}
    for n in of_day:
        pinned = n["attrs"]["pinned"]
        for group, cols in (("AFTERWARDS", dp.AFTERWARDS), ("HELD_BACK", dp.HELD_BACK)):
            for c in cols:
                if c in pinned:
                    cells[group].append({"id": f"afterwards:dipole:{n['id']}/{c}", "column": c, "value": pinned[c],
                                         "event": n["id"], "event_known_at_ns": dp._known_ns(n), "why": cols[c]})
    later = [{"id": f"afterwards:dipole:{n['id']}", "known_at_ns": dp._known_ns(n), "pinned": n["attrs"]["pinned"]}
             for n in of_day if not (dp._known_ns(n) < moment and dp._birth_ns(n) + dp.NS_PER_SECOND <= moment)]
    peaks = [{"id": f"afterwards:{n['id']}", "high_eastern": n["attrs"]["high_eastern"], "known_at_ns": None,
              "pinned": n["attrs"]["pinned"],
              "why": "the graph holds the time of a peak's high, not when it became known"}
             for n in store.nodes("Peak") if n["attrs"].get("trade_day") == day]
    claim_ns, trials = _claim_known_ns(store), _trials(store)
    figures = {
        "why": "figures of the whole trade day, or of what was written or became known after the moment: never in a packet",
        "peaks_of_the_trade_day": len(peaks),
        "dipole_events_made_known_at_or_after_the_moment": len(later),
        "claims_written_after_the_moment_or_undated": sum(1 for k in claim_ns if k is None or k > moment),
        "trials_of_the_experiment_record": {
            "name_this_trade_day": sum(1 for t in trials if (t.get("environment") or {}).get("trade_day") == day),
            "name_no_trade_day": sum(1 for t in trials if not (t.get("environment") or {}).get("trade_day"))},
        "runs_of_this_tape": {r: {"orders": v["orders"], "fills": v["fills"]}       # each run its own; the packet's own run too
                              for r, v in sorted(_order_runs(store).items()) if day in v["days"]}}
    figures["number_of_runs_of_this_tape"] = len(figures["runs_of_this_tape"])      # the foot gives no number: it is here
    if journal_rows is not None and sequence is not None:
        prior = [r for r in journal_rows if r["sequence"] < sequence]
        figures["earlier_question_rows_with_no_usable_time_or_later"] = sum(
            1 for r in prior if r["kind"] == "question" and not (r.get("received") is not None and r["received"] <= moment
                                                                and r.get("signal_sequence") is not None
                                                                and r["signal_sequence"] < sequence))
        figures["rows_of_lower_sequence_known_after_the_moment"] = sum(
            1 for r in prior if r["kind"] != "question" and not (known_at(r) is not None and known_at(r) <= moment))
    return {"known_only_afterwards": True, "notice": AFTERWARDS_NOTICE, "trade_day": day, "moment_ns": moment,
            "figures_left_out_of_the_packet": figures,
            "dipole_cells_afterwards_columns": cells["AFTERWARDS"], "dipole_cells_held_back_columns": cells["HELD_BACK"],
            "dipole_events_made_known_at_or_after_the_moment": later, "peaks": peaks,
            "stored_planes_rows_later_than_the_moment_not_split": [
                {"layer": n, "rows": r, "reason": w} for n, r, w in planes],
            "stored_planes": plane_after or {}}


def afterwards_check(doc, moment) -> list[str]:
    """Every breach of the afterwards file's own rule; empty when none: it says so, and holds only after-the-fact
    columns, events not yet known at the moment, and Peaks."""
    out = []
    if doc.get("known_only_afterwards") is not True or doc.get("notice") != AFTERWARDS_NOTICE:
        out.append("the file does not open with known_only_afterwards and its notice")
    if doc.get("moment_ns") != moment:
        out.append("the file is of another moment")
    for key, groups in (("dipole_cells_afterwards_columns", dp.AFTERWARDS), ("dipole_cells_held_back_columns", dp.HELD_BACK)):
        for r in doc.get(key, []):
            if r["column"] not in groups:
                out.append(f"{r['id']}: column {r['column']} is not of the group {key}")
    for r in doc.get("dipole_events_made_known_at_or_after_the_moment", []):
        if r["known_at_ns"] < moment and r["pinned"].get("native_birth_ns") is not None and \
                int(r["pinned"]["native_birth_ns"]) + dp.NS_PER_SECOND <= moment:
            out.append(f"{r['id']}: was known before the moment, so it is not an after-the-fact row")
    for name, lay in (doc.get("stored_planes") or {}).items():
        if not str(lay.get("id_prefix", "")).startswith("afterwards:plane:"):
            out.append(f"{name}: the plane's ids must start with afterwards:plane:")
        if lay.get("rows_after") is not None and not isinstance(lay.get("rows_after"), int):
            out.append(f"{name}: rows_after is not a count")
    for key in ("dipole_cells_afterwards_columns", "dipole_cells_held_back_columns",
                "dipole_events_made_known_at_or_after_the_moment", "peaks"):
        for r in doc.get(key, []):
            if not str(r.get("id", "")).startswith("afterwards:"):
                out.append(f"{r.get('id')}: an id of this file must start with afterwards:")
    return out

def q_line(row: dict) -> dict:
    """One earlier question row of the run: the two lines it carried, known at its own tape time."""
    seq = row.get("signal_sequence")
    lines = row.get("lines") if isinstance(row.get("lines"), dict) else None

    def one(name):
        ln = lines.get(name) if lines else None
        return "not given" if not isinstance(ln, dict) else ("empty" if ln.get("value") is None else _v(ln["value"]))
    src = f"q:{seq}"
    return {"section": "earlier_q", "source": src, "sequence": seq, "run": row.get("run"),
            "known_at_ns": row.get("received"), "basis": "tape receive time", "row_kind": "question",
            "text": f"{src} | rule={row.get('rule')}; side={row.get('side')}; dipole={one('dipole')}; "
                    f"exhaustion={one('exhaustion')}"}


# ---- build ----------------------------------------------------------------------------------------------

def _digits(n):  # a number's width, for the reserved size of the foot
    return len(str(n))


def build(journal_rows, sequence, budget=None, *, store, platform_dir=None, trials=None, question=None, planes=None) -> dict:
    # no budget: nothing is cut (the room is larger than any text); a budget an old caller gives is held and what it cut is said
    budget_chars = sys.maxsize if budget is None else budget * dp.CHARS_PER_TOKEN
    prior = [r for r in journal_rows if r["sequence"] < sequence]          # nothing at or after is read
    sig = next((r for r in journal_rows if r["sequence"] == sequence), None)
    if sig is None or sig["kind"] != "signal" or sig.get("action") != "open":
        raise ValueError(f"journal sequence {sequence} is not an opening signal")
    moment, run, rule = sig["received"], sig["run"], sig["rule"]
    moment_position = sig.get("position") if isinstance(sig.get("position"), int) else None   # the signal's own place on the tape
    day = trade_day_of(moment)
    first_recorded = min((r["recorded_ns"] for r in prior + [sig] if r.get("recorded_ns") is not None), default=None)

    use_planes = question is not None and planes is not None      # `planes`: a PlaneSource (the branch of the trade day)
    qsections = QUESTION_SECTIONS + (("planes",) if use_planes else ())
    sections = (qsections + SECTIONS) if question is not None else SECTIONS
    variable = (qsections + VARIABLE) if question is not None else VARIABLE
    lines = {s: [] for s in sections}
    sl = row_line(sig, run)
    sl.update(section="signal")
    lines["signal"].append(sl)
    rl, why_no_rule = (None, "the signal row names no rule_commit")
    if sig.get("rule_commit") and first_recorded is not None:
        rl, why_no_rule = rule_line(rule, sig["rule_commit"], platform_dir, first_recorded)
    if rl:
        lines["rule"].append(rl)

    known, other_kinds, open_profit_rows = [], {}, 0
    for r in prior:
        k = known_at(r)
        by_now = k is not None and k <= moment
        if by_now and any(x in r for x in LEFT_OUT):
            open_profit_rows += 1
        if r["kind"] not in ROW_FIELDS:
            if by_now and r["kind"] != "question":            # question rows have their own section (earlier_q); any other kind is counted in the foot
                other_kinds[r["kind"]] = other_kinds.get(r["kind"], 0) + 1
            continue
        if by_now:
            known.append(r)
    cand = {"same_rule": [], "other_rules": []}
    for r in sorted(known, key=lambda r: (known_at(r), r["sequence"]), reverse=True):
        ln = row_line(r, run)
        sec = "same_rule" if r.get("rule") == rule else "other_rules"
        ln["section"] = sec
        cand[sec].append(ln)
    q_meta, slayers, plane_out, ps = None, [], [], None
    if question is not None:
        st = question.get("state")
        cand["data_at_signal"], q_meta = state_lines(question, moment) if isinstance(st, dict) else ([], None)
        cand["earlier_q"] = []
        for r in sorted((r for r in prior if r["kind"] == "question"), key=lambda r: (r.get("received") or 0,
                                                                                  r["sequence"]), reverse=True):
            if r.get("received") is not None and r["received"] <= moment and r.get("signal_sequence") is not None \
                    and r["signal_sequence"] < sequence:
                cand["earlier_q"].append(q_line(r))
        if isinstance(st, dict):
            for name, value in state_layer_list(st):
                slayers.append({"name": f"state.{name}", "key": name, "value": value,
                                "count": sum(1 for _ in _leaves(value))})
        ps = plane_state(planes, day, moment, moment_position) if use_planes else None
        if use_planes and ps is None:
            use_planes = False
            raise ValueError(f"the planes source holds no record branch root-rows-{day.replace('-', '')}")
        if ps is not None:
            cand["planes"] = plane_lines(planes, day, moment, ps)
            plane_out = list(ps["not_placed"]) + reads_unmatched(platform_dir, ps)
            # every calculation and read the graph names for the trade day is placed or named: a name that is neither a
            # placed layer nor already named above is named here with its own reason (a .parquet file is always named)
            have = set(ps["layers"]) | {x[0] for x in plane_out}
            plane_out += [(p, None, RECEIPT_WHY) for p in ps["receipt_paths"] if not not_for_the_packet(p)]
            plane_out += [x for x in planes_named(store, day, platform_dir) if x[0].endswith(".parquet") or x[0] not in have]
            # a layer stored apart and not placed is not named here (its name can tell how a thing ended)
            apart = set(ps["under_afterwards"])
            plane_out = [x for x in plane_out if x[0] not in apart]
        else:
            plane_out = planes_named(store, day, platform_dir)
        # no row count: the count of a stored file is a figure of the whole trade day (the afterwards file holds it)
        plane_out = [(name, None, why) for name, _rows, why in plane_out]
    # closed trades
    trades = {}
    for r in sorted(known, key=lambda r: r["sequence"]):
        if r["kind"] == "fill" and r.get("trade_id"):
            trades.setdefault((r["rule"], r["trade_id"]), []).append(r)
    closed = []
    for (trule, tid), fills in trades.items():
        held = sum(int(f["quantity"]) if f["side"] == "buy" else -int(f["quantity"]) for f in fills)
        if held == 0:
            ka = max(known_at(f) for f in fills)
            body = "; ".join(f"fill#{f['sequence']} {f['action']} {f['side']} qty={f['quantity']} "
                             f"fill_price={f['fill_price']} bid={f.get('bid')} ask={f.get('ask')} at={known_at(f)}"
                             for f in fills)
            src = "journal#" + ",".join(str(f["sequence"]) for f in fills)
            closed.append({"section": "trades", "source": src, "sequence": max(f["sequence"] for f in fills),
                           "sequences": [f["sequence"] for f in fills], "run": run, "known_at_ns": ka,
                           "basis": "tape receive time", "row_kind": "trade",
                           "text": f"{src} | trade rule={trule}; trade_id={tid} | {body}"})
    closed.sort(key=lambda l: (l["known_at_ns"], l["sequence"]), reverse=True)
    cand["trades"] = closed
    # dipoles of the trade day, through packet.py's own functions
    of_day, before = _day_dipoles(store, day)
    earlier = [n for n in of_day if dp._known_ns(n) < moment and dp._birth_ns(n) + dp.NS_PER_SECOND <= moment]
    earlier.sort(key=lambda n: (dp._known_ns(n), n["id"]), reverse=True)
    cand["dipoles"] = [{"section": "dipoles", "source": n["id"], "sequence": None, "run": None,
                        "known_at_ns": dp._known_ns(n), "basis": "native known second",
                        "row_kind": "dipole", "text": dp._line(n, before, moment)} for n in earlier]
    columns = sorted({c for n in of_day for c in n["attrs"]["pinned"]})
    held = [c for c in columns if c in dp.HELD_BACK]
    after = [c for c in columns if c in dp.AFTERWARDS]
    unplaced = [c for c in columns if c not in dp.SHOWN and c not in dp.HELD_BACK and c not in dp.AFTERWARDS]

    claims_in = sum(1 for k in _claim_known_ns(store) if k is not None and k <= moment)

    def foot(cut: dict) -> list[str]:
        out = ["NOT IN THIS PACKET:"]
        out.append("- nothing is cut: no budget was given." if budget is None else
                   "- cut for want of budget (the oldest first): " + ", ".join(f"{k} {cut[k]}" for k in variable) + ".")
        if question is not None:
            if q_meta is None:
                out.append("- the data at the signal: the question carried no state, so none is shown; the "
                           "platform said: " + _v(question.get("state_left_out")) + ".")
            else:
                shown = [l["source"] for l in lines["data_at_signal"]]
                nb = {s: sum(1 for x in shown if x.startswith(f"state:book:{s}:")) for s in ("bid", "ask")}
                out.append(f"- book levels not shown in the text{'' if budget is None else ' (cut for want of budget)'}: bid "
                           f"{cut.get('book_bid', q_meta['book_bid'] - nb['bid'])} of {q_meta['book_bid']}, ask "
                           f"{cut.get('book_ask', q_meta['book_ask'] - nb['ask'])} of {q_meta['book_ask']}; all of them, "
                           "with the queue at each level, are in state.json"
                           + ("." if q_meta["book_given"] else "; the platform gave no book at this tick."))
                names = [str(n) for n in q_meta["left_out"]]
                out.append(f"- named by the platform as left out of the state ({len(names)}): "
                           + ", ".join(names)
                           + ".")
            parts = []
            for s in sections:
                if s in ("state_layers", "planes"):
                    continue
                n = len(cand[s]) if s in cand else len(lines[s])
                parts.append(f"{s} {n - cut.get(s, 0)} of {n}")
            out.append("- layers held whole in layers.json (lines shown here of lines in all): " + ", ".join(parts)
                       + ". The state's own layers are listed above with their counts; their whole is in state.json.")
            out.append("- earlier question rows of this run with no usable time or later than the moment are not shown; the "
                       "afterwards file counts them.")
            groups = {}
            for name, _rows, why in plane_out:
                groups.setdefault(why, []).append(name)
            if RECEIPT_WHY in groups:      # each path once: its folder said once, then each file name of that folder
                by_dir = {}
                for pth in groups[RECEIPT_WHY]:
                    d, _, f = pth.rpartition("/")
                    by_dir.setdefault(d, []).append(f)
                groups[RECEIPT_WHY] = [(d + "/" if d else "") + "{" + ", ".join(fs) + "}" for d, fs in by_dir.items()]
            out.append("- kept apart for learning after the fact, and never given to a decider: the AFTERWARDS and HELD_BACK "
                       "cells of the trade day's dipole events, the dipole events made known at or after the moment and the "
                       "peaks, none of them counted here; " + (
                           "the rows of each stored plane later than the moment are kept in the afterwards file for learning, "
                           "by reference, with the plane columns kept out by rule." if ps else
                           "the rows of each stored plane later than the moment are not split (no planes source was given)."))
            if ps:
                out.append(f"- ROOT's stored planes of trade day {day}, in the sheet's order (the stored rows, "
                           f"sections {row_sections_text()} columns; then each calculation; then the lines): {len(ps['layers'])} layers are placed "
                           "above, one line each, its count the rows placed. Each is placed as tools/kgraph/known_at.py says, at or "
                           "before the signal's own tick (its time first, its tape position breaking a tie; a group that ended "
                           "is placed only strictly before the signal's nanosecond). Every column of the rows made known "
                           "since the previous question is in planes_since.json (its earlier files are named in it); a "
                           "decision may name any id plane:<layer>:<row number> of a placed row.")
                kept = [f"{k} ({len(i['columns_afterwards'])}+{len(i['columns_out'])})"
                        for k, i in ps["layers"].items() if i["columns_afterwards"] or i["columns_out"]]
                out.append("- columns of a placed layer not in this packet (afterwards columns, and those made with the program's fill rule or fees): the afterwards "
                           "group is kept whole in the afterwards file and joined to every decision, those made with the fill rule or fees are in "
                           "neither: "
                           + (", ".join(kept) or "none") + ".")
                stretched = [k for k, i in ps["layers"].items() if i["excluded_rows_by_the_moment"]]
                out.append(f"- {PLANE_STRETCH_WHY}: " + (", ".join(stretched) or "none") + ".")
                out.append(f"- {NAMED_ELSEWHERE}.")
                out.append(f"- not placed, each for its reason ({len(plane_out)} named here), and none is read into this packet:")
            else:
                out.append(f"- ROOT's stored planes of trade day {day}: none is placed in this packet, each for the reason "
                           "given and none read:")
            for why, names in groups.items():
                out.append(f"  - {why}: " + ", ".join(names) + ".")
            out.append("- from the planes, never in a packet whatever the file: AFTERWARDS columns (what happened after "
                       "an event) and the HELD_BACK columns named below, and every Peak.")
        if not rl:
            out.append(f"- the rule's text: {why_no_rule}.")
        out.append("- every other run of the same tape: their orders and fills of this stretch may hold its future; none is "
                   "shown or counted here.")
        out.append("- peaks: every Peak is out; the graph does not hold the time a peak became known.")
        out.append(f"- claims: {claims_in} are known by the moment; those whose source files were written after it, or "
                   "whose date is not known, are out and not counted here; none is shown (claims are not a section of this "
                   "packet yet).")
        out.append("- trials of the experiment record on this tape are not shown or counted here.")
        out.append(f"- open_profit and highest_open_profit: on {open_profit_rows} earlier rows and shown on none; "
                   "later rows are not read.")
        out.append("- rows of lower sequence known after the moment are not shown; the afterwards file counts them.")
        if other_kinds:
            out.append("- earlier rows of a kind the packet carries no fields for, not shown: " + ", ".join(f"{n} of kind {k}" for k, n in sorted(other_kinds.items())) + ".")
        out.append("- dipole events made known at or after the moment are not shown.")
        out.append("- held back until Greg says which reading governs: " + ", ".join(held) + ".")
        out.append("- what happened afterwards, the answer key: " + ", ".join(after) + ".")
        if unplaced:
            out.append("- columns nobody has placed yet, hidden until someone does: " + ", ".join(unplaced) + ".")
        return out

    head = [f"PACKET {PATH_NAME} | run {run} | signal sequence {sequence} | rule {rule} | trade day {day} | "
            f"moment {moment} ns (tape receive time of the signal). Each line: source | fields. "
            "Every line was known at or before the moment."]
    fixed = list(head)
    for s in ("signal", "rule"):
        fixed += [HEADINGS[s]] + [l["text"] for l in lines[s]]
    for s in variable:
        fixed.append(HEADINGS[s])
    layered = question is not None
    forced = {}
    if layered:
        # no layer is reduced to nothing: the first line of each (the dipole and the exhaustion line of the data at
        # the signal) are in the text before any share is given out
        for s in variable:
            if s != "state_layers" and cand[s]:
                forced[s] = len(cand[s]) if s == "planes" else 2 if s == "data_at_signal" else 1
                lines[s] += cand[s][:forced[s]]
                fixed += [l["text"] for l in lines[s]]
        gens = []
        for L in slayers:
            known = {"known_at_ns": state_known_at(question.get("state")), "basis": STATE_BASIS, "row_kind": "state",
                     "sequence": None, "run": None, "section": "state_layers", "layer": L["name"]}
            hdr = dict(known, source=f"layer:{L['name']}",
                       text=f"layer:{L['name']} | {L['count']} lines in all; the head is shown here and the whole is in "
                            f"state.json under {' > '.join(L['key'].split('.'))}")
            it = _leaves(L["value"])
            first = next(it, None)
            lines["state_layers"].append(hdr)
            fixed.append(hdr["text"])
            rows = []
            if first is not None:
                ln = dict(known, source=state_row_id(L["key"], first[0]),
                          text=state_row_text(L["key"], first[0], first[1]))
                lines["state_layers"].append(ln)
                fixed.append(ln["text"])
            gens.append((L, it, known))
    full = {k: len(cand[k]) for k in variable if k != "state_layers"}
    full["state_layers"] = sum(max(L["count"] - 1, 0) for L in slayers)
    if use_planes:
        full["planes"] = 0
    if q_meta is not None:
        full.update(book_bid=q_meta["book_bid"], book_ask=q_meta["book_ask"])
    fixed += foot(full)
    # the foot's "N of M" per section prints the shown count, 0 here and up to M in the end: reserve its width
    shown_width = sum(_digits(len(cand[s]) if s in cand else len(lines[s])) - 1
                      for s in sections if s not in ("state_layers", "planes"))
    left = budget_chars - len("\n".join(fixed)) - shown_width - 2
    if left < 0:
        raise ValueError(f"budget {budget} tokens is below the fixed part of the packet ({-left} characters short)")
    cut = {"planes": 0} if use_planes else {}

    def fill(s, share):
        used = 0
        for ln in cand[s][len(lines[s]):]:
            if used + len(ln["text"]) + 1 > share:
                break
            lines[s].append(ln)
            used += len(ln["text"]) + 1
        cut[s] = len(cand[s]) - len(lines[s])
        return used

    def fill_state_layers(share):
        used, shown_rows = 0, 0
        for i, (L, it, known) in enumerate(gens):
            mine = (share - used) // (len(gens) - i)
            got = 0
            for path, value in it:
                ln = dict(known, source=state_row_id(L["key"], path), text=state_row_text(L["key"], path, value))
                if got + len(ln["text"]) + 1 > mine:
                    break
                lines["state_layers"].append(ln)
                got += len(ln["text"]) + 1
            used += got
        shown = sum(1 for l in lines["state_layers"] if not l["source"].startswith("layer:"))
        cut["state_layers"] = sum(L["count"] for L in slayers) - shown
        return used
    if layered:
        room = int(left * STATE_SHARE)
        for i, s in enumerate(QUESTION_SECTIONS):
            used = fill_state_layers(room // (len(QUESTION_SECTIONS) - i)) if s == "state_layers" else \
                fill(s, room // (len(QUESTION_SECTIONS) - i))
            room -= used
            left -= used
        if q_meta is not None:
            for s in ("bid", "ask"):
                cut[f"book_{s}"] = q_meta[f"book_{s}"] - sum(1 for l in lines["data_at_signal"]
                                                              if l["source"].startswith(f"state:book:{s}:"))
    for i, s in enumerate(VARIABLE):
        left -= fill(s, left // (len(VARIABLE) - i))
    if layered:     # each state layer's head stands under its own header
        order = {L["name"]: i for i, L in enumerate(slayers)}
        lines["state_layers"].sort(key=lambda l: order[l["layer"]])
    pk = {"path": PATH_NAME, "run": run, "sequence": sequence, "rule": rule, "trade_day": day,
          "moment_ns": moment, "moment_position": moment_position, "budget_tokens": budget, "head": head, "lines": [l for s in sections for l in lines[s]],
          "foot": foot(cut), "cut": cut,
          "lines_in": {s: len(lines[s]) for s in sections}}
    if question is not None:
        state = question.get("state")
        pk["sections"] = list(sections)
        pk["state"], pk["flow_lines"], pk["exchange_ns"] = state, question.get("lines"), question.get("exchange_ns")
        layers = {}
        for s in sections:
            if s in ("state_layers", "planes"):
                continue
            rows = cand[s] if s in cand else lines[s]
            layers[s] = {"count": len(rows), "in_text": len(lines[s]), "where": "layers.json", "rows": rows}
        for L in slayers:
            shown = sum(1 for l in lines["state_layers"] if l.get("layer") == L["name"] and not l["source"].startswith("layer:"))
            layers[L["name"]] = {"count": L["count"], "in_text": shown, "where": "state.json"}
        if ps is not None:
            for key, info in ps["layers"].items():
                layers[f"plane:{key}"] = {"count": info["count"], "in_text": 1 if info["count"] else 0, "where": "planes_since.json",
                                          "ids": f"plane:{key}:<row number of a placed row>"}
            pk["planes"] = {k: {"count": i["count"]} for k, i in ps["layers"].items()}
            pk["plane_ids"] = {k: {"count": i["count"], "ranges": i["ranges"]} for k, i in ps["layers"].items()}
            pk["plane_source"] = {"commit": ps["commit"], "layers": {k: {"paths": i["paths"], "sha256": i["sha256"],
                                                                         "columns": i["columns"],
                                                                         "columns_afterwards": i["columns_afterwards"],
                                                                         "columns_out": i["columns_out"]}
                                                                     for k, i in ps["layers"].items()}}
        pk["layers"] = layers
        pk["planes_not_placed"] = [{"layer": n, "rows": r, "reason": w} for n, r, w in plane_out]
        pk["question_state"] = {"sequence": question.get("sequence"), "tape_received_ns": question.get("tape_received_ns"),
                                "state_known_at_tape_ns": _g(state, "known_at_tape_ns"),
                                "state_sha256": None if state is None else state_sha256(state)}
    pk["text"] = render(pk)
    pk["tokens_estimated"] = dp.estimate_tokens(pk["text"])
    pk["sha256"] = hashlib.sha256(pk["text"].encode("utf-8")).hexdigest()
    pk["not_in_packet"] = pk["foot"]
    return pk


def render(pk: dict) -> str:
    out = list(pk["head"])
    for s in pk.get("sections", SECTIONS):
        out.append(HEADINGS[s])
        out += [l["text"] for l in pk["lines"] if l["section"] == s]
    return "\n".join(out + pk["foot"]) + "\n"


# ---- the check ------------------------------------------------------------------------------------------

def late_cells(row, moment, position=None, rounded=()):
    """(columns holding an instant after the moment, columns holding a place on the tape after the signal's tick), read through
    lists and structs to every cell. A place is a number under a name that says position (not a count of them or what was kept);
    with no position given no place is judged. A column named in `rounded` holds its instant as it was stored, rounded to a
    double: it is late only when the two still differ as doubles (every other column is compared to the nanosecond)."""
    instants, places = [], []

    def walk(name, v, place):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(name, x, place or _is_place(str(k)))
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(name, x, place)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            if EPOCH_LO <= v < EPOCH_HI:
                if (float(v) > float(moment)) if name in rounded else v > moment:
                    instants.append(name)
            elif place and position is not None and v > position:
                places.append(name)

    for c, v in row.items():
        walk(c, v, _is_place(c))
    return sorted(set(instants)), sorted(set(places))


def _is_place(name):
    return "position" in name and not re.search("count|kept", name)


def _late_words(key, who, row, moment, position) -> list[str]:
    entry = ka.placing_entry(key)
    instants, places = late_cells(row, moment, position, entry.get("rounded", ()) if entry else ())
    return ([f"{who}: holds an instant after the moment in {', '.join(instants)}"] if instants else []) + (
        [f"{who}: holds a place on the tape after the signal's tick in {', '.join(places)}"] if places else [])


def plane_leak(pk, src) -> list[str]:
    """Breaches in the planes of a packet, read again from the stored files: every plane line is one placed row, its
    text is that row's, no instant the row holds is after the moment, and the layer's count is the number of its rows at or
    before the signal's own tick (its time first, its tape position breaking a tie; a strict group strictly before it)."""
    out, moment, position = [], pk["moment_ns"], pk.get("moment_position")
    source = pk.get("plane_source") or {}
    for ln in (l for l in pk["lines"] if l.get("section") == "planes"):
        key, n = ln["plane"], ln["plane_row"]
        info = (pk.get("plane_ids") or {}).get(key)
        if info is None or key not in source.get("layers", {}):
            out.append(f"{ln['source']}: a plane the packet does not list")
            continue
        lay = plane_layer(src, source["commit"], key, source["layers"][key]["paths"])
        if lay.sha256 != source["layers"][key]["sha256"]:
            out.append(f"{key}: the stored file is not the one the packet was built on")
        mask = lay.placed_mask(moment, position)
        real = int(mask.sum())
        if real and int(mask.nonzero()[0][-1]) != real - 1:        # the placed rows are the numbers 0 to real - 1
            out.append(f"{key}: its rows are not numbered in the order they became known (a placed row has number "
                       f"{int(mask.nonzero()[0][-1])}, {real} rows are placed)")
        if real != info["count"] or _ranges(mask) != [list(r) for r in info["ranges"]]:
            out.append(f"{key}: the packet counts {info['count']} placed rows, the stored file has {real} at or before the "
                       f"signal's own tick ({moment}, position {position})")
        if n is None:
            continue
        if not (0 <= n < lay.n) or not bool(mask[n]):
            out.append(f"{ln['source']}: row {n} of {key} is known at {int(lay.known[n]) if 0 <= n < lay.n else None}, not at or "
                       f"before the signal's own tick ({moment}, position {position})")
            continue
        out += _late_words(key, ln["source"], lay.row(n), moment, position)
        if plane_row_text(lay, key, n).split(" | ", 1)[1] not in ln["text"]:
            out.append(f"{ln['source']}: the line is not that stored row")
        if ln["known_at_ns"] != int(lay.known[n]):
            out.append(f"{ln['source']}: known-at {ln['known_at_ns']} is not the row's own {int(lay.known[n])}")
    return out


def plane_since_header_check(doc, moment) -> list[str]:
    out = []
    if doc.get("moment_ns") != moment:
        out.append("planes_since.json is of another moment")
    return out


def plane_since_masks(key, doc, moment, src, source):
    """(lay, placed at this tick, placed at the previous question's tick or None), or (None, None, None) with no source."""
    if src is None or source is None or key not in source["layers"]:
        return None, None, None
    prev = doc.get("since_moment_ns")
    lay = plane_layer(src, source["commit"], key, source["layers"][key]["paths"])
    mask = lay.placed_mask(moment, doc.get("moment_position"))
    pmask = None if prev is None or doc.get("since_position") is None else lay.placed_mask(prev, doc["since_position"])
    return lay, mask, pmask


def plane_since_rows_check(key, rows, doc, moment, src=None, source=None, masks=None) -> list[str]:
    """Breaches of one layer's rows of a planes_since.json: every row at or before the signal's own tick (its known-at and every
    instant it holds), its id the layer's own row number; with the source, the row is re-read and equal and its placing is
    re-made (placed at this tick, not placed at the previous question's)."""
    out = []
    prev, position = doc.get("since_moment_ns"), doc.get("moment_position")
    lay, mask, pmask = masks if masks is not None else plane_since_masks(key, doc, moment, src, source)
    ids = []
    for r in rows:
        who = r.get("id")
        if r.get("known_at_ns") is None or r["known_at_ns"] > moment:
            out.append(f"{who}: known at {r.get('known_at_ns')}, after the moment {moment}")
        if prev is not None and r.get("known_at_ns") is not None and (
                r["known_at_ns"] < prev or (r["known_at_ns"] == prev and doc.get("since_position") is None)):
            out.append(f"{who}: known at {r['known_at_ns']}, not after the previous question's moment {prev}")
        out += _late_words(key, who, r.get("row") or {}, moment, position)
        m = re.fullmatch(r"plane:(.+):(\d+)", str(who))
        if not m or m.group(1) != key:
            out.append(f"{who}: not an id of layer {key}")
        elif lay is not None:
            ids.append((int(m.group(2)), r))
    if ids:
        part = ids
        got = lay.rows_at([n for n, _ in part])
        for (n, r), g in zip(part, got):
            who = r["id"]
            if g != r["row"] or int(lay.known[n]) != r["known_at_ns"]:
                out.append(f"{who}: not the stored row")
            if not bool(mask[n]):
                out.append(f"{who}: not at or before the signal's own tick (time {moment}, position {position})")
            if pmask is not None and bool(pmask[n]):
                out.append(f"{who}: at or before the previous question's own tick (time {prev}, position {doc['since_position']})")
    return out


def plane_since_check(doc, moment, src=None, source=None) -> list[str]:
    """Breaches of a planes_since.json: every row at or before the signal's own tick (its known-at and every instant it holds),
    its id the layer's own row number; with the source, the row is re-read and equal."""
    out = plane_since_header_check(doc, moment)
    for key, rows in (doc.get("layers") or {}).items():
        out += plane_since_rows_check(key, rows, doc, moment, src, source)
    return out


# what a whole-trade-day figure looks like when it is written into a packet's text
WHOLE_DAY_FIGURES = tuple(re.compile(p) for p in (
    r"\(\d+ rows\)", r"peaks: \d", r"\d+ (AFTERWARDS|HELD_BACK) cells", r"\d+ dipole events made known",
    r"dipole events made known at or after the moment: \d", r"\d+ orders and \d+", r"claims: \d+ are out",
    r"\d+ name this trade day", r"known after the moment: \d", r"later than the moment: \d"))


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


def afterwards_leak(pk, planes=None) -> list[str]:
    """Every path or layer of the trade day stored apart that no entry places in the packet, every numbered picture and every
    whole-trade-day count, in the text or in anything a decider's program is handed (every field but `plane_ids` and
    `plane_source`, which it is not handed). The names are read from the branch when a plane source is given."""
    handed = list(_strings({k: v for k, v in pk.items() if k not in ("plane_ids", "plane_source")}))
    out = []
    if any(AFTERWARDS_DIR in s for s in handed):
        out.append("a path under afterwards/ is in what a decider is handed")
    for p in pk.get("planes_not_placed") or []:
        if p.get("rows") is not None:
            out.append(f"{p.get('layer')}: a row count of the whole trade day ({p['rows']}) is in what a decider is handed")
    foot = "\n".join(pk.get("foot") or [])
    for figure in WHOLE_DAY_FIGURES:
        hit = figure.search(foot)
        if hit:
            out.append(f"a figure of the whole trade day is in the packet's foot: {hit.group(0)!r}")
    source = pk.get("plane_source")
    if planes is not None and source:
        names = planes.names(source["commit"])
        placed = set(pk.get("planes") or {})
        hidden = {p.rpartition("/")[2] for p in names if NUMBERED_PICTURE.search(p)}
        for p in names:
            if under_afterwards(p):
                if p.endswith(PLANE_RECEIPTS):
                    hidden.add(p.rpartition("/")[2])
                elif plane_key(p) not in placed:
                    hidden.add(plane_key(p))
        hidden -= {p.rpartition("/")[2] for p in names if p.endswith(PLANE_RECEIPTS) and not not_for_the_packet(p)}
        words = {w.rstrip(".") for s in handed for w in re.findall(r"[\w.+-]+", s)}
        out += [f"{name}: a name of a file the packet may not name is in what a decider is handed" for name in sorted(words & hidden)]
    return out


def leakage_check(pk: dict, *, store=None, journal_rows=None, planes=None) -> list[str]:
    """Every breach of the rule in a built packet, one line each; empty when there is none."""
    out, moment, seq, run = [], pk["moment_ns"], pk["sequence"], pk["run"]
    if pk["text"] != render(pk):
        out.append("the packet's text is not what its lines and foot render to")
    out += afterwards_leak(pk, planes)
    by_seq = {r["sequence"]: r for r in (journal_rows or [])}
    allowed = pk.get("sections", SECTIONS)
    qs = pk.get("question_state")
    if qs is not None:
        for what, t in (("the state's known_at_tape_ns", qs.get("state_known_at_tape_ns")),
                        ("the question's tape_received_ns", qs.get("tape_received_ns"))):
            if qs.get("state_sha256") is None and what.startswith("the state"):
                continue
            if t != moment:
                out.append(f"{what} is {t}, not the signal's moment {moment}: the state is from another tick "
                           f"(state known at {qs.get('state_known_at_tape_ns')}, question received at "
                           f"{qs.get('tape_received_ns')}, signal at {moment})")
        if qs.get("sequence") != seq:
            out.append(f"the question is sequence {qs.get('sequence')}, not the signal's {seq}")
        st = pk.get("state")
        if isinstance(st, dict):                  # the state handed in is read again, not the copies build made of it
            if state_sha256(st) != qs.get("state_sha256"):
                out.append("the state in the packet is not the state its state_sha256 names")
            if state_known_at(st) != qs.get("state_known_at_tape_ns"):
                out.append(f"the state's own known_at_tape_ns is {state_known_at(st)}, the packet says {qs.get('state_known_at_tape_ns')}")
            for name, value in state_layer_list(st):
                lay = (pk.get("layers") or {}).get(f"state.{name}")
                n = sum(1 for _ in _leaves(value))
                if lay is None or lay.get("count") != n:
                    out.append(f"state layer state.{name}: {n} leaves in the state, "
                               f"{'no such layer' if lay is None else lay.get('count')} in the packet")
    for name, lay in (pk.get("layers") or {}).items():
        if lay.get("where") not in ("layers.json", "state.json", "planes_since.json"):
            out.append(f"layer {name}: no place is named for the rest of it")
        if lay.get("in_text", 0) > lay.get("count", 0):
            out.append(f"layer {name}: more lines in the text than it holds")
    seen = {(l.get("section"), l.get("source")) for l in pk["lines"]}
    every = list(pk["lines"]) + [r for lay in (pk.get("layers") or {}).values() for r in lay.get("rows", [])
                                 if (r.get("section"), r.get("source")) not in seen]
    by_q = {r.get("signal_sequence"): r for r in (journal_rows or []) if r.get("kind") == "question"}
    if planes is not None and pk.get("plane_source"):
        out += plane_leak(pk, planes)
    for ln in every:
        who = ln.get("source")
        sec = ln.get("section")
        if sec not in allowed:
            out.append(f"{who}: section {sec!r} is not one of the packet's")
            continue
        if ln.get("basis") == "fixed before the run began":
            if sec != "rule":
                out.append(f"{who}: only the rule line may be known before the run began")
            elif not (ln.get("committed_ns") is not None and ln.get("run_first_recorded_ns") is not None
                      and ln["committed_ns"] < ln["run_first_recorded_ns"]):
                out.append(f"{who}: the rule's commit ({ln.get('committed_at')}) is not before the run began")
            continue
        k = ln.get("known_at_ns")
        if k is None:
            out.append(f"{who}: no known-at time")
        elif sec == "signal":
            if k != moment:
                out.append(f"{who}: the signal's own known-at {k} is not the moment {moment}")
        elif k > moment:
            out.append(f"{who}: known at {k}, after the moment {moment}")
        if sec == "planes":
            continue
        if sec in ("data_at_signal", "state_layers"):
            if k != moment:
                out.append(f"{who}: a line of the state is known at {k}, not the signal's own tick {moment}")
            continue
        if sec == "earlier_q":
            if ln.get("sequence") is None or ln["sequence"] >= seq:
                out.append(f"{who}: the earlier signal {ln.get('sequence')} is not below the signal's {seq}")
            row = by_q.get(ln.get("sequence"))
            if journal_rows and row is None:
                out.append(f"{who}: no question row of the journal has signal_sequence {ln.get('sequence')}")
            elif journal_rows and (q_line(row)["text"] != ln["text"] or row.get("received") != k):
                out.append(f"{who}: the line is not its journal question row's lines")
            continue
        if sec == "dipoles":
            if store is not None:
                node = store.node(who)
                if node is None:
                    out.append(f"{who} is a dipole line and not in the graph")
                    continue
                if dp._known_ns(node) >= moment:
                    out.append(f"{who}: made known at {dp._known_ns(node)}, not before the moment {moment}")
                if dp._birth_ns(node) + dp.NS_PER_SECOND > moment:
                    out.append(f"{who}: its birth second had not ended at the moment")
                if node["attrs"]["trade_day"] != pk["trade_day"]:
                    out.append(f"{who}: of trade day {node['attrs']['trade_day']}, not {pk['trade_day']}")
                of_day, before = _day_dipoles(store, pk["trade_day"])
                pinned = node["attrs"]["pinned"]
                for pair in ln["text"].split(" | ", 1)[1].split("; "):
                    col, eq, value = pair.partition("=")
                    if not eq or col not in dp.SHOWN:
                        out.append(f"{who}: {col!r} is not a column that may be shown")
                    elif col not in pinned or value != f"{pinned[col]}":
                        out.append(f"{who}: {col}={value} is not that event's stored cell")
                    elif col == dp.GAP_COLUMN and not dp._gap_is_known(node, before, moment):
                        out.append(f"{who}: {col} shown and the dipole before it was not yet known")
            continue
        if sec == "rule":
            continue
        # a journal line
        if ln.get("run") != run:
            out.append(f"{who}: from run {ln.get('run')}, not {run}")
        if sec != "signal":
            seqs = ln.get("sequences") or [ln.get("sequence")]
            for s in seqs:
                if s is None or s >= seq:
                    out.append(f"{who}: journal sequence {s} is not below the signal's {seq}")
        elif ln.get("sequence") != seq:
            out.append(f"{who}: the signal line is sequence {ln.get('sequence')}, not {seq}")
        if who and who.startswith(("porder:", "pfill:")) and run not in who:
            out.append(f"{who}: its id does not name this run")
        if by_seq and ln.get("row_kind") in ROW_FIELDS:
            row = by_seq.get(ln["sequence"])
            if row is None:
                out.append(f"{who}: no such row in the journal")
            else:
                want = row_line(row, run)
                if want["text"] != ln["text"] or want["known_at_ns"] != k:
                    out.append(f"{who}: the line is not its journal row's allowed fields")
    if pk["budget_tokens"] is not None and dp.estimate_tokens(pk["text"]) > pk["budget_tokens"]:
        out.append(f"the packet is {dp.estimate_tokens(pk['text'])} estimated tokens, budget {pk['budget_tokens']}")
    if pk["tokens_estimated"] != dp.estimate_tokens(pk["text"]):
        out.append(f"the packet says {pk['tokens_estimated']} estimated tokens and its text is {dp.estimate_tokens(pk['text'])}")
    return out


# ---- the command ------------------------------------------------------------------------------------------

def open_sequences(rows):
    return [r["sequence"] for r in rows if r["kind"] == "signal" and r.get("action") == "open"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--graph-dir")
    ap.add_argument("--platform")
    ap.add_argument("--run")
    ap.add_argument("--at")
    ap.add_argument("--ref")
    ap.add_argument("--journal")
    ap.add_argument("--start")
    ap.add_argument("--sequence", type=int)
    ap.add_argument("--budget", type=int, default=None, help="tokens; without it nothing is cut")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all-opens", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if bool(a.run) == bool(a.journal):
        ap.error("give --run (the record branch) or --journal (a local events.jsonl), one of the two")
    if a.all_opens == (a.sequence is not None):
        ap.error("give --sequence, or --all-opens (with --out), one of the two")
    if a.all_opens and not a.out:
        ap.error("--all-opens writes to --out")
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    platform = a.platform or str(store.data_root.parent / "paper-trading-platform")
    rows = journal_from_file(a.journal) if a.journal else journal_from_branch(store.data_root, a.run, a.at, a.ref)
    if a.start:
        start = json.loads(Path(a.start).read_text(encoding="utf-8"))
        if rows and start.get("run") != rows[0]["run"]:
            ap.error("start.json is of another run than the journal")
    seqs = open_sequences(rows) if a.all_opens else [a.sequence]
    out_lines, rc = [], 0
    for s in seqs:
        p = build(rows, s, a.budget, store=store, platform_dir=platform)
        br = leakage_check(p, store=store, journal_rows=rows)
        if a.all_opens:
            out_lines.append(json.dumps({"sequence": s, "rule": p["rule"], "tokens_estimated": p["tokens_estimated"],
                                         "lines_in": len(p["lines"]), "lines_cut": sum(p["cut"].values()),
                                         "leakage_breaches": len(br)}, sort_keys=True))
            continue
        if br:
            print("\n".join(br), file=sys.stderr)
            return 1
        if a.json:
            print(json.dumps({"sequence": s, "tokens_estimated": p["tokens_estimated"], "lines_in": len(p["lines"]),
                              "cut": p["cut"], "sha256": p["sha256"], "leakage_breaches": 0}, sort_keys=True))
        else:
            sys.stdout.write(p["text"])
    if a.all_opens:
        Path(a.out).write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return rc


if __name__ == "__main__":
    sys.exit(main())
