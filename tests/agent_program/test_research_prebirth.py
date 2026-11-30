"""Checks of tools/decider/research_prebirth.py (run 470 P9, item 13 of FURTHER_RESEARCH_LIST.md) on the REAL stored files of trade day 2023-10-02 (and the counts of the
laying on all three trade days where their files are stored). Plain second reads of the stored line tables, humps and rules-say table are made in the checks."""
import collections
import csv
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_prebirth as pb
from tools.decider import research_tail_reads as trd

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
DAY = ROWS / "20231002"
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "combine").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def first():
    return pb.read(DAY)


def test_the_hump_a_trade_began_in_holds_its_start_moment_and_the_moments_are_those_of_the_stored_tables(first):
    humps = pq.read_table(DAY / "crypto-ng-tick" / "crypto-ng-tick-humps-20231002.parquet", columns=["hump", "began_received_ns", "ended_received_ns"]).to_pydict()
    began = dict(zip(humps["hump"], humps["began_received_ns"]))
    ended = dict(zip(humps["hump"], humps["ended_received_ns"]))
    seen = 0
    for l in first:
        if l["hump_it_began_in"] != "":
            h = int(l["hump_it_began_in"])
            assert began[h] <= l["onset_received_ns"] <= ended[h], l["trade"]
            assert l["moment_hump_start_received_ns"] == began[h]
            seen += 1
    assert seen > 1000


def test_the_dipole_and_the_exhaustion_at_the_tick_before_the_start_equal_a_plain_read_of_the_stored_line_tables(first):
    reads = {}
    for name, f in (("dipole", "lean-60s"), ("exhaustion", "line-20s")):
        reads[name] = pq.read_table(DAY / "crypto-ng-tick" / f"crypto-ng-tick-{f}-20231002.parquet", columns=["moment_received_ns", "position_on_tape", "flow"]).to_pylist()
    prog = {t["trade"]: t for t in pq.read_table(DAY / "crypto-ng-tick" / "crypto-ng-tick-program-trades-20231002.parquet",
                                                 columns=["trade", "onset_received_ns", "onset_position_on_tape"]).to_pylist()}
    for l in first[1:40] + first[900:940]:
        t = prog[l["trade"]]
        for name in ("dipole", "exhaustion"):
            before = [r for r in reads[name] if r["moment_received_ns"] < t["onset_received_ns"] or
                      (r["moment_received_ns"] == t["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < t["onset_position_on_tape"])]
            want = before[-1]["flow"] if before else None
            assert l[f"{name} 60s | tick before the start | value" if name == "dipole" else f"{name} 20s | tick before the start | value"] == want


def test_the_trade_before_its_gap_its_tail_and_its_side_equal_plain_reads(first):
    assert first[0]["trade_before"] == "" and first[0]["gap_ticks"] == ""
    zero = sum(1 for l in first if l["gap_ticks"] == 0)
    assert zero == 1329 and sum(1 for l in first if l["trade_before"] != "") == 1793
    tails = {r["trade"]: r["move"] for r in trd.load(DAY)}
    sides = {l["trade"]: l["side"] for l in first}
    for l in first[1:]:
        b = l["trade_before"]
        assert b == l["trade"] - 1 and l["trade_before_side_is"] == ("the same side" if sides[b] == l["side"] else "the other side")
        assert l["trade_before_tail_move"] == tails[b] and l["gap_ticks"] >= 0 and l["gap_seconds"] >= 0 and l["gap_tape_trades"] >= 0
        assert l["gap_ticks"] > 0 or l["gap_tape_trades"] == 0           # no tick between means no tape trade between


def test_the_pieces_that_spoke_between_the_trade_before_and_this_start_equal_a_plain_read_of_the_rules_say_table(first):
    import glob
    fs = sorted(glob.glob(str(DAY / "afterwards" / "rules-say" / "calc-rules_say-20231002-part*.parquet")))
    t = {n: [] for n in ("position_on_tape", "CL03__fires", "CX11__fires")}
    for f in fs:
        d = pq.read_table(f, columns=list(t)).to_pydict()
        for k in t:
            t[k] += d[k]
    pos = np.array(t["position_on_tape"])
    prog = {x["trade"]: x for x in pq.read_table(DAY / "crypto-ng-tick" / "crypto-ng-tick-program-trades-20231002.parquet",
                                                 columns=["trade", "onset_position_on_tape", "end_position_on_tape"]).to_pylist()}
    n = 0
    for l in first[1:300]:
        if l["gap_ticks"] == 0:
            assert l["stretch_entry_on_its_side"] == l["stretch_entry_against_it"] == l["stretch_hold_on_its_side"] == l["stretch_exit_on_its_side"] == ""
            continue
        a = prog[l["trade_before"]]["end_position_on_tape"]
        if a is None:
            continue
        lo, hi = int(np.searchsorted(pos, a)) + 1, int(np.searchsorted(pos, prog[l["trade"]]["onset_position_on_tape"]))
        words = t["CL03__fires"][lo:hi]
        on = any(l["side"] in w.split("+") for w in words)
        assert on == ("CL03" in l["stretch_entry_on_its_side"].split(";")), l["trade"]
        n += 1
    assert n > 50


def test_the_first_laying_counts_every_trade_once_in_each_reading_and_the_splits_add_up(first, tmp_path):
    rows = pb.laying({"20231002": first})
    for key in {(r["reading"], r["against"]) for r in rows}:
        tot = {s: sum(int(r["trades"]) for r in rows if (r["reading"], r["against"], r["split"]) == key + (s,)) for s in pb.SPLITS}
        assert tot["all trades"] == len(first) == tot["the trade before was on the same side"] + tot["the trade before was on the other side"] + tot["there is no trade before"]
    made = pb.run(ROWS, tmp_path / "o", days=("20231002",))
    assert set(made) == {"research-prebirth-trades-20231002.csv", "research-prebirth-laid.csv", "research-prebirth-lean.csv"} and all(n > 0 for n in made.values())
    with pytest.raises(checks.CheckFailed):
        pb.run(ROWS, ROWS / "20231002" / "afterwards" / "x", days=("20231002",))


# ---------------------------------------------------------------- run 470, reviewer 471's R1 to R4
def test_every_pre_birth_reading_is_read_strictly_before_the_trades_start_position_for_every_trade(first):
    """R1: all four moments, the line reads and the momentum ticks, for every trade of 2023-10-02."""
    for l in first:
        for mom in pb.MOMENTS:
            for fname, _f, _w in pb.LINES:
                m, p = l[f"{fname} | {mom} | read moment ns"], l[f"{fname} | {mom} | read position"]
                if m == "":
                    continue
                assert m < l["onset_received_ns"] or (m == l["onset_received_ns"] and p != "" and p < l["onset_position_on_tape"]), (l["trade"], fname, mom)
            tp = l[f"momentum | {mom} | tick position"]
            assert tp == "" or tp < l["onset_position_on_tape"], (l["trade"], mom)
    # the 1,329 trades that begin at the trade before's end moment read the end of the trade before from before their own start
    zero = [l for l in first if l["gap_ticks"] == 0]
    assert len(zero) == 1329 and all(l[f"momentum | {pb.MOMENTS[3]} | tick position"] != "" for l in zero[:50])


def test_the_tick_before_the_start_says_where_it_lies_and_every_count_is_also_laid_inside_each_place(first):
    kinds = collections.Counter(l["tick_before_the_start_is"] for l in first)
    assert set(kinds) <= set(pb.WHERE)
    assert kinds["inside the trade before"] >= 1300 and sum(kinds.values()) == len(first)
    rows = pb.laying({"20231002": first})
    for key in {(r["reading"], r["against"]) for r in rows}:
        tot = {s_: sum(int(r["trades"]) for r in rows if (r["reading"], r["against"], r["split"]) == key + (s_,)) for s_ in pb.SPLITS}
        assert tot["all trades"] == sum(tot[w] for w in pb.WHERE_SPLITS)


def test_an_amount_says_it_is_placed_among_the_days_trades_and_is_also_placed_among_the_trades_before_this_one(first):
    name = "20s flow sum | tick before the start"
    assert all(f"{name} | amount placed among the day's trades, known only afterwards" in l and f"{name} | amount placed among the trades before this one" in l and f"{name} | amount itself" in l for l in first)
    assert not any(k.endswith(" | amount") for k in first[0])
    for dr in ("up", "down"):
        earlier = []
        for l in (x for x in first if x["direction"] == dr):
            v = l[f"{name} | value"]
            w = l[f"{name} | amount placed among the trades before this one"]
            if v is None:
                assert w == "none"
                continue
            if len(earlier) < 2:
                assert w == "none"
            else:
                place = sum(1 for e in earlier if e < abs(v)) + 1
                k = (len(earlier) + 1) // 3
                assert w == pb.AMOUNT_WORDS[0 if place <= k else 2 if place > len(earlier) + 1 - k else 1], (l["trade"], w)
            assert l[f"{name} | amount itself"] == abs(v)
            earlier.append(abs(v))


def test_a_yes_in_the_lean_file_says_the_counts_and_says_too_few_to_say_where_a_cell_cannot_hold_one_trade_per_value(first):
    rows = pb.lean([dict(trade_day=d, split="all trades", reading="r", reading_value="own", against="direction", against_value=v, trades=n)
                    for d, v, n in (("20231002", "up", 5), ("20231002", "down", 1), ("20231003", "up", 2), ("20231003", "down", 1), ("20231017", "up", 1), ("20231017", "down", 0))],
                   pb.DAYS)
    # change: three real-shaped cells of two values each; the last day holds one trade, fewer than the two values
    assert rows[0]["larger_the_same_on_all_three_days"] == "too few to say" and rows[0]["trades_20231017"] == 1
    # V4: five trades for each of the two values is the floor (ten): nine says nothing, ten may say yes
    nine = pb.lean([dict(trade_day=d, split="all trades", reading="r", reading_value="own", against="direction", against_value=v, trades=n)
                    for d in pb.DAYS for v, n in (("up", 9), ("down", 0))], pb.DAYS)
    ten = pb.lean([dict(trade_day=d, split="all trades", reading="r", reading_value="own", against="direction", against_value=v, trades=n)
                   for d in pb.DAYS for v, n in (("up", 10), ("down", 0))], pb.DAYS)
    assert nine[0]["larger_the_same_on_all_three_days"] == "too few to say" and ten[0]["larger_the_same_on_all_three_days"] == "yes"
    assert "floor of five" in pb.FLOOR_NOTE


def test_the_amount_placed_among_the_days_trades_is_named_known_only_afterwards_and_is_left_out_of_the_before_the_start_readings(first):
    assert "known only afterwards" in pb.AM_DAY and pb.AM_DAY != pb.AM_BEFORE
    allr, before = pb.readings(first[0]), pb.readings(first[0], before_only=True)
    assert any(k.endswith(pb.AM_DAY) for k in allr) and not any(k.endswith(pb.AM_DAY) for k in before)
    assert any(k.endswith(pb.AM_BEFORE) for k in before)


def test_the_stretch_before_a_start_ends_at_the_tick_before_the_start_for_every_trade(first):
    import glob
    pos = np.concatenate([pq.read_table(f, columns=["position_on_tape"]).column(0).to_numpy()
                          for f in sorted(glob.glob(str(DAY / "afterwards" / "rules-say" / "**" / "calc-rules_say-20231002-part*.parquet"), recursive=True))])
    prog = {x["trade"]: x for x in pq.read_table(DAY / "crypto-ng-tick" / "crypto-ng-tick-program-trades-20231002.parquet",
                                                 columns=["trade", "onset_position_on_tape"]).to_pylist()}
    with_a_stretch = 0
    for l in first:
        start = int(np.searchsorted(pos, prog[l["trade"]]["onset_position_on_tape"]))
        if l["stretch_last_tick_index"] == "":
            continue
        with_a_stretch += 1
        assert l["stretch_last_tick_index"] == start - 1, l["trade"]
        assert pos[l["stretch_last_tick_index"]] < prog[l["trade"]]["onset_position_on_tape"], l["trade"]
        assert l["stretch_first_tick_index"] <= l["stretch_last_tick_index"]
    assert with_a_stretch > 50
