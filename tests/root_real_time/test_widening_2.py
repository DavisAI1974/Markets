"""W2 OF THE WIDENING: every form of the count of flips, on the REAL stored rows of a build day (no made-up number). Every
stored row is handed to the real-time ROOT one at a time; then the rows of `stack-calls` it gave back are held to the
placed layer `stack-calls`, every column of a form (the list is read from the stored table itself, not from the package).
It prints counts, seconds and memory, and no result.

  (a) every row of both lines, all 51 forms: none missing, none extra, the same tick, the same value in every column;
  (b) a second real-time ROOT handed only the rows up to a chosen row has given back exactly the same up to that row.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_widening_2.py -s
"""
import collections
import datetime as dt
import os
import resource
import time
from pathlib import Path

import numpy as np
import pytest

pq = pytest.importorskip("pyarrow.parquet")

from root.calendar import parse_trade_day, trade_day_bounds
from root.swing_fitting import FORMS as STORED_FORMS
from root_real_time import COLUMNS, RealTimeRoot
from stored_rows import all_rows, seated

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-calls-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
CLOSES = trade_day_bounds(TRADE_DAY)[1]
PREFIX = "flips_buying_less_selling_"
BESIDE = ["line", "way", "is_a_flip", "tick_position_on_tape"]    # what says which call a row is


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


def none(v):
    return None if isinstance(v, float) and v != v else v


@pytest.fixture(scope="module")
def stored():
    """(the columns of the forms as the stored table names them, its rows)."""
    path = ROWS / f"stack-calls-{DAY}.parquet"
    forms = [c for c in pq.ParquetFile(path).schema_arrow.names if c.startswith(PREFIX)]
    t = pq.read_table(path, columns=["call_line"] + BESIDE + forms)
    values = {c: [none(v) for v in t.column(c).to_pylist()] for c in t.column_names}
    return forms, [{c: values[c][i] for c in values} for i in range(t.num_rows)]


def fresh():
    real = RealTimeRoot(TRADE_DAY, CLOSES)
    real.seat(seated(ROWS, DAY, TRADE_DAY))
    return real


def walk(real):
    for gated, row in all_rows(ROWS, TRADE_DAY, COLUMNS):
        if gated:
            yield row, real.tick(row)
        else:
            real.outside(row)


@pytest.fixture(scope="module")
def day():
    began = time.monotonic()
    real = fresh()
    positions, calls = [], []                          # the calls given back, each with its row's place in the walk
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        positions.append(row["position_on_tape"])
    real.end()
    said(f"walked {len(positions)} rows of the trade day in {time.monotonic() - began:.1f} s; calls given {len(calls)}; "
         f"counted (c) {len(real.counted['c'])}, (d) {len(real.counted['d'])}")
    return dict(positions=positions, calls=calls)


def test_a_every_form_on_every_row_of_stack_calls(day, stored):
    forms, rows = stored
    assert len(forms) == 51 and set(forms) == {PREFIX + f for f in STORED_FORMS}, "the stored table's forms are not the 51"
    given = day["calls"]
    assert len(given) == len(rows), f"(a) {len(given)} rows given back, {len(rows)} stored"
    differences, values = [], 0
    for (k, row), s in zip(given, rows):
        assert {c for c in row if c.startswith(PREFIX)} == set(forms), "(a) a form is missing or extra on a row given back"
        assert day["positions"][k] == row["tick_position_on_tape"], "(a) a row was given back at another tick than its own"
        values += len(BESIDE) + len(forms)
        differences += [(row["tick_position_on_tape"], c, row[c], s[c]) for c in BESIDE + forms if row[c] != s[c]]
    for tick, column, made, theirs in differences:
        print(f"[{DAY}] (a) DIFFERENCE at tick {tick}: {column}: made {made!r}, stored {theirs!r}")
    lines = collections.Counter(row["line"] for _, row in given)
    assert set(lines) == {"line20", "line60"}
    for line in sorted(lines):
        of = [row for _, row in given if row["line"] == line]
        empty = sum(all(row[c] is None for c in forms) for row in of)
        part = sum(any(row[c] is None for c in forms) for row in of) - empty
        distinct = len({tuple(row[c] for row in of) for c in forms})
        said(f"(a) {line}: {len(of)} rows, {empty} with every form empty, {part} with some empty; "
             f"{distinct} distinct columns among the {len(forms)}")
    assert not differences, f"(a) {len(differences)} differences"
    said(f"(a) {len(given)} rows of both lines, {len(forms)} forms: {values} values compared, 0 differences")


def chosen_rows(positions: list, rows: list) -> dict:
    """Rows of the real tape chosen from the rows and the stored table alone (nothing the real-time ROOT made)."""
    position = np.array(positions, np.int64)

    def at(where) -> np.ndarray:
        return np.searchsorted(position, np.array(where, np.int64))

    def pick(where, share) -> int:
        return int(where[int(len(where) * share)])

    out = {}
    first = f"{PREFIX}every_flip"
    for line in ("line20", "line60"):
        ticks = at([s["tick_position_on_tape"] for s in rows if s["line"] == line])
        counted = at([s["tick_position_on_tape"] for s in rows if s["line"] == line and s[first] is not None])
        out[f"just before the first call of {line} with a count"] = int(counted[0]) - 1
        out[f"at a call's tick of {line}"] = pick(ticks, 0.35)
        out[f"just before a later call's tick of {line}"] = pick(ticks, 0.8) - 1
    return out


def test_b_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day, stored):
    where = chosen_rows(day["positions"], stored[1])
    wanted = dict(sorted((k, what) for what, k in where.items()))
    assert len(wanted) >= 5, "fewer than five distinct rows were chosen"
    real = fresh()
    calls, done = [], 0
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        if k in wanted:
            # `real` has at this moment been handed exactly the rows up to row k and nothing else
            assert calls == [(i, c) for i, c in day["calls"] if i <= k], f"(b) calls at {wanted[k]} (row {k})"
            said(f"(b) prefix up to row {k} ({wanted[k]}): {len(calls)} calls given back, 0 differences")
            done += 1
            if done == len(wanted):
                break
    assert done == len(wanted)
