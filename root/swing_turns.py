"""ROOT, the bigger swings, step 2: DO THE LINES TURN BEFORE THE PRICE?  (jobs START, DIRECTION and EXIT in one piece)

The plan: markets-data `research-union-current/GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`, step 2: "At each bigger turn:
the tick where the dipole (60 seconds) and the exhaustion line (20 seconds) first turned, before or after the price's
own turn, and by how much. BESIDE IT, every other time the lines did the same and no turn came." Greg, 2026-12-26:
"Go ahead with step 2".

THE TWO LINES are the stored ones and nothing is worked out anew: the 20-second line (exhaustion) and the 60-second
line (dipole), the crypto formulas on the natural gas tape, each read at its own nanosecond. A line is WITH an up swing
while it stands above zero (buying) and with a down swing while below (selling). A HUMP is the time a line stays on one
side of zero (the stored humps' own definition, `root.crypto_ng_tick.sides_of`); at zero or empty it is on neither.

TWO TABLES, each trade day its own, nothing averaged, nothing cut:

THE TURNS (one line for EVERY line of the swing list of `root.price_swings`, so a later touch of a low has its own; a
count of turns takes `touch` 1). A peak is a valley turned over: the peak an up swing ends at is the origin of a down
swing, so every turn is read once, at an origin. For each of the two lines: its value just before the origin's first
print, at it, and at the print that leaves the origin; WHEN IT CAME OVER TO THE SWING'S SIDE (the beginning of the hump
on the swing's side that stands at the origin's first print, a moment BEFORE the price turned; or, where the line is not
with the swing there, the beginning of the first such hump after it), in seconds, tape trades and ticks from the origin's
first print, with how far price stood from the origin then and whether that was after the swing's furthest print or
after its break; and THE HUMP AGAINST THE SWING AT THE TURN (where the line stands against it at the origin's first
print): when that hump began, its most one-sided value up to the origin and when (a value nearer zero at the origin
than that is the line fading into the turn).

THE HUMPS (one line for EVERY hump of each line: every time a line came over to a side, turn or no turn). The low it
came out of (for a buying hump: the lowest print since the line was last on the buying side; a selling hump the same
turned over), which swing of the list that low is, how far price had already come from it, and WHAT CAME: how far price
went on in the hump's direction before it traded beyond that low (or by the last print), how far it dipped back first,
and whether and when the low broke. This is the other half of step 2: how often a line coming over sits at a turn that
goes somewhere, and how often at nothing.

BY PLACE ON THE TAPE, NOT ONLY BY THE NANOSECOND (reviewer run 1037, point 3a): several trades can be received in one
nanosecond, and each makes its own read of a line. A read is therefore laid among the prints by THE PLACE ON THE TAPE of
the trade that made it (the stored line holds it); a read of trades leaving the span is made at a moment with no tick
and stands after the last print received before that moment. "The print at a hump's beginning" is the print that made
its first read, never a later print of the same nanosecond; "the line at the origin's first print" is the read made by
that print (or, where that print has no side and so makes no read, the last read before it on the tape); the best bid
and ask at a hump's beginning are those on the stored row of that same tick.

KNOWN ONLY AFTERWARDS as a whole (a swing and what came after a hump began are known when they are over): the files
belong in `afterwards/swing-turns/` of the trade day's daily files and are never handed to a decider. `KNOWN` says for
every column of THE HUMPS whether it is known at the hump's beginning. PROVISIONAL AND GROSS: price is the trade prints
in whole price steps, as in the swing list; the best bid and ask at a hump's beginning stand beside them; no order,
fill, fee or slippage; no fixed count of ticks, trades or seconds anywhere.

    python3 -m root.swing_turns <trade day> --rows <the daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from root import checks
from root import leg_renders as LR
from root import price_swings as PS
from root import tape
from root.calendar import NS_PER_SECOND, parse_trade_day, trade_day_bounds
from root.crypto_ng_tick import sides_of

PLACE = "afterwards/swing-turns/"
WHY_PLACE = "a swing, and what came after a hump began, are known only when they are over"
SOURCE = "root.swing_turns over the swing list of root.price_swings, the stored 20-second and 60-second lines and the stored rows' best bid and ask"
LINES = dict(line20="exhaustion", line60="dipole")      # our column prefix: the name `root.leg_renders.stored` gives the line
SIDE = {1: "buy", -1: "sell"}
FROM_THE_LIST = ("trade_day", "direction", "swing", "touch", "touches", "first_touch_swing", "origin_price", "origin_first_position_on_tape",
                 "origin_first_received_ns", "left_position_on_tape", "left_received_ns", "furthest_price", "furthest_position_on_tape",
                 "furthest_received_ns", "steps", "steps_into_the_origin", "seconds_to_the_furthest", "broken", "break_position_on_tape",
                 "break_received_ns", "far_end_read_back")
PER_LINE = [
    ("value_before_the_origin", "the line just before the origin's first print: the last read standing before that print on the tape "
                                "(empty where nothing had traded in its span, or no read had been made yet)"),
    ("value_at_the_origin", "the line at the origin's first print: the read made by that print, no later print of the same nanosecond counted; "
                            "where that print has no side it makes no read, and this is the last read before it"),
    ("value_at_the_leaving", "the line at the print that leaves the origin (when the origin is first known to be a low or a high), read the same way"),
    ("side_at_the_origin", "with: the line is on the swing's side at the origin's first print; against: on the other side; neither: at zero or "
                           "empty (the trade day's first print has no read before it)"),
    ("with_began_received_ns", "when the line CAME OVER to the swing's side: the beginning of the hump on the swing's side standing at the origin's "
                               "first print (before the price turned), else of the first such hump after it (empty where none by the last read)"),
    ("with_came_by_the_origin", "true: the line had come over by the origin's first print, by place on the tape (that print's own read counted); "
                                "false: only after it, even where in the same nanosecond"),
    ("with_seconds_from_the_origin", "seconds from the origin's first print to that moment: below zero, the line came over BEFORE the price's turn"),
    ("with_tape_trades_from_the_origin", "tape trades from the origin's first print to the print standing when the line came over: the print that "
                                         "made that read, or the last print before a read of trades leaving (below zero: before)"),
    ("with_ticks_from_the_origin", "places on the tape between those two prints (below zero: before)"),
    ("with_steps_from_the_origin", "how far price stood from the origin at that moment, price steps in the swing's direction (below zero: beyond the origin)"),
    ("with_came_after_the_furthest", "true: the line came over only after the swing's furthest print, by place on the tape (a read made by "
                                     "the furthest print itself is by it, not after it)"),
    ("with_came_after_the_break", "true: the line came over only after price had traded beyond the origin, by place on the tape (a read "
                                  "made by the breaking print itself is not after it)"),
    ("against_began_received_ns", "where the line is AGAINST the swing at the origin's first print: when that hump began"),
    ("against_seconds_before_the_origin", "seconds from that beginning to the origin's first print"),
    ("against_most_one_sided_value", "that hump's most one-sided value up to the origin's first print"),
    ("against_most_one_sided_seconds_before_the_origin", "seconds from that value's moment to the origin's first print (0: the line was at its most one-sided at the turn)"),
]
TURN_COLUMNS = list(FROM_THE_LIST) + [f"{line}_{name}" for line in LINES for name, _ in PER_LINE]
AT_ITS_BEGINNING = ("at the hump's beginning: it uses nothing that stands after the hump's first read on the tape (no later print, read or "
                    "tick, not even of the same nanosecond)")
AFTERWARDS = "only afterwards: when the hump is over, or when price has traded beyond the low or the trade day has ended"
HUMP_COLUMNS = [
    ("trade_day", "the trade day, YYYYMMDD", AT_ITS_BEGINNING),
    ("line", "line20: the stored 20-second line (exhaustion); line60: the stored 60-second line (dipole)", AT_ITS_BEGINNING),
    ("hump", "the hump's number among that line's humps of the trade day, in time order", AT_ITS_BEGINNING),
    ("side", "buy: the line stands above zero; sell: below", AT_ITS_BEGINNING),
    ("direction", "the swing direction the hump is with: up for a buying hump, down for a selling hump", AT_ITS_BEGINNING),
    ("began_received_ns", "the moment of the first read on this side: the line CAME OVER here", AT_ITS_BEGINNING),
    ("came_from", "the other side: the read before was on the other side of zero; zero or empty: it was at zero or nothing had "
                  "traded in the span; the first read: the trade day's first read", AT_ITS_BEGINNING),
    ("not_on_this_side_since_received_ns", "the first read of the stretch, directly before, in which the line was not on this side", AT_ITS_BEGINNING),
    ("seconds_not_on_this_side", "the length of that stretch, seconds", AT_ITS_BEGINNING),
    ("other_side_most_one_sided_value", "the most one-sided value on the other side in that stretch (empty where it never stood there)", AT_ITS_BEGINNING),
    ("other_side_most_one_sided_received_ns", "and its moment", AT_ITS_BEGINNING),
    ("value_at_the_beginning", "the line at the hump's first read", AT_ITS_BEGINNING),
    ("began_by", "a trade: the hump's first read was made by a trade print; trades leaving: by trades leaving the span at a moment with no tick", AT_ITS_BEGINNING),
    ("print_position_on_tape", "THE PRINT AT THE BEGINNING: the trade print that made the hump's first read, or, where trades leaving made it, "
                               "the last print received before that moment: its place on the tape", AT_ITS_BEGINNING),
    ("print_price", "its price, dollars", AT_ITS_BEGINNING),
    ("best_bid", "the best bid on the stored row of the tick at the hump's beginning (the row of the print that made the first read; for "
                 "trades leaving, the last row received by that moment), held from the last row that had one, dollars", AT_ITS_BEGINNING),
    ("best_ask", "the best ask, read the same way, dollars", AT_ITS_BEGINNING),
    ("nothing_printed_in_the_stretch", "true: no trade printed between the line's last read on this side and the hump's beginning; the low "
                                       "is then the one print standing before the stretch, steps_from_the_low is 0 by construction and "
                                       "seconds_from_the_low reaches back before the stretch", AT_ITS_BEGINNING),
    ("low_price", "THE LOW IT CAME OUT OF (a high for a selling hump): the lowest print since the line was last on this side (from the "
                  "trade day's first print where it never stood on this side before), up to the print at the beginning, dollars", AT_ITS_BEGINNING),
    ("low_position_on_tape", "the last print at that price in that stretch: its place on the tape", AT_ITS_BEGINNING),
    ("low_received_ns", "and the moment it was received", AT_ITS_BEGINNING),
    ("seconds_from_the_low", "from that print to the hump's beginning, seconds", AT_ITS_BEGINNING),
    ("tape_trades_from_the_low", "tape trades from that print to the print at the hump's beginning", AT_ITS_BEGINNING),
    ("steps_from_the_low", "how far price had already come from the low at the hump's beginning, price steps", AT_ITS_BEGINNING),
    ("ended_received_ns", "the first read no longer on this side (empty where the hump still stood at the last read)", AFTERWARDS),
    ("length_seconds", "from the beginning to that read, seconds", AFTERWARDS),
    ("most_one_sided_value", "the hump's own most one-sided value", AFTERWARDS),
    ("low_is_swing", "the number, in the swing list, of the swing of this direction whose origin that low is (empty where it is not an origin there)", AFTERWARDS),
    ("low_swing_touch", "that swing's touch (1: the first time price stood at that low unbroken)", AFTERWARDS),
    ("low_swing_steps", "how far that swing went from the low, price steps", AFTERWARDS),
    ("low_swing_steps_into_the_origin", "how far price had come into that low, price steps", AFTERWARDS),
    ("steps_still_to_go", "WHAT CAME: how far price went on in the hump's direction from the print at its beginning before it traded "
                          "beyond the low (or by the last print), price steps", AFTERWARDS),
    ("furthest_position_on_tape", "the first print at that furthest price: its place on the tape", AFTERWARDS),
    ("seconds_to_the_furthest", "from the hump's beginning to that print, seconds (zero or below where price went no further: the furthest "
                                "print is then the print at the beginning itself, received at or before the first read)", AFTERWARDS),
    ("steps_dipped_first", "how far price stood back, at its worst, between the hump's beginning and that furthest print, price steps "
                           "(never beyond the low)", AFTERWARDS),
    ("low_broken", "true: price traded beyond the low by the trade day's last print", AFTERWARDS),
    ("seconds_to_the_break", "from the hump's beginning to the first print beyond the low, seconds (empty where not broken)", AFTERWARDS),
]
HUMP_NAMES = [name for name, _, _ in HUMP_COLUMNS]
KNOWN = {name: known for name, _, known in HUMP_COLUMNS}


def humps_of(values: np.ndarray) -> tuple:
    """Which side of zero the line stands on after each read, and every hump as (first read, last read, side)."""
    side = sides_of(values)
    edges = np.r_[0, np.flatnonzero(np.diff(side) != 0) + 1, len(side)]
    return side, [(int(a), int(b) - 1, int(side[a])) for a, b in zip(edges[:-1], edges[1:]) if side[a]]


def _number(value):
    return None if value is None or np.isnan(value) else float(value)


def by_tape_place(rows_folder: Path, day: str, s: dict) -> dict:
    """Where every read of the two stored lines stands AMONG THE PRINTS, by place on the tape. For each line: `print`, for
    every read the print standing when it was made (the print that made it; for a read of trades leaving, the last print
    received before that moment; -1 where none); `leaving`, true for a read of trades leaving; `key`, the read's place in
    one order with the prints: print k stands at 2k, a read made by print k at 2k as well, a read of trades leaving after
    print k at 2k + 1. So `key <= 2k` is every read made up to and by print k, and nothing later of its nanosecond."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    out = {}
    for line, name in LINES.items():
        kept = LR.table(rows_folder / "crypto-ng-tick" / f"{LR.LINES[name][0]}-{day}.parquet", ["moment_received_ns", "position_on_tape"])
        moments = np.array(kept["moment_received_ns"], np.int64)
        checks.need(np.array_equal(moments, s[name + "_at"]), f"the stored {name} line was read twice and differs")
        made_by = np.array([-1 if p is None else place[int(p)] for p in kept["position_on_tape"]], np.int64)
        leaving = made_by < 0
        checks.need(np.array_equal(s["time"][made_by[~leaving]], moments[~leaving]), "a read is not at its own trade's nanosecond")
        checks.need(not bool(np.isin(moments[leaving], s["time"]).any()), "a read of trades leaving shares a nanosecond with a print")
        standing = np.where(leaving, np.searchsorted(s["time"], moments, "right") - 1, made_by)
        key = 2 * standing + leaving
        checks.need(bool(np.all(np.diff(key) >= 0)) and bool(np.all(np.diff(key[~leaving]) > 0)), "the reads are not in tape order")
        out[line] = dict(print=standing, leaving=leaving, key=key)
    return out


def quote_rows(rows_folder: Path, trade_day) -> dict:
    """The best bid and the best ask of every stored row of the trade day that has one, through the rows gate, in
    dollars, each with its row's place on the tape and received time (for the quote ON THE ROW OF A TICK)."""
    held = dict(position=[], received=[], bid=[], ask=[])
    for position, (received, bid, ask) in tape.rows_for_calculations(rows_folder, trade_day, ["received_time_ns", "best_bid", "best_ask"]):
        held["position"].append(position), held["received"].append(received), held["bid"].append(bid), held["ask"].append(ask)
    position, received = np.array(held["position"], np.int64), np.array(held["received"], np.int64)
    checks.need(len(received) and bool(np.all(np.diff(received) >= 0)), "the received time goes backwards")
    out = {}
    for name in ("bid", "ask"):
        price = np.array([np.nan if v is None else v for v in held[name]], float)
        there = ~np.isnan(price)
        out[name] = dict(position=position[there], received=received[there], price=price[there] / LR.PRICE_UNIT)
    return out


def turns(rows: list, s: dict) -> list:
    """THE TURNS: one line for every line of the swing list (the columns of TURN_COLUMNS)."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    read = {}
    for line, name in LINES.items():
        moments, values = s[name + "_at"], s[name]
        side, humps = humps_of(values)
        first = np.full(len(side), -1)                  # for every read on a side: the first read of its hump
        for a, b, _ in humps:
            first[a:b + 1] = a
        starts = {sd: np.array([a for a, _, hs in humps if hs == sd], np.int64) for sd in SIDE}
        read[line] = (moments, values, side, first, starts, s["by_tape_place"][line])
    out = []
    for r in rows:
        turn = PS.WAYS[r["direction"]]
        t0, o = r["origin_first_received_ns"], place[r["origin_first_position_on_tape"]]
        gone = None if r["left_position_on_tape"] is None else place[r["left_position_on_tape"]]
        made = {name: r[name] for name in FROM_THE_LIST}
        for line, (moments, values, side, first, starts, laid) in read.items():
            before = int(np.searchsorted(laid["key"], 2 * o, "left")) - 1      # the last read standing before the origin's first print
            at = int(np.searchsorted(laid["key"], 2 * o, "right")) - 1         # the read made by that print, else that same read
            left = -1 if gone is None else int(np.searchsorted(laid["key"], 2 * gone, "right")) - 1
            here = int(side[at]) if at >= 0 else 0
            f = {name: None for name, _ in PER_LINE}
            f["value_before_the_origin"] = _number(values[before]) if before >= 0 else None
            f["value_at_the_origin"] = _number(values[at]) if at >= 0 else None
            f["value_at_the_leaving"] = _number(values[left]) if left >= 0 else None
            f["side_at_the_origin"] = "with" if here == turn else "against" if here == -turn else "neither"
            if here == turn:
                came = int(first[at])
            else:
                later = starts[turn][np.searchsorted(starts[turn], at, "right"):]
                came = int(later[0]) if len(later) else None
            if came is not None:
                when = int(moments[came])
                k = int(laid["print"][came])                                # the print standing when that read was made
                f["with_began_received_ns"] = when
                f["with_came_by_the_origin"] = here == turn
                f["with_seconds_from_the_origin"] = (when - t0) / NS_PER_SECOND
                if k >= 0:
                    f["with_tape_trades_from_the_origin"] = k - o
                    f["with_ticks_from_the_origin"] = int(s["position"][k]) - int(s["position"][o])
                    f["with_steps_from_the_origin"] = int(turn * (steps[k] - steps[o]))
                f["with_came_after_the_furthest"] = bool(laid["key"][came] > 2 * place[r["furthest_position_on_tape"]])
                f["with_came_after_the_break"] = bool(r["broken"] and laid["key"][came] > 2 * place[r["break_position_on_tape"]])
            if here == -turn:
                a = int(first[at])
                far = a + int(np.argmax(np.abs(values[a:at + 1])))
                f["against_began_received_ns"] = int(moments[a])
                f["against_seconds_before_the_origin"] = (t0 - int(moments[a])) / NS_PER_SECOND
                f["against_most_one_sided_value"] = float(values[far])
                f["against_most_one_sided_seconds_before_the_origin"] = (t0 - int(moments[far])) / NS_PER_SECOND
            made.update({f"{line}_{name}": value for name, value in f.items()})
        out.append(made)
    return out


def humps(day: str, rows: list, s: dict, quotes: dict) -> list:
    """THE HUMPS: one line for every hump of each line (the columns of HUMP_COLUMNS)."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    at, n = s["time"], len(s["time"])
    origins = {}
    for direction in PS.WAYS:
        mine = [r for r in rows if r["direction"] == direction]
        origins[direction] = (np.array([place[r["origin_first_position_on_tape"]] for r in mine], np.int64),
                              np.array([place[r["origin_last_position_on_tape"]] for r in mine], np.int64), mine)
    def standing(name, by, value):                      # the quote on the last stored row, up to that row, that had one
        i = int(np.searchsorted(quotes[name][by], value, "right")) - 1
        return float(quotes[name]["price"][i]) if i >= 0 else None
    out = []
    for line, name in LINES.items():
        moments, values = s[name + "_at"], s[name]
        side, found = humps_of(values)
        laid = s["by_tape_place"][line]
        for number, (a, b, sd) in enumerate(found):
            direction = "up" if sd == 1 else "down"
            began = int(moments[a])
            ended = int(moments[b + 1]) if b + 1 < len(side) else None
            since = a
            while since > 0 and side[since - 1] != sd:
                since -= 1
            other = [i for i in range(since, a) if side[i] == -sd]
            far = max(other, key=lambda i: abs(values[i])) if other else None      # the first of equals
            own = a + int(np.argmax(np.abs(values[a:b + 1])))
            f = {column: None for column in HUMP_NAMES}
            f.update(trade_day=day, line=line, hump=number, side=SIDE[sd], direction=direction, began_received_ns=began,
                     came_from="the first read" if a == 0 else "the other side" if side[a - 1] == -sd else "zero or empty",
                     not_on_this_side_since_received_ns=int(moments[since]) if since < a else None,
                     seconds_not_on_this_side=(began - int(moments[since])) / NS_PER_SECOND if since < a else None,
                     other_side_most_one_sided_value=None if far is None else float(values[far]),
                     other_side_most_one_sided_received_ns=None if far is None else int(moments[far]),
                     value_at_the_beginning=float(values[a]), ended_received_ns=ended,
                     length_seconds=None if ended is None else (ended - began) / NS_PER_SECOND,
                     most_one_sided_value=float(values[own]), began_by="trades leaving" if laid["leaving"][a] else "a trade")
            k = int(laid["print"][a])                    # the print that made the first read, or the last before trades leaving
            by = ("received", began) if laid["leaving"][a] else ("position", int(s["position"][k]))
            f.update(best_bid=standing("bid", *by), best_ask=standing("ask", *by))
            if k >= 0:
                q = sd * steps
                w = 0 if since == 0 else (int(laid["key"][since]) + 1) // 2      # the first print of the stretch off this side
                f["nothing_printed_in_the_stretch"] = w > k
                w = min(w, k)
                low = int(q[w:k + 1].min())
                low_at = w + int(np.flatnonzero(q[w:k + 1] == low)[-1])
                beyond = np.flatnonzero(q[k + 1:] < low)
                broke = k + 1 + int(beyond[0]) if len(beyond) else None
                end = n if broke is None else broke
                top_at = k + int(np.argmax(q[k:end]))
                first, last, mine = origins[direction]
                c = int(np.searchsorted(first, low_at, "right")) - 1
                swing = mine[c] if c >= 0 and low_at <= last[c] else None
                f.update(print_position_on_tape=int(s["position"][k]), print_price=float(s["price"][k]),
                         low_price=float(s["price"][low_at]), low_position_on_tape=int(s["position"][low_at]),
                         low_received_ns=int(at[low_at]), seconds_from_the_low=(began - int(at[low_at])) / NS_PER_SECOND,
                         tape_trades_from_the_low=k - low_at, steps_from_the_low=int(q[k] - low),
                         low_is_swing=None if swing is None else swing["swing"],
                         low_swing_touch=None if swing is None else swing["touch"],
                         low_swing_steps=None if swing is None else swing["steps"],
                         low_swing_steps_into_the_origin=None if swing is None else swing["steps_into_the_origin"],
                         steps_still_to_go=int(q[top_at] - q[k]), furthest_position_on_tape=int(s["position"][top_at]),
                         seconds_to_the_furthest=(int(at[top_at]) - began) / NS_PER_SECOND,
                         steps_dipped_first=int(q[k] - q[k:top_at + 1].min()), low_broken=broke is not None,
                         seconds_to_the_break=None if broke is None else (int(at[broke]) - began) / NS_PER_SECOND)
            out.append(f)
    return out


def _count(values) -> dict:
    seen = {}
    for v in values:
        seen[v] = seen.get(v, 0) + 1
    return {str(k): seen[k] for k in sorted(seen, key=lambda v: (v is None, v))}


def when_the_line_came_over(r: dict, line: str) -> str:
    """One of five plain words for a turn and a line; each turn falls in exactly one."""
    if r[f"{line}_with_began_received_ns"] is None:
        return "never by the last read"
    if r[f"{line}_with_came_by_the_origin"]:
        return "before or at the origin's first print"
    if r[f"{line}_with_came_after_the_break"]:
        return "only after the break"
    if r[f"{line}_with_came_after_the_furthest"]:
        return "after the furthest print, before any break"
    return "after the origin, by the furthest print"


WORDS = ("before or at the origin's first print", "after the origin, by the furthest print",
         "after the furthest print, before any break", "only after the break", "never by the last read")


def counts_of(made: list, found: list) -> dict:
    """Plain counts for the receipt, each direction, each line and each size its own row: nothing averaged, nothing cut."""
    out = dict(turns={}, humps={})
    for direction in PS.WAYS:
        mine = [r for r in made if r["direction"] == direction and r["touch"] == 1]
        by_line = {}
        for line in LINES:
            by_side = {}
            for r in mine:
                size = PS.side(r)
                row = by_side.setdefault(size, dict(turns=0, **{w: 0 for w in WORDS}, side_at_the_origin=dict(**{"with": 0, "against": 0, "neither": 0})))
                row["turns"] += 1
                row[when_the_line_came_over(r, line)] += 1
                row["side_at_the_origin"][r[f"{line}_side_at_the_origin"]] += 1
            by_line[line] = {str(k): by_side[k] for k in sorted(by_side)}
        out["turns"][direction] = dict(lines_in_the_list=sum(r["direction"] == direction for r in made), first_touches=len(mine),
                                       by_the_smaller_side_in_price_steps=by_line)
    for line in LINES:
        for direction in PS.WAYS:
            mine = [h for h in found if h["line"] == line and h["direction"] == direction]
            out["humps"][f"{line} {direction}"] = dict(
                humps=len(mine), came_from=_count(h["came_from"] for h in mine), began_by=_count(h["began_by"] for h in mine),
                nothing_printed_in_the_stretch=sum(bool(h["nothing_printed_in_the_stretch"]) for h in mine),
                the_low_is_an_origin_in_the_list=sum(h["low_is_swing"] is not None for h in mine),
                low_broken=sum(bool(h["low_broken"]) for h in mine),
                by_steps_still_to_go=_count(h["steps_still_to_go"] for h in mine))
    return out


def run(day, rows_folder, out) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    trade_day = parse_trade_day(str(day))
    PS.refuse_the_test_day(trade_day)
    day, rows_folder, out = f"{trade_day:%Y%m%d}", Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents],
                "the output folder is inside the daily files: give a folder outside them")
    began = time.time()
    s = LR.stored(rows_folder, day)
    opens, closes = trade_day_bounds(trade_day)
    checks.need(opens <= int(s["time"][0]) and int(s["time"][-1]) < closes, "a stored trade is outside the trade day")
    rows = PS.swings(day, s["position"], s["time"], s["price"])
    s["by_tape_place"] = by_tape_place(rows_folder, day, s)
    made = turns(rows, s)
    found = humps(day, rows, s, quote_rows(rows_folder, trade_day))
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, names, lines in ((f"research-swing-turns-{day}.parquet", TURN_COLUMNS, made),
                               (f"research-line-humps-and-price-{day}.parquet", HUMP_NAMES, found)):
        pq.write_table(pa.table({column: [r[column] for r in lines] for column in names}), out / name)
        files[name] = dict(lines=len(lines), sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    receipt = dict(
        what="the bigger swings, step 2: for every turn of the swing list, when each line came over to the swing's side; "
             "and for every hump of each line, the low it came out of and what came",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), files=files,
        turn_columns=[dict(name=name, what="as in the swing list of root.price_swings") for name in FROM_THE_LIST]
        + [dict(name=f"{line}_{name}", what=f"{LINES[line]} ({line}): {what}") for line in LINES for name, what in PER_LINE],
        hump_columns=[dict(name=name, what=what, known=known) for name, what, known in HUMP_COLUMNS],
        the_turns_are_known="only afterwards, every column: a line of the swing list exists only once its swing is over",
        the_counts_of_turns="take FIRST TOUCHES only (touch 1); the later touches of a low have their lines in the table and are counted "
                            "here only as lines_in_the_list beside first_touches. A turn is sized by the smaller of its two sides; the "
                            "trade day's first stay has one side only (nothing shows how far price came into it) and is sized by that side",
        by_place_on_the_tape="every read is laid among the prints by the place on the tape of the trade that made it, not only by its "
                             "nanosecond (reviewer run 1037, point 3a)",
        counts=counts_of(made, found), seconds=round(time.time() - began, 1))
    (out / f"SWING-TURNS-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("day")
    parser.add_argument("--rows", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    receipt = run(args.day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
