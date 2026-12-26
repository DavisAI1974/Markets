"""ROOT, ticket 48: for EVERY STORED STEP LINE, THE ROW OF ITS TICK AS IT STANDS, and the steps left only afterwards.

Greg, 2026-11-29: "The calculation have already been done for each tick"; "We don't know how many steps are left in the
trade. That's what we need to be figuring out from the data"; "We should be looking at all of the data depth that we have to
make decisions". NOTHING IS WORKED OUT here but ONE subtraction and its word:

    after.steps_left  a move's stored `steps_in_all` (its closing line, same stored table, same move, direction and
                      `move_start_position`) minus this step line's own stored `step`; empty (`none`, never 0) for a
                      move with no closing line.
    after.next        WITH where a step is left, AGAINST where none is, `none` for a move with no closing line.

Everything else is a stored value copied under its stored name, `<layer>.<column>`:
  * `step_line.<column>`  the 32 stored columns of the step line itself (`calc-move_steps-facts`, `fact` = step);
  * `rows.<column>`       the row of the trade day's sheet at the step line's `known_position` (the stored rows, read
                          through the rows gate `root.tape.rows_for_calculations`);
  * `<layer>.<column>`    every other layer the known-at table (`tools/kgraph/known_at.py`, as data) places at a tick:
                          a layer with a row per tick by `position_on_tape` (never by row number: the gate leaves rows
                          out); a layer of facts by ITS OWN stored column that ties it to a tick (the placing the
                          feeder's walk does at `tools/decider/feed_rows.py:216-224`: a row is laid at the first tick it
                          is known at). A layer with one row per tick is one value; a layer that may hold several rows at a
                          tick (every layer of facts, the book pictures) is a LIST of the values of its rows at that tick,
                          in stored order. No row at the tick: empty, never 0.
  * `after.<layer>.<column>` what the table keeps `afterwards`, read on its own from the same stored rows; never in the
                          in-play group. What the table marks `out` is not written.
The leakage rule (P2) is proved on every value laid in play: its OWN placing key (place and received nanosecond) is compared
with the step's, and the run stops, writing nothing, if one is later.
The count (P3) is proved before anything is written: step lines read = the stored table's count of step lines = the plan's.

    python3 -m root.research_steps 20231002 --rows <folder of the trade day's stored files> --out <folder>
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import subprocess
import time
from pathlib import Path

import numpy as np

from root import checks, tape
from root.calendar import parse_trade_day
from tools.decider.feed_rows import layer_files
from tools.kgraph import known_at as ka

STEPS_LAYER = 'calc-move_steps-facts'
STEP, ENDED = 'step', 'ended'
POSITION, RECEIVED = 'position_on_tape', 'received_time_ns'
COUNTS_IN_THE_PLAN = {'20231002': 45340, '20231003': 48145, '20231017': 48493, '20231018': 46015}   # the plan's table
CHECK_LIMIT = 200              # a check run (`--first`) may read this many step lines; more needs `--whole`
CHUNK = 40                     # columns of a layer read at a time (one at a time where a layer lays many rows)
LISTED_AT_A_TICK = ('book-pictures',)       # a tick-kind layer that holds several rows at one tick


def _pq():
    import pyarrow.parquet as pq
    return pq


_JSONL: dict = {}


def _table(path, columns=None):
    """A stored file as an arrow table, as it stands: a parquet file, or a gzipped lines file (one JSON object a line, the keys
    of the lines in the order first met; a key a line does not carry is empty on it)."""
    import pyarrow as pa
    path = Path(path)
    if path.name.endswith('.jsonl.gz'):
        if path not in _JSONL:
            import gzip
            rows = [json.loads(line) for line in gzip.open(path, 'rt') if line.strip()]
            names = list(dict.fromkeys(k for r in rows for k in r))
            _JSONL[path] = pa.table({k: [r.get(k) for r in rows] for k in names})
        return _JSONL[path].select(columns) if columns else _JSONL[path]
    return _pq().read_table(path, columns=columns)


def _schema(path):
    return _table(path).schema if Path(path).name.endswith('.jsonl.gz') else _pq().ParquetFile(path).schema_arrow


def _num_rows(path) -> int:
    return _table(path).num_rows if Path(path).name.endswith('.jsonl.gz') else _pq().ParquetFile(path).metadata.num_rows


def _column(path, name):
    return _table(path, [name]).column(0)


def _ints(chunked):
    """(values with -1 where empty, mask of the empty) of an integer column."""
    import pyarrow as pa
    import pyarrow.compute as pc
    arr = chunked.combine_chunks() if isinstance(chunked, pa.ChunkedArray) else chunked
    if pa.types.is_floating(arr.type):          # a place stored as a decimal: not a number is the empty cell; whole numbers only
        empty = pc.is_null(arr, nan_is_null=True).to_numpy(zero_copy_only=False)
        v = np.where(empty, -1.0, arr.to_numpy(zero_copy_only=False))
        checks.need(bool(np.all(v == np.floor(v))), 'a column of places holds a number that is not whole')
        return v.astype(np.int64), empty
    empty = pc.is_null(arr).to_numpy(zero_copy_only=False)
    return pc.fill_null(arr, -1).to_numpy(zero_copy_only=False).astype(np.int64), empty


# ------------------------------------------------------------------------------------------------ the step lines
def read_steps(folder: Path, day: str) -> dict:
    """The stored step lines and closing lines (calc-move_steps-facts), every column, in stored order."""
    files = sorted(Path(folder).glob(f'{STEPS_LAYER}-{day}-part*.parquet'))
    checks.need(files, f'{STEPS_LAYER} is not beside the rows')
    pq = _pq()
    held = collections.defaultdict(list)
    names = _schema(files[0]).names
    for path in files:
        t = pq.read_table(path)
        for n in names:
            held[n] += t.column(n).to_pylist()
    return dict(names=names, files=files, columns=dict(held), types={f.name: f.type for f in _schema(files[0])})


def the_steps_left(lines: dict, expected: int) -> dict:
    """P3 and the one subtraction. Returns the step line numbers (indices of the stored table), each with its steps left."""
    c = lines['columns']
    n = len(c['fact'])
    steps, ended = {}, {}
    for k in range(n):
        key = (c['move'][k], c['direction'][k], c['move_start_position'][k])
        if c['fact'][k] == STEP:
            checks.need((key, c['step'][k]) not in steps, f'{key}: one step is stored twice')
            steps[(key, c['step'][k])] = k
        else:
            checks.need(c['fact'][k] == ENDED and key not in ended, f'{key}: a move ends twice, or a line is neither')
            ended[key] = k
    stored = len(steps)
    checks.need(stored == expected,
                f'the stored table gives {stored} step lines; the plan says {expected}: nothing is written')
    out = []
    for k in range(n):
        if c['fact'][k] != STEP:
            continue
        key = (c['move'][k], c['direction'][k], c['move_start_position'][k])
        if key in ended:
            in_all = c['steps_in_all'][ended[key]]
            checks.need(in_all is not None and in_all >= c['step'][k], f'{key}: step {c["step"][k]} of {in_all} steps in all')
            left = in_all - c['step'][k]
            out.append((k, left, 'WITH' if left > 0 else 'AGAINST'))
        else:
            out.append((k, None, 'none'))
    checks.need(len(out) == stored, 'step lines read differ from the stored count')
    return dict(lines=out, stored=stored, moves_ended=len(ended))


# ------------------------------------------------------------------------------------------------ the ticks
def the_ticks(rows_folder: Path, trade_day) -> tuple:
    """(positions, received) of every row the rows gate passes, in tape order."""
    pos, rec = [], []
    for p, (r,) in tape.rows_for_calculations(rows_folder, trade_day, [RECEIVED]):
        pos.append(p)
        rec.append(r)
    checks.need(pos and bool(np.all(np.diff(rec) >= 0)), 'the received time goes backwards')
    return np.array(pos, np.int64), np.array(rec, np.int64)


def placing_tick(entry: dict, when: np.ndarray, p, tpos: np.ndarray, trec: np.ndarray) -> np.ndarray:
    """For each fact row, the index of the first tick it is known at (len(ticks) = not by the last tick). The feeder's rule
    (`feed_rows.py:216-224`): known/moment: (when, p) <= (received, position); end strict: when < received; end with a
    position: (when, p) <= (received, position); end otherwise: when <= received."""
    a = np.searchsorted(trec, when, 'left')
    b = np.searchsorted(trec, when, 'right')
    if entry['kind'] in ('known', 'moment'):
        return np.clip(np.searchsorted(tpos, p, 'left'), a, b)
    if entry['strict']:
        return b
    if entry['pos']:
        return np.clip(np.searchsorted(tpos, p, 'left'), a, b)
    return a


def key_is_not_later(entry: dict, kt: np.ndarray, kp: np.ndarray, rec_at: np.ndarray, pos: np.ndarray) -> np.ndarray:
    """True where the value's OWN placing key (kt, kp) is not later than the step's (rec_at, pos). The comparison is the
    entry's own: strict means the time is strictly before the step's nanosecond."""
    if entry['kind'] == 'end' and entry['strict']:
        return kt < rec_at
    if entry['kind'] == 'end' and not entry['pos']:
        return kt <= rec_at
    return (kt < rec_at) | ((kt == rec_at) & (kp <= pos))


# ------------------------------------------------------------------------------------------------ one layer
class Layer:
    """One stored layer laid beside the step lines. `matched`: for each row of the layer laid at a step's tick, its place
    (file, row index) and the index of the tick; `rows_at[tick]` = the matched row numbers there, in stored order."""

    def __init__(self, name, paths, wanted_ticks, tpos, trec):
        self.name, self.paths = name, paths
        self.names = _schema(paths[0]).names
        self.types = {f.name: f.type for f in _schema(paths[0])}
        by_kind = ka.split(name, self.names)
        self.in_play, self.after = list(by_kind['tick'] + by_kind['known'] + by_kind['moment'] + by_kind['end']), by_kind['afterwards']
        self.out = by_kind['out']
        self.entry = ka.placing_entry(name)
        self.matched = []            # [(path, local row index array)]
        self.tick_of = []            # tick index of each matched row, in matched order
        self.checked = 0
        self.unplaced = 0            # a fact row not known by the last tick
        self.left_out = 0            # a per-tick row at a place the rows gate leaves out
        self.empty_time = 0
        if self.entry is not None:
            self._match(wanted_ticks, tpos, trec)

    def _match(self, wanted_ticks, tpos, trec):
        e = self.entry
        wanted = np.zeros(len(tpos) + 1, bool)
        wanted[wanted_ticks] = True
        tcols, later_cols, pcols = ka.placing_columns(e)
        for path in self.paths:
            if e['kind'] == 'tick':
                kp, kp_empty = _ints(_column(path, e['pos']))
                at = np.searchsorted(tpos, kp)
                ok = ~kp_empty & (at < len(tpos)) & (tpos[np.minimum(at, len(tpos) - 1)] == kp)
                tick = np.where(ok, at, len(tpos))
                kt = trec[np.minimum(tick, len(tpos) - 1)]       # the received time of the tick the row's position names
                if tcols:
                    kt, kt_empty = _ints(_column(path, tcols[0]))
                    self.empty_time += int(kt_empty.sum())
                    tick = np.where(kt_empty, len(tpos), tick)
            else:
                places = [_ints(_column(path, c)) for c in pcols]
                if places:                  # two places: the later of the two; one of them empty: no place
                    kp_empty = np.any([c[1] for c in places], axis=0)
                    kp = np.where(kp_empty, -1, np.max([c[0] for c in places], axis=0))
                if tcols:
                    cols = [_ints(_column(path, c)) for c in tcols]
                    empty = np.any([c[1] for c in cols], axis=0)
                    kt = np.max([c[0] for c in cols], axis=0)
                    for c in later_cols:    # the later where it is filled; an empty cell leaves the first time standing
                        v, ve = _ints(_column(path, c))
                        kt = np.where(~ve & (v > kt), v, kt)
                else:                       # placed by its places alone: the received time of the tick at its later place
                    at = np.minimum(np.searchsorted(tpos, kp), len(tpos) - 1)
                    empty = kp_empty | (tpos[at] != kp)
                    kt = trec[at]
                self.empty_time += int(empty.sum())
                if not places:
                    kp = np.full(len(kt), -1, np.int64)
                tick = placing_tick(e, kt, kp, tpos, trec)
                tick = np.where(empty, len(tpos), tick)
                # a read with no place on the tape (trades leaving the span at a moment with no tick) is placed by its time
                # alone: its place counts as before every tick's (the feeder's `-1 if p is None`, feed_rows.py:210)
            if e['kind'] == 'tick':
                self.left_out += int(np.sum(tick >= len(tpos)))
            else:
                self.unplaced += int(np.sum(tick >= len(tpos)))
            hit = np.nonzero(wanted[np.minimum(tick, len(tpos))] & (tick < len(tpos)))[0]
            if len(hit):
                ti = tick[hit]
                # THE LEAKAGE RULE (P2): each laid row's OWN placing key against the step's tick, for every row laid
                later = ~key_is_not_later(e, kt[hit], kp[hit], trec[ti], tpos[ti])
                checks.need(not later.any(), f'LEAKAGE: {self.name}: a value laid at a step has a placing key later than the '
                            f'step\'s: row {int(hit[np.argmax(later)])} of {path.name}; nothing is written')
                self.checked += len(hit)
                self.matched.append((path, hit))
                self.tick_of += ti.tolist()
        self.rows_at = collections.defaultdict(list)
        for r, t in enumerate(self.tick_of):
            self.rows_at[t].append(r)
        if e['kind'] == 'tick' and self.name not in LISTED_AT_A_TICK:
            more = [t for t, rs in self.rows_at.items() if len(rs) > 1]
            checks.need(not more, f'{self.name}: more than one row at one tick (tick index {more[:1]}); '
                        'it is a layer with a row per tick')
        self.listed = e['kind'] != 'tick' or self.name in LISTED_AT_A_TICK

    def values(self, columns):
        """Yields (column, [value of every matched row]) read from the stored files as stored, a few columns at a time (one
        at a time where the layer lays many rows, so a whole layer of values is never held at once)."""
        import pyarrow as pa
        pq = _pq()
        many = len(self.tick_of) > 100_000
        step = 1 if many else CHUNK
        for i in range(0, len(columns), step):
            part = columns[i:i + step]
            out = {c: [] for c in part}
            for path, hit in self.matched:
                t = _table(path, part).take(pa.array(hit))
                for c in part:
                    out[c] += t.column(c).to_pylist()
            for c in part:
                yield c, out.pop(c)

    def per_step(self, vals: list, ticks_of_steps: list):
        """One value (or one list of values) for each step line, laid by the tick of the step."""
        res = []
        for t in ticks_of_steps:
            rs = self.rows_at.get(t)
            if not rs:
                res.append(None)
            elif self.listed:
                res.append([vals[r] for r in rs])
            else:
                res.append(vals[rs[0]])
        return res



# ------------------------------------------------------------------------------------------------ what still stands at a step
# An ITEM that opened at or before the step's place and has no closing key at or before it STANDS at the step. The item is laid
# by its OPENING line's columns only (nothing of its closing line: how or when it ended is afterwards), as a list in stored order,
# each item carrying its own opening place so its age can be read. `open`/`close` pick the lines of a layer of two kinds of line;
# a layer whose one row holds both keys has `open` None. `columns` is the opening line's own columns, or, for a row written at its
# CLOSING key, the columns that name only what opened (the stored columns do not say which others were known at the opening).
STANDING = {
    'calc-move_steps-facts': dict(id=('move', 'direction', 'move_start_position'), open=dict(fact='step', step=1), close=dict(fact='ended'),
                                  open_key=('known_received_time_ns', 'known_position'),
                                  close_key=('known_received_time_ns', 'known_position'), columns='ALL'),
    'calc-leg_peaks-facts': dict(id=('leg_number',), open=dict(fact='leg started'), close=dict(fact='leg ended'),
                                 open_key=('known_received_time_ns', 'known_position'),
                                 close_key=('known_received_time_ns', 'known_position'), columns='ALL'),
    'calc-quote_runs-facts': dict(id=('quote', 'run_start_position'), open=dict(fact='run started'), close=dict(fact='first step back'),
                                  open_key=('known_received_time_ns', 'known_position'),
                                  close_key=('known_received_time_ns', 'known_position'), columns='ALL'),
    'calc-chain_peaks-facts': dict(id=None, open=None, close=None, open_key=('peak_known_received_time_ns', 'peak_known_position'),
                                   close_key=('known_received_time_ns', 'known_position'),
                                   columns=('peak_high_position', 'peak_high_received_time_ns', 'peak_known_position',
                                            'peak_known_received_time_ns', 'side')),
    'peak-lives': dict(id=None, open=None, close=None, open_key=('known_received_time_ns', 'known_position'),
                       close_key=('end_received_time_ns', 'end_position'),
                       columns=('trade_day', 'kind', 'side', 'begin_position', 'high_position', 'known_position',
                                'begin_received_time_ns', 'high_received_time_ns', 'known_received_time_ns', 'begin_to_high_ns',
                                'high_to_known_ns', 'begin_et', 'high_et', 'known_et')),
}
NOT_STANDING = {
    'calc-turn_peaks-facts': 'standing not laid: no stored closing key (a peak known stands until three different moves end, at '
                             'three different ticks; no one stored column says when the peak stopped standing)',
    'calc-resting-facts': 'standing not laid: no stored closing key (a reading of the orders at a run\'s start, made at a later '
                          'turn; no stored column says when it stopped standing)',
}
KNOWN = dict(kind='known', strict=False, pos='p')       # a key by (received nanosecond, place): the feeder's `known` rule
NEVER = 1 << 62


class Standing(Layer):
    """The items of one layer standing at the steps' ticks. Same `values` and `per_step` as a layer of facts; every row laid is an
    opening line, listed under every step tick it stands at."""

    def __init__(self, name, spec, paths, wanted_ticks, tpos, trec):
        self.name, self.paths, self.spec = name, paths, spec
        self.types = {f.name: f.type for f in _schema(paths[0])}
        self.names = list(self.types)
        cols = list(self.names) if spec['columns'] == 'ALL' else list(spec['columns'])
        ka_kinds = ka.split(name, self.names)
        in_packet = {c for k in ka.IN_PACKET for c in ka_kinds[k]}
        checks.need(all(c in in_packet for c in cols), f'{name}: a column laid as standing is not in the packet by the known-at table')
        self.in_play, self.after, self.out, self.listed, self.entry = cols, [], [], True, None
        self.checked, self.pairs, self.items_in_layer, self.no_key = 0, 0, 0, 0
        need = list(dict.fromkeys([*(spec['id'] or ()), *spec['open_key'], *spec['close_key'], *(spec['open'] or {}), *(spec['close'] or {})]))
        rows = []                                    # (file index, row index in the file, values of `need`)
        for fi, path in enumerate(paths):
            t = _table(path, need).to_pydict()
            rows += [(fi, k, {c: t[c][k] for c in need}) for k in range(len(t[need[0]]))]
        opens, closes = {}, {}
        for fi, k, v in rows:
            if spec['open'] is None:
                opens[(fi, k)] = (fi, k, v, v)
            elif all(v[c] == x for c, x in spec['open'].items()):
                i = tuple(v[c] for c in spec['id'])
                checks.need(i not in opens, f'{name}: an item opens twice: {i}')
                opens[i] = (fi, k, v, None)
            elif all(v[c] == x for c, x in spec['close'].items()):
                i = tuple(v[c] for c in spec['id'])
                checks.need(i not in closes, f'{name}: an item closes twice: {i}')
                closes[i] = v
        items = []
        for i, (fi, k, v, own) in opens.items():
            c = own if spec['open'] is None else closes.get(i)
            ok = tuple(v[x] for x in spec['open_key'])
            if any(x is None for x in ok):
                self.no_key += 1
                continue
            ck = None if c is None else tuple(c[x] for x in spec['close_key'])
            items.append((fi, k, ok, ck if ck is None or all(x is not None for x in ck) else None))
        self.items_in_layer = len(items)
        n = len(items)
        okt = np.array([int(x[2][0]) for x in items], np.int64)
        okp = np.array([int(x[2][1]) for x in items], np.int64)
        has = np.array([x[3] is not None for x in items], bool)
        ckt = np.array([int(x[3][0]) if x[3] else 0 for x in items], np.int64)
        ckp = np.array([int(x[3][1]) if x[3] else 0 for x in items], np.int64)
        open_tick = placing_tick(KNOWN, okt, okp, tpos, trec) if n else np.zeros(0, np.int64)
        close_tick = np.where(has, placing_tick(KNOWN, ckt, ckp, tpos, trec) if n else 0, NEVER)
        st = np.unique(wanted_ticks)
        lo, hi = np.searchsorted(st, open_tick, 'left'), np.searchsorted(st, np.minimum(close_tick, NEVER), 'left')
        lo = np.where(open_tick >= len(tpos), len(st), lo)
        used = np.nonzero(hi > lo)[0]
        pair_item = np.repeat(used, (hi - lo)[used])
        pair_tick = st[np.concatenate([np.arange(lo[i], hi[i]) for i in used])] if len(used) else np.zeros(0, np.int64)
        # THE LEAKAGE RULE: each laid item's opening key is not later than the step's; its closing key, where it has one, is later
        later = ~key_is_not_later(KNOWN, okt[pair_item], okp[pair_item], trec[pair_tick], tpos[pair_tick])
        closed = has[pair_item] & key_is_not_later(KNOWN, ckt[pair_item], ckp[pair_item], trec[pair_tick], tpos[pair_tick])
        checks.need(not later.any() and not closed.any(),
                    f'LEAKAGE: standing {name}: an item laid at a step opened after it, or had closed by it; nothing is written')
        self.pairs = len(pair_item)
        number = {int(i): m for m, i in enumerate(used)}
        self.matched, by_file = [], {}
        for i in used:
            by_file.setdefault(items[i][0], []).append(items[i][1])
        for fi in sorted(by_file):
            self.matched.append((paths[fi], np.array(by_file[fi], np.int64)))
        order = {}                                  # matched row number in the order the files are read
        m = 0
        for fi in sorted(by_file):
            for k in by_file[fi]:
                order[(fi, k)] = m
                m += 1
        self.tick_of = [0] * m
        self.rows_at = collections.defaultdict(list)
        for i, t in zip(pair_item.tolist(), pair_tick.tolist()):
            self.rows_at[t].append(order[(items[i][0], items[i][1])])
        self.checked = len(used)


# ------------------------------------------------------------------------------------------------ the whole
def _arrow(values: list, atype, listed: bool):
    import pyarrow as pa
    return pa.array(values, type=pa.list_(atype) if listed else atype)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def _commit() -> str:
    try:
        return subprocess.run(['git', '-C', str(Path(__file__).resolve().parent), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:       # the code is not in a git checkout
        return 'not in a git checkout'


ROW_COLUMNS_PER_WALK = 408       # the rows gate is walked ONCE with every column; a smaller count walks it again for the next columns,
                               # holding less of one stored part at a time (the gate holds a whole part of the columns asked for)
STEPS_IN_A_PART = 5000         # the table is written in parts of this many step lines; a whole trade day is never held as a table


class Counts:
    """Step lines counted, each trade day alone, against `after.steps_left` as a whole number. Every column that holds a word or a
    flag (text or true/false) is counted BY ITS STORED VALUE AS IT STANDS: a list column row by row, a null as a null in its own
    count. A move with no closing line (steps left `none`) is counted in its own tables, named so, with no steps-left figure. A
    column along a scale gets no cut-off and no table: its values stand on the lines. No word is made here. Nothing is pooled,
    ranked or capped. Added to part by part."""

    def __init__(self):
        self.tables, self.scale = {}, set()

    def add(self, in_play: dict, chosen, c) -> None:
        import pyarrow as pa
        move = [(c['move'][k], c['direction'][k]) for k, _, _ in chosen]
        step = [c['step'][k] for k, _, _ in chosen]
        left = [x for _, x, _ in chosen]
        for key, arr in in_play.items():
            t = arr.type
            listed = pa.types.is_list(t)
            inner = t.value_type if listed else t
            if not (pa.types.is_string(inner) or pa.types.is_boolean(inner)):
                self.scale.add(key)
                continue
            tab = self.tables.setdefault(key, [collections.Counter() for _ in range(4)])
            by_move, by_step, going_move, going_step = tab
            for v, m, st, lf in zip(arr.to_pylist(), move, step, left):
                for x in (v if (listed and v) else [None] if listed else [v]):
                    if lf is None:
                        going_move[(m[0], m[1], x)] += 1
                        going_step[(st, x)] += 1
                    else:
                        by_move[(m[0], m[1], x, lf)] += 1
                        by_step[(st, x, lf)] += 1

    def result(self) -> dict:
        out = {}
        for key, (by_move, by_step, going_move, going_step) in self.tables.items():
            out[key] = dict(
                by_move_direction_word_and_steps_left=[dict(move=a, direction=b, word=x, steps_left=lf, step_lines=k)
                                                       for (a, b, x, lf), k in sorted(by_move.items(), key=str)],
                by_step_number_word_and_steps_left=[dict(step=s, word=x, steps_left=lf, step_lines=k)
                                                    for (s, x, lf), k in sorted(by_step.items(), key=str)],
                still_going_by_move_direction_and_word=[dict(move=a, direction=b, word=x, step_lines=k)
                                                        for (a, b, x), k in sorted(going_move.items(), key=str)],
                still_going_by_step_number_and_word=[dict(step=s, word=x, step_lines=k)
                                                     for (s, x), k in sorted(going_step.items(), key=str)])
        return dict(columns_counted=len(out), columns_along_a_scale_not_tabled=len(self.scale - set(out)), tables=out,
                    note='steps_left is the whole number after.steps_left; a move still going (no closing line) is counted in the '
                         'still_going_ tables, which carry no steps-left figure')


def run(trade_day, rows_folder: Path, out: Path, first=None) -> dict:
    import pyarrow as pa
    pq = _pq()
    started = time.monotonic()
    day = f'{trade_day:%Y%m%d}'
    rows_folder, out = Path(rows_folder), Path(out)
    lines = read_steps(rows_folder, day)
    expected = COUNTS_IN_THE_PLAN[day]
    left = the_steps_left(lines, expected)                       # P3: the count, before anything is read or written
    chosen = left['lines'] if first is None else left['lines'][:first]
    c = lines['columns']
    n = len(chosen)
    step_pos = np.array([c['known_position'][k] for k, _, _ in chosen], np.int64)
    step_rec = np.array([c['known_received_time_ns'][k] for k, _, _ in chosen], np.int64)
    files = layer_files(rows_folder, trade_day)
    row_paths = files['rows'][1]
    row_names = _schema(row_paths[0]).names
    row_types = {f.name: f.type for f in _schema(row_paths[0])}
    row_kinds = ka.split('rows', row_names)
    in_packet = {x for k in ka.IN_PACKET for x in row_kinds[k]}
    row_play = [x for x in row_names if x in in_packet]
    row_after = list(row_kinds['afterwards'])
    # THE ONE WALK of the rows gate: every tick's place and received nanosecond, and the whole stored row of each step line's tick
    wanted = set(step_pos.tolist())
    order = [RECEIVED] + [x for x in row_names if x != RECEIVED]
    walks = [order[i:i + ROW_COLUMNS_PER_WALK] for i in range(0, len(order), ROW_COLUMNS_PER_WALK)]
    where = {x: (w, j) for w, cols in enumerate(walks) for j, x in enumerate(cols)}
    pos_l, rec_l, held = [], [], []
    for w, cols in enumerate(walks):
        held.append({})
        for p, vals in tape.rows_for_calculations(rows_folder, trade_day, cols):
            if w == 0:
                pos_l.append(p)
                rec_l.append(vals[0])
            if p in wanted:
                held[w][p] = vals
    tpos, trec = np.array(pos_l, np.int64), np.array(rec_l, np.int64)
    del pos_l, rec_l
    checks.need(len(tpos) and bool(np.all(np.diff(trec) >= 0)), 'the received time goes backwards')
    at = np.searchsorted(tpos, step_pos)
    checks.need(bool(np.all(at < len(tpos))) and bool(np.all(tpos[np.minimum(at, len(tpos) - 1)] == step_pos)),
                'a step line\'s known_position is not a tick the rows gate passes')
    # THE LEAKAGE RULE for the step line's own values: its own key (known place, known received nanosecond) against its row's
    later = (step_rec > trec[at]) | ((step_rec == trec[at]) & (step_pos > tpos[at]))
    checks.need(not later.any(), f'LEAKAGE: step_line: step line {int(np.argmax(later))} has a known key later than the row of its '
                'tick; nothing is written')
    # and for the row's values: the row's own key (the place the gate gave, the received nanosecond the row holds) against the step's
    row_rec = np.array([held[0][int(p)][0] for p in step_pos], np.int64)
    later = (row_rec > step_rec) | ((row_rec == step_rec) & (tpos[at] > step_pos))
    checks.need(not later.any(), f'LEAKAGE: rows: the row of step line {int(np.argmax(later))} was received later than the step '
                'line\'s known key; nothing is written')

    # what each layer is, once
    plan, not_laid, kept_after, out_cols = [], {}, {}, {}
    for name, (kind, paths) in sorted(files.items()):
        if name == 'rows':
            continue
        if kind not in ('parquet', 'jsonl'):
            not_laid[name] = f'not a row file ({kind}, {len(paths)} files)'
            continue
        try:
            ka.split(name, _schema(paths[0]).names)
            entry = ka.placing_entry(name)
        except ka.KnownAtError as e:
            not_laid[name] = f'the known-at table does not place it: {e}'
            continue
        rows_in = sum(_num_rows(p) for p in paths)
        by_kind = ka.split(name, _schema(paths[0]).names)
        if by_kind['out']:
            out_cols[name] = by_kind['out']
        if entry is None:
            kept_after[name] = dict(columns=by_kind['afterwards'], rows=rows_in, reason='every column is kept afterwards or out; no '
                                    'stored column ties the layer to a tick, so it is not laid beside a step')
            not_laid[name] = f'no entry places it at a tick (every column afterwards or out); {rows_in} rows'
            continue
        plan.append((name, paths, entry, rows_in))
    standing_plan, standing_not_laid = [], {}
    for name, spec in STANDING.items():
        if name in files:
            standing_plan.append((name, spec, files[name][1]))
        else:
            standing_not_laid[name] = 'standing not laid: the layer is not among the stored files'
    for name, why in NOT_STANDING.items():
        if name in files:
            standing_not_laid[name] = why

    # the table, a part of step lines at a time
    out.mkdir(parents=True, exist_ok=True)
    target = out / f'research-steps-{day}.parquet'
    partial = out / f'research-steps-{day}.parquet.partial'
    writer, counts = None, Counts()
    laid, standing_laid = {}, {}
    leak_layers, leak_standing = collections.Counter(), collections.Counter()
    names = None
    try:
        for a in range(0, n, STEPS_IN_A_PART):
            sl = slice(a, min(n, a + STEPS_IN_A_PART))
            part_chosen = chosen[sl]
            ticks_of_steps = at[sl].tolist()
            wanted_ticks = np.unique(at[sl])
            in_play, after_cols = {}, {}
            for name in lines['names']:
                in_play[f'step_line.{name}'] = _arrow([c[name][k] for k, _, _ in part_chosen], lines['types'][name], False)
            for group, tgt in ((row_play, 'rows'), (row_after, 'after.rows')):
                for x in group:
                    w, j = where[x]
                    (in_play if tgt == 'rows' else after_cols)[f'{tgt}.{x}'] = _arrow(
                        [held[w][int(p)][j] for p in step_pos[sl]], row_types[x], False)
            for name, paths, entry, rows_in in plan:
                L = Layer(name, paths, wanted_ticks, tpos, trec)
                for col, vals in L.values(L.in_play):
                    in_play[f'{name}.{col}'] = _arrow(L.per_step(vals, ticks_of_steps), L.types[col], L.listed)
                for col, vals in L.values(L.after):
                    after_cols[f'after.{name}.{col}'] = _arrow(L.per_step(vals, ticks_of_steps), L.types[col], L.listed)
                leak_layers[name] += L.checked
                if name not in laid:         # what is said of the whole layer is said once
                    laid[name] = dict(kind=entry['kind'], time=entry['time'], position=entry['pos'], strict=entry['strict'],
                                      rows_in_layer=rows_in, rows_with_no_time=L.empty_time,
                                      **({'rows_at_a_place_the_gate_leaves_out': L.left_out} if entry['kind'] == 'tick'
                                         else {'rows_not_known_by_the_last_tick': L.unplaced}),
                                      one_value_or_a_list='a list' if L.listed else 'one value', in_play_columns=len(L.in_play),
                                      afterwards_columns=len(L.after), files=len(paths))
                    if L.after:
                        kept_after[name] = dict(columns=L.after, rows=rows_in,
                                                reason='kept afterwards by the known-at table, read on its own')
            for name, spec, paths in standing_plan:
                S = Standing(name, spec, paths, wanted_ticks, tpos, trec)
                for col, vals in S.values(S.in_play):
                    in_play[f'standing.{name}.{col}'] = _arrow(S.per_step(vals, ticks_of_steps), S.types[col], True)
                leak_standing[name] += S.pairs
                if name not in standing_laid:
                    standing_laid[name] = dict(items_in_layer=S.items_in_layer, items_with_no_opening_key=S.no_key,
                                               columns=list(S.in_play), opened_by=spec['open_key'], closed_by=spec['close_key'])
            after_cols['after.steps_left'] = _arrow([x for _, x, _ in part_chosen], pa.int64(), False)
            after_cols['after.next'] = _arrow([w for _, _, w in part_chosen], pa.string(), False)
            # the in-play group and the afterwards group stay apart
            checks.need(not set(in_play) & set(after_cols) and all(k.startswith('after.') for k in after_cols)
                        and not any(k.startswith('after.') for k in in_play), 'the afterwards group is in the in-play group')
            if names is None:
                names = sorted(in_play, key=lambda k: (k.split('.')[0] not in ('step_line', 'rows'),)) + \
                    sorted(after_cols, key=lambda k: (k in ('after.steps_left', 'after.next'), k))
            table = pa.Table.from_arrays([in_play.get(k, after_cols.get(k)) for k in names], names=names)
            checks.need(table.num_rows == len(part_chosen), 'the lines written differ from the step lines read')
            if writer is None:
                writer = pq.ParquetWriter(partial, table.schema, compression='zstd')
            writer.write_table(table)
            counts.add(in_play, part_chosen, c)
            del in_play, after_cols, table
        writer.close()
        writer = None
        partial.rename(target)
    except BaseException:
        if writer is not None:
            writer.close()
        partial.unlink(missing_ok=True)
        raise
    for name, k in leak_layers.items():
        laid[name]['rows_laid_at_a_step'] = k
    laid['rows'] = dict(kind='tick', position=POSITION, rows_laid_at_a_step=int(len(np.unique(at))), in_play_columns=len(row_play),
                        afterwards_columns=len(row_after), one_value_or_a_list='one value', files=len(row_paths))
    for name, k in leak_standing.items():
        standing_laid[name]['items_laid_at_a_step'] = k
    n_after = sum(1 for k in names if k.startswith('after.'))
    receipt = dict(
        what='ROOT research steps: for every stored step line, the row of its tick as it stands, and the steps left only afterwards',
        trade_day=trade_day.isoformat(), code_commit=_commit(), known_at_source_commit=ka.SOURCE_COMMIT,
        step_lines_in_the_stored_table=left['stored'], step_lines_the_plan_says=expected, step_lines_written=n,
        only_the_first=first, steps_in_a_part=STEPS_IN_A_PART, rows_gate_walks=len(walks), moves_with_a_closing_line=left['moves_ended'],
        step_lines_with_no_closing_line=sum(1 for _, x, _ in left['lines'] if x is None),
        columns_written=len(names), in_play_columns=len(names) - n_after, afterwards_columns=n_after,
        layers_laid=laid, standing_laid=standing_laid, standing_not_laid=standing_not_laid, layers_not_laid=not_laid,
        afterwards_kept=kept_after, out_not_written=out_cols,
        leakage=dict(rule='every value laid in play: its own placing key (place and received nanosecond) compared with the step\'s; '
                          'the run stops, writing nothing, if one is later',
                     lines_checked=n, values_checked=2 * n + sum(leak_layers.values()) + sum(leak_standing.values()),
                     result='no value later than its step',
                     by_group=dict(step_line=n, rows=n, layers=dict(leak_layers), standing=dict(leak_standing))),
        counts=counts.result(), files=[dict(path=target.name, bytes=target.stat().st_size, sha256=_sha256(target),
                                            source='root.research_steps over the stored files of the trade day')],
        seconds=round(time.monotonic() - started, 1))
    (out / f'RESEARCH-STEPS-{day}.json').write_text(json.dumps(receipt, indent=1, default=str))
    return receipt


def main():
    ap = argparse.ArgumentParser(description='Ticket 48: for every stored step line, the row of its tick as it stands')
    ap.add_argument('trade_day')
    ap.add_argument('--rows', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--first', type=int, help='a check only: the first N step lines; refused above %d without --whole' % CHECK_LIMIT)
    ap.add_argument('--row-columns-per-walk', type=int, help='walk the rows gate again for each this-many columns (default: once, all 408)')
    ap.add_argument('--whole', action='store_true', help='allow --first above the check limit')
    a = ap.parse_args()
    if a.first is not None and a.first > CHECK_LIMIT and not a.whole:
        raise SystemExit(f'--first {a.first} is above the check limit {CHECK_LIMIT}: it needs --whole')
    if a.row_columns_per_walk:
        globals()['ROW_COLUMNS_PER_WALK'] = a.row_columns_per_walk
    receipt = run(parse_trade_day(a.trade_day), a.rows, a.out, a.first)
    print(json.dumps({k: receipt[k] for k in ('trade_day', 'step_lines_in_the_stored_table', 'step_lines_written',
                                              'columns_written', 'leakage', 'seconds')}, indent=1))


if __name__ == '__main__':
    main()
