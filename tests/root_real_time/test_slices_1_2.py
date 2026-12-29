"""The checks of slices 1 and 2 of the real-time ROOT, on the REAL stored rows of a build day (no made-up number). The
real-time ROOT is handed the gated rows one at a time; then what it made is held to the stored functions called on the
whole trade day and to the stored tables. It prints counts, seconds and memory, and no result.

  (1) the reads of both lines, read for read, equal one whole-day call of `crypto_ng.tick.reads`, made as
      `root/crypto_ng_tick.py` makes it;
  (2) they equal the stored line files, every row and column;
  (3) the value at every tick equals `exhaustion_20s` and `dipole_60s` of the research columns;
  (4) the humps' beginnings equal `humps_of` and `by_tape_place` on the whole trade day, and the columns of the stored
      hump table known at a beginning that are made;
  (5) the lows equal `new_prices` on the whole trade day's prints;
  (6) the starts equal the join table: number, kind, way, level, start print, origin, no_start;
  (7) the rows given back equal table 0 of the placed `stack-lines`, each given at the tick of its own origin;
  (8) a second real-time ROOT handed only the rows up to a chosen row has given back exactly the same up to that row.

Where the counts (c) or (d) of the list's second thing are not zero, (1) to (3) list every difference and assert each
lies at or after the first counted case of its line.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_slices_1_2.py -s
"""
import datetime as dt
import difflib
import os
import resource
import time
from pathlib import Path

import numpy as np
import pytest

pq = pytest.importorskip("pyarrow.parquet")

from crypto_ng import tick
from root import crypto_ng_tick as CT
from root import leg_renders as LR
from root import swing_candidates as SC
from root import swing_turns as ST
from root import tape
from root.calendar import parse_trade_day, trade_day_bounds
from root_real_time import COLUMNS, RealTimeRoot, RealTimeRootError
from root_real_time.members import OF_THE_FORMS
from root_real_time.wide import WIDE
from stored_rows import all_rows, seated

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-lines-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
LINE_FILES = {"line20": f"crypto-ng-tick-line-20s-{DAY}.parquet", "line60": f"crypto-ng-tick-lean-60s-{DAY}.parquet"}
RESEARCH_COLUMN = {"line20": "exhaustion_20s", "line60": "dipole_60s"}
SPAN = {"line20": tick.LINE_NS, "line60": tick.LEAN_NS}


def fresh():
    """A real-time ROOT for the trade day, its close handed to it and its book seated."""
    real = RealTimeRoot(TRADE_DAY, trade_day_bounds(TRADE_DAY)[1])
    real.seat(seated(ROWS, DAY, TRADE_DAY))
    return real


def walk(real):
    """Every stored row to `real` in tape order, the rows the gate does not pass to the book alone; yields each row the
    gate passes with what `real` gave back at it."""
    for gated, row in all_rows(ROWS, TRADE_DAY, COLUMNS):
        if gated:
            yield row, real.tick(row)
        else:
            real.outside(row)


def plain(path: Path, columns) -> dict:
    t = pq.read_table(path, columns=list(columns))
    return {c: t.column(c).to_pylist() for c in columns}


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


@pytest.fixture(scope="module")
def day():
    """One walk of the whole trade day, a row at a time; beside it what the test itself keeps of each row."""
    began = time.monotonic()
    real = fresh()
    kept = {name: [] for name in ("position", "received", "ends", "action", "side", "size", "line20", "line60")}
    given = []                                         # (the row's place in the walk, the row given back)
    for k, (row, out) in enumerate(walk(real)):
        assert set(out) == {"stack-lines", "stack-calls", "stack-closes"}
        assert all(x["close_position_on_tape"] == row["position_on_tape"] for x in out["stack-closes"])
        assert all(c["tick_position_on_tape"] == row["position_on_tape"] for c in out["stack-calls"])
        given += [(k, line) for line in out["stack-lines"]]
        for name, column in (("position", "position_on_tape"), ("received", "received_time_ns"), ("ends", "ends_exchange_event"),
                             ("action", "action"), ("side", "side"), ("size", "size")):
            kept[name].append(row[column])
        for name in ("line20", "line60"):
            kept[name].append(real.value(name))
    at_the_last_tick = {name: len(own.reads) for name, own in real.lines.items()}
    real.end()
    seconds = time.monotonic() - began
    said(f"walked {len(kept['position'])} rows in {seconds:.1f} s; reads "
         + ", ".join(f"{n} {len(own.reads)} ({len(own.reads) - at_the_last_tick[n]} after the last tick)" for n, own in real.lines.items())
         + f"; prints {len(real.prints.times)}; counted (c) {len(real.counted['c'])}, (d) {len(real.counted['d'])}")
    return dict(real=real, kept=kept, given=given)


def first_case(real, name):
    """The nanosecond of the first counted case of a line (None: none)."""
    moments = [t for case in real.counted.values() for line, _, t in case if line == name]
    return min(moments) if moments else None


def held(real, name, ours: list, theirs: list, moments_ours: list, moments_theirs: list, what: str) -> None:
    """Equal, or (where a case is counted for the line) every difference listed and each at or after the first case."""
    first = first_case(real, name)
    if first is None:
        assert len(ours) == len(theirs), f"{what} {name}: {len(ours)} made, {len(theirs)} stored"
        for i, (a, b) in enumerate(zip(ours, theirs)):
            assert a == b, f"{what} {name}: the first difference is at {i}, moment {moments_ours[i]}"
        said(f"{what} {name}: {len(ours)} compared, 0 differences")
        return
    count = 0
    for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for moment in moments_ours[a0:a1] + moments_theirs[b0:b1]:
            assert moment >= first, f"{what} {name}: a difference at moment {moment}, before the first counted case {first}"
        print(f"[{DAY}] {what} {name} DIFFERENCE {tag} made {a0}:{a1} {moments_ours[a0:a1]} stored {b0}:{b1} {moments_theirs[b0:b1]}")
        count += 1
    said(f"{what} {name}: {len(ours)} made, {len(theirs)} stored, {count} differing stretches, each at or after the first counted case")


@pytest.fixture(scope="module")
def whole(day):
    """One whole-day call of `reads` for each line, the trades with a side taken as `root/crypto_ng_tick.py` 381 to 408."""
    kept = day["kept"]
    received = np.array(kept["received"], np.int64)
    until = max(trade_day_bounds(TRADE_DAY)[1], int(received[-1]) + 1)
    action, side = np.array(kept["action"], object), np.array(kept["side"], object)
    sided = (action == CT.TRADE) & ((side == CT.BUY) | (side == CT.SELL))
    s_recv, s_buy = received[sided], side[sided] == CT.BUY
    s_size = np.array(kept["size"], object)[sided].astype(np.int64)
    s_position = np.array(kept["position"], np.int64)[sided]
    return {name: (tick.reads(s_recv, s_buy, s_size, SPAN[name], until), s_position) for name in SPAN}


def test_1_the_reads_equal_one_whole_day_call(day, whole):
    for name, (got, _) in whole.items():
        made = day["real"].lines[name].reads
        ours = [(r["moment"], -1 if r["trade"] is None else r["trade"], r["left"], r["bought"], r["sold"]) for r in made]
        theirs = list(zip(*(got[c].tolist() for c in ("moment", "trade", "left", "bought", "sold"))))
        held(day["real"], name, ours, theirs, [r[0] for r in ours], [r[0] for r in theirs], "(1) reads against the whole-day call")


def test_2_the_reads_equal_the_stored_line_files(day):
    columns = ["read", "moment_received_ns", "what", "position_on_tape", "trades_left", "bought", "sold", "flow", "nothing_traded"]
    for name, file in LINE_FILES.items():
        path = ROWS / "crypto-ng-tick" / file
        assert pq.ParquetFile(path).schema_arrow.names == columns
        t = plain(path, columns)
        assert t["read"] == list(range(len(t["read"])))
        theirs = list(zip(*(t[c] for c in columns[1:])))
        ours = [(r["moment"], CT.RECEIVED if r["trade"] is not None else CT.LEFT, r["position"], r["left"], r["bought"], r["sold"],
                 r["flow"], r["nothing_traded"]) for r in day["real"].lines[name].reads]
        held(day["real"], name, ours, theirs, [r[0] for r in ours], [r[0] for r in theirs], "(2) reads against the stored line file")


def test_3_the_value_at_every_tick_equals_the_research_columns(day):
    kept = day["kept"]
    parts = sorted(ROWS.glob(f"calc-research_columns-{DAY}-part*.parquet"))
    assert parts
    tables = [plain(p, ["position_on_tape", "exhaustion_20s", "dipole_60s"]) for p in parts]
    position = np.array([v for t in tables for v in t["position_on_tape"]], np.int64)
    at = np.searchsorted(position, np.array(kept["position"], np.int64))
    assert np.array_equal(position[at], np.array(kept["position"], np.int64))
    for name, column in RESEARCH_COLUMN.items():
        stored = [v for t in tables for v in t[column]]
        theirs = [stored[i] for i in at.tolist()]
        different = [k for k, (a, b) in enumerate(zip(kept[name], theirs)) if a != b]
        first = first_case(day["real"], name)
        for k in different:
            assert first is not None and kept["received"][k] >= first, f"(3) {name}: a value differs at position {kept['position'][k]}"
            print(f"[{DAY}] (3) {name} DIFFERENCE at position {kept['position'][k]}: made {kept[name][k]!r}, stored {theirs[k]!r}")
        said(f"(3) value of {name} at every tick against {column}: {len(theirs)} compared, {len(different)} differences")


@pytest.fixture(scope="module")
def prints(day):
    """The whole trade day's prints and stored lines, as the stored programs read them."""
    s = LR.stored(ROWS, DAY)
    s["by_tape_place"] = ST.by_tape_place(ROWS, DAY, s)
    assert s["position"].tolist() == day["real"].prints.positions and s["time"].tolist() == day["real"].prints.times
    return s


def test_4_the_humps_beginnings(day, prints):
    table = plain(ROWS / "afterwards" / "swing-turns" / f"research-line-humps-and-price-{DAY}.parquet",
                  ["line", "hump", "side", "direction", "began_received_ns", "began_by", "value_at_the_beginning", "print_position_on_tape"])
    for name, stored_name in ST.LINES.items():
        made = day["real"].lines[name].humps
        values = prints[stored_name]
        _, found = ST.humps_of(values)
        laid = prints["by_tape_place"][name]
        theirs = [(n, sd, a, int(prints[stored_name + "_at"][a]), int(laid["print"][a]), bool(laid["leaving"][a]), int(laid["key"][a]))
                  for n, (a, _, sd) in enumerate(found)]
        ours = [(h["hump"], h["side"], h["read"], h["moment"], h["print"], h["leaving"], h["key"]) for h in made]
        assert ours == theirs, f"(4) {name}: the humps differ from humps_of and by_tape_place"
        mine = [i for i, line in enumerate(table["line"]) if line == name]
        stored = [tuple(table[c][i] for c in ("hump", "side", "direction", "began_received_ns", "began_by", "value_at_the_beginning",
                                              "print_position_on_tape")) for i in mine]
        ours = [(h["hump"], ST.SIDE[h["side"]], "up" if h["side"] == 1 else "down", h["moment"],
                 "trades leaving" if h["leaving"] else "a trade", h["value"], h["print_position"]) for h in made]
        assert ours == stored, f"(4) {name}: the humps differ from the stored hump table"
        said(f"(4) humps of {name}: {len(made)} held to humps_of and by_tape_place and to 7 columns of the stored table, 0 differences; "
             f"{sum(h['seen'] is None for h in made)} seen by no tick")


def test_5_the_lows(day, prints):
    theirs = SC.new_prices(prints)
    assert day["real"].walk.lows == theirs
    said(f"(5) lows: {len(theirs)} compared, 0 differences")


def join_table(columns) -> dict:
    return plain(ROWS / "afterwards" / "swing-trades" / f"research-swing-trades-{DAY}.parquet", columns)


def test_6_the_starts_equal_the_join_table(day):
    columns = ["trade_line", "kind", "direction", "bail_level_price", "start_print_number", "start_print_position_on_tape",
               "start_received_ns", "origin_position_on_tape", "origin_received_ns", "no_start"]
    t = join_table(columns)
    theirs = list(zip(*(t[c] for c in columns)))
    ours = [(x["number"], x["kind"], "up" if x["sd"] == 1 else "down", x["sd"] * x["level"] / 1000, x["print"], x["print_position"],
             x["print_received"], x["origin_position"], x["origin_received"], x["no_start"]) for x in day["real"].starts]
    theirs = [row[:-1] + (bool(row[-1]),) for row in theirs]
    assert len(ours) == len(theirs), f"(6) {len(ours)} starts made, {len(theirs)} stored"
    for a, b in zip(ours, theirs):
        assert a == b, f"(6) the first difference: made {a}, stored {b}"
    said(f"(6) starts against the join table: {len(theirs)} lines, {len(columns)} columns, 0 differences")


def test_7_the_rows_given_back_equal_the_placed_stack_lines(day):
    columns = ["table", "key", "kind", "side", "apart", "apart_free", "dipole_at_the_origin", "origin_position_on_tape",
               "origin_received_ns", "origin_own_quote_steps", "origin_other_quote_steps"]
    t = plain(ROWS / f"stack-lines-{DAY}.parquet", columns)
    stored = [tuple(None if (isinstance(v, float) and v != v) else v for v in (t[c][i] for c in columns))
              for i, table in enumerate(t["table"]) if table == 0]
    ours = [tuple(line[c] for c in columns) for _, line in day["given"] if line["table"] == 0]
    # beside these 11 a line carries the columns of slices 3 and 4, held in test_slices_3_4.py
    later = {f"at_the_origin__{x}" for x in ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q", "j1", "j2")}
    for _, line in day["given"]:
        members = {c for c in line if c.startswith("m__")}
        wider = WIDE + OF_THE_FORMS
        assert len(members) == 10 + len(wider) and {f"m__{m}" for m in wider} <= members and set(line) == set(columns) | later | members
    assert len(ours) == len(stored), f"(7) {len(ours)} rows given back, {len(stored)} stored"
    for a, b in zip(ours, stored):
        assert a == b, f"(7) the first difference: made {a}, stored {b}"
    for k, line in day["given"]:
        assert day["kept"]["position"][k] == line["origin_position_on_tape"], "(7) a start was given back at another tick than its origin"
        assert day["kept"]["ends"][k]
    said(f"(7) rows given back against table 0 of stack-lines: {len(stored)} rows, {len(columns)} columns, 0 differences, "
         "each given at its own origin's tick")


def chosen_rows(kept: dict) -> dict:
    """Rows of the real tape, chosen from the rows and the stored join table alone (nothing the real-time ROOT made)."""
    position = np.array(kept["position"], np.int64)
    received = np.array(kept["received"], np.int64)
    ends = np.array(kept["ends"], bool)
    n = len(position)
    origins = np.searchsorted(position, np.unique(np.array(join_table(["origin_position_on_tape"])["origin_position_on_tape"], np.int64)))
    after = lambda where, start: int(where[np.searchsorted(where, start)])
    shared = np.flatnonzero(received[:-1] == received[1:])
    out = {"inside an exchange event": after(np.flatnonzero(~ends), n // 8),
           "just before an origin": after(origins, n // 3) - 1,
           "at an origin": after(origins, n // 2),
           "just after an origin": after(origins, 2 * n // 3) + 1,
           "inside an event, later": after(np.flatnonzero(~ends), 7 * n // 8)}
    if len(shared):
        out["between two rows that share a nanosecond"] = after(shared, n // 5)
    out["the first row"] = 0
    return out


def test_8_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day):
    where = chosen_rows(day["kept"])
    assert len(where) >= 6
    wanted = dict(sorted(((k, what) for what, k in where.items())))
    assert len(wanted) >= 6, "fewer than six distinct rows were chosen"
    real = fresh()
    given = []
    whole_reads = {name: day["real"].lines[name].reads for name in SPAN}
    done = 0
    for k, (row, out) in enumerate(walk(real)):
        given += [(k, line) for line in out["stack-lines"]]
        if k in wanted:
            # `real` has at this moment been handed exactly the rows up to row k and nothing else
            assert given == [(i, line) for i, line in day["given"] if i <= k], f"(8) at {wanted[k]} (row {k})"
            for name in SPAN:
                assert real.lines[name].reads == whole_reads[name][:len(real.lines[name].reads)]
                assert real.value(name) == day["kept"][name][k]
                after = whole_reads[name][len(real.lines[name].reads):]
                assert not after or after[0]["moment"] >= day["kept"]["received"][k]
            said(f"(8) prefix up to row {k} ({wanted[k]}): {len(given)} rows given back and "
                 + ", ".join(f"{len(real.lines[n].reads)} reads of {n}" for n in SPAN) + ", 0 differences")
            done += 1
            if done == len(wanted):
                break
    assert done == len(wanted)


def test_the_door_stops_on_a_row_it_cannot_take():
    real = fresh()
    stream = all_rows(ROWS, TRADE_DAY, COLUMNS)
    for gated, first in stream:                        # the rows before the trade day's first go to the book
        if gated:
            break
        real.outside(first)
    gated, second = next(stream)
    assert gated
    stream.close()
    real.tick(first)
    with pytest.raises(RealTimeRootError, match="not in tape order"):
        real.tick(first)
    with pytest.raises(RealTimeRootError, match="lacks"):
        real.tick({c: v for c, v in second.items() if c != "best_ask"})
    said("the door refused a row handed twice and a row lacking a column")
