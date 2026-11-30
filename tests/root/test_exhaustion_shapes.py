"""Checks of root/exhaustion_shapes.py on the REAL stored tables of trade day 2023-10-02 (no made-up data): the stored
exhaustion line, the stored trades of the program and the stored tape trades, in /home/user/out/rows/20231002/crypto-ng-tick.
A check is skipped, with its reason, where they are not on the machine.
"""
import json
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from root import exhaustion_shapes as ES

DAY = "20231002"
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
EXTREMES = 2
pytestmark = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("shapes") / "out"
    receipt = ES.run(DAY, ROWS, out, extremes=EXTREMES)
    table = pq.read_table(out / ("research-exhaustion-arcs-%s.parquet" % DAY)).to_pylist()
    return dict(out=out, receipt=receipt, table=table)


@pytest.fixture(scope="module")
def stored():
    trades = pq.read_table(TICK / ("crypto-ng-tick-program-trades-%s.parquet" % DAY),
                           columns=["trade", "side", "onset_received_ns", "end_received_ns", "length_seconds"]).to_pylist()
    line = pq.read_table(TICK / ("crypto-ng-tick-line-20s-%s.parquet" % DAY),
                         columns=["moment_received_ns", "flow", "bought", "sold"]).to_pylist()
    return dict(trades=trades, line=line)


def test_every_stored_trade_has_exactly_one_row_and_none_of_the_programs_results_is_read(made, stored):
    numbers = [r["trade"] for r in made["table"]]
    assert numbers == [t["trade"] for t in stored["trades"]] and len(set(numbers)) == len(numbers)
    assert not [k for k in made["table"][0] if "bps" in k or "net" in k or "gross" in k or k.startswith("program_")]
    assert {r["direction"] for r in made["table"]} == {"up", "down"}
    assert all((r["direction"] == "up") == (r["side"] == "buy") for r in made["table"])


def test_a_trades_arc_equals_a_plain_second_read_of_the_line_between_the_same_two_moments(made, stored):
    open_ones = [r for r in made["table"] if r["open_at_the_last_tick"]]
    for row in [made["table"][0], made["table"][100], made["table"][1000]] + open_ones:
        end = row["arc_last_ns"]
        want = [(x["moment_received_ns"], x["flow"], x["bought"], x["sold"]) for x in stored["line"]
                if row["arc_first_ns"] <= x["moment_received_ns"] <= end]
        got = list(zip(row["arc_received_ns"], row["arc_flow"], row["arc_bought"], row["arc_sold"]))
        assert got == want, row["trade"]
        assert row["arc_seconds_from_start"] == [(ns - row["onset_received_ns"]) / 1e9 for ns in row["arc_received_ns"]]


def test_the_arc_holds_no_read_after_the_trades_end_and_the_frame_is_the_renders(made, stored):
    from root import trade_renders as TR
    for row in made["table"]:
        end = row["end_received_ns"] if row["end_received_ns"] is not None else row["arc_last_ns"]
        assert not [ns for ns in row["arc_received_ns"] if ns > end], row["trade"]
        assert row["arc_first_ns"] <= row["onset_received_ns"]
    assert [r["arc_first_ns"] for r in made["table"][:50]] == ES.frame_starts(ROWS, DAY)[:50]


def test_the_four_groups_hold_the_trades_a_plain_sort_gives(made, stored):
    ended = [t for t in stored["trades"] if t["length_seconds"] is not None and t["end_received_ns"] is not None]
    for direction, side in (("up", "buy"), ("down", "sell")):
        lengths = sorted(t["length_seconds"] for t in ended if t["side"] == side)
        low, high = lengths[EXTREMES - 1], lengths[-EXTREMES]
        want_short = {t["trade"] for t in ended if t["side"] == side and t["length_seconds"] <= low}
        want_long = {t["trade"] for t in ended if t["side"] == side and t["length_seconds"] >= high}
        assert {r["trade"] for r in made["table"] if r["group"] == direction + "-short"} == want_short
        assert {r["trade"] for r in made["table"] if r["group"] == direction + "-long"} == want_long
        assert len(want_short) >= EXTREMES and len(want_long) >= EXTREMES
    assert made["receipt"]["extremes_asked"] == EXTREMES


def test_a_picture_file_exists_for_each_grouped_trade_and_for_no_other(made):
    grouped = [r for r in made["table"] if r["group"]]
    want = sorted("exhaustion-shape-%s-%s-%04d-trade%05d.png" % (DAY, r["group"], r["place_by_length_in_direction"], r["trade"])
                  for r in grouped)
    have = sorted(p.name for p in made["out"].glob("*.png"))
    assert have == want and want
    rc = made["receipt"]
    assert rc["pictures_asked"] == rc["pictures_drawn"] == len(want)
    by = {f["path"]: f for f in rc["files"]}
    for n in want:
        assert by[n]["bytes"] == (made["out"] / n).stat().st_size and len(by[n]["sha256"]) == 64
        assert by[n]["to_be_placed"] == "afterwards/exhaustion-shapes/"
    assert by["research-exhaustion-arcs-%s.parquet" % DAY]["rows"] == len(made["table"])


def test_an_out_inside_the_rows_is_refused_and_nothing_is_written_there(tmp_path):
    before = sorted(str(p) for p in ROWS.rglob("*"))
    with pytest.raises(checks.CheckFailed):
        ES.run(DAY, ROWS, ROWS / "inside", extremes=EXTREMES)
    assert sorted(str(p) for p in ROWS.rglob("*")) == before
