"""Checks of tools/decider/research_layers_moves.py (run 916, ticket 48, JOB START: points T1 to T4) on the REAL stored files of the three research trade days. Light: the first 50 moves of each kind of one
trade day, or the stored move tables' own columns. No trade day is run whole. Second reads are plain (pandas / python)."""
import collections
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from tools.decider import research_layers as rl
from tools.decider import research_layers_moves as lm
from tools.decider import research_prebirth as pb

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
DAY = "20231002"
KINDS = ("run of the best bid", "run of the best ask", "trade leg")
pytestmark = pytest.mark.skipif(not all((ROWS / d / "research-threads").exists() and (ROWS / d / "crypto-ng-tick").exists() for d in DAYS), reason="the stored files of the three trade days are not on this machine")


def test_T1_the_moves_are_the_stored_ones_33131_36454_34337_by_kind_and_each_is_keyed_at_its_first_step():
    got = [lm.load_moves(ROWS / d, d) for d in DAYS]
    assert [len(g) for g in got] == [33131, 36454, 34337]
    assert collections.Counter(m["move"] for m in got[0]) == {"run of the best ask": 13680, "run of the best bid": 13332, "trade leg": 6119}
    m = got[0][10]
    assert m["onset_position_on_tape"] == m["first_step_position"] and m["side"] == ("buy" if m["direction"] == "up" else "sell")
    assert lm.JOB == "START"


@pytest.fixture(scope="module")
def sample():
    moves = lm.load_moves(ROWS / DAY, DAY)
    pick = lm.first_of_each_kind(moves, 50)
    return pick, lm.build_moves(ROWS, DAY, pick)


def test_T1_50_moves_of_each_kind_have_a_line_each_keyed_at_the_first_step_and_read_at_the_tick_before(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    assert len(pick) == 150 and len(wide) == 150 and aside == []
    assert collections.Counter(w["move_kind"] for w in wide) == {k: 50 for k in KINDS}
    for w in wide:
        assert w["tick_position_on_tape"] == w["onset_position_on_tape"] - 1 and w["book_matches_the_row_totals"] and w["carry_unseen_orders"] == 0


def test_T1_the_pre_birth_readings_at_the_tick_before_equal_a_plain_read_of_the_stored_line_tables(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    for name, f in (("dipole 60s", "lean-60s"), ("exhaustion 20s", "line-20s")):
        rows = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-{f}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pylist()
        for m, w in zip(pick, wide):
            before = [r for r in rows if r["moment_received_ns"] < m["onset_received_ns"] or (r["moment_received_ns"] == m["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < m["onset_position_on_tape"])]
            want = None if not before or before[-1]["nothing_traded"] else before[-1]["flow"]
            assert w[f"prebirth | {name} | at the tick before | value"] == want
            side = "none" if want in (None, 0) else ("own" if (want > 0) == (m["side"] == "buy") else "other")
            assert w[f"prebirth | {name} | at the tick before | side"] == side


def test_T1_every_reading_is_known_at_the_tick_the_same_readings_from_arrays_cut_at_the_tick_are_identical(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    pr = lm.PREP_CACHE["prep"]
    for k in (0, 3, 55, 99, 120, 149):
        tick, prev_end = pr.ticks[k]
        cut = ctx.cut(tick + 1)
        again = rl.wide_line(cut, k, tick, prev_end if prev_end is not None and prev_end <= tick else None, {c: wide[k][c] for c in wide[k] if c.startswith(("book_", "carry_"))})
        for c, v in again.items():
            if c in ("trade_before_had_ended_by_the_tick",):
                continue
            assert wide[k][c] == v or (v is None and wide[k][c] is None) or (isinstance(v, float) and np.isnan(v)), (k, c)
        extra = lm.prebirth_for(pr, cut, k, tick)
        for c, v in extra.items():
            assert wide[k][c] == v, (k, c)


def test_T3_second_and_third_steps_in_the_same_exchange_event_as_the_step_before_are_counted_from_the_stored_columns():
    t = lm.step_table(ROWS / DAY, DAY, only_first=300)
    assert len(t) == 300 and all(r["steps_in_all"] is None or r["steps_in_all"] >= 1 for r in t)
    rows = pq.read_table(rl.part_files(ROWS / DAY, "rows", DAY)[0], columns=["position_on_tape", "exchange_event"]).to_pandas().set_index("position_on_tape").exchange_event
    seen = 0
    for r in t:
        if r["second_step_position"] is not None:
            assert r["second_step_same_exchange_event"] == (rows[r["first_step_position"]] == rows[r["second_step_position"]])
            seen += 1
        else:
            assert r["steps_in_all"] in (1, None)
        if r["third_step_position"] is not None:
            assert r["third_step_same_exchange_event"] == (rows[r["second_step_position"]] == rows[r["third_step_position"]])
    assert seen > 30
    assert "further-research item 18" in lm.STEPS_NOTE and "finding 3" in lm.FIRST_STEP_NOTE


def test_T4_what_reading_at_tape_trades_where_no_move_starts_would_take_is_counted_from_the_stored_tables():
    c = lm.no_move_ticks(ROWS / DAY, DAY)
    assert c["tape_trades"] == 38127 and 0 < c["tape_trades_where_no_move_first_step_falls"] < c["tape_trades"]


@pytest.fixture(scope="module")
def start_laid(tmp_path_factory):
    layers = tmp_path_factory.mktemp("moves50")
    for d in DAYS:
        lm.run_day(ROWS, layers, d, first_of_each_kind_n=50)
    out = tmp_path_factory.mktemp("startlaid")
    got = lm.lay_start(layers, out, kinds=("trade leg",))
    return layers, out, got


def test_T2_every_group_has_every_reading_and_value_a_row_and_the_went_on_over_and_same_event_groups_add_up(start_laid):
    import pandas as pd
    layers, out, got = start_laid
    t = pq.read_table(out / "research-layers-start-laid.parquet").to_pandas()
    assert set(t.comparison) == {"took a second step against over at its first step", "took a third step against stopped at two"}
    assert set(t.state_kind) == {"all", *lm.STATES}
    for (kind, dr, comp, sk, sv), g in t.groupby(["move_kind", "move_direction", "comparison", "state_kind", "state_value"]):
        assert g.reading_number.nunique() == g.reading_number.max() + 1
    # second step: went on + over + same-event = every move of the direction whose end is known, each trade day
    for d in DAYS:
        md = lm.MoveDay(layers, d, "trade leg")
        known = sum(1 for i, r in enumerate(md.steps) if md.direction[i] == "up" and r["steps_in_all"] is not None)
        a, b, c = lm.groups_of(md, 2, "up")
        assert len(a) + len(b) + len(c) == known
        row = t[(t.move_kind == "trade leg") & (t.move_direction == "up") & (t.state_kind == "all") & t.comparison.str.startswith("took a second") & (t.kind == "amount")]
        one = row[row.reading_number == 0]
        assert int(one[f"n_went_on_{d}"].sum()) == len(a) and int(one[f"n_over_{d}"].sum()) == len(b) and int(one[f"n_same_event_{d}"].iloc[0]) == len(c)
    assert "Nothing warns BEFORE a move's first step" in lm.START_READ_FIRST and "finding 1" in lm.START_READ_FIRST and "item 18" in lm.START_READ_FIRST


def test_T2_a_state_inside_counts_only_the_moves_of_that_state_and_the_states_cover_the_whole(start_laid):
    import pandas as pd
    layers, out, got = start_laid
    t = pq.read_table(out / "research-layers-start-laid.parquet").to_pandas()
    base = t[(t.move_kind == "trade leg") & (t.move_direction == "down") & t.comparison.str.startswith("took a second") & (t.reading_number == 0) & (t.kind == "amount")]
    for d in DAYS:
        whole = int(base[base.state_kind == "all"][f"n_went_on_{d}"].sum()) + int(base[base.state_kind == "all"][f"n_over_{d}"].sum())
        for sk in lm.STATES:
            inside = int(base[base.state_kind == sk][f"n_went_on_{d}"].sum()) + int(base[base.state_kind == sk][f"n_over_{d}"].sum())
            assert inside == whole, (d, sk)                    # the three states of a kind cover every move of the whole
    assert (out / "research-layers-start-own-facts.csv").exists()


# ---------------------------------------------------------------------------------------------------------------- T5 the exhaustion line's SHAPE before a first step (job START; what it tells of direction: job DIRECTION)
def _plain_shape(m, rows, humps):
    """A plain read for one move: the last read of the 20-second line before the first step, the hump under way (the last hump that began at or before that read on the side of its sign), the hump before it."""
    before = [r for r in rows if r["moment_received_ns"] < m["onset_received_ns"] or (r["moment_received_ns"] == m["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < m["onset_position_on_tape"])]
    cur = before[-1] if before else None
    v = None if cur is None or cur["nothing_traded"] else cur["flow"]
    if v in (None, 0):
        return None, None
    side = "buy" if v > 0 else "sell"
    under = [h for h in humps if h["began_received_ns"] <= cur["moment_received_ns"] and h["side"] == side][-1:]
    return (under[0] if under else None), cur


def test_T5_the_hump_under_way_and_the_hump_before_equal_a_plain_read_of_the_stored_humps(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    rows = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pylist()
    humps = pq.read_table(ROWS / DAY / "research-threads" / f"research-humps-{DAY}.parquet", columns=["hump", "side", "began_received_ns", "ended_received_ns", "how_it_began", "how_it_ended", "length_seconds", "furthest_flow", "began_on"]).to_pylist()
    seen = 0
    for m, w in zip(pick, wide):
        h, cur = _plain_shape(m, rows, humps)
        key = "shape | hump under way at the tick before | "
        assert w[key + "yes or no"] == ("yes" if h else "no")
        if h:
            seen += 1
            assert h["ended_received_ns"] is None or h["ended_received_ns"] > cur["moment_received_ns"]            # the hump found is really still going: the stored end lies after the read
            assert w[key + "side"] == ("own" if (h["side"] == "buy") == (m["side"] == "buy") else "other")
            assert w[key + "how it began"] == h["how_it_began"] and w[key + "began on"] == h["began_on"]
            assert abs(w[key + "seconds so far"] - (cur["moment_received_ns"] - h["began_received_ns"]) / 1e9) < 1e9 and w[key + "ticks so far"] >= 1
            before = [x for x in humps if x["hump"] == h["hump"] - 1]
        else:
            before = [x for x in humps if x["ended_received_ns"] is not None and x["ended_received_ns"] <= (cur["moment_received_ns"] if cur else 0)][-1:]
        if before:
            assert w["shape | hump before | how it ended"] == before[0]["how_it_ended"] and w["shape | hump before | length seconds"] == before[0]["length_seconds"]
    assert seen > 30
    for span in rl.SPAN_NAMES:
        assert all(f"shape | crossings of zero | {span}" in w for w in wide)


def test_T5_the_crossings_of_zero_in_a_span_equal_a_plain_count_of_sign_changes_of_the_stored_reads(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    pr = lm.PREP_CACHE["prep"]
    rows = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pylist()
    for k in (3, 60, 120):
        tick, prev_end = pr.ticks[k]
        spans = rl.span_bounds(ctx, tick, prev_end)
        m = pick[k]
        for name in ("last_20s", "last_60s", "last_100_ticks"):
            lo, hi, _ = spans[name]
            if hi < lo:
                continue
            reads = [r for r in rows if r["moment_received_ns"] >= int(ctx.recv[lo]) and (r["moment_received_ns"] < m["onset_received_ns"] or (r["moment_received_ns"] == m["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < m["onset_position_on_tape"]))]
            signs = [1 if r["flow"] > 0 else -1 for r in reads if not r["nothing_traded"] and r["flow"] not in (None, 0)]
            assert wide[k][f"shape | crossings of zero | {name}"] == sum(1 for a, b in zip(signs, signs[1:]) if a != b), (k, name)


def test_T5_the_start_laying_carries_the_shape_readings_and_a_table_of_its_own_lays_up_against_down(start_laid):
    layers, out, got = start_laid
    t = pq.read_table(out / "research-layers-start-laid.parquet", columns=["reading"]).to_pandas()
    assert t.reading.str.startswith("shape | hump under way at the tick before").any() and t.reading.str.startswith("shape | crossings of zero").any()
    d = pq.read_table(out / "research-layers-start-direction.parquet").to_pandas()
    assert set(d.move_kind) == {"trade leg"} and set(d.state_kind) == {"all", *lm.STATES}
    assert d.reading.str.startswith("shape | hump under way").any()
    for dd in DAYS:
        md = lm.MoveDay(layers, dd, "trade leg")
        one = d[(d.state_kind == "all") & (d.kind == "amount") & (d.reading_number == 0)]
        assert int(one[f"n_up_{dd}"].sum()) == int((md.direction == "up").sum()) and int(one[f"n_down_{dd}"].sum()) == int((md.direction == "down").sum())
    assert "DIRECTION" in lm.SHAPE_NOTE


# ---------------------------------------------------------------------------------------------------------------- the command lines (T1 prints its counts, the laying has its own flag)
def test_the_T1_command_prints_each_files_lines_the_wall_clock_the_peak_memory_and_the_receipts_verdict(tmp_path, capsys):
    import json
    lm.main(["--rows-root", str(ROWS), "--out", str(tmp_path), "--days", DAY, "--first-of-each-kind", "5"])
    said = capsys.readouterr().out
    assert "lines" in said and "wall clock" in said and "peak memory" in said and "verdict" in said
    rec = json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())
    assert rec["lines"]["wide"] == 15 and rec["seconds"] > 0 and rec["peak_memory_mb"] > 0
    assert rec["verdict"].startswith("clean") and rec["moves_without_a_line"] == 0 and rec["carry_unseen_orders"] == 0 and rec["book_differs_from_the_rows_totals"] == 0


def test_the_laying_has_its_own_command_line_flag_one_trade_day_a_command_and_prints_its_counts_and_peak_memory(start_laid, tmp_path, capsys):
    layers, out, got = start_laid
    lm.main(["--lay-start", "--t1", str(layers), "--out", str(tmp_path), "--days", DAY, "--kinds", "trade leg"])
    said = capsys.readouterr().out
    assert "research-layers-start-laid.parquet" in said and "research-layers-start-direction.parquet" in said and "peak memory" in said
    t = pq.read_table(tmp_path / "research-layers-start-laid.parquet", columns=["reading"]).num_rows
    assert t > 0 and lm.lay.DAYS == DAYS            # the module's three trade days are put back after a one-day laying
