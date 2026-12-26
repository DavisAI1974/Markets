"""The check of `root.swing_candidates` (the bigger swings, step 3). Made on the REAL stored tape, lines and rows of a
research trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The table the program WRITES is read back and counted again BY A SECOND METHOD: plain walks print by print and read by
read (no stack, no running sums, no searchsorted), the order of reads among prints made by ONE MERGED WALK from the
stored line's own column, and the rows handed by the rows gate. It is also held against STORED files the program does
not read for those columns: the per-tick `exhaustion_20s` and `dipole_60s` of calc-research_columns and the 20-second
sizes of calc-flow_peak, at every candidate made by a trade. Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import json
import math
import os
from pathlib import Path

import pytest

from root import leg_renders as LR
from root import price_swings as PS
from root import swing_candidates as SC
from root import swing_turns as ST
from root import tape

DAY = os.environ.get("RESEARCH_DAY", "20231002")
PS.refuse_the_test_day(PS.parse_trade_day(DAY))        # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
there = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}


def same(a, b):
    if a is None or b is None or (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        return (a is None or (isinstance(a, float) and math.isnan(a))) and (b is None or (isinstance(b, float) and math.isnan(b)))
    return a == b or (isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=0, abs_tol=1e-9))


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("candidates")
    receipt = SC.run(DAY, ROWS, out)
    table = pq.read_table(out / f"research-swing-candidates-{DAY}.parquet")
    own = [c for c in table.column_names if not c.startswith("at.")]
    lines = table.select(own).to_pylist()
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet",
                         columns=["position_on_tape", "received_time_ns", "price", "side", "size"]).to_pydict()
    plain = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], side=kept["side"], size=kept["size"],
                 steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]], price=kept["price"])
    plain["place"] = {pos: i for i, pos in enumerate(plain["position"])}
    n = len(plain["time"])
    for line, name in ST.LINES.items():
        stored = pq.read_table(TICK / f"{LR.LINES[name][0]}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow"]).to_pydict()
        moments = stored["moment_received_ns"]
        values = [None if v is None or math.isnan(v) else float(v) for v in stored["flow"]]
        made_by = [None if pos is None else plain["place"][int(pos)] for pos in stored["position_on_tape"]]
        reads, j = len(moments), 0
        read_at_print, print_at_read = [-1] * n, [-1] * reads      # THE MERGED WALK: the prints and this line's reads in one tape order
        for k in range(n):
            while j < reads and made_by[j] is None and moments[j] < plain["time"][k]:
                print_at_read[j], j = k - 1, j + 1
            if j < reads and made_by[j] == k:
                assert moments[j] == plain["time"][k]
                print_at_read[j], j = k, j + 1
            read_at_print[k] = j - 1
        while j < reads:
            assert made_by[j] is None
            print_at_read[j], j = n - 1, j + 1
        plain[line] = dict(moments=moments, values=values, sign=[0 if v is None else (v > 0) - (v < 0) for v in values],
                           made_by=made_by, read_at_print=read_at_print, print_at_read=print_at_read)
    gate = dict(position=[], received=[], bid=[], ask=[], bid_size=[], ask_size=[])
    for position, (received, bid, ask, bid_size, ask_size) in tape.rows_for_calculations(
            ROWS, PS.parse_trade_day(DAY), ["received_time_ns", "best_bid", "best_ask", "best_bid_size", "best_ask_size"]):
        for name, v in zip(gate, (position, received, bid, ask, bid_size, ask_size)):
            gate[name].append(v)
    gate["row"] = {pos: i for i, pos in enumerate(gate["position"])}
    parts = sorted(ROWS.glob(f"calc-book_totals-{DAY}-part*.parquet"))
    book_names = [c for c in pq.ParquetFile(parts[0]).schema_arrow.names if c != "position_on_tape"]
    book = {c: [] for c in ["position_on_tape"] + book_names}
    for part in parts:
        for c, v in pq.read_table(part, columns=list(book)).to_pydict().items():
            book[c].extend(v)
    rows_received = []
    for part in sorted(ROWS.glob(f"rows-{DAY}-part*.parquet")):
        rows_received.extend(pq.read_table(part, columns=["received_time_ns"]).column(0).to_pylist())
    assert len(rows_received) == len(book["position_on_tape"]) and len(book_names) == 24
    stored = dict(book=book, names=book_names, received=rows_received, where={pos: i for i, pos in enumerate(book["position_on_tape"])})
    return dict(receipt=receipt, table=table, lines=lines, plain=plain, gate=gate, stored=stored)


def book_over(made, r, stretch, row0):
    """Holds the 24 book columns of one stretch of one line against the stored totals: the row that stood less the last row
    before the stretch; empty where no tick of the trade day stands there. Returns whether the cells are empty."""
    st, g = made["stored"], made["gate"]
    row = st["where"][r["row_position_on_tape"]]
    if row0 < 0:                                        # the stretch reaches back before the first stored row
        assert all(r[f"over.{stretch}.{name}"] is None for name in st["names"])
        return True
    before_the_day = g["row"].get(st["book"]["position_on_tape"][row0]) is None
    for name in st["names"]:
        total = st["book"][name]
        assert (total[row0] is None) == before_the_day and total[row] is not None
        assert same(r[f"over.{stretch}.{name}"], None if before_the_day else total[row] - total[row0]), (stretch, name)
        assert r[f"over.{stretch}.{name}"] is None or r[f"over.{stretch}.{name}"] >= 0
    return before_the_day


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SC.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_every_first_print_at_a_new_price_is_a_candidate_and_nothing_else_is(made):
    p = made["plain"]
    mine = [(p["position"][k], "up" if p["steps"][k] < p["steps"][k - 1] else "down")
            for k in range(1, len(p["steps"])) if p["steps"][k] != p["steps"][k - 1]]
    theirs = [(r["print_position_on_tape"], r["direction"]) for r in made["lines"] if r["candidate"] == "a new price"]
    assert len(mine) > 1000 and theirs == mine
    assert {r["candidate"] for r in made["lines"]} == set(SC.KINDS)
    for r in made["lines"]:
        if r["candidate"] == "a new price":
            assert r["began_by"] == "a trade" and r["line"] is None and r["hump"] is None
            assert r["low_price"] == r["print_price"] and r["steps_from_the_low"] == 0 and r["steps_dipped_first"] == 0
            assert r["low_position_on_tape"] == r["print_position_on_tape"] == r["row_position_on_tape"]
            assert r["seconds_from_the_low"] == 0.0 and r["tape_trades_from_the_low"] == 0
        assert r["trade_day"] == DAY


@there
def test_how_far_price_went_after_a_new_price_by_a_plain_walk_forward(made):
    p = made["plain"]
    n, seen = len(p["steps"]), 0
    for r in made["lines"]:
        if r["candidate"] != "a new price":
            continue
        sd, k = SIGN[r["direction"]], p["place"][r["print_position_on_tape"]]
        low = top = sd * p["steps"][k]
        top_at, broke, j = k, None, k + 1
        while j < n:
            here = sd * p["steps"][j]
            if here < low:
                broke = j
                break
            if here > top:
                top, top_at = here, j
            j += 1
        assert r["steps_still_to_go"] == top - low and r["furthest_position_on_tape"] == p["position"][top_at]
        assert same(r["seconds_to_the_furthest"], (p["time"][top_at] - p["time"][k]) / NS)
        assert r["low_broken"] == (broke is not None)
        assert same(r["seconds_to_the_break"], None if broke is None else (p["time"][broke] - p["time"][k]) / NS)
        seen += r["steps_still_to_go"] > 0
    assert seen > 100


@there
def test_the_swing_of_step_1_each_new_price_stands_on(made):
    s = LR.stored(ROWS, DAY)
    swings = PS.swings(DAY, s["position"], s["time"], s["price"])
    by_first = {(w["direction"], w["origin_first_position_on_tape"]): w for w in swings}
    assert len(by_first) == len(swings)
    on_a_swing = 0
    for r in made["lines"]:
        if r["candidate"] != "a new price":
            continue
        w = by_first.get((r["direction"], r["print_position_on_tape"]))      # a new price is the first print of its stay
        if w is None:
            assert r["low_is_swing"] is None and r["low_swing_touch"] is None and r["low_swing_steps"] is None
            assert r["steps_still_to_go"] == 0                   # no swing came out of this stay: price went no further from it
            continue
        on_a_swing += 1
        assert (r["low_is_swing"], r["low_swing_touch"], r["low_swing_steps"]) == (w["swing"], w["touch"], w["steps"])
        assert w["origin_price"] == r["print_price"] and r["steps_still_to_go"] == w["steps"] >= 1
    assert on_a_swing == sum(1 for w in swings if not w["begins_at_the_first_print"]) > 1000


@there
def test_the_way_in_by_a_plain_walk_back(made):
    p = made["plain"]
    filled = 0
    for r in made["lines"]:
        if r["print_position_on_tape"] is None:
            assert r["fell_from_price"] is None
            continue
        sd, k = SIGN[r["direction"]], p["place"][r["print_position_on_tape"]]
        here, j, high, high_at = sd * p["steps"][k], k - 1, None, None
        while j >= 0 and sd * p["steps"][j] > here:
            if high is None or sd * p["steps"][j] > high:        # walking back, the first met is the last print at that high
                high, high_at = sd * p["steps"][j], j
            j -= 1
        if high is None:
            assert all(r[c] is None for c in ("price_last_at_or_below", "fell_from_price", "fell_from_position_on_tape", "steps_fell",
                                              "seconds_fell", "tape_trades_fell"))
            continue
        filled += 1
        assert r["price_last_at_or_below"] == ("not on this trade day" if j < 0 else "at this price" if sd * p["steps"][j] == here else "below it")
        assert r["fell_from_price"] == p["price"][high_at] and r["fell_from_position_on_tape"] == p["position"][high_at]
        assert r["steps_fell"] == high - here and r["tape_trades_fell"] == k - high_at
        assert same(r["seconds_fell"], (r["began_received_ns"] - p["time"][high_at]) / NS)
        if r["candidate"] == "a new price":
            assert r["steps_fell"] >= 1
    assert filled > 1000
    assert all(r["fell_from_price"] is not None for r in made["lines"] if r["candidate"] == "a new price")


@there
def test_the_lines_that_came_over_are_step_2s_humps_line_for_line(made):
    s = LR.stored(ROWS, DAY)
    s["by_tape_place"] = ST.by_tape_place(ROWS, DAY, s)
    swings = PS.swings(DAY, s["position"], s["time"], s["price"])
    found = ST.humps(DAY, swings, s, ST.quote_rows(ROWS, PS.parse_trade_day(DAY)))
    theirs = [r for r in made["lines"] if r["candidate"] == "a line came over"]
    assert len(found) == len(theirs) > 1000
    for f, r in zip(found, theirs):
        for name in ("line", "hump", "direction", "began_received_ns", "began_by", "print_position_on_tape", "print_price", "low_price",
                     "low_position_on_tape", "steps_from_the_low", "seconds_from_the_low", "tape_trades_from_the_low", "steps_still_to_go",
                     "furthest_position_on_tape", "seconds_to_the_furthest", "steps_dipped_first", "low_broken", "seconds_to_the_break",
                     "low_is_swing", "low_swing_touch", "low_swing_steps"):
            assert same(r[name], f[name]), (name, r[name], f[name])
        own = r["line"]
        assert r[f"{own}_stands"] == "on this side" and r[f"{own}_seconds_stood_so"] == 0.0
        assert same(r[f"{own}_value_at"], f["value_at_the_beginning"])
        assert same(r[f"{own}_off_this_side_since_received_ns"], f["not_on_this_side_since_received_ns"])
        assert same(r[f"{own}_seconds_off_this_side"], f["seconds_not_on_this_side"])
        assert same(r[f"{own}_most_one_sided_off_this_side"], f["other_side_most_one_sided_value"])


@there
def test_the_row_that_stood_is_the_gates_row_of_the_candidates_own_tick_and_never_a_later_one(made):
    g, t = made["gate"], made["table"]
    at = {name: t.column(f"at.rows.{name}").to_pylist() for name in ("position_on_tape", "received_time_ns", "best_bid", "best_ask",
                                                                      "best_bid_size", "best_ask_size")}
    leaving = 0
    for i, r in enumerate(made["lines"]):
        if r["began_by"] == "a trade":
            row = g["row"][r["print_position_on_tape"]]
            assert g["received"][row] == r["began_received_ns"] and r["row_shares_the_moment"] is None
        else:
            row = bisect.bisect_right(g["received"], r["began_received_ns"]) - 1
            assert r["row_shares_the_moment"] == (g["received"][row] == r["began_received_ns"])
            leaving += 1
        assert r["row_position_on_tape"] == g["position"][row] == at["position_on_tape"][i]
        assert r["row_received_ns"] == g["received"][row] == at["received_time_ns"][i] <= r["began_received_ns"]
        for name, mine in (("best_bid", g["bid"]), ("best_ask", g["ask"]), ("best_bid_size", g["bid_size"]), ("best_ask_size", g["ask_size"])):
            assert same(at[name][i], mine[row]), (name, i)
    assert leaving > 100


@there
def test_every_column_the_known_at_table_places_at_the_tick_is_laid_and_no_other(made):
    import pyarrow.parquet as pq
    from tools.kgraph import known_at
    t = made["table"]
    laid = {}
    for name in t.column_names:
        if name.startswith("at."):
            layer, column = name[3:].split(".", 1)
            laid.setdefault(layer, []).append(column)
    expected = {}
    for layer in known_at.layers():
        parts = sorted(ROWS.glob(f"{layer}-{DAY}-part*.parquet"))
        if not parts:
            continue
        names = pq.ParquetFile(parts[0]).schema_arrow.names
        split = known_at.split(layer, names)
        if "position_on_tape" in split["tick"]:
            expected[layer] = [c for c in split["tick"] if (layer, c) not in SC.LATER_THAN_ITS_TICK]
        else:
            assert layer == "book-pictures" or not split["tick"]
    assert laid == expected and "rows" in laid and len(laid) >= 17
    assert not any(c.startswith(("leg__", "bid_run__", "ask_run__", "hump__", "hump_between_ticks__")) for c in laid["calc-research_columns"])
    assert [d["layer"] for d in made["receipt"]["layers_laid"]] == list(expected)
    assert list(SC.LATER_THAN_ITS_TICK) == [("calc-research_columns", "humps_begun_between_ticks")]      # reviewer run 1038, A
    assert "humps_begun_between_ticks" not in laid["calc-research_columns"] and "at.calc-research_columns.humps_begun_between_ticks" not in t.column_names
    assert "calc-research_columns.humps_begun_between_ticks" in made["receipt"]["not_laid_in_this_step"]
    rows = t.column("row_position_on_tape").to_pylist()
    for layer in expected:                                      # every laid layer is on the candidate's own row
        assert t.column(f"at.{layer}.position_on_tape").to_pylist() == rows
    for layer, columns in (("calc-flow_peak", ["flow_20s", "peak_size"]), ("calc-quote_runs", expected["calc-quote_runs"][1:4]),
                           ("calc-book_totals", ["bid_filled", "ask_pulled_at_best"])):
        parts = sorted(ROWS.glob(f"{layer}-{DAY}-part*.parquet"))
        stored = {c: [] for c in ["position_on_tape"] + list(columns)}
        for p in parts:
            for c, v in pq.read_table(p, columns=list(stored)).to_pydict().items():
                stored[c].extend(v)
        where = {pos: i for i, pos in enumerate(stored["position_on_tape"])}
        for c in columns:
            mine = t.column(f"at.{layer}.{c}").to_pylist()
            assert all(same(mine[i], stored[c][where[pos]]) for i, pos in enumerate(rows)), (layer, c)


def _read_at(p, line, r):
    """The last read of a line up to the candidate, by the merged walk (never by the nanosecond alone)."""
    d = p[line]
    if r["began_by"] == "a trade":
        return d["read_at_print"][p["place"][r["print_position_on_tape"]]]
    k = -1 if r["print_position_on_tape"] is None else p["place"][r["print_position_on_tape"]]
    i = -1
    for x in range(bisect.bisect_left(d["moments"], r["began_received_ns"] - 61 * NS), len(d["moments"])):
        if d["print_at_read"][x] > k or (d["made_by"][x] is None and d["print_at_read"][x] == k and d["moments"][x] > r["began_received_ns"]):
            break
        i = x
    return i


@there
def test_each_line_at_the_candidate_by_the_merged_walk_and_against_the_stored_per_tick_columns(made):
    p, t = made["plain"], made["table"]
    per_tick = {"line20": t.column("at.calc-research_columns.exhaustion_20s").to_pylist(),
                "line60": t.column("at.calc-research_columns.dipole_60s").to_pylist()}
    words, held, stretches, first_read = {1: "on this side", -1: "on the other side", 0: "at zero or empty"}, 0, 0, 0
    for n, r in enumerate(made["lines"]):
        sd = SIGN[r["direction"]]
        for line in ST.LINES:
            d = p[line]
            own = r["line"] == line
            i = _read_at(p, line, r)
            if own:
                assert d["moments"][i] == r["began_received_ns"] and d["sign"][i] == sd and (i == 0 or d["sign"][i - 1] != sd)
            if i < 0:
                assert r[f"{line}_value_at"] is None and r[f"{line}_stands"] is None
                continue
            assert same(r[f"{line}_value_at"], d["values"][i]) and r[f"{line}_stands"] == words[d["sign"][i] * sd]
            if r["began_by"] == "a trade":                      # a stored file the program does not read for this
                assert same(r[f"{line}_value_at"], per_tick[line][n]), (line, n)
                held += 1
            stay = i
            while stay > 0 and d["sign"][stay - 1] == d["sign"][i]:
                stay -= 1
            assert r[f"{line}_stood_so_since_received_ns"] == d["moments"][stay]
            assert same(r[f"{line}_seconds_stood_so"], (r["began_received_ns"] - d["moments"][stay]) / NS)
            last = i - 1 if own else i
            if last < 0 or d["sign"][last] == sd:
                assert r[f"{line}_off_this_side_since_received_ns"] is None and r[f"{line}_seconds_off_this_side"] is None
                assert r[f"{line}_off_since_the_days_first_read"] is None
                assert not any(k.startswith(f"over.off{line[4:]}.") and v is not None for k, v in r.items())
                continue
            since, far = last, None
            while since > 0 and d["sign"][since - 1] != sd:
                since -= 1
            for x in range(since, last + 1):
                if d["sign"][x] == -sd and (far is None or abs(d["values"][x]) > abs(d["values"][far])):
                    far = x
            assert r[f"{line}_off_this_side_since_received_ns"] == d["moments"][since]
            assert same(r[f"{line}_seconds_off_this_side"], (r["began_received_ns"] - d["moments"][since]) / NS)
            assert r[f"{line}_off_since_the_days_first_read"] == (since == 0)
            first_read += since == 0
            assert same(r[f"{line}_most_one_sided_off_this_side"], None if far is None else d["values"][far])
            if r["print_position_on_tape"] is None:
                continue
            k = p["place"][r["print_position_on_tape"]]         # what was traded since the line left this side, by a plain sum
            w = d["made_by"][since] if d["made_by"][since] is not None else d["print_at_read"][since] + 1
            got, prints, low, high = {"buy": 0, "sell": 0, None: 0}, {"buy": 0, "sell": 0, None: 0}, None, None
            for x in range(w, k + 1):
                got[p["side"][x]] += p["size"][x]
                prints[p["side"][x]] += 1
                here = sd * p["steps"][x]
                low, high = here if low is None else min(low, here), here if high is None else max(high, here)
            stretch = f"over.off{line[4:]}."
            assert (r[stretch + "bought"], r[stretch + "sold"], r[stretch + "no_side"]) == (got["buy"], got["sell"], got[None]), (n, line)
            assert (r[stretch + "prints_bought"], r[stretch + "prints_sold"], r[stretch + "prints_no_side"]) == (prints["buy"], prints["sell"], prints[None])
            assert same(r[stretch + "steps_moved"], None if w < 1 else sd * (p["steps"][k] - p["steps"][w - 1]))
            assert same(r[stretch + "steps_above_the_low_inside"], None if low is None else sd * p["steps"][k] - low)
            assert same(r[stretch + "steps_below_the_high_inside"], None if high is None else high - sd * p["steps"][k])
            assert same(r[stretch + "seconds"], (r["began_received_ns"] - d["moments"][since]) / NS)
            st = made["stored"]                                 # the book over the stretch: from the row before the stretch's first tick
            row0 = (st["where"][p["position"][d["made_by"][since]]] - 1 if d["made_by"][since] is not None
                    else bisect.bisect_right(st["received"], d["moments"][since]) - 1)
            book_over(made, r, "off" + line[4:], row0)
            stretches += 1
    assert held > 10000 and stretches > 10000 and first_read >= 1


@there
def test_what_was_traded_and_done_to_the_book_over_the_two_spans_by_a_plain_sum_and_the_stored_20_second_sizes(made):
    import pyarrow.parquet as pq
    p, g, t = made["plain"], made["gate"], made["table"]
    flow = {name: t.column(f"at.calc-flow_peak.flow_{name}_20s").to_pylist() for name in SC.TAPE_SIDES}
    word = {"bought": "buy", "sold": "sell", "no_side": None}
    held = empty = 0
    for n, r in enumerate(made["lines"]):
        if r["print_position_on_tape"] is None:
            continue
        sd, k = SIGN[r["direction"]], p["place"][r["print_position_on_tape"]]
        for span, seconds in SC.SPANS.items():
            edge = r["began_received_ns"] - seconds * NS
            got, prints, x, low, high = {"buy": 0, "sell": 0, None: 0}, {"buy": 0, "sell": 0, None: 0}, k, None, None
            while x >= 0 and p["time"][x] > edge:
                got[p["side"][x]] += p["size"][x]
                prints[p["side"][x]] += 1
                here = sd * p["steps"][x]
                low, high = here if low is None else min(low, here), here if high is None else max(high, here)
                x -= 1
            o = f"over.{span}."
            for name in SC.TAPE_SIDES:
                assert r[o + name] == got[word[name]] and r[o + "prints_" + name] == prints[word[name]], (n, span, name)
            assert same(r[o + "steps_moved"], None if x < 0 else sd * p["steps"][k] - sd * p["steps"][x])
            assert same(r[o + "steps_above_the_low_inside"], None if low is None else sd * p["steps"][k] - low)
            assert same(r[o + "steps_below_the_high_inside"], None if high is None else high - sd * p["steps"][k])
            assert r[o + "seconds"] == float(seconds)
            empty += book_over(made, r, span, bisect.bisect_right(made["stored"]["received"], edge) - 1)
        if r["began_by"] == "a trade":                           # a stored file the program does not read for this
            for name in SC.TAPE_SIDES:
                assert r["over.20s." + name] == flow[name][n], (n, name)
            held += 1
    assert held > 10000 and 0 < empty < 400                     # the trade day's first seconds only


@there
def test_every_column_says_when_it_is_known_and_only_what_came_is_afterwards(made):
    receipt, t = made["receipt"], made["table"]
    columns = receipt["columns"]
    assert [c["name"] for c in columns] == [c for c in t.column_names if not c.startswith("at.")]
    assert {c["known"] for c in columns} == {SC.AT_THE_TICK, SC.AFTERWARDS}
    assert [c["name"] for c in columns if c["known"] == SC.AFTERWARDS] == [name for name, _, _ in SC.CAME]
    assert all(c["what"] for c in columns)
    files = receipt["files"][f"research-swing-candidates-{DAY}.parquet"]
    assert files["lines"] == t.num_rows == len(made["lines"]) and files["columns"] == t.num_columns
    counted = sum(cell["candidates"] for cell in receipt["how_far_they_went"].values())
    assert counted == t.num_rows
    for name, cell in receipt["how_far_they_went"].items():
        kind, line, way = name.split(" | ")
        mine = [r for r in made["lines"] if r["candidate"] == kind and (r["line"] or "-") == line and r["direction"] == way]
        assert cell["candidates"] == len(mine) and cell["low_broken"] == sum(bool(r["low_broken"]) for r in mine)
        assert cell["steps_still_to_go"]["0"] == sum(r["steps_still_to_go"] == 0 for r in mine)
        assert sum(cell["steps_still_to_go"].values()) == sum(r["steps_still_to_go"] is not None for r in mine)
    text = json.dumps(receipt).lower()
    assert "right or wrong" in text and not any(w in text for w in ("winner", "loser", "correct", "failed"))
