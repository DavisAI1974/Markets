"""The check of `root.swing_rides` (the bigger swings, step 4: the ride). Made on the REAL stored tape of a research
trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The table the program WRITES is read back and counted again BY A SECOND METHOD: a plain walk print by print along every
ride (no running maximum on arrays, no stack). The dip that followed each print is held against step 1's OWN swing list
(`root.price_swings`, a program this one does not use for it): the dip from a high is the swing the other way that came
out of that high. Trade day 2023-10-18 is refused before anything is read.
"""
import json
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


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("rides")
    receipt = SR.run(DAY, ROWS, out)
    table = pq.read_table(out / f"research-swing-rides-{DAY}.parquet")
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "price"]).to_pydict()
    plain = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], price=kept["price"],
                 steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]])
    plain["place"] = {pos: i for i, pos in enumerate(plain["position"])}
    s = LR.stored(ROWS, DAY)
    swings = PS.swings(DAY, s["position"], s["time"], s["price"])
    return dict(receipt=receipt, table=table, columns=table.to_pydict(), plain=plain, swings=swings)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SR.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_every_line_of_every_ride_by_a_plain_walk_along_the_tape(made):
    p, c = made["plain"], made["columns"]
    n, peaks = 0, 0
    for w in made["swings"]:
        sd = SIGN[w["direction"]]
        o, top = p["place"][w["origin_last_position_on_tape"]], p["place"][w["furthest_position_on_tape"]]
        low = sd * p["steps"][o]
        high, high_at, new_highs, deepest, lines = low, o, 0, 0, 0
        for k in range(o + 1, top + 1):
            here, before = sd * p["steps"][k], sd * p["steps"][k - 1]
            is_new = here > high
            if here > before:                               # a first print at a higher price than the print before: a line
                assert c["swing"][n] == w["swing"] and c["direction"][n] == w["direction"], (n, w["swing"])
                assert c["print_position_on_tape"][n] == p["position"][k] and c["received_ns"][n] == p["time"][k]
                assert c["price"][n] == p["price"][k] and c["step_3_direction"][n] == ("down" if sd == 1 else "up")
                assert c["swing_touch"][n] == w["touch"] and c["swing_steps"][n] == w["steps"] and c["trade_day"][n] == DAY
                assert c["low_price"][n] == p["price"][o] == w["origin_price"] and c["low_last_position_on_tape"][n] == p["position"][o]
                assert c["steps_up_so_far"][n] == here - low and c["tape_trades_riding"][n] == k - o
                assert c["seconds_riding"][n] == (p["time"][k] - p["time"][o]) / NS
                assert c["new_high_of_the_ride"][n] == is_new
                assert c["steps_below_the_high_so_far"][n] == (0 if is_new else high - here)
                assert c["seconds_since_the_high_so_far"][n] == (0.0 if is_new else (p["time"][k] - p["time"][high_at]) / NS)
                assert c["new_highs_before"][n] == new_highs and c["deepest_dip_so_far"][n] == deepest
                assert c["the_peak"][n] == (k == top) and c["steps_still_to_come"][n] == sd * p["steps"][top] - here >= 0
                assert c["seconds_to_the_peak"][n] == (p["time"][top] - p["time"][k]) / NS
                assert c["dip_went_below_the_low"][n] == (c["dip_that_followed"][n] > here - low)
                n, lines = n + 1, lines + 1
            if is_new:
                high, high_at, new_highs = here, k, new_highs + 1
            deepest = max(deepest, high - here)
        assert lines >= 1 and c["the_peak"][n - 1] and c["steps_up_so_far"][n - 1] == w["steps"]      # the peak is the ride's last line
        assert c["price"][n - 1] == w["furthest_price"] and c["new_high_of_the_ride"][n - 1]
        peaks += 1
    assert n == made["table"].num_rows > 10000 and peaks == len(made["swings"]) == sum(c["the_peak"])


@there
def test_the_dip_that_followed_each_print_is_step_1s_own_swing_the_other_way(made):
    p, c = made["plain"], made["columns"]
    by_first = {(w["direction"], w["origin_first_position_on_tape"]): w for w in made["swings"]}
    with_a_dip = no_dip = 0
    for n in range(made["table"].num_rows):
        w = by_first.get((c["step_3_direction"][n], c["print_position_on_tape"][n]))
        if w is None:                                       # no swing the other way came out of this print: the next change was higher
            k, sd = p["place"][c["print_position_on_tape"][n]], SIGN[c["direction"][n]]
            j = k + 1
            while j < len(p["steps"]) and p["steps"][j] == p["steps"][k]:
                j += 1
            assert c["dip_that_followed"][n] == 0
            if j == len(p["steps"]):                        # the price never changed again before the trade day ended
                assert not c["printed_above_again"][n] and c["seconds_to_above_again"][n] is None
                continue
            assert sd * p["steps"][j] > sd * p["steps"][k] and c["printed_above_again"][n]
            assert c["seconds_to_above_again"][n] == (p["time"][j] - p["time"][k]) / NS
            no_dip += 1
            continue
        assert c["dip_that_followed"][n] == w["steps"] >= 1 and c["printed_above_again"][n] == w["broken"]
        if w["broken"]:
            assert abs(c["seconds_to_above_again"][n] - (w["break_received_ns"] - c["received_ns"][n]) / NS) < 1e-9
        else:
            assert c["seconds_to_above_again"][n] is None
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
            assert c["steps_still_to_come"][n] == 0 and c["seconds_to_the_peak"][n] == 0.0
            assert c["dip_went_below_the_low"][n] == w["broken"]
            seen += w["broken"]
        else:
            assert not c["dip_went_below_the_low"][n]      # a print the ride went on from never came back through the low first
            assert c["steps_still_to_come"][n] >= 0
    assert seen > 1000


@there
def test_every_column_says_when_it_is_known_and_the_counts_are_the_tables_own(made):
    receipt, t, c = made["receipt"], made["table"], made["columns"]
    assert [x["name"] for x in receipt["columns"]] == t.column_names == SR.NAMES
    assert {x["known"] for x in receipt["columns"]} == {SR.RIDING, SR.AFTERWARDS}
    afterwards = {"swing", "swing_touch", "swing_steps", "the_peak", "steps_still_to_come", "seconds_to_the_peak", "dip_that_followed",
                  "printed_above_again", "seconds_to_above_again", "dip_went_below_the_low"}
    assert {x["name"] for x in receipt["columns"] if x["known"] == SR.AFTERWARDS} == afterwards
    assert receipt["files"][f"research-swing-rides-{DAY}.parquet"]["lines"] == t.num_rows and receipt["swings"] == len(made["swings"])
    counted = receipt["counts"]
    assert sum(cell["lines"] for cell in counted.values()) == t.num_rows
    assert sum(cell["peaks"] for cell in counted.values()) == sum(cell["rides"] for cell in counted.values()) == len(made["swings"])
    assert sum(cell["new_highs_not_the_peak"] for cell in counted.values()) == sum(
        1 for n in range(t.num_rows) if c["new_high_of_the_ride"][n] and not c["the_peak"][n])
    text = json.dumps(receipt).lower()
    assert "right or wrong" in text and not any(word in text for word in ("winner", "loser", "correct", "failed"))
