"""Checks of tools/decider/research_layers_moves.py (run 916, ticket 48, JOB START: points T1 to T4) on the REAL stored files of the three research trade days. Light: the first 50 moves of each kind of one
trade day, or the stored move tables' own columns. No trade day is run whole. Second reads are plain (pandas / python)."""
import collections
import fnmatch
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
Y1, Y2 = "at the tick before the first step", "just before the first step"
SRC = Path(__file__).resolve().parents[2] / "tools" / "decider"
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
            assert w[f"prebirth | {name} | just before the first step | value"] == want
            side = "none" if want in (None, 0) else ("own" if (want > 0) == (m["side"] == "buy") else "other")
            assert w[f"prebirth | {name} | just before the first step | side"] == side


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
    t = pq.read_table(out / "afterwards" / "research-layers-start-laid.parquet").to_pandas()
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
    t = pq.read_table(out / "afterwards" / "research-layers-start-laid.parquet").to_pandas()
    base = t[(t.move_kind == "trade leg") & (t.move_direction == "down") & t.comparison.str.startswith("took a second") & (t.reading_number == 0) & (t.kind == "amount")]
    for d in DAYS:
        whole = int(base[base.state_kind == "all"][f"n_went_on_{d}"].sum()) + int(base[base.state_kind == "all"][f"n_over_{d}"].sum())
        for sk in lm.STATES:
            inside = int(base[base.state_kind == sk][f"n_went_on_{d}"].sum()) + int(base[base.state_kind == sk][f"n_over_{d}"].sum())
            assert inside == whole, (d, sk)                    # the three states of a kind cover every move of the whole
    assert (out / "afterwards" / "research-layers-start-own-facts.csv").exists()


# ---------------------------------------------------------------------------------------------------------------- T5 the exhaustion line's SHAPE before a first step (job START; what it tells of direction: job DIRECTION)
def _plain_shape(m, rows, humps):
    """A plain read for one move: the last read of the 20-second line before the first step; the hump under way is the last hump that began at or before that read, kept where the line's side is its side and every
    read of the line from its beginning to the read is on that side (the stored end of a hump is not read)."""
    before = [r for r in rows if r["moment_received_ns"] < m["onset_received_ns"] or (r["moment_received_ns"] == m["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < m["onset_position_on_tape"])]
    cur = before[-1] if before else None
    v = None if cur is None or cur["nothing_traded"] else cur["flow"]
    if v in (None, 0):
        return None, cur
    side = "buy" if v > 0 else "sell"
    last = [h for h in humps if h["began_received_ns"] <= cur["moment_received_ns"]][-1:]
    if not last or last[0]["side"] != side:
        return None, cur
    reads = [r for r in before if r["moment_received_ns"] >= last[0]["began_received_ns"]]
    if any(r["nothing_traded"] or r["flow"] in (None, 0) or (r["flow"] > 0) != (v > 0) for r in reads):
        return None, cur
    return last[0], cur



def _plain_runs(rows):
    """Plain, in the line's own order of reads: the runs of one side of the stored line (an empty or zero flow is no side): (first read, one past the last read)."""
    side = lambda r: 0 if r["nothing_traded"] or r["flow"] in (None, 0) else (1 if r["flow"] > 0 else -1)
    runs, i, n = [], 0, len(rows)
    while i < n:
        s_ = side(rows[i])
        if s_ == 0:
            i += 1
            continue
        j = i
        while j + 1 < n and side(rows[j + 1]) == s_:
            j += 1
        runs.append((i, j + 1))
        i = j + 1
    return runs


def _plain_read_before(rows, m):
    ok = [j for j, r in enumerate(rows) if r["moment_received_ns"] < m["onset_received_ns"] or (r["moment_received_ns"] == m["onset_received_ns"] and r["position_on_tape"] is not None and r["position_on_tape"] < m["onset_position_on_tape"])]
    return ok[-1] if ok else -1


def _plain_read_at_tick(rows, tick_recv, tick_pos):
    ok = [j for j, r in enumerate(rows) if r["moment_received_ns"] < tick_recv or (r["moment_received_ns"] == tick_recv and r["position_on_tape"] is not None and 0 <= r["position_on_tape"] <= tick_pos)]
    return ok[-1] if ok else -1


def test_T5_the_hump_under_way_and_the_hump_before_equal_a_plain_read_in_the_lines_own_order_for_both_reads_with_no_way_out(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    rows = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pylist()
    humps = pq.read_table(ROWS / DAY / "research-threads" / f"research-humps-{DAY}.parquet", columns=["hump", "how_it_began", "how_it_ended", "length_seconds", "began_on"]).to_pylist()
    runs = _plain_runs(rows)
    assert len(runs) == len(humps) == 4459                     # each stored hump is one run of the line, in order (the plain read matches them by order)
    seen = 0
    for m, w in zip(pick, wide):
        for label, i in ((Y2, _plain_read_before(rows, m)), (Y1, _plain_read_at_tick(rows, w["tick_received_ns"], w["tick_position_on_tape"]))):
            under = [k for k, (a, b) in enumerate(runs) if a <= i < b]
            assert w[f"shape | hump under way {label} | yes or no"] == ("yes" if under else "no"), (m["trade"], label)
            if under:
                seen += 1
                assert w[f"shape | hump under way {label} | how it began"] == humps[under[0]]["how_it_began"] and w[f"shape | hump under way {label} | began on"] == humps[under[0]]["began_on"]
                before = under[0] - 1                           # the hump before the one under way is the run before it
            else:
                ended = [k for k, (a, b) in enumerate(runs) if b <= i]
                before = ended[-1] if ended else -1             # the last run that ended at or before the read
            if before >= 0:
                assert w[f"shape | hump before {label} | how it ended"] == humps[before]["how_it_ended"] and w[f"shape | hump before {label} | length seconds"] == humps[before]["length_seconds"], (m["trade"], label)
            else:
                assert w[f"shape | hump before {label} | how it ended"] is None
    assert seen > 100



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
            assert wide[k][f"shape | crossings of zero just before the first step | {name}"] == sum(1 for a, b in zip(signs, signs[1:]) if a != b), (k, name)


def test_T5_the_start_laying_carries_the_shape_readings_and_a_table_of_its_own_lays_up_against_down(start_laid):
    layers, out, got = start_laid
    t = pq.read_table(out / "afterwards" / "research-layers-start-laid.parquet", columns=["reading"]).to_pandas()
    assert t.reading.str.startswith("shape | hump under way at the tick before").any() and t.reading.str.startswith("shape | crossings of zero").any()
    d = pq.read_table(out / "afterwards" / "research-layers-start-direction.parquet").to_pandas()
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
    t = pq.read_table(tmp_path / "afterwards" / "research-layers-start-laid.parquet", columns=["reading"]).num_rows
    assert t > 0 and lm.lay.DAYS == DAYS            # the module's three trade days are put back after a one-day laying


# ---------------------------------------------------------------------------------------------------------------- reviewer 912's points Q1 to Q15 and S-A, S-B on the START programs
def test_Q1_the_states_name_says_at_the_tick_before_as_its_value_and_the_read_first_do():
    assert all("at the tick before the first step" in s for s in lm.STATES) and not any(s.endswith("at the first step") for s in lm.STATES)


def test_Q2_Q3_no_stored_end_and_no_walk_back_in_the_readings_and_the_humps_are_proved_in_order_at_load():
    import inspect
    src = inspect.getsource(lm.shape_for)
    assert "ended_received_ns" not in src and "hump_ended" not in src and "j -= 1" not in src
    humps = lm.load_humps(ROWS / DAY, DAY)                     # the load proved them (it refuses to run if not)
    assert lm.prove_humps_in_order(humps, DAY) == len(humps) == 4459
    bad = [dict(h) for h in humps]
    bad[5]["began_received_ns"] = bad[4]["ended_received_ns"] - 1                       # change: hump 5 begins one nanosecond before hump 4 ends
    with pytest.raises(ValueError, match="begins before"):
        lm.prove_humps_in_order(bad, DAY)
    bad = [dict(h) for h in humps]
    bad[7]["side"] = "up"                                                               # change: a side word that is not buy or sell
    with pytest.raises(ValueError, match="not buy or sell"):
        lm.prove_humps_in_order(bad, DAY)


def test_Q4_ticks_so_far_is_never_below_one_where_a_hump_is_under_way(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    n = 0
    for w in wide:
        if w["shape | hump under way at the tick before the first step | yes or no"] == "yes":
            n += 1
            assert w["shape | hump under way at the tick before the first step | ticks so far"] >= 1 and w["shape | hump under way at the tick before the first step | seconds so far"] >= 0
        else:
            assert w["shape | hump under way at the tick before the first step | ticks so far"] is None
    assert n > 30


def test_Q5_Q6_a_steps_row_is_proved_found_the_count_rule_is_two_or_more_one_key_and_the_moment_is_set_beside_the_stored_one():
    steps = lm.step_table(ROWS / DAY, DAY, only_first=6000)
    got = lm.step_agreement(steps)
    assert set(got) == set(lm.KINDS)
    for kind, c in got.items():
        assert c["differ"] == 0 and c["agree"] > 100 and c["second_step_rows_not_found"] == 0 and c["third_step_rows_not_found"] == 0, (kind, c)
    for r in steps:
        if r["third_step_position"] is not None:
            assert r["second_step_position"] is not None and r["third_step_position"] >= r["second_step_position"]
            if r["third_step_position"] == r["second_step_position"]:
                assert r["third_step_same_exchange_event"] is True        # both in one row: the same exchange event
    import inspect
    src = inspect.getsource(lm.step_table)
    assert "n >= step" in src and "d.get(m[" not in src and "STEP_KEY" in src


def test_Q7_to_Q10_Q11_nothing_falls_away_without_a_file_and_what_is_known_afterwards_is_in_its_own_folder(tmp_path):
    import json
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    assert (tmp_path / f"research-layers-moves-{DAY}-set-aside.csv").exists()
    assert (tmp_path / "afterwards" / f"research-moves-open-at-the-end-{DAY}.csv").exists()
    t4 = json.loads((tmp_path / "afterwards" / f"research-layers-moves-{DAY}-no-move-ticks.json").read_text())
    assert not (tmp_path / f"research-layers-moves-{DAY}-no-move-ticks.json").exists()
    assert t4["tape_trades"] == 38127 and t4["tape_trades_where_no_move_first_step_falls"] == 32008
    assert (tmp_path / "afterwards" / f"research-moves-steps-{DAY}.parquet").exists() and not (tmp_path / f"research-moves-steps-{DAY}.parquet").exists()
    assert not [f for f in tmp_path.iterdir() if f.is_file() and f.name.startswith(("research-moves-steps", "research-layers-start"))]
    rows = (tmp_path / "afterwards" / f"research-moves-open-at-the-end-{DAY}.csv").read_text().splitlines()
    assert len(rows) == 1 + 3 * 2
    rec = json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())
    assert "second_step_moment_against_the_stored_one" not in json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())
    after = json.loads((tmp_path / "afterwards" / f"research-layers-moves-{DAY}-receipt-afterwards.json").read_text())
    assert set(after["second_step_moment_against_the_stored_one"]) == set(lm.KINDS) and "no_move_ticks" in after and "moves_open_at_the_end" in after
    assert json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())["hump_reads_proved_not_empty_zero_or_on_the_other_side"] > 0


def test_Q12_a_side_with_no_best_quote_is_its_own_word_of_the_size_state(start_laid):
    layers, out, got = start_laid
    md = lm.MoveDay(layers, DAY, "trade leg")
    assert set(md.size_state) <= set(lm.STATE_VALUES[lm.STATES[0]])
    b0 = md.book[md.book.level == 0].set_index(["trade", "side"])["size"]
    for t, w in zip(md.trade, md.size_state):
        bid, ask = b0.get((t, "B")), b0.get((t, "A"))
        if bid is not None and ask is not None:
            assert w == ("equal" if bid == ask else "bid larger" if bid > ask else "ask larger")


def test_Q15_the_unseen_trade_day_is_refused_by_name_in_every_program(tmp_path):
    from tools.decider import research_layers_guards as g
    from tools.decider import research_layers_laid as lay
    for call in (lambda: rl.run(ROWS, tmp_path / "a", ("20231018",)), lambda: lm.run_day(ROWS, tmp_path / "b", "20231018"), lambda: lm.lay_start(tmp_path, tmp_path / "c", trade_days=("20231018",)),
                 lambda: lm.main(["--rows-root", str(ROWS), "--out", str(tmp_path / "d"), "--days", "20231018"]), lambda: lm.MoveDay(tmp_path, "20231018", "trade leg"),
                 lambda: lm.lay_group_day(tmp_path, tmp_path / "e", "20231018", "trade leg"), lambda: lm.lay_merge(tmp_path, tmp_path / "f", trade_days=("20231018",)),
                 lambda: lay.Day(ROWS, tmp_path, "20231018")):
        with pytest.raises(ValueError, match="2023-10-18 is refused by name"):
            call()


def test_S_A_every_own_or_other_reading_is_also_written_in_the_tapes_own_words(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    for m, w in zip(pick, wide):
        for name, lab in (("dipole 60s", "at the tick before the first step"), ("exhaustion 20s", "at the tick before the first step"), ("dipole 60s", "just before the first step"), ("exhaustion 20s", "just before the first step")):
            key = f"prebirth | {name} | {lab} | side"
            assert w[key + " in the tape's words"] in ("buy", "sell", "none")
            assert (w[key] == "none") == (w[key + " in the tape's words"] == "none")
            if w[key] != "none":
                assert (w[key] == "own") == (w[key + " in the tape's words"] == m["side"])
        if w["prebirth | the trade leg under way at the tick before | direction"] is not None:
            assert w["prebirth | the trade leg under way at the tick before | direction in the tape's words"] in ("up", "down")
        for lab in ("at the tick before the first step", "just before the first step"):
            yk = f"shape | hump under way {lab} | "
            if w[yk + "yes or no"] == "yes":
                assert (w[yk + "side"] == "own") == (w[yk + "side in the tape's words"] == m["side"])
    assert "THE KEY" in lm.START_READ_FIRST and "known at the FIRST STEP" in lm.START_READ_FIRST


def test_S_B_U3_and_V2_one_table_of_EVERY_column_of_EVERY_file_by_when_its_value_is_known(tmp_path, monkeypatch):
    import csv
    import json
    monkeypatch.setattr(lm, "CHUNK", 4)                       # four parts of the sample: the book's and the MBO's columns are taken from the files' own schemas over every part
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    rows = list(csv.DictReader(open(tmp_path / "columns-by-when-known.csv")))
    by = {}
    for r in rows:
        by.setdefault(r["file"], {})[r["column"]] = (r["when its value is known"], r["note"])
    union = lambda pat: list(dict.fromkeys(c for f in sorted(tmp_path.glob(pat)) for c in pq.read_schema(f).names))
    assert len(list(tmp_path.glob(f"research-layers-moves-{DAY}-part*.parquet"))) == 4
    assert set(by["research-layers-moves-<day>-part*.parquet"]) == set(union(f"research-layers-moves-{DAY}-part*.parquet"))
    assert set(by["research-layers-moves-<day>-book-part*.parquet"]) == set(union(f"research-layers-moves-{DAY}-book-part*.parquet"))
    assert set(by["research-layers-moves-<day>-mbo-part*.parquet"]) == set(union(f"research-layers-moves-{DAY}-mbo-part*.parquet"))
    assert set(by["afterwards/research-moves-steps-<day>.parquet"]) == set(pq.read_schema(tmp_path / "afterwards" / f"research-moves-steps-{DAY}.parquet").names)
    assert set(by["afterwards/research-moves-open-at-the-end-<day>.csv"]) == set(lm.OPEN_AT_THE_END_COLUMNS)
    assert set(by["research-layers-moves-<day>-set-aside.csv"]) == set(next(csv.reader(open(tmp_path / f"research-layers-moves-{DAY}-set-aside.csv"))))
    assert set(by["research-layers-moves-<day>-receipt.json"]) == set(json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text()))
    assert set(by["afterwards/research-layers-moves-<day>-receipt-afterwards.json"]) == set(json.loads((tmp_path / "afterwards" / f"research-layers-moves-{DAY}-receipt-afterwards.json").read_text()))
    assert set(by["afterwards/research-layers-moves-<day>-no-move-ticks.json"]) == set(json.loads((tmp_path / "afterwards" / f"research-layers-moves-{DAY}-no-move-ticks.json").read_text()))
    assert set(by["columns-by-when-known.csv"]) == {"column", "file", "when its value is known", "note"}
    assert set(by["afterwards/research-humps-on-the-tape-<day>.parquet"]) == set(lm.HUMP_COLUMNS)
    every = {f.relative_to(tmp_path).as_posix() for f in tmp_path.rglob("*") if f.is_file()}
    listed = {f.replace("<day>", DAY) for f in by}
    for name in every:
        assert any(fnmatch.fnmatch(name, pat) for pat in listed), name          # every file the run wrote is in the table
    for f in ("research-layers-moves-<day>-book-part*.parquet", "research-layers-moves-<day>-mbo-part*.parquet"):
        for c in ("move", "move_direction", "trade_side"):
            assert by[f][c][0].startswith("needs the move's direction"), (f, c)
    wide = by["research-layers-moves-<day>-part*.parquet"]
    assert wide["shape | hump under way at the tick before the first step | ticks so far"][0] == "known at the tick before the first step"
    assert wide["prebirth | exhaustion 20s | at the tick before the first step | side"][0].startswith("needs the move's direction") and "proved" in wide["prebirth | exhaustion 20s | at the tick before the first step | side"][1]
    assert wide["calendar_seconds_to_the_settlement_window_start"][0] == "known at the tick before the first step"
    assert {v[0] for f, d in by.items() if f.startswith("afterwards/") and "humps-on-the-tape" not in f and "whole-life" not in f for v in d.values()} == {"known only afterwards"}
    assert {v[0] for f in ("research-layers-moves-<day>-set-aside.csv", "research-layers-moves-<day>-receipt.json", "columns-by-when-known.csv") for v in by[f].values()} == {"how the run went: not a reading; written when the run ends"}


def test_V1_and_W2_the_hump_that_begins_at_the_reads_own_nanosecond_is_decided_by_the_lines_order_and_the_cases_are_counted(tmp_path):
    import json
    import numpy as np
    f = ROWS / DAY
    moves = lm.load_moves(f, DAY)
    assert [lm.moves_where_the_last_hump_began_at_the_reads_own_nanosecond(ROWS / d, d) for d in DAYS] == [4, 2, 2]            # the cases of each trade day
    humps = lm.load_humps(f, DAY)
    reads = pb.Reads(f / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet")
    lm.match_humps_to_the_line(humps, reads, DAY)
    began = np.array([h["began_received_ns"] for h in humps], np.int64)
    end_read = np.array([h["end_read"] for h in humps], np.int64)
    cases, later = [], []
    for m in moves:
        i = reads.before(m["onset_received_ns"], m["onset_position_on_tape"])
        if i >= 0 and reads.v["flow"][i] in (None, 0):
            j = int(np.searchsorted(began, int(reads.m[i]), "right")) - 1
            if j >= 1 and int(reads.m[i]) == int(began[j]):
                cases.append((m, j, i))
            elif j >= 1 and int(reads.m[i]) > int(began[j]) and len(later) < 1 and m["trade"] < 3000:
                later.append((m, j, i, int(reads.m[i])))
    assert len(cases) == 4 and later
    pr = lm.prepare_moves(ROWS, DAY, [c[0] for c in cases])
    for (m, j, i), (k, w, bl, ml) in zip(cases, rl.lines_for(pr, range(len(cases)), extra_fn=lm._extra(pr), key_extra=lm._key_extra)):
        assert w["shape | the last hump began at the read's own nanosecond just before the first step"] is True
        assert w["shape | the last hump began at the read's own nanosecond just before the first step | how the line's order decides it"] is not None
        jb = int(np.searchsorted(end_read, i, "right")) - 1                                     # the hump before by the line's own order: the last hump whose run had ended at or before the read
        assert w["shape | hump before just before the first step | how it ended"] == humps[jb]["how_it_ended"] and w["shape | hump before just before the first step | length seconds"] == humps[jb]["length_seconds"]
        assert w["shape | hump under way just before the first step | yes or no"] == "no" and "NOT decided" not in w["shape | hump before just before the first step | how it was decided"]
    # change: a real move whose zero read lies after the last hump's beginning is changed so that the hump began at the read's own nanosecond (the moment only: the line's order is not touched)
    m, j, i, moment = later[0]
    pr = lm.prepare_moves(ROWS, DAY, [m])
    (k, before, _b, _m), = list(rl.lines_for(pr, range(1), extra_fn=lm._extra(pr), key_extra=lm._key_extra))
    assert before["shape | the last hump began at the read's own nanosecond just before the first step"] is False
    pr.hump_began[j] = moment
    (k, after, _b, _m), = list(rl.lines_for(pr, range(1), extra_fn=lm._extra(pr), key_extra=lm._key_extra))
    assert after["shape | the last hump began at the read's own nanosecond just before the first step"] is True
    assert after["shape | hump before just before the first step | how it ended"] == before["shape | hump before just before the first step | how it ended"]       # the order decides it, so the moment changes nothing of the reading
    lm.run_day(ROWS, tmp_path, DAY, moves=[c[0] for c in cases])
    rec = json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())
    assert rec["moves_where_the_last_hump_began_at_the_reads_own_nanosecond"] == 4 and rec["humps_matched_to_runs_of_the_line"] == 4459
    assert 0 <= rec["of_them_the_hump_begins_after_the_read_in_the_lines_order"] <= 4


def test_W1_every_stored_hump_is_one_run_of_the_line_and_a_hump_that_does_not_match_is_refused():
    for d, n in zip(DAYS, (4459, 4579, 4103)):
        humps = lm.load_humps(ROWS / d, d)
        reads = pb.Reads(ROWS / d / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{d}.parquet")
        assert lm.match_humps_to_the_line(humps, reads, d) == n
        assert all("began_read" in h and "end_read" in h and h["began_read"] < h["end_read"] for h in humps)
    humps = lm.load_humps(ROWS / DAY, DAY)
    reads = pb.Reads(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet")
    bad = [dict(h) for h in humps]
    bad[10]["began_received_ns"] += 1                                                                   # change: a hump's moment moved
    with pytest.raises(ValueError, match="does not match its run"):
        lm.match_humps_to_the_line(bad, reads, DAY)
    bad = [dict(h) for h in humps]
    bad[11]["side"] = "sell" if bad[11]["side"] == "buy" else "buy"                                      # change: a hump's side changed
    with pytest.raises(ValueError, match="does not match its run"):
        lm.match_humps_to_the_line(bad, reads, DAY)
    bad = [dict(h) for h in humps]
    del bad[12]                                                                                         # change: a hump taken out
    with pytest.raises(ValueError, match="runs of one side"):
        lm.match_humps_to_the_line(bad, reads, DAY)


def test_W3_each_humps_place_on_the_tape_is_a_table_of_its_own_with_the_beginning_known_earlier_than_the_end(tmp_path):
    import csv
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    t = pq.read_table(tmp_path / "afterwards" / f"research-humps-on-the-tape-{DAY}.parquet").to_pylist()
    assert len(t) == 4459 and not list(tmp_path.glob("research-humps-on-the-tape*"))
    reads = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape"]).to_pylist()
    last = []
    cur = None
    for r in reads:
        cur = r["position_on_tape"] if r["position_on_tape"] is not None else cur
        last.append(cur)
    for r in t[:400]:
        b = r["began_read"]
        own = reads[b]["position_on_tape"]
        assert r["began_place_on_the_tape"] == (own if own is not None else (last[b - 1] if b else None))
        assert (r["began_place_is"] == "the read's own position on the tape") == (own is not None)
        assert r["began_received_ns"] == reads[b]["moment_received_ns"]
    assert sum(1 for r in t if r["began_place_is"] == "the place of the last read before it that has one") == 2133
    assert t[-1]["end_read"] is None and t[-1]["ended_place_is"].startswith("none: the hump is open")
    rows = list(csv.DictReader(open(tmp_path / "columns-by-when-known.csv")))
    cls = {r["column"]: r["when its value is known"] for r in rows if "humps-on-the-tape" in r["file"]}
    assert set(cls) == set(lm.HUMP_COLUMNS)
    assert all(v.startswith("known at the hump's beginning") for c, v in cls.items() if c.startswith("began") or c in ("hump", "side"))
    assert all(v.startswith("known only at the hump's end") for c, v in cls.items() if c.startswith(("end", "ended")))


def test_W4_the_lines_hump_under_way_and_hump_before_are_the_same_as_the_moment_based_read_except_the_moves_the_new_order_decides_differently_each_named(sample):
    import numpy as np
    pick, (wide, book, mbo, aside, ctx) = sample
    rows = pq.read_table(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pylist()
    humps = lm.load_humps(ROWS / DAY, DAY)
    reads_obj = pb.Reads(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet")
    lm.match_humps_to_the_line(humps, reads_obj, DAY)
    differ = []
    for m, w in zip(pick, wide):
        h, cur = _plain_shape(m, rows, humps)
        yes = w["shape | hump under way just before the first step | yes or no"] == "yes"
        if yes != (h is not None):
            differ.append((m["trade"], "hump under way"))
            assert yes and h is None                         # the moment-based read counted a read of the same nanosecond that comes BEFORE the hump's beginning in the line's order
            continue
        if not yes and cur is not None and w["shape | hump before just before the first step | how it ended"] is not None:
            old = [x for x in humps if x["ended_received_ns"] is not None and x["ended_received_ns"] < cur["moment_received_ns"]][-1:]       # the moment-based hump before (a strict end before the read)
            if old and (old[0]["how_it_ended"], old[0]["length_seconds"]) != (w["shape | hump before just before the first step | how it ended"], w["shape | hump before just before the first step | length seconds"]):
                differ.append((m["trade"], "hump before"))
    # the moves the new order decides differently, named (found on the 150-move sample of 2023-10-02)
    assert sorted(t for t, what in differ if what == "hump under way") == [128, 130, 132, 133, 135, 136, 137, 138, 141, 143, 144, 146, 149, 151, 187, 193, 195]
    assert sorted(t for t, what in differ if what == "hump before") == [111, 119, 120, 121, 202, 230]


def test_V3_load_tapes_refuses_the_unseen_trade_day_and_load_legs_has_its_docstring_first():
    with pytest.raises(ValueError, match="2023-10-18 is refused by name"):
        lm.load_tapes(ROWS / "20231018", "20231018")
    assert lm.load_legs.__doc__ and lm.load_legs.__doc__.startswith("The trade leg under way")
    for fn in (lm.load_moves, lm.load_humps, lm.step_table, lm.no_move_ticks, lm.load_tapes):
        assert fn.__doc__ is None or fn.__doc__.strip() != "", fn.__name__


def test_U1_it_is_proved_at_load_that_no_hump_runs_through_a_zero_or_empty_read_and_a_case_that_does_is_refused():
    humps = lm.load_humps(ROWS / DAY, DAY)
    path = ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet"
    reads = pb.Reads(path)
    assert lm.prove_no_hump_runs_through_a_zero_read(humps, reads, DAY) == 63967              # the main session read the same count from the stored files
    h = next(h for h in humps if h["ended_received_ns"] is not None and int(np.searchsorted(reads.m, h["ended_received_ns"], "left")) - int(np.searchsorted(reads.m, h["began_received_ns"], "right")) >= 3)
    k = int(np.searchsorted(reads.m, h["began_received_ns"], "right")) + 1
    for change in (0, None, -reads.v["flow"][k] if reads.v["flow"][k] else 1.0):
        again = pb.Reads(path)
        again.v["flow"][k] = change                                                            # change: one read inside a hump is made zero, empty or on the other side
        with pytest.raises(ValueError, match="empty, zero or on the other side"):
            lm.prove_no_hump_runs_through_a_zero_read(humps, again, DAY)


def test_U2_every_own_other_column_has_its_tape_words_column_and_the_run_fails_if_one_is_missing(sample):
    pick, (wide, book, mbo, aside, ctx) = sample
    cols = list(wide[0])
    n = lm.prove_tape_words(cols)
    tw = " in the tape's words"
    want = {("calc-quote_runs.bid_run_direction | at the tick, own or other", "calc-quote_runs.bid_run_direction | at the tick"),
            ("calc-quote_runs.ask_run_direction | at the tick, own or other", "calc-quote_runs.ask_run_direction | at the tick"),
            ("calc-turn_peaks.run_side | at the tick, own or other", "calc-turn_peaks.run_side | at the tick"),
            ("prebirth | the trade leg under way at the tick before | direction", "prebirth | the trade leg under way at the tick before | direction" + tw)}
    for lab in ("at the tick before the first step", "just before the first step"):
        for c in (f"shape | hump under way {lab} | side", f"shape | hump before {lab} | side"):
            want.add((c, c + tw))
        for name in ("dipole 60s", "exhaustion 20s"):
            for tail in ("side", "change since the read before"):
                c = f"prebirth | {name} | {lab} | {tail}"
                want.add((c, c + tw))
    assert set(lm.own_other_columns(cols)) == want and n == len(want) == 16            # exactly these sixteen pairs, by name (ten of the tick-before class and the first-step class together with the four row and leg ones)
    assert all((t in cols) for c, t in lm.own_other_columns(cols))
    assert "prebirth | exhaustion 20s | at the tick before the first step | change since the read before in the tape's words" in cols
    assert "prebirth | exhaustion 20s | just before the first step | change since the read before in the tape's words" in cols
    for w in wide:
        for name in ("dipole 60s", "exhaustion 20s"):
            for lab in ("at the tick before the first step", "just before the first step"):
                k = f"prebirth | {name} | {lab} | change since the read before"
                assert (w[k] == "none") == (w[k + " in the tape's words"] == "none")
                assert w[k + " in the tape's words"] in ("rose", "fell", "the same", "none")
    broken = [c for c in cols if c != "prebirth | dipole 60s | at the tick before the first step | side in the tape's words"]            # change: one tape-words column is taken out
    with pytest.raises(ValueError, match="no column in the tape's own words"):
        lm.prove_tape_words(broken)
    with pytest.raises(ValueError):
        lm.columns_by_when_known({"research-layers-moves-<day>-part*.parquet": broken})


def test_U5_each_loader_refuses_the_unseen_trade_day_itself_and_the_unused_function_is_gone(tmp_path):
    for call in (lambda: lm.load_moves(ROWS / "20231018", "20231018"), lambda: lm.load_legs(ROWS / "20231018", "20231018", 10), lambda: lm.load_humps(ROWS / "20231018", "20231018"),
                 lambda: lm.step_table(ROWS / "20231018", "20231018"), lambda: lm.no_move_ticks(ROWS / "20231018", "20231018")):
        with pytest.raises(ValueError, match="2023-10-18 is refused by name"):
            call()
    assert not hasattr(lm, "tape_pseudo_moves")


def test_U6_no_left_over_words_of_the_old_state_name_and_the_read_first_names_all_six_values():
    text = (SRC / "research_layers_moves.py").read_text()
    assert "line's side at the first step" not in text
    for v in lm.STATE_VALUES[lm.STATES[0]]:
        assert v in lm.START_READ_FIRST, v


def test_U7_the_state_own_fact_is_joined_on_the_word_and_the_two_step_and_the_one_call_agree(start_laid):
    import json
    layers, out, got = start_laid
    days = {d: lm.MoveDay(layers, d, "trade leg") for d in DAYS}
    col = "shape | hump before | how it ended"
    for d, (yes, no) in zip(DAYS, (("a", "b"), ("b", "c"), ("b", "c"))):                       # change: this reading is made to hold one word inside each value of the size state, a different word on the first trade day
        days[d].wide[col] = np.where(days[d].size_state == "bid larger", yes, no)
    R = lm.lay.Readings(days)
    one = lm.state_own_facts("trade leg", R, days)
    recs = {}
    for d in DAYS:
        with lm._OneDay((d,)):
            recs[d] = json.loads(json.dumps(lm.own_fact_record("trade leg", lm.lay.Readings({d: days[d]}), days[d])))
    merged = lm.own_facts_merged("trade leg", recs)
    key = lambda L: sorted((r["reading"], r["state_kind"], r["the_reading_is"]) for r in L)
    assert key(one) == key(merged)
    assert not any(r["reading"] == col and r["state_kind"] == lm.STATES[0] for r in merged)       # the words differ between trade days: not the state's own fact
    # the old comparison of codes would have called it one (the same code on every trade day inside each value)
    codes = {}
    for d in DAYS[1:]:
        with lm._OneDay((d,)):
            Rd = lm.lay.Readings({d: days[d]})
            codes[d] = set(Rd.W[d][np.nonzero(days[d].size_state == "bid larger")[0], :][:, Rd.word.index(col)])
    assert codes[DAYS[1]] == codes[DAYS[2]]
    # V4: "on all three trade days" is written only where three trade days were laid
    assert all("on all three trade days" in r["the_reading_is"] for r in merged)
    two = lm.own_facts_merged("trade leg", {d: recs[d] for d in DAYS[:2]})
    assert not any("three" in r["the_reading_is"] for r in two) and all("the trade days laid (" + " ".join(DAYS[:2]) + ")" in r["the_reading_is"] for r in two)
    # a reading a trade day lacks is said as that
    again = json.loads(json.dumps(recs))
    for d in DAYS[:2]:
        again[d] = json.loads(json.dumps(recs[DAYS[1]]))
    again[DAYS[0]] = again[DAYS[1]]
    third = again[DAYS[2]]
    third["names"] = {"amount": [], "word": []}                                                   # change: the third trade day has none of the readings
    third["states"] = {}
    said = [r for r in lm.own_facts_merged("trade leg", again) if r["reading"] == col and r["state_kind"] == lm.STATES[0]]
    assert said and "do not have it" in said[0]["the_reading_is"] and "on all three trade days" not in said[0]["the_reading_is"]


def test_the_two_step_laying_equals_the_one_call_laying_value_for_value_and_measures_its_peak_memory(start_laid, tmp_path):
    import pandas as pd
    layers, out, got = start_laid
    peaks = {}
    for d in DAYS:
        r = lm.lay_group_day(layers, tmp_path, d, "trade leg")
        peaks[d] = r["peak_memory_mb"]
        assert r["groups"] == len(lm.group_specs("trade leg"))
    merged = lm.lay_merge(tmp_path, tmp_path / "merged", ("trade leg",))
    for name in ("research-layers-start-laid.parquet", "research-layers-start-direction.parquet"):
        one = pq.read_table(out / "afterwards" / name)
        two = pq.read_table(tmp_path / "merged" / "afterwards" / name)
        assert one.schema.names == two.schema.names and one.num_rows == two.num_rows == merged[name]
        for c in one.schema.names:
            assert one.column(c).to_pylist() == two.column(c).to_pylist(), (name, c)
    # what never became a reading has its line: exactly the key fields a plain read of the schemas gives, the order number on both sides of the book, and the two hump sentences
    said = pd.read_csv(tmp_path / "merged" / "afterwards" / "research-layers-start-set-aside.csv", dtype={"trade_day": str})
    for d in DAYS:
        want = {f"book | {side} | level n | front_order_number" for side in "AB"} | {f"shape | hump under way {w} | how it was decided" for w in ("at the tick before the first step", "just before the first step")}
        for prefix, tail in (("", ""), ("book | ", "-book"), ("mbo | ", "-mbo")):
            names = {c for f in layers.glob(f"research-layers-moves-{d}{tail}-part*.parquet") for c in pq.read_schema(f).names}
            want |= {prefix + c for c in names if c in lm.lay.LINE_KEY_FIELDS}
            if not prefix:
                assert {c for c in names if c.startswith("shape | hump under way") and c.endswith("how it was decided")} <= want
        lines = said[said.trade_day == d]
        assert len(lines) == len(want) and set(lines.reading) == want and set(lines.move_kind) == {"trade leg"}
        assert lines[lines.reading.str.endswith("how it was decided")].rule.eq("an identifier inside a sentence").all()
    for name in ("research-layers-start-groups.csv", "research-layers-start-own-facts.csv", "research-layers-start-set-aside.csv"):
        assert (out / "afterwards" / name).read_text() == (tmp_path / "merged" / "afterwards" / name).read_text(), name
    assert all(v > 0 for v in peaks.values())


# ---------------------------------------------------------------------------------------------------------------- Y1 to Y5 (reviewer 912, M-09): the read at the tick before the first step and the read just before it
Y1, Y2 = "at the tick before the first step", "just before the first step"


def test_Y2_the_two_counts_of_2023_10_02_equal_the_reviewers_and_the_receipt_counts_them(tmp_path):
    import json
    differ, no_place = lm.moves_where_the_two_reads_differ(ROWS / DAY, DAY)
    assert (len(differ), no_place) == (765, 3780)
    first = differ[:50]
    lm.run_day(ROWS, tmp_path, DAY, moves=first)
    rec = json.loads((tmp_path / f"research-layers-moves-{DAY}-receipt.json").read_text())
    assert rec["moves_where_the_read_just_before_the_first_step_is_later_than_the_tick_row"]["20-second line"] == 50


def test_Y1_Y2_a_move_of_the_765_has_its_two_reads_named_and_no_Y1_read_is_later_than_its_tick_row(sample):
    differ, _n = lm.moves_where_the_two_reads_differ(ROWS / DAY, DAY)
    first = differ[:50]
    pr = lm.prepare_moves(ROWS, DAY, first)
    lines = [w for k, w, bl, ml in rl.lines_for(pr, range(len(first)), extra_fn=lm._extra(pr), key_extra=lm._key_extra)]
    assert len(lines) == 50
    reads = pb.Reads(ROWS / DAY / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{DAY}.parquet")
    for m, w in zip(first, lines):
        name = "exhaustion 20s"
        assert w[f"prebirth | {name} | the two reads are the same read"] is False and w[f"prebirth | {name} | the read just before the first step is later than the tick row"] is True
        y1, y2 = w[f"prebirth | {name} | {Y1} | read moment ns"], w[f"prebirth | {name} | {Y2} | read moment ns"]
        rec, tpos = w["tick_received_ns"], w["tick_position_on_tape"]
        assert y1 <= rec <= y2                                                                      # the later read falls at or after the tick row's moment (at it only with a later place)
        ok = [j for j in range(len(reads.m)) if reads.m[j] < rec or (reads.m[j] == rec and 0 <= reads.pos[j] <= tpos)]
        assert y1 == int(reads.m[ok[-1]])                                                          # the plain read at the tick: the last read no later than the tick row
        before = [j for j in range(len(reads.m)) if reads.m[j] < m["onset_received_ns"] or (reads.m[j] == m["onset_received_ns"] and 0 <= reads.pos[j] < m["onset_position_on_tape"])]
        assert y2 == int(reads.m[before[-1]])                                                      # the plain read just before the first step
    pick, (wide, book, mbo, aside, ctx) = sample
    for w in wide + lines:
        for name in ("exhaustion 20s", "dipole 60s"):
            mv = w[f"prebirth | {name} | {Y1} | read moment ns"]
            if mv is not None:
                assert mv <= w["tick_received_ns"]
                if mv == w["tick_received_ns"]:
                    assert w[f"prebirth | {name} | {Y1} | read place on the tape"] is not None and w[f"prebirth | {name} | {Y1} | read place on the tape"] <= w["tick_position_on_tape"]


def test_Y3_no_clip_and_a_proof_the_hump_under_way_at_the_tick_began_at_or_before_the_tick_row_and_a_case_that_did_not_is_refused(sample):
    import inspect
    assert "max(tick - first + 1, 1)" not in inspect.getsource(lm.shape_for)
    pick, (wide, book, mbo, aside, ctx) = sample
    pr = lm.PREP_CACHE["prep"]
    k = next(i for i, w in enumerate(wide) if w[f"shape | hump under way {Y1} | yes or no"] == "yes")
    tick, prev_end = pr.ticks[k]
    r = pr.reads["line-20s"]
    i = lm.read_at_the_tick(r, int(ctx.recv[tick]), int(ctx.pos[tick]))
    h = int(np.searchsorted(pr.hump_began_read, i, "right")) - 1
    saved = pr.humps[h]["began_position"]
    pr.humps[h]["began_position"] = int(ctx.pos[tick]) + 5                                   # change: the hump under way is made to begin after the tick row
    with pytest.raises(ValueError, match="began after the tick row"):
        lm.shape_for(pr, ctx, k, tick, lm.TICK_LABEL, i)
    pr.humps[h]["began_position"] = saved
    first = lm.moves_where_the_two_reads_differ(ROWS / DAY, DAY)[0][:50]
    pr2 = lm.prepare_moves(ROWS, DAY, first)
    for kk, w, bl, ml in rl.lines_for(pr2, range(len(first)), extra_fn=lm._extra(pr2), key_extra=lm._key_extra):
        key = f"shape | hump under way {Y2} | "
        if w[key + "yes or no"] == "yes":
            assert (w[key + "began after the tick row"] == "no") == (w[key + "ticks so far"] >= 1)
            assert w[key + "ticks so far"] >= 0 and w[key + "seconds so far"] >= 0


def test_Y4_the_laying_takes_the_Y1_columns_for_its_states_and_carries_the_Y2_columns_beside_them(start_laid):
    import inspect
    assert f"prebirth | exhaustion 20s | {Y1} | side" in inspect.getsource(lm.MoveDay) and Y2 not in inspect.getsource(lm.MoveDay)
    layers, out, got = start_laid
    t = pq.read_table(out / "afterwards" / "research-layers-start-laid.parquet", columns=["reading"]).to_pandas()
    assert t.reading.str.startswith(f"shape | hump under way {Y1}").any() and t.reading.str.startswith(f"shape | hump under way {Y2}").any()
    assert t.reading.str.startswith(f"prebirth | dipole 60s | {Y2}").any() and t.reading.str.startswith(f"prebirth | dipole 60s | {Y1}").any()


def test_Y6_what_is_known_later_is_written_and_labelled_the_whole_life_of_the_hump_under_way_and_of_every_move(tmp_path):
    import csv
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    wl = pq.read_table(tmp_path / "afterwards" / f"research-moves-hump-whole-life-{DAY}.parquet").to_pylist()
    wide = pq.read_table(sorted(tmp_path.glob(f"research-layers-moves-{DAY}-part*.parquet"))[0]).to_pylist()
    stored = {h["hump"]: h for h in pq.read_table(ROWS / DAY / "research-threads" / f"research-humps-{DAY}.parquet").to_pylist()}
    assert len(wl) == len(wide) == 15
    seen = 0
    for row, w in zip(wl, wide):
        assert row["move_number"] == w["move_number"]
        for tag, label in (("tick", Y1), ("just", Y2)):
            h = w[f"shape | hump under way {label} | hump number"]
            assert row[f"{tag}__hump_under_way"] == h
            if h is None:
                assert all(row[f"{tag}__{c}"] is None for c in lm.HUMP_FULL_COLUMNS)
                continue
            seen += 1
            assert all(row[f"{tag}__{c}"] == stored[h][c] for c in lm.HUMP_FULL_COLUMNS)           # the whole life, as stored
            moment = w[f"prebirth | exhaustion 20s | {label} | read moment ns"]
            ended = stored[h]["ended_received_ns"]
            assert row[f"{tag}__seconds_still_to_run_after_the_read"] == (None if ended is None else (ended - moment) / 1e9)
            assert row[f"{tag}__reads_still_to_run_after_the_read"] >= 1 and row[f"{tag}__open_at_the_end_of_the_trade_day"] == (ended is None)
    assert seen == sum(1 for w in wide for label in (Y1, Y2) if w[f"shape | hump under way {label} | hump number"] is not None) and seen > 0
    mv = pq.read_table(ROWS / DAY / "research-threads" / f"research-moves-{DAY}.parquet").to_pylist()
    got = pq.read_table(tmp_path / "afterwards" / f"research-moves-whole-life-{DAY}.parquet").to_pylist()
    for r in got:
        assert all(r[c] == v for c, v in mv[r["move_number"]].items())                             # every stored column of the move, as stored
    rows = list(csv.DictReader(open(tmp_path / "columns-by-when-known.csv")))
    cls = {(r["file"], r["column"]): r["when its value is known"] for r in rows}
    hw = {c: v for (f, c), v in cls.items() if f == "afterwards/research-moves-hump-whole-life-<day>.parquet"}
    assert hw["tick__length_seconds"] == "known only afterwards" and hw["just__seconds_still_to_run_after_the_read"] == "known only afterwards"
    assert hw["move_number"].startswith("known at the first step") and hw["tick__side"].startswith("known at the hump's beginning")
    whole = {c: v for (f, c), v in cls.items() if f == "afterwards/research-moves-whole-life-<day>.parquet"}
    assert whole["dipole_60s_at_end"] == "known only afterwards" and whole["given_back"] == "known only afterwards" and whole["end_position"] == "known only afterwards"
    assert whole["best_bid_size_at_first_step"].startswith("known at the first step") and whole["first_step_position"].startswith("known at the first step")
    assert set(whole) == set(["move_number"] + pq.read_schema(ROWS / DAY / "research-threads" / f"research-moves-{DAY}.parquet").names)


def test_Z1_the_two_columns_that_carry_a_later_fact_are_classed_so_and_a_column_no_rule_names_is_refused(tmp_path):
    import csv
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    rows = list(csv.DictReader(open(tmp_path / "columns-by-when-known.csv")))
    flag = f"shape | the last hump began at the read's own nanosecond {Y1}"
    cls = {r["column"]: r["when its value is known"] for r in rows if r["file"] == lm.WIDE_F}
    assert cls[flag] == cls[flag + " | how the line's order decides it"] == "reads later than the tick on the moves marked"
    assert cls[flag.replace(Y1, Y2)].startswith("known before the first step; later than")
    assert all(c in cls for c in pq.read_schema(sorted(tmp_path.glob(f"research-layers-moves-{DAY}-part*.parquet"))[0]).names)
    for f, col in ((lm.WIDE_F, "a wide column that no rule names"), (lm.BOOK_F, "a book column that no rule names"), (lm.MBO_F, "an MBO column that no rule names"), (lm.HUMPS_WHOLE_F, "tick_unnamed"),
                   ("afterwards/research-moves-whole-life-<day>.parquet" + "x", "anything")):
        with pytest.raises(ValueError, match="no rule names column"):
            lm.columns_by_when_known({f: [col]})


def test_Z2_the_four_columns_and_the_hump_whole_life_files_own_note(tmp_path):
    import csv
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    rows = list(csv.DictReader(open(tmp_path / "columns-by-when-known.csv")))
    hw = {r["column"]: r for r in rows if r["file"] == lm.HUMPS_WHOLE_F}
    assert hw["move_number"]["when its value is known"].startswith("known at the first step")
    for c in ("tick__side", "tick__began_received_ns", "tick__how_it_began"):
        assert hw[c]["when its value is known"].startswith("known at the hump's beginning"), c
    assert hw["tick__length_seconds"]["when its value is known"] == "known only afterwards" and hw["just__ended_received_ns"]["when its value is known"] == "known only afterwards"
    assert "the whole life of the hump under way at each of the two reads" in hw["tick__length_seconds"]["note"]
    assert "the steps of a move are its result" not in hw["tick__length_seconds"]["note"]


def test_the_columns_table_alone_rewrites_the_labels_from_a_finished_runs_files(tmp_path):
    lm.run_day(ROWS, tmp_path, DAY, first_of_each_kind_n=5)
    first = (tmp_path / "columns-by-when-known.csv").read_text()
    (tmp_path / "columns-by-when-known.csv").write_text("column,file,when its value is known,note\n")                 # change: the table is made wrong
    lm.main(["--out", str(tmp_path), "--days", DAY, "--columns-table-only"])
    assert (tmp_path / "columns-by-when-known.csv").read_text() == first
    with pytest.raises(ValueError, match="2023-10-18 is refused by name"):
        lm.main(["--out", str(tmp_path), "--days", "20231018", "--columns-table-only"])
