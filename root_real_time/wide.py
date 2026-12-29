"""THE 57 MEMBERS THAT ARE NOT FORMS OF THE COUNT, each its own column, read at a line's origin and handed as words: the
statements of `root.swing_fitting.the_starts`, `the_calls`, `_look_ahead_at`, `_so_far`, `life`; `root.swing_lows`;
`root.swing_trades` (the start's lows and A8); `root.fitting_counts.starts_table`; `root.look_ahead.the_readings`, forward.
Everything is carried: nothing walks back over the rows, the prints or the calls, and nothing waits on a later row. A
member a line does not hold is said by the stored program's word for that (NOT_HERE); a stored empty cell by EMPTY.
The door feeds it at each step; a call's words are made for every call, of any kind, at its origin."""
from bisect import bisect_left, bisect_right
from sys import intern

from .errors import RealTimeRootError
from .lines import Line
from .members import _sign, side as on_side
from .names import (A_TRADE, AT_THE_ORIGIN_WORDS, BACK_OF, BACK_OF_NOT_CLOSED, EMPTY, EXTREME, FLOW_SECONDS,
                    HALT_EASTERN, HOLD_STATES, LEAVING, LEVEL_WORDS, LEVELS, LOW_IS, NO_LIFE, NO_LOW_LINE, NO_LOW_OPENING,
                    NONE_YET, NOT_HERE, NS_PER_SECOND, OPEN_EASTERN, STANDS, TO, WITH)

LINES_OF = ("line20", "line60")
# held by the table of starts alone
STARTS_ONLY = ("other_kinds_at_this_print_side_and_bail_level", "low_level_at_the_event_end",
               *(f"{line}_last_call_{tail}" for line in LINES_OF
                 for tail in ("is", "still_stands", "seen_at_its_tick", "began_by", "came_from", "is_a_flip", "in_four_words")),
               "line20_last_call_low_steps_from_the_bail_level",
               *(f"origin_{line}_{tail}" for line in LINES_OF
                 for tail in ("steps_a_contract_moved_price_with_less_against", "first_flip_is")),
               "life_at_the_quote", "the_first_second_after_the_open", "back_of_own_quote_steps_from_bail_2",
               "back_of_other_quote_steps_from_bail_2", "back_of_is_at_the_origin")
# held by the table of calls alone
CALLS_ONLY = ("began_by", "came_from", "value_at_the_beginning", "other_side_most_one_sided_value",
              "old_stretch_contracts_its_way", "old_stretch_print_steps_its_way",
              "steps_a_contract_moved_price_buying_less_selling", "first_flip_so_far", "low_is", "why_no_low_line",
              "seen_at_its_tick", "start_steps_from_the_bail_level", "contract_figure_with_less_against")
# the book readings at 2, 5 and 10 levels and of the whole book, and the lines' readings
SIZE_LEVELS = (2, 5, 10)
BOOK_NAMES = tuple(f"size_of_the_best_{k}_levels" for k in SIZE_LEVELS) + ("size_of_the_whole_book",)
LINE_NAMES = ("line_20s_side", "line_20s_turn", "line_60s_side", "line_60s_turn", "flow_300s_side", "flow_300s_turn")
BOTH = ("origin_own_quote_steps_from_the_bail_level", "origin_other_quote_steps_from_the_bail_level", "origin_line60",
        "start_steps_above_the_trade_days_low_so_far", "start_place_in_the_trade_days_range_so_far",
        *(f"origin_{name}" for name in BOOK_NAMES + LINE_NAMES), "later_extreme_so_far",
        "start_steps_from_the_trade_days_first_print", "origin_hold_state")
WIDE = STARTS_ONLY + CALLS_ONLY + BOTH
if not all(k in LEVELS for k in SIZE_LEVELS):
    raise RealTimeRootError("the stored program's level counts do not hold the ones made here")


def _truth(value) -> str:
    return EMPTY if value is None else "true" if value else "false"


def hold_state(q_print: int, highest: int, start: int, level: int, s20: int, s60: int) -> str:
    """`root.swing_fitting.hold_state`, the trade's way up."""
    if q_print == highest and q_print > start and s20 == -1 and s60 == -1:
        return HOLD_STATES[0]
    if q_print < highest and highest > level:
        if s20 == 1 and highest - q_print <= q_print - level:
            return HOLD_STATES[1]
        if s20 == -1 and s60 == -1 and highest - q_print > q_print - level:
            return HOLD_STATES[2]
    return HOLD_STATES[3]


class FlowLine(Line):
    """The flow over 300 seconds: the lines' own reads by `crypto_ng.tick`, over that span."""

    def __init__(self, sided):
        super().__init__(LINES_OF[0], sided)
        self.name, self.span = "flow300", FLOW_SECONDS * NS_PER_SECOND


class Turn:
    """Which way a line last moved (`root.look_ahead._turn`), carried read by read."""

    def __init__(self, line):
        self.line, self.done, self.value = line, 0, 0

    def now(self) -> int:
        reads = self.line.reads
        for k in range(self.done, len(reads)):
            v, before = reads[k]["flow"], reads[k - 1]["flow"] if k else None
            if v is None or before is None:
                self.value = 0
            elif v != before:
                self.value = 1 if v > before else -1
        self.done = len(reads)
        return self.value


class Wide:
    def __init__(self, sided, prints, book, lines, calls, closes_ns: int):
        self.prints, self.book, self.lines, self.calls = prints, book, lines, calls
        seconds = (24 - OPEN_EASTERN.hour + HALT_EASTERN.hour) * 3600       # opens the evening before the named date
        self.opens = closes_ns - seconds * NS_PER_SECOND
        self.flow = FlowLine(sided)
        self.turns = dict(line_20s=Turn(lines["line20"]), line_60s=Turn(lines["line60"]), flow_300s=Turn(self.flow))
        self.stay_first = []                           # for each print: the first print of its stay at one price
        self.lows_open = []                            # the lows of the exchange event now open
        self.low_level = {}                            # (low's print, way) -> the level at the end of its own event
        self.at_low_start = {}                         # (low's print, way) -> the start of kind 'at the low'
        self.b2_open, self.b2 = [], {}                 # bail 2 closed in the open event; number -> (place, bid, ask at its end)
        self.gained = {n: {1: 0, -1: 0} for n in LINES_OF}
        self.traded = {n: {1: 0, -1: 0} for n in LINES_OF}
        self.first = {n: None for n in LINES_OF}

    # ---------------------------------------------------------------- what is carried

    def leaving_before(self, t: int, position: int) -> None:
        self.flow.leaving_before(t, position, (self.prints.times, self.prints.positions))

    def read(self, t: int, position: int, sided: bool) -> None:
        prints = (self.prints.times, self.prints.positions)
        if sided:
            self.flow.trade(t, position, prints)
        elif self.flow.due() == t:
            self.flow.leaving_at(t, position, prints)

    def print_row(self, steps: int, bid, ask, started: list, earliest: dict) -> None:
        """A print, after its starts are made: `started`, the starts decided at it; `earliest`, their earliest lows."""
        p = len(self.prints.steps) - 1
        previous = self.prints.steps[p - 1] if p else None
        self.stay_first.append(self.stay_first[p - 1] if p and previous == steps else p)
        for low in self.lows_open:
            if low["sd"] * steps < low["level"]:
                low["inside"] = True
        if previous is not None and previous != steps:
            sd = 1 if steps < previous else -1
            own, other = (bid, ask) if sd == 1 else (ask, bid)
            self.lows_open.append(dict(k=p, sd=sd, level=sd * steps, inside=False, own0=None if own is None else sd * own,
                                       other0=None if other is None else sd * other))
        same = {}
        for s in started:
            s["low"] = earliest[(s["prefix"], s["sd"], s["level"])]
            same.setdefault((s["sd"], s["level"]), []).append(s)
            if s["prefix"] == "at_the_low":
                self.at_low_start[(p, s["sd"])] = s
        for s in started:
            s["others"] = "; ".join(x["kind"] for x in same[(s["sd"], s["level"])] if x is not s)

    def call_made(self, call: dict, hump: dict, own) -> None:
        """At the call's tick."""
        name, sd, q = call["line"], call["sd"], self.prints.steps
        figures = call["figures"]
        if call["flip"]:
            self.first[name] = self.first[name] or sd
            if figures["print_steps"] is not None:
                self.gained[name][-sd] += figures["print_steps"]
                self.traded[name][-sd] += figures["contracts"]
        gained, traded = self.gained[name], self.traded[name]
        moved = gained[1] / traded[1] - gained[-1] / traded[-1] if traded[1] > 0 and traded[-1] > 0 else None
        k, a = hump["print"], hump["read"]
        before = own.reads[a - 1]["flow"] if a else None
        came_from = ("the first read" if a == 0 else
                     "the other side" if on_side(before, sd) == -1 else "zero or empty")
        low_is, why_no_low = None, None
        if k >= 0 and call["level"] is not None:
            price = sd * call["level"]
            places = self.prints.at_price[price]
            low_at = places[bisect_right(places, k) - 1]
            last = k if hump["leaving"] else k - 1
            low_is = LOW_IS[0] if hump["first"] <= low_at <= last else (LOW_IS[1] if not hump["leaving"] and low_at == k
                                                                        else LOW_IS[2])
            f = self.stay_first[low_at]
            why_no_low = NO_LOW_OPENING if f == 0 else None if sd * q[f - 1] > sd * q[f] else NO_LOW_LINE
        call["wide"] = dict(p=len(q) - 1, began_by=LEAVING if hump["leaving"] else A_TRADE, came_from=came_from,
                            value=hump["value"], moved=moved, first=self.first[name], low_is=low_is, why_no_low=why_no_low)

    def closes(self, closes: list) -> None:
        for c in closes:
            if c["way"] == "b2" and c["table"] == 0:
                self.b2_open.append((c["key"], c["close_position_on_tape"]))

    def event_end(self, bid, ask) -> None:
        """The last row of an exchange event, before its lines are made."""
        for low in self.lows_open:
            sd, level = low["sd"], low["level"]
            own = bid if sd == 1 else ask
            own = None if own is None else sd * own
            on_own_side = low["own0"] is not None and low["other0"] is not None and level <= low["own0"]
            self.low_level[(low["k"], sd)] = (LEVEL_WORDS[0] if low["inside"] else LEVEL_WORDS[4] if own is None else
                                              LEVEL_WORDS[1] if own >= level else
                                              LEVEL_WORDS[2] if on_own_side else LEVEL_WORDS[3])
        self.lows_open = []
        for number, position in self.b2_open:
            self.b2[number] = (position, bid, ask)
        self.b2_open = []

    # ---------------------------------------------------------------- the words at an origin

    def readings(self) -> dict:
        """The book's four further readings and the lines' six, raw (+1, -1, 0), at the last row of an exchange event."""
        out = {}
        empty, lines, prices = self.book.one_side_empty(), self.book.lines, self.book.prices
        for k in SIZE_LEVELS:
            bid = 0 if empty else sum(lines[0][p] for p in prices[0][-k:])
            ask = 0 if empty else sum(lines[1][p] for p in prices[1][:k])
            out[f"size_of_the_best_{k}_levels"] = (bid > ask) - (bid < ask)
        bid, ask = (0, 0) if empty else self.book.total
        out["size_of_the_whole_book"] = (bid > ask) - (bid < ask)
        for name, line in (("line_20s", self.lines["line20"]), ("line_60s", self.lines["line60"]), ("flow_300s", self.flow)):
            out[f"{name}_side"], out[f"{name}_turn"] = line.side, self.turns[name].now()
        return out

    def _so_far(self, sd: int, p: int) -> dict:
        """Of the prints before print `p`, and `p` itself."""
        q = self.prints.steps
        out = dict.fromkeys(("later_extreme_so_far", "start_steps_above_the_trade_days_low_so_far",
                             "start_place_in_the_trade_days_range_so_far",
                             "start_steps_from_the_trade_days_first_print"), EMPTY)
        if p < 0:
            return out
        out["start_steps_from_the_trade_days_first_print"] = _sign(sd * (q[p] - q[0]))
        if p == 0:
            return out
        low, high = self.prints.lowest.of(0, p - 1), self.prints.highest.of(0, p - 1)
        if sd == -1:
            low, high = high, low                      # turned: the trade's low is the day's highest price
        steps = sd * (q[p] - low)
        out["start_steps_above_the_trade_days_low_so_far"] = _sign(steps)
        out["start_place_in_the_trade_days_range_so_far"] = _sign(steps if low != high else None)
        if low != high:
            a, b = (self.prints.at_price[v][bisect_left(self.prints.at_price[v], p) - 1] for v in (low, high))
            out["later_extreme_so_far"] = EXTREME[0] if a > b else EXTREME[1]
        return out

    def _both(self, sd: int, level, p: int, hold: bool, readings: dict, e20, d60, bid, ask) -> dict:
        words = self._so_far(sd, p)
        own, other = (bid, ask) if sd == 1 else (ask, bid)
        for name, quote in (("own", own), ("other", other)):
            words[intern(f"origin_{name}_quote_steps_from_the_bail_level")] = _sign(
                None if quote is None or level is None else sd * quote - level)
        words["origin_line60"] = STANDS[on_side(d60, sd)]
        words.update({intern(f"origin_{name}"): WITH[sd * state] for name, state in readings.items()})
        words["origin_hold_state"] = EMPTY
        if hold:
            q, last = self.prints.steps, len(self.prints.steps) - 1
            highest = self.prints.highest.of(p, last) if sd == 1 else -self.prints.lowest.of(p, last)
            words["origin_hold_state"] = hold_state(sd * q[last], highest, sd * q[p], level, on_side(e20, sd),
                                                    on_side(d60, sd))
        return words

    def _last_call(self, start: dict, e20, d60) -> dict:
        sd, words = start["sd"], {}
        for line, value in zip(LINES_OF, (e20, d60)):
            call = self.calls.last(line)
            tail = dict.fromkeys(("is", "still_stands", "seen_at_its_tick", "began_by", "came_from", "is_a_flip"), EMPTY)
            four, moved, first = NONE_YET, EMPTY, EMPTY
            if call is not None:
                made = call["wide"]
                with_ = call["sd"] * sd
                stands = on_side(value, 1) == call["sd"]
                tail.update({"is": WITH[with_], "still_stands": _truth(stands), "seen_at_its_tick": _truth(call["seen"]),
                             "began_by": made["began_by"], "came_from": made["came_from"], "is_a_flip": _truth(call["flip"])})
                four = (WITH[-1] if with_ == -1 else
                        "with the trade and still standing" if stands else "with the trade and gone")
                if call["counts"] is not None:
                    moved = _sign(None if made["moved"] is None else sd * made["moved"])
                    first = WITH[made["first"] * sd]
            words.update({intern(f"{line}_last_call_{name}"): word for name, word in tail.items()})
            words[intern(f"{line}_last_call_in_four_words")] = four
            words[intern(f"origin_{line}_steps_a_contract_moved_price_with_less_against")] = moved
            words[intern(f"origin_{line}_first_flip_is")] = first
            if line == "line20":
                words["line20_last_call_low_steps_from_the_bail_level"] = _sign(
                    None if call is None or call["level"] is None else sd * call["sd"] * call["level"] - start["level"])
        return words

    def _back(self, start: dict, position: int, bid, ask) -> dict:
        """On a start of kind 'back' that is a start: bail 2 of its low's start at the low against this origin."""
        words = dict(back_of_own_quote_steps_from_bail_2=EMPTY, back_of_other_quote_steps_from_bail_2=EMPTY,
                     back_of_is_at_the_origin=EMPTY)
        sd = start["sd"]
        first = self.at_low_start.get((start["low"], sd))
        if start["prefix"] != "back" or start["no_start"] or first is None:
            return words
        if first["no_start"]:
            words["back_of_is_at_the_origin"] = BACK_OF[4]
            return words
        b2 = self.b2.get(first["number"])
        closed = None if b2 is None else b2[0]     # every close up to this tick is in: event_end ran
        words["back_of_is_at_the_origin"] = (BACK_OF_NOT_CLOSED if closed is None else
                                             BACK_OF[0] if position > closed else BACK_OF[1])
        if b2 is not None and position > b2[0]:
            for name, now, then in (("own", bid if sd == 1 else ask, b2[1] if sd == 1 else b2[2]),
                                    ("other", ask if sd == 1 else bid, b2[2] if sd == 1 else b2[1])):
                words[intern(f"back_of_{name}_quote_steps_from_bail_2")] = _sign(
                    None if now is None or then is None else sd * now - sd * then)
        return words

    def of_a_start(self, start: dict, readings: dict, e20, d60, bid, ask, position: int, t: int) -> dict:
        sd, level, p, apart = start["sd"], start["level"], start["print"], start["no_start"]
        words = self._both(sd, level, p, not apart, readings, e20, d60, bid, ask)
        own = bid if sd == 1 else ask
        words.update(other_kinds_at_this_print_side_and_bail_level=start["others"] or EMPTY,
                     low_level_at_the_event_end=self.low_level.get((start["low"], sd), EMPTY),
                     life_at_the_quote=(EMPTY if apart else AT_THE_ORIGIN_WORDS[NO_LIFE] if own is not None and sd * own < level
                                        else "life at the quote"),
                     the_first_second_after_the_open=("in the first second after 18:00"
                                                      if (t - self.opens) / NS_PER_SECOND < 1 else "after it"))
        words.update(self._last_call(start, e20, d60))
        words.update(self._back(start, position, bid, ask))
        words.update({name: NOT_HERE for name in CALLS_ONLY})
        return words

    def of_a_call(self, call: dict, readings: dict, e20, d60, bid, ask) -> dict:
        """Any call of either line, at its origin; its `no_way_out_read` is set."""
        sd, level, made, figures = call["sd"], call["level"], call["wide"], call["figures"]
        p = made["p"]
        words = self._both(sd, level, p, call["no_way_out_read"] == "", readings, e20, d60, bid, ask)
        moved = made["moved"]
        words.update(
            began_by=made["began_by"], came_from=made["came_from"], value_at_the_beginning=_sign(made["value"]),
            other_side_most_one_sided_value=_sign(-sd if call["flip"] else None),
            old_stretch_contracts_its_way=_sign(figures["contracts"]),
            old_stretch_print_steps_its_way=_sign(figures["print_steps"]),
            steps_a_contract_moved_price_buying_less_selling=_sign(moved),
            first_flip_so_far=EMPTY if made["first"] is None else TO[made["first"]],
            low_is=made["low_is"] or EMPTY, why_no_low_line=made["why_no_low"] or EMPTY,
            seen_at_its_tick=_truth(call["seen"]),
            start_steps_from_the_bail_level=_sign(None if level is None or p < 0 else sd * self.prints.steps[p] - level),
            contract_figure_with_less_against=_sign(None if moved is None else sd * moved))
        words.update({name: NOT_HERE for name in STARTS_ONLY})
        return words
