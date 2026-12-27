"""THE WIDENING'S FIRST RUN (W1-a), on the REAL stored rows of a build day (no made-up number): every row of the three placed
layers as far as W1 makes them, against what the real-time ROOT gives back one stored row at a time.

  stack-lines   every row, every kind: none missing, none extra, each at its origin's own tick, in the stored order; every
                column made, the `at_the_origin__` columns of all ten ways among them;
  stack-closes  every row, every way: none missing, none extra, each given back at its own closing tick, the stored order;
  stack-calls   the five plain columns (and the rest made), each row at its own tick;
  the prefix    a second one handed only the rows up to a chosen row has given back exactly the same, the new rows among it.

Only counts of rows are printed. The stored tables are opened by this check only.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_widening_1.py -s
"""
import collections
import datetime as dt
import os
import resource
from pathlib import Path

import numpy as np
import pytest

pq = pytest.importorskip("pyarrow.parquet")

from root.calendar import parse_trade_day, trade_day_bounds
from root_real_time import COLUMNS, RealTimeRoot
from root_real_time.ways import WAYS
from stored_rows import all_rows, seated

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-lines-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
CLOSES = trade_day_bounds(TRADE_DAY)[1]
FIVE_PLAIN = ("hump", "began_by", "seen_at_its_tick", "standing__contracts", "tick_received_ns")
LAYERS = ("stack-lines", "stack-calls", "stack-closes")
PLACE = {"stack-lines": "origin_position_on_tape", "stack-calls": "tick_position_on_tape",
         "stack-closes": "close_position_on_tape"}


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


def rows_of(path: Path, columns) -> list:
    t = pq.read_table(path, columns=list(columns))
    out = (t.column(c).to_pylist() for c in columns)
    return [{c: None if isinstance(v, float) and v != v else v for c, v in zip(columns, values)} for values in zip(*out)]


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
    real = fresh()
    given, position = {layer: [] for layer in LAYERS}, []
    for k, (row, out) in enumerate(walk(real)):
        for layer in LAYERS:
            given[layer] += [(k, x) for x in out[layer]]
        position.append(row["position_on_tape"])
    real.end()
    said(f"walked {real.book.rows} stored rows; given { {l: len(v) for l, v in given.items()} }; {real.tallies}")
    return dict(real=real, given=given, position=position)


@pytest.fixture(scope="module")
def stored(day):
    """The three layers, the stored numbers of calls turned into the real-time keys."""
    columns = {layer: list(day["given"][layer][0][1]) for layer in LAYERS}
    columns["stack-calls"] = sorted({c for _, x in day["given"]["stack-calls"] for c in x})
    calls = rows_of(ROWS / f"stack-calls-{DAY}.parquet", columns["stack-calls"])
    assert len(calls) == len(day["given"]["stack-calls"]), "stack-calls: rows"
    key_of = {s["call_line"]: c["call_line"] for s, (_, c) in zip(calls, day["given"]["stack-calls"])}
    assert len(key_of) == len(calls) == len(set(key_of.values()))
    out = {"stack-calls": [dict(s, call_line=key_of[s["call_line"]]) for s in calls]}
    for layer in ("stack-lines", "stack-closes"):
        got = rows_of(ROWS / f"{layer}-{DAY}.parquet", columns[layer])
        out[layer] = [dict(s, key=s["key"] if s["table"] == 0 else key_of[s["key"]]) for s in got]
    return out


@pytest.mark.parametrize("layer", ("stack-lines", "stack-closes"))
def test_w1a_every_row_in_the_stored_order_at_its_own_tick(layer, day, stored):
    ident = ((lambda r: (r["table"], r["key"])) if layer == "stack-lines" else (lambda r: (r["table"], r["key"], r["way"])))
    ours, theirs = [x for _, x in day["given"][layer]], stored[layer]
    missing = sorted(set(map(ident, theirs)) - set(map(ident, ours)))
    extra = sorted(set(map(ident, ours)) - set(map(ident, theirs)))
    assert not missing and not extra, f"{layer}: {len(missing)} missing {missing[:20]}, {len(extra)} extra {extra[:20]}"
    assert len(ours) == len(theirs) == len(set(map(ident, ours))), f"{layer}: a row twice"
    different = [(ident(b), c, a.get(c), b[c]) for a, b in zip(ours, theirs) for c in b if a.get(c) != b[c]]
    assert not different, f"{layer}: {len(different)} differences, the first {different[:20]}"
    for k, x in day["given"][layer]:
        assert day["position"][k] == x[PLACE[layer]], f"{layer}: a row given back at another tick than its own"
    by = collections.Counter((r["table"], r["kind"]) if layer == "stack-lines" else r["way"] for r in theirs)
    said(f"{layer}: {len(ours)} rows against {len(theirs)} stored, {len(theirs[0])} columns, 0 differences; by "
         f"{'table and kind' if layer == 'stack-lines' else 'way'} {dict(sorted(by.items()))}")
    if layer == "stack-lines":
        filled = {w: sum(r[f"at_the_origin__{w}"] is not None for r in theirs) for w in WAYS}
        assert all(f"at_the_origin__{w}" in theirs[0] for w in WAYS)
        said(f"stack-lines: at_the_origin__ filled by way {filled}")
    else:
        assert {r["way"] for r in theirs} == set(WAYS)
        apart = {(r["table"], r["key"]) for r in stored["stack-lines"] if r["apart"]}
        lines = {(r["table"], r["key"]) for r in stored["stack-lines"]} - apart
        for w in WAYS:
            gone = by[w] + sum(r[f"at_the_origin__{w}"] is not None for r in stored["stack-lines"])
            assert day["real"].tallies["ways_open_at_the_end"][w] == len(lines) - gone, f"open at the end: {w}"
        said(f"most lines open at once {day['real'].tallies['most_lines_open']}; not apart {len(lines)}; open at the end by "
             f"way {day['real'].tallies['ways_open_at_the_end']}")


def test_w1a_the_five_plain_columns_of_stack_calls(day, stored):
    different, values = [], 0
    for (k, row), s in zip(day["given"]["stack-calls"], stored["stack-calls"]):
        assert day["position"][k] == row["tick_position_on_tape"]
        assert set(FIVE_PLAIN) <= set(row)
        values += len(row)
        different += [(row["call_line"], c, row[c], s[c]) for c in row if row[c] != s[c]]
    assert not different, f"stack-calls: {len(different)} differences, the first {different[:20]}"
    said(f"stack-calls: {len(stored['stack-calls'])} rows, {values} values, the five plain columns among them, 0 differences")


def chosen_rows(day, stored) -> dict:
    """Rows of the real tape chosen from the stored tables alone: at and beside rows W1 adds."""
    position = np.array(day["position"], np.int64)

    def at(places, share):
        where = np.sort(np.searchsorted(position, np.array(places, np.int64)))
        return int(where[int(len(where) * share)])

    closes = {w: [r["close_position_on_tape"] for r in stored["stack-closes"] if r["way"] == w] for w in WAYS}
    other = [r["origin_position_on_tape"] for r in stored["stack-lines"]
             if r["table"] == 1 and r["kind"] != "the flips of line60"]
    closed_there = [r["origin_position_on_tape"] for r in stored["stack-lines"]
                    if r["at_the_origin__bq"] is not None or r["at_the_origin__x3q"] is not None]
    return {"at a close of the print bail": at(closes["b1"], 0.2), "just before a close of the quote bail": at(closes["bq"], 0.35) - 1,
            "at a close of the guard's quote form": at(closes["x3q"], 0.5), "just after a handover": at(closes["j2"], 0.65) + 1,
            "at an origin of a call that was not made before": at(other, 0.8),
            "at an origin closed at it": at(closed_there, 0.9)}


def test_w1a_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day, stored):
    where = chosen_rows(day, stored)
    wanted = dict(sorted((k, what) for what, k in where.items()))
    assert len(wanted) >= 6, "fewer than six distinct rows were chosen"
    real = fresh()
    given, done = {layer: [] for layer in LAYERS}, 0
    for k, (row, out) in enumerate(walk(real)):
        for layer in LAYERS:
            given[layer] += [(k, x) for x in out[layer]]
        if k in wanted:
            for layer in LAYERS:
                assert given[layer] == [(i, x) for i, x in day["given"][layer] if i <= k], f"{layer} at {wanted[k]} (row {k})"
            said(f"prefix up to row {k} ({wanted[k]}): { {l: len(v) for l, v in given.items()} }, 0 differences")
            done += 1
            if done == len(wanted):
                break
    assert done == len(wanted)
