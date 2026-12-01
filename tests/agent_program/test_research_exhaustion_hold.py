"""Checks of tools/decider/research_exhaustion_hold.py (run 470 P12) on the REAL stored files of the three research trade days, with plain second reads made here."""
import collections
import csv
import glob
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_exhaustion_hold as eh

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = eh.DAYS
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "research-after").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("eh")
    got = eh.run(ROWS, out)
    return dict(out=out, got=got, rd=lambda n: list(csv.DictReader(open(out / n))))


def plain_states(day):
    """A plain read: for each trade, the tick positions of the gated table from its start to its end, and the state at each, from the stored values."""
    d = ROWS / day
    tabs = [pq.read_table(f, columns=["position_on_tape", "received_time_ns"]) for f in sorted(glob.glob(str(d / "afterwards" / "rules-say" / "**" / f"calc-rules_say-{day}-part*.parquet"), recursive=True))]
    pos = np.concatenate([t.column(0).to_numpy() for t in tabs])
    rec = np.concatenate([t.column(1).to_numpy() for t in tabs])
    val = {}
    for f in sorted(glob.glob(str(d / f"calc-research_columns-{day}-part*.parquet"))):
        t = pq.read_table(f, columns=["position_on_tape", "dipole_60s", "exhaustion_20s"]).to_pydict()
        for p, a, b in zip(t["position_on_tape"], t["dipole_60s"], t["exhaustion_20s"]):
            val[p] = (a, b)
    trades = pq.read_table(d / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                           columns=["trade", "side", "onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist()
    return pos, val, trades, rec


def end_index(t, pos, rec):
    """The stored program's own end tick index of the gated table: the end position's, or the last tick received at or before the end moment where no end position is stored (research_tick_reads.py:55-56)."""
    return (int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
            else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1)


def word(v, side):
    if v is None or v == 0:
        return "zero"
    return "with" if (v > 0) == (side == "buy") else "against"


def test_the_states_at_the_marks_equal_a_plain_read_of_the_stored_values(made):
    day = "20231002"
    pos, val, trades, rec = plain_states(day)
    plain = collections.Counter()
    for t in trades:
        a, b = int(np.searchsorted(pos, t["onset_position_on_tape"])), end_index(t, pos, rec)
        i = a + 50
        if b > i:
            dip, exh = val[int(pos[i])]
            plain[f"line {word(exh, t['side'])}, dipole {word(dip, t['side'])}"] += 1
    mine = {r["state"]: int(r["ended by twice the mark"]) + int(r["still open"]) for r in made["rd"]("research-exhaustion-hold-marks.csv")
            if r["trade_day"] == day and r["group"] == "all trades" and r["mark"] == "50"}
    assert sum(plain.values()) > 100
    for s in eh.STATES:
        assert mine[s] == plain.get(s, 0), s                                  # equality with the plain read, the trades ended by the wait included
    assert sum(mine.values()) == sum(plain.values())


def test_every_open_tick_of_every_trade_is_counted_once_in_one_part_and_one_state(made):
    for day in DAYS:
        _pos, _val, trades, _rec = plain_states(day)
        rows = [r for r in made["rd"]("research-exhaustion-states.csv") if r["trade_day"] == day and r["trade_group"] == "all trades"]
        total = sum(int(r["ticks"]) for r in rows)
        want = made["got"]["by_day"][day]
        opened = sum(int(r["ticks"]) for r in rows if r["part_of_the_trade"] != "end tick")
        ends = sum(int(r["ticks"]) for r in rows if r["part_of_the_trade"] == "end tick")
        assert total == opened + ends and ends <= len(trades) and ends > 0 and opened > 0
        two = [r for r in made["rd"]("research-exhaustion-states.csv") if r["trade_day"] == day and r["trade_group"] != "all trades"]
        assert sum(int(r["ticks"]) for r in two) == total, day                # the two groups split the trades
        assert want["n_trades"] == len(trades)


def test_the_exit_state_counts_every_trade_once_either_where_it_first_stood_or_never(made):
    one_tick = {}
    for day in DAYS:
        pos, _val, trades, rec = plain_states(day)
        one_tick[day] = sum(1 for t in trades if (int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None else -1) == int(np.searchsorted(pos, t["onset_position_on_tape"])))
    for day in DAYS:
        rows = [r for r in made["rd"]("research-exhaustion-exit.csv") if r["trade_day"] == day and r["trade_group"] == "all trades"]
        n = made["got"]["by_day"][day]["n_trades"]
        for s in eh.STATES:
            got = sum(int(r["trades"]) for r in rows if r["state"] == s and r["what"] in ("where it first stood", "never showed it"))
            assert got == n - one_tick[day], (day, s)                              # a trade of one tick has no tick after its start
            third = sum(int(r["trades"]) for r in rows if r["state"] == s and r["what"].startswith("ticks after"))
            where = sum(int(r["trades"]) for r in rows if r["state"] == s and r["what"] == "where it first stood")
            assert third == where
        assert got > 0


def test_the_lean_says_too_few_to_say_for_a_small_cell_and_the_table_names_where_each_piece_comes_from(made):
    for r in made["rd"]("research-exhaustion-lean.csv"):
        small = any(sum(int(x) for x in r[f"in_the_state_ended_open_{d}"].split(" / ")) < 10 or sum(int(x) for x in r[f"not_in_it_ended_open_{d}"].split(" / ")) < 10 for d in DAYS)
        none = any(r[f"word_{d}"].startswith("no trades") for d in DAYS)
        if small and not none:
            assert r["the_same_on_all_three_days"] == "too few to say"
    t = made["rd"]("research-exhaustion-pieces-table.csv")
    assert {r["where_it_comes_from"] for r in t} == {"one of the 32", "found by the research"}
    assert {r["rule"] for r in t if r["where_it_comes_from"] == "one of the 32"} == {"CX11", "CX12"}
    assert not any("not one of the 32" in str(v) for r in t for v in r.values())
    assert all("by construction" in r["note"] for r in made["rd"]("research-exhaustion-hold-parts.csv"))


def test_the_output_is_refused_inside_the_daily_files():
    with pytest.raises(checks.CheckFailed):
        eh.run(ROWS, ROWS / "20231002" / "afterwards" / "x")


def test_the_circle_and_the_parts_are_said_where_a_reader_meets_them_and_the_quote_by_mark_equals_a_plain_read(made):
    txt = (made["out"] / "research-exhaustion-READ-FIRST.txt").read_text()
    assert "THE CIRCLE" in txt and "known only afterwards" in txt and "research-exhaustion-quote-by-mark.csv" in txt
    import json
    rec = json.loads((made["out"] / "research-exhaustion-RECEIPT.json").read_text())
    assert rec["the_circle"].startswith("THE CIRCLE") and "known only afterwards" in rec["parts_known_only_afterwards"]
    for f in ("states", "exit", "quote"):
        assert all(r["parts_are_known_only_afterwards"] == "yes" for r in made["rd"](f"research-exhaustion-{f}.csv"))
    day = "20231002"
    pos, _val, trades, rec = plain_states(day)
    after = {}
    for f in sorted(glob.glob(str(ROWS / day / "afterwards" / "research-after" / f"after-ticks-{day}-part*.parquet"))):
        t = pq.read_table(f, columns=["after.position_on_tape", "after.best_bid.next_change_direction", "after.best_ask.next_change_direction"]).to_pydict()
        after.update({p: (b, a) for p, b, a in zip(t["after.position_on_tape"], t["after.best_bid.next_change_direction"], t["after.best_ask.next_change_direction"])})
    plain = collections.Counter()
    for t in trades:
        a, b = int(np.searchsorted(pos, t["onset_position_on_tape"])), end_index(t, pos, rec)
        if b > a + 100:
            v = after[int(pos[a + 100])][0 if t["side"] == "buy" else 1]
            plain["none" if v not in ("up", "down") else "with" if (v == "up") == (t["side"] == "buy") else "against"] += 1
    mine = collections.Counter()
    for r in made["rd"]("research-exhaustion-quote-by-mark.csv"):
        if r["trade_day"] == day and r["group"] == "all trades" and r["mark"] == "100":
            for w in ("with", "against", "none"):
                mine[w] += int(r[f"trades_quote_next_change_{w}"])
    for w in ("with", "against", "none"):
        assert mine[w] == plain[w], w
    assert sum(mine.values()) == sum(plain.values())
