"""JOB START: THE LAYERS AT A MOVE'S FIRST STEP (ticket 48, run 916, points T1, T3, T4; Greg 2026-12-01: the four jobs START, DIRECTION, HOLD, EXIT; "That's great that it tells when it starts ... it's valuable info").

WHAT IT STANDS ON (the research already found, `RESEARCH_PAPER_20261123.md` and the scout's list `second-job.md` part B):
- finding 1: most moves are over at the moment they can first be known (of 27,010 | 29,545 | 28,675 runs of the quote that ended, 21,420 | 23,943 | 22,099 took one step only; trade legs 3,878 | 4,580 | 3,281 of 6,118 | 6,906 | 5,659);
- finding 2: a one-step trade leg is mostly the print bouncing between bid and offer;
- finding 3 and CL05/CL11: where the 20-second line or the dipole stands AT a first step says little (a trade leg's first step is a print that is already in the 20-second line: `FIRST_STEP_NOTE`);
- the register's piece 12: the larger size at the best quote goes with the quote's next change about two to one (all six pairs of trade days); the paper: "Nothing yet warns BEFORE a move's first step".
The question of START is: WHAT STANDS BEFORE A MOVE THAT GOES ON, against a move that is over at its first step, against no move.

T1. Beside the historic trades of `research_layers.py`, the first step of EVERY stored move (`research-threads/research-moves-<day>.parquet`: 33,131 | 36,454 | 34,337 moves: trade legs, runs of the best bid, runs of the best ask, each with its
direction and `steps_in_all`): THE LINE IS KEYED AT THE FIRST-STEP TICK (its key is the move and `onset_position_on_tape` = `first_step_position`; the move's kind and direction are known there); every reading is read at THE TICK BEFORE
the first step and is known by it: the same readings as L1 (the full book by level, the MBO messages of the stretch before, the calculations' state, the clock and the calendar, the outside columns) and the PRE-BIRTH readings of research_prebirth.py:
the 60-second dipole and the 20-second line at the read before the first step (value, side own | other | none against the move's direction, change since the read before, the value 20 and 60 seconds before), the 20-second flow's bought, sold and sum,
and the trade leg under way (momentum). "The trade before" of a line is the move before in the stored order and "since the trade before ended" is since that move's own first step (`move_kind`, `move_direction` and `steps_in_all` are in the line:
steps_in_all is how the move ended and is KNOWN ONLY AFTERWARDS: it is not a reading, it is the result the laying (T2) is made against, and it is written in the afterwards table `research-moves-steps-<day>.parquet`, not beside the readings).
T3. `step_table`: the second and third steps of each move (their tape positions, from `calc-quote_runs` and `calc-leg_peaks`) and whether each lies in THE SAME EXCHANGE EVENT as the step before (`STEPS_NOTE`, further-research item 18): such a step did not
follow anything; those moves are kept in a group of their own in the laying.
T4. `no_move_ticks`: counts only: the tape trades where no move's first step falls (what reading the same T1 readings there would take).
It writes a part at a time (`CHUNK` moves) and frees a trade day before the next (the L1 run peaked at 7.6 GB with the three trade days held together): one trade day holds its rows, calculations and facts while it is read.

    python3 -m tools.decider.research_layers_moves --rows-root /home/user/out/rows --out <a folder> --days 20231002      (a whole trade day: the main session's; `--first-of-each-kind N` is the part run)
"""
from __future__ import annotations

import argparse
import gc
import glob
import json
import resource
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from tools.decider import research_layers as rl
from tools.decider import research_layers_laid as lay
from tools.decider import research_prebirth as pb

JOB = "START"
DAYS = rl.DAYS
KINDS = ("run of the best bid", "run of the best ask", "trade leg")
CHUNK = 2000
STEPS_NOTE = ("further-research item 18, never counted before: a second or third step in THE SAME EXCHANGE EVENT as the step before (one order trading through several levels) did not follow anything; "
              "found by the exchange_event column of the rows at the two steps' tape positions")
FIRST_STEP_NOTE = ("finding 3 of the research paper: a trade leg's first step is a print and that print is already in the 20-second line and the flow: any reading of the line or the flow at the first step "
                   "(and the pre-birth reading at the tick before it, which excludes that print) says so beside it")
PREP_CACHE = {}
LINES = (("dipole 60s", "lean-60s"), ("exhaustion 20s", "line-20s"))


def load_moves(folder, day):
    """Every stored move in the stored order as a pseudo trade for research_layers: `trade` is its number in the file, `side` buy for up and sell for down, `onset_position_on_tape` its first step's place."""
    t = pq.read_table(Path(folder) / "research-threads" / f"research-moves-{day}.parquet", columns=["move", "direction", "move_start_position", "first_step_position", "first_step_received_ns", "steps_in_all"]).to_pylist()
    out = []
    for i, m in enumerate(t):
        out.append(dict(trade=i, move=m["move"], direction=m["direction"], side="buy" if m["direction"] == "up" else "sell", first_step_position=m["first_step_position"], move_start_position=m["move_start_position"],
                        onset_position_on_tape=m["first_step_position"], onset_received_ns=m["first_step_received_ns"], end_position_on_tape=m["first_step_position"], end_received_ns=m["first_step_received_ns"],
                        steps_in_all=m["steps_in_all"]))
    return out


def first_of_each_kind(moves, n):
    pick = [m for kind in KINDS for m in [x for x in moves if x["move"] == kind][:n]]
    return sorted(pick, key=lambda m: m["trade"])


def load_tapes(folder, day):
    return np.asarray(pq.read_table(Path(folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy(), np.int64)


def load_legs(folder, day, n):
    """The trade leg under way at each row (momentum): direction and steps so far, by row index."""
    fs = rl.part_files(folder, "calc-leg_peaks", day)
    t = pa.concat_tables([pq.read_table(f, columns=["leg_direction", "leg_steps"]) for f in fs]).slice(0, n)
    return np.array(t.column(0).to_pylist(), dtype=object), np.array([-1 if x is None else x for x in t.column(1).to_pylist()], np.int64)


def prebirth_for(pr, ctx, k, tick):
    """The pre-birth readings of research_prebirth.py at the tick before the first step: each line's last read strictly before the first step's tick (by moment, then by tape position), said relative to the move's direction;
    the trade leg under way at the tick (momentum). Every value is read at or before the tick."""
    t = ctx.trades[k]
    L = {}
    for name, f in LINES:
        r = pr.reads[f]
        i = r.before(t["onset_received_ns"], t["onset_position_on_tape"])
        cur = r.v["flow"][i] if i >= 0 else None
        prv = r.v["flow"][i - 1] if i >= 1 else None
        key = f"prebirth | {name} | at the tick before"
        L[key + " | value"] = cur
        L[key + " | side"] = pb._relative(cur, t["side"])
        L[key + " | change since the read before"] = pb._change(cur, prv, t["side"], True)
        for span in (20, 60):
            j = min(r.at(int(r.m[i]) - span * rl.NS) if i >= 0 else -1, i)
            L[key + f" | value {span} seconds before"] = r.v["flow"][j] if j >= 0 else None
        if f == "line-20s":
            for w in ("bought", "sold", "sum"):
                a = r.v[w][i] if i >= 0 else None
                b = r.v[w][i - 1] if i >= 1 else None
                L[f"prebirth | 20s flow {w} | at the tick before | value"] = a
                L[f"prebirth | 20s flow {w} | at the tick before | change since the read before"] = pb._change(a, b, t["side"], False)
        L[f"prebirth | {name} | at the tick before | read moment ns"] = int(r.m[i]) if i >= 0 else None
    d = pr.legs[0][tick]
    L["prebirth | the trade leg under way at the tick before | direction"] = None if d is None else ("own" if (d == "up") == (t["side"] == "buy") else "other")
    L["prebirth | the trade leg under way at the tick before | steps so far"] = int(pr.legs[1][tick]) if pr.legs[1][tick] >= 0 else None
    return L


def _key_extra(t):
    return dict(move=t["move"], move_direction=t["direction"])


def _extra(pr):
    def fn(ctx, k, tick, prev_end):
        t = ctx.trades[k]
        out = prebirth_for(pr, ctx, k, tick)
        out.update(move_kind=t["move"], move_direction=t["direction"], move_number=t["trade"], line_is_keyed_at="the first step's tick; every reading at the tick before it")
        return out
    return fn


def prepare_moves(rows_root, day, moves, first_trades=None):
    folder = Path(rows_root) / day
    pr = rl.prepare(rows_root, day, moves, load_tapes(folder, day), first_trades)
    pr.reads = {f: pb.Reads(folder / "crypto-ng-tick" / f"crypto-ng-tick-{f}-{day}.parquet") for _n, f in LINES}
    pr.legs = load_legs(folder, day, len(pr.R["position_on_tape"]))
    return pr


def build_moves(rows_root, day, moves):
    """The lines of the given moves (a part run): (wide, book, mbo, set aside, ctx)."""
    pr = prepare_moves(rows_root, day, moves, first_trades=len(moves))
    PREP_CACHE["prep"] = pr
    wide, book, mbo, aside = [], [], [], []
    for k, w, bl, ml in rl.lines_for(pr, range(len(moves)), extra_fn=_extra(pr), key_extra=_key_extra):
        if w is None:
            aside.append(dict(trade=moves[k]["trade"], reason=bl))
        else:
            wide.append(w)
            book += bl
            mbo += ml
    return wide, book, mbo, aside, pr.ctx


# ---------------------------------------------------------------------------------------------------------------- T3 the steps of a move
def step_table(folder, day, only_first=None, moves=None):
    """For each move: the tape positions of its second and third step and whether each lies in the same exchange event as the step before. Known only afterwards (the result of the move)."""
    folder = Path(folder)
    moves = moves if moves is not None else load_moves(folder, day)[:only_first]
    rows = pa.concat_tables([pq.read_table(f, columns=["position_on_tape", "exchange_event"]) for f in rl.part_files(folder, "rows", day)])
    pos, ev = rows.column(0).to_numpy(), rows.column(1).to_numpy()
    q = pa.concat_tables([pq.read_table(f, columns=["bid_run_start_position", "bid_run_moves", "ask_run_start_position", "ask_run_moves"]) for f in rl.part_files(folder, "calc-quote_runs", day)])
    g = pa.concat_tables([pq.read_table(f, columns=["leg_first_trade_position", "leg_steps"]) for f in rl.part_files(folder, "calc-leg_peaks", day)])
    first = {}
    for kind, (sc, mc, tab) in {"run of the best bid": ("bid_run_start_position", "bid_run_moves", q), "run of the best ask": ("ask_run_start_position", "ask_run_moves", q),
                                "trade leg": ("leg_first_trade_position", "leg_steps", g)}.items():
        start = np.array(tab.column(sc).fill_null(-1).to_numpy(zero_copy_only=False), np.int64)
        n = np.array(tab.column(mc).fill_null(-1).to_numpy(zero_copy_only=False), np.int64)
        for step in (2, 3):
            idx = np.nonzero(n == step)[0]
            u, first_i = np.unique(start[idx], return_index=True)
            first[(kind, step)] = dict(zip(u.tolist(), pos[idx[first_i]].tolist()))
    out = []
    for m in moves:
        row = dict(move_number=m["trade"], move_kind=m["move"], move_direction=m["direction"], first_step_position=m["first_step_position"], steps_in_all=m["steps_in_all"],
                   known_only_afterwards="the steps of a move are its result")
        for step in (2, 3):
            d = first[(m["move"], step)]
            p = d.get(m["first_step_position"], d.get(m["move_start_position"])) if (m["steps_in_all"] is None or m["steps_in_all"] >= step) else None
            row[f"{'second' if step == 2 else 'third'}_step_position"] = p
        for name, a, b in (("second", "first", "second"), ("third", "second", "third")):
            pa_, pb_ = row[f"{a}_step_position"], row[f"{b}_step_position"]
            row[f"{b}_step_same_exchange_event"] = None if pb_ is None or pa_ is None else bool(ev[np.searchsorted(pos, pa_)] == ev[np.searchsorted(pos, pb_)])
        out.append(row)
    return out


def no_move_ticks(folder, day):
    """Counts only: the tape trades of the trade day, and those where no move's first step falls."""
    folder = Path(folder)
    tapes = load_tapes(folder, day)
    firsts = {m["first_step_position"] for m in load_moves(folder, day)}
    at_a_step = sum(1 for p in tapes.tolist() if p in firsts)
    return dict(tape_trades=len(tapes), tape_trades_where_a_move_first_step_falls=at_a_step, tape_trades_where_no_move_first_step_falls=len(tapes) - at_a_step, moves=len(firsts))


# ---------------------------------------------------------------------------------------------------------------- the run
def tape_pseudo_moves(folder, day, positions):
    """Pseudo moves at the given tape trades' places (for the T4 measurement only): the tick before each is read; their kind is `tape trade`."""
    t = pq.read_table(Path(folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape", "received_time_ns", "side"]).to_pylist()
    want = set(positions)
    out = []
    for r in t:
        if r["position_on_tape"] in want:
            side = "buy" if str(r["side"]).lower().startswith(("b", "buy")) else "sell"
            out.append(dict(trade=len(out), move="tape trade", direction="up" if side == "buy" else "down", side=side, first_step_position=r["position_on_tape"], move_start_position=r["position_on_tape"],
                            onset_position_on_tape=r["position_on_tape"], onset_received_ns=r["received_time_ns"], end_position_on_tape=r["position_on_tape"], end_received_ns=r["received_time_ns"], steps_in_all=0))
    return out


# ---------------------------------------------------------------------------------------------------------------- T2 the laying for START
STATES = ("the larger size at the best quote", "the 20-second line's side at the first step")
COMPARISONS = (("took a second step", "over at its first step", 2), ("took a third step", "stopped at two", 3))


class MoveDay(lay.Day):
    """One kind of move on one trade day, from the lines of this module's run: the moves with a line, each with how it ended (the afterwards table) and its states at the first step."""

    def __init__(self, layers, day, kind):
        layers = Path(layers)
        wide = lay.pa.concat_tables([pq.read_table(f) for f in sorted(glob.glob(str(layers / f"research-layers-moves-{day}-part*.parquet")))], promote_options="permissive").to_pandas()
        wide = wide[wide.move_kind == kind].sort_values("move_number").reset_index(drop=True)
        self.day, self.wide, self.layers = day, wide, layers
        self.trade = wide["move_number"].to_numpy()
        self.N = len(wide)
        self.direction = wide["move_direction"].to_numpy().astype(object)
        self.has = np.ones(self.N, bool)
        self.row_of = np.arange(self.N)
        self.pos = {int(t): i for i, t in enumerate(self.trade)}
        book = lay.pa.concat_tables([pq.read_table(f) for f in sorted(glob.glob(str(layers / f"research-layers-moves-{day}-book-part*.parquet")))], promote_options="permissive").to_pandas()
        mbo = lay.pa.concat_tables([pq.read_table(f) for f in sorted(glob.glob(str(layers / f"research-layers-moves-{day}-mbo-part*.parquet")))], promote_options="permissive").to_pandas()
        self.book = book[book.move == kind].rename(columns={"trade": "trade"}).reset_index(drop=True)
        self.mbo = mbo[mbo.move == kind].reset_index(drop=True)
        steps = {r["move_number"]: r for r in pq.read_table(layers / f"research-moves-steps-{day}.parquet").to_pylist()}
        self.steps = [steps[int(t)] for t in self.trade]
        b0 = self.book[self.book.level == 0].set_index(["trade", "side"])["size"]
        self.size_state = np.array(["equal" if b0.get((t, "B")) == b0.get((t, "A")) else "bid larger" if b0.get((t, "B"), 0) > b0.get((t, "A"), 0) else "ask larger" for t in self.trade], object)
        ex = wide["prebirth | exhaustion 20s | at the tick before | side"].fillna("none").to_numpy().astype(object)
        self.line_state = ex


def groups_of(D, comparison, direction, state=None):
    """(went on, over) indexes of the moves of one direction, each with its state; a second or third step in the same exchange event as the step before is NOT counted in either: it is a group of its own (T3)."""
    ci = [c[2] for c in COMPARISONS].index(comparison)
    a, b, c = [], [], []
    for i, r in enumerate(D.steps):
        if D.direction[i] != direction:
            continue
        if state is not None and state[0] != "all" and (D.size_state[i] if state[0] == STATES[0] else D.line_state[i]) != state[1]:
            continue
        n = r["steps_in_all"]
        if n is None:
            continue
        same = r["second_step_same_exchange_event"] if comparison == 2 else r["third_step_same_exchange_event"]
        if n >= comparison and same:
            c.append(i)
        elif n >= comparison:
            a.append(i)
        elif n == comparison - 1:
            b.append(i)
    return np.array(a, int), np.array(b, int), np.array(c, int)


def state_own_facts(kind, R, days):
    """Readings that only repeat a state: inside each value of the state the reading holds one value on every trade day, and it is not one value overall (step 12: the state's own fact again)."""
    out = []
    for sk, attr in ((STATES[0], "size_state"), (STATES[1], "line_state")):
        values = sorted({v for d in DAYS for v in getattr(days[d], attr)})
        for name, mat, cols in (("amount", R.A, R.amount), ("word", R.W, R.word)):
            lo = {}
            for v in values:
                parts = [mat[d][np.nonzero(getattr(days[d], attr) == v)[0]] for d in DAYS]
                m = np.concatenate(parts)
                if len(m) == 0:
                    continue
                lo[v] = (m.min(0), m.max(0))
            alls = np.concatenate([mat[d] for d in DAYS])
            overall_moves = alls.min(0) != alls.max(0)
            same = np.ones(len(cols), bool)
            for v, (a, b) in lo.items():
                same &= a == b
            for j in np.nonzero(same & overall_moves)[0]:
                out.append(dict(move_kind=kind, reading=cols[j], state_kind=sk, the_reading_is="the state's own fact again: one value inside each value of the state, on all three trade days"))
    return out


def lay_start(layers, out, kinds=KINDS):
    """For each kind of move, direction and comparison: the moves that took a step against those over before it, every reading and value a row, each trade day, six pairs; the same inside each state of what is
    already found (the larger size at the best quote; the 20-second line's side at the first step). Moves whose step lay in the same exchange event as the step before are a group of their own (`n_same_event_*`)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables, log, own = [], [], []
    for kind in kinds:
        days = {d: MoveDay(layers, d, kind) for d in DAYS}
        R = lay.Readings(days)
        own.extend(state_own_facts(kind, R, days))
        for direction in ("up", "down"):
            for went, over, comp in COMPARISONS:
                for state in [("all", "all")] + [(STATES[0], v) for v in ("bid larger", "ask larger", "equal")] + [(STATES[1], v) for v in ("own", "other", "none")]:
                    g = {d: groups_of(days[d], comp, direction, state)[:2] for d in DAYS}
                    same = {d: len(groups_of(days[d], comp, direction, state)[2]) for d in DAYS}
                    t = lay.two_group_table(R, days, g, "went_on", "over", R.A)
                    n = t.num_rows
                    extra = {"move_kind": [kind] * n, "move_direction": [direction] * n, "comparison": [f"{went} against {over}"] * n, "state_kind": [state[0]] * n, "state_value": [state[1]] * n}
                    for d in DAYS:
                        extra[f"n_same_event_{d}"] = [same[d]] * n
                    for k, v in extra.items():
                        t = t.append_column(k, lay.pa.array(v))
                    tables.append(t)
                    log.append((kind, direction, comp, state, {d: (len(g[d][0]), len(g[d][1]), same[d]) for d in DAYS}))
        del days, R
        gc.collect()
    table = lay.pa.concat_tables(tables)
    pq.write_table(table, out / "research-layers-start-laid.parquet", compression="zstd")
    import csv
    with open(out / "research-layers-start-own-facts.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["move_kind", "reading", "state_kind", "the_reading_is"], lineterminator="\n")
        w.writeheader()
        w.writerows(own)
    (out / "research-layers-start-READ-FIRST.txt").write_text(START_READ_FIRST + "\n" + lay.DIRECTION_NOTE + "\nCODES: " + json.dumps(lay.CODES) + "\n")
    return dict(lines=table.num_rows, groups=len(log))


START_READ_FIRST = """READ FIRST (JOB START; research-layers-start-laid.parquet)
1. what is already found, and L2-moves looks only at what is left: most moves are over at the moment they can first be known (finding 1: of 27,010 | 29,545 | 28,675 runs of the quote that ended 21,420 | 23,943 | 22,099 took one step only;
   trade legs 3,878 | 4,580 | 3,281 of 6,118 | 6,906 | 5,659); a one-step trade leg is mostly the print bouncing between bid and offer (finding 2); where the 20-second line stands AT a first step says little (finding 3);
   the larger size at the best quote goes with the quote's next change about two to one (the register's piece 12). Nothing warns BEFORE a move's first step (the paper): this table is that look.
2. each count stands BESIDE the same count inside each state of what is already found (`state_kind`, `state_value`: the larger size at the best quote at the tick before the first step: bid larger | ask larger | equal; the 20-second line's side at the tick before: own | other | none); `all` is the whole.
   A reading that only repeats a state (constant inside each of its values) is named in research-layers-start-own-facts.csv as the state's own fact again.
3. a second or third step in the same exchange event as the step before did not follow anything (further-research item 18): those moves are in their own group (`n_same_event_<day>`), in neither the went-on nor the over group.
4. a trade leg's first step is a print already in the 20-second line and the flow (finding 3); the pre-birth readings are read at the tick BEFORE the first step and say so.
5. how a move ended (`steps_in_all`) is known only afterwards: it is the result the readings are laid against, never a reading. A move still open at the end of the trade day (`steps_in_all` empty) is in no group.
6. the middle group is kept in every amount; three trade days can name a reading and cannot prove it; PROVISIONAL AND GROSS; counts only.
"""


def _flush(writers, name, rows, out, part):
    if not rows:
        return 0
    cols = list(dict.fromkeys(k for r in rows for k in r))
    pq.write_table(pa.table({c: pa.array([r.get(c) for r in rows]) for c in cols}), out / f"{name}-part{part:03d}.parquet", compression="zstd")
    return len(rows)


def run_day(rows_root, out, day, moves=None, first_of_each_kind_n=None):
    """One trade day: the lines written a part at a time. Returns the counts by file."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    folder = Path(rows_root) / day
    moves = moves if moves is not None else load_moves(folder, day)
    if first_of_each_kind_n:
        moves = first_of_each_kind(moves, first_of_each_kind_n)
    pr = prepare_moves(rows_root, day, moves, first_trades=len(moves) if first_of_each_kind_n else None)
    counts = dict(wide=0, book=0, mbo=0, aside=0)
    part = 0
    for lo in range(0, len(moves), CHUNK):
        wide, book, mbo, aside = [], [], [], []
        for k, w, bl, ml in rl.lines_for(pr, range(lo, min(lo + CHUNK, len(moves))), extra_fn=_extra(pr), key_extra=_key_extra):
            if w is None:
                aside.append(dict(move_number=moves[k]["trade"], reason=bl))
            else:
                wide.append(w)
                book += bl
                mbo += ml
        counts["wide"] += _flush(None, f"research-layers-moves-{day}", wide, out, part)
        counts["book"] += _flush(None, f"research-layers-moves-{day}-book", book, out, part)
        counts["mbo"] += _flush(None, f"research-layers-moves-{day}-mbo", mbo, out, part)
        counts["aside"] += len(aside)
        part += 1
    steps = step_table(folder, day, moves=moves)
    pq.write_table(pa.table({c: pa.array([r.get(c) for r in steps]) for c in steps[0]}), out / f"research-moves-steps-{day}.parquet", compression="zstd")
    counts["steps"] = len(steps)
    counts["peak_memory_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    del pr
    gc.collect()
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", nargs="*", default=list(DAYS))
    ap.add_argument("--first-of-each-kind", type=int, default=None)
    a = ap.parse_args(argv)
    for d in a.days:
        t = time.time()
        print(d, run_day(a.rows_root, a.out, d, first_of_each_kind_n=a.first_of_each_kind), round(time.time() - t, 1), "s")


if __name__ == "__main__":
    main()
