"""THE BIGGER SWINGS, THE FITTING (entry N-27): the calls of the two stored lines, and the new columns on every start.

Greg (2026-12-26, forty-sixth session): "I want us to start spending time to see how we can stack things together and use
all of pieces of his research or your 6 steps to make extremely strong strategies. And keep them apart also for when the
stack doesn't apply. Have it both ways"; "this isn't a contest or a this or that thing, it's a this and that thing"; "Just
don't eliminate or rank or discount because something is only part of the picture". His go: "Yes to all three, you have my
go". WHAT IS BUILT IS SAID, BEFORE ANY TABLE OF IT EXISTED, ON ONE PAGE (`PAGE` below, second writing). This program builds
that page ONE way. HOW IT IS READ (his words): no right or wrong, only why and how; nothing dropped or ranked. So this
program COUNTS NOTHING AS RIGHT OR WRONG AND DRAWS NO LINE: every call, reading, hold and way out is an OPTION with its record.

Everything is said for a BUY AT A LOW and a CALL TO BUYING; a sell at a high and a call to selling are the same turned over
(every column is turned so, but the columns named `buying_less_selling` on the table of calls, which are the trade day's
own). The readings (a tick, the print standing, the settled quote, the two lines at a tick, an origin, the ten ways out, the
guard) are those of `root.swing_trades`, whose table is NOT made again: the new columns on the starts lie in a table beside
it, one line for every line of it, joined by `trade_line`. The ten ways out are written again here (`ways_out`) to be read
from a call's origin; the check runs them on every start of the join table and they must give back that table.

TWO TABLES.
  THE CALLS  one line for every line of step 3's table of kind "a line came over" (every hump of the stored 20-second line
             and of the stored 60-second line, at its first read: step 2's humps table), in step 3's order. A call before
             which the line stood on the other side since it was last on this side is A FLIP. Beside each: how it was
             brought over; its tick and whether the decider's column shows it there; THE OLD STRETCH with four figures and
             where each stands among the flips of that line already made that trade day (a number from 0 to 1, never a
             cut-off); THE COUNT OF FLIPS SO FAR in 51 forms; how far a contract moved price so far; the trade day so
             far; the look-ahead's readings at the origin; the starts its low gave; and THE TEN WAYS OUT read from the
             call's own origin with the call's low as the bail level, the count turning, the holds on its life and its
             line's first going back: THE FLIP ALONE IS A START OF ITS OWN.
  THE STARTS one line for every line of the join table: the last call of each line at or before the origin and the next
             call to the trade's side; the count of flips at the origin and THE COUNT TURNING as a way out; the
             look-ahead's twelve readings at the origin; the trade day so far; THE HOLDS ON THE TRADE'S OWN LIFE (H1, H2
             and the hold state where each way out closed); THE DIPOLE'S FIRST GOING BACK; and THE WAY BACK IN after bail 2.

WHEN A COLUMN IS KNOWN is on every column of the receipt. Both tables lie in `afterwards/` and are never handed to a
decider as they are. No line is made here: the 20-second and 60-second lines are the stored ones, and the look-ahead's
readings are made by `root.look_ahead`'s own functions. Each trade day its own, each way its own. Gross: no order, fill,
fee or cost; no mid price. Trade day 2023-10-18 is refused before anything of it is read.

    python3 -m root.swing_fitting <trade day> --rows <the trade day's daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import time
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import checks
from . import leg_renders as LR
from . import look_ahead as LA
from . import price_swings as PS
from . import swing_candidates as SC
from . import swing_lows as SL
from . import swing_trades as STR
from . import swing_turns as ST
from .price_swings import NS_PER_SECOND, parse_trade_day
from .swing_bails import _first
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-fitting/"
WHY_PLACE = "where a way out closed, what followed a hold and when the next call came are known only later than the start"
PAGE = ("markets-data tasks/family-research-20261022/research-union-current/the-fitting-s46/"
        "THE_OPTIONS_OF_THE_FITTING_SAID_EXACTLY_20261226.md (second writing, with its dated notes of 2026-12-26; read at markets-data ea4afde5)")
SOURCE = ("root.swing_fitting over the stored tape trades, the stored rows' exchange events and best quotes, the decider's two line "
          "columns (calc-research_columns: exhaustion_20s, dipole_60s), the two stored lines' reads, the placed tables of step 2 "
          "(afterwards/swing-turns/), step 3 (afterwards/swing-candidates/), step 6 (afterwards/swing-lows/, both files; "
          "afterwards/swing-trades/) and the readings of root.look_ahead made by its own functions")
LINES = ST.LINES                                       # line20: the stored 20-second line; line60: the stored 60-second dipole
A_LINE_CAME_OVER = SC.KINDS[1]
FIGURES = (("prints", "old_stretch_prints"), ("contracts", "old_stretch_contracts_its_way"),
           ("print_steps", "old_stretch_print_steps_its_way"), ("fall_into_the_low", "old_stretch_fall_into_the_low_steps"))
MEAN = "the_mean_of_the_four"
STANDING_COLUMN = {**{short: f"{column}_standing" for short, column in FIGURES}, MEAN: "old_stretch_standing_mean_of_the_four"}
STANDINGS = list(STANDING_COLUMN)
TENTHS = tuple(range(1, 10))                           # a standing's tenths 0.1 ... 0.9: GROUPS TO BE READ, none a cut-off
EVERY = "every_flip"
FORMS = [EVERY] + [form for s in STANDINGS for form in [f"{s}_at_0_{t}" for t in TENTHS] + [f"{s}_weighted"]]   # the count's 51 forms
STANDS, CLOSED, AT_THE_ORIGIN, OPEN, NO_LIFE = STR.STANDS, STR.CLOSED, STR.AT_THE_ORIGIN, STR.OPEN, STR.NO_LIFE
RESULTS, NO_START, SPOKE, THEN = STR.RESULTS, STR.NO_START, STR.SPOKE, STR.THEN
OUTS = STR.OUT_NAMES
KIND_OF = {word: prefix for prefix, word in STR.KINDS.items()}
NO_LOW = "no low: step 2 holds no low for this hump (no print stood before its first read)"
NO_TICK = "no tick of the trade day follows the call"
NOT_SEEN = "not seen at its tick: the line had left the call's side by then"
LOW_IS = ("in the old stretch", "the call's own print", "the print standing before the stretch")
HOLD_STATES = ("H1", "H2", "the ride exit's state", "none of them")
FOLLOWED = ("a new high of the trade", "a print below the bail level", "neither by the trade day's end")
GOING_BACK_THEN = FOLLOWED + ("it stood below the bail level already",)
BACK_IN = ("after bail 2 closed", "at bail 2's own tick", "before bail 2 closed", "bail 2 never closed", "the back line is no start")
BACK_OF = ("bail 2 of its low's start at the low had closed before", "at bail 2's own tick", "it had not closed", "it never closed",
           "that start is no start")
WITH = {1: "with the trade", -1: "against the trade", 0: "no reading"}
TO = {1: "to buying", -1: "to selling"}
EXTREME = ("the low", "the high")
HOW_LONG = ("seconds", "ticks", "exchange_events", "prints")

AT_THE_CALL = "at the call's own place on the tape (its first read): nothing later on the tape is in it"
AT_THE_CALLS_TICK = "at the call's tick: nothing of the tape later than that row is in it"
AT_THE_START = STR.AT_THE_START
AT_THE_ORIGIN_KNOWN = "at the origin (the last row of the tick's own exchange event): nothing of the tape later than that row is in it"
AT_ITS_TICK = "at its own tick where it came; that it did NOT come is known only at the trade day's end"
AT_ITS_EVENT_END = "at the end of its tick's own exchange event where it came; that it did NOT come is known only at the trade day's end"
AFTERWARDS = "only afterwards"
A_KEY = "a key, never a reading"
AT_THE_LATER_OF_THE_TWO = ("at the later of the call's tick and that start's origin where the start came; that none came is known only at the trade "
                           "day's end")


# ---------------------------------------------------------------- the columns, each with what it is and when it is known

def _hold_columns() -> list:
    out = [("origin_hold_state", "THE HOLD STATE at the origin itself, by the print standing and the two lines there: "
            + "; ".join(repr(x) for x in HOLD_STATES), AT_THE_ORIGIN_KNOWN)]
    for h, said in (("h1", "H1 (a print above every print of the trade before it, at whose tick both lines are against the trade)"),
                    ("h2", "H2 (a print below the trade's highest print, that highest above the bail level, the 20-second line with the "
                           "trade, price back half or less: highest less print at most print less bail level; EVERY such print, one at "
                           "the price of the print before too)")):
        out += [(f"{h}_prints_in_the_life", f"THE LIFE: the prints after the origin, before the print bail's print (or by the trade day's end), at which {said} spoke", AFTERWARDS),
                (f"{h}_first_position_on_tape", f"the first print of the life at which {h.upper()} spoke: its place on the tape (empty: never)", AT_ITS_TICK),
                (f"{h}_first_received_ns", "its received time", AT_ITS_TICK),
                (f"{h}_first_print_steps_from_the_start", "that print less the start print, in price steps", AT_ITS_TICK)]
        out += [(f"{h}_first_{m}_from_the_origin", f"{m.replace('_', ' ')} from the origin to it", AT_ITS_TICK) for m in HOW_LONG]
        out += [(f"{h}_then_{word}", f"of the prints {h.upper()} spoke at in the life: how many were followed first by {FOLLOWED[i]} "
                                     "(a new high: a print above the trade's highest print as it stood at that print)", AFTERWARDS)
                for i, word in enumerate(("a_new_high", "the_level_broke", "neither"))]
    for name in OUTS:
        out += [(f"{name}_h1_prints_before", f"EVERY print H1 spoke at after the origin up to and with {name}'s closing tick, past the life's end too (empty: {name} never closed)", AT_ITS_TICK),
                (f"{name}_h2_prints_before", "the same for H2", AT_ITS_TICK),
                (f"{name}_hold_state_at_the_close", "the hold state at that closing tick", AT_ITS_TICK)]
    return out


def _going_back_columns(whose: str) -> list:
    g = "first_going_back"
    return ([(f"{g}_position_on_tape", f"THE FIRST GOING BACK: the first tick after {whose} at which that line is AGAINST the trade "
                                       "(empty: it was never with the trade from the origin on, or never went back)", AT_ITS_TICK),
             (f"{g}_received_ns", "its received time", AT_ITS_TICK)]
            + [(f"{g}_{m}_from_the_origin", f"{m.replace('_', ' ')} from the origin to it", AT_ITS_TICK) for m in HOW_LONG]
            + [(f"{g}_{m}_from_first_with", f"{m.replace('_', ' ')} from the first tick the line was with the trade to it", AT_ITS_TICK) for m in HOW_LONG]
            + [(f"{g}_print_steps_from_the_bail_level", "the print standing there less the bail level, in price steps", AT_ITS_TICK),
               (f"{g}_highest_print_steps_from_the_bail_level", "the trade's highest print up to there less the bail level, in price steps", AT_ITS_TICK),
               (f"{g}_share_of_the_way_up_still_held", "the first of those two over the second (empty where the highest print stands at the level)", AT_ITS_TICK),
               (f"{g}_own_quote_steps_from_the_bail_level", "the own-side quote at the end of that tick's exchange event less the bail level (empty: none)", AT_ITS_EVENT_END),
               (f"{g}_other_quote_steps_from_the_bail_level", "the other-side quote there less the bail level (empty: none)", AT_ITS_EVENT_END),
               (f"{g}_line20", "the 20-second line at that tick", AT_ITS_TICK), (f"{g}_line60", "the 60-second dipole at that tick", AT_ITS_TICK),
               (f"{g}_hold_state", "the hold state at that tick", AT_ITS_TICK),
               (f"{g}_then", "WHAT CAME AFTER IT, whichever came first: " + "; ".join(repr(x) for x in GOING_BACK_THEN), AFTERWARDS)])


def _look_ahead_columns() -> list:
    out = []
    for name in LA.READINGS:
        out += [(f"origin_{name}", f"THE LOOK-AHEAD (entry D-08), the reading `{name}` of root.look_ahead at the origin: " + "; ".join(repr(x) for x in WITH.values())
                 + ". A book reading is the one at the origin's own settled quote; a line's is its last read made before the origin's nanosecond, "
                   "or at it and not after the origin on the tape (a turn stands since the line's direction last changed)", AT_THE_ORIGIN_KNOWN),
                (f"origin_{name}_seconds", "how long it had stood so at the origin, seconds (from the first event's end or read of its unbroken state)", AT_THE_ORIGIN_KNOWN),
                (f"origin_{name}_exchange_events", "the same in exchange events ended after that moment, up to and with the origin's", AT_THE_ORIGIN_KNOWN),
                (f"origin_{name}_prints", "the same in prints received after that moment, up to the origin", AT_THE_ORIGIN_KNOWN)]
    return out


def _so_far_columns(at_the_start_print: str) -> list:
    """`at_the_start_print`: when a reading of the prints BEFORE the start print is known. On a start, at the start print's own tick;
    on a call, at the call's tick (a call made by trades leaving has its start print BEFORE the call: at that print's tick there is no call)."""
    AT_THE_START = at_the_start_print
    return [("seconds_since_the_trade_day_opened", "THE CLOCK: seconds from 18:00 Eastern, the trade day's opening, to the origin's received time", AT_THE_ORIGIN_KNOWN),
            ("later_extreme_so_far", "over the prints BEFORE the start print: 'the low' where the last print at the trade day's lowest price so far "
                                     "came after the last print at its highest so far, 'the high' the other way (the trade's way up: for a sell "
                                     "'the low' is the trade day's high; empty where they are one price or no print stood before)", AT_THE_START),
            ("seconds_since_the_low_so_far", "seconds from that last print at the lowest price so far to the origin", AT_THE_ORIGIN_KNOWN),
            ("seconds_since_the_high_so_far", "seconds from that last print at the highest price so far to the origin", AT_THE_ORIGIN_KNOWN),
            ("start_earlier_highs_unbroken", "THE SWING UNDER WAY, the other side of the join table's lows still unbroken: the highs of the lows table "
                                             "(its lines of the other way) printed before the start print above which no print has come up to it", AT_THE_START),
            ("start_earlier_highs_unbroken_distinct_prices", "at how many distinct prices they stand", AT_THE_START),
            ("start_steps_from_the_trade_days_first_print", "the start print less the trade day's first print, in price steps, the trade's way counted up", AT_THE_START)]


def _count_form_said(form: str) -> str:
    if form == EVERY:
        return "every flip so far"
    s = next(x for x in STANDINGS if form.startswith(x + "_"))
    tail = form[len(s) + 1:]
    which = "the mean of the four standings" if s == MEAN else f"the standing of `{dict(FIGURES)[s]}`"
    return f"the sum of {which} (empty counted 0) over the flips so far" if tail == "weighted" else f"the flips so far with {which} at or above 0.{tail[-1]}"


def _turned_columns(prefix: str, said: str, at_the_origin: str) -> list:
    """`at_the_origin`: where the line holds the count at the origin, which tells the two empties apart."""
    out = []
    for form in FORMS:
        name = f"{prefix}count_{form}_turned"
        out += [(f"{name}_position_on_tape", f"THE COUNT TURNING, {said}, form `{form}`: where the count in that form is with the trade at the origin "
                                             "(above zero), the tick of the first call of that line after the origin after which it is no longer above "
                                             f"zero (empty: it was not with the trade at the origin, or it never turned; the two are told apart by the count at the origin, {at_the_origin})", AT_ITS_TICK),
                (f"{name}_seconds_from_the_origin", "HOW LONG, SIDE BY SIDE: seconds from the origin to that tick", AT_ITS_TICK),
                (f"{name}_ticks_from_the_origin", "ticks (stored rows) from the origin to that tick", AT_ITS_TICK),
                (f"{name}_exchange_events_from_the_origin", "exchange events from the origin's to that tick's", AT_ITS_TICK),
                (f"{name}_prints_from_the_origin", "prints after the origin up to and with that tick", AT_ITS_TICK),
                (f"{name}_own_quote_steps_from_the_origin", "the own-side quote at the end of that tick's exchange event less the own-side quote at the origin", AT_ITS_EVENT_END),
                (f"{name}_other_quote_steps_from_the_origin", "the same for the other-side quote: NO FILL IS ASSUMED, each quote its own", AT_ITS_EVENT_END)]
    return out


def _standing_copies(prefix: str, known: str) -> list:
    return [(f"{prefix}{STANDING_COLUMN[s]}", f"its `{STANDING_COLUMN[s]}`, copied", known) for s in STANDINGS]


CALL_OWN = (
    [("trade_day", "the trade day", AT_THE_CALL),
     ("call_line", "A KEY: the line's number in this table, from 0, in step 3's order", A_KEY),
     ("candidate_line", "A KEY: its line in step 3's table (afterwards/swing-candidates/), candidate 'a line came over'", A_KEY),
     ("line", "which stored line: line20 the 20-second (exhaustion), line60 the 60-second (dipole)", AT_THE_CALL),
     ("hump", "A KEY: the hump's number in step 2's table for that line", A_KEY),
     ("direction", "up: a call to buying; down: a call to selling (the same turned over)", AT_THE_CALL),
     ("began_received_ns", "the call's own moment: the received time of the hump's first read", AT_THE_CALL),
     ("began_by", "HOW IT WAS BROUGHT OVER (step 2's word): 'a trade' (a fresh trade received) or 'trades leaving' (old trades left the span)", AT_THE_CALL),
     ("came_from", "step 2's word for the read just before: 'the other side', 'zero or empty', 'the first read'", AT_THE_CALL),
     ("is_a_flip", "A FLIP: true where the line stood on the OTHER side since it was last on this side, straight over or through zero or empty", AT_THE_CALL),
     ("value_at_the_beginning", "the line's value at the call's own read (step 2's column)", AT_THE_CALL),
     ("other_side_most_one_sided_value", "the most one-sided value the line reached on the other side in the old stretch (step 2's column; empty: no flip)", AT_THE_CALL),
     ("seconds_not_on_this_side", "how long the line was off this side, seconds (step 2's column)", AT_THE_CALL),
     ("old_stretch_prints", "THE OLD STRETCH: the prints from the line's first read OFF the call's side before this hump (that read's print in it; from "
                            "the trade day's first print where the line was never on this side) up to, and not with, the print that made the call's own read", AT_THE_CALL),
     ("old_stretch_contracts_its_way", "the contracts sold less the contracts bought over those prints, for a call to buying (the tape's own side "
                                       "marks; a print with no side counts nothing)", AT_THE_CALL),
     ("old_stretch_print_steps_its_way", "the print standing just before the stretch began less the last print of the stretch, in price steps, a fall "
                                         "counted up for a call to buying (0 where the stretch holds no print; empty where it holds prints and none stood before it)", AT_THE_CALL),
     ("old_stretch_fall_into_the_low_steps", "the highest print from the print standing just before the stretch began up to the low's print, less "
                                             "the low, in price steps (empty: no low)", AT_THE_CALL)]
    + [(f"{column}_standing", f"WHERE `{column}` STANDS, a number from 0 to 1, never a cut-off: among the FLIPS of the same line already made on the trade "
                              "day before this call (both ways together) that hold the figure, the share whose figure is smaller plus half the share "
                              "whose figure is equal; empty where no earlier flip holds it, or this call holds none", AT_THE_CALL) for _, column in FIGURES]
    + [(STANDING_COLUMN[MEAN], "A MEAN, named as one: the plain mean of this call's four standings (empty where any is empty). It is written beside "
                               "the four and takes no other's place; nothing is averaged across calls", AT_THE_CALL)]
    + [(f"flips_buying_less_selling_{form}", f"THE COUNT OF FLIPS SO FAR of the call's own line, this call counted, to buying less to selling: {_count_form_said(form)}. "
                                             "Empty before the trade day's first flip of the line. No form is named over another", AT_THE_CALL) for form in FORMS]
    + [("steps_a_contract_moved_price_buying_less_selling",
        "HOW FAR A CONTRACT MOVED PRICE SO FAR: over the flips so far of the call's own line, for the old stretches of the buying side (those that "
        "ended in a flip to selling) the sum of their print steps over the sum of their contracts (where that sum is above zero), less the same "
        "for the selling side; empty until both sides hold one", AT_THE_CALL),
       ("first_flip_so_far", "the side of the line's first flip of the trade day, this call counted: 'to buying', 'to selling' (empty before it)", AT_THE_CALL),
       ("low_price", "THE CALL'S BAIL LEVEL, dollars: step 2's `low_price`, the lowest print from the old stretch's first print up to and with the call's "
                     "own print (the last print at that price); empty: " + NO_LOW, AT_THE_CALL),
       ("low_position_on_tape", "that print's place on the tape", AT_THE_CALL),
       ("low_is", "which print the low is: " + "; ".join(repr(x) for x in LOW_IS), AT_THE_CALL),
       ("low_line", "the line of the lows table (afterwards/swing-lows/) this call stands on, copied from that table's second file by `candidate_line`", AT_THE_CALL),
       ("why_no_low_line", "where `low_line` is empty, that file's own reason", AT_THE_CALL),
       ("tick_position_on_tape", "THE CALL'S TICK: for a call made by a trade, that trade's own row; for trades leaving, the first tick received at or "
                                 "after that moment (empty: " + NO_TICK + ")", AT_THE_CALLS_TICK),
       ("tick_received_ns", "its received time", AT_THE_CALLS_TICK),
       ("seen_at_its_tick", "true where the decider's column of that line at the call's tick stands on the call's side", AT_THE_CALLS_TICK),
       ("start_print_position_on_tape", "THE CALL'S START PRINT, for the bookkeeping of price only: the print standing at the call's tick", AT_THE_CALLS_TICK),
       ("start_print_number", "its number among the trade day's prints, from 0", AT_THE_CALLS_TICK),
       ("start_price", "its price, dollars", AT_THE_CALLS_TICK),
       ("start_steps_from_the_bail_level", "the start print less the bail level, in price steps", AT_THE_CALLS_TICK),
       ("no_way_out_read", "empty where the ways out are read; else why not: " + "; ".join(repr(x) for x in (NO_LOW, NO_TICK, NOT_SEEN, NO_START)), AT_THE_ORIGIN_KNOWN),
       ("origin_position_on_tape", "THE CALL'S ORIGIN: the last row of the call's tick's own exchange event", AT_THE_ORIGIN_KNOWN),
       ("origin_received_ns", "its received time", AT_THE_ORIGIN_KNOWN),
       ("origin_last_call_line", "A KEY: the `call_line` of the LAST CALL OF THE SAME LINE whose tick is at or before this call's origin (several calls of "
                                 "a line can share one tick, so it is this call or a later one). THE COUNT AT THE ORIGIN is that line's "
                                 "`flips_buying_less_selling_<form>`: it, not this line's own count, says whether the count was with the trade at "
                                 "the origin (THE COUNT TURNING). Empty where no way out is read", AT_THE_ORIGIN_KNOWN),
       ("origin_best_bid", "the best bid at the origin, dollars (empty: none)", AT_THE_ORIGIN_KNOWN),
       ("origin_best_ask", "the best ask at the origin, dollars (empty: none)", AT_THE_ORIGIN_KNOWN),
       ("origin_own_quote_steps_from_the_bail_level", "the own-side quote at the origin less the bail level, in price steps", AT_THE_ORIGIN_KNOWN),
       ("origin_other_quote_steps_from_the_bail_level", "the other-side quote at the origin less the bail level, in price steps", AT_THE_ORIGIN_KNOWN),
       ("origin_own_quote_size", "the size at the best own-side quote at the origin", AT_THE_ORIGIN_KNOWN),
       ("origin_other_quote_size", "the size at the best other-side quote at the origin", AT_THE_ORIGIN_KNOWN),
       ("origin_line20", "the 20-second line at the origin: " + "; ".join(repr(x) for x in STANDS.values()), AT_THE_ORIGIN_KNOWN),
       ("origin_line60", "the 60-second dipole at the origin, said the same way", AT_THE_ORIGIN_KNOWN),
       ("seconds_left_in_the_trade_day", "THE CLOCK: seconds from the origin to 17:00 Eastern", AT_THE_ORIGIN_KNOWN),
       ("start_earlier_lows_unbroken", "the lows of the lows table, of the call's way, printed before the start print and unbroken up to it (the join table's A8)", AT_THE_CALLS_TICK),
       ("start_earlier_lows_unbroken_distinct_prices", "at how many distinct prices they stand", AT_THE_CALLS_TICK),
       ("start_steps_above_the_trade_days_low_so_far", "the start print less the lowest print of the trade day before it, in price steps", AT_THE_CALLS_TICK),
       ("start_place_in_the_trade_days_range_so_far", "the same over the highest less the lowest print before it", AT_THE_CALLS_TICK)]
    + _so_far_columns(AT_THE_CALLS_TICK) + _look_ahead_columns()
    + [c for prefix in STR.ORDER for c in (
        (f"{prefix}_start_trade_line", f"THE STARTS THE CALL'S LOW GAVE, kind '{STR.KINDS[prefix]}': the line of the join table of the call's way "
                                       "whose `low_lines` hold the call's `low_line` (empty: none). EVERY line of the join table is taken, so the "
                                       "line named may itself be NO START (its `no_start` in the join table says). Where the start came first it "
                                       "is known at the call's tick", AFTERWARDS),
        (f"{prefix}_start_seconds_from_the_call", "seconds from the call's tick to that start's origin (below zero: the start came first)", AT_THE_LATER_OF_THE_TWO),
        (f"{prefix}_start_ticks_from_the_call", "the same in ticks", AT_THE_LATER_OF_THE_TWO))]
    + [("starts_standing_at_the_call", "how many lines of the join table of the call's way that are starts have their origin at or before the call's "
                                       "tick and their print bail not yet closed at it: 0 is a flip with no start standing", AT_THE_CALLS_TICK),
       ("dipole_first_with_position_on_tape", "the first tick at or after the origin at which the 60-second dipole is with the trade (empty: none by the trade day's end)", AT_ITS_TICK)])
CALL_OUT = ([(f"{name}{tail}", what.format(what=said) if tail == "" else f"{name}: {what}", known)
             for name, said in STR.WAYS_OUT for tail, what, known in STR.PER_OUT]
            + [(f"{name}{tail}", what, known) for name in STR.BAILS for tail, what, known in STR.PER_BAIL]
            + list(STR.EXTRA))
WAY_OUT_NAMES = [name for name, _, _ in CALL_OUT]      # the columns of a way out that the join table holds too
CALL_AFTER = ([("b2_next_call_same_way_line", "THE NEXT CALL AFTER BAIL 2: the `call_line` of the next call of the same line to the same side, seen at its "
                                              "tick, whose tick is after bail 2's closing tick (empty: bail 2 never closed, or none came)", AT_ITS_TICK)]
              + [(f"b2_next_call_same_way_{m}_after_bail_2", f"{m.replace('_', ' ')} from bail 2's closing tick to that call's tick", AT_ITS_TICK) for m in HOW_LONG])
CALL_COLUMNS = (CALL_OWN + CALL_OUT + CALL_AFTER + _turned_columns("", "of the call's own line", "which on a call is the count on the line `origin_last_call_line` names, NOT this line's own") + _hold_columns()
                + _going_back_columns("the first tick at or after the origin at which the call's own line is with the trade,"))
CALL_NAMES = [name for name, _, _ in CALL_COLUMNS]

START_OWN = [("trade_day", "the trade day", AT_THE_START),
             ("trade_line", "A KEY: the line's number in the join table (afterwards/swing-trades/), whose line this is", A_KEY)]
for _line in LINES:
    _said = LINES[_line]
    START_OWN += (
        [(f"{_line}_last_call_line", f"THE LAST CALL of the {_said} line whose tick is at or before the origin, seen at its tick or not: its `call_line` in the "
                                     "table of calls (empty: none; of several at one tick the one with the highest hump number)", AT_THE_ORIGIN_KNOWN),
         (f"{_line}_last_call_is", "that call's side: 'with the trade' or 'against the trade'", AT_THE_ORIGIN_KNOWN),
         (f"{_line}_last_call_still_stands", "true where the decider's column of that line at the origin is still on that call's side", AT_THE_ORIGIN_KNOWN),
         (f"{_line}_last_call_seen_at_its_tick", "its `seen_at_its_tick`, copied", AT_THE_ORIGIN_KNOWN)]
        + [(f"{_line}_last_call_{m}_before_the_origin", f"{m.replace('_', ' ')} from that call's tick to the origin", AT_THE_ORIGIN_KNOWN) for m in HOW_LONG]
        + [(f"{_line}_last_call_began_by", "its `began_by`, copied", AT_THE_ORIGIN_KNOWN),
           (f"{_line}_last_call_came_from", "its `came_from`, copied", AT_THE_ORIGIN_KNOWN),
           (f"{_line}_last_call_is_a_flip", "its `is_a_flip`, copied", AT_THE_ORIGIN_KNOWN)]
        + _standing_copies(f"{_line}_last_call_", AT_THE_ORIGIN_KNOWN)
        + [(f"{_line}_last_call_low_steps_from_the_bail_level", "that call's bail level less the start's bail level, in price steps the trade's way up (for a last "
                                                              "call against the trade that call's 'low' is its own high; empty: the call holds no low)", AT_THE_ORIGIN_KNOWN),
           (f"{_line}_next_call_with_line", f"THE NEXT CALL of the {_said} line TO THE TRADE'S SIDE, SEEN AT ITS TICK, whose tick is after the origin: its "
                                            "`call_line` (empty: none by the trade day's end; of several at one tick the lowest hump number)", AT_ITS_TICK),
           (f"{_line}_next_call_with_not_seen_before_it", "how many calls of that line to the trade's side NOT seen at their tick lie after the origin up to "
                                                          "it (to the trade day's end where none came); each has its own line in the table of calls", AT_ITS_TICK)]
        + [(f"{_line}_next_call_with_{m}_after_the_origin", f"{m.replace('_', ' ')} from the origin to that call's tick", AT_ITS_TICK) for m in HOW_LONG]
        + [(f"{_line}_next_call_with_began_by", "its `began_by`, copied", AT_ITS_TICK),
           (f"{_line}_next_call_with_is_a_flip", "its `is_a_flip`, copied", AT_ITS_TICK)]
        + _standing_copies(f"{_line}_next_call_with_", AT_ITS_TICK)
        + [(f"{_line}_next_call_with_own_quote_steps_from_the_origin", "FOR READING WHAT CAME FROM IT: the own-side quote at the end of that call's tick's "
                                                                       "exchange event less the own-side quote at the origin", AT_ITS_EVENT_END),
           (f"{_line}_next_call_with_other_quote_steps_from_the_origin", "the same for the other-side quote", AT_ITS_EVENT_END),
           (f"{_line}_next_call_with_print_steps_from_the_bail_level", "the print standing at that call's tick less the start's bail level", AT_ITS_TICK)])
for _line in LINES:
    START_OWN += (
        [(f"origin_{_line}_flips_with_less_against_{form}", f"THE COUNT OF FLIPS AT THE ORIGIN of the {LINES[_line]} line, the trade's way counted up, as it stood "
                                                            f"after the last call whose tick is at or before the origin: {_count_form_said(form)}. Empty before "
                                                            "the line's first flip", AT_THE_ORIGIN_KNOWN) for form in FORMS]
        + [(f"origin_{_line}_steps_a_contract_moved_price_with_less_against", "the contract figure of that line at that call, the trade's way counted up", AT_THE_ORIGIN_KNOWN),
           (f"origin_{_line}_first_flip_is", "THE FIRST FLIP OF THE TRADE DAY of that line: 'with the trade' or 'against the trade' (empty: none yet)", AT_THE_ORIGIN_KNOWN),
           (f"origin_{_line}_first_flip_seconds_before_the_origin", "seconds from that flip's tick to the origin", AT_THE_ORIGIN_KNOWN)])
START_OWN += _look_ahead_columns() + _so_far_columns(AT_THE_START)
START_BACK_IN = (
    [("back_in_trade_line", "THE WAY BACK IN, on the kinds whose bail level is the low: the join table's line of kind 'back' and the same side whose "
                            "`low_lines` hold this line's earliest low (empty: that low gave no line 'back', or the kind's bail level is not the low)", AFTERWARDS),
     ("back_in_is", "by the back start's origin against bail 2's closing tick: " + "; ".join(repr(x) for x in BACK_IN), AFTERWARDS),
     ("back_in_start_print_before_bail_2", "true where the back start's PRINT stood before bail 2's closing tick", AFTERWARDS)]
    + [(f"back_in_{m}_after_bail_2", f"where it came after: {m.replace('_', ' ')} from bail 2's closing tick to the back start's origin", AT_ITS_TICK) for m in HOW_LONG]
    + [("back_in_print_steps_from_bail_2", "the back start print less the print standing at bail 2's close, in price steps", AT_ITS_TICK),
       ("back_in_own_quote_steps_from_bail_2", "the own-side quote at the back start's origin less the own-side quote at the end of bail 2's closing event (empty where either is)", AT_ITS_EVENT_END),
       ("back_in_other_quote_steps_from_bail_2", "the same for the other-side quote: NO FILL IS ASSUMED, each quote its own", AT_ITS_EVENT_END),
       ("back_of_at_the_low_trade_line", "ON A LINE OF KIND 'back': the join table's line of kind 'at the low' and the same side whose `low_lines` hold this "
                                         "line's earliest low (empty on the other kinds)", AT_THE_ORIGIN_KNOWN),
       ("back_of_is", "by that line's bail 2 against this back start's origin: " + "; ".join(repr(x) for x in BACK_OF)
                      + ". Only whether an open bail 2 closed later or never needs the trade day's end; the other words are known at this back start's origin", AFTERWARDS)])
START_COLUMNS = (START_OWN + [c for line in LINES for c in _turned_columns(f"{line}_", f"of the {LINES[line]} line", f"`origin_{line}_flips_with_less_against_<form>` on this line")] + _hold_columns()
                 + _going_back_columns("the first tick the 60-second dipole was with the trade, for the dipole,") + START_BACK_IN)
START_NAMES = [name for name, _, _ in START_COLUMNS]
CALL_KNOWN = {name: known for name, _, known in CALL_COLUMNS}
START_KNOWN = {name: known for name, _, known in START_COLUMNS}
JOIN_COLUMNS = (["trade_line", "kind", "direction", "start_print_number", "start_print_position_on_tape", "bail_level_price", "origin_position_on_tape",
                 "no_start", "low_lines", "earliest_low_line", "dipole_first_with_position_on_tape"]
                + [f"{name}{tail}" for name in OUTS for tail in ("", "_position_on_tape")])
HUMP_COLUMNS = ["line", "hump", "direction", "began_received_ns", "came_from", "began_by", "value_at_the_beginning", "other_side_most_one_sided_value",
                "seconds_not_on_this_side", "low_price", "low_position_on_tape", "nothing_printed_in_the_stretch"]
STEP_3_COLUMNS = ["candidate", "direction", "line", "hump", "began_received_ns"]
KIN_COLUMNS = ["candidate_line", "low_line", "why_no_low_line", "low_position_on_tape"]


# ---------------------------------------------------------------- what everything is read from

def tape_sides(rows_folder: Path, day: str, s: dict) -> tuple:
    """For every print: +1 bought, -1 sold, 0 no side (the tape's own mark, as the lines' formula reads it), and its size."""
    t = LR.table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", ["position_on_tape", "side", "size"])
    position = np.array(t["position_on_tape"], np.int64)
    checks.need(np.array_equal(position[:len(s["position"])], s["position"]), "the stored tape trades were read twice and differ")
    side = np.array(t["side"], object)[:len(s["position"])]
    return (np.where(side == LA.BOUGHT, 1, np.where(side == LA.SOLD, -1, 0)).astype(np.int64), np.array(t["size"], np.int64)[:len(s["position"])])


def context(day: str, s: dict, r: dict, e20: np.ndarray, d60: np.ndarray, lows: dict, humps: dict, step3: dict, kin: dict, sides: tuple,
            look: dict, opens: int, closes: int) -> dict:
    """Everything the two tables read, from the tape as handed (the check hands a tape cut short at an event's end)."""
    ways = STR.prepared(s, r, e20, d60, lows)
    for sd in (1, -1):
        w = ways[sd]
        w["against60"], w["against20"] = np.flatnonzero(w["s60"] == -1), np.flatnonzero(w["s20"] == -1)
        w["with20"] = np.flatnonzero(w["s20"] == 1)
        q, n = w["q"].tolist(), len(w["q"])
        low_at, high_at = np.full(n, -1, np.int64), np.full(n, -1, np.int64)     # for each print: the last print BEFORE it at the lowest (highest) price so far
        lo = hi = None
        a = b = -1
        for k in range(n):
            low_at[k], high_at[k] = a, b
            v = q[k]
            if lo is None or v <= lo:
                lo, a = v, k
            if hi is None or v >= hi:
                hi, b = v, k
        w["low_at_before"], w["high_at_before"] = low_at, high_at
    return dict(day=day, s=s, r=r, e20=e20, d60=d60, lows=lows, humps=humps, step3=step3, kin=kin, sign=sides[0], size=sides[1], look=look,
                ways=ways, opens=opens, closes=closes, at=s["time"].astype(np.int64))


def standings(values: list, is_flip: list) -> list:
    """For each value in order: among the FLIPS before it that hold a value, the share smaller plus half the share equal, as
    an exact fraction (empty where no earlier flip holds one, or the value is empty)."""
    seen, out = [], []
    for v, flip in zip(values, is_flip):
        if v is None or not seen:
            out.append(None)
        else:
            lo, hi = bisect.bisect_left(seen, v), bisect.bisect_right(seen, v)
            out.append(Fraction(lo + hi, 2 * len(seen)))
        if flip and v is not None:
            bisect.insort(seen, v)
    return out


def _so_far(C: dict, sd: int, p: int, origin: int) -> dict:
    w, at, r = C["ways"][sd], C["at"], C["r"]
    when = int(r["received"][origin])
    highs, prices = STR.lows_standing(C["ways"][-sd], p)
    f = dict(seconds_since_the_trade_day_opened=(when - C["opens"]) / NS_PER_SECOND, later_extreme_so_far=None,
             seconds_since_the_low_so_far=None, seconds_since_the_high_so_far=None, start_earlier_highs_unbroken=highs,
             start_earlier_highs_unbroken_distinct_prices=prices, start_steps_from_the_trade_days_first_print=int(w["q"][p] - w["q"][0]))
    a, b = int(w["low_at_before"][p]), int(w["high_at_before"][p])
    if a >= 0:
        f.update(seconds_since_the_low_so_far=(when - int(at[a])) / NS_PER_SECOND, seconds_since_the_high_so_far=(when - int(at[b])) / NS_PER_SECOND)
        if w["q"][a] != w["q"][b]:
            f["later_extreme_so_far"] = EXTREME[0] if a > b else EXTREME[1]
    return f


def _look_ahead_at(C: dict, sd: int, origin: int) -> dict:
    """The twelve readings of root.look_ahead at an origin (a row that ends an exchange event), the trade's way counted up."""
    look, r, s = C["look"], C["r"], C["s"]
    recv, pos = int(r["received"][origin]), int(r["position"][origin])
    settled = int(np.searchsorted(look["end_positions"], pos))
    checks.need(settled < len(look["end_positions"]) and int(look["end_positions"][settled]) == pos, "an origin is not an exchange event's end of the look-ahead's rows")
    prints_upto = int(np.searchsorted(s["position"], pos, "right"))
    f = {}
    for name in LA.READINGS:
        g = look["readings"][name]
        if g["book"]:
            i = settled
        else:
            i = int(np.searchsorted(g["moment"], recv, "right")) - 1
            while i >= 0 and g["position"][i] != LA.NO and g["position"][i] > pos:       # a read made by a later trade of the same nanosecond
                i -= 1
        state = int(g["state"][i]) * sd if i >= 0 else 0
        f[f"origin_{name}"] = WITH[state]
        if i < 0:
            f.update({f"origin_{name}_seconds": None, f"origin_{name}_exchange_events": None, f"origin_{name}_prints": None})
            continue
        b = int(g["began"][i])
        moment, place = int(g["moment"][b]), int(g["position"][b])
        if place != LA.NO:                                 # it began at a row (an event's end, or a trade's own row): after it by place on the tape
            events = settled + 1 - int(np.searchsorted(look["end_positions"], place, "right"))
            prints = prints_upto - int(np.searchsorted(s["position"], place, "right"))
        else:                                              # it began as trades left the span: ticks of that very nanosecond come after it
            events = settled + 1 - int(np.searchsorted(look["end_received"], moment, "left"))
            prints = prints_upto - int(np.searchsorted(C["at"], moment, "left"))
        f.update({f"origin_{name}_seconds": (recv - moment) / NS_PER_SECOND, f"origin_{name}_exchange_events": events, f"origin_{name}_prints": prints})
    return f


# ---------------------------------------------------------------- the ways out from an origin, and the trade's life

def ways_out(C: dict, sd: int, p: int, tick: int, level: int) -> tuple:
    """The ten ways out of `root.swing_trades`, read from the origin of `tick` (the last row of its exchange event) with the
    start print `p` (the print standing at the tick) and the bail level, by that program's own definitions and helpers:
    (the columns, each way out's closing tick, the first tick at or after the origin the dipole is with the trade)."""
    ways, r, s = C["ways"], C["r"], C["s"]
    w = ways[sd]
    ends, row, standing = ways["ends"], ways["row"], ways["standing"]
    n, events = ways["n"], len(ways["ends"])
    q, own, other = w["q"], w["own"], w["other"]
    position, received = r["position"], r["received"]
    settled = int(np.searchsorted(ends, tick, "left"))
    origin = int(ends[settled])
    f, tick_of = {}, {}

    def close(name, at, word=CLOSED):
        if at is None:
            f[name], f[f"{name}_result"] = OPEN, OPEN
            return
        e, j = int(np.searchsorted(ends, at, "left")), int(standing[at])
        change = lambda a, b: None if np.isnan(a) or np.isnan(b) else int(b - a)
        moved = change(own[settled], own[e])
        f.update({name: word, f"{name}_position_on_tape": int(position[at]), f"{name}_received_ns": int(received[at]),
                  f"{name}_print_position_on_tape": int(s["position"][j]), f"{name}_print_steps_from_the_start": int(q[j] - q[p]),
                  f"{name}_event_end_position_on_tape": int(position[ends[e]]),
                  f"{name}_own_quote_steps_from_the_origin": moved, f"{name}_other_quote_steps_from_the_origin": change(other[settled], other[e]),
                  f"{name}_result": RESULTS[4] if moved is None else RESULTS[0] if moved > 0 else RESULTS[1] if moved == 0 else RESULTS[2],
                  f"{name}_line20": STANDS[int(w["s20"][at])], f"{name}_line60": STANDS[int(w["s60"][at])],
                  f"{name}_seconds_from_the_origin": (int(received[at]) - int(received[origin])) / NS_PER_SECOND,
                  f"{name}_ticks_from_the_origin": int(at) - origin, f"{name}_exchange_events_from_the_origin": e - settled,
                  f"{name}_prints_from_the_origin": j - int(standing[origin])})
        if name in STR.BAILS:                               # the join table's A8 again, at the print standing at the bail's place
            there, distinct = STR.lows_standing(w, j)
            above, place = STR.above_the_low_so_far(w, j)
            f.update({f"{name}_earlier_lows_unbroken": there, f"{name}_earlier_lows_unbroken_distinct_prices": distinct,
                      f"{name}_steps_above_the_trade_days_low_so_far": above, f"{name}_place_in_the_trade_days_range_so_far": place})

    j1 = _first(q, p + 1, lambda v: v < level)
    tick_of["b1"] = int(row[j1]) if j1 < n else None
    under = _first(own, settled, lambda v: v < level)
    tick_of["bq"] = int(ends[under]) if under < events else None
    close("b1", tick_of["b1"])
    close("bq", tick_of["bq"], NO_LIFE if under == settled else CLOSED)
    i = _first(w["back_q"], int(np.searchsorted(w["back"], origin, "right")), lambda v: v < level)
    tick_of["b2"] = int(w["back"][i]) if i < len(w["back"]) else None
    close("b2", tick_of["b2"])
    places = ways["places"]                                 # beside it, the same state at any place on the tape after the origin (the join table's own lines)
    j0, key = int(standing[origin]), places["key"]
    lo, hi = int(np.searchsorted(key, 2 * j0 + 1, "left")), int(np.searchsorted(key, 2 * j0 + 1, "right"))
    after_origin = lo + int(np.searchsorted(places["moment"][lo:hi], received[origin], "right"))
    i = _first(w["clock_q"], int(np.searchsorted(w["clock"], after_origin, "left")), lambda v: v < level)
    if i < len(w["clock"]):
        moment = int(places["moment"][w["clock"][i]])
        f["b2_by_the_clock_received_ns"] = moment
        if tick_of["b2"] is not None:
            f["b2_by_the_clock_seconds_before_the_tick"] = (int(received[tick_of["b2"]]) - moment) / NS_PER_SECOND
    tick_of["b3"] = None
    if j1 < n:
        u = int(np.searchsorted(w["up"], j1, "right"))
        if u < len(w["up"]):
            j3 = int(w["after"][int(w["up"][u]) - 1])
            if j3 < n:
                tick_of["b3"] = int(row[j3])
    close("b3", tick_of["b3"])
    i = int(np.searchsorted(w["exit"], origin, "right"))
    tick_of["x1"] = int(w["exit"][i]) if i < len(w["exit"]) else None
    close("x1", tick_of["x1"])
    found = STR.ride_exit(w, row, p, origin, level)
    tick_of["x2"] = None if found is None else int(row[found[0]])
    close("x2", tick_of["x2"])
    if found is not None:
        j, high = found
        higher, lower = _first(q, j + 1, lambda v: v > high), _first(q, j + 1, lambda v: v < level)
        f.update(x2_ride_high_steps_from_the_start=high - int(q[p]),
                 x2_then=THEN[3] if q[j] < level else THEN[2] if higher == n and lower == n else THEN[0] if higher < lower else THEN[1])
    by_print, by_quote, at_the_end = STR.the_guard(w, ways["eop_list"], p, settled, level, events)
    tick_of["x3p"] = None if by_print is None else int(row[by_print[0]])
    tick_of["x3q"] = None if by_quote is None else int(ends[by_quote[0]])
    close("x3p", tick_of["x3p"])
    close("x3q", tick_of["x3q"], AT_THE_ORIGIN if by_quote is not None and by_quote[0] == settled else CLOSED)
    for name, got in (("x3p", by_print), ("x3q", by_quote)):
        moves, guard = at_the_end if got is None else got[1:]
        f.update({f"{name}_guard_moves": moves, f"{name}_guard_steps_from_the_bail_level": guard - level})
    with_at = int(np.searchsorted(w["with60"], origin, "left"))
    with_row = int(w["with60"][with_at]) if with_at < len(w["with60"]) else None

    def first_of(names):
        ticks = [tick_of[x] for x in names if tick_of[x] is not None]
        if not ticks:
            return None, ""
        at = min(ticks)
        return at, " and ".join(SPOKE[x] for x in names if tick_of[x] == at)
    tick_of["j1"], f["j1_spoke"] = first_of(("b2", "b3", "x1"))
    close("j1", tick_of["j1"])
    before = {x: tick_of[x] if tick_of[x] is not None and (with_row is None or tick_of[x] < with_row) else None for x in ("b2", "b3")}
    ticks = [v for v in before.values() if v is not None]
    if ticks:
        tick_of["j2"] = min(ticks)
        f["j2_spoke"] = " and ".join(SPOKE[x] for x in ("b2", "b3") if before[x] == tick_of["j2"])
    else:
        tick_of["j2"], f["j2_spoke"] = tick_of["x1"], SPOKE["x1"] if tick_of["x1"] is not None else ""
    close("j2", tick_of["j2"])
    return f, tick_of, with_row


def hold_state(q_print: int, highest: int, start: int, level: int, s20: int, s60: int) -> str:
    """THE HOLD STATE at a tick, by the print standing, the trade's highest print and the two lines there (the trade's way up)."""
    if q_print == highest and q_print > start and s20 == -1 and s60 == -1:
        return HOLD_STATES[0]
    if q_print < highest and highest > level:
        if s20 == 1 and highest - q_print <= q_print - level:
            return HOLD_STATES[1]
        if s20 == -1 and s60 == -1 and highest - q_print > q_print - level:
            return HOLD_STATES[2]
    return HOLD_STATES[3]


def life(C: dict, sd: int, p: int, origin: int, level: int, tick_of: dict, with_row, back_rows: np.ndarray) -> dict:
    """The holds on a trade's own life, the hold state at the origin and where each way out closed, and the first going back
    of one line (`back_rows`: the ticks at which that line is against the trade; `with_row`: the first tick at or after
    the origin it was with it)."""
    ways, r, s = C["ways"], C["r"], C["s"]
    w = ways[sd]
    ends, row, standing = ways["ends"], ways["row"], ways["standing"]
    q, n = w["q"], ways["n"]
    position, received = r["position"], r["received"]
    settled = int(np.searchsorted(ends, origin, "left"))
    f = {}
    going = None
    if with_row is not None:
        i = int(np.searchsorted(back_rows, with_row, "right"))
        going = int(back_rows[i]) if i < len(back_rows) else None
    j0 = int(standing[origin]) + 1                          # the first print after the origin
    start_high = int(q[p:j0].max())                        # the trade's highest print from the start print up to the origin
    b1 = tick_of["b1"]
    life_end = n if b1 is None else int(standing[b1])       # the print bail's print (n: the level never broke)
    upto = [j0, life_end] + [int(standing[tick_of[x]]) + 1 for x in OUTS if tick_of[x] is not None] + ([int(standing[going]) + 1] if going is not None else [])
    hi = min(n, max(upto))                                  # every print that a count or a state below asks for
    qs, rows = q[j0:hi], row[j0:hi]
    incl = np.maximum(np.maximum.accumulate(qs), start_high) if len(qs) else qs      # the trade's highest print up to and with each print
    before = np.r_[start_high, incl[:-1]] if len(qs) else qs
    s20, s60 = w["s20"][rows], w["s60"][rows]
    spoke = dict(h1=(qs > before) & (s20 == -1) & (s60 == -1),
                 h2=(qs < incl) & (incl > level) & (s20 == 1) & (incl - qs <= qs - level))
    span = max(min(life_end, hi) - j0, 0)                   # the prints of the life
    in_life = np.arange(len(qs)) < span
    later = np.full(span + 1, np.iinfo(np.int64).min, np.int64)                # for each print of the life: the highest print after it, before the life's end
    if span > 1:
        later[:span - 1] = np.maximum.accumulate(qs[1:span][::-1])[::-1]
    for h in ("h1", "h2"):
        mine = np.flatnonzero(spoke[h] & in_life)
        higher = later[mine] > incl[mine]
        f.update({f"{h}_prints_in_the_life": int(len(mine)), f"{h}_then_a_new_high": int(higher.sum()),
                  f"{h}_then_the_level_broke": int((~higher).sum()) if life_end < n else 0, f"{h}_then_neither": int((~higher).sum()) if life_end == n else 0})
        if len(mine):
            k = j0 + int(mine[0])
            at = int(row[k])
            f.update({f"{h}_first_position_on_tape": int(s["position"][k]), f"{h}_first_received_ns": int(received[at]),
                      f"{h}_first_print_steps_from_the_start": int(q[k] - q[p]),
                      f"{h}_first_seconds_from_the_origin": (int(received[at]) - int(received[origin])) / NS_PER_SECOND,
                      f"{h}_first_ticks_from_the_origin": at - origin,
                      f"{h}_first_exchange_events_from_the_origin": int(np.searchsorted(ends, at, "left")) - settled,
                      f"{h}_first_prints_from_the_origin": k - (j0 - 1)})
        counted_so_far = np.r_[0, np.cumsum(spoke[h])]
        for name in OUTS:
            if tick_of[name] is not None:
                f[f"{name}_{h}_prints_before"] = int(counted_so_far[int(np.searchsorted(rows, tick_of[name], "right"))])

    def state_at(at: int) -> tuple:
        j = int(standing[at])
        highest = int(incl[j - j0]) if j >= j0 else int(q[p:j + 1].max())
        return j, highest, hold_state(int(q[j]), highest, int(q[p]), level, int(w["s20"][at]), int(w["s60"][at]))
    f["origin_hold_state"] = state_at(origin)[2]
    for name in OUTS:
        if tick_of[name] is not None:
            f[f"{name}_hold_state_at_the_close"] = state_at(tick_of[name])[2]
    if going is not None:
        j, highest, state = state_at(going)
        e = int(np.searchsorted(ends, going, "left"))
        steps = lambda v: None if np.isnan(v) else int(v) - level
        g = "first_going_back"
        f.update({f"{g}_position_on_tape": int(position[going]), f"{g}_received_ns": int(received[going]),
                  f"{g}_seconds_from_the_origin": (int(received[going]) - int(received[origin])) / NS_PER_SECOND,
                  f"{g}_ticks_from_the_origin": going - origin, f"{g}_exchange_events_from_the_origin": e - settled,
                  f"{g}_prints_from_the_origin": j - (j0 - 1),
                  f"{g}_seconds_from_first_with": (int(received[going]) - int(received[with_row])) / NS_PER_SECOND,
                  f"{g}_ticks_from_first_with": going - with_row,
                  f"{g}_exchange_events_from_first_with": e - int(np.searchsorted(ends, with_row, "left")),
                  f"{g}_prints_from_first_with": j - int(standing[with_row]),
                  f"{g}_print_steps_from_the_bail_level": int(q[j]) - level, f"{g}_highest_print_steps_from_the_bail_level": highest - level,
                  f"{g}_share_of_the_way_up_still_held": (int(q[j]) - level) / (highest - level) if highest > level else None,
                  f"{g}_own_quote_steps_from_the_bail_level": steps(w["own"][e]), f"{g}_other_quote_steps_from_the_bail_level": steps(w["other"][e]),
                  f"{g}_line20": STANDS[int(w["s20"][going])], f"{g}_line60": STANDS[int(w["s60"][going])], f"{g}_hold_state": state})
        if q[j] < level:
            f[f"{g}_then"] = GOING_BACK_THEN[3]
        else:
            higher, lower = _first(q, j + 1, lambda v: v > highest), _first(q, j + 1, lambda v: v < level)
            f[f"{g}_then"] = GOING_BACK_THEN[2] if higher == n and lower == n else GOING_BACK_THEN[0] if higher < lower else GOING_BACK_THEN[1]
    return f


# ---------------------------------------------------------------- the count of flips, and the count turning

def counted(mine: list) -> None:
    """For the calls of ONE line in tape order: the four standings and their mean, the count of flips in its 51 forms, the
    contract figure and the first flip, each as it stands with that call counted (kept exactly, as fractions)."""
    flips = [f["is_a_flip"] for f in mine]
    for f in mine:
        f["_standing"] = {}
    for short, column in FIGURES:
        for f, v in zip(mine, standings([f[column] for f in mine], flips)):
            f["_standing"][short] = v
    count = {form: Fraction(0) for form in FORMS}
    gained, traded = {1: 0, -1: 0}, {1: 0, -1: 0}           # by the side whose stretch ENDED: its print steps, its contracts
    first = None
    for f in mine:
        four = [f["_standing"][short] for short, _ in FIGURES]
        f["_standing"][MEAN] = None if any(v is None for v in four) else sum(four) / 4
        sd = f["_sd"]
        if f["is_a_flip"]:
            first = first or sd
            count[EVERY] += sd
            for s in STANDINGS:
                v = f["_standing"][s]
                if v is not None:
                    count[f"{s}_weighted"] += sd * v
                    for t in TENTHS:
                        if v >= Fraction(t, 10):
                            count[f"{s}_at_0_{t}"] += sd
            if f["old_stretch_print_steps_its_way"] is not None:
                gained[-sd] += f["old_stretch_print_steps_its_way"]
                traded[-sd] += f["old_stretch_contracts_its_way"]
        f["_counts"] = dict(count) if first is not None else None
        f["_first_flip"] = first
        f["_moved"] = gained[1] / traded[1] - gained[-1] / traded[-1] if traded[1] > 0 and traded[-1] > 0 else None


def _number(form: str, value):
    """A count as it is written: a whole number, but a weighted sum as a decimal."""
    return None if value is None else float(value) if form.endswith("_weighted") else int(value)


def by_line(calls: list) -> dict:
    """For each line: its calls that have a tick, in tape order, with their ticks, the sign of the count in every form
    after each, and which are seen at their tick to each side."""
    out = {}
    for line in LINES:
        mine = [f for f in calls if f["line"] == line and f["_tick"] is not None]
        ticks = np.array([f["_tick"] for f in mine], np.int64)
        checks.need(bool(np.all(np.diff(ticks) >= 0)), "the ticks of a line's calls are not in tape order")
        sign = {form: np.array([0 if f["_counts"] is None else (f["_counts"][form] > 0) - (f["_counts"][form] < 0) for f in mine], np.int64) for form in FORMS}
        to = {(sd, seen): np.array([i for i, f in enumerate(mine) if f["_sd"] == sd and bool(f["seen_at_its_tick"]) == seen], np.int64)
              for sd in (1, -1) for seen in (True, False)}
        flips = [i for i, f in enumerate(mine) if f["is_a_flip"]]
        out[line] = dict(calls=mine, ticks=ticks, sign=sign, to=to, first_flip=mine[flips[0]] if flips else None)
    return out


def count_turnings(C: dict, b: dict, prefix: str, subjects: list) -> None:
    """THE COUNT TURNING of one line for every subject (a line of a table with `_sd`, `_origin`, `_settled`), in every form."""
    if not subjects or not len(b["ticks"]):
        return
    ways, r = C["ways"], C["r"]
    ends, received, position, standing = ways["ends"], r["received"], r["position"], ways["standing"]
    sd = np.array([f["_sd"] for f in subjects], np.int64)
    origin = np.array([f["_origin"] for f in subjects], np.int64)
    settled = np.array([f["_settled"] for f in subjects], np.int64)
    i0 = np.searchsorted(b["ticks"], origin, "right") - 1   # the last call whose tick is at or before the origin
    change = lambda a, c: None if np.isnan(a) or np.isnan(c) else int(c - a)
    for form in FORMS:
        sign = b["sign"][form]
        with_it = (i0 >= 0) & (sd * sign[np.maximum(i0, 0)] > 0)
        name = f"{prefix}count_{form}_turned"
        for way in (1, -1):
            turned = np.flatnonzero(way * sign <= 0)         # the calls after which the count is not above zero, the way counted up
            at = np.searchsorted(turned, i0, "right")
            w = ways[way]
            for k in np.flatnonzero(with_it & (sd == way) & (at < len(turned))).tolist():
                tick = int(b["ticks"][turned[at[k]]])
                e = int(np.searchsorted(ends, tick, "left"))
                subjects[k].update({f"{name}_position_on_tape": int(position[tick]),
                                    f"{name}_seconds_from_the_origin": (int(received[tick]) - int(received[origin[k]])) / NS_PER_SECOND,
                                    f"{name}_ticks_from_the_origin": tick - int(origin[k]),
                                    f"{name}_exchange_events_from_the_origin": e - int(settled[k]),
                                    f"{name}_prints_from_the_origin": int(standing[tick] - standing[origin[k]]),
                                    f"{name}_own_quote_steps_from_the_origin": change(w["own"][settled[k]], w["own"][e]),
                                    f"{name}_other_quote_steps_from_the_origin": change(w["other"][settled[k]], w["other"][e])})


# ---------------------------------------------------------------- the calls

def the_calls(C: dict, join: dict) -> tuple:
    """THE CALLS: one line for every line handed of step 3's table of kind 'a line came over' (the columns of CALL_COLUMNS);
    and, for the starts, each line's calls in tape order."""
    s, r, ways = C["s"], C["r"], C["ways"]
    humps, step3, kin = C["humps"], C["step3"], C["kin"]
    ends, row, eop, standing = ways["ends"], ways["row"], ways["end_of_print"], ways["standing"]
    n = ways["n"]
    place = {int(p): i for i, p in enumerate(s["position"])}
    hump_at = {(l, h): i for i, (l, h) in enumerate(zip(humps["line"], humps["hump"]))}
    signed = np.r_[0, np.cumsum(C["sign"] * C["size"])]     # contracts bought less sold up to each print
    dollars = lambda steps: None if np.isnan(steps) else float(steps) / PS.STEPS_PER_DOLLAR
    whole = lambda value: None if value is None or np.isnan(value) else int(value)
    row_of = lambda where: int(np.searchsorted(r["position"], where))
    reads = {}
    for line, name in LINES.items():
        side, found = ST.humps_of(s[name])
        reads[line] = dict(side=side, found=found, laid=s["by_tape_place"][line], moments=s[name + "_at"])
    gave, stood = {}, {}                                    # the join table's starts, each way its own: which a low gave, and where each stands
    for way in (1, -1):
        mine = [m for m in range(len(join["trade_line"])) if PS.WAYS[join["direction"][m]] == way and not join["no_start"][m]]
        stood[way] = (np.sort(np.array([row_of(join["origin_position_on_tape"][m]) for m in mine], np.int64)),
                      np.sort(np.array([row_of(join["b1_position_on_tape"][m]) for m in mine if join["b1_position_on_tape"][m] is not None], np.int64)))
    for m in range(len(join["trade_line"])):
        for low in join["low_lines"][m]:
            gave.setdefault((join["direction"][m], low), {})[KIND_OF[join["kind"][m]]] = m
    made = []
    for c, candidate in enumerate(step3["candidate"]):
        if candidate != A_LINE_CAME_OVER:
            continue
        line, hump = step3["line"][c], step3["hump"][c]
        g, d = hump_at[(line, hump)], reads[line]
        a, _, sd = d["found"][hump]
        side, laid = d["side"], d["laid"]
        way = "up" if sd == 1 else "down"
        checks.need(int(d["moments"][a]) == humps["began_received_ns"][g] == step3["began_received_ns"][c] and humps["direction"][g] == step3["direction"][c] == way,
                    "a call of step 3 is not its hump of step 2")
        since = a
        while since > 0 and side[since - 1] != sd:
            since -= 1
        leaving = bool(laid["leaving"][a])
        checks.need((humps["began_by"][g] == "trades leaving") == leaving, "a call's `began_by` is not its read's")
        k = int(laid["print"][a])                           # the print that made the call's own read, or the last before trades leaving (-1: none)
        first = 0 if since == 0 else (int(laid["key"][since]) + 1) // 2      # the first print of the old stretch (step 2's own beginning of the low)
        last = k if leaving else k - 1                      # its last print
        q = ways[sd]["q"]
        prints = max(last - first + 1, 0)
        flip = bool(np.any(side[since:a] == -sd))
        checks.need(flip == (humps["other_side_most_one_sided_value"][g] is not None), "a flip is not what step 2's other-side column says")
        f = {name: None for name in CALL_NAMES}
        f.update(trade_day=C["day"], candidate_line=int(c), line=line, hump=hump, direction=way,
                 began_received_ns=int(d["moments"][a]), began_by=humps["began_by"][g], came_from=humps["came_from"][g],
                 is_a_flip=flip, value_at_the_beginning=humps["value_at_the_beginning"][g],
                 other_side_most_one_sided_value=humps["other_side_most_one_sided_value"][g], seconds_not_on_this_side=humps["seconds_not_on_this_side"][g],
                 old_stretch_prints=prints, old_stretch_contracts_its_way=int(-sd * (signed[last + 1] - signed[first])) if prints else 0,
                 old_stretch_print_steps_its_way=0 if not prints else None if first == 0 else int(q[first - 1] - q[last]),
                 low_price=humps["low_price"][g], low_position_on_tape=humps["low_position_on_tape"][g],
                 low_line=kin["low_line"][c], why_no_low_line=kin["why_no_low_line"][c])
        checks.need(kin["candidate_line"][c] == c and kin["low_position_on_tape"][c] == humps["low_position_on_tape"][g],
                    "the lows table's second file does not hold this call's low")
        level = None
        if humps["low_price"][g] is not None:
            low_at = place[int(humps["low_position_on_tape"][g])]
            level = int(q[low_at])
            checks.need(level == sd * int(round(humps["low_price"][g] * PS.STEPS_PER_DOLLAR)), "a call's low is not at its print's price")
            f.update(old_stretch_fall_into_the_low_steps=int(q[max(first - 1, 0):low_at + 1].max()) - level,
                     low_is=LOW_IS[0] if first <= low_at <= last else LOW_IS[1] if not leaving and low_at == k else LOW_IS[2])
            checks.need(f["low_is"] != LOW_IS[2] or low_at < first, "a call's low is neither in its stretch, its own print nor the print before")
        f["_sd"], f["_level"] = sd, level
        # THE CALL'S TICK: the trade's own row; for trades leaving the first tick received at or after that moment
        tick = int(row[k]) if not leaving else int(np.searchsorted(r["received"], int(d["moments"][a]), "left"))
        if tick >= len(r["received"]):
            tick = None
        f["_tick"] = tick
        why = NO_LOW if level is None else None
        if tick is None:
            why = why or NO_TICK
            f["seen_at_its_tick"] = False                   # the page: false where no tick follows
        else:
            w = ways[sd]
            seen = bool((w["s20"] if line == "line20" else w["s60"])[tick] == 1)
            p = int(standing[tick])
            checks.need(p >= 0, "a call has no print standing at its tick")
            settled = int(np.searchsorted(ends, tick, "left"))
            origin = int(ends[settled])
            f["_origin"], f["_settled"] = origin, settled
            f.update(tick_position_on_tape=int(r["position"][tick]), tick_received_ns=int(r["received"][tick]), seen_at_its_tick=seen,
                     origin_position_on_tape=int(r["position"][origin]), origin_received_ns=int(r["received"][origin]),
                     origin_best_bid=dollars(r["best_bid"][origin]), origin_best_ask=dollars(r["best_ask"][origin]),
                     origin_own_quote_size=whole(w["own_size"][origin]), origin_other_quote_size=whole(w["other_size"][origin]),
                     origin_line20=STANDS[int(w["s20"][origin])], origin_line60=STANDS[int(w["s60"][origin])],
                     seconds_left_in_the_trade_day=(C["closes"] - int(r["received"][origin])) / NS_PER_SECOND,
                     starts_standing_at_the_call=int(np.searchsorted(stood[sd][0], tick, "right")) - int(np.searchsorted(stood[sd][1], tick, "right")))
            f.update(_look_ahead_at(C, sd, origin))
            if f["low_line"] is not None:
                for prefix, m in gave.get((way, f["low_line"]), {}).items():
                    start = row_of(join["origin_position_on_tape"][m])
                    f.update({f"{prefix}_start_trade_line": m, f"{prefix}_start_ticks_from_the_call": start - tick,
                              f"{prefix}_start_seconds_from_the_call": (int(r["received"][start]) - int(r["received"][tick])) / NS_PER_SECOND})
            if not seen:
                why = why or NOT_SEEN
            there, prices = STR.lows_standing(w, p)
            above, where = STR.above_the_low_so_far(w, p)
            f.update(start_print_position_on_tape=int(s["position"][p]), start_print_number=p, start_price=float(s["price"][p]),
                     start_earlier_lows_unbroken=there, start_earlier_lows_unbroken_distinct_prices=prices,
                     start_steps_above_the_trade_days_low_so_far=above, start_place_in_the_trade_days_range_so_far=where)
            f.update(_so_far(C, sd, p, origin))
            if level is not None:
                f.update(start_steps_from_the_bail_level=int(q[p]) - level,
                         origin_own_quote_steps_from_the_bail_level=None if np.isnan(w["own"][settled]) else int(w["own"][settled]) - level,
                         origin_other_quote_steps_from_the_bail_level=None if np.isnan(w["other"][settled]) else int(w["other"][settled]) - level)
                if why is None:
                    j, broke = p + 1, bool(q[p] < level and int(row[p]) == tick)    # the tick itself, where it is a print below the level
                    while j < n and eop[j] == settled:      # the prints of the origin's own event after the call's tick
                        broke = broke or bool(q[j] < level)
                        j += 1
                    why = NO_START if broke else None
                if why is None:
                    out, tick_of, with_row = ways_out(C, sd, p, tick, level)
                    f.update(out)
                    f["dipole_first_with_position_on_tape"] = None if with_row is None else int(r["position"][with_row])
                    own_with = w["with20"] if line == "line20" else w["with60"]
                    i = int(np.searchsorted(own_with, origin, "left"))
                    f.update(life(C, sd, p, origin, level, tick_of, int(own_with[i]) if i < len(own_with) else None,
                                  w["against20"] if line == "line20" else w["against60"]))
                    f["_b2"] = tick_of["b2"]
        f["no_way_out_read"] = why or ""
        made.append(f)
    for number, f in enumerate(made):
        f["call_line"] = number
    for line in LINES:
        mine = [f for f in made if f["line"] == line]
        checks.need(all(a["hump"] < b["hump"] for a, b in zip(mine[:-1], mine[1:])), "the calls of a line are not in tape order")
        counted(mine)
    lines = by_line(made)
    for f in made:
        for short, column in STANDING_COLUMN.items():
            v = f["_standing"][short]
            f[column] = None if v is None else float(v)
        counts = f["_counts"]
        f.update({f"flips_buying_less_selling_{form}": None if counts is None else _number(form, counts[form]) for form in FORMS})
        f.update(steps_a_contract_moved_price_buying_less_selling=f["_moved"], first_flip_so_far=None if f["_first_flip"] is None else TO[f["_first_flip"]])
        if f.get("_b2") is not None:                        # the next call of the same line to the same side, seen at its tick, after bail 2 closed
            b = lines[f["line"]]
            to = b["to"][(f["_sd"], True)]
            i = int(np.searchsorted(b["ticks"][to], f["_b2"], "right"))
            if i < len(to):
                c = b["calls"][int(to[i])]
                tick = c["_tick"]
                f.update(b2_next_call_same_way_line=c["call_line"],
                         b2_next_call_same_way_seconds_after_bail_2=(int(r["received"][tick]) - int(r["received"][f["_b2"]])) / NS_PER_SECOND,
                         b2_next_call_same_way_ticks_after_bail_2=tick - f["_b2"],
                         b2_next_call_same_way_exchange_events_after_bail_2=int(np.searchsorted(ends, tick, "left")) - int(np.searchsorted(ends, f["_b2"], "left")),
                         b2_next_call_same_way_prints_after_bail_2=int(standing[tick]) - int(standing[f["_b2"]]))
    for line in LINES:
        b = lines[line]
        for f in made:                                      # the key to the count at the origin: the last call of the line at or before the origin
            if f["line"] == line and f["no_way_out_read"] == "":
                f["origin_last_call_line"] = b["calls"][int(np.searchsorted(b["ticks"], f["_origin"], "right")) - 1]["call_line"]
        count_turnings(C, b, "", [f for f in made if f["line"] == line and f["no_way_out_read"] == ""])
    return made, lines


# ---------------------------------------------------------------- the starts

def the_starts(C: dict, lines: dict, join: dict) -> list:
    """THE STARTS: one line for every line of the join table, in its order (the columns of START_COLUMNS)."""
    r, ways = C["r"], C["ways"]
    ends, standing = ways["ends"], ways["standing"]
    position, received = r["position"], r["received"]
    row_of = lambda place: int(np.searchsorted(position, place))
    change = lambda a, b: None if np.isnan(a) or np.isnan(b) else int(b - a)
    back_of, at_the_low_of = {}, {}                         # (side, a low's line) -> the line of kind 'back' (of kind 'at the low') that stands for it
    for n in range(len(join["trade_line"])):
        for kind, where in (("back", back_of), ("at_the_low", at_the_low_of)):
            if join["kind"][n] == STR.KINDS[kind]:
                for low in join["low_lines"][n]:
                    where[(join["direction"][n], low)] = n
    low_is_the_level = {STR.KINDS[x] for x in ("at_the_low", "above", "higher_under_the_low")}
    made = []
    for n in range(len(join["trade_line"])):
        checks.need(join["trade_line"][n] == n, "the join table's lines are not numbered from 0 in order")
        sd = PS.WAYS[join["direction"][n]]
        w = ways[sd]
        q, p = w["q"], join["start_print_number"][n]
        origin = row_of(join["origin_position_on_tape"][n])
        checks.need(int(position[origin]) == join["origin_position_on_tape"][n] and bool(r["ends"][origin]), "a start's origin is not an exchange event's last row")
        settled = int(np.searchsorted(ends, origin, "left"))
        level = sd * int(round(join["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
        f = {name: None for name in START_NAMES}
        f.update(trade_day=C["day"], trade_line=n, _sd=sd, _origin=origin, _settled=settled, _started=not join["no_start"][n])
        for line in LINES:
            b = lines[line]
            decider = w["s20"] if line == "line20" else w["s60"]
            i = int(np.searchsorted(b["ticks"], origin, "right")) - 1
            if i >= 0:
                c = b["calls"][i]
                tick = c["_tick"]
                f.update({f"{line}_last_call_line": c["call_line"], f"{line}_last_call_is": WITH[c["_sd"] * sd],
                          f"{line}_last_call_still_stands": bool(decider[origin] == c["_sd"] * sd),
                          f"{line}_last_call_seen_at_its_tick": c["seen_at_its_tick"],
                          f"{line}_last_call_seconds_before_the_origin": (int(received[origin]) - int(received[tick])) / NS_PER_SECOND,
                          f"{line}_last_call_ticks_before_the_origin": origin - tick,
                          f"{line}_last_call_exchange_events_before_the_origin": settled - int(np.searchsorted(ends, tick, "left")),
                          f"{line}_last_call_prints_before_the_origin": int(standing[origin]) - int(standing[tick]),
                          f"{line}_last_call_began_by": c["began_by"], f"{line}_last_call_came_from": c["came_from"], f"{line}_last_call_is_a_flip": c["is_a_flip"],
                          f"{line}_last_call_low_steps_from_the_bail_level": None if c["_level"] is None else sd * c["_sd"] * c["_level"] - level})
                f.update({f"{line}_last_call_{column}": c[column] for column in STANDING_COLUMN.values()})
                if c["_counts"] is not None:
                    f.update({f"origin_{line}_flips_with_less_against_{form}": _number(form, sd * c["_counts"][form]) for form in FORMS})
                    first = b["first_flip"]
                    f.update({f"origin_{line}_steps_a_contract_moved_price_with_less_against": None if c["_moved"] is None else sd * c["_moved"],
                              f"origin_{line}_first_flip_is": WITH[first["_sd"] * sd],
                              f"origin_{line}_first_flip_seconds_before_the_origin": (int(received[origin]) - int(received[first["_tick"]])) / NS_PER_SECOND})
            seen, unseen = b["to"][(sd, True)], b["to"][(sd, False)]
            j = int(np.searchsorted(b["ticks"][seen], origin, "right"))
            upto = int(b["ticks"][seen[j]]) if j < len(seen) else np.iinfo(np.int64).max
            f[f"{line}_next_call_with_not_seen_before_it"] = (int(np.searchsorted(b["ticks"][unseen], upto, "right"))
                                                              - int(np.searchsorted(b["ticks"][unseen], origin, "right")))
            if j < len(seen):
                c = b["calls"][int(seen[j])]
                tick = c["_tick"]
                e = int(np.searchsorted(ends, tick, "left"))
                f.update({f"{line}_next_call_with_line": c["call_line"],
                          f"{line}_next_call_with_seconds_after_the_origin": (int(received[tick]) - int(received[origin])) / NS_PER_SECOND,
                          f"{line}_next_call_with_ticks_after_the_origin": tick - origin,
                          f"{line}_next_call_with_exchange_events_after_the_origin": e - settled,
                          f"{line}_next_call_with_prints_after_the_origin": int(standing[tick]) - int(standing[origin]),
                          f"{line}_next_call_with_began_by": c["began_by"], f"{line}_next_call_with_is_a_flip": c["is_a_flip"],
                          f"{line}_next_call_with_own_quote_steps_from_the_origin": change(w["own"][settled], w["own"][e]),
                          f"{line}_next_call_with_other_quote_steps_from_the_origin": change(w["other"][settled], w["other"][e]),
                          f"{line}_next_call_with_print_steps_from_the_bail_level": int(q[int(standing[tick])]) - level})
                f.update({f"{line}_next_call_with_{column}": c[column] for column in STANDING_COLUMN.values()})
        f.update(_look_ahead_at(C, sd, origin))
        f.update(_so_far(C, sd, p, origin))
        if f["_started"]:
            tick_of = {name: None if join[f"{name}_position_on_tape"][n] is None else row_of(join[f"{name}_position_on_tape"][n]) for name in OUTS}
            with_row = None if join["dipole_first_with_position_on_tape"][n] is None else row_of(join["dipole_first_with_position_on_tape"][n])
            f.update(life(C, sd, p, origin, level, tick_of, with_row, w["against60"]))
            f["_tick_of"] = tick_of
        made.append(f)
    for n, f in enumerate(made):                            # the way back in after bail 2, and on a back line the start at the low before it
        if not f["_started"]:
            continue
        way, sd = join["direction"][n], f["_sd"]
        w = ways[sd]
        if join["kind"][n] in low_is_the_level:
            back = back_of.get((way, join["earliest_low_line"][n]))
            if back is not None:
                f["back_in_trade_line"] = back
                b2, origin = f["_tick_of"]["b2"], made[back]["_origin"]
                if not made[back]["_started"]:
                    f["back_in_is"] = BACK_IN[4]
                    continue
                f["back_in_is"] = BACK_IN[3] if b2 is None else BACK_IN[0] if origin > b2 else BACK_IN[1] if origin == b2 else BACK_IN[2]
                if b2 is not None:
                    f["back_in_start_print_before_bail_2"] = bool(int(ways["row"][join["start_print_number"][back]]) < b2)
                if b2 is not None and origin > b2:
                    e, settled = int(np.searchsorted(ends, b2, "left")), made[back]["_settled"]
                    f.update(back_in_seconds_after_bail_2=(int(received[origin]) - int(received[b2])) / NS_PER_SECOND, back_in_ticks_after_bail_2=origin - b2,
                             back_in_exchange_events_after_bail_2=settled - e, back_in_prints_after_bail_2=int(standing[origin]) - int(standing[b2]),
                             back_in_print_steps_from_bail_2=int(w["q"][join["start_print_number"][back]] - w["q"][int(standing[b2])]),
                             back_in_own_quote_steps_from_bail_2=change(w["own"][e], w["own"][settled]),
                             back_in_other_quote_steps_from_bail_2=change(w["other"][e], w["other"][settled]))
        if join["kind"][n] == STR.KINDS["back"]:
            first = at_the_low_of.get((way, join["earliest_low_line"][n]))
            if first is not None:
                f["back_of_at_the_low_trade_line"] = first
                if not made[first]["_started"]:
                    f["back_of_is"] = BACK_OF[4]
                else:
                    b2 = made[first]["_tick_of"]["b2"]
                    f["back_of_is"] = BACK_OF[3] if b2 is None else BACK_OF[0] if f["_origin"] > b2 else BACK_OF[1] if f["_origin"] == b2 else BACK_OF[2]
    for line in LINES:
        count_turnings(C, lines[line], f"{line}_", [f for f in made if f["_started"]])
    return made


# ---------------------------------------------------------------- the run

def look_ahead_of(day: str, rows_folder: Path, trade_day, upto=None) -> dict:
    """The look-ahead's own readings (root.look_ahead: the book walked level by level, the two stored lines and the flow
    over 300 seconds), with the events' ends they are read at."""
    r = LA.the_book(rows_folder, trade_day, upto)
    _, closes = trade_day_bounds(trade_day)
    readings = LA.the_readings(r, LA.the_lines(rows_folder, day, r, closes, upto))
    return dict(readings=readings, end_positions=r["position"][r["end_rows"]], end_received=r["received"][r["end_rows"]])


def _count(words) -> dict:
    out = {}
    for word in words:
        out[word] = out.get(word, 0) + 1
    return {str(k): int(v) for k, v in sorted(out.items(), key=lambda kv: str(kv[0]))}


def counts_of(calls: list, starts: list, join: dict) -> dict:
    """What the receipt says of the two tables: how many lines of each kind there are. No result is counted here."""
    out = dict(calls={}, starts={})
    for line in LINES:
        for way in PS.WAYS:
            mine = [f for f in calls if f["line"] == line and f["direction"] == way]
            out["calls"][f"{line}, {way}"] = dict(
                lines=len(mine), flips=sum(1 for f in mine if f["is_a_flip"]), came_from=_count(f["came_from"] for f in mine),
                began_by=_count(f["began_by"] for f in mine), seen_at_its_tick=sum(1 for f in mine if f["seen_at_its_tick"]),
                no_way_out_read=_count(f["no_way_out_read"] or "the ways out are read" for f in mine), low_is=_count(f["low_is"] or "no low" for f in mine),
                with_a_line_of_the_lows_table=sum(1 for f in mine if f["low_line"] is not None),
                with_no_start_standing=sum(1 for f in mine if f["starts_standing_at_the_call"] == 0))
    for kind in STR.KINDS.values():
        for way in PS.WAYS:
            mine = [f for n, f in enumerate(starts) if join["kind"][n] == kind and join["direction"][n] == way]
            out["starts"][f"{kind}, {way}"] = dict(
                lines=len(mine), no_start=sum(1 for f in mine if not f["_started"]),
                with_a_last_call_of_the_dipole=sum(1 for f in mine if f["line60_last_call_line"] is not None),
                with_a_next_call_of_the_dipole_to_the_trades_side=sum(1 for f in mine if f["line60_next_call_with_line"] is not None),
                with_a_first_going_back=sum(1 for f in mine if f["first_going_back_position_on_tape"] is not None),
                the_way_back_in=_count(f["back_in_is"] or "none" for f in mine), a_back_start_after=_count(f["back_of_is"] or "none" for f in mine))
    return out


def make(C: dict, join: dict) -> tuple:
    calls, lines = the_calls(C, join)
    return calls, the_starts(C, lines, join)


def placed(rows_folder: Path, day: str) -> dict:
    """The placed tables this program reads, each with its file."""
    after = rows_folder / "afterwards"
    return dict(lows=after / "swing-lows" / f"research-swing-lows-{day}.parquet", kin=after / "swing-lows" / f"research-swing-lows-candidates-{day}.parquet",
                humps=after / "swing-turns" / f"research-line-humps-and-price-{day}.parquet",
                step3=after / "swing-candidates" / f"research-swing-candidates-{day}.parquet",
                join=after / "swing-trades" / f"research-swing-trades-{day}.parquet")


def read(day, rows_folder) -> tuple:
    """Everything of a trade day the two tables are made from: (the context, the join table's columns, the files read)."""
    trade_day = parse_trade_day(str(day))
    PS.refuse_the_test_day(trade_day)
    day, rows_folder = f"{trade_day:%Y%m%d}", Path(rows_folder)
    s = LR.stored(rows_folder, day)
    s["by_tape_place"] = ST.by_tape_place(rows_folder, day, s)
    opens, closes = trade_day_bounds(trade_day)
    checks.need(opens <= int(s["time"][0]) and int(s["time"][-1]) < closes, "a stored trade is outside the trade day")
    r = SL.stored_rows(rows_folder, trade_day)
    e20, d60 = STR.lines_at_the_ticks(rows_folder, day, r)
    files = placed(rows_folder, day)
    lows, kin = LR.table(files["lows"], STR.LOWS_COLUMNS), LR.table(files["kin"], KIN_COLUMNS)
    humps, step3 = LR.table(files["humps"], HUMP_COLUMNS), LR.table(files["step3"], STEP_3_COLUMNS)
    join = LR.table(files["join"], JOIN_COLUMNS)
    C = context(day, s, r, e20, d60, lows, humps, step3, kin, tape_sides(rows_folder, day, s), look_ahead_of(day, rows_folder, trade_day), opens, closes)
    return C, join, files


def run(day, rows_folder, out) -> dict:
    trade_day = parse_trade_day(str(day))
    PS.refuse_the_test_day(trade_day)
    day, rows_folder, out = f"{trade_day:%Y%m%d}", Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents],
                "the output folder is inside the daily files: give a folder outside them")
    began = time.time()
    C, join, files = read(day, rows_folder)
    return write(day, rows_folder, out, C, join, files, began)


def write(day: str, rows_folder: Path, out: Path, C: dict, join: dict, files: dict, began: float = None) -> dict:
    """The two tables and the receipt of one trade day, from what `read` read (the check reads once and writes from it)."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    began = time.time() if began is None else began
    calls, starts = make(C, join)
    counts = counts_of(calls, starts, join)
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for name, made, names in ((f"research-fitting-calls-{day}.parquet", calls, CALL_NAMES), (f"research-fitting-starts-{day}.parquet", starts, START_NAMES)):
        table = pa.table({column: [f[column] for f in made] for column in names})
        pq.write_table(table, out / name, compression="zstd")
        written[name] = dict(lines=len(made), columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    receipt = dict(
        what="the bigger swings, the fitting (entry N-27): the calls of the two stored lines, each a start of its own with the ten ways out, "
             "and beside every line of the join table the last and the next call, the count of flips in 51 forms and the count turning, the "
             "look-ahead at the origin, the holds on the trade's own life, the dipole's first going back and the way back in after bail 2",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: every piece is an option with its record, never a gate; a "
                       "standing is a number, never a cut-off; nothing is dropped, ranked or discounted for being part of the picture (Greg, 2026-12-26)",
        his_go="'Yes to all three, you have my go and I'll raise your thinking' (Greg, 2026-12-26, forty-sixth session)",
        the_page_it_builds=PAGE, trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(C["s"]["price"])), stored_rows_read=int(len(C["r"]["position"])), exchange_events_read=int(len(C["r"]["end_rows"])),
        the_placed_tables_read={str(path.relative_to(rows_folder)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files.values()},
        files=written,
        columns={f"research-fitting-calls-{day}.parquet": [dict(name=n, what=w, known=k) for n, w, k in CALL_COLUMNS],
                 f"research-fitting-starts-{day}.parquet": [dict(name=n, what=w, known=k) for n, w, k in START_COLUMNS]},
        the_counts_forms=FORMS, the_program=dict(file="root/swing_fitting.py", sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),
        a_hold_at_a_repeated_price="the placed join table's receipt says a hold at a print at the same price as the print before is counted NOWHERE. "
                                   "That is answered here: `h1_...` and `h2_...` count EVERY print a hold's state stood at, a repeated price with the rest",
        what_the_counts_below_hold="how many lines fall in each word, kind and way. Among them are words of what CAME (how many starts' bail 2 never "
                                   "closed, how many have a first going back, how many calls have no way out read): sizes of groups, never a way "
                                   "out's result, a quote's change or a hold's outcome",
        seen_at_its_tick_said="a call not seen at its tick still enters the count of flips and can be a start's last call (the page); a decider asked "
                              "only at ticks never saw it, and the count turning may fall at such a call",
        no_fill_is_assumed="the own-side quote is the side a trade would be closed at by taking, the other-side quote the side it would be "
                           "opened at by taking. Which side a trade is opened or closed at is not said: each quote's change is its own",
        counts=counts, seconds=round(time.time() - began, 1))
    (out / f"FITTING-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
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
