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


KINDS = {"the next turn was filled: that fill ended this trade and started the next": "lead-in",
         "the next turn was not filled; a trade on the other side came within the 30-second wait": "other-side",
         "the next turn was not filled and the wait ran out: 30 seconds after the turn, at no tick": "wait-out"}


def test_every_trade_has_its_kind_of_ending_and_the_twelve_groups_are_the_sort_inside_each_kind_and_direction(made, stored):
    ended_word = {t["trade"]: t["ended"] for t in pq.read_table(TICK / ("crypto-ng-tick-program-trades-%s.parquet" % DAY),
                                                                 columns=["trade", "ended"]).to_pylist()}
    assert all(r["kind_of_ending"] == KINDS[ended_word[r["trade"]]] for r in made["table"])
    assert "group" in made["table"][0]                      # the old group column is kept
    for kind in KINDS.values():
        for direction, side in (("up", "buy"), ("down", "sell")):
            mine = sorted((t for t in stored["trades"] if t["side"] == side and KINDS[ended_word[t["trade"]]] == kind),
                          key=lambda t: (t["length_seconds"], t["trade"]))
            if len(mine) >= 2 * EXTREMES:
                low, high = mine[EXTREMES - 1]["length_seconds"], mine[-EXTREMES]["length_seconds"]
                short = {t["trade"] for t in mine if t["length_seconds"] <= low}
                long = {t["trade"] for t in mine if t["length_seconds"] >= high}
            else:                                           # fewer than 2N: half to each
                short, long = {t["trade"] for t in mine[:len(mine) // 2]}, {t["trade"] for t in mine[len(mine) // 2:]}
            assert {r["trade"] for r in made["table"] if r["group_by_ending"] == "%s-%s-short" % (kind, direction)} == short
            assert {r["trade"] for r in made["table"] if r["group_by_ending"] == "%s-%s-long" % (kind, direction)} == long
            assert [r["place_by_length_in_kind_direction"] for r in made["table"] if r["kind_of_ending"] == kind and r["direction"] == direction
                    ] and sorted(r["place_by_length_in_kind_direction"] for r in made["table"]
                                 if r["kind_of_ending"] == kind and r["direction"] == direction) == list(range(1, len(mine) + 1))
    assert "setting of the stored program" in made["receipt"]["the_30_seconds"]


def test_a_picture_file_exists_for_each_trade_of_the_twelve_groups_and_for_no_other(made):
    grouped = [r for r in made["table"] if r["group_by_ending"]]
    want = sorted("exhaustion-shape-%s-%s-%04d-trade%05d.png" % (DAY, r["group_by_ending"], r["place_by_length_in_kind_direction"], r["trade"])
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


@pytest.fixture(scope="module")
def humps():
    return pq.read_table(TICK / ("crypto-ng-tick-humps-%s.parquet" % DAY),
                         columns=["hump", "side", "began_received_ns", "ended_received_ns"]).to_pylist()


def _plain_frame(humps, onset, end, last_tick):
    """A plain second reading of the rule: the hump before the hump under way at the start, to the later of the trade's end and
    the end of the hump under way at the end."""
    def under(t):
        for i, h in enumerate(humps):
            if h["began_received_ns"] <= t and (h["ended_received_ns"] is None or t < h["ended_received_ns"]):
                return i
        return None
    i = under(onset)
    if i is None:
        before = [k for k, h in enumerate(humps) if h["ended_received_ns"] is not None and h["ended_received_ns"] <= onset]
        i0 = before[-1] if before else None
    else:
        i0 = i - 1 if i > 0 else i
    first = min(humps[i0]["began_received_ns"], onset) if i0 is not None else onset
    j = under(end)
    last = end if j is None else max(end, humps[j]["ended_received_ns"] if humps[j]["ended_received_ns"] is not None else last_tick)
    return first, last


def test_a_trades_hump_frame_arc_equals_a_plain_second_read_between_the_two_frame_moments(made, stored, humps):
    last_tick = max(x["moment_received_ns"] for x in stored["line"])
    for row in [made["table"][0], made["table"][23], made["table"][100], made["table"][1000], made["table"][-1]]:
        end = row["end_received_ns"] if row["end_received_ns"] is not None else last_tick
        first, last = _plain_frame(humps, row["onset_received_ns"], end, last_tick)
        assert (row["hump_frame_first_ns"], row["hump_frame_last_ns"]) == (first, last), row["trade"]
        want = [(x["moment_received_ns"], x["flow"], x["bought"], x["sold"]) for x in stored["line"] if first <= x["moment_received_ns"] <= last]
        got = list(zip(row["hump_frame_received_ns"], row["hump_frame_flow"], row["hump_frame_bought"], row["hump_frame_sold"]))
        assert got == want, row["trade"]
        assert row["hump_frame_received_ns"][row["hump_frame_end_read_index"]] <= end
        assert not [ns for ns in row["hump_frame_received_ns"][:row["hump_frame_start_read_index"] or 0] if ns > row["onset_received_ns"]]
        assert row["hump_frame_humps"] and not [n for n in row["hump_frame_humps"] if n < 0]


def test_the_old_arc_columns_are_kept_and_the_new_frame_sits_beside_them(made):
    row = made["table"][0]
    for k in ("arc_first_ns", "arc_last_ns", "arc_received_ns", "arc_seconds_from_start", "arc_flow", "arc_bought", "arc_sold",
              "arc_start_read_index", "arc_furthest_index", "arc_furthest_in_the_run_index"):
        assert k in row
    assert made["receipt"]["trades_with_no_hump_before"] >= 0


def test_every_pictures_end_mark_and_star_lie_inside_its_frame(made):
    pics = [f for f in made["receipt"]["files"] if f["path"].endswith(".png")]
    assert pics
    for f in pics:
        lo, hi = f["x_limits_seconds"]
        assert lo <= 0 <= hi and lo <= f["end_mark_seconds"] <= hi, f["path"]
        assert f["star_seconds"] is None or lo <= f["star_seconds"] <= hi
        assert f["frame_first_ns"] < f["frame_last_ns"]


def test_the_drawn_curve_passes_through_every_read_and_stays_between_each_pairs_two_values(made):
    """The curve's points come from the function that makes them, not from the picture."""
    rows = [made["table"][0], made["table"][21], made["table"][100], made["table"][1000]]
    rows += [r for r in made["table"] if None in r["hump_frame_flow"]][:3]
    assert any(None in r["hump_frame_flow"] for r in rows)
    for r in rows:
        ns, flow, onset = r["hump_frame_received_ns"], r["hump_frame_flow"], r["onset_received_ns"]
        pieces, gaps = ES.curve_pieces(ns, flow, onset)
        points = {(float(x), float(y)) for p in pieces for x, y in zip(p["xs"], p["ys"])}
        xs = [(n - onset) / 1e9 for n in ns]
        for x, v in zip(xs, flow):
            if v is not None:
                assert (x, v) in points, (r["trade"], x, v)                     # the curve stands at every read, at its own moment and value
        for p in pieces:
            for a, b, ya, yb in p["segments"]:
                seg = p["ys"][a:b + 1]
                assert seg.min() >= min(ya, yb) - 1e-12 and seg.max() <= max(ya, yb) + 1e-12, r["trade"]
            assert np.all(np.diff(p["xs"]) >= 0)
        for x, v in zip(xs, flow):                                              # no curve is drawn across a stretch with no value
            if v is None:
                assert not [p for p in pieces if p["xs"].min() < x < p["xs"].max()], (r["trade"], x)
                assert [g for g in gaps if g[0] <= x <= g[1]]
