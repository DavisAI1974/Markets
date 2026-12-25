"""THE LAYERS LAID ON THE CELLS (ticket 48, run 916, point L2; step 16 of THE_RESEARCH_PROCESS_COMBINING_20261130.md). Research only: no rule, option or strategy.

Greg, 2026-11-30: "there has to be markers that are making the difference"; "look at full book and mbo data and other layers to see how they differ ... so we know which
strategies will work better". Builder 470 found cells (a reading of what stood before a trade's start, taken with the base: the 60-second dipole's side at the tick before
the start) that move the base's split of the trades into the shortest, middle and longest third differently from one trade day to another. This program lays EVERY reading of
the layers of L1 (`research_layers.py`) on the trades of those cells: where the cell moves the split one way on a trade day and the other way on another, what do the layers look like
among its trades on each?

THE CELLS (1,091, checked in the check against the stored cells file): a row of `afterwards/prebirth-combine/research-prebirth-combine-cells-by-trade-day.csv` whose trades number at
least 15 on EACH trade day (`LAID_MIN_TRADES`) and whose word for how it moves the base's split is `toward the shortest` on one or two trade days and `toward the longest` on the others.
A cell's trades on a trade day are rebuilt from the stored pre-birth readings (`research_prebirth_combine.build_pieces`): the trades of its direction whose base word and reading word
are the cell's; the counts by third are the stored file's own (the check compares all 1,091 cells on all three trade days).

THE READINGS: every column of L1's wide file (a reading that is an AMOUNT is placed in three equal groups by place among the trade day's trades of the direction, the lowest, the
middle and the highest value, ties by trade number, `none` where there is no value; a reading that is a word keeps its words), every level of the book as a reading of its own
(`book | side | level n | field`: a field of a level from the best; a level the book did not have is `none`) and every MBO count and size of every span (`mbo | span | action side
where what_happened | messages or size`; a combination that did not occur is zero). The amount is placed among the day's trades, later ones included: known only afterwards (research).
A trade without an L1 line (a part run) is not counted and each count says how many of the cell's trades had no line (`trades_without_a_line_*`; 0 on a whole-trade-day run).

THE LAYING (i), `research-layers-laid-amounts.parquet` and `-words.parquet`: for each cell and each reading, its values among the cell's trades on each of the three trade days (counts as they are),
and for each of the SIX PAIRS of trade days (found on a, here on b, both ways) a code for each value, set side by side ONLY where the cell moves the split one way on one trade day and the
other way on the other (the pair's two words differ and each is toward the shortest or toward the longest): the counts are compared cross-multiplied (a's count of the value times b's trades
against b's count times a's trades): 1 = more of the cell's trades on the found trade day have the value, -1 = more on the laid trade day, 0 = the same, 9 = `too few to say` (either count
under the floor `FLOOR`, five: the main session's floor, written here so it can be changed in one place), 8 = not laid (the cell does not move differently on this pair), 7 = a trade day with no trade of the cell.
(ii) `research-layers-exceptions-*.parquet`: the same readings among the cell's trades that are exceptions still unexplained against the exceptions explained (and the cell's trades that are not exceptions
beside them), by the cell's own length measure (ticks, tape trades, seconds), each trade day its own. (iii) `research-layers-by-stretch.parquet`: inside one trade day, where in it (the clock's third by place,
the hour in Eastern, the settlement window) the cell's trades fall by their third, with the cell's word for that trade day.
NOTHING IS DROPPED OR CALLED FAILED: a reading that shows no difference has its rows and the code 0; a reading constant on a whole trade day is listed in `research-layers-constants.csv` and
counts as moving nothing there (its rows are still written, with `constant_on_days` in `research-layers-readings.csv`).
A reading the same fact as another reading again (identical on every trade of every trade day) is named as that in `research-layers-readings.csv` (`same_fact_as`) and is not counted twice
in the guards' counts (L3). A column that is an identifier and not a figure (`front_order_number`) is listed there with `not_laid`, and so is every key field (`LINE_KEY_FIELDS`) of each of the three kinds of line, one line each,
with the kind of line it stands in (`group`: wide, book or mbo). So is the sentence `shape | hump under way ... | how it was decided` (`SENTENCE`), an identifier in words.

    python3 -m tools.decider.research_layers_laid --rows-root /home/user/out/rows --layers <L1 folder> --out <a folder>
"""
from __future__ import annotations

import argparse
import ast
import collections
import csv
import json
import re
import resource
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from tools.decider import research_combine as rc
from tools.decider import research_layers as rl
from tools.decider import research_prebirth as pb
from tools.decider import research_prebirth_combine as rpc

DAYS = pb.DAYS
BLOCK = 512                     # readings made into groups a block at a time (memory only: the groups are the same)
FLOOR = 5                       # fewer than this many trades with a value says "too few to say" (the main session's floor: one place)
LAID_MIN_TRADES = 15
MEASURE_KEY = {"ticks": "third_by_ticks", "trades": "third_by_tape_trades", "seconds": "third"}
KEYS = ("trade_day", "trade", "onset_position_on_tape", "tick_position_on_tape")
NOT_FIGURES = ("front_order_number",)
# THE KEY OF A LINE (what the lines of the moves file carry beside their figures to say WHICH move they belong to: `_key_extra` in research_layers_moves and the key of research_layers.lines_for): it names the move, it is NOT a reading of the
# book, the MBO messages or the move's own columns. A key field laid as a reading would hand the move's own direction or kind in as a reading (for the job DIRECTION, the answer).
LINE_KEY_FIELDS = KEYS + ("trade_side", "move", "move_kind", "move_direction", "move_number", "line_is_keyed_at")
KEY_REASON = "the key of the line: it names the move, it is not a reading of the book, the messages or the move"
IDENTIFIER_REASON = "an identifier, not a figure"
# A SENTENCE that carries the read's number and the hump's first and last read (`the why` of research_layers_moves): an identifier in words, nearly one value a move, and it names the hump's LAST read, which is known only later. The hump
# under way's `yes or no` and `side` are readings of their own; `hump before ... | how it was decided` (three sentences with no number) stays a reading.
SENTENCE = re.compile(r"^shape \| hump under way .* \| how it was decided$")
SENTENCE_REASON = "an identifier inside a sentence: it carries the read's number and the hump's first and last read (the last known only later)"
ASIDE_RULE = {KEY_REASON: "the key of the line", IDENTIFIER_REASON: "a key or an identifier", SENTENCE_REASON: "an identifier inside a sentence"}          # the named rule of each reason
AMOUNT_LABELS = ("low", "middle", "high", "none")
MOVES = ("toward the shortest", "toward the longest")
PAIRS = [(a, b) for a in DAYS for b in DAYS if a != b]
CODES = {1: "more of the cell's trades on the found trade day have the value", -1: "more on the laid trade day", 0: "the same", 9: "too few to say",
         8: "not laid: the cell does not move differently on this pair", 7: "a trade day with no trade of the cell"}


# ------------------------------------------------------------------------------------------------------------------ the stored pre-birth pieces
def typed_lines(path):
    """The stored `research-prebirth-trades-<day>.csv` as the lines research_prebirth made (numbers as numbers; an empty field as the same empty the program wrote)."""
    rows = list(csv.DictReader(open(path)))
    cols = list(rows[0])

    def num(s):
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return None
    numeric = set()
    for c in cols:
        for r in rows:
            if r[c] != "":
                if num(r[c]) is not None:
                    numeric.add(c)
                break

    def conv(c, v):
        if v == "":
            keep = c.startswith(("trade_before", "gap_", "hump", "moment_", "stretch_")) or c.endswith(("read moment ns", "read position", "tick position"))
            return "" if (keep or (c not in numeric and not c.endswith(" | value"))) else None
        if c in numeric:
            x = num(v)
            return x if x is not None else v
        return v
    lines = [{c: conv(c, r[c]) for c in cols} for r in rows]
    for l in lines:
        l[rpc.BASE] = pb.readings(l, before_only=True)[rpc.BASE]
    return lines


def cell_table(cells_csv):
    """EVERY cell of the stored file (5,515) with its counts on each trade day, whether it is laid and, where not, why. LAID_MIN_TRADES (15) is the main session's choice of the last session."""
    c = pd.read_csv(cells_csv, dtype=str, keep_default_na=False)
    why = [[] for _ in range(len(c))]
    under = pd.Series(False, index=c.index)
    for d in DAYS:
        n = c[f"cell_and_base_alone_counts_{d}"].map(lambda s: sum(ast.literal_eval(s.split(" base ")[0])) if s.startswith("[") else 0)
        c[f"cell_trades_{d}"] = n
        for i in np.nonzero(n.to_numpy() < LAID_MIN_TRADES)[0]:
            why[i].append(f"fewer than {LAID_MIN_TRADES} trades on {d} ({n.iloc[i]})")
        under |= n < LAID_MIN_TRADES
    words = c[[f"moves_{d}" for d in DAYS]].apply(lambda r: set(r) == set(MOVES), axis=1)
    for i in np.nonzero(~words.to_numpy())[0]:
        why[i].append("words on the three trade days are " + " | ".join(c.loc[i, f"moves_{d}"] for d in DAYS) + ", not exactly {toward the shortest, toward the longest}")
    c["laid"] = np.where(~under & words, "yes", "no")
    c["why_not"] = ["; ".join(w) for w in why]
    return c


def select_cells(cells_csv):
    """The cells of the stored file that hold at least LAID_MIN_TRADES trades on each trade day and are toward the shortest on some and toward the longest on the others."""
    c = cell_table(cells_csv)
    c = c[c.laid == "yes"].drop(columns=[f"cell_trades_{d}" for d in DAYS] + ["laid", "why_not"]).reset_index(drop=True)
    c.insert(0, "cell_number", np.arange(len(c)))
    return c


# ------------------------------------------------------------------------------------------------------------------ the readings of L1 as codes
def _thirds_codes(X, direction, trades_order, groups=("up", "down")):
    """Amount codes 0 low, 1 middle, 2 high, 3 none for a matrix X (trades x readings, NaN = none): three equal groups by place among the trades of each direction (ties by trade order)."""
    out = np.full(X.shape, 3, np.uint8)
    for d in groups:
        rows = np.nonzero(direction == d)[0]
        rows = rows[np.argsort(trades_order[rows], kind="stable")]
        sub = X[rows]
        order = np.argsort(sub, axis=0, kind="stable")
        rank = np.empty_like(order)
        np.put_along_axis(rank, order, np.arange(1, len(rows) + 1)[:, None].repeat(sub.shape[1], 1), axis=0)
        valid = ~np.isnan(sub)
        n = valid.sum(0)
        k = n // 3
        code = np.where(rank <= k, 0, np.where(rank > (n - k), 2, 1)).astype(np.uint8)
        code[~valid] = 3
        out[rows] = code
    return out


def _is_amount(col):
    return pd.api.types.is_numeric_dtype(col) and not pd.api.types.is_bool_dtype(col)


class Day:
    """One trade day: the pre-birth pieces, the trades' thirds and the readings of its L1 lines as codes."""

    def __init__(self, rows_root, layers, day):
        rl.refuse_unseen([day])
        self.day = day
        base = Path(rows_root) / day / "afterwards"
        self.P = rpc.build_pieces(typed_lines(base / "prebirth" / f"research-prebirth-trades-{day}.csv"))
        self.N = len(self.P["trade"])
        self.trade = np.array(self.P["trade"])
        self.direction = np.array(self.P["direction"])
        self.thirds = {m: np.array([rc.THIRDS.index(x) for x in self.P[k]]) for m, k in MEASURE_KEY.items()}
        u = pd.read_csv(base / "prebirth-combine" / "research-prebirth-combine-unexplained.csv")
        u = u[u.trade_day == int(day)]
        self.unexplained = {(r.length_measure, r.direction, int(r.trade)): r.still_unexplained for r in u.itertuples()}
        if layers is None:                      # the pre-birth pieces only (the check of the cells)
            return
        self.layers = Path(layers)
        wide = pq.read_table(self.layers / f"research-layers-{day}.parquet").to_pandas()
        self.has = np.zeros(self.N, bool)
        pos = {int(t): i for i, t in enumerate(self.trade)}
        self.row_of = np.array([pos[int(t)] for t in wide["trade"]])
        self.has[self.row_of] = True
        self.wide, self.pos = wide, pos
        self.book = pq.read_table(self.layers / f"research-layers-{day}-book.parquet").to_pandas()
        self.mbo = pq.read_table(self.layers / f"research-layers-{day}-mbo.parquet").to_pandas()

    def raw_readings(self):
        """{name: (kind, values)} with values over ALL trades (NaN / None where a trade has no line): amounts as float arrays, words as object arrays; and the names not laid."""
        out, aside = {}, {}
        for c in self.wide.columns:
            if c in LINE_KEY_FIELDS:
                aside[c] = KEY_REASON
                continue
            if SENTENCE.match(c):
                aside[c] = SENTENCE_REASON
                continue
            col = self.wide[c]
            if not _is_amount(col):
                v = np.full(self.N, None, object)
                v[self.row_of] = ["none" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x) for x in col.tolist()]
                out[c] = ("word", v)
            else:
                v = np.full(self.N, np.nan)
                v[self.row_of] = col.to_numpy(float)
                out[c] = ("amount", _exact32(v))
        b = self.book
        for kind_of_line, frame in (("book", b), ("mbo", self.mbo)):          # the key fields of the book and MBO lines: each its own line (the wide line's are named above, by their column)
            aside.update({f"{kind_of_line} | {c}": KEY_REASON for c in frame.columns if c in LINE_KEY_FIELDS})
        rows = np.array([self.pos[int(t)] for t in b["trade"]])
        lv_all = b["level"].to_numpy()
        for side in ("B", "A"):
            sel = (b["side"] == side).to_numpy()
            r, lv = rows[sel], lv_all[sel]
            nl = int(lv.max()) + 1
            for field in [c for c in b.columns if c not in LINE_KEY_FIELDS + ("side", "level")]:
                if field in NOT_FIGURES:
                    aside[f"book | {side} | level n | {field}"] = IDENTIFIER_REASON
                    continue
                col = b[field][sel]
                if not _is_amount(col):
                    M = np.full((self.N, nl), None, object)
                    M[self.row_of, :] = "none"
                    M[r, lv] = [str(x) for x in col]
                    kind = "word"
                else:
                    M = np.full((self.N, nl), np.nan)
                    M[r, lv] = col.to_numpy(float)
                    kind = "amount"
                for l in range(nl):
                    out[f"book | {side} | level {l} | {field}"] = (kind, _exact32(M[:, l].copy()) if kind == "amount" else M[:, l].copy())
        m = self.mbo
        mrows = np.array([self.pos[int(t)] for t in m["trade"]]) if len(m) else np.array([], int)
        keys = m["span"] + " | " + m["action"] + " " + m["side"] + " " + m["where"] + " " + m["what_happened"]
        for key in sorted(set(keys)):
            sel = (keys == key).to_numpy()
            for f in ("messages", "size"):
                v = np.full(self.N, np.nan)
                v[self.row_of] = 0.0
                v[mrows[sel]] = m[f][sel].to_numpy(float)
                out[f"mbo | {key} | {f}"] = ("amount", _exact32(v))
        return out, aside


def _exact32(v):
    """The same values in half the memory where that is EXACT: a float64 array whose every value (NaN included) is held without a change by float32 is kept as float32; any other is kept as it was. The only reader (Readings) puts it back into float64 columns, value for value."""
    a = v.astype(np.float32)
    return a if np.array_equal(a.astype(np.float64), v, equal_nan=True) else v


class Readings:
    """The readings of the three trade days over one list of names: amount codes (N x Ra, uint8) and word codes (N x Rw, uint16) with their labels, per trade day."""

    def __init__(self, days):
        raws = {d: days[d].raw_readings() for d in DAYS}
        self.aside = {}
        self.aside_by_day = {d: raws[d][1] for d in DAYS}
        for d in DAYS:
            self.aside.update(raws[d][1])
        names = sorted({n for d in DAYS for n in raws[d][0]})
        kind = {n: ("amount" if any(raws[d][0].get(n, ("word",))[0] == "amount" for d in DAYS) else "word") for n in names}
        self.amount = [n for n in names if kind[n] == "amount"]
        self.word = [n for n in names if kind[n] == "word"]
        self.names = self.amount + self.word
        self.present = {n: [d for d in DAYS if n in raws[d][0]] for n in self.names}      # the trade days that have the reading (the others read `none` for it)
        self.A, self.Aall, self.W, self.labels, self.constant = {}, {}, {}, {}, {n: [] for n in self.names}
        for r, n in enumerate(self.word):
            self.labels[n] = ["none"] + sorted({str(x) for d in DAYS if n in raws[d][0] for x in raws[d][0][n][1][days[d].has] if x not in (None, "none")})
        for d in DAYS:
            D = days[d]
            self.A[d] = np.zeros((D.N, len(self.amount)), np.uint8)
            self.Aall[d] = np.zeros((D.N, len(self.amount)), np.uint8)
            for lo in range(0, len(self.amount), BLOCK):          # a block of readings at a time: the float matrix of a whole trade day is never held
                names_b = self.amount[lo:lo + BLOCK]
                X = np.full((D.N, len(names_b)), np.nan)
                for j, n in enumerate(names_b):
                    if n in raws[d][0]:
                        X[:, j] = raws[d][0][n][1] if raws[d][0][n][0] == "amount" else np.nan
                self.A[d][:, lo:lo + len(names_b)] = _thirds_codes(X, D.direction, D.trade)
                self.Aall[d][:, lo:lo + len(names_b)] = _thirds_codes(X, np.full(D.N, "all"), D.trade, groups=("all",))     # placed among ALL the day's trades, both directions together (S1)
                for j, n in enumerate(names_b):
                    v = X[D.has, j]
                    if len(v) and (np.isnan(v).all() or np.nanmin(v) == np.nanmax(v) and not np.isnan(v).any()):
                        self.constant[n].append(d)
                del X
            W = np.zeros((D.N, len(self.word)), np.uint16)
            for j, n in enumerate(self.word):
                if n in raws[d][0]:
                    lab = {s: i for i, s in enumerate(self.labels[n])}
                    W[:, j] = [lab.get(x, 0) if x is not None else 0 for x in raws[d][0][n][1]]
            self.W[d] = W
            for j, n in enumerate(self.word):
                if len(set(W[D.has, j])) <= 1:
                    self.constant[n].append(d)
        self.same_fact_as = self._same_facts()

    def _same_facts(self):
        """A reading that is another reading's own fact again: identical codes on every trade of every trade day AND the same labels. The first by name stands for the others."""
        seen, out = {}, {}
        allday = {n for n in self.names if len(self.constant[n]) == len(DAYS)}      # a reading constant on every trade day is the same as every other: not a finding of sameness
        for j, n in enumerate(self.amount):
            if n in allday:
                continue
            key = b"A" + b"".join(self.A[d][:, j].tobytes() for d in DAYS)
            out[n] = seen.setdefault(key, n)
        for j, n in enumerate(self.word):
            if n in allday:
                continue
            key = b"W" + "|".join(self.labels[n]).encode() + b"".join(self.W[d][:, j].tobytes() for d in DAYS)
            out[n] = seen.setdefault(key, n)
        return {n: o for n, o in out.items() if o != n}


# ------------------------------------------------------------------------------------------------------------------ the counts
def cell_trades(D, cell, thirds=None):
    """The trades of a cell on a trade day (all of them, with or without a line): indexes into the day's trades."""
    P = D.P
    return np.array([t for t in range(D.N) if P["direction"][t] == cell.direction and P[rpc.BASE][t] == cell.base_value and str(P[cell.reading][t]) == str(cell.reading_value)], int)


def base_alone(D, cell, thirds):
    c = [0, 0, 0]
    P = D.P
    for t in range(D.N):
        if P["direction"][t] == cell.direction and P[rpc.BASE][t] == cell.base_value and P[cell.reading][t] not in (rpc.CANNOT, rpc.NOT_LAID):
            c[int(thirds[t])] += 1
    return c


def moves_word(D, cell, idx, thirds):
    """The word of research_prebirth_combine.movement for the cell's counts (by the thirds given: the real ones or slid) against the base alone's."""
    th = thirds[cell.length_measure]
    cc = [int((th[idx] == j).sum()) for j in range(3)]
    return rpc.movement(cc, base_alone(D, cell, th)) if cc else rpc.FEW


def counts_amount(Acodes, idx):
    sub = Acodes[idx]
    return np.stack([(sub == k).sum(0) for k in range(4)]).astype(np.int32)


def counts_word(Wcodes, idx, labels):
    sub = Wcodes[idx]
    return [np.bincount(sub[:, j], minlength=len(labels[j])).astype(np.int32) for j in range(sub.shape[1])]


DIRECTION_NOTE = ("what a reading tells about the DIRECTION a trade starts in: the trades that go UP against those that go DOWN, each trade day its own, counts as they are, the middle group kept. An amount is "
                  "placed among ALL the trade day's trades of both directions together (low, middle, high by place, ties by trade number) so that the directions can be told apart by it; known only afterwards as "
                  "a placing, the reading itself known at the tick. Code per trade day: 1 = more of the up trades have the value than of the down trades (cross-multiplied counts), -1 = more of the down trades, 0 = the same, "
                  "9 = too few to say (either count under the floor), 7 = no trade of one direction. The six pairs: 1 = the two trade days sort the directions the same way, -1 = the other way, 9 = too few on one or both, 0 = the same count on one, 7 = a direction missing. "
                  "Said for what it tells, not only for the question it was built for: a reading that sorts the direction is an entry piece")


def agree(c1, c2):
    """Two trade days' codes of one value: 1 the same way, -1 the other way, 9 too few on one or both, 0 an equal count on one, 7 a direction missing."""
    out = np.where(c1 == c2, 1, -1).astype(np.int8)
    out = np.where((c1 == 0) | (c2 == 0), 0, out)
    out = np.where((c1 == 9) | (c2 == 9), 9, out)
    return np.where((c1 == 7) | (c2 == 7), 7, out).astype(np.int8)


def two_group_table(R, days, groups, a_name, b_name, amounts):
    """Every reading and every value one row: the trades of group a against those of group b on each trade day (groups[d] = (indexes a, indexes b), trades with a line), the code of each day and the six pairs.
    `amounts` is the code matrix of each day (R.Aall for the direction, R.A for a direction's own thirds)."""
    names = {a_name: [], b_name: []}
    cols = collections.defaultdict(list)
    Na = {d: len(groups[d][0]) for d in DAYS}
    Nb = {d: len(groups[d][1]) for d in DAYS}
    rows = []
    ca = {d: counts_amount(amounts[d], groups[d][0]) for d in DAYS}
    cb = {d: counts_amount(amounts[d], groups[d][1]) for d in DAYS}
    lab = [R.labels[n] for n in R.word]
    wa = {d: counts_word(R.W[d], groups[d][0], lab) for d in DAYS}
    wb = {d: counts_word(R.W[d], groups[d][1], lab) for d in DAYS}
    def block(reading_number, reading, kind, value, na, nb):
        code = {d: compare(na[d], nb[d], Na[d], Nb[d]) for d in DAYS}
        t = {"reading_number": np.full(len(value), reading_number, np.int32), "reading": np.array([reading] * len(value), object), "kind": np.array([kind] * len(value), object), "value": np.array(value, object)}
        for d in DAYS:
            t[f"n_{a_name}_{d}"], t[f"n_{b_name}_{d}"] = na[d].astype(np.int32), nb[d].astype(np.int32)
            t[f"trades_{a_name}_{d}"], t[f"trades_{b_name}_{d}"] = np.full(len(value), Na[d], np.int32), np.full(len(value), Nb[d], np.int32)
            t[f"code_{d}"] = code[d]
        for x, y in PAIRS:
            t[f"found_{x}_here_{y}"] = agree(code[x], code[y])
        return t
    parts = []
    for j, n in enumerate(R.amount):
        parts.append(block(j, n, "amount", list(AMOUNT_LABELS), {d: ca[d][:, j] for d in DAYS}, {d: cb[d][:, j] for d in DAYS}))
    for j, n in enumerate(R.word):
        parts.append(block(len(R.amount) + j, n, "word", R.labels[n], {d: wa[d][j] for d in DAYS}, {d: wb[d][j] for d in DAYS}))
    return pa.table({k: np.concatenate([p[k] for p in parts]) for k in parts[0]})


def counts_rows(R, day, ga, gb, amounts):
    """One trade day's counts of the two groups, every reading and value a row in the order of `two_group_table` (the first step of the two-step laying: one trade day in memory at a time)."""
    ca, cb = counts_amount(amounts[day], ga), counts_amount(amounts[day], gb)
    lab = [R.labels[n] for n in R.word]
    wa, wb = counts_word(R.W[day], ga, lab), counts_word(R.W[day], gb, lab)
    reading, kind, value, na, nb = [], [], [], [], []
    for j, n in enumerate(R.amount):
        reading += [n] * 4
        kind += ["amount"] * 4
        value += list(AMOUNT_LABELS)
        na += ca[:, j].tolist()
        nb += cb[:, j].tolist()
    for j, n in enumerate(R.word):
        reading += [n] * len(R.labels[n])
        kind += ["word"] * len(R.labels[n])
        value += list(R.labels[n])
        na += wa[j].tolist()
        nb += wb[j].tolist()
    return dict(reading=np.array(reading, object), kind=np.array(kind, object), value=np.array(value, object), n_a=np.array(na, np.int32), n_b=np.array(nb, np.int32))


def skeleton_of(day_rows, days):
    """The readings and values of the union of the trade days in the order `two_group_table` gives them (amounts first, each name sorted, then words; a word's labels `none` and then the others sorted),
    and for each trade day the row of each skeleton line in its own counts (-1 where the trade day has no such reading or value)."""
    kinds, labels = {}, {}
    for d in days:
        t = day_rows[d]
        for r, k, v in zip(t["reading"], t["kind"], t["value"]):
            if k == "amount":
                kinds[r] = "amount"
            else:
                kinds.setdefault(r, "word")
                labels.setdefault(r, set()).add(v)
    names_a = sorted(n for n, k in kinds.items() if k == "amount")
    names_w = sorted(n for n, k in kinds.items() if k == "word")
    sk = []
    for n in names_a:
        sk += [(n, "amount", v) for v in AMOUNT_LABELS]
    for n in names_w:
        sk += [(n, "word", v) for v in ["none"] + sorted(labels[n] - {"none"})]
    number = {n: i for i, n in enumerate(names_a + names_w)}
    idx = {}
    for d in days:
        t = day_rows[d]
        where = {}
        for i, (r, v) in enumerate(zip(t["reading"], t["value"])):
            where[(r, v)] = i
        idx[d] = np.array([where.get((r, v), -1) for r, _k, v in sk], np.int64)
    return dict(lines=sk, number=np.array([number[r] for r, _k, _v in sk], np.int32), idx=idx)


def merge_counts(skel, day_counts, sizes, days, a_name, b_name):
    """The second step of the two-step laying: the counts of each trade day (`day_counts[d]` = (n_a, n_b) of the day's counts rows of ONE group, `sizes[d]` = (trades a, trades b)) with the codes and the six
    pairs, the same table `two_group_table` makes in one call."""
    sk = skel["lines"]
    t = {"reading_number": skel["number"], "reading": np.array([r for r, _k, _v in sk], object), "kind": np.array([k for _r, k, _v in sk], object), "value": np.array([v for _r, _k, v in sk], object)}
    is_none = np.array([v == "none" for _r, _k, v in sk], bool)
    code = {}
    for d in days:
        idx = skel["idx"][d]
        na_d, nb_d = day_counts[d]
        Na, Nb = sizes[d]
        na = np.where(idx >= 0, na_d[np.maximum(idx, 0)], np.where(is_none, Na, 0)).astype(np.int32)
        nb = np.where(idx >= 0, nb_d[np.maximum(idx, 0)], np.where(is_none, Nb, 0)).astype(np.int32)
        t[f"n_{a_name}_{d}"], t[f"n_{b_name}_{d}"] = na, nb
        t[f"trades_{a_name}_{d}"], t[f"trades_{b_name}_{d}"] = np.full(len(sk), Na, np.int32), np.full(len(sk), Nb, np.int32)
        code[d] = compare(na, nb, Na, Nb)
        t[f"code_{d}"] = code[d]
    for x in days:
        for y in days:
            if x != y:
                t[f"found_{x}_here_{y}"] = agree(code[x], code[y])
    return pa.table(t)


def compare(na, nb, Na, Nb):
    """The code of a value counted na on the found trade day (of Na trades) and nb on the laid one (of Nb): see CODES."""
    if Na == 0 or Nb == 0:
        return np.full(np.shape(na), 7, np.int8)
    c = np.sign(na.astype(np.int64) * Nb - nb.astype(np.int64) * Na).astype(np.int8)
    return np.where((na < FLOOR) | (nb < FLOOR), 9, c).astype(np.int8)


def pair_applies(words):
    """{(a, b): bool}: the cell moves one way on a and the other way on b."""
    return {(a, b): words[a] in MOVES and words[b] in MOVES and words[a] != words[b] for a, b in PAIRS}


class Engine:
    """The laying of every cell on every reading, once for the real thirds and, for the guards, once for each slide."""

    def __init__(self, days, readings, cells):
        self.days, self.R, self.cells = days, readings, cells
        self.idx_all = {c.cell_number: {d: cell_trades(days[d], c) for d in DAYS} for c in cells.itertuples()}

    def real_thirds(self):
        return {d: self.days[d].thirds for d in DAYS}

    def slid_thirds(self, shift_share):
        """The results (the thirds) of the trades of each direction moved along in time order by a share of the direction's trades, a whole slide; shift_share in (0,1)."""
        out = {}
        for d in DAYS:
            D = self.days[d]
            out[d] = {}
            for m, th in D.thirds.items():
                s = th.copy()
                for dr in ("up", "down"):
                    rows = np.nonzero(D.direction == dr)[0]
                    rows = rows[np.argsort(D.trade[rows], kind="stable")]
                    s[rows] = np.roll(th[rows], max(int(len(rows) * shift_share), 1))
                out[d][m] = s
        return out

    def lay_cell(self, cell, thirds):
        """One cell on every trade day: (words, idx with a line, counts of amounts per day (4 x Ra), counts of words per day, trades without a line per day, the codes of each pair)."""
        words, idx, cA, cW, nol = {}, {}, {}, {}, {}
        for d in DAYS:
            D = self.days[d]
            ia = self.idx_all[cell.cell_number][d]
            idx[d] = ia[D.has[ia]]
            nol[d] = len(ia) - len(idx[d])
            words[d] = moves_word(D, cell, ia, thirds[d]) if len(ia) else rpc.FEW
            cA[d] = counts_amount(self.R.A[d], idx[d])
            cW[d] = counts_word(self.R.W[d], idx[d], [self.R.labels[n] for n in self.R.word])
        applies = pair_applies(words)
        codesA, codesW = {}, {}
        for a, b in PAIRS:
            if not applies[(a, b)]:
                codesA[(a, b)] = np.full((4, len(self.R.amount)), 8, np.int8)
                codesW[(a, b)] = [np.full(len(x), 8, np.int8) for x in cW[a]]
            else:
                Na, Nb = len(idx[a]), len(idx[b])
                codesA[(a, b)] = np.stack([compare(cA[a][k], cA[b][k], Na, Nb) for k in range(4)])
                codesW[(a, b)] = [compare(x, y, Na, Nb) for x, y in zip(cW[a], cW[b])]
        return words, idx, cA, cW, nol, codesA, codesW


# ------------------------------------------------------------------------------------------------------------------ the writing
class Sink:
    def __init__(self, out, readings, cells, days):
        self.out, self.R, self.cells, self.days = Path(out), readings, cells, days
        self.writers = {}
        self.rows = collections.Counter()

    def _w(self, name, table):
        if name not in self.writers:
            self.writers[name] = pq.ParquetWriter(self.out / name, table.schema, compression="zstd")
        self.writers[name].write_table(table)
        self.rows[name] += table.num_rows

    def amounts(self, cell, r):
        words, idx, cA, cW, nol, codesA, codesW = r
        Ra = len(self.R.amount)
        t = {"cell_number": np.full(Ra, cell.cell_number, np.int32), "reading_number": np.arange(Ra, dtype=np.int32)}
        for d in DAYS:
            for k, lab in enumerate(AMOUNT_LABELS):
                t[f"n_{lab}_{d}"] = cA[d][k]
            t[f"trades_with_a_line_{d}"] = np.full(Ra, len(idx[d]), np.int32)
            t[f"trades_without_a_line_{d}"] = np.full(Ra, nol[d], np.int32)
        for a, b in PAIRS:
            for k, lab in enumerate(AMOUNT_LABELS):
                t[f"found_{a}_here_{b}_{lab}"] = codesA[(a, b)][k]
        self._w("research-layers-laid-amounts.parquet", pa.table(t))

    def words(self, cell, r):
        words, idx, cA, cW, nol, codesA, codesW = r
        rows = []
        for j, n in enumerate(self.R.word):
            tot = sum(cW[d][j] for d in DAYS)
            for v in range(len(self.R.labels[n])):       # every label of the reading has its row, count 0 where no trade of the cell holds it: every cell has the same rows
                row = {"cell_number": cell.cell_number, "reading_number": len(self.R.amount) + j, "value": self.R.labels[n][v]}
                for d in DAYS:
                    row[f"n_{d}"] = int(cW[d][j][v])
                    row[f"trades_with_a_line_{d}"] = len(idx[d])
                for a, b in PAIRS:
                    row[f"found_{a}_here_{b}"] = int(codesW[(a, b)][j][v])
                rows.append(row)
        if rows:
            self._w("research-layers-laid-words.parquet", pa.Table.from_pylist(rows))

    def exceptions(self, cell):
        """(ii) among the cell's trades: the exceptions still unexplained, the exceptions explained, and those that are not exceptions, each trade day its own."""
        Ra = len(self.R.amount)
        groups, rows = {}, []
        for d in DAYS:
            D = self.days[d]
            ia = self.idx_all[cell.cell_number][d]
            ia = ia[D.has[ia]]
            u = [D.unexplained.get((cell.length_measure, cell.direction, int(D.trade[t]))) for t in ia]
            groups[d] = {"unexplained": ia[[x == "yes" for x in u]], "explained": ia[[x == "no" for x in u]], "not_an_exception": ia[[x is None for x in u]]}
        t = {"cell_number": np.full(Ra, cell.cell_number, np.int32), "reading_number": np.arange(Ra, dtype=np.int32)}
        cw = {}
        for d in DAYS:
            c = {g: counts_amount(self.R.A[d], i) for g, i in groups[d].items()}
            cw[d] = {g: counts_word(self.R.W[d], i, [self.R.labels[n] for n in self.R.word]) for g, i in groups[d].items()}
            for g, a in c.items():
                for k, lab in enumerate(AMOUNT_LABELS):
                    t[f"n_{g}_{lab}_{d}"] = a[k]
                t[f"trades_{g}_{d}"] = np.full(Ra, len(groups[d][g]), np.int32)
            for k, lab in enumerate(AMOUNT_LABELS):
                t[f"unexplained_against_explained_{lab}_{d}"] = compare(c["unexplained"][k], c["explained"][k], len(groups[d]["unexplained"]), len(groups[d]["explained"]))
        self._w("research-layers-exceptions-amounts.parquet", pa.table(t))
        for j, n in enumerate(self.R.word):
            tot = sum(cw[d][g][j] for d in DAYS for g in cw[d])
            for v in range(len(self.R.labels[n])):       # every label has its row
                row = {"cell_number": cell.cell_number, "reading_number": len(self.R.amount) + j, "value": self.R.labels[n][v]}
                for d in DAYS:
                    for g in cw[d]:
                        row[f"n_{g}_{d}"] = int(cw[d][g][j][v])
                    row[f"unexplained_against_explained_{d}"] = int(compare(cw[d]["unexplained"][j][v:v + 1], cw[d]["explained"][j][v:v + 1], len(groups[d]["unexplained"]), len(groups[d]["explained"]))[0])
                rows.append(row)
        if rows:
            self._w("research-layers-exceptions-words.parquet", pa.Table.from_pylist(rows))

    def by_stretch(self, cell, words):
        """(iii) inside each trade day: the cell's trades by their third, by where in the trade day they fall."""
        rows = []
        th_key = cell.length_measure
        names = {"clock third by place (of the received clock's seconds since 18:00 Eastern)": "clock_seconds_since_18_00_eastern_start_received",
                 "hour in Eastern": "clock_hour_eastern", "in the settlement window": "calendar_in_settlement_window_at_the_tick"}
        for d in DAYS:
            D = self.days[d]
            ia = self.idx_all[cell.cell_number][d]
            ia = ia[D.has[ia]]
            th = D.thirds[th_key][ia]
            for kind, col in names.items():
                if col in self.R.amount:
                    j = self.R.amount.index(col)
                    lab = [AMOUNT_LABELS[c] for c in self.R.A[d][ia, j]]
                else:
                    j = self.R.word.index(col)
                    lab = [self.R.labels[col][c] for c in self.R.W[d][ia, j]]
                for v in sorted(set(lab)):
                    m = np.array([x == v for x in lab])
                    rows.append(dict(cell_number=cell.cell_number, trade_day=d, stretch_kind=kind, stretch_value=v, cell_word_this_trade_day=words[d],
                                     shortest=int((th[m] == 0).sum()), middle=int((th[m] == 1).sum()), longest=int((th[m] == 2).sum())))
        if rows:
            self._w("research-layers-by-stretch.parquet", pa.Table.from_pylist(rows))

    def close(self):
        for w in self.writers.values():
            w.close()


READ_FIRST = """READ FIRST (research-layers-laid)
1. the stored program ends its trades on turns of the 20-second line and by a wait counted in seconds, so a length in seconds is partly set by that rule; a reading of the line, the clock or the trade's own
   timing laid on a length is partly true by construction (the guards, research-layers-slid.csv, lay the same readings on results slid along in time)
2. the stored program's start rule reads the 60-second lean, so the base (the dipole's side at the tick before the start) is partly set by how the trades were made
3. a trade's length is the program's own ending: a finding about length is about the program's trades, not the market
4. a figure that stands once for a whole trade day (storage, positioning, the day's forecast, the sessions since expiry) tells the three trade days apart and no more; with three trade days it cannot be
   shown to be a reason (research-layers-readings.csv: kind `stands once for the trade day`)
5. an amount is placed in three groups among the whole trade day's trades of the direction, later trades included: known only afterwards; the reading itself was known at its tick (L1)
6. a reading that is another reading's own fact again is named (`same_fact_as`) and is not counted twice in the guards' counts; the rows of both are written
7. the floor of five trades (`FLOOR` in research_layers_laid.py) is a choice of ours, not a figure of Greg's; `too few to say` is code 9
8. counts only; PROVISIONAL AND GROSS; nothing here is a rule, an option or a strategy; no reading is ranked or picked
9. THE TWO COUNTS OF READINGS, neither taken for the other: the 1,091 cells hold 148 reading NAMES, and 501 when a reading is counted once for each length measure and direction it stands in
   (338 by name and measure, 245 by name and direction; counted by the main session from the stored cells file)
10. the 1,091 cells are the cells with at least 15 trades on each trade day (`LAID_MIN_TRADES`, the main session's choice of the last session, in one place) whose words are toward the shortest on some
   trade days and toward the longest on the others; EVERY ONE of the 5,515 cells of the stored file is listed in research-layers-cells-all.csv with whether it is laid and, where not, why (its counts on each trade day beside it)
11. research-layers-direction.parquet says what EVERY reading tells about the DIRECTION a trade starts in (DIRECTION_NOTE); a reading is said for everything it tells, entry, hold, exit, length, state
12. the floor says what the code does: `too few to say` where a value holds fewer than FLOOR (five) trades in a comparison of two trade days; the cell-level floor of the older programs is five times the number of values in all
"""


def readings_listing(R, days, out):
    rows = []
    for j, n in enumerate(R.names):
        stands_once = n.startswith("outside once | ")
        rows.append(dict(reading_number=j, reading=n, kind="amount" if j < len(R.amount) else "word",
                         group=n.split(" | ")[0] if n.startswith(("book", "mbo", "outside", "calc-")) else "span/clock/calendar/key" if n.startswith(("span", "clock", "calendar")) else "other",
                         what_it_is_kind="stands once for the trade day" if stands_once else "changes inside the trade day or is the clock and the calendar",
                         constant_on_days=" ".join(R.constant[n]), same_fact_as=R.same_fact_as.get(n, ""), not_laid=""))
    for n, why in sorted(R.aside.items()):
        rows.append(dict(reading_number=-1, reading=n, kind="", group="book" if n.startswith("book |") else "mbo" if n.startswith("mbo |") else "wide", what_it_is_kind="", constant_on_days="", same_fact_as="", not_laid=why))
    with open(out / "research-layers-readings.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with open(out / "research-layers-constants.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["trade_day", "reading", "constant"])
        for n in R.names:
            for d in R.constant[n]:
                w.writerow([d, n, "constant on this trade day: counted as moving nothing"])
    return len(rows)


def run(rows_root, layers, out, only_cells=None):
    rl.refuse_unseen(DAYS)
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    if rows_root in out.parents or out == rows_root:
        raise ValueError(f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    cells = select_cells(rows_root / DAYS[0] / "afterwards" / "prebirth-combine" / "research-prebirth-combine-cells-by-trade-day.csv")
    if only_cells is not None:
        cells = cells.iloc[:only_cells]
    days = {d: Day(rows_root, layers, d) for d in DAYS}
    R = Readings(days)
    eng = Engine(days, R, cells)
    sink = Sink(out, R, cells, days)
    sink.idx_all = eng.idx_all
    thirds = eng.real_thirds()
    cell_rows = []
    for c in cells.itertuples():
        r = eng.lay_cell(c, thirds)
        sink.amounts(c, r)
        sink.words(c, r)
        sink.exceptions(c)
        sink.by_stretch(c, r[0])
        cell_rows.append({**{k: getattr(c, k) for k in ("cell_number", "length_measure", "direction", "reading", "base_value", "reading_value")},
                          **{f"moves_{d}": r[0][d] for d in DAYS}, **{f"cell_trades_{d}": len(eng.idx_all[c.cell_number][d]) for d in DAYS},
                          **{f"trades_without_a_line_{d}": r[4][d] for d in DAYS}})
    sink.close()
    dirs = {d: (np.nonzero(days[d].has & (days[d].direction == "up"))[0], np.nonzero(days[d].has & (days[d].direction == "down"))[0]) for d in DAYS}
    pq.write_table(two_group_table(R, days, dirs, "up", "down", R.Aall), out / "research-layers-direction.parquet", compression="zstd")
    pd.DataFrame(cell_rows).to_csv(out / "research-layers-cells.csv", index=False)
    full = cell_table(rows_root / DAYS[0] / "afterwards" / "prebirth-combine" / "research-prebirth-combine-cells-by-trade-day.csv")
    full.to_csv(out / "research-layers-cells-all.csv", index=False)
    n_read = readings_listing(R, days, out)
    (out / "research-layers-laid-READ-FIRST.txt").write_text(READ_FIRST + "\ncodes: " + json.dumps(CODES) + "\n")
    (out / "research-layers-laid-receipt.json").write_text(json.dumps(dict(cells=len(cells), amount_readings=len(R.amount), word_readings=len(R.word), readings_listed=n_read,
                                                                         lines=dict(sink.rows), floor=FLOOR, peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), indent=1))
    return dict(sink.rows, cells=len(cells))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--layers", required=True, help="the folder the L1 program wrote (research-layers-<day>*.parquet)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.rows_root, a.layers, a.out).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
