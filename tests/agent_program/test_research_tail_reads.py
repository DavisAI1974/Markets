"""Checks of tools/decider/research_tail_reads.py (ROOT_GAMEPLAN_DECISIONS.md lines 10963-10972 and 10984-10993) on the REAL stored arcs tables and
pieces of trade days 2023-10-02, 2023-10-03 and 2023-10-17 (/home/user/out/rows/<day>/afterwards/). Figures copied from the record."""
import csv
import os
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_tail_reads as trd

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "combine").exists() for d in DAYS),
                                reason="the stored arcs tables and pieces of the three trade days are not on this machine")

# record, lines 10966-10967: "in 22 and 23 of the 25 longest lead-ins (downs, ups; 2023-10-02), 20 and 21 (2023-10-03), 20 and 19 (2023-10-17), against 2 and 4,
# 3 and 6, 10 and 10 of the 25 shortest lead-ins; in 25 and 25, 24 and 23, 25 and 24 of the longest trades ended by the other side, against 6 and 5, 6 and 10, 6 and 4"
RECORD_A = {"20231002": {("lead-in", "long"): (22, 23), ("lead-in", "short"): (2, 4), ("other-side", "long"): (25, 25), ("other-side", "short"): (6, 5)},
            "20231003": {("lead-in", "long"): (20, 21), ("lead-in", "short"): (3, 6), ("other-side", "long"): (24, 23), ("other-side", "short"): (6, 10)},
            "20231017": {("lead-in", "long"): (20, 19), ("lead-in", "short"): (10, 10), ("other-side", "long"): (25, 24), ("other-side", "short"): (6, 4)}}
# record, lines 10987-10990: inside the same hump / in a later hump, shortest then longest third, ups then downs, per trade day
RECORD_B = {"20231002": {("up", "shortest"): (204, 80), ("up", "longest"): (12, 272), ("down", "shortest"): (189, 104), ("down", "longest"): (16, 277)},
            "20231003": {("up", "shortest"): (201, 101), ("up", "longest"): (25, 277), ("down", "shortest"): (207, 101), ("down", "longest"): (22, 286)},
            "20231017": {("up", "shortest"): (189, 78), ("up", "longest"): (19, 248), ("down", "shortest"): (187, 83), ("down", "longest"): (17, 253)}}


@pytest.fixture(scope="module")
def made():
    return {d: (trd.tail_lines(ROWS / d), trd.hump_lines(ROWS / d)) for d in DAYS}


@pytest.mark.parametrize("day", DAYS)
def test_the_tail_movement_on_the_pictured_extremes_comes_out_as_the_recorded_figures(made, day):
    lines = [x for x in made[day][0] if x["part"] == "the pictured extremes"]
    for (kind, g), (down, up) in RECORD_A[day].items():
        got = {x["direction"]: x for x in lines if x["kind_of_ending"] == kind and x["group"] == g}
        assert (got["down"]["move_1_or_more"], got["up"]["move_1_or_more"]) == (down, up), (day, kind, g)
        assert got["down"]["trades"] == got["up"]["trades"] == 25
    for x in lines:                                     # the trades ended by the wait: "15 to 21 of their shortest 22 to 25 also move 1.0 or more"
        if x["kind_of_ending"] == "wait-out" and x["group"] == "short":
            assert 22 <= x["trades"] <= 25 and 15 <= x["move_1_or_more"] <= 21, x


@pytest.mark.parametrize("day", DAYS)
def test_every_trade_is_in_one_third_by_each_length_and_the_tail_move_equals_a_plain_read(made, day):
    arcs = pq.read_table(ROWS / day / "afterwards" / "exhaustion-shapes" / f"research-exhaustion-arcs-{day}.parquet",
                         columns=["direction", "hump_frame_flow", "hump_frame_start_read_index"]).to_pylist()
    every = [x for x in made[day][0] if x["part"] == "every trade"]
    for m in ("ticks", "tape trades", "seconds"):
        for d in ("up", "down"):
            mine = [x for x in every if x["length_measure"] == m and x["direction"] == d]
            assert sum(x["trades"] for x in mine) == sum(a["direction"] == d for a in arcs)           # none dropped
            assert all(x["move_1_or_more"] + x["move_less_than_1"] + x["no_read_in_the_tail"] == x["trades"] for x in mine)
    plain = [0, 0, 0]
    for a in arcs:
        reads = [v for v in a["hump_frame_flow"][a["hump_frame_start_read_index"]:] if v is not None]
        if reads:
            plain[0 if max(reads) - min(reads) >= 1.0 else 1] += 1
        else:
            plain[2] += 1
    for i, k in enumerate(("move_1_or_more", "move_less_than_1", "no_read_in_the_tail")):
        assert sum(x[k] for x in every if x["length_measure"] == "seconds") == plain[i]


@pytest.mark.parametrize("day", DAYS)
def test_the_hump_a_trade_ends_in_comes_out_as_the_recorded_figures_by_seconds_and_every_trade_is_counted_by_each_length(made, day):
    lines = made[day][1]
    for (d, t), (same, later) in RECORD_B[day].items():
        x = next(x for x in lines if x["length_measure"] == "seconds" and x["direction"] == d and x["third"] == t)
        assert (x["ends_inside_the_same_hump"], x["ends_in_a_later_hump"]) == (same, later), (day, d, t)
    arcs = pq.read_table(ROWS / day / "afterwards" / "exhaustion-shapes" / f"research-exhaustion-arcs-{day}.parquet", columns=["direction"]).column(0).to_pylist()
    for m in ("ticks", "tape trades", "seconds"):
        for d in ("up", "down"):
            assert sum(x["trades"] for x in lines if x["length_measure"] == m and x["direction"] == d and x["third"] != "in no third") + \
                next(x["trades"] for x in lines if x["length_measure"] == m and x["direction"] == d and x["third"] == "in no third") == arcs.count(d)


def test_the_output_goes_to_a_folder_and_one_inside_the_daily_files_is_refused(tmp_path):
    made_ = trd.run(ROWS / "20231002", tmp_path / "o")
    assert all(n > 0 for n in made_.values()) and len(made_) == 2
    rows = list(csv.DictReader(open(tmp_path / "o" / "research-tail-moves-20231002.csv")))
    assert {r["part"] for r in rows} == {"the pictured extremes", "every trade"}
    with pytest.raises(checks.CheckFailed):
        trd.run(ROWS / "20231002", ROWS / "20231002" / "afterwards" / "x")
