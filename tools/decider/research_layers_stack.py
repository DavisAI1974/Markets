"""T6, THE STACKING OF THE START AND DIRECTION PIECES (ticket 48, run 916; Greg, 2026-12-01: "don't forget that the findings can act as a single piece but we should also be looking to stack them together to better
explain trades like we did when we got to 7 of 10 trades"; "Go for the stacking when the laying is done"). Research only: nothing here is a rule, an option or a strategy.

WHAT IT IS. THE KEPT COMBINING PROGRAMS (research_combine.py, research_prebirth_combine.py; THE_RESEARCH_PROCESS_COMBINING_20261130.md steps 1 to 13) take a BASE, take its EXCEPTIONS out (each trade on its own line), lay every
other reading on the exceptions as a SECOND PIECE (an exception is moved by the OTHER trades that share its joint value: the formula of `research_combine.second_pieces`), count each piece on the other trade days (the six pairs, both
ways round, never to disqualify), carry a THIRD PIECE on what the two leave, and list what is still unexplained trade by trade. This program does the same for the moves, for two jobs:
  JOB START: the result is whether a move that took its first step WENT ON against was OVER (a second step against a stop at one; a third step against a stop at two), each kind of move, each direction and each trade day its own.
  JOB DIRECTION: the result is UP against DOWN, each kind of move and each trade day its own.

WHAT I CHANGED FROM THE KEPT DEFINITIONS, AND WHY (said before anything is leaned on).
  1. THE RESULT IS TWO-VALUED. The kept programs split the historic trades into three equal groups by length (shortest, middle, longest) and read a base's lean as the shortest or the longest. Here the result has two values
     (went on | over; up | down) and no middle group exists. The kept formulas are used as they stand with `went on` (or `up`) in the place of `longest` and `over` (or `down`) in the place of `shortest`, and the middle empty:
     a base value's LEAN is the result with more moves (a tie has no lean and so no exceptions); its EXCEPTIONS are the moves whose result is the other one; a second piece MOVES an exception when, among the OTHER moves of the
     cell of the joint value (base value and the reading's value), more share the exception's result than the other result (the formula of `second_pieces`).
  2. THE FORMULA IS RUN ON THE READINGS' CODES, NOT ON LISTS OF WORDS. The kept `second_pieces` takes a dict of word lists for the trades of one trade day; there are 15,000 to 17,000 readings and 13,000 moves a kind, so the
     same counts are made from the code matrices of research_layers_laid.Readings (a code is the word's place in its label list; an amount's code is its third, as in the laying) with `numpy.bincount`: the numbers are the same numbers.
  3. A CELL'S "MOVES THE SPLIT" WORD is the kept `movement` and `moves_word` (research_prebirth_combine.py) with the cell against the base alone: the base alone gives the counts (went on, over) of the moves of the base's value;
     a cell moves the split toward the one result or the other by cross-multiplied counts, `no move` where equal, `too few to say` where the cell holds fewer than FLOOR (five) times the number of results (two): ten moves. The
     pair of trade days is the same way where both days' words are the same, the other way where they differ, `too few` or `does not move` otherwise (`moves_word`); a reading QUALIFIES (leans the same way on all six
     pairs) as in `qualifies`: in every pair at least one of its cells the same way and none the other way. The kept programs' middle third is not carried (there is none). The word for the pair is kept beside it as its record, never as a gate.
  4. THE DIRECTION JOB has no direction to split by: its groups are the kind of move alone (the kept programs split by `up` and `down`). Its readings leave out every reading said OWN OR OTHER against the move's direction (the
     result of that job is that direction); the tape-words column of the same reading, which does not need it, is used in its place (the columns table names the pair), and the readings left out are listed by name.
  5. A MOVE WHOSE SECOND OR THIRD STEP WAS IN THE SAME EXCHANGE EVENT as the step before is in neither result (as in the laying: its own group, listed in `stack-left-out`); a move open at the end of the trade day has no result and is listed.
THE BASES. Named from the one research file (ALL_RESEARCH_IN_ONE_PLACE.md): the other quote running the same way (S-06), the larger size at the best quote (D-01, S-10), the 20-second line's side (D-03), the 60-second dipole's side
(D-04), the hump under way and its side (the shape columns), each READ AT THE TICK BEFORE THE FIRST STEP (Y1); AND, as a second command, every reading the laying shows moving the split the same way on all six pairs (the
reading-level `qualifies` above) is a base of its own, and the THIRD PIECE is laid on a base joined with each second piece that qualifies (`--bases file:`). NO GATE: the merge lists EVERY joint base (a base with a second piece that has exceptions left, `stack-third-bases-facts`, with how it carries on the trade days written beside it as a fact) and the file
`stack-third-bases-<kind>-<job>.json` holds all of them in the form `--bases file:` takes; WHICH are laid as third-piece bases is the file the main session names, and the merge (`--laid file:<that file>`) marks the others `not yet laid`
with their counts, so none is dropped and none is ranked. A base that is not in a
trade day's lines is listed (`stack-readings-*.json`, `bases_not_present`), never dropped without a line.
THE READINGS AND THEIR CLASSES. Every reading carries its class from the columns table (`research_layers_moves.class_of`): the at-the-tick columns (Y1) are what a decider could be handed; the just-before columns (Y2) and the
afterwards columns (the whole life of the hump under way, `afterwards | hump whole life | ...`) are research readings of their own beside them: every reading line carries its class (`reading_class`), and an amount, which the stacking lays as its THIRD AMONG THE TRADE DAY'S MOVES (the thirds placed with later moves included), is `the reading known at <its raw class>; its third of the trade day
known only afterwards`; the BASE'S class (`base_class`) is on every cell line and every exception line, so a stack that uses anything known later says so in its own line. Research knows what came after; a test does not (rule 0c).
THE GUARDS (process step 12), as the kept programs have them: THE SLID RESULTS (the same laying with the results moved along the tape, `--slides`, each slide its own count). THE STORED MOVES ARE IN THE ORDER OF THEIR FIRST STEPS
(shown on the files by the main session, the one research file M-07), so a slide, which moves the results by a share of the moves, moves them ALONG THE TAPE. A slide is given the same movement words and the same six pair words as the real
results, per cell and per reading, and a mark on each cell line where the slide's counts ARE the real ones on every trade day (`slide<k>_counts_equal_the_real_ones_on_every_trade_day`), so a reader sees at once whether a reading
moves the real results more than the slid ones; the number of exceptions each reading moves in each slide stays beside the real one (`stack-slid`). A reading is SET ASIDE ONLY BY A RULE THAT SAYS WHY (`SET_ASIDE_RULES`: a moment of the
clock; the time of day or the calendar; a place on the tape; a key or an identifier), the count set aside by each rule is printed and written; AN AGE OR A DURATION (the book's ages in nanoseconds, the nanoseconds since a run's start) IS LAID,
and a reading no rule names is laid; a constant reading is listed and counts as moving
nothing; a reading that is the BASE'S OWN FACT AGAIN (one value inside each value of the base) is named in the merge and not counted as moving anything (its rows are written). THE FLOOR: `FLOOR` = five, a choice of ours, not a figure
of Greg's, in research_layers_laid.py.
NOTHING IS CUT AND NOTHING IS ORDERED: every reading is laid on every base's exceptions; every cell and every exception is a line; the tables are not sorted by how much a piece moves (the reader sorts them).

THE MERGE writes ONE LINE A CELL (`stack-cells-<kind>-<job>.parquet`: the counts on each trade day, the base alone's, each day's movement and the six pair words side by side), not one line a cell and pair: that was six times the lines and filled the disk on the sample.

THE COMMANDS (the main session's; one trade day and one kind a command for the heavy part, a light merge for the six pairs; each prints its lines, wall clock and peak memory; outputs under `<out>/afterwards/stack/`; 2023-10-18 refused):
    python3 -m tools.decider.research_layers_stack --stack-heavy --t1 <T1 folder> --out <folder> --days <one day> --kinds <one kind> --job start|direction [--bases named|file:<json>] [--slides 3] [--slice i/n]
    python3 -m tools.decider.research_layers_stack --stack-merge --out <folder> --kinds <one kind> --job start|direction
"""
from __future__ import annotations

import argparse
import collections
import csv
import gc
import json
import re
import resource
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from tools.decider import research_layers as rl
from tools.decider import research_layers_laid as lay
from tools.decider import research_layers_moves as lm
from tools.decider import research_prebirth_combine as rpc

JOB = "START and DIRECTION: the stacking"
DAYS = rl.DAYS
KINDS = lm.KINDS
FLOOR = lay.FLOOR
RESULT_WORDS = {"start": ("went on", "over"), "direction": ("up", "down")}
STACK = "stack"
# A reading is set aside ONLY by a rule that says why. An AGE or a DURATION (in nanoseconds, in ticks, in seconds), a SIZE, a COUNT or a SIDE is NOT a moment, a place or an identifier: it recurs on every trade day and is laid. A reading no rule names is laid.
# Each rule: (its name, why, the parts of a name it takes, the beginnings of a name it takes, the ends of a name it takes, a pattern it takes).
SET_ASIDE_RULES = (
    ("a moment of the clock", "names a moment of the clock (a received, exchange or known-from time, a time stamp): it does not recur on another trade day (process step 12)",
     ("known_from_ns", "received_ns", "received_time_ns", "exchange_time_ns", "read moment ns", "tick_exchange_ns", "oldest_temperature_reading"), (), (), None),
    ("the time of day or the calendar", "names the time of day or the calendar: it does not recur on another trade day (process step 12)", (), ("clock_", "calendar_"), (), None),
    ("a place on the tape", "names a place (a position) on the tape, not an amount: laid as its third of the trade day it would be the time of day by another name (process step 12)",
     ("read place on the tape", "position_on_tape", "book_picture_place_used"), ("onset_",), (), r"_position( \||$)"),
    ("a key or an identifier", "is a key or an identifier of the move, the read, the hump or the leg, not a reading of it (process step 12)", ("hump number", "read number"),
     ("move_number", "move_kind", "move_direction", "move |", "line_is_keyed_at", "trade_day"), ("__first_trade_leg", "__last_trade_leg"), None),
)
DIRECTION_RULE = "the direction job leaves out a reading said own or other against the move's direction"
KEY_LINE_RULE = lay.ASIDE_RULE[lay.KEY_REASON]
# FOUND BY A CHECK ON THE REAL FILES (trade legs, runs of the best bid and of the best ask, the three trade days): a laid reading every value of which holds moves of ONE direction only, on every trade day, is the move's direction by another
# name. For the job DIRECTION it is the answer handed in as a reading: set aside by this rule. (The key fields of the lines are not readings at all: research_layers_laid.LINE_KEY_FIELDS.) No word reading is the move's KIND by another name (checked
# across the three kinds on a trade day).
# A quote's run distance at the tick (root/calcs/quote_runs: the quote now minus the price before the run, below zero for a run down) is such a case by its SIGN, which its thirds hide. The OTHER quote's run distance is not, and stays laid.
DIRECTION_BY_ANOTHER_NAME_RULE = ("the move's own direction by another name: every value of the reading, or the sign of every amount, holds moves of one direction only, on every trade day (the answer of the DIRECTION job handed in as a reading). "
                                  "The value is the run or leg BEFORE, so the other way: known at the tick, not only afterwards, and true by construction given that a new run or leg starts")
DIRECTION_BY_ANOTHER_NAME = {"run of the best bid": ("calc-quote_runs.bid_run_direction | at the tick", "calc-quote_runs.bid_run_distance | at the tick"),
                             "run of the best ask": ("calc-quote_runs.ask_run_direction | at the tick", "calc-quote_runs.ask_run_distance | at the tick"),
                             "trade leg": ("prebirth | the trade leg under way at the tick before | direction in the tape's words",)}
BASE_SPECS = (("the larger size at the best quote at the tick before the first step", "@size_state"),
              ("the 20-second line's side at the tick before the first step", f"prebirth | exhaustion 20s | {lm.TICK_LABEL} | side"),
              ("the 60-second dipole's side at the tick before the first step", f"prebirth | dipole 60s | {lm.TICK_LABEL} | side"),
              ("the hump under way at the tick before the first step, its side", f"shape | hump under way {lm.TICK_LABEL} | side"))
OTHER_QUOTE = {"run of the best bid": (("the other quote running the same way: the best ask's run, own or other", "calc-quote_runs.ask_run_direction | at the tick, own or other"),),
               "run of the best ask": (("the other quote running the same way: the best bid's run, own or other", "calc-quote_runs.bid_run_direction | at the tick, own or other"),),
               "trade leg": (("the other quote running the same way: the best bid's run, own or other", "calc-quote_runs.bid_run_direction | at the tick, own or other"),
                             ("the other quote running the same way: the best ask's run, own or other", "calc-quote_runs.ask_run_direction | at the tick, own or other"))}
SECOND_COLUMNS = ("comparison", "direction", "base", "base_value", "reading", "reading_value", "n_one", "n_other")


def named_bases(kind):
    return list(BASE_SPECS) + list(OTHER_QUOTE.get(kind, ()))


def set_aside_rule(name):
    """(the rule's name, why) when a rule names this reading, else None: the reading is laid."""
    for rule, why, parts, starts, ends, pattern in SET_ASIDE_RULES:
        if (starts and name.startswith(starts)) or any(x in name for x in parts) or (ends and name.endswith(ends)) or (pattern and re.search(pattern, name)):
            return rule, why
    return None


def set_aside_reason(name):
    r = set_aside_rule(name)
    return None if r is None else f"{r[0]}: {r[1]}"


# ---------------------------------------------------------------------------------------------------------------- the kept formulas, on codes
def base_lean_and_exceptions(base_lab, y):
    """The base's values with their counts [other result, one result], their lean (1, 0, or -1 on a tie) and the exceptions (a boolean over the moves): research_combine.base_findings with a two-valued result."""
    values, bcode = np.unique(np.asarray(base_lab).astype(str), return_inverse=True)
    counts = np.stack([np.bincount(bcode, weights=(y == r).astype(float), minlength=len(values)).astype(np.int64) for r in (0, 1)], axis=1)
    lean = np.where(counts[:, 1] > counts[:, 0], 1, np.where(counts[:, 0] > counts[:, 1], 0, -1))
    exc = (lean[bcode] >= 0) & (lean[bcode] != y)
    return values, bcode, counts, lean, exc


def lay_pieces(bcode, nb, y, exc, C, ks):
    """Every reading laid on the exceptions as a second piece: per reading the cell counts (base value x reading value x result) and, for each exception, whether the reading moves it
    (research_combine.second_pieces: the OTHER moves of the cell share its result more than the other result)."""
    ex = np.nonzero(exc)[0]
    moved = np.zeros((len(ex), C.shape[1]), bool)
    cells = []
    for j in range(C.shape[1]):
        K = int(ks[j])
        key = bcode * K + C[:, j].astype(np.int64)
        cnt = np.bincount(key * 2 + y, minlength=nb * K * 2).reshape(nb * K, 2)
        cells.append(cnt)
        if len(ex):
            c0, c1 = cnt[key[ex], 0], cnt[key[ex], 1]
            ye = y[ex]
            moved[:, j] = ((ye == 0) & ((c0 - 1) > c1)) | ((ye == 1) & ((c1 - 1) > c0))
    return cells, moved, ex


def slid(y, share):
    """The results moved along the moves in time order (np.roll by a share of the moves): a slide (the guard of the kept programs)."""
    return np.roll(y, max(int(len(y) * share), 1))


def movement(cell, base):
    """research_prebirth_combine.movement with two results: cell and base are (n_one, n_other)."""
    if sum(cell) < FLOOR * 2:
        return rpc.FEW
    a, b = cell[0] * base[1], cell[1] * base[0]
    return "toward the one result" if a > b else "toward the other result" if a < b else "no move"


# ---------------------------------------------------------------------------------------------------------------- the day, the readings, the classes
def load(layers, day, kind):
    """One trade day of one kind of move: the MoveDay with the afterwards columns (the whole life of the hump under way) added as readings of their own, and its Readings (one trade day in memory)."""
    rl.refuse_unseen([day])
    with lm._OneDay((day,)):
        D = lm.MoveDay(layers, day, kind)
        whole = pq.read_table(Path(layers) / lm.AFTERWARDS / f"research-moves-hump-whole-life-{day}.parquet").to_pandas().set_index("move_number")
        added = {f"afterwards | hump whole life | {c}": whole[c].reindex(D.trade).to_numpy() for c in whole.columns if not (c.endswith("__hump_under_way") or c in lm.FIRST_STEP_KEYS)}
        D.wide = pd.concat([D.wide, pd.DataFrame(added, index=D.wide.index)], axis=1)       # all the columns at once, not one insert each
        R = lay.Readings({day: D})
    return D, R


def reading_class(name, tape):
    """(class, note) of a reading from the columns table's rules: the afterwards readings by the whole-life file's rule on their own column, the book and MBO readings known at the tick before the first step."""
    if name == "@size_state":
        return "known at the tick before the first step", "the larger size at the best quote, from the book picture at the tick"
    pre = "afterwards | hump whole life | "
    if name.startswith(pre):
        return lm.class_of(lm.HUMPS_WHOLE_F, name[len(pre):], {})
    if name.startswith(("book |", "mbo |")):
        return "known at the tick before the first step", "the book picture or the MBO messages at the tick before the first step"
    try:
        return lm.class_of(lm.WIDE_F, name, tape)
    except ValueError:
        return "no rule names it", "a reading that no rule of the columns table names (listed)"


def full_class(name, tape, amounts):
    """(class, note) of a reading AS THE STACKING LAYS IT: a word is laid as it stands, so it has its own class; an AMOUNT is laid as its third among the trade day's moves (placed with later moves included), so it is
    `the reading <its raw class>; its third of the trade day known only afterwards` (S4). The raw class is kept in the readings file beside it."""
    c, note = reading_class(name, tape)
    if name in amounts:
        return (f"the reading {c}; its third of the trade day known only afterwards",
                f"{note}; laid as its third among the trade day's moves of the direction (among both directions for the DIRECTION job), the thirds placed with later moves included")
    return c, note


def labels_of(R, D, name, job="start"):
    """The label of every move for a reading (or the named state)."""
    day = D.day
    if name == "@size_state":
        return np.array(D.size_state, object)
    if name in R.amount:
        j = R.amount.index(name)
        return np.array([lay.AMOUNT_LABELS[c] for c in (R.Aall if job == "direction" else R.A)[day][:, j]], object)
    j = R.word.index(name)
    lab = R.labels[name]
    return np.array([lab[c] for c in R.W[day][:, j]], object)


def code_matrix(R, D, job):
    """All readings as one code matrix (moves x readings, uint16) with the number of labels of each: amounts (placed within the direction for START, among both directions for DIRECTION) then words."""
    day = D.day
    A = (R.Aall if job == "direction" else R.A)[day].astype(np.uint16)
    W = R.W[day].astype(np.uint16)
    names = R.amount + R.word
    ks = np.array([len(lay.AMOUNT_LABELS)] * len(R.amount) + [len(R.labels[n]) for n in R.word], np.int64)
    return np.hstack([A, W]), names, ks


def results(D, job, comparison, direction):
    """(the indexes of the moves with a result, the result of each: 1 went on (up), 0 over (down), what is left out and why)."""
    if job == "direction":
        return np.arange(D.N), (D.direction == "up").astype(np.int64), {}
    a, b, c = lm.groups_of(D, comparison, direction, None)
    left = {"same exchange event as the step before": [int(D.trade[i]) for i in c],
            "open at the end of the trade day": [int(D.trade[i]) for i, r in enumerate(D.steps) if D.direction[i] == direction and r["steps_in_all"] is None],
            "stopped before the step this comparison asks about (took fewer steps than the comparison's own step before): in neither the went-on nor the over group by the comparison's definition":
                [int(D.trade[i]) for i, r in enumerate(D.steps) if D.direction[i] == direction and r["steps_in_all"] is not None and r["steps_in_all"] < comparison - 1]}
    idx = np.concatenate([a, b]).astype(int)
    y = np.concatenate([np.ones(len(a), np.int64), np.zeros(len(b), np.int64)])
    order = np.argsort(idx, kind="stable")
    return idx[order], y[order], left


def resolve_bases(spec, kind):
    """`named`, or a json file {kind: [[name, [reading, ...]], ...]} (a base is one reading or several joined)."""
    if spec in (None, "named"):
        return [(n, [r]) for n, r in named_bases(kind)]
    path = Path(spec[5:] if spec.startswith("file:") else spec)
    return [(n, list(rs)) for n, rs in json.loads(path.read_text())[kind]]


def joint_labels(R, D, readings, job="start"):
    labs = [labels_of(R, D, r, job) for r in readings]
    out = labs[0].astype(str)
    for l in labs[1:]:
        out = np.char.add(np.char.add(out, " & "), l.astype(str))
    return out


def tape_words(reading, tape, job):
    """For the DIRECTION job a reading said own or other against the move's direction is read in the tape's words (the same column, not needing the direction)."""
    return tape.get(reading, reading) if job == "direction" else reading


def _w_csv(path, fields, rows):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)
    return len(rows)


# ---------------------------------------------------------------------------------------------------------------- the heavy command: one trade day, one kind
def stack_heavy(layers, out, day, kind, job="start", bases="named", slides=3, part=(0, 1)):
    rl.refuse_unseen([day])
    out = Path(out) / lm.AFTERWARDS / STACK
    out.mkdir(parents=True, exist_ok=True)
    began = time.time()
    D, R = load(layers, day, kind)
    tape = dict(lm.own_other_columns(list(D.wide.columns)))
    C, names, ks = code_matrix(R, D, job)
    amounts = set(R.amount)
    raw_cls = {n: reading_class(n, tape) for n in names}
    cls = {n: full_class(n, tape, amounts) for n in names}
    rules = {n: set_aside_rule(n) for n in names}
    aside = {n: (None if rules[n] is None else f"{rules[n][0]}: {rules[n][1]}") for n in names}
    rule_of = {n: (None if rules[n] is None else rules[n][0]) for n in names}
    for n in names:
        if aside[n] is None and job == "direction" and raw_cls[n][0].startswith("needs the move's direction"):
            aside[n] = "said own or other against the move's direction: the result of the DIRECTION job is that direction (its tape-words column is read instead)"
            rule_of[n] = DIRECTION_RULE
        if aside[n] is None and job == "direction" and n in DIRECTION_BY_ANOTHER_NAME.get(kind, ()):
            aside[n] = DIRECTION_BY_ANOTHER_NAME_RULE
            rule_of[n] = "the move's own direction by another name"
    kept = [i for i, n in enumerate(names) if aside[n] is None]
    Ck = C[:, kept]
    del C
    nk, kk = [names[i] for i in kept], ks[kept]
    word_set = set(R.word)
    present = set(names) | {"@size_state"}
    specs, not_present = [], []
    for bname, readings in resolve_bases(bases, kind):
        rs = [tape_words(r, tape, job) for r in readings]
        (specs if all(r in present for r in rs) else not_present).append((bname, rs))
    specs_mine = specs[part[0]::part[1]]
    offs = np.cumsum([0] + [int(k) for k in kk])
    labdict = []
    for n in nk:
        labdict += list(R.labels[n]) if n in word_set else list(lay.AMOUNT_LABELS)
    comps = [("direction", 0)] if job == "direction" else [(f"{w} against {o}", c) for w, o, c in lm.COMPARISONS]
    dirs = ["all"] if job == "direction" else ["up", "down"]
    bclass = {bname: " + ".join(sorted({full_class(r, tape, amounts)[0] for r in rs})) for bname, rs in specs_mine}       # the base's class (S4): on every cell line and every exception line
    cols = {k: [] for k in ["g", "bv", "j", "li", "a", "b"] + [f"s{s_}{x}" for s_ in range(1, slides + 1) for x in ("a", "b")]}        # g: the group number; s<k>a, s<k>b: the counts of slide k
    gnames, bvals, base_rows, exc_rows, slid_rows, left_rows = [], [], [], [], [], []
    n_cells = 0
    for comp_name, comp in comps:
        for direction in dirs:
            idx, y, left = results(D, job, comp, direction)
            for why, ts in left.items():
                left_rows.append((comp_name, direction, why, ",".join(str(t) for t in ts), len(ts)))
            Cs = Ck[idx]
            for bname, readings in specs_mine:
                base = joint_labels(R, D, readings, job)[idx]
                values, bcode, counts, lean, exc = base_lean_and_exceptions(base, y)
                g = len(gnames)
                gnames.append((comp_name, direction, bname, " & ".join(readings)))
                bvals.append([str(v) for v in values])
                base_at = len(base_rows)
                for bi, v in enumerate(values):
                    base_rows.append([comp_name, direction, bname, bclass[bname], str(v), int(counts[bi, 1]), int(counts[bi, 0]), int(lean[bi])])
                cells, moved, ex = lay_pieces(bcode, len(values), y, exc, Cs, kk)
                nzs = []
                for j, cnt in enumerate(cells):
                    K = int(kk[j])
                    nz = np.nonzero(cnt.any(axis=1))[0]
                    nzs.append(nz)
                    n_cells += len(nz)
                    cols["g"].append(np.full(len(nz), g, np.int32))
                    cols["bv"].append((nz // K).astype(np.int32))
                    cols["j"].append(np.full(len(nz), j, np.int32))
                    cols["li"].append((offs[j] + nz % K).astype(np.int32))
                    cols["a"].append(cnt[nz, 1].astype(np.int32))
                    cols["b"].append(cnt[nz, 0].astype(np.int32))
                packed = np.packbits(moved, axis=1) if len(ex) else np.zeros((0, 0), np.uint8)
                for r, e in enumerate(ex):
                    exc_rows.append((comp_name, direction, bname, bclass[bname], str(values[bcode[e]]), int(D.trade[idx[e]]), int(y[e]), int(moved[r].sum()), packed[r].tobytes()))
                for s in range(slides):
                    ys = slid(y, (s + 1) / (slides + 1))
                    v2, b2, c2, l2, e2 = base_lean_and_exceptions(base, ys)
                    _c, mv, ex2 = lay_pieces(b2, len(v2), ys, e2, Cs, kk)
                    slid_rows.append((comp_name, direction, bname, s + 1, int(len(ex2)), mv.sum(axis=0).astype(np.int32).tolist()))
                    for j, cnt2 in enumerate(_c):                   # the slid counts of the same cells (the same moves sit in the same cells; only the results moved)
                        cols[f"s{s + 1}a"].append(cnt2[nzs[j], 1].astype(np.int32))
                        cols[f"s{s + 1}b"].append(cnt2[nzs[j], 0].astype(np.int32))
                    assert (v2 == values).all()
                    for bi in range(len(values)):
                        base_rows[base_at + bi] += [int(c2[bi, 1]), int(c2[bi, 0])]
                    del _c, mv
                del cells, moved
            del Cs
    tag = f"{kind.replace(' ', '_')}-{day}-{job}-slice{part[0]}of{part[1]}"
    cat = {k: (np.concatenate(v) if v else np.zeros(0, np.int32)) for k, v in cols.items()}
    bv_flat, bv_off = [], [0]
    for v in bvals:
        bv_flat += v
        bv_off.append(len(bv_flat))
    bv_off = np.array(bv_off, np.int64)
    gi = cat["g"].astype(np.int64)
    gl = lambda i: pa.DictionaryArray.from_arrays(pa.array(gi.astype(np.int32)), pa.array([g[i] for g in gnames], pa.string()))
    second = pa.table({
        "comparison": gl(0), "direction": gl(1), "base": gl(2),
        "base_value": pa.DictionaryArray.from_arrays(pa.array((bv_off[gi] + cat["bv"]).astype(np.int32)), pa.array(bv_flat, pa.string())),
        "reading": pa.DictionaryArray.from_arrays(pa.array(cat["j"]), pa.array(nk, pa.string())),
        "reading_value": pa.DictionaryArray.from_arrays(pa.array(cat["li"]), pa.array(labdict, pa.string())),
        "n_one": pa.array(cat["a"]), "n_other": pa.array(cat["b"]),
        **{f"slide{s_}_{x}": pa.array(cat[f"s{s_}{y_}"]) for s_ in range(1, slides + 1) for x, y_ in (("n_one", "a"), ("n_other", "b"))}})
    pq.write_table(second, out / f"stack-second-{tag}.parquet", compression="zstd")
    _w_csv(out / f"stack-base-{tag}.csv", ("comparison", "direction", "base", "base_class", "base_value", "n_one", "n_other", "lean") + tuple(f"slide{s_}_{x}" for s_ in range(1, slides + 1) for x in ("n_one", "n_other")), base_rows)
    schema = pa.schema([("comparison", pa.string()), ("direction", pa.string()), ("base", pa.string()), ("base_class", pa.string()), ("base_value", pa.string()), ("move_number", pa.int64()), ("result_one", pa.int64()),
                        ("how_many_readings_move_it", pa.int64()), ("moved_bits", pa.binary())])
    pq.write_table(pa.Table.from_pylist([dict(zip(schema.names, r)) for r in exc_rows], schema=schema), out / f"stack-exceptions-{tag}.parquet", compression="zstd")
    _w_csv(out / f"stack-slid-{tag}.csv", ("comparison", "direction", "base", "slide", "exceptions", "moved_by_each_reading"), [r[:5] + (json.dumps(r[5]),) for r in slid_rows])
    _w_csv(out / f"stack-left-out-{tag}.csv", ("comparison", "direction", "why", "moves", "count"), left_rows)
    meta = dict(trade_day=day, kind=kind, job=job, result_words=list(RESULT_WORDS[job]), floor=FLOOR, bases_laid=[dict(base=b[0], readings=b[1]) for b in specs_mine],
                bases_not_present=[dict(base=b[0], readings=b[1]) for b in not_present],
                base_class=bclass, slides=slides,
                readings=[dict(number=i, reading=n, kind="word" if n in word_set else "amount", reading_class=cls[n][0], raw_class=raw_cls[n][0], class_note=cls[n][1], constant_on_this_day=day in R.constant.get(n, [])) for i, n in enumerate(nk)],
                set_aside=[dict(reading=n, rule=rule_of[n], why=aside[n]) for n in names if aside[n]],
                set_aside_keys_of_the_lines=[dict(reading=n, rule=KEY_LINE_RULE, why=why) for n, why in sorted(R.aside.items()) if why == lay.KEY_REASON],          # never a reading: listed, not among `names`
                set_aside_not_readings=[dict(reading=n, rule=lay.ASIDE_RULE[why], why=why) for n, why in sorted(R.aside.items()) if why != lay.KEY_REASON],          # the rest of what never became a reading, each under its own rule
                classes_of_readings_not_known_at_the_tick=sorted({c[0] for c in cls.values() if c[0] != "known at the tick before the first step"}))
    (out / f"stack-readings-{tag}.json").write_text(json.dumps(meta))
    by_rule = collections.Counter(rule_of[n] for n in names if aside[n])
    lines = dict(cells=n_cells, exceptions=len(exc_rows), slid_counts=len(slid_rows), readings_laid=len(nk), readings_set_aside=sum(by_rule.values()), set_aside_by_rule=dict(by_rule), moves=int(D.N), key_fields_of_the_lines_set_aside=sum(1 for v in R.aside.values() if v == lay.KEY_REASON))
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    del D, R, Ck
    gc.collect()
    return dict(lines=lines, wall_clock_s=round(time.time() - began, 1), peak_memory_mb=round(peak, 1), bases=[b[0] for b in specs_mine], tag=tag)


# ---------------------------------------------------------------------------------------------------------------- the light merge: the six pairs
MOVE_WORDS = (rpc.FEW, "toward the one result", "toward the other result", "no move")      # a cell's movement, as codes 0 to 3
PAIR_WORDS = (rpc.FEW, rpc.NO_MOVE, rpc.SAME, rpc.OTHER)                                  # a pair's word, as codes 0 to 3


def move_codes(a, b, A, B):
    """research_prebirth_combine.movement for arrays: cell counts (a, b) against the base alone's (A, B), cross-multiplied; 0 too few, 1 toward the one result, 2 toward the other, 3 no move."""
    lhs, rhs = a * B, b * A
    return np.where((a + b) < FLOOR * 2, 0, np.where(lhs > rhs, 1, np.where(lhs < rhs, 2, 3))).astype(np.int8)


def pair_codes(mf, mh):
    """research_prebirth_combine.moves_word for arrays: 0 too few, 1 does not move, 2 the same way, 3 the other way."""
    return np.where((mf == 0) | (mh == 0), 0, np.where((mf == 3) | (mh == 3), 1, np.where(mf == mh, 2, 3))).astype(np.int8)


def _day_frames(folder, k_, day, job):
    import pandas as pd
    return [pq.read_table(f).to_pandas() for f in sorted(Path(folder).glob(f"stack-second-{k_}-{day}-{job}-slice*.parquet"))], \
        [pd.read_csv(f, dtype=str, keep_default_na=False) for f in sorted(Path(folder).glob(f"stack-base-{k_}-{day}-{job}-slice*.csv"))]


def _dict_col(codes, words):
    return pa.DictionaryArray.from_arrays(pa.array(np.asarray(codes, np.int8)), pa.array(list(words), pa.string()))


def _moved_counts(folder, k_, d, job):
    """From each exception's packed bits: per group (comparison, direction, base) the number of exceptions and, per reading NAME, how many of them the reading moves, on one trade day."""
    out = {}
    for f in sorted(Path(folder).glob(f"stack-exceptions-{k_}-{d}-{job}-slice*.parquet")):
        names = [r["reading"] for r in json.loads(Path(str(f).replace("stack-exceptions-", "stack-readings-").replace(".parquet", ".json")).read_text())["readings"]]
        n = len(names)
        t = pq.read_table(f, columns=["comparison", "direction", "base", "moved_bits"]).to_pandas()
        for key, g in t.groupby(["comparison", "direction", "base"], sort=True):
            tot, cnt = out.get(key, (0, collections.Counter()))
            bits = g.moved_bits.tolist()
            for lo in range(0, len(bits), 2000):
                chunk = bits[lo:lo + 2000]
                if n:
                    m = np.unpackbits(np.frombuffer(b"".join(chunk), np.uint8).reshape(len(chunk), -1), axis=1)[:, :n].sum(axis=0)
                    for i in np.nonzero(m)[0]:
                        cnt[names[i]] += int(m[i])
            out[key] = (tot + len(g), cnt)
    return out


def merge(out, kind, job="start", days=DAYS, laid=None):
    """The six pairs, ONE LINE A CELL (the cell's counts on each trade day, the base alone's counts on each, each day's movement and the six pair words side by side; one line a cell and pair would be six times the lines and
    filled the disk on the sample), a group (comparison, direction, base) at a time; and for each slide the same movement and pair words, with a mark where the slide's counts are the real ones. Then which readings qualify
    (a fact beside each reading, never a gate), the base's own fact again, the constants, EVERY joint base (a base with a second piece that has exceptions left) with how it carries beside it as a fact, which of them are laid
    (the file `laid`, as the heavy step's `--bases file:`) and which are `not yet laid`, and each exception with the readings that move it. Everything is written, nothing sorted or cut."""
    rl.refuse_unseen(list(days))
    folder = Path(out) / lm.AFTERWARDS / STACK
    k_ = kind.replace(" ", "_")
    pairs = [(a, b) for a in days for b in days if a != b]
    meta = {d: [json.loads(f.read_text()) for f in sorted(folder.glob(f"stack-readings-{k_}-{d}-{job}-slice*.json"))] for d in days}
    classes, base_classes = {}, {}
    for d in days:
        for m in meta[d]:
            base_classes.update(m["base_class"])
            for r in m["readings"]:
                classes[r["reading"]] = r["reading_class"]
    n_slides = min(m["slides"] for d in days for m in meta[d])
    sl = range(1, n_slides + 1)
    frames = {d: _day_frames(folder, k_, d, job) for d in days}
    groups = sorted({(r["comparison"], r["direction"], r["base"]) for d in days for bf in frames[d][1] for r in bf.to_dict("records")})
    moved = {d: _moved_counts(folder, k_, d, job) for d in days}
    laid_names = set()
    if laid:
        laid_names = {x[0] for x in json.loads(Path(laid[5:] if str(laid).startswith("file:") else laid).read_text()).get(kind, [])}
    cell_cols = ["comparison", "direction", "base", "base_class", "base_value", "reading", "reading_value", "reading_class"] + [f"{d}_{x}" for d in days for x in ("n_one", "n_other", "base_n_one", "base_n_other")]
    writer, n_cells, qual_rows, joint, joint_lines, own_n, const_n = None, 0, [], {}, [], 0, 0
    base_readings = {b["base"]: b["readings"] for d in days for m in meta[d] for b in m["bases_laid"]}
    for (comp, direction, base) in groups:
        M = None
        for d in days:
            keep = ["base_value", "reading", "reading_value", "n_one", "n_other"] + [f"slide{s_}_{x}" for s_ in sl for x in ("n_one", "n_other")]
            parts = [f[(f.comparison.astype(str) == comp) & (f.direction.astype(str) == direction) & (f.base.astype(str) == base)] for f in frames[d][0]]
            df = pd.concat([p[keep].astype({"base_value": str, "reading": str, "reading_value": str}) for p in parts], ignore_index=True) if parts else pd.DataFrame(columns=keep)
            df = df.rename(columns={c: f"{d}_{c}" for c in keep if c.endswith(("n_one", "n_other"))})
            M = df if M is None else M.merge(df, on=["base_value", "reading", "reading_value"], how="outer")
        bmap, smap = {}, {}
        for d in days:
            bs = pd.concat([b[(b.comparison == comp) & (b.direction == direction) & (b.base == base)] for b in frames[d][1]], ignore_index=True)
            bmap[d] = {r.base_value: (int(r.n_one), int(r.n_other)) for r in bs.itertuples()}
            for s_ in sl:
                smap[(d, s_)] = {r["base_value"]: (int(r[f"slide{s_}_n_one"]), int(r[f"slide{s_}_n_other"])) for r in bs.to_dict("records")}
            for c in [f"{d}_n_one", f"{d}_n_other"] + [f"{d}_slide{s_}_{x}" for s_ in sl for x in ("n_one", "n_other")]:
                M[c] = M[c].fillna(0).astype(np.int64)
            M[f"{d}_base_n_one"] = M.base_value.map(lambda v: bmap[d].get(v, (0, 0))[0]).astype(np.int64)
            M[f"{d}_base_n_other"] = M.base_value.map(lambda v: bmap[d].get(v, (0, 0))[1]).astype(np.int64)
            M[f"{d}_movement"] = move_codes(M[f"{d}_n_one"].to_numpy(), M[f"{d}_n_other"].to_numpy(), M[f"{d}_base_n_one"].to_numpy(), M[f"{d}_base_n_other"].to_numpy())
            for s_ in sl:
                M[f"{d}_slide{s_}_base_n_one"] = M.base_value.map(lambda v: smap[(d, s_)].get(v, (0, 0))[0]).astype(np.int64)
                M[f"{d}_slide{s_}_base_n_other"] = M.base_value.map(lambda v: smap[(d, s_)].get(v, (0, 0))[1]).astype(np.int64)
                M[f"{d}_slide{s_}_movement"] = move_codes(M[f"{d}_slide{s_}_n_one"].to_numpy(), M[f"{d}_slide{s_}_n_other"].to_numpy(), M[f"{d}_slide{s_}_base_n_one"].to_numpy(), M[f"{d}_slide{s_}_base_n_other"].to_numpy())
        for a, b in pairs:
            M[f"pair_{a}_to_{b}"] = pair_codes(M[f"{a}_movement"].to_numpy(), M[f"{b}_movement"].to_numpy())
            for s_ in sl:
                M[f"slide{s_}_pair_{a}_to_{b}"] = pair_codes(M[f"{a}_slide{s_}_movement"].to_numpy(), M[f"{b}_slide{s_}_movement"].to_numpy())
        M["comparison"], M["direction"], M["base"], M["base_class"] = comp, direction, base, base_classes.get(base, "")
        M["reading_class"] = M.reading.map(lambda r: classes.get(r, ""))
        out_t = {c: M[c].astype(str).tolist() if M[c].dtype == object else M[c].to_numpy() for c in cell_cols}
        for d in days:
            out_t[f"{d}_movement"] = _dict_col(M[f"{d}_movement"], MOVE_WORDS)
        for a, b in pairs:
            out_t[f"pair_{a}_to_{b}"] = _dict_col(M[f"pair_{a}_to_{b}"], PAIR_WORDS)
        for s_ in sl:
            for d in days:
                out_t[f"slide{s_}_{d}_movement"] = _dict_col(M[f"{d}_slide{s_}_movement"], MOVE_WORDS)
            for a, b in pairs:
                out_t[f"slide{s_}_pair_{a}_to_{b}"] = _dict_col(M[f"slide{s_}_pair_{a}_to_{b}"], PAIR_WORDS)
            out_t[f"slide{s_}_counts_equal_the_real_ones_on_every_trade_day"] = np.logical_and.reduce([(M[f"{d}_slide{s_}_n_one"] == M[f"{d}_n_one"]) & (M[f"{d}_slide{s_}_n_other"] == M[f"{d}_n_other"]) for d in days])
        t = pa.table(out_t)
        writer = writer or pq.ParquetWriter(folder / f"stack-cells-{k_}-{job}.parquet", t.schema, compression="zstd")
        writer.write_table(t)
        n_cells += len(M)
        rid, rnames = pd.factorize(M.reading)
        def count(prefix, word):
            return np.stack([np.bincount(rid, weights=(M[f"{prefix}pair_{a}_to_{b}"] == word).to_numpy(), minlength=len(rnames)) for a, b in pairs], axis=1)
        same, other = count("", 2), count("", 3)
        s_same = {s_: count(f"slide{s_}_", 2) for s_ in sl}
        s_other = {s_: count(f"slide{s_}_", 3) for s_ in sl}
        overall = M.groupby("reading").reading_value.nunique()
        inside = M.groupby(["reading", "base_value"]).reading_value.nunique().groupby("reading").max()
        n_exc = {d: moved[d].get((comp, direction, base), (0, collections.Counter()))[0] for d in days}
        for i, name in enumerate(rnames):
            const = overall[name] == 1
            own = overall[name] > 1 and inside[name] == 1
            q = bool(((same[i] > 0) & (other[i] == 0)).all())
            note = "constant: moves nothing" if const else "the base's own fact again: not counted as moving anything" if own else ""
            own_n += int(own)
            const_n += int(const)
            row = [comp, direction, base, base_classes.get(base, ""), name, classes.get(name, ""), bool(q and not note), note,
                   json.dumps({f"{a}->{b}": int(same[i][j]) for j, (a, b) in enumerate(pairs)}), json.dumps({f"{a}->{b}": int(other[i][j]) for j, (a, b) in enumerate(pairs)})]
            for s_ in sl:
                row += [bool(((s_same[s_][i] > 0) & (s_other[s_][i] == 0)).all() and not note), json.dumps({f"{a}->{b}": int(s_same[s_][i][j]) for j, (a, b) in enumerate(pairs)}),
                        json.dumps({f"{a}->{b}": int(s_other[s_][i][j]) for j, (a, b) in enumerate(pairs)})]
            qual_rows.append(tuple(row))
            mv = {d: moved[d].get((comp, direction, base), (0, collections.Counter()))[1].get(name, 0) for d in days}
            left = {d: n_exc[d] - mv[d] for d in days}
            if any(mv[d] > 0 for d in days) and any(left[d] > 0 for d in days):                     # a base with a second piece that has exceptions left: EVERY one is listed (no gate)
                jname = f"{base} joined with {name}"
                joint.setdefault((base, name), (jname, base_readings.get(base, []) + [name]))
                joint_lines.append((comp, direction, base, base_classes.get(base, ""), name, classes.get(name, ""), "laid" if jname in laid_names else "not yet laid", note,
                                    *[x for d in days for x in (n_exc[d], mv[d], left[d])], bool(q and not note)))
        del M, out_t, t
        gc.collect()
    if writer:
        writer.close()
    qfields = ["comparison", "direction", "base", "base_class", "reading", "reading_class", "leans_the_same_way_on_all_pairs", "note", "cells_the_same_way_by_pair", "cells_the_other_way_by_pair"]
    for s_ in sl:
        qfields += [f"slide{s_}_leans_the_same_way_on_all_pairs", f"slide{s_}_cells_the_same_way_by_pair", f"slide{s_}_cells_the_other_way_by_pair"]
    _w_csv(folder / f"stack-readings-six-pairs-{k_}-{job}.csv", tuple(qfields), qual_rows)
    _w_csv(folder / f"stack-third-bases-facts-{k_}-{job}.csv", ("comparison", "direction", "base", "base_class", "reading", "reading_class", "status", "note",
                                                              *[f"{x}_{d}" for d in days for x in ("exceptions_of_the_base", "exceptions_this_reading_moves", "exceptions_left")], "this_reading_leans_the_same_way_on_all_pairs"), joint_lines)
    (folder / f"stack-third-bases-{k_}-{job}.json").write_text(json.dumps({kind: [[v[0], v[1]] for _k, v in sorted(joint.items())]}))
    # every exception, with how many readings move it, and (in the parquet) WHICH readings move it and each one's class
    csv_fields = ("trade_day", "comparison", "direction", "base", "base_class", "base_value", "move_number", "result_one", "how_many_readings_move_it")
    n_exc_all, unexplained = 0, []
    sch = pa.schema([("trade_day", pa.string()), ("comparison", pa.string()), ("direction", pa.string()), ("base", pa.string()), ("base_class", pa.string()), ("base_value", pa.string()),
                     ("move_number", pa.int64()), ("result_one", pa.int64()), ("how_many_readings_move_it", pa.int64()), ("readings_that_move_it", pa.list_(pa.string())), ("classes_of_the_readings_that_move_it", pa.list_(pa.string()))])
    w_exc = pq.ParquetWriter(folder / f"stack-exceptions-moved-by-{k_}-{job}.parquet", sch, compression="zstd")
    with open(folder / f"stack-exceptions-all-{k_}-{job}.csv", "w", newline="") as fh:
        wc = csv.writer(fh, lineterminator="\n")
        wc.writerow(csv_fields)
        for d in days:
            for f in sorted(folder.glob(f"stack-exceptions-{k_}-{d}-{job}-slice*.parquet")):
                rd = json.loads(Path(str(f).replace("stack-exceptions-", "stack-readings-").replace(".parquet", ".json")).read_text())["readings"]
                names = [r["reading"] for r in rd]
                rcls = [r["reading_class"] for r in rd]
                pf = pq.ParquetFile(f)
                for batch in pf.iter_batches(batch_size=2000):
                    t = batch.to_pydict()
                    cols_ = {k: [] for k in sch.names}
                    for i in range(len(t["move_number"])):
                        row = (d, t["comparison"][i], t["direction"][i], t["base"][i], t["base_class"][i], t["base_value"][i], t["move_number"][i], t["result_one"][i], t["how_many_readings_move_it"][i])
                        wc.writerow(row)
                        n_exc_all += 1
                        if row[-1] == 0:
                            unexplained.append(row)
                        idx = np.nonzero(np.unpackbits(np.frombuffer(t["moved_bits"][i], np.uint8))[:len(names)])[0] if len(names) else []
                        for k, v in zip(sch.names, row + ([names[j] for j in idx], [rcls[j] for j in idx])):
                            cols_[k].append(v)
                    w_exc.write_table(pa.table(cols_, schema=sch))
    w_exc.close()
    _w_csv(folder / f"stack-still-unexplained-{k_}-{job}.csv", csv_fields, unexplained)
    set_aside = sorted({(d, s["reading"], s.get("rule", ""), s["why"]) for d in days for m in meta[d] for s in m["set_aside"] + m["set_aside_keys_of_the_lines"] + m["set_aside_not_readings"]})
    _w_csv(folder / f"stack-set-aside-{k_}-{job}.csv", ("trade_day", "reading", "rule", "why"), set_aside)
    by_rule = {d: dict(collections.Counter(x[2] for x in set_aside if x[0] == d)) for d in days}
    return dict(cells=n_cells, readings=len(qual_rows), qualifying=sum(1 for r in qual_rows if r[6]), own_fact=own_n, constant=const_n, exceptions=n_exc_all, unexplained=len(unexplained),
                joint_bases=len(joint), joint_base_lines=len(joint_lines), set_aside=len(set_aside), set_aside_by_rule=by_rule)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stack-heavy", action="store_true")
    ap.add_argument("--stack-merge", action="store_true")
    ap.add_argument("--t1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", nargs="*", default=None)
    ap.add_argument("--kinds", nargs="*", default=None)
    ap.add_argument("--job", default="start", choices=("start", "direction"))
    ap.add_argument("--bases", default="named")
    ap.add_argument("--slides", type=int, default=3)
    ap.add_argument("--slice", default="0/1")
    ap.add_argument("--laid", default=None, help="the merge: the file (`file:<json>`, the same file given to the heavy step as --bases) naming the joint bases that are laid; the others are listed `not yet laid`")
    a = ap.parse_args(argv)
    began = time.time()
    if a.stack_heavy:
        if not a.t1 or not a.days or len(a.days) != 1 or not a.kinds or len(a.kinds) != 1:
            ap.error("--stack-heavy needs --t1, ONE trade day and ONE kind")
        i, n = (int(x) for x in a.slice.split("/"))
        r = stack_heavy(a.t1, a.out, a.days[0], a.kinds[0], a.job, a.bases, a.slides, (i, n))
        print(a.days[0], a.kinds[0], r["lines"], "| wall clock", r["wall_clock_s"], "s | peak memory", r["peak_memory_mb"], "MB")
        return
    if a.stack_merge:
        if not a.kinds or len(a.kinds) != 1:
            ap.error("--stack-merge needs ONE kind")
        days = tuple(a.days) if a.days else tuple(DAYS)
        rl.refuse_unseen(list(days))
        r = merge(a.out, a.kinds[0], a.job, days, a.laid)
        print(a.kinds[0], r, "| wall clock", round(time.time() - began, 1), "s | peak memory", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1), "MB")
        return
    ap.error("--stack-heavy or --stack-merge")


if __name__ == "__main__":
    main()
