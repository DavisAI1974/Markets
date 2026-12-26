"""The bigger swings, the fitting: THE WALK of a trade day, one trade at a time (the fitting's page, seventh and eighth notes).

RESEARCH over stored tables: it is not a paper run and no decider is in it. Gross: no fee, no slippage, no delay, no size, no
place in line, no order; no mid price; each trade day its own; nothing pooled or averaged across trade days; no stack is ranked
or named over another. A trade day's sum is a stack's RECORD on that trade day, never a gate. Every piece keeps its own record
apart (`alone_...`: every start on its own line).

A STACK AS WALKED is: ITS STARTS (kinds of the join table's lines; the flips, or the calls that are not flips, of a stored line
from the table of calls); ITS LAYERS, each a test a decider could make AT THE ORIGIN; ITS WAY OUT: THE FIRST OF any of: one of
the ten; the count turning; the next flip at or above, against the trade (C14); the print across the trade day's first print
(C15); and, where named, the rule of the run `prove`.

ONE TRADE AT A TIME, BOTH SIDES TOGETHER: the lines offered stand in the order of their origins on the tape, then starts before
calls, then the line's number. A line is TAKEN where it passes every layer, both quotes stand at its origin, and its origin lies
at or after the end of the exchange event the trade taken before it closed in, and after that trade's own origin. A line its way
out closes at the origin, or that has no life at the quote under the quote bail, is no trade (both are known at the origin).

TWO READINGS OF A TRADE, NEITHER NAMED ITS RESULT, in price steps, the trade's way counted up:
  own     the own-side quote at the close less the own-side quote at the origin: bid to bid for a buy, ask to ask for a sell
          (the figure of every count of the fitting; it is not what a trade makes);
  across  the own-side quote at the close less the OTHER-side quote at the origin: `own` less the gap at the origin: what the
          trade would stand at if both orders crossed at once. THAT CROSSING IS AN ASSUMPTION GREG'S RULE KEEPS OUT OF A
          RESEARCH FIGURE: it is written apart, for his choice, and no claim rests on it until he says.
A trade its way out never closes is marked at the trade day's last exchange event's end that holds both quotes: EVERY SUM IS
WRITTEN TWICE, over the closed trades and with that mark added.

THE COUNT'S SIDE HAS TWO READINGS, both laid: OURS (the count stands above zero; it turns at the first call after which it is
no longer above zero: the fitting's stored columns, made again here for every line of both tables and held equal to them by the
check) and THE ARCHITECT'S (the count's last side, kept through zero; it turns only when the count stands on the other side).

BESIDE EVERY STACK: every start alone; the same walk with the layers SLID (twenty times; not a verdict, it names no cause);
the stack with no layer; and the trade day's own net way (KNOWN ONLY AFTERWARDS: a yardstick and no stack). The last two are
walked under the stack's way out without the count turning.

WHAT IS KNOWN AT THE TICK: a layer reads only a column whose known-at word is the origin or earlier, never a tenth or a third
(those hold the whole trade day); a close is decided at its own tick and its quote read at the end of that tick's exchange
event. WHICH STACK TO WALK IS NOT KNOWN AHEAD: a stack reached by changing an earlier one after its sums were seen has been
fitted to these trade days.

It reads the placed join table, the fitting's two tables, and the stored rows the gate passes (the quotes at an event's end, the
prints, the mark at the trade day's end). It writes
  research-fitting-walk-stacks-<name>-<trade day>.parquet          one line a stack
  research-fitting-walk-trades-<name>-<trade day>-partNN.parquet   one line for every trade a stack takes
  FITTING-WALK-<name>-<trade day>.json                             the receipt: what could not be walked and why, what is counted apart
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from bisect import bisect_left
from itertools import combinations
from pathlib import Path

import numpy as np

from . import checks
from . import fitting_counts as FC
from . import price_swings as PS
from . import swing_fitting as SF
from . import swing_lows as SL
from . import swing_trades as STR

PLACE = SF.PLACE
PAGE = SF.PAGE + ", seventh and eighth notes"
E = FC.EMPTY
KINDS = list(STR.KINDS.values())                         # the five kinds of start, the join table's own words and order
FLIPS = {line: f"the flips of {line}" for line in SF.LINES}
NOT_FLIPS = {line: f"the calls of {line} that are not flips" for line in SF.LINES}
OF_THE_CALLS = list(FLIPS.values()) + list(NOT_FLIPS.values())
KIND_WORDS = KINDS + OF_THE_CALLS                        # a line's kind in the file of trades is its place in this list
LINE_OF = {word: line for words in (FLIPS, NOT_FLIPS) for line, word in words.items()}
OURS, HIS = "above zero", "its last side, kept through zero"
READINGS = (OURS, HIS)
TEN = list(STR.OUT_NAMES)
TURNING, FLIP_AGAINST, PRINT_ACROSS = "turning", "flip against", "print across"      # a way out's parts beside the ten, as a stack names them
BY_TEN, BY_TURNING, BY_OPEN, BY_FLIP, BY_PRINT = range(5)
CLOSED_BY = ("one of the ten ways out", "the count turning", "open at the end of the trade day", "the next flip at or above, against the trade",
             "the print across the trade day's first print")
WITH, AGAINST, NONE_YET = SF.WITH[1], SF.WITH[-1], "none yet"
A_TRADE, LEAVING = "a trade", "trades leaving"
NOT_HERE = "not on this table"
NEVER = 1 << 62                                          # the place of a close that never came
SLIDES = FC.SLIDES
ABOVE, UNCHANGED, BELOW, OPEN, NO_QUOTE, AT_ORIGIN, NO_LIFE, APART, NOT_WITH = (
    FC.ABOVE, FC.UNCHANGED, FC.BELOW, FC.OPEN, FC.NO_QUOTE, FC.AT_ORIGIN, FC.NO_LIFE, FC.APART, FC.NOT_WITH)
WITH_A_QUOTE = (ABOVE, UNCHANGED, BELOW)
A_TRADE_IS_TAKEN = WITH_A_QUOTE + (NO_QUOTE, OPEN)       # under a way out, the lines a trade can be taken on
THE_BAILS_REASONS = (SF.NO_LOW, STR.NO_START)            # why a call seen at its tick has no way out read: there is no level to bail at
HIS_FORM = ("line60", f"{SF.MEAN}_at_0_9")               # the architect's count in our columns (the page, C4)
NET_WAY = ("the trade day's own net way",)               # a layer KNOWN ONLY AFTERWARDS: the yardstick's, refused in any stack laid
FIRST_PRINT_MEMBER = "start_steps_from_the_trade_days_first_print"
FIGURES = ("own", "own_with_the_open_mark", "across", "across_with_the_open_mark")
PART_LINES = 3_000_000                                   # the file of trades is written in parts of at most about this many lines


# ---------------------------------------------------------------- what is read

def read(day: str, rows_folder: Path, fitting: Path) -> tuple:
    files = dict(join=SF.placed(rows_folder, day)["join"], starts=fitting / f"research-fitting-starts-{day}.parquet",
                 calls=fitting / f"research-fitting-calls-{day}.parquet")
    K = FC.calls_table(files["calls"])
    S = FC.starts_table(files["join"], files["starts"], K["T"])
    r = SL.stored_rows(rows_folder, PS.parse_trade_day(day))
    Q = dict(position=r["position"], received=r["received"], end_rows=r["end_rows"], bid=r["best_bid"], ask=r["best_ask"], price=r["price"])
    checks.need(int(Q["end_rows"][-1]) == len(Q["position"]) - 1, "the stored rows do not end at an exchange event's end")
    both = np.flatnonzero(~np.isnan(Q["bid"][Q["end_rows"]]) & ~np.isnan(Q["ask"][Q["end_rows"]]))
    checks.need(len(both) > 0, "no exchange event's end of the trade day holds both quotes")
    Q["last"] = int(Q["end_rows"][both[-1]])               # the trade day's last event's end that holds both quotes
    return S, K, Q, files


def steps(dollars: np.ndarray) -> np.ndarray:
    v = dollars * PS.STEPS_PER_DOLLAR
    out = np.round(v)
    checks.need(bool(np.all(np.isnan(v) | (np.abs(v - out) < 1e-6))), "a stored quote is not a whole price step")
    return out


def lines_of(S: dict, K: dict, Q: dict) -> dict:
    """THE LINES A WALK IS OFFERED, the two tables as one: the starts' lines first, then the calls'. `apart`: no start under a
    way out that holds one of the ten. `apart_free`: no start under a way out that holds none of them (the page, C13 as mended:
    a call seen at its tick is a start there also where it has no low or its level broke in its own event)."""
    parts = []
    for code, X in enumerate((S, K)):
        T, n = X["T"], X["N"]
        checks.need(bool(np.all(np.isin(T["direction"], ("up", "down")))), "a line's direction is neither up nor down")
        sd = np.where(T["direction"] == "up", 1, -1).astype(np.int64)
        if code == 0:
            kind, free = T["kind"], X["apart"].copy()
        else:
            kind = np.array([(FLIPS if flip == "true" else NOT_FLIPS)[line] for line, flip in zip(T["line"], T["is_a_flip"])], dtype=object)
            free = ~((T["seen_at_its_tick"] == "true") & np.isin(T["no_way_out_read"], (E,) + THE_BAILS_REASONS) & ~np.isnan(T["tick_position_on_tape"]))
            checks.need(bool(np.all(X["apart"] | ~free)), "a call whose ways out are read is not seen at its tick")
        bid, ask = steps(T["origin_best_bid"]), steps(T["origin_best_ask"])
        parts.append(dict(table=np.full(n, code, np.int64), key=T[X["key"]].astype(np.int64), sd=sd, kind=kind, origin=T["origin_position_on_tape"],
                          apart=X["apart"].copy(), apart_free=free, own0=np.where(sd == 1, bid, -ask), other0=np.where(sd == 1, ask, -bid),
                          here=np.where(sd == 1, ask, bid), dipole=T["origin_line60"], stored_gap=T["_gap"]))
    U = {name: np.concatenate([p[name] for p in parts]) for name in parts[0]}
    U["N"], U["offset"] = len(U["sd"]), (0, S["N"])
    there = ~np.isnan(U["origin"])
    a_start = ~U["apart_free"]
    checks.need(bool(np.all(there | ~a_start)), "a line that is a start has no origin")
    row = np.minimum(np.searchsorted(Q["position"], np.where(there, U["origin"], Q["position"][0])), len(Q["position"]) - 1)
    checks.need(bool(np.all(Q["position"][row][there] == U["origin"][there])), "an origin is not a stored row the gate passes")
    checks.need(bool(np.all(np.isin(row[a_start], Q["end_rows"]))), "an origin is not the last row of its exchange event")
    same = lambda a, b: bool(np.all((a == b) | (np.isnan(a) & np.isnan(b))))
    checks.need(same(np.where(U["sd"] == 1, Q["bid"][row], -Q["ask"][row])[a_start], U["own0"][a_start])
                and same(np.where(U["sd"] == 1, Q["ask"][row], -Q["bid"][row])[a_start], U["other0"][a_start]), "a table's quote at an origin is not the stored row's")
    U["gap"] = U["other0"] - U["own0"]                     # the gap at the origin: the other-side quote less the own-side quote
    held = a_start & ~np.isnan(U["stored_gap"])
    checks.need(same(U["gap"][held], U["stored_gap"][held]), "the gap at an origin is not the tables' own")
    U["quoted"] = ~np.isnan(U["own0"]) & ~np.isnan(U["other0"])
    U["row"], U["there"] = row, there
    U["order"] = np.lexsort((U["key"], U["table"], np.where(there, U["origin"], np.inf)))
    end_own = np.where(U["sd"] == 1, Q["bid"][Q["last"]], -Q["ask"][Q["last"]])
    U["mark_own"] = end_own - U["own0"]                    # an open trade's mark at the trade day's last event's end that holds both quotes
    U["mark_seconds"] = (Q["received"][Q["last"]] - Q["received"][row]) / 1e9
    return U


def event_end(Q: dict, tick: np.ndarray) -> tuple:
    """For each tick (a place on the tape; empty: none): its stored row and the last row of its exchange event (-1: none)."""
    row, end = np.full(len(tick), -1, np.int64), np.full(len(tick), -1, np.int64)
    has = np.flatnonzero(~np.isnan(tick))
    if len(has):
        r = np.searchsorted(Q["position"], tick[has])
        checks.need(bool(np.all(r < len(Q["position"]))) and bool(np.all(Q["position"][np.minimum(r, len(Q["position"]) - 1)] == tick[has])),
                    "a closing tick is not a stored row the gate passes")
        row[has], end[has] = r, Q["end_rows"][np.searchsorted(Q["end_rows"], r, "left")]
    return row, end


def closer_at(U: dict, Q: dict, code: int, name: str, tick: np.ndarray) -> dict:
    """A way out's part that closes at `tick` (empty: never): both quotes at the end of that tick's exchange event, less the same
    quote at the line's origin; the seconds from the origin to the tick; the place of the event's end."""
    n = U["N"]
    row, end = event_end(Q, tick)
    has = end >= 0
    own, other, seconds, place = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    sd, e = U["sd"][has], end[has]
    own[has] = np.where(sd == 1, Q["bid"][e], -Q["ask"][e]) - U["own0"][has]
    other[has] = np.where(sd == 1, Q["ask"][e], -Q["bid"][e]) - U["other0"][has]
    seconds[has] = (Q["received"][row[has]] - Q["received"][U["row"][has]]) / 1e9
    place[has] = Q["position"][e]
    return dict(code=code, name=name, closed=has, tick=tick, end=place, own=own, other=other, seconds=seconds)


# ---------------------------------------------------------------- the calls of a line, and the readings made from them

def calls_by_line(K: dict) -> dict:
    """For each stored line: its calls that have a tick, seen at it or not, in tape order (by hump), with what the readings need."""
    T, out = K["T"], {}
    for line in SF.LINES:
        idx = np.flatnonzero((T["line"] == line) & ~np.isnan(T["tick_position_on_tape"]))
        idx = idx[np.argsort(T["hump"][idx], kind="stable")]
        ticks = T["tick_position_on_tape"][idx]
        checks.need(bool(np.all(np.diff(ticks) >= 0)), "the ticks of a line's calls are not in tape order")
        out[line] = dict(idx=idx, ticks=ticks, way=np.where(T["direction"][idx] == "up", 1, -1), flip=T["is_a_flip"][idx] == "true",
                         began=T["began_by"][idx], standing={s: T[SF.STANDING_COLUMN[s]][idx] for s in SF.STANDINGS})
    return out


def count_sign(K: dict, c: dict, form: str) -> np.ndarray:
    """The sign of the count in one form after each call of a line (zero where it stands at zero or is still empty)."""
    return np.sign(np.nan_to_num(K["T"][f"flips_buying_less_selling_{form}"][c["idx"]])).astype(np.int64)


def last_side(sign: np.ndarray) -> np.ndarray:
    """The architect's reading: the count's last side, a count back at zero keeping the side it had (zero before the first)."""
    at = np.maximum.accumulate(np.where(sign != 0, np.arange(len(sign)), -1))
    return np.where(at >= 0, sign[np.maximum(at, 0)], 0)


def last_call(c: dict, U: dict) -> np.ndarray:
    """For every line: the last call of the stored line whose tick is at or before the origin (its place among the line's
    calls; -1: none yet, or the line has no origin)."""
    i0 = np.searchsorted(c["ticks"], np.where(U["there"], U["origin"], -1), "right") - 1
    return np.where(U["there"], i0, -1)


def count_reading(U: dict, K: dict, C: dict, Q: dict, line: str, form: str, reading: str) -> dict:
    """THE COUNT of one line in one form, in one of its two readings, for every line of both tables: whether it is WITH THE
    TRADE at the origin, and ITS TURNING: the first call after the origin at which it has turned."""
    checks.need(reading in READINGS and line in SF.LINES and form in SF.FORMS, f"no such count: {line}, {form}, {reading}")
    c = C[line]
    sign = count_sign(K, c, form)
    at_the_origin = sign if reading == OURS else last_side(sign)
    i0 = last_call(c, U)
    side = np.where(i0 >= 0, at_the_origin[np.maximum(i0, 0)], 0) if len(sign) else np.zeros(U["N"], np.int64)
    with_it = U["sd"] * side > 0
    tick = np.full(U["N"], np.nan)
    for way in (1, -1):
        turned = np.flatnonzero(way * sign <= 0 if reading == OURS else way * sign < 0)
        at = np.searchsorted(turned, i0, "right")           # the first such call after the last one at or before the origin
        m = with_it & (U["sd"] == way) & (at < len(turned))
        tick[m] = c["ticks"][turned[at[m]]]
    out = closer_at(U, Q, BY_TURNING, FC.TURNING, tick)
    out.update(line=line, form=form, reading=reading, with_it=with_it, side=side)
    return out


def last_flip_to_the_trades_side(U: dict, C: dict, line: str) -> dict:
    """The page's C10: the last flip of the line TO THE TRADE'S SIDE whose tick is at or before the origin: its five standings
    and how it began (empty: none yet)."""
    c, n = C[line], U["N"]
    out = dict(began=np.full(n, E, dtype=object), **{s: np.full(n, np.nan) for s in SF.STANDINGS})
    for way in (1, -1):
        f = np.flatnonzero(c["flip"] & (c["way"] == way))
        p = np.searchsorted(c["ticks"][f], np.where(U["there"], U["origin"], -1), "right") - 1
        m = U["there"] & (U["sd"] == way) & (p >= 0)
        j = f[p[m]]
        out["began"][m] = c["began"][j]
        for s in SF.STANDINGS:
            out[s][m] = c["standing"][s][j]
    return out


def last_flip_at_or_above(U: dict, C: dict, line: str, standing: str, tenth: int) -> np.ndarray:
    """The page's C13: the last flip of the line, EITHER way, at or before the origin, whose standing is at or above the tenth:
    with the trade, against the trade, none yet."""
    c = C[line]
    f = np.flatnonzero(c["flip"] & (c["standing"][standing] >= tenth / 10))
    p = np.searchsorted(c["ticks"][f], np.where(U["there"], U["origin"], -1), "right") - 1
    out = np.full(U["N"], NONE_YET, dtype=object)
    m = U["there"] & (p >= 0)
    out[m] = np.where(c["way"][f[p[m]]] == U["sd"][m], WITH, AGAINST)
    return out


def came_over(U: dict, K: dict, C: dict, line: str, form: str, reading: str) -> np.ndarray:
    """The page's C13, on a call's own line: true where the count's side after this call is the call's and was not before it."""
    c = C[line]
    sign = count_sign(K, c, form)
    side = sign if reading == OURS else last_side(sign)
    after = c["way"] * side > 0
    before = np.r_[False, (c["way"][1:] * side[:-1]) > 0]
    out = np.zeros(U["N"], bool)
    out[U["offset"][1] + c["idx"]] = after & ~before
    return out


def next_flip_against(U: dict, C: dict, Q: dict, line: str, standing: str, tenth: int) -> dict:
    """The page's C14: the first flip of the line, seen at its tick or not, whose standing is at or above the tenth, to the side
    AGAINST the trade, whose tick is after the origin."""
    c = C[line]
    tick = np.full(U["N"], np.nan)
    for way in (1, -1):
        f = np.flatnonzero(c["flip"] & (c["way"] == -way) & (c["standing"][standing] >= tenth / 10))
        p = np.searchsorted(c["ticks"][f], np.where(U["there"], U["origin"], np.inf), "right")
        m = U["there"] & (U["sd"] == way) & (p < len(f))
        tick[m] = c["ticks"][f[p[m]]]
    return closer_at(U, Q, BY_FLIP, f"the next flip of {line} at or above 0.{tenth} in `{standing}`, against the trade", tick)


def print_across(U: dict, Q: dict) -> dict:
    """The page's C15: the first print after the origin whose price stands on the side AGAINST the trade of the trade day's
    first print (strictly)."""
    prints = np.flatnonzero(~np.isnan(Q["price"]))
    first = Q["price"][prints[0]]
    tick = np.full(U["N"], np.nan)
    for way, rows in ((1, prints[Q["price"][prints] < first]), (-1, prints[Q["price"][prints] > first])):
        p = np.searchsorted(rows, U["row"], "right")
        m = U["there"] & (U["sd"] == way) & (p < len(rows))
        tick[m] = Q["position"][rows[p[m]]]
    return closer_at(U, Q, BY_PRINT, "the print across the trade day's first print", tick)


# ---------------------------------------------------------------- a way out, as what came on every line

def one_of_the_ten(U: dict, S: dict, K: dict, Q: dict, x: str) -> dict:
    a, b = FC.base_way(S, x), FC.base_way(K, x)
    w = {f: np.concatenate([a[f], b[f]]) for f in ("cat", "pos", "own", "other", "seconds")}
    closed = np.isin(w["cat"], FC.CLOSED_LATER)
    checks.need(not np.isnan(w["pos"][closed]).any(), f"a line closed under `{x}` has no closing tick")
    _, end = event_end(Q, np.where(closed, w["pos"], np.nan))
    place = np.full(U["N"], np.nan)
    place[closed] = Q["position"][end[closed]]
    return dict(code=BY_TEN, name=x, cat=w["cat"], closed=closed, tick=w["pos"], end=place, own=w["own"], other=w["other"], seconds=w["seconds"])


def first_of(U: dict, parts: list) -> dict:
    """THE FIRST OF a way out's parts: the one whose closing tick's exchange event ends first. Where two fall in one exchange
    event the quote is the same, and the trade is said to be closed by the part that is not one of the ten. A line the one of
    the ten closes at the origin (or with no life at the quote) closed there, whatever else; where the count turning is a part,
    a line whose count is not with the trade cannot be read."""
    n = U["N"]
    parts = sorted(parts, key=lambda p: (p["code"] == BY_TEN, p["code"]))      # the ten's last: a tie is the other part's
    end, by = np.full(n, np.inf), np.full(n, BY_OPEN, np.int8)
    own, other, seconds = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for p in parts:
        first = p["closed"] & (p["end"] < end)
        end[first], by[first], own[first], other[first], seconds[first] = p["end"][first], p["code"], p["own"][first], p["other"][first], p["seconds"][first]
    cat = FC.by_change(own)
    cat[by == BY_OPEN] = OPEN
    uses_ten = False
    for p in parts:
        if p["code"] == BY_TEN:
            uses_ten = True
            for apart in (AT_ORIGIN, NO_LIFE):
                cat[p["cat"] == apart] = apart
        if p["code"] == BY_TURNING:
            cat[~p["with_it"]] = NOT_WITH
    cat[U["apart"] if uses_ten else U["apart_free"]] = APART
    return dict(name=" and ".join(p["name"] for p in parts), cat=cat, by=by, end=end, own=own, other=other, seconds=seconds, uses_ten=uses_ten)


# ---------------------------------------------------------------- the walk

def walk(o: list, c: list, sd: list = None, here: list = None, bailed: list = None, prove: bool = False) -> tuple:
    """ONE TRADE AT A TIME over the lines a trade can be taken on, in the walk's order: `o` their origins, `c` the places of
    the ends of the exchange events they close in (NEVER: open). A line is taken where its origin lies at or after the close of
    the trade taken before it and after that trade's own origin. THE RULE `prove` (the architect's): after a trade closed by
    its one of the ten (`bailed`), every line ON THAT SIDE is passed over until one whose quote to be opened at (`here`) stands
    strictly beyond, the trade's way, the one that trade was opened at; a trade taken on the other side lifts it. Gives (the
    places taken, how many lines the rule passed over)."""
    taken, passed, i, n, side, ref = [], 0, 0, len(o), 0, 0.0
    while i < n:
        if prove and side == sd[i] and (here[i] - ref) * sd[i] <= 0:
            passed += 1
            i += 1
            continue
        taken.append(i)
        if prove:
            side, ref = (sd[i] if bailed[i] else 0), here[i]
        i = bisect_left(o, max(c[i], o[i] + 1), i + 1)
    return taken, passed


def fall(values: np.ndarray) -> float:
    """The deepest fall of a running sum from its own best so far (the best begins at zero), read at the closes in their order."""
    if not len(values):
        return 0.0
    run = np.cumsum(values)
    return float((run - np.maximum.accumulate(np.r_[0.0, run])[1:]).min())


class Walked:
    """One stack's lines on a trade day, ready to be walked with its layers as they are or slid."""

    def __init__(self, U: dict, offered: np.ndarray, w: dict, prove: bool):
        self.U, self.off, self.w, self.prove = U, offered, w, prove
        cat = w["cat"][offered]
        self.cat, self.quoted = cat, U["quoted"][offered]
        self.can = self.quoted & np.isin(cat, A_TRADE_IS_TAKEN)
        self.origin = U["origin"][offered].astype(np.int64)
        closed = np.isin(cat, FC.CLOSED_LATER)
        self.close = np.where(closed, np.nan_to_num(w["end"][offered], nan=0.0, posinf=0.0), 0).astype(np.int64)
        self.close[cat == OPEN] = NEVER
        self.own = np.where(cat == OPEN, U["mark_own"][offered], w["own"][offered])
        self.across = self.own - U["gap"][offered]
        self.seconds = np.where(cat == OPEN, U["mark_seconds"][offered], w["seconds"][offered])
        self.sd, self.here, self.by = U["sd"][offered], U["here"][offered], w["by"][offered]
        self.bailed = closed & (self.by == BY_TEN)

    def go(self, passes: np.ndarray) -> dict:
        """The walk over the offered lines that pass (`passes`: one word a line of `off`)."""
        sel = np.flatnonzero(passes & self.can)
        if self.prove:
            took, proved = walk(self.origin[sel].tolist(), self.close[sel].tolist(), self.sd[sel].tolist(), self.here[sel].tolist(), self.bailed[sel].tolist(), True)
        else:
            took, proved = walk(self.origin[sel].tolist(), self.close[sel].tolist())
        t = sel[np.array(took, np.int64)]
        cat = self.cat[t]
        closed, is_open = np.isin(cat, WITH_A_QUOTE), cat == OPEN
        own, across = self.own[t][closed], self.across[t][closed]
        mark_own, mark_across = float(self.own[t][is_open].sum()), float(self.across[t][is_open].sum())
        return dict(t=t, passing=int(passes.sum()), passing_with_a_quote_missing_at_the_origin=int((passes & ~self.quoted).sum()),
                    passing_closed_at_the_origin_or_no_life=int((passes & self.quoted & np.isin(self.cat, (AT_ORIGIN, NO_LIFE))).sum()),
                    passing_while_a_trade_was_open=int(len(sel) - len(t) - proved), passed_over_by_prove=int(proved), trades=int(len(t)),
                    buying=int((self.sd[t] == 1).sum()), selling=int((self.sd[t] == -1).sum()), closed=int(closed.sum()),
                    closed_with_no_own_side_quote=int((cat == NO_QUOTE).sum()), open=int(is_open.sum()),
                    sum_own=float(own.sum()), sum_own_with_the_open_mark=float(own.sum()) + mark_own,
                    sum_across=float(across.sum()), sum_across_with_the_open_mark=float(across.sum()) + mark_across,
                    open_mark_own=mark_own if is_open.any() else np.nan, open_mark_across=mark_across if is_open.any() else np.nan,
                    above_own=int((own > 0).sum()), unchanged_own=int((own == 0).sum()), below_own=int((own < 0).sum()),
                    above_across=int((across > 0).sum()), unchanged_across=int((across == 0).sum()), below_across=int((across < 0).sum()),
                    smallest_own=float(own.min()) if len(own) else np.nan, largest_own=float(own.max()) if len(own) else np.nan,
                    closed_by_one_of_the_ten=int((closed & (self.by[t] == BY_TEN)).sum()), closed_by_the_count_turning=int((closed & (self.by[t] == BY_TURNING)).sum()),
                    closed_by_the_next_flip_against=int((closed & (self.by[t] == BY_FLIP)).sum()), closed_by_the_print_across=int((closed & (self.by[t] == BY_PRINT)).sum()),
                    seconds_in_closed_trades=float(self.seconds[t][closed].sum()), seconds_in_the_open_trade=float(self.seconds[t][is_open].sum()) if is_open.any() else np.nan,
                    fall_own=fall(own), fall_across=fall(across))

    def alone(self, passes: np.ndarray) -> dict:
        """EVERY START ALONE: the lines that pass, none left out for another being open. Not a trade day's profit."""
        passes = passes & self.quoted
        cat = self.cat[passes]
        closed = np.isin(cat, WITH_A_QUOTE)
        own, across = self.own[passes][closed], self.across[passes][closed]
        ends = self.close[passes][np.isin(cat, FC.CLOSED_LATER)]
        return dict(alone_lines=int(passes.sum()), alone_closed=int(closed.sum()), alone_open=int((cat == OPEN).sum()), alone_closed_with_no_own_side_quote=int((cat == NO_QUOTE).sum()),
                    alone_closed_at_the_origin_or_no_life=int(np.isin(cat, (AT_ORIGIN, NO_LIFE)).sum()), alone_distinct_closing_events=int(len(np.unique(ends))),
                    alone_above_own=int((own > 0).sum()), alone_unchanged_own=int((own == 0).sum()), alone_below_own=int((own < 0).sum()),
                    alone_above_across=int((across > 0).sum()), alone_unchanged_across=int((across == 0).sum()), alone_below_across=int((across < 0).sum()),
                    alone_sum_own=float(own.sum()), alone_sum_across=float(across.sum()))


def slid(W: Walked, kept: np.ndarray, moved: np.ndarray) -> dict:
    """THE SAME WALK WITH THE LAYERS SLID. `moved` (one word a line of `off`) is the layers that are slid, `kept` what is not
    slid (the count's own layer under a way out made with its turning: a line whose count is not with the trade has no turning
    to read). The lines of `kept` stand in the walk's order, n of them; for slide k = 1 ... 20 line i passes where line
    i + (k times n over 21, rounded) passes, going round. A slide whose shift is 0, and any slide where `moved` passes every
    line or none, would be the walk itself and is not made."""
    where = np.flatnonzero(kept)
    n, m = len(where), moved[where]
    out = dict(slides_made=0, slid_trades=[-1] * SLIDES, **{f"slid_sum_{q}": [np.nan] * SLIDES for q in FIGURES})
    if n == 0 or m.all() or not m.any():
        return out
    for k in range(1, SLIDES + 1):
        s = FC.shift_of(k, n)
        if not s:
            continue
        passes = np.zeros(len(kept), bool)
        passes[where] = np.roll(m, -s)
        g = W.go(passes)
        out["slides_made"] += 1
        out["slid_trades"][k - 1] = g["trades"]
        for q in FIGURES:
            out[f"slid_sum_{q}"][k - 1] = g[f"sum_{q}"]
    return out


# ---------------------------------------------------------------- a stack: its words, its lines, its layers

def out_of(parts) -> tuple:
    """A way out as a stack names it: its parts in one order: the one of the ten, the count turning, C14, C15."""
    parts = [tuple(p) if isinstance(p, (list, tuple)) else p for p in parts]
    place = lambda p: 0 if p in TEN else 1 if p == TURNING else 2 if isinstance(p, tuple) else 3
    return tuple(sorted(set(parts), key=lambda p: (place(p), repr(p))))


def spec(starts, count=None, layers=(), out=("b3",), prove=False) -> dict:
    return dict(starts=tuple(starts), count=tuple(count) if count else None, layers=tuple(sorted({tuple(l) for l in layers}, key=repr)), out=out_of(out), prove=bool(prove))


def key_of(s: dict) -> str:
    return json.dumps([list(s["starts"]), s["count"], [list(l) for l in s["layers"]], [list(p) if isinstance(p, tuple) else p for p in s["out"]], s["prove"]])


def layer_words(layer: tuple) -> str:
    kind = layer[0]
    if kind == "dipole":
        return "the 60-second dipole is with the trade at the origin"
    if kind == "push":
        return f"the last flip of {layer[1]} to the trade's side stands at or above 0.{layer[3]} in `{layer[2]}`"
    if kind == "brought":
        return f"the last flip of {layer[1]} to the trade's side began by {layer[2]}"
    if kind == "member":
        return f"`{layer[1]}` is '{layer[2]}'"
    if kind == "last flip at or above":
        return f"the last flip of {layer[1]} at or above 0.{layer[3]} in `{layer[2]}`, either way, is: {layer[4]}"
    if kind == "came over":
        return "the count came over to the call's side at this call"
    if kind == NET_WAY[0]:
        return "the line is of the trade day's own net way's side (KNOWN ONLY AFTERWARDS: a yardstick, no stack)"
    raise ValueError(f"no such layer: {layer}")


def part_words(p) -> str:
    if p in TEN:
        return p
    if p == TURNING:
        return FC.TURNING
    if p == PRINT_ACROSS:
        return "the print across the trade day's first print"
    if isinstance(p, tuple) and p[0] == FLIP_AGAINST:
        return f"the next flip of {p[1]} at or above 0.{p[3]} in `{p[2]}`, against the trade"
    raise ValueError(f"no such part of a way out: {p}")


def way_out_words(out: tuple) -> str:
    said = [part_words(p) for p in out]
    return said[0] if len(said) == 1 else "the first of " + ", ".join(said[:-1]) + " and " + said[-1]


def layers_words(s: dict) -> str:
    layers = ([f"the count is with the trade ({s['count'][0]}, `{s['count'][1]}`, read as: {s['count'][2]})"] if s["count"] else []) + [layer_words(l) for l in s["layers"]]
    return "; ".join(layers) if layers else "no layer"


def words_of(s: dict) -> str:
    said = [" + ".join(s["starts"]), layers_words(s), way_out_words(s["out"])]
    if s["prove"]:
        said.append("after a trade closed by its one of the ten, a start on that side must first stand beyond that trade's start")
    return " | ".join(said)


def why_not_said(s: dict):
    """Why a stack cannot be walked for what its own words say (None: nothing wrong with them)."""
    bad = [k for k in s["starts"] if k not in KIND_WORDS]
    if bad or not s["starts"] or len(set(s["starts"])) != len(s["starts"]):
        return f"no such starts: {s['starts']}"
    out = s["out"]
    ten = [p for p in out if p in TEN]
    if not out or len(ten) > 1:
        return "its way out holds no part, or more than one of the ten"
    for p in out:
        if not (p in TEN or p in (TURNING, PRINT_ACROSS) or (isinstance(p, tuple) and len(p) == 4 and p[0] == FLIP_AGAINST and p[1] in SF.LINES
                                                             and p[2] in SF.STANDINGS and p[3] in SF.TENTHS)):
            return f"no such part of a way out: {p}"
    if s["count"] and not (len(s["count"]) == 3 and s["count"][0] in SF.LINES and s["count"][1] in SF.FORMS and s["count"][2] in READINGS):
        return f"no such count: {s['count']}"
    if TURNING in out and not s["count"]:
        return "its way out holds the count turning and it has no count"
    if s["prove"] and not ten:
        return "the rule 'prove' asks nothing where the way out holds none of the ten: no proof is ever asked (the page, eighth note, E2 (g))"
    for layer in s["layers"]:
        if layer[0] == "member":
            if len(layer) != 3:
                return f"no such layer: {layer}"
        elif layer[0] == "came over":
            if not s["count"] or any(LINE_OF.get(k) != s["count"][0] for k in s["starts"]):
                return "'the count came over at this call' is read on a call's own line: its starts must be calls of the count's own line"
        elif layer[0] == "push":
            if not (len(layer) == 4 and layer[1] in SF.LINES and layer[2] in SF.STANDINGS and layer[3] in SF.TENTHS):
                return f"no such layer: {layer}"
        elif layer[0] == "brought":
            if not (len(layer) == 3 and layer[1] in SF.LINES and layer[2] in (A_TRADE, LEAVING)):
                return f"no such layer: {layer}"
        elif layer[0] == "last flip at or above":
            if not (len(layer) == 5 and layer[1] in SF.LINES and layer[2] in SF.STANDINGS and layer[3] in SF.TENTHS and layer[4] in (WITH, AGAINST, NONE_YET)):
                return f"no such layer: {layer}"
        elif layer not in (("dipole",), NET_WAY):
            return f"no such layer: {layer}"
    return None


class Day:
    """A trade day's lines with everything a stack's layers and ways out are read from, each made once."""

    def __init__(self, day: str, rows_folder: Path, fitting: Path):
        self.day = day
        self.S, self.K, self.Q, self.files = read(day, rows_folder, fitting)
        self.U = lines_of(self.S, self.K, self.Q)
        self.C = calls_by_line(self.K)
        self.net = FC.net_way(rows_folder, day)
        prints = np.flatnonzero(~np.isnan(self.Q["price"]))
        checks.need(len(prints) > 0 and round(self.net["the_first_print"] * PS.STEPS_PER_DOLLAR) == self.Q["price"][prints[0]],
                    "the trade day's first print in the stored rows is not the stored prints' first")
        self.members = self._members()
        self._count, self._part, self._push, self._at_or_above, self._came, self._offered, self._way = {}, {}, {}, {}, {}, {}, {}

    def _members(self) -> dict:
        """EVERY MEMBER OF THE TWO TABLES KNOWN AT THE ORIGIN, LAID BY ITS WORDS OR ITS SIGN: its group on every line (a line
        of the table that does not hold the member: NOT_HERE). A member with only a third or a tenth is not here: those groups
        hold the whole trade day."""
        out, U = {}, self.U
        for code, X in enumerate((self.S, self.K)):
            laid, _ = FC.members_of(X)
            for name, m in laid.items():
                if m["how"] not in ("words", "sign") or m["later"] is not None or m["known"] not in FC.EARLY:
                    continue
                values = X["T"][name]
                group = values if m["how"] == "words" else FC.sign_words(values)
                held = out.setdefault(name, dict(group=np.full(U["N"], NOT_HERE, dtype=object), tables=set(), known={}, how=m["how"]))
                checks.need(held["how"] == m["how"], f"`{name}` is laid by words on one table and by sign on the other")
                held["group"][U["offset"][code]:U["offset"][code] + X["N"]] = group
                held["tables"].add(code)
                held["known"][X["name"]] = m["known"]
        return out

    def count(self, line, form, reading) -> dict:
        k = (line, form, reading)
        if k not in self._count:
            self._count[k] = count_reading(self.U, self.K, self.C, self.Q, line, form, reading)
        return self._count[k]

    def part(self, p, count) -> dict:
        """One part of a way out, on every line."""
        if p == TURNING:
            return self.count(*count)
        if p not in self._part:
            self._part[p] = (one_of_the_ten(self.U, self.S, self.K, self.Q, p) if p in TEN else print_across(self.U, self.Q) if p == PRINT_ACROSS
                             else next_flip_against(self.U, self.C, self.Q, *p[1:]))
        return self._part[p]

    def push(self, line) -> dict:
        if line not in self._push:
            self._push[line] = last_flip_to_the_trades_side(self.U, self.C, line)
        return self._push[line]

    def offered(self, starts: tuple, uses_ten: bool) -> np.ndarray:
        """The lines of the stack's starts that are a start under its way out, in the walk's order."""
        k = (starts, uses_ten)
        if k not in self._offered:
            U, order = self.U, self.U["order"]
            apart = U["apart"] if uses_ten else U["apart_free"]
            self._offered[k] = order[np.isin(U["kind"][order], starts) & ~apart[order] & U["there"][order]]
        return self._offered[k]

    def tables_of(self, starts: tuple) -> set:
        return {0 if k in KINDS else 1 for k in starts}

    def why_not(self, s: dict):
        """Why a stack cannot be walked on this trade day's tables (None: it can)."""
        why = why_not_said(s)
        if why:
            return why
        tables = self.tables_of(s["starts"])
        for layer in s["layers"]:
            if layer[0] == "member":
                if layer[1] not in self.members:
                    return f"`{layer[1]}` is not a member known at the origin that is laid by words or by sign (a third, a tenth and a later-known word are refused)"
                if not tables <= self.members[layer[1]]["tables"]:
                    return f"`{layer[1]}` is not on every table its starts come from"
        return None

    def layer(self, layer: tuple, count) -> np.ndarray:
        U, kind = self.U, layer[0]
        if kind == "dipole":
            return U["dipole"] == WITH
        if kind == "push":
            return self.push(layer[1])[layer[2]] >= layer[3] / 10
        if kind == "brought":
            return self.push(layer[1])["began"] == layer[2]
        if kind == "member":
            return self.members[layer[1]]["group"] == layer[2]
        if kind == "last flip at or above":
            k = layer[1:4]
            if k not in self._at_or_above:
                self._at_or_above[k] = last_flip_at_or_above(U, self.C, *k)
            return self._at_or_above[k] == layer[4]
        if kind == "came over":
            if count not in self._came:
                self._came[count] = came_over(U, self.K, self.C, *count)
            return self._came[count]
        if kind == NET_WAY[0]:
            return U["sd"] == {"up": 1, "down": -1}.get(self.net["way"], 0)
        raise ValueError(f"no such layer: {layer}")

    def way(self, s: dict) -> dict:
        k = (s["out"], s["count"] if TURNING in s["out"] else None)
        if k not in self._way:
            self._way[k] = first_of(self.U, [self.part(p, s["count"]) for p in s["out"]])
        return self._way[k]

    def walked(self, s: dict) -> tuple:
        """A stack on this trade day: (its lines ready to walk, the count's own layer, the other layers together), each one
        word a line of the offered lines."""
        w = self.way(s)
        off = self.offered(s["starts"], w["uses_ten"])
        W = Walked(self.U, off, w, s["prove"])
        count = self.count(*s["count"])["with_it"][off] if s["count"] else np.ones(len(off), bool)
        others = np.ones(len(off), bool)
        for layer in s["layers"]:
            others &= self.layer(layer, s["count"])[off]
        return W, count, others

    def line(self, s: dict) -> tuple:
        """One stack walked: (its line of figures, its trades)."""
        W, count, others = self.walked(s)
        passes = count & others
        g = W.go(passes)
        t = g.pop("t")
        with_turning = TURNING in s["out"]
        row = dict(lines_offered=int(len(W.off)), **g, **W.alone(passes))
        row.update(slid(W, count if with_turning else np.ones(len(passes), bool), others if with_turning else passes))
        row["what_is_slid"] = ("nothing: the count is its only layer and its way out is made with the count's turning" if with_turning and not s["layers"] else
                               "the layers beside the count, among the lines whose count is with the trade" if with_turning else
                               "nothing: it has no layer" if not s["count"] and not s["layers"] else "every layer, among all the offered lines")
        for q in FIGURES:
            v = np.array(row[f"slid_sum_{q}"])
            v = v[~np.isnan(v)]
            row[f"slid_{q}_above"], row[f"slid_{q}_equal"], row[f"slid_{q}_below"] = int((v > row[f"sum_{q}"]).sum()), int((v == row[f"sum_{q}"]).sum()), int((v < row[f"sum_{q}"]).sum())
        U, off = self.U, W.off[t]
        cat = W.cat[t]
        code = {k: i for i, k in enumerate(KIND_WORDS)}
        trades = dict(table=U["table"][off].astype(np.int8), key=U["key"][off].astype(np.int32), kind=np.array([code[k] for k in U["kind"][off]], np.int8),
                      side=U["sd"][off].astype(np.int8), origin_position_on_tape=W.origin[t], close_event_end_position_on_tape=np.where(cat == OPEN, -1, W.close[t]),
                      closed_by=np.where(cat == OPEN, BY_OPEN, W.by[t]).astype(np.int8), no_own_side_quote_at_the_close=cat == NO_QUOTE,
                      own_steps=W.own[t], gap_steps=U["gap"][off], across_steps=W.across[t])
        return row, trades


# ---------------------------------------------------------------- the first lays (the page, section E of the seventh and eighth notes)

FIVE = tuple(KINDS)
F60, F20 = FLIPS["line60"], FLIPS["line20"]
UNDER_THE_LOW, UNDER_THE_HIGHER_LOW = "higher, under the low", "higher, under the higher low"
HIS_COUNT = HIS_FORM + (HIS,)
BIG_PUSH = ("push", "line60", SF.MEAN, 9)                # "it ended a big push", at his setting
FRESH = ("brought", "line60", A_TRADE)                   # "a fresh trade brought it"
HIS_LAYERS = ("count", ("dipole",), BIG_PUSH, FRESH)     # his four layers in his order
LAST_BIG_AGREES = ("last flip at or above", "line60", SF.MEAN, 9, WITH)
BIG_AGAINST = (FLIP_AGAINST, "line60", SF.MEAN, 9)
PRICE_AGREES = ("member", FIRST_PRINT_MEMBER, FC.SIGN_WORDS[0])
BASES = {
    "F15, the flip stack": spec([F60], HIS_COUNT, [BIG_PUSH], ("b3", TURNING)),
    "F16, the higher-low stack, bail 3": spec([UNDER_THE_LOW], HIS_COUNT, [], ("b3", TURNING)),
    "F16, the higher-low stack, bail 2": spec([UNDER_THE_LOW], HIS_COUNT, [], ("b2", TURNING)),
    "the five kinds with the count, held to its turning": spec(FIVE, HIS_COUNT, [], (TURNING,)),
    "the count alone, held": spec([F60], HIS_COUNT, [("came over",)], (TURNING,)),
}
START_SETS = [(k,) for k in KINDS] + [FIVE, (F60,), (F20,), FIVE + (F60,)]
HOLE = [(FIVE, (TURNING,)), ((UNDER_THE_LOW,), ("b2", TURNING)), ((UNDER_THE_LOW,), ("b3", TURNING)), ((UNDER_THE_HIGHER_LOW,), ("b3", TURNING))]


def first_lays(D: Day) -> list:
    """(what it is laid as, the stack), every one of them; a stack reached more than one way is walked once and keeps every
    word it was laid as."""
    out = []
    add = lambda said, s: out.append((said, s))
    six = [(F60,)] + [(k,) for k in KINDS]
    for starts in six:                                     # E1 (a): each of his six starts under b2 and under b3, with every set of his four layers
        for b in ("b2", "b3"):
            for r in range(len(HIS_LAYERS), -1, -1):
                for chosen in combinations(HIS_LAYERS, r):
                    has = "count" in chosen
                    add("E1 (a) his lattice: a start, a bail, a set of his four layers",
                        spec(starts, HIS_COUNT if has else None, [l for l in chosen if l != "count"], (b, TURNING) if has else (b,)))
    for starts in [FIVE] + [(k,) for k in KINDS]:          # E1 (b): the count, under the turning alone and four bails
        add("E1 (b) his lattice: the count, held to its turning", spec(starts, HIS_COUNT, [], (TURNING,)))
        for b in ("b1", "bq", "b2", "b3"):
            add("E1 (b) his lattice: the count, the first of a bail and its turning", spec(starts, HIS_COUNT, [], (b, TURNING)))
    add("E1 (c) his lattice: the count alone, held", BASES["the count alone, held"])
    for starts in six:                                     # E1 (d): the count the only layer, under the bail alone (W-1 is read here)
        for b in ("b2", "b3"):
            add("E1 (d) the count the only layer, under the bail alone", spec(starts, HIS_COUNT, [], (b,)))
    for starts in [(k,) for k in KINDS] + [FIVE]:          # E1 (e): the count the only layer, under each of the ten alone and with the turning (W-3)
        for x in TEN:
            add("E1 (e) the count the only layer, under one of the ten alone", spec(starts, HIS_COUNT, [], (x,)))
            add("E1 (e) the count the only layer, under the first of one of the ten and the turning", spec(starts, HIS_COUNT, [], (x, TURNING)))
    for starts, way in HOLE:                               # E1 (f): his `hole`
        add("E1 (f) his hole: the count as it is", spec(starts, HIS_COUNT, [], way))
        add("E1 (f) his hole: prove", spec(starts, HIS_COUNT, [], way, True))
        add("E1 (f) his hole: the last big flip agrees with the count", spec(starts, HIS_COUNT, [LAST_BIG_AGREES], way + (BIG_AGAINST,)))
        add("E1 (f) his hole: price against the first trade agrees with the count", spec(starts, HIS_COUNT, [PRICE_AGREES], way + (PRINT_ACROSS,)))
        add("E1 (f) his hole: both agree with the count", spec(starts, HIS_COUNT, [LAST_BIG_AGREES, PRICE_AGREES], way + (BIG_AGAINST, PRINT_ACROSS)))
    for name, base in BASES.items():                       # E2: one change at a time from each of five of his stacks
        said = lambda what: f"E2 one change from [{name}]: {what}"
        change = lambda **k: spec(**{**base, **k})
        ten = [p for p in base["out"] if p in TEN]
        add(f"a base: {name}", base)
        for starts in START_SETS:
            add(said("(a) the starts"), change(starts=starts))
        for line in SF.LINES:
            for form in SF.FORMS:
                for reading in READINGS:
                    add(said("(b) the count"), change(count=(line, form, reading)))
        for x in TEN:
            add(said("(c) the way out: one of the ten alone"), change(out=(x,)))
            add(said("(c) the way out: the first of one of the ten and the turning"), change(out=(x, TURNING)))
        add(said("(c) the way out: the turning alone"), change(out=(TURNING,)))
        add(said("(c) the way out: the next big flip against the trade joined"), change(out=base["out"] + ((FLIP_AGAINST, base["count"][0], SF.MEAN, 9),)))
        add(said("(c) the way out: the print across the trade day's first print joined"), change(out=base["out"] + (PRINT_ACROSS,)))
        rest = [l for l in base["layers"] if l[0] != "push"]
        add(said("(d) the big push: none"), change(layers=rest))
        for s in SF.STANDINGS:
            for t in SF.TENTHS:
                add(said("(d) the big push: a standing and a tenth"), change(layers=rest + [("push", "line60", s, t)]))
        for l in base["layers"]:
            add(said("(e) a layer taken out"), change(layers=[m for m in base["layers"] if m != l]))
        if ten:
            add(said("(e) the count taken out"), change(count=None, out=tuple(p for p in base["out"] if p != TURNING)))
        for l in (("dipole",), FRESH, ("brought", "line60", LEAVING)):
            add(said("(e) one of his other layers added"), change(layers=list(base["layers"]) + [l]))
        tables = D.tables_of(base["starts"])
        off = D.offered(base["starts"], bool(ten))
        for member in sorted(D.members):
            if tables <= D.members[member]["tables"]:
                for group in sorted(set(D.members[member]["group"][off].tolist())):
                    add(said("(f) one member added as a layer"), change(layers=list(base["layers"]) + [("member", member, group)]))
        for line in SF.LINES:
            for s in SF.STANDINGS:
                for t in SF.TENTHS:
                    for word in (WITH, AGAINST, NONE_YET):
                        add(said("(f) a named reading added as a layer"), change(layers=list(base["layers"]) + [("last flip at or above", line, s, t, word)]))
        add(said("(g) the rule of the run 'prove'"), change(prove=True))
        if any(l[0] == "push" for l in base["layers"]):
            for t in SF.TENTHS:
                add(said("(h) the dial: the count and the big push moved together"),
                    change(count=("line60", f"{SF.MEAN}_at_0_{t}", HIS), layers=rest + [("push", "line60", SF.MEAN, t)]))
    return out


def beside(s: dict) -> list:
    """The two stacks that stand beside a stack, walked under its way out WITHOUT the count turning: no layer, and the trade
    day's own net way (known only afterwards: a yardstick). Under the count turning alone neither is made."""
    out = tuple(p for p in s["out"] if p != TURNING)
    if not out or why_not_said(s):
        return []
    prove = s["prove"] and any(p in TEN for p in out)
    return [("beside: no layer (a yardstick: what the starts and the way out give with nothing read)", spec(s["starts"], None, [], out, prove)),
            ("beside: the trade day's own net way (known only afterwards; a yardstick, no stack)", spec(s["starts"], None, [NET_WAY], out, prove))]


def gathered(laid: list) -> list:
    """Every stack once, in the order it was first laid, with every word it was laid as; then the stacks that stand beside."""
    order, found = [], {}

    def take(said, s):
        k = key_of(s)
        if k not in found:
            found[k] = dict(spec=s, laid_as=[])
            order.append(k)
        if said not in found[k]["laid_as"]:
            found[k]["laid_as"].append(said)

    for said, s in laid:
        take(said, s)
    for k in list(order):
        for said, b in beside(found[k]["spec"]):
            if key_of(b) != k:
                take(said, b)
    return [found[k] for k in order]


def from_file(path: Path) -> list:
    """LATER LAYS: stacks said in a file, each `{"why": ..., "starts": [...], "count": [line, form, reading] or null,
    "layers": [[...], ...], "out": [parts of the way out], "prove": false}`."""
    out = []
    for item in json.loads(Path(path).read_text()):
        s = spec(item["starts"], item.get("count"), [tuple(l) for l in item.get("layers", [])], item["out"], item.get("prove", False))
        checks.need(all(l != NET_WAY for l in s["layers"]), "the trade day's own net way is known only afterwards and is no layer of a stack")
        out.append((item["why"], s))
    return out


# ---------------------------------------------------------------- the run

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apart_counts(D: Day) -> dict:
    """What the receipt counts for the page's eighth note, section H: lines only, no result."""
    U, K, C = D.U, D.K, D.C
    by_kind = lambda mask: {k: int((mask & (U["kind"] == k)).sum()) for k in KIND_WORDS}
    why = K["T"]["no_way_out_read"]
    seen = K["T"]["seen_at_its_tick"] == "true"
    out = dict(a_start_under_a_way_out_with_one_of_the_ten=by_kind(~U["apart"] & U["there"]),
               a_start_under_a_way_out_with_none_of_the_ten=by_kind(~U["apart_free"] & U["there"]),
               starts_with_a_quote_missing_at_the_origin=by_kind(~U["apart_free"] & U["there"] & ~U["quoted"]),
               starts_whose_origin_line60_is_at_zero_or_empty=by_kind(~U["apart_free"] & U["there"] & ~np.isin(U["dipole"], (WITH, AGAINST))),
               calls_by_no_way_out_read={("the ways out are read" if w == E else w): int((why == w).sum()) for w in sorted(set(why.tolist()))},
               calls_seen_at_their_tick=int(seen.sum()), calls=int(K["N"]))
    coming = {}
    for reading in READINGS:
        over = came_over(U, K, C, *HIS_FORM, reading)[U["offset"][1]:]
        with_it = D.count(*HIS_FORM, reading)["with_it"][U["offset"][1]:]
        coming[reading] = {"coming-overs": int(over.sum()),
                           "a start under every way out": int((over & seen & (why == E)).sum()),
                           "a start only where none of the ten is in the way out (no low, or its level broke in its own event)": int((over & seen & np.isin(why, THE_BAILS_REASONS)).sum()),
                           "not seen at its tick: no start": int((over & ~seen).sum()),
                           "of the starts, undone by the origin (the count is no longer the call's there)": int((over & seen & np.isin(why, (E,) + THE_BAILS_REASONS) & ~with_it).sum())}
    out["the_coming_overs_of_the_architects_count"] = coming
    return out


def run(day: str, rows_folder: Path, fitting: Path, out: Path, name: str = "first-lays", stacks: Path = None) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    began = time.time()
    day = day.replace("-", "")
    PS.refuse_the_test_day(PS.parse_trade_day(day))
    rows_folder, fitting, out = Path(rows_folder), Path(fitting), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents], "the output folder is inside the daily files: give a folder outside them")
    out.mkdir(parents=True, exist_ok=True)
    D = Day(day, rows_folder, fitting)
    G = gathered(first_lays(D) if stacks is None else from_file(Path(stacks)))
    rows, parts, held, not_walked, lines, names = [], [], 0, [], 0, []

    def write_part():
        nonlocal parts, held
        if not parts:
            return
        T = {c: np.concatenate([p[c] for p in parts]) for c in parts[0]}
        part = f"research-fitting-walk-trades-{name}-{day}-part{len(names):02d}.parquet"
        pq.write_table(pa.table({c: pa.array(v) for c, v in T.items()}), out / part, compression="zstd")
        names.append(part)
        parts, held = [], 0

    for number, g in enumerate(G):
        s = g["spec"]
        base = dict(trade_day=day, stack=number, said=words_of(s) if not why_not_said(s) else json.dumps(key_of(s)), laid_as=" || ".join(g["laid_as"]), key=key_of(s),
                    starts=" + ".join(s["starts"]), count_line=s["count"][0] if s["count"] else E, count_form=s["count"][1] if s["count"] else E,
                    count_read_as=s["count"][2] if s["count"] else E)
        why = D.why_not(s)
        if why:
            not_walked.append(dict(stack=number, said=base["said"], laid_as=g["laid_as"], why=why))
            continue
        base.update(layers=layers_words(s), layers_beside_the_count=len(s["layers"]), way_out=way_out_words(s["out"]), prove=s["prove"],
                    a_yardstick=all(said.startswith("beside:") for said in g["laid_as"]), known_only_afterwards=NET_WAY in s["layers"])
        row, trades = D.line(s)
        rows.append({**base, **row})
        n = len(trades["key"])
        lines += n
        held += n
        parts.append(dict(stack=np.full(n, number, np.int32), n=np.arange(n, dtype=np.int32), **trades))
        if held >= PART_LINES:
            write_part()
    write_part()
    stacks_name = f"research-fitting-walk-stacks-{name}-{day}.parquet"
    pq.write_table(pa.Table.from_pylist(rows), out / stacks_name, compression="zstd")
    Q = D.Q
    receipt = dict(
        what="the bigger swings, the fitting: THE WALK of a trade day, one trade at a time: a line for every stack walked and a line for every trade it takes",
        how_it_is_read="a trade day's sum is a stack's record on that trade day: a fact laid beside the others, never a gate; no stack and no piece is ranked or named "
                       "over another; every piece keeps its own record (`alone_...`, and the placed counts of the fitting); a stack reached by changing an earlier one "
                       "after its sums were seen has been fitted to these trade days; all of it is provisional until paper trades",
        trade_day=day, name=name, page=PAGE, place=PLACE, provisional_and_gross=True,
        the_program=dict(file="root/fitting_walk.py", sha256=sha(Path(__file__))), the_counts_program=dict(file="root/fitting_counts.py", sha256=sha(Path(FC.__file__))),
        the_tables_read={k: dict(file=p.name, sha256=sha(p)) for k, p in D.files.items()}, stored_rows_read=int(len(Q["position"])), exchange_events_read=int(len(Q["end_rows"])),
        the_trade_days_last_event_end_with_both_quotes=dict(position_on_tape=int(Q["position"][Q["last"]]), best_bid_steps=float(Q["bid"][Q["last"]]), best_ask_steps=float(Q["ask"][Q["last"]])),
        the_trade_days_own_net_way=D.net,
        lines=dict(starts=D.S["N"], calls=D.K["N"]), counted_apart=apart_counts(D),
        the_two_readings_of_a_trade=dict(
            neither_is_named_its_result=True,
            own="`sum_own`, `own_steps`: the own-side quote at the close less the own-side quote at the origin (bid to bid for a buy, ask to ask for a sell), price steps, "
                "the trade's way counted up. It is not what a trade makes",
            across="`sum_across`, `across_steps`: the own-side quote at the close less the OTHER-side quote at the origin (`own` less `gap_steps`): what the trade would stand "
                   "at if both orders crossed at once. THAT CROSSING IS AN ASSUMPTION GREG'S RULE KEEPS OUT OF A RESEARCH FIGURE: it is written apart, for his choice, and no "
                   "claim and no next stack rests on it until he says. A trade day's sum in it is the sum in `own` less one gap for every trade",
            the_open_mark="a trade its way out never closes is marked at the trade day's last event's end that holds both quotes (`open_mark_own`, `open_mark_across`). EVERY "
                          "SUM IS WRITTEN TWICE: over the closed trades (`sum_own`, `sum_across`) and with that mark added (`..._with_the_open_mark`); the counts of above, "
                          "unchanged and below, the smallest, the largest and the falls are over the closed trades",
            no_quote="a line with no own-side or no other-side quote at its origin is not taken (`passing_with_a_quote_missing_at_the_origin`); a trade with no own-side quote "
                     "at its close has no result: counted in `closed_with_no_own_side_quote`, in no sum, and the walk goes on from its close"),
        the_counts_two_readings={OURS: "the count is with the trade where it stands above zero at the origin; it turns at the first call after the origin after which it is no "
                                       "longer above zero (the fitting's stored columns, made again here for every line of both tables)",
                                 HIS: "the architect's: the count's last side, a count back at zero keeping the side it had, is the trade's; it turns at the first call after "
                                      "the origin on which the count stands on the other side of zero"},
        a_way_out="the first of its parts (one of the ten; the count turning; the next flip at or above, against the trade; the print across the trade day's first print): the "
                  "one whose closing tick's exchange event ends first; where two fall in one exchange event the quote is the same and the trade is said to be closed by the "
                  "part that is not one of the ten",
        one_trade_at_a_time="the lines offered (the stack's starts that are a start under its way out), both ways together, in the order of their origins on the tape, then "
                            "starts before calls, then the line's number. A line is taken where it passes every layer, both quotes stand at its origin, a trade can be taken on "
                            "it (its way out does not close it at the origin, and under bq it has life at the quote) and its origin lies at or after the end of the exchange "
                            "event the trade taken before it closed in, and after that trade's own origin",
        a_start="under a way out that holds one of the ten: a line with a start (the join table's `no_start` empty; a call's `no_way_out_read` empty). Under a way out that holds "
                "none of the ten a call seen at its tick is a start also where it has no low or its level broke in its own event (the bail's reasons; there is no bail)",
        prove="the architect's rule of the run: after a trade closed by its one of the ten (and not by another part in the same exchange event), every line on that side is "
              "passed over until one whose other-side quote at its origin stands strictly beyond, the trade's way, the other-side quote at that trade's origin; a trade taken "
              "on the other side lifts it (`passed_over_by_prove`)",
        the_slid_walks=dict(how="the offered lines that are not slid away stand in the walk's order, n of them; for slide k = 1 ... 20 line i passes where line "
                                "i + (k times n over 21, rounded) passes, going round; walked the same way. `slid_sum_<figure>`, `slid_trades`: slide after slide (empty, and "
                                "-1 trades, where a slide was not made: `slides_made`); `slid_<figure>_above`, `_equal`, `_below`: how many slid sums stand above, at and below "
                                "the stack's own",
                            what_is_slid="`what_is_slid` on each line. Under a way out made with the count's turning the count's own layer is NOT slid",
                            what_it_holds="the lines, each line's own close and how many lines pass. NOT the share of buys and sells, the time of the trade day (the shift is "
                                          "in lines) nor how many trades are taken. Where the count is among the slid layers the true layer picks one side for a long stretch "
                                          "and the slid one lets buys and sells through mixed: a stack above its slid sums may be saying only 'one side at a time'",
                            not_a_verdict="the side beside the slid sums is not a verdict and names no cause; any reading that leans with the trade day's own way makes more "
                                          "on a trade day that went one way: the stack of the trade day's own net way stands beside for that"),
        alone="`alone_...`: every start alone: the lines that pass the layers and hold both quotes at the origin, with no line left out for another being open. The piece's "
              "own record on this page; NOT a trade day's profit (lines that close in one exchange event are one happening: `alone_distinct_closing_events`); its open lines, "
              "its lines closed at the origin and its lines with no own-side quote at the close are counted apart and are in no sum of it",
        the_fall="`fall_own`, `fall_across`: the deepest fall of the running sum from its own best so far (the best begins at zero), read at the closes in the order the "
                 "trades were taken; what a trade stood at while it was open is not in it",
        the_file_of_trades=dict(closed_by={str(i): said for i, said in enumerate(CLOSED_BY)}, kind={str(i): said for i, said in enumerate(KIND_WORDS)},
                                table={"0": "the join table's lines (`key` is `trade_line`)", "1": "the table of calls (`key` is `call_line`)"}, side="1 buying, -1 selling",
                                an_open_trade="`close_event_end_position_on_tape` is -1 and `own_steps`, `across_steps` are its mark", parts=names),
        members_known_at_the_origin={m: dict(laid_by=v["how"], on=sorted(("starts", "calls")[t] for t in v["tables"]), known=v["known"]) for m, v in sorted(D.members.items())},
        stacks_laid=len(G), stacks_walked=len(rows), not_walked=not_walked, lines_of_trades=lines,
        files={n: dict(sha256=sha(out / n), bytes=(out / n).stat().st_size) for n in [stacks_name] + names}, seconds=round(time.time() - began, 1))
    (out / f"FITTING-WALK-{name}-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, type=Path, help="the trade day's daily files")
    parser.add_argument("--fitting", type=Path, help="the folder that holds the fitting's two tables (default: the daily files' afterwards/swing-fitting)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", default="first-lays", help="the name of this lay in its files' names")
    parser.add_argument("--stacks", type=Path, help="a file of stacks to walk in place of the first lays")
    parser.add_argument("--count-only", action="store_true", help="say how many stacks would be walked and how many lines they are offered, and stop")
    a = parser.parse_args()
    fitting = a.fitting or a.rows / "afterwards" / "swing-fitting"
    if a.count_only:
        day = a.trade_day.replace("-", "")
        PS.refuse_the_test_day(PS.parse_trade_day(day))
        D = Day(day, a.rows, fitting)
        G = gathered(first_lays(D) if a.stacks is None else from_file(a.stacks))
        walked = [g["spec"] for g in G if not D.why_not(g["spec"])]
        offered = [len(D.offered(s["starts"], any(p in TEN for p in s["out"]))) for s in walked]
        groups = {m: len(set(v["group"].tolist()) - {NOT_HERE}) for m, v in D.members.items()}
        print(json.dumps(dict(trade_day=day, stacks_laid=len(G), cannot_be_walked=len(G) - len(walked), to_walk=len(walked), members_known_at_the_origin=len(D.members),
                              the_most_groups_a_member_has=max(groups.values()), lines_offered_summed_over_the_stacks=int(sum(offered)),
                              the_most_lines_one_stack_is_offered=int(max(offered)), a_start_at_most=int((~D.U["apart_free"] & D.U["there"]).sum()))))
        return
    checks.need(a.out is not None, "give --out")
    receipt = run(a.trade_day, a.rows, fitting, a.out, a.name, a.stacks)
    print(json.dumps({k: receipt[k] for k in ("trade_day", "name", "stacks_laid", "stacks_walked", "lines_of_trades", "seconds")}))


if __name__ == "__main__":
    main()
