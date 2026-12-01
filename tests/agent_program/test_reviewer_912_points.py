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
