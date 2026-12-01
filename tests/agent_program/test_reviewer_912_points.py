"""Checks of the points M1 to M11 of reviewer run 912's one read (run 916, ticket 48): the research programs of builders 463 and 470 held to Greg's rules.
Real stored files of the three research trade days; light (the first trades of a trade day, text of the code)."""
import os
import re
from pathlib import Path

import pytest

from tools.decider import research_exhaustion_hold, research_pieces_joined, research_prebirth as pb, research_prebirth_combine, research_tick_reads as tr, research_uncovered_fires

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
HAVE = all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "combine").exists() for d in DAYS)
needs_files = pytest.mark.skipif(not HAVE, reason="the stored files of the three trade days are not on this machine")
SRC = Path(__file__).resolve().parents[2] / "tools" / "decider"


def test_M4_the_floor_is_one_note_in_one_place_and_says_what_the_code_does():
    assert "five times the number of values in all" in tr.FLOOR_NOTE
    assert pb.FLOOR_NOTE == tr.FLOOR_NOTE and pb.FLOOR == tr.FLOOR
    for name in ("research_prebirth", "research_tick_reads", "research_exhaustion_hold", "research_pieces_joined", "research_uncovered_fires"):
        text = (SRC / f"{name}.py").read_text()
        assert not re.search(r"fewer than (the floor of )?five (trades|fires) for each of", text), name


def _stored_lines(day="20231002"):
    from tools.decider import research_layers_laid as lay
    return lay.typed_lines(ROWS / day / "afterwards" / "prebirth" / f"research-prebirth-trades-{day}.csv")


@needs_files
def test_M1_the_laid_and_lean_files_of_the_start_hold_no_reading_placed_among_the_whole_days_trades_and_that_reading_has_a_file_named_known_only_afterwards():
    lines = _stored_lines()
    before = pb.laying({"20231002": lines})
    assert before and not any(pb.AM_DAY in r["reading"] for r in before)
    after = pb.laying({"20231002": lines}, afterwards=True)
    assert after and all(r["reading"].endswith(pb.AM_DAY) for r in after)
    # nothing dropped: the two layings together are every reading of the lines
    both = {r["reading"] for r in before} | {r["reading"] for r in after}
    assert both == set(pb.readings(lines[0], before_only=False))
    assert pb.AFTERWARDS_FILE_NOTE and "known only afterwards" in pb.AFTERWARDS_FILE_NOTE


def _light_trades(day):
    import pyarrow.parquet as pq
    arcs = {r["trade"]: r for r in pq.read_table(ROWS / day / "afterwards" / "exhaustion-shapes" / f"research-exhaustion-arcs-{day}.parquet", columns=["trade", "direction", "onset_received_ns"]).to_pylist()}
    prog = pq.read_table(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet", columns=["trade", "onset_position_on_tape"]).to_pylist()
    return [dict(arcs[p["trade"]], onset_position_on_tape=p["onset_position_on_tape"]) for p in prog]


@needs_files
def test_M2_the_start_read_of_the_line_is_placed_by_tape_position_as_the_tick_before_the_start_and_the_words_placed_among_the_day_are_named():
    import numpy as np
    import pyarrow.parquet as pq
    from tools.decider import research_combine as rc
    day = "20231002"
    trades = _light_trades(day)
    got = rc.after_the_start(ROWS / day, day, trades, 10)
    figure = got[rc.TAPE_SPEED + rc.FIGURE]
    line = pq.read_table(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{day}.parquet", columns=["moment_received_ns", "position_on_tape", "bought", "sold"]).to_pylist()
    reads = pb.Reads(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{day}.parquet")
    differ = 0
    for t, v in zip(trades, figure):
        ok = np.nonzero((reads.m < t["onset_received_ns"]) | ((reads.m == t["onset_received_ns"]) & (reads.pos >= 0) & (reads.pos <= t["onset_position_on_tape"])))[0]
        i = int(ok[-1]) if len(ok) else 0
        assert v == line[i]["bought"] + line[i]["sold"], t["trade"]
        old = max(int(np.searchsorted(reads.m, t["onset_received_ns"], "right")) - 1, 0)
        differ += old != i
    assert differ == 26                       # reviewer 912: 26 of 1,794 trades of 2023-10-02 read a line read lying after the start tick
    assert rc.words_placed_among_the_day(got) == {rc.early_name(10), rc.seconds_name(10), rc.TAPE_SPEED}
    assert "known only afterwards" in rc.WORDS_PLACED_NOTE and "known_only_afterwards" in rc.ORDER_WORD_COLUMN


def test_M3_a_mark_row_says_which_of_its_parts_are_known_at_the_mark_and_which_only_afterwards():
    from tools.decider import research_exhaustion_hold as eh
    src = (SRC / "research_exhaustion_hold.py").read_text()
    assert "known_at_the_tick" not in src
    for g in eh.GROUPS:
        w = eh.parts_known_at_the_mark(g)
        assert w["state_at_the_mark_known_at_the_mark"] == "yes" and w["quote_next_change_known"].startswith("only afterwards")
        assert w["group_known_at_the_mark"] == ("yes" if g in ("all trades", "the line with the trade at the mark") else "only afterwards: set by the hold pieces of the 32 over the whole trade")


def test_M5_the_exhaustion_hold_checks_hold_equality_with_the_plain_read():
    text = (Path(__file__).parent / "test_research_exhaustion_hold.py").read_text()
    assert ">= plain" not in text and "mine[s] == plain" in text and "mine[w] == plain[w]" in text


@needs_files
def test_M6_the_second_piece_rule_and_the_six_pair_cell_rule_are_laid_side_by_side_on_the_stored_files():
    import csv
    base = ROWS / "20231002" / "afterwards" / "prebirth-combine"
    sp = list(csv.DictReader(open(base / "research-prebirth-combine-second-pieces.csv")))
    six = list(csv.DictReader(open(base / "research-prebirth-combine-six-pairs.csv")))
    pairs = research_prebirth_combine.PAIRS
    by = {}
    for r in six:
        by.setdefault((r["length_measure"], r["direction"], r["reading"]), []).append(r)
    for r in sp:
        cells = by.get((r["length_measure"], r["direction"], r["reading"]), [])
        words = {p: [c[f"found_{p[0]}_here_{p[1]}"] for c in cells] for p in pairs}
        rule = all(research_prebirth_combine.SAME in words[p] and research_prebirth_combine.OTHER not in words[p] for p in pairs)
        assert (r["leans_the_same_way_on_all_six_pairs"] == "yes") == rule
    # the two rules differ in what they hold: a reading can qualify with no single cell the same on all six pairs
    cell_all_six = {k for k, cells in by.items() if any(c["leans_the_same_way_on_all_six_pairs"] == "yes" for c in cells)}
    qualifying = {(r["length_measure"], r["direction"], r["reading"]) for r in sp if r["leans_the_same_way_on_all_six_pairs"] == "yes"}
    assert len(cell_all_six) > 0 and len(qualifying) > 0         # both are written; the two rules are laid side by side and each reading's own count is in the second-pieces file
    assert "cells_leaning_the_same_way_on_all_six_pairs" in research_prebirth_combine.SECOND_PIECE_COLUMNS


@needs_files
def test_M7_the_trades_of_the_cells_not_laid_for_the_base_s_own_fact_or_no_gap_are_counted_and_written():
    from tools.decider import research_layers_laid as lay
    import collections
    day = "20231002"
    lines = lay.typed_lines(ROWS / day / "afterwards" / "prebirth" / f"research-prebirth-trades-{day}.csv")
    P = research_prebirth_combine.build_pieces(lines)
    got = research_prebirth_combine.not_laid_counts({day: P}, [research_prebirth_combine.BASE])
    plain = collections.Counter()
    for name, col in P.items():
        if isinstance(col, list):
            for dr, v in zip(P["direction"], col):
                if v in (research_prebirth_combine.CANNOT, research_prebirth_combine.NOT_LAID):
                    plain[(name, dr, v)] += 1
    mine = {(r["reading"], r["direction"], r["why_not_laid"]): r["trades"] for r in got if r["trade_day"] == day}
    assert plain and mine == dict(plain)


def test_M8_the_middle_is_said_beside_the_two_ends_and_the_read_first_says_the_word_is_made_from_the_two_ends():
    assert research_prebirth_combine.middle_word([5, 20, 5], [10, 0, 10]) == "the middle holds more of the cell's trades than the base's split does"
    assert research_prebirth_combine.middle_word([10, 5, 10], [10, 10, 10]) == "the middle holds fewer of the cell's trades than the base's split does"
    assert research_prebirth_combine.middle_word([10, 10, 10], [20, 20, 20]) == "the middle holds the same share as the base's split does"
    assert any("two ends only" in c for c in research_prebirth_combine.CAUTIONS)


@needs_files
def test_M9b_a_third_piece_is_made_for_every_second_piece_with_the_count_of_pairs_it_carries_on_beside_it():
    import csv
    sp = list(csv.DictReader(open(ROWS / "20231002" / "afterwards" / "prebirth-combine" / "research-prebirth-combine-second-pieces.csv")))
    qual = {(r["length_measure"], r["direction"], r["reading"]): r["leans_the_same_way_on_all_six_pairs"] == "yes" for r in sp}
    assert any(not q for q in qual.values()) and any(qual.values())
    assert research_prebirth_combine.second_pieces_for_third(qual) == sorted({k[2] for k in qual})


@needs_files
def test_M9_every_reading_is_laid_on_every_other_trade_day_every_candidate_is_written_and_a_tie_leans_to_neither_result(tmp_path):
    from tools.decider import research_combine as rc
    from tools.decider import research_layers_laid as lay
    import numpy as np
    P, an = {}, {}
    for d in ("20231002", "20231003"):
        P[d] = research_prebirth_combine.build_pieces(lay.typed_lines(ROWS / d / "afterwards" / "prebirth" / f"research-prebirth-trades-{d}.csv"))
        an[d] = research_prebirth_combine.analyse(P[d], [research_prebirth_combine.BASE])
    o = an["20231002"]["order"]["ticks"]["up"]
    assert len(o["ordered"]) > rc.LISTED and len(o["ordered_cells"]) == len(o["ordered"])
    research_prebirth_combine.write_order_json(tmp_path, "20231002", "t", [research_prebirth_combine.BASE], an["20231002"])
    value = [" & ".join(P["20231003"][x][t] for x in [research_prebirth_combine.BASE]) for t in range(len(P["20231003"]["trade"]))]
    laid = rc.lay_order(P["20231003"], [research_prebirth_combine.BASE], value, None, tmp_path, "t")
    sel = [r for r in laid if r["length_measure"] == "ticks" and r["direction"] == "up"]
    with_cells = [(i, r["reading"]) for i, r in enumerate(o["ordered_cells"], 1) if r["cells"]]
    assert {r["reading"] for r in sel} == {n for _i, n in with_cells} and {r["rank_found"] for r in sel} == {i for i, _n in with_cells}
    # a tie leans to neither result
    assert rc._lean_cells([["a", 5, 5]]) == {("a",): 2}
    src = (SRC / "research_combine.py").read_text()
    assert "next_four" not in src and "candidates_32_list" in src


def test_M10_a_group_whose_lines_hold_one_result_is_written_with_that_word():
    src = (SRC / "research_split.py").read_text()
    assert "if on and ended:" not in src
    assert 'one_result' in src and "the group holds one result only" in src


def test_M11_the_two_ways_of_counting_ticks_are_named_beside_each_other():
    from tools.decider import research_combine as rc
    note = rc.TWO_TICK_COUNTS_NOTE
    assert "mark" in note and "rows gate" in note and "ALL stored rows" in note and "third_by_ticks" in note
    src = (SRC / "research_combine.py").read_text()
    assert src.count("two_tick_counts=TWO_TICK_COUNTS_NOTE") == 2
