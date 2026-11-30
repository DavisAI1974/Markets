"""Checks of tools/decider/research_uncovered_fires.py (run 470 P11) on the REAL stored files of the three research trade days, with plain second reads made here."""
import csv
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_uncovered_fires as uf

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = uf.DAYS
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "research-after").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")
FIRES = {"20231002": 8605, "20231003": 8083, "20231017": 9424}   # the main session's counts of the fires with no historic trade open


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("uf")
    got = uf.run(ROWS, out)
    return dict(out=out, got=got, rd=lambda n: list(csv.DictReader(open(out / n))))


def test_the_fires_with_no_trade_open_are_the_number_the_main_session_counted(made):
    for d in DAYS:
        assert made["got"]["summary"][d]["fires"] == FIRES[d], d


def test_a_line_is_what_a_plain_read_of_the_stored_files_says(made):
    d = "20231002"
    lines = made["rd"](f"research-uncovered-fires-{d}.csv")
    trades = pq.read_table(ROWS / d / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{d}.parquet", columns=["trade", "side", "onset_position_on_tape", "end_position_on_tape"]).to_pylist()
    for l in lines[:: max(len(lines) // 60, 1)]:
        p = int(l["position_on_tape"])
        later = [t for t in trades if t["onset_position_on_tape"] > p]
        if later:
            assert l["next_trade_is"] == ("on its side" if later[0]["side"] == l["side"] else "on the other side")
        else:
            assert l["next_trade_is"] == "no trade after"
        assert l["followed_by_a_historic_trade_on_its_side"] == ("yes" if l["next_trade_is"] == "on its side" else "no")
    rc = pq.read_table(ROWS / d / "afterwards" / "research-after" / f"after-ticks-{d}-part000.parquet").to_pydict()
    where = {p: i for i, p in enumerate(rc["after.position_on_tape"])}
    checked = 0
    for l in lines:
        i = where.get(int(l["position_on_tape"]))
        if i is None:
            continue
        v = rc["after.best_bid.next_change_direction" if l["side"] == "buy" else "after.best_ask.next_change_direction"][i]
        want = "none" if v not in ("up", "down") else "with" if (v == "up") == (l["side"] == "buy") else "against"
        assert l["quote_next_change"] == want
        checked += 1
    assert checked > 100


def test_the_counts_add_up_to_the_lines_and_the_lean_says_too_few_where_a_cell_is_too_small(made):
    for d in DAYS:
        lines = made["rd"](f"research-uncovered-fires-{d}.csv")
        counts = [r for r in made["rd"]("research-uncovered-fires-counts.csv") if r["trade_day"] == d and r["split"] == "all fires" and r["what"] == "quote_next_change"]
        assert sum(int(r["fires"]) for r in counts) == len(lines)
    for r in made["rd"]("research-uncovered-fires-lean.csv"):
        small = any(int(r[f"fires_{d}"]) < 2 for d in DAYS)
        if small and "" not in [r[f"larger_{d}"] for d in DAYS]:
            assert r["larger_the_same_on_all_three_days"] == "too few to say"
        assert all(f"counts_{d}" in r for d in DAYS)
    assert "buy+sell" in (made["out"] / "research-uncovered-fires-READ-FIRST.txt").read_text()


def test_the_output_is_refused_inside_the_daily_files():
    with pytest.raises(checks.CheckFailed):
        uf.run(ROWS, ROWS / "20231002" / "afterwards" / "x")
