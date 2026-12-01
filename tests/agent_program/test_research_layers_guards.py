"""Checks of tools/decider/research_layers_guards.py (run 916, ticket 48, point L3) on the REAL stored files of the three research trade days: L1 is run on the first 50 historic trades of
each trade day, L2 on the first 10 cells and the guards on the same. No trade day is run whole."""
import collections
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from tools.decider import research_layers as rl
from tools.decider import research_layers_guards as g
from tools.decider import research_layers_laid as lay

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = lay.DAYS
CELLS = 10
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "prebirth-combine").exists() and (ROWS / d / "crypto-ng-tick").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    l1 = tmp_path_factory.mktemp("l1")
    rl.run(ROWS, l1, DAYS, 50)
    l2 = tmp_path_factory.mktemp("l2")
    lay.run(ROWS, l1, l2, only_cells=CELLS)
    l3 = tmp_path_factory.mktemp("l3")
    counts = g.run(ROWS, l1, l3, slides=2, only_cells=CELLS)
    return l1, l2, l3, counts


def test_a_slide_keeps_the_thirds_of_every_direction_and_moves_them_along_in_time(made):
    l1, l2, l3, counts = made
    days = {d: lay.Day(ROWS, l1, d) for d in DAYS}
    eng = lay.Engine(days, lay.Readings(days), lay.select_cells(ROWS / DAYS[0] / "afterwards" / "prebirth-combine" / "research-prebirth-combine-cells-by-trade-day.csv").iloc[:2])
    real = eng.real_thirds()
    for share in (0.25, 0.5):
        slid = eng.slid_thirds(share)
        for d in DAYS:
            D = days[d]
            for m in real[d]:
                assert not (slid[d][m] == real[d][m]).all()
                for dr in ("up", "down"):
                    rows = np.nonzero(D.direction == dr)[0]
                    rows = rows[np.argsort(D.trade[rows], kind="stable")]
                    assert collections.Counter(slid[d][m][rows]) == collections.Counter(real[d][m][rows])
                    k = max(int(len(rows) * share), 1)
                    assert (slid[d][m][rows][k:] == real[d][m][rows][:-k]).all()


def test_slide_0_counts_equal_the_codes_in_the_written_laying_over_the_readings_that_stand_once(made):
    l1, l2, l3, counts = made
    slid = pd.read_csv(l3 / "research-layers-slid.csv")
    listing = pd.read_csv(l2 / "research-layers-readings.csv")
    rep = set(listing[(listing.reading_number >= 0) & (listing.kind == "amount") & listing.same_fact_as.isna()].reading_number)
    t = pq.read_table(l2 / "research-layers-laid-amounts.parquet").to_pandas()
    t = t[t.reading_number.isin(rep)]
    for a, b in lay.PAIRS:
        got = collections.Counter(int(v) for lab in lay.AMOUNT_LABELS for v in t[f"found_{a}_here_{b}_{lab}"])
        s = slid[(slid.slide == 0) & (slid.kind == "amount") & (slid.found == int(a)) & (slid.here == int(b)) & slid.code.notna()]
        assert {int(r.code): int(r.laid_values) for r in s.itertuples()} == dict(got), (a, b)


def test_slides_are_made_and_a_slide_equal_to_the_real_results_would_be_said(made):
    l1, l2, l3, counts = made
    receipt = json.loads((l3 / "research-layers-guards-receipt.json").read_text())
    assert receipt["equal_to_the_real_results"]["0"] is True and receipt["equal_to_the_real_results"]["1"] is False and receipt["equal_to_the_real_results"]["2"] is False
    w = pd.read_csv(l3 / "research-layers-slid-words.csv")
    assert set(w.slide) == {0, 1, 2}
    for (s, d), grp in w.groupby(["slide", "trade_day"]):
        assert grp.cells.sum() == CELLS
    assert set(w[w.slide == 0].equal_to_the_real_results) == {"the real results"}


def test_the_own_facts_the_book_totals_are_the_sums_of_the_levels_on_every_trade_and_every_pair_counts_every_trade(made):
    l1, l2, l3, counts = made
    f = pd.read_csv(l3 / "research-layers-own-facts.csv")
    book = f[f["first"].str.startswith("book_")]
    assert len(book) == 12 and (book.trades_not_the_same == 0).all()
    assert ((f.trades_the_same + f.trades_not_the_same) == 50).all()
    assert (f["first"].str.startswith("calc-book_totals")).sum() >= 90      # laid side by side with the MBO counts: the same or not, counted as it is


def test_every_reading_has_its_reasons_by_name_or_none_named_and_the_slid_counts_leave_out_only_named_same_facts(made):
    l1, l2, l3, counts = made
    b = pd.read_csv(l3 / "research-layers-by-construction.csv", keep_default_na=False)
    listing = pd.read_csv(l2 / "research-layers-readings.csv")
    assert len(b) == (listing.reading_number >= 0).sum() == counts["research-layers-by-construction.csv"]
    one = dict(zip(b.reading, b.true_by_construction))
    assert "the program's own gap" in one["span since_trade_before_ended | ticks"] or "the stretch since the trade before ended" in one["span since_trade_before_ended | ticks"]
    assert "stands once" in one["outside once | x01_nymex_funds_net"]
    assert "20-second line" in one["clock_hour_eastern"]
    assert all(v for v in one.values())
    receipt = json.loads((l3 / "research-layers-guards-receipt.json").read_text())
    assert receipt["amount_readings_left_out_as_the_same_fact"] == int(((listing.kind == "amount") & listing.same_fact_as.notna()).sum())
    assert receipt["word_readings_left_out_as_the_same_fact"] == int(((listing.kind == "word") & listing.same_fact_as.notna()).sum())


def test_the_guards_refuse_to_write_into_the_rows(made):
    l1, l2, l3, counts = made
    with pytest.raises(ValueError):
        g.run(ROWS, l1, ROWS / DAYS[0] / "afterwards", slides=1, only_cells=1)


def test_Q8_a_skipped_own_fact_pair_writes_its_line_with_the_reason_and_is_counted(made):
    l1, l2, l3, counts = made
    days = {d: lay.Day(ROWS, l1, d) for d in DAYS}
    base = g.own_facts(days, None)
    days["20231002"].wide = days["20231002"].wide.drop(columns=["calc-book_totals.bid_added | change over last_20s"])     # change: one column of one trade day removed
    got = g.own_facts(days, None)
    assert len(got) == len(base)
    skipped = [r for r in got if r.get("skipped_because")]
    assert len(skipped) == 1 and skipped[0]["trade_day"] == "20231002" and "not a column" in skipped[0]["skipped_because"]
    assert skipped[0]["trades_the_same"] is None
    receipt = json.loads((l3 / "research-layers-guards-receipt.json").read_text())
    assert receipt["own_fact_pairs_skipped"] == 0
