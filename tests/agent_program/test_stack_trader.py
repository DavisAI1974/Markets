"""THE CHECK of the stack trader, the trader over the feed alone and the compare (the plan of the first paper run with the stacks,
B4 and B5 with its dated notes). Real stored rows of trade day 2023-10-02 only, over three stretches of 50 rows each, each under
its own CHECK'S go file. The stretches are GIVEN, not chosen here (see STRETCHES). No figure of a trade is printed. A fault is made only in a scratch copy, after the unbroken copy has run.

  STACK_ROWS  a daily files folder that holds the three stack layers beside the rows (the trader's)
  STACK_REAL  the real daily files, with `afterwards/` (the compare's)
"""
import ast
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from root import fitting_walk as FW
from root import tape
from tools.decider import feed_rows as fr
from tools.decider import stack_compare as sc
from tools.decider import stack_trader as st

REPO = Path(__file__).resolve().parents[2]
DAY = dt.date(2023, 10, 2)
DAY_TEXT, D8 = DAY.isoformat(), "20231002"
OPENS_NS = 1696197600000000000                   # 18:00 Eastern of 2023-10-01, the trade day's open
ROWS = Path(os.environ.get("STACK_ROWS", "/home/user/out/r1067/rows/2023-10-02"))
REAL = Path(os.environ.get("STACK_REAL", "/home/user/out/rows/2023-10-02"))
PLATFORM = Path(os.environ.get("PLATFORM_DIR", "/home/user/paper-trading-platform"))
MARKETS_DATA = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
STACKS = MARKETS_DATA / ("tasks/family-research-20261022/research-union-current/scratch-kept-s49-20261227/main-session/"
                         "first-paper-run/first-paper-run-stacks.json")
BASE_KINDS = (FW.F60, FW.UNDER_THE_LOW)          # kinds the five bases start on
# THREE STRETCHES OF 50 ROWS, chosen on the research side with the walk by the main session's kept script, which prints counts of
# lines and of ways a trade closed and no result: markets-data
# tasks/family-research-20261022/research-union-current/scratch-kept-s49-20261227/main-session/first-paper-run/find_check_stretch.py
# (outputs beside it under checks-and-runs/find-check-stretch.txt and find-check-stretch-whole-day.txt). The counts beside each are
# the walk's: stacks that take a trade, trades closed inside by one of the ten and by the next flip against, open at its end,
# lines passed over by `prove`, lines passing while a trade is open.
STRETCHES = {
    "A": dict(from_ns=1696201897574649883, to_ns=1696201954101787587, rows=50, places=(10630, 10679),
              takes=20, by_ten=4, by_flip=0, open=20, proved=None, while_open=36),
    "B": dict(from_ns=1696223691154355400, to_ns=1696223736864790246, rows=50, places=(34085, 34134),
              takes=27, by_ten=4, by_flip=0, open=26, proved=1, while_open=21),
    "C": dict(from_ns=1696256899638313803, to_ns=1696256899660214972, rows=50, places=(409565, 409614),
              takes=57, by_ten=8, by_flip=1, open=48, proved=None, while_open=57),
}
ALIGNED = (("stack-lines", "origin_received_ns", "origin_position_on_tape"), ("stack-calls", "tick_received_ns", "tick_position_on_tape"),
           ("stack-closes", "close_received_ns", "close_position_on_tape"))


def layer_path(folder, layer):
    return folder / f"{layer}-{D8}.parquet"


@pytest.fixture(scope="module", autouse=True)
def present():
    for path in (layer_path(ROWS, "stack-lines"), REAL / "afterwards" / "swing-fitting", PLATFORM / "paper_platform" / "answers.py", STACKS):
        if not path.exists():
            pytest.skip(f"{path} is not on this machine")


@pytest.fixture(scope="module")
def gate():
    """(position, received) of every gate row before stretch A's end."""
    out = []
    for p, (received,) in tape.rows_for_calculations(ROWS, DAY, ["received_time_ns"]):
        if received >= STRETCHES["A"]["to_ns"]:
            break
        out.append((p, received))
    return np.array([x[0] for x in out]), np.array([x[1] for x in out])


def go_file(folder, stretch, rows_at_most=fr.CHECK_ROWS, name="go.json", program=st.PROGRAM):
    doc = dict(go_id="go-check-builder-run-1068", given_by="a check of builder run 1068", his_words="a check's go: not Greg's words",
               given_at="2026-12-27 (UTC)",
               allows=dict(program=program, trade_day=DAY_TEXT, stretch=dict(from_ns=stretch["from_ns"], to_ns=stretch["to_ns"]), answers=False))
    if rows_at_most is not None:
        doc["rows_at_most"] = rows_at_most
    path = folder / name
    path.write_text(json.dumps(doc))
    return path


def argv(rows, stretch, go, out):
    a = ["--rows", str(rows), "--platform", str(PLATFORM), "--trade-day", DAY_TEXT, "--from-ns", str(stretch["from_ns"]),
         "--to-ns", str(stretch["to_ns"]), "--expect-rows", str(stretch["rows"]), "--stacks", str(STACKS), "--out", str(out)]
    return a + (["--go", str(go)] if go else [])


def records(out):
    with gzip.open(out / st.TRADES_FILE, "rt", encoding="utf8") as f:
        return [json.loads(x) for x in f]


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    """Each stretch run by the command line in a process of its own, under its own check's go: its peak is its own."""
    got = {}

    def run(name):
        if name not in got:
            folder = tmp_path_factory.mktemp(f"stretch-{name}")
            out, stretch = folder / "run", STRETCHES[name]
            began = time.time()
            r = subprocess.run([sys.executable, "-m", st.PROGRAM, *argv(ROWS, stretch, go_file(folder, stretch), out)], cwd=REPO,
                               env=dict(os.environ, PYTHONPATH=str(REPO)), capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[-3000:]
            got[name] = out, records(out), json.loads((out / st.HEADER_FILE).read_text()), round(time.time() - began, 1)
        return got[name]

    return run


@pytest.fixture(scope="module")
def ticks():
    """The real ticks of stretch A, from the trade day's first row."""
    walk = fr.Walk(ROWS, DAY, STRETCHES["A"]["from_ns"], STRETCHES["A"]["to_ns"], warm_ns=None, only_layers=st.LAYERS)
    try:
        yield list(walk)
    finally:
        walk.close()


# ----------------------------------------------------------------------------------------------- what the trader is and is not
def test_the_trader_imports_no_day_and_refuses_what_lies_under_afterwards():
    source = (REPO / "tools/decider/stack_trader.py").read_text()
    tree = ast.parse(source)
    taken = [a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "root.fitting_walk" for a in n.names]
    assert taken and "Day" not in taken
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "Day"]
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if "fitting" in a.name]
    for name in ("stack_trader", "paper_from_rows", "row_deciders", "feed_rows"):
        assert "stack_compare" not in (REPO / f"tools/decider/{name}.py").read_text(), name
    with pytest.raises(st.StackStop, match="afterwards"):
        st.load_stacks(REAL / "afterwards" / "swing-fitting" / "x.json")
    with pytest.raises(st.StackStop, match="afterwards"):
        st.refuse_afterwards(REAL / "afterwards")


def test_it_is_refused_without_a_go_with_a_checks_go_of_more_than_50_rows_and_inside_git(tmp_path, capsys):
    stretch = STRETCHES["A"]
    cases = [(None, "without a go file every row is refused"),
             (go_file(tmp_path, stretch, 51, "g51.json"), "rows_at_most of 50 or fewer"),
             (go_file(tmp_path, stretch, None, "gnone.json"), "rows_at_most of 50 or fewer"),
             (go_file(tmp_path, stretch, 50, "gother.json", program="tools.decider.feed_rows"), "the go is for")]
    for go, said in cases:
        with pytest.raises(SystemExit) as stopped:
            st.main(argv(ROWS, stretch, go, tmp_path / "out"))
        assert stopped.value.code == 2 and said in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
    inside = REPO / "no-run-is-made-here"
    with pytest.raises(SystemExit) as stopped:
        st.main(argv(ROWS, stretch, go_file(tmp_path, stretch), inside))
    assert stopped.value.code == 2 and "inside a git work tree" in capsys.readouterr().err and not inside.exists()
    for day in ("2023-10-18", "2023-10-16"):
        a = argv(tmp_path / "no-such-folder", stretch, None, tmp_path / "out")
        a[a.index("--trade-day") + 1] = day
        with pytest.raises(SystemExit, match="refused: trade day"):
            st.main(a)


# ----------------------------------------------------------------------------------------------- the run over each stretch
@pytest.mark.parametrize("name", list(STRETCHES))
def test_the_run_takes_closes_and_leaves_open_and_no_trade_before_the_stretch(ran, name):
    stretch = STRETCHES[name]
    out, recs, header, wall = ran(name)
    taken = [r for r in recs if r["record"] == "taken"]
    ended = [r for r in recs if r["record"] == "ended"]
    closed = [r for r in ended if r["record_ends"] == "closed"]
    still_open = [r for r in ended if r["record_ends"] == st.CUT_STRETCH]
    assert taken and closed and still_open
    assert len(taken) == len(ended) == header["records_taken"] == header["records_ended"] == len(closed) + len(still_open)
    assert {r["record_ends"] for r in taken} == {"open"}
    assert all(stretch["from_ns"] <= r["origin_received_ns"] < stretch["to_ns"] for r in recs)
    assert all(stretch["places"][0] <= r["origin_position_on_tape"] <= stretch["places"][1] for r in recs)
    assert header["rows_in_stretch"] == stretch["rows"] == fr.CHECK_ROWS and header["warm_ticks"] > 0
    stacks = header["stacks"]
    assert len(stacks) == 86 and sum(s["trades"] for s in stacks) == len(taken)
    assert sum(s["trades"] > 0 for s in stacks) == stretch["takes"]
    assert sum(r["closed_by"] == FW.CLOSED_BY[FW.BY_TEN] for r in closed) == stretch["by_ten"]
    assert sum(r["closed_by"] == FW.CLOSED_BY[FW.BY_FLIP] for r in closed) == stretch["by_flip"]
    assert len(closed) == stretch["by_ten"] + stretch["by_flip"] and len(still_open) == stretch["open"]
    assert sum(s["passing_while_a_trade_was_open"] for s in stacks) == stretch["while_open"]
    if stretch["proved"] is not None:
        assert sum(s["passed_over_by_prove"] for s in stacks) == stretch["proved"]
    assert header["lines_whose_stored_quote_differs_from_the_rows"] == 0 and (out / st.DIFFERENCES_FILE).read_text() == ""
    assert header["not_handed"] and not set(st.LAYERS) & set(header["not_handed"])
    pieces = json.loads((out / st.PIECES_FILE).read_text())
    assert pieces and all(p["reads"] and all(c["known_at"]["shown_by"] for c in p["reads"]) for p in pieces)
    assert header["branches"] == st.branches([s for _, s in st.load_stacks(STACKS)])
    for branch in ("way out: bq", "way out: x3q", "at_the_origin__bq", "way out: the print across (C15)", "layer: brought", "count read as: above zero"):
        assert branch in header["branches"][st.NOT_SHOWN], branch
    before_close = {(r["stack"], r["close_event_end_position_on_tape"]) for r in closed}
    print(f"\nstretch {name}: {len(taken)} trades taken by {stretch['takes']} stacks; {len(closed)} closed, {len(still_open)} open at its end")
    print("closed by:", sorted({r["closed_by"] for r in closed}), "| with no own-side quote:", any(r["no_own_side_quote_at_the_close"] for r in closed))
    print("sides taken:", sorted({r["side"] for r in taken}), "| tables:", sorted({r["table"] for r in taken}),
          "| a stack took on the row its trade closed on:", any((r["stack"], r["origin_position_on_tape"]) in before_close for r in taken))
    print("layers read on a taken line:", sorted({x["layer"] for r in taken for x in r["layers"]}))
    print("no-reading kinds on a taken line:", sorted({x["kind"] for r in taken for x in r["layers"] if "kind" in x}))
    print("passed over by prove:", sum(s["passed_over_by_prove"] for s in stacks),
          "| closed at the origin or no life:", sum(s["passing_closed_at_the_origin_or_no_life"] for s in stacks))
    print(f"run {name}: {header['ticks']} ticks ({header['warm_ticks']} warm), trader loop {header['seconds']} s, "
          f"whole process {wall} s, peak {header['peak_mb']} MB")


def test_the_word_for_an_open_trade_at_the_trade_days_end(ran, ticks):
    """The same real ticks, ended as a run whose stretch reaches the trade day's end is ended (the word; the mark)."""
    trader = st.Trader(st.load_stacks(STACKS))
    for tick in ticks:
        trader.tick(tick)
    last = trader.finish(st.CUT_DAY)
    assert last and {r["record_ends"] for r in last} == {st.CUT_DAY}
    assert {r["closed_by"] for r in last} == {FW.CLOSED_BY[FW.BY_OPEN]}
    assert len(last) == sum(r["record_ends"] == st.CUT_STRETCH for r in ran("A")[1])
    assert st.day_end_ns(DAY) == OPENS_NS + 23 * 3_600_000_000_000
    before = [line for t in ticks if not t.in_stretch for layer, line in t.facts if layer == "stack-lines" and line["kind"] in BASE_KINDS]
    assert before, "no line of a base's kind before the stretch: 'no trade before the stretch' says nothing"


def test_a_layer_with_no_reading_says_which_kind(ticks):
    """Real lines of the stretch and before it, read by a trader that has been handed no call."""
    lines = [line for t in ticks for layer, line in t.facts if layer == "stack-lines"]
    trader = st.Trader([("check", FW.spec([FW.F60]))])
    layers = [("push", "line60", FW.SF.MEAN, 9), ("brought", "line60", FW.A_TRADE),
              ("last flip at or above", "line60", FW.SF.MEAN, 9, FW.WITH)]
    s = FW.spec([FW.F60], FW.HIS_COUNT, layers)
    passes, readings = trader.read(s, lines[0])
    assert not passes and [r["kind"] for r in readings] == [FW.NONE_YET] * 4 and not any(r["passes"] for r in readings)
    for word in (FW.NOT_HERE, st.EMPTY):
        column, line = next((c, line) for line in lines for c, v in line.items() if c.startswith("m__") and v == word)
        member = FW.spec([line["kind"]], None, [("member", column[3:], FW.FC.SIGN_WORDS[0])])
        passes, readings = trader.read(member, line)
        assert not passes and readings[0]["kind"] == word


@pytest.mark.parametrize("name", list(STRETCHES))
def test_the_compare_gives_every_stack_equal(ran, tmp_path, name):
    out, recs, _, _ = ran(name)
    said = tmp_path / "compare.json"
    r = subprocess.run([sys.executable, "-m", "tools.decider.stack_compare", "--rows", str(REAL), "--trade-day", DAY_TEXT,
                        "--run", str(out), "--out", str(said)], cwd=REPO, env=dict(os.environ, PYTHONPATH=str(REPO)), capture_output=True, text=True)
    print(f"\ncompare {name}: " + r.stdout.strip())
    assert said.exists(), r.stderr[-2000:]
    doc = json.loads(said.read_text())
    assert [(x["stack"], x["verdict"]) for x in doc["stacks"] if x["verdict"] != "equal"] == []
    assert len(doc["stacks"]) == 86 and doc["all_equal"] and r.returncode == 0
    ended = [x for x in recs if x["record"] == "ended"]
    lines = [x for x in ended if x["stack"] == ended[0]["stack"]]
    assert lines and sc.differing(lines, lines) == []
    assert len(sc.differing(lines, lines[:-1])) == 1          # a line that is missing is said whole


# ----------------------------------------------------------------------------------------------- the three alignment errors
def scratch_copy(folder, layer=None, table=None):
    """The daily files as links; with `layer`, that layer's file is a new one holding `table`."""
    folder.mkdir()
    for path in ROWS.iterdir():
        if path.name != (f"{layer}-{D8}.parquet" if layer else None):
            (folder / path.name).symlink_to(path.resolve(), target_is_directory=path.is_dir())
    if layer:
        pq.write_table(table, layer_path(folder, layer), row_group_size=2000)
    return folder


def test_a_row_handed_at_another_tick_stops_the_run(ran, gate, tmp_path):
    position, received = gate
    stretch = STRETCHES["A"]
    unbroken = scratch_copy(tmp_path / "unbroken")
    assert st.main(argv(unbroken, stretch, go_file(tmp_path, stretch), tmp_path / "run-unbroken")) == 0
    assert records(tmp_path / "run-unbroken") == ran("A")[1]
    index = {int(p): i for i, p in enumerate(position)}
    for layer, time_column, place_column in ALIGNED:
        table = pq.read_table(layer_path(ROWS, layer))
        times, places = table.column(time_column).to_numpy(), table.column(place_column).to_numpy().copy()
        # the first row whose tick has a tick before it of an earlier received time: its place is set to that tick's
        row, i = next((n, index[int(p)]) for n, p in enumerate(places)
                      if int(p) in index and index[int(p)] > 0 and received[index[int(p)] - 1] < times[n] < stretch["to_ns"])
        places[row] = position[i - 1]
        broken = table.set_column(table.schema.get_field_index(place_column), place_column, pa.array(places, table.schema.field(place_column).type))
        folder = scratch_copy(tmp_path / layer, layer, broken)
        with pytest.raises(st.StackStop, match=f"alignment error: a row of {layer} "):
            st.main(argv(folder, stretch, go_file(tmp_path, stretch), tmp_path / f"run-{layer}"))
        assert not (tmp_path / f"run-{layer}" / st.HEADER_FILE).exists()
