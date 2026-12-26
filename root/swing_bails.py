"""THE BIGGER SWINGS, STEP 5: THE WAY OUT WHEN WRONG. Where each of the three bails would have closed every candidate's trade.

Greg's gameplan (markets-data `GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`, "Where we bail"): "Let's figure out a cutoff
where we bail on the trade ... We have to watch out for getting out too early if it just dips a little before going up."
DECIDED BY HIM: bail 2 closes the trade, bail 3 is the backstop, ALL THREE ARE WRITTEN DOWN ON EVERY TRADE. No fixed
number of ticks or seconds. HOW IT IS READ (his words, 2026-12-26): no right or wrong, only why and how; "We want
explains it"; "Anything that goes further is better". So this program COUNTS NOTHING AS RIGHT OR WRONG AND DRAWS NO
LINE: it lays, for every trade, where each bail fired, what stood there and what came. The three bails are three
OPTIONS with their record, never a gate.

ONE LINE FOR EVERY CANDIDATE OF STEP 3'S TABLE, LINE FOR LINE (`root.swing_candidates`: "a new price", the low itself;
"a line came over", a little after the low; both ways). THE TRADE: bought at the candidate (its print, or the print
standing when trades leaving brought a line over), THE LOW WE BOUGHT is the candidate's `low_price`, known at the
entry. A candidate for a turn down is the same trade turned over (sold at a high): for it the words "low", "below",
"lower", "higher", "best", "worst", "sellers" of the columns mean high, above, higher, lower, best and worst for the
short, and buyers. Price is the trade prints, in whole price steps; steps "from the entry" are counted the trade's way
(below zero: against it).

  A DIP THAT STAYS AT OR ABOVE THE LOW IS NEVER A BAIL (step 3's `steps_dipped_first` and step 4's table hold those dips).
  BAIL 1  the low breaks: the first print after the entry below the low.
  BAIL 2  the low breaks AND the sellers are back: the first place on the tape after the entry where the print standing
          is below the low WHILE the 20-second line is on the sellers' side (below zero) and the 60-second dipole has
          not come over to the buyers (it is not above zero: below, at zero or empty). The state is read AT EVERY PLACE
          ON THE TAPE: at every print (with the read that print made) and at every moment trades leave a line's span
          between two prints, in the order `root.swing_turns.by_tape_place` gives. So it can fire at bail 1's own print,
          or later: in the first stay below the low, or in a LATER stay after price had been back at or above the low
          (`bail2_in_the_first_stay` tells which); it cannot fire while the print standing is at or above the low.
  BAIL 3  a second lower low: after bail 1 price BOUNCED (a print above the lowest print so far since the break; no
          least size, the bounce's own size is carried) and then printed below that lowest print. THE NEW LOW is the
          lowest print before the bounce.
  THE CLOSE BY HIS RULE: bail 2 or bail 3, whichever fires first on the tape.

THE FIRST STAY BELOW THE LOW begins at bail 1's print and ends at the first print back at or above the low. Beside it:
how deep it went, how long it lasted, what each line did in it, and HOW FAR PRICE THEN WENT ON from the stay's deepest
print before it printed below that print: the trades a bail lets go before they went on are counted from this, each
with how far it went, nothing called good or bad.

WHEN A COLUMN IS KNOWN. Everything of a bail but `bail<n>_steps_came_back` is known AT THE BAIL'S OWN TICK: it holds
nothing of the tape later than the place where the bail fires (the check cuts the tape there and makes the table
again). That a bail did NOT fire is known only at the trade day's end. The whole table lies in `afterwards/` and is
never handed to a decider as it is. THE ROW OF A TRADE SHOWS THE BOOK BEFORE THE TRADE TOOK FROM IT (step 3's head):
the best bid and ask at a bail are those on the stored row of the bail's own tick, held from the last row that had one.
EVERY `steps` COLUMN IS FROM PRINT TO PRINT. Beside them, at the quote: the best bid and ask that stood at the entry and
at each bail, and THE BID'S CHANGE AND THE ASK'S CHANGE from the entry to the bail, each its own column, the trade's way
counted up. No fill is assumed: which side a trade would be opened or closed at is not said here.

The dipole is the stored 60-second line and the exhaustion the stored 20-second line; no line is made here. Each trade
day its own. Gross: no order, fill, fee or cost. Trade day 2023-10-18 is refused before anything of it is read.

    python3 -m root.swing_bails <trade day> --rows <the trade day's daily files> --out <a folder outside them>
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
from . import swing_turns as ST
from .price_swings import NS_PER_SECOND, parse_trade_day
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-bails/"
WHY_PLACE = "that a bail did not fire, and what came after one, are known only afterwards"
SOURCE = ("root.swing_bails over the stored tape trades, the stored 20-second and 60-second lines, step 2's humps (root.swing_turns) "
          "and the stored rows' best bid and ask")
BAILS = (1, 2, 3)
STANDS = {1: "with the trade", -1: "against the trade", 0: "at zero or empty"}
CLOSED_BY = ("bail 2", "bail 3", "bail 2 and bail 3 at the same print", "neither by the trade day's end")
AT_THE_ENTRY = "at the entry: nothing of the tape later than the candidate is in it"
AT_THE_BAIL = ("at the bail's own tick: nothing of the tape later than the place where the bail fires is in it (that the bail did "
               "NOT fire is known only at the trade day's end; ONLY `bail<n>_fired` says whether it fired: a cell can be empty "
               "though the bail fired, where no print stands between, the line's last read is itself empty or no row had a quote yet)")
A_KEY = ("only when the trade day is over: every 'a new price' of the whole trade day is numbered before the first 'a line came "
         "over'. It is a key to step 3's table, never a reading")
BOOK_BEFORE = "THE ROW OF A TRADE SHOWS THE BOOK BEFORE THAT TRADE TOOK FROM IT"
AT_THE_LATER_BAIL = ("at this bail's own tick where it fired; where it did not fire, only at the trade day's end (empty where bail 1 "
                     "did not fire)")
WHEN_THE_STAY_ENDS = "when price has printed back at or above the low, or the trade day has ended (empty where bail 1 did not fire)"
AFTERWARDS = "only afterwards"
GROUPS = ((0, 0, "0"), (1, 1, "1"), (2, 4, "2 to 4"), (5, 9, "5 to 9"), (10, 19, "10 to 19"), (20, None, "20 or more"))
NOT_BACK = "not back to the entry"
NONE_BETWEEN, BELOW_THE_ENTRY = "no print between", "never above the entry"
NO_PRINT_AFTER = "no print after the entry"
HOW_THE_COUNTS_ARE_NAMED = {
    "the cells": "each kind of candidate, line and way its own ('a new price | - | up'); nothing is summed across cells, averaged or ranked",
    "the step groups": "0, 1, 2 to 4, 5 to 9, 10 to 19, 20 or more: GROUPED ONLY TO BE READ; every amount is in the table, and no group is a "
                       "line drawn for a trade",
    "the_low_never_broke": "no print below the low before the trade day ended: no bail could fire. by_best_steps_to_the_end: the highest "
                           "print after the entry, in price steps from the entry; '" + NO_PRINT_AFTER + "': the entry stands at the trade "
                           "day's last print",
    "the_low_broke": "bail 1 fired. THE LOW BREAKS AT ANY TIME BEFORE THE TRADE DAY ENDS, often long after price had gone the trade's way",
    "distinct_first_breaks": "the distinct bail 1 prints the cell's lines stand on: MANY LINES SHARE ONE BREAK, so a count of lines is not "
                             "a count of separate moments",
    "by_how_far_price_then_went_on": "from the deepest print of the first stay below the low: the highest print before price printed below "
                                     "that deepest print, in price steps from the entry; '" + NOT_BACK + "': it did not come back to "
                                     "the entry before it printed below that deepest print (it may have later in the trade day)",
    "bail2_before_it_went_on / bail3_before_it_went_on": "the bail fired at or before that highest print",
    "closed_before_it_went_on": "bail 2 or bail 3 had fired at or before that highest print (in the group '" + NOT_BACK + "' price did not "
                                "come back to the entry before it printed below the stay's deepest print)",
    "not_closed_by_the_print_it_went_on_to": "neither bail 2 nor bail 3 had fired by that highest print. IT DOES NOT SAY THE TRADE WAS NEVER "
                                             "CLOSED: most of these lines are closed later, at a print below the low",
    "by_how_far_price_had_gone_before_the_low_broke": "the highest print between the entry and bail 1, in price steps from the entry; '"
                                                      + NONE_BETWEEN + "': bail 1 is the next print after the entry; '" + BELOW_THE_ENTRY
                                                      + "': every print between stood below the entry",
}

OWN = [   # (name, what, known)
    ("trade_day", "the trade day", AT_THE_ENTRY),
    ("candidate_line", "the line's number in step 3's table (afterwards/swing-candidates/), from 0: this table is that table line for "
                       "line, so EVERYTHING THAT STOOD AT THE ENTRY is that line's columns, not copied here", A_KEY),
    ("candidate", "the kind of candidate: 'a new price' or 'a line came over'", AT_THE_ENTRY),
    ("direction", "up: bought at a low; down: sold at a high (the same trade turned over)", AT_THE_ENTRY),
    ("line", "for 'a line came over': which line (line20 the 20-second exhaustion line, line60 the 60-second dipole line)", AT_THE_ENTRY),
    ("hump", "for 'a line came over': the hump's number in step 2's table", AT_THE_ENTRY),
    ("began_received_ns", "THE ENTRY'S MOMENT: the candidate's print's received time, or the moment trades left the line's span", AT_THE_ENTRY),
    ("began_by", "'a trade' or 'trades leaving' (a line came over with no tick of its own)", AT_THE_ENTRY),
    ("print_position_on_tape", "the print standing at the entry: the candidate's own print, or the last before trades leaving", AT_THE_ENTRY),
    ("entry_price", "THE ENTRY: that print's price (step 3's `print_price`)", AT_THE_ENTRY),
    ("low_price", "THE LOW WE BOUGHT: for 'a new price' the entry itself; for 'a line came over' the low the line came out of", AT_THE_ENTRY),
    ("low_position_on_tape", "the last print at that low up to the entry", AT_THE_ENTRY),
    ("steps_from_the_low", "price steps from that low to the entry (0 for 'a new price')", AT_THE_ENTRY),
    ("entry_best_bid", "the best bid on the stored row that stood at the entry (the row of the entry's print; for trades leaving the "
                       "last row received by that moment), held from the last row that had one, dollars. " + BOOK_BEFORE, AT_THE_ENTRY),
    ("entry_best_ask", "the best ask at the entry, read the same way", AT_THE_ENTRY),
]
PER_BAIL = [  # (name, what, known); the same for each of the three bails
    ("fired", "true where the bail fired before the trade day ended", "true: " + AT_THE_BAIL),
    ("by", "'a trade': it fired at a print; 'trades leaving': at a moment trades left a line's span (bail 2 only)", AT_THE_BAIL),
    ("received_ns", "the moment it fired", AT_THE_BAIL),
    ("print_position_on_tape", "the print standing where it fired: the print itself, or the last print before trades leaving", AT_THE_BAIL),
    ("print_price", "that print's price", AT_THE_BAIL),
    ("best_bid", "the best bid on the stored row that stood (the row of that print's tick; for trades leaving the last row received "
                 "by that moment), held from the last row that had one, dollars. " + BOOK_BEFORE, AT_THE_BAIL),
    ("best_ask", "the best ask, read the same way", AT_THE_BAIL),
    ("bid_steps_from_the_entry", "AT THE QUOTE: THE BID'S CHANGE, in price steps, from the row that stood at the entry to the row that "
                                 "stood at the bail, the trade's way counted up (empty where either had no bid yet). No fill is assumed", AT_THE_BAIL),
    ("ask_steps_from_the_entry", "AT THE QUOTE: THE ASK'S CHANGE, its own column, read the same way", AT_THE_BAIL),
    ("steps_from_the_entry", "FROM PRINT TO PRINT: price steps from the entry's print to that print, the trade's way counted up (below "
                             "zero: against the trade)", AT_THE_BAIL),
    ("steps_below_the_low", "price steps that print stands below the low we bought", AT_THE_BAIL),
    ("seconds_from_the_entry", "seconds from the entry to the bail", AT_THE_BAIL),
    ("tape_trades_from_the_entry", "prints from the entry's print to the print standing at the bail", AT_THE_BAIL),
    ("best_steps_before", "THE BEST PRINT BEFORE IT: the highest of the prints after the entry that stand before the bail's place on "
                          "the tape, in price steps from the entry (empty where no print stands between)", AT_THE_BAIL),
    ("worst_steps_before", "the worst print before it: the lowest of those prints, in price steps from the entry", AT_THE_BAIL),
    ("line20_value", "the 20-second line (exhaustion) at the bail: the last read up to it by place on the tape", AT_THE_BAIL),
    ("line20_stands", "where it stands for the trade: with the trade (the buyers' side for a buy), against the trade, at zero or empty", AT_THE_BAIL),
    ("line60_value", "the 60-second line (dipole) at the bail, read the same way", AT_THE_BAIL),
    ("line60_stands", "where it stands for the trade", AT_THE_BAIL),
    ("steps_came_back", "WHAT CAME AFTER IT: price steps price went the trade's way from the print standing at the bail before it "
                        "printed below that print (or by the trade day's end). FURTHER IS BETTER", AFTERWARDS),
]
LATER_BAIL = [  # for bails 2 and 3: what waiting past bail 1 came to
    ("in_the_first_stay", "true where this bail fired in THE FIRST STAY BELOW THE LOW (before price first printed back at or above the low "
                          "after bail 1); false where price had been back at or above the low and this bail fired in a LATER stay "
                          "below it: then it is no longer about the first break", AT_THE_BAIL),
    ("seconds_after_bail1", "seconds from bail 1 to this bail (0: at bail 1's own print, or at a later print received in the same "
                            "nanosecond; the print's place on the tape tells which)", AT_THE_BAIL),
    ("steps_past_bail1", "WHAT WAITING PAST BAIL 1 COST OR GAVE: price steps from bail 1's print to the print standing at this bail, "
                         "the trade's way counted up (below zero: waiting cost that many steps)", AT_THE_BAIL),
    ("best_steps_since_bail1", "the best print between bail 1 and this bail: the highest of the prints after bail 1's print that stand "
                               "before this bail's place (to the trade day's end where this bail did not fire), in price steps from "
                               "the entry; empty where none stands between", AT_THE_LATER_BAIL),
    ("worst_steps_since_bail1", "the worst of those prints, in price steps from the entry", AT_THE_LATER_BAIL),
    ("before_it_went_on", "true where this bail fired at or before the print price went on to after the first stay below the low "
                          "(`went_on_position_on_tape`): the bail let the trade go before it went on; false where it fired after that "
                          "print or did not fire. Where no print rose above the stay's deepest print, that deepest print "
                          "is itself the print price went on to, and `went_on_steps_from_the_entry` says how far that is (it can "
                          "be below zero: price did not come back to the entry before printing below that deepest print)", AFTERWARDS),
]
BAIL_3 = [
    ("bail3_new_low_price", "THE NEW LOW bail 3 broke: the lowest print since bail 1 before the bounce", AT_THE_BAIL),
    ("bail3_new_low_position_on_tape", "the last print at that new low before the bounce", AT_THE_BAIL),
    ("bail3_new_low_steps_below_the_low", "price steps the new low stands below the low we bought", AT_THE_BAIL),
    ("bail3_bounce_steps", "THE BOUNCE'S OWN SIZE: price steps from the new low up to the highest print between it and bail 3", AT_THE_BAIL),
    ("bail3_bounce_reached_the_low", "true where that highest print stood at or above the low we bought", AT_THE_BAIL),
]
STAY = [
    ("below_ended", "THE FIRST STAY BELOW THE LOW (it begins at bail 1's print): true where price printed back at or above the low "
                    "before the trade day ended", WHEN_THE_STAY_ENDS),
    ("below_seconds", "seconds from bail 1's print to that first print back at or above the low (empty where it did not come back)", WHEN_THE_STAY_ENDS),
    ("below_tape_trades", "prints in the stay (from bail 1's print to the last print before price was back, or to the last print)", WHEN_THE_STAY_ENDS),
    ("below_deepest_steps", "HOW DEEP: price steps the stay's lowest print stands below the low we bought", WHEN_THE_STAY_ENDS),
    ("below_deepest_position_on_tape", "the first print at that lowest price", WHEN_THE_STAY_ENDS),
    ("below_line20_most_against_value", "WHAT THE 20-SECOND LINE DID IN THE STAY: its value furthest on the sellers' side among the "
                                        "reads standing at any place of the stay (empty where it never stood there)", WHEN_THE_STAY_ENDS),
    ("below_line20_most_with_value", "its value furthest on the buyers' side among them (empty where it never stood there)", WHEN_THE_STAY_ENDS),
    ("below_line60_most_against_value", "the 60-second line (dipole), read the same way: furthest on the sellers' side", WHEN_THE_STAY_ENDS),
    ("below_line60_most_with_value", "furthest on the buyers' side", WHEN_THE_STAY_ENDS),
    ("went_on_steps_from_the_entry", "HOW FAR PRICE THEN WENT ON: from the stay's deepest print, the highest print before price "
                                     "printed below that deepest print (or by the trade day's end), in price steps from the entry "
                                     "(below zero: it did not come back to the entry before printing below that deepest print). "
                                     "FURTHER IS BETTER", AFTERWARDS),
    ("went_on_position_on_tape", "the first print at that highest price", AFTERWARDS),
    ("went_on_seconds_from_bail1", "seconds from bail 1's print to that print", AFTERWARDS),
    ("went_on_then_broke_lower", "true where price then printed below the stay's deepest print before the trade day ended", AFTERWARDS),
]
CLOSE = [
    ("closed_by", "THE CLOSE BY HIS RULE (bail 2 closes, bail 3 is the backstop): whichever of the two fires first on the tape: "
                  + "; ".join(repr(w) for w in CLOSED_BY), "at the close's own tick; 'neither' only at the trade day's end"),
    ("closed_steps_from_the_entry", "price steps from the entry to the print standing at that close (empty where neither fired)",
     "at the close's own tick"),
]
END = [
    ("end_print_position_on_tape", "the trade day's last print", AFTERWARDS),
    ("end_steps_from_the_entry", "WHERE THE TRADE STOOD AT THE TRADE DAY'S END: price steps from the entry to the last print", AFTERWARDS),
    ("end_below_the_low", "true where that last print stands below the low we bought", AFTERWARDS),
    ("best_steps_to_the_end", "the highest print after the entry by the trade day's end, in price steps from the entry (empty where the "
                              "entry stands at the last print)", AFTERWARDS),
    ("worst_steps_to_the_end", "the lowest print after the entry by the trade day's end, in price steps from the entry", AFTERWARDS),
]
COLUMNS = (OWN + [(f"bail{b}_{name}", what, known) for b in BAILS for name, what, known in PER_BAIL + (LATER_BAIL if b > 1 else [])]
           + BAIL_3 + STAY + CLOSE + END)
NAMES = [name for name, _, _ in COLUMNS]
AT_THE_BAIL_COLUMNS = {b: [f"bail{b}_{name}" for name, _, known in PER_BAIL + (LATER_BAIL if b > 1 else []) if known == AT_THE_BAIL]
                       + ([name for name, _, _ in BAIL_3] if b == 3 else []) for b in BAILS}


def _first(values: np.ndarray, start: int, test) -> int:
    """The first index at or after `start` where `test` holds (len(values) where none), read in widening pieces."""
    n, width = len(values), 64
    while start < n:
        hit = np.flatnonzero(test(values[start:start + width]))
        if len(hit):
            return start + int(hit[0])
        start, width = start + width, width * 2
    return n


def tape_places(s: dict) -> dict:
    """EVERY PLACE ON THE TAPE where the state of the two lines can change, in tape order: every print (with the read it
    made) and every moment trades left a line's span between two prints. For each place: the print standing, its moment,
    whether trades leaving made it; for each line the last read up to it; and where each print and each such moment is."""
    n, at = len(s["time"]), s["time"]
    leaving_keys, leaving_moments = [], []
    for line, name in ST.LINES.items():
        laid = s["by_tape_place"][line]
        leaving_keys.append(laid["key"][laid["leaving"]])
        leaving_moments.append(s[name + "_at"][laid["leaving"]])
    pairs = np.unique(np.stack([np.concatenate(leaving_keys), np.concatenate(leaving_moments)], 1), axis=0)
    key = np.concatenate([2 * np.arange(n, dtype=np.int64), pairs[:, 0]])
    moment = np.concatenate([at.astype(np.int64), pairs[:, 1]])
    order = np.lexsort((moment, key))                      # by place among the prints, then by the moment
    key, moment = key[order], moment[order]
    leaving = key % 2 == 1
    of_print = np.flatnonzero(~leaving)
    checks.need(len(of_print) == n and np.array_equal(key[of_print], 2 * np.arange(n)), "a print has no place of its own on the tape")
    of_leaving = {(int(k), int(m)): int(p) for p, k, m in zip(np.flatnonzero(leaving), key[leaving], moment[leaving])}
    out = dict(print=key // 2, moment=moment, leaving=leaving, of_print=of_print, of_leaving=of_leaving, last_read={}, side={})
    for line, name in ST.LINES.items():
        laid = s["by_tape_place"][line]
        mine = np.array([of_leaving[(int(k), int(m))] if away else of_print[k // 2]
                         for k, m, away in zip(laid["key"], s[name + "_at"], laid["leaving"])], np.int64)
        checks.need(bool(np.all(np.diff(mine) >= 0)), f"the reads of {line} are not in tape order")
        last = np.searchsorted(mine, np.arange(len(key)), "right") - 1
        side = ST.sides_of(s[name])
        out["last_read"][line] = last
        out["side"][line] = np.where(last >= 0, side[np.maximum(last, 0)], 0)
    return out


def the_candidates(s: dict, found: list) -> list:
    """Step 3's candidates in step 3's own order (every 'a new price', then step 2's humps), each with what the walk
    needs: the way, the print standing at the entry, its place among the prints and reads, its moment, its low's print."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    lines = SC.line_states(s)
    out = []
    for k, sd in SC.new_prices(s):
        out.append(dict(candidate=SC.KINDS[0], sd=sd, k=k, key=2 * k, began=int(s["time"][k]), leaving=False, line=None, hump=None, low=k))
    for f in found:
        d = lines[f["line"]]
        a, _, side = d["humps"][f["hump"]]
        checks.need(int(d["moments"][a]) == f["began_received_ns"] and ST.SIDE[side] == f["side"],
                    "a hump of step 2 was not found among the line's reads")
        checks.need(int(d["print"][a]) >= 0 and f["low_position_on_tape"] is not None, "a hump began before the trade day's first print")
        out.append(dict(candidate=SC.KINDS[1], sd=1 if f["direction"] == "up" else -1, k=int(d["print"][a]), key=int(d["key"][a]),
                        began=f["began_received_ns"], leaving=bool(d["leaving"][a]), line=f["line"], hump=f["hump"],
                        low=place[f["low_position_on_tape"]]))
    return out


def bails(day: str, s: dict, made: list, quotes: dict) -> list:
    """One line a candidate: the columns of COLUMNS."""
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    at, n, position, price = s["time"].astype(np.int64), len(s["time"]), s["position"], s["price"]
    places = tape_places(s)
    P = len(places["print"])
    values = {line: s[name] for line, name in ST.LINES.items()}
    by_way = {}
    for sd in (1, -1):
        q = sd * steps
        up = np.flatnonzero(np.r_[False, q[1:] > q[:-1]])                      # every print above the print before it
        sellers_back = np.flatnonzero((places["side"]["line20"] * sd == -1) & (places["side"]["line60"] * sd != 1))
        by_way[sd] = dict(q=q, after=SC._nearest(q)[1].astype(np.int64), up=up, back=sellers_back, back_q=q[places["print"][sellers_back]])

    def standing(name, by, value):                         # the quote on the last stored row, up to that row, that had one
        i = int(np.searchsorted(quotes[name][by], value, "right")) - 1
        return float(quotes[name]["price"][i]) if i >= 0 else None

    out = []
    for number, c in enumerate(made):
        sd, k = c["sd"], c["k"]
        w = by_way[sd]
        q, after = w["q"], w["after"]
        low, entry = int(q[c["low"]]), int(q[k])
        checks.need(c["low"] <= k and low <= entry and int(q[c["low"]:k + 1].min()) == low, "a candidate's low is not the low up to its entry")
        r = {name: None for name in NAMES}
        r.update(trade_day=day, candidate_line=number, candidate=c["candidate"], direction="up" if sd == 1 else "down", line=c["line"],
                 hump=c["hump"], began_received_ns=c["began"], began_by="trades leaving" if c["leaving"] else "a trade",
                 print_position_on_tape=int(position[k]), entry_price=float(price[k]), low_price=float(price[c["low"]]),
                 low_position_on_tape=int(position[c["low"]]), steps_from_the_low=entry - low)

        by0 = ("received", c["began"]) if c["leaving"] else ("position", int(position[k]))
        bid0, ask0 = standing("bid", *by0), standing("ask", *by0)
        r.update(entry_best_bid=bid0, entry_best_ask=ask0)
        in_steps = lambda dollars: None if dollars is None else int(round(dollars * PS.STEPS_PER_DOLLAR))

        def at_place(b, p):                                # everything of a bail that is known at its own tick
            t, away = int(places["print"][p]), bool(places["leaving"][p])
            moment = int(places["moment"][p])
            by = ("received", moment) if away else ("position", int(position[t]))
            before = q[k + 1:t + 1 if away else t]         # the prints after the entry standing before the bail's place
            f = dict(fired=True, by="trades leaving" if away else "a trade", received_ns=moment, print_position_on_tape=int(position[t]),
                     print_price=float(price[t]), best_bid=standing("bid", *by), best_ask=standing("ask", *by),
                     bid_steps_from_the_entry=None, ask_steps_from_the_entry=None,
                     steps_from_the_entry=int(q[t]) - entry, steps_below_the_low=low - int(q[t]),
                     seconds_from_the_entry=(moment - c["began"]) / NS_PER_SECOND, tape_trades_from_the_entry=t - k,
                     best_steps_before=int(before.max()) - entry if len(before) else None,
                     worst_steps_before=int(before.min()) - entry if len(before) else None)
            for line in ST.LINES:
                i = int(places["last_read"][line][p])
                f[f"{line}_value"] = SC._f(values[line][i]) if i >= 0 else None
                f[f"{line}_stands"] = STANDS[int(places["side"][line][p]) * sd]
            for side, was in (("bid", bid0), ("ask", ask0)):
                if was is not None and f[f"best_{side}"] is not None:
                    f[f"{side}_steps_from_the_entry"] = sd * (in_steps(f[f"best_{side}"]) - in_steps(was))
            f["steps_came_back"] = int(q[t:after[t]].max() - q[t])
            r.update({f"bail{b}_{name}": value for name, value in f.items()})
            return t

        last = n - 1
        r.update(end_print_position_on_tape=int(position[last]), end_steps_from_the_entry=int(q[last]) - entry, end_below_the_low=bool(q[last] < low),
                 best_steps_to_the_end=int(q[k + 1:].max()) - entry if k < last else None,
                 worst_steps_to_the_end=int(q[k + 1:].min()) - entry if k < last else None)
        for b in BAILS:
            r[f"bail{b}_fired"] = False
        j1 = int(after[c["low"]])                           # BAIL 1: the first print below the low
        checks.need(j1 > k, "a candidate's low broke before its entry")
        if j1 == n:
            r["closed_by"] = CLOSED_BY[3]
            out.append(r)
            continue
        p1 = int(places["of_print"][j1])
        at_place(1, p1)
        fired = {1: p1}
        back = _first(q, j1 + 1, lambda v: v >= low)          # THE FIRST STAY BELOW THE LOW: from bail 1's print to the print back
        back_place = int(places["of_print"][back]) if back < n else P
        i = _first(w["back_q"], int(np.searchsorted(w["back"], p1, "left")), lambda v: v < low)
        if i < len(w["back"]):                              # BAIL 2: below the low while the sellers are back
            fired[2] = int(w["back"][i])
            at_place(2, fired[2])
        u = int(np.searchsorted(w["up"], j1, "right"))
        if u < len(w["up"]):                                # BAIL 3: a bounce, then a print below the low before the bounce
            new_low = int(w["up"][u]) - 1
            j3 = int(after[new_low])
            if j3 < n:
                fired[3] = int(places["of_print"][j3])
                at_place(3, fired[3])
                bounce = int(q[new_low + 1:j3].max())
                r.update(bail3_new_low_price=float(price[new_low]), bail3_new_low_position_on_tape=int(position[new_low]),
                         bail3_new_low_steps_below_the_low=low - int(q[new_low]), bail3_bounce_steps=bounce - int(q[new_low]),
                         bail3_bounce_reached_the_low=bool(bounce >= low))
        deepest = j1 + int(np.argmin(q[j1:back]))
        lower = int(after[deepest])
        top = deepest + int(np.argmax(q[deepest:lower]))
        r.update(below_ended=back < n, below_seconds=(int(at[back]) - int(at[j1])) / NS_PER_SECOND if back < n else None,
                 below_tape_trades=back - j1, below_deepest_steps=low - int(q[deepest]), below_deepest_position_on_tape=int(position[deepest]),
                 went_on_steps_from_the_entry=int(q[top]) - entry, went_on_position_on_tape=int(position[top]),
                 went_on_seconds_from_bail1=(int(at[top]) - int(at[j1])) / NS_PER_SECOND, went_on_then_broke_lower=lower < n)
        p_end = int(places["of_print"][back]) - 1 if back < n else P - 1
        for line in ST.LINES:
            a, z = int(places["last_read"][line][p1]), int(places["last_read"][line][p_end])
            mine = values[line][max(a, 0):z + 1]
            mine = mine[~np.isnan(mine)] * sd
            r[f"below_{line}_most_against_value"] = float(mine.min()) * sd if len(mine) and mine.min() < 0 else None
            r[f"below_{line}_most_with_value"] = float(mine.max()) * sd if len(mine) and mine.max() > 0 else None
        went_on_place = int(places["of_print"][top])
        for b in (2, 3):
            if b in fired:
                t, away = int(places["print"][fired[b]]), bool(places["leaving"][fired[b]])
                between = q[j1 + 1:t + 1 if away else t]
                r[f"bail{b}_seconds_after_bail1"] = (int(places["moment"][fired[b]]) - int(at[j1])) / NS_PER_SECOND
                r[f"bail{b}_steps_past_bail1"] = int(q[t]) - int(q[j1])
                r[f"bail{b}_in_the_first_stay"] = bool(fired[b] < back_place)
            else:
                between = q[j1 + 1:]
            r[f"bail{b}_best_steps_since_bail1"] = int(between.max()) - entry if len(between) else None
            r[f"bail{b}_worst_steps_since_bail1"] = int(between.min()) - entry if len(between) else None
            r[f"bail{b}_before_it_went_on"] = bool(b in fired and fired[b] <= went_on_place)
        two, three = fired.get(2), fired.get(3)
        if two is None and three is None:
            r["closed_by"] = CLOSED_BY[3]
        else:
            first = 2 if three is None or (two is not None and two < three) else 3
            r["closed_by"] = CLOSED_BY[2] if two == three else CLOSED_BY[first - 2]
            r["closed_steps_from_the_entry"] = r[f"bail{first}_steps_from_the_entry"]
        out.append(r)
    return out


def _group(steps) -> str:
    return NOT_BACK if steps < 0 else next(g for lo, hi, g in GROUPS if steps >= lo and (hi is None or steps <= hi))


def counts_of(lines: list) -> dict:
    """THE COUNTS, each kind of candidate, line and way its own, nothing averaged: the trades whose low never
    broke (no bail could fire), and the trades whose low broke BY HOW FAR PRICE THEN WENT ON from the first stay below the
    low (in price steps from the entry; grouped only to be read, every amount is in the table): how many of them each bail
    fired on before price went on, and on how many bail 2 or bail 3 had fired by the print it went on to or had not. THE LOW BREAKS
    AT ANY TIME BEFORE THE TRADE DAY ENDS, often long after price had gone the trade's way: so the same trades are laid
    again BY HOW FAR PRICE HAD GONE BEFORE THE LOW BROKE (the best print before bail 1, steps from the entry), each group
    by how far price then went on."""
    names = [NOT_BACK] + [g for _, _, g in GROUPS]
    before = [NONE_BETWEEN, BELOW_THE_ENTRY] + [g for _, _, g in GROUPS]
    out = {}
    for r in lines:
        cell = out.setdefault(" | ".join(str(v) for v in (r["candidate"], r["line"] or "-", r["direction"])), dict(
            candidates=0, the_low_never_broke=dict(candidates=0, by_best_steps_to_the_end={g: 0 for g in [NO_PRINT_AFTER] + names}),
            the_low_broke=dict(candidates=0, distinct_first_breaks=set(), bail2_at_bail1s_own_print=0, bail2_fired=0,
                               bail2_fired_in_the_first_stay=0, bail2_fired_in_a_later_stay=0, bail3_fired=0,
                               bail3_fired_in_the_first_stay=0, bail3_fired_in_a_later_stay=0,
                               closed_by={w: 0 for w in CLOSED_BY},
                               by_how_far_price_then_went_on={g: dict(candidates=0, bail2_before_it_went_on=0, bail3_before_it_went_on=0,
                                                                      closed_before_it_went_on=0, not_closed_by_the_print_it_went_on_to=0) for g in names},
                               by_how_far_price_had_gone_before_the_low_broke={
                                   h: dict(candidates=0, then_went_on={g: dict(candidates=0, closed_before_it_went_on=0, not_closed_by_the_print_it_went_on_to=0)
                                                                       for g in names}) for h in before})))
        cell["candidates"] += 1
        if not r["bail1_fired"]:
            never = cell["the_low_never_broke"]
            never["candidates"] += 1
            best = r["best_steps_to_the_end"]
            never["by_best_steps_to_the_end"][NO_PRINT_AFTER if best is None else _group(best)] += 1
            continue
        broke = cell["the_low_broke"]
        broke["candidates"] += 1
        broke["distinct_first_breaks"].add(r["bail1_print_position_on_tape"])
        for b in (2, 3):
            if r[f"bail{b}_fired"]:
                broke[f"bail{b}_fired_in_the_first_stay" if r[f"bail{b}_in_the_first_stay"] else f"bail{b}_fired_in_a_later_stay"] += 1
        broke["bail2_at_bail1s_own_print"] += bool(r["bail2_fired"] and r["bail2_by"] == "a trade"       # the same print, not only the same nanosecond
                                                   and r["bail2_print_position_on_tape"] == r["bail1_print_position_on_tape"])
        broke["bail2_fired"] += r["bail2_fired"]
        broke["bail3_fired"] += r["bail3_fired"]
        broke["closed_by"][r["closed_by"]] += 1
        g = broke["by_how_far_price_then_went_on"][_group(r["went_on_steps_from_the_entry"])]
        either = r["bail2_before_it_went_on"] or r["bail3_before_it_went_on"]
        g["candidates"] += 1
        g["bail2_before_it_went_on"] += r["bail2_before_it_went_on"]
        g["bail3_before_it_went_on"] += r["bail3_before_it_went_on"]
        g["closed_before_it_went_on"] += either
        g["not_closed_by_the_print_it_went_on_to"] += not either
        had = r["bail1_best_steps_before"]
        h = broke["by_how_far_price_had_gone_before_the_low_broke"][NONE_BETWEEN if had is None else BELOW_THE_ENTRY if had < 0 else _group(had)]
        h["candidates"] += 1
        g = h["then_went_on"][_group(r["went_on_steps_from_the_entry"])]
        g["candidates"] += 1
        g["closed_before_it_went_on"] += either
        g["not_closed_by_the_print_it_went_on_to"] += not either
    for cell in out.values():
        cell["the_low_broke"]["distinct_first_breaks"] = len(cell["the_low_broke"]["distinct_first_breaks"])
    return out


def make(day: str, s: dict, quotes: dict) -> list:
    """The table from the tape as handed (`s` with `by_tape_place`, and the quotes): the check hands it a tape cut short."""
    swings = PS.swings(day, s["position"], s["time"], s["price"])
    return bails(day, s, the_candidates(s, ST.humps(day, swings, s, quotes)), quotes)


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
    for name in ST.LINES.values():                         # no read of a line lies in the halt or after the trade day
        checks.need(len(s[name + "_at"]) == 0 or (opens <= int(s[name + "_at"][0]) and int(s[name + "_at"][-1]) < closes),
                    f"a stored read of the {name} line is outside the trade day")
    s["by_tape_place"] = ST.by_tape_place(rows_folder, day, s)
    lines = make(day, s, ST.quote_rows(rows_folder, trade_day))
    out.mkdir(parents=True, exist_ok=True)
    name = f"research-swing-bails-{day}.parquet"
    table = pa.table({column: [r[column] for r in lines] for column in NAMES})
    pq.write_table(table, out / name, compression="zstd")
    receipt = dict(
        what="the bigger swings, step 5: the way out when wrong. For every candidate of step 3's table, where each of the three bails "
             "would have closed its trade, what stood there and what came",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: the three bails are three options, each with its record; "
                       "what stood, what came, and what explains each group; further is better (Greg, 2026-12-26)",
        the_bails=dict(
            bail_1="the low breaks: the first print after the entry below the low we bought",
            bail_2="the low breaks AND the sellers are back: the first place on the tape after the entry where the print standing is below "
                   "the low while the 20-second line is below zero and the 60-second dipole is not above zero (below, at zero or empty); "
                   "read at every print and at every moment trades leave a line's span. THIS ONE CLOSES (Greg, 2026-12-26)",
            bail_3="a second lower low: after bail 1 a print above the lowest print so far (a bounce of any size, its size carried), then a "
                   "print below that lowest print. THE BACKSTOP",
            never="a dip that stays at or above the low is never a bail",
            a_down_candidate="the same trade turned over: sold at a high; low, below, sellers mean high, above, buyers"),
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])),
        files={name: dict(lines=len(lines), columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())},
        columns=[dict(name=n, what=w, known=k) for n, w, k in COLUMNS],
        what_stood_at_the_entry="in step 3's table (afterwards/swing-candidates/): the line of the same number (`candidate_line`); "
                                "nothing of it is copied here",
        dips_above_the_low="a dip that stays at or above the low fires no bail and is not laid again: step 3's `steps_dipped_first` and "
                           "step 4's table (afterwards/swing-rides/) hold every print of it",
        the_candidates_are_not_separate_trades="many candidates stand on one low and share what came after it (a hump's line and the new "
                                               "price it came out of; the small swings inside the big ones): a count of lines is not a "
                                               "count of separate moments",
        the_quote_at_a_bail=BOOK_BEFORE + ": the best bid and ask at the entry and at a bail are those on the stored row of that tick, held "
                            "from the last row that had one (for trades leaving, the last row received by that moment). A print can stand "
                            "beyond or inside that quote",
        steps_are_from_print_to_print="every `steps` column is counted from print to print. AT THE QUOTE there are, each its own column, "
                                      "the bid's change and the ask's change from the entry to each bail (`bail<n>_bid_steps_from_the_entry`, "
                                      "`bail<n>_ask_steps_from_the_entry`). No fill is assumed and none is in any figure: WHICH SIDE A "
                                      "TRADE WOULD BE OPENED OR CLOSED AT IS NOT SAID HERE, so neither change is a trade's result at the "
                                      "quote (a buy opened at the ask and closed at the bid differs from the bid's change by the spread "
                                      "at the entry)",
        bail_2_and_3_in_a_later_stay="bail 2 (and bail 3) can fire after price had been back at or above the low, in a LATER stay below it: "
                                     "`bail<n>_in_the_first_stay` is false there, and the bail is then no longer about the first break",
        how_the_counts_are_named=HOW_THE_COUNTS_ARE_NAMED,
        lines_whose_low_broke=sum(1 for r in lines if r["bail1_fired"]),
        distinct_first_breaks_each_way=len({(r["direction"], r["bail1_print_position_on_tape"]) for r in lines if r["bail1_fired"]}),
        counts=counts_of(lines), seconds=round(time.time() - began, 1))
    (out / f"SWING-BAILS-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], the_candidates_are_not_separate_trades=receipt["the_candidates_are_not_separate_trades"],
                          lines_whose_low_broke=receipt["lines_whose_low_broke"],
                          distinct_first_breaks_each_way=receipt["distinct_first_breaks_each_way"], counts=receipt["counts"],
                          seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
