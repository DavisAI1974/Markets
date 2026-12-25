"""Tickets 40, 41, 05: the feeder of the 30 minute test, fed from the stored rows of trade day 2023-10-02.

Real records only: the rows and the column files are read from the record git dir (MARKETS_PLANES_GIT, branch
root-rows-20231002) at the named commit into this check's own scratch folder, outside git. The commit is
360fdaa2ba69 (the branch tip when the feeder was built); a commit that is not in the checkout is a SKIP that says so. Only the
first part of each layer is taken (the stretch of 18:30 Eastern lies in part 000) and the checks use at most the first 50 rows of
the stretch. Nothing is run on the whole stretch, no engine is started, no tape file is opened.
"""

import datetime as dt
import os
import subprocess
from pathlib import Path

import pytest

from tools.decider import feed_rows as fr
from tools.kgraph import known_at as ka

DAY = dt.date(2023, 10, 2)
BRANCH, COMMIT = "root-rows-20231002", "360fdaa2ba692e22d4c68c5a583ca89496533289"
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000     # 18:30 up to but not including 19:00 Eastern
FIRST = 50


def _git(*args, binary=False):
    git_dir = os.environ.get("MARKETS_PLANES_GIT")
    if not git_dir or not Path(git_dir).exists():
        pytest.skip("MARKETS_PLANES_GIT is not set to a git dir that holds the record branch root-rows-20231002")
    r = subprocess.run(["git", "--git-dir", git_dir, *args], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT[:8]} of {BRANCH} is not in {git_dir}: {r.stderr.decode()[:200]}")
    return r.stdout if binary else r.stdout.decode()


@pytest.fixture(scope="module")
def names():
    return _git("ls-tree", "-r", "--name-only", COMMIT).splitlines()


@pytest.fixture(scope="module")
def folder(names, tmp_path_factory):
    """The first part of every layer, as the branch holds it at COMMIT (the pictures are taken too: they are named as not handed, not read)."""
    dest = tmp_path_factory.mktemp("rows")
    for name in names:
        if any(f"-part{n:03d}" in name for n in range(1, 40)):
            continue
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
    return dest


@pytest.fixture(scope="module")
def to_ns(folder):
    """The received time of the 51st row of the stretch: the half-open stretch [FROM_NS, to) then holds at most 50 rows."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    rec = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=[fr.RECEIVED]).column(0)
    rec = sorted(v for v in rec.to_pylist() if v >= FROM_NS)
    return rec[FIRST]


@pytest.fixture(scope="module")
def first_ticks(folder, to_ns):
    w = fr.walk(folder, DAY, FROM_NS, to_ns)
    try:
        yield w, list(w)
    finally:
        w.close()


def test_a_ticks_row_has_all_408_names(first_ticks):
    w, ticks = first_ticks
    assert ticks and len(ticks) <= FIRST
    assert len(w.columns) == 408
    for t in ticks:
        assert list(t.row) == w.columns
        assert t.row["position_on_tape"] == t.position and t.row["received_time_ns"] == t.received_ns
    assert w.rows_in_stretch == len(ticks) and w.warm_ticks == 0


def test_positions_rise_and_the_stretch_is_bounded_by_received_time(first_ticks):
    _, ticks = first_ticks
    assert all(a.position < b.position for a, b in zip(ticks, ticks[1:]))
    assert all(FROM_NS <= t.received_ns for t in ticks)
    assert all(a.received_ns <= b.received_ns for a, b in zip(ticks, ticks[1:]))


def test_no_column_the_table_keeps_afterwards_or_out_is_yielded(first_ticks):
    w, ticks = first_ticks
    seen = 0
    for t in ticks:
        for layer, rows in t.per_tick.items():
            for row in rows:
                for col in row:
                    assert ka.resolve(layer, [col])[col]["kind"] in ka.IN_PACKET, (layer, col)
                    seen += 1
        for layer, row in t.facts:
            for col in row:
                assert ka.resolve(layer, [col])[col]["kind"] in ka.IN_PACKET, (layer, col)
                seen += 1
    assert seen
    # calc-research_columns by name: the columns that write how a move or a hump ENDED on the tick where it began
    research = [row for t in ticks for row in t.per_tick.get("calc-research_columns", [])]
    assert research, "calc-research_columns is not handed beside the ticks"
    assert not [c for row in research for c in row if c.startswith(("leg__", "bid_run__", "ask_run__", "hump__", "hump_between_ticks__"))]
    assert w.kept_back["calc-research_columns"]["afterwards"]
    assert all(c.startswith(("leg__", "bid_run__", "ask_run__", "hump__", "hump_between_ticks__"))
               for c in w.kept_back["calc-research_columns"]["afterwards"])
    assert "what_became_of_it" in w.kept_back["crypto-ng-tick-turns"]["afterwards"]
    assert "starts_program_trade" in w.kept_back["crypto-ng-tick-tape-trades"]["out"]


def _key(entry, row):
    times = list(entry["time"]) if isinstance(entry["time"], tuple) else [entry["time"]]
    return max(row[c] for c in times), (row[entry["pos"]] if entry["pos"] else None)


def test_a_fact_row_is_never_yielded_before_its_known_place_and_each_is_yielded_once(first_ticks, folder):
    import pyarrow.parquet as pq
    w, ticks = first_ticks
    handed = {}
    for t in ticks:
        for layer, row in t.facts:
            entry = ka.placing_entry(layer)
            keys = ([*entry["time"]] if isinstance(entry["time"], tuple) else [entry["time"]]) + ([entry["pos"]] if entry["pos"] else [])
            assert all(c in row for c in keys), f"{layer}: the key columns of a placed row are handed with it"
            when, p = _key(entry, row)
            if entry["kind"] in ("known", "moment"):
                assert (when, p if p is not None else -1) <= (t.received_ns, t.position), (layer, row)
            elif entry["strict"]:
                assert when < t.received_ns, (layer, row)
            elif entry["pos"]:
                assert (when, p if p is not None else -1) <= (t.received_ns, t.position), (layer, row)
            else:
                assert when <= t.received_ns, (layer, row)
            handed[layer] = handed.get(layer, 0) + 1
    # each row once: the count handed is the count of stored rows placed by the last tick, counted here by pyarrow
    last = ticks[-1]
    assert handed, "no fact layer handed a row in the first 50 ticks"
    for layer, count in handed.items():
        entry = ka.placing_entry(layer)
        paths = w._fact[layer]["paths"]
        times = list(entry["time"]) if isinstance(entry["time"], tuple) else [entry["time"]]
        n = 0
        for path in paths:
            tab = pq.read_table(path, columns=[*times, *([entry["pos"]] if entry["pos"] else [])]).to_pylist()
            for r in tab:
                if any(r[c] is None for c in times):
                    continue
                when, p = max(r[c] for c in times), (r[entry["pos"]] if entry["pos"] else None)
                if entry["kind"] in ("known", "moment") or (not entry["strict"] and entry["pos"]):
                    ok = (when, -1 if p is None else p) <= (last.received_ns, last.position)
                elif entry["strict"]:
                    ok = when < last.received_ns
                else:
                    ok = when <= last.received_ns
                n += ok
        assert n == count, (layer, n, count)


def test_every_stored_layer_of_the_branch_is_yielded_or_named_not_handed(first_ticks, names):
    w, _ = first_ticks
    layers = {fr.classify(n)[1] for n in names}
    assert layers
    assert layers <= set(w.handed) | set(w.not_handed), sorted(layers - set(w.handed) - set(w.not_handed))
    assert not set(w.handed) & set(w.not_handed)
    assert all(reason for reason in w.not_handed.values())
    assert "native-episodes" in w.not_handed and "trade-renders-index" in w.not_handed


def test_the_count_of_the_stretch_is_the_count_the_walk_yields(first_ticks, folder, to_ns):
    import pyarrow.parquet as pq
    w, ticks = first_ticks
    rec = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=[fr.RECEIVED]).column(0).to_pylist()
    assert w.rows_in_stretch == sum(FROM_NS <= v < to_ns for v in rec) == len(ticks)


# ----------------------------------------------------------------------------------------------------------------------
# F2: the message for the platform's rules, made from one stored row

PLATFORM = os.environ.get("PAPER_PLATFORM_DIR", "/home/user/wt/paper-trading-platform")
PLATFORM_COMMIT = "de2d342"       # the platform commit the checks stand on (its branch tip when the feeder was built)
JOURNAL_COMMIT = "83ba287f"       # markets-data commit that holds the first trial's journal (trials-20261129)
JOURNAL = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
           "30-minute-test-decider-v2-89be2dcca36f406aa4490669cadbcdaf/events.jsonl")


@pytest.fixture(scope="module")
def engine_class():
    if not (Path(PLATFORM) / "paper_platform" / "engine.py").exists():
        pytest.skip(f"no platform checkout at {PLATFORM} (set PAPER_PLATFORM_DIR)")
    head = subprocess.run(["git", "-C", PLATFORM, "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != PLATFORM_COMMIT:
        pytest.skip(f"the platform at {PLATFORM} is at {head or 'no commit'}, the checks stand on {PLATFORM_COMMIT}")
    return fr.load_engine(PLATFORM)


@pytest.fixture(scope="module")
def warm_walk(folder, to_ns):
    """The first 50 rows of the stretch and the 60 seconds before it (the longest span a rule's line holds: crypto_ng.tick
    LEAN_NS), the warm-up starting on the first tick of an exchange event so the fills of the event are whole."""
    pytest.importorskip("crypto_ng.tick")
    from crypto_ng.tick import LEAN_NS
    w = fr.walk(folder, DAY, FROM_NS, to_ns, warm_ns=LEAN_NS)
    try:
        yield w, list(w)
    finally:
        w.close()


def test_the_engine_takes_every_message_and_each_field_is_its_stored_column(warm_walk, engine_class):
    w, ticks = warm_walk
    assert w.warm_ticks > 0 and w.rows_in_stretch <= FIRST
    engine = engine_class(DAY, "feed-rows-check")
    maker = fr.MessageMaker()
    for t in ticks:
        row = t.row
        m = maker.make(row)
        assert m["raw"] == dict(ts_recv=row["received_time_ns"], ts_event=row["exchange_time_ns"], action=row["action"],
                                price=row["price"], side=row["side"], size=row["size"], order_id=row["order_number"],
                                flags=row["flags"], sequence=row["sequence_number"])
        assert m["position_on_tape"] == row["position_on_tape"] and m["event_start_position"] == row["exchange_event"]
        assert (m["best_bid"], m["best_ask"]) == (row["best_bid"], row["best_ask"])
        assert m["period"] == row["row_label"] and m["trade_day"] == row["trade_day"]
        assert m["source_sha256"] == row["raw_file_fingerprint"] and m["in_session"] is True
        engine.tick(m)          # no error
    assert engine.last["position"] == ticks[-1].position
    assert maker.fill_side_disagreed == 0


def test_the_order_change_is_the_row_s_own_order(warm_walk):
    _, ticks = warm_walk
    maker = fr.MessageMaker()
    seen = {"A": 0, "C": 0, "M": 0, "F": 0, "price_change": 0}
    for t in ticks:
        row, m = t.row, None
        m = maker.make(row)
        old, new = m["order_change"]["old"], m["order_change"]["new"]
        if row["action"] == "A":
            assert old is None and new == (row["price"], row["order_size_after"], row["side"], row["first_entered_position"])
        if row["action"] in ("C", "M", "F") and row["order_size_before"] is not None:
            assert old[1] == row["order_size_before"] and old[3] == row["first_entered_position"] and old[2] == row["side"]
            assert (new is None) == (row["order_size_after"] == 0)
            if row["left_price"] is not None:
                assert old[0] == row["left_price"] and new[0] == row["price"]
                seen["price_change"] += 1
        if row["action"] in seen:
            seen["A" if row["action"] == "A" else row["action"]] += 1
    assert seen["A"] and seen["C"]


def test_the_trade_day_period_and_the_journal_s_file_fingerprint(warm_walk):
    from root import tape
    _, ticks = warm_walk
    assert {t.row["row_label"] for t in ticks} == {tape.TRADE_DAY}
    # the first trial's journal read from markets-data at JOURNAL_COMMIT (not from an unpacked folder at no commit)
    root = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
    r = subprocess.run(["git", "-C", str(root), "show", f"{JOURNAL_COMMIT}:{JOURNAL}"], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"markets-data commit {JOURNAL_COMMIT} (the first trial's journal) is not in {root}")
    import json
    first = json.loads(r.stdout.splitlines()[1])
    assert first["reference"][0] == ticks[0].row["raw_file_fingerprint"]


# ----------------------------------------------------------------------------------------------------------------------
# F3: the tick record, and F4: the command

import json
import sys


@pytest.fixture(scope="module")
def records(warm_walk, engine_class, tmp_path_factory):
    w, ticks = warm_walk
    out = tmp_path_factory.mktemp("out")
    feeder = fr.Feeder(PLATFORM, DAY)
    summary = fr.run(w, feeder, out)
    lines = [json.loads(x) for x in (out / "ticks.jsonl").read_text().splitlines()]
    return w, ticks, lines, summary, feeder


def test_one_line_for_every_tick_with_what_was_handed_and_what_the_rules_said(records):
    w, ticks, lines, summary, _ = records
    assert len(lines) == len(ticks) == summary["ticks"]
    for line, t in zip(lines, ticks):
        assert (line["position"], line["received"]) == (t.position, t.received_ns)
        assert line["handed"]["row_columns"] == 408 and line["handed"]["question_bytes"] > 0
        assert line["said"] == "nothing" or line["events"]
        assert (line["said"] == "nothing") == (not line["events"])
        assert isinstance(line["position_now"], list) and line["wall_ns"] > 0
        assert (line["best_bid"], line["best_ask"]) == (t.row["best_bid"], t.row["best_ask"])
        for e in line["events"]:
            assert set(fr.EVENT_KEYS) <= set(e) and e["kind"] == "signal" and e["bid"] == t.row["best_bid"] and e["ask"] == t.row["best_ask"]
    assert not any(k in line for line in lines for k in ("fee", "slippage", "fill", "with_or_against", "steps_left"))


def test_kept_up_is_the_wall_time_against_the_gap_to_the_next_ticks_own_received_time(records):
    _, ticks, lines, _, _ = records
    for line, nxt in zip(lines, lines[1:]):
        assert line["gap_ns"] == nxt["received"] - line["received"]
        assert line["kept_up"] == ("yes" if line["wall_ns"] < line["gap_ns"] else "no")
    assert lines[-1]["gap_ns"] is None and lines[-1]["kept_up"] == "no next tick"


def test_nothing_known_only_afterwards_is_in_the_tick_record(records):
    w, _, lines, _, _ = records
    text = "\n".join(json.dumps(x) for x in lines)
    for layer, kinds in w.kept_back.items():
        for kind, columns in kinds.items():
            if layer == "calc-research_columns":
                assert not [c for c in columns if f'"{c}"' in text]


def test_the_two_gas_lines_are_laid_side_by_side(records):
    _, _, _, summary, feeder = records
    assert summary["lines_compared"] > 0 and summary["lines_differ_beyond_1e9"] == feeder.lines_differ
    assert summary["entered_levels_missing_at_ticks_where_a_best_moved"] >= 0


def _args(folder, to_ns, out, *extra):
    return ["--rows", str(folder), "--platform", PLATFORM, "--trade-day", "2023-10-02", "--from-ns", str(FROM_NS), "--to-ns", str(to_ns),
            "--out", str(out), *extra]


def test_the_command_refuses_without_a_go_file_anything_but_first_fifty_or_fewer(folder, to_ns, tmp_path, capsys):
    for extra in ([], ["--first", "1"], ["--first", "5"], ["--first", "50"], ["--first", "51"], ["--first", "0"]):
        with pytest.raises(SystemExit) as e:
            fr.main(_args(folder, to_ns, tmp_path / "o", *extra))
        assert e.value.code == 2
        err = capsys.readouterr().err
        assert "without a go file" in err and "of the main session" in err and "Greg's word" in err, (extra, err)
    assert not (tmp_path / "o").exists()
    with pytest.raises(SystemExit):
        fr.main(["--help"])
    assert "WITHOUT --go" in capsys.readouterr().out


def test_the_command_proves_the_count_first_and_runs_first_n(folder, to_ns, tmp_path, engine_class, capsys):
    go = str(_go(tmp_path, stretch=dict(from_ns=FROM_NS, to_ns=to_ns)))
    with pytest.raises(SystemExit) as e:
        fr.main(_args(folder, to_ns, tmp_path / "bad", "--first", "5", "--expect-rows", "1", "--go", go))
    assert e.value.code == 2 and not (tmp_path / "bad").exists() and "nothing is started" in capsys.readouterr().err
    counted = fr.count_rows(folder, DAY, FROM_NS, to_ns)
    assert fr.main(_args(folder, to_ns, tmp_path / "ok", "--first", "5", "--expect-rows", str(counted), "--go", go)) == 0
    lines = (tmp_path / "ok" / "ticks.jsonl").read_text().splitlines()
    summary = json.loads((tmp_path / "ok" / "summary.json").read_text())
    assert summary["rows_in_stretch"] == 5 and len([x for x in map(json.loads, lines) if x["in_stretch"]]) == 5
    assert f"count proved before the start: {counted} rows" in capsys.readouterr().out


def test_the_command_refuses_an_out_folder_inside_git(folder, to_ns, tmp_path, capsys):
    go = str(_go(tmp_path, stretch=dict(from_ns=FROM_NS, to_ns=to_ns)))
    with pytest.raises(SystemExit) as e:
        fr.main(_args(folder, to_ns, Path(fr.__file__).parent / "o", "--first", "5", "--go", go))
    assert e.value.code == 2 and "inside a git work tree" in capsys.readouterr().err


def test_pace_tape_waits_add_up_to_the_tapes_own_gaps(warm_walk, engine_class, tmp_path):
    """On the first 50 rows with a clock that moves only when the feeder waits: the waits are the tape's gaps."""
    w, ticks = warm_walk
    stretch = [t for t in ticks if t.in_stretch]
    now = [0]
    waited = []

    def sleep(s):
        waited.append(s)
        now[0] += int(round(s * 1e9))

    fr.run(w, fr.Feeder(PLATFORM, DAY), tmp_path, pace="tape", sleep=sleep, clock=lambda: now[0])
    assert sum(waited) * 1e9 == pytest.approx(stretch[-1].received_ns - stretch[0].received_ns, abs=len(waited))
    assert len(waited) == len([1 for a, b in zip(stretch, stretch[1:]) if b.received_ns > a.received_ns])


# ----------------------------------------------------------------------------------------------------------------------
# the one pass on the reviewer's points (run 417)

def test_p1_the_rows_file_goes_through_the_known_at_table(first_ticks):
    w, _ = first_ticks
    split = ka.split("rows", w.columns)
    assert len(split["tick"]) == 408 and not split["afterwards"] and not split["out"]
    assert w.row_kinds == {c: "tick" for c in w.columns}


def test_p2_nothing_of_any_handed_layer_is_dropped_without_a_name_or_yielded_when_kept_back(first_ticks, folder):
    w, ticks = first_ticks
    for layer in w.handed:
        if layer == "rows":
            continue
        spec = w._tick.get(layer) or w._fact[layer]
        footer = set(fr._names(spec["paths"][0]))
        kept = {c for cols in w.kept_back.get(layer, {}).values() for c in cols}
        other = {c for c, _ in w.not_handed_columns.get(layer, [])}
        assert footer == set(spec["columns"]) | kept | other, (layer, sorted(footer - set(spec["columns"]) - kept - other))
        assert not set(spec["columns"]) & kept, layer
    yielded = {}
    for t in ticks:
        for layer, rows in t.per_tick.items():
            for row in rows:
                yielded.setdefault(layer, set()).update(row)
        for layer, row in t.facts:
            yielded.setdefault(layer, set()).update(row)
    assert yielded
    for layer, cols in yielded.items():
        kept = {c for cs in w.kept_back.get(layer, {}).values() for c in cs}
        assert not cols & kept, (layer, sorted(cols & kept))


def test_p3_a_fact_row_with_no_time_is_counted_and_named_not_handed(first_ticks):
    import pyarrow.parquet as pq
    w, _ = first_ticks
    total = 0
    for layer, spec in w._fact.items():
        entry = spec["entry"]
        times = list(entry["time"]) if isinstance(entry["time"], tuple) else [entry["time"]]
        n = 0
        for path in spec["paths"]:
            tab = pq.read_table(path, columns=times).to_pylist()
            n += sum(any(r[c] is None for c in times) for r in tab)
        name = f"{layer} (rows)"
        if n:
            assert w.not_handed[name] == f"no time on the row: {n} rows", name
        else:
            assert name not in w.not_handed
        total += n
    print("fact rows with no time:", total)


def test_p4_carried_in_sits_on_the_first_tick_of_the_stretch_with_its_span(warm_walk):
    w, ticks = warm_walk
    first = next(i for i, t in enumerate(ticks) if t.in_stretch)
    assert first > 0
    assert all(not t.carried_in for i, t in enumerate(ticks) if i != first)
    c = ticks[first].carried_in
    assert c["span"] == [ticks[0].received_ns, ticks[first - 1].received_ns]
    expect = {}
    for t in ticks[:first]:
        for layer, _ in t.facts:
            expect[layer] = expect.get(layer, 0) + 1
    assert c["rows"] == expect and w.carried_in == c


def test_p5_the_warm_up_is_from_the_trade_days_first_row_with_a_go_and_bounded_without(folder, to_ns, tmp_path, capsys):
    from tools.decider.feed_rows import MAX_WARM_NS_WITHOUT_GO
    assert MAX_WARM_NS_WITHOUT_GO == 60_000_000_000
    go = str(_go(tmp_path, stretch=dict(from_ns=FROM_NS, to_ns=to_ns)))
    with pytest.raises(SystemExit) as e:
        fr.main(_args(folder, to_ns, tmp_path / "o", "--first", "1", "--warm-ns", str(1_800_000_000_000), "--go", go))
    assert e.value.code == 2 and "60 seconds" in capsys.readouterr().err
    assert fr.resolve_warm(None, has_go=False) == MAX_WARM_NS_WITHOUT_GO
    assert fr.resolve_warm(None, has_go=True) is None
    w = fr.Walk(folder, DAY, FROM_NS, to_ns, warm_ns=None)          # built only: the engine is not started on these rows
    try:
        import pyarrow.parquet as pq
        from root import tape
        rows = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=[fr.POSITION, fr.EXCHANGE]).to_pylist()
        first = min(r[fr.POSITION] for r in rows if tape.calculation_eligible(r[fr.EXCHANGE]) and tape.label(r[fr.EXCHANGE])[1] == DAY)
        assert w._order[0][0] == first and w.warm_ticks > 100 and w.rows_in_stretch <= FIRST
    finally:
        w.close()


def _go(tmp_path, given_by="a check of test_feed_rows.py", rows_at_most=FIRST, **over):
    """A check's own go file (WIRING_BUILD_PLAN C1); rows_at_most=None leaves the key out."""
    go = dict(go_id="go-check-1", given_by=given_by, his_words="this is a check's go file; it holds no word of his",
              given_at="2026-11-29T00:00:00Z",
              allows=dict(program="tools.decider.feed_rows", trade_day="2023-10-02",
                          stretch=dict(from_ns=FROM_NS, to_ns=TO_NS), answers=False))
    go["allows"].update(over)
    if rows_at_most is not None:
        go["rows_at_most"] = rows_at_most
    path = tmp_path / f"go-{len(list(tmp_path.glob('go-*')))}.json"
    path.write_text(json.dumps(go))
    return path


def test_p6_a_go_file_is_read_as_the_platform_reads_it(tmp_path, engine_class):
    ok = fr.read_go_for(PLATFORM, _go(tmp_path), DAY, FROM_NS, TO_NS)
    assert ok["go_id"] == "go-check-1" and len(ok["sha256"]) == 64
    for bad in (dict(trade_day="2023-10-03"), dict(stretch=dict(from_ns=FROM_NS, to_ns=TO_NS + 1)), dict(program="paper_platform.trial")):
        with pytest.raises(fr.GoRefused, match="not for this run"):
            fr.read_go_for(PLATFORM, _go(tmp_path, **bad), DAY, FROM_NS, TO_NS)
    junk = tmp_path / "junk.json"
    junk.write_text("not json")
    with pytest.raises(fr.GoRefused):
        fr.read_go_for(PLATFORM, junk, DAY, FROM_NS, TO_NS)


def test_c1_a_checks_go_is_held_to_50_rows_and_a_go_without_rows_at_most_is_the_whole_stretch(tmp_path):
    for bad in (None, 51, 0, -1, "50", True, 5.0):
        with pytest.raises(fr.GoRefused, match="rows_at_most"):
            fr.read_go_for(PLATFORM, _go(tmp_path, rows_at_most=bad), DAY, FROM_NS, TO_NS)
    ok = fr.read_go_for(PLATFORM, _go(tmp_path, rows_at_most=50), DAY, FROM_NS, TO_NS)
    assert ok["rows_at_most"] == 50 and ok["a_check"] is True
    # read only, never run: a go that is not a check's and holds no rows_at_most is a go for the whole stretch
    whole = fr.read_go_for(PLATFORM, _go(tmp_path, given_by="main session", rows_at_most=None), DAY, FROM_NS, TO_NS)
    assert whole["rows_at_most"] is None and whole["a_check"] is False


@pytest.mark.parametrize("given_by", ["A check of test_feed_rows.py", " a check of test_feed_rows.py", "a  check of test_feed_rows.py"])
def test_c1_a_checks_go_is_known_however_its_given_by_is_cased_or_spaced(given_by, tmp_path):
    with pytest.raises(fr.GoRefused, match="rows_at_most"):
        fr.read_go_for(PLATFORM, _go(tmp_path, given_by=given_by, rows_at_most=None), DAY, FROM_NS, TO_NS)
    ok = fr.read_go_for(PLATFORM, _go(tmp_path, given_by=given_by, rows_at_most=7), DAY, FROM_NS, TO_NS)
    assert ok["a_check"] is True and ok["rows_at_most"] == 7


def test_c1_a_checks_go_stops_the_command_at_its_rows(folder, to_ns, tmp_path):
    go = str(_go(tmp_path, rows_at_most=4, stretch=dict(from_ns=FROM_NS, to_ns=to_ns)))
    for extra in ([], ["--first", "50"]):
        out = tmp_path / f"o{len(extra)}"
        assert fr.main(_args(folder, to_ns, out, "--go", go, *extra)) == 0
        assert json.loads((out / "summary.json").read_text())["rows_in_stretch"] == 4
    for first in ("0", "-5"):
        with pytest.raises(SystemExit) as e:
            fr.main(_args(folder, to_ns, tmp_path / "n", "--go", go, "--first", first))
        assert e.value.code == 2
    assert not (tmp_path / "n").exists()


def test_p6_the_command_refuses_a_go_file_that_is_not_for_this_run(folder, to_ns, tmp_path, engine_class, capsys):
    with pytest.raises(SystemExit) as e:
        fr.main(_args(folder, to_ns, tmp_path / "o", "--go", str(_go(tmp_path, trade_day="2023-10-03"))))
    assert e.value.code == 2 and "not for this run" in capsys.readouterr().err
    stretch = _args(folder, to_ns, tmp_path / "o2", "--go", str(_go(tmp_path, stretch=dict(from_ns=FROM_NS, to_ns=to_ns))),
                    "--first", "3", "--warm-ns", "60000000000")
    assert fr.main(stretch) == 0
    assert json.loads((tmp_path / "o2" / "summary.json").read_text())["go_id"] == "go-check-1"


def test_p7_wall_is_the_whole_tick_and_the_engines_part_is_its_own_figure(records):
    _, _, lines, _, _ = records
    assert all(0 < l["engine_ns"] <= l["wall_ns"] for l in lines)
    for line, nxt in zip(lines, lines[1:]):
        assert line["kept_up"] == ("yes" if line["wall_ns"] < line["gap_ns"] else "no")


def test_p8_on_a_fill_row_the_platforms_new_order_is_its_old_order(warm_walk):
    _, ticks = warm_walk
    maker, fills = fr.MessageMaker(), 0
    for t in ticks:
        m = maker.make(t.row)
        if t.row["action"] == "F" and t.row["order_size_before"] is not None:
            fills += 1
            assert t.row["order_size_after"] == t.row["order_size_before"], t.position
            assert m["order_change"]["new"] == m["order_change"]["old"], t.position
    assert fills > 0


def test_p9_p10_the_header_names_the_differences_and_the_two_rules_that_cannot_arm(records):
    _, _, _, summary, _ = records
    h = summary["header"]
    text = " ".join(h.values()) if isinstance(h, dict) else h
    for word in ("CL01", "CL02", "30 rules", "in_session", "record_index", "claude_rules.py:138"):
        assert word in text, word


# ------------------------------------------------------------------------------------------------ R1 (run 462): the wall in the feeder
def _tree_with(folder, dest, extra):
    """A scratch copy of the rows folder (every file a link to the record's own) with the named files added (a real file copied in)."""
    import shutil
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        rel = dest / path.relative_to(folder)
        rel.parent.mkdir(parents=True, exist_ok=True)
        rel.symlink_to(path)
    for rel, src in extra.items():
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dest / rel)
    return dest


def test_r1_a_file_known_only_afterwards_is_refused_by_name_not_skipped(folder, to_ns, tmp_path):
    from root import checks, research_after
    out = tmp_path / "after-out"
    research_after.run(DAY, folder, out, FROM_NS, to_ns)             # a real part, the first 50 ticks of the stretch
    part = next(out.glob("after-ticks-*.parquet"))
    assert fr.layer_files(folder, DAY)                                # the stored files alone are taken
    by_name = _tree_with(folder, tmp_path / "copy-by-name", {part.name: part})
    with pytest.raises(checks.CheckFailed, match=part.name):
        fr.layer_files(by_name, DAY)
    # the same real part under a name that does not begin after-ticks-, in a sub folder: refused by its `after.` column
    by_column = _tree_with(folder, tmp_path / "copy-by-column", {"later/calc-made-later-20231002-part000.parquet": part})
    with pytest.raises(checks.CheckFailed, match="calc-made-later-20231002-part000.parquet"):
        fr.layer_files(by_column, DAY)


# ------------------------------------------------------------------------------------------------ P0 (run 464): the `afterwards/` subfolder
# Greg, 2026-11-30: "afterwards subfolder". What is known only afterwards lives in `afterwards/` at the top of a trade day's
# folder of daily files. The feed never reads it and says so; the same file anywhere else still stops the feed.
REAL_AFTER = Path("/home/user/out/after/20231002/after-ticks-20231002-part000.parquet")
SCRATCH = Path("/home/user/tmp-pytest/464")


def _real_after():
    if not REAL_AFTER.exists():
        pytest.skip(f"the real after-ticks part {REAL_AFTER} is not on this machine")
    return REAL_AFTER


def _walk_values(folder, to_ns):
    w = fr.walk(folder, DAY, FROM_NS, to_ns)
    try:
        ticks = list(w)
        return w, [(t.position, t.received_ns, t.row, t.per_tick, t.facts) for t in ticks]
    finally:
        w.close()


def test_p0_the_afterwards_folder_is_never_read_and_the_receipt_names_it(folder, to_ns):
    import shutil
    part = _real_after()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    copy = _tree_with(folder, Path(__import__("tempfile").mkdtemp(dir=SCRATCH)), {})
    try:
        w0, without = _walk_values(copy, to_ns)
        assert "afterwards/" not in w0.not_handed and w0.left_unread is None
        (copy / "afterwards").mkdir()
        shutil.copy(part, copy / "afterwards" / part.name)
        w1, with_it = _walk_values(copy, to_ns)
        assert with_it == without and w1.handed == w0.handed
        assert {k: v for k, v in w1.not_handed.items() if k != "afterwards/"} == w0.not_handed
        assert w1.left_unread == dict(folder="afterwards/", files=1)
        assert "left unread" in w1.not_handed["afterwards/"] and "1 file" in w1.not_handed["afterwards/"]
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def test_p0_the_same_file_at_the_top_or_in_any_other_folder_still_stops_the_feed(folder, to_ns):
    import shutil
    from root import checks
    part = _real_after()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    for rel in (part.name, f"other/{part.name}", f"afterwards/deeper/{part.name}", f"other/afterwards/{part.name}",
                "later/calc-made-later-20231002-part000.parquet"):
        copy = _tree_with(folder, Path(__import__("tempfile").mkdtemp(dir=SCRATCH)), {})
        try:
            dest = copy / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(part, dest)
            if rel.startswith("afterwards/deeper"):
                # inside the top `afterwards/` nothing is read, at any depth: this one is left unread, not refused
                assert fr.layer_files(copy, DAY)
                continue
            with pytest.raises(checks.CheckFailed):
                fr.layer_files(copy, DAY)
        finally:
            shutil.rmtree(copy, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ C2: the test trade day
def _refused_by_its_date(call, tmp_path, monkeypatch):
    """No file of that trade day is needed: every path named is absent, and what would load, read or make one is replaced by
    a function that fails the check if it is reached."""
    from tools.decider import row_feed as rf

    def reached(*a, **k):
        raise AssertionError("reached past the refusal of the trade day")
    for where, name in ((fr, "load_engine"), (fr, "count_rows"), (fr, "end_of_first"), (fr, "Walk"), (fr, "Feeder"),
                        (fr, "read_go_for"), (rf, "RowFeed"), (rf, "instrument_id_of")):
        monkeypatch.setattr(where, name, reached)
    before = sorted(tmp_path.iterdir())
    with pytest.raises(SystemExit) as e:
        call()
    assert "2023-10-18" in str(e.value) and "refused" in str(e.value)
    assert sorted(tmp_path.iterdir()) == before


@pytest.mark.parametrize("day", ["2023-10-18", "20231018"])
@pytest.mark.parametrize("with_go", [False, True])
def test_c2_the_feeder_command_refuses_the_test_trade_day(day, with_go, tmp_path, monkeypatch):
    go = ["--go", str(_go(tmp_path, trade_day="2023-10-18"))] if with_go else []
    argv = ["--rows", str(tmp_path / "rows"), "--platform", str(tmp_path / "platform"), "--trade-day", day,
            "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--out", str(tmp_path / "out"), "--first", "1", *go]
    _refused_by_its_date(lambda: fr.main(argv), tmp_path, monkeypatch)


@pytest.mark.parametrize("day", ["2023-10-18", "20231018"])
def test_c2_lay_cl_signals_refuses_the_test_trade_day(day, tmp_path, monkeypatch):
    from tools.decider import lay_cl_signals as lay
    argv = ["--rows", str(tmp_path / "rows"), "--platform", str(tmp_path / "platform"), "--journal", str(tmp_path / "j"),
            "--out", str(tmp_path / "out"), "--trade-day", day, "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--first", "1"]
    _refused_by_its_date(lambda: lay.main(argv), tmp_path, monkeypatch)
    when = dt.datetime.strptime(day.replace("-", ""), "%Y%m%d").date()
    _refused_by_its_date(lambda: lay.lay(tmp_path / "rows", tmp_path / "platform", when, FROM_NS, TO_NS, tmp_path / "j",
                                         tmp_path / "out"), tmp_path, monkeypatch)


@pytest.mark.parametrize("day", ["2023-10-18", "20231018"])
def test_c2_rules_say_refuses_the_test_trade_day(day, tmp_path, monkeypatch):
    from tools.decider import rules_say
    argv = [day, "--rows", str(tmp_path / "rows"), "--platform", str(tmp_path / "platform"), "--out", str(tmp_path / "out")]
    _refused_by_its_date(lambda: rules_say.main(argv), tmp_path, monkeypatch)
    when = dt.datetime.strptime(day.replace("-", ""), "%Y%m%d").date()
    _refused_by_its_date(lambda: rules_say.write_table(tmp_path / "rows", when, tmp_path / "platform", 150611, tmp_path / "out"),
                         tmp_path, monkeypatch)
    _refused_by_its_date(lambda: rules_say.RulesSay(when, tmp_path / "platform"), tmp_path, monkeypatch)


@pytest.mark.parametrize("value", [dt.datetime(2023, 10, 18), dt.datetime(2023, 10, 18, 17, 0), "2023-10-18", "20231018",
                                   None, "", "not a date", "18/10/2023", "2023-10-18 00:00", 20231018, b"2023-10-18"])
def test_c2_anything_that_is_the_test_day_or_cannot_be_read_as_a_date_is_refused(value):
    with pytest.raises(SystemExit, match="refused"):
        fr.refuse_the_test_day(value)


@pytest.mark.parametrize("value", [dt.date(2023, 10, 2), dt.datetime(2023, 10, 17, 23, 59), "2023-10-03", "20231017"])
def test_c2_the_other_trade_days_pass_in_every_form(value):
    assert fr.refuse_the_test_day(value) is None


@pytest.mark.parametrize("when", [dt.datetime(2023, 10, 18), "2023-10-18", "20231018"])
def test_c2_a_direct_call_with_the_day_as_a_datetime_or_as_text_is_refused(when, tmp_path, monkeypatch):
    from tools.decider import lay_cl_signals as lay, rules_say
    _refused_by_its_date(lambda: lay.lay(tmp_path / "rows", tmp_path / "platform", when, FROM_NS, TO_NS, tmp_path / "j",
                                         tmp_path / "out"), tmp_path, monkeypatch)
    _refused_by_its_date(lambda: rules_say.write_table(tmp_path / "rows", when, tmp_path / "platform", 150611, tmp_path / "out"),
                         tmp_path, monkeypatch)
    _refused_by_its_date(lambda: rules_say.RulesSay(when, tmp_path / "platform"), tmp_path, monkeypatch)
