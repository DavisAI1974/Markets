"""THE CUT TAPE (check 21): the leakage gate of the real-time ROOT, on the REAL stored rows of a build day (no made-up
number). The row files are written again holding only the rows up to a chosen row, unchanged, the book pictures linked;
the facts-only run is made on the cut folder; every fact and every inside value it wrote is held, row for row, to what the
whole-day run wrote up to that row, and it wrote nothing more. The reads and humps of trades leaving after the cut's last
tick (made when the run is told the trade day has ended, seen by no tick: their place on the tape is empty) are held to
lie after the cut row's received time, and BY THEIR MOMENT to the whole-day run's own reads and humps:
  a read, before the first print with a side after the cut row: every field but the tick that saw it (from that trade on
    the whole day's line holds a trade the cut tape never had, so its reads are other reads and cannot be held);
  a hump, before the first print of any kind after the cut row: every field but the tick that saw it; from that print to
    the first print with a side: the fields no print enters (not `print`, `print_position`, `key`, `first`: they name the
    print standing at the hump's first read, and the whole day has a print there that the cut tape never had).
What cannot be held is counted and said.

`odcore/leakage.py` is not used: it shuffles later prices and sizes. The whole-day run is read from
`$RT_RUNS/facts-<N>/` (check 19).

    RESEARCH_DAY=20231003 python3 -m pytest tests/agent_program/test_real_time_cut_tape.py -s
"""
import datetime as dt
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

pq = pytest.importorskip("pyarrow.parquet")

from root import tape
from root.calendar import parse_trade_day, trade_day_bounds

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
RUNS = Path(os.environ.get("RT_RUNS", "/home/user/out/r1101/outputs"))
SCRATCH = Path(os.environ.get("RT_SCRATCH", "/home/user/out/r1101/scratch"))
REPO = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-lines-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
FROM_NS, TO_NS = trade_day_bounds(TRADE_DAY)
CUTS = ("inside an exchange event", "between two ticks that share a nanosecond", "just before a call's tick",
        "just before an origin", "just before a close")


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


@pytest.fixture(scope="module")
def cuts():
    """{the cut: (the last row's position, its received time)}, chosen from the stored rows and tables alone."""
    got = [(p, v) for p, v in tape.rows_for_calculations(ROWS, TRADE_DAY, ["received_time_ns", "ends_exchange_event"])]
    position = np.array([p for p, _ in got], np.int64)
    received = np.array([v[0] for _, v in got], np.int64)
    ends = np.array([v[1] for _, v in got], bool)

    def at_share(where, share):
        return int(where[int(len(where) * share)])

    def place_before(name, column, share):
        t = pq.read_table(ROWS / name, columns=[column]).column(0).to_numpy()
        return at_share(np.sort(np.searchsorted(position, t)), share) - 1

    rows = dict(zip(CUTS, (
        at_share(np.flatnonzero(~ends), 0.25),
        at_share(np.flatnonzero(received[1:] == received[:-1]), 0.45),
        place_before(f"stack-calls-{DAY}.parquet", "tick_position_on_tape", 0.6),
        place_before(f"stack-lines-{DAY}.parquet", "origin_position_on_tape", 0.75),
        place_before(f"stack-closes-{DAY}.parquet", "close_position_on_tape", 0.9))))
    return {what: (int(position[k]), int(received[k])) for what, k in rows.items()}


def cut_folder(k: int, last: int) -> Path:
    folder = SCRATCH / f"cut-{DAY}-{k}"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "wall").mkdir(parents=True)
    for path in tape.stored_row_files(ROWS, TRADE_DAY):
        positions = pq.read_table(path, columns=["position_on_tape"]).column(0).to_numpy()
        n = int(np.searchsorted(positions, last, "right"))
        if n:
            pq.write_table(pq.read_table(path).slice(0, n), folder / "wall" / path.name)
    for p in sorted(ROWS.glob(f"book-pictures-{DAY}-part*.parquet")):
        (folder / "wall" / p.name).symlink_to(p.resolve())
    return folder


def rows_of(path: Path) -> list:
    return pq.read_table(path).to_pylist()


def next_prints(last: int) -> tuple:
    """(received time of the first print after the cut row, of the first print with a side after it); none: no limit."""
    none = 1 << 63
    first = sided = none
    for p, (received, action, side) in tape.rows_for_calculations(ROWS, TRADE_DAY, ["received_time_ns", "action", "side"]):
        if p > last and action == "T":
            first = min(first, received)
            if side in ("B", "A"):
                sided = received
                break
    return first, sided


SEEN = ("seen", "given_at_position_on_tape")
OF_A_PRINT = ("print", "print_position", "key", "first")


def hold_late(name: str, late: list, whole: list, last_received: int, first_print: int, first_sided: int) -> tuple:
    """The cut run's rows of no tick against the whole-day run's rows of the same moments: (held whole, held in the fields
    no print enters, not held)."""
    hump = "humps" in name
    ident = (lambda r: (r["line"], r["hump"])) if hump else (lambda r: r["moment"])
    there = {ident(r): r for r in whole if last_received < r["moment"] < first_sided and (hump or r["trade"] is None)}
    within = [r for r in late if r["moment"] < first_sided]
    assert sorted(map(ident, within)) == sorted(there), f"(21) {name}: rows of no tick {sorted(map(ident, within))[:5]} against {sorted(there)[:5]}"
    full = part = 0
    for a in within:
        b = there[ident(a)]
        out = SEEN + (OF_A_PRINT if hump and a["moment"] >= first_print else ())
        different = [(c, a.get(c), b.get(c)) for c in dict.fromkeys([*a, *b]) if c not in out and a.get(c) != b.get(c)]
        assert not different, f"(21) {name}: the row of no tick at {a['moment']}: {different}"
        part += len(out) > len(SEEN)
        full += len(out) == len(SEEN)
    return full, part, len(late) - len(within)


@pytest.mark.parametrize("k", range(len(CUTS)))
def test_21_the_cut_tape(k, cuts):
    what = CUTS[k]
    last, last_received = cuts[what]
    whole = RUNS / f"facts-{DAY}"
    assert (whole / "real-time-header.json").exists(), f"the whole-day run of check 19 is not at {whole}"
    began = time.monotonic()
    folder = cut_folder(k, last)
    try:
        expect = sum(1 for _, (r,) in tape.rows_for_calculations(folder / "wall", TRADE_DAY, ["received_time_ns"])
                     if FROM_NS <= r < TO_NS)
        done = subprocess.run(
            [sys.executable, "-m", "tools.decider.real_time_feed", "--rows", str(folder / "wall"), "--trade-day",
             TRADE_DAY.isoformat(), "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--expect-rows", str(expect), "--mode",
             "facts-only", "--out", str(folder / "out")],
            cwd=REPO, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True)
        assert done.returncode == 0, done.stdout + done.stderr
        names = sorted(p.name for p in whole.glob("*.parquet"))
        assert sorted(p.name for p in (folder / "out").glob("*.parquet")) == names, "another set of files was written"
        held, after = 0, {}
        first_print, first_sided = next_prints(last)
        for name in names:
            full = [r for r in rows_of(whole / name)
                    if r["given_at_position_on_tape"] is not None and r["given_at_position_on_tape"] <= last]
            ours = rows_of(folder / "out" / name)
            late = [r for r in ours if r["given_at_position_on_tape"] is None]
            ours = [r for r in ours if r["given_at_position_on_tape"] is not None]
            assert all(r["moment"] > last_received for r in late), f"{name}: a read of no tick at or before the cut"
            whole_rows = rows_of(whole / name)
            if late or "reads-" in name or "humps" in name:
                full_late, part_late, not_held = hold_late(name, late, whole_rows, last_received, first_print, first_sided)
                if late:
                    after[name] = dict(made=len(late), held_whole=full_late, held_in_the_fields_no_print_enters=part_late,
                                       not_held_at_or_after_the_next_print_with_a_side=not_held)
            assert len(ours) == len(full), f"(21) {what}: {name}: {len(ours)} rows written, {len(full)} in the whole day's run"
            for i, (a, b) in enumerate(zip(ours, full)):
                columns = dict.fromkeys([*a, *b])
                different = [(c, a.get(c), b.get(c)) for c in columns if a.get(c) != b.get(c)]
                assert not different, f"(21) {what}: {name}, row {i}: {different}"
            held += len(ours)
        said(f"(21) cut {what}: rows up to place {last} ({expect} of the trade day); {len(names)} files, {held} rows held to "
             f"the whole day's run, 0 differences, nothing more written; made after the last tick {after}; "
             f"{time.monotonic() - began:.1f} s")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
