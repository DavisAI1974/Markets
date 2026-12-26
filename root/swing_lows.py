"""THE BIGGER SWINGS, STEP 6, PART 1: EVERY LOW ON ITS OWN LINE, READ AT THE PRINT AND AT THE SETTLED QUOTE.

Greg's go (2026-12-26, forty-fourth session: "You have my go") for "one checked table, one line a low, with every
candidate's own line kept under it", made before any start piece or exit piece is registered. HOW IT IS READ (his
words): no right or wrong, only why and how; "We want explains it"; "Anything that goes further is better". So this
program COUNTS NOTHING AS RIGHT OR WRONG AND DRAWS NO LINE. Every start and every bail here is an OPTION with its
record, never a gate; a low that never gave a start says so on its own line.

A LOW is every "a new price" candidate of step 3's table (`root.swing_candidates`), line for line: a first print at a
price below the print before it (a candidate for a turn up). A candidate for a turn down is a HIGH, the same trade
turned over: for it "low", "below", "above", "higher", "bid" mean high, above, below, lower and ask. Every `steps`
column is in whole price steps FROM THE LOW, the trade's way counted up (below zero: beyond the low), so any reading
from one moment to another is one subtraction.

TWO READINGS OF PRICE, SIDE BY SIDE.
  FROM PRINT TO PRINT: the trade prints. A low prints at the bid and a rise prints at the ask, so a print can cross the
  quote without the quote moving.
  AT THE SETTLED QUOTE: the best bid and ask on THE LAST ROW OF AN EXCHANGE EVENT, the book after the whole event (the
  stored rows' `ends_exchange_event`). THE ROW OF A TRADE SHOWS THE BOOK BEFORE ITS EVENT'S TRADES TOOK FROM IT (a later
  trade of the same event still shows the book before the event), so the quote on a trade's own row is stale and the
  quote on a row between is neither the one before nor the one after; no reading "at the quote" here is made inside an
  event. THE OWN-SIDE QUOTE is
  the side a trade the low's way would be closed at by taking (the bid for a buy at a low, the ask for a sell at a
  high); THE OTHER-SIDE QUOTE is the side it would be opened at by taking. NO FILL IS ASSUMED: which side a trade is
  opened or closed at is not said here; both quotes are on every line.

THE LEVEL AT THE END OF THE LOW'S OWN EVENT (known at that event's last row): 'broke inside the event' (a print below
the low in the same event), 'still standing' (the own-side quote at or above the low), 'level gone' (the low printed at
or beyond the own-side quote, and the own-side quote stands below the low), 'no own-side level at the print' (the low
printed inside the gap or at the other-side quote, so its price was not an own-side level, and the own-side quote
stands below it), 'no own-side quote'. Beside it, what stood at the low's price on the own side: before the print,
what the event's trades printed there, at the event's end, and at the last event's end before the next print.

FOUR STARTS ON EVERY LOW, each with where it stood and what came (no fixed count of ticks, trades or seconds in any):
  at_the_low   the low's own print.
  above        the first print above the low, before the low broke.
  higher       a higher low: after a print above the low, price dipped below its highest print so far, the dip's
               lowest print stayed above the low, and price then printed above that highest print. The start is that
               print. Two bail levels, each an option: under the first low, and under the higher low.
  back         back over after a break: the low broke (a print below it), and price printed back at or above the low.
               The bail level is the deepest print of the stay below.
TWO BAILS FOR EACH START AND BAIL LEVEL, each an option:
  THE PRINT BAIL   the first print after the start below the bail level.
  THE QUOTE BAIL   the first event's end, from the start's settled moment on, where the own-side quote stands below
                   the bail level.
A PRICE WITH NO LEAN, to read beside (never a gate, never a test): from a start with `room` steps down to its bail, a
price that moves one step at a time, up and down alike, reaches k steps up before the bail on room in (room + k)
starts. Prints and quotes do not move one step at a time.

THE FAMILIES (so one moment is never counted as many): the low; THE LEVEL (the lows of one way at one price with no
print below it between them); THE FIRST BREAK (the lows of one level share it, and one print can be the first break of
several levels where price fell through them at once); the exchange event; and for every candidate of step 3's table
the low, the level and the first break it stands on (the second table). A START THAT WAITS CAN BE ONE PRINT FOR
SEVERAL LOWS: the receipt lays each start's record once for every low and once for every distinct start print and
bail level.

WHEN A COLUMN IS KNOWN is on every column of the receipt. The tables lie in `afterwards/` and are never handed to a
decider as they are. The dipole is the stored 60-second line and the exhaustion the stored 20-second line; no line is
made here. Each trade day its own, each way its own. Gross: no order, fill, fee or cost. Trade day 2023-10-18 is
refused before anything of it is read.

    python3 -m root.swing_lows <trade day> --rows <the trade day's daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from . import checks
from . import leg_renders as LR
from . import price_swings as PS
from . import swing_candidates as SC
from . import tape
from .price_swings import NS_PER_SECOND, parse_trade_day
from .swing_bails import _first
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-lows/"
WHY_PLACE = "how far price went from a low, and that a start was never given, are known only afterwards"
SOURCE = ("root.swing_lows over the stored tape trades, the stored rows' exchange events and best quotes, and the placed tables of "
          "step 3 (afterwards/swing-candidates/)")
STEP_UNIT = LR.PRICE_UNIT // PS.STEPS_PER_DOLLAR       # a price step in the stored rows' price unit
ROW_COLUMNS = ["position_on_tape", "received_time_ns", "exchange_event", "ends_exchange_event", "action", "price", "size",
               "best_bid", "best_ask", "best_bid_size", "best_bid_orders", "best_ask_size", "best_ask_orders"]
STEP_3_COLUMNS = ["candidate", "direction", "line", "hump", "began_received_ns", "began_by", "print_position_on_tape", "row_position_on_tape",
                  "low_price", "low_position_on_tape", "steps_from_the_low", "seconds_fell", "line20_stands", "line60_stands"]
LEVEL_WORDS = ("broke inside the event", "still standing", "level gone", "no own-side level at the print", "no own-side quote")
PRINT_STOOD = ("at the own-side quote", "beyond the own-side quote", "inside the gap", "at the other-side quote",
               "beyond the other-side quote", "a side of the book was empty")
READ_AT = (1, 2, 5, 10, 20)                            # GROUPED ONLY TO BE READ: every amount is in the table
STARTS = ("above", "higher", "back")
SETS = (("at_the_low", "at_the_low", "under the low"), ("above", "above", "under the low"),
        ("higher_under_the_low", "higher", "under the first low"), ("higher_under_the_higher_low", "higher", "under the higher low"),
        ("back", "back", "under the deepest print of the stay below the low"))
START_WORDS = dict(
    at_the_low="AT THE LOW: the low's own print",
    above="ABOVE: the first print above the low, before the low broke",
    higher="HIGHER: a higher low (a print above the low, a dip below the highest print so far whose lowest print stayed above the "
           "low, then a print above that highest print: the start is that print), before the low broke",
    back="BACK: back over after a break (the low broke, and price printed back at or above the low: the start is that print)")
NO_LOW = "price came up into the low the line came out of: no lower print made it, so no line of this table is its low"
NO_LOW_OPENING = "its low is the trade day's opening stay: no print stood before it, so no line of this table is its low"

AT_THE_ENTRY = "at the low's own tick: nothing of the tape later than the low's print is in it"
AT_THE_EVENT_END = "at the last row of the low's own exchange event: nothing of the tape later than that row is in it"
AT_THE_NEXT_PRINT = ("at the next print's own tick: the row read is the last event's end before that print's event, and that no print came "
                     "sooner is known only when that print comes (nothing of the tape later than that print's tick is in it)")
AT_THE_START = ("at the start's own tick: nothing of the tape later than the start's print is in it (that the low NEVER gave the "
                "start is known only afterwards: for `above` and `higher` when the low has broken or the trade day has ended, for `back` "
                "only when the trade day has ended, since a broken low can be come back over at any later time. ONLY `<start>_given` says "
                "whether it did)")
AT_THE_START_SETTLED = "at the last row of the start print's exchange event: nothing of the tape later than that row is in it"
AT_ITS_TICK = "at its own tick where it came; that it did NOT come is known only at the trade day's end"
AT_ITS_EVENT_END = "at the last row of its own exchange event where it came; that it did NOT come is known only at the trade day's end"
AFTERWARDS = "only afterwards"
A_KEY = "only when the trade day is over: a key or a count across the trade day, never a reading"

OWN = [   # (name, what, known)
    ("trade_day", "the trade day", AT_THE_ENTRY),
    ("low_line", "A KEY, NEVER A READING: the line's number in step 3's table (afterwards/swing-candidates/) and in step 5's "
                 "(afterwards/swing-bails/), from 0: its `candidate_line` there. The lows are numbered in tape order, so the number itself "
                 "holds nothing later than the low's tick. EVERYTHING ELSE THAT STOOD AT THE LOW is that line's columns, not copied here", AT_THE_ENTRY),
    ("direction", "up: a low, bought; down: a high, sold (the same trade turned over)", AT_THE_ENTRY),
    ("print_position_on_tape", "the low's own print", AT_THE_ENTRY),
    ("print_number", "that print's number among the trade day's prints, from 0", AT_THE_ENTRY),
    ("began_received_ns", "that print's received time", AT_THE_ENTRY),
    ("low_price", "THE LOW: that print's price, dollars", AT_THE_ENTRY),
    ("seconds_since_the_trade_day_opened", "seconds from 18:00 Eastern, the trade day's open, to the low", AT_THE_ENTRY),
    ("seconds_left_in_the_trade_day", "THE CLOCK: seconds from the low to 17:00 Eastern, the trade day's close. A late low has less "
                                      "time to go far or to break: read it beside every distance", AT_THE_ENTRY),
    ("exchange_event", "THE FAMILY, EXCHANGE EVENT: the low's own exchange event (the position of the event's first tick)", AT_THE_ENTRY),
    ("place_in_the_event", "the low's number among the lows of its way in that event, from 1 (above 1: one event printed through "
                           "several prices)", AT_THE_ENTRY),
    ("lows_this_way_in_the_event", "how many lows of its way that event holds", AT_THE_EVENT_END),
    ("level_line", "THE FAMILY, LEVEL: the `low_line` of the first low of this way at this price since price last printed below it. "
                   "The lows of one level share one first break (THE FAMILY, FIRST BREAK is `at_the_low_print_bail_position_on_tape`: "
                   "one print can break several levels at once)", AT_THE_ENTRY),
    ("touch", "the low's number among the lows of its level, from 1 (above 1: price had come away from this price and come back)", AT_THE_ENTRY),
    ("lows_on_this_level", "how many lows the level holds by the trade day's end", A_KEY),
    ("lines_came_over_on_this_low", "how many 'a line came over' candidates of step 3's table stand on this low (the second table "
                                    "names them)", A_KEY),
    ("furthest_entry_steps_from_the_low", "the furthest entry among the candidates that stand on this low, in price steps from the low "
                                          "(0: the low itself is the only or the furthest entry)", A_KEY),
    ("furthest_entry_candidate_line", "that candidate's line in step 3's table (the low's own line where it is the furthest)", A_KEY),
    ("print_stood", "where the low's print stood against the quote on its own row (the book before its event's trades took from it): "
                    + "; ".join(repr(w) for w in PRINT_STOOD), AT_THE_ENTRY),
    ("own_quote_size_before_the_print", "the size at the best own-side quote on the print's own row", AT_THE_ENTRY),
    ("other_quote_size_before_the_print", "the size at the best other-side quote on the print's own row", AT_THE_ENTRY),
    ("level_size_before_the_print", "WHAT STOOD AT THE LOW'S PRICE on the own side before the print: the size there, where the print "
                                    "stood at the own-side quote (empty elsewhere)", AT_THE_ENTRY),
    ("level_orders_before_the_print", "the orders in that line, read the same way", AT_THE_ENTRY),
    ("level_size_printed_in_the_event", "the size the low's own event printed at the low's price (the low's print among them). IT IS NOT "
                                        "ALWAYS SIZE TAKEN FROM THE OWN-SIDE LINE THERE: a print at the low's price can leave that line as it "
                                        "was", AT_THE_EVENT_END),
    ("event_end_position_on_tape", "THE SETTLED MOMENT: the last row of the low's own exchange event", AT_THE_EVENT_END),
    ("event_end_received_ns", "that row's received time", AT_THE_EVENT_END),
    ("settled_best_bid", "the best bid on that row, dollars: the book after the whole event", AT_THE_EVENT_END),
    ("settled_best_ask", "the best ask on that row, dollars", AT_THE_EVENT_END),
    ("settled_own_quote_steps_from_the_low", "the own-side quote on that row, in price steps from the low (0: it stands at the low; "
                                             "below zero: it stands below the low, see `level_at_the_event_end` for whether a level stood there; empty: no "
                                             "own-side quote)", AT_THE_EVENT_END),
    ("settled_other_quote_steps_from_the_low", "the other-side quote on that row, in price steps from the low", AT_THE_EVENT_END),
    ("level_at_the_event_end", "THE LEVEL AT THE END OF THE LOW'S OWN EVENT: " + "; ".join(repr(w) for w in LEVEL_WORDS) + ". 'level gone' is "
                               "said only where the low printed at or beyond the own-side quote (`print_stood`); where it printed inside the "
                               "gap or at the other-side quote and the own-side quote stands below it, its price was not an own-side level: "
                               "'no own-side level at the print'. 'still standing' is the own-side quote AT OR ABOVE the low, whatever stood "
                               "before", AT_THE_EVENT_END),
    ("level_size_at_the_event_end", "the size at the low's price on the own side on that row: the best own-side size where the "
                                    "own-side quote stands at the low, 0 where it stands below the low (NOTHING STANDS THERE: under 'no "
                                    "own-side level at the print' nothing stood there before either, so 0 is not 'taken'), empty where it "
                                    "stands above the low or there is none", AT_THE_EVENT_END),
    ("level_orders_at_the_event_end", "the orders in that line, read the same way", AT_THE_EVENT_END),
    ("next_print_position_on_tape", "the first print after the low's own event (empty: none by the trade day's end, and that is known only "
                                    "then)", AT_THE_NEXT_PRINT),
    ("before_the_next_print_position_on_tape", "the last event's end before that print's event (the low's own event's end where "
                                               "nothing came between)", AT_THE_NEXT_PRINT),
    ("before_the_next_print_received_ns", "that row's received time", AT_THE_NEXT_PRINT),
    ("own_quote_steps_before_the_next_print", "WHAT CAME BACK OR WENT before anyone traded again: the own-side quote on that row, in "
                                              "price steps from the low", AT_THE_NEXT_PRINT),
    ("level_size_before_the_next_print", "the size at the low's price on the own side on that row, read as at the event's end", AT_THE_NEXT_PRINT),
    ("level_orders_before_the_next_print", "the orders in that line", AT_THE_NEXT_PRINT),
]
PER_START = [   # for each of the three starts that wait
    ("given", "true where the low gave this start before the trade day ended", "true: " + AT_THE_START),
    ("position_on_tape", "the start's print", AT_THE_START),
    ("print_number", "that print's number among the trade day's prints", AT_THE_START),
    ("received_ns", "that print's received time", AT_THE_START),
    ("steps_from_the_low", "that print, in price steps from the low", AT_THE_START),
    ("event_end_position_on_tape", "THE START'S SETTLED MOMENT: the last row of the start print's exchange event", AT_THE_START_SETTLED),
    ("event_end_received_ns", "that row's received time", AT_THE_START_SETTLED),
    ("settled_own_quote_steps_from_the_low", "the own-side quote on that row, in price steps from the low", AT_THE_START_SETTLED),
    ("settled_other_quote_steps_from_the_low", "the other-side quote on that row, in price steps from the low", AT_THE_START_SETTLED),
]
START_OWN = dict(
    above=[],
    higher=[("higher_low_steps_from_the_low", "THE HIGHER LOW: the lowest print of the dip, in price steps from the low (above zero)", AT_THE_START),
            ("higher_first_rise_steps_from_the_low", "the highest print before that dip, in price steps from the low: the start is the "
                                                     "first print above it", AT_THE_START)],
    back=[("back_deepest_steps_below_the_low", "THE STAY BELOW: price steps its deepest print stands below the low (the bail level of "
                                               "this start is that print)", AT_THE_START),
          ("back_break_position_on_tape", "the print that broke the low (the first print below it)", AT_THE_START)])
OUTCOME = [   # for each start and bail level
    ("bail_level_steps_from_the_low", "THE BAIL LEVEL of this start, in price steps from the low: a print, or the own-side quote, "
                                      "below it bails", AT_THE_START),
    ("print_best_steps_from_the_low", "FROM PRINT TO PRINT, THE PRINT BAIL: the highest print from the start on before the print bail "
                                      "(or by the trade day's end), in price steps from the low. FURTHER IS BETTER", AFTERWARDS),
    ("print_best_position_on_tape", "the first print at that highest price", AFTERWARDS),
    ("print_best_print_number", "its number among the trade day's prints", AFTERWARDS),
    ("print_best_received_ns", "its received time", AFTERWARDS),
    ("print_bail_position_on_tape", "THE PRINT BAIL: the first print after the start below the bail level (empty: none by the trade "
                                    "day's end)", AT_ITS_TICK),
    ("print_bail_print_number", "its number among the trade day's prints", AT_ITS_TICK),
    ("print_bail_received_ns", "its received time", AT_ITS_TICK),
    ("print_bail_steps_from_the_low", "that print, in price steps from the low", AT_ITS_TICK),
    ("quote_best_steps_before_the_print_bail", "AT THE SETTLED QUOTE, THE PRINT BAIL: the highest own-side quote at any event's end from "
                                               "the start's settled moment up to the last event's end before the print bail's own event "
                                               "(or the trade day's end), in price steps from the low; empty where no event ended "
                                               "between (the bail printed inside the start's own event)", AFTERWARDS),
    ("quote_steps_after_the_print_bail", "the own-side quote at the end of the print bail's own exchange event, in price steps from "
                                         "the low: where a trade bailed at that print could be closed by taking once the event had "
                                         "settled", AT_ITS_EVENT_END),
    ("quote_best_steps_from_the_low", "AT THE SETTLED QUOTE, THE QUOTE BAIL: the highest own-side quote at any event's end from the "
                                      "start's settled moment on before the quote bail (or by the trade day's end), in price steps "
                                      "from the low; empty where the own-side quote already stood below the bail level at the start's "
                                      "settled moment. FURTHER IS BETTER", AFTERWARDS),
    ("quote_best_position_on_tape", "the first event's end at that highest quote", AFTERWARDS),
    ("quote_best_received_ns", "its received time", AFTERWARDS),
    ("quote_bail_position_on_tape", "THE QUOTE BAIL: the first event's end, from the start's settled moment on, where the own-side "
                                    "quote stands below the bail level (the settled moment itself where it already stood below; "
                                    "empty: none by the trade day's end)", AT_ITS_EVENT_END),
    ("quote_bail_received_ns", "its received time", AT_ITS_EVENT_END),
    ("quote_bail_steps_from_the_low", "the own-side quote there, in price steps from the low", AT_ITS_EVENT_END),
]
COLUMNS = (OWN + [(f"{s}_{name}", f"{START_WORDS[s].split(':')[0]}. {what}", known) for s in STARTS for name, what, known in PER_START]
           + [c for s in STARTS for c in START_OWN[s]]
           + [(f"{prefix}_{name}", f"{START_WORDS[start].split(':')[0]}, THE BAIL {bail}. {what}", known)
              for prefix, start, bail in SETS for name, what, known in OUTCOME])
NAMES = [name for name, _, _ in COLUMNS]
KNOWN = {name: known for name, _, known in COLUMNS}
FAMILY_COLUMNS = [
    ("trade_day", "the trade day", AT_THE_ENTRY),
    ("candidate_line", "the line's number in step 3's table, from 0: this table is that table line for line", A_KEY),
    ("candidate", "the kind of candidate: 'a new price' or 'a line came over'", AT_THE_ENTRY),
    ("direction", "up or down", AT_THE_ENTRY),
    ("line", "for 'a line came over': which line", AT_THE_ENTRY),
    ("hump", "for 'a line came over': the hump's number in step 2's table", AT_THE_ENTRY),
    ("print_position_on_tape", "the print standing at the candidate", AT_THE_ENTRY),
    ("low_price", "the low the candidate stands on, dollars", AT_THE_ENTRY),
    ("low_position_on_tape", "the last print at that low up to the candidate", AT_THE_ENTRY),
    ("steps_from_the_low", "price steps from that low to the candidate's print", AT_THE_ENTRY),
    ("low_line", "THE FAMILY, LOW: the line of the lows table this candidate stands on: itself for 'a new price'; for 'a line came "
                 "over' the low whose own print, or a print that follows it at the same price with no other price between, is the "
                 "candidate's `low_position_on_tape` (empty: see `why_no_low_line`)", AT_THE_ENTRY),
    ("why_no_low_line", "where `low_line` is empty, one of: " + repr(NO_LOW) + "; " + repr(NO_LOW_OPENING), AT_THE_ENTRY),
    ("level_first_position_on_tape", "THE FAMILY, LEVEL: the first print at the low's price since price last printed below it", AT_THE_ENTRY),
    ("candidates_on_this_level", "how many candidates of its way stand on that level", A_KEY),
    ("print_break_position_on_tape", "THE FAMILY, FIRST BREAK: the first print after the candidate below its low (empty: none by the "
                                     "trade day's end). It is step 5's bail 1. One print can be the first break of several levels", AT_ITS_TICK),
    ("candidates_on_this_break", "how many candidates of its way stand on that first break: MANY LINES SHARE ONE BREAK (empty where "
                                 "the low never broke)", A_KEY),
    ("exchange_event", "THE FAMILY, EXCHANGE EVENT: the exchange event of the stored row that stood at the candidate (step 3's "
                       "`row_position_on_tape`)", AT_THE_ENTRY),
]
FAMILY_NAMES = [name for name, _, _ in FAMILY_COLUMNS]


def stored_rows(rows_folder: Path, trade_day) -> dict:
    """The stored rows the rows gate passes for the trade day, the columns this table reads, as arrays; the quotes in
    whole price steps (empty: not a number). Every row belongs to one exchange event, and an event's last row carries
    `ends_exchange_event`: both are checked against each other."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    table = pa.concat_tables([pq.read_table(p, columns=ROW_COLUMNS) for p in tape.stored_row_files(rows_folder, trade_day)])
    position = table.column("position_on_tape").to_numpy()
    gated = np.fromiter((p for p, _ in tape.rows_for_calculations(rows_folder, trade_day, [])), np.int64)
    keep = np.isin(position, gated)
    checks.need(int(keep.sum()) == len(gated) > 0, "the rows gate passed a row the stored rows do not hold")
    number = lambda name: table.column(name).to_numpy(zero_copy_only=False).astype(float)[keep]
    r = dict(position=position[keep].astype(np.int64), received=table.column("received_time_ns").to_numpy()[keep].astype(np.int64),
             event=table.column("exchange_event").to_numpy()[keep].astype(np.int64),
             ends=np.array(table.column("ends_exchange_event").to_pylist(), bool)[keep],
             trade=np.array([a == "T" for a in table.column("action").to_pylist()], bool)[keep], size=number("size"))
    checks.need(bool(np.all(np.diff(r["position"]) > 0)) and bool(np.all(np.diff(r["received"]) >= 0)), "the stored rows are not in tape order")
    for name in ("price", "best_bid", "best_ask"):
        raw = number(name)
        there = ~np.isnan(raw) & (r["trade"] if name == "price" else True)
        checks.need(bool(np.all(raw[there] % STEP_UNIT == 0)), f"a stored {name} is not a whole price step")
        r[name] = np.where(there, raw / STEP_UNIT, np.nan)
    for name in ("best_bid_size", "best_bid_orders", "best_ask_size", "best_ask_orders"):
        r[name] = number(name)
    return held(r)


def held(r: dict) -> dict:
    """The rows with their events' ends found (the check hands this a tape cut short at an event's end)."""
    checks.need(np.array_equal(r["ends"], np.r_[r["event"][1:] != r["event"][:-1], True]),
                "an exchange event's last row does not carry the end-of-event flag, or a flagged row is not its event's last")
    r["end_rows"] = np.flatnonzero(r["ends"])
    return r


def _whole(value):
    return None if value is None or np.isnan(value) else int(value)


def by_way(s: dict, r: dict) -> dict:
    """For each way: the mirrored price steps of the prints, the nearest prints at or below and below, each print's row
    and its event's end, and the own-side and other-side quote at every event's end, mirrored the same way."""
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    n = len(steps)
    row = np.searchsorted(r["position"], s["position"])
    checks.need(bool(np.all(row < len(r["position"]))) and np.array_equal(r["position"][row], s["position"]) and bool(np.all(r["trade"][row]))
                and np.array_equal(r["price"][row], steps.astype(float)) and np.array_equal(r["received"][row], s["time"].astype(np.int64)),
                "a stored tape trade is not a trade row of the stored rows at its place, price and received time")
    checks.need(int(r["trade"].sum()) == n, "the stored rows hold a trade the stored tape trades do not")
    ends = r["end_rows"]
    end_of_print = np.searchsorted(ends, row, "left")                         # the print's event's end, among the events' ends
    different = np.r_[np.flatnonzero(np.diff(steps) != 0) + 1, n]            # every print at another price than the print before, then the end
    next_other = different[np.searchsorted(different, np.arange(n), "right")]   # for every print: the first later print at another price (n: none)
    out = dict(n=n, row=row, end_of_print=end_of_print, ends=ends, next_other=next_other, steps=steps)
    for sd in (1, -1):
        q = sd * steps
        before, after = SC._nearest(q)
        own = (r["best_bid"] if sd == 1 else -r["best_ask"])[ends]
        other = (r["best_ask"] if sd == 1 else -r["best_bid"])[ends]
        out[sd] = dict(q=q, before=before, after=after.astype(np.int64), own=own, other=other, own_for_best=np.where(np.isnan(own), -np.inf, own),
                       own_on_row=sd * (r["best_bid"] if sd == 1 else r["best_ask"]), other_on_row=sd * (r["best_ask"] if sd == 1 else r["best_bid"]),
                       own_size=r["best_bid_size"] if sd == 1 else r["best_ask_size"], own_orders=r["best_bid_orders"] if sd == 1 else r["best_ask_orders"],
                       other_size=r["best_ask_size"] if sd == 1 else r["best_bid_size"])
    return out


def the_starts(w: dict, k: int, next_other: np.ndarray) -> dict:
    """The three starts that wait, for the low at print `k`: each as (the start's print, its bail levels) or None where
    the low never gave it. `above`: the first print at another price, where that price is above the low. `higher`: the
    first print that makes a new highest print since the low after a dip whose lowest print stayed above the low.
    `back`: the first print back at or above the low after the first print below it."""
    q, n = w["q"], len(w["q"])
    low, broke = int(q[k]), int(w["after"][k])
    out = dict(above=None, higher=None, back=None)
    a = int(next_other[k])
    if a < n and q[a] > low:
        out["above"] = dict(print=a, levels=(low,))
        life = q[a:broke]                                   # from the first print above the low to the last print before it broke
        highest = np.maximum.accumulate(life)
        new = np.flatnonzero(np.r_[True, life[1:] > highest[:-1]])            # the prints that made a new highest print
        if len(new) > 1:
            dipped = np.minimum.reduceat(life, new)[:-1]                      # the lowest print from each of them to the next
            fits = np.flatnonzero((dipped < life[new[:-1]]) & (dipped > low))
            if len(fits):
                i = int(fits[0])
                out["higher"] = dict(print=a + int(new[i + 1]), levels=(low, int(dipped[i])), first_rise=int(life[new[i]]))
    if broke < n:
        back = _first(q, broke + 1, lambda v: v >= low)
        if back < n:
            out["back"] = dict(print=back, levels=(int(q[broke:back].min()),), broke=broke)
    return out


def came(s: dict, r: dict, ways: dict, sd: int, low: int, start: int, level: int) -> dict:
    """WHAT CAME for one start (a print) and one bail level, by both readings and both bails: the columns of OUTCOME
    but the bail level."""
    w, n, ends = ways[sd], ways["n"], ways["ends"]
    q, own, best = w["q"], w["own"], w["own_for_best"]
    f = {name: None for name, _, _ in OUTCOME[1:]}
    bail = _first(q, start + 1, lambda v: v < level)                          # THE PRINT BAIL
    top = start + int(np.argmax(q[start:bail]))
    f.update(print_best_steps_from_the_low=int(q[top]) - low, print_best_position_on_tape=int(s["position"][top]),
             print_best_print_number=top, print_best_received_ns=int(s["time"][top]))
    settled = int(ways["end_of_print"][start])                                # the start's settled moment, among the events' ends
    until = len(ends)
    if bail < n:
        until = int(ways["end_of_print"][bail])                               # the print bail's own event's end
        f.update(print_bail_position_on_tape=int(s["position"][bail]), print_bail_print_number=bail, print_bail_received_ns=int(s["time"][bail]),
                 print_bail_steps_from_the_low=int(q[bail]) - low,
                 quote_steps_after_the_print_bail=None if np.isnan(own[until]) else int(own[until]) - low)
    between = best[settled:until]
    if len(between) and between.max() > -np.inf:
        f["quote_best_steps_before_the_print_bail"] = int(between.max()) - low
    under = _first(own, settled, lambda v: v < level)                         # THE QUOTE BAIL (an empty quote is no reading)
    stood = best[settled:under]
    if len(stood) and stood.max() > -np.inf:
        i = settled + int(np.argmax(stood))
        f.update(quote_best_steps_from_the_low=int(stood.max()) - low, quote_best_position_on_tape=int(r["position"][ends[i]]),
                 quote_best_received_ns=int(r["received"][ends[i]]))
    if under < len(ends):
        f.update(quote_bail_position_on_tape=int(r["position"][ends[under]]), quote_bail_received_ns=int(r["received"][ends[under]]),
                 quote_bail_steps_from_the_low=int(own[under]) - low)
    return f


def _line_at(w: dict, i: int, low: int) -> tuple:
    """The size and the orders at the low's price on the own side: at an event's end (`i` among the events' ends) the
    best own-side line where the own-side quote stands at the low, nothing where it stands below the low, unknown
    where it stands above the low or there is none."""
    quote = w["own"][i]
    if np.isnan(quote) or quote > low:
        return None, None
    if quote < low:
        return 0, 0
    return _whole(w["size_at_end"][i]), _whole(w["orders_at_end"][i])


def lows(day: str, s: dict, r: dict, opens: int, closes: int) -> list:
    """One line a low: the columns of COLUMNS but the four that the second table's candidates give."""
    ways = by_way(s, r)
    n, ends, row, end_of_print = ways["n"], ways["ends"], ways["row"], ways["end_of_print"]
    for sd in (1, -1):
        ways[sd]["size_at_end"], ways[sd]["orders_at_end"] = ways[sd]["own_size"][ends], ways[sd]["own_orders"][ends]
    trade_rows = np.flatnonzero(r["trade"])
    made = SC.new_prices(s)
    line_of = {(k, sd): number for number, (k, sd) in enumerate(made)}
    first_of_level, touches, in_event = {}, {}, {}
    out = []
    for number, (k, sd) in enumerate(made):
        w = ways[sd]
        q = w["q"]
        low, at = int(q[k]), int(s["time"][k])
        f = {name: None for name in NAMES}
        f.update(trade_day=day, low_line=number, direction="up" if sd == 1 else "down", print_position_on_tape=int(s["position"][k]),
                 print_number=k, began_received_ns=at, low_price=float(s["price"][k]),
                 seconds_since_the_trade_day_opened=(at - opens) / NS_PER_SECOND, seconds_left_in_the_trade_day=(closes - at) / NS_PER_SECOND)
        # the families: the exchange event and the level
        event = int(r["event"][row[k]])
        in_event[(event, sd)] = in_event.get((event, sd), 0) + 1
        root = k                                            # the first print at this price since price last printed below it
        while w["before"][root] >= 0 and q[w["before"][root]] == low:
            root = int(w["before"][root])
        first_of_level.setdefault((root, sd), number)
        touches[(root, sd)] = touches.get((root, sd), 0) + 1
        f.update(exchange_event=event, place_in_the_event=in_event[(event, sd)], level_line=first_of_level[(root, sd)], touch=touches[(root, sd)],
                 _event=(event, sd), _level=(root, sd))
        # what stood at the low's price before the print: the book on the print's own row, before its event's trades took from it
        i = int(row[k])
        own0, other0 = w["own_on_row"][i], w["other_on_row"][i]
        stood = (PRINT_STOOD[5] if np.isnan(own0) or np.isnan(other0) else PRINT_STOOD[0] if low == own0 else PRINT_STOOD[1] if low < own0
                 else PRINT_STOOD[2] if low < other0 else PRINT_STOOD[3] if low == other0 else PRINT_STOOD[4])
        at_the_quote = stood == PRINT_STOOD[0]
        on_own_side = stood in PRINT_STOOD[:2]              # the print stood at or beyond the own-side quote (only the best line is read: what stood deeper is not shown)
        f.update(print_stood=stood, own_quote_size_before_the_print=_whole(w["own_size"][i]), other_quote_size_before_the_print=_whole(w["other_size"][i]),
                 level_size_before_the_print=_whole(w["own_size"][i]) if at_the_quote else None,
                 level_orders_before_the_print=_whole(w["own_orders"][i]) if at_the_quote else None)
        # the settled moment: the last row of the low's own event
        e = int(end_of_print[k])
        last = int(ends[e])
        first = int(np.searchsorted(r["event"], event, "left"))             # the event's first row
        mine = trade_rows[np.searchsorted(trade_rows, first, "left"):np.searchsorted(trade_rows, last, "right")]     # the event's trades
        f["level_size_printed_in_the_event"] = int(r["size"][mine][r["price"][mine] == sd * low].sum())
        broke = int(w["after"][k])
        inside = broke < n and int(row[broke]) <= last
        own_e, other_e = w["own"][e], w["other"][e]
        size, orders = _line_at(w, e, low)
        f.update(event_end_position_on_tape=int(r["position"][last]), event_end_received_ns=int(r["received"][last]),
                 settled_best_bid=None if np.isnan(r["best_bid"][last]) else float(r["best_bid"][last]) / PS.STEPS_PER_DOLLAR,
                 settled_best_ask=None if np.isnan(r["best_ask"][last]) else float(r["best_ask"][last]) / PS.STEPS_PER_DOLLAR,
                 settled_own_quote_steps_from_the_low=None if np.isnan(own_e) else int(own_e) - low,
                 settled_other_quote_steps_from_the_low=None if np.isnan(other_e) else int(other_e) - low,
                 level_at_the_event_end=(LEVEL_WORDS[0] if inside else LEVEL_WORDS[4] if np.isnan(own_e) else LEVEL_WORDS[1] if own_e >= low
                                         else LEVEL_WORDS[2] if on_own_side else LEVEL_WORDS[3]),
                 level_size_at_the_event_end=size, level_orders_at_the_event_end=orders)
        # what came back or went before anyone traded again
        t = int(np.searchsorted(trade_rows, last, "right"))                   # the first trade row after the event
        if t < len(trade_rows):
            nxt = int(np.searchsorted(ends, trade_rows[t], "left")) - 1       # the last event's end before that print's event
            checks.need(nxt >= e, "the next print's event does not follow the low's own event")
            size, orders = _line_at(w, nxt, low)
            f.update(next_print_position_on_tape=int(r["position"][trade_rows[t]]), before_the_next_print_position_on_tape=int(r["position"][ends[nxt]]),
                     before_the_next_print_received_ns=int(r["received"][ends[nxt]]),
                     own_quote_steps_before_the_next_print=None if np.isnan(w["own"][nxt]) else int(w["own"][nxt]) - low,
                     level_size_before_the_next_print=size, level_orders_before_the_next_print=orders)
        # the four starts, each with its bail levels
        given = the_starts(w, k, ways["next_other"])
        sets = {"at_the_low": (k, low)}
        for name in STARTS:
            g = given[name]
            f[f"{name}_given"] = g is not None
            if g is None:
                continue
            p = g["print"]
            m = int(end_of_print[p])
            f.update({f"{name}_position_on_tape": int(s["position"][p]), f"{name}_print_number": p, f"{name}_received_ns": int(s["time"][p]),
                      f"{name}_steps_from_the_low": int(q[p]) - low, f"{name}_event_end_position_on_tape": int(r["position"][ends[m]]),
                      f"{name}_event_end_received_ns": int(r["received"][ends[m]]),
                      f"{name}_settled_own_quote_steps_from_the_low": None if np.isnan(w["own"][m]) else int(w["own"][m]) - low,
                      f"{name}_settled_other_quote_steps_from_the_low": None if np.isnan(w["other"][m]) else int(w["other"][m]) - low})
            if name == "above":
                sets["above"] = (p, g["levels"][0])
            elif name == "higher":
                sets["higher_under_the_low"], sets["higher_under_the_higher_low"] = (p, g["levels"][0]), (p, g["levels"][1])
                f.update(higher_low_steps_from_the_low=g["levels"][1] - low, higher_first_rise_steps_from_the_low=g["first_rise"] - low)
            else:
                sets["back"] = (p, g["levels"][0])
                f.update(back_deepest_steps_below_the_low=low - g["levels"][0], back_break_position_on_tape=int(s["position"][g["broke"]]))
        for prefix, (p, level) in sets.items():
            f[f"{prefix}_bail_level_steps_from_the_low"] = level - low
            f.update({f"{prefix}_{name}": value for name, value in came(s, r, ways, sd, low, p, level).items()})
        checks.need(f["at_the_low_print_bail_print_number"] == (broke if broke < n else None), "the low's print bail is not its first break")
        out.append(f)
    for f in out:
        f["lows_this_way_in_the_event"], f["lows_on_this_level"] = in_event[f["_event"]], touches[f["_level"]]
    return out


def families(day: str, s: dict, r: dict, made: list, step3: dict) -> list:
    """The second table: one line for every candidate of step 3's table, line for line, with its family names; and on
    the lows' own lines how many 'a line came over' candidates stand on each low and the furthest entry among them."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    first_of_stay = PS.stays(steps)[0]
    nearest = {sd: SC._nearest(sd * steps) for sd in (1, -1)}
    low_of_print = {(f["print_number"], f["direction"]): f["low_line"] for f in made}

    def row_event(position):
        i = int(np.searchsorted(r["position"], position))
        checks.need(i < len(r["position"]) and int(r["position"][i]) == position, "the row that stood at a candidate is not a stored row of the trade day")
        return int(r["event"][i])
    checks.need(len(step3["candidate"]) >= len(made) and step3["candidate"][:len(made)] == [SC.KINDS[0]] * len(made)
                and SC.KINDS[0] not in step3["candidate"][len(made):], "step 3's placed table does not begin with exactly the lows of this table")
    out, on_level, on_break = [], {}, {}
    for number in range(len(step3["candidate"])):
        direction = step3["direction"][number]
        sd = PS.WAYS[direction]
        q = sd * steps
        low_at = place[step3["low_position_on_tape"][number]]
        low = int(q[low_at])
        root = low_at
        while nearest[sd][0][root] >= 0 and q[nearest[sd][0][root]] == low:
            root = int(nearest[sd][0][root])
        broke = int(nearest[sd][1][low_at])
        first = int(first_of_stay[np.searchsorted(first_of_stay, low_at, "right") - 1])       # the first print of the low's own stay at its price
        f = {name: step3[name][number] for name in ("candidate", "direction", "line", "hump", "print_position_on_tape", "low_price",
                                                    "low_position_on_tape", "steps_from_the_low")}
        checks.need(int(round(f["low_price"] * PS.STEPS_PER_DOLLAR)) == sd * low and place[f["print_position_on_tape"]] >= low_at
                    and broke > place[f["print_position_on_tape"]], "a candidate of step 3's table does not stand on its low")
        f.update(trade_day=day, candidate_line=number, low_line=low_of_print.get((first, direction)), why_no_low_line=None,
                 level_first_position_on_tape=int(s["position"][root]),
                 print_break_position_on_tape=int(s["position"][broke]) if broke < len(steps) else None,
                 exchange_event=row_event(step3["row_position_on_tape"][number]), _level=(direction, root),
                 _break=(direction, broke) if broke < len(steps) else None)
        if f["low_line"] is None:
            f["why_no_low_line"] = NO_LOW_OPENING if first == 0 else NO_LOW
        if number < len(made):
            checks.need(f["low_line"] == number and made[number]["print_position_on_tape"] == f["print_position_on_tape"]
                        and made[number]["direction"] == direction, "a low of this table is not its own line of step 3's table")
        on_level[f["_level"]] = on_level.get(f["_level"], 0) + 1
        if f["_break"] is not None:
            on_break[f["_break"]] = on_break.get(f["_break"], 0) + 1
        out.append(f)
    came_over = {}
    for f in out:
        f["candidates_on_this_level"], broke = on_level[f.pop("_level")], f.pop("_break")
        f["candidates_on_this_break"] = None if broke is None else on_break[broke]
        if f["candidate"] == SC.KINDS[1] and f["low_line"] is not None:
            came_over.setdefault(f["low_line"], []).append(f)
    for f in made:
        mine = came_over.get(f["low_line"], [])
        furthest = max(mine, key=lambda c: (c["steps_from_the_low"], -c["candidate_line"]), default=None)
        far = furthest is not None and furthest["steps_from_the_low"] > 0
        f.update(lines_came_over_on_this_low=len(mine), furthest_entry_steps_from_the_low=furthest["steps_from_the_low"] if far else 0,
                 furthest_entry_candidate_line=furthest["candidate_line"] if far else f["low_line"])
    return out


def _went(pairs: list) -> dict:
    """For starts given as (room, how far): how many, how many went at least each distance of READ_AT, and beside them what
    a price with no lean gives for the same rooms (room in room + k, summed)."""
    return dict(starts=len(pairs), went_at_least={str(k): sum(1 for _, far in pairs if far >= k) for k in READ_AT},
                a_price_with_no_lean={str(k): round(sum(room / (room + k) for room, _ in pairs), 1) for k in READ_AT})


def _readings(given: list, prefix: str, start: str) -> dict:
    """The three readings of one start and bail level over the lines `given` (each of them gave the start). How far is
    counted FROM THE START (its print, or its settled own-side quote), the room from there down to the first price that
    bails."""
    key = lambda name: f"{prefix}_{name}"
    where = (lambda f: 0) if start == "at_the_low" else (lambda f: f[f"{start}_steps_from_the_low"])
    quote = (lambda f: f["settled_own_quote_steps_from_the_low"]) if start == "at_the_low" else (lambda f: f[f"{start}_settled_own_quote_steps_from_the_low"])
    level = lambda f: f[key("bail_level_steps_from_the_low")]
    stood = [f for f in given if quote(f) is not None and quote(f) >= level(f)]
    for f in stood:
        checks.need(f[key("quote_best_steps_from_the_low")] is not None,
                    f"line {f['low_line']}: the own-side quote stood at or above the bail level of `{prefix}` at the start's settled moment, yet no highest quote is on the line")
    read = [f for f in given if quote(f) is not None and f[key("quote_best_steps_before_the_print_bail")] is not None]
    rose = lambda group: {str(k): sum(1 for f in group if f[key("quote_best_steps_before_the_print_bail")] - quote(f) >= k) for k in READ_AT}
    same = [f for f in read if quote(f) >= level(f)]
    return dict(
        by_the_print_with_the_print_bail=_went([(where(f) - level(f) + 1, f[key("print_best_steps_from_the_low")] - where(f)) for f in given]),
        at_the_settled_quote_with_the_quote_bail=dict(
            no_own_side_quote_at_the_start=sum(1 for f in given if quote(f) is None),
            the_quote_already_stood_below_the_bail_level=sum(1 for f in given if quote(f) is not None and quote(f) < level(f)),
            **_went([(quote(f) - level(f) + 1, f[key("quote_best_steps_from_the_low")] - quote(f)) for f in stood])),
        at_the_settled_quote_with_the_print_bail=dict(
            no_event_ended_before_the_print_bail_or_no_quote=len(given) - len(read), starts=len(read), went_at_least=rose(read),
            of_them_the_quote_already_stood_below_the_bail_level=len(read) - len(same),
            the_starts_whose_quote_stood_at_or_above_the_bail_level=dict(starts=len(same), went_at_least=rose(same))))


def _record(lines: list, prefix: str, start: str) -> dict:
    """One start and bail level's record over `lines` (lines of ONE way), laid twice: once for every low that gave the
    start, and once for every DISTINCT START PRINT AND BAIL LEVEL (several lows can give one start: the lows of one
    level, and lows at different prices whose start is the same print; such lows share everything that came after it,
    so the earliest of them stands for all)."""
    given = [f for f in lines if start == "at_the_low" or f[f"{start}_given"]]
    once, shared = {}, {}
    for f in given:
        sd = PS.WAYS[f["direction"]]
        moment = (f["print_number"] if start == "at_the_low" else f[f"{start}_print_number"],
                  sd * int(round(f["low_price"] * PS.STEPS_PER_DOLLAR)) + f[f"{prefix}_bail_level_steps_from_the_low"])
        once.setdefault(moment, f)
        shared[moment] = shared.get(moment, 0) + 1
    return dict(lows=len(lines), gave_the_start=len(given), never_gave_it=len(lines) - len(given), **_readings(given, prefix, start),
                counted_once_for_each_start_print_and_bail_level=dict(
                    distinct_start_prints_and_bail_levels=len(once), the_most_lows_on_one=max(shared.values(), default=0),
                    **_readings(list(once.values()), prefix, start)))


def thirds(lines: list, amount) -> list:
    """Three equal groups BY PLACE (no line drawn by a figure): the lines that have the amount, in the order of the
    amount (equal amounts in tape order), cut at a third and two thirds of their number."""
    have = sorted((f for f in lines if amount(f) is not None), key=lambda f: (amount(f), f["low_line"]))
    return [have[i * len(have) // 3:(i + 1) * len(have) // 3] for i in range(3)]


def counts_of(made: list, kin: list, pieces: dict) -> dict:
    """THE COUNTS, each way its own, nothing averaged and nothing ranked: the families side by side; the level at the
    end of the low's own event; each start and bail level's record by both readings; and the pieces of step 3's first
    look counted again on the lows, at both readings."""
    out = {}
    for direction in PS.WAYS:
        lines = [f for f in made if f["direction"] == direction]
        mine = [c for c in kin if c["direction"] == direction]
        over = [c for c in mine if c["candidate"] == SC.KINDS[1]]
        levels, breaks = {}, {}
        for c in mine:
            levels.setdefault(c["level_first_position_on_tape"], []).append(c)
            if c["print_break_position_on_tape"] is not None:
                breaks.setdefault(c["print_break_position_on_tape"], []).append(c)
        families_ = dict(
            lows=len(lines), levels=len({f["level_line"] for f in lines}), first_touches=sum(1 for f in lines if f["touch"] == 1),
            first_breaks=len({f["at_the_low_print_bail_position_on_tape"] for f in lines if f["at_the_low_print_bail_position_on_tape"] is not None}),
            the_most_lows_on_one_level=max((f["lows_on_this_level"] for f in lines), default=0),
            exchange_events=len({f["exchange_event"] for f in lines}),
            lows_in_an_event_with_another_low_of_its_way=sum(1 for f in lines if f["lows_this_way_in_the_event"] > 1),
            lows_whose_low_never_broke=sum(1 for f in lines if f["at_the_low_print_bail_position_on_tape"] is None),
            candidates_of_step_3=len(mine), lines_came_over=len(over), lines_came_over_on_a_low_of_this_table=sum(1 for c in over if c["low_line"] is not None),
            lines_came_over_on_no_low_of_this_table=sum(1 for c in over if c["low_line"] is None),
            levels_the_candidates_stand_on=len(levels), the_most_candidates_on_one_level=max((len(v) for v in levels.values()), default=0),
            candidates_whose_low_never_broke=sum(1 for c in mine if c["print_break_position_on_tape"] is None),
            first_breaks_the_candidates_stand_on=len(breaks), the_most_candidates_on_one_first_break=max((len(v) for v in breaks.values()), default=0))
        at_end = {}
        for word in LEVEL_WORDS:
            group = [f for f in lines if f["level_at_the_event_end"] == word]
            at_end[word] = dict(_record(group, "at_the_low", "at_the_low"),
                                never_printed_above_the_low=sum(1 for f in group if f["at_the_low_print_best_steps_from_the_low"] == 0))
        stood = {}
        for word in PRINT_STOOD:
            stood[word] = sum(1 for f in lines if f["print_stood"] == word)
        again = {}
        own, other = (lambda f: f["own_quote_size_before_the_print"]), (lambda f: f["other_quote_size_before_the_print"])
        with_it = lambda f, word: pieces["line20_stands"][f["low_line"]] == word and pieces["line60_stands"][f["low_line"]] == word
        look = lambda group: dict(_record(group, "at_the_low", "at_the_low"),
                                  went_no_further_by_the_print=sum(1 for f in group if f["at_the_low_print_best_steps_from_the_low"] == 0))
        for name, amount in (("1_the_size_at_the_best_quote_under_the_low", own),
                             ("2_the_seconds_of_the_way_in", lambda f: pieces["seconds_fell"][f["low_line"]])):
            again[name] = {word: look(group) for word, group in zip(("the least third", "the middle third", "the most third"), thirds(lines, amount))}
        both = lambda f: own(f) is not None and other(f) is not None
        again["3_stacked"] = {
            "both lines on the low's side and the larger size under it": look([f for f in lines if both(f) and with_it(f, SC.STANDS[1]) and own(f) > other(f)]),
            "both lines against the low and the larger size ahead of it": look([f for f in lines if both(f) and with_it(f, SC.STANDS[-1]) and other(f) > own(f)])}
        out[direction] = dict(
            the_families=families_, where_the_lows_print_stood=stood, the_level_at_the_end_of_the_lows_own_event=at_end,
            the_starts={prefix: _record(lines, prefix, start) for prefix, start, _ in SETS},
            the_pieces_of_step_3s_first_look_counted_again=again)
    return out


HOW_THE_COUNTS_ARE_NAMED = {
    "the cells": "each way its own (the trade day is the file's); nothing is summed across ways or trade days, averaged or ranked",
    "went_at_least": "how many starts went at least 1, 2, 5, 10, 20 price steps FROM THE START before the bail: GROUPED ONLY TO BE READ; "
                     "every amount is in the table, and no distance is a line drawn for a trade",
    "a_price_with_no_lean": "TO READ BESIDE, NEVER A GATE AND NEVER A TEST: for each start its own room (the steps from the start down to "
                            "the first price that bails), the sum of room in (room + k): how many of the same starts a price that moves ONE "
                            "STEP AT A TIME, up and down alike, would take k steps up before the bail. PRINTS AND QUOTES DO NOT MOVE ONE STEP "
                            "AT A TIME: a first break can print two or more steps below the low and a quote bail can land deeper still. A LOW "
                            "PRINTS MOSTLY AT THE BID AND A RISE AT THE ASK, so a one-step rise of the prints can be the quote's gap being "
                            "crossed with the quote unmoved. A start still open at the trade day's end is counted with what it had reached "
                            "by then. It says nothing of any single low",
    "counted_once_for_each_start_print_and_bail_level": "ONE START PRINT CAN BE THE START OF SEVERAL LOWS (the lows of one level; lows at "
                                                        "different prices whose `higher` or `back` start is the same print): such lows "
                                                        "share everything that came after it. Beside each record by lows the same record is "
                                                        "laid with every distinct start print and bail level counted ONCE (the earliest low "
                                                        "of each stands for all). The two can differ, and neither is over the other: one "
                                                        "says what the lows met, the other what the distinct start prints and bail levels "
                                                        "gave (one print that carries two bail levels is counted under each)",
    "by_the_print_with_the_print_bail": "from print to print: how far the highest print before the print bail stands above the start's "
                                        "print; the room is from the start's print down to the first print price below the bail level",
    "at_the_settled_quote_with_the_quote_bail": "the own-side quote at events' ends: how far its highest before the quote bail stands above "
                                                "the own-side quote at the start's settled moment; only the starts whose own-side quote stood "
                                                "at or above the bail level then; the room is from that quote down to the first price below "
                                                "the bail level. IT IS THE OWN-SIDE QUOTE'S RISE: a trade opened by taking at the other-side "
                                                "quote stands lower by the gap at the start, which is on every line",
    "at_the_settled_quote_with_the_print_bail": "the same rise of the own-side quote, up to the last event's end before the print bail's "
                                                "event. No price with no lean is laid beside it: the bail is a print and the reading a quote. "
                                                "IT HOLDS MORE STARTS THAN THE QUOTE-BAIL RECORD: the starts whose own-side quote ALREADY stood "
                                                "below the bail level at the settled moment are in it (`of_them_the_quote_already_stood_below_"
                                                "the_bail_level`) and are left out of the quote-bail record, so the two are not read side by "
                                                "side as they are: `the_starts_whose_quote_stood_at_or_above_the_bail_level` is the same starts "
                                                "as the quote-bail record's, with the print bail",
    "the_pieces_of_step_3s_first_look_counted_again": "entry BS-03's first look ((1) the size at the best quote under the candidate, (2) "
                                                      "the seconds of the way in, (3) both lines and the larger size, stacked) was made by "
                                                      "scratch scripts that are not kept; here the same pieces are counted by this checked "
                                                      "program on the lows, at both readings. Three equal groups BY PLACE, equal amounts in "
                                                      "tape order; the size is the best own-side size on the print's own row (the book "
                                                      "before its event's trades took from it). THAT LINE IS NOT UNDER THE LOW ON EVERY "
                                                      "LINE: where the print stood beyond the own-side quote it is above the low, and where "
                                                      "the print stood inside the gap or at the other-side quote it is below it "
                                                      "(`print_stood`); the count is named as the first look named it",
}


def step_3(rows_folder: Path, day: str) -> dict:
    return LR.table(rows_folder / "afterwards" / "swing-candidates" / f"research-swing-candidates-{day}.parquet", STEP_3_COLUMNS)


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
    r = stored_rows(rows_folder, trade_day)
    step3 = step_3(rows_folder, day)
    made = lows(day, s, r, opens, closes)
    kin = families(day, s, r, made, step3)
    pieces = {name: step3[name][:len(made)] for name in ("seconds_fell", "line20_stands", "line60_stands")}
    counts = counts_of(made, kin, pieces)                   # before a file is written: a table that cannot be counted is not left without its receipt
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, lines, names in ((f"research-swing-lows-{day}.parquet", made, NAMES), (f"research-swing-lows-candidates-{day}.parquet", kin, FAMILY_NAMES)):
        table = pa.table({column: [f[column] for f in lines] for column in names})
        pq.write_table(table, out / name, compression="zstd")
        files[name] = dict(lines=len(lines), columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    receipt = dict(
        what="the bigger swings, step 6, part 1: every low on its own line (every 'a new price' candidate of step 3's table), with the "
             "level at the end of its own exchange event, four starts and their bails, and how far price went by the print and at the "
             "settled quote; and for every candidate of step 3's table the low, the level, the first break and the exchange event it "
             "stands on",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: every start and every bail is an option with its record; "
                       "what stood, what came, and what explains each group; further is better (Greg, 2026-12-26)",
        his_go="'You have my go' (Greg, 2026-12-26, forty-fourth session), to one checked table, one line a low, read at the settled quote",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), stored_rows_read=int(len(r["position"])), exchange_events_read=int(len(r["end_rows"])),
        files=files, columns=[dict(name=n, what=w, known=k) for n, w, k in COLUMNS],
        columns_of_the_candidates_table=[dict(name=n, what=w, known=k) for n, w, k in FAMILY_COLUMNS],
        the_settled_quote="the best bid and ask on the last row of an exchange event: the book after the whole event. THE ROW OF A TRADE "
                          "SHOWS THE BOOK BEFORE ITS EVENT'S TRADES TOOK FROM IT (a later trade of the same event still shows the book before "
                          "the event), so no reading at the quote is made inside an event. An event's end with no own-side quote is no "
                          "reading: it is neither a bail nor a highest quote",
        the_own_side_and_the_other_side="the own-side quote is the side a trade the low's way would be closed at by taking (the bid for a "
                                        "buy at a low, the ask for a sell at a high); the other-side quote the side it would be opened at "
                                        "by taking. NO FILL IS ASSUMED and none is in any figure: which side a trade is opened or closed at "
                                        "is not said here",
        every_steps_column="whole price steps FROM THE LOW, the trade's way counted up: any reading from one moment to another is one subtraction",
        the_starts=START_WORDS,
        the_bails=dict(print_bail="the first print after the start below the bail level",
                       quote_bail="the first event's end, from the start's settled moment on, where the own-side quote stands below the bail level",
                       levels={prefix: bail for prefix, _, bail in SETS}),
        what_took_the_level_and_what_came_back="the size and orders at the low's price on the own side are read from the best own-side "
                                               "line: before the print, at the event's end and at the last event's end before the next "
                                               "print. They are NET: the size pulled and the size added between two of these moments are "
                                               "not told apart here (the stored rows' own columns and the refills layer hold each order). "
                                               "AND WHAT THE EVENT PRINTED AT THE LOW'S PRICE IS NOT ALWAYS WHAT WAS TAKEN FROM THE OWN-SIDE "
                                               "LINE THERE (reviewer run 1045 counted it on 2023-10-03: of the lows at the own-side quote "
                                               "most, not all), so the size before the print, less the size printed, against the size at the "
                                               "event's end is NOT the size pulled or added",
        the_families="the low (`low_line`); the level (`level_line`: the lows of one way at one price with no print below it between "
                     "them); the first break (the lows of one level share it; one print can break several levels at once); the exchange "
                     "event; for every candidate of step 3's table the second table names all of them. THE CANDIDATES ARE NOT SEPARATE "
                     "TRADES AND THE LOWS ARE NOT SEPARATE STARTS: a count of lines is not a count of separate moments, and one start "
                     "print can be the start of several lows (see `counted_once_for_each_start_print_and_bail_level`)",
        not_laid_in_this_part=dict(
            the_exits_when_right="the exit state (entry X-04) and the ride's exit (entry BS-04) are not joined to these starts and bails yet",
            the_three_bails_with_the_lines="step 5's bail 2 and bail 3 (afterwards/swing-bails/, the same line numbers) are not laid again here",
            the_first_looks_of_steps_4_and_5="the figures under 'a first look' in entries BS-04 and BS-05 are not made again here",
            the_steps_of_the_way_in="entry BS-03's first look (2) also gives the STEPS of the way in (its last sentence): not made again here",
            the_gross_pulled_and_added="see what_took_the_level_and_what_came_back"),
        how_the_counts_are_named=HOW_THE_COUNTS_ARE_NAMED, counts=counts, seconds=round(time.time() - began, 1))
    (out / f"SWING-LOWS-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], counts=receipt["counts"], seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
