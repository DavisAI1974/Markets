"""THE LAYERS AS THEY STOOD AT THE TICK BEFORE EVERY HISTORIC TRADE'S START (ticket 48, run 916, point L1; step 16 of THE_RESEARCH_PROCESS_COMBINING_20261130.md).

Greg, 2026-11-30: "we start finding the reasons why these are happening and not just seeing the patterns. There has to be markers that are making the
difference ... We'll have to look at full book and mbo data and other layers to see how they differ which is what we should do regardless. That will be the
data we need to know how trades will behave that day so we know which strategies will work better".

For every historic trade of a trade day (the program's own trades, `crypto-ng-tick/crypto-ng-tick-program-trades-<day>.parquet`), the layers at THE TICK BEFORE ITS
START (the same moment `research_prebirth` names: the row just before the row at the trade's onset tape position). Nothing here is a rule, an option or a strategy.

AN L1 LINE IS A LINE AT THE TRADE'S START TICK (ruled 2026-12-01 on reviewer 912's read). Its key is the trade and its onset position (the start tick); every reading in it was read at THE TICK BEFORE THE START
(`tick_position_on_tape`, a column of the line) and is known by the start tick; the trade and its side are known at the start tick, so the own/other words (a quote run's direction, the run's side, `trade_side`)
are known there, and nothing that names the trade or its side is called known at the tick before. Every column says so in `research-layers-columns.csv`.

WHAT IT WRITES (one set per trade day, into the folder `--out`; beside the rows, keyed by `trade` and `onset_position_on_tape`):
  research-layers-<day>.parquet          one line a trade: the span lengths, the book's totals, (c) the calculations' state, (d) the clock and the calendar,
                                         (e) the outside columns, and the facts' counts
  research-layers-<day>-book.parquet     (a) the full book: one line a trade, side and level, EVERY level from the best (no top-N)
  research-layers-<day>-mbo.parquet      (b) the MBO messages of the stretch before: one line a trade, span, action, side, where (at the best / away from it / no
                                         level) and what_happened, with the count and the size; a combination that did not occur in a span has no line (its count is zero)
  research-layers-<day>-receipt.json     how it is proved known at its tick, the readings that are NOT proved by it, the stands-once columns' own proof, the trades set aside
  research-layers-columns.csv            every column by name: its group, what it is, its kind, when its value is known

KNOWN AT ITS TICK, AND HOW IT IS PROVED. Every reading is made from rows, facts lines and book pictures at a tape position at or before the tick. The proof is
in the check (`tests/agent_program/test_research_layers.py`): the same readings are made again from copies of the stored arrays CUT at the tick (the rows after it, the
facts lines known after it and the tape trades after it are gone, and a picture is only taken at or before the tick) and are identical, every reading, for the trades
of the check. The outside columns are read at the tick's row by position and their own `known_from_ns` is checked at or before the tick's received time. NOT PROVED BY
THE CUT: (1) the settlement window's times are the SCHEDULE's own (root/calendar.py `SETTLE_FROM_EASTERN` and `SETTLE_TO_EASTERN`, the constants root/rows.py:212-213 and :349 set `in_settlement_window` from),
a clock fact: seconds since the window's end is given only once the window has ended by the tick; (2) the trade before's end (it is used only where it came at or before the tick; where it did not, the stretch is empty and
`trade_before_had_ended_by_the_tick` says False); (3) the stands-once columns, which are one value for the whole trade day (the receipt proves that they are constant).

WHERE THE STRETCH IS CUT: a span never reaches back past the trade day's own first row (`row_label` = trade day): the rows of the Sunday start-up and of the 5 pm to
6 pm stretch seat the book and are in no count or running total (the standing rule: only the trade days enter a calculation). Where a span would have gone further back
it is cut there and `<span>_cut_at_trade_day_start` says True; a running total's start is then zero (the calculations start at the trade day's first row).

THE BOOK. The platform's book is not run: the book at the tick is the last stored picture at or before the tick (the picture is the book AFTER its own row's message,
proved by `tests/agent_program/test_row_feed_seat.py`) carried forward through the rows to the tick by each row's own `what_happened`. The carry is checked order by order
against the next stored picture (`test_research_layers.py`). Where a row removes or changes an order the carried book does not hold, it is counted (`carry_unseen_orders`).
A level is a price with resting orders; level 0 is the best. The age of an order is the tick row's own time on that clock minus the order's first-entered time ("age since
it first entered") or its took-place time ("age in its present place in line"); the exchange clock and the received clock are both given; the oldest has the largest age.

THE SPANS, side by side, none chosen over another: since the trade before ended (its length in ticks, tape trades and seconds is in the line), the last 20 seconds and 60
seconds (the two stored lines' own spans: a row received after the tick's received time less the span), and the last 50, 100, 200, 400 and 800 ticks (the marks the
research already uses). A span is the rows from its first to its last (the tick before the start). A side is the book's own side B or A, or N (a trade with no side);
no code says which of them is buyward, so nothing is said relative to the trade's side except where the code of research_prebirth does (a quote run's direction).

    python3 -m tools.decider.research_layers --rows-root /home/user/out/rows --out <a folder> [--days 20231002 ...] [--first-trades N]
"""
from __future__ import annotations

import argparse
import bisect
import collections
import csv
import datetime as dt
import glob
import json
import resource
from pathlib import Path
from zoneinfo import ZoneInfo

from root import calendar as root_calendar

import numpy as np
import pyarrow as pa

import pyarrow.compute as pc
import pyarrow.parquet as pq

DAYS = ("20231002", "20231003", "20231017")
UNSEEN = "20231018"


def refuse_unseen(days):
    """Trade day 2023-10-18 is the TEST: its daily files are not read by any research program until Greg says; named here in the code, with the reason, and refused by name."""
    if UNSEEN in [str(d).replace("-", "") for d in days]:
        raise ValueError("trade day 2023-10-18 is refused by name: it is the test and stays unseen until Greg says (CLAUDE.md: the research rules)")
SPAN_NAMES = ("since_trade_before_ended", "last_20s", "last_60s", "last_50_ticks", "last_100_ticks", "last_200_ticks", "last_400_ticks", "last_800_ticks")
SECOND_SPANS = {"last_20s": 20, "last_60s": 60}
TICK_SPANS = {"last_50_ticks": 50, "last_100_ticks": 100, "last_200_ticks": 200, "last_400_ticks": 400, "last_800_ticks": 800}
NS = 10 ** 9
ET = ZoneInfo("America/New_York")
TRADE_DAY = "trade day"
CLOCKS = (("first_entered_exchange", "age since it first entered, exchange clock"), ("first_entered_received", "age since it first entered, received clock"),
          ("took_place_exchange", "age in its present place in line, exchange clock"), ("took_place_received", "age in its present place in line, received clock"))
ROW_COLS = ["position_on_tape", "received_time_ns", "exchange_time_ns", "action", "side", "price", "size", "order_number", "what_happened", "order_size_after",
            "levels_from_best", "row_label", "in_settlement_window", "first_entered_exchange_time_ns", "first_entered_received_time_ns", "took_place_exchange_time_ns",
            "took_place_received_time_ns", "entered_before_written_record", "bid_orders", "bid_levels", "bid_total_size", "ask_orders", "ask_levels", "ask_total_size"]
CALC_FILES = {"book_totals": None, "quote_runs": None, "turn_peaks": None, "open_stories": None}
FACT_FILES = ("refills", "sweeps", "together")
FLOOR_NOTE = "L2's floor is in tools/decider/research_layers_laid.py (FLOOR)"
OUTSIDE_ONCE = ("x01_", "x03_", "x08_", "x11_", "x12_", "x06_", "x13_curve_settled")
OUTSIDE_INSIDE = ("x02_", "x05_", "x07_", "x09_", "x10_", "x13_curve_traded")
PICTURE_COLS = ["picture_position", "side", "price", "place_in_line", "order_number", "size", "first_entered_exchange_time_ns", "first_entered_received_time_ns",
                "took_place_exchange_time_ns", "took_place_received_time_ns", "carried_over_weekend", "entered_before_written_record"]
LATE = 10 ** 12          # a placing made after the picture gets a place behind every order of the picture


def _ints(col):
    """An arrow column as exact int64 with -1 where it is empty (a float would lose the nanoseconds)."""
    col = col.combine_chunks() if isinstance(col, pa.ChunkedArray) else col
    return pc.fill_null(col.cast(pa.int64()), -1).to_numpy(zero_copy_only=False)


def _strs(col):
    return np.array(col.to_pylist(), dtype=object)


# ---------------------------------------------------------------------------------------------------------------------------- the stored rows
def part_files(folder, kind, day):
    return sorted(glob.glob(str(Path(folder) / f"{kind}-{day}-part*.parquet")))


def load_rows(folder, day, upto_position=None):
    """The stored rows of the trade day's files as arrays by row index, whole parts in order, stopping after the part whose last place reaches `upto_position`."""
    out = collections.defaultdict(list)
    for f in part_files(folder, "rows", day):
        t = pq.read_table(f, columns=ROW_COLS)
        for c in ROW_COLS:
            col = t.column(c)
            out[c].append(_strs(col) if c in ("action", "side", "what_happened", "row_label") else
                          col.combine_chunks().fill_null(False).to_numpy(zero_copy_only=False).astype(bool) if c in ("in_settlement_window", "entered_before_written_record") else _ints(col))
        if upto_position is not None and int(out["position_on_tape"][-1][-1]) >= upto_position:
            break
    return {c: np.concatenate(v) for c, v in out.items()}


def load_calcs(folder, day, n):
    """The four calculations' columns by row index (the first n rows; they have the rows' own places). A column that is empty at a row is NaN (floats) or None."""
    out = {}
    for name in CALC_FILES:
        parts = []
        for f in part_files(folder, f"calc-{name}", day):
            parts.append(pq.read_table(f))
            if sum(p.num_rows for p in parts) >= n:
                break
        t = pa.concat_tables(parts).slice(0, n)
        for c in t.schema.names:
            if c == "position_on_tape":
                out[f"{name}.position_on_tape"] = _ints(t.column(c))
            elif pa.types.is_string(t.schema.field(c).type):
                out[f"{name}.{c}"] = _strs(t.column(c))
            else:
                out[f"{name}.{c}"] = t.column(c).combine_chunks().cast(pa.float64()).to_numpy(zero_copy_only=False)
    return out


def load_facts(folder, day):
    out = {}
    for kind in FACT_FILES + ("resting",):
        fs = part_files(folder, f"calc-{kind}-facts", day)
        t = pa.concat_tables([pq.read_table(f) for f in fs])
        out[kind] = {c: (_strs(t.column(c)) if pa.types.is_string(t.schema.field(c).type) else
                         t.column(c).combine_chunks().cast(pa.float64()).to_numpy(zero_copy_only=False) if pa.types.is_floating(t.schema.field(c).type) else _ints(t.column(c)))
                     for c in t.schema.names}
    return out


def load_trades(folder, day):
    t = pq.read_table(Path(folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                      columns=["trade", "side", "onset_position_on_tape", "onset_received_ns", "end_position_on_tape", "end_received_ns"]).to_pylist()
    tapes = pq.read_table(Path(folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy()
    return t, np.asarray(tapes, np.int64)


# ---------------------------------------------------------------------------------------------------------------------------- the full book
class Book:
    """The resting orders: order number -> [side, price, size, first_entered_exchange, first_entered_received, took_place_exchange, took_place_received,
    carried_over_weekend, entered_before_written_record, place]. `place` orders the line (the front has the least)."""

    def __init__(self):
        self.o = {}
        self.later = LATE
        self.unseen = 0

    def seat(self, pic):
        """From a stored picture (arrays in book order, each line front first)."""
        self.o = {}
        for i in range(len(pic["order_number"])):
            self.o[int(pic["order_number"][i])] = [pic["side"][i], int(pic["price"][i]), int(pic["size"][i]), int(pic["first_entered_exchange_time_ns"][i]),
                                                   int(pic["first_entered_received_time_ns"][i]), int(pic["took_place_exchange_time_ns"][i]),
                                                   int(pic["took_place_received_time_ns"][i]), bool(pic["carried_over_weekend"][i]),
                                                   bool(pic["entered_before_written_record"][i]), int(pic["place_in_line"][i])]

    def row(self, R, i):
        """Carry one stored row's own message through the book (what the row says happened to its order)."""
        w, no = R["what_happened"][i], int(R["order_number"][i])
        if w == "joined":
            self.later += 1
            self.o[no] = [R["side"][i], int(R["price"][i]), int(R["order_size_after"][i]), int(R["first_entered_exchange_time_ns"][i]),
                          int(R["first_entered_received_time_ns"][i]), int(R["took_place_exchange_time_ns"][i]), int(R["took_place_received_time_ns"][i]),
                          False, bool(R["entered_before_written_record"][i]), self.later]
        elif w in ("left by cancel", "left by fill"):
            if self.o.pop(no, None) is None:
                self.unseen += 1
        elif w in ("shrank", "shrank by fill", "stayed"):
            if no in self.o:
                self.o[no][2] = int(R["order_size_after"][i])
            else:
                self.unseen += 1
        elif w.startswith("lost its place"):
            if no in self.o:
                o = self.o[no]
                self.later += 1
                # the row's own took-place columns still hold the place it LEFT; the new place is taken at this message (proved against the stored pictures)
                o[1], o[2], o[5], o[6], o[9] = int(R["price"][i]), int(R["order_size_after"][i]), int(R["exchange_time_ns"][i]), int(R["received_time_ns"][i]), self.later
            else:
                self.unseen += 1
        elif w == "book cleared":
            self.o.clear()
        # "no change": the trade and fill messages: nothing rests differently

    def levels(self):
        """{side: [(price, [orders in line order]) from the best]}; an order is its list (see the class)."""
        out = {}
        for side, rev in (("B", True), ("A", False)):
            lines = collections.defaultdict(list)
            for no, o in self.o.items():
                if o[0] == side:
                    lines[o[1]].append((o[9], no, o))
            out[side] = [(p, [(no, o) for _, no, o in sorted(lines[p])]) for p in sorted(lines, reverse=rev)]
        return out


class Pictures:
    """The stored book pictures of a trade day, found by the row groups' own first and last place; a picture is read whole (it can span two row groups)."""

    def __init__(self, folder, day):
        self.groups = []
        for f in part_files(folder, "book-pictures", day):
            m = pq.ParquetFile(f).metadata
            for g in range(m.num_row_groups):
                s = m.row_group(g).column(0).statistics
                self.groups.append((f, g, int(s.min), int(s.max)))
        self._cache = {}

    def _read(self, k):
        if k not in self._cache:
            if len(self._cache) > 3:
                self._cache.pop(next(iter(self._cache)))
            f, g, _, _ = self.groups[k]
            self._cache[k] = pq.ParquetFile(f).read_row_group(g, columns=PICTURE_COLS)
        return self._cache[k]

    def last_at_or_before(self, tick_position):
        """The place of the last picture at or before the tick, or None where none is stored that early."""
        ks = [k for k, (_, _, lo, hi) in enumerate(self.groups) if lo <= tick_position]
        for k in reversed(ks):
            col = self._read(k).column("picture_position").to_numpy()
            j = np.searchsorted(col, tick_position, "right")
            if j > 0:
                return int(col[j - 1])
        return None

    def picture(self, place):
        parts = []
        for k, (_, _, lo, hi) in enumerate(self.groups):
            if lo <= place <= hi:
                t = self._read(k)
                col = t.column("picture_position").to_numpy()
                a, b = np.searchsorted(col, place, "left"), np.searchsorted(col, place, "right")
                if b > a:
                    parts.append(t.slice(int(a), int(b - a)))
        t = pa.concat_tables(parts)
        return {c: (_strs(t.column(c)) if c == "side" else _ints(t.column(c)) if c not in ("carried_over_weekend", "entered_before_written_record") else
                    t.column(c).combine_chunks().fill_null(False).to_numpy(zero_copy_only=False)) for c in PICTURE_COLS}


def book_at(R, pictures, tick):
    """(book, picture place used or None, rows carried) at the tick index: the last picture at or before the tick's place, carried through the rows after it."""
    tpos = int(R["position_on_tape"][tick])
    p = pictures.last_at_or_before(tpos)
    b = Book()
    first = int(R["position_on_tape"][0])
    if p is None:
        if first != 0:
            raise ValueError(f"no stored picture at or before place {tpos} and the trade day does not begin at place 0")
        start = 0
    else:
        b.seat(pictures.picture(p))
        start = int(np.searchsorted(R["position_on_tape"], p, "right"))
    for i in range(start, tick + 1):
        b.row(R, i)
    return b, p, tick + 1 - start


def level_lines(book, tick_exch, tick_recv):
    """Every level of both sides from the best: dicts, one a side and level (no top-N)."""
    out = []
    ticks = {"first_entered_exchange": tick_exch, "first_entered_received": tick_recv, "took_place_exchange": tick_exch, "took_place_received": tick_recv}
    idx = {"first_entered_exchange": 3, "first_entered_received": 4, "took_place_exchange": 5, "took_place_received": 6}
    for side, levels in book.levels().items():
        best = levels[0][0] if levels else None
        for lv, (price, orders) in enumerate(levels):
            l = dict(side=side, level=lv, price=price, price_from_best=abs(price - best), orders=len(orders), size=sum(o[2] for _, o in orders),
                     size_carried_over_weekend=sum(o[2] for _, o in orders if o[7]), orders_carried_over_weekend=sum(1 for _, o in orders if o[7]),
                     size_entered_before_written_record=sum(o[2] for _, o in orders if o[8]), orders_entered_before_written_record=sum(1 for _, o in orders if o[8]))
            for c, _ in CLOCKS:
                ages = [ticks[c] - o[idx[c]] for _, o in orders if o[idx[c]] >= 0]
                l[f"oldest_{c}_age_ns"] = max(ages) if ages else None
                l[f"newest_{c}_age_ns"] = min(ages) if ages else None
                l[f"orders_with_a_{c}_time"] = len(ages)
            no, f = orders[0]
            l.update(front_order_number=no, front_size=f[2], front_carried_over_weekend=f[7], front_entered_before_written_record=f[8])
            for c, _ in CLOCKS:
                l[f"front_{c}_age_ns"] = ticks[c] - f[idx[c]] if f[idx[c]] >= 0 else None
            out.append(l)
    return out


# ---------------------------------------------------------------------------------------------------------------------------- the readings
class Ctx:
    """Everything a reading may use, by row index. `cut(n)` makes the same with every array cut at n rows (the proof of known-at-its-tick)."""

    def __init__(self, R, calcs, facts, trades, tapes, day):
        self.R, self.calcs, self.facts, self.trades, self.tapes, self.day = R, calcs, facts, trades, tapes, day
        self.n = len(R["position_on_tape"])
        self.pos, self.recv, self.exch = R["position_on_tape"], R["received_time_ns"], R["exchange_time_ns"]
        self.eligible = R["row_label"] == TRADE_DAY
        self.first_eligible = int(np.argmax(self.eligible)) if self.eligible.any() else self.n
        where = np.where(R["levels_from_best"] < 0, 2, np.where(R["levels_from_best"] == 0, 0, 1))
        self.where = where
        key = [(a, s, int(w), h) for a, s, w, h in zip(R["action"], R["side"], where, R["what_happened"])]
        self.combos = sorted(set(key))
        code = {k: i for i, k in enumerate(self.combos)}
        self.code = np.fromiter((code[k] for k in key), np.int64, len(key))
        self.sizes = R["size"]

    def cut(self, n):
        R = {k: v[:n] for k, v in self.R.items()}
        calcs = {k: v[:n] for k, v in self.calcs.items()}
        last = int(R["position_on_tape"][-1])
        facts = {}
        for kind, t in self.facts.items():
            keep = t["known_position"] <= last
            facts[kind] = {c: v[keep] for c, v in t.items()}
        return Ctx(R, calcs, facts, self.trades, self.tapes[self.tapes <= last], self.day)


def _runs(flags, recv):
    out, i, n = [], 0, len(flags)
    while i < n:
        if flags[i]:
            j = i
            while j + 1 < n and flags[j + 1]:
                j += 1
            out.append((int(recv[i]), int(recv[j])))
            i = j + 1
        else:
            i += 1
    return out


def trade_ticks(ctx):
    """For each trade in order: (tick index or None, the trade before's end index or None)."""
    pos, recv = ctx.pos, ctx.recv
    out, prev_end = [], None
    for t in ctx.trades:
        first = int(np.searchsorted(pos, t["onset_position_on_tape"]))
        out.append((first - 1 if first > 0 else None, prev_end))
        prev_end = (int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
                    else int(np.searchsorted(recv, t["end_received_ns"], "right")) - 1)
    return out


def span_bounds(ctx, tick, prev_end):
    """{span: (lo, hi, cut)} row indexes lo..hi inclusive (hi = the tick), cut at the trade day's first row; lo > hi is an empty span."""
    F = ctx.first_eligible
    out = {}
    lo = prev_end + 1 if prev_end is not None and prev_end < tick else tick + 1
    out["since_trade_before_ended"] = (max(lo, F), tick, lo < F)
    for name, s in SECOND_SPANS.items():
        lo = int(np.searchsorted(ctx.recv[:tick + 1], ctx.recv[tick] - s * NS, "right"))
        out[name] = (max(lo, F), tick, lo < F)
    for name, n in TICK_SPANS.items():
        lo = tick - n + 1
        out[name] = (max(lo, F), tick, lo < F)
    return out


def mbo_lines(ctx, tick, spans):
    out = []
    for name, (lo, hi, _) in spans.items():
        if hi < lo:
            continue
        cnt = np.bincount(ctx.code[lo:hi + 1], minlength=len(ctx.combos))
        sz = ctx.sizes[lo:hi + 1]
        siz = np.bincount(ctx.code[lo:hi + 1], weights=np.where(sz >= 0, sz, 0), minlength=len(ctx.combos))        # the size of the messages that HAVE a size
        nos = np.bincount(ctx.code[lo:hi + 1][sz < 0], minlength=len(ctx.combos))                                    # the messages with no size, counted: never a 0 added in silence
        for k in np.nonzero(cnt)[0]:
            a, s, w, h = ctx.combos[k]
            out.append(dict(span=name, action=a, side=s, where=("at the best", "away from the best", "no level")[w], what_happened=h, messages=int(cnt[k]), size=int(siz[k]), messages_with_no_size=int(nos[k])))
    return out


def _nan_none(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else x


def wide_line(ctx, k, tick, prev_end, book_summary):
    """One trade's wide line: spans, calculations' state, facts counts, the clock and the calendar. Every value is read at an index at or before the tick."""
    t = ctx.trades[k]
    spans = span_bounds(ctx, tick, prev_end)
    L = dict(trade=t["trade"], onset_position_on_tape=t["onset_position_on_tape"], trade_side=t["side"], tick_position_on_tape=int(ctx.pos[tick]),
             tick_received_ns=int(ctx.recv[tick]), tick_exchange_ns=int(ctx.exch[tick]), tick_is_trade_day_row=bool(ctx.eligible[tick]),
             trade_before_had_ended_by_the_tick=bool(prev_end is not None and prev_end < tick))
    L.update(book_summary)
    for name, (lo, hi, cut) in spans.items():
        n = max(hi - lo + 1, 0)
        L[f"span {name} | ticks"] = n
        L[f"span {name} | tape trades"] = int(np.searchsorted(ctx.tapes, ctx.pos[hi], "right") - np.searchsorted(ctx.tapes, ctx.pos[lo], "left")) if n else 0
        L[f"span {name} | seconds"] = (int(ctx.recv[hi]) - int(ctx.recv[lo])) / NS if n else 0.0
        L[f"span {name} | cut_at_trade_day_start"] = bool(cut)
    gap = (int(ctx.recv[tick]) - ctx.trades[k - 1]["end_received_ns"]) / NS if k and prev_end is not None and prev_end < tick else None
    L["gap_seconds_since_trade_before_ended"] = gap                 # as it is: never clipped to 0
    L["gap_is_negative"] = None if gap is None else ("negative: the trade before's stored end moment is after the tick's received time" if gap < 0 else "not negative")
    # (c) the calculations' own state
    for key, arr in ctx.calcs.items():
        if key.endswith("position_on_tape"):
            continue
        v = arr[tick]
        L[f"calc-{key} | at the tick"] = _nan_none(v.item() if hasattr(v, "item") else v)
    for key, arr in ctx.calcs.items():
        if key.endswith("position_on_tape") or arr.dtype == object or key.split(".")[1] in ("bid_run_start_position", "ask_run_start_position", "run_first_trade_position", "quote_run_facts_known", "turn_peak_facts_known") or "open_high_position" in key:
            continue
        for name, (lo, hi, cut) in spans.items():
            if hi < lo:
                L[f"calc-{key} | change over {name}"] = None
                continue
            if lo - 1 < ctx.first_eligible:
                base = 0.0 if key.startswith("book_totals") else None      # a running total starts at zero at the trade day's first row; a state has no earlier value
            else:
                base = arr[lo - 1]
            L[f"calc-{key} | change over {name}"] = None if base is None else _nan_none(float(arr[hi] - base))
    for side, ks in (("bid", "bid_run_direction"), ("ask", "ask_run_direction")):
        d = ctx.calcs[f"quote_runs.{ks}"][tick]
        L[f"calc-quote_runs.{ks} | at the tick, own or other"] = None if d is None else ("own" if (d == "up") == (t["side"] == "buy") else "other")
    L["calc-turn_peaks.run_side | at the tick, own or other"] = None
    rs = ctx.calcs["turn_peaks.run_side"][tick]
    if rs is not None:
        L["calc-turn_peaks.run_side | at the tick, own or other"] = "own" if (rs == "buy") == (t["side"] == "buy") else "other"
    # the last resting-facts line before the tick, overall and for each of its kinds
    rf = ctx.facts["resting"]
    upto = int(np.searchsorted(rf["known_position"], ctx.pos[tick], "right"))
    kinds = sorted(set(rf["about"]))
    picks = {"any": upto - 1}
    for a in kinds:
        m = np.nonzero(rf["about"][:upto] == a)[0]
        picks[a] = int(m[-1]) if len(m) else -1
    for a, j in picks.items():
        for c, arr in rf.items():
            L[f"calc-resting-facts | last line before the tick: {a} | {c}"] = None if j < 0 else _nan_none(arr[j].item() if hasattr(arr[j], "item") else arr[j])
    # counts over the spans of the facts lines
    for kind in FACT_FILES:
        f = ctx.facts[kind]
        values = sorted(set(f["fact"]))
        for name, (lo, hi, _) in spans.items():
            if hi < lo:
                a = b = 0
            else:
                a, b = np.searchsorted(f["known_position"], ctx.pos[lo], "left"), np.searchsorted(f["known_position"], ctx.pos[hi], "right")
            for v in values:
                L[f"calc-{kind}-facts | {v} | lines in {name}"] = int(np.sum(f["fact"][a:b] == v)) if b > a else 0
    # (d) the clock and the calendar
    L.update(clock_and_calendar(ctx, tick, t))
    return L


def settlement_window_ns(day):
    """The settlement window's start and end (exchange clock, nanoseconds): the schedule's own times, 14:28 to 14:30 Eastern, from root/calendar.py (`SETTLE_FROM_EASTERN`, `SETTLE_TO_EASTERN`),
    the same constants root/rows.py:212-213 and :349 set `in_settlement_window` from (`settle_from <= te < settle_to`, `te` the exchange time). Never a later row's received time."""
    return (root_calendar.to_ns(root_calendar.eastern(day, root_calendar.SETTLE_FROM_EASTERN)), root_calendar.to_ns(root_calendar.eastern(day, root_calendar.SETTLE_TO_EASTERN)))


def day_of(folder_name):
    return dt.date(int(folder_name[:4]), int(folder_name[4:6]), int(folder_name[6:]))


def clock_and_calendar(ctx, tick, t):
    day = day_of(ctx.day)
    start = dt.datetime.combine(day - dt.timedelta(days=1), dt.time(18, 0), tzinfo=ET)
    start_ns = int(start.timestamp()) * NS
    r, e = int(ctx.recv[tick]), int(ctx.exch[tick])
    at = dt.datetime.fromtimestamp(r / NS, ET)
    L = {"calendar_trade_day": day.isoformat(), "clock_seconds_since_18_00_eastern_start_received": (r - start_ns) / NS,
         "clock_seconds_since_18_00_eastern_start_exchange": (e - start_ns) / NS, "clock_hour_eastern": at.hour,
         "clock_minute_of_hour_eastern": at.minute, "calendar_day_of_week_of_the_trade_day": day.strftime("%A"), "calendar_day_of_week_eastern_at_the_tick": at.strftime("%A"),
         "calendar_in_settlement_window_at_the_tick": bool(ctx.R["in_settlement_window"][tick])}
    w_start, w_end = settlement_window_ns(day)
    L["calendar_seconds_to_the_settlement_window_start"] = (w_start - e) / NS if e < w_start else None
    L["calendar_seconds_since_the_settlement_window_end"] = (e - w_end) / NS if e >= w_end else None     # known at the tick only once the window has ended by then
    return L


# ---------------------------------------------------------------------------------------------------------------------------- the outside columns
def outside_columns(folder, day):
    names = pq.read_schema(part_files(folder, "rows", day)[0]).names
    once = [c for c in names if c.startswith(OUTSIDE_ONCE)]
    inside = [c for c in names if c.startswith(OUTSIDE_INSIDE)]
    return once, inside


def read_rows_at(folder, day, cols, wanted):
    """{col: {index: value}} for the row indexes in `wanted`, read part by part in groups of columns."""
    files = part_files(folder, "rows", day)
    wanted = sorted(set(int(i) for i in wanted))
    out = {c: {} for c in cols}
    base = 0
    for f in files:
        n = pq.ParquetFile(f).metadata.num_rows
        here = [i for i in wanted if base <= i < base + n]
        if here:
            sel = np.array(here) - base
            for g in range(0, len(cols), 40):
                t = pq.read_table(f, columns=cols[g:g + 40])
                for c in cols[g:g + 40]:
                    vals = t.column(c).combine_chunks().take(pa.array(sel)).to_pylist()
                    out[c].update(zip(here, vals))
        base += n
    return out


def outside_line(ctx, tick, prev_end, vals, once, inside):
    """The outside columns of one trade: those that stand once for the trade day (the value), those that change inside it (the value at the tick, its change since the
    trade before ended where it had, and over the last 60 seconds)."""
    j60 = max(int(np.searchsorted(ctx.recv[:tick + 1], ctx.recv[tick] - 60 * NS, "right")) - 1, 0)
    jb = prev_end if (prev_end is not None and prev_end < tick) else None
    L = {}
    for c in once:
        L[f"outside once | {c}"] = vals[c][tick]
    for c in inside:
        v = vals[c][tick]
        L[f"outside inside | {c} | at the tick"] = v
        if c.endswith("_known_from_ns"):
            continue
        for tag, j in (("since the trade before ended", jb), ("over the last 60 seconds", j60)):
            if j is None:
                L[f"outside inside | {c} | change {tag}"] = None
                continue
            w = vals[c][j]
            L[f"outside inside | {c} | change {tag}"] = (None if v is None or w is None else (v - w) if isinstance(v, (int, float)) else ("changed" if v != w else "the same"))
    return L


def wanted_rows(ctx, ticks):
    s = set()
    for tick, prev_end in ticks:
        if tick is None:
            continue
        s.add(tick)
        s.add(max(int(np.searchsorted(ctx.recv[:tick + 1], ctx.recv[tick] - 60 * NS, "right")) - 1, 0))
        if prev_end is not None and prev_end < tick:
            s.add(prev_end)
    return s


# ---------------------------------------------------------------------------------------------------------------------------- one trade day
def known_proof_cuts(ctx, k, tick):
    """The readings of trade k made again from the arrays cut at its tick (the proof); returns (book lines, mbo lines, wide line without the outside) of the cut."""
    c = ctx.cut(tick + 1)
    ticks = trade_ticks(c)
    return c, ticks[k]


class Prep:
    """What one trade day's lines need, loaded once: the rows, the calculations, the facts, the pictures, the outside column names. `lines_for` makes lines from it a slice at a time."""


def prepare(rows_root, day, trades, tapes, first_trades=None, with_outside=True):
    refuse_unseen([day])
    folder = Path(rows_root) / day
    if first_trades is not None:
        trades = trades[:first_trades]
    R = load_rows(folder, day, upto_position=max(t["onset_position_on_tape"] for t in trades) if first_trades is not None else None)
    calcs = load_calcs(folder, day, len(R["position_on_tape"]))
    pr = Prep()
    pr.folder, pr.day, pr.R, pr.with_outside = folder, day, R, with_outside
    pr.ctx = Ctx(R, calcs, load_facts(folder, day), trades, tapes, day)
    pr.pictures = Pictures(folder, day)
    pr.ticks = trade_ticks(pr.ctx)
    pr.once, pr.inside = outside_columns(folder, day)
    return pr


def lines_for(pr, ks, extra_fn=None, key_extra=None):
    """The lines of trades (or moves) number `ks` (positions in the trade list): yields (k, wide line, book lines, mbo lines) and, where there is no row before the start, (k, None, reason, None).
    `extra_fn(ctx, k, tick, prev_end)` adds readings to the wide line; `key_extra(trade)` adds keys to every line of the book and the MBO counts."""
    ctx, R, day = pr.ctx, pr.R, pr.day
    ks = list(ks)
    vals = read_rows_at(pr.folder, day, pr.once + pr.inside, wanted_rows(ctx, [pr.ticks[k] for k in ks])) if pr.with_outside else None
    for k in ks:
        tick, prev_end = pr.ticks[k]
        t = ctx.trades[k]
        if tick is None or tick < 0:
            yield k, None, "no row before the trade's start tick in the stored rows", None
            continue
        b, p, carried = book_at(R, pr.pictures, tick)
        lines = level_lines(b, int(ctx.exch[tick]), int(ctx.recv[tick]))
        bs = lambda side, f: sum(f(l) for l in lines if l["side"] == side)
        summary = dict(book_picture_place_used=p, book_rows_carried_from_the_picture=carried, carry_unseen_orders=b.unseen, book_orders_total=len(b.o),
                       book_bid_levels=bs("B", lambda l: 1), book_ask_levels=bs("A", lambda l: 1), book_bid_size_total=bs("B", lambda l: l["size"]), book_ask_size_total=bs("A", lambda l: l["size"]),
                       book_matches_the_row_totals=bool(R["bid_total_size"][tick] == bs("B", lambda l: l["size"]) and R["ask_total_size"][tick] == bs("A", lambda l: l["size"])
                                                         and R["bid_orders"][tick] == bs("B", lambda l: l["orders"]) and R["ask_orders"][tick] == bs("A", lambda l: l["orders"])
                                                         and R["bid_levels"][tick] == bs("B", lambda l: 1) and R["ask_levels"][tick] == bs("A", lambda l: 1)))
        w = wide_line(ctx, k, tick, prev_end, summary)
        w["trade_day"] = day
        if pr.with_outside:
            w.update(outside_line(ctx, tick, prev_end, vals, pr.once, pr.inside))
        if extra_fn:
            w.update(extra_fn(ctx, k, tick, prev_end))
        key = dict(trade_day=day, trade=t["trade"], onset_position_on_tape=t["onset_position_on_tape"], trade_side=t["side"], tick_position_on_tape=int(ctx.pos[tick]))
        if key_extra:
            key.update(key_extra(t))
        yield k, w, [{**key, **l} for l in lines], [{**key, **m} for m in mbo_lines(ctx, tick, span_bounds(ctx, tick, prev_end))]


def build(rows_root, day, first_trades=None, with_outside=True):
    """The readings of a trade day: (wide lines, book lines, mbo lines, set-aside trades, ctx, receipt facts)."""
    folder = Path(rows_root) / day
    trades, tapes = load_trades(folder, day)
    pr = prepare(rows_root, day, trades, tapes, first_trades, with_outside)
    wide, book, mbo, aside = [], [], [], []
    for k, w, bl, ml in lines_for(pr, range(len(pr.ctx.trades))):
        if w is None:
            aside.append(dict(trade=pr.ctx.trades[k]["trade"], reason=bl))
        else:
            wide.append(w)
            book += bl
            mbo += ml
    return wide, book, mbo, aside, pr.ctx, dict(once=pr.once, inside=pr.inside)


def constant_proof(folder, day, once):
    """For each stands-once column: how many different values it holds over the trade day's own rows (`row_label` = trade day; one means it stands once) and over
    every stored row (the Sunday start-up and the 5 pm to 6 pm stretch rows can hold another value: they are not the trade day)."""
    out = {}
    for c in once:
        mine, every = set(), set()
        for f in part_files(folder, "rows", day):
            t = pq.read_table(f, columns=[c, "row_label"])
            col = t.column(0).combine_chunks()
            every.update(col.unique().to_pylist())
            mine.update(pc.filter(col, pc.equal(t.column(1).combine_chunks(), TRADE_DAY)).unique().to_pylist())
        out[c] = len(mine)
        out[c + " (every stored row)"] = len(every)
    return out


READ_AT = "read at the tick before the start; known by the start tick"
NAMES_THE_TRADE = "known at the start tick: it names the trade or its side (not known at the tick before)"


def column_dictionary(wide_cols, once, inside):
    rows = []
    for c in wide_cols:
        if c in ("trade", "onset_position_on_tape", "trade_side", "trade_day") or c.endswith("at the tick, own or other"):
            rows.append((c, "key" if not c.endswith("own or other") else "c", "the trade, where it starts (the start tick) and its side, or a state said as own or other against the trade's side", "key", NAMES_THE_TRADE))
        elif c.startswith("outside once | "):
            rows.append((c, "e", "an outside column that stands once for the whole trade day (can tell trade days apart and no more)", "stands once for the trade day", "from the moment it became known (its own known_from column); " + READ_AT))
        elif c.startswith("outside inside | "):
            rows.append((c, "e", "an outside column that changes inside a trade day: its value at the tick, or its change since the trade before ended or over the last 60 seconds", "changes inside the trade day", READ_AT + " (its known_from_ns is at or before the tick)"))
        elif c.startswith("calc-"):
            rows.append((c, "c", "a calculation's own state at the tick, its running total or state differenced over a span, or a count of its facts lines over a span", "changes inside the trade day", READ_AT))
        elif c.startswith("span "):
            rows.append((c, "b", "the length of a span of the stretch before in ticks, tape trades or seconds, or whether it was cut at the trade day's first row", "changes inside the trade day", READ_AT))
        elif c.startswith(("clock_", "calendar_")):
            rows.append((c, "d", "the clock or the calendar, read from the tick's own time and the trade day's date (no new data); the settlement window is root/calendar.py's schedule", "clock and calendar", READ_AT))
        elif c.startswith(("book_", "carry_")):
            rows.append((c, "a", "a total of the carried full book at the tick, kept beside it as a check of the carry", "changes inside the trade day", READ_AT))
        else:
            rows.append((c, "key", "the tick before the start and its time, or a count kept beside the readings", "key", READ_AT))
    return rows


def union_keys(lines):
    """Every key of every line, in the order first seen (the dictionary names a key that only a later line holds)."""
    return list(dict.fromkeys(k for l in lines for k in l))


def _write_parquet(path, rows):
    if not rows:
        pq.write_table(pa.table({}), path)
        return 0
    cols = list(dict.fromkeys(k for r in rows for k in r))
    pq.write_table(pa.table({c: pa.array([r.get(c) for r in rows]) for c in cols}), path, compression="zstd")
    return len(rows)


def run(rows_root, out, days=DAYS, first_trades=None):
    refuse_unseen(days)
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    if rows_root in out.parents or out == rows_root:
        raise ValueError(f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    made, dictionary = {}, {}
    for day in days:
        wide, book, mbo, aside, ctx, cols = build(rows_root, day, first_trades)
        made[f"research-layers-{day}.parquet"] = _write_parquet(out / f"research-layers-{day}.parquet", wide)
        made[f"research-layers-{day}-book.parquet"] = _write_parquet(out / f"research-layers-{day}-book.parquet", book)
        made[f"research-layers-{day}-mbo.parquet"] = _write_parquet(out / f"research-layers-{day}-mbo.parquet", mbo)
        receipt = dict(trade_day=day, trades_in_the_program=len(ctx.trades), trades_with_a_line=len(wide), trades_set_aside=aside, first_trades_only=first_trades,
                       stands_once_columns_distinct_values_over_the_whole_trade_day=constant_proof(rows_root / day, day, cols["once"]) if first_trades is None else "not made on a part run",
                       carry_unseen_orders_total=sum(w["carry_unseen_orders"] for w in wide), book_differs_from_the_row_totals=[w["trade"] for w in wide if not w["book_matches_the_row_totals"]],
                       not_proved_by_the_cut=["trade_before_had_ended_by_the_tick",
                                              "outside once | * (one value for the trade day)"],
                       peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        (out / f"research-layers-{day}-receipt.json").write_text(json.dumps(receipt, indent=1, default=str))
        dictionary.update({c: r for c, *r in [(x[0], *x[1:]) for x in column_dictionary(union_keys(wide), cols["once"], cols["inside"])]})
    with open(out / "research-layers-columns.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["column", "group", "what it is", "kind", "when its value is known"])
        for c, r in dictionary.items():
            w.writerow([c, *r])
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", nargs="*", default=list(DAYS))
    ap.add_argument("--first-trades", type=int, default=None)
    a = ap.parse_args(argv)
    for name, n in run(a.rows_root, a.out, tuple(a.days), a.first_trades).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
