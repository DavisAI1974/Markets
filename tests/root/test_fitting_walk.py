"""The check of `root.fitting_walk` (the bigger swings, the fitting: THE WALK of a trade day, one trade at a time). Made on the
REAL stored tables of a research trade day (no made-up numbers); skipped, with its reason, where they are not on the machine.

What the program WRITES is read back and made again BY SECOND METHODS, from the stored tables and the gated stored rows read as
plain values (lists and loops; nothing of the program's is handed to them):
  THE SECOND WALK, for the architect's named stacks, his `hole`, the first lays (c) and (d), the stacks that stand beside them and
  one stack in every so many: its lines offered, every layer, every part of its way out, the first of them, the order and the
  rule `prove` are made again line by line, and every trade (its line, what closed it, the place of the close, both readings, the
  gap) and every figure of the stack's line are held equal; its slid walks by building the turned order line by line; every
  start alone;
  EVERY stack's line made again from the file of trades (the sums with the open trade's mark and without, the counts, the fall),
  every count on it reconciled to the lines offered, every trade's origin at or after the close before it, reading (ii) made
  again from the two stored quotes at the origin, the open mark in no closed sum;
  EVERY reading of the count (two lines, 51 forms, two readings) on every line of both tables by a plain search, and OUR reading
  held equal to the fitting's stored columns on the starts for both lines and on the calls for their own line; the architect's
  side equal to the stored count's sign wherever that is not zero;
  the ten ways' closes read again from the stored rows (the event's end, both quotes);
  a layer named by a third, a tenth or a later-known word is refused; the net way is refused as a stack's layer;
  THE CUT: with the offered lines cut at an origin, the trades opened before it are the same;
  the receipt against the files.
Trade day 2023-10-18 is refused before anything is read.
"""
import hashlib
import json
import os
from bisect import bisect_left, bisect_right
from pathlib import Path

import numpy as np
import pytest

from root import fitting_counts as FC
from root import fitting_walk as FW
from root import price_swings as PS
from root import swing_fitting as SF
from root import swing_lows as SL
from root import tape

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
FITTING = Path(os.environ.get("FITTING_TABLES", str(ROWS / "afterwards" / "swing-fitting")))
JOIN = SF.placed(ROWS, DAY)["join"]
TABLES = dict(starts=FITTING / f"research-fitting-starts-{DAY}.parquet", calls=FITTING / f"research-fitting-calls-{DAY}.parquet")
there = pytest.mark.skipif(not all(p.exists() for p in (JOIN, *TABLES.values())),
                           reason="the join table and the fitting's two tables of %s are not on this machine" % DAY)
MADE = os.environ.get("FITTING_WALK_MADE")                # a folder the program already wrote into (its receipt must name this very program text and these very tables)
NAME = os.environ.get("FITTING_WALK_NAME", "first-lays")
ONE_IN = int(os.environ.get("WALK_ONE_STACK_IN", "61"))   # the second walk is made for one stack in this many, beside the named ones
TEN = ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q", "j1", "j2")
LINES = ("line20", "line60")
FIVE = ("at the low", "above", "higher, under the low", "higher, under the higher low", "back")
STANDING_COLUMN = {"prints": "old_stretch_prints_standing", "contracts": "old_stretch_contracts_its_way_standing", "print_steps": "old_stretch_print_steps_its_way_standing",
                   "fall_into_the_low": "old_stretch_fall_into_the_low_steps_standing", "the_mean_of_the_four": "old_stretch_standing_mean_of_the_four"}
FORMS = ["every_flip"] + [f"{s}_{tail}" for s in STANDING_COLUMN for tail in [f"at_0_{t}" for t in range(1, 10)] + ["weighted"]]      # the count's 51 forms, written out
OURS, HIS = "above zero", "its last side, kept through zero"
INF = float("inf")
BY_WORD = {"ten": "one of the ten ways out", "turning": "the count turning", "open": "open at the end of the trade day",
           "flip": "the next flip at or above, against the trade", "print": "the print across the trade day's first print"}
RANK = {"turning": 0, "flip": 1, "print": 2, "ten": 3}  # in one exchange event the trade is said closed by the part that is not one of the ten
# THE KNOWN-AT WORDS A LAYER MAY CARRY, written here: each says the reading holds nothing of the tape later than the origin.
KNOWN_BY_THE_ORIGIN = ("at the call's own place on the tape (its first read): nothing later on the tape", "at the call's tick: nothing of the tape later than that row",
                       "at the start print's own tick: nothing of the tape later than the start print",
                       "at the origin (the last row of the tick's own exchange event): nothing of the tape later than that row",
                       "at the origin (the last row of the start print's own exchange event): nothing of the tape later than that row")


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        FW.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "none", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def to_steps(dollars):
    if dollars is None or dollars != dollars:
        return None
    steps = round(dollars * 1000)
    assert abs(dollars * 1000 - steps) < 1e-6
    return steps


class Tape:
    """THE STORED ROWS THE GATE PASSES, read plainly: every row's exchange event, the best quotes in whole price steps, the
    prints, the received time; the last row of every exchange event."""

    def __init__(self):
        self.position, self.event, self.bid, self.ask, self.price, self.received = [], [], [], [], [], []
        whole = lambda v: None if v is None or v != v else int(v) // SL.STEP_UNIT
        for position, (event, bid, ask, price, action, received) in tape.rows_for_calculations(
                ROWS, TRADE_DAY, ["exchange_event", "best_bid", "best_ask", "price", "action", "received_time_ns"]):
            for v in (bid, ask):
                assert v is None or v != v or int(v) % SL.STEP_UNIT == 0
            self.position.append(position)
            self.event.append(event)
            self.bid.append(whole(bid))
            self.ask.append(whole(ask))
            self.price.append(whole(price) if action == "T" else None)
            self.received.append(received)
        assert all(a < b for a, b in zip(self.position, self.position[1:])) and all(a <= b for a, b in zip(self.event, self.event[1:]))
        self.last_row = {}
        for i, e in enumerate(self.event):
            self.last_row[e] = i
        self.end_of_day = max(i for i in self.last_row.values() if self.bid[i] is not None and self.ask[i] is not None)
        self.prints = [i for i, p in enumerate(self.price) if p is not None]
        self.first_print, self.last_print = self.price[self.prints[0]], self.price[self.prints[-1]]
        self.below = [i for i in self.prints if self.price[i] < self.first_print]       # the prints under the trade day's first print
        self.above = [i for i in self.prints if self.price[i] > self.first_print]

    def row(self, position) -> int:
        i = bisect_left(self.position, position)
        assert i < len(self.position) and self.position[i] == position, position
        return i

    def end(self, position) -> int:
        """The last row of the exchange event the tick at `position` belongs to."""
        return self.last_row[self.event[self.row(position)]]

    def own(self, sd: int, row: int):
        v = self.bid[row] if sd == 1 else self.ask[row]
        return None if v is None else sd * v

    def other(self, sd: int, row: int):
        v = self.ask[row] if sd == 1 else self.bid[row]
        return None if v is None else sd * v

    def print_across(self, sd: int, origin: int):
        """The first print after the origin on the side against the trade of the trade day's first print."""
        rows = self.below if sd == 1 else self.above
        i = bisect_right(rows, self.row(origin))
        return self.position[rows[i]] if i < len(rows) else None


class Calls:
    """THE CALLS OF ONE STORED LINE that have a tick, in tape order, read plainly, with the readings made from them by plain
    passes."""

    def __init__(self, P, line: str):
        g = lambda name: P.col("calls", name)
        self.P, self.line = P, line
        self.idx = sorted((i for i in range(len(g("line"))) if g("line")[i] == line and g("tick_position_on_tape")[i] is not None), key=lambda i: g("hump")[i])
        self.place = {i: j for j, i in enumerate(self.idx)}
        self.ticks = [g("tick_position_on_tape")[i] for i in self.idx]
        assert all(a <= b for a, b in zip(self.ticks, self.ticks[1:]))
        self.way = [1 if g("direction")[i] == "up" else -1 for i in self.idx]
        self.flip = [bool(g("is_a_flip")[i]) for i in self.idx]
        self.began = [g("began_by")[i] or "empty" for i in self.idx]
        self.standing = {s: [g(column)[i] for i in self.idx] for s, column in STANDING_COLUMN.items()}
        self.memo = {}

    def last_at(self, origin: int) -> int:
        """The last call whose tick is at or before the origin (-1: none yet)."""
        return bisect_right(self.ticks, origin) - 1

    def side(self, form: str, reading: str) -> list:
        """The count's side after each call: OURS its sign; HIS its last side, kept through zero."""
        k = ("side", form, reading)
        if k not in self.memo:
            values = self.P.col("calls", f"flips_buying_less_selling_{form}")
            out, kept = [], 0
            for i in self.idx:
                v = values[i]
                sign = 0 if v is None else (v > 0) - (v < 0)
                kept = sign or kept
                out.append(sign if reading == OURS else kept)
            self.memo[k] = out
        return self.memo[k]

    def after(self, key: tuple, turned) -> list:
        """For each call j: the first call after j for which `turned` holds (None: none), by one pass from the end."""
        if key not in self.memo:
            out, nxt = [None] * len(self.idx), None
            for j in range(len(self.idx) - 1, -1, -1):
                out[j] = nxt
                if turned(j):
                    nxt = j
            first = nxt                                     # the first of all (for a line with no call yet at its origin)
            self.memo[key] = (out, first)
        return self.memo[key]

    def reading(self, form: str, reading: str, sd: int, origin: int) -> tuple:
        """(the count is with the trade at the origin, the tick of its turning or None, its side at the origin)."""
        i0 = self.last_at(origin)
        side = self.side(form, reading)[i0] if i0 >= 0 else 0
        if sd * side <= 0:
            return False, None, side
        sign = self.side(form, OURS)
        turned = (lambda j: sd * sign[j] <= 0) if reading == OURS else (lambda j: sd * sign[j] < 0)
        j = self.after(("turn", form, reading, sd), turned)[0][i0]
        return True, (None if j is None else self.ticks[j]), side

    def before(self, key: tuple, wanted) -> list:
        """For each call j: the last call at or before j for which `wanted` holds (-1: none), by one pass from the start."""
        if key not in self.memo:
            out, last = [], -1
            for j in range(len(self.idx)):
                if wanted(j):
                    last = j
                out.append(last)
            self.memo[key] = out
        return self.memo[key]

    def last_flip_to(self, sd: int, origin: int):
        i0 = self.last_at(origin)
        j = self.before(("to", sd), lambda j: self.flip[j] and self.way[j] == sd)[i0] if i0 >= 0 else -1
        return None if j < 0 else j

    def big(self, standing: str, tenth: int, j: int) -> bool:
        v = self.standing[standing][j]
        return self.flip[j] and v is not None and v >= tenth / 10

    def last_big(self, standing: str, tenth: int, origin: int):
        i0 = self.last_at(origin)
        j = self.before(("big", standing, tenth), lambda j: self.big(standing, tenth, j))[i0] if i0 >= 0 else -1
        return None if j < 0 else j

    def next_big_against(self, standing: str, tenth: int, sd: int, origin: int):
        out, first = self.after(("against", standing, tenth, sd), lambda j: self.big(standing, tenth, j) and self.way[j] == -sd)
        i0 = self.last_at(origin)
        j = out[i0] if i0 >= 0 else first
        return None if j is None else self.ticks[j]

    def came_over(self, form: str, reading: str, call_line: int) -> bool:
        j = self.place.get(call_line)
        if j is None:
            return False
        side = self.side(form, reading)
        return self.way[j] * side[j] > 0 and not (j > 0 and self.way[j] * side[j - 1] > 0)


class Plain:
    """The tables and the stored rows read plainly, and a stack made again from them line by line."""

    def __init__(self):
        import pyarrow.parquet as pq
        self.t = dict(join=pq.read_table(JOIN), starts=pq.read_table(TABLES["starts"]), calls=pq.read_table(TABLES["calls"]))
        self.c, self.memo = {}, {}
        self.tape = Tape()
        self.lines = self._lines()
        self.order = sorted((i for i, L in enumerate(self.lines) if L["origin"] is not None), key=lambda i: (self.lines[i]["origin"], self.lines[i]["table"], self.lines[i]["key"]))
        self.calls = {line: Calls(self, line) for line in LINES}
        self.net = 1 if self.tape.last_print > self.tape.first_print else -1 if self.tape.last_print < self.tape.first_print else 0

    def where(self, table: str, name: str):
        for t in (("join", "starts") if table == "starts" else ("calls",)):
            if name in self.t[t].column_names:
                return self.t[t]
        return None

    def col(self, table: str, name: str) -> list:
        k = (table, name)
        if k not in self.c:
            self.c[k] = self.where(table, name).column(name).to_pylist()
        return self.c[k]

    def _line(self, table, key, way, kind, origin, bid, ask, d60, apart, free) -> dict:
        sd = {"up": 1, "down": -1}[way]
        bid, ask = to_steps(bid), to_steps(ask)
        quoted = bid is not None and ask is not None
        return dict(table=table, key=key, sd=sd, kind=kind, origin=origin, bid=bid, ask=ask, here=ask if sd == 1 else bid, d60=d60 or "", apart=apart, free=free, quoted=quoted,
                    own0=(bid if sd == 1 else None if ask is None else -ask), other0=(ask if sd == 1 else None if bid is None else -bid), gap=ask - bid if quoted else None)

    def _lines(self) -> list:
        out = []
        g = lambda name: self.col("starts", name)
        for n in range(self.t["join"].num_rows):
            assert g("trade_line")[n] == n
            out.append(self._line(0, n, g("direction")[n], g("kind")[n], g("origin_position_on_tape")[n], g("origin_best_bid")[n], g("origin_best_ask")[n], g("origin_line60")[n],
                                  apart=bool(g("no_start")[n]), free=bool(g("no_start")[n])))
        g = lambda name: self.col("calls", name)
        for n in range(self.t["calls"].num_rows):
            assert g("call_line")[n] == n
            why = g("no_way_out_read")[n] or ""
            no_bail_start = bool(g("seen_at_its_tick")[n]) and g("tick_position_on_tape")[n] is not None and (why == "" or why.startswith("no low") or why.startswith("no start"))
            kind = ("the flips of %s" if g("is_a_flip")[n] else "the calls of %s that are not flips") % g("line")[n]
            out.append(self._line(1, n, g("direction")[n], kind, g("origin_position_on_tape")[n], g("origin_best_bid")[n], g("origin_best_ask")[n], g("origin_line60")[n],
                                  apart=why != "", free=not no_bail_start))
        return out

    # ---- a stack, from its own words (the stack's key as the file holds it)

    def offered(self, starts, uses_ten: bool) -> list:
        k = ("offered", tuple(starts), uses_ten)
        if k not in self.memo:
            self.memo[k] = [i for i in self.order if self.lines[i]["kind"] in starts and not (self.lines[i]["apart"] if uses_ten else self.lines[i]["free"])]
        return self.memo[k]

    def member(self, L: dict, name: str, made) -> str:
        """A member's group on a line: a stored column of words by its word, of numbers by its sign. A reading the counts
        program MAKES (not a stored column) is taken from its own table: the counts' own check holds those."""
        table = "starts" if L["table"] == 0 else "calls"
        t = self.where(table, name)
        if t is None:
            return made(name, L)
        v, kind = self.col(table, name)[L["key"]], str(t.schema.field(name).type)
        if kind in ("string", "large_string"):
            return v or "empty"
        if kind == "bool":
            return "empty" if v is None else "true" if v else "false"
        return "empty" if v is None or v != v else "above zero" if v > 0 else "below zero" if v < 0 else "zero"

    def passes(self, L: dict, layer: list, count, made) -> bool:
        kind = layer[0]
        if kind == "dipole":
            return L["d60"] == "with the trade"
        if kind in ("push", "brought"):
            c = self.calls[layer[1]]
            j = c.last_flip_to(L["sd"], L["origin"])
            if j is None:
                return False
            if kind == "brought":
                return c.began[j] == layer[2]
            v = c.standing[layer[2]][j]
            return v is not None and v >= layer[3] / 10
        if kind == "member":
            return self.member(L, layer[1], made) == layer[2]
        if kind == "last flip at or above":
            c = self.calls[layer[1]]
            j = c.last_big(layer[2], layer[3], L["origin"])
            said = "none yet" if j is None else "with the trade" if c.way[j] == L["sd"] else "against the trade"
            return said == layer[4]
        if kind == "came over":
            return L["table"] == 1 and self.calls[count[0]].came_over(count[1], count[2], L["key"])
        if kind == "the trade day's own net way":
            return L["sd"] == self.net
        raise AssertionError(layer)

    def state(self, L: dict, out: list, count) -> tuple:
        """What a way out does with a line: ('at the origin',), ('no life',), ('the count is not with the trade',), ('open',
        the mark, seconds to the end mark), or ('closed', what closed it, the place of the event's end, the own-side quote's
        change or None, seconds, whether one of the ten closed in that same exchange event)."""
        tp, table, k, sd = self.tape, ("starts" if L["table"] == 0 else "calls"), L["key"], L["sd"]
        closes = []
        for p in out:
            if p in TEN:
                word, result, pos = self.col(table, p)[k] or "", self.col(table, p + "_result")[k] or "", self.col(table, p + "_position_on_tape")[k]
                if word == "closed at the origin":
                    return ("at the origin",)
                if word.startswith("no life at the quote"):
                    return ("no life",)
                if result == "open at the end of the trade day":
                    continue
                assert result in ("above", "unchanged", "below", "no own-side quote") and pos is not None, (p, word, result)
                closes.append((tp.event[tp.row(pos)], RANK["ten"], "ten", pos, self.col(table, p + "_seconds_from_the_origin")[k]))
                continue
            if p == "turning":
                with_it, tick, _ = self.calls[count[0]].reading(count[1], count[2], sd, L["origin"])
                if not with_it:
                    return ("the count is not with the trade",)
                code = "turning"
            elif p == "print across":
                tick, code = tp.print_across(sd, L["origin"]), "print"
            else:
                assert p[0] == "flip against", p
                tick, code = self.calls[p[1]].next_big_against(p[2], p[3], sd, L["origin"]), "flip"
            if tick is not None:
                closes.append((tp.event[tp.row(tick)], RANK[code], code, tick, (tp.received[tp.row(tick)] - tp.received[tp.row(L["origin"])]) / 1e9))
        if not closes:
            mark = tp.own(sd, tp.end_of_day)
            return ("open", None if L["own0"] is None else mark - L["own0"], (tp.received[tp.end_of_day] - tp.received[tp.row(L["origin"])]) / 1e9)
        event, _, code, tick, seconds = min(closes)
        end = tp.last_row[event]
        quote = tp.own(sd, end)
        tied = code != "ten" and any(c[0] == event and c[2] == "ten" for c in closes)
        return ("closed", code, tp.position[end], None if quote is None or L["own0"] is None else quote - L["own0"], seconds, tied)

    def stack(self, key: list, made) -> dict:
        starts, count, layers, out, prove = key
        out = [tuple(p) if isinstance(p, list) else p for p in out]
        uses_ten = any(p in TEN for p in out)
        offered = self.offered(starts, uses_ten)
        lines = [self.lines[i] for i in offered]
        with_count = [True] * len(lines) if not count else [self.calls[count[0]].reading(count[1], count[2], L["sd"], L["origin"])[0] for L in lines]
        others = [all(self.passes(L, layer, count, made) for layer in layers) for L in lines]
        states = [self.state(L, out, count) if (with_count[i] or "turning" not in out) else ("the count is not with the trade",) for i, L in enumerate(lines)]
        return dict(lines=lines, count=with_count, others=others, states=states, prove=prove, with_turning="turning" in out)


def second_walk(S: dict, passes: list) -> tuple:
    """ONE TRADE AT A TIME, line by line: (the trades, the counts of the passing lines by what became of them)."""
    trades, n = [], dict(passing=0, missing=0, at_origin=0, while_open=0, by_prove=0)
    free, last_origin, side, ref = -1, -1, 0, 0
    for L, st, ok in zip(S["lines"], S["states"], passes):
        if not ok:
            continue
        n["passing"] += 1
        if not L["quoted"]:
            n["missing"] += 1
            continue
        if st[0] in ("at the origin", "no life"):
            n["at_origin"] += 1
            continue
        assert st[0] in ("closed", "open"), st
        if L["origin"] < free or L["origin"] <= last_origin:
            n["while_open"] += 1
            continue
        if S["prove"] and side == L["sd"] and (L["here"] - ref) * L["sd"] <= 0:
            n["by_prove"] += 1
            continue
        trades.append((L, st))
        side, ref = (L["sd"] if st[0] == "closed" and st[1] == "ten" else 0), L["here"]
        last_origin, free = L["origin"], (st[2] if st[0] == "closed" else INF)
    return trades, n


def deepest_fall(values: list) -> float:
    run = best = deepest = 0.0
    for v in values:
        run += v
        best = max(best, run)
        deepest = min(deepest, run - best)
    return deepest


def figures_of(trades: list) -> dict:
    closed = [(L, st) for L, st in trades if st[0] == "closed" and st[3] is not None]
    is_open = [(L, st) for L, st in trades if st[0] == "open"]
    own = [st[3] for L, st in closed]
    across = [st[3] - L["gap"] for L, st in closed]
    mark_own = sum(st[1] for L, st in is_open)
    mark_across = sum(st[1] - L["gap"] for L, st in is_open)
    by = lambda code: sum(1 for L, st in closed if st[1] == code)
    return dict(trades=len(trades), buying=sum(1 for L, _ in trades if L["sd"] == 1), selling=sum(1 for L, _ in trades if L["sd"] == -1), closed=len(closed),
                closed_with_no_own_side_quote=sum(1 for L, st in trades if st[0] == "closed" and st[3] is None), open=len(is_open),
                sum_own=sum(own), sum_own_with_the_open_mark=sum(own) + mark_own, sum_across=sum(across), sum_across_with_the_open_mark=sum(across) + mark_across,
                above_own=sum(1 for v in own if v > 0), unchanged_own=sum(1 for v in own if v == 0), below_own=sum(1 for v in own if v < 0),
                above_across=sum(1 for v in across if v > 0), unchanged_across=sum(1 for v in across if v == 0), below_across=sum(1 for v in across if v < 0),
                closed_by_one_of_the_ten=by("ten"), closed_by_the_count_turning=by("turning"), closed_by_the_next_flip_against=by("flip"), closed_by_the_print_across=by("print"),
                fall_own=deepest_fall(own), fall_across=deepest_fall(across), seconds_in_closed_trades=sum(st[4] for L, st in closed),
                _open_marks=(mark_own, mark_across), _smallest=min(own) if own else None, _largest=max(own) if own else None)


def same_number(a, b) -> bool:
    if a is None or (isinstance(a, float) and a != a):
        return b is None or (isinstance(b, float) and b != b)
    return b is not None and abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    if MADE:                                                # the program's own run, made before: only if it is this program's and these tables'
        out = Path(MADE)
        receipt = json.loads((out / f"FITTING-WALK-{NAME}-{DAY}.json").read_text())
        assert receipt["the_program"]["sha256"] == hashlib.sha256(Path(FW.__file__).read_bytes()).hexdigest(), "the folder was written by another text of the program"
        for name, path in (("join", JOIN), *TABLES.items()):
            assert receipt["the_tables_read"][name] == dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()), f"the folder was made from another table of {name}"
    else:
        out = tmp_path_factory.mktemp("fitting-walk")
        receipt = FW.run(DAY, ROWS, FITTING, out)
    stacks = pq.read_table(out / f"research-fitting-walk-stacks-{NAME}-{DAY}.parquet").to_pylist()
    parts = [pq.read_table(out / name) for name in receipt["the_file_of_trades"]["parts"]]
    trades = {c: np.concatenate([p.column(c).to_numpy(zero_copy_only=False) for p in parts]) for c in parts[0].column_names} if parts else {}
    assert bool(np.all(np.diff(trades["stack"]) >= 0)), "the file of trades is not in the order of the stacks"
    number = np.array([s["stack"] for s in stacks])
    first, last = np.searchsorted(trades["stack"], number, "left"), np.searchsorted(trades["stack"], number, "right")
    P = Plain()
    D = FW.Day(DAY, ROWS, FITTING)                          # the program's own trade day: for the readings the counts program makes, the cut and the readings held to the tables
    code = {word: int(i) for i, word in receipt["the_file_of_trades"]["closed_by"].items()}
    assert set(code) == set(BY_WORD.values())
    kinds = {int(i): word for i, word in receipt["the_file_of_trades"]["kind"].items()}
    assert set(kinds.values()) == set(FIVE) | {f"the flips of {l}" for l in LINES} | {f"the calls of {l} that are not flips" for l in LINES}
    return dict(out=out, receipt=receipt, stacks=stacks, trades=trades, slice={s["stack"]: (int(a), int(b)) for s, a, b in zip(stacks, first, last)}, P=P, D=D,
                by={k: code[w] for k, w in BY_WORD.items()}, kinds=kinds)


def made_reading(D):
    """A reading the counts program makes (no stored column holds it): its group on a line, from the program's own table."""
    def of(name, L):
        return D.members[name]["group"][D.U["offset"][L["table"]] + L["key"]]
    return of


def chosen(made) -> list:
    """The stacks the second walk is made for: the architect's named stacks, his hole, the first lays (c) and (d), the stacks
    beside those, every stack with the rule `prove`, and one stack in every so many."""
    stacks = made["stacks"]
    named = ("a base:", "E1 (c)", "E1 (d)", "E1 (f)")
    keys = {s["key"] for s in stacks if any(mark in s["laid_as"] for mark in named)}
    for s in stacks:
        if s["key"] in keys:
            starts, count, layers, out, prove = json.loads(s["key"])
            for _, b in FW.beside(FW.spec(starts, count, [tuple(l) for l in layers], out, prove)):
                keys.add(FW.key_of(b))
    return [s for i, s in enumerate(stacks) if s["key"] in keys or s["prove"] or i % ONE_IN == 0]


@there
def test_the_second_walk_of_the_named_stacks_and_one_in_every_so_many(made):
    P, D, T, by = made["P"], made["D"], made["trades"], made["by"]
    reading = made_reading(D)
    stacks = chosen(made)
    assert len(stacks) >= 40 and any(s["prove"] for s in stacks) and any("beside:" in s["laid_as"] for s in stacks)
    seen_layers, seen_parts, walked = set(), set(), dict(trades=0, slides=0, passed_over_by_prove=0, closed_in_one_event_with_the_ten=0)
    for s in stacks:
        key = json.loads(s["key"])
        seen_layers.update(l[0] for l in key[2])
        seen_parts.update("ten" if p in TEN else p if isinstance(p, str) else p[0] for p in key[3])
        S = P.stack(key, reading)
        passes = [a and b for a, b in zip(S["count"], S["others"])]
        trades, n = second_walk(S, passes)
        said = s["said"]
        assert s["lines_offered"] == len(S["lines"]), said
        assert (s["passing"], s["passing_with_a_quote_missing_at_the_origin"], s["passing_closed_at_the_origin_or_no_life"], s["passing_while_a_trade_was_open"],
                s["passed_over_by_prove"]) == (n["passing"], n["missing"], n["at_origin"], n["while_open"], n["by_prove"]), said
        f = figures_of(trades)
        walked["trades"] += len(trades)
        walked["passed_over_by_prove"] += n["by_prove"]
        walked["closed_in_one_event_with_the_ten"] += sum(1 for L, st in trades if st[0] == "closed" and st[5])
        for name, value in f.items():
            if not name.startswith("_"):
                assert same_number(s[name], value), (said, name, s[name], value)
        assert same_number(s["smallest_own"], f["_smallest"]) and same_number(s["largest_own"], f["_largest"]), said
        assert same_number(s["open_mark_own"], f["_open_marks"][0] if f["open"] else None) and same_number(s["open_mark_across"], f["_open_marks"][1] if f["open"] else None), said
        a, b = made["slice"][s["stack"]]                    # every trade, line for line
        assert b - a == len(trades), said
        for i, (L, st) in enumerate(trades):
            j = a + i
            assert (T["table"][j], T["key"][j], T["side"][j], T["origin_position_on_tape"][j], made["kinds"][int(T["kind"][j])]) == (L["table"], L["key"], L["sd"], L["origin"], L["kind"]), said
            assert T["gap_steps"][j] == L["gap"], said
            if st[0] == "open":
                assert T["close_event_end_position_on_tape"][j] == -1 and T["closed_by"][j] == by["open"] and not T["no_own_side_quote_at_the_close"][j], said
                assert T["own_steps"][j] == st[1] and T["across_steps"][j] == st[1] - L["gap"], said
            else:
                assert T["close_event_end_position_on_tape"][j] == st[2] and T["closed_by"][j] == by[st[1]], (said, i)
                assert bool(T["no_own_side_quote_at_the_close"][j]) == (st[3] is None), said
                assert same_number(float(T["own_steps"][j]), st[3]) and same_number(float(T["across_steps"][j]), None if st[3] is None else st[3] - L["gap"]), said
        alone = [(L, st) for L, st, ok in zip(S["lines"], S["states"], passes) if ok and L["quoted"]]      # every start alone
        closed = [(L, st) for L, st in alone if st[0] == "closed" and st[3] is not None]
        assert (s["alone_lines"], s["alone_closed"], s["alone_open"], s["alone_closed_with_no_own_side_quote"], s["alone_closed_at_the_origin_or_no_life"]) == (
            len(alone), len(closed), sum(1 for _, st in alone if st[0] == "open"), sum(1 for _, st in alone if st[0] == "closed" and st[3] is None),
            sum(1 for _, st in alone if st[0] in ("at the origin", "no life"))), said
        assert s["alone_distinct_closing_events"] == len({st[2] for _, st in alone if st[0] == "closed"}), said
        assert same_number(s["alone_sum_own"], sum(st[3] for _, st in closed)) and same_number(s["alone_sum_across"], sum(st[3] - L["gap"] for L, st in closed)), said
        assert (s["alone_above_own"], s["alone_unchanged_own"], s["alone_below_own"]) == tuple(sum(1 for _, st in closed if test(st[3])) for test in (lambda v: v > 0, lambda v: v == 0, lambda v: v < 0)), said
        assert (s["alone_above_across"], s["alone_below_across"]) == (sum(1 for L, st in closed if st[3] - L["gap"] > 0), sum(1 for L, st in closed if st[3] - L["gap"] < 0)), said
        # THE SLID WALKS, by building the turned order line by line
        kept = [i for i in range(len(S["lines"])) if (S["count"][i] if S["with_turning"] else True)]
        moved = [(S["others"][i] if S["with_turning"] else passes[i]) for i in kept]
        n_kept, slides = len(kept), 0
        for k in range(1, 21):
            shift = ((2 * k * n_kept + 21) // 42) % n_kept if n_kept else 0
            if not n_kept or all(moved) or not any(moved) or not shift:
                assert s["slid_trades"][k - 1] == -1 and all(s[f"slid_sum_{q}"][k - 1] != s[f"slid_sum_{q}"][k - 1] for q in FW.FIGURES), (said, k)
                continue
            slides += 1
            walked["slides"] += 1
            slid = [False] * len(S["lines"])
            for i, at in enumerate(kept):
                slid[at] = moved[(i + shift) % n_kept]
            g = figures_of(second_walk(S, slid)[0])
            assert s["slid_trades"][k - 1] == g["trades"], (said, k)
            for q in FW.FIGURES:
                assert same_number(s[f"slid_sum_{q}"][k - 1], g[f"sum_{q}"]), (said, k, q)
        assert s["slides_made"] == slides, said
        for q in FW.FIGURES:
            values = [v for v in s[f"slid_sum_{q}"] if v == v]
            assert (s[f"slid_{q}_above"], s[f"slid_{q}_equal"], s[f"slid_{q}_below"]) == (
                sum(1 for v in values if v > s[f"sum_{q}"]), sum(1 for v in values if v == s[f"sum_{q}"]), sum(1 for v in values if v < s[f"sum_{q}"])), said
    assert {"dipole", "push", "brought", "member", "last flip at or above", "came over", "the trade day's own net way"} <= seen_layers, seen_layers
    assert {"ten", "turning", "flip against", "print across"} <= seen_parts, seen_parts
    assert walked["trades"] > 0 and walked["slides"] > 0 and walked["passed_over_by_prove"] > 0
    print(f"\nstacks walked again by the second walk: {len(stacks)} of {len(made['stacks'])}; their trades held line for line: {walked['trades']}; slid walks made again: "
          f"{walked['slides']}; lines passed over by the rule 'prove': {walked['passed_over_by_prove']}; trades closed by another part in the exchange event one of the ten "
          f"also closed in: {walked['closed_in_one_event_with_the_ten']}")


@there
def test_every_stacks_line_made_again_from_the_file_of_trades(made):
    P, T, by, stacks = made["P"], made["trades"], made["by"], made["stacks"]
    line_at = {(L["table"], L["key"]): L for L in P.lines}
    mark = lambda L: P.tape.own(L["sd"], P.tape.end_of_day) - L["own0"]
    checked = 0
    for s in stacks:
        a, b = made["slice"][s["stack"]]
        said = s["said"]
        assert list(T["n"][a:b]) == list(range(b - a)), said
        origin, close = T["origin_position_on_tape"][a:b], T["close_event_end_position_on_tape"][a:b]
        code, none, own, gap, across, side = T["closed_by"][a:b], T["no_own_side_quote_at_the_close"][a:b], T["own_steps"][a:b], T["gap_steps"][a:b], T["across_steps"][a:b], T["side"][a:b]
        is_open = code == by["open"]
        assert not is_open[:-1].any() and bool(np.all(close[is_open] == -1)) and bool(np.all(close[~is_open] > origin[~is_open])), said      # only the last trade can be open
        assert bool(np.all(origin[1:] > origin[:-1])) and bool(np.all(origin[1:] >= close[:-1])), said        # no start inside an open trade
        closed = ~is_open & ~none
        assert not np.isnan(own[closed | is_open]).any() and np.isnan(own[none]).all() and not np.isnan(gap).any(), said
        assert bool(np.all(across[closed | is_open] == own[closed | is_open] - gap[closed | is_open])), said
        o, x = own[closed], across[closed]
        marks = (float(own[is_open].sum()), float(across[is_open].sum()))
        want = dict(trades=b - a, buying=int((side == 1).sum()), selling=int((side == -1).sum()), closed=int(closed.sum()), closed_with_no_own_side_quote=int(none.sum()),
                    open=int(is_open.sum()), sum_own=float(o.sum()), sum_across=float(x.sum()),                 # THE OPEN MARK IS IN NO CLOSED SUM
                    sum_own_with_the_open_mark=float(o.sum()) + marks[0], sum_across_with_the_open_mark=float(x.sum()) + marks[1],
                    above_own=int((o > 0).sum()), unchanged_own=int((o == 0).sum()), below_own=int((o < 0).sum()),
                    above_across=int((x > 0).sum()), unchanged_across=int((x == 0).sum()), below_across=int((x < 0).sum()),
                    closed_by_one_of_the_ten=int((closed & (code == by["ten"])).sum()), closed_by_the_count_turning=int((closed & (code == by["turning"])).sum()),
                    closed_by_the_next_flip_against=int((closed & (code == by["flip"])).sum()), closed_by_the_print_across=int((closed & (code == by["print"])).sum()),
                    fall_own=deepest_fall(o.tolist()), fall_across=deepest_fall(x.tolist()))
        for name, value in want.items():
            assert same_number(s[name], value), (said, name, s[name], value)
        assert same_number(s["open_mark_own"], marks[0] if is_open.any() else None) and same_number(s["open_mark_across"], marks[1] if is_open.any() else None), said
        # every count on the line reconciled to the lines offered: no line silently dropped
        assert s["passing"] == (s["passing_with_a_quote_missing_at_the_origin"] + s["passing_closed_at_the_origin_or_no_life"] + s["trades"]
                                + s["passing_while_a_trade_was_open"] + s["passed_over_by_prove"]) <= s["lines_offered"], said
        assert s["passed_over_by_prove"] == 0 or s["prove"], said
        starts, count, layers, out, prove = json.loads(s["key"])
        assert s["lines_offered"] == len(P.offered(starts, any(p in TEN for p in out))), said
        assert s["known_only_afterwards"] == (["the trade day's own net way"] in layers) and (not s["known_only_afterwards"] or s["a_yardstick"]), said
        for j in range(a, b):                              # reading (ii) from the two stored quotes at the origin, both ways; the mark at the end plainly
            L = line_at[(int(T["table"][j]), int(T["key"][j]))]
            assert L["quoted"] and L["kind"] in starts and L["origin"] == T["origin_position_on_tape"][j] and L["sd"] == T["side"][j], said
            assert T["gap_steps"][j] == L["ask"] - L["bid"], said
            if T["closed_by"][j] == by["open"]:
                assert T["own_steps"][j] == mark(L), said
            checked += 1
    assert checked == len(T["stack"]) == made["receipt"]["lines_of_trades"]
    print(f"\nstacks whose line was made again from the file of trades: {len(stacks)}; trades read: {checked}")


@there
def test_every_reading_of_the_count_by_a_plain_search_and_ours_held_to_the_stored_columns(made):
    P, D = made["P"], made["D"]
    U, n_starts = D.U, D.U["offset"][1]
    number = lambda table, name: np.array([np.nan if v is None else v for v in P.col(table, name)], dtype=float)
    equal = lambda a, b: bool(np.all((a == b) | (np.isnan(a) & np.isnan(b))))
    starts_ok = ~U["apart"][:n_starts]
    calls_ok, calls_line = ~U["apart"][n_starts:], np.array(P.col("calls", "line"), dtype=object)
    sd_starts, sd_calls = U["sd"][:n_starts], U["sd"][n_starts:]
    a_start = [i for i, L in enumerate(P.lines) if L["origin"] is not None and not L["free"]]
    for line in LINES:
        for form in FORMS:
            R = D.count(line, form, OURS)
            pos, own, other = (np.where(R["closed"], R[f], np.nan) for f in ("tick", "own", "other"))
            # OUR reading, on the starts for both lines, against the fitting's stored columns
            stored = number("starts", f"origin_{line}_flips_with_less_against_{form}")
            assert bool(np.all((np.nan_to_num(stored) > 0)[starts_ok] == R["with_it"][:n_starts][starts_ok])), (line, form)
            name = f"{line}_count_{form}_turned"
            assert equal(number("starts", f"{name}_position_on_tape")[starts_ok], pos[:n_starts][starts_ok]), (line, form)
            assert equal(number("starts", f"{name}_own_quote_steps_from_the_origin")[starts_ok], own[:n_starts][starts_ok]), (line, form)
            assert equal(number("starts", f"{name}_other_quote_steps_from_the_origin")[starts_ok], other[:n_starts][starts_ok]), (line, form)
            # and on the calls for their own line (the count at the origin is on the line `origin_last_call_line` names)
            mine = calls_ok & (calls_line == line)
            key = number("calls", "origin_last_call_line")
            at_origin = np.full(len(key), np.nan)
            held = ~np.isnan(key)
            at_origin[held] = number("calls", f"flips_buying_less_selling_{form}")[key[held].astype(int)]
            assert bool(np.all(((sd_calls * np.nan_to_num(at_origin)) > 0)[mine] == R["with_it"][n_starts:][mine])), (line, form)
            assert equal(number("calls", f"count_{form}_turned_position_on_tape")[mine], pos[n_starts:][mine]), (line, form)
            assert equal(number("calls", f"count_{form}_turned_own_quote_steps_from_the_origin")[mine], own[n_starts:][mine]), (line, form)
            assert equal(number("calls", f"count_{form}_turned_other_quote_steps_from_the_origin")[mine], other[n_starts:][mine]), (line, form)
            # THE ARCHITECT'S side equal to the stored count's sign wherever that is not zero
            H = D.count(line, form, HIS)
            there_is = starts_ok & ~np.isnan(stored) & (stored != 0)
            assert bool(np.all((sd_starts * H["side"][:n_starts])[there_is] == np.sign(stored[there_is]))), (line, form)
            # BOTH readings on every line of both tables that is a start, the other line's on the calls among them, by a plain search
            c = P.calls[line]
            for reading, G in ((OURS, R), (HIS, H)):
                for i in a_start:
                    L = P.lines[i]
                    with_it, tick, side = c.reading(form, reading, L["sd"], L["origin"])
                    assert bool(G["with_it"][i]) == with_it and int(G["side"][i]) == side, (line, form, reading, i)
                    assert (G["tick"][i] == tick) if tick is not None else bool(np.isnan(G["tick"][i])), (line, form, reading, i)
    readings, quotes = 2 * len(LINES) * len(FORMS) * len(a_start), 0
    assert sorted(FORMS) == sorted(SF.FORMS) and tuple(LINES) == tuple(SF.LINES)
    for line in LINES:                                      # the turning's quotes at the end of its tick's exchange event, read plainly (the architect's reading, his form)
        G, c = D.count(line, "the_mean_of_the_four_at_0_9", HIS), P.calls[line]
        for i in a_start:
            L = P.lines[i]
            _, tick, _ = c.reading("the_mean_of_the_four_at_0_9", HIS, L["sd"], L["origin"])
            if tick is not None and L["quoted"]:
                end = P.tape.end(tick)
                own, other = P.tape.own(L["sd"], end), P.tape.other(L["sd"], end)
                assert same_number(float(G["own"][i]), None if own is None else own - L["own0"]) and same_number(float(G["other"][i]), None if other is None else other - L["other0"]), (line, i)
                assert G["end"][i] == P.tape.position[end]
                quotes += 1
    assert quotes > 0
    print(f"\nreadings of the count made again by a plain search: {readings} (two lines, {len(FORMS)} forms, two readings, {len(a_start)} lines); turnings whose quotes "
          f"were read again from the stored rows: {quotes}")


@there
def test_the_ten_ways_closes_read_again_from_the_stored_rows(made):
    P = made["P"]
    for x in TEN:
        closed = 0
        for L in P.lines:
            if L["apart"]:
                continue
            table, k = ("starts" if L["table"] == 0 else "calls"), L["key"]
            word, result, pos = P.col(table, x)[k] or "", P.col(table, x + "_result")[k] or "", P.col(table, x + "_position_on_tape")[k]
            if word == "closed at the origin" or word.startswith("no life") or result == "open at the end of the trade day":
                continue
            end = P.tape.end(pos)
            assert P.col(table, x + "_event_end_position_on_tape")[k] == P.tape.position[end] and pos > L["origin"], (x, table, k)
            own, other = P.tape.own(L["sd"], end), P.tape.other(L["sd"], end)
            assert P.col(table, x + "_own_quote_steps_from_the_origin")[k] == (None if own is None or L["own0"] is None else own - L["own0"]), (x, table, k)
            assert P.col(table, x + "_other_quote_steps_from_the_origin")[k] == (None if other is None or L["other0"] is None else other - L["other0"]), (x, table, k)
            assert (result == "no own-side quote") == (own is None or L["own0"] is None), (x, table, k)
            closed += 1
        assert closed > 0, x
        print(f"\ncloses of `{x}` read again from the stored rows: {closed}", end="")


@there
def test_a_layer_that_is_not_known_at_the_origin_is_refused(made, tmp_path):
    D = made["D"]
    for name, m in D.members.items():                       # every member that can be a layer is known at the origin or earlier, by its own word
        for table, word in m["known"].items():
            assert word.startswith(KNOWN_BY_THE_ORIGIN) and word.endswith("is in it"), (name, table, word)
        assert m["how"] in ("words", "sign")
    refused = 0
    for X in (D.S, D.K):
        laid, not_laid = FC.members_of(X)
        starts = (FW.KINDS[0],) if X is D.S else (FW.F60,)
        for name, m in laid.items():
            later = m["how"] == "third" or m["later"] is not None or m["known"] not in FC.EARLY
            for group in ("third 0", "above zero", "true"):
                why = D.why_not(FW.spec(starts, None, [("member", name, group)], ("b3",)))
                assert (why is not None) == later, (name, m, why)
            refused += later
        for name in list(not_laid)[:200]:                   # what is not laid at all (a key, a place on the tape, what came) is no layer either
            assert D.why_not(FW.spec(starts, None, [("member", name, "above zero")], ("b3",))) is not None, name
    assert refused > 100
    print(f"\nmembers a layer may read: {len(D.members)}; members refused as a layer (a third, a tenth's own group, a later-known word): {refused}")
    assert D.why_not(FW.spec((FW.KINDS[0],), None, [], ("turning",))) is not None           # the turning needs the count
    assert D.why_not(FW.spec((FW.KINDS[0],), FW.HIS_COUNT, [], ("turning",), True)) is not None   # no proof is asked where none of the ten is in the way out
    assert D.why_not(FW.spec((FW.KINDS[0],), FW.HIS_COUNT, [("came over",)], ("turning",))) is not None
    path = tmp_path / "stacks.json"
    path.write_text(json.dumps([dict(why="the net way as a layer", starts=[FW.KINDS[0]], count=None, layers=[["the trade day's own net way"]], out=["b3"])]))
    with pytest.raises(Exception, match="known only afterwards"):
        FW.from_file(path)
    for s in made["stacks"]:                                # and no stack that was laid (not a yardstick beside one) reads the net way
        assert not s["known_only_afterwards"] or s["laid_as"].startswith("beside:"), s["said"]


@there
def test_the_cut_the_trades_opened_before_an_origin_are_the_same(made):
    D, cuts = made["D"], 0
    for s in chosen(made):
        starts, count, layers, out, prove = json.loads(s["key"])
        W, c, others = D.walked(FW.spec(starts, count, [tuple(l) for l in layers], out, prove))
        passes = c & others
        whole = W.go(passes)["t"]
        for share in (0.2, 0.5, 0.8):
            if not len(W.off):
                continue
            cut = W.origin[int(len(W.off) * share)]
            before = W.go(passes & (W.origin < cut))["t"]
            assert list(before) == [t for t in whole if W.origin[t] < cut], (s["said"], share)
            cuts += 1
    assert cuts > 0
    print(f"\ncuts made (a stack, a place): {cuts}")


@there
def test_the_receipt_is_the_files_own_and_nothing_is_left_unsaid(made):
    receipt, out, stacks, P = made["receipt"], made["out"], made["stacks"], made["P"]
    for name, said in receipt["files"].items():
        data = (out / name).read_bytes()
        assert said == dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data)), name
    assert set(receipt["files"]) == {f"research-fitting-walk-stacks-{NAME}-{DAY}.parquet", *receipt["the_file_of_trades"]["parts"]}
    assert receipt["stacks_walked"] == len(stacks) and receipt["stacks_laid"] == len(stacks) + len(receipt["not_walked"]) and receipt["lines_of_trades"] == len(made["trades"]["stack"])
    numbers = sorted([s["stack"] for s in stacks] + [n["stack"] for n in receipt["not_walked"]])
    assert numbers == list(range(receipt["stacks_laid"])) and all(n["why"] for n in receipt["not_walked"])
    assert len({s["key"] for s in stacks}) == len(stacks)
    assert receipt["trade_day"] == DAY and all(s["trade_day"] == DAY for s in stacks) and receipt["the_two_readings_of_a_trade"]["neither_is_named_its_result"] is True
    apart = receipt["counted_apart"]                         # the lines counted apart, by a plain count
    for word, key, test in (("a_start_under_a_way_out_with_one_of_the_ten", "apart", lambda L: True), ("a_start_under_a_way_out_with_none_of_the_ten", "free", lambda L: True),
                            ("starts_with_a_quote_missing_at_the_origin", "free", lambda L: not L["quoted"]),
                            ("starts_whose_origin_line60_is_at_zero_or_empty", "free", lambda L: L["d60"] not in ("with the trade", "against the trade"))):
        want = {}
        for L in P.lines:
            if L["origin"] is not None and not L[key] and test(L):
                want[L["kind"]] = want.get(L["kind"], 0) + 1
        assert {k: v for k, v in apart[word].items() if v} == want, word
    why = [w or "the ways out are read" for w in P.col("calls", "no_way_out_read")]
    assert apart["calls_by_no_way_out_read"] == {w: why.count(w) for w in set(why)} and apart["calls"] == len(why)
    net = receipt["the_trade_days_own_net_way"]["way"]
    assert net == {1: "up", -1: "down", 0: "unchanged"}[P.net]
    end = receipt["the_trade_days_last_event_end_with_both_quotes"]
    assert (end["position_on_tape"], end["best_bid_steps"], end["best_ask_steps"]) == (P.tape.position[P.tape.end_of_day], P.tape.bid[P.tape.end_of_day], P.tape.ask[P.tape.end_of_day])
    for s in stacks:                                        # the words every line carries, and what a yardstick is
        assert s["said"] and s["laid_as"] and s["what_is_slid"] and s["way_out"], s["stack"]
        assert s["a_yardstick"] == all(part.startswith("beside:") for part in s["laid_as"].split(" || ")), s["said"]
