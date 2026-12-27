"""THE COUNT OF WHAT THE FEED HANDS, beside the count the stored files' own key columns give.

`python3 -m tools.decider.feed_counts --rows <daily files> --trade-day .. --from-ns .. --to-ns .. --out <file>
[--only-layers ..] [--asked-layers ..]` walks the feed ALONE (`feed_rows.Walk`, from the trade day's first row) over the span
and writes, for each handed layer, the rows handed and the rows with no time, beside the same two counts read with pyarrow
from the files: the gate's rows up to the span's last tick (`rows`); the rows whose key is the position of such a tick (a
per-tick layer); the rows known at the last tick by their placing columns (a layer of facts). It makes no trade, asks no
decider and sends no order. The exit code is not zero when a layer's two counts differ.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import resource
import sys
import time
from pathlib import Path

from root import tape
from tools.decider import feed_rows as fr
from tools.kgraph import known_at as ka

NOT_TOUCHED = dt.date(2023, 10, 16)


def refuse(trade_day: str) -> dt.date:
    """Trade day 2023-10-18 (the test) and 2023-10-16 (not touched) are refused before anything is read."""
    fr.refuse_the_test_day(trade_day)
    day = dt.date.fromisoformat(trade_day.strip())
    if day == NOT_TOUCHED:
        raise SystemExit(f"refused: trade day {NOT_TOUCHED.isoformat()} is not touched: nothing is read for it")
    return day


def _gate_positions(folder, day, last_position):
    """The positions of the trade day's rows the gate's two tests pass, up to the last tick, read by pyarrow."""
    import numpy as np
    import pyarrow.parquet as pq
    out = []
    for path in tape.stored_row_files(folder, day):
        t = pq.read_table(path, columns=[fr.POSITION, fr.EXCHANGE])
        for p, x in zip(t.column(0).to_pylist(), t.column(1).to_pylist()):
            if p <= last_position and tape.calculation_eligible(x) and tape.label(x)[1] == day:
                out.append(p)
    return np.array(out, dtype=np.int64)


def _tick_layer(paths, key, positions, last_position):
    """(rows at a gate tick, rows with an empty key, rows at or before the last tick whose key is no gate tick)"""
    import numpy as np
    import pyarrow.parquet as pq
    at_ticks = empty = other = 0
    for path in paths:
        for batch in pq.ParquetFile(path).iter_batches(columns=[key]):
            col = batch.column(0)
            empty += col.null_count
            keys = col.filter(col.is_valid()).to_numpy(zero_copy_only=False).astype(np.int64)
            hit = np.isin(keys, positions)
            at_ticks += int(hit.sum())
            other += int(((keys <= last_position) & ~hit).sum())
    return at_ticks, empty, other


def _fact_layer(paths, entry, last_received, last_position):
    """(rows known at the last tick, rows with no time or place), from the placing columns alone."""
    import pyarrow.parquet as pq
    tcols, later, pcols = ka.placing_columns(entry)
    known = empty = 0
    for path in paths:
        for row in pq.read_table(path, columns=list(dict.fromkeys([*tcols, *later, *pcols]))).to_pylist():
            places = [row[c] for c in pcols]
            p = None if not places or any(x is None or x != x for x in places) else int(max(places))
            if (tcols and any(row[c] is None for c in tcols)) or (not tcols and p is None):
                empty += 1
                continue
            if not tcols:
                known += p <= last_position
                continue
            when = max([row[c] for c in tcols] + [row[c] for c in later if row[c] is not None])
            if entry["kind"] in ("known", "moment") or (not entry["strict"] and entry["pos"]):
                known += (when, -1 if p is None else p) <= (last_received, last_position)
            elif entry["strict"]:
                known += when < last_received
            else:
                known += when <= last_received
    return known, empty


def count(rows_folder, day, from_ns, to_ns, **walk_options) -> dict:
    began = time.monotonic()
    walk = fr.Walk(rows_folder, day, from_ns, to_ns, warm_ns=None, **walk_options)
    handed: dict = {}
    ticks, last = 0, None
    try:
        for tick in walk:
            ticks += 1
            last = tick
            for layer, rows in tick.per_tick.items():
                handed[layer] = handed.get(layer, 0) + len(rows)
            for layer, _ in tick.facts:
                handed[layer] = handed.get(layer, 0) + 1
    finally:
        walk.close()
    walk_seconds = time.monotonic() - began
    walk_peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    handed["rows"] = ticks
    empty_handed = {}                                       # what the walk itself names as rows with no time
    for name, why in walk.not_handed.items():
        m = re.fullmatch(r"no time on the row: (\d+) rows", why)
        if m:
            empty_handed[name.removesuffix(" (rows)")] = int(m.group(1))

    files = fr.layer_files(Path(rows_folder), day)
    positions = _gate_positions(rows_folder, day, last.position)
    layers = {}
    for layer in walk.handed:
        more = {}
        if layer == "rows":
            kind, in_files, empty = "rows", len(positions), 0
        else:
            entry, paths = ka.placing_entry(layer), files[layer][1]
            kind = entry["kind"]
            if kind == "tick":
                in_files, empty, other = _tick_layer(paths, entry["pos"], positions, last.position)
                more = dict(rows_up_to_the_last_tick_at_no_gate_tick=other)
            else:
                in_files, empty = _fact_layer(paths, entry, last.received_ns, last.position)
        got, got_empty = handed.get(layer, 0), empty_handed.get(layer, 0)
        layers[layer] = dict(kind=kind, rows_handed=got, rows_in_the_files=int(in_files), rows_with_no_time_named=got_empty,
                             rows_with_no_time_in_the_files=int(empty), equal=got == in_files and got_empty == empty, **more)
    return dict(trade_day=day.isoformat(), from_ns=from_ns, to_ns=to_ns, ticks=ticks, rows_in_stretch=walk.rows_in_stretch,
                warm_ticks=walk.warm_ticks, last_tick=dict(position=last.position, received_ns=last.received_ns),
                walk_seconds=round(walk_seconds, 3), walk_peak_mb=walk_peak_mb,
                seconds=round(time.monotonic() - began, 3),
                peak_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
                layers=layers, layers_that_differ=[x for x, v in layers.items() if not v["equal"]],
                not_handed=walk.not_handed, read_whole=walk.read_whole)


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog="python3 -m tools.decider.feed_counts", description=__doc__.splitlines()[0])
    a.add_argument("--rows", required=True)
    a.add_argument("--trade-day", required=True)
    a.add_argument("--from-ns", type=int, required=True)
    a.add_argument("--to-ns", type=int, required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--only-layers", nargs="+")
    a.add_argument("--asked-layers", nargs="+", default=[])
    args = a.parse_args(argv)
    day = refuse(args.trade_day)
    result = count(args.rows, day, args.from_ns, args.to_ns, only_layers=args.only_layers, asked_layers=args.asked_layers)
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    differ = result["layers_that_differ"]
    print(f"ticks {result['ticks']}; layers {len(result['layers'])}; layers whose counts differ {len(differ)}; "
          f"walk {result['walk_seconds']} s, {result['walk_peak_mb']} MB; with the count {result['seconds']} s, {result['peak_mb']} MB")
    for layer in differ:
        print(layer, json.dumps(result["layers"][layer]))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
