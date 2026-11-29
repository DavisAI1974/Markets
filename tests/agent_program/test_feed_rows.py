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
