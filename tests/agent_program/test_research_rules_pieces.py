"""Checks of tools/decider/research_rules_pieces.py (run 470 P5) on the REAL stored rules-say table of trade day 2023-10-02, its historic trades, the stored
combine pieces and the platform's rule files (/home/user/paper-trading-platform at 467f2b3). A plain second read of the stored table is made in the check."""
import csv
import glob
import json
import os
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_rules_pieces as rp

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAY = ROWS / "20231002"
PLATFORM = rp.PLATFORM
pytestmark = pytest.mark.skipif(not ((DAY / "afterwards" / "rules-say").exists() and (DAY / "afterwards" / "combine").exists() and PLATFORM.exists()),
                                reason="the stored rules-say table and combine pieces of 20231002 or the platform checkout are not on this machine")


@pytest.fixture(scope="module")
def got():
    return rp.read(DAY)


def test_the_pieces_are_named_from_the_rule_files_and_a_kind_not_said_says_so(got):
    kinds = got[0]
    files = {json.load(open(f))["id"]: json.load(open(f)) for f in glob.glob(str(PLATFORM / "paper_platform" / "rules" / "*.json"))}
    assert len(files) == 32 and len(kinds) == 96
    by = {(r["rule"], r["table_column"]): r for r in kinds}
    for rid, d in files.items():
        if d["role"] == "entry":
            assert by[(rid, "fires")]["kind"] == by[(rid, "armed")]["kind"] == "entry"
        else:
            want = {"exit": "exit", "hold": "hold"}.get(d["when_confirmed"], rp.NOT_SAID)
            assert by[(rid, "fires")]["kind"] == want
    assert {r["rule"] for r in kinds if r["table_column"] == "fires" and r["kind"] == "hold"} == {"CX11", "CX12"}
    assert {r["rule"] for r in kinds if r["table_column"] == "fires" and r["kind"] == "exit"} == {"CX05", "CX06"}
    assert {r["rule"] for r in kinds if r["table_column"] == "fires" and r["kind"] == rp.NOT_SAID} == {"CX13", "CX14"}
    assert {r["rule"] for r in kinds if r["table_column"] == "closes" and r["kind"] == rp.NOT_SAID} == {"CX05", "CX06"}
    assert sum(r["kind"] == "entry" for r in kinds if r["table_column"] == "fires") == 26
    assert all(r["taken_from_the_file"] for r in kinds)


@pytest.fixture(scope="module")
def plain():
    """A plain second read: the stored table's words per rule and the trades' start and end tick indexes."""
    table, names, trades, _s = rp.load(DAY)
    pos, rec = table.column("position_on_tape").to_numpy(), table.column("received_time_ns").to_numpy()
    first = [int(np.searchsorted(pos, t["onset_position_on_tape"])) for t in trades]
    last = [int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
            else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1 for t in trades]
    return dict(table=table, trades=trades, first=first, last=last, n=len(pos))


def test_the_map_counts_equal_a_plain_read_and_the_parts_cover_every_tick_of_a_trade(got, plain):
    _k, mp, _l, _r = got
    fires = lambda rule: plain["table"].column(f"{rule}__fires").to_pylist()
    for rule in ("CL03", "CX11"):
        w = fires(rule)
        inside = sum(sum(x != "none" for x in w[a:b + 1]) for a, b in zip(plain["first"], plain["last"]))
        mine = sum(int(r["speaks"]) for r in mp if r["rule"] == rule and r["table_column"] == "fires" and r["part"] in rp.PARTS[1:])
        assert inside == mine, rule
        mine_open = sum(int(r["speaks"]) for r in mp if r["rule"] == rule and r["table_column"] == "fires" and r["part"] in rp.PARTS[2:5])
        assert mine_open == sum(sum(x != "none" for x in w[a + 1:b]) for a, b in zip(plain["first"], plain["last"]))
    start = {r["rule"]: int(r["speaks"]) for r in mp if r["table_column"] == "fires" and r["part"] == "start tick"}
    assert sum(start.values()) == 155 and (start["CX11"], start["CX12"], start["CX13"], start["CX14"]) == (35, 30, 41, 42)
    assert sum(int(r["speaks"]) for r in mp if r["table_column"] == "fires" and r["part"] == rp.NONE_OPEN) == 8605       # the same as research_rules_coverage
    for r in mp:                                        # the side counts never exceed the speaks, except buy+sell (both sides) which is rare
        if r["part"] != rp.NONE_OPEN:
            assert int(r["on_the_trades_side"]) <= int(r["speaks"]) and int(r["against_the_trades_side"]) <= int(r["speaks"])


def test_each_trade_has_one_line_and_the_trades_with_a_piece_on_their_side_equal_a_plain_count(got, plain):
    _k, _m, lines, receipt = got
    assert receipt["trades_ending_at_the_tick_the_next_starts"] == 1329 and receipt["trades"] == 1794 and "both counted" in receipt["how_a_trade_is_open"]
    assert len(lines) == 1794 and [l["trade"] for l in lines] == [t["trade"] for t in plain["trades"]]
    assert all(l["third_by_ticks"] in ("shortest", "middle", "longest") and l["kind_of_ending"] for l in lines)
    w = {r: plain["table"].column(f"{r}__fires").to_pylist() for r in ("CX11", "CX12")}
    n = 0
    for t, a, b, l in zip(plain["trades"], plain["first"], plain["last"], lines):
        want = any(t["side"] in w[r][i].split("+") for r in w for i in range(a + 1, b))
        have = any(l[f"hold_pieces_on_its_side_open_{p}_part"] for p in ("first", "middle", "last"))
        assert want == have
        n += want
    assert n == sum(1 for l in lines if any(l[f"hold_pieces_on_its_side_open_{p}_part"] for p in ("first", "middle", "last"))) > 0
    # the first exit piece on its side: 0 means at the end tick; blank means none after the start tick
    assert all(l["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] == "" or l["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] >= 0 for l in lines)


def test_the_files_are_written_to_a_folder_and_one_inside_the_daily_files_is_refused(tmp_path):
    made = rp.run(DAY, tmp_path / "o")
    assert made == {"research-pieces-of-the-32.csv": 96, "research-pieces-map-20231002.csv": 672, "research-pieces-trades-20231002.csv": 1794}
    with pytest.raises(checks.CheckFailed):
        rp.run(DAY, DAY / "afterwards" / "x")


def test_the_three_headline_counts_are_fields_of_the_output_and_the_receipt_says_how_a_close_has_its_side(got):
    _k, _m, lines, receipt = got
    assert all(l[f] in ("yes", "no") for l in lines for f in ("entry_on_its_side_at_or_before_the_start", "hold_on_its_side_while_open",
                                                              "exit_on_its_side_in_the_last_part_or_at_the_end_tick", "exit_on_its_side_in_any_part_or_at_the_end_tick",
                                                              "all_three_on_its_side_headline"))
    assert sum(l["entry_on_its_side_at_or_before_the_start"] == "yes" for l in lines) == 52 and sum(l["hold_on_its_side_while_open"] == "yes" for l in lines) == 156
    assert sum(l["exit_on_its_side_in_the_last_part_or_at_the_end_tick"] == "yes" for l in lines) == 1128 and sum(l["all_three_on_its_side_headline"] == "yes" for l in lines) == 6
    assert sum(l["exit_on_its_side_in_any_part_or_at_the_end_tick"] == "yes" for l in lines) > 1128
    assert "the union of that rule's fires since its previous close" in receipt["how_a_closes_side_is_decided"] and "buy+sell" in receipt["how_a_closes_side_is_decided"]
