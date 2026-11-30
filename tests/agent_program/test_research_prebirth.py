"""Checks of tools/decider/research_prebirth.py (run 470 P9, item 13 of FURTHER_RESEARCH_LIST.md) on the REAL stored files of trade day 2023-10-02 (and the counts of the
laying on all three trade days where their files are stored). Plain second reads of the stored line tables, humps and rules-say table are made in the checks."""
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
