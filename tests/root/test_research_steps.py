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
CACHE = Path("/home/user/tmp-pytest/432-cache")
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
    """Every part of every layer at COMMIT. The first taking is kept in CACHE (outside the repository; pytest wipes --basetemp), so
    a later run copies it instead of asking git for ~1 GB again; the files are the record's, byte for byte."""
    dest = Path(tmp_path_factory.getbasetemp()) / "rows"
    if not CACHE.exists():
        part = CACHE.with_name(CACHE.name + ".part")
        for name in _git("ls-tree", "-r", "--name-only", COMMIT).splitlines():
            if name.endswith(".png"):          # every part file of every layer is taken, not only part000
                continue
            out = part / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
        part.rename(CACHE)
    shutil.copytree(CACHE, dest)
    return dest


@pytest.fixture(scope="module")
def ran(folder, tmp_path_factory):
    import pyarrow.parquet as pq
    out = Path(tmp_path_factory.getbasetemp()) / "out-first-200"
    receipt = rs.run(DAY, folder, out, first=FIRST)
    return dict(out=out, receipt=receipt, table=pq.read_table(out / "research-steps-20231002.parquet"))


def _linked(folder, dest, replaced: dict):
    """A copy of the stored-files folder in which every file is a link to the record's own file, except those named in `replaced`
    ({relative path: new file}) -- a real record with exactly the named thing changed."""
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        rel = path.relative_to(folder).as_posix()
        out = Path(dest) / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.symlink_to(path if rel not in replaced else replaced[rel])
    return Path(dest)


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
    stored = _stored(folder, "calc-chain_peaks-facts-20231002-part000.parquet", key=None, columns=["known_position"])
    count = {}
    for r in stored:
        count[r["known_position"]] = count.get(r["known_position"], 0) + 1
    assert quiet == [[s["known_position"]] * count[s["known_position"]] if s["known_position"] in count else None for s in steps]
    assert any(v is None for v in quiet) and any(v is not None for v in quiet)


def test_every_part_file_of_a_layer_is_read(ran, folder):
    laid = ran["receipt"]["layers_laid"]
    for layer, stem in (("calc-research_columns", "calc-research_columns-20231002-part*.parquet"),
                        ("book-pictures", "book-pictures-20231002-part*.parquet"), ("rows", "rows-20231002-part*.parquet")):
        assert laid[layer]["files"] == len(list(folder.glob(stem))) > 1


def test_the_book_pictures_of_a_ticks_trade_are_laid_value_by_value(ran, folder):
    import pyarrow.parquet as pq
    t, steps = ran["table"], _steps(folder)[:FIRST]
    import pyarrow as pa
    import pyarrow.compute as pc
    here = pa.array(sorted({s["known_position"] for s in steps}))
    by_pos = {}
    for path in sorted(folder.glob("book-pictures-20231002-part*.parquet")):
        table = pq.read_table(path)
        for r in table.filter(pc.is_in(table.column("picture_position"), here)).to_pylist():
            by_pos.setdefault(r["picture_position"], []).append(r)
    assert by_pos
    for col in ("picture_position", "order_number", "price", "size", "side", "place_in_line", "why", "carried_over_weekend"):
        got = t.column(f"book-pictures.{col}").to_pylist()
        assert got == [[r[col] for r in by_pos[s["known_position"]]] if s["known_position"] in by_pos else None for s in steps], col


def test_what_is_kept_afterwards_is_in_its_own_group_and_what_is_out_is_not_written(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    names = t.column_names
    after = [n for n in names if n.startswith("after.")]
    assert after and not [n for n in names if n.startswith("calc-research_columns.") and n.split(".")[1].startswith(
        ("leg__", "bid_run__", "ask_run__", "hump__", "hump_between_ticks__"))]
    cols = _stored(folder, "calc-research_columns-20231002-part000.parquet")
    assert t.column("after.calc-research_columns.leg__steps_in_all").to_pylist() == \
        [cols[s["known_position"]]["leg__steps_in_all"] for s in steps]
    # THE STORED PROGRAM'S TRADES ARE PLACED BY WHEN EACH COLUMN IS KNOWN (Greg, 2026-12-25: "You can change the known at"; the
    # known-at table as placed at markets-data 849d5eba). A column the table keeps `out` (made with the program's fees or its
    # fill rule) is written in no group; a column it places at a tick is written beside its row and never under `after.`; a
    # column it keeps for afterwards is written under `after.` only. Before that word no column of the program's trades was
    # written at all, and this line asserted that.
    from tools.kgraph import known_at as ka
    program_layers = ("crypto-ng-tick-program-trades", "crypto-ng-tick-tape-trades", "crypto-ng-tick-turns")
    assert any(e["kind"] == "out" for layer in program_layers for e in ka.entries_of(layer)), "no column is kept out any more"
    beside = {layer: 0 for layer in program_layers}
    for n in names:
        late = n.startswith("after.")
        rest = n[len("after."):] if late else n
        for layer in program_layers:
            if rest.startswith(layer + "."):
                kind = ka.resolve(layer, [rest[len(layer) + 1:]])[rest[len(layer) + 1:]]["kind"]
                assert kind != "out", f"{n}: the known-at table keeps it out, and it is written"
                assert (kind == "afterwards") if late else (kind in ka.IN_PACKET), f"{n}: placed {kind}, written in the wrong group"
                beside[layer] += not late
    assert beside["crypto-ng-tick-program-trades"], "no column of the program's trades is written beside a row"
    assert not [n for n in names if "trade-renders-index" in n]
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
def test_the_leakage_rule_holds_on_every_line_and_values_were_compared(ran, folder):
    leak = ran["receipt"]["leakage"]
    assert leak["lines_checked"] == FIRST and leak["values_checked"] > FIRST
    t = ran["table"]
    assert t.column("step_line.known_received_time_ns").to_pylist() == t.column("rows.received_time_ns").to_pylist()
    import bisect
    import pyarrow.parquet as pq
    sheet = pq.read_table(folder / "rows-20231002-part000.parquet", columns=["position_on_tape", "received_time_ns"]).to_pylist()
    keys = [(r["received_time_ns"], r["position_on_tape"]) for r in sheet]
    steps = _steps(folder)[:FIRST]
    for lay, rel in (("crypto-ng-tick-line-20s", "crypto-ng-tick/crypto-ng-tick-line-20s-20231002.parquet"),
                     ("crypto-ng-tick-lean-60s", "crypto-ng-tick/crypto-ng-tick-lean-60s-20231002.parquet"),
                     ("info-measure", "info-measure/info-measure-20231002.parquet")):
        placed = {}                      # the first tick whose (received, position) is at or after the line's own key
        for r in _stored(folder, rel, key=None):
            k = bisect.bisect_left(keys, (r["moment_received_ns"], r["position_on_tape"]))
            if k == len(keys):         # known only after the last row of part000: no step of the first 200 stands there
                continue
            placed.setdefault(sheet[k]["position_on_tape"], []).append(r["moment_received_ns"])
        want = [placed.get(s["known_position"]) for s in steps]
        assert t.column(f"{lay}.moment_received_ns").to_pylist() == want, lay
        assert any(w is not None for w in want)
        for at, rec in zip(want, t.column("rows.received_time_ns").to_pylist()):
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
    assert not out.exists() or list(out.glob("*")) == []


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
    assert not out.exists() or list(out.glob("*")) == []


def test_the_receipt_names_the_counts_the_layers_laid_and_not_laid_the_kept_and_the_commit(ran):
    r = ran["receipt"]
    on_disk = json.loads((ran["out"] / "RESEARCH-STEPS-20231002.json").read_text())
    assert on_disk["step_lines_in_the_stored_table"] == 45340 and on_disk["step_lines_written"] == FIRST and on_disk["only_the_first"] == FIRST
    assert on_disk["code_commit"] and "rows" in on_disk["layers_laid"] and "calc-research_columns" in on_disk["layers_laid"]
    assert on_disk["layers_not_laid"] and on_disk["afterwards_kept"] and on_disk["out_not_written"]
    assert on_disk["files"][0]["bytes"] > 0 and len(on_disk["files"][0]["sha256"]) == 64
    tables = on_disk["counts"]["tables"]
    assert "step_line.direction" in tables and "step_line.run_side" in tables
    assert "calc-research_columns.exhaustion_20s" not in tables             # a column along a scale: no table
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
    path = Path(tmp_path_factory.getbasetemp()) / "facts-without-closing-lines.parquet"
    t = pq.read_table(folder / "calc-move_steps-facts-20231002-part000.parquet")
    rows = t.to_pylist()
    first = [r for r in rows if r["fact"] == "step"][:3]
    drop = {(r["move"], r["direction"], r["move_start_position"]) for r in first}
    keep = [i for i, r in enumerate(rows) if not (r["fact"] == "ended" and (r["move"], r["direction"], r["move_start_position"]) in drop)]
    pq.write_table(t.take(pa.array(keep)), path)
    work = _linked(folder, Path(tmp_path_factory.getbasetemp()) / "rows-changed", {"calc-move_steps-facts-20231002-part000.parquet": path})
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


# ------------------------------------------------------------------------------------------------ the reviewer 433 pass
def _elements(values):
    """How many stored values a column holds, a list counted row by row, a null (or an empty list) counted as one null."""
    return sum(max(1, len(v)) if isinstance(v, list) else 1 for v in values)


def test_R4_a_per_tick_row_at_a_place_the_gate_leaves_out_is_named_as_that(ran):
    laid = ran["receipt"]["layers_laid"]
    assert laid["calc-research_columns"]["rows_at_a_place_the_gate_leaves_out"] > 0
    assert "rows_not_known_by_the_last_tick" not in laid["calc-research_columns"]
    assert "rows_not_known_by_the_last_tick" in laid["calc-move_steps-facts"]
    assert "rows_at_a_place_the_gate_leaves_out" not in laid["calc-move_steps-facts"]


def test_R5_every_column_is_counted_by_its_stored_value_as_it_stands(ran):
    t, tables = ran["table"], ran["receipt"]["counts"]["tables"]
    assert not [k for k in tables if k.startswith("calc-research_columns.exhaustion") or k.endswith(".dipole_60s")]   # a scale
    assert set(w["word"] for w in tables["step_line.move"]["by_move_direction_word_and_steps_left"]) == \
        {"trade leg", "run of the best bid", "run of the best ask"}
    assert any(w["word"] is None for w in tables["step_line.run_side"]["by_step_number_word_and_steps_left"])   # a null, as a null
    for name, table in tables.items():
        words = [w["word"] for k in ("by_move_direction_word_and_steps_left", "by_step_number_word_and_steps_left")
                 for w in table[k]]
        assert "empty" not in words and not any("the line" in str(w) for w in words), name
        for key in ("by_move_direction_word_and_steps_left", "by_step_number_word_and_steps_left"):
            assert all(isinstance(w["steps_left"], int) for w in table[key]), name
        want = _elements(t.column(name).to_pylist())
        got = sum(x["step_lines"] for x in table["by_step_number_word_and_steps_left"]) + \
            sum(x["step_lines"] for x in table["still_going_by_step_number_and_word"])
        assert got == want, name
        assert got == sum(x["step_lines"] for x in table["by_move_direction_word_and_steps_left"]) + \
            sum(x["step_lines"] for x in table["still_going_by_move_direction_and_word"]), name
    assert tables["step_line.move"]["still_going_by_step_number_and_word"] == []     # none of the first 200 is still going
    nxt = set(t.column("after.next").to_pylist())
    assert nxt <= {"WITH", "AGAINST", "none"}


def test_R5_the_moves_still_going_are_counted_on_their_own_with_no_steps_left_figure(folder, tmp_path_factory):
    """change: the same stored table as the no-closing-line case (the closing lines of the first three step lines' moves removed)."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    path = Path(tmp_path_factory.getbasetemp()) / "facts-still-going.parquet"
    t = pq.read_table(folder / "calc-move_steps-facts-20231002-part000.parquet")
    rows = t.to_pylist()
    first = [r for r in rows if r["fact"] == "step"][:3]
    drop = {(r["move"], r["direction"], r["move_start_position"]) for r in first}
    keep = [i for i, r in enumerate(rows) if not (r["fact"] == "ended" and (r["move"], r["direction"], r["move_start_position"]) in drop)]
    pq.write_table(t.take(pa.array(keep)), path)
    work = _linked(folder, Path(tmp_path_factory.getbasetemp()) / "rows-going", {"calc-move_steps-facts-20231002-part000.parquet": path})
    receipt = rs.run(DAY, work, Path(tmp_path_factory.getbasetemp()) / "out-going", first=20)
    table = receipt["counts"]["tables"]["step_line.move"]
    going = sum(x["step_lines"] for x in table["still_going_by_step_number_and_word"])
    assert going >= 3 and going == sum(x["step_lines"] for x in table["still_going_by_move_direction_and_word"])
    assert all(isinstance(x["steps_left"], int) for x in table["by_step_number_word_and_steps_left"])
    assert "steps_left" not in table["still_going_by_step_number_and_word"][0]


def test_R3_native_episodes_are_laid_where_the_known_at_table_places_them(ran, folder):
    import gzip
    import bisect
    laid = ran["receipt"]["layers_laid"]
    assert "native-episodes" in laid and "native-episodes" not in ran["receipt"]["layers_not_laid"]
    assert laid["native-episodes"]["kind"] == "end" and laid["native-episodes"]["strict"] is True
    stored = [json.loads(line) for line in gzip.open(folder / "native-episodes-20231002.jsonl.gz", "rt")]
    assert laid["native-episodes"]["rows_in_layer"] == len(stored) == 1482
    ticks_pos, ticks_rec = rs.the_ticks(folder, DAY)
    # the real first episode: placed strictly after its emission, at the first tick received after it
    emitted = sorted(e["emitted_at_recv_ns"] for e in stored)
    at = int(np.searchsorted(ticks_rec, emitted[0], "right"))
    L = rs.Layer("native-episodes", sorted(folder.glob("native-episodes-*.jsonl.gz")), np.array([at]), ticks_pos, ticks_rec)
    got = dict(L.values(["emitted_at_recv_ns", "candidate_id"]))
    want = [e for e in stored if ticks_rec[at - 1] <= e["emitted_at_recv_ns"] < ticks_rec[at]]
    assert want and got["emitted_at_recv_ns"] == [e["emitted_at_recv_ns"] for e in want]
    assert got["candidate_id"] == [e["candidate_id"] for e in want]
    assert all(x < ticks_rec[at] for x in got["emitted_at_recv_ns"])


def test_R2_the_leakage_count_includes_the_step_line_and_the_row_and_every_layer(ran):
    leak = ran["receipt"]["leakage"]
    by = leak["by_group"]
    assert by["step_line"] == FIRST and by["rows"] == FIRST and by["layers"]
    assert leak["values_checked"] == by["step_line"] + by["rows"] + sum(by["layers"].values()) + sum(by["standing"].values())
    laid = ran["receipt"]["layers_laid"]
    assert {k: v for k, v in by["layers"].items()} == {k: laid[k]["rows_laid_at_a_step"] for k in by["layers"]}
    assert sum(1 for n in by["layers"].values() if n > 0) > 10


def test_R2_a_step_line_whose_own_place_is_later_than_its_row_stops_the_run(folder, tmp_path_factory):
    """change: the stored step table with the known_received_time_ns of its first step line made 1 ns LATER than its row's."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    t = pq.read_table(folder / "calc-move_steps-facts-20231002-part000.parquet")
    col = t.column("known_received_time_ns").to_pylist()
    col[0] += 1
    path = Path(tmp_path_factory.getbasetemp()) / "facts-later.parquet"
    pq.write_table(t.set_column(t.schema.get_field_index("known_received_time_ns"), "known_received_time_ns", pa.array(col)), path)
    work = _linked(folder, Path(tmp_path_factory.getbasetemp()) / "rows-later", {"calc-move_steps-facts-20231002-part000.parquet": path})
    out = Path(tmp_path_factory.getbasetemp()) / "out-later"
    with pytest.raises(checks.CheckFailed, match="LEAKAGE: step_line"):
        rs.run(DAY, work, out, first=20)
    assert not out.exists() or list(out.glob("*")) == []


def test_R2_a_row_received_later_than_its_step_line_stops_the_run(folder, tmp_path_factory):
    """change: the stored step table with the known_received_time_ns of its first step line made 1 ns EARLIER than its row's."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    t = pq.read_table(folder / "calc-move_steps-facts-20231002-part000.parquet")
    col = t.column("known_received_time_ns").to_pylist()
    col[0] -= 1
    path = Path(tmp_path_factory.getbasetemp()) / "facts-earlier.parquet"
    pq.write_table(t.set_column(t.schema.get_field_index("known_received_time_ns"), "known_received_time_ns", pa.array(col)), path)
    work = _linked(folder, Path(tmp_path_factory.getbasetemp()) / "rows-earlier", {"calc-move_steps-facts-20231002-part000.parquet": path})
    out = Path(tmp_path_factory.getbasetemp()) / "out-earlier"
    with pytest.raises(checks.CheckFailed, match="LEAKAGE: rows"):
        rs.run(DAY, work, out, first=20)
    assert not out.exists() or list(out.glob("*")) == []


# ------------------------------------------------------------------------------------------------ R1: what still stands at a step
def _standing_expected(rows, steps, open_row, close_row, ident, open_key, close_key):
    """The items standing at each step, computed here from the stored rows alone: the opening line's key at or before the step's
    own key, and no closing line, or a closing line whose key is after it. In stored order."""
    opens, closes = {}, {}
    for r in rows:
        if open_row(r):
            opens[ident(r)] = r
        elif close_row(r):
            closes[ident(r)] = r
    items = [(open_key(o), close_key(closes[i]) if i in closes else None, o) for i, o in opens.items()]
    out = []
    for s in steps:
        mine = (s["known_received_time_ns"], s["known_position"])
        stands = [o for ok, ck, o in items if ok is not None and ok <= mine and (ck is None or ck > mine)]
        out.append(stands or None)
    return out


STANDING_CASES = {
    "calc-move_steps-facts": ("calc-move_steps-facts-20231002-part000.parquet",
                              lambda r: r["fact"] == "step" and r["step"] == 1, lambda r: r["fact"] == "ended",
                              lambda r: (r["move"], r["direction"], r["move_start_position"]),
                              lambda r: (r["known_received_time_ns"], r["known_position"]), "ALL"),
    "calc-leg_peaks-facts": ("calc-leg_peaks-facts-20231002-part000.parquet",
                             lambda r: r["fact"] == "leg started", lambda r: r["fact"] == "leg ended",
                             lambda r: r["leg_number"], lambda r: (r["known_received_time_ns"], r["known_position"]), "ALL"),
    "calc-quote_runs-facts": ("calc-quote_runs-facts-20231002-part000.parquet",
                              lambda r: r["fact"] == "run started", lambda r: r["fact"] == "first step back",
                              lambda r: (r["quote"], r["run_start_position"]),
                              lambda r: (r["known_received_time_ns"], r["known_position"]), "ALL"),
}


@pytest.mark.parametrize("layer", sorted(STANDING_CASES))
def test_R1_the_items_standing_at_a_step_are_laid_with_the_opening_line_only(ran, folder, layer):
    rel, is_open, is_close, ident, key, _ = STANDING_CASES[layer]
    rows = _stored(folder, rel, key=None)
    steps = _steps(folder)[:FIRST]
    want = _standing_expected(rows, steps, is_open, is_close, ident, key, key)
    t = ran["table"]
    names = [n for n in t.column_names if n.startswith(f"standing.{layer}.")]
    assert names and any(w is not None for w in want)
    for n in names:
        col = n[len(f"standing.{layer}."):]
        assert t.column(n).to_pylist() == [[o[col] for o in w] if w else None for w in want], n
    # the closing line is not laid: nothing of how or when an item ended is in an in-play column
    if layer == "calc-move_steps-facts":
        assert all(v is None for lst in t.column("standing.calc-move_steps-facts.steps_in_all").to_pylist() if lst for v in lst)
    # an item still standing at a step is an EARLIER one than the step's own tick in at least one case
    own = t.column("step_line.known_position").to_pylist()
    started = t.column(f"standing.{layer}.known_position").to_pylist()
    assert any(lst and any(p < o for p in lst) for lst, o in zip(started, own))


def test_R1_chain_peaks_and_peak_lives_stand_from_their_opening_key_to_their_closing_key(ran, folder):
    t, steps = ran["table"], _steps(folder)[:FIRST]
    chain = _stored(folder, "calc-chain_peaks-facts-20231002-part000.parquet", key=None)
    lives = _stored(folder, "desktop/peak-lives-20231002.parquet", key=None)
    for layer, rows, ok, ck, cols in (
            ("calc-chain_peaks-facts", chain, lambda r: (r["peak_known_received_time_ns"], r["peak_known_position"]),
             lambda r: (r["known_received_time_ns"], r["known_position"]),
             ["peak_high_position", "peak_high_received_time_ns", "peak_known_position", "peak_known_received_time_ns", "side"]),
            ("peak-lives", lives, lambda r: (r["known_received_time_ns"], r["known_position"]),
             lambda r: (r["end_received_time_ns"], r["end_position"]),
             ["kind", "side", "begin_position", "high_position", "known_position", "known_received_time_ns"])):
        want = []
        for s in steps:
            mine = (s["known_received_time_ns"], s["known_position"])
            want.append([r for r in rows if ok(r) <= mine < ck(r)] or None)
        assert any(w is not None for w in want), layer
        for col in cols:
            assert t.column(f"standing.{layer}.{col}").to_pylist() == [[r[col] for r in w] if w else None for w in want], (layer, col)
        # nothing of how or when it ended
        assert not [n for n in t.column_names if n.startswith(f"standing.{layer}.") and
                    any(x in n for x in ("ended_by", "end_", "price_at_end", "high_to_end"))]


def test_R1_a_layer_with_no_stored_closing_key_is_named_in_the_receipt_not_guessed(ran):
    r = ran["receipt"]
    for layer in ("calc-turn_peaks-facts", "calc-resting-facts"):
        assert r["standing_not_laid"][layer].startswith("standing not laid: no stored closing key")
        assert not [n for n in ran["table"].column_names if n.startswith(f"standing.{layer}.")]
    laid = r["standing_laid"]
    assert set(laid) == {"calc-move_steps-facts", "calc-leg_peaks-facts", "calc-quote_runs-facts", "calc-chain_peaks-facts", "peak-lives"}
    assert r["leakage"]["by_group"]["standing"] == {k: v["items_laid_at_a_step"] for k, v in laid.items()}
    assert r["leakage"]["values_checked"] == 2 * FIRST + sum(r["leakage"]["by_group"]["layers"].values()) + \
        sum(r["leakage"]["by_group"]["standing"].values())


# ------------------------------------------------------------------------------------------------ R6: a whole trade day
def test_R6_the_table_is_written_in_parts_of_a_fixed_count_of_step_lines_and_equals_the_whole(ran, folder, tmp_path_factory, monkeypatch):
    import pyarrow.parquet as pq
    monkeypatch.setattr(rs, "STEPS_IN_A_PART", 60)
    out = Path(tmp_path_factory.getbasetemp()) / "out-parts"
    receipt = rs.run(DAY, folder, out, first=FIRST)
    f = pq.ParquetFile(out / "research-steps-20231002.parquet")
    assert f.num_row_groups == 4 and [f.metadata.row_group(i).num_rows for i in range(4)] == [60, 60, 60, 20]
    whole = ran["table"]
    got = f.read()
    assert got.column_names == whole.column_names and got.schema.equals(whole.schema)
    for name in whole.column_names:
        assert got.column(name).to_pylist() == whole.column(name).to_pylist(), name
    assert receipt["counts"] == ran["receipt"]["counts"]
    assert receipt["step_lines_written"] == FIRST == receipt["leakage"]["lines_checked"]
    assert receipt["leakage"]["by_group"]["step_line"] == receipt["leakage"]["by_group"]["rows"] == FIRST


def test_R6_the_rows_gate_is_walked_once(folder, tmp_path_factory, monkeypatch):
    calls = []
    real = rs.tape.rows_for_calculations

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)
    monkeypatch.setattr(rs.tape, "rows_for_calculations", counting)
    rs.run(DAY, folder, Path(tmp_path_factory.getbasetemp()) / "out-once", first=20)
    assert len(calls) == 1


def test_R6_a_stop_in_a_later_part_leaves_nothing_written(folder, tmp_path_factory, monkeypatch):
    # change: the leakage compare of the fact layers is made to say "later" from the second part on (the real stored layers, the rule bent)
    monkeypatch.setattr(rs, "STEPS_IN_A_PART", 10)
    seen = []
    real = rs.key_is_not_later

    def bent(*a, **k):
        seen.append(1)
        out = real(*a, **k)
        return out & False if len(seen) > 150 else out
    monkeypatch.setattr(rs, "key_is_not_later", bent)
    out = Path(tmp_path_factory.getbasetemp()) / "out-later-part"
    with pytest.raises(checks.CheckFailed, match="LEAKAGE"):
        rs.run(DAY, folder, out, first=60)
    assert not out.exists() or list(out.glob("*")) == []


def test_R6_a_smaller_count_of_columns_a_walk_gives_the_same_table_with_more_walks(ran, folder, tmp_path_factory, monkeypatch):
    import pyarrow.parquet as pq
    monkeypatch.setattr(rs, "ROW_COLUMNS_PER_WALK", 137)
    out = Path(tmp_path_factory.getbasetemp()) / "out-walks"
    receipt = rs.run(DAY, folder, out, first=FIRST)
    assert receipt["rows_gate_walks"] == 3
    got, whole = pq.read_table(out / "research-steps-20231002.parquet"), ran["table"]
    assert got.column_names == whole.column_names
    for name in whole.column_names:
        assert got.column(name).to_pylist() == whole.column(name).to_pylist(), name
