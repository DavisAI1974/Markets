"""THE NATURAL GAS LOOK-AHEAD TIME, COUNTED FRESH (entry N-24 of the one research file).

Greg (2026-12-26, forty-fourth session): "we have to calc it for nat gas. We would use the same steps though, just not
with crypto"; "if you don't find it then we recalc it but disregard the earlier findings you referenced and start
fresh. Do not let your original findings influence a new calc if needed". His go (forty-fifth session): "Take
recommendations and you have my go". NOTHING IS SET FROM ANY EARLIER FIGURE: no span, no lag, no cut-off is carried in
from the crypto work or from an older handoff. THE STEPS are the crypto steps and nothing else of it: a reading that
leans, set against price's next move, with the distance in time between them looked at both ways (before and after),
beside the same count with the two slid apart. Here they are made AT THE TICK, timed to the nanosecond, with no grid,
EACH EVENT ITS OWN, each trade day and each way its own. HOW IT IS READ (his words): no right or wrong, only why and
how; a reading is said for everything it tells. This program counts nothing as right or wrong and draws no line.

THE READINGS, each its own, each +1 (leans up), -1 (leans down) or 0 (no reading: equal, zero or empty):
  THE BOOK, read at the settled quote only (the last row of an exchange event: the book after the whole event):
    size_at_the_best_quote            the size at the best bid against the size at the best ask
    size_of_the_best_K_levels         K = 2, 3, 5, 10: the size of the K best price levels of the bids against the asks
                                      (all of a side's levels where it has fewer); no weighting, no mid price
    size_of_the_whole_book            every level of each side
    The levels are walked from the stored rows themselves (what each tick did to the line it touched) and checked on
    EVERY row against the row's own stored totals, level count, best price and best size.
  THE LINES, read at every read of the line (a trade received, or the moment trades leave its span):
    line_20s_side, line_60s_side      the stored exhaustion (20 seconds) and dipole (60 seconds) lines: above or below zero
    flow_300s_side                    THE FLOW OVER 300 SECONDS, under its own name: the same figure made by the same two
                                      functions (`crypto_ng.tick.reads`, `crypto_ng.tick.line`) with a span of 300 seconds
                                      (Greg allowed it beside the 60-second line; it is not the dipole and not the exhaustion)
    ..._turn                          which way the line last moved (it rose: up; it fell: down), of any size: NO TURN
                                      AMOUNT IS SET (the stored program's turn amount was tuned on crypto and is not used)

PRICE'S MOVES, each kind its own, each move one line:
  bid, ask    the settled best bid (the best ask) at an event's end differs from the one at the event's end before
  print       a print at another price than the print before
  HOW FAR IT THEN WENT is beside each: the furthest that quote (that print) stood the move's way before it first stood
  back at or beyond where it stood before the move, in price steps from there.

TWO TABLES AND THEIR COUNTS.
  THE MOVES: one line for every move of price. For each reading: where it stood just before the move's own exchange
  event (with the move, against it, no reading), since when (in nanoseconds, in exchange events and in prints: no one
  measurement for everything), and where it did not stand with the move, when it next came with it.
  THE READINGS: one line for every time a reading comes over to a side. For each kind of move: what price did next and
  when, the next move with the reading and the next against it, and whether the reading still stood there.
  A READING THAT CHANGES IN THE SAME EXCHANGE EVENT AS THE PRICE IS WRITTEN "together", NEVER "before" (for a line: a
  read at the very nanosecond the move's event begins, or inside it, is together). FOR A PRINT'S MOVE the moment is THE
  PRINT'S OWN NANOSECOND, not its event's beginning: a line's "before" there is its last read strictly earlier than that
  nanosecond, and MAY HOLD AN EARLIER PRINT OF THE SAME EXCHANGE EVENT; a book reading's "before" is always the one at
  the end of the exchange event before the move's.
  THE COUNTS, for each trade day and each way of the move: how many moves each reading stood with and against just
  before; how long it had stood there (the whole distribution, in tenths); and the same count AT EVERY DISTANCE READ
  before and after the move, EACH beside the count with the moves SLID along the trade day (the moves' times turned by
  an even part of the trade day, 20 times). The distances are GROUPED ONLY TO BE READ: every moment is in the two tables.

WHEN A COLUMN IS KNOWN is on every column of the receipt. The tables lie in `afterwards/` and are never handed to a
decider as they are. The rows outside the trade day are read for ONE thing, seating the order book; nothing is
calculated on them. Gross: no order, fill, fee or cost. Trade day 2023-10-18 is refused before anything of it is read.

    python3 -m root.look_ahead <trade day> --rows <the trade day's daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from crypto_ng.tick import line as line_of_the_reads, reads as reads_of_a_line      # the two line functions, exactly as they are; nothing else of that package
from . import checks
from . import leg_renders as LR
from . import price_swings as PS
from . import tape
from .price_swings import NS_PER_SECOND, parse_trade_day
from .trade_renders import trade_day_bounds

PLACE = "afterwards/look-ahead/"
WHY_PLACE = "what price did after a reading came over, and when a reading came with a move after it, are known only afterwards"
SOURCE = ("root.look_ahead over every stored row of the trade day's files (the book walked level by level), the stored tape trades and the "
          "stored 20-second and 60-second lines; the flow over 300 seconds made here by crypto_ng.tick.reads and crypto_ng.tick.line")
STEP_UNIT = LR.PRICE_UNIT // PS.STEPS_PER_DOLLAR       # a price step in the stored rows' price unit
LEVELS = (1, 2, 3, 5, 10)                              # the best K price levels of a side, each its own reading
FLOW_SECONDS = 300                                     # the flow over 300 seconds (his word: allowed beside the 60-second line)
READ_AT_SECONDS = (0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1800)
#                    a ladder (1, 2 and 5 of every size from a ten-thousandth of a second to 10 seconds, then 20, 30, 60, 120, 300, 600 and
#                    1800 seconds): GROUPED ONLY TO BE READ, set from no earlier figure; every moment is in the tables and any other distance
#                    is one look-up. Three of its steps are the lines' own spans (20, 60 and 300 seconds): see the receipt
SLIDES = 20                                            # the moves' times turned by k/(SLIDES+1) of the trade day's span, k = 1..SLIDES
TENTHS = tuple(range(0, 101, 10))
BUY, SELL, TRADE, CLEAR = "B", "A", "T", "R"           # the tape's codes, as the rows store them
BOUGHT, SOLD = "buy", "sell"                           # a trade's side, as the stored tape trades name it
BOOK_READINGS = (["size_at_the_best_quote"] + [f"size_of_the_best_{k}_levels" for k in LEVELS[1:]] + ["size_of_the_whole_book"])
LINE_READINGS = ["line_20s_side", "line_20s_turn", "line_60s_side", "line_60s_turn", "flow_300s_side", "flow_300s_turn"]
READINGS = BOOK_READINGS + LINE_READINGS
KINDS = ("bid", "ask", "print")
WAYS = {1: "up", -1: "down"}
STOOD = {1: "with the move", -1: "against the move", 0: "no reading"}
TOGETHER, AFTER, NEVER = "together", "after", "not by the end of the trade day"
NONE_BY_THE_END = "none by the end of the trade day"
WALK_COLUMNS = ["position_on_tape", "received_time_ns", "exchange_event", "ends_exchange_event", "action", "side", "price",
                "best_bid", "best_ask", "best_bid_size", "best_ask_size", "bid_total_size", "ask_total_size", "bid_levels", "ask_levels",
                "touched_price", "touched_line_size_before", "touched_line_size_after",
                "left_price", "left_line_size_before", "left_line_size_after"]
NO = -1                                                # an empty whole number in a walked column

AT_THE_MOVE = "at the move's own tick: nothing of the tape later than the move is in it"
BEFORE_THE_MOVE = ("at the move's own tick: a book reading as it stood at the end of the exchange event before the move's; a line as it stood "
                   "strictly before the nanosecond the move's event began (bid, ask) or the print's own nanosecond (print: an earlier print of "
                   "the same exchange event may be in it); nothing of the tape from that moment on is in it")
AT_THE_MOVES_EVENT_END = "at the end of the move's own exchange event (for a print that is later than the print's own tick)"
ABOVE, BELOW, INSIDE = "above every slid count", "below every slid count", "inside the slid counts"
AFTERWARDS = "only afterwards"
AT_THE_READING = "at the reading's own moment: nothing of the tape later than it is in it"


# ---------------------------------------------------------------- the book, walked level by level from the stored rows

def _whole(table, name) -> np.ndarray:
    import pyarrow.compute as pc
    return pc.fill_null(table.column(name), NO).to_numpy(zero_copy_only=False).astype(np.int64)


def the_book(rows_folder: Path, trade_day, upto=None) -> dict:
    """Every stored row of the trade day's files is walked once (the rows outside the trade day only seat the book: nothing
    is calculated on them). A row says which line it touched and that line's size after it (and, for an order that
    changed price, the line it left): the book's levels are kept from that alone. ON EVERY ROW the book so kept is
    checked against the row's own stored figures: each side's total size, its count of levels, its best price and the
    size at its best price; and the touched line's size before the row against the size the walk held. Gives, for the
    rows the gate passes: the columns the tables read, and at every exchange event's end the size of each side's K best
    levels. `upto` (a place on the tape, the last row of an exchange event) cuts the tape there: the check's own use."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    table = pa.concat_tables([pq.read_table(p, columns=WALK_COLUMNS) for p in tape.stored_row_files(rows_folder, trade_day)])
    position = table.column("position_on_tape").to_numpy().astype(np.int64)
    gated = np.fromiter((p for p, _ in tape.rows_for_calculations(rows_folder, trade_day, [])), np.int64)
    if upto is not None:
        table = table.slice(0, int(np.searchsorted(position, upto, "right")))
        position, gated = position[:table.num_rows], gated[gated <= upto]
    n = table.num_rows
    keep = np.isin(position, gated)
    checks.need(int(keep.sum()) == len(gated) > 0, "the rows gate passed a row the stored rows do not hold")
    action, side = table.column("action").to_pylist(), table.column("side").to_pylist()
    ends = np.array(table.column("ends_exchange_event").to_pylist(), bool)
    col = {name: _whole(table, name) for name in WALK_COLUMNS[6:]}
    touched, before, after = col["touched_price"].tolist(), col["touched_line_size_before"].tolist(), col["touched_line_size_after"].tolist()
    left, left_before, left_after = col["left_price"].tolist(), col["left_line_size_before"].tolist(), col["left_line_size_after"].tolist()
    best = (col["best_bid"].tolist(), col["best_ask"].tolist())
    best_size = (col["best_bid_size"].tolist(), col["best_ask_size"].tolist())
    totals = (col["bid_total_size"].tolist(), col["ask_total_size"].tolist())
    levels = (col["bid_levels"].tolist(), col["ask_levels"].tolist())
    lines, prices, total = ({}, {}), ([], []), [0, 0]
    seated = None
    if action[0] != CLEAR:                                 # the files do not begin at a cleared book: it is seated from the stored picture
        _seat(rows_folder, trade_day, int(position[0]), lines, prices, total)
        seated = "after" if _stands(lines, prices, total, 0, best, best_size, totals, levels) else "before"
    depth = np.zeros((2, len(LEVELS), n), np.int64)
    ends_list, deepest = ends.tolist(), LEVELS[-1]

    def put(s, price, was, now, at):
        held = lines[s].get(price, 0)
        checks.need(held == was, f"row at position {at}: the line at {price} held {held} in the walk and {was} on the row")
        if now:
            if not held:
                bisect.insort(prices[s], price)
            lines[s][price] = now
        elif held:
            del lines[s][price]
            prices[s].pop(bisect.bisect_left(prices[s], price))
        total[s] += now - held

    for i in range(n):
        if action[i] == CLEAR:
            lines[0].clear(); lines[1].clear(); prices[0].clear(); prices[1].clear(); total[0] = total[1] = 0
        elif touched[i] != NO and not (i == 0 and seated == "after"):    # a picture that already holds its own row's change is not changed twice
            if side[i] in (BUY, SELL):
                s = 0 if side[i] == BUY else 1
                put(s, touched[i], before[i], after[i], int(position[i]))
                if left[i] != NO:
                    put(s, left[i], left_before[i], left_after[i], int(position[i]))
            else:                                          # a fill of the opening names no side: it changes no line, and the line it names is held
                checks.need(before[i] == after[i] and left[i] == NO and before[i] in (lines[0].get(touched[i], 0), lines[1].get(touched[i], 0)),
                            f"row at position {int(position[i])} names no side and changed a line, or the line it touched is not held so")
        checks.need(_stands(lines, prices, total, i, best, best_size, totals, levels),
                    f"row at position {int(position[i])}: the walked book does not stand as the row's own totals, levels, best price and best size")
        if ends_list[i]:
            for s in (0, 1):
                top = prices[s][:-deepest - 1:-1] if s == 0 else prices[s][:deepest]
                running, k = 0, 0
                for j, price in enumerate(top):
                    running += lines[s][price]
                    if j + 1 == LEVELS[k]:
                        depth[s, k, i] = running
                        k += 1
                for k in range(k, len(LEVELS)):            # fewer levels than K: all of them
                    depth[s, k, i] = running
    r = dict(position=position[keep], received=table.column("received_time_ns").to_numpy()[keep].astype(np.int64),
             event=table.column("exchange_event").to_numpy()[keep].astype(np.int64), ends=ends[keep],
             trade=np.array([a == TRADE for a in action], bool)[keep], rows_walked=n, rows_outside_the_trade_day=int(n - keep.sum()),
             seated="the files begin at a cleared book" if seated is None else f"from the stored picture of the first written row (the book {seated} that row's own change)")
    checks.need(bool(np.all(np.diff(r["position"]) > 0)) and bool(np.all(np.diff(r["received"]) >= 0)), "the stored rows are not in tape order")
    checks.need(np.array_equal(r["ends"], np.r_[r["event"][1:] != r["event"][:-1], True]),
                "an exchange event's last row does not carry the end-of-event flag, or a flagged row is not its event's last")
    for name in ("price", "best_bid", "best_ask"):
        there = (col[name][keep] != NO) & (r["trade"] if name == "price" else True)
        checks.need(bool(np.all(col[name][keep][there] % STEP_UNIT == 0)), f"a stored {name} is not a whole price step")
        r[name] = np.where(there, col[name][keep] // STEP_UNIT, np.nan).astype(float)
    for name in ("best_bid_size", "best_ask_size", "bid_total_size", "ask_total_size", "bid_levels", "ask_levels"):
        r[name] = col[name][keep]
    r["end_rows"] = np.flatnonzero(r["ends"])
    r["depth"] = depth[:, :, keep][:, :, r["end_rows"]]
    return r


def _stands(lines, prices, total, i, best, best_size, totals, levels) -> bool:
    for s in (0, 1):
        if total[s] != totals[s][i] or len(prices[s]) != levels[s][i]:
            return False
        top = (prices[s][-1] if s == 0 else prices[s][0]) if prices[s] else NO
        if top != best[s][i] or (top != NO and lines[s][top] != best_size[s][i]):
            return False
    return True


def _seat(rows_folder: Path, trade_day, first_position: int, lines, prices, total) -> None:
    """The book as the stored picture of the first written row holds it: every order of the whole book, summed by line."""
    import pyarrow.parquet as pq
    files = sorted(Path(rows_folder).glob(f"book-pictures-{trade_day:%Y%m%d}-part*.parquet"))
    checks.need(files, "the stored rows do not begin at a cleared book and no book picture is beside them")
    found = False
    for path in files:
        f = pq.ParquetFile(path)
        for g in range(f.metadata.num_row_groups):
            t = f.read_row_group(g, columns=["picture_position", "why", "side", "price", "size"])
            at = t.column("picture_position").to_numpy()
            pick = np.flatnonzero((at == first_position) & (np.array(t.column("why").to_pylist(), object) == "first written row"))
            if len(pick):
                found = True
                sides, price, size = t.column("side").to_pylist(), t.column("price").to_pylist(), t.column("size").to_pylist()
                for k in pick.tolist():
                    s = 0 if sides[k] == BUY else 1
                    lines[s][price[k]] = lines[s].get(price[k], 0) + size[k]
                    total[s] += size[k]
            elif found or (len(at) and int(at[0]) > first_position):
                break
        if found:
            break
    checks.need(found, f"no stored picture of the first written row (position {first_position}) to seat the book from")
    for s in (0, 1):
        prices[s].extend(sorted(lines[s]))


# ---------------------------------------------------------------- the readings, each a state that stands from one moment to the next

def _runs(state: np.ndarray) -> np.ndarray:
    """For every place: the place its own unbroken state began at."""
    change = np.r_[True, state[1:] != state[:-1]]
    return np.maximum.accumulate(np.where(change, np.arange(len(state)), 0))


def _turn(value: np.ndarray, empty: np.ndarray) -> np.ndarray:
    """Which way the line last moved: +1 it rose, -1 it fell; carried while it stands still; 0 while it is empty and at
    the first read after an empty one."""
    n = len(value)
    moved = np.zeros(n, np.int8)
    if n > 1:
        both = ~empty[1:] & ~empty[:-1]
        step = np.where(both, value[1:], 0.0) - np.where(both, value[:-1], 0.0)
        moved[1:] = np.sign(step).astype(np.int8)
    last = np.maximum.accumulate(np.where((moved != 0) | empty | np.r_[True, empty[:-1]], np.arange(n), 0))
    return moved[last]


def the_lines(rows_folder: Path, day: str, r: dict, closes: int, upto=None) -> dict:
    """The two stored lines at every read, and the flow over 300 seconds made by the same two functions. The 20-second
    and the 60-second line are made again here from the stored tape trades and must equal the stored ones read for read:
    that shows the trades, their sides and the end of the reads are the stored lines' own before the 300-second span
    is trusted. On a cut tape (`upto`: the check's own use) the reads end at the cut's last tick and the stored lines,
    which were made on the whole trade day, are not compared here: the check compares them itself."""
    folder = rows_folder / "crypto-ng-tick"
    trades = LR.table(folder / f"crypto-ng-tick-tape-trades-{day}.parquet", ["position_on_tape", "received_time_ns", "side", "size", "price"])
    t_position, t_recv = np.array(trades["position_on_tape"], np.int64), np.array(trades["received_time_ns"], np.int64)
    side, size, price = np.array(trades["side"], object), np.array(trades["size"], np.int64), np.array(trades["price"], float)
    if upto is not None:
        cut = t_position <= upto
        t_position, t_recv, side, size, price = t_position[cut], t_recv[cut], side[cut], size[cut], price[cut]
    checks.need(set(side.tolist()) <= {BOUGHT, SOLD, None}, "a stored tape trade names a side this program does not know")
    sided = (side == BOUGHT) | (side == SOLD)
    s_recv, s_buy, s_size, s_position = t_recv[sided], side[sided] == BOUGHT, size[sided], t_position[sided]
    until = max(closes, int(r["received"][-1]) + 1) if upto is None else int(r["received"][-1]) + 1
    out = {}
    (file_60, seconds_60), (file_20, seconds_20) = LR.LINES["dipole"], LR.LINES["exhaustion"]      # the stored lines' own files and spans
    for name, file, seconds in (("line_20s", file_20, seconds_20), ("line_60s", file_60, seconds_60), ("flow_300s", None, FLOW_SECONDS)):
        span = seconds * NS_PER_SECOND
        made = reads_of_a_line(s_recv, s_buy, s_size, span, until)
        made = {key: np.asarray(made[key], np.int64) for key in ("moment", "trade", "bought", "sold")}
        flow, quiet = line_of_the_reads(made["bought"], made["sold"])
        if file is None:
            again = _counted_again(s_recv, s_buy, s_size, span, made)
            checks.need(np.array_equal(again[0], made["bought"]) and np.array_equal(again[1], made["sold"]),
                        "the flow over 300 seconds differs from its second count (running totals and two look-ups on the clock)")
        elif upto is None:
            stored = LR.table(folder / f"{file}-{day}.parquet", ["moment_received_ns", "bought", "sold", "nothing_traded"])
            checks.need(np.array_equal(made["moment"], np.array(stored["moment_received_ns"], np.int64))
                        and np.array_equal(made["bought"], np.array(stored["bought"], np.int64))
                        and np.array_equal(made["sold"], np.array(stored["sold"], np.int64))
                        and np.array_equal(quiet, np.array(stored["nothing_traded"], bool)),
                        f"the stored {file} is not what crypto_ng.tick makes from the stored tape trades")
        out[name] = dict(moment=made["moment"], position=np.where(made["trade"] >= 0, s_position[np.maximum(made["trade"], 0)], NO)
                         if len(s_position) else np.full(len(flow), NO), side=np.where(quiet, 0, np.sign(flow)).astype(np.int8),
                         turn=_turn(flow, quiet), reads=int(len(flow)), value=flow, quiet=quiet)
    out["prints"] = dict(position=t_position, received=t_recv, steps=np.round(price * PS.STEPS_PER_DOLLAR).astype(np.int64))
    return out


def _counted_again(received: np.ndarray, is_buy: np.ndarray, size: np.ndarray, span: int, made: dict) -> tuple:
    """A second count of the size bought and sold at every read, from running totals and two look-ups on the clock: at a
    trade's read every sided trade up to and including it, at a read of trades leaving every one received up to that
    moment; less, at both, every one received `span` or more before the read's moment."""
    bought = np.r_[0, np.cumsum(np.where(is_buy, size, 0))]
    sold = np.r_[0, np.cumsum(np.where(is_buy, 0, size))]
    through = np.where(made["trade"] >= 0, made["trade"] + 1, np.searchsorted(received, made["moment"], "right"))
    gone = np.searchsorted(received, made["moment"] - span, "right")
    return bought[through] - bought[gone], sold[through] - sold[gone]


def the_readings(r: dict, lines: dict) -> dict:
    """Every reading as a state that stands from one of its moments to the next: `moment` (received, nanoseconds),
    `state` (+1 up, -1 down, 0 no reading), `position` (its place on the tape, or none for a read of trades leaving),
    `book` (true: its moments are the exchange events' ends, in their order), `began` (where its unbroken state began)."""
    ends = r["end_rows"]
    moment, position = r["received"][ends], r["position"][ends]
    bid, ask = r["depth"][0], r["depth"][1]
    there = ~np.isnan(r["best_bid"][ends]) & ~np.isnan(r["best_ask"][ends])
    out = {}
    for k, name in enumerate(BOOK_READINGS[:-1]):
        out[name] = dict(moment=moment, position=position, book=True, state=np.where(there, np.sign(bid[k] - ask[k]), 0).astype(np.int8))
    whole = np.sign(r["bid_total_size"][ends] - r["ask_total_size"][ends])
    out[BOOK_READINGS[-1]] = dict(moment=moment, position=position, book=True, state=np.where(there, whole, 0).astype(np.int8))
    checks.need(np.array_equal(bid[0][there], r["best_bid_size"][ends][there]) and np.array_equal(ask[0][there], r["best_ask_size"][ends][there]),
                "the walked size at the best quote is not the stored one at an event's end")
    for line in ("line_20s", "line_60s", "flow_300s"):
        for part in ("side", "turn"):
            out[f"{line}_{part}"] = dict(moment=lines[line]["moment"], position=lines[line]["position"], book=False, state=lines[line][part])
    for name in READINGS:
        out[name]["began"] = _runs(out[name]["state"])
    return out


# ---------------------------------------------------------------- price's moves

def _went(series: np.ndarray, moved: np.ndarray) -> tuple:
    """For moves UP of `series` at the places `moved` (the series stood lower at the place before): the furthest it stood
    before it first stood back at or below where it stood before the move, from there; and the place it was undone at
    (the length of the series where it never was). An empty place is neither a furthest nor an undoing."""
    n = len(series)
    if not len(moved):
        return np.zeros(0), np.zeros(0, np.int64)
    values = np.where(np.isnan(series), np.inf, series).tolist()
    undone, stack = np.full(n, n, np.int64), []
    for i in range(n):
        v = values[i]
        while stack and v <= values[stack[-1]]:
            undone[stack.pop()] = i
        stack.append(i)
    table, span = [np.where(np.isnan(series), -np.inf, series)], 1
    while span * 2 <= n:
        table.append(np.maximum(table[-1][:n - span * 2 + 1], table[-1][span:n - span + 1]))
        span *= 2
    first, last = moved, undone[moved - 1]                 # the furthest over [first, last)
    level = np.floor(np.log2(last - first)).astype(np.int64)
    furthest = np.empty(len(moved))
    for k in np.unique(level).tolist():
        pick = level == k
        furthest[pick] = np.maximum(table[k][first[pick]], table[k][last[pick] - (1 << k)])
    return furthest - series[moved - 1], last


def the_moves(r: dict, lines: dict) -> dict:
    """Every move of price, each kind its own, in tape order: its way, its event, when its own exchange event began and
    ended, how many steps, and how far it then went."""
    ends = r["end_rows"]
    t_end, first_rows = r["received"][ends], np.r_[0, ends[:-1] + 1]
    t_first, pos_end, event_id = r["received"][first_rows], r["position"][ends], r["event"][ends]
    prints = lines["prints"]
    print_row = np.searchsorted(r["position"], prints["position"])
    checks.need(bool(np.all(print_row < len(r["position"]))) and np.array_equal(r["position"][print_row], prints["position"])
                and bool(np.all(r["trade"][print_row])) and int(r["trade"].sum()) == len(print_row),
                "a stored tape trade is not a trade row of the stored rows at its place")
    checks.need(np.array_equal(r["price"][print_row], prints["steps"].astype(float)), "a stored tape trade's price is not its row's")
    print_event = np.searchsorted(ends, print_row, "left")
    out = dict(t_end=t_end, t_first=t_first, print_received=prints["received"], events=len(ends))
    for kind in KINDS:
        series = prints["steps"].astype(float) if kind == "print" else r["best_bid" if kind == "bid" else "best_ask"][ends]
        change = np.r_[0.0, series[1:] - series[:-1]]
        at = np.flatnonzero(~np.isnan(change) & (change != 0))
        way = np.sign(change[at]).astype(np.int64)
        went, undone = np.zeros(len(at)), np.zeros(len(at), np.int64)
        for sd in (1, -1):
            pick = way == sd
            went[pick], undone[pick] = _went(sd * series, at[pick])
        if kind == "print":
            event, clock = print_event[at], prints["received"]
            begins, moment, position = prints["received"][at], prints["received"][at], prints["position"][at]
        else:
            event, clock = at, t_end
            begins, moment, position = t_first[at], t_end[at], pos_end[at]
        was_undone = undone < len(series)
        out[kind] = dict(n=len(at), way=way, event=event, exchange_event=event_id[event], begins=begins, moment=moment, settled=t_end[event],
                         position=position, steps=np.abs(change[at]).astype(np.int64), went=went.astype(np.int64), undone=was_undone,
                         undone_at=np.where(was_undone, clock[np.minimum(undone, len(series) - 1)], NO), empty_places=int(np.isnan(series).sum()))
    return out


# ---------------------------------------------------------------- the two tables (a column is an array; an empty place is not-a-number)

def _between(clock: np.ndarray, a, b, ends: str = "left") -> np.ndarray:
    """How many moments of `clock` lie in [a, b) (`ends` 'left') or in (a, b] (`ends` 'right')."""
    return (np.searchsorted(clock, b, ends) - np.searchsorted(clock, a, ends)).astype(float)


def _next_at(state: np.ndarray, sd: int) -> np.ndarray:
    """For every place i (and one past the end): the first place at or after i where the state is `sd`; the length where none."""
    n = len(state)
    places = np.flatnonzero(state == sd)
    return np.r_[places, n][np.searchsorted(places, np.arange(n + 1), "left")]


def _words(codes: np.ndarray, words: tuple) -> np.ndarray:
    return np.array(words, object)[codes]


def moves_table(day: str, moves: dict, readings: dict) -> dict:
    """For each kind of move: its columns, in tape order."""
    t_end, prints = moves["t_end"], moves["print_received"]
    parts = {}
    for kind in KINDS:
        m = moves[kind]
        n, way = m["n"], m["way"]
        c = dict(trade_day=np.full(n, day, object), kind=np.full(n, kind, object), way=_words((way < 0).astype(int), ("up", "down")),
                 position_on_tape=m["position"], received_ns=m["moment"], event_began_received_ns=m["begins"], event_ended_received_ns=m["settled"],
                 exchange_event=m["exchange_event"], steps=m["steps"], went_on_steps=m["went"], undone=m["undone"],
                 undone_after_ns=np.where(m["undone"], (m["undone_at"] - m["moment"]).astype(float), np.nan))
        for name in READINGS:
            g = readings[name]
            state, moment, began = g["state"].astype(np.int64), g["moment"], g["began"]
            if g["book"]:
                before, at_end = m["event"] - 1, m["event"]
            else:
                before = np.searchsorted(moment, m["begins"], "left") - 1
                at_end = np.searchsorted(moment, m["settled"], "right") - 1
            has = before >= 0
            b = np.maximum(before, 0)
            stood = np.where(has, state[b] * way, 0)
            since = moment[began[b]]
            j = np.where(way > 0, _next_at(state, 1)[before + 1], _next_at(state, -1)[before + 1])
            apart = stood != 1
            never, together = apart & (j >= len(state)), apart & (j <= at_end)
            after = apart & ~never & ~together
            when = np.where(after, moment[np.minimum(j, len(state) - 1)], 0)
            c[f"{name}_stood"] = stood
            c[f"{name}_since_ns"] = np.where(has, (m["begins"] - since).astype(float), np.nan)
            c[f"{name}_since_events"] = np.where(has, (m["event"] - began[b]).astype(float) if g["book"] else _between(t_end, since, m["begins"]), np.nan)
            c[f"{name}_since_prints"] = np.where(has, _between(prints, since, m["begins"]), np.nan)
            c[f"{name}_came_with"] = _words(np.where(never, 3, np.where(together, 1, np.where(after, 2, 0))), ("", TOGETHER, AFTER, NEVER))
            c[f"{name}_came_with_after_ns"] = np.where(after, (when - m["settled"]).astype(float), np.nan)
            c[f"{name}_came_with_after_events"] = np.where(after, (j - m["event"]).astype(float) if g["book"]
                                                           else _between(t_end, m["settled"], when, "right"), np.nan)
            c[f"{name}_came_with_after_prints"] = np.where(after, _between(prints, m["settled"], when, "right"), np.nan)
        parts[kind] = c
    return parts


def readings_table(day: str, moves: dict, readings: dict) -> dict:
    """For each reading: one line for every time it comes over to a side, in order."""
    t_end, prints = moves["t_end"], moves["print_received"]
    parts = {}
    for name in READINGS:
        g = readings[name]
        state, moment, position = g["state"].astype(np.int64), g["moment"], g["position"]
        n = len(state)
        came = np.flatnonzero(np.r_[state[:1] != 0, (state[1:] != state[:-1]) & (state[1:] != 0)])
        sd, at = state[came], moment[came]
        change = np.flatnonzero(np.r_[True, state[1:] != state[:-1]])
        ended = np.r_[change, n][np.searchsorted(change, came, "right")]      # the place the state next changes at (n: it stood to the end)
        to_end = ended >= n
        ended_at = np.where(to_end, 0, moment[np.minimum(ended, n - 1)])
        c = dict(trade_day=np.full(len(came), day, object), reading=np.full(len(came), name, object), came_to=_words((sd < 0).astype(int), ("up", "down")),
                 came_from=_words(np.where(came == 0, 0, state[np.maximum(came - 1, 0)]) + 1, ("down", "no reading", "up")),
                 moment_received_ns=at, position_on_tape=np.where(position[came] == NO, np.nan, position[came].astype(float)),
                 stood_ns=np.where(to_end, np.nan, (ended_at - at).astype(float)),
                 stood_events=np.where(to_end, np.nan, (ended - came).astype(float) if g["book"] else _between(t_end, at, ended_at)),
                 stood_prints=np.where(to_end, np.nan, _between(prints, at, ended_at)), _side=sd, _moment=at)
        for kind in KINDS:
            m = moves[kind]
            last = max(m["n"] - 1, 0)
            if g["book"]:                                   # a book reading's place is an exchange event: by the events' own order
                k_with = np.searchsorted(m["event"], came, "left")
                together = (k_with < m["n"]) & (m["event"][np.minimum(k_with, last)] == came)
                nxt = np.searchsorted(m["event"], came, "right")
            else:                                           # a line's read is a moment: by the clock
                k_with = np.searchsorted(m["begins"], at, "right") - 1
                together = (k_with >= 0) & (m["settled"][np.clip(k_with, 0, last)] >= at)
                nxt = np.searchsorted(m["begins"], at, "right")
            k_with = np.clip(k_with, 0, last)
            some, k = nxt < m["n"], np.minimum(nxt, last)
            leans = m["way"][k] * sd
            if g["book"]:
                still, between = to_end | (m["event"][k] <= ended), (m["event"][k] - came - 1).astype(float)
            else:
                still, between = to_end | (m["begins"][k] <= ended_at), _between(t_end, at, m["begins"][k])
            c[f"{kind}_moved_together"] = _words(np.where(together, np.where(m["way"][k_with] * sd > 0, 1, 2), 0), ("", "with the reading", "against the reading"))
            c[f"{kind}_next"] = _words(np.where(some, np.where(leans > 0, 1, 2), 0), (NONE_BY_THE_END, "with the reading", "against the reading"))
            c[f"{kind}_next_after_ns"] = np.where(some, (m["begins"][k] - at).astype(float), np.nan)
            c[f"{kind}_next_after_events"] = np.where(some, between, np.nan)
            c[f"{kind}_next_after_prints"] = np.where(some, _between(prints, at, m["begins"][k]), np.nan)
            c[f"{kind}_next_steps"] = np.where(some, m["steps"][k].astype(float), np.nan)
            c[f"{kind}_next_went_on_steps"] = np.where(some, m["went"][k].astype(float), np.nan)
            c[f"{kind}_next_reading_still_stood"] = np.where(some, still.astype(float), np.nan)
            for label, want in (("with", 1), ("against", -1)):
                when = np.full(len(came), np.nan)
                for side in (1, -1):
                    of_way, pick = np.flatnonzero(m["way"] == side * want), np.flatnonzero(sd == side)
                    j = np.searchsorted(of_way, nxt[pick], "left")
                    ok = j < len(of_way)
                    when[pick[ok]] = (m["begins"][of_way[j[ok]]] - at[pick[ok]]).astype(float)
                c[f"{kind}_next_{label}_after_ns"] = when
        parts[name] = c
    return parts


def joined(parts: dict, order_by: str, columns: list) -> dict:
    """The parts laid one under the other in tape order (the parts' own order where two stand at one place)."""
    names = [name for name, _, _, _ in columns]
    merged = {name: np.concatenate([part[name] for part in parts.values()]) for name in names}
    part_number = np.concatenate([np.full(len(part[names[0]]), i) for i, part in enumerate(parts.values())])
    order = np.lexsort((part_number, merged[order_by].astype(np.int64)))
    return {name: merged[name][order] for name in names}


# ---------------------------------------------------------------- the counts

def _tenths(values) -> list:
    """The nearest-rank tenths: for each, the smallest value with at least that part of the values at or below it (the
    lowest at 0, the highest at 100). The whole spread of the values, never their mean."""
    values = np.asarray(values, float)
    values = np.sort(values[~np.isnan(values)])
    n = len(values)
    return [None] * len(TENTHS) if not n else [float(values[max(0, (p * n + 99) // 100 - 1)]) for p in TENTHS]


def _state_before(g: dict, when: np.ndarray) -> np.ndarray:
    """The reading as it stood strictly before each moment, by the clock (0 where it had no state yet)."""
    at = np.searchsorted(g["moment"], when, "left") - 1
    return np.where(at >= 0, g["state"][np.maximum(at, 0)], 0)


def _state_at(g: dict, when: np.ndarray, closes: int) -> np.ndarray:
    """The reading as it stood at each moment, by the clock (0 where it had no state yet, and 0 from the trade day's halt
    on: nothing is read past the end of the trade day)."""
    at = np.searchsorted(g["moment"], when, "right") - 1
    return np.where((at >= 0) & (when < closes), g["state"][np.maximum(at, 0)], 0)


def _three(stood: np.ndarray) -> dict:
    return {STOOD[1]: int((stood == 1).sum()), STOOD[-1]: int((stood == -1).sum()), STOOD[0]: int((stood == 0).sum())}


def _slid(when: np.ndarray, k: int, opens: int, span: int) -> np.ndarray:
    """The moments turned along the trade day by k/(SLIDES+1) of its length (past its end: round to its start)."""
    return opens + (when - opens + (span * k) // (SLIDES + 1)) % span


def _beside(lean: int, slid_lean: list) -> str:
    """Where a count stands beside its slid counts: above every one, below every one, or inside them. Not a verdict."""
    return ABOVE if lean > max(slid_lean) else BELOW if lean < min(slid_lean) else INSIDE


def _leans(stood: list) -> tuple:
    """Of each slid count: how many stood with, how many against, and the one less the other."""
    with_it, against = [int((s == 1).sum()) for s in stood], [int((s == -1).sum()) for s in stood]
    return with_it, against, [a - b for a, b in zip(with_it, against)]


def counts_of(made: dict, came: dict, moves: dict, readings: dict, opens: int, closes: int) -> dict:
    """For each kind of move and each way: every reading's record; for each reading and each side it came over to: what
    each kind of price did next. Nothing is pooled across trade days, ways, kinds or readings; the distances read are
    groups to read by and nothing else."""
    span = closes - opens
    out = dict(moves={}, readings={})
    for kind in KINDS:
        m, c = moves[kind], made[kind]
        for sd, way in WAYS.items():
            pick = m["way"] == sd
            cell = dict(moves=int(pick.sum()), steps_of_the_move_in_tenths=_tenths(m["steps"][pick]), went_on_steps_in_tenths=_tenths(m["went"][pick]),
                        undone_by_the_end=int(m["undone"][pick].sum()), readings={})
            begins, settled = m["begins"][pick], m["settled"][pick]
            for name in READINGS:
                g = readings[name]
                stood, words = c[f"{name}_stood"][pick], c[f"{name}_came_with"][pick]
                rec = dict(just_before_the_move=_three(stood), stood_since={}, came_with={})
                for value in (1, -1):
                    of = stood == value
                    rec["stood_since"][STOOD[value]] = dict(
                        seconds_in_tenths=_tenths(c[f"{name}_since_ns"][pick][of] / NS_PER_SECOND),
                        exchange_events_in_tenths=_tenths(c[f"{name}_since_events"][pick][of]),
                        prints_in_tenths=_tenths(c[f"{name}_since_prints"][pick][of]))
                for word in (TOGETHER, AFTER, NEVER):
                    rec["came_with"][word] = int((words == word).sum())
                rec["came_with"]["after_seconds_in_tenths"] = _tenths(c[f"{name}_came_with_after_ns"][pick][words == AFTER] / NS_PER_SECOND)
                profile = []
                for seconds in READ_AT_SECONDS:
                    d = int(round(seconds * NS_PER_SECOND))
                    before, after = _three(_state_before(g, begins - d) * sd), _three(_state_at(g, settled + d, closes) * sd)
                    slid_with, slid_against, slid_lean = _leans([_state_before(g, _slid(begins, k, opens, span) - d) * sd for k in range(1, SLIDES + 1)])
                    later_with, later_against, later_lean = _leans([_state_at(g, _slid(settled, k, opens, span) + d, closes) * sd
                                                                    for k in range(1, SLIDES + 1)])
                    lean, later = before[STOOD[1]] - before[STOOD[-1]], after[STOOD[1]] - after[STOOD[-1]]
                    profile.append(dict(seconds=seconds, before_the_move=before, after_the_move=after,
                                        with_less_against_before_the_move=lean, slid_with_less_against_lowest=min(slid_lean),
                                        slid_with_less_against_highest=max(slid_lean), before_the_move_beside_its_slid_counts=_beside(lean, slid_lean),
                                        slid_with_the_move_each=slid_with, slid_against_the_move_each=slid_against,
                                        with_less_against_after_the_move=later, slid_after_with_less_against_lowest=min(later_lean),
                                        slid_after_with_less_against_highest=max(later_lean), after_the_move_beside_its_slid_counts=_beside(later, later_lean),
                                        slid_after_with_the_move_each=later_with, slid_after_against_the_move_each=later_against))
                rec["at_each_distance_read"] = profile
                cell["readings"][name] = rec
            out["moves"][f"{kind} {way}"] = cell
    for name in READINGS:
        c = came[name]
        for sd, way in WAYS.items():
            pick = c["_side"] == sd
            moment = c["_moment"][pick]
            cell = dict(times_it_came_over=int(pick.sum()), stood_seconds_in_tenths=_tenths(c["stood_ns"][pick] / NS_PER_SECOND),
                        stood_to_the_end=int(np.isnan(c["stood_ns"][pick]).sum()))
            for kind in KINDS:
                m = moves[kind]
                nxt, tog = c[f"{kind}_next"][pick], c[f"{kind}_moved_together"][pick]
                rec = dict(moved_together_with_the_reading=int((tog == "with the reading").sum()),
                           moved_together_against_the_reading=int((tog == "against the reading").sum()),
                           next_move_with_the_reading=int((nxt == "with the reading").sum()),
                           next_move_against_the_reading=int((nxt == "against the reading").sum()),
                           none_by_the_end=int((nxt == NONE_BY_THE_END).sum()))
                for word in ("with", "against"):
                    of = nxt == f"{word} the reading"
                    rec[f"the_next_moves_{word}_the_reading"] = dict(
                        of_them_the_reading_still_stood=int(np.nansum(c[f"{kind}_next_reading_still_stood"][pick][of])),
                        after_seconds_in_tenths=_tenths(c[f"{kind}_next_after_ns"][pick][of] / NS_PER_SECOND),
                        after_exchange_events_in_tenths=_tenths(c[f"{kind}_next_after_events"][pick][of]),
                        after_prints_in_tenths=_tenths(c[f"{kind}_next_after_prints"][pick][of]),
                        went_on_steps_in_tenths=_tenths(c[f"{kind}_next_went_on_steps"][pick][of]))
                slid_with, slid_against = [], []
                for k in range(1, SLIDES + 1):
                    j = np.searchsorted(m["begins"], _slid(moment, k, opens, span), "right")
                    ok = j < m["n"]
                    slid_with.append(int((m["way"][j[ok]] * sd == 1).sum()))
                    slid_against.append(int((m["way"][j[ok]] * sd == -1).sum()))
                lean, slid_lean = rec["next_move_with_the_reading"] - rec["next_move_against_the_reading"], [a - b for a, b in zip(slid_with, slid_against)]
                rec.update(with_less_against=lean, slid_with_less_against_lowest=min(slid_lean), slid_with_less_against_highest=max(slid_lean),
                           beside_its_slid_counts=_beside(lean, slid_lean),
                           slid_next_move_with_the_reading_each=slid_with, slid_next_move_against_the_reading_each=slid_against)
                cell[kind] = rec
            out["readings"][f"{name} came {way}"] = cell
    return out


# ---------------------------------------------------------------- the columns and when each is known

TEXT, WHOLE, YES_NO = "text", "a whole number", "true or false"


def moves_columns() -> list:
    c = [("trade_day", "the trade day", AT_THE_MOVE, TEXT), ("kind", "which price moved: the settled best bid, the settled best ask, or the print", AT_THE_MOVE, TEXT),
         ("way", "the move's way: up or down", AT_THE_MOVE, TEXT),
         ("position_on_tape", "the move's place: the last row of its exchange event (bid, ask) or the print's own row (print)", AT_THE_MOVE, WHOLE),
         ("received_ns", "its received time: the end of its exchange event (bid, ask) or the print's own time (print)", AT_THE_MOVE, WHOLE),
         ("event_began_received_ns", "when the move's own exchange event began (bid, ask); the print's own time (print): a line's reading 'before' "
                                     "the move stood before this moment", AT_THE_MOVE, WHOLE),
         ("event_ended_received_ns", "when the move's own exchange event ended", AT_THE_MOVES_EVENT_END, WHOLE),
         ("exchange_event", "the exchange event the move is in", AT_THE_MOVE, WHOLE),
         ("steps", "how many price steps it moved", AT_THE_MOVE, WHOLE),
         ("went_on_steps", "the furthest that quote (that print) stood the move's way, in price steps from where it stood before the move, before "
                           "it first stood back at or beyond that place (or the trade day ended)", AFTERWARDS, WHOLE),
         ("undone", "true where it stood back at or beyond where it stood before the move, before the trade day ended", AFTERWARDS, YES_NO),
         ("undone_after_ns", "nanoseconds from the move to that (empty where not undone)", AFTERWARDS, WHOLE)]
    for name in READINGS:
        c += [(f"{name}_stood", f"{name}: 1 it leaned with the move, -1 against it, 0 no reading, as it stood before the move's own exchange event "
                                "(a book reading: at the end of the exchange event before; a line: its last read before the event began)", BEFORE_THE_MOVE, WHOLE),
              (f"{name}_since_ns", "nanoseconds it had stood so, to the moment the move's event began (empty: it had no state yet)", BEFORE_THE_MOVE, WHOLE),
              (f"{name}_since_events", "the same in exchange events (a book reading: the events' ends it had stood so at; a line: the exchange events "
                                       "that ended from the read that began it up to that moment, that read's own event among them)",
               BEFORE_THE_MOVE, WHOLE),
              (f"{name}_since_prints", "the same in prints received from the moment it began to stand so up to that moment (for a line the print "
                                       "that made that read is among them)", BEFORE_THE_MOVE, WHOLE),
              (f"{name}_came_with", "where it did not stand with the move: 'together' (it came with the move inside the move's own exchange "
                                    "event), 'after', or 'not by the end of the trade day'; empty where it stood with the move already",
               "'together': at the end of the move's exchange event; else only afterwards", TEXT),
              (f"{name}_came_with_after_ns", "for 'after': nanoseconds from the end of the move's exchange event to the reading coming with it", AFTERWARDS, WHOLE),
              (f"{name}_came_with_after_events", "the same in exchange events ended after the move's own", AFTERWARDS, WHOLE),
              (f"{name}_came_with_after_prints", "the same in prints received after the move's event ended", AFTERWARDS, WHOLE)]
    return c


def readings_columns() -> list:
    c = [("trade_day", "the trade day", AT_THE_READING, TEXT), ("reading", "which reading", AT_THE_READING, TEXT),
         ("came_to", "the side it came over to: up or down", AT_THE_READING, TEXT),
         ("came_from", "where it stood before: the other side, or no reading", AT_THE_READING, TEXT),
         ("moment_received_ns", "when: the end of the exchange event (the book) or the line's read", AT_THE_READING, WHOLE),
         ("position_on_tape", "its place on the tape (empty for a read of trades leaving a line's span: a moment between ticks)", AT_THE_READING, WHOLE),
         ("stood_ns", "how long it then stood there (empty: to the end of the trade day)", AFTERWARDS, WHOLE),
         ("stood_events", "the same in exchange events (a book reading: the events' ends it stood at; a line: the exchange events that ended "
                          "from its own read up to the read that ended it, its own read's event among them)", AFTERWARDS, WHOLE),
         ("stood_prints", "the same in prints received from its own moment on (for a line the print that made the read is among them)",
          AFTERWARDS, WHOLE)]
    for kind in KINDS:
        c += [(f"{kind}_moved_together", f"a move of the {kind} in the same exchange event (the book) or with its event standing over the read's "
                                         "moment (a line): with the reading, against the reading, or empty. Where several moves of the print "
                                         "stand in one exchange event, the FIRST of them is said for a book reading and, for a line, the last "
                                         "one begun at or before the read",
               "at the end of that exchange event", TEXT),
              (f"{kind}_next", f"the next move of the {kind} after it (in a later exchange event for the book; beginning at a later moment for a "
                               "line): with the reading, against the reading, or none by the end of the trade day", AFTERWARDS, TEXT),
              (f"{kind}_next_after_ns", "nanoseconds from the reading to that move's event beginning", AFTERWARDS, WHOLE),
              (f"{kind}_next_after_events", "A BOOK READING: the exchange events between the two (0: the move is in the very next event). A LINE: "
                                            "the exchange events that ended from the read's own moment up to the moment the move's event began, "
                                            "the read's own event among them (a move in the very next event mostly reads 1 there). THE TWO KINDS "
                                            "OF READING ARE NOT LAID SIDE BY SIDE IN THIS COLUMN", AFTERWARDS, WHOLE),
              (f"{kind}_next_after_prints", "the prints received from the reading's own moment up to the moment the move's event began: a line's "
                                            "read made by a trade counts its own print (it is never 0 there)", AFTERWARDS, WHOLE),
              (f"{kind}_next_steps", "that move's price steps", AFTERWARDS, WHOLE), (f"{kind}_next_went_on_steps", "how far that move then went", AFTERWARDS, WHOLE),
              (f"{kind}_next_reading_still_stood", "true where the reading stood on this side UP TO that move's own exchange event (a line: up to "
                                                   "the nanosecond that event began); it may have changed inside that event", AFTERWARDS, YES_NO),
              (f"{kind}_next_with_after_ns", f"nanoseconds to the next move of the {kind} WITH the reading (empty: none)", AFTERWARDS, WHOLE),
              (f"{kind}_next_against_after_ns", f"nanoseconds to the next move of the {kind} AGAINST the reading (empty: none)", AFTERWARDS, WHOLE)]
    return c


MOVES_COLUMNS, READINGS_COLUMNS = moves_columns(), readings_columns()


def make(day: str, rows_folder: Path, trade_day, upto=None) -> dict:
    PS.refuse_the_test_day(trade_day)
    opens, closes = trade_day_bounds(trade_day)
    r = the_book(rows_folder, trade_day, upto)
    lines = the_lines(rows_folder, day, r, closes, upto)
    readings = the_readings(r, lines)
    moves = the_moves(r, lines)
    return dict(r=r, lines=lines, readings=readings, moves=moves, made=moves_table(day, moves, readings),
                came=readings_table(day, moves, readings), opens=opens, closes=closes)


def _arrow(values: np.ndarray, kind: str):
    import pyarrow as pa
    if kind == TEXT:
        return pa.array(values.tolist(), pa.string())
    empty = np.isnan(values) if values.dtype.kind == "f" else np.zeros(len(values), bool)
    filled = np.where(empty, 0, values)
    checks.need(bool(np.all(filled == np.round(filled))), "a column of whole numbers holds a part of one")
    return pa.array(filled.astype(bool if kind == YES_NO else np.int64), mask=empty)


def run(day, rows_folder, out) -> dict:
    trade_day = parse_trade_day(str(day))
    PS.refuse_the_test_day(trade_day)
    day, rows_folder, out = f"{trade_day:%Y%m%d}", Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents],
                "the output folder is inside the daily files: give a folder outside them")
    began = time.time()
    return write(day, make(day, rows_folder, trade_day), out, began)


def write(day: str, w: dict, out: Path, began: float = None) -> dict:
    """The two tables and the receipt of one trade day, from what `make` made."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    began = time.time() if began is None else began
    r, lines, moves = w["r"], w["lines"], w["moves"]
    counts = counts_of(w["made"], w["came"], moves, w["readings"], w["opens"], w["closes"])   # before a file is written
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, parts, order_by, columns in ((f"research-look-ahead-moves-{day}.parquet", w["made"], "position_on_tape", MOVES_COLUMNS),
                                           (f"research-look-ahead-readings-{day}.parquet", w["came"], "moment_received_ns", READINGS_COLUMNS)):
        whole = joined(parts, order_by, columns)
        table = pa.table({column: _arrow(whole[column], kind) for column, _, _, kind in columns})
        pq.write_table(table, out / name, compression="zstd")
        files[name] = dict(lines=table.num_rows, columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    receipt = dict(
        what="the natural gas look-ahead time, counted fresh (entry N-24): every move of price on its own line with where each reading "
             "stood before it and since when; every time a reading came over on its own line with what price did next and when",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: what stood, what came, and how long between; a reading is said "
                       "for everything it tells (Greg, 2026-12-26)",
        his_words="'we have to calc it for nat gas. We would use the same steps though, just not with crypto'; 'start fresh. Do not let your "
                  "original findings influence a new calc'; his go: 'Take recommendations and you have my go' (2026-12-26)",
        nothing_carried="no span, lag or cut-off of an earlier count is in this program; the 20 and 60 seconds are the two stored lines' own, the "
                        "300 seconds is the flow he allowed beside them, and the distances read are groups to read by",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        stored_rows_walked=r["rows_walked"], of_them_outside_the_trade_day_seating_the_book_only=r["rows_outside_the_trade_day"],
        the_book_was_seated=r["seated"], rows_of_the_trade_day=int(len(r["position"])), exchange_events=int(len(r["end_rows"])),
        prints=int(len(lines["prints"]["position"])),
        the_book_walk="on every stored row the walked book stood as the row's own totals, levels, best price and best size, and every touched "
                      "line's size before the row was the size the walk held: otherwise the run stops",
        reads_of_the_lines={name: lines[name]["reads"] for name in ("line_20s", "line_60s", "flow_300s")},
        the_lines_made_again="the 20-second and the 60-second line were made again from the stored tape trades by crypto_ng.tick.reads and "
                             "crypto_ng.tick.line and equal the stored ones read for read; the flow over 300 seconds is those two functions with "
                             "a span of 300 seconds, and equals a second count made here; nothing else of that package is used (no turn amount, no "
                             "wait, no fee setting, none of its trades)",
        moves={kind: dict(lines=int(moves[kind]["n"]), places_with_no_quote_or_price=moves[kind]["empty_places"]) for kind in KINDS},
        times_each_reading_came_over={name: int(len(w["came"][name]["_side"])) for name in READINGS},
        files=files, columns_of_the_moves_table=[dict(name=n, what=t, known=k, holds=h) for n, t, k, h in MOVES_COLUMNS],
        columns_of_the_readings_table=[dict(name=n, what=t, known=k, holds=h) for n, t, k, h in READINGS_COLUMNS],
        together="a reading that changes in the same exchange event as the price is written 'together', never 'before': a book reading "
                 "'before' a move is the one at the end of the exchange event before the move's; a line 'before' a move of the bid or the ask is "
                 "its last read strictly earlier than the nanosecond the move's event began; a line 'before' a move of the PRINT is its last read "
                 "strictly earlier than the print's own nanosecond, and may hold an earlier print of the same exchange event",
        the_quotes_at_the_events_ends=dict(
            with_no_bid_or_no_ask=int((np.isnan(r["best_bid"][r["end_rows"]]) | np.isnan(r["best_ask"][r["end_rows"]])).sum()),
            with_the_bid_at_or_above_the_ask=int((r["best_bid"][r["end_rows"]] >= r["best_ask"][r["end_rows"]]).sum()),
            fewest_price_levels_on_a_side=int(min(r["bid_levels"][r["end_rows"]].min(), r["ask_levels"][r["end_rows"]].min())),
            what="counted here, never ruled on: a book reading is written only where both quotes stand; the program has no rule of its own for a "
                 "bid at or above the ask. 'The K best levels, all of them where fewer' is what the walk holds; the fewest levels a side had at "
                 "an event's end says whether 'where fewer' ever came"),
        the_distances_read=dict(seconds=list(READ_AT_SECONDS), what="a ladder set from no earlier figure (1, 2 and 5 of every size up to 10 seconds, then "
                                "20, 30, 60, 120, 300, 600 and 1800 seconds), GROUPED ONLY TO BE READ: every moment "
                                "is in the two tables, and any other distance is one look-up. At a distance before a move the reading is taken as "
                                "it stood strictly before that moment by the clock (the moment the move's event began, less the distance); after, "
                                "as it stood at the end of the move's event plus the distance (no reading from the trade day's halt on)"),
        slid=f"the same count with the moments turned along the trade day by k/{SLIDES + 1} of its length, k = 1 to {SLIDES} (a moment turned "
             "past the trade day's end comes round to its start): what a reading's own time on each side gives with no tie to the move. Much of a "
             "trade day is quiet, so a slid moment often finds no reading: WITH LESS AGAINST is the figure to set beside its slid counts",
        how_the_slid_counts_are_read=dict(
            beside_its_slid_counts=f"one of {ABOVE!r}, {BELOW!r}, {INSIDE!r}: where the real count (with less against) stands beside its {SLIDES} slid "
                                   "counts, said by its side. IT IS NOT A VERDICT AND NAMES NO CAUSE. With no tie at all, one count among "
                                   f"{SLIDES + 1} like ones lies at an end about 2 times in {SLIDES + 1}, and neighbouring distances are not separate "
                                   "evidence (reasoned by the reviewer of run 1051, not measured)",
            what_a_slide_keeps_and_breaks="a slide keeps the number of moves, their bunching and their order, the reading's whole path and the trade "
                                          "day's own tilt; it breaks the tie to the move AND the tie to busy times (with less against lessens that and "
                                          "does not remove it)",
            the_next_move_after_a_reading="the real next move begins after the reading's own event, often just after a move that came together with "
                                          "it; a slid moment has no such move behind it, so a count outside the slid counts there may be the return "
                                          "after that move",
            after_a_move_at_a_lines_own_span="the count after a move at exactly a line's own span (20 seconds for the 20-second line, 60 for the "
                                             "60-second, 300 for the flow over 300 seconds) is where the move's own trades leave the span: the "
                                             "line's arithmetic, not price turning"),
        counts=counts, seconds=round(time.time() - began, 1))
    (out / f"LOOK-AHEAD-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], moves=receipt["moves"], times_each_reading_came_over=receipt["times_each_reading_came_over"],
                          seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
