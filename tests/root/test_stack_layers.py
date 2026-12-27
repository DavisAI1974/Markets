"""The check of `root.stack_layers` (the three layers a stack reads at a start, beside the rows). Made on the REAL stored tables of a
research trade day and the files the program wrote (no made-up numbers); skipped, with its reason, where STACK_LAYERS_MADE is not set
(the folder the program wrote into, for the trade day RESEARCH_DAY) or the tables are not on the machine.

  (1) every row and column of `stack-lines` equals the walk's own `Day` arrays; and, a second way, straight from the placed parquet
      tables with pyarrow, for the stored columns `kind`, `direction`, the origin's place and ten stored members;
  (2) `stack-calls`: every call with a tick once, in the order (tick, line, hump), its 51 counts, five standings, `is_a_flip`,
      `began_by`, `way`, equal to the placed table's read with pyarrow;
  (3) `stack-closes`: for each of the ten, exactly the lines `one_of_the_ten` says closed after the origin, at its tick, every
      closing tick after its line's origin;
  (4) every placing time is the stored row's received time at that place, read through the rows gate; keys in order;
  (5) the receipt's counts are the files';
  (6) the refusals refuse (a fault put into a scratch copy of the program, after the unbroken copy ran green).
It prints no result. Trade days 2023-10-18 and 2023-10-16 are refused before anything is read.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import numpy as np
import pytest

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")

from root import checks
from root import fitting_walk as FW
from root import price_swings as PS
from root import stack_layers as SL_
from root import swing_fitting as SF
from root import swing_lows as SL

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
FITTING = Path(os.environ.get("FITTING_TABLES", str(ROWS / "afterwards" / "swing-fitting")))
JOIN = SF.placed(ROWS, DAY)["join"]
TABLES = dict(starts=FITTING / f"research-fitting-starts-{DAY}.parquet", calls=FITTING / f"research-fitting-calls-{DAY}.parquet")
MADE = os.environ.get("STACK_LAYERS_MADE")
made_there = pytest.mark.skipif(not (MADE and all(p.exists() for p in (JOIN, *TABLES.values()))),
                                reason="STACK_LAYERS_MADE is not set, or the join table and the fitting's two tables of %s are not on this machine" % DAY)
TEN = ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q", "j1", "j2")
# Ten members that are stored columns of BOTH tables (join or fitting's starts; calls), eight laid by words and two by sign.
STORED_MEMBERS = ("origin_line60", "origin_line20", "origin_hold_state", "origin_flow_300s_side", "origin_line_20s_turn",
                  "origin_size_at_the_best_quote", "origin_size_of_the_whole_book", "later_extreme_so_far",
                  "start_steps_from_the_trade_days_first_print", "start_place_in_the_trade_days_range_so_far")


@pytest.mark.parametrize("day", ("20231018", "20231016"))
def test_a_trade_day_that_is_not_one_of_the_three_is_refused_before_anything_is_read(tmp_path, day):
    with pytest.raises((SystemExit, checks.CheckFailed)):
        SL_.run(day, tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_an_out_folder_inside_the_daily_files_is_refused(tmp_path):
    with pytest.raises(checks.CheckFailed, match="inside the daily files"):
        SL_.run("20231002", tmp_path, tmp_path / "out")


def plain(path: Path, columns) -> dict:
    """A placed table's columns as python lists, read straight with pyarrow."""
    t = pq.read_table(path, columns=list(columns))
    return {c: t.column(c).to_pylist() for c in columns}


def word(v) -> str:
    """The walk's word of a stored cell: an empty cell is 'empty'; true and false are words."""
    return "empty" if v is None else "true" if v is True else "false" if v is False else v


@pytest.fixture(scope="module")
def made():
    folder = Path(MADE)
    receipt = json.loads((folder / f"STACK-LAYERS-{DAY}.json").read_text())
    assert receipt["the_program"]["sha256"] == hashlib.sha256(Path(SL_.__file__).read_bytes()).hexdigest(), "the files were made by another program text"
    files = {}
    for name in SL_.LAYERS:
        path = folder / f"{name}-{DAY}.parquet"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == receipt["files"][path.name]["sha256"]
        files[name] = (path, pq.read_table(path))
    return receipt, files


@pytest.fixture(scope="module")
def D():
    return FW.Day(DAY, ROWS, FITTING)


def column(table, name) -> np.ndarray:
    c = table.column(name)
    if pa.types.is_string(c.type):
        out = np.empty(table.num_rows, dtype=object)
        out[:] = c.to_pylist()
        return out
    return c.to_numpy(zero_copy_only=False)


def same_numbers(a, b) -> bool:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and bool(np.all((a == b) | (np.isnan(a) & np.isnan(b))))


@made_there
def test_the_lines_are_the_walks_own_arrays(made, D):
    t = made[1]["stack-lines"][1]
    U = D.U
    table, key = column(t, "table"), column(t, "key")
    at = np.array([U["offset"][tb] + k for tb, k in zip(table, key)], np.int64)     # a key is the line's number in its table
    assert np.array_equal(U["key"][at], key) and np.array_equal(U["table"][at], table)
    assert len(set(at.tolist())) == len(at) and set(at.tolist()) == set(np.flatnonzero(U["there"]).tolist())
    assert list(column(t, "kind")) == [str(v) for v in U["kind"][at]]
    for name, mine in (("side", "sd"), ("apart", "apart"), ("apart_free", "apart_free"), ("origin_position_on_tape", "origin")):
        assert np.array_equal(column(t, name).astype(np.int64), U[mine][at].astype(np.int64)), name
    assert list(column(t, "dipole_at_the_origin")) == [str(v) for v in U["dipole"][at]]
    assert same_numbers(column(t, "origin_own_quote_steps"), U["own0"][at]) and same_numbers(column(t, "origin_other_quote_steps"), U["other0"][at])
    assert np.array_equal(column(t, "origin_received_ns"), D.Q["received"][U["row"][at]])
    for x in TEN:
        cat = D.part(x, None)["cat"][at]
        want = ["closed at the origin" if c == FW.AT_ORIGIN else "no life at the quote" if c == FW.NO_LIFE else None for c in cat]
        assert list(column(t, f"at_the_origin__{x}")) == want, x
    assert {c for c in t.column_names if c.startswith("m__")} == {f"m__{m}" for m in D.members}
    for m, held in D.members.items():
        assert list(column(t, f"m__{m}")) == [str(v) for v in held["group"][at]], m
    base = {"table", "key", "kind", "side", "apart", "apart_free", "dipole_at_the_origin", "origin_own_quote_steps", "origin_other_quote_steps",
            "origin_received_ns", "origin_position_on_tape"} | {f"at_the_origin__{x}" for x in TEN}
    assert set(t.column_names) == base | {f"m__{m}" for m in D.members}


@made_there
def test_the_lines_stored_columns_read_a_second_way(made, D):
    t = made[1]["stack-lines"][1]
    table, key = column(t, "table"), column(t, "key")
    join = plain(JOIN, ["trade_line", "kind", "direction", "origin_position_on_tape"] + [m for m in STORED_MEMBERS if m in pq.ParquetFile(JOIN).schema_arrow.names])
    starts = plain(TABLES["starts"], ["trade_line"] + [m for m in STORED_MEMBERS if m in pq.ParquetFile(TABLES["starts"]).schema_arrow.names])
    calls = plain(TABLES["calls"], ["call_line", "line", "is_a_flip", "direction", "origin_position_on_tape", *STORED_MEMBERS])
    assert join["trade_line"] == starts["trade_line"] == list(range(len(join["trade_line"]))) and calls["call_line"] == list(range(len(calls["call_line"])))
    first = {**join, **starts}
    kinds, sides, places = [], [], []
    for tb, k in zip(table, key):
        if tb == 0:
            kinds.append(first["kind"][k]), sides.append(first["direction"][k]), places.append(first["origin_position_on_tape"][k])
        else:
            line = calls["line"][k]
            kinds.append(f"the flips of {line}" if calls["is_a_flip"][k] else f"the calls of {line} that are not flips")
            sides.append(calls["direction"][k]), places.append(calls["origin_position_on_tape"][k])
    assert list(column(t, "kind")) == kinds
    assert column(t, "side").tolist() == [1 if d == "up" else -1 for d in sides] and set(sides) <= {"up", "down"}
    assert column(t, "origin_position_on_tape").tolist() == places
    assert set(STORED_MEMBERS) <= set(D.members)
    for m in STORED_MEMBERS:
        how = D.members[m]["how"]
        want = []
        for tb, k in zip(table, key):
            v = (first if tb == 0 else calls)[m][k]
            if how == "sign":
                v = "empty" if v is None or v != v else "above zero" if v > 0 else "zero" if v == 0 else "below zero"
            want.append(word(v))
        assert list(column(t, f"m__{m}")) == want, m


@made_there
def test_the_calls_are_the_placed_tables(made):
    t = made[1]["stack-calls"][1]
    standings = {s: SF.STANDING_COLUMN[s] for s in ("prints", "contracts", "print_steps", "fall_into_the_low", "the_mean_of_the_four")}
    forms = ["every_flip"] + [f"{s}_{tail}" for s in standings for tail in [f"at_0_{k}" for k in range(1, 10)] + ["weighted"]]
    assert len(forms) == 51
    flips = [f"flips_buying_less_selling_{f}" for f in forms]
    c = plain(TABLES["calls"], ["call_line", "line", "hump", "direction", "is_a_flip", "began_by", "seen_at_its_tick", "tick_position_on_tape",
                                *standings.values(), *flips])
    order = sorted((i for i in range(len(c["call_line"])) if c["tick_position_on_tape"][i] is not None and c["line"][i] in ("line20", "line60")),
                   key=lambda i: (c["tick_position_on_tape"][i], c["line"][i], c["hump"][i]))
    assert column(t, "call_line").tolist() == [c["call_line"][i] for i in order]
    assert list(column(t, "line")) == [c["line"][i] for i in order]
    assert column(t, "hump").tolist() == [c["hump"][i] for i in order]
    assert column(t, "way").tolist() == [{"up": 1, "down": -1}[c["direction"][i]] for i in order]
    for name in ("is_a_flip", "seen_at_its_tick"):
        assert column(t, name).tolist() == [bool(c[name][i]) for i in order], name
        assert all(c[name][i] is not None for i in order)
    assert list(column(t, "began_by")) == [word(c["began_by"][i]) for i in order]
    assert column(t, "tick_position_on_tape").tolist() == [c["tick_position_on_tape"][i] for i in order]
    for s, stored in standings.items():
        assert t.column(f"standing__{s}").to_pylist() == [c[stored][i] for i in order], s
    for name in flips:
        assert t.column(name).to_pylist() == [c[name][i] for i in order], name
    assert set(t.column_names) == {"call_line", "line", "hump", "way", "is_a_flip", "began_by", "seen_at_its_tick", "tick_received_ns", "tick_position_on_tape",
                                   *[f"standing__{s}" for s in standings], *flips}


@made_there
def test_the_closes_are_the_walks_closes_after_the_origin(made, D):
    t = made[1]["stack-closes"][1]
    U = D.U
    assert set(t.column_names) == {"table", "key", "way", "close_received_ns", "close_position_on_tape"}
    table, key, way, tick = (column(t, n) for n in ("table", "key", "way", "close_position_on_tape"))
    assert set(way.tolist()) <= set(TEN)
    for x in TEN:
        w = FW.one_of_the_ten(U, D.S, D.K, D.Q, x)
        at = np.flatnonzero(w["closed"])
        want = sorted(zip(U["table"][at].tolist(), U["key"][at].tolist(), w["tick"][at].astype(np.int64).tolist()))
        m = way == x
        assert sorted(zip(table[m].tolist(), key[m].tolist(), tick[m].tolist())) == want, x
    line = np.array([U["offset"][tb] + k for tb, k in zip(table, key)], np.int64)
    assert bool(np.all(tick > U["origin"][line]))


@made_there
def test_the_placing_times_are_the_gated_rows_and_the_keys_are_in_order(made):
    r = SL.stored_rows(ROWS, TRADE_DAY)
    placing = {"stack-lines": ("origin_received_ns", "origin_position_on_tape", ("table", "key")),
               "stack-calls": ("tick_received_ns", "tick_position_on_tape", ("line", "hump")),
               "stack-closes": ("close_received_ns", "close_position_on_tape", ("table", "key", "way"))}
    for name, (time_, place, rest) in placing.items():
        path, t = made[1][name]
        pos = column(t, place)
        row = np.minimum(np.searchsorted(r["position"], pos), len(r["position"]) - 1)
        assert np.array_equal(r["position"][row], pos), name
        assert np.array_equal(r["received"][row], column(t, time_)), name
        keys = list(zip(*(column(t, c).tolist() for c in (time_, place, *rest))))
        assert all(a < b for a, b in zip(keys, keys[1:])), name
        meta = pq.ParquetFile(path).metadata
        assert all(meta.row_group(i).num_rows <= 2000 for i in range(meta.num_row_groups)), name


@made_there
def test_the_receipt_is_the_files(made, D):
    receipt, files = made
    for name, (path, t) in files.items():
        assert receipt["rows"][name] == t.num_rows == receipt["files"][path.name]["rows"], name
        assert set(receipt["columns"][name]) == set(t.column_names), name
        assert not [c for c in t.column_names if c.startswith("after.")]
    assert receipt["members"] == len(D.members) == len([c for c in files["stack-lines"][1].column_names if c.startswith("m__")])
    missing = int((~D.U["there"]).sum())
    assert sum(sum(v.values()) for v in receipt["lines_with_no_origin_by_kind"].values()) == missing
    assert files["stack-lines"][1].num_rows == D.U["N"] - missing


# ---- the refusals: a scratch copy of the program, unbroken first, then with one named fault --------------------------------

def copy_of_the_program(tmp_path, name, *faults):
    text = Path(SL_.__file__).read_text()
    for old, new in faults:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    path = tmp_path / f"{name}.py"
    path.write_text(text)
    spec = importlib.util.spec_from_file_location(f"root.{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FAULTS = [
    ("a_column_with_a_later_known_word", [('CALL_STORED = ("line", "began_by")', 'CALL_STORED = ("line", "began_by", "no_way_out_read")')],
     r"stack-calls\.no_way_out_read"),
    ("the_net_way", [("members = dict(D.members)", "members = dict(D.members, **{FW.NET_WAY[0]: next(iter(D.members.values()))})")],
     "net way is known only afterwards"),
    ("a_close_at_its_origin", [('tick = w["tick"]', 'tick = U["origin"]')], "at or before its line's origin"),
    ("filled_for_another_way", [('WAYS_AT_THE_ORIGIN = ("bq", "x3q")', 'WAYS_AT_THE_ORIGIN = ("bq",)')], r"at_the_origin__x3q is filled"),
]


@made_there
def test_the_refusals_refuse(tmp_path, D):
    copy_of_the_program(tmp_path, "stack_layers_unbroken").layers(D)               # the unbroken copy runs green first
    for name, faults, said in FAULTS:
        broken = copy_of_the_program(tmp_path, f"stack_layers_{name}", *faults)
        with pytest.raises(checks.CheckFailed, match=said):
            broken.layers(D)
