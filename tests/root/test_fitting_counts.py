"""The check of `root.fitting_counts` (the bigger swings, the fitting: the counts). Made on the REAL stored tables of a research
trade day (no made-up numbers); skipped, with its reason, where they are not on the machine.

What the program WRITES is read back and made again BY SECOND METHODS, from the stored tables read as plain values:
  every line's group in every laid member (its word, its sign or third, and a number's tenth) by a plain sort of its cell and
  a pass, with the shares kept as fractions;
  for one row in every so many of the first lays (every part, every lay): the lines of its cell and its stack found again by
  plain tests, each line's result under the row's way out said again line by line from the tables' own columns (the ten, the
  count turning, the first of the two, a reading from a later tick's event's end, what came after the first going back, a way
  out against the exit state line by line, bail 2 with the way back in), and the row's every figure counted in a plain loop:
  the lines by what came, above by more than the gap (from the two origin quotes), the distinct closing ticks, the runs, the
  spreads by a plain sort, and THE SLID COUNTS by building the turned order line by line;
  the profile of a set for one in every so many by a plain grouping;
  EVERY lay of A, B and C the receipt's members, stacks and claim sets ask for is there, with every line of its cell in it;
  the receipt against the files.
THE CHECK SAYS ITS RULES ITS OWN WAY (reviewer run 1058): which members may be laid by their sign is A LIST WRITTEN HERE, not the
receipt's word; a line closed by the end of a later tick's own exchange event is found from THE STORED ROWS' OWN EVENT NUMBERS,
not from the tables' counts of events; where the side beside the slid counts says nothing is said again from the row's own words.
Trade day 2023-10-18 is refused before anything is read.
"""
import collections
import hashlib
import os
import re
from bisect import bisect_left, bisect_right
from fractions import Fraction
from pathlib import Path

import pytest

from root import fitting_counts as FC
from root import price_swings as PS
from root import swing_fitting as SF
from root import swing_trades as STR
from root import tape

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
FITTING = Path(os.environ.get("FITTING_TABLES", str(ROWS / "afterwards" / "swing-fitting")))
JOIN = SF.placed(ROWS, DAY)["join"]
TABLES = dict(starts=FITTING / f"research-fitting-starts-{DAY}.parquet", calls=FITTING / f"research-fitting-calls-{DAY}.parquet")
there = pytest.mark.skipif(not all(p.exists() for p in (JOIN, *TABLES.values())),
                           reason="the join table and the fitting's two tables of %s are not on this machine" % DAY)
MADE = os.environ.get("FITTING_COUNTS_MADE")              # a folder the program already wrote into (its receipt must name this very program text and these very tables)
ONE_IN = int(os.environ.get("COUNT_ONE_ROW_IN", "401"))   # the plain recount is made for one row of the first lays in this many
E = FC.EMPTY
ABOVE, UNCHANGED, BELOW, OPEN, NO_QUOTE, AT_ORIGIN, NO_LIFE, APART, NOT_WITH, BEFORE, NEVER, THEN = (
    FC.ABOVE, FC.UNCHANGED, FC.BELOW, FC.OPEN, FC.NO_QUOTE, FC.AT_ORIGIN, FC.NO_LIFE, FC.APART, FC.NOT_WITH, FC.BEFORE, FC.NEVER, FC.THEN)
CLOSED = (ABOVE, UNCHANGED, BELOW, NO_QUOTE)
VALUES = ("own", "other", "seconds", "ticks", "exchange_events", "prints")
WITH, AGAINST = SF.WITH[1], SF.WITH[-1]
UNREADABLE = (APART, NOT_WITH, BEFORE, NEVER)             # under a way out: no start, the count not with the trade, closed by then, never came
TEN = ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q", "j1", "j2")
FORM = r"(?:every_flip|(?:prints|contracts|print_steps|fall_into_the_low|the_mean_of_the_four)_(?:at_0_[1-9]|weighted))"      # the count's 51 forms, written out
# THE MEMBERS THAT MAY BE LAID BY THEIR SIGN: each can stand on both sides of zero BY WHAT IT IS (a difference, a count of one
# side less the other, a place measured from a level that price can stand on either side of). Whole names, nothing by a piece
# of a name. Every other number is laid by its third; A STANDING (0 to 1) is never in this list.
MAY_BE_LAID_BY_SIGN = dict(
    starts=[r"back_of_(own|other)_quote_steps_from_bail_2",
            r"first_going_back_(own|other)_quote_steps_from_the_bail_level", r"first_going_back_print_steps_from_the_bail_level",
            r"first_going_back_share_of_the_way_up_still_held",
            r"line(20|60)_last_call_low_steps_from_the_bail_level",
            r"line(20|60)_next_call_with_(own|other)_quote_steps_from_the_origin", r"line(20|60)_next_call_with_print_steps_from_the_bail_level",
            r"origin_line(20|60)_flips_with_less_against_" + FORM, r"origin_line(20|60)_steps_a_contract_moved_price_with_less_against",
            r"origin_(own|other)_quote_steps_from_the_bail_level",
            r"start_place_in_the_trade_days_range_so_far", r"start_steps_above_the_trade_days_low_so_far", r"start_steps_from_the_trade_days_first_print"],
    calls=[r"contract_figure_with_less_against", r"count_at_the_origin_with_less_against_" + FORM, r"count_with_less_against_" + FORM,
           r"flips_buying_less_selling_" + FORM, r"old_stretch_contracts_its_way", r"old_stretch_print_steps_its_way",
           r"origin_(own|other)_quote_steps_from_the_bail_level", r"other_side_most_one_sided_value",
           r"start_place_in_the_trade_days_range_so_far", r"start_steps_above_the_trade_days_low_so_far",
           r"start_steps_from_the_bail_level",              # on a call the start print can stand below the call's bail level
           r"start_steps_from_the_trade_days_first_print", r"steps_a_contract_moved_price_buying_less_selling", r"value_at_the_beginning"])


def may_be_laid_by_sign(table: str, member: str) -> bool:
    return any(re.fullmatch(pattern, member) for pattern in MAY_BE_LAID_BY_SIGN[table])


def is_a_standing(member: str) -> bool:
    return member.endswith("_standing") or member.endswith("_standing_mean_of_the_four")


def count_form_of(table: str, member: str):
    """Where a member is a form of the count of flips AT THE ORIGIN: the words its count-turning ways are named by."""
    if table == "calls":
        m = re.fullmatch(r"count_at_the_origin_with_less_against_(%s)" % FORM, member)
        return m.group(1) if m else None
    m = re.fullmatch(r"origin_(line(?:20|60))_flips_with_less_against_(%s)" % FORM, member)
    return f"{m.group(1)}_{m.group(2)}" if m else None


def later_tick_of(table: str, member: str):
    """The later tick a member of the starts is known at, by its own name (the calls hold no such member)."""
    if table == "starts":
        for line in ("line20", "line60"):
            if member.startswith(f"{line}_next_call_with_"):
                return f"{line}_next_call_with"
        if member.startswith("first_going_back_"):
            return "first_going_back"
    return None


def less(a, b):
    return None if a is None or b is None else a - b


def change(own) -> int:
    return NO_QUOTE if own is None else ABOVE if own > 0 else BELOW if own < 0 else UNCHANGED


class Plain:
    """One table as plain values, a line at a time: a stored column as it is read from the file, a named reading made again
    from the stored columns in plain words."""

    def __init__(self, name: str, stored: dict, calls: dict = None):
        self.name, self.stored, self.calls, self.memo = name, stored, calls, {}
        self.N = len(stored["trade_line" if name == "starts" else "call_line"])

    def apart(self, n: int) -> bool:
        return bool(self.stored["no_start"][n]) if self.name == "starts" else bool(self.stored["no_way_out_read"][n])

    def column(self, name: str) -> list:
        if name not in self.memo:
            self.memo[name] = self.stored[name] if name in self.stored else [self.named(name, n) for n in range(self.N)]
        return self.memo[name]

    def v(self, name: str, n: int):
        return self.column(name)[n]

    def named(self, name: str, n: int):
        s = self.stored
        if self.name == "calls":
            sd = 1 if s["direction"][n] == "up" else -1
            if name == "contract_figure_with_less_against":
                v = s["steps_a_contract_moved_price_buying_less_selling"][n]
            elif name.startswith("count_at_the_origin_with_less_against_"):      # the count on the line the call's key names
                m = s["origin_last_call_line"][n]
                v = None if m is None else s["flips_buying_less_selling_" + name[len("count_at_the_origin_with_less_against_"):]][m]
            else:
                assert name.startswith("count_with_less_against_"), name
                v = s["flips_buying_less_selling_" + name[len("count_with_less_against_"):]][n]
            return None if v is None else sd * v
        for line in SF.LINES:
            last = s[f"{line}_last_call_is"][n]
            if name == f"{line}_last_call_in_four_words":
                return ("none yet" if last is None else "against the trade" if last == AGAINST
                        else "with the trade and still standing" if s[f"{line}_last_call_still_stands"][n] else "with the trade and gone")
            if name.startswith(f"{line}_last_call_with_the_trade_"):
                return s[f"{line}_last_call_" + name[len(f"{line}_last_call_with_the_trade_"):]][n] if last == WITH else None
            call = s[f"{line}_next_call_with_line"][n]
            tick = None if call is None else self.calls["tick_position_on_tape"][call]
            if name == f"{line}_next_call_with_is":
                return "none by the trade day's end" if call is None else "there"
            if name == f"{line}_next_call_with_position_on_tape":
                return tick
            if name == f"{line}_next_call_with_or_the_level_broke_first":
                b1 = s["b1_position_on_tape"][n]
                return (None if self.apart(n) else "neither came" if tick is None and b1 is None else "the call came, the level never broke" if b1 is None
                        else "the level broke, no call came" if tick is None else "the call first" if tick < b1 else "the level broke first" if tick > b1 else "at one tick")
            if name == f"{line}_next_call_with_before_the_level_broke":      # known at the call's tick: whether the level broke LATER is not in it
                b1 = s["b1_position_on_tape"][n]
                return (None if self.apart(n) or tick is None else "the call came before the level broke" if b1 is None or tick < b1
                        else "at one tick" if tick == b1 else "the level broke before it")
        if name == "life_at_the_quote":
            return None if self.apart(n) else "no life at the quote" if s["bq"][n] == STR.NO_LIFE else "life at the quote"
        if name == "the_quote_bail_at_the_origin_or_the_first_event":
            if self.apart(n):
                return None
            if s["bq"][n] == STR.NO_LIFE:
                return "no life at the quote"
            return "closed at the first event's end after the origin" if s["bq_exchange_events_from_the_origin"][n] == 1 else "later or never"
        if name == "back_of_is_at_the_origin":
            word = s["back_of_is"][n]
            return "bail 2 of its low's start at the low had not closed by this origin" if word in ("it had not closed", "it never closed") else word
        if name == "the_exit_state_closed_at_the_next_tick":
            return None if self.apart(n) else "true" if s["x1_ticks_from_the_origin"][n] == 1 else "false"
        if name == "the_first_second_after_the_open":
            return "in the first second after 18:00" if s["seconds_since_the_trade_day_opened"][n] < 1 else "after it"
        assert name.startswith("back_of_"), name
        of = s["back_of_at_the_low_trade_line"][n]
        return None if of is None else s["back_in_" + name[len("back_of_"):]][of]

    def count(self, prefix: str, form: str, n: int):
        return self.v(f"count_at_the_origin_with_less_against_{form}", n) if self.name == "calls" else self.v(f"origin_{prefix}flips_with_less_against_{form}", n)

    def gap(self, n: int):
        return less(self.v("origin_other_quote_steps_from_the_bail_level", n), self.v("origin_own_quote_steps_from_the_bail_level", n))


def word_of(value) -> str:
    return E if value is None or value == "" else "true" if value is True else "false" if value is False else str(value)


# ---------------------------------------------------------------- what came of a line under a way out, said again line by line

def base(D: Plain, x: str):
    def rec(n):
        word = D.v(x, n)
        cat = (APART if D.apart(n) else AT_ORIGIN if word == STR.AT_THE_ORIGIN else NO_LIFE if word == STR.NO_LIFE else FC.RESULTS.index(D.v(f"{x}_result", n)))
        r = dict(cat=cat, pos=D.v(f"{x}_position_on_tape", n), own=D.v(f"{x}_own_quote_steps_from_the_origin", n), other=D.v(f"{x}_other_quote_steps_from_the_origin", n))
        r.update({m: D.v(f"{x}_{m}_from_the_origin", n) for m in SF.HOW_LONG})
        r["more"] = cat == ABOVE and D.gap(n) is not None and r["own"] > D.gap(n)
        return r
    return rec


def turning(D: Plain, prefix: str, form: str):
    name = f"{prefix}count_{form}_turned"

    def rec(n):
        pos, own, count = D.v(f"{name}_position_on_tape", n), D.v(f"{name}_own_quote_steps_from_the_origin", n), D.count(prefix, form, n)
        cat = APART if D.apart(n) else NOT_WITH if count is None or not count > 0 else OPEN if pos is None else change(own)
        r = dict(cat=cat, pos=pos, own=own, other=D.v(f"{name}_other_quote_steps_from_the_origin", n))
        r.update({m: D.v(f"{name}_{m}_from_the_origin", n) for m in SF.HOW_LONG})
        r["more"] = cat == ABOVE and D.gap(n) is not None and own > D.gap(n)
        return r
    return rec


def first(D: Plain, of_x, of_c):
    def rec(n):
        x, c = of_x(n), of_c(n)
        x_closed, c_closed = x["cat"] in CLOSED, c["cat"] in CLOSED
        took = x if x_closed and (not c_closed or x["pos"] <= c["pos"]) else c if c_closed else None
        r = {f: None if took is None else took[f] for f in ("pos",) + VALUES}
        cat = OPEN if took is None else change(r["own"])
        if x["cat"] in (AT_ORIGIN, NO_LIFE):
            cat, r["pos"] = x["cat"], x["pos"]
        if c["cat"] == NOT_WITH:
            cat = NOT_WITH
        if D.apart(n):
            cat = APART
        if cat in (AT_ORIGIN, NO_LIFE):
            r["pos"] = x["pos"]
        if cat in (NOT_WITH, APART):                         # a line counted apart has no closing tick under this way
            r["pos"] = None
        r.update(cat=cat, more=cat == ABOVE and D.gap(n) is not None and r["own"] > D.gap(n))
        return r
    return rec


def tick_of(D: Plain, tick: str):
    def rec(n):
        if tick == "first_going_back":
            t = dict(pos=D.v("first_going_back_position_on_tape", n),
                     own=less(D.v("first_going_back_own_quote_steps_from_the_bail_level", n), D.v("origin_own_quote_steps_from_the_bail_level", n)),
                     other=less(D.v("first_going_back_other_quote_steps_from_the_bail_level", n), D.v("origin_other_quote_steps_from_the_bail_level", n)))
            t.update({m: D.v(f"first_going_back_{m}_from_the_origin", n) for m in SF.HOW_LONG})
        else:
            t = dict(pos=D.v(f"{tick}_position_on_tape", n), own=D.v(f"{tick}_own_quote_steps_from_the_origin", n), other=D.v(f"{tick}_other_quote_steps_from_the_origin", n))
            t.update({m: D.v(f"{tick}_{m}_after_the_origin", n) for m in SF.HOW_LONG})
        return t
    return rec


class Events:
    """THE STORED ROWS' OWN EXCHANGE EVENT NUMBERS, read plainly from the daily files: which exchange event a place on the tape
    belongs to. (The program never reads them: it compares the tables' counts of events from the origin.)"""

    def __init__(self, rows_folder: Path, trade_day):
        import numpy as np
        import pyarrow as pa
        import pyarrow.parquet as pq
        table = pa.concat_tables([pq.read_table(p, columns=["position_on_tape", "exchange_event"]) for p in tape.stored_row_files(rows_folder, trade_day)])
        self.position, self.event = table.column("position_on_tape").to_numpy(), table.column("exchange_event").to_numpy()
        assert len(self.position) and bool(np.all(np.diff(self.position) > 0)) and bool(np.all(np.diff(self.event) >= 0))

    def of(self, position) -> int:
        i = bisect_left(self.position, position)
        assert i < len(self.position) and self.position[i] == position, position
        return int(self.event[i])


def later(of_w, of_t, events: Events):
    """From the END of a later tick's own exchange event: a line whose way out closed in that event or in an earlier one had
    closed before the reading began, and is apart."""
    def rec(n):
        w, t = of_w(n), of_t(n)
        r = {f: less(w[f], t[f]) for f in VALUES}
        cat = change(r["own"])
        if w["cat"] == OPEN:
            cat = OPEN
        if w["cat"] in CLOSED and t["pos"] is not None and events.of(w["pos"]) <= events.of(t["pos"]):
            cat = BEFORE
        if t["pos"] is None:
            cat = NEVER
        if w["cat"] in (AT_ORIGIN, NO_LIFE, NOT_WITH, APART):
            cat = w["cat"]
        r.update(cat=cat, pos=w["pos"], more=False)
        return r
    return rec


def then(D: Plain):
    def rec(n):
        word = D.v("first_going_back_then", n)
        cat = APART if D.apart(n) else NEVER if word is None else THEN + SF.GOING_BACK_THEN.index(word)
        return dict(cat=cat, pos=None, more=False, **dict.fromkeys(VALUES))
    return rec


def line_by_line(D: Plain, of_a, of_b):
    """One way out less another ON THE SAME LINE. What sets a line apart is asked first, in this order: no start; the count not
    with the trade; no life at the quote; closed at the origin; then open where either never closed; and only where BOTH closed
    with a quote is the one's change less the other's said."""
    def rec(n):
        a, b = of_a(n), of_b(n)
        cats = (a["cat"], b["cat"])
        both = all(c in (ABOVE, UNCHANGED, BELOW) for c in cats)
        r = {f: less(a[f], b[f]) if both else None for f in VALUES}
        cat = (APART if D.apart(n) else NOT_WITH if NOT_WITH in cats else NO_LIFE if NO_LIFE in cats else AT_ORIGIN if AT_ORIGIN in cats
               else OPEN if OPEN in cats else change(r["own"]))
        r.update(cat=cat, pos=a["pos"], more=False)
        return r
    return rec


def back_in(D: Plain, of_c):
    of_b2 = base(D, "b2")

    def rec(n):
        b2, c = of_b2(n), of_c(n)
        turned = c["cat"] in CLOSED
        b2_first = b2["cat"] in CLOSED and (not turned or b2["pos"] <= c["pos"])
        back = D.v("back_in_trade_line", n)
        came_after = b2_first and D.v("back_in_is", n) == SF.BACK_IN[0]
        again = came_after and turned and D.v("origin_position_on_tape", back) <= c["pos"]
        if again:                                           # out at bail 2, in again at the back start's origin, held to the turning
            r = dict(pos=c["pos"], own=less(c["own"], D.v("back_in_own_quote_steps_from_bail_2", n)), other=less(c["other"], D.v("back_in_other_quote_steps_from_bail_2", n)))
            if b2["own"] is None:
                r["own"] = None
            if b2["other"] is None:
                r["other"] = None
            r.update({m: c[m] for m in SF.HOW_LONG})
        else:
            took = b2 if b2_first else c
            r = {f: took[f] for f in ("pos",) + VALUES}
        cat = change(r["own"])
        if came_after and not turned or not b2_first and not turned:
            cat = OPEN
        if c["cat"] == NOT_WITH:
            cat = NOT_WITH
        if D.apart(n):
            cat = APART
        r.update(cat=cat, more=False)
        return r
    return rec


def way_of(D: Plain, way_out: str, read_from: str, events: Events = None):
    """The row's way out, from its own words."""
    def count_of(text):
        for line in SF.LINES:
            if text.startswith(line + "_") and text[len(line) + 1:] in SF.FORMS:
                return f"{line}_", text[len(line) + 1:]
        assert text in SF.FORMS, text
        return "", text
    kind = "the ten"
    if way_out in STR.OUT_NAMES:
        w = base(D, way_out)
    elif way_out == "what came after the first going back":
        return then(D), "what came after the first going back"
    elif way_out.endswith(" less x1, line by line"):
        return line_by_line(D, base(D, way_out.split(" ")[0]), base(D, "x1")), "against the exit state, line by line"
    elif way_out.endswith(", line by line"):                # S10: "<one way out>, less <another>, line by line", both from the origin
        assert read_from == FC.FROM_THE_ORIGIN, (way_out, read_from)
        one, other = way_out[:-len(", line by line")].split(", less ")
        return line_by_line(D, way_of(D, one, read_from)[0], way_of(D, other, read_from)[0]), "one way out less another, line by line"
    elif m := re.fullmatch(r"the count turning \((.+)\)", way_out):
        w, kind = turning(D, *count_of(m.group(1))), "the count turning"
    elif m := re.fullmatch(r"the first of (\w+) and the count turning \((.+)\)", way_out):
        w, kind = first(D, base(D, m.group(1)), turning(D, *count_of(m.group(2)))), "the first of a way out and the count turning"
    else:
        m = re.fullmatch(r"bail 2, the way back in, then the count turning \((.+)\)", way_out)
        assert m, way_out
        w, kind = back_in(D, turning(D, *count_of(m.group(1)))), "bail 2, the way back in, then the count turning"
    if read_from != FC.FROM_THE_ORIGIN:
        m = re.fullmatch(r"the end of the exchange event of `(.+)`", read_from)
        assert m, read_from
        return later(w, tick_of(D, m.group(1)), events), kind + ", read from a later tick"
    return w, kind


def people_of(D: Plain, lay: str):
    """The lines a lay is laid on ("A", or "B, <stack>" or "C, <stack>": a stack's own name can hold a comma), by plain tests
    of the stored columns."""
    waits = {STR.KINDS[k] for k in ("above", "higher_under_the_low", "higher_under_the_higher_low", "back")}
    assert lay == "A" or lay[:3] in ("B, ", "C, "), lay
    stack = lay if lay == "A" else lay[3:]
    return {"A": lambda n: True, "S1": lambda n: D.v("origin_line60", n) != STR.STANDS[1], "S2": lambda n: D.v("kind", n) in waits,
            "S3": lambda n: True, "S4": lambda n: D.v("seconds_since_the_trade_day_opened", n) >= 1,
            "S4, the first second after 18:00, apart": lambda n: D.v("seconds_since_the_trade_day_opened", n) < 1,
            "S5": lambda n: True, "S6": lambda n: True, "S7": lambda n: D.v("kind", n) == STR.KINDS["back"], "S8": lambda n: True,
            "THE FLIP ALONE": lambda n: True}[stack]


def cells_of(D: Plain) -> dict:
    """The cells of a table and each cell's lines in its order, by a plain sort."""
    s, out = D.stored, collections.defaultdict(list)
    if D.name == "starts":
        for n in sorted(range(D.N), key=lambda n: (s["origin_position_on_tape"][n], n)):
            out[f"{s['direction'][n]} | {s['kind'][n]}"].append(n)
    else:
        for n in sorted(range(D.N), key=lambda n: (s["line"][n], s["hump"][n])):
            out[f"{s['direction'][n]} | {s['line'][n]} | {'a flip' if s['is_a_flip'][n] else 'not a flip'}"].append(n)
    return dict(out)


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    if MADE:                                                # the program's own run, made before: only if it is this program's and these tables'
        import json
        out = Path(MADE)
        receipt = json.loads((out / f"FITTING-COUNTS-{DAY}.json").read_text())
        assert receipt["the_program"]["sha256"] == hashlib.sha256(Path(FC.__file__).read_bytes()).hexdigest(), "the folder was written by another text of the program"
        for name, path in (("join", JOIN), *TABLES.items()):  # and from these very tables: held here, so no test run alone reads counts of other tables
            assert receipt["the_tables_read"][name] == dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()), f"the folder was made from another table of {name}"
    else:
        out = tmp_path_factory.mktemp("fitting-counts")
        receipt = FC.run(DAY, ROWS, FITTING, out)
    calls = pq.read_table(TABLES["calls"]).to_pydict()
    starts = pq.read_table(JOIN).to_pydict()
    more = pq.read_table(TABLES["starts"]).to_pydict()
    assert starts["trade_line"] == more["trade_line"]
    starts.update(more)
    D = dict(starts=Plain("starts", starts, calls), calls=Plain("calls", calls))
    groups = {name: pq.read_table(out / f"research-fitting-groups-{name}-{DAY}.parquet").to_pydict() for name in D}
    return dict(receipt=receipt, out=out, D=D, groups=groups, cells={name: cells_of(D[name]) for name in D}, events=Events(ROWS, TRADE_DAY))


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        FC.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "none", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_every_lines_group_in_every_member_by_a_plain_sort_of_its_cell_and_a_pass(made):
    checked = collections.Counter()
    for name, D in made["D"].items():
        groups, laid, cells = made["groups"][name], made["receipt"]["tables"][name]["members_laid"], made["cells"][name]
        key = "trade_line" if name == "starts" else "call_line"
        assert groups[key] == list(range(D.N))
        assert made["receipt"]["tables"][name]["cells"] == {cell: len(lines) for cell, lines in cells.items()}
        for cell, lines in cells.items():
            assert all(groups["cell"][n] == cell for n in lines)
        for member, m in laid.items():
            column, said = D.column(member), groups[f"{member}|group"]
            is_a_number = any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in column)
            if is_a_number or m["how"] != "words":          # HOW A NUMBER IS LAID is this file's own word (M1), never the receipt's
                want = "sign" if may_be_laid_by_sign(name, member) else "third"
                assert not (is_a_standing(member) and want == "sign"), member
                assert m["how"] == want, f"{name}: `{member}` is laid by its {m['how']}; it is to be laid by its {want}"
                if is_a_standing(member):
                    checked["standings by their third"] += 1
            if m["how"] == "words":
                assert f"{member}|tenth" not in groups and all(said[n] == word_of(column[n]) for n in range(D.N)), member
                checked["words"] += 1
                continue
            tenths = groups[f"{member}|tenth"]
            for lines in cells.values():
                held = sorted(column[n] for n in lines if column[n] is not None)
                part = {}
                for v in set(held):                         # the share smaller plus half the share equal, as fractions
                    smaller = bisect_left(held, v)
                    share = Fraction(smaller, len(held)) + Fraction(bisect_right(held, v) - smaller, 2 * len(held))
                    part[v] = (min(int(10 * share), 9), min(int(3 * share), 2))
                for n in lines:
                    v = column[n]
                    assert tenths[n] == (-1 if v is None else part[v][0]), (member, n)
                    if m["how"] == "sign":
                        assert said[n] == (E if v is None else "above zero" if v > 0 else "below zero" if v < 0 else "zero"), (member, n)
                    else:
                        assert v is None or v >= 0, (member, n)
                        assert said[n] == (E if v is None else f"third {part[v][1]}"), (member, n)
            checked[m["how"]] += 1
    assert checked["words"] > 60 and checked["sign"] > 150 and checked["third"] > 100 and checked["standings by their third"] >= 35
    print("\nmembers whose groups were made again:", dict(checked))


def depends_of(table: str, members: list, way_out: str, read_from: str) -> str:
    """WHERE THE SIDE BESIDE THE SLID COUNTS SAYS NOTHING, said again from the row's own words: the cases of reviewer run 1058's
    M6, each by its number."""
    made_of = set(re.findall(r"\b(%s)\b" % "|".join(TEN), way_out))
    if way_out.startswith("bail 2, the way back in"):
        made_of.add("b2")
    from_the_origin = read_from == FC.FROM_THE_ORIGIN
    found = set()
    for member in members:
        tick = later_tick_of(table, member)
        if count_form_of(table, member) and "the count turning" in way_out:
            found.add(1)
        if tick and read_from == f"the end of the exchange event of `{tick}`":
            found.add(2)
        if tick == "first_going_back" and way_out == "what came after the first going back":
            found.add(3)
        for tail, x in (("life_at_the_quote", "bq"), ("the_quote_bail_at_the_origin_or_the_first_event", "bq"), ("the_exit_state_closed_at_the_next_tick", "x1"),
                        ("_next_call_with_or_the_level_broke_first", "b1"), ("_next_call_with_before_the_level_broke", "b1"), ("back_in_is", "b2")):
            if member.endswith(tail) and x in made_of:
                found.add(4)
        if tick and tick.endswith("_next_call_with") and from_the_origin:
            found.add(5)
    said = {1: "1: a form of the count under a way out made with its own turning", 2: "2: a member known at a later tick, read from that tick",
            3: "3: a member of the first going back under what came after it", 4: "4: a member made from the way out's own columns",
            5: "5: a next call read from the origin (weaker: a trade that lives long has more time for the call to come)"}
    return "; ".join(said[i] for i in sorted(found))


def slid_by_hand(inside: list, cats: list) -> tuple:
    """THE SLID COUNTS of one group among a list of lines in their order, by building the turned order line by line: for slide k
    the line at place i stands beside what came of the line at place i + shift, going round; a shift of 0 is not made."""
    n, slid, made = len(cats), [], 0
    for k in range(1, FC.SLIDES + 1):
        shift = int(Fraction(k * n, FC.OVER) + Fraction(1, 2)) % n if n else 0
        want = [0] * FC.NC
        if shift:
            made += 1
            for i, yes in enumerate(inside):
                if yes:
                    want[cats[(i + shift) % n]] += 1
        slid.append((want, bool(shift)))
    return slid, made


def side_by_hand(count: int, slid: list, i: int) -> str:
    values = [want[i] for want, made in slid if made]
    return ("no slide made" if not values else "above every slid count" if count > max(values)
            else "below every slid count" if count < min(values) else "inside the slid counts")


def label_of(groups: dict, member: str, by: str, n: int) -> str:
    if by == "tenth":
        t = groups[f"{member}|tenth"][n]
        return E if t < 0 else f"tenth {t}"
    return groups[f"{member}|group"][n]


@there
def test_one_row_in_every_so_many_of_the_first_lays_counted_again_in_a_plain_loop(made):
    import pyarrow.parquet as pq
    seen, rows_read = collections.Counter(), 0
    for name, D in made["D"].items():
        groups, cells = made["groups"][name], made["cells"][name]
        files = sorted(made["out"].glob(f"research-fitting-counts-{name}-{DAY}-part*.parquet"))
        assert files and sum(pq.read_metadata(p).num_rows for p in files) == made["receipt"]["tables"][name]["rows_of_the_first_lays"]
        memo = {}
        for path in files:
            table = pq.read_table(path)
            assert table.column_names == FC.FIELDS
            take = set(range(rows_read % ONE_IN, table.num_rows, ONE_IN))
            ways = table.column("way_out").to_pylist()      # and, of the ways out that few rows hold, one row in every 53 of each
            for rare in ("what came after", "bail 2, the way back in", "the count turning (", "the first of"):
                take |= set([i for i, w in enumerate(ways) if w.startswith(rare)][::53])
            take |= set([i for i, w in enumerate(ways) if w.endswith("line by line")][::53])
            sample = table.take(sorted(take)).to_pylist()
            rows_read += table.num_rows
            for at, row in enumerate(sample):
                assert row["trade_day"] == DAY and row["table"] == name
                members, by, words = row["members"].split(" & "), row["by"].split(" & "), row["group"].split(" & ")
                assert len(members) == len(by) == len(words)
                key = (row["cell"], row["lay"], row["way_out"], row["read_from"])
                if key not in memo:
                    if len(memo) > 40:
                        memo.clear()
                    people = people_of(D, row["lay"])
                    lines = [n for n in cells[row["cell"]] if people(n)]
                    way, kind = way_of(D, row["way_out"], row["read_from"], made["events"])
                    memo[key] = (lines, [way(n) for n in lines], kind)
                lines, came, kind = memo[key]
                n_lines = len(lines)
                assert row["lines_of_the_cell_laid"] == n_lines
                inside = [all(label_of(groups, m, h, n) == w for m, h, w in zip(members, by, words)) for n in lines]
                mine = [r for r, yes in zip(came, inside) if yes]
                assert row["lines"] == len(mine) > 0
                counts = collections.Counter(r["cat"] for r in mine)
                assert [row[f"n_{i:02d}"] for i in range(FC.NC)] == [counts[i] for i in range(FC.NC)], (key, row["group"])
                assert row["above_by_more_than_the_gap"] == sum(1 for r in mine if r["more"])
                assert row["distinct_closing_ticks"] == len({r["pos"] for r in mine if r["pos"] is not None and r["cat"] in CLOSED + (AT_ORIGIN, NO_LIFE)}), (key, row["members"], row["by"], row["group"])
                origins = {D.v("origin_position_on_tape", n) for n, yes in zip(lines, inside) if yes}
                assert row["distinct_origins"] == len(origins - {None}), (key, row["members"], row["group"])
                assert row["runs"] == sum(1 for i, yes in enumerate(inside) if yes and (i == 0 or not inside[i - 1]))
                for q in VALUES:                            # the spreads: the lines that closed after the origin and hold the value, by a plain sort
                    held = sorted(r[q] for r in mine if r["cat"] in CLOSED and r[q] is not None)
                    if row["lay"].startswith("B"):
                        assert row[f"spread_{q}_lines"] == -1
                        continue
                    assert row[f"spread_{q}_lines"] == len(held)
                    if held:
                        want = [held[max(-(-t * len(held) // 10) - 1, 0)] for t in range(11)]
                        assert row[f"spread_{q}"] == pytest.approx(want, rel=0, abs=1e-9) and want[0] == held[0] and want[10] == held[-1]
                assert row["the_way_out_depends_on_the_member_laid"] == depends_of(name, members, row["way_out"], row["read_from"]), (key, row["members"])
                if row["the_way_out_depends_on_the_member_laid"]:
                    seen["rows where the side says nothing, case " + ", ".join(c[0] for c in row["the_way_out_depends_on_the_member_laid"].split("; "))] += 1
                readable = [r["cat"] not in UNREADABLE for r in came]
                assert row["lines_of_the_lay_that_can_be_read"] == sum(readable)
                if sum(counts[c] for c in (BEFORE,)):
                    seen["rows that hold a line closed by the end of the later tick's own event"] += 1
                if at % 3 == 0:                             # THE SLID COUNTS, by building the turned order line by line
                    slid, made_slides = slid_by_hand(inside, [r["cat"] for r in came])
                    for k, (want, shifted) in enumerate(slid):
                        assert not shifted or sum(want) == len(mine)
                        assert row["slid"][k * FC.NC:(k + 1) * FC.NC] == want, (key, k + 1)
                    assert row["slides_made"] == made_slides
                    for i in (ABOVE, UNCHANGED, BELOW):
                        assert row[f"side_{FC.RESULTS[i]}"] == side_by_hand(counts[i], slid, i)
                    # THE SECOND SLIDE: the same, among the lines that can be read under the way out, in the cell's order
                    if all(readable):                       # then it is the first slide: stored empty, its other columns repeat the first's
                        assert row["slid_among_the_readable"] is None and row["slides_made_among_the_readable"] == made_slides
                        second = slid
                    else:
                        second, made_second = slid_by_hand([yes for yes, can in zip(inside, readable) if can], [r["cat"] for r, can in zip(came, readable) if can])
                        for k, (want, shifted) in enumerate(second):
                            assert not shifted or sum(want) == sum(1 for yes, can in zip(inside, readable) if yes and can)
                            assert row["slid_among_the_readable"][k * FC.NC:(k + 1) * FC.NC] == want, (key, k + 1)
                        assert row["slides_made_among_the_readable"] == made_second
                        seen["rows whose second slide was built among the readable lines"] += 1
                    for i in (ABOVE, UNCHANGED, BELOW):
                        assert row[f"side_among_the_readable_{FC.RESULTS[i]}"] == side_by_hand(counts[i], second, i)
                    seen["rows whose slid counts were built"] += 1
                seen[f"{name}: {row['lay'][0]}"] += 1
                seen[kind] += 1
    assert all(seen[f"{name}: {lay}"] > 20 for name in ("starts", "calls") for lay in "ABC"), dict(seen)
    for kind in ("the ten", "the count turning", "the first of a way out and the count turning", "the ten, read from a later tick",
                 "what came after the first going back", "against the exit state, line by line", "bail 2, the way back in, then the count turning",
                 "one way out less another, line by line", "rows that hold a line closed by the end of the later tick's own event",
                 "rows whose second slide was built among the readable lines"):
        assert seen[kind] > 0, (kind, dict(seen))
    for case in "12345":
        assert any(k.startswith("rows where the side says nothing, case") and case in k.split("case ")[1] for k in seen), (case, dict(seen))
    print("\nrows of the first lays counted again:", dict(seen))


def ways_wanted(table: str, members: list, compare: list = (), then_too: bool = False) -> list:
    """The ways out a set of members is to be laid under, as (way out, read from), from the members' own names: the ten; for a
    form of the count the count turning, the first of each of the ten and it, and on the starts bail 2 with the way back in
    and the line-by-line ways of S10; from each later tick every one of those that is no line-by-line way; then a stack's own."""
    origin = FC.FROM_THE_ORIGIN
    ways, plain = [(x, origin) for x in TEN], list(TEN)
    for member in members:
        form = count_form_of(table, member)
        if form:
            turning = f"the count turning ({form})"
            firsts = [f"the first of {x} and {turning}" for x in TEN]
            extra, by_line = [turning] + firsts, []
            if table == "starts":
                back = f"bail 2, the way back in, then {turning}"
                extra.append(back)
                by_line = [f"{first}, less {turning}, line by line" for first in firsts] + [f"{back}, less the first of b2 and {turning}, line by line"]
            if (turning, origin) not in ways:
                ways += [(w, origin) for w in extra + by_line]
                plain += extra
    for tick in sorted({t for t in (later_tick_of(table, m) for m in members) if t}):
        ways += [(w, f"the end of the exchange event of `{tick}`") for w in plain]
    ways += [(f"{x} less x1, line by line", origin) for x in compare]
    if then_too:
        ways.append(("what came after the first going back", "the first going back"))
    return ways


@there
def test_every_lay_of_a_b_and_c_is_there_with_every_line_of_its_cell_in_it(made):
    """Reviewer run 1058's own comparison, as a test: the whole list of lays is built from the receipt's members, stacks and
    claim sets, and held against the files: none missing, none more, and the groups of each lay hold every line it is laid on."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    keys = ["cell", "lay", "members", "by", "way_out", "read_from"]
    for name, D in made["D"].items():
        t, cells = made["receipt"]["tables"][name], made["cells"][name]
        files = sorted(made["out"].glob(f"research-fitting-counts-{name}-{DAY}-part*.parquet"))
        plain = pa.schema([(k, pa.string()) for k in keys] + [("lines", pa.int64()), ("lines_of_the_cell_laid", pa.int64())])     # the words as plain words: each part has its own dictionary
        found = pa.concat_tables([pq.read_table(p, columns=plain.names).cast(plain) for p in files]).group_by(keys).aggregate(
            [("lines", "sum"), ("lines_of_the_cell_laid", "min"), ("lines_of_the_cell_laid", "max")]).to_pylist()
        assert len({tuple(r[k] for k in keys) for r in found}) == len(found)
        for r in found:                                     # every line the lay is laid on stands in one of its groups
            assert r["lines_sum"] == r["lines_of_the_cell_laid_min"] == r["lines_of_the_cell_laid_max"], r
        wanted = {}
        for cell, lines in cells.items():
            for member, m in t["members_laid"].items():     # A: every member alone, by its words or its sign, and a number by its tenth
                for by in ([m["how"]] if m["how"] != "third" else []) + (["tenth"] if m["how"] != "words" else []):
                    for way, read_from in ways_wanted(name, [member]):
                        wanted[(cell, "A", member, by, way, read_from)] = len(lines)
            for stack in t["stacks"]:
                people = people_of(D, "B, " + stack["name"])
                mine = sum(1 for n in lines if people(n))
                if not mine:
                    continue
                pairs = []                                  # B: the sets of two, in the forms that choose no size, and each form with its tied members
                for i, a in enumerate(stack["members"]):
                    for b in stack["members"][i + 1:]:
                        pairs += [(x, y) for x in a["forms_that_choose_no_size"] for y in b["forms_that_choose_no_size"]]
                for a in stack["members"] + stack["members_laid_only_with_their_tied"]:
                    pairs += [(x, y) for x in a["forms"] for y in a["tied"]]
                for pair in pairs:
                    for way, read_from in ways_wanted(name, list(pair)):
                        wanted[(cell, f"B, {stack['name']}", " & ".join(pair), " & ".join(t["members_laid"][n]["how"] for n in pair), way, read_from)] = mine
                for chosen in stack["claim_sets"]:          # C: the claim sets, each member as the claim reads it
                    members = [c["member"] for c in chosen]
                    for way, read_from in ways_wanted(name, members, stack["line_by_line_against_x1"], stack["also_under_what_came_after_the_first_going_back"]):
                        wanted[(cell, f"C, {stack['name']}", " & ".join(members), " & ".join(c["by"] for c in chosen), way, read_from)] = mine
        have = {tuple(r[k] for k in keys): r["lines_sum"] for r in found}
        missing, more = sorted(set(wanted) - set(have)), sorted(set(have) - set(wanted))
        assert not missing and not more, (name, len(missing), missing[:3], len(more), more[:3])
        assert all(have[k] == wanted[k] for k in wanted)
        counted = collections.Counter(k[1][0] for k in wanted)
        assert dict(counted) == t["lays_counted"], (dict(counted), t["lays_counted"])
        print(f"\n{name}: lays wanted and found, each with every line: {len(wanted)} {dict(counted)}")


@there
def test_the_profile_of_a_set_by_a_plain_grouping_and_every_stacks_sets_are_all_there(made):
    import pyarrow.parquet as pq
    checked = 0
    for name, D in made["D"].items():
        groups, cells = made["groups"][name], made["cells"][name]
        profile = pq.read_table(made["out"] / f"research-fitting-sets-{name}-{DAY}.parquet").to_pylist()
        assert len(profile) == made["receipt"]["tables"][name]["sets_profiled"]
        laid = made["receipt"]["tables"][name]["members_laid"]
        stacks = {s["name"]: s for s in made["receipt"]["tables"][name]["stacks"]}
        per = collections.Counter((row["cell"], row["stack"]) for row in profile)
        for (cell, stack), found in per.items():          # every set of two or more members, in every combination of the forms that choose no size
            sizes, total = [len(m["forms_that_choose_no_size"]) for m in stacks[stack]["members"]], 0
            for mask in range(1, 1 << len(sizes)):
                chosen = [sizes[i] for i in range(len(sizes)) if mask >> i & 1]
                if len(chosen) >= 2:
                    product = 1
                    for size in chosen:
                        product *= size
                    total += product
            assert found == total, (cell, stack, found, total)
        for row in profile[::max(len(profile) // 300, 1)]:
            people = people_of(D, "B, " + row["stack"])
            lines = [n for n in cells[row["cell"]] if people(n)]
            members = row["members"].split(" & ")
            sizes = collections.Counter(tuple(label_of(groups, m, laid[m]["how"], n) for m in members) for n in lines)
            assert row["lines"] == len(lines) and row["groups"] == len(sizes) and row["how_many_members"] == len(members)
            assert row["lines_of_each_group"] == sorted(sizes.values(), reverse=True)
            checked += 1
    assert checked > 300
    print("\nsets whose profile was made again:", checked)


@there
def test_the_receipt_is_the_files_own_and_nothing_is_left_unsaid(made):
    import pyarrow.parquet as pq
    receipt, out = made["receipt"], made["out"]
    assert receipt["trade_day"] == DAY and receipt["provisional_and_gross"] is True and receipt["categories"] == FC.CATS and len(FC.CATS) == FC.NC == 15
    written = {p.name for p in out.iterdir()} - {f"FITTING-COUNTS-{DAY}.json"}
    assert written == set(receipt["files"])
    for name, said in receipt["files"].items():
        assert said == dict(sha256=hashlib.sha256((out / name).read_bytes()).hexdigest(), bytes=(out / name).stat().st_size)
        assert said["bytes"] < 95_000_000                   # no file too large to be placed
    for name, path in (("join", JOIN), *TABLES.items()):
        assert receipt["the_tables_read"][name] == dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    assert FC.CATS[BEFORE] == "apart: closed by the end of that tick's own exchange event"
    prints = ROWS / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{DAY}.parquet"      # THE TRADE DAY'S OWN NET WAY: its last stored print against its first
    price = pq.read_table(prints, columns=["price"]).column("price").to_pylist()
    net = receipt["the_trade_days_own_net_way"]
    assert net["way"] == ("up" if price[-1] > price[0] else "down" if price[-1] < price[0] else "unchanged")
    assert (net["the_first_print"], net["the_last_print"], net["prints"]) == (price[0], price[-1], len(price))
    assert net["read_from"] == dict(file=prints.name, sha256=hashlib.sha256(prints.read_bytes()).hexdigest())
    assert set(receipt["where_the_side_says_nothing"]["cases"]) == set("123456") and receipt["known_said"] and receipt["line_by_line"] and receipt["the_first_second"]
    assert [s["name"] for s in receipt["tables"]["starts"]["stacks_read_from_A"]] == ["S10"] and receipt["tables"]["calls"]["stacks_read_from_A"] == []
    for name, D in made["D"].items():
        t = receipt["tables"][name]
        stored = set(D.stored) | set(pq.read_schema(JOIN).names if name == "starts" else [])
        named = set(t["members_laid"]) | set(t["not_laid"])
        assert stored <= named, sorted(stored - named)      # EVERY stored column is laid, or named with why it is not
        assert not set(t["members_laid"]) & set(t["not_laid"])
        for member, m in t["members_laid"].items():         # a member laid from the origin is known by the origin; the others say the later tick, or are named readings known afterwards
            assert (m["known"] in FC.EARLY or m["later_tick"] or m["a_named_reading"]
                    or (name == "starts" and member in FC.STACK_NAMED and m["known"] == SF.AFTERWARDS)), member      # the two S7 names: laid, and said known only afterwards
            assert f"{member}|group" in made["groups"][name]
        for stack in t["stacks"]:
            assert all(n in t["members_laid"] for m in stack["members"] + stack["members_laid_only_with_their_tied"] for n in m["forms"] + m["tied"])
        assert t["lines"] == D.N
