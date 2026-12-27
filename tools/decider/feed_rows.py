"""The feeder of the 30 minute test (tickets 40, 41, 05): the trade day's STORED ROWS handed one tick at a time.

F1, the walk. For a rows folder, a trade day and a stretch (received nanoseconds, from up to but not including to) it yields
every tick of the stretch in tape order, through the gate `root.tape.rows_for_calculations` with all the columns of the stored
rows (408), and beside each tick:
  * the row of every per-tick column file at that tick (known_at kind `tick`), joined on the tape position;
  * every layer of facts the known-at table places at a tick (kinds `known`, `moment`, `end`), each row ONCE, at the first tick
    it is known at: `known` and `moment` by (time, position) at or before the tick's (received time, position); `end` by its
    named end time (the later of two names when the entry names two), strictly before the tick's received nanosecond where
    the entry says `strict`, otherwise at or before (with the position breaking a tie when the entry has one).
Every column the table keeps `afterwards` or `out` is NEVER yielded (tools.kgraph.known_at.split decides, column by column).
A stored layer that is not a row file, or that the table does not place, is NAMED in `not_handed` with the reason.
Nothing of a row's text is cut to a length. The walk counts the rows of the stretch before the first one is yielded.

The gate reads a whole stored part at a time (262,144 rows of 408 columns); the walk therefore first writes the rows of the
stretch (and of a warm-up before it, when one is asked for) into a scratch folder OUTSIDE git and puts the gate on that: the
rows are the stored rows, unchanged, the gate's own tape-order and trade-day tests run on them.

THE WALK READS FORWARD IN PIECES, so that its memory does not grow with the span: the copy of the rows is written in parts of at
most `part_rows` rows (the gate holds one part at a time); the per-tick layers are read a window of `window_ticks` ticks at a
time, and a layer of facts whose file is in the order of its placing key a batch of `batch_rows` rows at a time, each stored file
read forward once by batches. A layer whose file is not in the order of its key is read whole, as before, and is named in
`read_whole`. `Walk(..., whole=True)` is the walk as it was (everything read before the first tick), kept for the proof.
The layers of ONLY_WHEN_ASKED are opened and handed only when the run names them.
"""

from __future__ import annotations

import array
import datetime as dt
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from root import checks, tape
from tools.kgraph import known_at as ka

POSITION, RECEIVED, EXCHANGE, EVENT = "position_on_tape", "received_time_ns", "exchange_time_ns", "exchange_event"
_NAME = re.compile(r"^(?P<layer>.*?)-(?P<day>\d{8})(?:-part\d+)?$")
# the layers of the stacks: handed only to a run that asks for them, so a run that does not is what it was without them
ONLY_WHEN_ASKED = ("stack-lines", "stack-calls", "stack-closes")
NOT_ASKED = "not asked for by this run"
PART_ROWS = 20_000          # rows of one part of the walk's own copy of the rows (what the gate holds at once)
WINDOW_TICKS = 2_000        # ticks whose per-tick layer rows are held as Python rows at once
BATCH_ROWS = 20_000         # rows of one batch read forward from a stored layer file


def classify(name: str):
    """(kind, layer) of one stored file named by its path inside the branch. kind: rows, parquet, jsonl, picture, document."""
    folder, _, base = name.rpartition("/")
    if base.endswith(".png"):
        return "picture", f"pictures:{folder or '.'}"
    if base.endswith(".jsonl.gz"):
        m = _NAME.match(base[: -len(".jsonl.gz")])
        return "jsonl", m.group("layer") if m else base
    if base.endswith(".parquet"):
        m = _NAME.match(base[: -len(".parquet")])
        layer = m.group("layer") if m else base[: -len(".parquet")]
        return ("rows" if layer == "rows" else "parquet"), layer
    return "document", "documents"


AFTERWARDS = "afterwards"


def unread_afterwards(folder: Path) -> dict | None:
    """The subfolder `afterwards/` at the TOP of a trade day's folder of daily files (Greg, 2026-11-30: "afterwards subfolder"),
    where what is known only afterwards is kept. The feed never opens it. Returns {folder, files} (files counted by name only,
    nothing opened), or None when there is no such folder."""
    top = Path(folder) / AFTERWARDS
    if not top.is_dir():
        return None
    return dict(folder=f"{AFTERWARDS}/", files=sum(1 for p in top.rglob("*") if p.is_file()))


def layer_files(folder: Path, trade_day: dt.date) -> dict:
    """{layer: (kind, [paths in part order])} for every stored file of the trade day under `folder`. THE WALL: a file known only
    afterwards is REFUSED, never skipped and never taken, ANYWHERE BUT the subfolder `afterwards/` at the top of the folder (that
    one is never opened and the walk's receipt says it was left unread): any file whose name begins `after-ticks-` (what `root/research_after.py`
    writes) and any parquet file, wherever under the folder it lies, that has a column whose name begins `after.`."""
    tag = f"{trade_day:%Y%m%d}"
    out: dict = {}
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        rel = path.relative_to(folder).as_posix()
        if rel.split("/")[0] == AFTERWARDS:
            continue                    # the subfolder `afterwards/` at the top of the folder is never opened (see unread_afterwards)
        checks.need(not path.name.startswith("after-ticks-"),
                    f"{rel}: a file known only afterwards (its name begins `after-ticks-`) is in the trade day's folder: refused")
        if path.name.endswith(".parquet"):
            late = [n for n in _names(path) if n.startswith("after.")]
            checks.need(not late, f"{rel}: a file known only afterwards (it has the column `{late[0] if late else ''}`) is in the "
                        "trade day's folder: refused")
        if "_stretch" in rel.split("/")[0]:
            continue
        if tag not in path.name and path.name not in ("FILES.md",):
            continue
        kind, layer = classify(rel)
        out.setdefault(layer, (kind, []))[1].append(path)
    return out


def _names(path):
    import pyarrow.parquet as pq
    return pq.ParquetFile(path).schema_arrow.names


def _write_parts(path, idx, dest, part_rows):
    """The rows `idx` (rising) of one stored rows file into files of at most `part_rows` rows whose names sort in the rows'
    order; the stored file is read forward once by batches, never whole."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    want, at, k = np.asarray(idx, dtype=np.int64), 0, 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=part_rows):
        a, z = np.searchsorted(want, [at, at + batch.num_rows])
        if z > a:
            pq.write_table(pa.Table.from_batches([batch.take(pa.array(want[a:z] - at))]), dest / f"{path.stem}-{k:06d}.parquet")
            k += 1
        at += batch.num_rows


def _stretch_rows(rows_folder, trade_day, lo_ns, hi_ns, warm_ns, dest, part_rows=None):
    """Write the stored rows with lo - warm <= received < hi into `dest`, whole rows, nothing changed: one file for each stored
    file, under its name, or with `part_rows` in parts of at most that many rows.
    A warm-up starts on the first tick of an exchange event so a rule's state of the event is whole."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    wrote = 0
    for path in tape.stored_row_files(rows_folder, trade_day):
        keys = pq.read_table(path, columns=[POSITION, RECEIVED, EVENT, EXCHANGE])
        rec = keys.column(RECEIVED)
        if warm_ns is None:        # from the trade day's first row: the rows the gate passes for this trade day, up to `hi`
            idx = [i for i, (r, x) in enumerate(zip(rec.to_pylist(), keys.column(EXCHANGE).to_pylist()))
                   if r < hi_ns and tape.calculation_eligible(x) and tape.label(x)[1] == trade_day]
        else:
            mask = pc.and_(pc.greater_equal(rec, lo_ns - warm_ns), pc.less(rec, hi_ns))
            idx = [i for i, v in enumerate(mask.to_pylist()) if v]
        if not idx:
            continue
        if warm_ns:
            pos, ev, rc = (keys.column(c).to_pylist() for c in (POSITION, EVENT, RECEIVED))
            while idx and rc[idx[0]] < lo_ns and ev[idx[0]] != pos[idx[0]]:
                idx.pop(0)
        if part_rows is None:
            table = pq.read_table(path).take(pa.array(idx))
            pq.write_table(table, Path(dest) / path.name)
            del table
        else:
            _write_parts(path, idx, Path(dest), part_rows)
        wrote += len(idx)
    if not wrote:
        raise ValueError(f"no stored row of {trade_day} has a received time before {hi_ns} in the warm-up and stretch")


def _place(layer, row, tcols, later, pcols):
    """The placing key of one fact row as `Walk._fact_rows` makes it, or None for a row with no such time (or place)."""
    times = [row[c] for c in tcols]
    places = [None if row[c] is None or row[c] != row[c] else row[c] for c in pcols]      # not a number: an empty cell
    if any(t is None for t in times) or (not tcols and any(x is None for x in places)):
        return None
    p = None if not places or any(x is None for x in places) else max(places)
    if p is not None:
        if p != int(p):
            raise ValueError(f"{layer}: a place that is not a whole number: {p}")
        p = int(p)
    if not tcols:
        return (p, p)
    return (max(times + [row[c] for c in later if row[c] is not None]), -1 if p is None else p)


class _Forward:
    """One per-tick layer, its stored files in part order, each opened once and read forward once by batches. The keys rise
    (checked before this is made); a row with an empty key is at no tick."""

    def __init__(self, spec, batch_rows):
        import pyarrow.parquet as pq
        self.key, self.columns = spec["key"], spec["columns"]
        self._batches = (b for path in spec["paths"]
                         for b in pq.ParquetFile(path).iter_batches(batch_size=batch_rows, columns=self.columns))
        self._held = None                               # (batch, its keys) not yet passed

    def window(self, lo, hi):
        """{key: [rows]} of every row with lo <= key <= hi; called with rising windows."""
        import numpy as np
        got: dict = {}
        while True:
            if self._held is None:
                batch = next(self._batches, None)
                if batch is None:
                    return got
                batch = batch.select(self.columns)
                if batch.column(self.key).null_count:
                    batch = batch.filter(batch.column(self.key).is_valid())
                self._held = batch, batch.column(self.key).to_numpy(zero_copy_only=False)
            batch, keys = self._held
            a, z = int(np.searchsorted(keys, lo, "left")), int(np.searchsorted(keys, hi, "right"))
            if z > a:
                for row in batch.slice(a, z - a).to_pylist():
                    got.setdefault(row[self.key], []).append(row)
            if z < len(keys):
                self._held = batch.slice(z), keys[z:]
                return got
            self._held = None


@dataclass
class Tick:
    position: int
    received_ns: int
    exchange_ns: int
    in_stretch: bool                       # False for a warm-up tick before the stretch
    row: dict                              # all the columns of the stored row
    per_tick: dict = field(default_factory=dict)    # {layer: [row dicts at this position]} (tick kind, kept-back columns out)
    facts: list = field(default_factory=list)       # [(layer, row dict)] first known at this tick
    carried_in: dict = field(default_factory=dict)  # first tick of the STRETCH only: {"span": [from, to], "rows": {layer: n}}


class Walk:
    """Built once, counted at once; iterate it for the ticks. `rows_in_stretch` is the count of rows of the stretch as the
    gate gives them; `warm_ticks` the rows before it; `not_handed` {layer: reason}; `handed` the layers that are yielded;
    `kept_back` {layer: {kind: [columns]}} the columns the table keeps afterwards or out (never yielded)."""

    def __init__(self, rows_folder, trade_day: dt.date, from_ns: int, to_ns: int, *, warm_ns=0, scratch=None, whole=False,
                 only_layers=None, asked_layers=(), part_rows=PART_ROWS, window_ticks=WINDOW_TICKS, batch_rows=BATCH_ROWS):
        self.rows_folder, self.trade_day, self.from_ns, self.to_ns = Path(rows_folder), trade_day, from_ns, to_ns
        for name, n in (("part_rows", part_rows), ("window_ticks", window_ticks), ("batch_rows", batch_rows)):
            if type(n) is not int or n < 1:
                raise ValueError(f"{name} is a whole number from 1, not {n!r}")
        self.whole, self.window_ticks, self.batch_rows = whole, window_ticks, batch_rows
        self.only_layers = None if only_layers is None else tuple(only_layers)
        self.asked_layers = tuple(asked_layers)
        other = [x for x in self.asked_layers if x not in ONLY_WHEN_ASKED]
        if other:
            raise ValueError(f"asked_layers names layers that are not handed only when asked for: {other}")
        self.read_whole: dict = {}              # {layer: why it is read whole} (filled when the walk is first stepped)
        self._tmp = tempfile.mkdtemp(prefix="stretch-", dir=scratch)
        _stretch_rows(self.rows_folder, trade_day, from_ns, to_ns, warm_ns, self._tmp, None if whole else part_rows)
        first = tape.stored_row_files(self._tmp, trade_day)[0]
        self.columns = [c for c in _names(first)]
        gate = tape.rows_for_calculations(self._tmp, trade_day, [RECEIVED])
        if whole:
            self._order = [(p, r) for p, (r,) in gate]
        else:                                   # (position, received) of every tick, two numbers each
            import numpy as np
            flat = array.array("q")
            for p, (r,) in gate:
                flat.extend((p, r))
            self._order = np.frombuffer(flat, dtype=np.int64).reshape(-1, 2)
        self.rows_in_stretch = int(sum(1 for _, r in self._order if from_ns <= r < to_ns))
        self.warm_ticks = len(self._order) - self.rows_in_stretch
        self.carried_in: dict = {}
        self.documents = []
        self.not_handed_columns: dict = {}      # {layer: [(column, kind)]} in-packet columns of another kind than the placing one
        self.row_kinds: dict = {}
        try:
            self._plan()
        except BaseException:
            self.close()
            raise

    def close(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    # ------------------------------------------------------------------ what each stored layer is
    def _plan(self):
        self.not_handed, self.kept_back, self.handed = {}, {}, ["rows"]
        self.left_unread = unread_afterwards(self.rows_folder)
        if self.left_unread:
            n = self.left_unread["files"]
            self.not_handed[f"{AFTERWARDS}/"] = (f"the subfolder `{AFTERWARDS}/` of the daily files holds {n} file{'s' if n != 1 else ''} "
                                                 "known only afterwards: left unread, never opened")
        self._tick, self._fact = {}, {}
        by_kind = ka.split("rows", self.columns)             # the rows file goes through the table like every other layer
        self.row_kinds = {c: k for k, cols in by_kind.items() for c in cols}
        self.kept_back["rows"] = {k: by_kind[k] for k in ("afterwards", "out") if by_kind[k]}
        self._row_columns = [c for c in self.columns if self.row_kinds[c] in ka.IN_PACKET]
        self.not_handed_columns["rows"] = [(c, k) for c, k in self.row_kinds.items() if k in ka.IN_PACKET and k != "tick"]
        files = layer_files(self.rows_folder, self.trade_day)
        unknown = [x for x in (*(self.only_layers or ()), *self.asked_layers) if x not in files]
        if unknown:
            raise ValueError(f"layers asked for that are not stored beside the rows: {unknown}")
        for layer, (kind, paths) in sorted(files.items()):
            if layer == "rows":
                continue
            if kind == "document":
                self.documents = [p.name for p in paths]             # names only
            if layer in ONLY_WHEN_ASKED:
                wanted = layer in self.asked_layers or layer in (self.only_layers or ())
            else:
                wanted = self.only_layers is None or layer in self.only_layers
            if not wanted:
                self.not_handed[layer] = NOT_ASKED
                continue
            if kind == "document":
                self.not_handed[layer] = "receipts, counts, logs and the file list: documents, not rows"
                continue
            if kind == "picture":
                self.not_handed[layer] = f"{len(paths)} pictures: not row files"
                continue
            if kind == "jsonl":
                self.not_handed[layer] = "a gzipped lines file, not a parquet row file"
                continue
            try:
                names = _names(paths[0])
                by_kind = ka.split(layer, names)
                entry = ka.placing_entry(layer)
            except ka.KnownAtError as e:
                self.not_handed[layer] = f"the known-at table does not place it: {e}"
                continue
            self.kept_back[layer] = {k: by_kind[k] for k in ("afterwards", "out") if by_kind[k]}
            if entry is None:
                self.not_handed[layer] = "every column is kept afterwards or out by the known-at table"
                continue
            use = by_kind[entry["kind"]]
            self.not_handed_columns[layer] = [(c, k) for k in ka.IN_PACKET if k != entry["kind"] for c in by_kind[k]]
            if entry["kind"] == "tick":
                key = entry["pos"]
                self._tick[layer] = dict(paths=paths, key=key, columns=list(dict.fromkeys([key, *use])))
            else:
                self._fact[layer] = dict(layer=layer, paths=paths, entry=entry, columns=list(use))
            self.handed.append(layer)

    # ------------------------------------------------------------------ reading the layers
    def _per_tick_rows(self, spec, lo, hi):
        import pyarrow.compute as pc
        import pyarrow.parquet as pq
        got: dict = {}
        for path in spec["paths"]:
            keys = pq.read_table(path, columns=[spec["key"]]).column(0)
            mask = pc.and_(pc.greater_equal(keys, lo), pc.less_equal(keys, hi))
            if not pc.any(mask).as_py():
                continue
            for row in pq.read_table(path, columns=spec["columns"]).filter(mask).to_pylist():
                got.setdefault(row[spec["key"]], []).append(row)
        return got

    def _fact_rows(self, spec):
        """The rows of a fact layer that can be known by the last tick, with their placing key, in key order."""
        import pyarrow.parquet as pq
        entry = spec["entry"]
        tcols, later, pcols = ka.placing_columns(entry)
        out, empty = [], 0
        for path in spec["paths"]:
            need = list(dict.fromkeys([*tcols, *later, *pcols, *spec["columns"]]))
            for row in pq.read_table(path, columns=need).to_pylist():
                times = [row[c] for c in tcols]
                places = [row[c] for c in pcols]
                places = [None if x is None or x != x else x for x in places]       # not a number: the empty cell it stands for
                if any(t is None for t in times) or (not tcols and any(x is None for x in places)):
                    empty += 1        # a row with no such time (or place) is never placed: counted and named, not silently skipped
                    continue
                p = None if not places or any(x is None for x in places) else max(places)
                if p is not None:
                    if p != int(p):
                        raise ValueError(f"{spec['layer']}: a place that is not a whole number: {p}")
                    p = int(p)
                if not tcols:         # placed by its places on the tape alone: known at the tick of its later place
                    out.append(((p, p), row, {c: row[c] for c in spec["columns"]}))
                    continue
                when = max(times + [row[c] for c in later if row[c] is not None])
                out.append(((when, -1 if p is None else p), row, {c: row[c] for c in spec["columns"]}))
        out.sort(key=lambda x: x[0])
        if empty:
            self.not_handed[f"{spec['layer']} (rows)"] = f"no time on the row: {empty} rows"
        return out

    def _known(self, entry, key, received, position):
        when, p = key
        if not entry["time"]:
            return p <= position          # the received time never goes back along the tape: the place alone says it
        if entry["kind"] in ("known", "moment"):
            return key <= (received, position)
        if entry["strict"]:
            return when < received
        if entry["pos"]:
            return key <= (received, position)
        return when <= received

    # ------------------------------------------------------------------ reading the layers forward
    def _key_order(self, spec):
        """None when a per-tick layer's stored files, in part order, are in the order of its key; otherwise the reason it is
        read whole. The key column alone is read, a batch at a time."""
        import pyarrow.parquet as pq
        last = None
        for path in spec["paths"]:
            for batch in pq.ParquetFile(path).iter_batches(batch_size=self.batch_rows, columns=[spec["key"]]):
                col = batch.column(0)
                if col.null_count:
                    col = col.filter(col.is_valid())
                keys = col.to_numpy(zero_copy_only=False)
                if not len(keys):
                    continue
                if (last is not None and keys[0] < last) or (keys[1:] < keys[:-1]).any():
                    return f"not in the order of `{spec['key']}`"
                last = keys[-1]
        return None

    def _fact_forward(self, spec):
        """(key, row handed) of a fact layer in key order, read a batch at a time where the file is in that order: the key
        columns are read through first (the order checked, the rows with no time counted and named)."""
        import pyarrow.parquet as pq
        layer = spec["layer"]
        tcols, later, pcols = ka.placing_columns(spec["entry"])
        keys = list(dict.fromkeys([*tcols, *later, *pcols]))
        need = list(dict.fromkeys([*keys, *spec["columns"]]))

        def rows(columns):
            for path in spec["paths"]:
                for batch in pq.ParquetFile(path).iter_batches(batch_size=self.batch_rows, columns=columns):
                    yield from batch.select(columns).to_pylist()

        empty, last = 0, None
        for row in rows(keys):
            key = _place(layer, row, tcols, later, pcols)
            if key is None:
                empty += 1
                continue
            if last is not None and key < last:
                self.read_whole[layer] = "not in the order of its placing key"
                return ((k, handed) for k, _, handed in self._fact_rows(spec))
            last = key
        if empty:
            self.not_handed[f"{layer} (rows)"] = f"no time on the row: {empty} rows"

        def forward():
            for row in rows(need):
                key = _place(layer, row, tcols, later, pcols)
                if key is not None:
                    yield key, {c: row[c] for c in spec["columns"]}

        return forward()

    # ------------------------------------------------------------------ the walk
    def __iter__(self):
        return self._iter_whole() if self.whole else self._iter_forward()

    def _iter_forward(self):
        order, width = self._order, self.window_ticks
        lo, hi = int(order[0, 0]), int(order[-1, 0])
        readers, held = {}, {}                      # per-tick layers read forward; those read whole
        for layer, spec in self._tick.items():
            why = self._key_order(spec)
            if why is None:
                readers[layer] = _Forward(spec, self.batch_rows)
            else:
                self.read_whole[layer] = why
                held[layer] = self._per_tick_rows(spec, lo, hi)
        streams = {layer: self._fact_forward(spec) for layer, spec in self._fact.items()}
        ahead = {layer: next(items, None) for layer, items in streams.items()}
        before: dict = {}           # fact rows handed at the ticks before the stretch (the warm-up)
        before_span = None
        first_received = None
        per: dict = {}
        stream = tape.rows_for_calculations(self._tmp, self.trade_day, self.columns)
        for n, (position, values) in enumerate(stream):
            if not n % width:                       # the next window of ticks: the per-tick rows up to its last tick
                first, last = int(order[n, 0]), int(order[min(n + width, len(order)) - 1, 0])
                per = {layer: readers[layer].window(first, last) if layer in readers else held[layer] for layer in self._tick}
            row = {c: v for c, v in zip(self.columns, values) if self.row_kinds[c] in ka.IN_PACKET}
            received = row[RECEIVED]
            tick = Tick(position, received, row[EXCHANGE], self.from_ns <= received < self.to_ns, row)
            for layer, by_pos in per.items():
                if position in by_pos:
                    tick.per_tick[layer] = by_pos[position]
            for layer, items in streams.items():
                entry = self._fact[layer]["entry"]
                item = ahead[layer]
                while item is not None and self._known(entry, item[0], received, position):
                    tick.facts.append((layer, item[1]))
                    item = next(items, None)
                ahead[layer] = item
            handed_now = {}
            for layer, _ in tick.facts:
                handed_now[layer] = handed_now.get(layer, 0) + 1
            if not tick.in_stretch:
                for layer, k in handed_now.items():
                    before[layer] = before.get(layer, 0) + k
                if first_received is None:
                    first_received = received
                before_span = [first_received, received]
            elif not self.carried_in:
                if not before:                       # no warm-up: what the first tick of the stretch itself carries
                    before, before_span = handed_now, [received, received]
                tick.carried_in = dict(span=before_span, rows=dict(before))
                self.carried_in = tick.carried_in
            yield tick

    def _iter_whole(self):
        ticks = [(p, r) for p, r in self._order]
        lo, hi = ticks[0][0], ticks[-1][0]
        per = {layer: self._per_tick_rows(spec, lo, hi) for layer, spec in self._tick.items()}
        facts = {layer: self._fact_rows(spec) for layer, spec in self._fact.items()}
        at = {layer: 0 for layer in facts}
        before: dict = {}           # fact rows handed at the ticks before the stretch (the warm-up)
        before_span = None
        first_received = None
        stream = tape.rows_for_calculations(self._tmp, self.trade_day, self.columns)
        for n, (position, values) in enumerate(stream):
            row = {c: v for c, v in zip(self.columns, values) if self.row_kinds[c] in ka.IN_PACKET}
            received = row[RECEIVED]
            tick = Tick(position, received, row[EXCHANGE], self.from_ns <= received < self.to_ns, row)
            for layer, by_pos in per.items():
                if position in by_pos:
                    tick.per_tick[layer] = by_pos[position]
            for layer, items in facts.items():
                entry = self._fact[layer]["entry"]
                i = at[layer]
                while i < len(items) and self._known(entry, items[i][0], received, position):
                    tick.facts.append((layer, items[i][2]))
                    i += 1
                at[layer] = i
            handed_now = {}
            for layer, _ in tick.facts:
                handed_now[layer] = handed_now.get(layer, 0) + 1
            if not tick.in_stretch:
                for layer, k in handed_now.items():
                    before[layer] = before.get(layer, 0) + k
                if first_received is None:
                    first_received = received
                before_span = [first_received, received]
            elif not self.carried_in:
                if not before:                       # no warm-up: what the first tick of the stretch itself carries
                    before, before_span = handed_now, [received, received]
                tick.carried_in = dict(span=before_span, rows=dict(before))
                self.carried_in = tick.carried_in
            yield tick


def walk(rows_folder, trade_day: dt.date, from_ns: int, to_ns: int, **kw) -> Walk:
    return Walk(rows_folder, trade_day, from_ns, to_ns, **kw)


# ====================================================================================================================
# F2: THE MESSAGE THE PLATFORM'S RULES TAKE, made from one stored row
#
# The rules are the platform's own code, called as it is (paper_platform.engine.Engine.tick(message), inputs.StrategyInputs.at,
# claude_rules.ClaudeRules.at, unsided_print_rules.UnsidedPrintRules.at, rulebook): nothing of a rule is written again here.
# The platform builds the message from the raw tape in paper_platform/feed.py MboTape.apply (:61-:134); this builds the same
# dict from the stored row. FIELD_TABLE says, field by field, where each value comes from.
# ====================================================================================================================
F_LAST_BIT = 128          # databento F_LAST: the end of an exchange event (the row's `ends_exchange_event`)

FIELD_TABLE = (
    # (message field, where it comes from, who reads it)
    ("raw.ts_recv", "received_time_ns", "inputs.at, engine.tick"),
    ("raw.ts_event", "exchange_time_ns", "inputs.at, engine._receive"),
    ("raw.action", "action", "inputs.at, claude_rules.at, engine.tick"),
    ("raw.price", "price", "inputs.at, claude_rules.at"),
    ("raw.side", "side", "inputs.at, engine.tick"),
    ("raw.size", "size", "inputs.at (Flow.add)"),
    ("raw.order_id", "order_number", "claude_rules.at, claude_rules.close"),
    ("raw.flags", "flags", "engine._receive (F_MAYBE_BAD_BOOK)"),
    ("raw.sequence", "sequence_number", "no rule reads it"),
    ("position_on_tape", "position_on_tape", "inputs.at"),
    ("event_start_position", "exchange_event", "inputs.at (t['event'])"),
    ("best_bid", "best_bid", "inputs.at"),
    ("best_ask", "best_ask", "inputs.at"),
    ("period", "row_label", "engine.tick, engine._receive"),
    ("trade_day", "trade_day", "no rule reads it"),
    ("in_session", "no stored column: every row the gate hands is a trade-day tick, so True", "engine.tick, inputs.at"),
    ("source_sha256", "raw_file_fingerprint", "inputs.at (reference), engine"),
    ("record_index", "no stored column (the row's index inside its raw file is not kept): None", "inputs.at (reference)"),
    ("cursor", "no stored column: the walk's own count of messages", "no rule reads it"),
    ("received_by_replay_ns", "no stored column (a replay clock): not set", "session only"),
    ("order_change.old", "derived: price = left_price, else touched_price; size = order_size_before; side = side; "
                         "entered_pos = first_entered_position; None when the order was not in the book (action A, "
                         "or order_size_before empty)", "claude_rules.at, claude_rules.close"),
    ("order_change.new", "derived: price = price on the message (touched_price when the order did not move); "
                         "size = order_size_after; side, entered_pos as old; None when the order left (order_size_after 0)",
     "claude_rules.at, claude_rules.close"),
    ("order_change.filled_in_event", "derived from earlier rows of the walk: the sum of the size of the fills (action F) "
                                    "of this order_number since the last row that ends an exchange event, before this tick",
     "claude_rules.at, claude_rules.close"),
    ("order_change.notes", "no stored column (the book's remarks): not set", "no rule reads it"),
    ("entered_levels", "NO STORED COLUMN: the order numbers resting at a best level this tick moved. The row has the move "
                       "(best_*_moved_to) and the count (best_*_orders), not the numbers; book-pictures hold orders only at "
                       "trades. Handed as {} and counted per tick: CL01 and CL02 (claude_rules.py:209-226) need it", "claude_rules.at"),
    ("weekly_book_boundary", "no stored column: not set", "session only"),
)


class MessageMaker:
    """One stored row (the dict of its 408 columns) to the message dict of the platform. Keeps the one thing a row cannot say
    alone: the size filled so far in the exchange event for each order (the platform's `filled_in_event`)."""

    def __init__(self):
        self.filled: dict = {}
        self.cursor = 0
        self.order_side: dict = {}          # order_number -> the side its A, M or C rows named (for the fill-side check)
        self.fill_side_checked = self.fill_side_disagreed = 0
        self.entered_levels_missing = 0

    def make(self, row: dict) -> dict:
        action, oid, flags = row["action"], row["order_number"], row["flags"]
        side = row["side"]
        before, after = row["order_size_before"], row["order_size_after"]
        entry = row["first_entered_position"]
        old = new = None
        if action != "A" and before is not None:
            price = row["left_price"] if row["left_price"] is not None else row["touched_price"]
            old = (price, before, side, entry)
            if action in ("C", "M", "F") and after:
                new = (row["price"] if action == "M" else price, after, side, entry)
            elif action not in ("C", "M", "F") and after is None:
                new = old
        if action == "A":
            new = (row["price"], after, side, entry)
        if row["what_happened"] == "not applied" and old and new is None:
            new = old
        if action in ("A", "M", "C"):
            self.order_side[oid] = side
        elif action == "F" and oid in self.order_side:
            self.fill_side_checked += 1
            self.fill_side_disagreed += self.order_side[oid] != side
        filled = self.filled.get(oid, 0)
        if action == "F":
            self.filled[oid] = filled + row["size"]
        if flags & F_LAST_BIT:
            self.filled = {}
        if row["best_bid_moved_to"] is not None or row["best_ask_moved_to"] is not None:
            self.entered_levels_missing += 1
        message = dict(
            cursor=self.cursor,
            source_sha256=row["raw_file_fingerprint"],
            record_index=None,
            raw=dict(ts_recv=row["received_time_ns"], ts_event=row["exchange_time_ns"], action=action, price=row["price"],
                     side=side, size=row["size"], order_id=oid, flags=flags, sequence=row["sequence_number"]),
            period=row["row_label"],
            trade_day=row["trade_day"],
            in_session=True,
            position_on_tape=row["position_on_tape"],
            event_start_position=row["exchange_event"],
            order_change=dict(old=old, new=new, filled_in_event=filled),
            entered_levels={},
            best_bid=row["best_bid"],
            best_ask=row["best_ask"],
        )
        self.cursor += 1
        return message


def load_engine(platform_dir):
    """The platform's own Engine class, imported by path from `platform_dir` (the folder that holds paper_platform/). The
    platform is used as it stands; nothing is written into it."""
    import sys
    path = str(Path(platform_dir).resolve())
    if not (Path(path) / "paper_platform" / "engine.py").exists():
        raise FileNotFoundError(f"{platform_dir} holds no paper_platform/engine.py")
    if path not in sys.path:
        sys.path.insert(0, path)
    from paper_platform.engine import Engine
    return Engine


# ====================================================================================================================
# F3: THE TICK RECORD, one line of a jsonl file for every tick
# ====================================================================================================================
import hashlib
import json
import subprocess
import time

EVENT_KEYS = ("kind", "rule", "action", "reason", "trade_id", "position", "received", "exchange", "reference", "bid", "ask",
              "side")        # the keys of the platform's journal "signal" row (events.jsonl; engine.event(), engine.py:47)
LINES = (("exhaustion", "exhaustion_20s"), ("dipole", "dipole_60s"))   # the two natural gas lines: inputs.py, stored columns
TOLERANCE = 1e-9

# The header of every output (summary.json["header"] and header.json): what this feeder's run differs in from a platform run.
HEADER = dict(
    rules=("CL01 and CL02 CANNOT ARM from stored rows: they arm on the cohort of orders at a best level a tick moved, and "
           "no stored column holds those order numbers (claude_rules.py:138 reads entered_levels; the feeder hands {} and "
           "counts the ticks where a best moved). A run of the feeder alone is a run of 30 rules, not 32. Nothing is "
           "invented for them."),
    in_session=("in_session is True on every message (the gate passes only trade-day rows), so the engine's trade-day end "
                "(engine.py: a message that is not in_session at or after the end of the trade day) can never fire here: "
                "an idea still open at the end is not closed by it."),
    record_index=("record_index is None (the row's index inside its raw file is not stored), so every reference is "
                  "[file sha256, None], not [sha256, index] as in a platform run's journal."),
    warm_up=("ticks marked warm_up are rows before the stretch that seat the rules' own state; they are in ticks.jsonl with "
             "what each rule said and are never counted as the stretch's."),
)
MAX_WARM_NS_WITHOUT_GO = 60_000_000_000


def question_bytes(tick: Tick) -> int:
    """The bytes of what the tick hands over: the row whole, the per-tick column rows, the fact rows. Nothing is cut."""
    return len(json.dumps(dict(row=tick.row, per_tick=tick.per_tick, facts=tick.facts), default=str,
                          separators=(",", ":")).encode())


def journal_event(e: dict) -> dict:
    """An engine event in the keys of the journal's signal row; whatever else the event carries goes under `details`."""
    out = {k: e.get(k) for k in EVENT_KEYS if k != "kind"}
    out = {"kind": "signal", **out}
    if isinstance(out["reference"], tuple):
        out["reference"] = list(out["reference"])
    out["details"] = {k: v for k, v in e.items() if k not in EVENT_KEYS}
    return out


def paper_position(engine) -> list:
    """The paper position as it stands: every idea the engine holds, with the tick and the bid and offer it was opened at."""
    out = []
    for where, book in (("open", engine.open), ("unmonitored", engine.unmonitored)):
        for key, idea in book.items():
            q = idea.get("q") or {}
            out.append(dict(trade_id=key, rule=idea.get("rule"), side=idea.get("side"), held=where,
                            opened_position=idea.get("opened_at"), opened_received=q.get("received"),
                            opened_bid=q.get("bid"), opened_ask=q.get("ask")))
    return out


def differs(stored, made) -> bool:
    if stored is None or made is None:
        return (stored is None) != (made is None)
    return abs(float(stored) - float(made)) > TOLERANCE


class Feeder:
    """The platform's own Engine, fed one message per tick; one record per tick. No fill model, no fee, no slippage: an opened
    or closed idea is the engine's event with the row's best bid and best offer beside it, each on its own."""

    def __init__(self, platform_dir, trade_day: dt.date, run_id="feed-rows"):
        self.engine = load_engine(platform_dir)(trade_day, run_id)
        self.maker = MessageMaker()
        self.lines_compared = self.lines_differ = 0
        self.line_differences = []
        self.ticks = 0

    def tick(self, tick: Tick, started=None, excluded_ns=0) -> dict:
        """Hand the engine the tick; return the record (its gap and `kept_up` are filled when the next tick arrives).
        `started` (perf_counter_ns) is when the walk began to read and join this tick's rows: `wall_ns` times the WHOLE of the
        tick from there (rows, the question's bytes, the message, the engine, the record made and serialised), less
        `excluded_ns` (a pace wait); `engine_ns` is the message plus Engine.tick alone."""
        started = time.perf_counter_ns() if started is None else started
        engine_started = time.perf_counter_ns()
        message = self.maker.make(tick.row)
        events = self.engine.tick(message)
        engine_ns = time.perf_counter_ns() - engine_started
        stored = (tick.per_tick.get("calc-research_columns") or [{}])[0]
        t = self.engine.last
        for name, column in LINES:
            if t is not None and column in stored:
                self.lines_compared += 1
                if differs(stored[column], t[name]):
                    self.lines_differ += 1
                    self.line_differences.append((tick.position, name, stored[column], t[name]))
        self.ticks += 1
        record = dict(
            n=self.ticks, position=tick.position, received=tick.received_ns, exchange=tick.exchange_ns,
            in_stretch=tick.in_stretch, warm_up=not tick.in_stretch,
            handed=dict(row_columns=len(tick.row),
                        per_tick={layer: dict(rows=len(rows), columns=len(rows[0])) for layer, rows in tick.per_tick.items()},
                        fact_rows={layer: sum(1 for l, _ in tick.facts if l == layer) for layer in {l for l, _ in tick.facts}},
                        carried_in=tick.carried_in, question_bytes=question_bytes(tick)),
            said="nothing" if not events else f"{len(events)} event(s)",
            events=[journal_event(e) for e in events],
            position_now=paper_position(self.engine),
            best_bid=tick.row["best_bid"], best_ask=tick.row["best_ask"],
            wall_ns=None, engine_ns=engine_ns, gap_ns=None, kept_up=None,
        )
        json.dumps(record, default=str)              # the record is made and serialised inside the timed tick
        record["wall_ns"] = max(time.perf_counter_ns() - started - excluded_ns, engine_ns)
        return record


def run(walk: Walk, feeder: Feeder, out_dir: Path, *, pace=None, sleep=time.sleep, clock=time.monotonic_ns, first=None) -> dict:
    """Walk the stretch, one tick at a time; write ticks.jsonl (one line per tick) and summary.json into `out_dir`.
    pace='tape': each stretch tick is released at its own received time measured from the first stretch tick's."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    waits, pending, started, origin, n = [], None, None, None, 0
    began = time.monotonic_ns()
    with open(out_dir / "ticks.jsonl", "w") as sink:
        def flush(record, next_received):
            if next_received is not None:
                record["gap_ns"] = next_received - record["received"]
                record["kept_up"] = "yes" if record["wall_ns"] < record["gap_ns"] else "no"
            else:
                record["kept_up"] = "no next tick"
            sink.write(json.dumps(record, default=str) + "\n")

        steps = iter(walk)
        while True:
            fetched = time.perf_counter_ns()                       # the whole tick starts where its rows are read and joined
            tick = next(steps, None)
            if tick is None or (tick.in_stretch and first is not None and n >= first):
                break
            due = 0
            if pace == "tape" and tick.in_stretch:
                if origin is None:
                    origin, started = tick.received_ns, clock()
                due = (tick.received_ns - origin) - (clock() - started)
                if due > 0:
                    sleep(due / 1e9)
                    waits.append(due)
                else:
                    due = 0
            n += tick.in_stretch
            if pending is not None:
                flush(pending, tick.received_ns)
            pending = feeder.tick(tick, started=fetched, excluded_ns=int(due))
        if pending is not None:
            flush(pending, None)
    summary = dict(
        ticks=feeder.ticks, rows_in_stretch=walk.rows_in_stretch, warm_ticks=walk.warm_ticks,
        wall_s=round((time.monotonic_ns() - began) / 1e9, 3), pace=pace, paced_waits=len(waits),
        not_handed=walk.not_handed, kept_back=walk.kept_back, handed=walk.handed, carried_in=walk.carried_in,
        header=HEADER, lines_compared=feeder.lines_compared, lines_differ_beyond_1e9=feeder.lines_differ,
        line_differences_first=feeder.line_differences[:20],
        entered_levels_missing_at_ticks_where_a_best_moved=feeder.maker.entered_levels_missing,
        fills_side_checked=feeder.maker.fill_side_checked, fills_side_disagreed=feeder.maker.fill_side_disagreed,
        max_rss_kb=__import__("resource").getrusage(__import__("resource").RUSAGE_SELF).ru_maxrss,
    )
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    (out_dir / "header.json").write_text(json.dumps(HEADER, indent=1) + "\n")
    return summary


# ====================================================================================================================
# F4: THE COMMAND
# ====================================================================================================================
def count_rows(rows_folder, trade_day: dt.date, from_ns: int, to_ns: int) -> int:
    """The rows of the stretch as the gate gives them (received time in [from, to)); reads one column, no row is handed."""
    return sum(1 for _, (r,) in tape.rows_for_calculations(rows_folder, trade_day, [RECEIVED]) if from_ns <= r < to_ns)


def end_of_first(rows_folder, trade_day: dt.date, from_ns: int, to_ns: int, n: int) -> int:
    """The `to` that holds at most the first n rows of the stretch: the received time of the (n+1)th, or `to`."""
    received = sorted(r for _, (r,) in tape.rows_for_calculations(rows_folder, trade_day, [RECEIVED]) if from_ns <= r < to_ns)
    return received[n] if len(received) > n else to_ns


def resolve_warm(warm_ns, has_go: bool):
    """The warm-up in nanoseconds: with the main session's go (`has_go`) the default is from the trade day's first row (None);
    without it (a check's go) 60 s."""
    return warm_ns if warm_ns is not None else (None if has_go else MAX_WARM_NS_WITHOUT_GO)


class GoRefused(Exception):
    pass


TEST_DAY = dt.date(2023, 10, 18)          # the test's trade day: unseen until Greg says


def refuse_the_test_day(trade_day) -> None:
    """Trade day 2023-10-18 is refused by its PARSED date (WIRING_BUILD_PLAN C2), before the engine is loaded, a row is read,
    a path is built or a folder made, with or without a go file. A date, a datetime or the date as text is read to its date;
    what cannot be read as a date is refused too (it never passes by not being understood)."""
    day = None
    if isinstance(trade_day, dt.datetime):
        day = trade_day.date()
    elif isinstance(trade_day, dt.date):
        day = trade_day
    elif isinstance(trade_day, str):
        try:
            day = dt.date.fromisoformat(trade_day.strip())
        except ValueError:
            pass
    if day is None:
        raise SystemExit(f"refused: the trade day {trade_day!r} cannot be read as a date: nothing is read, loaded or made for it")
    if day == TEST_DAY:
        raise SystemExit(f"refused: trade day {TEST_DAY.isoformat()} is the test and unseen until Greg says: nothing is read, "
                         "loaded or made for it")


CHECK_ROWS = 50            # the most rows a check's go file is honoured for (WIRING_BUILD_PLAN C1)
NEEDS_GO = ("without a go file every row is refused: a go file of the main session, on Greg's word, is needed (--go)")


def go_limits(path, go: dict) -> dict:
    """What a go file the platform's `read_go` took (`go`: go_id, sha256, file) holds the run to, read by this program:
    `rows_at_most` (a whole number from 1, or None = the whole stretch) and `a_check` (its `given_by`, stripped, case-folded
    and its repeated spaces joined, begins "a check").
    A check's go is honoured only with `rows_at_most` of CHECK_ROWS or fewer. Raises GoRefused."""
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != go["sha256"]:
        raise GoRefused(f"the go file {path} changed while it was read")
    doc = json.loads(raw)
    a_check = " ".join(doc["given_by"].split()).casefold().startswith("a check")   # however it is cased or spaced
    rows = doc.get("rows_at_most")
    if "rows_at_most" in doc and (type(rows) is not int or rows < 1):
        raise GoRefused(f"the go {go['go_id']!r}: rows_at_most is a whole number from 1, not {rows!r}")
    if a_check and (rows is None or rows > CHECK_ROWS):
        raise GoRefused(f"the go {go['go_id']!r} is a check's: it is honoured only with rows_at_most of {CHECK_ROWS} or fewer"
                        f" (it has {'none' if rows is None else rows})")
    return dict(rows_at_most=rows, a_check=a_check)


def rows_to_run(first, go: dict):
    """The rows of the stretch a run stops at: the smaller of `--first` and the go's `rows_at_most`; None = the whole stretch."""
    given = [n for n in (first, go["rows_at_most"]) if n is not None]
    return min(given) if given else None


def read_go_for(platform_dir, path, trade_day: dt.date, from_ns: int, to_ns: int) -> dict:
    """The go file read by the platform's own `read_go` (paper_platform/answers.py:328), for this program, this trade day
    and this stretch. The keys it must hold: go_id, given_by, his_words, given_at, allows = {program:
    "tools.decider.feed_rows", trade_day: "YYYY-MM-DD", stretch: {from_ns: int, to_ns: int}, answers: true or false}.
    Beside them it may hold `rows_at_most` (see `go_limits`, whose two figures are returned with the platform's)."""
    load_engine(platform_dir)
    from paper_platform.answers import GoRefused as PlatformRefused, read_go
    try:
        go = read_go(path, "tools.decider.feed_rows",
                     dict(trade_day=trade_day.isoformat(), stretch=dict(from_ns=from_ns, to_ns=to_ns), answers=False))
    except PlatformRefused as e:
        raise GoRefused(str(e)) from None
    return dict(go, **go_limits(path, go))


def inside_git(path: Path) -> bool:
    p = Path(path)
    while not p.exists():
        p = p.parent
    r = subprocess.run(["git", "-C", str(p), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == "true"


def main(argv=None) -> int:
    import argparse
    a = argparse.ArgumentParser(
        prog="python3 -m tools.decider.feed_rows",
        description="Hand the stored rows of one trade day to the platform's 32 rules one tick at a time and write one line "
                    "of ticks.jsonl for every tick. WITHOUT --go it refuses every row: a go file of the main session, on "
                    "Greg's word, is needed. Stored rows only: no tape file, no engine run of the platform's own, no model.")
    a.add_argument("--rows", required=True, help="folder that holds rows-<day>-partNNN.parquet and the column files")
    a.add_argument("--platform", required=True, help="folder that holds paper_platform/ (used as it stands, never written)")
    a.add_argument("--trade-day", required=True, help="YYYY-MM-DD")
    a.add_argument("--from-ns", required=True, type=int, help="received nanoseconds, included")
    a.add_argument("--to-ns", required=True, type=int, help="received nanoseconds, not included")
    a.add_argument("--out", required=True, help="folder outside every git work tree: ticks.jsonl and summary.json go here")
    a.add_argument("--first", type=int, help="only the first N rows of the stretch (never past the go file's rows_at_most)")
    a.add_argument("--go", help="the go file of the main session (its sha256 is written into summary.json); without it "
                               "every row is refused")
    a.add_argument("--expect-rows", type=int, help="the count of rows the stretch is told to hold; refuses to start if it differs")
    a.add_argument("--pace", choices=["tape"], help="tape: release each tick at its own received time from the first tick's; "
                                                    "without it the walk goes as fast as it can ('kept up' is written either way)")
    a.add_argument("--warm-ns", type=int,
                   help="rows before the stretch that seat the rules' own state. With the main session's go file the default is "
                        "FROM THE TRADE DAY'S FIRST ROW; with a check's go file the default is 60 seconds and nothing above 60 "
                        "seconds is accepted")
    a.add_argument("--scratch", help="folder for the walk's scratch copy of the stretch's rows (default: the system temp)")
    args = a.parse_args(argv)
    day = dt.date.fromisoformat(args.trade_day)
    refuse_the_test_day(day)
    if not args.go:
        a.error(NEEDS_GO)
    try:
        go = read_go_for(args.platform, args.go, day, args.from_ns, args.to_ns)
    except (GoRefused, FileNotFoundError) as e:
        a.error(str(e))
    if args.first is not None and args.first < 1:
        a.error("--first N takes a whole number from 1")
    if go["a_check"] and args.warm_ns is not None and args.warm_ns > MAX_WARM_NS_WITHOUT_GO:
        a.error("with a check's go file --warm-ns is refused above 60 seconds")
    warm = resolve_warm(args.warm_ns, not go["a_check"])
    first = rows_to_run(args.first, go)
    if inside_git(Path(args.out)):
        a.error(f"--out {args.out} is inside a git work tree: results go outside git")
    if args.expect_rows is not None:
        counted = count_rows(args.rows, day, args.from_ns, args.to_ns)
        if counted != args.expect_rows:
            a.error(f"the stretch holds {counted} rows, not the {args.expect_rows} it was told to hold: nothing is started")
        print(f"count proved before the start: {counted} rows in the stretch")
    to_ns = args.to_ns if first is None else end_of_first(args.rows, day, args.from_ns, args.to_ns, first)
    walk_ = Walk(args.rows, day, args.from_ns, to_ns, warm_ns=warm, scratch=args.scratch)
    try:
        summary = run(walk_, Feeder(args.platform, day), Path(args.out), pace=args.pace, first=first)
    finally:
        walk_.close()
    s = json.loads((Path(args.out) / "summary.json").read_text())
    s["go_id"], s["go_file_sha256"], s["go_rows_at_most"] = go["go_id"], go["sha256"], go["rows_at_most"]
    (Path(args.out) / "summary.json").write_text(json.dumps(s, indent=1, default=str) + "\n")
    print(json.dumps({k: summary[k] for k in ("ticks", "rows_in_stretch", "warm_ticks", "wall_s", "lines_compared",
                                              "lines_differ_beyond_1e9")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
