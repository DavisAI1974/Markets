"""Checks of tools/decider/research_combine.py on the REAL stored tables of trade days 2023-10-02 and 2023-10-17 (no made-up
data): the daily files at /home/user/out/rows/<day>, the exhaustion-shapes table at /home/user/out/exhaustion-shapes/<day>.
A check is skipped, with its reason, where they are not on the machine.
"""
import csv
import gzip
import json
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_combine as rc

BASE = Path(os.environ.get("RESEARCH_OUT", "/home/user/out"))
EXH, DIP = rc.EXHAUSTION, rc.DIPOLE


def _have(day):
    return (BASE / "rows" / day).exists() and (BASE / "exhaustion-shapes" / day).exists()


@pytest.fixture(scope="module")
def first(tmp_path_factory):
    if not _have("20231002"):
        pytest.skip("the stored files of 20231002 are not on this machine")
    out = tmp_path_factory.mktemp("combine") / "out"
    return dict(out=out, got=rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", out))


def _joint(got, direction):
    """(exhaustion relative, dipole relative) -> (shortest, middle, longest), counted plainly from the pieces."""
    p = got["pieces"]
    out = {}
    for t in range(len(p["trade"])):
        if p["direction"][t] != direction:
            continue
        key = (p[EXH + rc.REL][t], p[DIP + rc.REL][t])
        out.setdefault(key, [0, 0, 0])["shortest middle longest".split().index(p["third"][t])] += 1
    return out


def test_every_trade_has_one_row_and_the_counts_quoted_for_the_first_trade_day_come_out_the_same(first):
    arcs = pq.read_table(BASE / "exhaustion-shapes" / "20231002" / "research-exhaustion-arcs-20231002.parquet",
                         columns=["trade"]).column(0).to_pylist()
    assert first["got"]["pieces"]["trade"] == arcs
    j = _joint(first["got"], "up")
    want = {("other", "other"): [82, 103, 121], ("other", "own"): [26, 26, 24], ("own", "other"): [27, 34, 45], ("own", "own"): [142, 121, 88]}
    assert {k: j[k] for k in want} == want


def test_the_counts_quoted_for_the_second_trade_day_come_out_the_same(tmp_path):
    if not _have("20231017"):
        pytest.skip("the stored files of 20231017 are not on this machine")
    got = rc.run("20231017", BASE / "rows" / "20231017", BASE / "exhaustion-shapes" / "20231017", tmp_path / "o")
    j = _joint(got, "up")
    want = {("other", "other"): [58, 75, 119], ("other", "own"): [36, 29, 15], ("own", "other"): [19, 32, 43], ("own", "own"): [156, 126, 78]}
    assert {k: j[k] for k in want} == want


def test_an_exceptions_readings_equal_a_plain_second_read_of_its_start_tick(first):
    got = first["got"]
    ex = got["exceptions"]["up"]
    assert ex
    p = got["pieces"]
    row = ex[0]
    t = p["trade"].index(row["trade"])
    prog = pq.read_table(BASE / "rows" / "20231002" / "crypto-ng-tick" / "crypto-ng-tick-program-trades-20231002.parquet",
                         columns=["trade", "onset_position_on_tape"]).to_pylist()
    position = {r["trade"]: r["onset_position_on_tape"] for r in prog}[row["trade"]]
    # a plain read: the daily row and the lined-up table's row at that position, the sign said as a word
    daily = pq.read_table(BASE / "rows" / "20231002" / "rows-20231002-part000.parquet", columns=["position_on_tape", "best_bid_size", "best_ask_size"])
    pos = daily.column(0).to_numpy()
    i = int(np.nonzero(pos == position)[0][0]) if position in pos else None
    cr = pq.read_table(BASE / "rows" / "20231002" / "calc-research_columns-20231002-part000.parquet", columns=["position_on_tape", "exhaustion_20s", "dipole_60s"])
    if i is not None:
        bid, ask = daily.column(1)[i].as_py(), daily.column(2)[i].as_py()
        want = "the same" if bid == ask else ("the first larger" if bid > ask else "the second larger")
        assert p["which is larger: rows.best_bid_size against rows.best_ask_size"][t] == want
        e = cr.column(1)[i].as_py()
        side = 1 if row["side"] == "buy" else -1
        assert p[EXH + rc.REL][t] == ("none" if not e else ("own" if e * side > 0 else "other"))
        assert row[EXH + rc.REL] == p[EXH + rc.REL][t]
    assert set(row) >= {"trade", "direction", "third", "kind_of_ending", "length_seconds", "side"}


def test_every_reading_has_a_disposition_line_and_the_relative_readings_are_named(first):
    got = first["got"]
    names = [d["reading"] for d in got["dispositions"]]
    assert len(names) == len(set(names))
    pieces = [k for k in got["pieces"] if k not in rc.TRADE_FIELDS]
    assert set(pieces) <= set(names)
    assert EXH + rc.REL in pieces and DIP + rc.REL in pieces
    assert all(d["disposition"] and (d["disposition"] == "laid" or d["why"]) for d in got["dispositions"])


def test_the_exceptions_are_the_shortest_third_where_the_base_says_other_and_the_longest_where_it_says_own(first):
    got = first["got"]
    p = got["pieces"]
    for direction, rows in got["exceptions"].items():
        rows = [r for r in rows if r["length_measure"] == "seconds" and r["direction"] == direction]
        want = {p["trade"][t] for t in range(len(p["trade"])) if p["direction"][t] == direction and (
            (p[EXH + rc.REL][t] == "other" and p["third"][t] == "shortest") or (p[EXH + rc.REL][t] == "own" and p["third"][t] == "longest"))}
        assert {r["trade"] for r in rows} == want and want


def test_the_order_lists_the_first_twenty_says_the_dipoles_place_and_is_this_trade_days_only(first):
    o = first["got"]["order"]["up"]
    assert len(o["first_twenty"]) == 20
    assert [r["moved"] for r in o["ordered"]] == sorted((r["moved"] for r in o["ordered"]), reverse=True)
    assert o["dipole_place"] >= 1 and "this trade day only" in first["got"]["receipt"]["the_order_is"]


def test_laying_the_order_on_its_own_trade_day_gives_back_its_own_counts(first, tmp_path):
    got = rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", tmp_path / "o2", lay_order=[first["out"]])
    laid = got["laid"]
    assert laid
    for r in laid:
        assert r["found_counts"] == r["here_counts"] and r["word"] in ("the same way", "no lean on one or both days")


def test_a_base_of_two_readings_joined_by_and_is_the_pair_and_an_out_inside_the_rows_is_refused(first, tmp_path):
    got = rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", tmp_path / "o3", base="exhaustion & dipole")
    assert got["receipt"]["base_parts"] == [EXH + rc.REL, DIP + rc.REL]
    rows = got["base_counts"]["up"]
    assert {k for k in rows} >= {"other & other", "own & own"}
    with pytest.raises(checks.CheckFailed):
        rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", BASE / "rows" / "20231002" / "inside")


def _line_and_tape(day="20231002"):
    d = BASE / "rows" / day / "crypto-ng-tick"
    line = pq.read_table(d / f"crypto-ng-tick-line-20s-{day}.parquet", columns=["moment_received_ns", "flow", "bought", "sold"]).to_pylist()
    tape = pq.read_table(d / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape", "received_time_ns"]).to_pylist()
    prog = pq.read_table(d / f"crypto-ng-tick-program-trades-{day}.parquet",
                         columns=["trade", "onset_position_on_tape", "onset_received_ns", "end_position_on_tape", "end_received_ns"]).to_pylist()
    return line, tape, {r["trade"]: r for r in prog}


def _by_third(got, name, direction="up", mask=None):
    p = got["pieces"]
    out = {}
    for t in range(len(p["trade"])):
        if p["direction"][t] == direction and (mask is None or mask(t)):
            out.setdefault(p[name][t], [0, 0, 0])[THIRDS.index(p["third"][t])] += 1
    return out


THIRDS = ("shortest", "middle", "longest")


def test_the_lines_early_movement_over_the_first_reads_after_the_start_comes_out_as_the_scratch_figures(first):
    got = first["got"]
    name = rc.early_name(10)
    assert "after the start" in name and got["receipt"]["early_reads"] == 10
    assert _by_third(got, name) == {"calm": [96, 100, 100], "middle": [111, 105, 80], "moving": [89, 91, 116]}
    both = lambda t: got["pieces"][EXH + rc.REL][t] == "other" and got["pieces"][DIP + rc.REL][t] == "other"
    assert _by_third(got, name, mask=both) == {"calm": [32, 44, 46], "middle": [33, 30, 28], "moving": [17, 29, 47]}


def test_the_early_movement_and_the_tape_speed_equal_a_plain_second_read_of_the_line(first):
    got = first["got"]
    line, tape, prog = _line_and_tape()
    p = got["pieces"]
    moments = [x["moment_received_ns"] for x in line]
    for t in (0, 1, 50, 700, 1500):
        trade = p["trade"][t]
        a = max(i for i, m in enumerate(moments) if m <= prog[trade]["onset_received_ns"])
        reads = line[a:a + 11]                      # the read standing at the start and the 10 after it
        flows = [x["flow"] for x in reads if x["flow"] is not None]
        assert p[rc.early_name(10) + rc.FIGURE][t] == (max(flows) - min(flows) if flows else None)
        assert p[rc.seconds_name(10) + rc.FIGURE][t] == (reads[-1]["moment_received_ns"] - reads[0]["moment_received_ns"]) / 1e9
        assert p[rc.TAPE_SPEED + rc.FIGURE][t] == line[a]["bought"] + line[a]["sold"]
    assert "the tape is slow" in got["receipt"]["why_the_tape_speed"]


def test_the_length_in_tape_trades_equals_a_plain_count_and_every_count_is_given_by_both_lengths(first):
    got = first["got"]
    line, tape, prog = _line_and_tape()
    p = got["pieces"]
    pos = [x["position_on_tape"] for x in tape]
    for t in (0, 1, 2, 300, 1200):
        r = prog[p["trade"][t]]
        end = r["end_position_on_tape"]
        if end is None:
            end = max(x["position_on_tape"] for x in tape if x["received_time_ns"] <= r["end_received_ns"])
        assert p["length_tape_trades"][t] == sum(1 for q in pos if r["onset_position_on_tape"] <= q <= end), p["trade"][t]
    ups = sorted((p["length_tape_trades"][t], p["trade"][t]) for t in range(len(p["trade"])) if p["direction"][t] == "up")
    k = len(ups) // 3
    short = {tr for _l, tr in ups[:k]}
    assert {p["trade"][t] for t in range(len(p["trade"])) if p["direction"][t] == "up" and p["third_by_tape_trades"][t] == "shortest"} == short
    row = got["base_counts"]["up"]["other"]
    assert set(row) == {"ticks", "seconds", "trades"} and sum(row["trades"]) == sum(row["seconds"]) == sum(row["ticks"])
    assert {r["length_measure"] for d in got["exceptions"] for r in got["exceptions"][d]} == {"ticks", "seconds", "trades"}
    assert set(got["order"]["up"]) >= {"ticks", "seconds", "trades"}


def test_the_length_in_ticks_of_the_daily_file_comes_out_as_the_scratch_figures_and_equals_a_plain_count(first):
    got = first["got"]
    p = got["pieces"]
    both = lambda v: (lambda t: p[EXH + rc.REL][t] == v and p[DIP + rc.REL][t] == v)
    count = lambda mask, key: [sum(1 for t in range(len(p["trade"])) if p["direction"][t] == "up" and mask(t) and p[key][t] == w) for w in THIRDS]
    assert count(both("other"), "third_by_ticks") == [91, 95, 120]
    assert count(both("other"), "third_by_tape_trades") == [91, 94, 121]
    assert count(both("other"), "third") == [82, 103, 121]
    assert count(both("own"), "third_by_ticks") == [121, 120, 110]
    assert count(both("own"), "third") == [142, 121, 88]
    _line, _tape, prog = _line_and_tape()
    rows = []
    for k in range(4):
        rows += pq.read_table(BASE / "rows" / "20231002" / f"rows-20231002-part{k:03d}.parquet", columns=["position_on_tape", "received_time_ns"]).to_pylist()
    for t in (0, 1, 2, 300, 1200):
        r = prog[p["trade"][t]]
        end = r["end_position_on_tape"]
        mine = [x for x in rows if x["position_on_tape"] >= r["onset_position_on_tape"] and
                (x["position_on_tape"] <= end if end is not None else x["received_time_ns"] <= r["end_received_ns"])]
        assert p["length_ticks"][t] == len(mine), p["trade"][t]
    row = got["base_counts"]["up"]["other"]
    assert set(row) == {"ticks", "seconds", "trades"} and {r["length_measure"] for d in got["exceptions"] for r in got["exceptions"][d]} == {"ticks", "seconds", "trades"}
