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
