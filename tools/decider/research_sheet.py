"""MANY COLUMNS TOGETHER, LAID ON THE DAILY FILES THEMSELVES (tickets 48 and 50).

Greg, 2026-11-30: "All of the data to do the research is right there and we could just add columns for the research
results." On the step lines alone (one line a step) no column and no few columns part a step the move went on from a
step it ended at; the result is made on the ticks between. So here EVERY TICK of a trade day is a row, and every
stored layer that is lined up with the daily files (the same row count, part for part: found by row count and named in
the receipt) is read at the tick.

P1  A READING OF EVERY COLUMN AT THE TICK, as small integer codes with their word lists: a word as itself, a number as
    its side of zero, none as none (tools/decider/research_read.py); each mirrored pair as which is larger, each
    amount also as its change since the tick before (tools/decider/research_changes.py: rose, fell, the same). Every
    column has a line in the kept disposition list: laid, or not laid with its reason. One part at a time.
P2  THE CELLS AND THE RESULT. For each quote (best bid, best ask): one cell for each direction of the run in progress
    on it at the tick, result = that run's next line (`step` the move went on, `ended`), and the quote whole, result =
    the direction of its next change (up, down). A tick with no run in progress, with no result inside the table, or
    in another named case is counted in its own named group; none is dropped.
    A UNIT is a run and the next line it waits for: the ticks of one unit share one result (the ticks of one RUN do not:
    a run's ticks before its second line wait for a `step`, those after its last step for the `ended`). Every count is
    given by tick, by unit and by run.
P3  ONE COLUMN AT A TIME: for each cell, column and reading, the ticks, units and runs of each result.
P4  MANY COLUMNS TOGETHER: in each cell the column that leaves the fewest ticks on the smaller side of their groups,
    then the next given those taken, to --depth columns (a bound on the work, written in the output as such). Every
    group of joint readings with its counts. Ties go to the daily files' column order. A column that reads differently
    on more than half of a cell's ticks is a name of the tick and is not taken (listed in the receipt).
P5  THE GUARD: the same taking with the units' results slid along the cell's units in time order, --slides evenly spaced
    slides, each its own line. Slide 0 is the real results.
P6  --lay-groups: the groups of another trade day's file counted on this trade day, beside that trade day's counts.
P7  THE COLUMNS ADDED TO THE DAILY FILES, two files for each part, in the daily files' order: (a)
    `calc-research_together-<day>-partNNN.parquet` (`position_on_tape`, each cell's joint reading at each depth, as it stands at
    the tick: no result, no `after.` column; placed beside the rows) and (b) `after-ticks-research-<day>-partNNN.parquet`
    (`after.position_on_tape` and each cell's result `after.research.<quote>.<run|whole>.result`: known only afterwards;
    placed in `afterwards/`). An --out inside --rows (or --after) is refused.

Nothing is averaged, pooled, smoothed, capped, ranked or dropped without a count. PROVISIONAL AND GROSS. Stored files
only; ticks reach this program only through the rows gate (root.tape.rows_for_calculations).

    python3 -m tools.decider.research_sheet <day> --rows <the stored files> --after <the after-ticks folder> --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import io
import itertools
import json
import re
import resource
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from root import checks, tape
from root.calendar import parse_trade_day
from tools.decider import research_changes as rc
from tools.decider import research_read as rr

NONE = rr.NONE
SIGN_WORDS = [NONE, rr.BELOW, rr.ZERO, rr.ABOVE]
FIRST_TICK = "(the first tick)"
CHANGE_WORDS = [NONE, FIRST_TICK, "rose", "fell", "the same"]
LARGER_WORDS = [NONE, "the first larger", "the second larger", "the same"]
SOURCE = "tools.decider.research_sheet over the daily files of the trade day"

NO_RUN = "no run in progress at the tick"
NO_RESULT = "no result inside the table"
MANY_RUNS = "more than one run in progress at the tick"
RUN_NO_LINE = "a run in the stored run columns and no next line stored"
LINE_NO_RUN = "a next line stored and no run in the stored run columns"
NO_QUOTE = "the quote changed to or from no quote"
NO_AFTER_TICK = "no after row for the tick"
TURN_SHOWN = 5                      # at each turn of P4 the column taken and the next four, in the order the turn ranked them
CANNOT_SHOW = ("what a slide cannot show: every real move has exactly one ended line (its last step) and the steps before it "
               "went on; a slide breaks that pattern, so a reading that stays the same through a whole move can part slid "
               "results and can never part real ones. A slide shows only how easily the same counts of results part on "
               "the same ticks; the comparison that carries weight is the same joint readings counted on another trade day "
               "(--lay-groups, one or several groups files; --lay-only to skip this day's own taking).")
QUOTES = ("best_bid", "best_ask")
RUN_COLUMNS = {"best_bid": ("bid_run_direction", "bid_run_start_position"),
               "best_ask": ("ask_run_direction", "ask_run_start_position")}
RUN_TABLE = "calc-quote_runs"
DAILY = "rows"
RESULT_WORDS = {"run": ("step", "ended"), "whole": ("up", "down")}


# ------------------------------------------------------------------------------------------------ the stored files
def find_tables(rows_folder: Path, day: str):
    """(the daily files' parts, the lined-up tables {name: parts}, what was left out and why). A lined-up table has the
    daily files' number of parts and the same row count in every part."""
    rows_folder = Path(rows_folder)
    pat = re.compile(r"^(.*)-%s-part(\d+)\.parquet$" % day)
    by = collections.defaultdict(list)
    for p in sorted(rows_folder.glob("*.parquet")):
        m = pat.match(p.name)
        if m:
            by[m.group(1)].append(p)
    checks.need(DAILY in by, "no daily files of trade day %s in %s" % (day, rows_folder))
    count = lambda ps: [pq.ParquetFile(p).metadata.num_rows for p in ps]
    want = count(by[DAILY])
    tables, left = {}, []
    for name in sorted(by):
        have = count(by[name])
        if name != DAILY and have == want:
            tables[name] = by[name]
        elif name != DAILY:
            left.append(dict(table=name, part_rows=have, why="its row counts %s are not the daily files' %s" % (have, want)))
    for p in sorted(rows_folder.rglob("*.parquet")):
        if not pat.match(p.name):
            n = pq.ParquetFile(p).metadata.num_rows
            left.append(dict(table=str(p.relative_to(rows_folder)), part_rows=[n],
                             why="one file of %d rows: not part for part with the daily files (%s)" % (n, want)))
    return by[DAILY], tables, left


def _read_rows(path, upto):
    pf = pq.ParquetFile(path)
    if upto is None or upto >= pf.metadata.num_rows:
        return pf.read()
    got, n = [], 0
    for batch in pf.iter_batches(batch_size=upto):
        got.append(batch)
        n += batch.num_rows
        if n >= upto:
            break
    return pa.Table.from_batches(got).slice(0, upto)


class Column:
    """One reading, held as integer codes (one per tick) with their word list."""

    def __init__(self, name, table, source, read_as, kind):
        self.name, self.table, self.source, self.read_as, self.kind = name, table, source, read_as, kind
        self.type = ""
        self.parts, self.words, self.wmap = [], [NONE], {NONE: 0}
        self.ever_below = False
        self.codes = None
        self.why = ""

    def code_of(self, word):
        c = self.wmap.get(word)
        if c is None:
            c = self.wmap[word] = len(self.words)
            self.words.append(word)
        return c

    def finish(self):
        if self.parts:
            allc = np.concatenate(self.parts)
            top = len(self.words)
            self.codes = allc.astype(np.int8 if top < 127 else np.int16 if top < 32000 else np.int32)
        self.parts = []
        self.wmap = {w: i for i, w in enumerate(self.words)}


def _numeric(arr):
    valid = np.asarray(arr.is_valid().to_numpy(zero_copy_only=False), bool)
    if pa.types.is_floating(arr.type):
        vals = arr.fill_null(np.nan).to_numpy(zero_copy_only=False)
        valid &= ~np.isnan(vals)
    else:
        vals = arr.fill_null(0).to_numpy(zero_copy_only=False)
    return vals, valid


def _sign_codes(vals, valid):
    return np.where(~valid, 0, np.where(vals < 0, 1, np.where(vals == 0, 2, 3))).astype(np.int8)


def _word_codes(col: Column, arr):
    enc = pc.dictionary_encode(arr)
    dic = enc.dictionary.to_pylist()
    glob = np.array([col.code_of(rr._word(v)) for v in dic] + [0], np.int64)
    idx = np.asarray(enc.indices.fill_null(-1).to_numpy(zero_copy_only=False), np.int64)
    return glob[idx]


def read_columns(rows_folder, day, first_ticks=None, positions=None):
    """P1: every column of the daily files and of every lined-up table read at every tick of the rows gate. Returns a dict
    with the ticks' positions, the readings in the daily files' column order, the raw run columns and the receipt parts."""
    trade_day = parse_trade_day(day)
    daily, tables, left = find_tables(rows_folder, day)
    gate = (p for p, _v in tape.rows_for_calculations(rows_folder, trade_day, []))
    gp = np.fromiter(gate if first_ticks is None else itertools.islice(gate, first_ticks), np.int64)
    checks.need(len(gp) > 0, "the rows gate passes no tick")
    if positions is not None:                           # only the ticks asked for, each with the tick before it (for its change)
        pos = np.unique(np.asarray(positions, np.int64))
        j = np.searchsorted(gp, pos)
        checks.need(bool(np.all(j < len(gp))) and np.array_equal(gp[np.minimum(j, len(gp) - 1)], pos),
                    "a position asked for is not a tick of the rows gate")
        gp = np.unique(np.concatenate([pos, gp[np.maximum(j - 1, 0)]]))
    N = len(gp)
    order = [DAILY] + list(tables)
    files = {DAILY: daily, **tables}
    cols = collections.OrderedDict()                    # full name -> Column, in the daily files' column order
    carry = {}                                          # full name -> (value, valid) of the last tick of the part before
    pairs_made = []
    raw_start = {q: [] for q in QUOTES}
    part_ranges = []
    at = 0
    for k, dpath in enumerate(daily):
        pos_all = pq.read_table(dpath, columns=[tape.ROW_POSITION]).column(0).to_numpy()
        j = np.searchsorted(gp, pos_all)
        mask = (j < N) & (gp[np.minimum(j, N - 1)] == pos_all)
        idx = np.nonzero(mask)[0]
        if len(idx) == 0:
            part_ranges.append((dpath.name, at, at))
            continue
        upto = int(idx[-1]) + 1
        m = len(idx)
        checks.need(np.array_equal(pos_all[idx], gp[at:at + m]), "the gated ticks of part %d are not in tape order" % k)
        for tname in order:
            tbl = _read_rows(files[tname][k], upto)
            if tname != DAILY:
                p2 = tbl.column(tape.ROW_POSITION).to_numpy()[idx]
                checks.need(np.array_equal(p2, pos_all[idx]), "%s part %d is not lined up with the daily files by position" % (tname, k))
            tbl = tbl.take(pa.array(idx))
            raw = {}
            for field in tbl.schema:
                full = "%s.%s" % (tname, field.name)
                arr = tbl.column(field.name).combine_chunks()
                t = field.type
                if full not in cols:
                    cols[full] = Column(full, tname, field.name, "", "base")
                    cols[full].type = str(t)
                c = cols[full]
                if pa.types.is_integer(t) or pa.types.is_floating(t):
                    vals, valid = _numeric(arr)
                    raw[full] = (vals, valid)
                    c.read_as = "a sign"
                    c.ever_below = c.ever_below or bool(np.any(valid & (vals < 0)))
                    c.parts.append(_sign_codes(vals, valid))
                    c.words = list(SIGN_WORDS)
                    ch = cols.setdefault("change since the tick before: " + full,
                                         Column("change since the tick before: " + full, tname, field.name,
                                                "its change since the tick before", "change"))
                    ch.type = str(t)
                    ch.words = list(CHANGE_WORDS)
                    pv, pvalid = carry.get(full, (None, None))
                    prev_v = np.concatenate([[vals[0] if pv is None else pv], vals[:-1]])
                    prev_ok = np.concatenate([[False if pv is None else pvalid], valid[:-1]])
                    code = np.where(~valid | ~prev_ok, 0, np.where(vals > prev_v, 2, np.where(vals < prev_v, 3, 4))).astype(np.int8)
                    if pv is None:                      # the first tick of the run has no tick before
                        code[0] = 1
                    ch.parts.append(code)
                    carry[full] = (vals[-1], bool(valid[-1]))
                elif pa.types.is_string(t) or pa.types.is_large_string(t) or pa.types.is_boolean(t):
                    c.read_as = "a word" if not pa.types.is_boolean(t) else "a side (true or false)"
                    c.parts.append(_word_codes(c, arr))
                else:
                    c.read_as = ""
                    c.why = "not a word, a side or a sign (its type is %s)" % t
            for q in QUOTES:
                if tname == RUN_TABLE:
                    raw_start[q].append(np.where(raw["%s.%s" % (tname, RUN_COLUMNS[q][1])][1],
                                                 raw["%s.%s" % (tname, RUN_COLUMNS[q][1])][0], -1).astype(np.int64))
            # the mirrored pairs of this table
            names = [n for n in raw]
            for a in names:
                b = rc._other_side(a)
                if b in raw:
                    pn = "which is larger: %s against %s" % (a, b)
                    if pn not in cols:
                        cols[pn] = Column(pn, tname, a, "which is larger", "pair")
                        cols[pn].words = list(LARGER_WORDS)
                        pairs_made.append((a, b))
                    (x, xv), (y, yv) = raw[a], raw[b]
                    cols[pn].parts.append(np.where(~xv | ~yv, 0, np.where(x > y, 1, np.where(x < y, 2, 3))).astype(np.int8))
            del raw, tbl
        part_ranges.append((dpath.name, at, at + m))
        at += m
    checks.need(at == N, "the parts hold %d of the %d gated ticks" % (at, N))
    # the daily files' own order first, then the pairs, then the changes
    base = [c for c in cols.values() if c.kind == "base"]
    pair = [c for c in cols.values() if c.kind == "pair"]
    chg = [c for c in cols.values() if c.kind == "change"]
    for c in base + pair + chg:
        c.finish()
    start = {q: np.concatenate(raw_start[q]) for q in QUOTES}
    return dict(day=day, gp=gp, columns=base + pair + chg, tables=order, left_out=left, part_ranges=part_ranges,
                parts=[p.name for p in daily], run_start=start)


def dispositions(res):
    """Every column a line: laid, or not laid with its reason (the same words as research_read where the case is the same)."""
    rows = []
    for c in res["columns"]:
        n = len(res["gp"])
        if c.codes is None:
            d = ("not laid", c.read_as, "", c.why)
        else:
            present = np.nonzero(np.bincount(c.codes, minlength=len(c.words)))[0]
            distinct = len(present)
            if c.kind == "base" and c.read_as == "a sign" and not c.ever_below:
                d = ("not laid", c.read_as, distinct, "a number never below zero on any tick of the run: it holds no sign")
            elif set(present.tolist()) <= {0}:
                d = ("not laid", c.read_as, distinct, "no value on any tick of the run")
            else:
                why = "the same reading on every tick of the run: %s" % c.words[int(present[0])] if distinct == 1 else ""
                d = ("laid", c.read_as, distinct, why)
        c.laid = d[0] == "laid"
        rows.append(dict(column=c.name, table=c.table, type=c.type, kind=c.kind, disposition=d[0], read_as=d[1],
                         distinct_readings=d[2], why=d[3]))
    return rows


# ------------------------------------------------------------------------------------------------ P2 cells and results
def _dense(*arrays):
    """Dense ids by first appearance for runs of equal consecutive tuples; refuses when a tuple comes back later."""
    n = len(arrays[0])
    if n == 0:
        return np.zeros(0, np.int64)
    ch = np.zeros(n, bool)
    ch[0] = True
    for a in arrays:
        ch[1:] |= a[1:] != a[:-1]
    ids = np.cumsum(ch) - 1
    stack = np.stack([a.astype(np.int64) for a in arrays], 1)
    first = stack[ch]
    checks.need(len(np.unique(first, axis=0)) == int(ids[-1]) + 1,
                "a run or unit is interrupted by ticks of another group: its ticks are not in one stretch")
    return ids


def _after_part(after_folder, day, k, upto):
    path = Path(after_folder) / ("after-ticks-%s-part%03d.parquet" % (day, k))
    checks.need(path.exists(), "no after-ticks file %s" % path)
    return _read_rows(path, upto)


def read_after(res, after_folder):
    """The results of the tick (known only afterwards), lined up by position with the gated ticks."""
    day, gp = res["day"], res["gp"]
    N = len(gp)
    out = {}
    for q in QUOTES:
        out[q] = dict(change_word=[None] * N, change_idx=np.full(N, -1, np.int64), line_word=[None] * N,
                      line_n=np.zeros(N, np.int16), line_idx=np.full(N, -1, np.int64))
    have = np.zeros(N, bool)
    for k, (_n, a, b) in enumerate(res["part_ranges"]):
        if a == b:
            continue
        t = _after_part(after_folder, day, k, None if b - a > 1 << 30 else None)
        pos = t.column("after.position_on_tape").to_numpy()
        j = np.searchsorted(pos, gp[a:b])
        ok = (j < len(pos)) & (pos[np.minimum(j, len(pos) - 1)] == gp[a:b])
        have[a:b] = ok
        j = np.where(ok, j, 0)
        for q in QUOTES:
            d = t.column("after.%s.next_change_direction" % q).to_pylist()
            tb = t.column("after.%s.next_change_ticks_between" % q).to_pylist()
            ml = t.column("after.move_in_progress_on_%s.next_line" % q).to_pylist()
            mt = t.column("after.move_in_progress_on_%s.next_line_ticks_between" % q).to_pylist()
            o = out[q]
            for i in range(a, b):
                if not ok[i - a]:
                    continue
                r = int(j[i - a])
                o["change_word"][i] = d[r]
                if tb[r] is not None:
                    o["change_idx"][i] = i + tb[r] + 1
                lw = ml[r]
                o["line_n"][i] = 0 if lw is None else len(lw)
                if lw is not None and len(lw) >= 1:
                    o["line_word"][i] = lw[0]
                    if mt[r] and mt[r][0] is not None:
                        o["line_idx"][i] = i + mt[r][0] + 1
    res["have_after"] = have
    return out


def build_cells(res, after):
    """For each quote and each of run / whole: the cells (members, results, units, runs) and the named groups."""
    cols = {c.name: c for c in res["columns"]}
    N = len(res["gp"])
    families = []
    for q in QUOTES:
        dname = "%s.%s" % (RUN_TABLE, RUN_COLUMNS[q][0])
        checks.need(dname in cols, "the stored run columns (%s) are not among the lined-up tables" % RUN_TABLE)
        dc = cols[dname]
        dirword = np.array(dc.words, object)[dc.codes.astype(np.int64)]
        start = res["run_start"][q]
        o = after[q]
        # ---- the run in progress
        slot_names, slot_of = [], {}
        slot = np.full(N, -1, np.int64)
        result = np.full(N, -1, np.int8)
        groups = collections.OrderedDict()

        def grp(name, mask):
            if mask.any():
                groups[name] = groups.get(name, 0) + int(mask.sum())
        lw = np.array([x if x is not None else "" for x in o["line_word"]], object)
        hasdir = dirword != NONE
        have = res["have_after"]
        g_after = ~have
        g_norun = have & ~hasdir & (o["line_n"] == 0)
        g_lineonly = have & ~hasdir & (o["line_n"] > 0)
        g_many = have & hasdir & (o["line_n"] > 1)
        g_runonly = have & hasdir & (o["line_n"] == 0)
        g_ok = have & hasdir & (o["line_n"] == 1)
        g_nores = g_ok & ~((lw == "step") | (lw == "ended"))
        g_cell = g_ok & ~g_nores
        for nm, mk in ((NO_AFTER_TICK, g_after), (NO_RUN, g_norun), (LINE_NO_RUN, g_lineonly), (MANY_RUNS, g_many),
                       (RUN_NO_LINE, g_runonly), (NO_RESULT, g_nores)):
            grp(nm, mk)
        dirs = sorted(set(dirword[g_cell].tolist()))
        for d in dirs:
            slot_of[d] = len(slot_names)
            slot_names.append("%s | the run in progress | %s" % (q, d))
        for d in dirs:
            slot[g_cell & (dirword == d)] = slot_of[d]
        result[g_cell] = np.where(lw[g_cell] == "step", 0, 1)
        unit_keys = (start, np.array([slot_of.get(d, -1) for d in dirword], np.int64), o["line_idx"])
        families.append(_family(q, "run", slot, slot_names, result, unit_keys, (start, unit_keys[1]), groups, res,
                                {NO_AFTER_TICK: g_after, NO_RUN: g_norun, LINE_NO_RUN: g_lineonly, MANY_RUNS: g_many,
                                 RUN_NO_LINE: g_runonly, NO_RESULT: g_nores}))
        # ---- the quote whole
        cw = np.array([x if x is not None else "" for x in o["change_word"]], object)
        h = res["have_after"]
        masks = {NO_AFTER_TICK: ~h, NO_QUOTE: h & (cw == "changed to or from no quote"),
                 NO_RESULT: h & ((cw == "none inside the table") | (cw == "none inside the stretch"))}
        cellmask = h & ((cw == "up") | (cw == "down"))
        other = h & ~cellmask & ~masks[NO_QUOTE] & ~masks[NO_RESULT]
        if other.any():
            masks["another word of the stored next change: %s" % sorted(set(cw[other].tolist()))] = other
        slot2 = np.full(N, -1, np.int64)
        slot2[cellmask] = 0
        result2 = np.full(N, -1, np.int8)
        result2[cellmask] = np.where(cw[cellmask] == "up", 0, 1)
        key = o["change_idx"]
        families.append(_family(q, "whole", slot2, ["%s | the quote whole" % q], result2, (key,), (key,), None, res, masks))
    return families


def _family(q, kind, slot, slot_names, result, unit_keys, run_keys, groups, res, masks):
    a_word, b_word = RESULT_WORDS[kind]
    cells = []
    for s, nm in enumerate(slot_names):
        mem = np.nonzero(slot == s)[0]
        if len(mem) == 0:
            continue
        unit = _dense(*[k[mem] for k in unit_keys])
        run = _dense(*[k[mem] for k in run_keys])
        res_t = result[mem]
        U = int(unit.max()) + 1
        ures = np.zeros(U, np.int8)
        ures[unit] = res_t
        checks.need(bool(np.all(ures[unit] == res_t)), "the ticks of one unit do not share one result")
        cells.append(dict(name=nm, quote=q, kind=kind, a=a_word, b=b_word, members=mem, res=res_t.astype(np.int8), unit=unit,
                          run=run, U=U, R=int(run.max()) + 1, unit_res=ures))
    named = collections.OrderedDict((n, int(m.sum())) for n, m in masks.items() if m.any())
    group_of = np.full(len(slot), -1, np.int64)
    gnames = list(named)
    for gi, n in enumerate(gnames):
        group_of[masks[n]] = gi
    covered = (slot >= 0).sum() + sum(named.values())
    checks.need(int(covered) == len(slot), "%s %s: %d of %d ticks are in a cell or a named group" % (q, kind, covered, len(slot)))
    return dict(quote=q, kind=kind, cells=cells, slot=slot, slot_names=slot_names, result=result, group_of=group_of,
                group_names=gnames, named_groups=named)


# ------------------------------------------------------------------------------------------------ counts
def _counts(codes, K, cell, sel=None):
    """Per code: ticks a, ticks b, units a, units b, runs a, runs b. `codes`: dense codes over the cell's members."""
    r = cell["res"]
    u, run = cell["unit"], cell["run"]
    if sel is not None:
        codes, r, u, run = codes[sel], r[sel], u[sel], run[sel]
    t = np.bincount(codes * 2 + r, minlength=2 * K).reshape(K, 2)
    U, R = cell["U"], cell["R"]
    ku = np.unique(codes.astype(np.int64) * U + u)
    ub = cell["unit_res"][ku % U]
    ua = np.bincount(ku[ub == 0] // U, minlength=K)
    ubb = np.bincount(ku[ub == 1] // U, minlength=K)
    kr = np.unique((codes.astype(np.int64) * R + run) * 2 + r)
    rb = kr % 2
    kk = kr // 2 // R
    ra = np.bincount(kk[rb == 0], minlength=K)
    rbb = np.bincount(kk[rb == 1], minlength=K)
    return t[:, 0], t[:, 1], ua, ubb, ra, rbb


def _remap(col, members):
    present = np.bincount(col.codes[members], minlength=len(col.words)) > 0
    remap = (np.cumsum(present) - 1).astype(np.int64)
    return present, remap, int(present.sum())


def one_column(res, families):
    """P3, in the daily files' column order: a row for each cell, column and reading."""
    rows = []
    for c in res["columns"]:
        if not c.laid:
            continue
        for fam in families:
            for cell in fam["cells"]:
                present, remap, K = _remap(c, cell["members"])
                dense = remap[c.codes[cell["members"]]]
                t = _counts(dense, K, cell)
                words = [c.words[i] for i in np.nonzero(present)[0]]
                for i in sorted(range(K), key=lambda i: words[i]):
                    rows.append([cell["name"], c.name, words[i], cell["a"], cell["b"]] + [int(x[i]) for x in t])
    return rows


# ------------------------------------------------------------------------------------------------ P4 and P5
def slid_results(cell, shift):
    """The units' results moved `shift` units along in time order (whole units: a unit's ticks still share one result)."""
    U = cell["U"]
    return cell["unit_res"][(np.arange(U) - shift) % U][cell["unit"]]


def take(cell, cands, results, depth, want_groups=False):
    """Columns taken one after another. cands: [(column, remap, K)] in the daily files' column order."""
    mem = cell["members"]
    n = len(mem)
    b = results.astype(bool)
    act = np.arange(n)
    joint = np.zeros(n, np.int64)
    jn = 1
    wrong = int(min(b.sum(), n - b.sum()))
    taken, wrongs, groups, turns = [], [], [], []
    full = np.zeros(n, np.int64)
    stop = None
    for _d in range(depth):
        if wrong == 0:
            break
        rb = b[act]
        ga = np.bincount(joint[~rb], minlength=jn)
        gb = np.bincount(joint[rb], minlength=jn)
        keep = ((ga > 0) & (gb > 0))[joint]
        act, joint = act[keep], joint[keep]
        _u, joint = np.unique(joint, return_inverse=True)
        joint = joint.reshape(-1).astype(np.int64)
        jn = int(joint.max()) + 1
        rb = b[act]
        macts = mem[act]
        best, bw = None, wrong
        ranked = []
        for ji, (col, remap, K) in enumerate(cands):
            if ji in taken:
                continue
            key = joint * K + remap[col.codes[macts]]
            size = jn * K
            if size <= 4 * len(act) + 4096:
                wj = int(np.minimum(np.bincount(key[~rb], minlength=size), np.bincount(key[rb], minlength=size)).sum())
            else:
                u, inv = np.unique(key, return_inverse=True)
                inv = inv.reshape(-1)
                wj = int(np.minimum(np.bincount(inv[~rb], minlength=len(u)), np.bincount(inv[rb], minlength=len(u))).sum())
            ranked.append((wj, ji))
            if wj < bw:
                best, bw = ji, wj
        ranked.sort()                                   # fewest ticks on the smaller side first; ties in the column order
        turns.append(dict(depth=_d + 1, before=wrong, ranked=[(ji, wj) for wj, ji in ranked[:TURN_SHOWN]], took=best))
        if best is None:
            stop = "no further column leaves fewer ticks on the smaller side"
            break
        col, remap, K = cands[best]
        taken.append(best)
        wrongs.append(bw)
        _u, joint = np.unique(joint * K + remap[col.codes[macts]], return_inverse=True)
        joint = joint.reshape(-1).astype(np.int64)
        jn = int(joint.max()) + 1
        wrong = bw
        if want_groups:
            _u, full = np.unique(full * K + remap[col.codes[mem]], return_inverse=True)
            full = full.reshape(-1).astype(np.int64)
            groups.append(full.copy())
    if stop is None:
        stop = "no tick left on the smaller side" if wrong == 0 else "the depth bound"
    return dict(taken=taken, wrongs=wrongs, groups=groups, stop=stop, turns=turns, ticks_a=int((~b).sum()), ticks_b=int(b.sum()))


SET_ASIDE = re.compile(r"^rows\.x\d\d_")
SET_ASIDE_WHY = ("an outside column (rows.x01_ to rows.x13_) whose value stands unchanged over long stretches names the time, not the tape: "
                 "it is set aside from the ordering and the taking as it stands, and laid only as its change since the tick before")


def set_aside(name: str) -> bool:
    return bool(SET_ASIDE.match(name))


def candidates(res, cell):
    """The laid columns that say something in the cell and are not a name of the tick, in the daily files' order."""
    n = len(cell["members"])
    cands, names_of_the_tick, constant = [], [], 0
    for c in res["columns"]:
        if not c.laid or set_aside(c.name):
            continue
        _p, remap, K = _remap(c, cell["members"])
        if K < 2:
            constant += 1
        elif K > n // 2:
            names_of_the_tick.append(c.name)
        else:
            cands.append((c, remap, K))
    return cands, names_of_the_tick, constant


def not_taken(res, cell, cands):
    """Every column the taking in this cell does not choose from, named with its reason: not laid, one reading only in the
    cell, or a name of the tick (reads differently on more than half of the cell's ticks)."""
    n = len(cell["members"])
    mine = {c.name for c, _r, _k in cands}
    out = []
    for c in res["columns"]:
        if c.name in mine:
            continue
        if set_aside(c.name):
            why = SET_ASIDE_WHY
            k = ""
        elif not c.laid:
            why = "not laid (see the disposition list)"
            k = ""
        else:
            _p, _r, k = _remap(c, cell["members"])
            why = ("one reading only on the cell's ticks" if k < 2 else
                   "a name of the tick: %d readings on %d ticks, more than half" % (k, n))
        out.append(dict(cell=cell["name"], column=c.name, readings_in_the_cell=k, not_taken_because=why))
    return out


def together(res, families, depth, slides):
    """P4 groups and P5 slid lines. Returns (rows, per-cell real taking for the added columns, receipt facts)."""
    rows, real, facts, cell_disp = [], {}, [], []
    for fam in families:
        for cell in fam["cells"]:
            cands, names, constant = candidates(res, cell)
            cell_disp.extend(not_taken(res, cell, cands))
            facts.append(dict(cell=cell["name"], ticks=len(cell["members"]), units=cell["U"], runs=cell["R"], columns_taken_from=len(cands),
                              columns_constant_in_the_cell=constant, columns_that_name_the_tick_not_taken=len(names)))
            U = cell["U"]
            shifts = [0] + [(k * U) // (slides + 1) for k in range(1, slides + 1)]
            for s, shift in enumerate(shifts):
                results = cell["res"] if s == 0 else slid_results(cell, shift)
                t = take(cell, cands, results, depth, want_groups=(s == 0))
                same = s > 0 and bool(np.array_equal(results, cell["res"]))
                row = dict(line_kind="slide", cell=cell["name"], slide=s, shift_in_units=shift, units_in_cell=U,
                           ticks_a=t["ticks_a"], ticks_b=t["ticks_b"], stopped_because=t["stop"],
                           bound="depth bound %d columns, a bound on the work" % depth,
                           equal_to_the_real_results=("yes: these results come out equal to the real ones, so this is not a slide "
                                                      "and is not counted as one" if same else ""),
                           what_the_slide_cannot_show=CANNOT_SHOW)
                for turn in t["turns"]:
                    for rank, (ji, wj) in enumerate(turn["ranked"], 1):
                        rows.append(dict(line_kind="turn", cell=cell["name"], slide=s, depth=turn["depth"], rank=rank,
                                         column=cands[ji][0].name, ticks_on_the_smaller_side=wj,
                                         taken="yes" if ji == turn["took"] else "no",
                                         ticks_a=t["ticks_a"], ticks_b=t["ticks_b"]))
                for d in range(depth):
                    if d < len(t["taken"]):
                        row["depth%d_column" % (d + 1)] = cands[t["taken"][d]][0].name
                        row["depth%d_ticks_on_the_smaller_side" % (d + 1)] = t["wrongs"][d]
                rows.append(row)
                if s == 0:
                    real[cell["name"]] = (cell, cands, t)
                    mem = cell["members"]
                    for d, g in enumerate(t["groups"]):
                        G = int(g.max()) + 1
                        c6 = _counts(g, G, cell)
                        first = np.zeros(G, np.int64)
                        first[g[::-1]] = np.arange(len(g))[::-1]
                        for gi in range(G):
                            pairs = [[cands[t["taken"][j]][0].name, cands[t["taken"][j]][0].words[int(cands[t["taken"][j]][0].codes[mem[first[gi]]])]]
                                     for j in range(d + 1)]
                            rows.append(dict(line_kind="group", cell=cell["name"], slide=0, depth=d + 1,
                                             joint_reading=" ; ".join("%s = %s" % tuple(p) for p in pairs),
                                             joint_json=json.dumps(pairs), ticks_a=int(c6[0][gi]), ticks_b=int(c6[1][gi]),
                                             units_a=int(c6[2][gi]), units_b=int(c6[3][gi]), runs_a=int(c6[4][gi]),
                                             runs_b=int(c6[5][gi])))
    return rows, real, facts, cell_disp


# ------------------------------------------------------------------------------------------------ P6
SAME_SIDE, OTHER_SIDE = "the same side", "the other side"
NO_TICKS_HERE = "no ticks with this joint reading on this trade day"
EQUAL_SIDES = "equal counts on a side: no larger side"


def found_on(path):
    """The trade day a groups file was found on, from its name `research-daily-together-<day>.csv.gz`."""
    m = re.match(r"^research-daily-together-(\d{8})\.csv\.gz$", Path(path).name)
    checks.need(m is not None, "%s is not named research-daily-together-<trade day>.csv.gz: the trade day it was found on is not known" % path)
    return m.group(1)


def larger_side(first_a, first_b, this_a, this_b):
    """One plain word: is the side with more ticks the same on both trade days. Counts only; nothing is scored."""
    if this_a + this_b == 0:
        return NO_TICKS_HERE
    if first_a == first_b or this_a == this_b:
        return EQUAL_SIDES
    return SAME_SIDE if (first_a > first_b) == (this_a > this_b) else OTHER_SIDE


def lay_groups(res, families, path):
    """The joint readings of another trade day's file counted on this trade day, beside that trade day's own counts."""
    found = found_on(path)
    cols = {c.name: c for c in res["columns"]}
    cells = {cell["name"]: cell for fam in families for cell in fam["cells"]}
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            if r["line_kind"] != "group":
                continue
            cell = cells.get(r["cell"])
            row = dict(found_on_trade_day=found, laid_on_trade_day=res["day"], cell=r["cell"], depth=r["depth"], joint_reading=r["joint_reading"], joint_json=r["joint_json"],
                       first_ticks_a=r["ticks_a"], first_ticks_b=r["ticks_b"], first_units_a=r["units_a"], first_units_b=r["units_b"],
                       first_runs_a=r["runs_a"], first_runs_b=r["runs_b"])
            if cell is None:
                row.update(this_ticks_a=0, this_ticks_b=0, this_units_a=0, this_units_b=0, this_runs_a=0, this_runs_b=0,
                           note="this trade day has no such cell")
            else:
                mem = cell["members"]
                mask = np.ones(len(mem), bool)
                note = ""
                for name, word in json.loads(r["joint_json"]):
                    c = cols.get(name)
                    if set_aside(name):
                        mask[:] = False
                        note = "an outside column set aside by name, not laid as a standing value: %s" % name
                        break
                    if c is None or word not in c.wmap:
                        mask[:] = False
                        note = "column or reading not on this trade day: %s = %s" % (name, word)
                        break
                    mask &= c.codes[mem] == c.wmap[word]
                t = _counts(np.zeros(len(mem), np.int64), 1, cell, sel=mask) if mask.any() else [np.zeros(1, np.int64)] * 6
                row.update(this_ticks_a=int(t[0][0]), this_ticks_b=int(t[1][0]), this_units_a=int(t[2][0]), this_units_b=int(t[3][0]),
                           this_runs_a=int(t[4][0]), this_runs_b=int(t[5][0]), note=note)
            row["larger_side_is_the_same"] = larger_side(int(row["first_ticks_a"]), int(row["first_ticks_b"]),
                                                         int(row["this_ticks_a"]), int(row["this_ticks_b"]))
            row["larger_side_compared_on"] = "ticks"
            out.append(row)
    return out


# ------------------------------------------------------------------------------------------------ writing
def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _csv_gz(path, fields, rows, as_dict=True):
    with gzip.GzipFile(path, "wb", mtime=0) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        w = csv.DictWriter(text, fieldnames=fields, lineterminator="\n", restval="") if as_dict else csv.writer(text, lineterminator="\n")
        if as_dict:
            w.writeheader()
        else:
            w.writerow(fields)
        for r in rows:
            w.writerow(r)
        text.flush()
    return len(rows)


def takings_of(real):
    """The columns taken in each cell, by name, in the order taken (found from this trade day's own results)."""
    return {name: [cands[j][0].name for j in t["taken"]] for name, (_cell, cands, t) in real.items()}


def takings_from_file(path):
    """The columns another trade day's taking chose, by cell and in the order taken, and its depth, from its groups file."""
    takings, depth = {}, 0
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            if r["line_kind"] == "group":
                names = [x[0] for x in json.loads(r["joint_json"])]
                bad = [x for x in names if set_aside(x)]
                checks.need(not bad, "%s names an outside column set aside by name (%s): it was made before they were set aside; make it again" % (path, bad[:1]))
                if len(names) > len(takings.get(r["cell"], [])):
                    takings[r["cell"]] = names
                depth = max(depth, int(r["depth"]))
    return takings, depth


def together_columns(res, takings, depth, a, b, prefix="", position=tape.ROW_POSITION):
    """P7 (a): for each cell the tick is in (by what the stored run columns and the quote hold AT the tick), its joint reading
    at each depth: the words of the columns taken, as they stand at that tick. No result, no count, nothing known only
    afterwards: the same bytes when every row after the tick is cut off, given the columns taken."""
    cols = {c.name: c for c in res["columns"]}
    m = b - a
    out = {position: pa.array(res["gp"][a:b], pa.int64())}
    for q in QUOTES:
        dc = cols["%s.%s" % (RUN_TABLE, RUN_COLUMNS[q][0])]
        dirword = np.array(dc.words, object)[dc.codes[a:b].astype(np.int64)]
        for kind in ("run", "whole"):
            names = list(dict.fromkeys(
                ["%s | the run in progress | %s" % (q, d) for d in sorted(set(dirword.tolist()) - {NONE})] if kind == "run"
                else ["%s | the quote whole" % q]))
            label = np.full(m, -1, np.int64)
            for ci, nm in enumerate(names):
                label[(dirword == nm.rsplit(" | ", 1)[1]) if kind == "run" else slice(None)] = ci if nm in takings else -1
            base = "%s%s_%s" % (prefix, q, kind)
            out[base + "_cell"] = pa.DictionaryArray.from_arrays(pa.array(label, pa.int32(), mask=label < 0), pa.array(names, pa.string()))
            for d in range(depth):
                joint = np.full(m, -1, np.int64)
                found = []                          # (the tick a joint reading first stands at, its words, the cell, its place in the cell)
                inverse = {}
                for ci, nm in enumerate(names):
                    taken = takings.get(nm, [])
                    idx = np.nonzero(label == ci)[0]
                    if d >= len(taken) or len(idx) == 0:
                        continue
                    stack = np.stack([cols[x].codes[a:b][idx].astype(np.int64) for x in taken[:d + 1]], 1)
                    uniq, first, inv = np.unique(stack, axis=0, return_index=True, return_inverse=True)
                    inverse[ci] = (idx, inv.reshape(-1))
                    for u, row in enumerate(uniq):
                        found.append((int(idx[first[u]]), " ; ".join("%s = %s" % (x, cols[x].words[int(c)]) for x, c in zip(taken, row)),
                                      ci, u))
                found.sort()                        # numbered in the order each joint reading first appears: later rows change nothing
                words = [f[1] for f in found]
                number = {(f[2], f[3]): n for n, f in enumerate(found)}
                for ci, (idx, inv) in inverse.items():
                    joint[idx] = np.array([number[(ci, u)] for u in range(int(inv.max()) + 1)], np.int64)[inv]
                out["%s_depth%d" % (base, d + 1)] = pa.DictionaryArray.from_arrays(pa.array(joint, pa.int32(), mask=joint < 0),
                                                                                    pa.array(words, pa.string()))
    checks.need(bool(prefix) == all(c.startswith("after.") for c in out) and (bool(prefix) or not any(c.startswith("after.") for c in out)),
                "a column of the file beside the rows begins `after.`, or a column of an afterwards file does not")
    return pa.table(out)


def result_columns(res, families, k):
    """P7 (b): the tick's result for each cell, known only afterwards: the result word, or the named group the tick is in
    where no result lies inside the table. Every column begins `after.`."""
    _n, a, b = res["part_ranges"][k]
    cols = {"after.position_on_tape": pa.array(res["gp"][a:b], pa.int64())}
    for fam in families:
        name = "after.research.%s.%s.result" % (fam["quote"], fam["kind"])
        words = list(RESULT_WORDS[fam["kind"]]) + list(fam["group_names"])
        code = np.full(b - a, -1, np.int64)
        r, g = fam["result"][a:b], fam["group_of"][a:b]
        code[r >= 0] = r[r >= 0]
        code[g >= 0] = 2 + g[g >= 0]
        cols[name] = pa.DictionaryArray.from_arrays(pa.array(code, pa.int32(), mask=code < 0), pa.array(words, pa.string()))
    checks.need(all(c.startswith("after.") for c in cols), "a column does not begin `after.`")
    return pa.table(cols)


LAID_FIELDS = ["found_on_trade_day", "laid_on_trade_day", "cell", "depth", "joint_reading", "joint_json",
               "first_ticks_a", "first_ticks_b", "first_units_a", "first_units_b", "first_runs_a", "first_runs_b",
               "this_ticks_a", "this_ticks_b", "this_units_a", "this_units_b", "this_runs_a", "this_runs_b",
               "larger_side_is_the_same", "larger_side_compared_on", "note"]


def _write_laid(out, day, found, laid, note):
    """One block (one file) for each groups file, named by the trade day it was found on; nothing added across blocks."""
    for f in found:
        p = out / ("research-daily-laid-from-%s-on-%s.csv.gz" % (f, day))
        mine = [r for r in laid if r["found_on_trade_day"] == f]
        note(p, _csv_gz(p, LAID_FIELDS, mine))


def _write_found_on(out, day, res, lay, found, written, made):
    """The file that may sit beside this trade day's rows: the words at each tick of the columns another trade day's taking chose.
    Nothing of this trade day's results enters it."""
    for path, f in zip(lay, found):
        takings, depth = takings_from_file(path)
        have = {c.name for c in res["columns"]}
        usable, missing = {}, {}
        for cell, names in takings.items():
            ok = list(itertools.takewhile(lambda x: x in have, names))
            usable[cell] = ok
            if len(ok) < len(names):
                missing[cell] = names[len(ok):]
        for k, (pname, a, b) in enumerate(res["part_ranges"]):
            if a == b:
                continue
            p = out / ("calc-research_together-found-on-%s-%s-part%03d.parquet" % (f, day, k))
            made.append(p)
            t = together_columns(res, usable, depth, a, b)
            pq.write_table(t, p, compression="zstd")
            entry = dict(path=p.name, rows=b - a, bytes=p.stat().st_size, sha256=_sha256(p), source=SOURCE, sheet_part=pname,
                         to_be_placed="beside the rows, in the daily files", found_on_trade_day=f,
                         why="the columns are those trade day %s's own taking chose; nothing of this trade day's results enters it" % f,
                         columns_not_on_this_trade_day=missing)
            written.append(entry)


def _lay_only(res, families, lay, found, out, day, started, t_read, first_ticks):
    """P9 (b): the readings of this trade day made, the given groups files counted on it, this day's own taking not done."""
    laid = [r for x in lay for r in lay_groups(res, families, x)]
    out.mkdir(parents=True, exist_ok=True)
    written, made = [], []

    def note(path, rows_n):
        made.append(path)
        written.append(dict(path=path.name, rows=rows_n, bytes=path.stat().st_size, sha256=_sha256(path), source=SOURCE))
    try:
        _write_laid(out, day, found, laid, note)
        _write_found_on(out, day, res, lay, found, written, made)
        receipt = dict(what="groups found on other trade days counted on this trade day; counts only; no rate, no score, nothing ranked",
                       trade_day=day, ticks=int(len(res["gp"])), first_ticks=first_ticks, found_on_trade_days=found,
                       larger_side_compared_on="ticks (the side with more ticks on each trade day)",
                       taking_not_done="--lay-only: this trade day's own taking and slides are not made",
                       groups_laid_by_block={f: sum(r["found_on_trade_day"] == f for r in laid) for f in found}, files=written,
                       seconds=round(time.monotonic() - started, 1), seconds_reading=round(t_read, 1),
                       peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
        rp = out / ("research-daily-laid-RECEIPT-from-%s-on-%s.json" % ("-".join(found), day))
        rp.write_text(json.dumps(receipt, indent=1, default=str))
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    return dict(receipt=receipt, res=res, families=families, laid=laid)


def run(day, rows_folder, after_folder, out, depth=6, slides=20, lay=None, first_ticks=None, lay_only=False):
    started = time.monotonic()
    rows_folder, after_folder, out = Path(rows_folder).resolve(), Path(after_folder).resolve(), Path(out).resolve()
    for folder, what in ((rows_folder, "--rows"), (after_folder, "--after")):
        checks.need(out != folder and folder not in out.parents,
                    "--out %s is inside %s %s: what is known only afterwards never sits in the trade day's folder; nothing is written"
                    % (out, what, folder))
    lay = [] if lay is None else [lay] if isinstance(lay, (str, Path)) else list(lay)
    found = [found_on(x) for x in lay]
    checks.need(len(set(found)) == len(found), "two groups files were found on the same trade day: %s" % found)
    checks.need(bool(lay) or not lay_only, "--lay-only needs at least one groups file (--lay-groups)")
    res = read_columns(rows_folder, day, first_ticks)
    t_read = time.monotonic() - started
    after = read_after(res, after_folder)
    families = build_cells(res, after)
    if lay_only:
        return _lay_only(res, families, lay, found, out, day, started, t_read, first_ticks)
    disp = dispositions(res)
    one = one_column(res, families)
    t_one = time.monotonic() - started
    rows, real, facts, cell_disp = together(res, families, depth, slides)
    t_together = time.monotonic() - started
    laid = [r for x in lay for r in lay_groups(res, families, x)] if lay else None
    out.mkdir(parents=True, exist_ok=True)
    written, made = [], []

    def note(path, rows_n):
        made.append(path)
        written.append(dict(path=path.name, rows=rows_n, bytes=path.stat().st_size, sha256=_sha256(path), source=SOURCE))
    try:
        p = out / ("research-daily-dispositions-%s.csv" % day)
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(disp[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(disp)
        note(p, len(disp))
        p = out / ("research-daily-one-column-%s.csv.gz" % day)
        note(p, _csv_gz(p, ["cell", "column", "reading", "result_a", "result_b", "ticks_a", "ticks_b", "units_a", "units_b", "runs_a", "runs_b"],
                        one, as_dict=False))
        p = out / ("research-daily-together-%s.csv.gz" % day)
        fields = ["line_kind", "cell", "slide", "shift_in_units", "units_in_cell", "ticks_a", "ticks_b", "depth", "joint_reading",
                  "joint_json", "units_a", "units_b", "runs_a", "runs_b", "stopped_because", "bound",
                  "equal_to_the_real_results", "what_the_slide_cannot_show", "rank", "column", "ticks_on_the_smaller_side", "taken"]
        for d in range(depth):
            fields += ["depth%d_column" % (d + 1), "depth%d_ticks_on_the_smaller_side" % (d + 1)]
        note(p, _csv_gz(p, fields, rows))
        p = out / ("research-daily-cell-dispositions-%s.csv.gz" % day)
        note(p, _csv_gz(p, ["cell", "column", "readings_in_the_cell", "not_taken_because"], cell_disp))
        _write_laid(out, day, found, laid, note)
        takings = takings_of(real)
        own_why = "the columns were chosen with this trade day's own results: the words are known at the tick, the choice is not"
        for k, (name, a, b) in enumerate(res["part_ranges"]):
            if a == b:
                continue
            for stem, table, where, why in (
                    ("after-ticks-research-own-choice", together_columns(res, takings, depth, a, b, "after.research.own_choice.",
                                                                         "after.position_on_tape"), "afterwards/", own_why),
                    ("after-ticks-research", result_columns(res, families, k), "afterwards/",
                     "the results of each tick's cells: known only afterwards")):
                p = out / ("%s-%s-part%03d.parquet" % (stem, day, k))
                made.append(p)
                pq.write_table(table, p, compression="zstd")
                written.append(dict(path=p.name, rows=b - a, bytes=p.stat().st_size, sha256=_sha256(p), source=SOURCE,
                                    sheet_part=name, to_be_placed=where, why=why))
        _write_found_on(out, day, res, lay, found, written, made)
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    receipt = dict(
        what="research on the daily files themselves: many columns together at every tick; PROVISIONAL AND GROSS; counts only",
        trade_day=day, ticks=int(len(res["gp"])), first_ticks=first_ticks, depth_bound=depth,
        depth_bound_is="a bound on the work, not a finding", slides=slides,
        slide_0_is="the real results; slide k moves the units' results k*units/(slides+1) units along in time order",
        daily_files=res["parts"], tables_lined_up=res["tables"], files_not_lined_up=res["left_out"],
        columns_of_the_daily_files_and_tables=sum(c.kind == "base" for c in res["columns"]),
        readings=len(res["columns"]), readings_laid=sum(c.laid for c in res["columns"]),
        set_aside_readings=[c.name for c in res["columns"] if set_aside(c.name)], set_aside_why=SET_ASIDE_WHY,
        named_groups={"%s %s" % (f["quote"], f["kind"]): f["named_groups"] for f in families},
        research_together_note="which columns are taken together was found from this trade day's own results; the values in the "
                               "calc-research_together files are known at the tick; whether the finding holds is read on another "
                               "trade day (--lay-groups), not on this one",
        cells=facts, files=written,
        seconds=dict(read=round(t_read, 1), one_column_done_at=round(t_one, 1), together_done_at=round(t_together, 1),
                     all=round(time.monotonic() - started, 1)),
        peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / ("research-daily-RECEIPT-%s.json" % day)).write_text(json.dumps(receipt, indent=1, default=str))
    return dict(receipt=receipt, res=res, families=families, rows=rows, cell_disp=cell_disp, real=real, one=one, laid=laid, disp=disp)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trade_day")
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--depth", type=int, default=6)
    ap.add_argument("--slides", type=int, default=20)
    ap.add_argument("--lay-groups", type=Path, nargs="+", help="one or more groups files, each another trade day's research-daily-together-<day>.csv.gz")
    ap.add_argument("--lay-only", action="store_true", help="count the given groups files on this trade day and skip its own taking and slides")
    ap.add_argument("--first-ticks", type=int)
    a = ap.parse_args(argv)
    r = run(a.trade_day.replace("-", ""), a.rows, a.after, a.out, a.depth, a.slides, a.lay_groups, a.first_ticks, a.lay_only)["receipt"]
    print(json.dumps({k: r[k] for k in ("trade_day", "ticks", "readings", "readings_laid", "seconds", "peak_memory_mb") if k in r}, indent=1))
    if "named_groups" in r:                             # a lay-only run makes no taking of its own, so it has none
        print("named groups:", json.dumps(r["named_groups"]))


if __name__ == "__main__":
    main()
