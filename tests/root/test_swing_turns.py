"""The check of `root.swing_turns` (the bigger swings, step 2). Made on the REAL stored tape and lines of a research
trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

Both tables are counted again BY A SECOND METHOD: read by read and print by print, with plain walks along the stored
line and the tape (no table of humps, no searchsorted on arrays). WHERE A READ STANDS AMONG THE PRINTS is made here by
ONE MERGED WALK of the prints and the reads in tape order (the program lays them by a number of its own), so a read is
never given a later print of its own nanosecond by both at once (reviewer run 1037, points 3a, 1a, 5a). Held against
STORED files the program does not read: the 20-second line's humps against the stored humps table, and the 20-second
line at and just before every origin against the stored tape table's own `flow_20s_at` and `flow_20s_before`.
Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import math
import os
from pathlib import Path

import numpy as np
import pytest

from root import leg_renders as LR
from root import price_swings as PS
from root import swing_turns as ST

DAY = os.environ.get("RESEARCH_DAY", "20231002")
PS.refuse_the_test_day(PS.parse_trade_day(DAY))        # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
there = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND


@pytest.fixture(scope="module")
def made():
    import pyarrow.parquet as pq
    s = LR.stored(ROWS, DAY)
    rows = PS.swings(DAY, s["position"], s["time"], s["price"])
    s["by_tape_place"] = ST.by_tape_place(ROWS, DAY, s)
    quotes = ST.quote_rows(ROWS, PS.parse_trade_day(DAY))
    plain = dict(time=[int(v) for v in s["time"]], position=[int(v) for v in s["position"]],
                 steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in s["price"]], price=[float(v) for v in s["price"]])
    for line, name in ST.LINES.items():
        plain[line + "_at"] = [int(v) for v in s[name + "_at"]]
        plain[line] = [None if math.isnan(v) else float(v) for v in s[name]]
        plain[line + "_sign"] = [0 if v is None else (v > 0) - (v < 0) for v in plain[line]]
        # THE MERGED WALK: the prints and this line's reads in one tape order, from the stored line's own column
        kept = pq.read_table(TICK / f"{LR.LINES[name][0]}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape"]).to_pydict()
        assert kept["moment_received_ns"] == plain[line + "_at"]
        place = {pos: i for i, pos in enumerate(plain["position"])}
        made_by = [None if pos is None else place[int(pos)] for pos in kept["position_on_tape"]]
        reads, n, j, order = len(made_by), len(plain["time"]), 0, 0
        read_before_print, read_at_print, print_at_read = [-1] * n, [-1] * n, [-1] * reads
        order_of_print, order_of_read = [0] * n, [0] * reads
        for k in range(n):
            while j < reads and made_by[j] is None and plain[line + "_at"][j] < plain["time"][k]:
                print_at_read[j], order_of_read[j], j, order = k - 1, order, j + 1, order + 1      # trades leaving, before print k
            read_before_print[k], order_of_print[k], order = j - 1, order, order + 1
            if j < reads and made_by[j] == k:
                assert plain[line + "_at"][j] == plain["time"][k]
                print_at_read[j], order_of_read[j], j, order = k, order, j + 1, order + 1          # the read print k itself made
            read_at_print[k] = j - 1
        while j < reads:
            assert made_by[j] is None and plain[line + "_at"][j] > plain["time"][-1]
            print_at_read[j], order_of_read[j], j, order = n - 1, order, j + 1, order + 1
        plain[line + "_walk"] = dict(made_by=made_by, read_before_print=read_before_print, read_at_print=read_at_print,
                                     print_at_read=print_at_read, order_of_print=order_of_print, order_of_read=order_of_read)
    return s, rows, ST.turns(rows, s), ST.humps(DAY, rows, s, quotes), plain, quotes


@there
def test_several_trades_do_share_a_nanosecond_on_this_tape_so_the_place_on_the_tape_is_tested(made):
    p = made[4]
    assert any(a == b for a, b in zip(p["time"], p["time"][1:]))
    for line in ST.LINES:
        walk = p[line + "_walk"]
        later = sum(1 for i, k in enumerate(walk["print_at_read"]) if 0 <= k < len(p["time"]) - 1 and p["time"][k + 1] == p[line + "_at"][i])
        assert later > 0          # reads that a later print of the same nanosecond follows: the case of point 3a is on this tape


@there
def test_the_20_second_line_at_every_origin_is_the_stored_tape_tables_own_read(made):
    import pyarrow.parquet as pq
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet",
                         columns=["position_on_tape", "side", "read_20s", "flow_20s_before", "flow_20s_at"]).to_pydict()
    row = {pos: i for i, pos in enumerate(kept["position_on_tape"])}
    sided = unsided = 0
    for t in made[2]:
        i = row[t["origin_first_position_on_tape"]]
        assert t["line20_value_before_the_origin"] == kept["flow_20s_before"][i]
        if kept["side"][i] is None:                      # a print with no side makes no read: the line is as it stood before it
            assert kept["read_20s"][i] is None and t["line20_value_at_the_origin"] == kept["flow_20s_before"][i] == kept["flow_20s_at"][i]
            unsided += 1
        else:
            assert kept["read_20s"][i] is not None and t["line20_value_at_the_origin"] == kept["flow_20s_at"][i]
            sided += 1
        if t["left_position_on_tape"] is not None:
            j = row[t["left_position_on_tape"]]
            assert t["line20_value_at_the_leaving"] == kept["flow_20s_at"][j]
    assert sided > 0 and unsided > 0


@there
def test_the_20_second_humps_are_the_stored_humps_table_line_for_line(made):
    import pyarrow.parquet as pq
    found = [h for h in made[3] if h["line"] == "line20"]
    kept = pq.read_table(TICK / f"crypto-ng-tick-humps-{DAY}.parquet").to_pydict()
    assert len(found) == len(kept["hump"]) > 0
    for h, side, began, ended, far in zip(found, kept["side"], kept["began_received_ns"], kept["ended_received_ns"], kept["furthest_flow"]):
        assert (h["side"], h["began_received_ns"], h["ended_received_ns"], h["most_one_sided_value"]) == (side, began, ended, far)


@there
def test_every_hump_is_counted_again_read_by_read_and_print_by_print(made):
    _, rows, _, found, p, quotes = made
    by_number = {(r["direction"], r["swing"]): r for r in rows}
    origin_of = {}
    place = {pos: i for i, pos in enumerate(p["position"])}
    for r in rows:
        for i in range(place[r["origin_first_position_on_tape"]], place[r["origin_last_position_on_tape"]] + 1):
            origin_of[(r["direction"], i)] = r["swing"]
    n = len(p["time"])
    for line in ST.LINES:
        moments, values, sign, walk = p[line + "_at"], p[line], p[line + "_sign"], p[line + "_walk"]
        mine = [h for h in found if h["line"] == line]
        starts = [i for i in range(len(sign)) if sign[i] and (i == 0 or sign[i - 1] != sign[i])]
        assert len(mine) == len(starts) and [h["hump"] for h in mine] == list(range(len(mine)))
        for h, a in zip(mine, starts):
            sd = sign[a]
            assert h["side"] == ST.SIDE[sd] and h["direction"] == ("up" if sd == 1 else "down") and h["trade_day"] == DAY
            assert h["began_received_ns"] == moments[a] and h["value_at_the_beginning"] == values[a]
            assert h["came_from"] == ("the first read" if a == 0 else "the other side" if sign[a - 1] == -sd else "zero or empty")
            b = a
            while b + 1 < len(sign) and sign[b + 1] == sd:
                b += 1
            assert h["ended_received_ns"] == (moments[b + 1] if b + 1 < len(sign) else None)
            assert h["most_one_sided_value"] in values[a:b + 1] and abs(h["most_one_sided_value"]) == max(abs(v) for v in values[a:b + 1])
            since, far = a, None
            while since > 0 and sign[since - 1] != sd:
                since -= 1
                if sign[since] == -sd and (far is None or abs(values[since]) >= abs(values[far])):
                    far = since                          # walking back: the earliest of equals is met last
            if since < a:
                assert h["not_on_this_side_since_received_ns"] == moments[since]
                assert h["seconds_not_on_this_side"] == (moments[a] - moments[since]) / NS
            else:
                assert h["not_on_this_side_since_received_ns"] is None and h["seconds_not_on_this_side"] is None
            assert h["other_side_most_one_sided_value"] == (None if far is None else values[far])
            assert h["other_side_most_one_sided_received_ns"] == (None if far is None else moments[far])
            k = walk["print_at_read"][a]                 # the print that made the first read, or the last before trades leaving
            assert h["began_by"] == ("trades leaving" if walk["made_by"][a] is None else "a trade")
            if k < 0:
                assert all(h[c] is None for c in ST.HUMP_NAMES[ST.HUMP_NAMES.index("nothing_printed_in_the_stretch"):]
                           if c not in ("ended_received_ns", "length_seconds", "most_one_sided_value"))
                assert h["print_position_on_tape"] is None and h["print_price"] is None
                continue
            assert p["time"][k] <= moments[a] and (walk["made_by"][a] is None or walk["made_by"][a] == k)
            q = lambda i: sd * p["steps"][i]
            if since == 0:
                w = 0                                    # never on this side before: from the trade day's first print
            else:
                w = walk["print_at_read"][since] + (walk["made_by"][since] is None)      # the first print of the stretch
            assert h["nothing_printed_in_the_stretch"] == (w > k)
            low, low_at, i = q(k), k, k - 1
            while i >= w:
                if q(i) < low:
                    low, low_at = q(i), i
                i -= 1
            top, top_at, worst, worst_at_top, broke = q(k), k, q(k), q(k), None
            for j in range(k + 1, n):
                if q(j) < low:
                    broke = j
                    break
                worst = min(worst, q(j))
                if q(j) > top:
                    top, top_at, worst_at_top = q(j), j, worst
            assert h["print_position_on_tape"] == p["position"][k] and h["print_price"] == p["price"][k]
            assert h["low_price"] == p["price"][low_at] and h["low_position_on_tape"] == p["position"][low_at]
            assert h["low_received_ns"] == p["time"][low_at] and h["tape_trades_from_the_low"] == k - low_at
            assert h["seconds_from_the_low"] == (moments[a] - p["time"][low_at]) / NS and h["steps_from_the_low"] == q(k) - low >= 0
            assert h["steps_still_to_go"] == top - q(k) >= 0 and h["furthest_position_on_tape"] == p["position"][top_at]
            assert h["seconds_to_the_furthest"] == (p["time"][top_at] - moments[a]) / NS
            assert h["steps_dipped_first"] == q(k) - worst_at_top and 0 <= h["steps_dipped_first"] <= q(k) - low
            assert h["low_broken"] == (broke is not None)
            assert h["seconds_to_the_break"] == (None if broke is None else (p["time"][broke] - moments[a]) / NS)
            swing = origin_of.get((h["direction"], low_at))
            assert h["low_is_swing"] == swing
            if swing is None:
                assert h["low_swing_touch"] is None and h["low_swing_steps"] is None and h["low_swing_steps_into_the_origin"] is None
            else:
                r = by_number[(h["direction"], swing)]
                assert (h["low_swing_touch"], h["low_swing_steps"], h["low_swing_steps_into_the_origin"]) == \
                    (r["touch"], r["steps"], r["steps_into_the_origin"])
                assert h["low_price"] == r["origin_price"]
    assert any(h["low_is_swing"] is not None for h in found) and any(h["low_broken"] for h in found)
    assert any(h["nothing_printed_in_the_stretch"] for h in found) and any(h["began_by"] == "trades leaving" for h in found)


@there
def test_the_quote_at_a_humps_beginning_is_the_one_on_the_row_of_its_own_tick(made):
    from root import tape
    found = made[3]
    position, received, bid, ask = [], [], [], []
    for at, (moment, b, a) in tape.rows_for_calculations(ROWS, PS.parse_trade_day(DAY), ["received_time_ns", "best_bid", "best_ask"]):
        position.append(at), received.append(moment), bid.append(b), ask.append(a)
    row = {at: i for i, at in enumerate(position)}
    seen = 0
    for h in found:
        if h["began_by"] == "a trade":
            i = row[h["print_position_on_tape"]]         # the row of the very tick that made the hump's first read
            assert received[i] == h["began_received_ns"]
        else:
            i = bisect.bisect_right(received, h["began_received_ns"]) - 1
        for name, held in (("best_bid", bid), ("best_ask", ask)):
            j = i
            while j >= 0 and held[j] is None:            # walking back to the last row that had one
                j -= 1
            want = None if j < 0 else held[j] / LR.PRICE_UNIT
            assert h[name] == want
            seen += want is not None
    assert seen > 0


@there
def test_every_turn_is_counted_again_read_by_read(made):
    _, rows, turned, _, p, _ = made
    assert len(turned) == len(rows) and list(turned[0]) == ST.TURN_COLUMNS
    place = {pos: i for i, pos in enumerate(p["position"])}
    seen, tally = {"with": 0, "against": 0, "neither": 0}, {}
    for r, t in zip(rows, turned):
        assert all(t[name] == r[name] for name in ST.FROM_THE_LIST)
        turn = PS.WAYS[r["direction"]]
        t0, o = r["origin_first_received_ns"], place[r["origin_first_position_on_tape"]]
        for line in ST.LINES:
            moments, values, sign, walk = p[line + "_at"], p[line], p[line + "_sign"], p[line + "_walk"]
            g = lambda name: t[f"{line}_{name}"]
            before, at = walk["read_before_print"][o], walk["read_at_print"][o]
            left = -1 if r["left_position_on_tape"] is None else walk["read_at_print"][place[r["left_position_on_tape"]]]
            assert before in (at, at - 1) and (at < 0 or moments[at] <= t0)
            assert g("value_before_the_origin") == (values[before] if before >= 0 else None)
            assert g("value_at_the_origin") == (values[at] if at >= 0 else None)
            assert g("value_at_the_leaving") == (values[left] if left >= 0 else None)
            here = sign[at] if at >= 0 else 0
            word = "with" if here == turn else "against" if here == -turn else "neither"
            assert g("side_at_the_origin") == word
            seen[word] += 1
            came = at
            if here == turn:
                while came > 0 and sign[came - 1] == turn:
                    came -= 1
            else:
                came += 1
                while came < len(sign) and sign[came] != turn:
                    came += 1
                came = came if came < len(sign) else None
            if came is None:
                assert all(g(name) is None for name, _ in ST.PER_LINE if name.startswith("with_"))
                own_word = "never by the last read"
            else:
                when = moments[came]
                k = walk["print_at_read"][came]
                assert g("with_began_received_ns") == when and g("with_seconds_from_the_origin") == (when - t0) / NS
                assert g("with_came_by_the_origin") == (here == turn)
                assert (g("with_seconds_from_the_origin") <= 0) if here == turn else (g("with_seconds_from_the_origin") >= 0)
                assert g("with_tape_trades_from_the_origin") == (k - o if k >= 0 else None)
                assert g("with_ticks_from_the_origin") == (p["position"][k] - p["position"][o] if k >= 0 else None)
                assert g("with_steps_from_the_origin") == (turn * (p["steps"][k] - p["steps"][o]) if k >= 0 else None)
                far_at = place[r["furthest_position_on_tape"]]          # a read made BY the furthest print itself is "by" it, not after it
                after_far = walk["order_of_read"][came] > walk["order_of_print"][far_at] and walk["made_by"][came] != far_at
                broke_at = place[r["break_position_on_tape"]] if r["broken"] else None
                after_break = bool(r["broken"]) and walk["order_of_read"][came] > walk["order_of_print"][broke_at] \
                    and walk["made_by"][came] != broke_at
                assert g("with_came_after_the_furthest") == after_far and g("with_came_after_the_break") == after_break
                own_word = ("before or at the origin's first print" if here == turn else "only after the break" if after_break
                            else "after the furthest print, before any break" if after_far else "after the origin, by the furthest print")
            assert ST.when_the_line_came_over(t, line) == own_word      # WHICH of the five words this turn gets (point 5b)
            if r["touch"] == 1:
                size = r["steps"] if r["steps_into_the_origin"] is None else min(r["steps"], r["steps_into_the_origin"])
                tally[(r["direction"], line, size, own_word)] = tally.get((r["direction"], line, size, own_word), 0) + 1
            if here == -turn:
                a, far = at, at
                while True:                              # walking back through the hump: the earliest of equals is met last
                    if abs(values[a]) >= abs(values[far]):
                        far = a
                    if a == 0 or sign[a - 1] != -turn:
                        break
                    a -= 1
                assert g("against_began_received_ns") == moments[a] and g("against_seconds_before_the_origin") == (t0 - moments[a]) / NS
                assert g("against_most_one_sided_value") == values[far]
                assert g("against_most_one_sided_seconds_before_the_origin") == (t0 - moments[far]) / NS >= 0
            else:
                assert all(g(name) is None for name, _ in ST.PER_LINE if name.startswith("against_"))
    assert all(seen.values())
    counts = ST.counts_of(turned, made[3])               # the receipt's table of words, held to this walk's own tally, cell by cell
    for direction in PS.WAYS:
        for line in ST.LINES:
            for size, row in counts["turns"][direction]["by_the_smaller_side_in_price_steps"][line].items():
                for word in ST.WORDS:
                    assert row[word] == tally.get((direction, line, int(size), word), 0), (direction, line, size, word)
    assert len({word for _, _, _, word in tally}) >= 4


@there
def test_every_first_touch_falls_in_exactly_one_word_and_the_counts_add_up(made):
    _, rows, turned, found, _, _ = made
    counts = ST.counts_of(turned, found)
    for direction in PS.WAYS:
        mine = counts["turns"][direction]
        assert mine["lines_in_the_list"] == sum(r["direction"] == direction for r in rows)
        assert mine["first_touches"] == sum(r["direction"] == direction and r["touch"] == 1 for r in rows)
        for line in ST.LINES:
            table = mine["by_the_smaller_side_in_price_steps"][line]
            assert sum(row["turns"] for row in table.values()) == mine["first_touches"]
            for row in table.values():
                assert sum(row[w] for w in ST.WORDS) == row["turns"] == sum(row["side_at_the_origin"].values())
    for line in ST.LINES:
        for direction in PS.WAYS:
            mine = counts["humps"][f"{line} {direction}"]
            assert mine["humps"] == sum(h["line"] == line and h["direction"] == direction for h in found)
            assert sum(mine["by_steps_still_to_go"].values()) == mine["humps"] == sum(mine["came_from"].values())


def test_every_column_of_the_humps_says_when_it_is_known():
    assert set(ST.KNOWN) == set(ST.HUMP_NAMES) and set(ST.KNOWN.values()) == {ST.AT_ITS_BEGINNING, ST.AFTERWARDS}
    afterwards = {"ended_received_ns", "length_seconds", "most_one_sided_value", "low_is_swing", "low_swing_touch", "low_swing_steps",
                  "low_swing_steps_into_the_origin", "steps_still_to_go", "furthest_position_on_tape", "seconds_to_the_furthest",
                  "steps_dipped_first", "low_broken", "seconds_to_the_break"}
    assert {n for n in ST.HUMP_NAMES if ST.KNOWN[n] == ST.AFTERWARDS} == afterwards      # every column, by name; all others at the beginning


@there
def test_the_run_writes_every_turn_and_every_hump_and_nothing_into_the_daily_files(tmp_path, made):
    import pyarrow.parquet as pq
    before = sorted(str(path) for path in TICK.rglob("*"))
    receipt = ST.run(DAY, ROWS, tmp_path / "out")
    for (name, entry), names, lines in zip(receipt["files"].items(), (ST.TURN_COLUMNS, ST.HUMP_NAMES), (made[2], made[3])):
        table = pq.read_table(tmp_path / "out" / name).to_pydict()
        assert list(table) == names and entry["lines"] == len(lines)
        for column in names:
            assert table[column] == [r[column] for r in lines], column
    assert [c["known"] for c in receipt["hump_columns"]] == [ST.KNOWN[n] for n in ST.HUMP_NAMES]
    assert sorted(str(path) for path in TICK.rglob("*")) == before
    with pytest.raises(Exception):
        ST.run(DAY, ROWS, ROWS / "inside")
    assert not (ROWS / "inside").exists()


def test_trade_day_2023_10_18_is_refused_before_anything_is_read(tmp_path):
    for written in ("20231018", "2023-10-18"):
        with pytest.raises(SystemExit) as refused:
            ST.run(written, tmp_path / "no-such-rows", tmp_path / "out")
        assert "refused" in str(refused.value)
    assert not (tmp_path / "out").exists()


def test_the_check_itself_refuses_trade_day_2023_10_18():
    import subprocess
    import sys
    tried = subprocess.run([sys.executable, "-m", "pytest", __file__, "-q", "-p", "no:cacheprovider", "--co"],
                           env=dict(os.environ, RESEARCH_DAY="20231018"), capture_output=True, text=True)
    assert tried.returncode != 0 and "refused" in tried.stdout + tried.stderr
