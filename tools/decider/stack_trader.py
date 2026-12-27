"""THE STACKS TRADED AT THE TICK, one trade at a time, from what the feed hands (the plan of the first paper run with the stacks,
B4 and the first point of B5's feed-alone trader, with its dated notes: M5, N3, N6, N7).

  python3 -m tools.decider.stack_trader --rows <daily files> --platform <paper-trading-platform checkout> --trade-day 2023-10-02
        --from-ns N --to-ns N --expect-rows N --stacks <file of stacks> --go <go file> --out <folder of the run> [--first N]

THE TRADER (`Trader`) is handed `feed_rows.Tick` objects and the stacks and nothing else: it opens no other file and nothing under
`afterwards/`; from `root.fitting_walk` it takes names and words only and builds no day of the walk. It is a RESEARCH stack's trade
as the walk makes it: LAID, not sent: a direction, an origin, a close; both readings at the quote (own; across). No order, no fill,
no platform session, no rule of the 32. Gross: no fee, no slippage, no mid price. Provisional.

WITHOUT A GO FILE every row is refused: the platform's `read_go` reads it for this program, trade day and stretch (the platform
checkout is used for that reader alone), and `feed_rows.go_limits` holds a check's go to CHECK_ROWS rows of the stretch. The feed
is built from the trade day's first row and opens the three stack layers only. Trade days 2023-10-18 and 2023-10-16 are refused
before anything is read.

THE ORDER AT A TICK: the calls handed; the closes (the one of the ten; the count turning; C14, the flip against; C15, the print
across); at an exchange event's last row a trade a part closed in this event is closed; then the lines handed at this tick.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import resource
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from root.fitting_walk import (AGAINST, BY_FLIP, BY_OPEN, BY_PRINT, BY_TEN, BY_TURNING, CLOSED_BY, FLIP_AGAINST, HIS, NONE_YET,
                               NOT_HERE, OURS, PRINT_ACROSS, TEN, TURNING, WITH, from_file, key_of, layer_words, part_words,
                               why_not_said, words_of)
from root.swing_lows import STEP_UNIT
from tools.decider import feed_rows as fr
from tools.kgraph import known_at as ka

PROGRAM = "tools.decider.stack_trader"
LAYERS = ("stack-lines", "stack-calls", "stack-closes")
REFUSED_DAYS = (dt.date(2023, 10, 18), dt.date(2023, 10, 16))
COUNT_PREFIX, STANDING_PREFIX = "flips_buying_less_selling_", "standing__"
ORIGIN_WAYS = ("bq", "x3q")                       # the ways out whose `at_the_origin__<x>` can hold a word
EMPTY = "empty"
CUT_STRETCH, CUT_DAY = "cut by the end of the stretch", "cut by the end of the trade day"
NOT_SHOWN = "built, not shown equal on a run"
TRADES_FILE, HEADER_FILE, PIECES_FILE, DIFFERENCES_FILE = "stack-trades.jsonl.gz", "header.json", "stack-pieces.json", "stack-differences.jsonl"
COUNT_NAMES = ("lines_offered", "passing", "passing_with_a_quote_missing_at_the_origin", "passing_closed_at_the_origin_or_no_life",
               "passing_while_a_trade_was_open", "passed_over_by_prove", "trades", "closed", "closed_with_no_own_side_quote", "open")


class StackStop(RuntimeError):
    """What stops a run: an alignment error, a quote that is not a whole step, a stack that cannot be read."""


def refuse_afterwards(path) -> Path:
    """Nothing under `afterwards/` is ever opened by the trader: a path that holds the word is refused."""
    if "afterwards" in Path(path).resolve().parts or "afterwards" in Path(path).parts:
        raise StackStop(f"refused: {path} lies under `afterwards/`, which the trader never opens")
    return Path(path)


def load_stacks(path) -> list:
    """[(why, stack)] of a file of stacks in the walk's form; a stack its own words refuse stops the run."""
    stacks = from_file(refuse_afterwards(path))
    for n, (_, s) in enumerate(stacks):
        why = why_not_said(s)
        if why:
            raise StackStop(f"stack {n} cannot be walked: {why}")
    return stacks


def day_end_ns(trade_day: dt.date) -> int:
    """17:00 Eastern of the trade day, in nanoseconds."""
    return int(dt.datetime.combine(trade_day, dt.time(17), ZoneInfo("America/New_York")).timestamp()) * 1_000_000_000


class Trader:
    def __init__(self, stacks: list):
        self.stacks = [s for _, s in stacks]
        self.why = [w for w, _ in stacks]
        self.open = [None] * len(stacks)                # the stack's open trade
        self.last = [(-1, -1)] * len(stacks)            # (close row, origin) of its last closed trade
        self.ref = [None] * len(stacks)                 # `prove`: (side, the quote to be opened at) remembered
        self.counts = [dict({k: 0 for k in COUNT_NAMES}, sum_own=0.0, sum_own_with_the_open_mark=0.0, sum_across=0.0,
                            sum_across_with_the_open_mark=0.0) for _ in stacks]
        self.sign, self.kept = {}, {}                   # {line: {form: sign after the last call}}, the last side kept through zero
        self.empty_cell = {}                            # {line: {form: the last call's cell was empty}}
        self.flip_to = {}                               # {(line, way): the last flip call to that way}
        self.above = {}                                 # {(line, standing, tenth): the way of the last flip at or above}
        self.came = {}                                  # {count: {call_line: the count came over at this call}}
        self.came_counts = sorted({s["count"] for s in self.stacks if ("came over",) in s["layers"]})
        self.came_side = {}                             # {count: the count's side after the last call}
        self.above_keys = sorted({l[1:4] for s in self.stacks for l in s["layers"] if l[0] == "last flip at or above"}, key=repr)
        self.first_print = None
        self.mark = None                                # (bid, ask, received) at the last event's end that held both quotes
        self.differences = []                           # a line's stored origin quote against the feed's own row

    # ------------------------------------------------------------------ reading a row
    def steps(self, raw, what: str, position: int):
        if raw is None or raw != raw:
            return None
        if raw % STEP_UNIT != 0:
            raise StackStop(f"place {position}: the {what} {raw} is not a whole price step")
        return float(raw // STEP_UNIT)

    @staticmethod
    def aligned(layer: str, column: str, row: dict, position: int):
        if row[column] != position:
            raise StackStop(f"alignment error: a row of {layer} with `{column}` {row[column]} was handed at the tick of place {position}")

    # ------------------------------------------------------------------ the calls
    def _call(self, call: dict):
        line, way = call["line"], int(call["way"])
        sign, kept = self.sign.setdefault(line, {}), self.kept.setdefault(line, {})
        empty = self.empty_cell.setdefault(line, {})
        for column, value in call.items():
            if not column.startswith(COUNT_PREFIX):
                continue
            form = column[len(COUNT_PREFIX):]
            v = None if value is None or value != value else value
            sign[form] = 0 if v is None else (v > 0) - (v < 0)
            empty[form] = v is None
            if sign[form]:
                kept[form] = sign[form]
        if call["is_a_flip"]:
            self.flip_to[(line, way)] = call
            for key in self.above_keys:
                k_line, standing, tenth = key
                if k_line == line and self.at_or_above(call, standing, tenth):
                    self.above[key] = way
        for count in self.came_counts:
            c_line, form, reading = count
            if c_line != line:
                continue
            side = sign[form] if reading == OURS else kept.get(form, 0)
            before = way * self.came_side.get(count, 0) > 0
            self.came.setdefault(count, {})[call["call_line"]] = way * side > 0 and not before
            self.came_side[count] = side

    @staticmethod
    def at_or_above(call: dict, standing: str, tenth: int) -> bool:
        v = call[STANDING_PREFIX + standing]
        return v is not None and v >= tenth / 10

    # ------------------------------------------------------------------ the layers at an origin
    def read(self, s: dict, line: dict) -> tuple:
        """(passes, readings): the count and every layer of a stack on one line, as the walk reads them at its origin. A layer
        with no reading says which kind in `kind` (`none yet`; `not on this table`; `empty`)."""
        sd, readings = int(line["side"]), []

        def put(layer, words, reading, passes, kind=None):
            said = dict(layer=layer, words=words, reading=reading, passes=bool(passes))
            if kind:
                said["kind"] = kind
            readings.append(said)

        if s["count"]:
            c_line, form, reading = s["count"]
            called = c_line in self.sign
            side = 0 if not called else self.sign[c_line][form] if reading == OURS else self.kept[c_line].get(form, 0)
            kind = NONE_YET if not called else EMPTY if side == 0 and self.empty_cell[c_line][form] else None
            put("count", f"the count is with the trade ({c_line}, `{form}`, read as: {reading})", side, sd * side > 0, kind)
        for layer in s["layers"]:
            what, words = layer[0], layer_words(layer)
            if what == "dipole":
                v = line["dipole_at_the_origin"]
                put(what, words, v, v == WITH, EMPTY if v is None or v == EMPTY else None)
            elif what in ("push", "brought"):
                call = self.flip_to.get((layer[1], sd))
                if what == "push":
                    v = None if call is None else call[STANDING_PREFIX + layer[2]]
                    put(what, words, v, v is not None and v >= layer[3] / 10, NONE_YET if call is None else EMPTY if v is None else None)
                else:
                    v = None if call is None else call["began_by"]
                    put(what, words, v, v == layer[2], NONE_YET if call is None else EMPTY if v is None or v == EMPTY else None)
            elif what == "member":
                v = line[f"m__{layer[1]}"]
                put(what, words, v, v == layer[2], NOT_HERE if v == NOT_HERE else EMPTY if v is None or v == EMPTY else None)
            elif what == "last flip at or above":
                way = self.above.get(layer[1:4])
                v = NONE_YET if way is None else WITH if way == sd else AGAINST
                put(what, words, v, v == layer[4], NONE_YET if way is None else None)
            elif what == "came over":
                got = self.came.get(s["count"], {})
                if line["key"] not in got:
                    raise StackStop(f"the call of line {line['key']} was not handed before its line: 'came over' cannot be read")
                put(what, words, got[line["key"]], got[line["key"]])
            else:
                raise StackStop(f"a layer the trader does not read: {layer}")
        return all(r["passes"] for r in readings), readings

    # ------------------------------------------------------------------ one tick
    def tick(self, tick) -> list:
        """Works one tick in the plan's order and gives the records it makes (a trade taken; a trade's record ended)."""
        row, place = tick.row, tick.position
        if row["position_on_tape"] != place or row["received_time_ns"] != tick.received_ns:
            raise StackStop(f"alignment error: the row of the tick of place {place} says place {row['position_on_tape']}")
        bid, ask = self.steps(row["best_bid"], "best bid", place), self.steps(row["best_ask"], "best ask", place)
        price = self.steps(row["price"], "price", place) if row["action"] == "T" else None
        if price is not None and self.first_print is None:
            self.first_print = price
        handed = {layer: [] for layer in LAYERS}
        for layer, r in tick.facts:
            if layer not in handed:
                raise StackStop(f"the feed handed a layer the trader does not read: {layer}")
            handed[layer].append(r)
        records = []

        # 1. the calls, in the order handed; a call after a trade's origin may turn its count or be the flip against it
        for call in handed["stack-calls"]:
            self.aligned("stack-calls", "tick_position_on_tape", call, place)
            self._call(call)
            for n, T in enumerate(self.open):
                if T is None or place <= T["origin"]:
                    continue
                sd, s = T["side"], self.stacks[n]
                for part in s["out"]:
                    if part == TURNING and call["line"] == s["count"][0]:
                        with_side = sd * self.sign[call["line"]][s["count"][1]]
                        if (with_side <= 0 if s["count"][2] == OURS else with_side < 0):
                            T["fired"].setdefault(BY_TURNING, (tick.received_ns, row["exchange_event"]))
                    elif isinstance(part, tuple) and part[0] == FLIP_AGAINST and call["line"] == part[1]:
                        if call["is_a_flip"] and int(call["way"]) == -sd and self.at_or_above(call, part[2], part[3]):
                            T["fired"].setdefault(BY_FLIP, (tick.received_ns, row["exchange_event"]))

        # 2. the closes: the one of the ten as stored; the print across the trade day's first print
        ten = set()
        for close in handed["stack-closes"]:
            self.aligned("stack-closes", "close_position_on_tape", close, place)
            ten.add((int(close["table"]), int(close["key"]), close["way"]))
        for n, T in enumerate(self.open):
            if T is None or place <= T["origin"]:
                continue
            for part in self.stacks[n]["out"]:
                if part in TEN and (T["table"], T["key"], part) in ten:
                    T["fired"].setdefault(BY_TEN, (tick.received_ns, row["exchange_event"]))
                elif part == PRINT_ACROSS and price is not None and T["side"] * (price - self.first_print) < 0:
                    T["fired"].setdefault(BY_PRINT, (tick.received_ns, row["exchange_event"]))

        # 3. at an exchange event's last row, a trade a part closed in this event is closed
        if row["ends_exchange_event"]:
            for n, T in enumerate(self.open):
                if T is not None and T["fired"]:
                    records.append(self._close(n, place, bid, ask, row["exchange_event"]))

        # 4. the lines of this tick, the starts' before the calls', then by key
        for line in sorted(handed["stack-lines"], key=lambda r: (r["table"], r["key"])):
            self.aligned("stack-lines", "origin_position_on_tape", line, place)
            sd = int(line["side"])
            own0, other0 = (bid, ask) if sd == 1 else (None if ask is None else -ask, None if bid is None else -bid)
            stored = (line["origin_own_quote_steps"], line["origin_other_quote_steps"])
            if stored != (own0, other0):
                self.differences.append(dict(line=line, position_on_tape=place, the_rows_own_quote_steps=own0, the_rows_other_quote_steps=other0))
            if tick.in_stretch:
                records.extend(self._offer(line, tick, bid, ask, own0, other0))

        if row["ends_exchange_event"] and bid is not None and ask is not None:
            self.mark = (bid, ask, tick.received_ns)
        return records

    def _offer(self, line: dict, tick, bid, ask, own0, other0) -> list:
        """One line in front of every stack that names its kind and for which it is a start."""
        records, sd, p = [], int(line["side"]), tick.position
        for n, s in enumerate(self.stacks):
            if line["kind"] not in s["starts"]:
                continue
            ten = [x for x in s["out"] if x in TEN]
            if line["apart" if ten else "apart_free"]:
                continue
            count = self.counts[n]
            count["lines_offered"] += 1
            passes, readings = self.read(s, line)
            if not passes:
                continue
            count["passing"] += 1
            if own0 is None or other0 is None:
                count["passing_with_a_quote_missing_at_the_origin"] += 1
                continue
            if any(line[f"at_the_origin__{x}"] is not None for x in ten):
                count["passing_closed_at_the_origin_or_no_life"] += 1
                continue
            close_row, origin = self.last[n]
            if self.open[n] is not None or p < close_row or p <= origin:
                count["passing_while_a_trade_was_open"] += 1
                continue
            here = ask if sd == 1 else bid
            if s["prove"] and self.ref[n] is not None and self.ref[n][0] == sd and (here - self.ref[n][1]) * sd <= 0:
                count["passed_over_by_prove"] += 1
                continue
            self.ref[n] = None                          # M5: taking any trade, on either side, clears the remembered side
            T = dict(table=int(line["table"]), key=int(line["key"]), kind=line["kind"], side=sd, origin=p, origin_received=tick.received_ns,
                     own0=own0, gap=other0 - own0, here=here, readings=readings, fired={})
            self.open[n] = T
            count["trades"] += 1
            records.append(dict(record="taken", **self._named(n, T), record_ends="open"))
        return records

    def _named(self, n: int, T: dict) -> dict:
        return dict(stack=n, table=T["table"], key=T["key"], kind=T["kind"], side=T["side"], origin_position_on_tape=T["origin"],
                    origin_received_ns=T["origin_received"], gap_steps=T["gap"], layers=T["readings"])

    def _close(self, n: int, place: int, bid, ask, event) -> dict:
        T, s = self.open[n], self.stacks[n]
        if any(e != event for _, e in T["fired"].values()):
            raise StackStop(f"place {place}: a part fired in an exchange event whose last row was not seen")
        by = min(T["fired"], key=lambda c: (c == BY_TEN, c))     # two parts in one event: the one that is not one of the ten
        quote = bid if T["side"] == 1 else ask
        own = None if quote is None else T["side"] * quote - T["own0"]
        across = None if own is None else own - T["gap"]
        count = self.counts[n]
        if own is None:
            count["closed_with_no_own_side_quote"] += 1
        else:
            count["closed"] += 1
            for name, v in (("sum_own", own), ("sum_across", across)):
                count[name] += v
                count[f"{name}_with_the_open_mark"] += v
        self.open[n], self.last[n] = None, (place, T["origin"])
        if s["prove"] and by == BY_TEN:
            self.ref[n] = (T["side"], T["here"])
        return dict(record="ended", **self._named(n, T), record_ends="closed", close_event_end_position_on_tape=place,
                    closed_by=CLOSED_BY[by], no_own_side_quote_at_the_close=own is None, own_steps=own, across_steps=across,
                    seconds=(T["fired"][by][0] - T["origin_received"]) / 1e9)

    def finish(self, cut: str) -> list:
        """The run has ended: each open trade is marked at the last event's end that held both quotes. `cut` says what ended it."""
        if cut not in (CUT_STRETCH, CUT_DAY):
            raise StackStop(f"no such end of a run: {cut}")
        records = []
        for n, T in enumerate(self.open):
            if T is None:
                continue
            bid, ask, received = self.mark
            own = T["side"] * (bid if T["side"] == 1 else ask) - T["own0"]
            across = own - T["gap"]
            count = self.counts[n]
            count["open"] += 1
            count["sum_own_with_the_open_mark"] += own
            count["sum_across_with_the_open_mark"] += across
            records.append(dict(record="ended", **self._named(n, T), record_ends=cut, close_event_end_position_on_tape=-1,
                                closed_by=CLOSED_BY[BY_OPEN] if cut == CUT_DAY else None, no_own_side_quote_at_the_close=False,
                                own_steps=own, across_steps=across, seconds=(received - T["origin_received"]) / 1e9))
            self.open[n] = None
        return records


# ====================================================================================================================
# the pieces and the branches of a run's file of stacks
# ====================================================================================================================
def branches(stacks: list) -> dict:
    """Every branch of the trader: said as used by a stack of the run, or as built and not shown equal on a run."""
    built = {f"count read as: {r}": any(s["count"] and s["count"][2] == r for s in stacks) for r in (OURS, HIS)}
    for what in ("dipole", "push", "brought", "member", "last flip at or above", "came over"):
        built[f"layer: {what}"] = any(l[0] == what for s in stacks for l in s["layers"])
    for x in TEN:
        built[f"way out: {x}"] = any(x in s["out"] for s in stacks)
    for x in ORIGIN_WAYS:
        built[f"at_the_origin__{x}"] = built[f"way out: {x}"]
    built["way out: the count turning"] = any(TURNING in s["out"] for s in stacks)
    built["way out: the next flip against (C14)"] = any(isinstance(p, tuple) for s in stacks for p in s["out"])
    built["way out: the print across (C15)"] = any(PRINT_ACROSS in s["out"] for s in stacks)
    built["the rule of the run prove"] = any(s["prove"] for s in stacks)
    return dict(used_by_a_stack_of_the_run=[k for k, used in built.items() if used],
                **{NOT_SHOWN: [k for k, used in built.items() if not used]})


def pieces(stacks: list) -> list:
    """Every piece the stacks read: its kind, its mechanism in the walk's words, the code that reads it, and the layer and column
    it reads with that column's known-at entry."""
    found = {}

    def put(name, kind, words, code, reads, n):
        got = found.get((name, kind))
        if got is None:
            columns = []
            for layer, column in reads:
                e = ka.resolve(layer, [column])[column]
                columns.append(dict(layer=layer, column=column, known_at=dict(kind=e["kind"], time=e["time"], pos=e["pos"], shown_by=e["shown_by"])))
            got = found[(name, kind)] = dict(piece=name, kind=kind, mechanism=words, code=f"tools/decider/stack_trader.py {code}",
                                             reads=columns, stacks=[])
        if n not in got["stacks"]:
            got["stacks"].append(n)

    lines = lambda *c: [("stack-lines", x) for x in c]
    calls = lambda *c: [("stack-calls", x) for x in c]
    rows = lambda *c: [("rows", x) for x in c]
    for n, s in enumerate(stacks):
        for k in s["starts"]:
            put(f"start: {k}", "entry", k, "Trader._offer", lines("kind", "side", "apart", "apart_free") + rows("best_bid", "best_ask"), n)
        if s["count"]:
            c_line, form, reading = s["count"]
            count_reads = calls("line", "way", COUNT_PREFIX + form, "tick_position_on_tape")
            put(f"count: {c_line}, {form}, {reading}", "entry", f"the count is with the trade ({c_line}, `{form}`, read as: {reading})",
                "Trader._call, Trader.read", count_reads, n)
        for layer in s["layers"]:
            what = layer[0]
            reads = (lines("dipole_at_the_origin") if what == "dipole" else lines(f"m__{layer[1]}") if what == "member" else
                     calls("line", "way", "is_a_flip", STANDING_PREFIX + layer[2]) if what in ("push", "last flip at or above") else
                     calls("line", "way", "is_a_flip", "began_by") if what == "brought" else
                     calls("call_line", "line", "way", COUNT_PREFIX + s["count"][1]))
            put(f"layer: {json.dumps(list(layer))}", "entry", layer_words(layer), "Trader.read", reads, n)
        for p in s["out"]:
            if p in TEN:
                put(f"way out: {p}", "exit", part_words(p), "Trader.tick, Trader._close",
                    [("stack-closes", c) for c in ("table", "key", "way", "close_position_on_tape")] + lines(f"at_the_origin__{p}"), n)
            elif p == TURNING:
                put(f"way out: the count turning ({s['count'][0]}, {s['count'][1]}, {s['count'][2]})", "exit", part_words(p), "Trader.tick",
                    calls("line", "way", COUNT_PREFIX + s["count"][1], "tick_position_on_tape"), n)
            elif p == PRINT_ACROSS:
                put("way out: the print across", "exit", part_words(p), "Trader.tick", rows("action", "price"), n)
            else:
                put(f"way out: {json.dumps(list(p))}", "exit", part_words(p), "Trader.tick",
                    calls("line", "way", "is_a_flip", STANDING_PREFIX + p[2]), n)
        if s["prove"]:
            put("rule of the run: prove", "entry", "after a trade closed by its one of the ten, a start on that side must first stand "
                "beyond that trade's start", "Trader._offer, Trader._close", rows("best_bid", "best_ask") + [("stack-closes", "way")], n)
    return list(found.values())


# ====================================================================================================================
# the run over the feed alone
# ====================================================================================================================
def run(walk, stacks: list, out: Path, cut: str, about: dict) -> dict:
    """Walk the feed through the trader and write the run's records into `out`."""
    began = time.time()
    trader = Trader(stacks)
    out.mkdir(parents=True, exist_ok=True)
    taken = ended = ticks = 0
    with gzip.open(out / TRADES_FILE, "xt", encoding="utf8") as sink:
        def write(records):
            nonlocal taken, ended
            for r in records:
                taken += r["record"] == "taken"
                ended += r["record"] == "ended"
                sink.write(json.dumps(r, allow_nan=False) + "\n")

        for tick in walk:
            ticks += 1
            write(trader.tick(tick))
        write(trader.finish(cut))
    (out / DIFFERENCES_FILE).write_text("".join(json.dumps(d, default=str) + "\n" for d in trader.differences))
    only = [s for _, s in stacks]
    (out / PIECES_FILE).write_text(json.dumps(pieces(only), indent=1) + "\n")
    header = dict(
        what="the stacks traded at the tick by the feed alone: each stack by its own rules, one trade at a time, side by side; "
             "each trade laid at the quote in both readings (own; across); no order, no fill; gross; provisional",
        **about, ticks=ticks, rows_in_stretch=walk.rows_in_stretch, warm_ticks=walk.warm_ticks, not_handed=walk.not_handed,
        the_end_of_the_run=cut, records_taken=taken, records_ended=ended, lines_whose_stored_quote_differs_from_the_rows=len(trader.differences),
        branches=branches(only),
        stacks=[dict(stack=n, why=trader.why[n], said=words_of(s), key=key_of(s), **trader.counts[n]) for n, s in enumerate(trader.stacks)],
        seconds=round(time.time() - began, 3), peak_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / HEADER_FILE).write_text(json.dumps(header, indent=1) + "\n")
    return header


def read_go_for(platform_dir, path, trade_day: dt.date, from_ns: int, to_ns: int) -> dict:
    """The go file read by the platform's own `read_go`, for this program, trade day and stretch, then held to its limits."""
    fr.load_engine(platform_dir)
    from paper_platform.answers import GoRefused as PlatformRefused, read_go
    try:
        go = read_go(path, PROGRAM, dict(trade_day=trade_day.isoformat(), stretch=dict(from_ns=from_ns, to_ns=to_ns), answers=False))
    except PlatformRefused as e:
        raise fr.GoRefused(str(e)) from None
    return dict(go, **fr.go_limits(path, go))


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog=f"python3 -m {PROGRAM}", description="The stacks traded at the tick by the feed alone. "
                                "WITHOUT --go every row is refused.")
    a.add_argument("--rows", required=True)
    a.add_argument("--platform", required=True, help="the paper-trading-platform checkout: its go reader is used, nothing else")
    a.add_argument("--trade-day", required=True, help="YYYY-MM-DD")
    a.add_argument("--from-ns", required=True, type=int)
    a.add_argument("--to-ns", required=True, type=int)
    a.add_argument("--expect-rows", required=True, type=int)
    a.add_argument("--stacks", required=True)
    a.add_argument("--go")
    a.add_argument("--out", required=True)
    a.add_argument("--first", type=int, help="only the first N rows of the stretch (never past the go file's rows_at_most)")
    args = a.parse_args(argv)
    day = dt.date.fromisoformat(args.trade_day)
    if day in REFUSED_DAYS:
        raise SystemExit(f"refused: trade day {day.isoformat()}: nothing is read, loaded or made for it")
    fr.refuse_the_test_day(day)
    if not args.go:
        a.error(fr.NEEDS_GO)
    try:
        for path in (args.rows, args.stacks, args.go, args.out):
            refuse_afterwards(path)
        go = read_go_for(args.platform, args.go, day, args.from_ns, args.to_ns)
    except (StackStop, fr.GoRefused, FileNotFoundError) as e:
        a.error(str(e))
    if args.first is not None and args.first < 1:
        a.error("--first N takes a whole number from 1")
    rows, out = Path(args.rows), Path(args.out)
    if rows.resolve() in [out.resolve(), *out.resolve().parents]:
        a.error("--out is inside the daily files: give a folder outside them")
    if fr.inside_git(out):
        a.error(f"--out {args.out} is inside a git work tree: results go outside git")
    if any((out / name).exists() for name in (TRADES_FILE, HEADER_FILE, PIECES_FILE, DIFFERENCES_FILE)):
        a.error(f"--out {out} already holds a run: a record is never written over")
    first = fr.rows_to_run(args.first, go)
    counted = fr.count_rows(rows, day, args.from_ns, args.to_ns)
    if counted != args.expect_rows:
        a.error(f"the stretch holds {counted} rows, not the {args.expect_rows} it was told to hold: nothing is started")
    print(f"count proved before the start: {counted} rows in the stretch")
    stacks = load_stacks(args.stacks)
    to_ns = args.to_ns if first is None else fr.end_of_first(rows, day, args.from_ns, args.to_ns, first)
    walk = fr.Walk(rows, day, args.from_ns, to_ns, warm_ns=None, only_layers=LAYERS)
    try:
        about = dict(program=PROGRAM, program_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), trade_day=day.isoformat(),
                     rows_folder=str(rows.resolve()), from_ns=args.from_ns, to_ns_of_the_go=args.to_ns, to_ns=to_ns,
                     go_id=go["go_id"], go_file_sha256=go["sha256"], go_rows_at_most=go["rows_at_most"],
                     stacks_file=str(Path(args.stacks).resolve()), stacks_file_sha256=hashlib.sha256(Path(args.stacks).read_bytes()).hexdigest())
        header = run(walk, stacks, out, CUT_DAY if to_ns >= day_end_ns(day) else CUT_STRETCH, about)
    finally:
        walk.close()
    print(json.dumps({k: header[k] for k in ("ticks", "rows_in_stretch", "warm_ticks", "records_taken", "records_ended", "seconds", "peak_mb")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
