"""ROOT, ticket 50: THE COLUMNS OF A TICK THAT ARE KNOWN ONLY AFTERWARDS, lined up row for row with the trade day's stored sheet.

Greg, 2026-11-30: "Can't we use the excel sheet as the table and just add columns?" The sheet (`rows-<day>-partNNN.parquet`) is already
one row for every tick, and the other per-tick tables line up with it. This program writes ONLY what the sheet does not have, as one
more table in the sheet's own order and part by part:

  after.position_on_tape, after.received_time_ns   the sheet row's own position and received nanosecond (to lay the two side by side)
  after.<quote>.next_change_direction              for `best_bid` and `best_ask` each: up, down, `changed to or from no quote`, or
                                                   `none inside the table` (`none inside the stretch` when a stretch is named)
  after.<quote>.next_change_received_time_ns       the received time of that change
  after.<quote>.next_change_ticks_between          the ticks that lie strictly between this tick and that change
  after.move_in_progress_on_<quote>.next_line / _received_time_ns / _ticks_between
                                                   for each run of that quote in progress at the tick (the stored move-steps facts):
                                                   whether its next line is a `step` or its end (`ended`), the same, bounded alike

KNOWN ONLY AFTERWARDS: the output never sits in the trade day's folder (the paper test's feeder takes every file there as a stored
layer): an --out inside --rows is refused, every column begins `after.`, every file begins `after-ticks-`. The stored rows are read
only through the rows gate (`root.tape.rows_for_calculations`), so the table holds the ticks the gate passes: where the sheet holds
rows the gate leaves out (the 17:00 to 18:00 stretches, the Sunday start-up) the two tables are joined by position, not by row number.
One file for each sheet part, holding the ticks of that part; one part is built and written at a time.

    python3 -m root.research_after 20231002 --rows <the stored files of the trade day> --out <a folder outside it>
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from root import checks, tape
from root.calendar import parse_trade_day
from root.research_steps import ENDED, KNOWN, RECEIVED, STEP, _pq, placing_tick, read_steps

QUOTES = {'best_bid': 'run of the best bid', 'best_ask': 'run of the best ask'}
TO_OR_FROM_NO_QUOTE = 'changed to or from no quote'
NO_BOUND = 1 << 62


def none_word(stretch: bool) -> str:
    return 'none inside the stretch' if stretch else 'none inside the table'


def next_change(values: list) -> tuple:
    """Over the table's own ticks only: (index of the tick of each tick's quote's NEXT change, -1 where none; a direction code:
    0 none, 1 up, 2 down, 3 changed to or from no quote). A value is compared as stored; no quote and not-a-number are the same."""
    v = np.array([np.nan if x is None else float(x) for x in values], np.float64)
    isn, n = np.isnan(v), len(v)
    chg = np.zeros(n, bool)
    if n > 1:
        chg[:-1] = ((v[1:] != v[:-1]) & ~(isn[1:] & isn[:-1])) | (isn[1:] != isn[:-1])
    cand = np.where(chg, np.arange(n) + 1, NO_BOUND)
    nxt = np.minimum.accumulate(cand[::-1])[::-1]
    have = nxt < NO_BOUND
    j = np.where(have, nxt, 0)
    both = have & ~isn & ~isn[j]
    code = np.where(~have, 0, np.where(both, np.where(v[j] > v, 1, 2), 3)).astype(np.int8)
    return np.where(have, nxt, -1).astype(np.int64), code


def runs_of_a_quote(lines: dict, move: str, tpos: np.ndarray, trec: np.ndarray, to_ns: int) -> tuple:
    """(the runs, how many stored lines of this move were left out for no received time). The stored runs of one quote (a run = the lines of one `move`, `direction`, `move_start_position`), each as (first tick it is in
    progress at, tick it ends at (exclusive), the kinds of its later lines, their received ns, the ticks they are known at), in stored
    order. In progress at a tick: its first step line is known at or before the tick and its closing line is not. A line not known
    by the last tick (the bound) has the tick index len(tpos)."""
    c = lines['columns']
    items, no_time = {}, 0
    for k in range(len(c['fact'])):
        if c['move'][k] != move:
            continue
        if c['known_received_time_ns'][k] is None:
            no_time += 1                    # no place in time: it cannot be laid at a tick; it is counted in the receipt
            continue
        d = items.setdefault((c['move'][k], c['direction'][k], c['move_start_position'][k]), dict(open=None, later=[]))
        if c['fact'][k] == STEP and c['step'][k] == 1:
            d['open'] = k
        else:
            d['later'].append(k)
    runs, n = [], len(tpos)

    def tick(k):
        return int(placing_tick(KNOWN, np.array([c['known_received_time_ns'][k]], np.int64),
                                np.array([c['known_position'][k]], np.int64), tpos, trec)[0])
    for d in items.values():
        o = d['open']
        if o is None or c['known_received_time_ns'][o] >= to_ns:
            continue
        later = sorted(d['later'], key=lambda k: (c['known_received_time_ns'][k], c['known_position'][k]))
        ended = [k for k in later if c['fact'][k] == ENDED]
        line_tick = np.array([tick(k) if c['known_received_time_ns'][k] < to_ns else n for k in later], np.int64)
        runs.append((tick(o), min(tick(ended[0]) if ended else n, n), [c['fact'][k] for k in later],
                     [c['known_received_time_ns'][k] for k in later], line_tick))
    return runs, no_time


def runs_in_progress(runs: list, a: int, b: int, n: int, word: str) -> list:
    """For the ticks a up to b (indices of the tape): for each, the list of (next line's kind, its received ns, index of its tick) of
    every run in progress there, in stored order; None where no run is in progress. The next line is the first later line of the run."""
    out = [None] * (b - a)
    for lo, hi, kinds, recs, line_tick in runs:
        i0, i1 = max(lo, a), min(hi, b)
        if i0 >= i1:
            continue
        js = np.searchsorted(line_tick, np.arange(i0, i1), 'right').tolist()
        for i, j in zip(range(i0, i1), js):
            e = (kinds[j], recs[j], int(line_tick[j])) if j < len(kinds) and line_tick[j] < n else (word, None, None)
            if out[i - a] is None:
                out[i - a] = []
            out[i - a].append(e)
    return out


def sheet_part_starts(rows_folder: Path, trade_day) -> tuple:
    """(the stored sheet's part files, the first position on the tape of each), from the files' own column statistics."""
    pq = _pq()
    files = tape.stored_row_files(rows_folder, trade_day)
    starts = []
    for path in files:
        f = pq.ParquetFile(path)
        i = f.schema_arrow.get_field_index(tape.ROW_POSITION)
        lows = [f.metadata.row_group(g).column(i).statistics for g in range(f.num_row_groups)]
        starts.append(min(s.min for s in lows) if all(s is not None and s.has_min_max for s in lows)
                      else int(min(pq.read_table(path, columns=[tape.ROW_POSITION]).column(0).to_pylist())))
    checks.need(starts == sorted(starts), 'the stored sheet\'s parts are out of tape order')
    return files, starts


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def run(trade_day, rows_folder: Path, out: Path, from_ns=None, to_ns=None, expect_rows=None) -> dict:
    """One file of `after.` columns for each part of the sheet, for every tick the gate passes (the trade day whole, or the stretch
    from_ns <= received < to_ns when it is named). Bounded at the end of what is made."""
    import pyarrow as pa
    pq = _pq()
    started = time.monotonic()
    rows_folder, out = Path(rows_folder).resolve(), Path(out).resolve()
    checks.need(out != rows_folder and rows_folder not in out.parents,
                f'--out {out} is inside --rows {rows_folder}: what is known only afterwards never sits in the trade day\'s folder; '
                'nothing is written')
    stretch = from_ns is not None or to_ns is not None
    word = none_word(stretch)
    lo_ns, hi_ns = (from_ns if from_ns is not None else 0), (to_ns if to_ns is not None else NO_BOUND)
    day = f'{trade_day:%Y%m%d}'
    lines = read_steps(rows_folder, day)
    files, starts = sheet_part_starts(rows_folder, trade_day)
    pos_l, rec_l, quote_l = [], [], {q: [] for q in QUOTES}
    for p, vals in tape.rows_for_calculations(rows_folder, trade_day, [RECEIVED, *QUOTES]):
        if vals[0] >= hi_ns:
            break                                   # nothing from here is kept
        pos_l.append(p)
        rec_l.append(vals[0])
        for q, x in zip(QUOTES, vals[1:]):
            quote_l[q].append(x)
    tpos, trec = np.array(pos_l, np.int64), np.array(rec_l, np.int64)
    del pos_l, rec_l
    checks.need(len(tpos) and bool(np.all(np.diff(trec) >= 0)), 'the received time goes backwards')
    s_lo = int(np.searchsorted(trec, lo_ns, 'left'))
    n = len(tpos) - s_lo
    checks.need(n > 0, 'no tick of the rows gate is in the table')
    checks.need(expect_rows is None or n == expect_rows, f'the table holds {n} rows; {expect_rows} were expected: nothing is written')
    nxt, code = {}, {}
    for q in QUOTES:
        nxt[q], code[q] = next_change(quote_l[q][s_lo:])
    del quote_l
    made = {q: runs_of_a_quote(lines, move, tpos, trec, hi_ns) for q, move in QUOTES.items()}
    runs, no_time = {q: m[0] for q, m in made.items()}, {q: m[1] for q, m in made.items()}
    out.mkdir(parents=True, exist_ok=True)
    cuts = [int(np.searchsorted(tpos, s, 'left')) for s in starts] + [len(tpos)]
    words = np.array([word, 'up', 'down', TO_OR_FROM_NO_QUOTE], object)
    written, done = [], []
    try:
        for k, path in enumerate(files):
            ia, ib = max(cuts[k], s_lo), cuts[k + 1]
            if ia >= ib:
                continue
            a, m = ia - s_lo, ib - ia
            cols = {'after.position_on_tape': pa.array(tpos[ia:ib].tolist(), pa.int64()),
                    'after.received_time_ns': pa.array(trec[ia:ib].tolist(), pa.int64())}
            for q in QUOTES:
                nx = nxt[q][a:a + m].tolist()
                cols[f'after.{q}.next_change_direction'] = pa.array(words[code[q][a:a + m]].tolist(), pa.string())
                cols[f'after.{q}.next_change_received_time_ns'] = pa.array([int(trec[s_lo + x]) if x >= 0 else None for x in nx], pa.int64())
                cols[f'after.{q}.next_change_ticks_between'] = pa.array([x - (a + i) - 1 if x >= 0 else None for i, x in enumerate(nx)],
                                                                         pa.int64())
                mine = runs_in_progress(runs[q], ia, ib, len(tpos), word)
                col = f'after.move_in_progress_on_{q}'
                cols[f'{col}.next_line'] = pa.array([[x[0] for x in r] if r else None for r in mine], pa.list_(pa.string()))
                cols[f'{col}.next_line_received_time_ns'] = pa.array([[x[1] for x in r] if r else None for r in mine], pa.list_(pa.int64()))
                cols[f'{col}.next_line_ticks_between'] = pa.array(
                    [[None if x[2] is None else x[2] - (ia + i) - 1 for x in r] if r else None for i, r in enumerate(mine)],
                    pa.list_(pa.int64()))
            checks.need(all(c.startswith('after.') for c in cols), 'a column does not begin `after.`')
            target = out / f'after-ticks-{day}-part{k:03d}.parquet'
            done.append(target)
            pq.write_table(pa.table(cols), target, compression='zstd')
            written.append(dict(path=target.name, rows=m, bytes=target.stat().st_size, sha256=_sha256(target),
                                source='root.research_after over the stored files of the trade day', sheet_part=path.name))
            del cols, mine
    except BaseException:
        for target in done:
            target.unlink(missing_ok=True)
        raise
    receipt = dict(what='ROOT research after: the columns of a tick known only afterwards, lined up with the sheet by position',
                   trade_day=trade_day.isoformat(), from_ns=from_ns, to_ns=to_ns,
                   table='the stretch: from_ns <= received < to_ns' if stretch else 'the trade day whole',
                   rows_written=n,
                   ticks_between_counts='the ticks the rows gate passes that lie strictly between this tick and the one it is '
                                        'counted to (neither end counted); sheet rows the gate leaves out are not counted: ticks, '
                                        'not sheet rows',
                   step_facts_left_out_for_no_received_time=no_time,
                   step_facts_left_out_reason='a stored line of the quote\'s run with no received time has no place in time, so it is '
                                              'not laid at a tick; each is counted here by quote, none is dropped without a count',
                   ticks_walked_before_the_stretch=s_lo, files=written, seconds=round(time.monotonic() - started, 1))
    (out / f'after-ticks-RECEIPT-{day}.json').write_text(json.dumps(receipt, indent=1, default=str))
    return receipt


def main():
    ap = argparse.ArgumentParser(description='Ticket 50: the columns of a tick known only afterwards, beside the sheet')
    ap.add_argument('trade_day')
    ap.add_argument('--rows', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True, help='a folder OUTSIDE --rows')
    ap.add_argument('--from-ns', type=int, help='a stretch\'s first nanosecond (none: the trade day whole)')
    ap.add_argument('--to-ns', type=int, help='the first nanosecond after a stretch (none: the trade day whole)')
    ap.add_argument('--expect-rows', type=int, help='stop, writing nothing, if the table would hold another count of rows')
    a = ap.parse_args()
    r = run(parse_trade_day(a.trade_day), a.rows, a.out, a.from_ns, a.to_ns, a.expect_rows)
    print(json.dumps({k: r.get(k) for k in ('trade_day', 'table', 'rows_written', 'seconds')} | dict(files=len(r['files'])), indent=1))


if __name__ == '__main__':
    main()
