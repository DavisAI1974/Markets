"""The check of `root.swing_lows` (the bigger swings, step 6, part 1: every low on its own line, read at the print and
at the settled quote). Made on the REAL stored tape of a research trade day (no made-up numbers); skipped, with its
reason, where the daily files are not on the machine.

The tables the program WRITES are read back and made again BY A SECOND METHOD. The rows come through the rows gate as
plain lists (the program reads the stored columns as arrays). An event's end is found by the event's number changing
(the program reads the flag). Every start is found by a plain walk print by print from the low, the level by a plain
walk back. Every bail and every highest print or quote is found by this file's own blocks of plain lists (no array
search). The tables are held line for line against step 3's and step 5's PLACED tables. With the tape cut at an
event's end, everything known up to the cut is the same. Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import collections
import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from root import leg_renders as LR
from root import price_swings as PS
from root import swing_lows as SL
from root import tape
from root.trade_renders import trade_day_bounds

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
STEP_3 = ROWS / "afterwards" / "swing-candidates" / f"research-swing-candidates-{DAY}.parquet"
STEP_5 = ROWS / "afterwards" / "swing-bails" / f"research-swing-bails-{DAY}.parquet"
there = pytest.mark.skipif(not (TICK.exists() and STEP_3.exists() and STEP_5.exists()),
                           reason="the stored crypto-ng-tick tables or the placed tables of steps 3 and 5 of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}
UNIT = 10 ** 9 // PS.STEPS_PER_DOLLAR                  # a price step in the stored rows' price unit
GATE_COLUMNS = ["received_time_ns", "exchange_event", "ends_exchange_event", "action", "price", "size", "best_bid", "best_ask",
                "best_bid_size", "best_bid_orders", "best_ask_size", "best_ask_orders"]
START_OF, PREFIX_OF = {}, {}
for _start in SL.STARTS:
    START_OF.update({f"{_start}_{name}": _start for name, _, _ in SL.PER_START})
    START_OF.update({name: _start for name, _, _ in SL.START_OWN[_start]})
for _prefix, _start, _ in SL.SETS:
    START_OF.update({f"{_prefix}_{name}": _start for name, _, _ in SL.OUTCOME})
    PREFIX_OF.update({f"{_prefix}_{name}": _prefix for name, _, _ in SL.OUTCOME})


def empty(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def same(a, b) -> bool:
    return (empty(a) and empty(b)) or (not empty(a) and not empty(b) and a == b)


class Blocks:
    """A plain list of numbers (None: no reading) in blocks, each with its lowest and its highest number: the first
    place at or after a start that is below a level, and the highest number of a stretch with its first place, without
    reading every number between."""
    WIDTH = 256

    def __init__(self, values):
        self.v, self.low, self.high = values, [], []
        for i in range(0, len(values), self.WIDTH):
            some = [x for x in values[i:i + self.WIDTH] if x is not None]
            self.low.append(min(some) if some else None)
            self.high.append(max(some) if some else None)

    def first_below(self, start: int, level: int) -> int:
        v, n, width, i = self.v, len(self.v), self.WIDTH, start
        while i < n:
            block = i // width
            if i % width == 0 and (self.low[block] is None or self.low[block] >= level):
                i += width
                continue
            stop = min((block + 1) * width, n)
            while i < stop:
                if v[i] is not None and v[i] < level:
                    return i
                i += 1
        return n

    def highest(self, start: int, stop: int) -> tuple:
        v, width, i, best, at = self.v, self.WIDTH, start, None, None
        while i < stop:
            if i % width == 0 and i + width <= stop:
                top = self.high[i // width]
                if top is not None and (best is None or top > best):
                    best, at = top, next(j for j in range(i, i + width) if v[j] == top)
                i += width
                continue
            if v[i] is not None and (best is None or v[i] > best):
                best, at = v[i], i
            i += 1
        return best, at


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("lows")
    receipt = SL.run(DAY, ROWS, out)
    tables = {name: pq.read_table(out / f"research-swing-lows{name}-{DAY}.parquet") for name in ("", "-candidates")}
    c = {name: tables[""].column(name).to_pylist() for name in tables[""].column_names}
    kin = {name: tables["-candidates"].column(name).to_pylist() for name in tables["-candidates"].column_names}
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "price"]).to_pydict()
    p = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], price=kept["price"],
             steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]])
    p["place"] = {pos: i for i, pos in enumerate(p["position"])}
    rows = {name: [] for name in ["position"] + GATE_COLUMNS}                 # the rows as the gate hands them, plain lists
    for position, values in tape.rows_for_calculations(ROWS, TRADE_DAY, GATE_COLUMNS):
        rows["position"].append(position)
        for name, value in zip(GATE_COLUMNS, values):
            rows[name].append(value)
    total, event = len(rows["position"]), rows["exchange_event"]
    rows["end"] = [i + 1 == total or event[i + 1] != event[i] for i in range(total)]      # the event's number changes after its last row
    rows["end_rows"] = [i for i in range(total) if rows["end"][i]]
    rows["at"] = {pos: i for i, pos in enumerate(rows["position"])}

    def in_steps(value):
        if value is None:
            return None
        assert value % UNIT == 0
        return value // UNIT

    for name in ("best_bid", "best_ask"):
        rows[name + "_steps"] = [in_steps(v) for v in rows[name]]
    way = {}
    for sd in (1, -1):
        own, other = ("best_bid", "best_ask") if sd == 1 else ("best_ask", "best_bid")
        at_ends = lambda name: [None if rows[name + "_steps"][i] is None else sd * rows[name + "_steps"][i] for i in rows["end_rows"]]
        way[sd] = dict(q=[sd * v for v in p["steps"]], own=at_ends(own), other=at_ends(other), own_name=own, other_name=other)
        way[sd]["prints"], way[sd]["quotes"] = Blocks(way[sd]["q"]), Blocks(way[sd]["own"])
    step3 = pq.read_table(STEP_3, columns=["candidate", "direction", "line", "hump", "began_received_ns", "print_position_on_tape",
                                           "row_position_on_tape", "low_price", "low_position_on_tape", "steps_from_the_low", "steps_still_to_go",
                                           "seconds_fell", "line20_stands", "line60_stands"]).to_pydict()
    step5 = pq.read_table(STEP_5, columns=["bail1_fired", "bail1_print_position_on_tape", "bail1_best_steps_before", "best_steps_to_the_end"]).to_pydict()
    return dict(receipt=receipt, tables=tables, c=c, kin=kin, p=p, rows=rows, way=way, step3=step3, step5=step5, out=out)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SL.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_the_two_tables_are_the_placed_tables_of_steps_3_and_5_line_for_line(made):
    c, kin, s3, s5 = made["c"], made["kin"], made["step3"], made["step5"]
    lows = len(c["low_line"])
    assert lows > 5000 and s3["candidate"][:lows] == ["a new price"] * lows and "a new price" not in s3["candidate"][lows:]
    assert c["low_line"] == list(range(lows)) and set(c["trade_day"]) == {DAY} == set(kin["trade_day"])
    for name in ("direction", "print_position_on_tape", "low_price", "began_received_ns"):
        assert c[name] == s3[name][:lows], name
    assert kin["candidate_line"] == list(range(len(s3["candidate"]))) and len(s3["candidate"]) > 10000
    for name in ("candidate", "direction", "line", "hump", "print_position_on_tape", "low_price", "low_position_on_tape", "steps_from_the_low"):
        assert kin[name] == s3[name], name
    # the first break is step 5's bail 1 and how far by the print is step 3's own column: both made there another way
    assert kin["print_break_position_on_tape"] == [at if fired else None for at, fired in zip(s5["bail1_print_position_on_tape"], s5["bail1_fired"])]
    assert c["at_the_low_print_bail_position_on_tape"] == kin["print_break_position_on_tape"][:lows]
    for n in range(lows):
        far = c["at_the_low_print_best_steps_from_the_low"][n]
        theirs = s5["bail1_best_steps_before"][n] if s5["bail1_fired"][n] else s5["best_steps_to_the_end"][n]
        assert far == s3["steps_still_to_go"][n] == (0 if empty(theirs) else max(theirs, 0)), n
    theirs = json.loads((STEP_5.parent / f"SWING-BAILS-{DAY}.json").read_text())
    counts = made["receipt"]["counts"]
    assert sum(counts[way]["the_families"]["first_breaks_the_candidates_stand_on"] for way in SIGN) == theirs["distinct_first_breaks_each_way"]


@there
def test_the_families_by_plain_walks_back_and_plain_counts(made):
    c, kin, p, rows = made["c"], made["kin"], made["p"], made["rows"]
    steps, lows = p["steps"], len(c["low_line"])
    line_of = {}
    for n in range(lows):                                   # every low is a print below the print before it (above, for a high)
        k, sd = p["place"][c["print_position_on_tape"][n]], SIGN[c["direction"][n]]
        assert k == c["print_number"][n] and k > 0 and sd * steps[k] < sd * steps[k - 1] and c["low_price"][n] == p["price"][k]
        line_of[(k, sd)] = n
    assert len(line_of) == lows == sum(1 for k in range(1, len(steps)) if steps[k] != steps[k - 1])      # and every such print is a low

    def level_of(k, sd):
        """A plain walk back from a print: the first print at its price since price last printed below it, and the lows
        of this way at this price on the way, the earliest first."""
        low, j, root, found = sd * steps[k], k, k, []
        while j >= 0 and sd * steps[j] >= low:
            if sd * steps[j] == low:
                root = j
                if (j, sd) in line_of:
                    found.append(j)
            j -= 1
        return root, found[::-1]

    in_event, on_level = collections.Counter(), collections.Counter()
    for n in range(lows):
        k, sd = c["print_number"][n], SIGN[c["direction"][n]]
        i = rows["at"][c["print_position_on_tape"][n]]
        assert rows["action"][i] == "T" and rows["price"][i] == steps[k] * UNIT and rows["received_time_ns"][i] == c["began_received_ns"][n] == p["time"][k]
        event = rows["exchange_event"][i]
        in_event[(event, sd)] += 1
        root, found = level_of(k, sd)
        assert found[-1] == k
        on_level[line_of[(found[0], sd)]] += 1
        assert (c["exchange_event"][n], c["place_in_the_event"][n], c["level_line"][n], c["touch"][n]) == \
            (event, in_event[(event, sd)], line_of[(found[0], sd)], len(found)), n
    opens, closes = trade_day_bounds(TRADE_DAY)
    for n in range(lows):
        assert c["lows_this_way_in_the_event"][n] == in_event[(c["exchange_event"][n], SIGN[c["direction"][n]])]
        assert c["lows_on_this_level"][n] == on_level[c["level_line"][n]]
        assert c["seconds_since_the_trade_day_opened"][n] == (c["began_received_ns"][n] - opens) / NS > 0
        assert c["seconds_left_in_the_trade_day"][n] == (closes - c["began_received_ns"][n]) / NS > 0
    # the second table: every candidate's low, level, first break and exchange event
    on_candidate_level, on_break, came_over = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    seen_why = collections.Counter()
    expected = []
    for n in range(len(kin["candidate_line"])):
        sd, k, low_at = SIGN[kin["direction"][n]], p["place"][kin["print_position_on_tape"][n]], p["place"][kin["low_position_on_tape"][n]]
        low = sd * steps[low_at]
        assert low_at <= k and low == sd * int(round(kin["low_price"][n] * PS.STEPS_PER_DOLLAR)) and sd * steps[k] - low == kin["steps_from_the_low"][n]
        first = low_at
        while first > 0 and steps[first - 1] == steps[low_at]:                # the first print of the low's own stay at its price
            first -= 1
        root, _ = level_of(low_at, sd)
        broke = made["way"][sd]["prints"].first_below(k + 1, low)
        assert all(sd * v >= low for v in steps[low_at:k + 1])                 # the low is the low up to the candidate
        low_line = line_of.get((first, sd))
        why = (None if low_line is not None else "its low is the trade day's opening stay: no print stood before it, so no line of this table is its low"
               if first == 0 else "price came up into the low the line came out of: no lower print made it, so no line of this table is its low")
        seen_why[why] += 1
        expected.append((low_line, why, p["position"][root],
                         p["position"][broke] if broke < len(steps) else None, rows["exchange_event"][rows["at"][made["step3"]["row_position_on_tape"][n]]]))
        on_candidate_level[(sd, root)] += 1
        if broke < len(steps):
            on_break[(sd, broke)] += 1
        if kin["candidate"][n] == "a line came over" and low_line is not None:
            came_over[low_line].append(n)
        if kin["candidate"][n] == "a new price":
            assert low_line == n
    seen = collections.Counter()
    for n, (low_line, why, level, broke, event) in enumerate(expected):
        sd = SIGN[kin["direction"][n]]
        assert (kin["low_line"][n], kin["why_no_low_line"][n], kin["level_first_position_on_tape"][n], kin["print_break_position_on_tape"][n],
                kin["exchange_event"][n]) == (low_line, why, level, broke, event), n
        assert kin["candidates_on_this_level"][n] == on_candidate_level[(sd, p["place"][level])]
        assert kin["candidates_on_this_break"][n] == (None if broke is None else on_break[(sd, p["place"][broke])])
        seen["on no low"] += low_line is None
        seen["more than one on a break"] += broke is not None and on_break[(sd, p["place"][broke])] > 1
    assert seen["on no low"] > 100 and seen["more than one on a break"] > 1000
    assert len(seen_why) == 3 and 1 <= min(seen_why.values()) <= 4 and seen["on no low"] == sum(n for why, n in seen_why.items() if why is not None)
    for n in range(lows):
        mine = came_over.get(n, [])
        far = max(mine, key=lambda m: (kin["steps_from_the_low"][m], -m), default=None)
        further = far is not None and kin["steps_from_the_low"][far] > 0
        assert (c["lines_came_over_on_this_low"][n], c["furthest_entry_steps_from_the_low"][n], c["furthest_entry_candidate_line"][n]) == \
            (len(mine), kin["steps_from_the_low"][far] if further else 0, far if further else n), n


def line_there(quote, low, size, orders):
    """The size and orders at the low's price on the own side, from the best own-side line on one row."""
    if quote is None or quote > low:
        return None, None
    return (0, 0) if quote < low else (size, orders)


@there
def test_the_level_at_the_end_of_the_lows_own_event_by_the_gates_rows(made):
    c, rows, way = made["c"], made["rows"], made["way"]
    event, action, total = rows["exchange_event"], rows["action"], len(rows["position"])
    seen = collections.Counter()
    for n in range(len(c["low_line"])):
        sd = SIGN[c["direction"][n]]
        own, other = way[sd]["own_name"], way[sd]["other_name"]
        mirrored = lambda name, i: None if rows[name + "_steps"][i] is None else sd * rows[name + "_steps"][i]
        i = rows["at"][c["print_position_on_tape"][n]]
        low = sd * rows["price"][i] // UNIT
        first, last = i, i
        while first > 0 and event[first - 1] == event[i]:
            first -= 1
        while last + 1 < total and event[last + 1] == event[i]:
            last += 1
        assert rows["ends_exchange_event"][last] and not any(rows["ends_exchange_event"][first:last])
        # where the print stood: the book on its own row, before its event's trades took from it
        o, x = mirrored(own, i), mirrored(other, i)
        stood = ("a side of the book was empty" if o is None or x is None else "at the own-side quote" if low == o else "beyond the own-side quote"
                 if low < o else "inside the gap" if low < x else "at the other-side quote" if low == x else "beyond the other-side quote")
        at_it = stood == "at the own-side quote"
        assert (c["print_stood"][n], c["own_quote_size_before_the_print"][n], c["other_quote_size_before_the_print"][n],
                c["level_size_before_the_print"][n], c["level_orders_before_the_print"][n]) == \
            (stood, rows[own + "_size"][i], rows[other + "_size"][i], rows[own + "_size"][i] if at_it else None, rows[own + "_orders"][i] if at_it else None), n
        printed = sum(rows["size"][j] for j in range(first, last + 1) if action[j] == "T" and sd * rows["price"][j] // UNIT == low)
        inside = any(action[j] == "T" and sd * rows["price"][j] // UNIT < low for j in range(i + 1, last + 1))
        o, x = mirrored(own, last), mirrored(other, last)
        was_own_side = stood in ("at the own-side quote", "beyond the own-side quote")        # the low's price was an own-side level at the print
        word = ("broke inside the event" if inside else "no own-side quote" if o is None else "still standing" if o >= low
                else "level gone" if was_own_side else "no own-side level at the print")
        size, orders = line_there(o, low, rows[own + "_size"][last], rows[own + "_orders"][last])
        dollars = lambda v: None if v is None else v / 10 ** 9
        assert (c["level_size_printed_in_the_event"][n], c["event_end_position_on_tape"][n], c["event_end_received_ns"][n], c["settled_best_bid"][n],
                c["settled_best_ask"][n], c["settled_own_quote_steps_from_the_low"][n], c["settled_other_quote_steps_from_the_low"][n],
                c["level_at_the_event_end"][n], c["level_size_at_the_event_end"][n], c["level_orders_at_the_event_end"][n]) == \
            (printed, rows["position"][last], rows["received_time_ns"][last], dollars(rows["best_bid"][last]), dollars(rows["best_ask"][last]),
             None if o is None else o - low, None if x is None else x - low, word, size, orders), n
        seen[word] += 1
        seen[stood] += 1
        j = last + 1                                        # the first print after the event, and the last event's end before its event
        while j < total and action[j] != "T":
            j += 1
        if j == total:
            assert all(c[name][n] is None for name in ("next_print_position_on_tape", "before_the_next_print_position_on_tape",
                                                       "own_quote_steps_before_the_next_print", "level_size_before_the_next_print"))
            seen["no next print"] += 1
            continue
        before = j
        while event[before - 1] == event[j]:
            before -= 1
        before -= 1
        assert before >= last and rows["end"][before]
        o = mirrored(own, before)
        size, orders = line_there(o, low, rows[own + "_size"][before], rows[own + "_orders"][before])
        assert (c["next_print_position_on_tape"][n], c["before_the_next_print_position_on_tape"][n], c["before_the_next_print_received_ns"][n],
                c["own_quote_steps_before_the_next_print"][n], c["level_size_before_the_next_print"][n], c["level_orders_before_the_next_print"][n]) == \
            (rows["position"][j], rows["position"][before], rows["received_time_ns"][before], None if o is None else o - low, size, orders), n
        seen["something came between"] += before > last
    assert min(seen["broke inside the event"], seen["still standing"], seen["level gone"], seen["no own-side level at the print"],
               seen["something came between"]) > 50
    assert seen["beyond the own-side quote"] > 50 and seen["at the own-side quote"] > 5000


def starts_by_a_plain_walk(q: list, k: int) -> tuple:
    """Print by print from the low: the three starts that wait, each as (its print, its bail levels, and for `higher` the
    highest print before the dip, for `back` the print that broke the low); and the print that broke the low."""
    low, total, out = q[k], len(q), {}
    highest, dipped, j = low, None, k + 1
    while j < total and q[j] >= low:
        here = q[j]
        if here > low and "above" not in out:
            out["above"] = (j, (low,), None)
        if here > highest:
            if dipped is not None and dipped > low and "higher" not in out:
                out["higher"] = (j, (low, dipped), highest)
            highest, dipped = here, None
        elif here < highest:
            dipped = here if dipped is None else min(dipped, here)
        j += 1
    if j == total:
        return out, None
    broke, deepest = j, q[j]
    j += 1
    while j < total and q[j] < low:
        deepest = min(deepest, q[j])
        j += 1
    if j < total:
        out["back"] = (j, (deepest,), broke)
    return out, broke


@there
def test_the_starts_and_what_came_by_plain_walks_and_this_files_own_blocks(made):
    c, p, rows, way = made["c"], made["p"], made["rows"], made["way"]
    position, at, end_rows = p["position"], p["time"], rows["end_rows"]
    end_of = lambda print_at: bisect.bisect_left(end_rows, rows["at"][position[print_at]])      # the print's event's end, among the events' ends
    seen = collections.Counter()
    for n in range(len(c["low_line"])):
        sd, k = SIGN[c["direction"][n]], c["print_number"][n]
        w = way[sd]
        q, own, other, total = w["q"], w["own"], w["other"], len(w["q"])
        low = q[k]
        given, broke = starts_by_a_plain_walk(q, k)
        sets = {"at_the_low": (k, low)}
        for name in SL.STARTS:
            col = lambda column: c[f"{name}_{column}"][n]
            if name not in given:
                assert col("given") is False and all(col(column) is None for column, _, _ in SL.PER_START[1:]), (n, name)
                assert all(c[column][n] is None for column, _, _ in SL.START_OWN[name])
                seen[name + " never given"] += 1
                continue
            start, levels, more = given[name]
            m = end_of(start)
            assert (col("given"), col("position_on_tape"), col("print_number"), col("received_ns"), col("steps_from_the_low"),
                    col("event_end_position_on_tape"), col("event_end_received_ns"), col("settled_own_quote_steps_from_the_low"),
                    col("settled_other_quote_steps_from_the_low")) == \
                (True, position[start], start, at[start], q[start] - low, rows["position"][end_rows[m]], rows["received_time_ns"][end_rows[m]],
                 None if own[m] is None else own[m] - low, None if other[m] is None else other[m] - low), (n, name)
            if name == "above":
                sets["above"] = (start, levels[0])
            elif name == "higher":
                sets["higher_under_the_low"], sets["higher_under_the_higher_low"] = (start, levels[0]), (start, levels[1])
                assert (c["higher_low_steps_from_the_low"][n], c["higher_first_rise_steps_from_the_low"][n]) == (levels[1] - low, more - low)
                assert 0 < levels[1] - low < more - low < q[start] - low
            else:
                sets["back"] = (start, levels[0])
                assert (c["back_deepest_steps_below_the_low"][n], c["back_break_position_on_tape"][n]) == (low - levels[0], position[more])
                assert more == broke and levels[0] < low <= q[start]
            seen[name] += 1
        for prefix, _, _ in SL.SETS:
            col = lambda column: c[f"{prefix}_{column}"][n]
            if prefix not in sets:
                assert all(col(column) is None for column, _, _ in SL.OUTCOME), (n, prefix)
                continue
            start, level = sets[prefix]
            assert col("bail_level_steps_from_the_low") == level - low
            bail = w["prints"].first_below(start + 1, level)                  # THE PRINT BAIL
            best, top = w["prints"].highest(start, bail)
            assert (col("print_best_steps_from_the_low"), col("print_best_position_on_tape"), col("print_best_print_number"), col("print_best_received_ns")) == \
                (best - low, position[top], top, at[top]), (n, prefix)
            m, until = end_of(start), len(end_rows)
            if bail < total:
                until = end_of(bail)
                assert (col("print_bail_position_on_tape"), col("print_bail_print_number"), col("print_bail_received_ns"), col("print_bail_steps_from_the_low"),
                        col("quote_steps_after_the_print_bail")) == \
                    (position[bail], bail, at[bail], q[bail] - low, None if own[until] is None else own[until] - low), (n, prefix)
            else:
                assert all(col(column) is None for column in ("print_bail_position_on_tape", "print_bail_print_number", "print_bail_received_ns",
                                                              "print_bail_steps_from_the_low", "quote_steps_after_the_print_bail")), (n, prefix)
                seen[prefix + " no print bail"] += 1
            between, _ = w["quotes"].highest(m, until)
            assert col("quote_best_steps_before_the_print_bail") == (None if between is None else between - low), (n, prefix)
            seen[prefix + " bailed inside the start's event"] += until == m
            under = w["quotes"].first_below(m, level)                         # THE QUOTE BAIL
            best, top = w["quotes"].highest(m, under)
            if best is None:
                assert under == m and all(col(column) is None for column in ("quote_best_steps_from_the_low", "quote_best_position_on_tape",
                                                                              "quote_best_received_ns")), (n, prefix)
                seen[prefix + " the quote already stood below"] += 1
            else:
                assert (col("quote_best_steps_from_the_low"), col("quote_best_position_on_tape"), col("quote_best_received_ns")) == \
                    (best - low, rows["position"][end_rows[top]], rows["received_time_ns"][end_rows[top]]), (n, prefix)
            if under < len(end_rows):
                assert (col("quote_bail_position_on_tape"), col("quote_bail_received_ns"), col("quote_bail_steps_from_the_low")) == \
                    (rows["position"][end_rows[under]], rows["received_time_ns"][end_rows[under]], own[under] - low), (n, prefix)
            else:
                assert all(col(column) is None for column in ("quote_bail_position_on_tape", "quote_bail_received_ns", "quote_bail_steps_from_the_low"))
                seen[prefix + " no quote bail"] += 1
    for name in SL.STARTS:
        assert seen[name] > 500 and seen[name + " never given"] > 50, (name, seen)
    assert seen["at_the_low the quote already stood below"] > 500 and seen["at_the_low bailed inside the start's event"] > 50


def went(pairs: list) -> dict:
    out = dict(starts=len(pairs), went_at_least={}, a_price_with_no_lean={})
    for k in SL.READ_AT:
        out["went_at_least"][str(k)] = len([1 for _, far in pairs if far >= k])
        out["a_price_with_no_lean"][str(k)] = round(sum(room / (room + k) for room, _ in pairs), 1)
    return out


def readings(c: dict, given: list, prefix: str, start: str) -> dict:
    """The three readings of one start and bail level over the lines `given`, counted from the table's own columns."""
    low = start == "at_the_low"
    where = {n: 0 if low else c[f"{start}_steps_from_the_low"][n] for n in given}
    quote = {n: c["settled_own_quote_steps_from_the_low" if low else f"{start}_settled_own_quote_steps_from_the_low"][n] for n in given}
    level = {n: c[f"{prefix}_bail_level_steps_from_the_low"][n] for n in given}
    by_print = [(where[n] - level[n] + 1, c[f"{prefix}_print_best_steps_from_the_low"][n] - where[n]) for n in given]
    stood = [n for n in given if quote[n] is not None and quote[n] >= level[n]]
    cross = [n for n in given if quote[n] is not None and c[f"{prefix}_quote_best_steps_before_the_print_bail"][n] is not None]
    rose = lambda group: {str(k): len([n for n in group if c[f"{prefix}_quote_best_steps_before_the_print_bail"][n] - quote[n] >= k]) for k in SL.READ_AT}
    same = [n for n in cross if quote[n] >= level[n]]
    return dict(
        by_the_print_with_the_print_bail=went(by_print),
        at_the_settled_quote_with_the_quote_bail=dict(
            no_own_side_quote_at_the_start=len([n for n in given if quote[n] is None]),
            the_quote_already_stood_below_the_bail_level=len([n for n in given if quote[n] is not None and quote[n] < level[n]]),
            **went([(quote[n] - level[n] + 1, c[f"{prefix}_quote_best_steps_from_the_low"][n] - quote[n]) for n in stood])),
        at_the_settled_quote_with_the_print_bail=dict(
            no_event_ended_before_the_print_bail_or_no_quote=len(given) - len(cross), starts=len(cross), went_at_least=rose(cross),
            of_them_the_quote_already_stood_below_the_bail_level=len(cross) - len(same),
            the_starts_whose_quote_stood_at_or_above_the_bail_level=dict(starts=len(same), went_at_least=rose(same))))


def record(c: dict, lines: list, prefix: str, start: str) -> dict:
    """One start and bail level's record over the lines `lines` of the table (one way): by lows, and with every distinct
    start print and bail PRICE counted once (the earliest low of each). The bail's price is found here from the start
    print's own place and the level's price, in the tape's own price steps."""
    low = start == "at_the_low"
    given = [n for n in lines if low or c[f"{start}_given"][n]]
    first_of, lows_on = {}, collections.Counter()
    for n in given:
        sign = SIGN[c["direction"][n]]
        bail_price = int(round(c["low_price"][n] * PS.STEPS_PER_DOLLAR)) + sign * c[f"{prefix}_bail_level_steps_from_the_low"][n]     # in price steps, not mirrored
        moment = (c["print_position_on_tape" if low else f"{start}_position_on_tape"][n], bail_price)
        first_of.setdefault(moment, n)
        lows_on[moment] += 1
    return dict(lows=len(lines), gave_the_start=len(given), never_gave_it=len(lines) - len(given), **readings(c, given, prefix, start),
                counted_once_for_each_start_print_and_bail_level=dict(
                    distinct_start_prints_and_bail_levels=len(first_of), the_most_lows_on_one=max(lows_on.values(), default=0),
                    **readings(c, sorted(first_of.values()), prefix, start)))


@there
def test_every_column_says_when_it_is_known_and_the_counts_are_the_tables_own(made):
    receipt, c, kin, s3 = made["receipt"], made["c"], made["kin"], made["step3"]
    words = {SL.AT_THE_ENTRY, SL.AT_THE_EVENT_END, SL.AT_THE_NEXT_PRINT, SL.AT_THE_START, "true: " + SL.AT_THE_START, SL.AT_THE_START_SETTLED,
             SL.AT_ITS_TICK, SL.AT_ITS_EVENT_END, SL.AFTERWARDS, SL.A_KEY}
    for table, columns, key in ((made["tables"][""], SL.COLUMNS, "columns"), (made["tables"]["-candidates"], SL.FAMILY_COLUMNS, "columns_of_the_candidates_table")):
        assert table.column_names == [name for name, _, _ in columns] and len(set(table.column_names)) == table.num_columns
        assert receipt[key] == [dict(name=name, what=what, known=known) for name, what, known in columns]
        assert all(known in words and what for _, what, known in columns)
    for name, f in receipt["files"].items():
        assert f["sha256"] == hashlib.sha256((made["out"] / name).read_bytes()).hexdigest()
    assert json.loads((made["out"] / f"SWING-LOWS-{DAY}.json").read_text()) == json.loads(json.dumps(receipt))
    assert receipt["place"] == "afterwards/swing-lows/" and receipt["provisional_and_gross"] is True and receipt["trade_day"] == DAY
    assert receipt["trades_read"] == len(made["p"]["steps"]) and receipt["stored_rows_read"] == len(made["rows"]["position"])
    assert receipt["exchange_events_read"] == len(made["rows"]["end_rows"]) == len(set(made["rows"]["exchange_event"]))
    # what a column holds where a thing did not come, and what cannot be
    for n in range(len(c["low_line"])):
        assert c["at_the_low_bail_level_steps_from_the_low"][n] == 0 and c["at_the_low_print_best_steps_from_the_low"][n] >= 0
        settled = c["settled_own_quote_steps_from_the_low"][n]
        assert (settled is not None and settled >= 0) == (c["at_the_low_quote_best_steps_from_the_low"][n] is not None)
        assert c["level_at_the_event_end"][n] != "still standing" or settled >= 0
        if c["at_the_low_quote_best_steps_from_the_low"][n] is not None:
            assert c["at_the_low_quote_best_steps_from_the_low"][n] >= c["settled_own_quote_steps_from_the_low"][n] >= 0
    # the counts, counted again from the written table
    for direction in SIGN:
        counts = receipt["counts"][direction]
        lines = [n for n in range(len(c["low_line"])) if c["direction"][n] == direction]
        mine = [n for n in range(len(kin["candidate_line"])) if kin["direction"][n] == direction]
        over = [n for n in mine if kin["candidate"][n] == "a line came over"]
        fam = counts["the_families"]
        assert fam == dict(
            lows=len(lines), levels=len({c["level_line"][n] for n in lines}), first_touches=len([n for n in lines if c["touch"][n] == 1]),
            first_breaks=len({c["at_the_low_print_bail_position_on_tape"][n] for n in lines} - {None}),
            the_most_lows_on_one_level=max(c["lows_on_this_level"][n] for n in lines), exchange_events=len({c["exchange_event"][n] for n in lines}),
            lows_in_an_event_with_another_low_of_its_way=len([n for n in lines if c["lows_this_way_in_the_event"][n] > 1]),
            lows_whose_low_never_broke=len([n for n in lines if c["at_the_low_print_bail_position_on_tape"][n] is None]),
            candidates_of_step_3=len(mine), lines_came_over=len(over), lines_came_over_on_a_low_of_this_table=len([n for n in over if kin["low_line"][n] is not None]),
            lines_came_over_on_no_low_of_this_table=len([n for n in over if kin["low_line"][n] is None]),
            levels_the_candidates_stand_on=len({kin["level_first_position_on_tape"][n] for n in mine}),
            the_most_candidates_on_one_level=max(kin["candidates_on_this_level"][n] for n in mine),
            candidates_whose_low_never_broke=len([n for n in mine if kin["print_break_position_on_tape"][n] is None]),
            first_breaks_the_candidates_stand_on=len({kin["print_break_position_on_tape"][n] for n in mine} - {None}),
            the_most_candidates_on_one_first_break=max(kin["candidates_on_this_break"][n] or 0 for n in mine))
        assert fam["levels"] == fam["first_touches"] <= fam["lows"] and fam["first_breaks"] <= fam["levels"]
        assert counts["where_the_lows_print_stood"] == {word: len([n for n in lines if c["print_stood"][n] == word]) for word in SL.PRINT_STOOD}
        assert sum(counts["where_the_lows_print_stood"].values()) == len(lines)
        at_end = counts["the_level_at_the_end_of_the_lows_own_event"]
        assert list(at_end) == list(SL.LEVEL_WORDS) and sum(g["lows"] for g in at_end.values()) == len(lines)
        for word in SL.LEVEL_WORDS:
            group = [n for n in lines if c["level_at_the_event_end"][n] == word]
            assert at_end[word] == dict(record(c, group, "at_the_low", "at_the_low"),
                                        never_printed_above_the_low=len([n for n in group if c["at_the_low_print_best_steps_from_the_low"][n] == 0])), word
        assert list(counts["the_starts"]) == [prefix for prefix, _, _ in SL.SETS]
        for prefix, start, _ in SL.SETS:
            assert counts["the_starts"][prefix] == record(c, lines, prefix, start), prefix
        again = counts["the_pieces_of_step_3s_first_look_counted_again"]
        look = lambda group: dict(record(c, group, "at_the_low", "at_the_low"),
                                  went_no_further_by_the_print=len([n for n in group if c["at_the_low_print_best_steps_from_the_low"][n] == 0]))
        for name, amount in (("1_the_size_at_the_best_quote_under_the_low", c["own_quote_size_before_the_print"]), ("2_the_seconds_of_the_way_in", s3["seconds_fell"])):
            have = sorted([n for n in lines if not empty(amount[n])], key=lambda n: (amount[n], n))
            cuts = [0, len(have) // 3, 2 * len(have) // 3, len(have)]
            assert again[name] == {word: look(have[cuts[i]:cuts[i + 1]]) for i, word in enumerate(("the least third", "the middle third", "the most third"))}, name
            assert cuts[1] > 1000 and amount[have[cuts[1] - 1]] <= amount[have[cuts[1]]] <= amount[have[cuts[2]]]
        own, other = c["own_quote_size_before_the_print"], c["other_quote_size_before_the_print"]
        both = lambda n, word: s3["line20_stands"][n] == word and s3["line60_stands"][n] == word and own[n] is not None and other[n] is not None
        assert again["3_stacked"] == {
            "both lines on the low's side and the larger size under it": look([n for n in lines if both(n, "on this side") and own[n] > other[n]]),
            "both lines against the low and the larger size ahead of it": look([n for n in lines if both(n, "on the other side") and other[n] > own[n]])}
        assert all(g["lows"] > 300 for g in again["3_stacked"].values())


@there
def test_with_the_tape_cut_at_an_events_end_everything_known_up_to_the_cut_is_the_same(made):
    """WHAT THIS SHOWS: with the tape cut at ONE event's end, the program's own making on the cut tape gives the same value in
    every column whose moment lies at or before the cut. WHAT IT DOES NOT: the cut is at an event's end (the program refuses
    a tape cut inside an event), so every low up to the cut has its whole event and this test cannot tell 'at the low's
    tick' from 'at its event's end', nor a start's tick from its settled moment. THAT IS HELD BY THE OTHER TESTS, each a
    second method that reads nothing later: the families by walks BACK from the print and counts made in tape order; where
    the print stood and the sizes before it from the print's own row alone; each start by a walk that stops at the start's
    own print. One cut; the second table, and the columns known only afterwards, are not made on a cut tape."""
    c = made["c"]
    s = LR.stored(ROWS, DAY)
    r = SL.stored_rows(ROWS, TRADE_DAY)
    opens, closes = trade_day_bounds(TRADE_DAY)
    cut_row = int(r["end_rows"][len(r["end_rows"]) // 2])                     # an event's end near the middle of the trade day
    cut = int(r["position"][cut_row])
    kept = int((s["position"] <= cut).sum())
    short_s = {name: s[name][:kept] for name in ("position", "time", "price")}
    short_r = SL.held({name: values[:cut_row + 1] for name, values in r.items() if name != "end_rows"})
    short = SL.lows(DAY, short_s, short_r, opens, closes)
    assert 2000 < len(short) < len(c["low_line"]) and all(f["print_position_on_tape"] <= cut for f in short)

    def known_by(name, n):
        """The place on the tape by which the full table's value of a column is known on line `n` (None: only afterwards,
        or the thing did not come)."""
        known, start, prefix = SL.KNOWN[name], START_OF.get(name), PREFIX_OF.get(name)
        if known in (SL.AFTERWARDS, SL.A_KEY):
            return None
        if known == SL.AT_THE_ENTRY:
            return c["print_position_on_tape"][n]
        if known == SL.AT_THE_EVENT_END:
            return c["event_end_position_on_tape"][n]
        if known == SL.AT_THE_NEXT_PRINT:
            return c["next_print_position_on_tape"][n]
        if known in (SL.AT_THE_START, "true: " + SL.AT_THE_START):
            return c["print_position_on_tape"][n] if start == "at_the_low" else c[f"{start}_position_on_tape"][n]
        if known == SL.AT_THE_START_SETTLED:
            return c[f"{start}_event_end_position_on_tape"][n]
        if known == SL.AT_ITS_TICK or name.endswith("quote_steps_after_the_print_bail"):
            return c[f"{prefix}_print_bail_position_on_tape"][n]        # the cut is an event's end: the bail's event has ended by it
        assert known == SL.AT_ITS_EVENT_END
        return c[f"{prefix}_quote_bail_position_on_tape"][n]

    held, later = collections.Counter(), collections.Counter()
    for n, f in enumerate(short):
        assert f["low_line"] == n and f["print_position_on_tape"] == c["print_position_on_tape"][n]
        for name in SL.NAMES:
            by = known_by(name, n)
            if by is not None and by <= cut:
                assert same(f[name], c[name][n]), (n, name, f[name], c[name][n])
                held[SL.KNOWN[name]] += 1
            elif by is not None:
                later[SL.KNOWN[name]] += 1                  # it came after the cut: the cut table cannot hold it
                assert f[name] is None or f[name] is False, (n, name)
    for known in (SL.AT_THE_ENTRY, SL.AT_THE_EVENT_END, SL.AT_THE_NEXT_PRINT, SL.AT_THE_START, "true: " + SL.AT_THE_START, SL.AT_THE_START_SETTLED,
                  SL.AT_ITS_TICK, SL.AT_ITS_EVENT_END):
        assert held[known] > 2000, (known, held)
    assert later[SL.AT_ITS_TICK] > 10 and later[SL.AT_THE_START] > 10
