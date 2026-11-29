"""Ticket 48 (run 432): `root/research_steps.py`, for every stored step line the row of its tick as it stands.

Real records only: the stored files of trade day 2023-10-02 are read from the record git dir (MARKETS_PLANES_GIT, branch
root-rows-20231002) at commit 360fdaa into the scratch folder <basetemp>/rows, outside git, the way
tests/agent_program/test_feed_rows.py takes them (the first part of every layer). The program is run on AT MOST THE FIRST 200
STEP LINES (`first=`); its output is kept nowhere but the scratch folder. Nothing is made up. A case the real record does not
hold stands in the one separated section at the foot: a real stored table with exactly the named thing changed, `# change:`.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from root import checks
from root import research_steps as rs

DAY = dt.date(2023, 10, 2)
BRANCH, COMMIT = "root-rows-20231002", "360fdaa2ba692e22d4c68c5a583ca89496533289"
FIRST = 200
MOVE_PREFIX = {"trade leg": "leg", "run of the best bid": "bid_run", "run of the best ask": "ask_run"}


def _git(*args, binary=False):
    git_dir = os.environ.get("MARKETS_PLANES_GIT")
    if not git_dir or not Path(git_dir).exists():
        pytest.skip("MARKETS_PLANES_GIT is not set to a git dir that holds the record branch root-rows-20231002")
    r = subprocess.run(["git", "--git-dir", git_dir, *args], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT[:8]} of {BRANCH} is not in {git_dir}: {r.stderr.decode()[:200]}")
    return r.stdout if binary else r.stdout.decode()


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    dest = Path(tmp_path_factory.getbasetemp()) / "rows"
    for name in _git("ls-tree", "-r", "--name-only", COMMIT).splitlines():
        if any(f"-part{n:03d}" in name for n in range(1, 40)) or name.endswith(".png"):
            continue
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
    return dest


@pytest.fixture(scope="module")
def ran(folder, tmp_path_factory):
    import pyarrow.parquet as pq
    out = Path(tmp_path_factory.getbasetemp()) / "out-first-200"
    receipt = rs.run(DAY, folder, out, first=FIRST)
    return dict(out=out, receipt=receipt, table=pq.read_table(out / "research-steps-20231002.parquet"))


def _stored(folder, rel, key="position_on_tape", columns=None):
    import pyarrow.parquet as pq
    t = pq.read_table(folder / rel, columns=columns)
    return {r[key]: r for r in t.to_pylist()} if key else t.to_pylist()


def _steps(folder):
    return [r for r in _stored(folder, "calc-move_steps-facts-20231002-part000.parquet", key=None) if r["fact"] == "step"]


# ------------------------------------------------------------------------------------------------ P1
def test_one_line_for_each_of_the_first_200_step_lines_with_their_own_32_columns(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    assert t.num_rows == FIRST == ran["receipt"]["step_lines_written"]
    own = [n for n in t.column_names if n.startswith("step_line.")]
    assert len(own) == 32
    for n in own:
        assert t.column(n).to_pylist() == [s[n[len("step_line."):]] for s in steps], n


def test_the_row_of_the_sheet_at_the_known_position_is_laid_with_all_408_columns(ran, folder):
    import pyarrow.parquet as pq
    t, steps = ran["table"], _steps(folder)[:FIRST]
    sheet = pq.read_table(folder / "rows-20231002-part000.parquet")
    index = {p: i for i, p in enumerate(sheet.column("position_on_tape").to_pylist())}
    cols = [n for n in t.column_names if n.startswith("rows.")]
    assert len(cols) == 408
    for name in cols:
        stored = sheet.column(name[len("rows."):]).to_pylist()
        assert t.column(name).to_pylist() == [stored[index[s["known_position"]]] for s in steps], name


def test_a_per_tick_column_file_is_joined_by_its_place_on_the_tape_not_by_row_number(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    cols = _stored(folder, "calc-research_columns-20231002-part000.parquet")
    for name in ("exhaustion_20s", "dipole_60s", "info_flow"):
        assert t.column(f"calc-research_columns.{name}").to_pylist() == [cols[s["known_position"]][name] for s in steps]
    assert t.column("calc-research_columns.position_on_tape").to_pylist() == [s["known_position"] for s in steps]


def test_a_layer_of_facts_is_laid_by_its_own_stored_column_as_a_list(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    known = t.column("calc-move_steps-facts.known_position").to_pylist()
    for s, at in zip(steps, known):
        assert at and set(at) == {s["known_position"]}         # the lines known at this tick, the step's own among them
    moves = t.column("calc-move_steps-facts.move").to_pylist()
    steps_here = t.column("calc-move_steps-facts.step").to_pylist()
    for s, m, k in zip(steps, moves, steps_here):
        assert (s["move"], s["step"]) in list(zip(m, k))
    # a layer with no row at the tick is empty there, never 0
    quiet = t.column("calc-chain_peaks-facts.known_position").to_pylist()
    assert any(v is None for v in quiet) and not any(v == [0] or v == 0 for v in quiet)


def test_what_is_kept_afterwards_is_in_its_own_group_and_what_is_out_is_not_written(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    names = t.column_names
    after = [n for n in names if n.startswith("after.")]
    assert after and not [n for n in names if n.startswith("calc-research_columns.") and n.split(".")[1].startswith(
        ("leg__", "bid_run__", "ask_run__", "hump__", "hump_between_ticks__"))]
    cols = _stored(folder, "calc-research_columns-20231002-part000.parquet")
    assert t.column("after.calc-research_columns.leg__steps_in_all").to_pylist() == \
        [cols[s["known_position"]]["leg__steps_in_all"] for s in steps]
    assert not [n for n in names if n.endswith("program_trade") or "program-trades" in n or "trade-renders-index" in n]
    assert not [n for n in names if n.startswith("crypto-ng-tick-turns.") and n.endswith("what_became_of_it")]
    assert "after.crypto-ng-tick-turns.what_became_of_it" in names


def test_the_steps_left_is_the_stored_steps_in_all_minus_the_steps_own_number_and_is_only_afterwards(ran, folder):
    t = ran["table"]
    every = _stored(folder, "calc-move_steps-facts-20231002-part000.parquet", key=None)
    closing = {(r["move"], r["direction"], r["move_start_position"]): r["steps_in_all"] for r in every if r["fact"] == "ended"}
    steps = [r for r in every if r["fact"] == "step"][:FIRST]
    want = [closing[(s["move"], s["direction"], s["move_start_position"])] - s["step"] for s in steps]
    assert t.column("after.steps_left").to_pylist() == want
    assert t.column("after.next").to_pylist() == ["WITH" if w > 0 else "AGAINST" for w in want]
    assert not [n for n in t.column_names if "steps_left" in n and not n.startswith("after.")]


def test_the_stored_steps_in_all_on_a_moves_first_step_row_agrees_with_the_subtraction(ran):
    t = ran["table"]
    rows = zip(t.column("step_line.move").to_pylist(), t.column("step_line.step").to_pylist(),
               t.column("after.steps_left").to_pylist(), *(t.column(f"after.calc-research_columns.{p}__steps_in_all").to_pylist()
                                                             for p in ("leg", "bid_run", "ask_run")))
    seen = 0
    for move, step, left, *stored in rows:
        mine = stored[list(MOVE_PREFIX.values()).index(MOVE_PREFIX[move])]
        if step == 1 and mine is not None:
            assert mine == left + 1
            seen += 1
    assert seen


# ------------------------------------------------------------------------------------------------ P2
def test_the_leakage_rule_holds_on_every_line_and_values_were_compared(ran):
    leak = ran["receipt"]["leakage"]
    assert leak["lines_checked"] == FIRST and leak["values_checked"] > FIRST
    t = ran["table"]
    assert t.column("step_line.known_received_time_ns").to_pylist() == t.column("rows.received_time_ns").to_pylist()
    for lay in ("crypto-ng-tick-line-20s", "crypto-ng-tick-lean-60s", "info-measure"):
        for at, rec in zip(t.column(f"{lay}.moment_received_ns").to_pylist(), t.column("rows.received_time_ns").to_pylist()):
            assert at is None or all(x <= rec for x in at)


def test_the_comparison_of_a_values_own_key_says_later_where_it_is_later(folder):
    e = {"kind": "known", "strict": False, "pos": "known_position"}
    kt, kp = np.array([10, 10, 11]), np.array([5, 7, 1])
    ok = rs.key_is_not_later(e, kt, kp, np.array([10, 10, 10]), np.array([6, 6, 6]))
    assert ok.tolist() == [True, False, False]
    strict = {"kind": "end", "strict": True, "pos": None}
    assert rs.key_is_not_later(strict, np.array([9, 10]), np.array([-1, -1]), np.array([10, 10]), np.array([3, 3])).tolist() == [True, False]


def test_one_value_placed_earlier_than_its_key_stops_the_run_and_nothing_is_written(folder, tmp_path_factory, monkeypatch):
    # change: the placing is made one tick EARLY for every fact row (the real stored layers, the rule bent), to see the stop
    real = rs.placing_tick
    monkeypatch.setattr(rs, "placing_tick", lambda *a: np.maximum(real(*a) - 1, 0))
    out = Path(tmp_path_factory.getbasetemp()) / "out-leak"
    with pytest.raises(checks.CheckFailed, match="LEAKAGE"):
        rs.run(DAY, folder, out, first=20)
    assert not list(out.glob("*")) if out.exists() else True


# ------------------------------------------------------------------------------------------------ P3
def test_the_stored_table_gives_the_plans_count_of_step_lines(folder):
    lines = rs.read_steps(folder, "20231002")
    assert sum(1 for f in lines["columns"]["fact"] if f == "step") == 45340 == rs.COUNTS_IN_THE_PLAN["20231002"]


def test_a_count_that_differs_from_the_stored_table_stops_before_anything_is_written(folder, tmp_path_factory, monkeypatch):
    # change: the plan's count is set to 45341 (the stored table gives 45340)
    monkeypatch.setitem(rs.COUNTS_IN_THE_PLAN, "20231002", 45341)
    out = Path(tmp_path_factory.getbasetemp()) / "out-count"
    with pytest.raises(checks.CheckFailed, match="45340 step lines; the plan says 45341"):
        rs.run(DAY, folder, out, first=20)
    assert not out.exists() or not list(out.glob("*"))


def test_the_receipt_names_the_counts_the_layers_laid_and_not_laid_the_kept_and_the_commit(ran):
    r = ran["receipt"]
    on_disk = json.loads((ran["out"] / "RESEARCH-STEPS-20231002.json").read_text())
    assert on_disk["step_lines_in_the_stored_table"] == 45340 and on_disk["step_lines_written"] == FIRST and on_disk["only_the_first"] == FIRST
    assert on_disk["code_commit"] and "rows" in on_disk["layers_laid"] and "calc-research_columns" in on_disk["layers_laid"]
    assert on_disk["layers_not_laid"] and on_disk["afterwards_kept"] and on_disk["out_not_written"]
    assert on_disk["files"][0]["bytes"] > 0 and len(on_disk["files"][0]["sha256"]) == 64
    tables = on_disk["counts"]["tables"]
    assert "step_line.direction" in tables and "calc-research_columns.exhaustion_20s" in tables
    for table in tables.values():                       # each word table holds every step line once (or more, for a list)
        assert sum(x["step_lines"] for x in table["by_step_number_word_and_steps_left"]) >= FIRST
    assert not [k for k in tables if k.endswith("best_bid") or k.endswith("price")]       # a column along a scale: no table
    assert r["counts"]["columns_along_a_scale_not_tabled"] > 0


def test_a_first_above_the_check_limit_is_refused_without_whole(folder, tmp_path_factory, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", "20231002", "--rows", str(folder), "--out", str(tmp_path_factory.getbasetemp() / "o"),
                                     "--first", "201"])
    with pytest.raises(SystemExit, match="above the check limit"):
        rs.main()


# ------------------------------------------------------------------------------------------------ what the real record does not hold
def test_a_move_with_no_closing_line_has_none_for_steps_left_never_0(folder, tmp_path_factory):
    """change: the stored table calc-move_steps-facts with the closing lines of the first three step lines' moves REMOVED (the
    real record holds a move with no closing line only at the trade day's last tick, not among the first 200 steps). Nothing else
    changes. The count of step lines stays the stored 45,340."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    work = Path(tmp_path_factory.getbasetemp()) / "rows-changed"
    shutil.copytree(folder, work, symlinks=True, dirs_exist_ok=True)
    path = work / "calc-move_steps-facts-20231002-part000.parquet"
    t = pq.read_table(path)
    rows = t.to_pylist()
    first = [r for r in rows if r["fact"] == "step"][:3]
    drop = {(r["move"], r["direction"], r["move_start_position"]) for r in first}
    keep = [i for i, r in enumerate(rows) if not (r["fact"] == "ended" and (r["move"], r["direction"], r["move_start_position"]) in drop)]
    path.unlink()
    pq.write_table(t.take(pa.array(keep)), path)
    out = Path(tmp_path_factory.getbasetemp()) / "out-changed"
    rs.run(DAY, work, out, first=20)
    got = pq.read_table(out / "research-steps-20231002.parquet")
    key = list(zip(got.column("step_line.move").to_pylist(), got.column("step_line.direction").to_pylist(),
                   got.column("step_line.move_start_position").to_pylist()))
    left, nxt = got.column("after.steps_left").to_pylist(), got.column("after.next").to_pylist()
    for k, l, w in zip(key, left, nxt):
        if k in drop:
            assert l is None and w == "none"
        else:
            assert l is not None and w in ("WITH", "AGAINST")
    assert any(k in drop for k in key)
