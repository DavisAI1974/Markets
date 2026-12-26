"""The check of `root.swing_rides` (the bigger swings, step 4: the ride). Made on the REAL stored tape of a research
trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The table the program WRITES is read back and counted again BY A SECOND METHOD: a plain walk print by print along every
swing's life (no running maximum on arrays, no stack), and for what followed each print a plain walk forward from it.
The dip that followed each higher print is held as well against step 1's OWN swing list (`root.price_swings`, which
this program does not use for it): the dip from a high is the swing the other way that came out of that high. Trade day
2023-10-18 is refused before anything is read.
"""
import json
import math
import os
from pathlib import Path

import pytest

from root import leg_renders as LR
from root import price_swings as PS
from root import swing_rides as SR

DAY = os.environ.get("RESEARCH_DAY", "20231002")
PS.refuse_the_test_day(PS.parse_trade_day(DAY))        # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
there = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}


def empty(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("rides")
    receipt = SR.run(DAY, ROWS, out)
    table = pq.read_table(out / f"research-swing-rides-{DAY}.parquet")
    columns = {name: table.column(name).to_numpy(zero_copy_only=False) for name in table.column_names}      # an empty cell reads as not-a-number
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "price"]).to_pydict()
    plain = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], price=kept["price"],
                 steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]])
    plain["place"] = {pos: i for i, pos in enumerate(plain["position"])}
    s = LR.stored(ROWS, DAY)
    swings = PS.swings(DAY, s["position"], s["time"], s["price"])
    return dict(receipt=receipt, table=table, columns=columns, plain=plain, swings=swings)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SR.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_every_line_of_every_swings_life_by_a_plain_walk_along_the_tape(made):
    p, c = made["plain"], made["columns"]
    total, n, peaks, after, lower_inside = len(p["steps"]), 0, 0, 0, 0
    for w in made["swings"]:
        sd = SIGN[w["direction"]]
        o, top = p["place"][w["origin_last_position_on_tape"]], p["place"][w["furthest_position_on_tape"]]
        end = p["place"][w["break_position_on_tape"]] if w["broken"] else total
        low, peak = sd * p["steps"][o], sd * p["steps"][top]
        assert not w["broken"] or sd * p["steps"][end] < low               # the life ends at the first print beyond the low
        high, high_at, new_highs, deepest, peak_lines = low, o, 0, 0, 0
        for k in range(o + 1, end):
            here, before = sd * p["steps"][k], sd * p["steps"][k - 1]
            assert low <= here <= peak
            is_new = here > high
            if here != before:                              # a print whose price differs from the print before: a line
                assert c["swing"][n] == w["swing"] and c["direction"][n] == w["direction"], (n, w["swing"])
                assert c["print_position_on_tape"][n] == p["position"][k] and c["received_ns"][n] == p["time"][k]
                assert c["price"][n] == p["price"][k] and c["print_is"][n] == ("higher" if here > before else "lower")
                assert c["step_3_direction"][n] == ("down" if p["steps"][k] > p["steps"][k - 1] else "up")      # step 3's own rule, unmirrored
                assert c["swing_touch"][n] == w["touch"] and c["swing_steps"][n] == w["steps"] and c["trade_day"][n] == DAY
                assert c["low_price"][n] == p["price"][o] == w["origin_price"] and c["low_last_position_on_tape"][n] == p["position"][o]
                assert c["steps_up_so_far"][n] == here - low and c["tape_trades_riding"][n] == k - o
                assert c["seconds_riding"][n] == (p["time"][k] - p["time"][o]) / NS
                assert c["new_high_of_the_ride"][n] == is_new
                assert c["steps_below_the_high_so_far"][n] == (0 if is_new else high - here)
                assert c["seconds_since_the_high_so_far"][n] == (0.0 if is_new else (p["time"][k] - p["time"][high_at]) / NS)
                assert c["new_highs_before"][n] == new_highs and c["deepest_dip_so_far"][n] == deepest
                assert c["the_peak"][n] == (k == top) and c["after_the_peak"][n] == (k > top)
                if k <= top:
                    assert c["steps_still_to_come"][n] == peak - here >= 0
                    assert c["seconds_to_the_peak"][n] == (p["time"][top] - p["time"][k]) / NS
                else:
                    assert empty(c["steps_still_to_come"][n]) and empty(c["seconds_to_the_peak"][n]) and not is_new
                if w["broken"]:
                    assert c["seconds_to_the_low_breaking"][n] == (p["time"][end] - p["time"][k]) / NS
                else:
                    assert empty(c["seconds_to_the_low_breaking"][n])
                assert c["dip_went_below_the_low"][n] == (c["dip_that_followed"][n] > here - low)
                peak_lines += k == top
                after += k > top
                lower_inside += here < before and k < top
                n += 1
            if is_new:
                high, high_at, new_highs = here, k, new_highs + 1
            deepest = max(deepest, high - here)
        assert peak_lines == 1 and high == peak == low + w["steps"]       # every swing has its peak, once
        peaks += 1
    assert n == made["table"].num_rows > 10000 and peaks == len(made["swings"]) == int(c["the_peak"].sum())
    assert after > 1000 and lower_inside > 1000


@there
def test_what_followed_each_print_by_a_plain_walk_forward_from_it(made):
    p, c = made["plain"], made["columns"]
    total, seen = len(p["steps"]), {}
    for n in range(made["table"].num_rows):
        sd, k = SIGN[c["direction"][n]], p["place"][c["print_position_on_tape"][n]]
        if (sd, k) not in seen:                             # one walk a print and a way: a print has a line in every swing it is inside
            here, lowest, j = sd * p["steps"][k], sd * p["steps"][k], k + 1
            while j < total and sd * p["steps"][j] <= here:
                lowest = min(lowest, sd * p["steps"][j])
                j += 1
            seen[(sd, k)] = (here - lowest, j < total, None if j == total else (p["time"][j] - p["time"][k]) / NS)
        dip, again, seconds = seen[(sd, k)]
        assert c["dip_that_followed"][n] == dip and c["printed_above_again"][n] == again, n
        assert empty(c["seconds_to_above_again"][n]) if seconds is None else c["seconds_to_above_again"][n] == seconds
    assert len(seen) > 10000


@there
def test_the_dip_that_followed_a_higher_print_is_step_1s_own_swing_the_other_way(made):
    p, c = made["plain"], made["columns"]
    by_first = {(w["direction"], w["origin_first_position_on_tape"]): w for w in made["swings"]}
    with_a_dip = no_dip = 0
    for n in range(made["table"].num_rows):
        if c["print_is"][n] != "higher":
            continue
        w = by_first.get((c["step_3_direction"][n], c["print_position_on_tape"][n]))
        if w is None:                                       # no swing the other way came out of this print: the next change was higher
            k, sd = p["place"][c["print_position_on_tape"][n]], SIGN[c["direction"][n]]
            j = k + 1
            while j < len(p["steps"]) and p["steps"][j] == p["steps"][k]:
                j += 1
            assert c["dip_that_followed"][n] == 0
            if j == len(p["steps"]):                        # the price never changed again before the trade day ended
                assert not c["printed_above_again"][n] and empty(c["seconds_to_above_again"][n])
                continue
            assert sd * p["steps"][j] > sd * p["steps"][k] and c["printed_above_again"][n]
            assert c["seconds_to_above_again"][n] == (p["time"][j] - p["time"][k]) / NS
            no_dip += 1
            continue
        assert c["dip_that_followed"][n] == w["steps"] >= 1 and c["printed_above_again"][n] == w["broken"]
        if w["broken"]:
            assert abs(c["seconds_to_above_again"][n] - (w["break_received_ns"] - c["received_ns"][n]) / NS) < 1e-9
        else:
            assert empty(c["seconds_to_above_again"][n])
        with_a_dip += 1
    assert with_a_dip > 1000 and no_dip > 1000


@there
def test_a_swing_whose_low_broke_ends_in_a_peak_whose_dip_went_below_the_low(made):
    c = made["columns"]
    by_swing = {(w["direction"], w["swing"]): w for w in made["swings"]}      # a swing's number is its own within its way
    assert len(by_swing) == len(made["swings"])
    seen = 0
    for n in range(made["table"].num_rows):
        if c["the_peak"][n]:
            w = by_swing[(c["direction"][n], c["swing"][n])]
            assert c["steps_still_to_come"][n] == 0 and c["seconds_to_the_peak"][n] == 0.0 and c["print_is"][n] == "higher"
            assert c["dip_went_below_the_low"][n] == w["broken"] and c["new_high_of_the_ride"][n]
            seen += w["broken"]
        elif not c["after_the_peak"][n]:
            assert not c["dip_went_below_the_low"][n]      # a print the ride went on from never came back through the low first
            assert c["steps_still_to_come"][n] >= (1 if c["new_high_of_the_ride"][n] else 0)
    assert seen > 1000


@there
def test_every_column_says_when_it_is_known_and_the_counts_are_the_tables_own(made):
    receipt, t, c = made["receipt"], made["table"], made["columns"]
    assert [x["name"] for x in receipt["columns"]] == t.column_names == SR.NAMES
    known = {x["name"]: x["known"] for x in receipt["columns"]}
    assert set(known.values()) == {SR.RIDING, *SR.AFTERWARDS}
    assert {name for name, when in known.items() if when == SR.WHEN_THE_SWING_IS_OVER} == {
        "swing", "swing_touch", "swing_steps", "the_peak", "after_the_peak", "steps_still_to_come", "seconds_to_the_peak", "seconds_to_the_low_breaking"}
    assert {name for name, when in known.items() if when == SR.WHEN_PRICE_PRINTS_ABOVE} == set(SR.THE_PRINTS_OWN) == set(
        receipt["whose_a_column_is"]["the_prints_own"])
    assert {name for name, when in known.items() if when == SR.WHICHEVER_FIRST} == {"dip_went_below_the_low"}
    assert set(SR.RIDING_COLUMNS) == {name for name, when in known.items() if when == SR.RIDING}
    assert "never at the low itself" in SR.RIDING and "decider" in receipt["not_known_at_the_tick"]
    assert receipt["files"][f"research-swing-rides-{DAY}.parquet"]["lines"] == t.num_rows and receipt["swings"] == len(made["swings"])
    counted, kinds = receipt["counts"], ("higher_prints_that_are_new_highs_and_not_the_peak", "higher_prints_not_a_new_high_before_the_peak",
                                         "peaks", "lower_prints_before_the_peak", "lower_prints_after_the_peak", "higher_prints_after_the_peak")
    assert sum(cell["lines"] for cell in counted.values()) == t.num_rows
    assert all(sum(cell[kind] for kind in kinds) == cell["lines"] for cell in counted.values())      # every line is one of the six
    assert sum(cell["peaks"] for cell in counted.values()) == sum(cell["swings"] for cell in counted.values()) == len(made["swings"])
    higher = c["print_is"] == "higher"
    size = {g: (lo, hi or 10 ** 9) for lo, hi, g in SR.GROUPS}
    for cell, counts in counted.items():                    # each cell's own figures, from the table
        way, group = cell.split(" | swing of ")
        lo, hi = size[group.removesuffix(" steps")]
        m = (c["direction"] == way) & (c["swing_steps"] >= lo) & (c["swing_steps"] <= hi)
        assert counts["lines"] == int(m.sum()) and counts["peaks"] == int((m & c["the_peak"]).sum()) == counts["swings"]
        assert counts["distinct_prints"] == len(set(c["print_position_on_tape"][m].tolist())) <= counts["lines"]
        assert counts["distinct_peak_prints"] == len(set(c["print_position_on_tape"][m & c["the_peak"]].tolist())) <= counts["peaks"]
        assert counts["lower_prints_before_the_peak"] == int((m & ~higher & ~c["after_the_peak"]).sum())
        assert counts["higher_prints_after_the_peak"] == int((m & higher & c["after_the_peak"]).sum())
        assert counts["higher_prints_not_a_new_high_before_the_peak"] == int((m & higher & ~c["new_high_of_the_ride"] & ~c["after_the_peak"]).sum())
        assert counts["lower_prints_after_the_peak"] == int((m & ~higher & c["after_the_peak"]).sum())
        assert counts["higher_prints_that_are_new_highs_and_not_the_peak"] == int((m & c["new_high_of_the_ride"] & ~c["the_peak"]).sum())
    assert sum(cell["lower_prints_after_the_peak"] for cell in counted.values()) == int((~higher & c["after_the_peak"]).sum())
    assert sum(cell["higher_prints_that_are_new_highs_and_not_the_peak"] for cell in counted.values()) == int(
        (c["new_high_of_the_ride"] & ~c["the_peak"]).sum())
    text = json.dumps(receipt).lower()
    assert "right or wrong" in text and "not of prints" in text and "of the same direction" in text and not any(word in text for word in ("winner", "loser", "correct", "failed"))


def in_order(direction, low, position):
    """The order of lines by their name: the swing's way, its low's last print, the line's print."""
    import numpy as np
    return np.lexsort((position, low, direction))


@there
def test_the_prints_own_columns_are_the_same_on_every_line_of_one_print(made):
    import numpy as np
    c = made["columns"]
    order = np.lexsort((c["print_position_on_tape"], c["direction"]))
    again = (c["direction"][order][1:] == c["direction"][order][:-1]) & (c["print_position_on_tape"][order][1:] == c["print_position_on_tape"][order][:-1])
    for name in SR.THE_PRINTS_OWN:
        v = c[name][order].astype(float)                    # an empty cell is not-a-number on both lines
        assert bool((((v[1:] == v[:-1]) | (np.isnan(v[1:]) & np.isnan(v[:-1])))[again]).all()), name
    assert int(again.sum()) > 10000                         # a print has a line in every swing it is inside


@there
def test_with_the_tape_cut_at_a_print_the_lines_and_what_the_rider_knows_are_the_same(made):
    """Neither THAT A LINE IS THERE nor any column marked as the rider's uses a later print: the program's own making, run on the tape
    cut at a print, gives for every print up to the cut the very lines of the whole table, column for column."""
    import numpy as np
    c, s = made["columns"], LR.stored(ROWS, DAY)
    total, names, held = len(s["position"]), SR.RIDING_COLUMNS, 0
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    changes = np.flatnonzero(np.r_[False, steps[1:] != steps[:-1]])      # EVERY CUT IS A PRINT AT A NEW PRICE: a line that used only the next
    cuts = sorted({int(changes[len(changes) * part // 40]) for part in range(1, 40)} | {int(changes[-1]), total - 1})      # print differs there
    assert len(cuts) >= 40
    for cut in cuts:
        short = {name: s[name][:cut + 1] for name in ("position", "time", "price")}
        lines = SR.rides(DAY, short, PS.swings(DAY, short["position"], short["time"], short["price"]))
        up_to = c["print_position_on_tape"] <= int(s["position"][cut])
        want = {name: c[name][up_to] for name in names}
        a = in_order(lines["direction"], lines["low_last_position_on_tape"], lines["print_position_on_tape"])
        b = in_order(want["direction"], want["low_last_position_on_tape"], want["print_position_on_tape"])
        assert len(a) == len(b), cut                        # the same lines, none more and none fewer
        for name in names:
            assert np.array_equal(np.asarray(lines[name])[a], want[name][b]), (cut, name)
        key = np.stack([want["low_last_position_on_tape"][b], want["print_position_on_tape"][b]])
        assert bool(((key[:, 1:] != key[:, :-1]).any(axis=0) | (want["direction"][b][1:] != want["direction"][b][:-1])).all())     # a name is one line
        held += len(b)
    assert held > 100000
