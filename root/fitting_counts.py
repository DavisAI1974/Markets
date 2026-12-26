"""The bigger swings, the fitting: THE COUNTS (section 5 of the page), made from stored tables only.

RESEARCH, not a trading environment: every group here (a tenth, a third, a sign, a word) is made from a whole cell of a trade
day and is known only afterwards; nothing of it is handed to a decider. Gross: no fee, fill, slippage or other cost; no mid
price; each trade day, each way and each kind its own; nothing pooled, averaged or ranked; no group is a cut-off and none is
named over another. A count is a piece's RECORD, never a gate.

It reads, for one research trade day: the placed join table (afterwards/swing-trades/) and the two tables of the fitting
(root.swing_fitting: the calls, the new columns on every start). It holds NO reading of its own: every member is a column of
those tables, or a NAMED READING made from their columns (said where it is made).

IT WRITES
  research-fitting-groups-starts-<trade day>.parquet, research-fitting-groups-calls-<trade day>.parquet
      THE GROUPS, STORED, SO NOTHING IS LEFT OUT: for every line, its group in every member and every form: its word, its sign
      (a number that can stand on both sides of zero) or its third (one that cannot), and for every number its tenth. Any set of
      members is ONE grouping of these columns by `lay`, made the same way whenever a reading asks.
  research-fitting-counts-<table>-<trade day>-part<N>.parquet
      THE FIRST LAYS: (A) every member in every form ALONE, by its words or sign and by its tenth, with the spreads; (B) each
      stack's sets of two, by words, signs and thirds, a member with several forms in its forms that choose no size; (C) each
      stack's CLAIM SETS (the sets its claim on the page names), with the spreads. Under every way out; beside every count the
      same count SLID twenty times, and SLID A SECOND TIME AMONG THE LINES THAT CAN BE READ under the way out (its own columns),
      and a column that says where the side beside the slid counts says nothing (the way out depends on the member laid).
  research-fitting-sets-<table>-<trade day>.parquet
      THE PROFILE of EVERY set of two or more members of every stack, the whole stack with them: how many groups it makes in each
      cell and the lines of each group (no result in it). A set not laid at once is laid by `lay` when a reading asks and is
      written beside the first lays with its date, no lesser record.
  FITTING-COUNTS-<trade day>.json: the members with how each is laid, what is NOT laid and why, the stacks, the files.

A CELL: for the starts one trade day, one way, one kind; for the calls one trade day, one way, one line, the flips and the calls
that are not flips each their own. THE ORDER of a cell's lines: by origin, then line number (the calls: by hump).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from itertools import combinations
from pathlib import Path

import numpy as np

from . import checks
from . import leg_renders as LR
from . import look_ahead as LA
from . import price_swings as PS
from . import swing_fitting as SF
from . import swing_trades as STR

PLACE = SF.PLACE
PAGE = SF.PAGE + ", section 5"
SLIDES, OVER = 20, 21                                  # the page: slide k = 1 ... 20, line i beside line i + (k times n over 21, rounded)
EMPTY = "empty"
SIGN_WORDS = ("above zero", "zero", "below zero")
HOW = ("words", "sign", "third")                       # how a member is laid in a set; ALONE every number is laid by its tenth too
RESULTS = list(STR.RESULTS)                            # above, unchanged, below, open at the end of the trade day, no own-side quote
ABOVE, UNCHANGED, BELOW, OPEN, NO_QUOTE = range(5)
AT_ORIGIN, NO_LIFE, APART, NOT_WITH, BEFORE, NEVER = range(5, 11)
THEN = 11
CATS = RESULTS + [STR.AT_THE_ORIGIN, STR.NO_LIFE, "apart: no start (the calls: no way out read)",
                  "apart: the count is not with the trade at the origin", "apart: closed by the end of that tick's own exchange event",
                  "apart: that tick never came"] + list(SF.GOING_BACK_THEN)
NC = len(CATS)
CLOSED_LATER = (ABOVE, UNCHANGED, BELOW, NO_QUOTE)     # closed after the origin (with an own-side quote to read or without)
SPREADS = ("own", "other", "seconds", "ticks", "exchange_events", "prints")
SPREAD_SAID = dict(own="the own-side quote's change, price steps", other="the other-side quote's change, price steps",
                   seconds="seconds to the close", ticks="ticks to the close", exchange_events="exchange events to the close",
                   prints="prints to the close")
FROM_THE_ORIGIN = "the origin"
TURNING, THEN_WAY, BACK_IN_WAY = "the count turning", "what came after the first going back", "the way back in"      # what a way out is made of, beside the ten
UNREADABLE = (APART, NOT_WITH, BEFORE, NEVER)          # under a way out, the lines that cannot be read: no start, the count not with the trade, closed by then, never came
EARLY = {SF.AT_THE_CALL, SF.AT_THE_CALLS_TICK, SF.AT_THE_START, SF.AT_THE_ORIGIN_KNOWN, STR.AT_THE_START, STR.AT_THE_ORIGIN_KNOWN}
# A NUMBER THAT CAN STAND ON BOTH SIDES OF ZERO is laid by its sign in a set; the program `need`s that no other number does.
# The names below are PIECES of names, so a name that holds a piece and still cannot stand below zero is taken out first
# (`both_sides`): A STANDING (0 to 1: reviewer run 1058, M1) and, on the starts, three numbers that by what they are stand at or
# above zero on every line. (On a CALL the start print can stand below the call's bail level: there it stays by its sign.)
BOTH_SIDES = ("_with_less_against", "buying_less_selling", "_steps_from_the_bail_level", "steps_from_the_trade_days_first_print",
              "old_stretch_contracts_its_way", "old_stretch_print_steps_its_way", "value_at_the_beginning", "other_side_most_one_sided_value",
              "_quote_steps_from_the_origin", "_steps_from_bail_2", "_seconds_from_the_call", "_ticks_from_the_call",
              "steps_above_the_trade_days_low_so_far", "place_in_the_trade_days_range_so_far",      # a start print below every print before it stands below zero
              "share_of_the_way_up_still_held")                                                      # the print standing below the bail level at the going back
NEVER_BELOW_ZERO = dict(starts=("back_of_print_steps_from_bail_2",                           # bail 2 stands below the level, the back start above it
                                "first_going_back_highest_print_steps_from_the_bail_level",  # the highest print of a trade that began at or above its level
                                "start_steps_from_the_bail_level"),                          # a start stands at or above the level it is read from
                        calls=())
A_STANDING = ("_standing", "_standing_mean_of_the_four")
NOT_LAID_KEY = "a key, a place on the tape, a received time or the cell's own word: the clock and the steps columns hold when and where"
NOT_LAID_DOLLARS = "a price in dollars: its place is in the columns of price steps"
NOT_LAID_CAME = "what came (a way out's own column, or known only later than the origin): it is a result, or is laid where a stack names it"
NOT_LAID_LIST = "a list of keys"
DOLLARS = ("start_price", "bail_level_price", "origin_best_bid", "origin_best_ask", "low_price")
CELL_WORDS = ("trade_day", "kind", "direction", "line", "no_start", "no_way_out_read", "is_a_flip_of_the_cell")
LATER = {"line20_next_call_with_": "line20_next_call_with", "line60_next_call_with_": "line60_next_call_with", "first_going_back_": "first_going_back"}
BEFORE_THE_LEVEL = ("the call came before the level broke", "at one tick", "the level broke before it")
QUOTE_BAIL = ("no life at the quote", "closed at the first event's end after the origin", "later or never")
BACK_OF_NOT_CLOSED = "bail 2 of its low's start at the low had not closed by this origin"
STACK_NAMED = ("back_of_is", "back_in_is")               # S7 names them: known only afterwards (that bail 2 NEVER closed is known at the trade day's end), read from the origin
NO_SIZE = [SF.EVERY] + [f"{s}_weighted" for s in SF.STANDINGS]       # the count's forms that choose no size


# ---------------------------------------------------------------- reading the tables as columns

def columns_of(path: Path) -> tuple:
    """A stored table as columns: a number column as float64 (empty: nan), a column of words or of true and false as words
    (empty: 'empty'); the columns that hold lists are named apart. A column that is empty on every line of a trade day is
    stored with no type of its own (2023-10-03: the count turning at one tenth of one standing on the starts; 2023-10-17: at
    five): it is read as a number column that no line holds, so every line stands in its group 'empty'."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    table, out, lists = pq.read_table(path), {}, []
    for name in table.column_names:
        column = table.column(name)
        kind = column.type
        if pa.types.is_null(kind):
            out[name] = np.full(table.num_rows, np.nan)
        elif pa.types.is_integer(kind) or pa.types.is_floating(kind):
            out[name] = np.array(column.to_numpy(), dtype=np.float64)
        elif pa.types.is_boolean(kind):
            out[name] = np.array([EMPTY if v is None else "true" if v else "false" for v in column.to_pylist()], dtype=object)
        elif pa.types.is_string(kind):
            out[name] = np.array([EMPTY if v is None or v == "" else v for v in column.to_pylist()], dtype=object)
        else:
            lists.append(name)
    return out, lists


def is_number(values: np.ndarray) -> bool:
    return values.dtype == np.float64


def both_sides(name: str, table: str) -> bool:
    if name.endswith(A_STANDING) or name in NEVER_BELOW_ZERO[table]:
        return False
    return any(part in name for part in BOTH_SIDES)


def part_of(values: np.ndarray, parts: int) -> np.ndarray:
    """A LINE'S TENTH (parts 10) or THIRD (parts 3) among the lines that hold the number: `parts` times (the share that are
    smaller plus half the share that are equal), its whole part, at most parts - 1; -1 where the line holds none. Equal
    numbers are always in one group. In whole numbers, so no rounding of a share can move a line."""
    out = np.full(len(values), -1, np.int8)
    held = ~np.isnan(values)
    v = values[held]
    if len(v):
        order = np.sort(v)
        smaller = np.searchsorted(order, v, "left")
        equal = np.searchsorted(order, v, "right") - smaller
        out[held] = np.minimum((parts * (2 * smaller + equal)) // (2 * len(v)), parts - 1)
    return out


def sign_words(values: np.ndarray) -> np.ndarray:
    out = np.full(len(values), EMPTY, dtype=object)
    out[values > 0], out[values == 0], out[values < 0] = SIGN_WORDS
    return out


# ---------------------------------------------------------------- the two tables, their cells, their members

def starts_table(join_path: Path, starts_path: Path, calls: dict) -> dict:
    """The join table and the fitting's columns on every start, as one table by `trade_line`, with the named readings made
    from their columns."""
    T, lists = columns_of(join_path)
    more, more_lists = columns_of(starts_path)
    checks.need(np.array_equal(T["trade_line"], more["trade_line"]) and np.array_equal(T["trade_line"], np.arange(len(T["trade_line"]))),
                "the fitting's table of starts is not line for line the join table")
    clash = sorted(set(T) & set(more) - {"trade_day", "trade_line"})
    checks.need(not clash, f"columns of one name in the join table and the fitting's table: {clash}")
    T.update(more)
    N = len(T["trade_line"])
    known = {name: word for name, _, word in STR.COLUMNS}
    known.update(SF.START_KNOWN)
    apart = T["no_start"] != EMPTY
    with_word, against = STR.STANDS[1], STR.STANDS[-1]
    made = {}                                              # THE NAMED READINGS: name -> (values, what it is, known early or the later tick's name)
    for line in SF.LINES:
        last, stands = T[f"{line}_last_call_is"], T[f"{line}_last_call_still_stands"]
        four = np.full(N, "none yet", dtype=object)
        four[last == SF.WITH[-1]] = "against the trade"
        four[(last == SF.WITH[1]) & (stands == "true")] = "with the trade and still standing"
        four[(last == SF.WITH[1]) & (stands == "false")] = "with the trade and gone"
        made[f"{line}_last_call_in_four_words"] = (four, f"the last call of {line} at the origin, in four words (S2)", None)
        for s in SF.STANDINGS:                             # S8: the standing of the last call WITH the trade (empty where the last call is not with it)
            v = T[f"{line}_last_call_{SF.STANDING_COLUMN[s]}"].copy()
            v[last != SF.WITH[1]] = np.nan
            made[f"{line}_last_call_with_the_trade_{SF.STANDING_COLUMN[s]}"] = (v, f"the standing `{s}` of the last call of {line} where that call is with the trade (S8)", None)
        nxt = T[f"{line}_next_call_with_line"]
        there = np.where(np.isnan(nxt), "none by the trade day's end", "there").astype(object)
        made[f"{line}_next_call_with_is"] = (there, f"whether a next call of {line} to the trade's side, seen at its tick, came after the origin (S1)", f"{line}_next_call_with")
        tick = np.full(N, np.nan)
        tick[~np.isnan(nxt)] = calls["tick_position_on_tape"][nxt[~np.isnan(nxt)].astype(np.int64)]
        T[f"{line}_next_call_with_position_on_tape"] = tick
        b1 = T["b1_position_on_tape"]
        first = np.full(N, "neither came", dtype=object)
        first[~np.isnan(tick) & np.isnan(b1)] = "the call came, the level never broke"
        first[np.isnan(tick) & ~np.isnan(b1)] = "the level broke, no call came"
        both = ~np.isnan(tick) & ~np.isnan(b1)
        first[both & (tick < b1)] = "the call first"
        first[both & (tick > b1)] = "the level broke first"
        first[both & (tick == b1)] = "at one tick"
        first[apart] = EMPTY
        made[f"{line}_next_call_with_or_the_level_broke_first"] = (first, f"which came first, the next call of {line} or the print bail's closing tick (S1): KNOWN ONLY AFTERWARDS", None)
        before = np.full(N, EMPTY, dtype=object)             # M4 (reviewer run 1058): S1's group in words KNOWN AT THE CALL'S TICK: whether the level broke LATER is not in it
        before[~np.isnan(tick) & (np.isnan(b1) | (tick < b1))] = BEFORE_THE_LEVEL[0]
        before[both & (tick == b1)] = BEFORE_THE_LEVEL[1]
        before[both & (tick > b1)] = BEFORE_THE_LEVEL[2]
        before[apart] = EMPTY
        made[f"{line}_next_call_with_before_the_level_broke"] = (before, f"at the next call of {line} to the trade's side: whether the print bail had closed by then (S1; empty where no call came): "
                                                                 + "; ".join(repr(x) for x in BEFORE_THE_LEVEL), f"{line}_next_call_with")
    life = np.where(T["bq"] == STR.NO_LIFE, "no life at the quote", "life at the quote").astype(object)
    life[apart] = EMPTY
    made["life_at_the_quote"] = (life, "whether the own-side quote stood at or above the bail level at the origin (the quote bail's own word; S6)", None)
    events = T["bq_exchange_events_from_the_origin"]         # M5 (reviewer run 1058): the second half of S3's claim
    checks.need(not ((events < 1) & (T["bq"] != STR.NO_LIFE) & ~apart).any(), "a quote bail closed before the first event's end after the origin and is not 'no life'")
    quote_bail = np.where(T["bq"] == STR.NO_LIFE, QUOTE_BAIL[0], np.where(events == 1, QUOTE_BAIL[1], QUOTE_BAIL[2])).astype(object)
    quote_bail[apart] = EMPTY
    made["the_quote_bail_at_the_origin_or_the_first_event"] = (quote_bail, "the quote bail (bq) at the origin or the first event's end after it (S3): " + "; ".join(repr(x) for x in QUOTE_BAIL)
                                                               + ": KNOWN ONE EXCHANGE EVENT LATER than the origin", None)
    next_tick = np.where(T["x1_ticks_from_the_origin"] == 1, "true", "false").astype(object)
    next_tick[apart] = EMPTY
    made["the_exit_state_closed_at_the_next_tick"] = (next_tick, "true where the exit state (x1) closed at the first tick after the origin: KNOWN ONE TICK LATER, laid apart in S6", None)
    first_second = np.where(T["seconds_since_the_trade_day_opened"] < 1, "in the first second after 18:00", "after it").astype(object)
    made["the_first_second_after_the_open"] = (first_second, "Greg's choice 3: the lines whose origin lies in the first second after 18:00 are laid apart (S4)", None)
    of = T["back_of_at_the_low_trade_line"]                # S7: on a back line, what lay between bail 2 of its low's start at the low and this back start
    has = ~np.isnan(of)
    for tail in [f"{m}_after_bail_2" for m in SF.HOW_LONG] + ["print_steps_from_bail_2", "own_quote_steps_from_bail_2", "other_quote_steps_from_bail_2"]:
        v = np.full(N, np.nan)
        v[has] = T[f"back_in_{tail}"][of[has].astype(np.int64)]
        made[f"back_of_{tail}"] = (v, f"on a line of kind 'back': `back_in_{tail}` of the start at the low it is the way back in of (S7)", None)
    back_of = T["back_of_is"]                              # M4: S7's last two words joined: at the back start's origin nobody knows whether bail 2 will ever close
    at_the_origin = np.where(np.isin(back_of, SF.BACK_OF[2:4]), BACK_OF_NOT_CLOSED, back_of).astype(object)
    made["back_of_is_at_the_origin"] = (at_the_origin, "`back_of_is` in words known at the back start's origin (S7): 'it had not closed' and 'it never closed' are one word, "
                                        + repr(BACK_OF_NOT_CLOSED), None)
    afterwards = ("the_exit_state_closed_at_the_next_tick", "line20_next_call_with_or_the_level_broke_first", "line60_next_call_with_or_the_level_broke_first",
                  "the_quote_bail_at_the_origin_or_the_first_event")
    for name, (values, what, later) in made.items():
        checks.need(name not in T, f"a named reading takes a stored column's name: {name}")
        T[name] = values
        known[name] = SF.AFTERWARDS if name in afterwards else SF.AT_ITS_TICK if later else SF.AT_THE_ORIGIN_KNOWN
    T["_gap"] = T["origin_other_quote_steps_from_the_bail_level"] - T["origin_own_quote_steps_from_the_bail_level"]
    cell = np.array([f"{way} | {kind}" for way, kind in zip(T["direction"], T["kind"])], dtype=object)
    return dict(name="starts", T=T, N=N, known=known, lists=lists + more_lists, apart=apart, cell=cell, key="trade_line",
                order=np.lexsort((T["trade_line"], T["origin_position_on_tape"])), made={n: w for n, (_, w, _) in made.items()},
                later_of={n: l for n, (_, _, l) in made.items() if l})


def calls_table(calls_path: Path) -> dict:
    T, lists = columns_of(calls_path)
    N = len(T["call_line"])
    checks.need(np.array_equal(T["call_line"], np.arange(N)), "the table of calls is not numbered by its lines")
    known = dict(SF.CALL_KNOWN)
    sd = np.where(T["direction"] == "up", 1.0, -1.0)
    made = {}
    for form in SF.FORMS:                                  # the count of flips at the call, turned to the call's way
        T[f"count_with_less_against_{form}"] = sd * T[f"flips_buying_less_selling_{form}"]
        made[f"count_with_less_against_{form}"] = f"the count of flips of the call's own line at the call, form `{form}`, the call's way counted up"
        known[f"count_with_less_against_{form}"] = SF.AT_THE_CALL
    last = T["origin_last_call_line"]                      # THE COUNT AT THE ORIGIN: the count on the line the call's key names (reviewer run 1057, F1)
    there = ~np.isnan(last)
    at = last[there].astype(np.int64)
    for form in SF.FORMS:
        v = np.full(N, np.nan)
        v[there] = sd[there] * T[f"flips_buying_less_selling_{form}"][at]
        T[f"count_at_the_origin_with_less_against_{form}"] = v
        made[f"count_at_the_origin_with_less_against_{form}"] = (f"the count of flips of the call's own line AT THE CALL'S ORIGIN, form `{form}`, the call's way counted up: "
                                                                 "the count on the line `origin_last_call_line` names (the count turning is read from this one)")
        known[f"count_at_the_origin_with_less_against_{form}"] = SF.AT_THE_ORIGIN_KNOWN
    T["contract_figure_with_less_against"] = sd * T["steps_a_contract_moved_price_buying_less_selling"]
    made["contract_figure_with_less_against"] = "the contract figure at the call, the call's way counted up"
    known["contract_figure_with_less_against"] = SF.AT_THE_CALL
    T["_gap"] = T["origin_other_quote_steps_from_the_bail_level"] - T["origin_own_quote_steps_from_the_bail_level"]
    apart = T["no_way_out_read"] != EMPTY
    cell = np.array([f"{way} | {line} | {'a flip' if flip == 'true' else 'not a flip'}" for way, line, flip in zip(T["direction"], T["line"], T["is_a_flip"])], dtype=object)
    return dict(name="calls", T=T, N=N, known=known, lists=lists, apart=apart, cell=cell, key="call_line",
                order=np.lexsort((T["hump"], T["line"] == "line60")), made=made, later_of={})


def count_form(X: dict, name: str):
    """Where a member is a form of the count of flips AT THE ORIGIN: the prefix of its count-turning columns and the form. (On a
    call the count at its own place is another member: it is laid under the ten, and the count turning is read from the origin's.)"""
    for form in SF.FORMS:
        if X["name"] == "calls" and name == f"count_at_the_origin_with_less_against_{form}":
            return ("", form)
        for line in SF.LINES:
            if X["name"] == "starts" and name == f"origin_{line}_flips_with_less_against_{form}":
                return (f"{line}_", form)
    return None


def members_of(X: dict) -> tuple:
    """Every column and named reading of a table: laid (with how), or not laid with the reason. NOTHING IS LEFT OUT: what is not
    laid is named here with why, and the function lays it too when it is asked for."""
    T, known = X["T"], X["known"]
    laid, not_laid, below = {}, {name: NOT_LAID_LIST for name in X["lists"]}, []
    for name, values in T.items():
        if name.startswith("_"):
            continue
        later = next((tick for prefix, tick in LATER.items() if name.startswith(prefix)), None) or X["later_of"].get(name)
        a_key = (known.get(name) == SF.A_KEY or name in CELL_WORDS or name == X["key"] or (name == "is_a_flip" and X["name"] == "calls")
                 or name.endswith(("_position_on_tape", "_received_ns", "_line", "_print_number", "_trade_line", "hump")))
        if a_key and name != "why_no_low_line":
            not_laid[name] = NOT_LAID_KEY
        elif name in DOLLARS:
            not_laid[name] = NOT_LAID_DOLLARS
        elif name == "first_going_back_then":
            not_laid[name] = NOT_LAID_CAME
        elif known.get(name) in EARLY or (later and X["name"] == "starts") or name in X["made"] or (name in STACK_NAMED and X["name"] == "starts"):
            how = "words" if not is_number(values) else "sign" if both_sides(name, X["name"]) else "third"
            if how == "third" and (values < 0).any():
                below.append(name)
            laid[name] = dict(how=how, later=later if known.get(name) not in EARLY else None, known=known.get(name), count=count_form(X, name))
        else:
            not_laid[name] = NOT_LAID_CAME
    checks.need(not below, f"these numbers stand below zero on a line and are not named among the numbers of both sides: {below}")
    return laid, not_laid


def groups_of(X: dict, laid: dict) -> dict:
    """THE GROUPS: for every laid member, each line's word, sign or third (`group`) and, for a number, its tenth: made cell by
    cell (a third and a tenth are among the lines of the line's own cell that hold the number)."""
    T, N = X["T"], X["N"]
    cells = {}
    for word in sorted(set(X["cell"].tolist())):
        idx = X["order"][X["cell"][X["order"]] == word]
        cells[word] = idx
    X["cells"] = cells
    G = {}
    for name, m in laid.items():
        values = T[name]
        if m["how"] == "words":
            G[name] = dict(group=values, tenth=None)
            continue
        tenth = np.full(N, -1, np.int8)
        group = sign_words(values) if m["how"] == "sign" else np.full(N, EMPTY, dtype=object)
        for idx in cells.values():
            tenth[idx] = part_of(values[idx], 10)
            if m["how"] == "third":
                third = part_of(values[idx], 3)
                group[idx] = np.where(third < 0, EMPTY, np.char.add("third ", third.astype(str))).astype(object)
        G[name] = dict(group=group, tenth=tenth)
    return G


# ---------------------------------------------------------------- the ways out, as columns of what came

def by_change(own: np.ndarray) -> np.ndarray:
    cat = np.full(len(own), NO_QUOTE, np.int8)
    cat[own > 0], cat[own == 0], cat[own < 0] = ABOVE, UNCHANGED, BELOW
    return cat


def base_way(X: dict, x: str) -> dict:
    """One of the join table's ten ways out, as the table itself holds it: the result's group, with 'closed at the origin'
    and 'no life at the quote' apart (the join table's receipt counts them apart too), and the lines that are no start."""
    T = X["T"]
    word, result = T[x], T[f"{x}_result"]
    cat = np.full(X["N"], -1, np.int8)
    for i, said in enumerate(RESULTS):
        cat[result == said] = i
    cat[word == STR.AT_THE_ORIGIN], cat[word == STR.NO_LIFE], cat[X["apart"]] = AT_ORIGIN, NO_LIFE, APART
    checks.need((cat >= 0).all(), f"a line's result under `{x}` is none of the words")
    own = T[f"{x}_own_quote_steps_from_the_origin"]
    w = dict(name=x, made_of=(x,), read_from=FROM_THE_ORIGIN, cat=cat, pos=T[f"{x}_position_on_tape"], own=own, other=T[f"{x}_other_quote_steps_from_the_origin"],
             more=(cat == ABOVE) & (own > T["_gap"]))
    w.update({m: T[f"{x}_{m}_from_the_origin"] for m in SF.HOW_LONG})
    return w


def turning_way(X: dict, prefix: str, count: np.ndarray, form: str) -> dict:
    """THE COUNT TURNING in one form, alone: on the lines whose count in that form is with the trade at the origin (above zero),
    the own-side quote's change from the origin to the end of the turning tick's event; open where it never turned."""
    T = X["T"]
    name = f"{prefix}count_{form}_turned"
    pos, own = T[f"{name}_position_on_tape"], T[f"{name}_own_quote_steps_from_the_origin"]
    cat = by_change(own)
    cat[np.isnan(pos)] = OPEN
    cat[~(count > 0)] = NOT_WITH
    cat[X["apart"]] = APART
    w = dict(name=f"the count turning ({prefix}{form})", made_of=(TURNING,), read_from=FROM_THE_ORIGIN, cat=cat, pos=pos, own=own, other=T[f"{name}_other_quote_steps_from_the_origin"],
             more=(cat == ABOVE) & (own > T["_gap"]))
    w.update({m: T[f"{name}_{m}_from_the_origin"] for m in SF.HOW_LONG})
    return w


def first_of(X: dict, x: dict, c: dict) -> dict:
    """THE FIRST OF a way out and the count turning: the result at whichever closes first (at one tick: the way out's, which
    is the same quote); where neither closes, open."""
    x_closed, c_closed = np.isin(x["cat"], CLOSED_LATER), np.isin(c["cat"], CLOSED_LATER)
    use_x = x_closed & (~c_closed | (x["pos"] <= c["pos"]))
    use_c = c_closed & ~use_x
    w = dict(name=f"the first of {x['name']} and {c['name']}", made_of=x["made_of"] + c["made_of"], read_from=FROM_THE_ORIGIN)
    for f in ("pos", "own", "other") + tuple(SF.HOW_LONG):
        w[f] = np.where(use_x, x[f], np.where(use_c, c[f], np.nan))
    cat = by_change(w["own"])
    cat[~use_x & ~use_c] = OPEN
    for apart in (AT_ORIGIN, NO_LIFE):
        cat[x["cat"] == apart] = apart
    cat[c["cat"] == NOT_WITH] = NOT_WITH
    cat[X["apart"]] = APART
    w.update(cat=cat, more=(cat == ABOVE) & (w["own"] > X["T"]["_gap"]))
    for apart in (AT_ORIGIN, NO_LIFE):                     # a line closed at the origin closed there, whatever the count did
        w["pos"] = np.where(cat == apart, x["pos"], w["pos"])
    w["pos"] = np.where(np.isin(cat, (NOT_WITH, APART)), np.nan, w["pos"])     # a line counted apart has no closing tick under this way
    return w


def later_tick(X: dict, tick: str) -> dict:
    """A tick later than the origin that a member is known at: its place, and both quotes' change and how long from the origin
    to the end of ITS OWN exchange event."""
    T = X["T"]
    if tick == "first_going_back":
        d = dict(pos=T["first_going_back_position_on_tape"],
                 own=T["first_going_back_own_quote_steps_from_the_bail_level"] - T["origin_own_quote_steps_from_the_bail_level"],
                 other=T["first_going_back_other_quote_steps_from_the_bail_level"] - T["origin_other_quote_steps_from_the_bail_level"])
        d.update({m: T[f"first_going_back_{m}_from_the_origin"] for m in SF.HOW_LONG})
    else:
        d = dict(pos=T[f"{tick}_position_on_tape"], own=T[f"{tick}_own_quote_steps_from_the_origin"], other=T[f"{tick}_other_quote_steps_from_the_origin"])
        d.update({m: T[f"{tick}_{m}_after_the_origin"] for m in SF.HOW_LONG})
    d["name"] = tick
    return d


def later(X: dict, w: dict, t: dict) -> dict:
    """A way out READ FROM THE END OF A LATER TICK'S OWN EXCHANGE EVENT (M14): the close's change from the origin less that
    tick's change from the origin, both quotes; the lines CLOSED BY THE END OF THAT TICK'S OWN EXCHANGE EVENT are counted apart
    (the reading begins at that event's end: a line that closed after the tick but inside its event had closed before the reading
    began; reviewer run 1058, M2: by the count of exchange events, both counted from the origin's), and the lines on which that
    tick never came. 'Above by more than the gap' is said at the origin only and is not counted here."""
    out = dict(name=w["name"], made_of=w["made_of"], read_from=f"the end of the exchange event of `{t['name']}`", pos=w["pos"], own=w["own"] - t["own"], other=w["other"] - t["other"])
    out.update({m: w[m] - t[m] for m in SF.HOW_LONG})
    cat = by_change(out["own"])
    cat[w["cat"] == OPEN] = OPEN
    cat[np.isin(w["cat"], CLOSED_LATER) & (w["exchange_events"] <= t["exchange_events"])] = BEFORE
    cat[np.isnan(t["pos"])] = NEVER
    for apart in (AT_ORIGIN, NO_LIFE, NOT_WITH, APART):
        cat[w["cat"] == apart] = apart
    read = np.isin(cat, CLOSED_LATER)
    for f in ("own", "other") + tuple(SF.HOW_LONG):
        out[f] = np.where(read, out[f], np.nan)
    out.update(cat=cat, more=np.zeros(X["N"], bool))
    return out


def then_way(X: dict) -> dict:
    """WHAT CAME AFTER THE DIPOLE'S FIRST GOING BACK (S5): the table's own word, as a way of its own."""
    T, N = X["T"], X["N"]
    cat = np.full(N, NEVER, np.int8)
    for i, said in enumerate(SF.GOING_BACK_THEN):
        cat[T["first_going_back_then"] == said] = THEN + i
    cat[X["apart"]] = APART
    nan = np.full(N, np.nan)
    return dict(name="what came after the first going back", made_of=(THEN_WAY,), read_from="the first going back", cat=cat, pos=nan, own=nan, other=nan, more=np.zeros(N, bool),
                **{m: nan for m in SF.HOW_LONG})


def line_by_line(X: dict, a: dict, b: dict, name: str = None) -> dict:
    """LINE BY LINE: a way out's close against another's ON THE SAME LINE: the own-side quote's change under `a` less its change
    under `b` (above: `a` closed further above the origin than `b` did). Only where both closed with a quote; open where either
    never closed; a line that either way counts apart is apart here (closed at the origin, no life at the quote, the count not
    with the trade, no start). S8 (reviewer run 1057): x3p, x3q and x2 each less x1. S10 (reviewer run 1058, M3): the first of
    a way out and the count turning less the count turning alone; bail 2 with the way back in less the first of b2 and the
    count turning."""
    read = (ABOVE, UNCHANGED, BELOW)
    both = np.isin(a["cat"], read) & np.isin(b["cat"], read)
    own = np.where(both, a["own"] - b["own"], np.nan)
    cat = by_change(own)
    cat[(a["cat"] == OPEN) | (b["cat"] == OPEN)] = OPEN
    for apart in (AT_ORIGIN, NO_LIFE, NOT_WITH):
        cat[(a["cat"] == apart) | (b["cat"] == apart)] = apart
    cat[X["apart"]] = APART
    return dict(name=name or f"{a['name']}, less {b['name']}, line by line", made_of=a["made_of"] + b["made_of"], line_by_line=True, read_from=FROM_THE_ORIGIN, cat=cat, pos=a["pos"],
                own=own, other=np.where(both, a["other"] - b["other"], np.nan), more=np.zeros(X["N"], bool),
                **{m: np.where(both, a[m] - b[m], np.nan) for m in SF.HOW_LONG})


def against_x1(X: dict, base: dict, x: str) -> dict:
    """S8: a way out's close against the exit state's on the same line. A line whose guard (or whose exit state) never closed is
    'open' here, so the longest runs are in no comparison."""
    return line_by_line(X, base[x], base["x1"], name=f"{x} less x1, line by line")


def back_in_then_turning(X: dict, base: dict, c: dict, prefix: str, form: str) -> dict:
    """S10: BAIL 2, THE WAY BACK IN, THEN THE COUNT TURNING, on the starts whose way back in the table holds: closed by bail 2;
    where the back start's origin came after bail 2 and at or before the turning, in again at the back start's origin and held
    to the turning: the own-side quote's change over the two holdings together (bail 2's change, and the turning's change less
    the change up to the back start's origin). Where bail 2 never closed before the turning: the turning's own change. Each
    quote its own; no fill is assumed."""
    T, N = X["T"], X["N"]
    b2 = base["b2"]
    back = T["back_in_trade_line"]
    back_pos, has = np.full(N, np.nan), ~np.isnan(back)
    back_pos[has] = T["origin_position_on_tape"][back[has].astype(np.int64)]
    b2_first = np.isin(b2["cat"], CLOSED_LATER) & (~np.isin(c["cat"], CLOSED_LATER) | (b2["pos"] <= c["pos"]))
    turned = np.isin(c["cat"], CLOSED_LATER)
    again = b2_first & (T["back_in_is"] == SF.BACK_IN[0]) & turned & (back_pos <= c["pos"])
    again_open = b2_first & (T["back_in_is"] == SF.BACK_IN[0]) & ~turned
    up_to_back = b2["own"] + T["back_in_own_quote_steps_from_bail_2"]       # the own-side quote at the back start's origin, from this line's origin
    own = np.where(again, b2["own"] + c["own"] - up_to_back, np.where(b2_first, b2["own"], c["own"]))
    other = np.where(again, b2["other"] + c["other"] - (b2["other"] + T["back_in_other_quote_steps_from_bail_2"]), np.where(b2_first, b2["other"], c["other"]))
    cat = by_change(own)
    cat[again_open | (~b2_first & ~turned)] = OPEN
    cat[c["cat"] == NOT_WITH] = NOT_WITH
    cat[X["apart"]] = APART
    pos = np.where(again, c["pos"], np.where(b2_first, b2["pos"], c["pos"]))
    w = dict(name=f"bail 2, the way back in, then the count turning ({prefix}{form})", made_of=("b2", BACK_IN_WAY, TURNING), read_from=FROM_THE_ORIGIN, cat=cat, pos=pos, own=own, other=other,
             more=np.zeros(N, bool))
    w.update({m: np.where(again, c[m], np.where(b2_first, b2[m], c[m])) for m in SF.HOW_LONG})
    return w


# ---------------------------------------------------------------- the one function that lays a count

def codes_of(labels: list) -> tuple:
    """Several columns of group words on the same lines as ONE code a line, and the words of each code (in the order of the
    members' own words)."""
    combined, each = np.zeros(len(labels[0]), np.int64), []
    for column in labels:
        words, codes = np.unique(column.astype(str), return_inverse=True)
        combined = combined * len(words) + codes
        each.append(words.tolist())
    found, codes = np.unique(combined, return_inverse=True)
    said = []
    for value in found.tolist():
        word = []
        for words in reversed(each):
            value, i = divmod(value, len(words))
            word.append(words[i])
        said.append(tuple(reversed(word)))
    return codes.astype(np.int64), said


def shift_of(k: int, n: int) -> int:
    """Slide k of a cell of n lines: k times n over 21, rounded (a half goes up), going round."""
    return ((2 * k * n + OVER) // (2 * OVER)) % n if n else 0


def lay(idx: np.ndarray, codes: np.ndarray, groups: int, w: dict, spreads: bool, origin: np.ndarray) -> dict:
    """THE COUNT of one grouping of a cell's lines (`idx`, in the cell's order; `codes` their group) under one way out: the
    lines of each group by what came; of those above, how many by more than the gap at the origin; the distinct closing ticks;
    the unbroken runs of the cell's order the group's lines lie in; THE SAME COUNT SLID for k = 1 ... 20 (line i's group beside
    what came of line i + shift, going round; a slide whose shift is 0 would lay every line beside its own and is not made);
    THE SAME SLIDE MADE AMONG THE LINES THAT CAN BE READ under the way out only (reviewer run 1058, M6: the lines that are no
    start, whose count is not with the trade, that closed by the later tick's event's end or on which that tick never came are
    left out, and the slide goes round among the others in the cell's order; where every line can be read it is the first slide
    and is not made twice); and, where asked, THE SPREAD of both quotes' change and of how long ON THE LINES THAT CLOSED AFTER THE ORIGIN (a line closed
    at the origin, open, or counted apart is in no spread), at every tenth of the lines that hold it (the values themselves:
    the smallest, the value a tenth of the lines stand at or below, ..., the largest; never a mean)."""
    n = len(idx)
    cat = w["cat"][idx].astype(np.int64)
    out = dict(counts=np.bincount(codes * NC + cat, minlength=groups * NC).reshape(groups, NC), lines=np.bincount(codes, minlength=groups),
               more=np.bincount(codes[w["more"][idx]], minlength=groups))
    pos = w["pos"][idx]
    ok = ~np.isnan(pos) & np.isin(cat, CLOSED_LATER + (AT_ORIGIN, NO_LIFE))     # A CLOSING TICK IS A LINE'S THAT CLOSED: a line open or counted apart has none
    pairs = np.unique(codes[ok] * (1 << 40) + pos[ok].astype(np.int64))
    out["closing_ticks"] = np.bincount(pairs >> 40, minlength=groups)
    at = origin[idx]                                        # several lines can stand at one origin (the kinds at one print; calls sharing a tick)
    ok = ~np.isnan(at)
    out["origins"] = np.bincount(np.unique(codes[ok] * (1 << 40) + at[ok].astype(np.int64)) >> 40, minlength=groups)
    first = np.ones(n, bool)
    first[1:] = codes[1:] != codes[:-1]
    out["runs"] = np.bincount(codes[first], minlength=groups)
    slid, made = np.zeros((groups, SLIDES, NC), np.int16), []
    for k in range(1, SLIDES + 1):
        s = shift_of(k, n)
        if s:
            made.append(k)
            slid[:, k - 1] = np.bincount(codes * NC + np.roll(cat, -s), minlength=groups * NC).reshape(groups, NC)
    out.update(slid=slid, slides_made=made)
    readable = ~np.isin(cat, UNREADABLE)
    m = int(readable.sum())
    out["readable"] = m
    if m < n:
        sub_codes, sub_cat = codes[readable], cat[readable]
        slid_2, made_2 = np.zeros((groups, SLIDES, NC), np.int16), []
        for k in range(1, SLIDES + 1):
            s = shift_of(k, m)
            if s:
                made_2.append(k)
                slid_2[:, k - 1] = np.bincount(sub_codes * NC + np.roll(sub_cat, -s), minlength=groups * NC).reshape(groups, NC)
        out.update(slid_readable=slid_2, slides_made_readable=made_2)
    if spreads:
        tenths, closed = np.arange(11), np.isin(cat, CLOSED_LATER)
        for q in SPREADS:
            v = np.where(closed, w[q][idx], np.nan)
            held = np.flatnonzero(~np.isnan(v))
            held = held[np.argsort(v[held], kind="stable")]
            c = codes[held]
            by = np.argsort(c, kind="stable")              # each group's values together, still in rising order
            c, v = c[by], v[held][by]
            start = np.searchsorted(c, np.arange(groups), "left")
            m = np.searchsorted(c, np.arange(groups), "right") - start
            points = np.full((groups, 11), np.nan)
            has = m > 0
            at = np.maximum((np.outer(m[has], tenths) + 9) // 10 - 1, 0)       # the value that tenth of the group's lines stand at or below
            points[has] = v[start[has][:, None] + at]
            out[f"spread_{q}"], out[f"spread_{q}_lines"] = points, m
    return out


def side(count: int, slid: np.ndarray, made: list) -> str:
    """A count said by its side beside its slid counts: NOT A VERDICT, AND IT NAMES NO CAUSE."""
    if not made:
        return "no slide made"
    values = slid[[k - 1 for k in made]]
    return "above every slid count" if count > values.max() else "below every slid count" if count < values.min() else "inside the slid counts"


# ---------------------------------------------------------------- the stacks: their people, their members, their claim sets

def stacks_of(X: dict, laid: dict) -> list:
    """THE STACKS of the page, each with the lines it is laid on, its members (a member is a list of its FORMS; `no_size` the forms
    that choose no size) and THE SETS ITS CLAIM NAMES (laid at once with the spreads). A member tied to another (how long a
    reading had stood) is laid only with its own reading."""
    T, N = X["T"], X["N"]
    everyone = np.ones(N, bool)
    one = lambda name: dict(forms=[name], no_size=[name])
    S = []
    if X["name"] == "calls":
        standings = dict(forms=[SF.STANDING_COLUMN[s] for s in SF.STANDINGS], no_size=[SF.STANDING_COLUMN[s] for s in SF.STANDINGS])
        count = dict(forms=[f"count_at_the_origin_with_less_against_{f}" for f in SF.FORMS], no_size=[f"count_at_the_origin_with_less_against_{f}" for f in NO_SIZE])
        readings = dict(forms=[f"origin_{name}" for name in LA.READINGS], no_size=[f"origin_{name}" for name in LA.READINGS])      # EACH reading: one member, twelve forms
        tied = [dict(forms=[f"origin_{name}"], no_size=[], tied=[f"origin_{name}_{m}" for m in ("seconds", "exchange_events", "prints")]) for name in LA.READINGS]
        S.append(dict(name="THE FLIP ALONE", on="every call of the cell (the flips and the calls that are not flips are cells of their own)", people=everyone,
                      members=[standings, one("began_by"), count, readings, one("starts_standing_at_the_call")], only_tied=tied,
                      claim=[[(s, "tenth")] for s in standings["forms"]] + [[("began_by", "words"), (s, "tenth")] for s in standings["forms"]]
                            + [[("origin_size_at_the_best_quote", "words"), ("origin_size_of_the_best_2_levels", "words"), ("origin_size_of_the_best_3_levels", "words")],
                               [("origin_line_20s_turn", "words"), ("origin_line_60s_turn", "words")]],       # S3's sets, "and on the calls"
                      compare=[]))
        return S
    kinds = T["kind"]
    waits = np.isin(kinds, [STR.KINDS[k] for k in ("above", "higher_under_the_low", "higher_under_the_higher_low", "back")])
    after = T["the_first_second_after_the_open"] == "after it"
    for line in ("line60",):
        st_next = [f"{line}_next_call_with_{SF.STANDING_COLUMN[s]}" for s in SF.STANDINGS]
        st_last = [f"{line}_last_call_{SF.STANDING_COLUMN[s]}" for s in SF.STANDINGS]
        st_with = [f"{line}_last_call_with_the_trade_{SF.STANDING_COLUMN[s]}" for s in SF.STANDINGS]
        count = dict(forms=[f"origin_{line}_flips_with_less_against_{f}" for f in SF.FORMS], no_size=[f"origin_{line}_flips_with_less_against_{f}" for f in NO_SIZE])
        ago = dict(forms=[f"{line}_last_call_{m}_before_the_origin" for m in SF.HOW_LONG], no_size=[f"{line}_last_call_seconds_before_the_origin"])
        four = f"{line}_last_call_in_four_words"
        S.append(dict(name="S1", on="the starts whose dipole is not with the trade at the origin", people=T["origin_line60"] != STR.STANDS[1],
                      members=[one(f"{line}_next_call_with_is"), one(f"{line}_next_call_with_or_the_level_broke_first"), one(f"{line}_next_call_with_before_the_level_broke"),
                               one(f"{line}_next_call_with_began_by"), one(f"{line}_next_call_with_is_a_flip"), dict(forms=st_next, no_size=st_next)],
                      claim=[[(f"{line}_next_call_with_or_the_level_broke_first", "words"), (s, "tenth")] for s in st_next]
                            + [[(f"{line}_next_call_with_before_the_level_broke", "words")]]
                            + [[(f"{line}_next_call_with_before_the_level_broke", "words"), (s, "tenth")] for s in st_next], compare=[]))
        S.append(dict(name="S2", on="the starts of the kinds above, higher (both) and back", people=waits,
                      members=[one(four), dict(forms=st_last, no_size=st_last), one(f"{line}_last_call_began_by"), one(f"{line}_last_call_is_a_flip"),
                               one(f"{line}_last_call_low_steps_from_the_bail_level"), ago],
                      claim=[[(four, "words")]] + [[(four, "words"), (f"{line}_last_call_low_steps_from_the_bail_level", "sign"), (s, "tenth")] for s in st_last], compare=[]))
        S.append(dict(name="S4", on="every start whose origin lies after the first second after 18:00", people=after,
                      members=[count, one(f"origin_{line}_first_flip_is"), one("later_extreme_so_far"), one("start_place_in_the_trade_days_range_so_far"),
                               one("start_steps_from_the_trade_days_first_print"), one("origin_flow_300s_side"),
                               one(f"origin_{line}_steps_a_contract_moved_price_with_less_against"), one("start_earlier_lows_unbroken"), one("start_earlier_highs_unbroken")],
                      claim=[], compare=[]))
        S.append(dict(name="S4, the first second after 18:00, apart", on="the starts whose origin lies in the first second after 18:00 (Greg's choice 3)", people=~after,
                      members=[dict(forms=[f"origin_{line}_flips_with_less_against_{SF.EVERY}"], no_size=[f"origin_{line}_flips_with_less_against_{SF.EVERY}"]),
                               one("origin_size_at_the_best_quote")],
                      claim=[[("origin_size_at_the_best_quote", "words")]], compare=[]))
        S.append(dict(name="S7", on="the lines of kind 'back', each once", people=kinds == STR.KINDS["back"],
                      members=[one("back_of_is"), one("back_of_is_at_the_origin"), one(four), dict(forms=st_last, no_size=st_last), count, one("back_of_print_steps_from_bail_2"),
                               dict(forms=[f"back_of_{m}_after_bail_2" for m in SF.HOW_LONG], no_size=["back_of_seconds_after_bail_2"])],
                      claim=[[("back_of_is", "words")], [("back_of_is", "words"), (four, "words")],
                             [("back_of_is_at_the_origin", "words")], [("back_of_is_at_the_origin", "words"), (four, "words")]], compare=[]))
        S.append(dict(name="S8", on="every start", people=everyone,
                      members=[dict(forms=st_with, no_size=st_with), one("origin_line60"), dict(forms=st_next, no_size=st_next)],
                      claim=[[(s, "tenth")] for s in st_with] + [[(s, "tenth")] for s in st_next], compare=["x3p", "x3q", "x2"]))
    readings = [dict(forms=[f"origin_{name}"], no_size=[f"origin_{name}"], tied=[f"origin_{name}_{m}" for m in ("seconds", "exchange_events", "prints")]) for name in LA.READINGS]
    S.append(dict(name="S3", on="every start", people=everyone, members=readings,
                  claim=[[("origin_size_at_the_best_quote", "words"), ("life_at_the_quote", "words")],
                         [("origin_size_at_the_best_quote", "words"), ("the_quote_bail_at_the_origin_or_the_first_event", "words")],
                         [("origin_size_at_the_best_quote", "words"), ("origin_size_of_the_best_2_levels", "words"), ("origin_size_of_the_best_3_levels", "words")],
                         [("origin_line_20s_turn", "words"), ("origin_line_60s_turn", "words")]], compare=[]))
    S.append(dict(name="S5", on="every start (a start with no first going back stands in the group 'empty')", people=everyone,
                  members=[one("first_going_back_hold_state"), one("first_going_back_print_steps_from_the_bail_level"),
                           one("first_going_back_share_of_the_way_up_still_held"), one("first_going_back_line20")],
                  claim=[[("first_going_back_hold_state", "words")], [("first_going_back_share_of_the_way_up_still_held", "tenth"), ("first_going_back_hold_state", "words")],
                         [("first_going_back_print_steps_from_the_bail_level", "tenth")]], compare=[], then=True))
    S.append(dict(name="S6", on="every start", people=everyone,
                  members=[one("origin_line20"), one("origin_line60"), one("origin_hold_state"), one("life_at_the_quote"), one("the_exit_state_closed_at_the_next_tick")],
                  claim=[[("life_at_the_quote", "words"), ("the_exit_state_closed_at_the_next_tick", "words")],
                         [("origin_line20", "words"), ("origin_line60", "words"), ("origin_hold_state", "words"), ("life_at_the_quote", "words")]], compare=[]))
    for s in S:
        for name in [n for m in s["members"] + s.get("only_tied", []) for n in m["forms"] + m.get("tied", [])] + [n for c in s["claim"] for n, _ in c]:
            checks.need(name in laid, f"stack {s['name']} names `{name}`, which is not a laid member")
        for c in s["claim"]:
            for name, by in c:
                checks.need(by == "tenth" and laid[name]["how"] != "words" or by == laid[name]["how"], f"stack {s['name']}: `{name}` cannot be laid by {by}")
    return S


# ---------------------------------------------------------------- the first lays, written cell by cell

FIELDS = (["trade_day", "table", "cell", "lay", "on", "members", "by", "group", "way_out", "read_from", "lines", "lines_of_the_cell_laid"]
          + [f"n_{i:02d}" for i in range(NC)] + ["above_by_more_than_the_gap", "distinct_closing_ticks", "distinct_origins", "runs", "slides_made", "slid"]
          + [f"side_{RESULTS[i]}" for i in (ABOVE, UNCHANGED, BELOW)]
          + ["the_way_out_depends_on_the_member_laid", "lines_of_the_lay_that_can_be_read", "slides_made_among_the_readable", "slid_among_the_readable"]
          + [f"side_among_the_readable_{RESULTS[i]}" for i in (ABOVE, UNCHANGED, BELOW)]
          + [x for q in SPREADS for x in (f"spread_{q}", f"spread_{q}_lines")])


class Rows:
    """The rows of the first lays of one table, written a cell at a time into parts no larger than about 45 MB."""

    def __init__(self, out: Path, table: str, day: str):
        self.out, self.table, self.day = out, table, day
        self.buffer = {name: [] for name in FIELDS}
        self.part, self.files, self.rows, self.writer = 0, [], 0, None

    def add(self, cell: str, name: str, on: str, members: list, by: list, words: list, w: dict, c: dict, laid_lines: int, depends: str):
        b, groups = self.buffer, len(words)
        text = lambda v: [v] * groups
        b["trade_day"] += text(self.day); b["table"] += text(self.table); b["cell"] += text(cell); b["lay"] += text(name); b["on"] += text(on)
        b["members"] += text(" & ".join(members)); b["by"] += text(" & ".join(by)); b["group"] += [" & ".join(str(x) for x in word) for word in words]
        b["way_out"] += text(w["name"]); b["read_from"] += text(w["read_from"]); b["lines_of_the_cell_laid"] += text(laid_lines)
        b["lines"].append(c["lines"])
        for i in range(NC):
            b[f"n_{i:02d}"].append(c["counts"][:, i])
        b["above_by_more_than_the_gap"].append(c["more"]); b["distinct_closing_ticks"].append(c["closing_ticks"]); b["distinct_origins"].append(c["origins"]); b["runs"].append(c["runs"])
        b["slides_made"] += text(len(c["slides_made"]))
        b["slid"].append(c["slid"].reshape(groups, SLIDES * NC))
        for i in (ABOVE, UNCHANGED, BELOW):
            b[f"side_{RESULTS[i]}"] += [side(int(c["counts"][g, i]), c["slid"][g, :, i], c["slides_made"]) for g in range(groups)]
        second = "slid_readable" in c                      # made only where a line of the lay cannot be read under the way out; else it IS the first slide (stored empty)
        slid_2, made_2 = (c["slid_readable"], c["slides_made_readable"]) if second else (c["slid"], c["slides_made"])
        b["the_way_out_depends_on_the_member_laid"] += text(depends); b["lines_of_the_lay_that_can_be_read"] += text(c["readable"])
        b["slides_made_among_the_readable"] += text(len(made_2))
        b["slid_among_the_readable"].append((slid_2.reshape(groups, SLIDES * NC) if second else np.zeros((groups, SLIDES * NC), np.int16), np.full(groups, not second)))
        for i in (ABOVE, UNCHANGED, BELOW):
            b[f"side_among_the_readable_{RESULTS[i]}"] += [side(int(c["counts"][g, i]), slid_2[g, :, i], made_2) for g in range(groups)]
        for q in SPREADS:
            if f"spread_{q}" in c:
                b[f"spread_{q}"].append(c[f"spread_{q}"]); b[f"spread_{q}_lines"].append(c[f"spread_{q}_lines"])
            else:
                b[f"spread_{q}"].append(np.full((groups, 11), np.nan)); b[f"spread_{q}_lines"].append(np.full(groups, -1))
        self.rows += groups

    def flush(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        b = self.buffer
        if not b["trade_day"]:
            return
        arrays = {}
        for name in FIELDS:
            v = b[name]
            if name == "slid":
                flat = np.concatenate(v).astype(np.int16)
                arrays[name] = pa.FixedSizeListArray.from_arrays(pa.array(flat.reshape(-1)), SLIDES * NC)
            elif name == "slid_among_the_readable":        # empty where every line of the lay can be read: the second slide is then the first
                flat, empty = np.concatenate([x for x, _ in v]).astype(np.int16), np.concatenate([e for _, e in v])
                arrays[name] = pa.FixedSizeListArray.from_arrays(pa.array(flat.reshape(-1)), SLIDES * NC, mask=pa.array(empty))
            elif name.startswith("spread_") and not name.endswith("_lines"):
                arrays[name] = pa.FixedSizeListArray.from_arrays(pa.array(np.concatenate(v).reshape(-1)), 11)
            elif isinstance(v[0], np.ndarray):
                arrays[name] = pa.array(np.concatenate(v).astype(np.int32))
            elif isinstance(v[0], str):
                arrays[name] = pa.array(v).dictionary_encode()
            else:
                arrays[name] = pa.array(v, pa.int32())
        table = pa.table(arrays)
        if self.writer is None or self.size > 45_000_000:
            self.close()
            self.part += 1
            path = self.out / f"research-fitting-counts-{self.table}-{self.day}-part{self.part:02d}.parquet"
            self.writer, self.size = pq.ParquetWriter(path, table.schema, compression="zstd"), 0
            self.files.append(path)
        self.writer.write_table(table)
        self.size = self.files[-1].stat().st_size if self.files[-1].exists() else 0
        self.buffer = {name: [] for name in FIELDS}

    def close(self):
        if self.writer is not None:
            self.writer.close()
            self.writer = None


def label(G: dict, name: str, by: str, idx: np.ndarray) -> np.ndarray:
    if by == "tenth":
        t = G[name]["tenth"][idx]
        return np.where(t < 0, EMPTY, np.char.add("tenth ", t.astype(str))).astype(object)
    return G[name]["group"][idx]


DEPENDS = {1: "1: a form of the count under a way out made with its own turning",
           2: "2: a member known at a later tick, read from that tick",
           3: "3: a member of the first going back under what came after it",
           4: "4: a member made from the way out's own columns",
           5: "5: a next call read from the origin (weaker: a trade that lives long has more time for the call to come)"}
MADE_FROM = (("life_at_the_quote", "bq"), ("the_quote_bail_at_the_origin_or_the_first_event", "bq"), ("the_exit_state_closed_at_the_next_tick", "x1"),
             ("_next_call_with_or_the_level_broke_first", "b1"), ("_next_call_with_before_the_level_broke", "b1"), ("back_in_is", "b2"))


def depends(laid: dict, names: list, w: dict) -> str:
    """WHERE THE SIDE BESIDE THE SLID COUNTS SAYS NOTHING AND IS NOT READ (reviewer run 1058, M6): the way out itself depends on
    a member laid, so a group stands apart from its slid counts whatever the market did. The cases, each by its number; empty
    where none holds. (A sixth holds a little everywhere and is said in the receipt: a member is empty on a line that is no
    start.) The second slide, among the lines that can be read, is fair for cases 2 and 3 and for a tenth of the count in case 1;
    for the count's sign in case 1 and for case 4 no slide is: there the same line under two ways out, and the other ways out."""
    found = set()
    for name in names:
        if laid[name]["count"] and TURNING in w["made_of"]:
            found.add(1)
        tick = laid[name]["later"]
        if tick and w["read_from"] != FROM_THE_ORIGIN and f"`{tick}`" in w["read_from"]:
            found.add(2)
        if tick == "first_going_back" and THEN_WAY in w["made_of"]:
            found.add(3)
        if any(name.endswith(tail) and x in w["made_of"] for tail, x in MADE_FROM):
            found.add(4)
        if tick and tick.endswith("_next_call_with") and w["read_from"] == FROM_THE_ORIGIN:
            found.add(5)
    return "; ".join(DEPENDS[i] for i in sorted(found))


def ways_for(X: dict, W: dict, laid: dict, names: list) -> list:
    """The ways out a set of members is laid under: the ten; where a member is a form of the count, the count turning in that
    form alone, the first of each of the ten and it, and (the starts) bail 2, the way back in, then the turning, and LINE BY
    LINE each first less the turning alone and the way back in less the first of b2 and the turning; and where a member is
    known only at a later tick, every one of those read from that tick's event's end, beside the reading from the origin."""
    ways = [W["base"][x] for x in STR.OUT_NAMES]
    for name in names:
        if laid[name]["count"]:
            prefix, form = laid[name]["count"]
            key = (prefix, form)
            if key not in W["turning"]:
                c = turning_way(X, prefix, X["T"][name], form)
                firsts = {x: first_of(X, W["base"][x], c) for x in STR.OUT_NAMES}
                extra = [c] + list(firsts.values())
                if X["name"] == "starts":                  # S10's claim is LINE BY LINE (reviewer run 1058, M3): the same start under two ways out
                    back = back_in_then_turning(X, W["base"], c, prefix, form)
                    extra += [back] + [line_by_line(X, firsts[x], c) for x in STR.OUT_NAMES] + [line_by_line(X, back, firsts["b2"])]
                W["turning"][key] = extra
            ways = ways + W["turning"][key]
    ticks = sorted({laid[name]["later"] for name in names if laid[name]["later"]})
    for tick in ticks:
        if tick not in W["tick"]:
            W["tick"][tick] = later_tick(X, tick)
        ways = ways + [later(X, w, W["tick"][tick]) for w in ways if w["read_from"] == FROM_THE_ORIGIN and not w.get("line_by_line")]   # a difference of two ways out has no later reading
    return ways


def first_lays(X: dict, laid: dict, G: dict, stacks: list, out: Path, day: str) -> tuple:
    """A, B and C for every cell of one table, and the profile of every set of every stack."""
    W = dict(base={x: base_way(X, x) for x in STR.OUT_NAMES}, turning={}, tick={})
    rows, profile, counted = Rows(out, X["name"], day), [], dict(A=0, B=0, C=0)
    origin = X["T"]["origin_position_on_tape"]
    for cell, idx in X["cells"].items():
        for name, m in laid.items():                       # A: every member in every form alone, by its words or sign, and by its tenth
            ways = ways_for(X, W, laid, [name])
            for by in ([m["how"]] if m["how"] != "third" else []) + (["tenth"] if m["how"] != "words" else []):
                codes, words = codes_of([label(G, name, by, idx)])
                for w in ways:
                    rows.add(cell, "A", "every line of the cell", [name], [by], words, w, lay(idx, codes, len(words), w, True, origin), len(idx), depends(laid, [name], w))
                    counted["A"] += 1
        for s in stacks:
            mine = idx[s["people"][idx]]
            if not len(mine):
                continue
            pairs = []                                     # B: the sets of two, a member of several forms in its forms that choose no size
            for a, b in combinations(s["members"], 2):
                pairs += [(x, y) for x in a["no_size"] for y in b["no_size"]]
            for a in s["members"] + s.get("only_tied", []):
                pairs += [(x, y) for x in a["forms"] for y in a.get("tied", [])]
            for names in pairs:
                by = [laid[n]["how"] for n in names]
                codes, words = codes_of([label(G, n, h, mine) for n, h in zip(names, by)])
                for w in ways_for(X, W, laid, list(names)):
                    rows.add(cell, f"B, {s['name']}", s["on"], list(names), by, words, w, lay(mine, codes, len(words), w, False, origin), len(mine), depends(laid, names, w))
                    counted["B"] += 1
            for chosen in s["claim"]:                      # C: the sets the stack's claim names, each member laid as the claim reads it, with the spreads
                names, by = [n for n, _ in chosen], [h for _, h in chosen]
                codes, words = codes_of([label(G, n, h, mine) for n, h in zip(names, by)])
                ways = ways_for(X, W, laid, list(names)) + [against_x1(X, W["base"], x) for x in s["compare"]] + ([then_way(X)] if s.get("then") else [])
                for w in ways:
                    rows.add(cell, f"C, {s['name']}", s["on"], list(names), by, words, w, lay(mine, codes, len(words), w, True, origin), len(mine), depends(laid, names, w))
                    counted["C"] += 1
            members = s["members"]                         # THE PROFILE of every set of two or more, the whole stack with them, in the forms that choose no size
            for size in range(2, len(members) + 1):
                for chosen in combinations(range(len(members)), size):
                    forms = [[]]
                    for i in chosen:
                        forms = [f + [x] for f in forms for x in members[i]["no_size"]]
                    for names in forms:
                        codes, words = codes_of([label(G, n, laid[n]["how"], mine) for n in names])
                        sizes = np.sort(np.bincount(codes, minlength=len(words)))[::-1]
                        profile.append(dict(trade_day=day, table=X["name"], cell=cell, stack=s["name"], on=s["on"], members=" & ".join(names),
                                            how_many_members=size, lines=len(mine), groups=len(words), lines_of_each_group=sizes.astype(np.int32).tolist()))
        rows.flush()
    rows.close()
    return rows, profile, counted


# ---------------------------------------------------------------- writing

def write_groups(X: dict, laid: dict, G: dict, path: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    T = X["T"]
    arrays = {X["key"]: pa.array(T[X["key"]].astype(np.int64)), "cell": pa.array(X["cell"].tolist()).dictionary_encode()}
    for name in laid:
        arrays[f"{name}|group"] = pa.array(G[name]["group"].tolist(), pa.string()).dictionary_encode()
        if G[name]["tenth"] is not None:
            arrays[f"{name}|tenth"] = pa.array(G[name]["tenth"])
    pq.write_table(pa.table(arrays), path, compression="zstd")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def net_way(rows_folder: Path, day: str) -> dict:
    """THE TRADE DAY'S OWN NET WAY (section 5 of the page: 'its last print against its first, read from the stored prints when
    the counts are made'). It enters no count and no group: it is written beside them, for the claims that name it."""
    path = Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet"
    prints = LR.table(path, ["position_on_tape", "price"])
    checks.need(len(prints["price"]) > 1 and all(b > a for a, b in zip(prints["position_on_tape"], prints["position_on_tape"][1:])), "the stored prints are not in tape order")
    first, last = prints["price"][0], prints["price"][-1]
    return dict(way="up" if last > first else "down" if last < first else "unchanged", the_first_print=first, the_last_print=last, prints=len(prints["price"]),
                read_from=dict(file=path.name, sha256=sha(path)), said="the last stored print of the trade day against its first; it is in no count and no group")


def run(day: str, rows_folder: Path, fitting: Path, out: Path) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    began = time.time()
    day = day.replace("-", "")
    PS.refuse_the_test_day(PS.parse_trade_day(day))
    out.mkdir(parents=True, exist_ok=True)
    read = dict(join=SF.placed(rows_folder, day)["join"], starts=fitting / f"research-fitting-starts-{day}.parquet", calls=fitting / f"research-fitting-calls-{day}.parquet")
    calls = calls_table(read["calls"])
    starts = starts_table(read["join"], read["starts"], calls["T"])
    receipt = dict(trade_day=day, page=PAGE, place=PLACE, provisional_and_gross=True, the_program=dict(file="root/fitting_counts.py", sha256=sha(Path(__file__))), research_only="every group is made from a whole cell and is known only afterwards",
                   the_tables_read={name: dict(file=path.name, sha256=sha(path)) for name, path in read.items()}, categories=CATS,
                   slides=dict(how_many=SLIDES, shift="slide k of a cell of n lines: k times n over 21, rounded, going round; a shift of 0 is not made",
                               slides_made="`slides_made` is how many of the twenty slides had a shift that is not 0. Where a lay holds fewer than 21 lines two slides can have ONE "
                                           "shift (11 lines give 10 different shifts): both are counted, so `slides_made` can be more than the different looks.",
                               among_the_readable="THE SECOND SLIDE (`slid_among_the_readable`, `slides_made_among_the_readable`, `side_among_the_readable_...`): the same slide made "
                                                  "among the lines of the lay that CAN BE READ under the row's way out (`lines_of_the_lay_that_can_be_read`): the lines that are no start, "
                                                  "whose count is not with the trade, that closed by the end of the later tick's own exchange event, or on which that tick never came, "
                                                  "are left out, and the slide goes round among the others in the cell's order. Where every line of the lay can be read it is the first "
                                                  "slide: `slid_among_the_readable` is then EMPTY and the other columns repeat the first slide's."),
                   where_the_side_says_nothing=dict(
                       rule="Beside a way out that itself depends on the member laid, the side beside the slid counts (`side_...`) says nothing and is not read (reviewer run 1058, M6).",
                       the_column="`the_way_out_depends_on_the_member_laid` names the cases that hold on a row, each by its number; empty where none of the five holds.",
                       cases={**{str(i): said for i, said in DEPENDS.items()},
                              "6": "6: a little, everywhere: a member is empty on a line that is no start (said here; no row is marked for it)"},
                       what_is_fair="For cases 2 and 3 and for a TENTH of the count in case 1: the second slide, among the lines that can be read. For the count's SIGN in case 1 no slide "
                                    "is fair (every readable line is in the group 'above zero'): read the same line under two ways out (the rows whose way out ends 'line by line') and the "
                                    "count's groups under the ten ways out. For case 4 none: read the member under the OTHER ways out."),
                   known_said="In `members_laid`, `known` is when the member's VALUE is known. Its third and its tenth are made from the whole cell of the trade day and are known only at the trade day's end.",
                   line_by_line="A row whose way out ends 'line by line' compares the SAME line under two ways out (the first less the second): only where both closed with a quote. A line that "
                                "either way out left open is 'open' there, so under S8 a line whose guard (or whose exit state) never closed is in no comparison: the longest runs are not in it.",
                   the_first_second="Greg's choice 3: the lines whose origin lies in the first second after 18:00 are laid apart in S4. IN A (every member alone, every line of the cell) those "
                                    "lines still stand among the other lines' groups, thirds and tenths: A leaves no line out.",
                   the_trade_days_own_net_way=net_way(rows_folder, day),
                   the_slid_column="`slid` holds, slide after slide (k = 1 ... 20), the lines of each category in the order of `categories`: 20 times %d numbers" % NC,
                   the_spread_columns={f"spread_{q}": SPREAD_SAID[q] + ": the smallest, the value each tenth of the lines stands at or below, the largest (lines that hold it: the `_lines` column; -1 where the lay carries no spread)" for q in SPREADS},
                   tables={}, files={})
    for X in (starts, calls):
        laid, not_laid = members_of(X)
        G = groups_of(X, laid)
        stacks = stacks_of(X, laid)
        groups_path = out / f"research-fitting-groups-{X['name']}-{day}.parquet"
        write_groups(X, laid, G, groups_path)
        rows, profile, counted = first_lays(X, laid, G, stacks, out, day)
        sets_path = out / f"research-fitting-sets-{X['name']}-{day}.parquet"
        pq.write_table(pa.Table.from_pylist(profile), sets_path, compression="zstd")
        for path in [groups_path, sets_path, *rows.files]:
            receipt["files"][path.name] = dict(sha256=sha(path), bytes=path.stat().st_size)
        receipt["tables"][X["name"]] = dict(
            lines=X["N"], cells={cell: len(idx) for cell, idx in X["cells"].items()},
            members_laid={name: dict(how=m["how"], alone_also_by_its_tenth=m["how"] != "words", known=m["known"], later_tick=m["later"],
                                     a_named_reading=X["made"].get(name)) for name, m in laid.items()},
            not_laid=not_laid, lays_counted=counted, rows_of_the_first_lays=rows.rows, sets_profiled=len(profile),
            stacks_read_from_A=([dict(name="S10", on="the starts whose count of flips of the 60-second line is with the trade at the origin, in each of the 51 forms",
                                      read_from="A: each form `origin_line60_flips_with_less_against_<form>` alone (the group 'above zero' is the starts with the count; by its tenth among the "
                                                "lines that hold it), in each cell (the kind), under: the count turning alone; each of the ten; the first of each of the ten and the count "
                                                "turning; bail 2, the way back in, then the count turning; and LINE BY LINE (the claim's own comparison): each first less the turning alone, and "
                                                "the way back in less the first of b2 and the turning. The count of the 20-second line is laid the same way.")]
                                if X["name"] == "starts" else []),
            stacks=[dict(name=s["name"], on=s["on"], members=[dict(forms=m["forms"], forms_that_choose_no_size=m["no_size"], tied=m.get("tied", [])) for m in s["members"]],
                         members_laid_only_with_their_tied=[dict(forms=m["forms"], tied=m["tied"]) for m in s.get("only_tied", [])],
                         claim_sets=[[dict(member=n, by=h) for n, h in chosen] for chosen in s["claim"]], line_by_line_against_x1=s["compare"],
                         also_under_what_came_after_the_first_going_back=bool(s.get("then"))) for s in stacks])
    receipt["seconds"] = round(time.time() - began, 1)
    (out / f"FITTING-COUNTS-{day}.json").write_text(json.dumps(receipt, indent=1))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, type=Path, help="the trade day's daily files")
    parser.add_argument("--fitting", required=True, type=Path, help="the folder that holds the fitting's two tables of the trade day")
    parser.add_argument("--out", required=True, type=Path)
    a = parser.parse_args()
    receipt = run(a.trade_day, a.rows, a.fitting, a.out)
    print(json.dumps({name: dict(lines=t["lines"], members_laid=len(t["members_laid"]), not_laid=len(t["not_laid"]), lays_counted=t["lays_counted"],
                                 rows_of_the_first_lays=t["rows_of_the_first_lays"], sets_profiled=t["sets_profiled"]) for name, t in receipt["tables"].items()}, indent=1))
    print("seconds", receipt["seconds"])


if __name__ == "__main__":
    main()
