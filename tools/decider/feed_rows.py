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
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from root import tape
from tools.kgraph import known_at as ka

POSITION, RECEIVED, EXCHANGE, EVENT = "position_on_tape", "received_time_ns", "exchange_time_ns", "exchange_event"
_NAME = re.compile(r"^(?P<layer>.*?)-(?P<day>\d{8})(?:-part\d+)?$")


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


def layer_files(folder: Path, trade_day: dt.date) -> dict:
    """{layer: (kind, [paths in part order])} for every stored file of the trade day under `folder`."""
    tag = f"{trade_day:%Y%m%d}"
    out: dict = {}
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        rel = path.relative_to(folder).as_posix()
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


def _stretch_rows(rows_folder, trade_day, lo_ns, hi_ns, warm_ns, dest):
    """Write the stored rows with lo - warm <= received < hi into `dest` (same file names), whole rows, nothing changed.
    A warm-up starts on the first tick of an exchange event so a rule's state of the event is whole."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    wrote = 0
    for path in tape.stored_row_files(rows_folder, trade_day):
        keys = pq.read_table(path, columns=[POSITION, RECEIVED, EVENT])
        rec = keys.column(RECEIVED)
        mask = pc.and_(pc.greater_equal(rec, lo_ns - warm_ns), pc.less(rec, hi_ns))
        idx = [i for i, v in enumerate(mask.to_pylist()) if v]
        if not idx:
            continue
        if warm_ns:
            pos, ev, rc = (keys.column(c).to_pylist() for c in (POSITION, EVENT, RECEIVED))
            while idx and rc[idx[0]] < lo_ns and ev[idx[0]] != pos[idx[0]]:
                idx.pop(0)
        table = pq.read_table(path).take(pa.array(idx))
        pq.write_table(table, Path(dest) / path.name)
        wrote += len(idx)
        del table
    if not wrote:
        raise ValueError(f"no stored row of {trade_day} has a received time in [{lo_ns - warm_ns}, {hi_ns})")


@dataclass
class Tick:
    position: int
    received_ns: int
    exchange_ns: int
    in_stretch: bool                       # False for a warm-up tick before the stretch
    row: dict                              # all the columns of the stored row
    per_tick: dict = field(default_factory=dict)    # {layer: [row dicts at this position]} (tick kind, kept-back columns out)
    facts: list = field(default_factory=list)       # [(layer, row dict)] first known at this tick
    carried_in: dict = field(default_factory=dict)  # first tick only: {layer: rows placed before it, handed with it}


class Walk:
    """Built once, counted at once; iterate it for the ticks. `rows_in_stretch` is the count of rows of the stretch as the
    gate gives them; `warm_ticks` the rows before it; `not_handed` {layer: reason}; `handed` the layers that are yielded;
    `kept_back` {layer: {kind: [columns]}} the columns the table keeps afterwards or out (never yielded)."""

    def __init__(self, rows_folder, trade_day: dt.date, from_ns: int, to_ns: int, *, warm_ns: int = 0, scratch=None):
        self.rows_folder, self.trade_day, self.from_ns, self.to_ns = Path(rows_folder), trade_day, from_ns, to_ns
        self._tmp = tempfile.mkdtemp(prefix="stretch-", dir=scratch)
        _stretch_rows(self.rows_folder, trade_day, from_ns, to_ns, warm_ns, self._tmp)
        first = tape.stored_row_files(self._tmp, trade_day)[0]
        self.columns = [c for c in _names(first)]
        self._order = [(p, r) for p, (r,) in tape.rows_for_calculations(self._tmp, trade_day, [RECEIVED])]
        self.rows_in_stretch = sum(1 for _, r in self._order if from_ns <= r < to_ns)
        self.warm_ticks = len(self._order) - self.rows_in_stretch
        self.carried_in: dict = {}
        self.documents = []
        self._plan()

    def close(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    # ------------------------------------------------------------------ what each stored layer is
    def _plan(self):
        self.not_handed, self.kept_back, self.handed = {}, {}, ["rows"]
        self._tick, self._fact = {}, {}
        files = layer_files(self.rows_folder, self.trade_day)
        for layer, (kind, paths) in sorted(files.items()):
            if layer == "rows":
                continue
            if kind == "document":
                self.documents = [p.name for p in paths]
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
            if entry["kind"] == "tick":
                key = entry["pos"]
                self._tick[layer] = dict(paths=paths, key=key, columns=list(dict.fromkeys([key, *use])))
            else:
                self._fact[layer] = dict(paths=paths, entry=entry, columns=list(use))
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

    def _fact_rows(self, spec, last):
        """The rows of a fact layer that can be known by the last tick, with their placing key, in key order."""
        import pyarrow.parquet as pq
        entry = spec["entry"]
        tcols = list(entry["time"]) if isinstance(entry["time"], tuple) else [entry["time"]]
        pcol = entry["pos"]
        out = []
        for path in spec["paths"]:
            need = list(dict.fromkeys([*tcols, *([pcol] if pcol else []), *spec["columns"]]))
            for row in pq.read_table(path, columns=need).to_pylist():
                times = [row[c] for c in tcols]
                if any(t is None for t in times):
                    continue          # a row with no such time belongs to the afterwards layer: never placed
                when = max(times)
                p = row[pcol] if pcol else None
                out.append(((when, -1 if p is None else p), row, {c: row[c] for c in spec["columns"]}))
        out.sort(key=lambda x: x[0])
        return out

    def _known(self, entry, key, received, position):
        when, p = key
        if entry["kind"] in ("known", "moment"):
            return key <= (received, position)
        if entry["strict"]:
            return when < received
        if entry["pos"]:
            return key <= (received, position)
        return when <= received

    # ------------------------------------------------------------------ the walk
    def __iter__(self):
        ticks = [(p, r) for p, r in self._order]
        lo, hi = ticks[0][0], ticks[-1][0]
        per = {layer: self._per_tick_rows(spec, lo, hi) for layer, spec in self._tick.items()}
        facts = {layer: self._fact_rows(spec, ticks[-1][1]) for layer, spec in self._fact.items()}
        at = {layer: 0 for layer in facts}
        stream = tape.rows_for_calculations(self._tmp, self.trade_day, self.columns)
        for n, (position, values) in enumerate(stream):
            row = dict(zip(self.columns, values))
            received = row[RECEIVED]
            tick = Tick(position, received, row[EXCHANGE], self.from_ns <= received < self.to_ns, row)
            for layer, by_pos in per.items():
                if position in by_pos:
                    tick.per_tick[layer] = by_pos[position]
            for layer, items in facts.items():
                entry = self._fact[layer]["entry"]
                i, first = at[layer], at[layer]
                while i < len(items) and self._known(entry, items[i][0], received, position):
                    tick.facts.append((layer, items[i][2]))
                    i += 1
                at[layer] = i
                if n == 0 and i:
                    tick.carried_in[layer] = i
            if n == 0:
                self.carried_in = dict(tick.carried_in)
            yield tick


def walk(rows_folder, trade_day: dt.date, from_ns: int, to_ns: int, **kw) -> Walk:
    return Walk(rows_folder, trade_day, from_ns, to_ns, **kw)
