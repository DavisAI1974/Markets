"""Checks of tools/decider/research_rules_coverage.py (ROOT_GAMEPLAN_DECISIONS.md lines 11264-11272) on the REAL stored rules-say table of trade day
2023-10-02 (/home/user/out/rows/20231002/afterwards/rules-say/) and its historic trades. Figures copied from the record. A trade day whose table is
on the machine is also run (its figures are not in the record: only the sums that hold on any trade day are checked)."""
import csv
import os
from pathlib import Path

import pytest

from root import checks
from tools.decider import research_rules_coverage as rrc

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = [d for d in ("20231002", "20231003", "20231017") if (ROWS / d / "afterwards" / "rules-say").exists()]
pytestmark = pytest.mark.skipif("20231002" not in DAYS, reason="the stored rules-say table of 20231002 is not on this machine")

FIRES = dict(CL03=8651, CL06=8650, CL14=5646, CL09=4118, CL15=4085, CL10=1984, CL11=1976, CL17=1434, CL05=1259, CL04=1067, CL07=921, CL08=639, CX13=611,
             CL16=611, CX14=514, CL13=454, CL02=359, CL12=288, CL01=257, CX11=247, CX12=245, CX07=138, CX05=21, CX06=21, CX10=7, CX01=5, CX09=4, CX02=2,
             CX03=2, CX15=2, CX04=1, CX08=1)
SIDES = dict(CL03=(2831, 4251), CL06=(2865, 4063), CL14=(1826, 3003), CL10=(642, 978), CL04=(359, 523), CL07=(200, 411), CX13=(193, 346), CX14=(157, 296),
             CL11=(973, 640), CL15=(1826, 1401), CL09=(1656, 1509), CL12=(152, 85), CX11=(135, 77), CX12=(130, 82))


@pytest.fixture(scope="module")
def first():
    return rrc.coverage(ROWS / "20231002")


def test_the_coverage_map_of_20231002_comes_out_as_the_recorded_figures(first):
    rules, lines, receipt = first
    by = {r["rule"]: r for r in rules}
    assert {k: by[k]["fires"] for k in FIRES} == FIRES and len(rules) == 32
    assert sum(r["fires"] for r in rules) == 44220
    assert sum(r["fires_while_a_historic_trade_is_open"] for r in rules) == 35615
    assert sum(r["fires_with_none_open"] for r in rules) == 8605
    assert sum(r["at_a_trades_own_start_tick"] for r in rules) == 155 and (by["CX13"]["at_a_trades_own_start_tick"], by["CX14"]["at_a_trades_own_start_tick"]) == (41, 42)
    assert not any(r["at_a_trades_own_start_tick"] for r in rules if r["rule"].startswith("CL"))
    assert {k: (by[k]["on_the_trades_side"], by[k]["on_the_other_side"]) for k in SIDES} == SIDES
    assert len(lines) == 1794 and receipt["trades_that_end_at_the_moment_the_next_starts"] == 1329 and "both counted" in receipt["how_a_trade_is_open"]
    n = {b: sum(x["band"] == b for x in lines) for b in ("no fire", "1 to 3", "4 or more")}
    assert n == {"no fire": 27, "1 to 3": 231, "4 or more": 1536}


@pytest.mark.parametrize("day", DAYS)
def test_every_fire_is_counted_once_in_one_place_and_the_trades_lines_equal_the_open_fires(day):
    rules, lines, receipt = rrc.coverage(ROWS / day)
    for r in rules:
        assert r["fires"] == r["fires_while_a_historic_trade_is_open"] + r["fires_with_none_open"]
        assert r["fires_while_a_historic_trade_is_open"] == r["on_the_trades_side"] + r["on_the_other_side"]
        assert r["at_a_trades_own_start_tick"] <= r["fires_while_a_historic_trade_is_open"]
    assert sum(x["fires_in_its_run"] for x in lines) == sum(r["fires_while_a_historic_trade_is_open"] for r in rules)


def test_a_fire_count_equals_a_plain_count_of_the_stored_table_and_the_output_is_refused_inside_the_daily_files(tmp_path):
    import glob
    import pyarrow.parquet as pq
    plain = sum(sum(w != "none" for w in pq.read_table(f, columns=["CL03__fires"]).column(0).to_pylist())
                for f in glob.glob(str(ROWS / "20231002" / "afterwards" / "rules-say" / "calc-rules_say-20231002-part*.parquet")))
    assert plain == FIRES["CL03"]
    made = rrc.run(ROWS / "20231002", tmp_path / "o")
    assert made == {"research-rules-coverage-20231002.csv": 32, "research-rules-coverage-trades-20231002.csv": 1794}
    assert len(list(csv.DictReader(open(tmp_path / "o" / "research-rules-coverage-20231002.csv")))) == 32
    with pytest.raises(checks.CheckFailed):
        rrc.run(ROWS / "20231002", ROWS / "20231002" / "afterwards" / "x")
