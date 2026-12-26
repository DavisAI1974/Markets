"""The check of `root.price_swings` (the bigger swings, steps 1 and 1b). Made on the REAL stored tape of a research
trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The list is counted again BY A SECOND METHOD: from every trade, straight along the tape, with no stays table and no
stack. Trade day 2023-10-18 is refused before anything is read.
"""
import os
from pathlib import Path

import numpy as np
import pytest

from root import leg_renders as LR
from root import price_swings as PS

DAY = os.environ.get("RESEARCH_DAY", "20231002")
PS.refuse_the_test_day(PS.parse_trade_day(DAY))        # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
there = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)


@pytest.fixture(scope="module")
def stored():
    s = LR.stored(ROWS, DAY)
    return s, PS.swings(DAY, s["position"], s["time"], s["price"])


def along_the_tape(steps, turn):
    """The second method: every trade after which price leaves in the swing's direction and before whose stay it stood
    beyond is an origin; walk on trade by trade until a print beyond the origin. (origin's last trade, the first trade at
    the furthest price, the breaking trade or None)."""
    q, n, out = turn * steps, len(steps), []
    for i in range(n - 1):
        if q[i + 1] <= q[i]:
            continue                                   # price does not leave upward after this trade
        back = i
        while back > 0 and q[back - 1] == q[i]:
            back -= 1
        if back > 0 and q[back - 1] < q[i]:
            continue                                   # it came up to this price: not a low
        top, top_at, broke = q[i], i, None
        for j in range(i + 1, n):
            if q[j] < q[i]:
                broke = j
                break
            if q[j] > top:
                top, top_at = q[j], j
        out.append((i, top_at, broke))
    return out


@there
def test_the_list_equals_a_count_made_again_along_the_tape(stored):
    s, rows = stored
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    for direction, turn in PS.WAYS.items():
        mine = [r for r in rows if r["direction"] == direction]
        again = along_the_tape(steps, turn)
        assert len(mine) == len(again) and len(mine) > 0
        for number, (r, (o, f, b)) in enumerate(zip(mine, again)):
            assert r["swing"] == number and r["trade_day"] == DAY
            assert r["left_position_on_tape"] == s["position"][o + 1] and r["left_received_ns"] == s["time"][o + 1]
            assert r["furthest_received_ns"] == s["time"][f]
            assert r["ticks_to_the_furthest"] == int(s["position"][f]) - int(s["position"][o])
            assert r["origin_last_position_on_tape"] == s["position"][o]
            assert r["origin_last_received_ns"] == s["time"][o] and r["origin_price"] == s["price"][o]
            assert r["furthest_position_on_tape"] == s["position"][f] and r["furthest_price"] == s["price"][f]
            assert r["steps"] == abs(int(steps[f] - steps[o])) >= 1
            assert r["tape_trades_to_the_furthest"] == f - o
            assert r["seconds_to_the_furthest"] == (int(s["time"][f]) - int(s["time"][o])) / PS.NS_PER_SECOND
            assert r["broken"] == (b is not None)
            if b is None:
                assert r["break_price"] is None and r["break_position_on_tape"] is None and r["seconds_to_the_break"] is None
                assert r["break_received_ns"] is None and r["tape_trades_to_the_break"] is None
            else:
                assert r["break_position_on_tape"] == s["position"][b] and r["break_price"] == s["price"][b]
                assert r["tape_trades_to_the_break"] == b - o and r["break_received_ns"] == s["time"][b]
                assert r["seconds_to_the_break"] == (int(s["time"][b]) - int(s["time"][o])) / PS.NS_PER_SECOND


@there
def test_no_print_inside_a_swing_is_beyond_its_origin_or_its_furthest_price(stored):
    s, rows = stored
    place = {int(p): i for i, p in enumerate(s["position"])}
    for r in rows:
        turn = PS.WAYS[r["direction"]]
        o = place[r["origin_last_position_on_tape"]]
        end = place[r["break_position_on_tape"]] if r["broken"] else len(s["price"])
        inside = turn * s["price"][o:end]
        assert inside.min() == turn * r["origin_price"] and inside.max() == turn * r["furthest_price"]
        if r["broken"]:
            assert turn * s["price"][end] < turn * r["origin_price"]
        first = place[r["origin_first_position_on_tape"]]
        assert bool(np.all(s["price"][first:o + 1] == r["origin_price"])) and r["origin_trades"] == o - first + 1
        assert r["origin_first_received_ns"] == s["time"][first]
        assert r["begins_at_the_first_print"] == (first == 0)
        if first:
            assert turn * s["price"][first - 1] > turn * r["origin_price"]


@there
def test_every_furthest_print_has_exactly_one_farthest_swing_and_none_came_further(stored):
    _, rows = stored
    for direction in PS.WAYS:
        by_top = {}
        for r in rows:
            if r["direction"] == direction:
                by_top.setdefault(r["furthest_position_on_tape"], []).append(r)
        for some in by_top.values():
            marked = [r for r in some if r["farthest_to_its_peak"]]
            assert len(marked) == 1 and marked[0]["steps"] == max(r["steps"] for r in some)
            assert marked[0]["swing"] == min(r["swing"] for r in some if r["steps"] == marked[0]["steps"])


@there
def test_whole_both_ways_is_the_origin_read_back_from_the_furthest_print_along_the_tape(stored):
    s, rows = stored
    place = {int(p): i for i, p in enumerate(s["position"])}
    seen = 0
    for r in rows:
        turn = PS.WAYS[r["direction"]]
        q = turn * s["price"]
        f, o = place[r["furthest_position_on_tape"]], place[r["origin_last_position_on_tape"]]
        back = f
        while back > 0 and q[back - 1] <= q[f]:        # walk back until a print beyond the furthest price
            back -= 1
        both = back <= o and q[back:f].min() == q[o]
        assert r["far_end_read_back"] == both
        assert r["whole_both_ways"] == (both and r["farthest_to_its_peak"])
        seen += r["whole_both_ways"]
    assert seen > 0


@there
def test_how_far_price_came_into_the_origin_is_read_back_along_the_tape(stored):
    s, rows = stored
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    for r in rows:
        q = PS.WAYS[r["direction"]] * steps
        first = place[r["origin_first_position_on_tape"]]
        if first == 0:
            assert r["steps_into_the_origin"] is None and r["came_from_position_on_tape"] is None
            continue
        back, top, top_at = first, q[first], first     # walk back until a print beyond the origin (or the first print)
        while back > 0 and q[back - 1] >= q[first]:
            back -= 1
            if q[back] > top:
                top, top_at = q[back], back
        assert r["came_from_is_read_from_the_first_print"] == (back == 0)
        assert r["steps_into_the_origin"] == top - q[first] >= 1
        assert r["came_from_position_on_tape"] == s["position"][top_at] and r["came_from_price"] == s["price"][top_at]
        assert r["came_from_received_ns"] == s["time"][top_at]
        assert r["seconds_into_the_origin"] == (int(s["time"][first]) - int(s["time"][top_at])) / PS.NS_PER_SECOND


@there
def test_a_later_touch_of_the_same_low_is_numbered_by_walking_the_tape_between_them(stored):
    s, rows = stored
    place = {int(p): i for i, p in enumerate(s["position"])}
    later = 0
    for direction, turn in PS.WAYS.items():
        q = turn * s["price"]
        mine = [r for r in rows if r["direction"] == direction]
        last_at = {}                                   # the latest earlier line at each origin price
        counted = {}
        for r in mine:
            before = last_at.get(r["origin_price"])
            same = before is not None and q[place[before["origin_last_position_on_tape"]]:place[r["origin_first_position_on_tape"]]].min() \
                == turn * r["origin_price"]            # no print between the two beyond that price: the same low
            assert r["touch"] == (before["touch"] + 1 if same else 1)
            assert r["first_touch_swing"] == (before["first_touch_swing"] if same else r["swing"])
            counted[r["first_touch_swing"]] = counted.get(r["first_touch_swing"], 0) + 1
            last_at[r["origin_price"]] = r
            later += same
        assert all(r["touches"] == counted[r["first_touch_swing"]] for r in mine)
    assert later > 0


def test_every_column_says_when_it_is_known_and_none_at_the_origins_own_tick():
    assert set(PS.KNOWN) == set(PS.NAMES)
    assert all(PS.KNOWN[n] == PS.AT_THE_END for n in ("steps", "furthest_price", "broken", "whole_both_ways", "touches"))
    assert all(PS.KNOWN[n] == PS.AT_THE_LEAVING for n in ("origin_price", "origin_first_received_ns", "steps_into_the_origin", "touch", "swing"))


@there
def test_a_swing_of_one_step_is_kept_in_the_list_and_never_drawn_and_a_swing_is_drawn_once(stored):
    _, rows = stored
    assert any(r["steps"] == 1 for r in rows)
    for direction in PS.WAYS:
        taken = PS.picks(rows, direction, 6)
        numbers = [r["swing"] for _, r in taken]
        assert len(numbers) == len(set(numbers)) and len(taken) >= 18
        assert all(PS.side(r) > 1 and r["direction"] == direction for _, r in taken)
        touches = [(r["came_from_position_on_tape"], r["furthest_position_on_tape"]) for _, r in taken]
        assert len(touches) == len(set(touches))       # one turn touched again is drawn once
        farthest = [PS.side(r) for g, r in taken if g == "farthest"]
        assert farthest == sorted(farthest, reverse=True) and farthest[0] == max(PS.side(r) for r in rows if r["direction"] == direction)
        assert all(PS.side(r) <= farthest[-1] for g, r in taken if g != "farthest")


@there
def test_the_run_writes_every_swing_and_nothing_into_the_daily_files(tmp_path, stored):
    import pyarrow.parquet as pq
    before = sorted(str(p) for p in TICK.rglob("*"))
    (tmp_path / "out").mkdir()
    stale = tmp_path / "out" / f"price-swing-{DAY}-up-001-farthest-swing99999.png"
    stale.write_bytes(b"an earlier picture")
    receipt = PS.run(DAY, ROWS, tmp_path / "out", pictures=0)
    assert not stale.exists() and receipt["earlier_pictures_of_this_trade_day_replaced"] == 1
    table = pq.read_table(tmp_path / "out" / receipt["table"]["file"]).to_pydict()
    assert list(table) == PS.NAMES and len(table["swing"]) == receipt["table"]["lines"]
    for name in PS.NAMES:                              # the written file holds the list's own values, every column
        assert table[name] == [r[name] for r in stored[1]], name
    assert [c["known"] for c in receipt["columns"]] == [PS.KNOWN[n] for n in PS.NAMES]
    for direction in PS.WAYS:
        assert sum(receipt["counts"][direction]["swings_by_steps"].values()) == receipt["counts"][direction]["swings"]
    assert sorted(str(p) for p in TICK.rglob("*")) == before
    with pytest.raises(Exception):
        PS.run(DAY, ROWS, ROWS / "inside", pictures=0)
    assert not (ROWS / "inside").exists()


def test_the_check_itself_refuses_trade_day_2023_10_18():
    import subprocess, sys
    made = subprocess.run([sys.executable, "-m", "pytest", __file__, "-q", "-p", "no:cacheprovider", "--co"],
                          env=dict(os.environ, RESEARCH_DAY="20231018"), capture_output=True, text=True)
    assert made.returncode != 0 and "refused" in made.stdout + made.stderr


def test_trade_day_2023_10_18_is_refused_before_anything_is_read(tmp_path):
    for written in ("20231018", "2023-10-18"):
        with pytest.raises(SystemExit) as refused:
            PS.run(written, tmp_path / "no-such-rows", tmp_path / "out")
        assert "refused" in str(refused.value)
    assert not (tmp_path / "out").exists()
