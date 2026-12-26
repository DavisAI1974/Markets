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
  the receipt against the files.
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
        if name == "life_at_the_quote":
            return None if self.apart(n) else "no life at the quote" if s["bq"][n] == STR.NO_LIFE else "life at the quote"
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


def later(of_w, of_t):
    def rec(n):
        w, t = of_w(n), of_t(n)
        r = {f: less(w[f], t[f]) for f in VALUES}
        cat = change(r["own"])
        if w["cat"] == OPEN:
            cat = OPEN
        if w["cat"] in CLOSED and t["pos"] is not None and w["pos"] <= t["pos"]:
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


def against_x1(D: Plain, x: str):
    of_a, of_b = base(D, x), base(D, "x1")

    def rec(n):
        a, b = of_a(n), of_b(n)
        both = a["cat"] in (ABOVE, UNCHANGED, BELOW) and b["cat"] in (ABOVE, UNCHANGED, BELOW)
        r = {f: less(a[f], b[f]) if both else None for f in VALUES}
        cat = change(r["own"])
        if OPEN in (a["cat"], b["cat"]):
            cat = OPEN
        for apart in (AT_ORIGIN, NO_LIFE):
            if apart in (a["cat"], b["cat"]):
                cat = apart
        if D.apart(n):
            cat = APART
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


def way_of(D: Plain, way_out: str, read_from: str):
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
        return against_x1(D, way_out.split(" ")[0]), "against the exit state, line by line"
    elif m := re.fullmatch(r"the count turning \((.+)\)", way_out):
        w, kind = turning(D, *count_of(m.group(1))), "the count turning"
    elif m := re.fullmatch(r"the first of (\w+) and the count turning \((.+)\)", way_out):
        w, kind = first(D, base(D, m.group(1)), turning(D, *count_of(m.group(2)))), "the first of a way out and the count turning"
    else:
        m = re.fullmatch(r"bail 2, the way back in, then the count turning \((.+)\)", way_out)
        assert m, way_out
        return back_in(D, turning(D, *count_of(m.group(1)))), "bail 2, the way back in, then the count turning"
    if read_from != FC.FROM_THE_ORIGIN:
        m = re.fullmatch(r"the end of the exchange event of `(.+)`", read_from)
        assert m, read_from
        return later(w, tick_of(D, m.group(1))), kind + ", read from a later tick"
    return w, kind


def people_of(D: Plain, lay: str):
    """The lines a stack is laid on, by plain tests of the stored columns."""
    waits = {STR.KINDS[k] for k in ("above", "higher_under_the_low", "higher_under_the_higher_low", "back")}
    stack = lay.split(", ", 1)[1] if ", " in lay else lay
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
    return dict(receipt=receipt, out=out, D=D, groups=groups, cells={name: cells_of(D[name]) for name in D})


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
    assert checked["words"] > 60 and checked["sign"] > 150 and checked["third"] > 100
    print("\nmembers whose groups were made again:", dict(checked))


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
            for rare in ("what came after", "bail 2, the way back in", "the count turning ("):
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
                    way, kind = way_of(D, row["way_out"], row["read_from"])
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
                if at % 3 == 0:                             # THE SLID COUNTS, by building the turned order line by line
                    made_slides = 0
                    for k in range(1, FC.SLIDES + 1):
                        shift = int(Fraction(k * n_lines, FC.OVER) + Fraction(1, 2)) % n_lines
                        want = [0] * FC.NC
                        if shift:
                            made_slides += 1
                            for i, yes in enumerate(inside):
                                if yes:
                                    want[came[(i + shift) % n_lines]["cat"]] += 1
                            assert sum(want) == len(mine)
                        assert row["slid"][(k - 1) * FC.NC:k * FC.NC] == want, (key, k)
                    assert row["slides_made"] == made_slides
                    for i in (ABOVE, UNCHANGED, BELOW):
                        slid = [row["slid"][(k - 1) * FC.NC + i] for k in range(1, FC.SLIDES + 1) if int(Fraction(k * n_lines, FC.OVER) + Fraction(1, 2)) % n_lines]
                        said = ("no slide made" if not slid else "above every slid count" if counts[i] > max(slid)
                                else "below every slid count" if counts[i] < min(slid) else "inside the slid counts")
                        assert row[f"side_{FC.RESULTS[i]}"] == said
                    seen["rows whose slid counts were built"] += 1
                seen[f"{name}: {row['lay'][0]}"] += 1
                seen[kind] += 1
    assert all(seen[f"{name}: {lay}"] > 20 for name in ("starts", "calls") for lay in "ABC"), dict(seen)
    for kind in ("the ten", "the count turning", "the first of a way out and the count turning", "the ten, read from a later tick",
                 "what came after the first going back", "against the exit state, line by line", "bail 2, the way back in, then the count turning"):
        assert seen[kind] > 0, (kind, dict(seen))
    print("\nrows of the first lays counted again:", dict(seen))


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
            people = people_of(D, row["stack"])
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
            assert all(n in t["members_laid"] for m in stack["members"] for n in m["forms"] + m["tied"])
        assert t["lines"] == D.N
