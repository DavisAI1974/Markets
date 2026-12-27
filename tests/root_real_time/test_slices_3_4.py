"""The checks of slices 3 and 4 of the real-time ROOT, on the REAL stored rows of a build day (no made-up number). Every
stored row is handed to the real-time ROOT one at a time (the rows the gate does not pass to the book alone); then what
it made is held to the stored tables and to `root.look_ahead` on the whole trade day. It prints counts, seconds and
memory, and no result. The tables under `afterwards/` and the placed layers are opened by this check only.

  (9)  every call that has a tick against the fitting's table of calls, matched by line and hump;
  (10) the rows of `stack-calls` given back against the placed layer: same rows, same order, each at its own tick;
  (11) the book is held at every stored row (it stops itself); its two readings against `the_readings`;
  (12) the rows of `stack-lines` given back against the placed layer (table 0; table 1 of the flips of line60);
  (13) the members' values against the fitting's two tables and the join table;
  (14) a second real-time ROOT handed only the rows up to a chosen row has given back exactly the same up to that row.

Where the counts (c) or (d) of the list's second thing are not zero, every difference is listed with its tick and each
lies at or after the first counted case.

    RESEARCH_DAY=20231003 python3 -m pytest tests/root_real_time/test_slices_3_4.py -s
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

from root import look_ahead as LA
from root.calendar import parse_trade_day, trade_day_bounds
from root_real_time import COLUMNS, RealTimeRoot
from stored_rows import all_rows, first_row, seated

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-lines-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
CLOSES = trade_day_bounds(TRADE_DAY)[1]
FLIPS60 = "the flips of line60"
TEN = ("dipole_with_at_the_origin", "line60_last_call_low_steps_from_the_bail_level",
       "origin_line20_flips_with_less_against_the_mean_of_the_four_weighted",
       "origin_line20_flips_with_less_against_print_steps_weighted",
       "origin_line20_flips_with_less_against_print_steps_at_0_3",
       "origin_line60_flips_with_less_against_the_mean_of_the_four_at_0_9",
       "count_at_the_origin_with_less_against_the_mean_of_the_four_at_0_9", "origin_line20",
       "origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels")
CALL_COLUMNS = ["line", "way", "is_a_flip", "tick_position_on_tape", "standing__prints", "standing__print_steps",
                "standing__fall_into_the_low", "standing__the_mean_of_the_four"]
COUNT_COLUMNS = ["flips_buying_less_selling_the_mean_of_the_four_at_0_9",
                 "flips_buying_less_selling_fall_into_the_low_at_0_8"]
LINE_COLUMNS = (["table", "key", "kind", "side", "apart", "apart_free", "dipole_at_the_origin",
                 "origin_position_on_tape", "origin_received_ns", "origin_own_quote_steps", "origin_other_quote_steps"]
                + [f"at_the_origin__{x}" for x in ("b3", "b2", "x2", "x3p", "x1")] + [f"m__{m}" for m in TEN])
FIGURE_COLUMNS = dict(prints="old_stretch_prints", contracts="old_stretch_contracts_its_way",
                      print_steps="old_stretch_print_steps_its_way", fall_into_the_low="old_stretch_fall_into_the_low_steps")
STANDING_COLUMNS = {**{s: f"{c}_standing" for s, c in FIGURE_COLUMNS.items()},
                    "the_mean_of_the_four": "old_stretch_standing_mean_of_the_four"}
FORMS = dict(line20=("the_mean_of_the_four_weighted", "print_steps_weighted", "print_steps_at_0_3"),
             line60=("the_mean_of_the_four_at_0_9", "fall_into_the_low_at_0_8"))


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


def none(v):
    return None if isinstance(v, float) and v != v else v


def plain(path: Path, columns) -> dict:
    t = pq.read_table(path, columns=list(columns))
    return {c: [none(v) for v in t.column(c).to_pylist()] for c in columns}


def names_of(path: Path) -> list:
    return pq.ParquetFile(path).schema_arrow.names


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
    kept = dict(position=[], received=[], ends=[])
    calls, lines, readings = [], [], []                # given back with the row's place in the walk; at every event's end
    for k, (row, out) in enumerate(walk(real)):
        assert set(out) == {"stack-lines", "stack-calls", "stack-closes"}
        assert all(x["close_position_on_tape"] == row["position_on_tape"] for x in out["stack-closes"])
        calls += [(k, c) for c in out["stack-calls"]]
        lines += [(k, x) for x in out["stack-lines"]]
        kept["position"].append(row["position_on_tape"]), kept["received"].append(row["received_time_ns"])
        kept["ends"].append(row["ends_exchange_event"])
        if row["ends_exchange_event"]:
            readings.append((row["position_on_tape"],) + real.book.readings())
    real.end()
    outside = real.book.rows - len(kept["position"])
    said(f"walked {real.book.rows} stored rows ({len(kept['position'])} of the trade day, {outside} for the book alone) in "
         f"{time.monotonic() - began:.1f} s; the first stored row's action is {first_row(ROWS, TRADE_DAY)['action']!r}; seat: "
         f"{real.book.seated}; calls given {len(calls)}, lines given {len(lines)}; counted (c) {len(real.counted['c'])}, "
         f"(d) {len(real.counted['d'])}; {real.tallies}")
    return dict(real=real, kept=kept, calls=calls, lines=lines, readings=readings)


def received_of(day, position):
    at = np.searchsorted(np.array(day["kept"]["position"], np.int64), position)
    return day["kept"]["received"][min(int(at), len(day["kept"]["received"]) - 1)]


def settle(day, what: str, differences: list, compared: int) -> None:
    """`differences`: (the tick, what differs). None, or (where (c) or (d) is counted) each listed, at or after the first."""
    cases = [t for case in day["real"].counted.values() for _, _, t in case]
    for position, text in differences:
        print(f"[{DAY}] {what} DIFFERENCE at tick {position}: {text}")
    if differences:
        assert cases, f"{what}: {len(differences)} differences"
        first = min(cases)
        assert all(received_of(day, p) >= first for p, _ in differences), f"{what}: a difference before the first counted case"
    said(f"{what}: {compared} compared, {len(differences)} differences")


@pytest.fixture(scope="module")
def fitting():
    path = ROWS / "afterwards" / "swing-fitting" / f"research-fitting-calls-{DAY}.parquet"
    columns = (["call_line", "line", "hump", "direction", "is_a_flip", "tick_position_on_tape", "seen_at_its_tick",
                "low_price", "no_way_out_read", "origin_position_on_tape", "origin_line20", "origin_size_at_the_best_quote",
                "origin_size_of_the_best_3_levels", "origin_last_call_line"]
               + list(FIGURE_COLUMNS.values()) + list(STANDING_COLUMNS.values())
               + [f"flips_buying_less_selling_{f}" for forms in FORMS.values() for f in forms])
    return plain(path, columns)


def test_9_the_calls_equal_the_fittings_table(day, fitting):
    t = fitting
    stored = {(t["line"][i], t["hump"][i]): i for i, tick in enumerate(t["tick_position_on_tape"]) if tick is not None}
    made = {(c["line"], c["hump"]): c for calls in day["real"].calls.by_line.values() for c in calls}
    assert set(made) == set(stored), f"(9) {len(set(stored) - set(made))} calls missing, {len(set(made) - set(stored))} extra"
    differences, values = [], 0
    for key, c in made.items():
        i = stored[key]
        low = t["low_price"][i]
        ours = dict(direction="up" if c["sd"] == 1 else "down", is_a_flip=c["flip"], tick_position_on_tape=c["tick"],
                    seen_at_its_tick=c["seen"], level=c["level"], no_way_out_read=c["no_way_out_read"],
                    origin_position_on_tape=c["origin_position"])
        theirs = {name: t[name][i] for name in ours if name != "level"}
        theirs["level"] = None if low is None else c["sd"] * int(round(low * 1000))
        for short, column in FIGURE_COLUMNS.items():
            ours[column], theirs[column] = c["figures"][short], t[column][i]
        for short, column in STANDING_COLUMNS.items():
            v = c["standing"][short]
            ours[column], theirs[column] = None if v is None else float(v), t[column][i]
        for form in FORMS[c["line"]]:
            name = f"flips_buying_less_selling_{form}"
            v = None if c["counts"] is None else c["counts"][form]
            ours[name] = None if v is None else float(v) if form.endswith("_weighted") else int(v)
            theirs[name] = t[name][i]
        values += len(ours)
        differences += [(c["tick"], f"{key} {n}: made {ours[n]!r}, stored {theirs[n]!r}") for n in ours if ours[n] != theirs[n]]
    settle(day, f"(9) {len(made)} calls with a tick against the fitting's table ({ {n: sum(k[0] == n for k in made) for n in FORMS} })",
           differences, values)


@pytest.fixture(scope="module")
def stack_calls(day):
    path = ROWS / f"stack-calls-{DAY}.parquet"
    t = plain(path, ["call_line"] + CALL_COLUMNS + COUNT_COLUMNS)
    stored = [{c: t[c][i] for c in t} for i in range(len(t["call_line"]))]
    keys = {s["call_line"]: c["call_line"] for s, (_, c) in zip(stored, day["calls"])}
    return dict(path=path, stored=stored, keys=keys)


def test_10_the_rows_of_stack_calls(day, stack_calls):
    stored, given = stack_calls["stored"], day["calls"]
    assert len(given) == len(stored), f"(10) {len(given)} rows given back, {len(stored)} stored"
    differences = []
    for (k, row), s in zip(given, stored):
        columns = CALL_COLUMNS + (COUNT_COLUMNS if row["line"] == "line60" else [])
        assert set(row) == set(columns) | {"call_line"}
        assert day["kept"]["position"][k] == row["tick_position_on_tape"], "(10) a call was given back at another tick than its own"
        differences += [(row["tick_position_on_tape"], f"{c}: made {row[c]!r}, stored {s[c]!r}") for c in columns if row[c] != s[c]]
    keys = stack_calls["keys"]
    assert len(keys) == len(stored) == len(set(keys.values()))
    in_stored_order = [keys[n] for n in sorted(keys)]
    assert in_stored_order == sorted(in_stored_order), "(10) the real-time keys do not keep the stored order of two calls"
    not_made = [c for c in names_of(stack_calls["path"]) if c not in ["call_line"] + CALL_COLUMNS + COUNT_COLUMNS]
    said(f"(10) not made of stack-calls: {len(not_made)} columns {not_made}; on line20's rows also {COUNT_COLUMNS} "
         f"({sum(r['line'] == 'line20' for _, r in given)} rows)")
    settle(day, "(10) rows of stack-calls, each at its own tick, keys in the stored order", differences, len(stored))


def test_11_the_books_readings(day):
    real = day["real"]
    rows = sum(1 for _ in all_rows(ROWS, TRADE_DAY, ["position_on_tape"]))
    assert real.book.rows == rows, "(11) not every stored row went to the book"
    r = LA.the_book(ROWS, TRADE_DAY)
    readings = LA.the_readings(r, LA.the_lines(ROWS, DAY, r, CLOSES))
    positions = r["position"][r["end_rows"]].tolist()
    assert [p for p, _, _ in day["readings"]] == positions
    theirs = (readings["size_at_the_best_quote"]["state"].tolist(), readings["size_of_the_best_3_levels"]["state"].tolist())
    differences = [(p, f"made {(a, b)}, the_readings {(x, y)}") for (p, a, b), x, y in zip(day["readings"], *theirs)
                   if (a, b) != (x, y)]
    said(f"(11) the book held at {rows} stored rows; the walk of the_book: {r['seated']}")
    settle(day, "(11) the two readings at every exchange event's end", differences, 2 * len(positions))


def test_12_the_rows_of_stack_lines(day, stack_calls):
    path = ROWS / f"stack-lines-{DAY}.parquet"
    t = plain(path, LINE_COLUMNS)
    every = list(zip(t["table"], t["kind"]))
    wanted = [i for i, (table, kind) in enumerate(every) if table == 0 or kind == FLIPS60]
    stored = [{c: t[c][i] for c in LINE_COLUMNS} for i in wanted]
    for s in stored:
        if s["table"] == 1:
            s["key"] = stack_calls["keys"][s["key"]]   # the stored number of a call to the real-time key (check 10's match)
    given = day["lines"]
    for k, line in given:
        assert set(line) == set(LINE_COLUMNS)
        assert day["kept"]["position"][k] == line["origin_position_on_tape"] and day["kept"]["ends"][k], "(12) not at its origin's tick"
    identity = lambda x: (x["table"], x["key"])
    assert len(given) == len(stored), (f"(12) {len(given)} rows given back, {len(stored)} stored: missing "
                                       f"{sorted(set(map(identity, stored)) - {identity(x) for _, x in given})}")
    differences = []
    for (_, line), s in zip(given, stored):
        assert identity(line) == identity(s), f"(12) another row or another order: made {identity(line)}, stored {identity(s)}"
        differences += [(line["origin_position_on_tape"], f"{identity(s)} {c}: made {line[c]!r}, stored {s[c]!r}")
                        for c in LINE_COLUMNS if line[c] != s[c]]
    left = collections.Counter(x for i, x in enumerate(every) if i not in set(wanted))
    not_made = [c for c in names_of(path) if c not in LINE_COLUMNS]
    said(f"(12) not made of stack-lines: rows by (table, kind) {dict(left)}; {len(not_made)} columns "
         f"({sum(c.startswith('m__') for c in not_made)} m__, {[c for c in not_made if not c.startswith('m__')]})")
    closes = pq.ParquetFile(ROWS / f"stack-closes-{DAY}.parquet").metadata.num_rows
    said(f"(12) not made: stack-closes whole, {closes} rows")
    by_table = collections.Counter(x["table"] for _, x in given)
    for c in (f"m__{m}" for m in TEN):
        held = {table: dict(collections.Counter(x[c] for _, x in given if x["table"] == table)) for table in (0, 1)}
        said(f"(12) {c}: starts {held[0]}; the flips of line60 {held[1]}")
    settle(day, f"(12) rows of stack-lines at their origins ({dict(by_table)}), {len(LINE_COLUMNS)} columns", differences,
           len(stored))


def test_13_the_members_values(day, fitting):
    real = day["real"]
    against = [m for m in TEN if m.startswith("origin_line") and "_flips_" in m]
    sizes = ["origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels"]
    starts = plain(ROWS / "afterwards" / "swing-fitting" / f"research-fitting-starts-{DAY}.parquet",
                   ["trade_line", "line60_last_call_low_steps_from_the_bail_level"] + against + sizes)
    join = plain(ROWS / "afterwards" / "swing-trades" / f"research-swing-trades-{DAY}.parquet",
                 ["trade_line", "origin_line20", "dipole_with_at_the_origin"])
    assert starts["trade_line"] == join["trade_line"] == list(range(len(real.starts)))
    differences, values = [], 0
    for n, start in enumerate(real.starts):
        words, made = start["words"], start["values"]
        ours = {"line60_last_call_low_steps_from_the_bail_level": made["line60_last_call_low_steps_from_the_bail_level"],
                **{m: None if made[m] is None else float(made[m]) for m in against}, **{m: words[m] for m in sizes},
                "origin_line20": words["origin_line20"], "dipole_with_at_the_origin": made["dipole_with_at_the_origin"]}
        theirs = {m: (join if m in join else starts)[m][n] for m in ours}
        values += len(ours)
        differences += [(start["origin_position"], f"start {n} {m}: made {ours[m]!r}, stored {theirs[m]!r}")
                        for m in ours if ours[m] != theirs[m]]
    settle(day, f"(13) members of {len(real.starts)} starts against the fitting's starts and the join table", differences, values)

    t = fitting
    at = {(t["line"][i], t["hump"][i]): i for i in range(len(t["line"]))}
    calls = [c for c in real.calls.by_line["line60"] if c["flip"]]
    count = "count_at_the_origin_with_less_against_the_mean_of_the_four_at_0_9"
    column = "flips_buying_less_selling_the_mean_of_the_four_at_0_9"
    differences, values = [], 0
    for c in calls:
        i = at[("line60", c["hump"])]
        last = t["origin_last_call_line"][i]
        v = None if last is None or t[column][last] is None else (1 if t["direction"][i] == "up" else -1) * t[column][last]
        ours = {count: c["values"][count], **{m: c["words"][m] for m in sizes + ["origin_line20"]}}
        theirs = {count: v, **{m: t[m][i] for m in sizes + ["origin_line20"]}}
        values += len(ours)
        differences += [(c["tick"], f"call {c['hump']} {m}: made {ours[m]!r}, stored {theirs[m]!r}") for m in ours if ours[m] != theirs[m]]
    settle(day, f"(13) members of {len(calls)} flips of line60 against the fitting's calls", differences, values)


def chosen_rows(kept: dict, fitting: dict) -> dict:
    """Rows of the real tape, chosen from the rows and the stored table of calls alone (nothing the real-time ROOT made)."""
    position = np.array(kept["position"], np.int64)
    has = [i for i, tick in enumerate(fitting["tick_position_on_tape"]) if tick is not None]
    ticks = np.searchsorted(position, np.array([fitting["tick_position_on_tape"][i] for i in has], np.int64))
    origins = np.searchsorted(position, np.array([fitting["origin_position_on_tape"][i] for i in has], np.int64))
    ticks_, origins_ = np.sort(ticks), np.sort(origins)
    later = np.sort(ticks[origins > ticks])
    pick = lambda where, share: int(where[int(len(where) * share)])
    out = {"just before a call's tick": pick(ticks_, 0.25) - 1, "just before a later call's tick": pick(ticks_, 0.75) - 1,
           "just after an origin": pick(origins_, 0.4) + 1, "just after a later origin": pick(origins_, 0.9) + 1}
    if len(later):
        out["between a call's tick and its origin"] = pick(later, 0.3)
        out["between a later call's tick and its origin"] = pick(later, 0.6)
    else:
        out["just before an origin"] = pick(origins_, 0.6) - 1
        out["at a call's tick"] = pick(ticks_, 0.5)
    return out


def test_14_a_second_one_handed_only_the_rows_up_to_a_row_gives_the_same(day, fitting):
    where = chosen_rows(day["kept"], fitting)
    wanted = dict(sorted((k, what) for what, k in where.items()))
    assert len(wanted) >= 6, "fewer than six distinct rows were chosen"
    real = fresh()
    calls, lines, done = [], [], 0
    for k, (row, out) in enumerate(walk(real)):
        calls += [(k, c) for c in out["stack-calls"]]
        lines += [(k, x) for x in out["stack-lines"]]
        if k in wanted:
            # `real` has at this moment been handed exactly the rows up to row k and nothing else
            assert calls == [(i, c) for i, c in day["calls"] if i <= k], f"(14) calls at {wanted[k]} (row {k})"
            assert lines == [(i, x) for i, x in day["lines"] if i <= k], f"(14) lines at {wanted[k]} (row {k})"
            said(f"(14) prefix up to row {k} ({wanted[k]}): {len(calls)} calls and {len(lines)} lines given back, 0 differences")
            done += 1
            if done == len(wanted):
                break
    assert done == len(wanted)
