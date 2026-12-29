"""The check of W3a, the members that are not forms of the count, on the REAL stored rows of a build day (no made-up
number). Every stored row is handed to the real-time ROOT one at a time; then every row of the stored `stack-lines`, of
every kind of line, is held to the rows given back, every one of the members, and every call of either line and any kind
is held to the stored table's rows of the calls. The prefix check: a second real-time ROOT handed only the rows up to a chosen row has given back and
made exactly the same up to that row. It prints counts, seconds and memory, and no result.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_widening_3a.py -s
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
from root_real_time.wide import CALLS_ONLY, STARTS_ONLY, WIDE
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
COLUMNS_OF_A_MEMBER = [f"m__{m}" for m in WIDE]


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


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
    calls, lines = [], []
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        lines += [(k, x) for x in out["stack-lines"]]
    real.end()
    said(f"walked {real.book.rows} stored rows in {time.monotonic() - began:.1f} s; lines given {len(lines)}, calls "
         f"given {len(calls)}; the flow over 300 seconds: {len(real.wide.flow.reads)} reads")
    return dict(real=real, calls=calls, lines=lines)


@pytest.fixture(scope="module")
def stored(day):
    """The stored rows of `stack-lines` (the members), and each stored call's number to the real-time key (by line, tick
    and way, then by order inside them)."""
    t = pq.read_table(ROWS / f"stack-lines-{DAY}.parquet", columns=["table", "key", "kind"] + COLUMNS_OF_A_MEMBER)
    lines = t.to_pylist()
    c = pq.read_table(ROWS / f"stack-calls-{DAY}.parquet", columns=["call_line", "line", "way", "tick_position_on_tape"])
    there = collections.defaultdict(collections.deque)
    for s in c.to_pylist():
        there[(s["line"], s["tick_position_on_tape"], s["way"])].append(s["call_line"])
    number = {}
    for calls in day["real"].calls.by_line.values():
        for call in calls:
            number[there[(call["line"], call["tick"], call["sd"])].popleft()] = call
    assert not any(there.values()), "a stored call has no call made"
    return dict(lines=lines, number=number)


def settle(what: str, differences: list, compared: int) -> None:
    by_member = collections.Counter(m for _, m, _, _ in differences)
    for member, n in by_member.items():
        first = next(d for d in differences if d[1] == member)
        print(f"[{DAY}] {what} DIFFERENCE {member}: {n} rows; first {first[0]}: made {first[2]!r}, stored {first[3]!r}")
    said(f"{what}: {compared} values compared, {len(differences)} differences in {len(by_member)} members")
    assert not differences, f"{what}: {len(differences)} differences in {sorted(by_member)}"


def test_the_57_names_are_the_split_ones():
    assert len(WIDE) == len(set(WIDE)) == 57


def test_every_row_of_every_kind(day, stored):
    by_key = {call["key"]: number for number, call in stored["number"].items()}
    made = {(x["table"], x["key"] if x["table"] == 0 else by_key[x["key"]]): x for _, x in day["lines"]}
    wanted = {(s["table"], s["key"]): s for s in stored["lines"]}
    assert len(day["lines"]) == len(made) and len(stored["lines"]) == len(wanted), "a row twice"
    assert set(made) == set(wanted), f"{len(set(wanted) - set(made))} rows missing, {len(set(made) - set(wanted))} extra"
    differences = [(identity, m, made[identity][m], s[m]) for identity, s in wanted.items()
                   for m in COLUMNS_OF_A_MEMBER if made[identity][m] != s[m]]
    settle(f"the {len(wanted)} rows ({dict(collections.Counter(t for t, _ in wanted))} by table)", differences,
           len(wanted) * len(COLUMNS_OF_A_MEMBER))


def test_every_call_of_any_kind(day, stored):
    """The words of every call that has an origin, of every kind."""
    rows = [s for s in stored["lines"] if s["table"] == 1]
    have = {number: call for number, call in stored["number"].items() if "wide_words" in call}
    assert {s["key"] for s in rows} == set(have), "the stored rows of the calls are not the calls with words"
    names = [m for m in WIDE if m not in STARTS_ONLY]
    differences = [(s["key"], m, have[s["key"]]["wide_words"][m], s[f"m__{m}"]) for s in rows for m in names
                   if have[s["key"]]["wide_words"][m] != s[f"m__{m}"]]
    held = collections.Counter(s["kind"] for s in rows)
    settle(f"every call by its stored kind ({dict(held)})", differences, len(rows) * len(names))
    not_on = [m for m in STARTS_ONLY if any(s[f"m__{m}"] != "not on this table" for s in rows)]
    assert not not_on, f"a member of the starts alone is held on a call: {not_on}"
    assert all(s[f"m__{m}"] == "not on this table" for s in stored["lines"] if s["table"] == 0 for m in CALLS_ONLY)


def test_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day, stored):
    positions = np.array([row["position_on_tape"] for gated, row in all_rows(ROWS, TRADE_DAY, ["position_on_tape"]) if gated],
                         np.int64)
    ticks = np.sort(np.array([call["tick"] for call in stored["number"].values()], np.int64))
    origins = np.sort(np.array([x["origin_position_on_tape"] for _, x in day["lines"]], np.int64))
    at = lambda where, share: int(np.searchsorted(positions, where[int(len(where) * share)]))
    chosen = {at(ticks, 0.25) - 1, at(ticks, 0.75) - 1, at(origins, 0.4) + 1, at(origins, 0.9) + 1, at(ticks, 0.55),
              at(origins, 0.65)}
    assert len(chosen) == 6, "six distinct rows were not chosen"
    real = fresh()
    lines, done = [], 0
    for k, (row, out) in enumerate(walk(real)):
        lines += [(k, x) for x in out["stack-lines"]]
        if k in chosen:
            assert lines == [(i, x) for i, x in day["lines"] if i <= k], f"lines up to row {k}"
            full = {c["key"]: c for calls in day["real"].calls.by_line.values() for c in calls}
            words = [c for calls in real.calls.by_line.values() for c in calls if "wide_words" in c]
            assert all(c["wide_words"] == full[c["key"]]["wide_words"] for c in words), f"calls' words up to row {k}"
            said(f"prefix up to row {k}: {len(lines)} lines and {len(words)} calls' words, 0 differences")
            done += 1
            if done == len(chosen):
                break
    assert done == len(chosen)
