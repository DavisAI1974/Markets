"""Checks of tools/decider/research_layers_laid.py (run 916, ticket 48, point L2) on the REAL stored files of the three research trade days: the stored cells file and the stored pre-birth
readings (all 1,091 cells on all three trade days), and the laying of L1's readings of the first 50 historic trades of each trade day (L1 is run here on those 50 trades, as
its own check does). No trade day is run whole. Second reads are plain (pandas)."""
import ast
import collections
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from tools.decider import research_layers as rl
from tools.decider import research_layers_laid as lay
from tools.decider import research_prebirth_combine as rpc

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = lay.DAYS
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "prebirth-combine").exists() and (ROWS / d / "crypto-ng-tick").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")
CELLS = ROWS / DAYS[0] / "afterwards" / "prebirth-combine" / "research-prebirth-combine-cells-by-trade-day.csv"


@pytest.fixture(scope="module")
def cells():
    return lay.select_cells(CELLS)


@pytest.fixture(scope="module")
def pieces_only():
    return {d: lay.Day(ROWS, None, d) for d in DAYS}


def test_the_cells_are_the_1091_of_the_brief_and_each_moves_toward_the_shortest_on_some_trade_days_and_the_longest_on_others(cells):
    assert len(cells) == 1091
    assert cells.cell_number.tolist() == list(range(1091))
    for d in DAYS:
        assert (cells[f"cell_and_base_alone_counts_{d}"].map(lambda s: sum(ast.literal_eval(s.split(" base ")[0]))) >= 15).all()
    assert all(set(r) == set(lay.MOVES) for r in cells[[f"moves_{d}" for d in DAYS]].itertuples(index=False))
    assert cells.length_measure.value_counts().to_dict() == {"seconds": 464, "ticks": 320, "trades": 307}
    assert cells.reading.nunique() == 148


def test_every_cell_rebuilt_from_the_stored_readings_gives_the_stored_counts_and_the_stored_word_on_every_trade_day(cells, pieces_only):
    for d in DAYS:
        D = pieces_only[d]
        for c in cells.itertuples():
            ia = lay.cell_trades(D, c)
            want = ast.literal_eval(getattr(c, f"cell_and_base_alone_counts_{d}").split(" base ")[0])
            th = D.thirds[c.length_measure]
            assert [int((th[ia] == j).sum()) for j in range(3)] == want, (d, c.cell_number)
            assert lay.moves_word(D, c, ia, D.thirds) == getattr(c, f"moves_{d}"), (d, c.cell_number)


def test_the_stored_unexplained_counts_are_the_ones_the_brief_names(pieces_only):
    assert [sum(1 for k, v in pieces_only[d].unexplained.items() if k[0] == "ticks" and v == "yes") for d in DAYS] == [208, 230, 115]
    assert [sum(1 for k, v in pieces_only[d].unexplained.items() if k[0] == "trades" and v == "yes") for d in DAYS] == [86, 106, 101]
    assert [sum(1 for k, v in pieces_only[d].unexplained.items() if k[0] == "seconds" and v == "yes") for d in DAYS] == [417, 409, 353]


def test_the_compare_codes_follow_the_floor_and_the_cross_multiplied_counts():
    f = lay.FLOOR
    a, b = np.array([f, f + 5, f - 1, 0]), np.array([2 * f, f + 5, 3 * f, 0])
    assert lay.compare(a, b, 20, 20).tolist() == [-1, 0, 9, 9]
    assert lay.compare(np.array([30]), np.array([10]), 40, 40).tolist() == [1]
    assert lay.compare(np.array([30]), np.array([10]), 0, 40).tolist() == [7]
    assert lay.compare(np.array([30]), np.array([10]), 40, 10).tolist() == [-1]     # 30 * 10 = 300 against 10 * 40 = 400: the laid trade day holds the larger share


@pytest.fixture(scope="module")
def laid(tmp_path_factory):
    folder = tmp_path_factory.mktemp("l1")
    rl.run(ROWS, folder, DAYS, 50)
    out = tmp_path_factory.mktemp("l2")
    made = lay.run(ROWS, folder, out, only_cells=40)
    return folder, out, made


def test_run_writes_every_table_and_the_lines_follow_from_the_readings(laid):
    folder, out, made = laid
    receipt = __import__("json").loads((out / "research-layers-laid-receipt.json").read_text())
    Ra, Rw = receipt["amount_readings"], receipt["word_readings"]
    assert made["research-layers-laid-amounts.parquet"] == 40 * Ra
    assert made["research-layers-exceptions-amounts.parquet"] == 40 * Ra
    w = pq.read_table(out / "research-layers-laid-words.parquet").to_pandas()
    assert all(set(w[w.cell_number == c].reading_number) >= set(range(Ra, Ra + Rw)) for c in range(40)), "every word reading has a row for every cell"
    assert (out / "research-layers-laid-READ-FIRST.txt").exists() and Rw > 50 and Ra > 10000
    listing = pd.read_csv(out / "research-layers-readings.csv")
    assert (listing.reading_number >= 0).sum() == Ra + Rw
    not_laid = listing[listing.reading_number < 0].not_laid
    assert not_laid.isin(["an identifier, not a figure", lay.KEY_REASON]).all()          # each set aside by a named reason
    assert (not_laid == "an identifier, not a figure").sum() >= 1          # the order number
    # EVERY key field of every one of the three kinds of line has its own line, with the kind of line it stands in: exactly what a plain read of the fixture's parquet schemas gives
    want = set()
    for d in DAYS:
        for kind, prefix, tail in (("wide", "", ""), ("book", "book | ", "-book"), ("mbo", "mbo | ", "-mbo")):
            want |= {(kind, prefix + c) for c in pq.read_schema(folder / f"research-layers-{d}{tail}.parquet").names if c in lay.LINE_KEY_FIELDS}
    keyed = listing[(listing.reading_number < 0) & (listing.not_laid == lay.KEY_REASON)]
    assert len(keyed) == len(want) and set(zip(keyed.group, keyed.reading)) == want
    assert {k for k, _n in want} == {"wide", "book", "mbo"}


def test_each_cell_and_reading_counts_the_trades_with_a_line_and_none_is_left_out(laid):
    folder, out, made = laid
    t = pq.read_table(out / "research-layers-laid-amounts.parquet").to_pandas()
    for d in DAYS:
        tot = sum(t[f"n_{lab}_{d}"] for lab in lay.AMOUNT_LABELS)
        assert (tot == t[f"trades_with_a_line_{d}"]).all()
    cells = pd.read_csv(out / "research-layers-cells.csv")
    for c in cells.itertuples():
        for d in DAYS:
            n = t[t.cell_number == c.cell_number][f"trades_with_a_line_{d}"].iloc[0]
            assert n + getattr(c, f"trades_without_a_line_{d}") == getattr(c, f"cell_trades_{d}")
    assert sum(cells[f"cell_trades_{d}"].sum() for d in DAYS) > 0


def test_the_laid_counts_equal_a_plain_pandas_read_of_the_layers_of_one_cell_and_reading(laid):
    folder, out, made = laid
    cells = pd.read_csv(out / "research-layers-cells.csv")
    t = pq.read_table(out / "research-layers-laid-amounts.parquet").to_pandas()
    listing = pd.read_csv(out / "research-layers-readings.csv")
    days = {d: lay.Day(ROWS, folder, d) for d in DAYS}
    checked = 0
    for name in ("clock_seconds_since_18_00_eastern_start_received", "span last_20s | ticks", "book | B | level 0 | size", "book | A | level 5 | orders",
                 "mbo | last_50_ticks | A B at the best joined | messages"):
        j = int(listing[listing.reading == name].reading_number.iloc[0])
        for c in cells.itertuples():
            for d in DAYS:
                D = days[d]
                ia = lay.cell_trades(D, pd.Series(c._asdict()))  if False else np.array([i for i in range(D.N) if D.P["direction"][i] == c.direction and D.P[rpc.BASE][i] == c.base_value and str(D.P[c.reading][i]) == str(c.reading_value)], int)
                ia = ia[D.has[ia]]
                if len(ia) == 0:
                    continue
                w = D.wide.set_index("trade")
                if name.startswith("book"):
                    side, lv, field = name.split(" | ")[1], int(name.split(" | ")[2].split()[1]), name.split(" | ")[3]
                    b = D.book[(D.book.side == side) & (D.book.level == lv)].set_index("trade")[field]
                    col = pd.Series({tr: b.get(tr, np.nan) for tr in w.index})
                elif name.startswith("mbo"):
                    key = name.split(" | ")
                    m = D.mbo[(D.mbo.span == key[1]) & ((D.mbo.action + " " + D.mbo.side + " " + D.mbo["where"] + " " + D.mbo.what_happened) == key[2])].set_index("trade")["messages"]
                    col = pd.Series({tr: float(m.get(tr, 0.0)) for tr in w.index})
                else:
                    col = w[name].astype(float)
                # three groups by place in the direction (plain): rank among the direction's trades with a line and a value, ties by trade number
                tr_all = D.trade[D.has]
                dirs = pd.Series({int(tr): D.direction[D.pos[int(tr)]] for tr in w.index})
                words = {}
                for dr in ("up", "down"):
                    v = col[(dirs == dr).reindex(col.index).fillna(False)].dropna().sort_index()
                    v = v.iloc[np.argsort(v.to_numpy(), kind="stable")]
                    n = len(v)
                    k = n // 3
                    for place, tr in enumerate(v.index, 1):
                        words[int(tr)] = "low" if place <= k else "high" if place > n - k else "middle"
                got = collections.Counter(words.get(int(D.trade[i]), "none") for i in ia)
                row = t[(t.cell_number == c.cell_number) & (t.reading_number == j)].iloc[0]
                assert {lab: int(row[f"n_{lab}_{d}"]) for lab in lay.AMOUNT_LABELS} == {lab: got.get(lab, 0) for lab in lay.AMOUNT_LABELS}, (name, c.cell_number, d)
                checked += 1
    assert checked >= 20


def test_the_pairs_are_set_side_by_side_only_where_the_cell_moves_the_other_way(laid):
    folder, out, made = laid
    cells = pd.read_csv(out / "research-layers-cells.csv")
    t = pq.read_table(out / "research-layers-laid-amounts.parquet").to_pandas()
    for c in cells.itertuples():
        sub = t[t.cell_number == c.cell_number]
        for a, b in lay.PAIRS:
            wa, wb = getattr(c, f"moves_{a}"), getattr(c, f"moves_{b}")
            vals = set(sub[f"found_{a}_here_{b}_low"].unique())
            if wa in lay.MOVES and wb in lay.MOVES and wa != wb:
                assert 8 not in vals
            else:
                assert vals == {8}
    assert {c for c in t.filter(like="found_").stack().unique()} <= {1, -1, 0, 9, 8, 7}


def test_the_exceptions_table_counts_equal_the_stored_unexplained_file(laid):
    folder, out, made = laid
    cells = pd.read_csv(out / "research-layers-cells.csv")
    e = pq.read_table(out / "research-layers-exceptions-amounts.parquet").to_pandas()
    days = {d: lay.Day(ROWS, folder, d) for d in DAYS}
    for c in cells.itertuples():
        for d in DAYS:
            D = days[d]
            ia = np.array([i for i in range(D.N) if D.P["direction"][i] == c.direction and D.P[rpc.BASE][i] == c.base_value and str(D.P[c.reading][i]) == str(c.reading_value)], int)
            ia = ia[D.has[ia]]
            u = [D.unexplained.get((c.length_measure, c.direction, int(D.trade[i]))) for i in ia]
            row = e[e.cell_number == c.cell_number].iloc[0]
            assert (row[f"trades_unexplained_{d}"], row[f"trades_explained_{d}"], row[f"trades_not_an_exception_{d}"]) == (u.count("yes"), u.count("no"), u.count(None))


def test_the_by_stretch_table_holds_each_cell_trade_once_in_each_kind_of_stretch(laid):
    folder, out, made = laid
    s = pq.read_table(out / "research-layers-by-stretch.parquet").to_pandas()
    cells = pd.read_csv(out / "research-layers-cells.csv")
    for c in cells.itertuples():
        for d in DAYS:
            n = getattr(c, f"cell_trades_{d}") - getattr(c, f"trades_without_a_line_{d}")
            sub = s[(s.cell_number == c.cell_number) & (s.trade_day == d)]
            for kind, g in sub.groupby("stretch_kind"):
                assert (g.shortest + g.middle + g.longest).sum() == n, (c.cell_number, d, kind)
            assert set(sub.cell_word_this_trade_day) <= {getattr(c, f"moves_{d}")}


def test_a_constant_reading_is_listed_as_constant_and_the_run_refuses_to_write_into_the_rows(laid, tmp_path):
    folder, out, made = laid
    const = pd.read_csv(out / "research-layers-constants.csv")
    assert (const.reading == "tick_is_trade_day_row").sum() >= 1 or (const.reading == "span last_50_ticks | cut_at_trade_day_start").sum() >= 1
    with pytest.raises(ValueError):
        lay.run(ROWS, folder, ROWS / DAYS[0] / "afterwards", only_cells=1)


def test_M0_the_read_first_says_both_counts_of_readings_148_names_and_501_by_measure_and_direction():
    assert "148 reading NAMES" in lay.READ_FIRST and "501" in lay.READ_FIRST and "338 by name and measure" in lay.READ_FIRST and "245 by name and direction" in lay.READ_FIRST


def test_Q6_every_one_of_the_5515_cells_is_listed_with_whether_it_is_laid_and_why_not(laid):
    folder, out, made = laid
    allc = pd.read_csv(out / "research-layers-cells-all.csv", dtype=str, keep_default_na=False)
    assert len(allc) == 5515
    laid_n = allc[allc.laid == "yes"]
    assert len(laid_n) == 1091 and (laid_n.why_not == "").all()
    no = allc[allc.laid == "no"]
    assert len(no) == 5515 - 1091 and (no.why_not != "").all()
    for d in DAYS:
        assert (allc[f"cell_trades_{d}"].astype(int) >= 0).all()
    under = no[no.why_not.str.contains("fewer than 15 trades")]
    for r in under.itertuples():
        assert any(int(getattr(r, f"cell_trades_{d}")) < 15 for d in DAYS)
    assert "main session's choice" in lay.READ_FIRST


def test_Q7_a_label_no_trade_of_a_cell_holds_has_its_row_with_count_0_so_every_cell_has_the_same_rows(laid):
    folder, out, made = laid
    w = pq.read_table(out / "research-layers-laid-words.parquet").to_pandas()
    per = w.groupby("cell_number").size()
    assert per.nunique() == 1 and len(per) == 40
    e = pq.read_table(out / "research-layers-exceptions-words.parquet").to_pandas()
    assert e.groupby("cell_number").size().nunique() == 1
    assert (w[[f"n_{d}" for d in DAYS]].sum(axis=1) == 0).any()


# ---------------------------------------------------------------------------------------------------------------- S1: what every reading tells about the DIRECTION a trade starts in
def test_S1_every_reading_and_value_has_a_row_up_against_down_each_trade_day_with_the_six_pairs(laid):
    folder, out, made = laid
    t = pq.read_table(out / "research-layers-direction.parquet").to_pandas()
    listing = pd.read_csv(out / "research-layers-readings.csv")
    receipt = __import__("json").loads((out / "research-layers-laid-receipt.json").read_text())
    Ra, Rw = receipt["amount_readings"], receipt["word_readings"]
    assert (t.kind == "amount").sum() == 4 * Ra and t[t.kind == "word"].reading_number.nunique() == Rw
    for d in DAYS:
        for r in t.itertuples():
            pass
        sums = t[t.kind == "amount"].groupby("reading_number")[[f"n_up_{d}", f"n_down_{d}"]].sum()
        assert (sums[f"n_up_{d}"] == t[f"trades_up_{d}"].iloc[0]).all() and (sums[f"n_down_{d}"] == t[f"trades_down_{d}"].iloc[0]).all()
    assert {c for c in t.filter(like="found_").stack().unique()} <= {1, -1, 0, 9, 7}
    assert "the middle" in lay.DIRECTION_NOTE and "placed among ALL the trade day's trades" in lay.DIRECTION_NOTE


def test_S1_the_amount_groups_are_placed_among_all_the_days_trades_of_both_directions_and_equal_a_plain_rank(laid):
    folder, out, made = laid
    t = pq.read_table(out / "research-layers-direction.parquet").to_pandas()
    listing = pd.read_csv(out / "research-layers-readings.csv")
    j = int(listing[listing.reading == "book | B | level 0 | size"].reading_number.iloc[0])
    for d in DAYS:
        D = lay.Day(ROWS, folder, d)
        b = D.book[(D.book.side == "B") & (D.book.level == 0)].set_index("trade")["size"]
        v = b.sort_index()
        v = v.iloc[np.argsort(v.to_numpy(), kind="stable")]
        n, k = len(v), len(v) // 3
        word = {int(tr): ("low" if p <= k else "high" if p > n - k else "middle") for p, tr in enumerate(v.index, 1)}
        up = [word[int(tr)] for tr in D.wide["trade"] if D.direction[D.pos[int(tr)]] == "up"]
        row = t[(t.reading_number == j)].set_index("value")
        for lab in ("low", "middle", "high"):
            assert int(row.loc[lab, f"n_up_{d}"]) == up.count(lab)
