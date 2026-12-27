"""The checks of slice 5 of the real-time ROOT (the five ways out and the rows of `stack-closes`), on the REAL stored rows
of a build day (no made-up number). Every stored row is handed to the real-time ROOT one at a time; then what it gave back
is held to the placed `stack-closes` and bail 1 to the tables under `afterwards/` that hold it. It prints counts, seconds
and memory, and no result. The stored tables are opened by this check only.

  (16) every stored close of the five ways of a line made: none missing, none extra, the same tick, the same order, each
       given back at its own closing tick; the other stored closes counted and listed by way and kind; bail 1 against the
       join table and the fitting's calls; the lines still open at the end by way;
  (14) a second real-time ROOT handed only the rows up to a chosen row has given back exactly the same closes.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_slice_5.py -s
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
from root_real_time import COLUMNS, RealTimeRoot
from stored_rows import all_rows, seated

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-closes-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
CLOSES = trade_day_bounds(TRADE_DAY)[1]
FLIPS60 = "the flips of line60"
FIVE = ("b2", "b3", "x1", "x2", "x3p")
CLOSE_COLUMNS = ["table", "key", "way", "close_position_on_tape", "close_received_ns"]


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


def plain(path: Path, columns) -> dict:
    t = pq.read_table(path, columns=list(columns))
    return {c: t.column(c).to_pylist() for c in columns}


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
    kept, calls, lines, closes = [], [], [], []
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        lines += [(k, x) for x in out["stack-lines"]]
        closes += [(k, x) for x in out["stack-closes"]]
        assert out["stack-closes"] == sorted(out["stack-closes"], key=lambda x: (x["table"], x["key"], x["way"]))
        kept.append(row["position_on_tape"])
    real.end()
    said(f"walked {real.book.rows} stored rows in {time.monotonic() - began:.1f} s; closes given {len(closes)}, lines "
         f"{len(lines)}, most lines open at once {real.tallies['most_lines_open']}, open at the end by way "
         f"{real.tallies['ways_open_at_the_end']}")
    return dict(real=real, kept=kept, calls=calls, lines=lines, closes=closes)


@pytest.fixture(scope="module")
def stored(day):
    """The placed layers, the calls' stored numbers turned into the real-time keys (the calls in the same order, as
    `test_slices_3_4` check 10 holds)."""
    calls = plain(ROWS / f"stack-calls-{DAY}.parquet", ["call_line", "line", "way", "tick_position_on_tape"])
    assert len(calls["call_line"]) == len(day["calls"])
    for i, (_, c) in enumerate(day["calls"]):
        assert (calls["line"][i], calls["way"][i], calls["tick_position_on_tape"][i]) == (c["line"], c["way"], c["tick_position_on_tape"])
    key_of = dict(zip(calls["call_line"], (c["call_line"] for _, c in day["calls"])))
    lines = plain(ROWS / f"stack-lines-{DAY}.parquet", ["table", "key", "kind", "apart"])
    kinds, made = {}, set()
    for table, key, kind in zip(lines["table"], lines["key"], lines["kind"]):
        real = key if table == 0 else key_of[key]
        kinds[(table, real)] = kind
        if table == 0 or kind == FLIPS60:
            made.add((table, real))
    closes = plain(ROWS / f"stack-closes-{DAY}.parquet", CLOSE_COLUMNS)
    rows = [dict(zip(CLOSE_COLUMNS, v)) for v in zip(*(closes[c] for c in CLOSE_COLUMNS))]
    for r in rows:
        if r["table"] == 1:
            r["key"] = key_of[r["key"]]
    apart = {(t, k if t == 0 else key_of[k]) for t, k, a in zip(lines["table"], lines["key"], lines["apart"]) if a}
    return dict(rows=rows, made=made, kinds=kinds, apart=apart, key_of=key_of)


def test_16_the_closes_equal_the_placed_stack_closes(day, stored):
    wanted = [r for r in stored["rows"] if r["way"] in FIVE and (r["table"], r["key"]) in stored["made"]]
    ident = lambda r: (r["table"], r["key"], r["way"])
    ours = [x for _, x in day["closes"]]
    missing = sorted(set(map(ident, wanted)) - set(map(ident, ours)))
    extra = sorted(set(map(ident, ours)) - set(map(ident, wanted)))
    for what, found in (("MISSING", missing), ("EXTRA", extra)):
        for f in found:
            print(f"[{DAY}] (16) {what}: {f}")
    assert not missing and not extra, f"(16) {len(missing)} missing, {len(extra)} extra"
    assert len(ours) == len(set(map(ident, ours))), "(16) a way closed twice"
    differences = [(a, b) for a, b in zip(ours, wanted) if a != b]
    for a, b in differences:
        print(f"[{DAY}] (16) DIFFERENCE made {a}, stored {b}")
    assert not differences, f"(16) {len(differences)} differences (tick or order)"
    for k, x in day["closes"]:
        assert day["kept"][k] == x["close_position_on_tape"], "(16) a close was given back at another tick than its own"
    other = collections.Counter((r["way"], stored["kinds"].get((r["table"], r["key"]), "no line"))
                                for r in stored["rows"] if not (r["way"] in FIVE and (r["table"], r["key"]) in stored["made"]))
    said(f"(16) closes against the placed stack-closes: {len(wanted)} rows of the five ways of lines made, in the stored "
         f"order, each at its own tick, 0 missing, 0 extra, 0 differences; not compared {sum(other.values())} rows")
    for (way, kind), n in sorted(other.items()):
        said(f"(16) not compared: way {way}, kind {kind!r}: {n} rows")
    open_lines = stored["made"] - stored["apart"]
    for way in FIVE:
        closed = sum(1 for r in wanted if r["way"] == way)
        assert day["real"].tallies["ways_open_at_the_end"][way] == len(open_lines) - closed, f"(16) open at the end: {way}"
    said(f"(16) {len(open_lines)} lines made that are not apart; still open at the end by way {day['real'].tallies['ways_open_at_the_end']}")


def test_16b_bail_1_against_the_tables_that_hold_it(day, stored):
    b1 = day["real"].ways.b1
    join = plain(ROWS / "afterwards" / "swing-trades" / f"research-swing-trades-{DAY}.parquet",
                 ["trade_line", "b1_position_on_tape"])
    differences = [(n, b1.get((0, n)), v) for n, v in zip(join["trade_line"], join["b1_position_on_tape"])
                   if (0, n) not in stored["apart"] and (0, n) in stored["made"] and b1.get((0, n)) != v]
    calls = plain(ROWS / "afterwards" / "swing-fitting" / f"research-fitting-calls-{DAY}.parquet",
                  ["call_line", "b1_position_on_tape"])
    of_calls = 0
    for line, v in zip(calls["call_line"], calls["b1_position_on_tape"]):
        key = stored["key_of"].get(line)
        if (1, key) in stored["made"] and (1, key) not in stored["apart"]:
            of_calls += 1
            if b1.get((1, key)) != v:
                differences.append(((1, key), b1.get((1, key)), v))
    for d in differences:
        print(f"[{DAY}] (16b) b1 DIFFERENCE line {d[0]}: made {d[1]}, stored {d[2]}")
    assert not differences, f"(16b) {len(differences)} differences"
    starts = sum(1 for n in join["trade_line"] if (0, n) in stored["made"] and (0, n) not in stored["apart"])
    said(f"(16b) bail 1: {starts} starts and {of_calls} flips of line60 not apart compared, 0 differences")


def chosen_rows(kept: list, stored: dict) -> dict:
    """Rows of the real tape, chosen from the rows and the stored closes alone."""
    position = np.array(kept, np.int64)
    at = np.sort(np.searchsorted(position, np.array([r["close_position_on_tape"] for r in stored["rows"]
                                                     if r["way"] in FIVE and (r["table"], r["key"]) in stored["made"]], np.int64)))
    pick = lambda share: int(at[int(len(at) * share)])
    return {"just before a close": pick(0.2) - 1, "at a close": pick(0.35), "just after a close": pick(0.5) + 1,
            "just before a later close": pick(0.65) - 1, "at a later close": pick(0.8), "just before a late close": pick(0.95) - 1}


def test_14_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day, stored):
    where = chosen_rows(day["kept"], stored)
    wanted = dict(sorted((k, what) for what, k in where.items()))
    assert len(wanted) >= 6, "fewer than six distinct rows were chosen"
    real = fresh()
    calls, lines, closes, done = [], [], [], 0
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        lines += [(k, x) for x in out["stack-lines"]]
        closes += [(k, x) for x in out["stack-closes"]]
        if k in wanted:
            # `real` has at this moment been handed exactly the rows up to row k and nothing else
            assert calls == [(i, c) for i, c in day["calls"] if i <= k], f"(14) calls at {wanted[k]} (row {k})"
            assert lines == [(i, x) for i, x in day["lines"] if i <= k], f"(14) lines at {wanted[k]} (row {k})"
            assert closes == [(i, x) for i, x in day["closes"] if i <= k], f"(14) closes at {wanted[k]} (row {k})"
            said(f"(14) prefix up to row {k} ({wanted[k]}): {len(calls)} calls, {len(lines)} lines, {len(closes)} closes, 0 differences")
            done += 1
            if done == len(wanted):
                break
    assert done == len(wanted)
