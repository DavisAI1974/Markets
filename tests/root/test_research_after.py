"""Ticket 50 (run 462): `root/research_after.py`, the columns of a tick that are known only afterwards, lined up row for row with the
trade day's stored sheet and written apart from it.

Real records only: the stored files of trade day 2023-10-02 at commit 360fdaa of root-rows-20231002 (MARKETS_PLANES_GIT), taken once
into /home/user/tmp-pytest/462-cache outside git, byte for byte. The checks use AT MOST THE FIRST 50 TICKS OF THE STRETCH (from
18:30:00 Eastern; half open, from <= received < to) plus the ticks walked before them; the output is kept nowhere but the scratch
folder. Nothing is made up and no record is changed.
"""
import datetime as dt
import os
import subprocess
from pathlib import Path

import pytest

from root import checks, tape
from root import research_after as ra

DAY = dt.date(2023, 10, 2)
BRANCH, COMMIT = "root-rows-20231002", "360fdaa2ba692e22d4c68c5a583ca89496533289"
FROM_NS = 1696199400000000000
N = 50
# the folder is named by the commit it holds: a folder of another name is never taken for these records
CACHE = Path(f"/home/user/tmp-pytest/462-rows-at-{COMMIT}")
NONE = "none inside the stretch"


def _git(*args, binary=False):
    git_dir = os.environ.get("MARKETS_PLANES_GIT")
    if not git_dir or not Path(git_dir).exists():
        pytest.skip("MARKETS_PLANES_GIT is not set to a git dir that holds the record branch root-rows-20231002")
    r = subprocess.run(["git", "--git-dir", git_dir, *args], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT[:8]} of {BRANCH} is not in {git_dir}: {r.stderr.decode()[:200]}")
    return r.stdout if binary else r.stdout.decode()


@pytest.fixture(scope="module")
def folder():
    if not CACHE.exists():
        part = CACHE.with_name(CACHE.name + ".part")
        for name in _git("ls-tree", "-r", "--name-only", COMMIT).splitlines():
            if name.endswith(".png"):
                continue
            out = part / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
        part.rename(CACHE)
    return CACHE


@pytest.fixture(scope="module")
def cut(folder):
    """The first N gate ticks at or after FROM_NS as (position, received, best_bid, best_ask); the received time of the next one."""
    got, end = [], None
    for p, (r, bid, ask) in tape.rows_for_calculations(folder, DAY, ["received_time_ns", "best_bid", "best_ask"]):
        if r < FROM_NS:
            continue
        if len(got) == N:
            end = r
            break
        got.append((p, r, bid, ask))
    return got, end


@pytest.fixture(scope="module")
def ran(folder, cut, tmp_path_factory):
    import pyarrow.parquet as pq
    out = Path(tmp_path_factory.getbasetemp()) / "after-out"
    receipt = ra.run(DAY, folder, out, FROM_NS, cut[1])
    files = sorted(out.glob("after-ticks-*.parquet"))
    return dict(out=out, receipt=receipt, files=files, table=pq.read_table(files[0]))


def _steps(folder):
    import pyarrow.parquet as pq
    return pq.read_table(folder / "calc-move_steps-facts-20231002-part000.parquet").to_pylist()


def test_every_name_begins_after_and_the_files_begin_after_ticks_and_one_file_for_the_sheet_part_of_the_stretch(ran):
    assert len(ran["files"]) == 1 and ran["files"][0].name == "after-ticks-20231002-part000.parquet"
    assert all(n.startswith("after.") for n in ran["table"].column_names)
    assert all(p.name.startswith("after-ticks-") for p in ran["out"].iterdir())


def test_the_positions_and_received_times_equal_the_sheets_own_for_the_same_rows_in_the_same_order(ran, folder, cut):
    import pyarrow.parquet as pq
    sheet = pq.read_table(folder / "rows-20231002-part000.parquet", columns=["position_on_tape", "received_time_ns"]).to_pylist()
    want = [r for r in sheet if FROM_NS <= r["received_time_ns"] < cut[1]]
    assert len(want) == ran["table"].num_rows == N
    assert ran["table"].column("after.position_on_tape").to_pylist() == [r["position_on_tape"] for r in want]
    assert ran["table"].column("after.received_time_ns").to_pylist() == [r["received_time_ns"] for r in want]


def _naive_change(series, i):
    for j in range(i + 1, len(series)):
        a, b = series[i][1], series[j][1]
        if a != b:
            if a is None or b is None:
                return "changed to or from no quote", series[j][0], j - i - 1
            return ("up" if b > a else "down"), series[j][0], j - i - 1
    return NONE, None, None


def test_the_next_change_of_each_quote_equals_a_plain_second_pass(ran, cut):
    got, end = cut
    t = ran["table"]
    for q, k in (("best_bid", 2), ("best_ask", 3)):
        series = [(g[1], g[k]) for g in got]
        # the first 50 ticks hold no tick with no quote, so the real rows do not prove the change to or from no quote: asserted here
        # so the case is not silently unproved; it is proved on one real series with one value changed, in the last section
        assert all(x[1] is not None for x in series)
        want = [_naive_change(series, i) for i in range(len(series))]
        assert t.column(f"after.{q}.next_change_direction").to_pylist() == [w[0] for w in want]
        assert t.column(f"after.{q}.next_change_received_time_ns").to_pylist() == [w[1] for w in want]
        assert t.column(f"after.{q}.next_change_ticks_between").to_pylist() == [w[2] for w in want]
        assert any(w[1] is not None for w in want) and any(w[1] is None for w in want)


def test_the_next_line_of_the_move_in_progress_on_each_quote_equals_a_plain_second_pass(ran, cut, folder):
    got, end = cut
    t = ran["table"]
    lines = _steps(folder)
    where = {g[0]: i for i, g in enumerate(got)}
    key = lambda r: (r["known_received_time_ns"], r["known_position"])        # noqa: E731
    seen = 0
    for q, word in (("best_bid", "run of the best bid"), ("best_ask", "run of the best ask")):
        items = {}
        for r in lines:
            if r["move"] == word:
                items.setdefault((r["direction"], r["move_start_position"]), []).append(r)
        want = []
        for i, g in enumerate(got):
            here, row = (g[1], g[0]), []
            for rs_ in items.values():
                opening = [r for r in rs_ if r["fact"] == "step" and r["step"] == 1]
                closing = [r for r in rs_ if r["fact"] == "ended"]
                if not opening or key(opening[0]) > here or (closing and key(closing[0]) <= here):
                    continue
                later = sorted((r for r in rs_ if key(r) > here), key=key)
                if later and later[0]["known_received_time_ns"] < end and later[0]["known_position"] in where:
                    r = later[0]
                    row.append((r["fact"], r["known_received_time_ns"], where[r["known_position"]] - i - 1))
                else:
                    row.append((NONE, None, None))
            want.append(row or None)
        seen += sum(1 for w in want if w)
        col = f"after.move_in_progress_on_{q}"
        for name, idx in (("next_line", 0), ("next_line_received_time_ns", 1), ("next_line_ticks_between", 2)):
            assert t.column(f"{col}.{name}").to_pylist() == [[x[idx] for x in w] if w else None for w in want], (q, name)
    assert seen


def test_nothing_at_or_after_the_end_is_read_to_fill_a_column(ran, cut):
    t = ran["table"]
    for n in t.column_names:
        if n.endswith("received_time_ns"):
            for v in t.column(n).to_pylist():
                for x in (v if isinstance(v, list) else [v]):
                    assert x is None or x < cut[1], n


def test_an_out_inside_the_rows_folder_is_refused_and_nothing_is_written(folder, cut):
    inside = folder / "after-here"
    with pytest.raises(checks.CheckFailed, match="inside"):
        ra.run(DAY, folder, inside, FROM_NS, cut[1])
    assert not inside.exists()
    with pytest.raises(checks.CheckFailed, match="inside"):
        ra.run(DAY, folder, folder, FROM_NS, cut[1])


def test_the_trade_day_whole_has_the_word_none_inside_the_table_and_the_option_reads_the_day_whole(folder, cut, tmp_path, monkeypatch):
    assert ra.none_word(False) == "none inside the table" and ra.none_word(True) == NONE
    asked = []
    monkeypatch.setattr(ra, "run", lambda *a, **k: asked.append(a) or dict(rows_written=0, files=[], seconds=0))
    monkeypatch.setattr("sys.argv", ["x", "20231002", "--rows", str(folder), "--out", str(tmp_path / "o")])
    ra.main()
    assert asked and asked[0][3] is None and asked[0][4] is None


def test_the_receipt_says_what_ticks_between_counts_and_counts_the_facts_left_out_for_no_received_time(ran):
    r = ran["receipt"]
    assert "strictly between" in r["ticks_between_counts"] and "not sheet rows" in r["ticks_between_counts"]
    assert set(r["step_facts_left_out_for_no_received_time"]) == {"best_bid", "best_ask"}
    assert all(isinstance(v, int) for v in r["step_facts_left_out_for_no_received_time"].values())
    assert "no received time" in r["step_facts_left_out_reason"]


# ------------------------------------------------------------------------------------------------ what the real record does not hold
def test_a_change_to_or_from_no_quote_equals_a_plain_second_pass(cut):
    """change: the real best bid of the first 50 ticks with the value of the 10th tick and of the 11th made empty (None), the
    one thing changed (the first 50 ticks hold no tick with no quote). Nothing else changes."""
    got, _ = cut
    values = [g[2] for g in got]
    values[10] = values[11] = None
    nxt, code = ra.next_change(values)
    series = [(g[1], v) for g, v in zip(got, values)]
    words = ["none inside the table", "up", "down", "changed to or from no quote"]
    for i in range(len(series)):
        word, _, between = _naive_change(series, i)
        assert words[code[i]] == word.replace("none inside the stretch", "none inside the table")
        assert (nxt[i] - i - 1 if nxt[i] >= 0 else None) == between
    assert any(code[i] == 3 for i in range(len(series)))
