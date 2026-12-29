"""THE RUN PROGRAM OF THE REAL-TIME ROOT (entry N-28; the plan's C2): the stored rows of one trade day, one at a time, to
`root_real_time`, blind to the calculations made afterwards.

  python3 -m tools.decider.real_time_feed --rows <the wall> --trade-day D --from-ns N --to-ns N --expect-rows N
          --mode the-book-alone | facts-only | with-the-trader --out <folder of the run>
          [--go <go file> --platform <paper-trading-platform checkout>] [--stacks <file of stacks>]

THE WALL is the folder given as --rows: it holds only the trade day's stored row files and its book picture files (links
allowed); the program lists it and stops, before a row is read, if it holds anything else. No research column, no stored
line, no stack layer, no `afterwards/` can be opened through it.

THE WALK is `feed_rows.Walk` asked for no layer: it says which rows are ticks of the trade day, and the program stops if a
tick arrives with anything on it. EVERY STORED ROW goes to the real-time ROOT in tape order: a tick to `tick`, every other
row to `outside` (the book alone).

MODES: `the-book-alone` (no calculation); `facts-only` (no trader; every fact and what was made inside is written);
`with-the-trader` (the same, and each tick is handed to the stack trader's own `Trader`, unchanged, with the facts laid on
the tick as the walk lays the three placed layers; needs a go).

THE GO: a file in a folder named `go` under `paper-trading`, read by the platform's `read_go` for this program, trade day
and stretch; beside it `runs_allowed_by_mode`, held here: one line a run in `<go file>.runs.jsonl`, and a go's runs of a
mode are counted by its `go_id` over EVERY `*.runs.jsonl` of the go file's folder, whatever a file is named. Where it names
`stacks_file_sha256`, the file of stacks given must be that one; in the mode with the trader it must name one. A go whose
`given_by` begins "a check" runs only the book alone, on a build day. ANY OTHER GO IS HELD TO GIT: its file lies in the
folder `paper-trading/go` of a git work tree, is tracked there and equals what that work tree's HEAD holds (one call,
`git rev-parse`), and the run's header records the work tree, HEAD's commit, the path and the blob. The rows are counted,
the stretch checked and a file of stacks given is loaded BEFORE the go's run is recorded. Without a go only trade days 2023-10-03 and 2023-10-17 run, in the first two modes. Trade days 2023-10-18 and
2023-10-16 are refused with or without a go. Gross: no fee, fill or slippage.

A STOP IN THE MIDDLE OF A RUN (a book row that does not hold, a row out of place, a stop of the trader) writes the facts
made so far and a header that names the stop and its place, with `whole_run` false; the exit code is 1. So does a failure
while the facts are written: the header names it and the files that were written.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import time
import traceback
from fractions import Fraction
from pathlib import Path

from root import tape
from root_real_time import COLUMNS, RealTimeRoot, RealTimeRootError
from root_real_time.book import Book
from root_real_time.door import MEMBERS
from root_real_time.forms import COUNT_COLUMNS
from root_real_time.ways import WAYS
from tools.decider import feed_rows as fr
from tools.decider.stack_trader import REFUSED_DAYS, day_end_ns, refuse_afterwards

PROGRAM = "tools.decider.real_time_feed"
MODES = ("the-book-alone", "facts-only", "with-the-trader")
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
NO_GO_MODES = MODES[:2]
STACK_TRADER_SHA256 = "59adbf49deac0315be65722293f76c47141aab7d3488f19c1d6e8f114f500062"
NO_GO = "no go: a build day's check"
HEADER = "real-time-header.json"
TRADER_FILES = ("stack-trades.jsonl.gz", "header.json", "stack-pieces.json", "stack-differences.jsonl")
PACKAGE = Path(__file__).resolve().parents[2] / "root_real_time"
LINE_COLUMNS = ("table", "key", "kind", "side", "apart", "apart_free", "dipole_at_the_origin", "origin_position_on_tape",
                "origin_received_ns", "origin_own_quote_steps", "origin_other_quote_steps",
                *(f"at_the_origin__{x}" for x in WAYS),
                *(f"m__{m}" for m in MEMBERS))
CALL_COLUMNS = ("call_line", "hump", "line", "began_by", "way", "is_a_flip", "seen_at_its_tick", "tick_received_ns",
                "tick_position_on_tape", "standing__prints", "standing__contracts", "standing__print_steps",
                "standing__fall_into_the_low", "standing__the_mean_of_the_four",
                *COUNT_COLUMNS)
CLOSE_COLUMNS = ("table", "key", "way", "close_position_on_tape", "close_received_ns")
GIVEN = (("stack-lines", LINE_COLUMNS), ("stack-calls", CALL_COLUMNS), ("stack-closes", CLOSE_COLUMNS))


class Stop(RuntimeError):
    """What stops a run."""


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


def refuse_day(day: dt.date) -> None:
    if day in REFUSED_DAYS:
        raise Stop(f"refused: trade day {day.isoformat()}: nothing is read, loaded or made for it")
    fr.refuse_the_test_day(day)


def wall(rows: Path, day: dt.date) -> list:
    """The files of the folder given, in name order; stops if it holds anything beyond the row and book picture files."""
    allowed = re.compile(rf"(rows|book-pictures)-{day:%Y%m%d}-part\d+\.parquet")
    entries = sorted(rows.iterdir())
    extra = [p.name for p in entries if not (allowed.fullmatch(p.name) and p.is_file())]
    if extra:
        raise Stop(f"refused: the folder {rows} holds more than the trade day's row files and book picture files: {extra}")
    if not any(p.name.startswith("rows-") for p in entries):
        raise Stop(f"refused: the folder {rows} holds no stored row file of trade day {day.isoformat()}")
    return entries


def go_folder_holds(path) -> bool:
    """A go file lies in a folder named `go` under `paper-trading`, so its record of runs is one place."""
    folder = Path(path).resolve().parent
    return folder.name == "go" and folder.parent.name == "paper-trading"


def committed_go(path: Path, raw: bytes) -> dict:
    """Where git holds this go file: it lies in `paper-trading/go` of a work tree, and what HEAD holds there is these very
    bytes. One `git` call; stops otherwise."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    done = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel", "HEAD", f"HEAD:./{path.name}"],
                          capture_output=True, text=True, env=env)
    refusal = (f"refused: the go file {path} is no check's, so it must lie in the folder `paper-trading/go` of a git work "
               "tree, tracked there and equal to what HEAD holds")
    if done.returncode != 0:
        raise Stop(f"{refusal} (git said: {' '.join(done.stderr.split())})")
    tree, head, blob = done.stdout.splitlines()
    if path.parent != Path(tree).resolve() / "paper-trading" / "go":
        raise Stop(f"{refusal} (its work tree is {tree})")
    if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != blob:
        raise Stop(f"{refusal} (the file differs from what HEAD {head} holds)")
    return dict(work_tree=tree, head=head, path=f"paper-trading/go/{path.name}", blob=blob)


def read_run_go(platform, path, day: dt.date, from_ns: int, to_ns: int, mode: str) -> dict:
    """The go read by the platform's own `read_go` for this program, trade day and stretch, and its runs of this mode."""
    if not go_folder_holds(path):
        raise Stop(f"refused: the go file {path} is not in a folder named `go` under `paper-trading`")
    fr.load_engine(platform)
    from paper_platform.answers import GoRefused, read_go
    try:
        go = read_go(path, PROGRAM, dict(trade_day=day.isoformat(), stretch=dict(from_ns=from_ns, to_ns=to_ns), answers=False))
    except GoRefused as e:
        raise Stop(str(e)) from None
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != go["sha256"]:
        raise Stop(f"the go file {path} changed while it was read")
    doc = json.loads(raw)
    runs = doc.get("runs_allowed_by_mode")
    if not isinstance(runs, dict) or any(type(n) is not int or n < 1 for n in runs.values()):
        raise Stop(f"the go {go['go_id']!r}: runs_allowed_by_mode is an object of mode names to whole numbers from 1")
    if mode not in runs:
        raise Stop(f"the go {go['go_id']!r} does not name the mode {mode!r}: it is refused")
    check = " ".join(doc["given_by"].split()).casefold().startswith("a check")
    if check and mode != MODES[0]:
        raise Stop(f"the go {go['go_id']!r} is a check's: it opens only {MODES[0]!r}")
    if check and day not in BUILD_DAYS:
        raise Stop(f"refused: the go {go['go_id']!r} is a check's: it opens only the build days "
                   f"{[d.isoformat() for d in BUILD_DAYS]}")
    committed = None if check else committed_go(Path(path).resolve(), raw)
    named = doc.get("stacks_file_sha256")
    if named is not None and not (isinstance(named, str) and re.fullmatch(r"[0-9a-f]{64}", named)):
        raise Stop(f"the go {go['go_id']!r}: stacks_file_sha256 is a sha256 in lower case hex")
    if mode == MODES[2] and named is None:
        raise Stop(f"refused: the go {go['go_id']!r} names no file of stacks: a go of {mode!r} names its file")
    return dict(go, allowed=runs[mode], stacks_file_sha256=named, committed=committed)


def take_a_run(go: dict, mode: str, out: Path) -> None:
    """One line appended to `<go file>.runs.jsonl` before any row is read; refused, writing nothing, when the go's runs of
    this mode, counted over every record of runs in the go file's folder, are used up. The folder itself is locked."""
    path = Path(go["file"]).resolve()
    record = path.parent / (path.name + ".runs.jsonl")
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        used = [json.loads(line) for held in sorted(path.parent.glob("*.runs.jsonl"))
                for line in held.read_text(encoding="utf8").splitlines() if line.strip()]
        n = sum(1 for r in used if r.get("go_id") == go["go_id"] and r.get("mode") == mode)
        if n >= go["allowed"]:
            raise Stop(f"refused: the go {go['go_id']!r} allows {go['allowed']} run(s) of {mode!r} and {n} are recorded in "
                       f"the folder {path.parent}")
        with open(record, "a", encoding="utf8") as f:
            f.write(json.dumps(dict(go_id=go["go_id"], go_file_sha256=go["sha256"], mode=mode,
                                    utc_start=dt.datetime.now(dt.timezone.utc).isoformat(), out=str(out.resolve()))) + "\n")
    finally:
        os.close(folder)


def stored_rows(rows: Path, day: dt.date):
    """Every stored row of the trade day's row files, in tape order, the columns the real-time ROOT takes."""
    import pyarrow.parquet as pq
    for path in tape.stored_row_files(rows, day):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=20000, columns=list(COLUMNS)):
            for values in zip(*(batch.column(c).to_pylist() for c in COLUMNS)):
                yield dict(zip(COLUMNS, values))


def seat_of(rows: Path, day: dt.date, first: dict) -> tuple:
    """(the orders of the book picture of the first stored row or None, the seat said). The package opens nothing."""
    if first["action"] == "R":
        return None, "nothing seated: the first stored row clears the book"
    import numpy as np
    import pyarrow.parquet as pq
    orders = []
    for path in sorted(rows.glob(f"book-pictures-{day:%Y%m%d}-part*.parquet")):
        t = pq.read_table(path, columns=["picture_position", "why", "side", "price", "size"])
        pick = np.flatnonzero((t.column("picture_position").to_numpy() == first["position_on_tape"])
                              & (np.array(t.column("why").to_pylist(), object) == "first written row"))
        if len(pick):
            side, price, size = (t.column(c).to_pylist() for c in ("side", "price", "size"))
            orders += [(side[k], price[k], size[k]) for k in pick.tolist()]
    if not orders:
        raise Stop("no book picture of the first stored row: the book cannot be seated")
    return orders, "the book picture of the first stored row"


def bare(tick) -> None:
    """Stops if a tick of the walk carries anything a layer would put on it."""
    carried = tick.carried_in.get("rows") if tick.carried_in else None
    if tick.per_tick or tick.facts or carried:
        raise Stop(f"refused: the tick of place {tick.position} arrived with a layer on it: {sorted(tick.per_tick)}, "
                   f"{sorted({layer for layer, _ in tick.facts})}")


def laid(out: dict) -> list:
    """The facts of a tick as the walk lays the three placed layers on its `Tick`: the calls, the closes, the lines."""
    return [(layer, row) for layer in ("stack-calls", "stack-closes", "stack-lines") for row in out[layer]]


class Feed:
    """The walk's ticks through the real-time ROOT, every other stored row to the book alone."""

    def __init__(self, rows: Path, day: dt.date, walk):
        self.rows, self.day, self.walk = rows, day, walk
        self.real = RealTimeRoot(day, day_end_ns(day))
        self.seat_said = None
        self.ticks = self.outside = 0
        self.given = {layer: [] for layer, _ in GIVEN}
        self.values = dict(position_on_tape=[], line20=[], line60=[])

    def __iter__(self):
        stream = stored_rows(self.rows, self.day)
        first = next(stream)
        orders, self.seat_said = seat_of(self.rows, self.day, first)
        self.real.seat(orders)
        waiting = [first]

        def every():
            yield waiting.pop()
            yield from stream

        source = every()
        for tick in self.walk:
            bare(tick)
            for row in source:
                if row["position_on_tape"] >= tick.position:
                    break
                self.real.outside(row)
                self.outside += 1
            else:
                raise Stop(f"the tick of place {tick.position} of the walk has no stored row left")
            if row["position_on_tape"] != tick.position or row["received_time_ns"] != tick.received_ns:
                raise Stop(f"alignment: the walk's tick of place {tick.position} is not the stored row's")
            out = self.real.tick(row)
            self.ticks += 1
            for layer, _ in GIVEN:
                self.given[layer] += [dict(r, given_at_position_on_tape=tick.position) for r in out[layer]]
            self.values["position_on_tape"].append(tick.position)
            self.values["line20"].append(self.real.value("line20"))
            self.values["line60"].append(self.real.value("line60"))
            yield tick, out
        for row in source:
            self.real.outside(row)
            self.outside += 1
        self.real.end()


def _plain(value):
    return float(value) if isinstance(value, Fraction) else value


def _write(path: Path, rows: list, columns) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    pq.write_table(pa.table({c: pa.array([_plain(r.get(c)) for r in rows]) for c in columns}), path)


def _columns_of(rows: list, first: tuple) -> list:
    out = dict.fromkeys(first)
    for r in rows:
        out.update(dict.fromkeys(r))
    return list(out)


def inside(real, values: dict) -> dict:
    """{kind: (rows, the columns)} of what was made inside, each row with the place on the tape it was made at (empty: a
    read, or a hump, of trades leaving after the trade day's last tick)."""
    out = {}
    for name, own in (*real.lines.items(), (real.wide.flow.name, real.wide.flow)):
        out[f"reads-{name}"] = ([dict(r, given_at_position_on_tape=r["seen"]) for r in own.reads],
                                ("moment", "trade", "left", "bought", "sold", "flow", "nothing_traded", "position", "seen"))
    out["values"] = ([dict(position_on_tape=p, line20=a, line60=b, given_at_position_on_tape=p)
                      for p, a, b in zip(*(values[c] for c in ("position_on_tape", "line20", "line60")))],
                     ("position_on_tape", "line20", "line60"))
    out["humps"] = ([dict(h, given_at_position_on_tape=h["seen"]) for own in real.lines.values() for h in own.humps],
                    ("line", "hump", "side", "read", "moment", "seen", "leaving", "value", "print", "print_position", "key",
                     "first", "flip"))
    starts, origins = [], []
    for s in real.starts:
        row = {c: s[c] for c in ("number", "prefix", "kind", "sd", "level", "print", "print_position", "print_received")}
        starts.append(dict(row, given_at_position_on_tape=s["print_position"]))
        if s["origin_position"] is not None:
            origins.append(dict(number=s["number"], no_start=s["no_start"], origin_position=s["origin_position"],
                                origin_received=s["origin_received"], given_at_position_on_tape=s["origin_position"],
                                **{sys.intern(f"word__{m}"): v for m, v in s.get("words", {}).items()},
                                **{sys.intern(f"value__{m}"): v for m, v in s.get("values", {}).items()}))
    out["starts"] = (starts, ("number", "prefix", "kind", "sd", "level", "print", "print_position", "print_received"))
    out["starts-at-the-origin"] = (origins, ("number", "no_start", "origin_position", "origin_received"))
    at_tick, at_origin = [], []
    for calls in real.calls.by_line.values():
        for c in calls:
            row = dict(key=c["key"], line=c["line"], hump=c["hump"], sd=c["sd"], flip=c["flip"], tick=c["tick"],
                       level=c["level"], seen_at_its_tick=c["seen"], given_at_position_on_tape=c["tick"])
            row.update({f"figure__{k}": v for k, v in c["figures"].items()})
            row.update({f"standing__{k}": v for k, v in c["standing"].items()})
            row.update({f"count__{k}": v for k, v in (c["counts"] or {}).items()})
            at_tick.append(row)
            if c["origin_position"] is not None:
                row = dict(key=c["key"], line=c["line"], hump=c["hump"], origin_position=c["origin_position"],
                           origin_received=c["origin_received"], no_way_out_read=c["no_way_out_read"], broke=c["broke"],
                           given_at_position_on_tape=c["origin_position"])
                row.update({sys.intern(f"word__{m}"): v for m, v in c.get("words", {}).items()})
                row.update({sys.intern(f"value__{m}"): v for m, v in c.get("values", {}).items()})
                at_origin.append(row)
    out["calls"] = (at_tick, ("key", "line", "hump", "sd", "flip", "tick", "level", "seen_at_its_tick"))
    out["calls-at-the-origin"] = (at_origin, ("key", "line", "hump", "origin_position", "origin_received", "no_way_out_read",
                                              "broke"))
    out["b1"] = ([dict(table=t, key=k, position=p, given_at_position_on_tape=p) for (t, k), p in real.ways.b1.items()],
                 ("table", "key", "position"))
    return out


def write_facts(out: Path, day: dt.date, feed: Feed, written: list) -> None:
    """Writes every fact and what was made inside; the name of each file goes into `written` once it stands. The rows of a
    layer are let go as soon as their file is written."""
    n = f"{day:%Y%m%d}"

    def write(kind: str, rows: list, columns) -> None:
        name = f"real-time-{kind}-{n}.parquet"
        _write(out / name, rows, columns)
        written.append(name)

    for layer, columns in GIVEN:
        write(layer, feed.given[layer], [*columns, "given_at_position_on_tape"])
        feed.given[layer] = []
    for kind, (rows, first) in inside(feed.real, feed.values).items():
        write(f"inside-{kind}", rows, _columns_of(rows, (*first, "given_at_position_on_tape")))


def counts(real) -> dict:
    return dict(tallies=real.tallies, the_second_thing={k: [list(c) for c in v] for k, v in real.counted.items()},
                reads={name: len(own.reads) for name, own in real.lines.items()},
                reads_after_the_last_tick={name: sum(r["seen"] is None for r in own.reads) for name, own in real.lines.items()},
                humps={name: len(own.humps) for name, own in real.lines.items()}, starts=len(real.starts),
                calls={name: len(c) for name, c in real.calls.by_line.items()}, lines_added_to_the_ways=len(real.ways.lines))


def stop_of(e: Exception, feed) -> dict:
    """The stop, and its place: the last row handed to the real-time ROOT."""
    real = None if feed is None else feed.real
    return dict(kind=type(e).__name__, said=str(e), after=dict(
        last_row_of_the_book=None if real is None else real.book.last_position,
        last_tick_handed=None if real is None else real.last_position,
        last_tick_received_ns=None if real is None else real.last_received,
        ticks=None if feed is None else feed.ticks, other_rows=None if feed is None else feed.outside))


def book_alone(rows: Path, day: dt.date) -> dict:
    """The rows to a book alone, seated the same way; no calculation is made."""
    gate = {p for p, _ in tape.rows_for_calculations(rows, day, [])}
    stream = stored_rows(rows, day)
    first = next(stream)
    orders, seat = seat_of(rows, day, first)
    book, differs, inside_, outside = Book(orders), None, 0, 0

    def every():
        yield first
        yield from stream

    for row in every():
        try:
            book.row(row)
        except RealTimeRootError as e:
            differs = str(e)
            break
        if row["position_on_tape"] in gate:
            inside_ += 1
        else:
            outside += 1
    return dict(seat=seat, book_seat=book.seated, rows_walked_of_the_trade_day=inside_, rows_walked_outside_it=outside,
                first_row_that_differs=differs)


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog=f"python3 -m {PROGRAM}", description="The real-time ROOT over the stored rows of one trade day.")
    a.add_argument("--rows", required=True, help="the wall: the trade day's row files and book picture files alone")
    a.add_argument("--trade-day", required=True, help="YYYY-MM-DD")
    a.add_argument("--from-ns", required=True, type=int)
    a.add_argument("--to-ns", required=True, type=int)
    a.add_argument("--expect-rows", required=True, type=int)
    a.add_argument("--mode", required=True, choices=MODES)
    a.add_argument("--out", required=True)
    a.add_argument("--go")
    a.add_argument("--platform")
    a.add_argument("--stacks")
    args = a.parse_args(argv)
    began = time.time()
    try:
        day = dt.date.fromisoformat(args.trade_day)
        refuse_day(day)
        if not args.go:
            if args.mode not in NO_GO_MODES:
                raise Stop(f"refused: the mode {args.mode!r} always needs a go")
            if day not in BUILD_DAYS:
                raise Stop(f"refused: without a go file only trade days {[d.isoformat() for d in BUILD_DAYS]} run: a go is needed")
        elif not args.platform:
            raise Stop("--go needs --platform: the go is read by the platform's own reader")
        trader = args.mode == "with-the-trader"
        if trader and not args.stacks:
            raise Stop("the mode with-the-trader needs --stacks")
        for path in (args.rows, args.out, args.go, args.stacks):
            if path:
                refuse_afterwards(path)
        rows, out = Path(args.rows), Path(args.out)
        if fr.inside_git(out):
            raise Stop(f"--out {out} is inside a git work tree: results go outside git")
        if any(out.glob("real-time-*")) or any((out / name).exists() for name in TRADER_FILES):
            raise Stop(f"--out {out} already holds a run: a record is never written over")
        files = wall(rows, day)
        for daily in {rows.resolve(), *(p.resolve().parent for p in files)}:
            if out.resolve() == daily or daily in out.resolve().parents:
                raise Stop(f"--out {out} is inside the daily files: give a folder outside them")
        if trader and sha256(Path(__file__).with_name("stack_trader.py")) != STACK_TRADER_SHA256:
            raise Stop("tools/decider/stack_trader.py is not the file of the first paper run: stopped")
        go = None
        if args.go:
            go = read_run_go(args.platform, args.go, day, args.from_ns, args.to_ns, args.mode)
            if go["stacks_file_sha256"] and args.stacks and sha256(args.stacks) != go["stacks_file_sha256"]:
                raise Stop(f"refused: the go {go['go_id']!r} names another file of stacks: {args.stacks} differs")
        received = [r for _, (r,) in tape.rows_for_calculations(rows, day, ["received_time_ns"])]
        counted = sum(1 for r in received if args.from_ns <= r < args.to_ns)
        if counted != args.expect_rows:
            raise Stop(f"the stretch holds {counted} rows, not the {args.expect_rows} it was told to hold: nothing is started")
        if any(r >= args.to_ns for r in received):
            raise Stop("rows of the trade day are received at or after --to-ns: the stretch does not hold the trade day's rows")
        if args.stacks:                                    # a trial load: a file that cannot be read uses no run
            from tools.decider import stack_trader as st
            try:
                st.load_stacks(args.stacks)
            except Exception as e:
                raise Stop(f"refused: the file of stacks {args.stacks} cannot be loaded: {type(e).__name__}: {e}") from None
        if go:
            take_a_run(go, args.mode, out)
        print(f"count proved before the start: {counted} rows in the stretch")
    except (Stop, fr.GoRefused) as e:
        a.error(str(e))
    except RuntimeError as e:                              # StackStop of `refuse_afterwards`
        a.error(str(e))

    import pyarrow.parquet as pq
    total = sum(pq.ParquetFile(p).metadata.num_rows for p in tape.stored_row_files(rows, day))
    out.mkdir(parents=True, exist_ok=True)
    header = dict(program=PROGRAM, program_sha256=sha256(__file__),
                  package={p.name: sha256(p) for p in sorted(PACKAGE.glob("*.py"))}, trade_day=day.isoformat(),
                  rows_folder=str(rows.resolve()), folder_files={p.name: sha256(p) for p in files}, mode=args.mode,
                  from_ns=args.from_ns, to_ns=args.to_ns,
                  go=NO_GO if go is None else dict(go_id=go["go_id"], sha256=go["sha256"],
                                                   **({"committed": go["committed"]} if go["committed"] else {})),
                  rows_in_the_files=total)
    if args.mode == "the-book-alone":
        header.update(book_alone(rows, day))
        status = 1 if header["first_row_that_differs"] else 0
    else:
        walk = feed = None
        try:
            walk = fr.Walk(rows, day, args.from_ns, args.to_ns, warm_ns=None, scratch=str(out), only_layers=())
            feed = Feed(rows, day, walk)
            if trader:
                _with_the_trader(feed, walk, out, args, day, header)
            else:
                for _ in feed:
                    pass
            if feed.ticks != len(received) or feed.ticks + feed.outside != total:
                raise Stop(f"{feed.ticks} ticks and {feed.outside} other rows were handed; the files hold {total}, the "
                           f"trade day {len(received)}")
        except Exception as e:                             # whatever stops it: what was made is kept and the stop is named
            traceback.print_exc()
            header["stop"] = stop_of(e, feed)
        finally:
            if walk is not None:
                walk.close()
        header["whole_run"] = "stop" not in header
        if feed is not None:
            given, written = {layer: len(feed.given[layer]) for layer, _ in GIVEN}, []
            try:
                write_facts(out, day, feed, written)
            except Exception as e:                         # the header still stands, and names the stop and what was written
                traceback.print_exc()
                failed = dict(stop_of(e, feed), while_the_facts_were_written=True)
                header["stop_while_writing" if "stop" in header else "stop"] = failed
                header["whole_run"] = False
            header.update(seat=feed.seat_said, book_seat=feed.real.book.seated, rows_walked_of_the_trade_day=feed.ticks,
                          rows_walked_outside_it=feed.outside, warm_ticks_of_the_walk=walk.warm_ticks,
                          given=given, facts_written=written, counts=counts(feed.real))
        status = 0 if header["whole_run"] else 1
    header.update(seconds=round(time.time() - began, 3),
                  memory_at_most_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / HEADER).write_text(json.dumps(header, indent=1) + "\n")
    print(json.dumps({k: header.get(k) for k in ("mode", "rows_walked_of_the_trade_day", "rows_walked_outside_it",
                                                 "given", "seconds", "memory_at_most_mb")}))
    if "stop" in header:
        print(f"THE RUN STOPPED: not a whole run: {header['stop']}", file=sys.stderr)
    return status


def _with_the_trader(feed: Feed, walk, out: Path, args, day: dt.date, header: dict) -> None:
    """Each tick with its facts to the stack trader's own `Trader`, its records written as its own `run` writes them."""
    from tools.decider import stack_trader as st

    class Laid:
        rows_in_stretch, warm_ticks, not_handed = walk.rows_in_stretch, walk.warm_ticks, walk.not_handed

        def __iter__(self):
            for tick, given in feed:
                tick.facts = laid(given)
                yield tick

    stacks = st.load_stacks(args.stacks)
    about = dict(program=PROGRAM, program_sha256=header["program_sha256"], trade_day=day.isoformat(),
                 rows_folder=header["rows_folder"], from_ns=args.from_ns, to_ns=args.to_ns, go=header["go"],
                 stacks_file=str(Path(args.stacks).resolve()), stacks_file_sha256=sha256(args.stacks))
    st.run(Laid(), stacks, out, st.CUT_DAY if args.to_ns >= day_end_ns(day) else st.CUT_STRETCH, about)


if __name__ == "__main__":
    raise SystemExit(main())
