"""THE BIGGER SWINGS, STEP 6, PART 2: THE JOIN TABLE. One line for every distinct start, with where each way out would first
have closed it, read at ticks and at the settled quote.

Greg's go (2026-12-26, forty-fifth session: "Take recommendations and you have my go") to write the claims and then build
the look-ahead table and the join table. WHAT IS BUILT IS SAID, BEFORE ANY JOINED RESULT EXISTED, ON ONE PAGE: markets-data
`tasks/family-research-20261022/research-union-current/the-bigger-swings-step-6-part-2-s45/THE_OPTIONS_OF_STEP_6_PART_2_20261226.md`
(third writing, commit acd5f29934da76aa91c8bfafa7dd48de3caf1ba3). This program builds that page ONE way and adds nothing to
it BUT ONE GROUP of what came after the ride exit's close, which the page does not name: 'the close itself stood below the
bail level' (so that no line is left without a group). HOW IT IS READ (his words): no right or wrong, only why and how; "We want explains it"; nothing dropped or ranked;
"Anything that goes further is better". So this program COUNTS NOTHING AS RIGHT OR WRONG AND DRAWS NO LINE: every start,
bail, hold and way out is an OPTION with its record, never a gate.

Everything is said for a BUY AT A LOW; a SELL AT A HIGH is the same trade turned over (for it low, below, above, higher,
bid, buyers mean high, above, below, lower, ask, sellers; the two lines' signs are turned with it).

THE READINGS. A TICK is a stored row of the trade day (the rows gate). THE PRINT STANDING at a tick is the last print at or
before it. THE SETTLED QUOTE is the best bid and ask on the last row of an exchange event (the row of a trade shows the
book before its event's trades took from it); an empty quote is written empty and is neither a bail nor a result. THE TWO
LINES AT A TICK are the columns `exhaustion_20s` and `dipole_60s` of the daily files' `calc-research_columns`, the very
columns a decider is handed: WITH a buy above zero, AGAINST it below zero, neither at zero or empty.

A START (the lows table of step 6, part 1, `afterwards/swing-lows/`, gives them low by low): at the low; above; higher,
under the low; higher, under the higher low; back. ONE LINE is one kind of start, one start print, one side and one bail
level's price; the lows it stands for are named on it, the earliest of them gives the readings "at the low". ITS ORIGIN
is the last row of the start print's own exchange event. Where a print of that event, after the start print, is below the
bail level, the line is kept and says so: no way out is read on it.

EVERY WAY OUT IS READ AT EVERY TICK AFTER THE ORIGIN AS IF NO OTHER EXISTED, and the first place it says close is written
(the two that read the settled quote are read at the origin as well):
  b1   THE PRINT BAIL: the first print below the bail level.
  bq   THE QUOTE BAIL: the first event's end, the origin included, where the own-side quote stands below the bail level.
  b2   THE LEVEL BREAKS AND THE SELLERS ARE BACK (his bail 2): the first tick at which the print standing is below the
       level while the 20-second line is against the trade and the 60-second dipole is not with it.
  b3   A SECOND LOWER LOW (his bail 3): after b1, the first print above the print before it (a bounce of any size), then
       the first print below the lowest print before that bounce.
  x1   THE EXIT STATE (entry X-04): the first tick at which the 20-second line is against the trade and the dipole with it.
  x2   THE RIDE EXIT (entry BS-04): the first print below the trade's highest print, where that highest print stands above
       the bail level, at which both lines are against the trade and price has come back more than half of the way up.
  x3p  THE GUARD MOVES UP, THE PRINT FORM: the first print below the guard as it stood before that print.
  x3q  THE GUARD MOVES UP, THE QUOTE FORM: the first event's end, the origin included, where the own-side quote stands
       below the guard as it stands after every print up to that event's end.
  j1   HIS RULE OR THE EXIT STATE, WHICHEVER SPEAKS FIRST: the first of b2, b3 and x1.
  j2   THE HANDOVER: until the dipole has come over to the trade b2 closes with b3 behind it; from the first tick at or
       after the origin at which the dipole is with the trade, only x1 closes.
THE GUARD begins at the bail level. The trade keeps its highest print (from the start print on) and, since that highest
print, its lowest print below it (the dip). At a print above the highest print: where there was a dip and its lowest print
is above the guard, that lowest print becomes the guard; then the print becomes the highest print and the dip is empty.

WHAT CAME OF A TRADE is read AT THE SETTLED QUOTE from the origin to the end of the closing tick's own exchange event: the
own-side quote's change and the other-side quote's change, EACH ITS OWN, in whole price steps, the trade's way counted up;
the print-to-print figure stands beside. NO FILL IS ASSUMED and none is in any figure: a buy opened by taking at the ask
and closed by taking at the bid stands lower than the own-side quote's change by the gap at the origin, so "one step above"
is not a trade that made a step. How long is written in seconds, ticks, exchange events and prints side by side.

THE RECORD OF THE HOLDS AND THE RIDE EXIT (the page's section 6) is counted beside, on the stored table of step 4
(`afterwards/swing-rides/`), once for each swing and print, the two lines' sides taken from step 3's line of the same
print and turned to with / against the ride.

WHEN A COLUMN IS KNOWN is on every column of the receipt. The table lies in `afterwards/` and is never handed to a decider
as it is. No line is made here: the 20-second and 60-second lines are the stored ones. Each trade day its own, each way its
own, each kind of start its own. Gross: no order, fill, fee or cost. Trade day 2023-10-18 is refused before anything of it
is read.

    python3 -m root.swing_trades <trade day> --rows <the trade day's daily files> --out <a folder outside them>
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
from . import swing_bails as SB
from . import swing_candidates as SC
from . import swing_lows as SL
from . import swing_turns as ST
from .look_ahead import TENTHS, _tenths
from .price_swings import NS_PER_SECOND, parse_trade_day
from .swing_bails import _first
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-trades/"
WHY_PLACE = "where a way out closed a trade, and that it never did, are known only later than the start"
PAGE = ("markets-data tasks/family-research-20261022/research-union-current/the-bigger-swings-step-6-part-2-s45/"
        "THE_OPTIONS_OF_STEP_6_PART_2_20261226.md, third writing, commit acd5f29934da76aa91c8bfafa7dd48de3caf1ba3, sha256 "
        "556c2061f6862b344d760239a3278a7423fce196f9aa237fc2d0b74c9b1de4da")
SOURCE = ("root.swing_trades over the stored tape trades, the stored rows' exchange events and best quotes, the decider's two line "
          "columns (calc-research_columns: exhaustion_20s, dipole_60s), the placed lows table of step 6, part 1 (afterwards/swing-lows/), "
          "step 3's table (afterwards/swing-candidates/) and, for the record of the holds, step 4's table (afterwards/swing-rides/)")
KINDS = {"at_the_low": "at the low", "above": "above", "higher_under_the_low": "higher, under the low",
         "higher_under_the_higher_low": "higher, under the higher low", "back": "back"}
ORDER = list(KINDS)
START_OF = {prefix: start for prefix, start, _ in SL.SETS}
STANDS = SB.STANDS                                     # with the trade / against the trade / at zero or empty
CLOSED, AT_THE_ORIGIN, OPEN = "closed", "closed at the origin", "open at the end of the trade day"
NO_LIFE = "no life at the quote: the own-side quote stood below the bail level at the origin"
RESULTS = ("above", "unchanged", "below", OPEN, "no own-side quote")
NO_START = "no start: its level broke inside the start's own event"
SPOKE = dict(b2="bail 2", b3="bail 3", x1="the exit state")
THEN = ("a new high of the ride", "a print below the bail level", "neither by the trade day's end", "the close itself stood below the bail level")
WAYS_OUT = (
    ("b1", "THE PRINT BAIL: the first print after the origin below the bail level (a print AT the level is not a bail)"),
    ("bq", "THE QUOTE BAIL: the first event's end, the origin included, where the own-side quote stands below the bail level (an "
           "event's end with no own-side quote is no reading)"),
    ("b2", "BAIL 2, THE LEVEL BREAKS AND THE SELLERS ARE BACK: the first tick after the origin at which the print standing is below the "
           "bail level while the 20-second line is against the trade and the 60-second dipole is not with it (against, at zero or empty)"),
    ("b3", "BAIL 3, A SECOND LOWER LOW: after the print bail, the first print above the print before it (a bounce of any size), then the "
           "first print below the lowest print before that bounce"),
    ("x1", "THE EXIT STATE (entry X-04): the first tick after the origin at which the 20-second line is against the trade and the "
           "60-second dipole is with it"),
    ("x2", "THE RIDE EXIT (entry BS-04): the first print after the origin that stands below the trade's highest print (from the start "
           "print on), where that highest print stands above the bail level, at which both lines are against the trade and price has "
           "come back MORE THAN HALF of the way up (highest minus print is greater than print minus bail level)"),
    ("x3p", "THE GUARD MOVES UP, THE PRINT FORM: the first print after the origin below the guard as it stood before that print"),
    ("x3q", "THE GUARD MOVES UP, THE QUOTE FORM: the first event's end, the origin included, where the own-side quote stands below the "
            "guard as it stands after every print up to that event's end"),
    ("j1", "HIS RULE OR THE EXIT STATE, WHICHEVER SPEAKS FIRST: the first of bail 2, bail 3 and the exit state"),
    ("j2", "THE HANDOVER: until the dipole has come over to the trade, bail 2 closes with bail 3 behind it; from the first tick at or "
           "after the origin at which the dipole is with the trade, ONLY the exit state closes, whatever the dipole does after"),
)
OUT_NAMES = [name for name, _ in WAYS_OUT]
BAILS = ("b1", "bq", "b2", "b3")
LOWS_COLUMNS = (["low_line", "direction", "print_number", "low_price", "touch", "level_at_the_event_end", "level_size_before_the_print",
                 "level_size_at_the_event_end", "above_given", "above_print_number", "higher_given", "higher_print_number",
                 "higher_low_steps_from_the_low", "higher_first_rise_steps_from_the_low", "back_given", "back_print_number",
                 "back_deepest_steps_below_the_low"]
                + [f"{prefix}_{name}" for prefix in ORDER for name in ("bail_level_steps_from_the_low", "print_bail_print_number",
                                                                      "quote_bail_position_on_tape")])
STEP_3_COLUMNS = ["candidate", "direction", "print_position_on_tape", "seconds_fell", "steps_fell", "line20_stands", "line60_stands"]
RIDES_COLUMNS = ["direction", "print_position_on_tape", "print_is", "step_3_direction", "steps_up_so_far", "seconds_riding", "tape_trades_riding",
                 "new_high_of_the_ride", "steps_below_the_high_so_far", "the_peak", "after_the_peak", "steps_still_to_come",
                 "seconds_to_the_low_breaking"]

AT_THE_START = "at the start print's own tick: nothing of the tape later than the start print is in it"
AT_THE_ORIGIN_KNOWN = "at the origin (the last row of the start print's own exchange event): nothing of the tape later than that row is in it"
AT_ITS_TICK = "at the closing tick where it closed; that it did NOT close is known only at the trade day's end"
AT_ITS_EVENT_END = "at the end of the closing tick's own exchange event where it closed; that it did NOT close is known only at the trade day's end"
AFTERWARDS = "only afterwards"
A_KEY = "a key, never a reading"

OWN = [   # (name, what, known)
    ("trade_day", "the trade day (the page's D7: every line names where it came from)", AT_THE_START),
    ("trade_line", "A KEY: the line's number in this table, from 0, in the order of the start prints", A_KEY),
    ("kind", "THE KIND OF START: " + "; ".join(repr(w) for w in KINDS.values()), AT_THE_START),
    ("direction", "up: bought at a low; down: sold at a high (the same trade turned over)", AT_THE_START),
    ("start_print_position_on_tape", "THE START PRINT. A start is named by its kind, this print, its side and its bail level's price", AT_THE_START),
    ("start_print_number", "that print's number among the trade day's prints, from 0", AT_THE_START),
    ("start_received_ns", "that print's received time: KNOWN, the second of the start's two times (the page's B8)", AT_THE_START),
    ("start_price", "that print's price, dollars", AT_THE_START),
    ("bail_level_price", "THE BAIL LEVEL, dollars: the low for 'at the low', 'above' and 'higher, under the low'; the higher low for "
                         "'higher, under the higher low'; the deepest print of the stay below for 'back'. It is the trade's valley", AT_THE_START),
    ("start_steps_from_the_bail_level", "the start print less the bail level, in price steps (0 for 'at the low')", AT_THE_START),
    ("low_lines", "THE LOWS THE LINE STANDS FOR: their lines in the lows table (afterwards/swing-lows/), which are also their candidate "
                  "lines in step 3's table and step 5's. One start print can be the start of many lows", AT_THE_START),
    ("lows_it_stands_for", "how many", AT_THE_START),
    ("earliest_low_line", "the earliest of them: the low the readings 'at the low' on this line come from", AT_THE_START),
    ("other_kinds_at_this_print_side_and_bail_level", "the other kinds of start that share this start print, side and bail level (two "
                                                      "kinds at one print are two lines, and each names the other); empty where none", AT_THE_START),
    ("first_seen_position_on_tape", "FIRST SEEN, the first of the start's two times: where the last piece of its pattern first stood on "
                                    "the tape. The low's print for 'at the low' and 'above'; for 'higher' the higher low's print, THE FIRST print at the dip's lowest price; for "
                                    "'back' the first print at the deepest price of the stay below of the earliest low", AT_THE_START),
    ("first_seen_received_ns", "its received time", AT_THE_START),
    ("seconds_from_first_seen_to_known", "seconds from first seen to the start print (0 for 'at the low')", AT_THE_START),
    ("origin_position_on_tape", "THE ORIGIN: the last row of the start print's own exchange event. The trade begins here", AT_THE_ORIGIN_KNOWN),
    ("origin_received_ns", "its received time", AT_THE_ORIGIN_KNOWN),
    ("no_start", "empty, or " + repr(NO_START) + ": a print of the start print's own exchange event, after the start print, is below the "
                 "bail level, so no decider could act between the start and the break. The line is kept and no way out is read on it", AT_THE_ORIGIN_KNOWN),
    ("origin_best_bid", "the best bid at the origin, dollars (empty: none)", AT_THE_ORIGIN_KNOWN),
    ("origin_best_ask", "the best ask at the origin, dollars (empty: none)", AT_THE_ORIGIN_KNOWN),
    ("origin_own_quote_steps_from_the_bail_level", "the own-side quote at the origin less the bail level, in price steps (below zero: it "
                                                   "already stands below the level)", AT_THE_ORIGIN_KNOWN),
    ("origin_other_quote_steps_from_the_bail_level", "the other-side quote at the origin less the bail level, in price steps", AT_THE_ORIGIN_KNOWN),
    ("origin_own_quote_size", "the size at the best own-side quote at the origin", AT_THE_ORIGIN_KNOWN),
    ("origin_other_quote_size", "the size at the best other-side quote at the origin", AT_THE_ORIGIN_KNOWN),
    ("origin_line20", "the 20-second line at the origin: " + "; ".join(repr(w) for w in STANDS.values()), AT_THE_ORIGIN_KNOWN),
    ("origin_line60", "the 60-second dipole at the origin, said the same way", AT_THE_ORIGIN_KNOWN),
    ("seconds_left_in_the_trade_day", "THE CLOCK: seconds from the origin to 17:00 Eastern, the trade day's close", AT_THE_ORIGIN_KNOWN),
    ("prints_in_the_20_seconds_up_to_the_start", "THE TAPE'S SPEED (the page's C6): the prints received in the 20 seconds up to and "
                                                 "with the start print (the 20-second line's own span)", AT_THE_START),
    ("prints_in_the_60_seconds_up_to_the_start", "the same over the 60 seconds of the dipole's span", AT_THE_START),
    ("start_earlier_lows_unbroken", "THE PAGE'S A8, said one way: the lows of the lows table, of the trade's way, printed BEFORE the start "
                                    "print, under whose price no print has come up to and including it. A LEAD WITH NO MECHANISM OFFERED "
                                    "YET; it and the next figure but two are mostly one reading, and a trade day has only one low", AT_THE_START),
    ("start_earlier_lows_unbroken_distinct_prices", "at how many distinct prices they stand", AT_THE_START),
    ("start_earlier_lows_unbroken_the_trades_own", "how many of them are the trade's own: the lows the line stands for and the lows at "
                                                   "its bail level's price. Beneath the trade is the one less the other", AT_THE_START),
    ("start_steps_above_the_trade_days_low_so_far", "the start print less the lowest print of the trade day BEFORE it, in price steps "
                                                    "(below zero at a print that is itself a new low of the trade day; empty at the trade "
                                                    "day's first print)", AT_THE_START),
    ("start_place_in_the_trade_days_range_so_far", "the same figure over the highest less the lowest print before the start print (empty "
                                                   "where they are one price)", AT_THE_START),
    ("low_level_at_the_event_end", "of the earliest low: the level's word at the end of the low's own exchange event (the lows table's "
                                   "`level_at_the_event_end`). For 'at the low' that event's end is the origin", AT_THE_ORIGIN_KNOWN),
    ("low_level_size_before_the_print", "of the earliest low: the size at the low's price on the own side before its print (the lows "
                                        "table's column)", AT_THE_START),
    ("low_level_size_at_the_event_end", "of the earliest low: the size there at the end of the low's own event", AT_THE_ORIGIN_KNOWN),
    ("low_seconds_of_the_way_in", "of the earliest low: step 3's `seconds_fell` of its own candidate line", AT_THE_START),
    ("low_steps_of_the_way_in", "of the earliest low: step 3's `steps_fell` of its own candidate line", AT_THE_START),
    ("dipole_with_at_the_origin", "true where the 60-second dipole is with the trade at the origin itself", AT_THE_ORIGIN_KNOWN),
    ("dipole_first_with_position_on_tape", "the first tick at or after the origin at which the dipole is with the trade (empty: none by "
                                           "the trade day's end). From it on the handover lets only the exit state close", AT_ITS_TICK),
    ("dipole_first_with_seconds_from_the_origin", "seconds from the origin to it", AT_ITS_TICK),
]
PER_OUT = [   # for each way out
    ("", "{what}. One of: " + "; ".join(repr(w) for w in (CLOSED, AT_THE_ORIGIN, NO_LIFE, OPEN)) + "; empty on a line that is no start", AT_ITS_TICK),
    ("_position_on_tape", "THE CLOSING TICK", AT_ITS_TICK),
    ("_received_ns", "its received time", AT_ITS_TICK),
    ("_print_position_on_tape", "the print standing at the closing tick", AT_ITS_TICK),
    ("_print_steps_from_the_start", "FROM PRINT TO PRINT: that print less the start print, in price steps, the trade's way counted up", AT_ITS_TICK),
    ("_event_end_position_on_tape", "the last row of the closing tick's own exchange event", AT_ITS_EVENT_END),
    ("_own_quote_steps_from_the_origin", "AT THE SETTLED QUOTE: the own-side quote at that event's end less the own-side quote at the "
                                         "origin, in price steps, the trade's way counted up (empty where either is empty). IT IS NOT A "
                                         "TRADE'S RESULT: a trade opened by taking at the other-side quote stands lower by the gap at the origin", AT_ITS_EVENT_END),
    ("_other_quote_steps_from_the_origin", "the other-side quote's change, read the same way", AT_ITS_EVENT_END),
    ("_result", "the own-side quote's change in one of five groups: " + "; ".join(repr(w) for w in RESULTS) + ". IT IS NOT A TRADE'S RESULT "
                "(see `_own_quote_steps_from_the_origin`). A line that closed AT the origin (the quote bail's 'no life at the quote', the "
                "guard's quote form 'closed at the origin') carries 'unchanged' here by what it is; the receipt's counts by this change "
                "leave those lines out and count them apart, so a count of the raw column holds more 'unchanged' than the receipt", AT_ITS_EVENT_END),
    ("_line20", "the 20-second line at the closing tick", AT_ITS_TICK),
    ("_line60", "the 60-second dipole at the closing tick", AT_ITS_TICK),
    ("_seconds_from_the_origin", "HOW LONG, SIDE BY SIDE: seconds from the origin to the closing tick", AT_ITS_TICK),
    ("_ticks_from_the_origin", "ticks (stored rows) from the origin to the closing tick", AT_ITS_TICK),
    ("_exchange_events_from_the_origin", "exchange events from the origin's to the closing tick's", AT_ITS_TICK),
    ("_prints_from_the_origin", "prints after the origin up to and with the closing tick", AT_ITS_TICK),
]
PER_BAIL = [   # for each of the four bails: the page's A8 read again at the bail's place
    ("_earlier_lows_unbroken", "A8 AGAIN AT THE BAIL'S PLACE: the lows of the trade's way printed before the print standing there, under "
                               "whose price no print has come up to and including it", AT_ITS_TICK),
    ("_earlier_lows_unbroken_distinct_prices", "at how many distinct prices they stand", AT_ITS_TICK),
    ("_steps_above_the_trade_days_low_so_far", "the print standing there less the lowest print of the trade day before it, in price steps", AT_ITS_TICK),
    ("_place_in_the_trade_days_range_so_far", "the same figure over the highest less the lowest print before it", AT_ITS_TICK),
]
EXTRA = [
    ("b2_by_the_clock_received_ns", "BESIDE THE TICK: the moment bail 2's state first held with the print standing below the bail level AT ANY "
                                    "PLACE ON THE TAPE after the origin (every print and every moment trades leave a line's span, as entry "
                                    "BS-05 read it). A decider is asked at ticks, so the tick is the place; this is written beside", AT_ITS_TICK),
    ("b2_by_the_clock_seconds_before_the_tick", "seconds from that moment to bail 2's closing tick (0 where they are one moment)", AT_ITS_TICK),
    ("x2_ride_high_steps_from_the_start", "the trade's highest print at the ride exit's close less the start print, in price steps", AT_ITS_TICK),
    ("x2_then", "WHAT CAME AFTER THE RIDE EXIT'S CLOSE, whichever came first: " + "; ".join(repr(w) for w in THEN), AFTERWARDS),
    ("x3p_guard_moves", "how many times the guard had moved up before the print form's close (or by the trade day's end)", AT_ITS_TICK),
    ("x3p_guard_steps_from_the_bail_level", "the guard at that close less the bail level, in price steps", AT_ITS_TICK),
    ("x3q_guard_moves", "how many times the guard had moved up at the quote form's close (or by the trade day's end)", AT_ITS_EVENT_END),
    ("x3q_guard_steps_from_the_bail_level", "the guard at that close less the bail level, in price steps", AT_ITS_EVENT_END),
    ("j1_spoke", "WHICH PIECE OR PIECES SPOKE at J1's closing tick: " + ", ".join(repr(w) for w in SPOKE.values()) + "; a tie is named "
                 "by all that spoke, never given to one of them", AT_ITS_TICK),
    ("j2_spoke", "which piece or pieces spoke at the handover's closing tick, said the same way", AT_ITS_TICK),
]
COLUMNS = (OWN + [(f"{name}{tail}", what.format(what=said) if tail == "" else f"{name}: {what}", known)
                  for name, said in WAYS_OUT for tail, what, known in PER_OUT]
           + [(f"{name}{tail}", what, known) for name in BAILS for tail, what, known in PER_BAIL] + EXTRA)
NAMES = [name for name, _, _ in COLUMNS]
KNOWN = {name: known for name, _, known in COLUMNS}


def lines_at_the_ticks(rows_folder: Path, day: str, r: dict) -> tuple:
    """The decider's two line columns at every tick of the trade day (empty: not a number): the columns are stored for every
    row of the daily files, and only the rows the rows gate passes are taken, each found by its place on the tape."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    parts = sorted(Path(rows_folder).glob(f"calc-research_columns-{day}-part*.parquet"))
    checks.need(bool(parts), "the research columns of the trade day are not beside the rows")
    t = pa.concat_tables([pq.read_table(p, columns=["position_on_tape", "exhaustion_20s", "dipole_60s"]) for p in parts])
    position = t.column("position_on_tape").to_numpy()
    at = np.searchsorted(position, r["position"])
    checks.need(bool(np.all(np.diff(position) > 0)) and bool(np.all(at < len(position))) and np.array_equal(position[np.minimum(at, len(position) - 1)], r["position"]),
                "a row of the trade day has no line in the research columns")
    return tuple(t.column(name).to_numpy(zero_copy_only=False).astype(float)[at] for name in ("exhaustion_20s", "dipole_60s"))


def prepared(s: dict, r: dict, e20: np.ndarray, d60: np.ndarray, lows: dict) -> dict:
    """Everything the walk reads, each way its own: the mirrored prints and settled quotes of `root.swing_lows.by_way`, the
    print standing at every tick, the two lines' sides at every tick, the ticks and the tape's places at which each state
    holds, and the lows of each way with where each broke."""
    ways = SL.by_way(s, r)
    row, total = ways["row"], len(r["position"])
    ways["standing"] = np.searchsorted(row, np.arange(total), "right") - 1    # the print standing at every tick (-1: none yet)
    places = SB.tape_places(s)
    ways["places"] = dict(print=places["print"], leaving=places["leaving"], moment=places["moment"], key=2 * places["print"] + places["leaving"])
    direction = np.array(lows["direction"], object)
    for sd in (1, -1):
        w = ways[sd]
        q = w["q"]
        s20 = np.where(np.isnan(e20), 0, np.sign(sd * e20)).astype(np.int8)
        s60 = np.where(np.isnan(d60), 0, np.sign(sd * d60)).astype(np.int8)
        back = np.flatnonzero((s20 == -1) & (s60 != 1) & (ways["standing"] >= 0))
        clock = np.flatnonzero((places["side"]["line20"] * sd == -1) & (places["side"]["line60"] * sd != 1))
        mine = np.flatnonzero(direction == ("up" if sd == 1 else "down"))
        prints = np.array(lows["print_number"], np.int64)[mine]
        first = np.array(lows["touch"], np.int64)[mine] == 1
        checks.need(bool(np.all(np.diff(prints) > 0)), "the lows of one way are not in tape order")
        by_price = {}
        for k in prints.tolist():
            by_price.setdefault(int(q[k]), []).append(k)
        w.update(s20=s20, s60=s60, back=back, back_q=q[ways["standing"][back]], exit=np.flatnonzero((s20 == -1) & (s60 == 1)),
                 with60=np.flatnonzero(s60 == 1), both_against=(s20 == -1) & (s60 == -1), clock=clock, clock_q=q[places["print"][clock]],
                 up=np.flatnonzero(np.r_[False, q[1:] > q[:-1]]),
                 lowest_before=np.r_[q[:1], np.minimum.accumulate(q)[:-1]], highest_before=np.r_[q[:1], np.maximum.accumulate(q)[:-1]],
                 low_prints=prints, low_broke=np.sort(w["after"][prints]), first_prints=prints[first], first_broke=np.sort(w["after"][prints[first]]),
                 lows_by_price=by_price, q_list=q.tolist(), own_list=np.where(np.isnan(w["own"]), np.inf, w["own"]).tolist())
    ways["eop_list"] = ways["end_of_print"].tolist()
    return ways


def the_starts(lows: dict, ways: dict) -> list:
    """Every distinct start: one for a kind of start, a start print, a side and a bail level's price, with the lows it
    stands for (the earliest first), in the order of the start prints."""
    found = {}
    checks.need(lows["low_line"] == list(range(len(lows["low_line"]))), "the lows table's lines are not numbered from 0 in order")
    for i in range(len(lows["low_line"])):
        sd = PS.WAYS[lows["direction"][i]]
        k = lows["print_number"][i]
        low = int(ways[sd]["q"][k])
        checks.need(low == sd * int(round(lows["low_price"][i] * PS.STEPS_PER_DOLLAR)), "a low of the lows table is not at its print's price")
        for prefix in ORDER:
            start = START_OF[prefix]
            if start != "at_the_low" and not lows[f"{start}_given"][i]:
                continue
            p = k if start == "at_the_low" else lows[f"{start}_print_number"][i]
            found.setdefault((p, ORDER.index(prefix), -sd, low + lows[f"{prefix}_bail_level_steps_from_the_low"][i]), []).append(i)
    out = []
    for (p, kind, minus_sd, level) in sorted(found):
        out.append(dict(p=int(p), prefix=ORDER[kind], sd=-minus_sd, level=int(level), lows=found[(p, kind, minus_sd, level)]))
    return out


def lows_standing(w: dict, at: int) -> tuple:
    """THE PAGE'S A8 (a) at print `at`: how many lows of the way printed before it still stand unbroken (no print below
    their price up to and including it), and at how many distinct prices (the levels: the first touches)."""
    return (int(np.searchsorted(w["low_prints"], at, "left")) - int(np.searchsorted(w["low_broke"], at, "right")),
            int(np.searchsorted(w["first_prints"], at, "left")) - int(np.searchsorted(w["first_broke"], at, "right")))


def above_the_low_so_far(w: dict, at: int) -> tuple:
    """THE PAGE'S A8 (b) at print `at`: the print less the lowest print of the trade day before it, in steps, and its place in
    the range of the prints before it (empty at the first print; the place empty where that range is one price)."""
    if at == 0:
        return None, None
    lowest, highest = int(w["lowest_before"][at]), int(w["highest_before"][at])
    steps = int(w["q"][at]) - lowest
    return steps, (steps / (highest - lowest) if highest > lowest else None)


def ride_exit(w: dict, row: np.ndarray, p: int, origin: int, level: int):
    """X2: the first print after the origin below the trade's highest print, that highest print above the bail level, at
    which both lines are against the trade and price is back more than half: (the print, the highest print) or None."""
    q, n = w["q"], len(w["q"])
    high, lo, width = int(q[p]), p + 1, 64
    while lo < n:
        piece = q[lo:lo + width]
        highest = np.maximum(np.maximum.accumulate(piece), high)             # the trade's highest print up to and with each print
        rows = row[lo:lo + width]
        hit = np.flatnonzero((piece < highest) & (highest > level) & (2 * piece < highest + level) & w["both_against"][rows] & (rows > origin))
        if len(hit):
            return lo + int(hit[0]), int(highest[hit[0]])
        high, lo, width = int(highest[-1]), lo + width, width * 2
    return None


def the_guard(w: dict, eop: list, p: int, settled: int, level: int, events: int):
    """X3, both forms, by one walk along the prints from the start print: for the print form (the print, the guard's moves
    before it, the guard) and for the quote form (the event's end among the events' ends, the moves, the guard), each None
    where it never closed; and the moves and the guard at the trade day's end."""
    q, own, n = w["q_list"], w["own_list"], len(w["q_list"])
    state = [level, q[p], None, 0]                         # the guard, the highest print, the dip's lowest print, the guard's moves

    def book(v):
        if v > state[1]:
            if state[2] is not None and state[2] > state[0]:
                state[0], state[3] = state[2], state[3] + 1
            state[1], state[2] = v, None
        elif v < state[1] and (state[2] is None or v < state[2]):
            state[2] = v
    j = p + 1
    while j < n and eop[j] == settled:                     # the prints of the start's own event after the start print: the bookkeeping only
        book(q[j])
        j += 1
    by_print = by_quote = None
    if own[settled] < state[0]:                            # AT THE ORIGIN the guard is as it stands after those prints
        by_quote = (settled, state[3], state[0])
    nxt = settled + 1
    while j < n and (by_print is None or by_quote is None):
        e = eop[j]
        if by_quote is None and e > nxt and min(own[nxt:e]) < state[0]:      # the events' ends between two prints: the guard as the prints before left it
            by_quote = (next(i for i in range(nxt, e) if own[i] < state[0]), state[3], state[0])
        while j < n and eop[j] == e:                        # the prints of this event, each against the guard as it stood before it
            if by_print is None and q[j] < state[0]:
                by_print = (j, state[3], state[0])
            book(q[j])
            j += 1
        if by_quote is None and own[e] < state[0]:          # this event's own end: the guard after every print of it
            by_quote = (e, state[3], state[0])
        nxt = e + 1
    if by_quote is None and nxt < events and min(own[nxt:events]) < state[0]:    # the events' ends after the trade day's last print
        by_quote = (next(i for i in range(nxt, events) if own[i] < state[0]), state[3], state[0])
    return by_print, by_quote, (state[3], state[0])


def trades(day: str, s: dict, r: dict, ways: dict, lows: dict, step3: dict, closes: int) -> list:
    """One line a distinct start: the columns of COLUMNS."""
    ends, row, eop, standing = ways["ends"], ways["row"], ways["end_of_print"], ways["standing"]
    n, events = ways["n"], len(ways["ends"])
    position, received, at = r["position"], r["received"], s["time"].astype(np.int64)
    places = ways["places"]
    made = the_starts(lows, ways)
    shared = {}
    for number, t in enumerate(made):
        shared.setdefault((t["p"], t["sd"], t["level"]), []).append(t["prefix"])
    dollars = lambda steps: None if np.isnan(steps) else float(steps) / PS.STEPS_PER_DOLLAR
    whole = lambda value: None if value is None or np.isnan(value) else int(value)
    out = []
    for number, t in enumerate(made):
        p, sd, level, prefix, mine = t["p"], t["sd"], t["level"], t["prefix"], t["lows"]
        w = ways[sd]
        q, own, other = w["q"], w["own"], w["other"]
        first = mine[0]
        k = lows["print_number"][first]                     # the earliest low's print
        settled = int(eop[p])
        origin = int(ends[settled])
        f = {name: None for name in NAMES}
        # FIRST SEEN: where the last piece of the pattern first stood on the tape
        start = START_OF[prefix]
        if start in ("at_the_low", "above"):
            seen = k
        elif start == "higher":
            a = int(ways["next_other"][k])
            run = q[a:p]
            top = a + int(np.argmax(run))                   # the first print at the highest price before the start print
            seen = top + int(np.argmin(q[top:p]))           # the first print at the dip's lowest price: the higher low
            low = int(q[k])
            checks.need(int(q[seen]) - low == lows["higher_low_steps_from_the_low"][first] and int(q[top]) - low == lows["higher_first_rise_steps_from_the_low"][first],
                        f"line {number}: the higher low found here is not the lows table's")
        else:
            broke = int(w["after"][k])
            seen = broke + int(np.argmin(q[broke:p]))       # the first print at the deepest price of the stay below
            checks.need(int(q[seen]) == level, f"line {number}: the deepest print of the stay below is not the bail level")
        checks.need(level == int(q[seen if prefix in ("higher_under_the_higher_low", "back") else k]), f"line {number}: the bail level is not its kind's")
        others = [KINDS[x] for x in shared[(p, sd, level)] if x != prefix]
        standing_lows, prices = lows_standing(w, p)
        own_lows = {lows["print_number"][i] for i in mine if lows["print_number"][i] < p and w["after"][lows["print_number"][i]] > p}
        for j in reversed(w["lows_by_price"].get(level, [])):                 # the lows at the bail level's price that stand at the start print
            if j < p:
                if w["after"][j] <= p:                      # broken by then, and so is every earlier low at that price
                    break
                own_lows.add(j)
        steps_above, place_in_range = above_the_low_so_far(w, p)
        j, no_start = p + 1, False
        while j < n and eop[j] == settled:                  # the prints of the start's own event after the start print
            no_start = no_start or bool(q[j] < level)
            j += 1
        with_at = np.searchsorted(w["with60"], origin, "left")
        with_row = int(w["with60"][with_at]) if with_at < len(w["with60"]) else None
        f.update(
            trade_day=day, trade_line=number, kind=KINDS[prefix], direction="up" if sd == 1 else "down",
            start_print_position_on_tape=int(s["position"][p]), start_print_number=p, start_received_ns=int(at[p]), start_price=float(s["price"][p]),
            bail_level_price=sd * level / PS.STEPS_PER_DOLLAR, start_steps_from_the_bail_level=int(q[p]) - level,
            low_lines=[int(i) for i in mine], lows_it_stands_for=len(mine), earliest_low_line=int(first),
            other_kinds_at_this_print_side_and_bail_level="; ".join(others),
            first_seen_position_on_tape=int(s["position"][seen]), first_seen_received_ns=int(at[seen]),
            seconds_from_first_seen_to_known=(int(at[p]) - int(at[seen])) / NS_PER_SECOND,
            origin_position_on_tape=int(position[origin]), origin_received_ns=int(received[origin]), no_start=NO_START if no_start else "",
            origin_best_bid=dollars(r["best_bid"][origin]), origin_best_ask=dollars(r["best_ask"][origin]),
            origin_own_quote_steps_from_the_bail_level=None if np.isnan(own[settled]) else int(own[settled]) - level,
            origin_other_quote_steps_from_the_bail_level=None if np.isnan(other[settled]) else int(other[settled]) - level,
            origin_own_quote_size=whole(w["own_size"][origin]), origin_other_quote_size=whole(w["other_size"][origin]),
            origin_line20=STANDS[int(w["s20"][origin])], origin_line60=STANDS[int(w["s60"][origin])],
            seconds_left_in_the_trade_day=(closes - int(received[origin])) / NS_PER_SECOND,
            prints_in_the_20_seconds_up_to_the_start=p + 1 - int(np.searchsorted(at, at[p] - 20 * NS_PER_SECOND, "right")),
            prints_in_the_60_seconds_up_to_the_start=p + 1 - int(np.searchsorted(at, at[p] - 60 * NS_PER_SECOND, "right")),
            start_earlier_lows_unbroken=standing_lows, start_earlier_lows_unbroken_distinct_prices=prices,
            start_earlier_lows_unbroken_the_trades_own=len(own_lows),
            start_steps_above_the_trade_days_low_so_far=steps_above, start_place_in_the_trade_days_range_so_far=place_in_range,
            low_level_at_the_event_end=lows["level_at_the_event_end"][first], low_level_size_before_the_print=lows["level_size_before_the_print"][first],
            low_level_size_at_the_event_end=lows["level_size_at_the_event_end"][first],
            low_seconds_of_the_way_in=step3["seconds_fell"][first], low_steps_of_the_way_in=step3["steps_fell"][first],
            dipole_with_at_the_origin=bool(w["s60"][origin] == 1),
            dipole_first_with_position_on_tape=None if with_row is None else int(position[with_row]),
            dipole_first_with_seconds_from_the_origin=None if with_row is None else (int(received[with_row]) - int(received[origin])) / NS_PER_SECOND)
        if no_start:
            out.append(f)
            continue

        def close(name, tick, word=CLOSED):                 # everything of a close that is known at its tick and at its event's end
            if tick is None:
                f[name], f[f"{name}_result"] = OPEN, OPEN
                return
            e, j = int(np.searchsorted(ends, tick, "left")), int(standing[tick])
            change = lambda a, b: None if np.isnan(a) or np.isnan(b) else int(b - a)
            moved = change(own[settled], own[e])
            f.update({name: word, f"{name}_position_on_tape": int(position[tick]), f"{name}_received_ns": int(received[tick]),
                      f"{name}_print_position_on_tape": int(s["position"][j]), f"{name}_print_steps_from_the_start": int(q[j] - q[p]),
                      f"{name}_event_end_position_on_tape": int(position[ends[e]]),
                      f"{name}_own_quote_steps_from_the_origin": moved, f"{name}_other_quote_steps_from_the_origin": change(other[settled], other[e]),
                      f"{name}_result": RESULTS[4] if moved is None else RESULTS[0] if moved > 0 else RESULTS[1] if moved == 0 else RESULTS[2],
                      f"{name}_line20": STANDS[int(w["s20"][tick])], f"{name}_line60": STANDS[int(w["s60"][tick])],
                      f"{name}_seconds_from_the_origin": (int(received[tick]) - int(received[origin])) / NS_PER_SECOND,
                      f"{name}_ticks_from_the_origin": int(tick) - origin, f"{name}_exchange_events_from_the_origin": e - settled,
                      f"{name}_prints_from_the_origin": j - int(standing[origin])})
            if name in BAILS:                               # the page's A8 again, at the print standing at the bail's place
                there, distinct = lows_standing(w, j)
                above, place = above_the_low_so_far(w, j)
                f.update({f"{name}_earlier_lows_unbroken": there, f"{name}_earlier_lows_unbroken_distinct_prices": distinct,
                          f"{name}_steps_above_the_trade_days_low_so_far": above, f"{name}_place_in_the_trade_days_range_so_far": place})

        tick_of = {}
        # B1, the print bail, and BQ, the quote bail: the lows table holds both for the same start and bail level
        j1 = _first(q, p + 1, lambda v: v < level)
        tick_of["b1"] = int(row[j1]) if j1 < n else None
        checks.need(lows[f"{prefix}_print_bail_print_number"][first] == (j1 if j1 < n else None), f"line {number}: the print bail is not the lows table's")
        under = _first(own, settled, lambda v: v < level)
        tick_of["bq"] = int(ends[under]) if under < events else None
        checks.need(lows[f"{prefix}_quote_bail_position_on_tape"][first] == (int(position[ends[under]]) if under < events else None),
                    f"line {number}: the quote bail is not the lows table's")
        close("b1", tick_of["b1"])
        close("bq", tick_of["bq"], NO_LIFE if under == settled else CLOSED)
        # B2: the print standing below the level while the 20-second line is against and the dipole not with, at a tick after the origin
        i = _first(w["back_q"], int(np.searchsorted(w["back"], origin, "right")), lambda v: v < level)
        tick_of["b2"] = int(w["back"][i]) if i < len(w["back"]) else None
        close("b2", tick_of["b2"])
        j0, key = int(standing[origin]), places["key"]      # beside it, the same state at any place on the tape after the origin
        lo, hi = int(np.searchsorted(key, 2 * j0 + 1, "left")), int(np.searchsorted(key, 2 * j0 + 1, "right"))
        after_origin = lo + int(np.searchsorted(places["moment"][lo:hi], received[origin], "right"))
        i = _first(w["clock_q"], int(np.searchsorted(w["clock"], after_origin, "left")), lambda v: v < level)
        if i < len(w["clock"]):
            moment = int(places["moment"][w["clock"][i]])
            f["b2_by_the_clock_received_ns"] = moment
            if tick_of["b2"] is not None:
                f["b2_by_the_clock_seconds_before_the_tick"] = (int(received[tick_of["b2"]]) - moment) / NS_PER_SECOND
        # B3: after the print bail, a bounce of any size, then a print below the lowest print before the bounce
        tick_of["b3"] = None
        if j1 < n:
            u = int(np.searchsorted(w["up"], j1, "right"))
            if u < len(w["up"]):
                j3 = int(w["after"][int(w["up"][u]) - 1])
                if j3 < n:
                    tick_of["b3"] = int(row[j3])
        close("b3", tick_of["b3"])
        # X1, the exit state
        i = int(np.searchsorted(w["exit"], origin, "right"))
        tick_of["x1"] = int(w["exit"][i]) if i < len(w["exit"]) else None
        close("x1", tick_of["x1"])
        # X2, the ride exit, and what came after its close
        found = ride_exit(w, row, p, origin, level)
        close("x2", None if found is None else int(row[found[0]]))
        if found is not None:
            j, high = found
            higher, lower = _first(q, j + 1, lambda v: v > high), _first(q, j + 1, lambda v: v < level)
            f.update(x2_ride_high_steps_from_the_start=high - int(q[p]),
                     x2_then=THEN[3] if q[j] < level else THEN[2] if higher == n and lower == n else THEN[0] if higher < lower else THEN[1])
        # X3, the guard that moves up, both forms
        by_print, by_quote, at_the_end = the_guard(w, ways["eop_list"], p, settled, level, events)
        close("x3p", None if by_print is None else int(row[by_print[0]]))
        close("x3q", None if by_quote is None else int(ends[by_quote[0]]), AT_THE_ORIGIN if by_quote is not None and by_quote[0] == settled else CLOSED)
        for name, got in (("x3p", by_print), ("x3q", by_quote)):
            moves, guard = at_the_end if got is None else got[1:]
            f.update({f"{name}_guard_moves": moves, f"{name}_guard_steps_from_the_bail_level": guard - level})
        # J1: the first of bail 2, bail 3 and the exit state; J2: the handover
        def first_of(names):
            ticks = [tick_of[x] for x in names if tick_of[x] is not None]
            if not ticks:
                return None, ""
            tick = min(ticks)
            return tick, " and ".join(SPOKE[x] for x in names if tick_of[x] == tick)
        tick, spoke = first_of(("b2", "b3", "x1"))
        close("j1", tick)
        f["j1_spoke"] = spoke
        before = {x: tick_of[x] if tick_of[x] is not None and (with_row is None or tick_of[x] < with_row) else None for x in ("b2", "b3")}
        ticks = [v for v in before.values() if v is not None]
        if ticks:                                           # before the dipole has come over: bail 2 with bail 3 behind it
            tick = min(ticks)
            spoke = " and ".join(SPOKE[x] for x in ("b2", "b3") if before[x] == tick)
        else:                                               # from then on only the exit state (it cannot speak before the dipole is with the trade)
            tick, spoke = tick_of["x1"], SPOKE["x1"] if tick_of["x1"] is not None else ""
        close("j2", tick)
        f["j2_spoke"] = spoke
        out.append(f)
    return out


def _spread(values) -> list:
    return _tenths([np.nan if v is None else v for v in values])


def counts_of(made: list) -> dict:
    """THE COUNTS, each way its own and each kind of start its own (the kinds are never added together: that would count
    one print more than once), nothing averaged and nothing ranked. Each record is laid twice: counted once for each
    distinct start, and beside it once for every low the starts stand for."""
    out = {}
    for direction in PS.WAYS:
        out[direction] = {}
        for prefix in ORDER:
            lines = [f for f in made if f["direction"] == direction and f["kind"] == KINDS[prefix]]
            alive = [f for f in lines if not f["no_start"]]
            cell = dict(distinct_starts=len(lines), the_lows_they_stand_for=sum(f["lows_it_stands_for"] for f in lines),
                        no_start_its_level_broke_inside_the_starts_own_event=len(lines) - len(alive),
                        the_dipole_was_with_the_trade_at_the_origin=sum(1 for f in alive if f["dipole_with_at_the_origin"]),
                        the_dipole_never_came_over_by_the_trade_days_end=sum(1 for f in alive if f["dipole_first_with_position_on_tape"] is None),
                        ways_out={})
            for name in OUT_NAMES:
                shut = [f for f in alive if f[name] == CLOSED]
                rec = dict(by_how_it_ended={word: sum(1 for f in alive if f[name] == word) for word in (CLOSED, AT_THE_ORIGIN, NO_LIFE, OPEN)},
                           the_closed_by_the_own_side_quotes_change={word: sum(1 for f in shut if f[f"{name}_result"] == word) for word in (RESULTS[0], RESULTS[1], RESULTS[2], RESULTS[4])},
                           the_same_counted_once_for_every_low={word: sum(f["lows_it_stands_for"] for f in shut if f[f"{name}_result"] == word)
                                                               for word in (RESULTS[0], RESULTS[1], RESULTS[2], RESULTS[4])},
                           own_quote_steps_in_tenths=_spread(f[f"{name}_own_quote_steps_from_the_origin"] for f in shut),
                           other_quote_steps_in_tenths=_spread(f[f"{name}_other_quote_steps_from_the_origin"] for f in shut),
                           print_steps_in_tenths=_spread(f[f"{name}_print_steps_from_the_start"] for f in shut),
                           seconds_in_tenths=_spread(f[f"{name}_seconds_from_the_origin"] for f in shut),
                           ticks_in_tenths=_spread(f[f"{name}_ticks_from_the_origin"] for f in shut),
                           exchange_events_in_tenths=_spread(f[f"{name}_exchange_events_from_the_origin"] for f in shut),
                           prints_in_tenths=_spread(f[f"{name}_prints_from_the_origin"] for f in shut))
                if name in ("j1", "j2"):
                    spoke = {}
                    for f in shut:
                        spoke[f[f"{name}_spoke"]] = spoke.get(f[f"{name}_spoke"], 0) + 1
                    rec["which_spoke"] = dict(sorted(spoke.items()))
                if name == "x2":
                    rec["what_came_after_the_close"] = {word: sum(1 for f in shut if f["x2_then"] == word) for word in THEN}
                if name in ("x3p", "x3q"):
                    rec["guard_moves_in_tenths"] = _spread(f[f"{name}_guard_moves"] for f in shut)
                if name == "b2":
                    rec["the_clock_came_earlier_than_the_tick"] = sum(1 for f in shut if (f["b2_by_the_clock_seconds_before_the_tick"] or 0) > 0)
                cell["ways_out"][name] = rec
            both = [f for f in alive if f["j1"] == CLOSED and f["j2"] == CLOSED]
            cell["j1_and_the_handover"] = dict(
                both_closed=len(both), at_the_same_tick=sum(1 for f in both if f["j1_position_on_tape"] == f["j2_position_on_tape"]),
                the_handover_later=sum(1 for f in both if f["j2_position_on_tape"] > f["j1_position_on_tape"]),
                j1_closed_and_the_handover_open=sum(1 for f in alive if f["j1"] == CLOSED and f["j2"] == OPEN))
            out[direction][KINDS[prefix]] = cell
    return out


def the_holds(rides: dict, step3: dict, s: dict) -> dict:
    """THE RECORD OF THE HOLDS AND THE RIDE EXIT (the page's section 6), on step 4's table: once for each swing and print.
    The two lines' sides are step 3's, of the same print, turned to with / against the ride. What followed a print is one
    of three: a new high of the ride came; the low broke first; neither by the trade day's end."""
    new = np.array([c == SC.KINDS[0] for c in step3["candidate"]], bool)
    code = {SC.STANDS[1]: 1, SC.STANDS[-1]: -1, SC.STANDS[0]: 0}
    key3 = np.array(step3["print_position_on_tape"], np.int64)[new] * 2 + np.array([d == "down" for d in step3["direction"]], bool)[new]
    order = np.argsort(key3)
    checks.need(len(np.unique(key3)) == len(key3), "step 3's table holds two 'a new price' lines for one print and way")
    side3 = {line: np.array([code[x] for x in step3[f"{line}_stands"]], np.int64)[new][order] for line in ("line20", "line60")}
    own_way = rides["step_3_direction"] == rides["direction"]
    key = rides["print_position_on_tape"].astype(np.int64) * 2 + (rides["step_3_direction"] == "down")
    at = np.searchsorted(key3[order], key)
    checks.need(bool(np.all(at < len(key3))) and np.array_equal(key3[order][at], key), "a print of the rides table has no line in step 3's table")
    turn = np.where(own_way, 1, -1)                         # step 3 says a side of ITS candidate's way: a higher print's is the other way
    side = {line: side3[line][at] * turn for line in side3}
    place = np.searchsorted(s["position"], rides["print_position_on_tape"])
    checks.need(np.array_equal(s["position"][place], rides["print_position_on_tape"]), "a print of the rides table is not a stored tape trade")
    moment = s["time"].astype(np.int64)
    speed = {span: place + 1 - np.searchsorted(moment, moment[place] - span * NS_PER_SECOND, "right") for span in (20, 60)}
    new_high = rides["new_high_of_the_ride"].astype(bool)
    below = rides["steps_below_the_high_so_far"] > 0
    came = ~rides["the_peak"].astype(bool) & ~rides["after_the_peak"].astype(bool)
    broke = ~came & ~np.isnan(rides["seconds_to_the_low_breaking"].astype(float))
    neither = ~came & ~broke
    half_or_less = rides["steps_below_the_high_so_far"] <= rides["steps_up_so_far"]
    lower = rides["print_is"] == "lower"
    word = {1: "with the ride", -1: "against the ride", 0: "at zero or empty"}

    def followed(pick) -> dict:
        return {"lines": int(pick.sum()), "a new high of the ride came": int((pick & came).sum()), "the low broke first": int((pick & broke).sum()),
                "neither by the trade day's end": int((pick & neither).sum())}

    def read(pick) -> dict:                                 # the page's C6: how long and how fast, side by side, for each thing that followed
        out = followed(pick)
        for name, group in (("a new high of the ride came", came), ("the low broke first", broke), ("neither by the trade day's end", neither)):
            g = pick & group
            out[f"where {name}"] = dict(
                seconds_riding_in_tenths=_tenths(rides["seconds_riding"][g]), prints_riding_in_tenths=_tenths(rides["tape_trades_riding"][g]),
                steps_still_to_come_in_tenths=_tenths(rides["steps_still_to_come"].astype(float)[g]),
                prints_in_the_20_seconds_up_to_it_in_tenths=_tenths(speed[20][g]), prints_in_the_60_seconds_up_to_it_in_tenths=_tenths(speed[60][g]))
        return out
    out = {}
    for direction in PS.WAYS:
        mine = rides["direction"] == direction
        cells = lambda pick: {f"the 20-second line {word[a]}; the dipole {word[b]}": followed(pick & (side["line20"] == a) & (side["line60"] == b))
                              for a in (1, -1, 0) for b in (1, -1, 0)}
        both_against = (side["line20"] == -1) & (side["line60"] == -1)
        h1, h2, x2 = mine & new_high & both_against, mine & below & (side["line20"] == 1) & half_or_less, mine & below & both_against & ~half_or_less
        out[direction] = {
            "lines": int(mine.sum()),
            "at a new high of the ride": dict(followed(mine & new_high), by_the_two_lines=cells(mine & new_high)),
            "at a print below the ride's high so far": {
                "back half or less": dict(followed(mine & below & half_or_less), by_the_two_lines=cells(mine & below & half_or_less),
                                          the_lower_prints_only=dict(followed(mine & below & half_or_less & lower),
                                                                     by_the_two_lines=cells(mine & below & half_or_less & lower))),
                "back more than half": dict(followed(mine & below & ~half_or_less), by_the_two_lines=cells(mine & below & ~half_or_less),
                                            the_lower_prints_only=dict(followed(mine & below & ~half_or_less & lower),
                                                                       by_the_two_lines=cells(mine & below & ~half_or_less & lower)))},
            "at a print back at the ride's high so far": followed(mine & ~new_high & ~below),
            "H1, a new high with both lines against the ride": dict(read(h1), of_them_the_peak_of_a_swing_whose_low_never_broke=int((h1 & neither).sum())),
            "H2, below the high so far, the 20-second line with the ride, back half or less": dict(read(h2), the_lower_prints_only=followed(h2 & lower)),
            "X2, below the high so far, both lines against the ride, back more than half": dict(read(x2), the_lower_prints_only=followed(x2 & lower)),
        }
    return out


HOW_THE_COUNTS_ARE_NAMED = {
    "the cells": "each way its own and each kind of start its own (the trade day is the file's). THE KINDS ARE NEVER ADDED TOGETHER: one print "
                 "can be the start of several kinds, and of 'higher' with its two bail levels. Nothing is averaged or ranked",
    "by_how_it_ended": "for each way out, read as if no other existed: closed; closed at the origin (the quote form of the guard, where the "
                       "own-side quote already stood below the guard at the origin); no life at the quote (the quote bail, where the own-side "
                       "quote already stood below the bail level at the origin: counted in no 'closed'); open at the trade day's end",
    "the_closed_by_the_own_side_quotes_change": "ONLY THE CLOSED: the own-side quote at the end of the closing tick's own exchange event "
                                                "against the own-side quote at the origin: above, unchanged, below, or no own-side quote at "
                                                "one of the two. IT IS THE OWN-SIDE QUOTE'S CHANGE, NOT A TRADE'S RESULT: no fill is assumed, and "
                                                "a trade opened by taking at the other-side quote stands lower by the gap at the origin. "
                                                "'Above' and 'below' never count the unchanged as either",
    "the_same_counted_once_for_every_low": "the same groups with each distinct start counted once for every low it stands for (the count by "
                                           "lows of the research tables): neither count is over the other",
    "the tenths": "the whole spread of the closed, never a mean: the lowest, each tenth and the highest (nearest rank), of the own-side "
                  "quote's change, the other-side quote's change, the print-to-print figure, and how long in seconds, ticks, exchange events "
                  "and prints side by side",
    "which_spoke": "for J1 and the handover: the piece or pieces that spoke at the closing tick; a tie is its own group",
    "j1_and_the_handover": "the two joined ways out side by side: they are TWO options; they differ where the dipole comes over, falls back, "
                           "and price then breaks the level with the sellers back (J1 closes there by bail 2, the handover does not)",
    "the record of the holds": "ON STEP 4'S TABLE, NOT ON THE TRADES: one line for every print at a NEW price inside every swing's life, a print "
                               "inside several swings counted in each. It is a record of RIDES, not of trades: a swing is a low's ride whether "
                               "or not a start was taken there, and two touches of one low are two swings. The ride exit also speaks at a print "
                               "at the same price as the print before and at a print below the bail level; those are on the trades' own lines "
                               "and are not in this record. THE TWO HOLDS (H1, H2) HAVE A RECORD ONLY HERE, ON THE RIDES: the join table "
                               "holds no column of a hold, so a hold at a print at the same price as the print before is counted NOWHERE "
                               "(the options page's sentence that puts H2 at a repeated price on the trades' own lines is not so, and is "
                               "not to be copied). 'A new high of the ride came' is read from two columns of that table: the print is "
                               "neither the swing's peak nor after it; the peak of a swing whose low never broke is its peak by the trade "
                               "day's end only, and is counted apart",
}


def rides_table(rows_folder: Path, day: str) -> dict:
    import pyarrow.parquet as pq
    path = Path(rows_folder) / "afterwards" / "swing-rides" / f"research-swing-rides-{day}.parquet"
    checks.need(path.is_file(), f"{path.name} is not beside the rows")
    t = pq.read_table(path, columns=RIDES_COLUMNS)
    return {name: t.column(name).to_numpy(zero_copy_only=False) for name in RIDES_COLUMNS}


def make(day: str, s: dict, r: dict, e20: np.ndarray, d60: np.ndarray, lows: dict, step3: dict, closes: int) -> list:
    """The table from the tape as handed: the check hands it a tape cut short at an exchange event's end."""
    return trades(day, s, r, prepared(s, r, e20, d60, lows), lows, step3, closes)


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
    s["by_tape_place"] = ST.by_tape_place(rows_folder, day, s)
    opens, closes = trade_day_bounds(trade_day)
    checks.need(opens <= int(s["time"][0]) and int(s["time"][-1]) < closes, "a stored trade is outside the trade day")
    r = SL.stored_rows(rows_folder, trade_day)
    e20, d60 = lines_at_the_ticks(rows_folder, day, r)
    lows = LR.table(rows_folder / "afterwards" / "swing-lows" / f"research-swing-lows-{day}.parquet", LOWS_COLUMNS)
    step3 = LR.table(rows_folder / "afterwards" / "swing-candidates" / f"research-swing-candidates-{day}.parquet", STEP_3_COLUMNS)
    made = make(day, s, r, e20, d60, lows, step3, closes)
    counts = counts_of(made)                                # before a file is written: a table that cannot be counted is not left without its receipt
    holds = the_holds(rides_table(rows_folder, day), step3, s)
    out.mkdir(parents=True, exist_ok=True)
    name = f"research-swing-trades-{day}.parquet"
    table = pa.table({column: [f[column] for f in made] for column in NAMES})
    pq.write_table(table, out / name, compression="zstd")
    receipt = dict(
        what="the bigger swings, step 6, part 2: the join table. One line for every distinct start (a kind of start, a start print, a side "
             "and a bail level's price), with where each of ten ways out would first have closed it, read at ticks and at the settled "
             "quote; and beside it the record of the holds and the ride exit on step 4's table",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: every start, bail, hold and way out is an option with its "
                       "record, never a gate; what stood, what came, and what explains each group; further is better (Greg, 2026-12-26)",
        his_go="'Take recommendations and you have my go' (Greg, 2026-12-26, forty-fifth session), to write the claims and then build the "
               "look-ahead table and the join table",
        the_page_it_builds=PAGE, trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), stored_rows_read=int(len(r["position"])), exchange_events_read=int(len(r["end_rows"])),
        lows_read=len(lows["low_line"]),
        files={name: dict(lines=len(made), columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())},
        columns=[dict(name=n, what=w, known=k) for n, w, k in COLUMNS],
        the_ways_out={n: w for n, w in WAYS_OUT},
        the_guard="it begins at the bail level. The trade keeps its highest print (from the start print on) and, since that highest "
                  "print, its lowest print below it (the dip). At a print above the highest print: where there was a dip and its lowest "
                  "print is above the guard, that lowest print becomes the guard; then the print becomes the highest print and the dip is "
                  "empty. At the origin the guard is as it stands after the prints of the start's own event from the start print on",
        no_fill_is_assumed="the own-side quote is the side a trade would be closed at by taking (the bid for a buy), the other-side quote the "
                           "side it would be opened at by taking. Which side a trade is opened or closed at is not said: both are on every "
                           "line, each quote's change its own. No order, fill, fee or cost is in any figure",
        how_the_counts_are_named=HOW_THE_COUNTS_ARE_NAMED, counts=counts, the_record_of_the_holds_and_the_ride_exit=holds,
        seconds=round(time.time() - began, 1))
    (out / f"SWING-TRADES-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
