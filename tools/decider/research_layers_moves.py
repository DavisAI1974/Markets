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
import collections
import csv
import gc
import glob
import json
import re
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
STEP_KEY = {"run of the best bid": "first_step_position", "run of the best ask": "first_step_position", "trade leg": "move_start_position"}      # ONE key for each kind (the check shows each finds every second step the move file stores)
AFTERWARDS = "afterwards"
CHUNK = 2000
STEPS_NOTE = ("further-research item 18, never counted before: a second or third step in THE SAME EXCHANGE EVENT as the step before (one order trading through several levels) did not follow anything; "
              "found by the exchange_event column of the rows at the two steps' tape positions")
FIRST_STEP_NOTE = ("finding 3 of the research paper: a trade leg's first step is a print and that print is already in the 20-second line and the flow: any reading of the line or the flow at the first step "
                   "(and the pre-birth reading at the tick before it, which excludes that print) says so beside it")
PREP_CACHE = {}
LINES = (("dipole 60s", "lean-60s"), ("exhaustion 20s", "line-20s"))


def load_moves(folder, day):
    """Every stored move in the stored order as a pseudo trade for research_layers: `trade` is its number in the file, `side` buy for up and sell for down, `onset_position_on_tape` its first step's place."""
    rl.refuse_unseen([day])
    t = pq.read_table(Path(folder) / "research-threads" / f"research-moves-{day}.parquet", columns=["move", "direction", "move_start_position", "first_step_position", "first_step_received_ns", "steps_in_all", "second_step_received_ns"]).to_pylist()
    out = []
    for i, m in enumerate(t):
        out.append(dict(trade=i, move=m["move"], direction=m["direction"], side="buy" if m["direction"] == "up" else "sell", first_step_position=m["first_step_position"], move_start_position=m["move_start_position"],
                        onset_position_on_tape=m["first_step_position"], onset_received_ns=m["first_step_received_ns"], end_position_on_tape=m["first_step_position"], end_received_ns=m["first_step_received_ns"],
                        steps_in_all=m["steps_in_all"], second_step_received_ns=m["second_step_received_ns"]))
    return out


def first_of_each_kind(moves, n):
    pick = [m for kind in KINDS for m in [x for x in moves if x["move"] == kind][:n]]
    return sorted(pick, key=lambda m: m["trade"])


def load_tapes(folder, day):
    rl.refuse_unseen([day])
    return np.asarray(pq.read_table(Path(folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy(), np.int64)


def load_legs(folder, day, n):
    """The trade leg under way at each row (momentum): direction and steps so far, by row index."""
    rl.refuse_unseen([day])
    fs = rl.part_files(folder, "calc-leg_peaks", day)
    t = pa.concat_tables([pq.read_table(f, columns=["leg_direction", "leg_steps"]) for f in fs]).slice(0, n)
    return np.array(t.column(0).to_pylist(), dtype=object), np.array([-1 if x is None else x for x in t.column(1).to_pylist()], np.int64)


def tape_word(v):
    """A flow's side in the tape's own words (S-A): buy above zero, sell below, none at zero or with no value."""
    return "none" if v is None or v == 0 else "buy" if v > 0 else "sell"


TICK_LABEL = "at the tick before the first step"
JUST_LABEL = "just before the first step"


def read_at_the_tick(r, tick_recv_ns, tick_pos):
    """Y1: the last read of a line that is no later than the tick row: its moment no earlier than... no later than the tick row's received time; at the tick row's own nanosecond, a read that has a place on the tape at or
    before the tick row's place. A read with no place at the tick row's own nanosecond is left out (its order against the tick row cannot be told). -1 where none."""
    lo = int(np.searchsorted(r.m, tick_recv_ns, "left")) - 1
    hi = int(np.searchsorted(r.m, tick_recv_ns, "right"))
    i = lo
    for kk in range(lo + 1, hi):
        if 0 <= r.pos[kk] <= tick_pos:
            i = kk
    return i


def _lines_at(pr, t, label, idx):
    """The pre-birth readings of research_prebirth.py at the read `idx[line]` of each line, said relative to the move's direction and in the tape's own words."""
    L = {}
    for name, f in LINES:
        r = pr.reads[f]
        i = idx[f]
        cur = r.v["flow"][i] if i >= 0 else None
        prv = r.v["flow"][i - 1] if i >= 1 else None
        key = f"prebirth | {name} | {label}"
        L[key + " | value"] = cur
        L[key + " | side"] = pb._relative(cur, t["side"])
        L[key + " | side in the tape's words"] = tape_word(cur)
        L[key + " | change since the read before"] = pb._change(cur, prv, t["side"], True)
        L[key + " | change since the read before in the tape's words"] = pb._change(cur, prv, t["side"], False)
        for span in (20, 60):
            j = min(r.at(int(r.m[i]) - span * rl.NS) if i >= 0 else -1, i)
            L[key + f" | value {span} seconds before"] = r.v["flow"][j] if j >= 0 else None
        if f == "line-20s":
            for w in ("bought", "sold", "sum"):
                a = r.v[w][i] if i >= 0 else None
                b = r.v[w][i - 1] if i >= 1 else None
                L[f"prebirth | 20s flow {w} | {label} | value"] = a
                L[f"prebirth | 20s flow {w} | {label} | change since the read before"] = pb._change(a, b, t["side"], False)
        L[f"prebirth | {name} | {label} | read moment ns"] = int(r.m[i]) if i >= 0 else None
        L[f"prebirth | {name} | {label} | read place on the tape"] = int(r.pos[i]) if i >= 0 and r.pos[i] >= 0 else None
    return L


def prebirth_for(pr, ctx, k, tick):
    """The pre-birth readings of research_prebirth.py, BOTH readings, each named for what it is (reviewer 912, M-09: the read `before` gives can fall AFTER the tick row, between it and the first step):
    `at the tick before the first step` (Y1): the last read no later than the tick row, `read_at_the_tick`; every column of this class is known at the tick; and `just before the first step` (Y2): the last read before
    the first step (`Reads.before`), a class of its own: later than the tick before it on the moves marked. Each also carries the shape (the hump under way, the hump before, the crossings of zero), and one column on
    every line says whether the two reads are the same read. The trade leg under way (momentum) is a row of the tick."""
    t = ctx.trades[k]
    tick_recv, tick_pos = int(ctx.recv[tick]), int(ctx.pos[tick])
    at_tick = {f: read_at_the_tick(pr.reads[f], tick_recv, tick_pos) for _n, f in LINES}
    just = {f: pr.reads[f].before(t["onset_received_ns"], t["onset_position_on_tape"]) for _n, f in LINES}
    # Y3: the Y1 read is no later than the tick row, proved on every line (a line where it is not is refused, not clipped)
    for f in at_tick:
        r, i = pr.reads[f], at_tick[f]
        if i >= 0 and (int(r.m[i]) > tick_recv or (int(r.m[i]) == tick_recv and not 0 <= r.pos[i] <= tick_pos)):
            raise ValueError(f"move {t['trade']}: the read at the tick before the first step is later than the tick row")
    L = {}
    L.update(_lines_at(pr, t, TICK_LABEL, at_tick))
    L.update(_lines_at(pr, t, JUST_LABEL, just))
    L.update(shape_for(pr, ctx, k, tick, TICK_LABEL, at_tick["line-20s"]))
    L.update(shape_for(pr, ctx, k, tick, JUST_LABEL, just["line-20s"]))
    for name, f in LINES:
        L[f"prebirth | {name} | the two reads are the same read"] = at_tick[f] == just[f]
        L[f"prebirth | {name} | the read just before the first step is later than the tick row"] = at_tick[f] != just[f]
        L[f"prebirth | {name} | the read just before the first step has no place on the tape"] = bool(just[f] >= 0 and pr.reads[f].pos[just[f]] < 0)
    d = pr.legs[0][tick]
    L["prebirth | the trade leg under way at the tick before | direction"] = None if d is None else ("own" if (d == "up") == (t["side"] == "buy") else "other")
    L["prebirth | the trade leg under way at the tick before | direction in the tape's words"] = d
    L["prebirth | the trade leg under way at the tick before | steps so far"] = int(pr.legs[1][tick]) if pr.legs[1][tick] >= 0 else None
    return L


SHAPE_NOTE = ("T5, THE EXHAUSTION LINE'S SHAPE BEFORE A MOVE'S FIRST STEP (Greg, 2026-12-01: \"we looked at the exhaustion graph to see the direction and beginning of trades also\"): readings of their own, each known at the tick before the first step: "
              "the hump under way (the line's side at the read before and the last hump that began on that side; how long it has run in ticks, tape trades and seconds; the furthest read so far; rising or falling over its last reads; how it began, on a trade "
              "or as old trades left), the hump before it (side, length, furthest read, how it ended: it has ended by then) and the line's crossings of zero in each span. They are laid for the job START beside everything else; what they tell of the DIRECTION "
              "a move goes in is kept under the job DIRECTION (`research-layers-start-direction.parquet`). No picture, no average line; the humps are the stored ones (research-threads/research-humps). Whether a hump is still going is decided from the line's "
              "own side at the read before; the stored end of the hump is used by the check only")


def load_humps(folder, day):
    rl.refuse_unseen([day])
    t = pq.read_table(Path(folder) / "research-threads" / f"research-humps-{day}.parquet", columns=["hump", "side", "began_received_ns", "ended_received_ns", "how_it_began", "how_it_ended", "length_seconds", "furthest_flow", "began_on", "began_position"]).to_pylist()
    prove_humps_in_order(t, day)
    return t


def prove_humps_in_order(humps, day):
    """Per trade day, at load: the humps are in time order and none begins before the one before it ends (so that "the hump before had ended" is proved and not assumed). Refuses to run if not."""
    for i, h in enumerate(humps):
        if h["side"] not in ("buy", "sell"):
            raise ValueError(f"{day}: hump {h['hump']} has the side word {h['side']!r}, not buy or sell")
        if i:
            before = humps[i - 1]
            if h["began_received_ns"] < before["began_received_ns"]:
                raise ValueError(f"{day}: humps {before['hump']} and {h['hump']} are not in the order they began")
            if before["ended_received_ns"] is None or h["began_received_ns"] < before["ended_received_ns"]:
                raise ValueError(f"{day}: hump {h['hump']} begins before hump {before['hump']} ends")
    return len(humps)


def prove_no_hump_runs_through_a_zero_read(humps, reads, day):
    """Per trade day, at load, on the trade day's own line table: no read STRICTLY inside a stored hump's life (after its beginning, before its end) is empty, zero or on the other side of the hump. So a line that reads
    zero or nothing has no hump under way and the last hump begun had ended (`shape_for` rests on it). Refuses to run if one read is found. Returns the number of reads proved."""
    m = reads.m
    flow = np.array([np.nan if x is None else x for x in reads.v["flow"]], float)
    proved = 0
    for h in humps:
        lo = int(np.searchsorted(m, h["began_received_ns"], "right"))
        hi = int(np.searchsorted(m, h["ended_received_ns"], "left")) if h["ended_received_ns"] is not None else len(m)
        if hi <= lo:
            continue
        seg = flow[lo:hi]
        want = 1.0 if h["side"] == "buy" else -1.0
        bad = np.isnan(seg) | (seg == 0) | (np.sign(seg) != want)
        if bad.any():
            raise ValueError(f"{day}: a read of the 20-second line inside hump {h['hump']} is empty, zero or on the other side (read {lo + int(np.argmax(bad))})")
        proved += hi - lo
    return proved


def match_humps_to_the_line(humps, reads, day):
    """W1. Per trade day, at load: every stored hump is exactly one run of one side of the stored 20-second line in the line's own order of reads (an empty flow and a zero flow are no side). The count of runs equals
    the count of humps; for every hump the run's first read has the hump's `began_received_ns`, its side and its `began_position` (empty where the read has no position on the tape), and the first read after the run
    has its `ended_received_ns` (none for the hump open at the end of the trade day). Refuses to run if one does not match. Each hump gets its BEGINNING READ (`began_read`) and its END READ (`end_read`: the first read
    after its run, the number of reads where it is open): numbers of the line's own reads."""
    side = np.array([0 if x is None else (1 if x > 0 else -1 if x < 0 else 0) for x in reads.v["flow"]], np.int64)
    runs = []
    n = len(side)
    i = 0
    while i < n:
        if side[i] == 0:
            i += 1
            continue
        j = i
        while j + 1 < n and side[j + 1] == side[i]:
            j += 1
        runs.append((i, j + 1, "buy" if side[i] > 0 else "sell"))
        i = j + 1
    if len(runs) != len(humps):
        raise ValueError(f"{day}: the line holds {len(runs)} runs of one side and {len(humps)} humps are stored")
    for h, (b, e, sd) in zip(humps, runs):
        pos_b = None if reads.pos[b] < 0 else int(reads.pos[b])
        want_end = None if e >= n else int(reads.m[e])
        if (int(reads.m[b]) != h["began_received_ns"] or sd != h["side"] or pos_b != h["began_position"] or want_end != h["ended_received_ns"]):
            raise ValueError(f"{day}: hump {h['hump']} does not match its run of the line (reads {b} to {e - 1}): moment, side, beginning place or end moment differs")
        h["began_read"], h["end_read"] = b, e
    return len(runs)


HUMP_FULL_COLUMNS = ('side', 'began_received_ns', 'how_it_began', 'ended_received_ns', 'how_it_ended', 'length_seconds', 'furthest_flow', 'furthest_received_ns', 'trades_inside', 'first_trade_position', 'last_trade_position', 'first_trade_price', 'last_trade_price', 'highest_trade_price', 'lowest_trade_price', 'first_trade_leg', 'last_trade_leg', 'trade_legs_under_way', 'began_on', 'began_position', 'ended_on', 'best_bid_at_began', 'best_ask_at_began', 'dipole_60s_at_began', 'best_bid_at_furthest', 'best_ask_at_furthest', 'dipole_60s_at_furthest', 'best_bid_at_ended', 'best_ask_at_ended', 'dipole_60s_at_ended', 'next_bid_step_position', 'next_bid_step_received_ns', 'next_bid_step_price_from', 'next_bid_step_price_to', 'next_bid_step_same_event', 'next_ask_step_position', 'next_ask_step_received_ns', 'next_ask_step_price_from', 'next_ask_step_price_to', 'next_ask_step_same_event', 'next_same_side_trade_position', 'next_same_side_trade_received_ns', 'next_same_side_trade_same_event', 'next_other_side_trade_position', 'next_other_side_trade_received_ns', 'next_other_side_trade_same_event', 'last_bid_step_position', 'last_bid_step_received_ns', 'last_bid_step_price_from', 'last_bid_step_price_to', 'last_ask_step_position', 'last_ask_step_received_ns', 'last_ask_step_price_from', 'last_ask_step_price_to', 'last_same_side_trade_position', 'last_same_side_trade_received_ns', 'last_other_side_trade_position', 'last_other_side_trade_received_ns')      # every stored column of research-humps but the hump's number (its whole life: known only afterwards)
HUMP_COLUMNS = ["hump", "side", "began_read", "began_received_ns", "began_place_on_the_tape", "began_place_is", "end_read", "ended_received_ns", "ended_place_on_the_tape", "ended_place_is"]


def humps_on_the_tape(humps, reads):
    """W3: each hump's place on the tape, one line a hump. The beginning read and the end read (numbers of the line's own reads), the moment of each, and for each its place on the tape: the `position_on_tape` of
    that read where it has one, and otherwise the place of the last read before it (in read order) that has one, with a column that says which of the two it is."""
    n = len(reads.m)
    last = np.full(n, -1, np.int64)
    cur = -1
    for i in range(n):
        if reads.pos[i] >= 0:
            cur = int(reads.pos[i])
        last[i] = cur
    def place(i):
        if i >= n:
            return None, "none: the hump is open at the end of the trade day"
        if reads.pos[i] >= 0:
            return int(reads.pos[i]), "the read's own position on the tape"
        if i >= 1 and last[i - 1] >= 0:
            return int(last[i - 1]), "the place of the last read before it that has one"
        return None, "none: no read before it has a place on the tape"
    rows = []
    for h in humps:
        b, e = h["began_read"], h["end_read"]
        pb_, wb = place(b)
        pe, we = place(e)
        rows.append(dict(hump=h["hump"], side=h["side"], began_read=int(b), began_received_ns=int(h["began_received_ns"]), began_place_on_the_tape=pb_, began_place_is=wb,
                         end_read=int(e) if e < n else None, ended_received_ns=h["ended_received_ns"], ended_place_on_the_tape=pe, ended_place_is=we))
    return rows


def shape_for(pr, ctx, k, tick, label=TICK_LABEL, i=None):
    """T5: the hump under way, the hump before and the crossings of zero, each known at the tick before the first step. NO stored end of a hump is read here and NO moment decides a hump: each stored hump is one run of
    the stored line in the line's own order of reads (proved at load, `match_humps_to_the_line`), so with read i the read before the first step (as `before` finds it) a hump is under way where began_read <= i < end_read,
    it had ended where end_read <= i and it has not begun where began_read > i. Nothing is left that the line cannot order: no line is `not decided inside one nanosecond`."""
    t = ctx.trades[k]
    r = pr.reads["line-20s"]
    cur = r.v["flow"][i] if i >= 0 else None
    L = {}
    rel = lambda side: "none" if side is None else ("own" if (side == "buy") == (t["side"] == "buy") else "other")
    key = f"shape | hump under way {label} | "
    h = None
    if i >= 0:
        kk = int(np.searchsorted(pr.hump_began_read, i, "right")) - 1
        if kk >= 0 and i < pr.hump_end_read[kk]:
            h = kk
    if h is not None:
        answer, why = "yes", f"yes: the read before the first step (read {i}) lies in the hump's run of the line (reads {int(pr.hump_began_read[h])} to {int(pr.hump_end_read[h]) - 1}), by the line's own order of reads"
    else:
        answer, why = "no", "no: the read before the first step is no read inside any hump's run: the line read zero or nothing there, or had no read"
    L[key + "yes or no"] = answer
    L[key + "how it was decided"] = why
    L[key + "hump number"] = pr.humps[h]["hump"] if h is not None else None
    L[key + "read number"] = int(i) if i >= 0 else None
    names = ("side", "side in the tape's words", "ticks so far", "tape trades so far", "began after the tick row", "seconds so far", "furthest read so far", "rising or falling over its last reads", "how it began", "began on")
    if h is None:
        for n in names:
            L[key + n] = None
        jb = int(np.searchsorted(pr.hump_end_read, i, "right")) - 1 if i >= 0 else -1          # the last hump whose run ended at or before the read
        jb_why = "the last hump whose run of the line had ended at or before the read before the first step (end read <= the read)" if jb >= 0 else "no hump had ended"
    else:
        hh = pr.humps[h]
        b = int(hh["began_received_ns"])
        first = int(np.searchsorted(ctx.pos, hh["began_position"])) if hh["began_position"] is not None else int(np.searchsorted(ctx.recv, b, "left"))
        a = int(pr.hump_began_read[h])
        reads = [x for x in r.v["flow"][a:i + 1] if x not in (None, 0)]
        prev = lambda back: (abs(r.v["flow"][i - back]) if i - back >= 0 and r.v["flow"][i - back] is not None else None)
        L[key + "side"] = rel(hh["side"])
        L[key + "side in the tape's words"] = hh["side"]
        after_tick = first > tick
        if after_tick and label == TICK_LABEL:
            raise ValueError(f"move {t['trade']}: the hump under way at the tick before the first step began after the tick row")      # Y3: proved by construction, never clipped
        L[key + "ticks so far"] = 0 if after_tick else tick - first + 1
        L[key + "tape trades so far"] = 0 if after_tick else int(np.searchsorted(ctx.tapes, ctx.pos[tick], "right") - np.searchsorted(ctx.tapes, ctx.pos[first], "left"))
        L[key + "began after the tick row"] = "yes: the hump began between the tick row and the first step; ticks and tape trades so far count to the tick row and are 0" if after_tick else "no"
        L[key + "seconds so far"] = 0.0 if after_tick else (int(ctx.recv[tick]) - b) / rl.NS
        L[key + "furthest read so far"] = max(reads, key=abs) if reads else None
        L[key + "rising or falling over its last reads"] = " | ".join(f"{('none' if prev(n) is None else 'rising' if abs(cur) > prev(n) else 'falling' if abs(cur) < prev(n) else 'the same')} against {n} reads back" for n in (1, 5))
        L[key + "how it began"] = hh["how_it_began"]
        L[key + "began on"] = hh["began_on"]
        jb, jb_why = h - 1, "the hump stored before the one under way: its run ended where this one's began (end read <= this hump's beginning read)"
    # the moves whose read before the first step is zero or empty and lies at the same nanosecond as the last hump's beginning (by moment): how the line's own order decides them
    jm = int(np.searchsorted(pr.hump_began, int(r.m[i]), "right")) - 1 if i >= 0 else -1
    same_ns = bool(i >= 0 and cur in (None, 0) and jm >= 0 and int(r.m[i]) == int(pr.hump_began[jm]))
    L[f"shape | the last hump began at the read's own nanosecond {label}"] = same_ns
    L[f"shape | the last hump began at the read's own nanosecond {label} | how the line's order decides it"] = None if not same_ns else (
        "its beginning read comes AFTER the read before the first step in the line's order: the hump has not begun" if int(pr.hump_began_read[jm]) > i
        else "its beginning read comes at or before the read before the first step in the line's order: the hump has begun and, the read being zero or empty, has ended")
    key = f"shape | hump before {label} | "
    if jb is not None and jb >= 0:
        hb = pr.humps[jb]
        L.update({key + "side": rel(hb["side"]), key + "side in the tape's words": hb["side"], key + "length seconds": hb["length_seconds"], key + "furthest flow": hb["furthest_flow"],
                  key + "how it ended": hb["how_it_ended"], key + "how it began": hb["how_it_began"], key + "how it was decided": jb_why})
    else:
        L.update({key + n: None for n in ("side", "side in the tape's words", "length seconds", "furthest flow", "how it ended", "how it began")})
        L[key + "how it was decided"] = jb_why
    prev_end = pr.ticks[k][1]
    for name, (lo, hi, _cut) in rl.span_bounds(ctx, tick, prev_end).items():
        if hi < lo or i < 0:
            L[f"shape | crossings of zero {label} | {name}"] = 0
            continue
        a = int(np.searchsorted(r.m, int(ctx.recv[lo]), "left"))
        signs = [1 if x > 0 else -1 for x in r.v["flow"][a:i + 1] if x not in (None, 0)]
        L[f"shape | crossings of zero {label} | {name}"] = sum(1 for x, y in zip(signs, signs[1:]) if x != y)
    return L


def moves_where_the_two_reads_differ(folder, day, moves=None, line="line-20s"):
    """Y2: the moves whose read just before the first step (`Reads.before`) is LATER than the tick row, so that it differs from the read at the tick before the first step (`read_at_the_tick`), with the counts of the moves
    whose read just before the first step has no place on the tape. Counted from the stored tables (the rows' two columns, the line table, the moves)."""
    rl.refuse_unseen([day])
    folder = Path(folder)
    moves = moves if moves is not None else load_moves(folder, day)
    rows = pa.concat_tables([pq.read_table(f, columns=["position_on_tape", "received_time_ns"]) for f in rl.part_files(folder, "rows", day)])
    pos, rec = rows.column(0).to_numpy(), rows.column(1).to_numpy()
    r = pb.Reads(folder / "crypto-ng-tick" / f"crypto-ng-tick-{line}-{day}.parquet")
    differ, no_place = [], 0
    for m in moves:
        tk = int(np.searchsorted(pos, m["onset_position_on_tape"])) - 1
        if tk < 0:
            continue
        a = read_at_the_tick(r, int(rec[tk]), int(pos[tk]))
        b = r.before(m["onset_received_ns"], m["onset_position_on_tape"])
        if a != b:
            differ.append(m)
        no_place += 1 if b >= 0 and r.pos[b] < 0 else 0
    return differ, no_place


def moves_where_the_last_hump_began_at_the_reads_own_nanosecond(folder, day, moves=None):
    """The moves whose read of the 20-second line before the first step is zero or empty and lies at the SAME nanosecond as the last hump's beginning (V1): counted from the stored tables."""
    folder = Path(folder)
    moves = moves if moves is not None else load_moves(folder, day)
    humps = load_humps(folder, day)
    r = pb.Reads(folder / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{day}.parquet")
    began = np.array([h["began_received_ns"] for h in humps], np.int64)
    n = 0
    for m in moves:
        i = r.before(m["onset_received_ns"], m["onset_position_on_tape"])
        if i < 0 or r.v["flow"][i] not in (None, 0):
            continue
        j = int(np.searchsorted(began, int(r.m[i]), "right")) - 1
        n += 1 if j >= 0 and int(r.m[i]) == int(began[j]) else 0
    return n


def load_humps_whole(folder, day):
    """Every stored column of research-humps, one dict a hump in the order of the file (the whole life of each hump, known only afterwards)."""
    rl.refuse_unseen([day])
    return pq.read_table(Path(folder) / "research-threads" / f"research-humps-{day}.parquet").to_pylist()


def hump_whole_life_line(pr, w, full_by):
    """Y6: for the hump under way at each read (Y1 and Y2), its WHOLE-LIFE fields as stored, and how much it still had to run after the read: each KNOWN ONLY AFTERWARDS (written in the afterwards table, apart from the
    at-the-tick columns). A move with no hump under way at a read has the fields empty."""
    ctx = pr.ctx
    tick = int(np.searchsorted(ctx.pos, w["tick_position_on_tape"]))
    out = dict(move_number=w["move_number"], move_kind=w["move_kind"], move_direction=w["move_direction"], first_step_position=w["onset_position_on_tape"])
    for tag, label, line_read in (("tick", TICK_LABEL, "prebirth | exhaustion 20s | " + TICK_LABEL + " | read moment ns"), ("just", JUST_LABEL, "prebirth | exhaustion 20s | " + JUST_LABEL + " | read moment ns")):
        key = f"shape | hump under way {label} | "
        h = w[key + "hump number"]
        out[f"{tag}__hump_under_way"] = h
        rec = None if h is None else full_by[h]
        for col in HUMP_FULL_COLUMNS:
            out[f"{tag}__{col}"] = None if rec is None else rec[col]
        ended, read_moment, read_no, end_read = (None if rec is None else rec["ended_received_ns"]), w[line_read], w[key + "read number"], (None if h is None else pr.humps[h]["end_read"])
        out[f"{tag}__seconds_still_to_run_after_the_read"] = None if rec is None or ended is None else (ended - read_moment) / rl.NS
        out[f"{tag}__reads_still_to_run_after_the_read"] = None if rec is None else int(end_read) - int(read_no)
        out[f"{tag}__ticks_still_to_run_after_the_tick_row"] = None if rec is None or ended is None else int(np.searchsorted(ctx.recv, ended, "left")) - tick
        out[f"{tag}__open_at_the_end_of_the_trade_day"] = None if rec is None else ended is None
    return out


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
    pr.humps = load_humps(folder, day)
    pr.hump_reads_proved = prove_no_hump_runs_through_a_zero_read(pr.humps, pr.reads["line-20s"], day)
    pr.humps_matched = match_humps_to_the_line(pr.humps, pr.reads["line-20s"], day)                 # W1: every hump is one run of the line; each gets its beginning read and its end read
    pr.hump_began_read = np.array([h["began_read"] for h in pr.humps], np.int64)
    pr.hump_end_read = np.array([h["end_read"] for h in pr.humps], np.int64)
    pr.hump_began = np.array([h["began_received_ns"] for h in pr.humps], np.int64)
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
    """For each move: the tape positions of its second and third step and whether each lies in the same exchange event as the step before. Known only afterwards (the result of the move).
    The second step is the first row where the run's (or the leg's) count of steps is 2 OR MORE, the third the first row where it is 3 or more (a count that goes from 1 to 3 in one row has both in that row: the same
    exchange event); ONE key finds a move's run (`STEP_KEY`). A step's row is proved found (`pos[k] == the position`) before its event is read; where it is not, the flag is empty and counted. The second step's
    moment is set beside research-moves' stored `second_step_received_ns`."""
    rl.refuse_unseen([day])
    folder = Path(folder)
    moves = moves if moves is not None else load_moves(folder, day)[:only_first]
    rows = pa.concat_tables([pq.read_table(f, columns=["position_on_tape", "exchange_event", "received_time_ns"]) for f in rl.part_files(folder, "rows", day)])
    pos, ev, rec = rows.column(0).to_numpy(), rows.column(1).to_numpy(), rows.column(2).to_numpy()
    q = pa.concat_tables([pq.read_table(f, columns=["bid_run_start_position", "bid_run_moves", "ask_run_start_position", "ask_run_moves"]) for f in rl.part_files(folder, "calc-quote_runs", day)])
    g = pa.concat_tables([pq.read_table(f, columns=["leg_first_trade_position", "leg_steps"]) for f in rl.part_files(folder, "calc-leg_peaks", day)])
    first = {}
    for kind, (sc, mc, tab) in {"run of the best bid": ("bid_run_start_position", "bid_run_moves", q), "run of the best ask": ("ask_run_start_position", "ask_run_moves", q),
                                "trade leg": ("leg_first_trade_position", "leg_steps", g)}.items():
        start = np.array(tab.column(sc).fill_null(-1).to_numpy(zero_copy_only=False), np.int64)
        n = np.array(tab.column(mc).fill_null(-1).to_numpy(zero_copy_only=False), np.int64)
        for step in (2, 3):
            idx = np.nonzero(n >= step)[0]
            u, first_i = np.unique(start[idx], return_index=True)
            first[(kind, step)] = dict(zip(u.tolist(), pos[idx[first_i]].tolist()))
    def found(p):
        if p is None:
            return None
        ix = int(np.searchsorted(pos, p))
        return ix if ix < len(pos) and int(pos[ix]) == int(p) else -1
    out = []
    for m in moves:
        row = dict(move_number=m["trade"], move_kind=m["move"], move_direction=m["direction"], first_step_position=m["first_step_position"], steps_in_all=m["steps_in_all"],
                   known_only_afterwards="the steps of a move are its result")
        for step, name in ((2, "second"), (3, "third")):
            p = first[(m["move"], step)].get(m[STEP_KEY[m["move"]]]) if (m["steps_in_all"] is None or m["steps_in_all"] >= step) else None
            row[f"{name}_step_position"] = p
        i1, i2, i3 = found(m["first_step_position"]), found(row["second_step_position"]), found(row["third_step_position"])
        row["second_step_row_found"] = None if i2 is None else i2 >= 0
        row["third_step_row_found"] = None if i3 is None else i3 >= 0
        row["second_step_same_exchange_event"] = None if i2 is None or i2 < 0 or i1 is None or i1 < 0 else bool(ev[i1] == ev[i2])
        row["third_step_same_exchange_event"] = None if i3 is None or i3 < 0 or i2 is None or i2 < 0 else bool(ev[i2] == ev[i3])
        row["second_step_received_ns_here"] = int(rec[i2]) if i2 is not None and i2 >= 0 else None
        row["second_step_received_ns_stored"] = m["second_step_received_ns"]
        row["second_step_moment_agrees_with_the_stored_one"] = None if row["second_step_received_ns_here"] is None or m["second_step_received_ns"] is None else row["second_step_received_ns_here"] == m["second_step_received_ns"]
        out.append(row)
    return out


def step_agreement(steps):
    """Per kind: how many second steps agree with the stored `second_step_received_ns`, how many differ, how many have no position or no row found."""
    c = {}
    for r in steps:
        d = c.setdefault(r["move_kind"], dict(agree=0, differ=0, no_position_or_row_not_found=0, second_step_rows_not_found=0, third_step_rows_not_found=0))
        a = r["second_step_moment_agrees_with_the_stored_one"]
        if a is None:
            d["no_position_or_row_not_found"] += 1 if (r["steps_in_all"] or 0) >= 2 else 0
        elif a:
            d["agree"] += 1
        else:
            d["differ"] += 1
        d["second_step_rows_not_found"] += 1 if r["second_step_row_found"] is False else 0
        d["third_step_rows_not_found"] += 1 if r["third_step_row_found"] is False else 0
    return c


def no_move_ticks(folder, day):
    """Counts only: the tape trades of the trade day, and those where no move's first step falls."""
    rl.refuse_unseen([day])
    folder = Path(folder)
    tapes = load_tapes(folder, day)
    firsts = {m["first_step_position"] for m in load_moves(folder, day)}
    at_a_step = sum(1 for p in tapes.tolist() if p in firsts)
    return dict(tape_trades=len(tapes), tape_trades_where_a_move_first_step_falls=at_a_step, tape_trades_where_no_move_first_step_falls=len(tapes) - at_a_step, moves=len(firsts))


# ---------------------------------------------------------------------------------------------------------------- the run
# ---------------------------------------------------------------------------------------------------------------- T2 the laying for START
STATES = ("the larger size at the best quote at the tick before the first step", "the 20-second line's side at the tick before the first step")
STATE_VALUES = {STATES[0]: ("bid larger", "ask larger", "equal", "no best bid", "no best ask", "no best quote on either side"), STATES[1]: ("own", "other", "none")}
COMPARISONS = (("took a second step", "over at its first step", 2), ("took a third step", "stopped at two", 3))


def all_states():
    return [("all", "all")] + [(sk, v) for sk in STATES for v in STATE_VALUES[sk]]


def read_of_kind(files, column, kind):
    """The rows of one kind of move from the stored parts, one part in memory at a time (the whole day's book lines of all three kinds at once were 9 GB; used for the book and MBO lines, whose columns come out the same type; the moves' own table is small and is read whole, as a column with a gap in another kind would come out another type): each part is read with the filter, in the parts' order, then joined. The rows and their order are those of reading every part whole and keeping the kind."""
    t = lay.pa.concat_tables([pq.read_table(f, filters=[(column, "==", kind)]) for f in files], promote_options="permissive")
    out = t.to_pandas(self_destruct=True)
    del t
    lay.pa.default_memory_pool().release_unused()          # the table's memory is given back at once, not held by the reader
    return out


class MoveDay(lay.Day):
    """One kind of move on one trade day, from the lines of this module's run: the moves with a line, each with how it ended (the afterwards table) and its states at the tick before the first step."""

    def __init__(self, layers, day, kind):
        rl.refuse_unseen([day])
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
        self.book = read_of_kind(sorted(glob.glob(str(layers / f"research-layers-moves-{day}-book-part*.parquet"))), "move", kind).reset_index(drop=True)
        self.mbo = read_of_kind(sorted(glob.glob(str(layers / f"research-layers-moves-{day}-mbo-part*.parquet"))), "move", kind).reset_index(drop=True)
        steps = {r["move_number"]: r for r in pq.read_table(layers / AFTERWARDS / f"research-moves-steps-{day}.parquet").to_pylist()}
        self.steps = [steps[int(t)] for t in self.trade]
        b0 = self.book[self.book.level == 0].set_index(["trade", "side"])["size"]
        def size_word(t):
            bid, ask = b0.get((t, "B")), b0.get((t, "A"))
            if bid is None and ask is None:
                return "no best quote on either side"          # a side with no best quote is its own word, never a size of 0
            if bid is None:
                return "no best bid"
            if ask is None:
                return "no best ask"
            return "equal" if bid == ask else "bid larger" if bid > ask else "ask larger"
        self.size_state = np.array([size_word(t) for t in self.trade], object)
        self.line_state = wide["prebirth | exhaustion 20s | at the tick before the first step | side"].fillna("none").to_numpy().astype(object)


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


def own_fact_record(kind, R, D):
    """One trade day's part of the state's-own-fact test, in WORDS and not codes (a word reading's codes are made per trade day, so the same code can be two words on two trade days): for each value of each state,
    its number of moves and, for each reading the trade day has, its one label where it holds one inside that value and None where it holds several."""
    day = D.day
    have = {"amount": [j for j, n in enumerate(R.amount) if day in R.present[n]], "word": [j for j, n in enumerate(R.word) if day in R.present[n]]}
    rec = {"names": {"amount": [R.amount[j] for j in have["amount"]], "word": [R.word[j] for j in have["word"]]}, "states": {}}
    for sk, attr in ((STATES[0], "size_state"), (STATES[1], "line_state")):
        arr = getattr(D, attr)
        for v in sorted(set(arr)):
            idx = np.nonzero(arr == v)[0]
            A, W = R.A[day][idx][:, have["amount"]], R.W[day][idx][:, have["word"]]
            amin, amax, wmin, wmax = A.min(0), A.max(0), W.min(0), W.max(0)
            rec["states"][f"{sk}|{v}"] = {"trades": int(len(idx)),
                                         "amount": [lay.AMOUNT_LABELS[int(c)] if lo == hi else None for lo, hi, c in zip(amin, amax, amin)],
                                         "word": [R.labels[R.word[j]][int(c)] if lo == hi else None for j, lo, hi, c in zip(have["word"], wmin, wmax, wmin)]}
    return rec


def own_facts_merged(kind, recs):
    """The state's own fact again, from the trade days' records (joined on the LABEL, never on a code): a reading that holds ONE label inside each value of a state and not one label overall. A trade day that lacks the
    reading reads `none` for it, and is said as lacking in the line."""
    days = list(recs)
    out = []
    for sk in STATES:
        values = sorted({key.split("|", 1)[1] for r in recs.values() for key in r["states"] if key.startswith(sk + "|")})
        for what in ("amount", "word"):
            where = {d: {n: i for i, n in enumerate(recs[d]["names"][what])} for d in days}
            for n in sorted({n for d in days for n in where[d]}):
                chosen = {}
                for v in values:
                    labs = set()
                    for d in days:
                        st = recs[d]["states"].get(f"{sk}|{v}")
                        if st is None:
                            continue
                        if n in where[d]:
                            x = st[what][where[d][n]]
                            if x is None:
                                labs = None
                                break
                            labs.add(x)
                        else:
                            labs.add("none")
                    if labs is None or len(labs) != 1:
                        chosen = None
                        break
                    chosen[v] = next(iter(labs))
                if chosen and len(set(chosen.values())) > 1:
                    lacking = [d for d in days if n not in where[d]]
                    out.append(dict(move_kind=kind, reading=n, state_kind=sk,
                                    the_reading_is=f"the state's own fact again: one value inside each value of the state, on {'all three trade days' if len(days) == 3 else 'the trade days laid (' + ' '.join(days) + ')'}" if not lacking else
                                    f"the state's own fact again on the trade days that have the reading; trade days {' '.join(lacking)} do not have it (it reads none there)"))
    return out


def state_own_facts(kind, R, days):
    return own_facts_merged(kind, {d: own_fact_record(kind, R, days[d]) for d in DAYS})


def lay_direction(layers, out, kinds=KINDS):
    """T5's own table, kept under the job DIRECTION: the moves that went UP against those that went DOWN, every reading and value a row (amounts placed among ALL the kind's moves of the trade day), each trade day, six
    pairs, inside each state of what is already found (the larger size at the best quote; the 20-second line's side at the tick before). `what it tells of direction` (SHAPE_NOTE)."""
    out = Path(out) / AFTERWARDS
    out.mkdir(parents=True, exist_ok=True)
    tables = []
    for kind in kinds:
        days = {d: MoveDay(layers, d, kind) for d in DAYS}
        R = lay.Readings(days)
        for state in all_states():
            g = {}
            for d in DAYS:
                D = days[d]
                inside = np.array([state[0] == "all" or (D.size_state[i] if state[0] == STATES[0] else D.line_state[i]) == state[1] for i in range(D.N)], bool)
                g[d] = (np.nonzero(inside & (D.direction == "up"))[0], np.nonzero(inside & (D.direction == "down"))[0])
            t = lay.two_group_table(R, days, g, "up", "down", R.Aall)
            for k, v in (("move_kind", kind), ("state_kind", state[0]), ("state_value", state[1])):
                t = t.append_column(k, lay.pa.array([v] * t.num_rows))
            tables.append(t)
        del days, R
        gc.collect()
    table = lay.pa.concat_tables(tables)
    pq.write_table(table, out / "research-layers-start-direction.parquet", compression="zstd")
    (out / "research-layers-start-direction-READ-FIRST.txt").write_text("READ FIRST (JOB DIRECTION, from the START readings)\n" + SHAPE_NOTE + "\n" + lay.DIRECTION_NOTE + "\n")
    return dict(lines=table.num_rows)


def _lay_start(layers, out, kinds=KINDS):
    """For each kind of move, direction and comparison: the moves that took a step against those over before it, every reading and value a row, each trade day, six pairs; the same inside each state of what is
    already found (the larger size at the best quote; the 20-second line's side at the tick before the first step). Moves whose step lay in the same exchange event as the step before are a group of their own (`n_same_event_*`)."""
    out = Path(out) / AFTERWARDS                  # everything laid is made against how a move ended: it is known only afterwards
    out.mkdir(parents=True, exist_ok=True)
    tables, log, own, aside = [], [], [], []
    for kind in kinds:
        days = {d: MoveDay(layers, d, kind) for d in DAYS}
        R = lay.Readings(days)
        own.extend(state_own_facts(kind, R, days))
        aside.extend(set_aside_lines(kind, R.aside_by_day))
        for direction in ("up", "down"):
            for went, over, comp in COMPARISONS:
                for state in all_states():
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
    write_set_aside(out, aside)
    (out / "research-layers-start-READ-FIRST.txt").write_text(START_READ_FIRST + "\n" + lay.DIRECTION_NOTE + "\nCODES: " + json.dumps(lay.CODES) + "\n")
    with open(out / "research-layers-start-groups.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["move_kind", "move_direction", "took_step_number", "state_kind", "state_value"] + [f"{x}_{d}" for d in DAYS for x in ("went_on", "over", "same_exchange_event")])
        for kind, direction, comp, state, c in log:
            w.writerow([kind, direction, comp, state[0], state[1]] + [c[d][i] for d in DAYS for i in range(3)])
    dire = lay_direction(layers, out.parent, kinds)
    return {"research-layers-start-laid.parquet": table.num_rows, "research-layers-start-direction.parquet": dire["lines"], "research-layers-start-own-facts.csv": len(own),
            "research-layers-start-groups.csv": len(log), SET_ASIDE_FILE: len(aside)}


def lay_start(layers, out, kinds=KINDS, trade_days=None):
    """The laying (T2, with T5's direction table) for the trade days given (default the three): the module's trade days are set for the call and put back; the six pairs need two trade days or more."""
    global DAYS
    trade_days = tuple(trade_days) if trade_days else DAYS
    saved = (DAYS, lay.DAYS, lay.PAIRS)
    DAYS, lay.DAYS, lay.PAIRS = trade_days, trade_days, [(a, b) for a in trade_days for b in trade_days if a != b]
    try:
        return _lay_start(layers, out, kinds)
    finally:
        DAYS, lay.DAYS, lay.PAIRS = saved


def group_specs(kind):
    """The groups of a kind in the order the one-call laying makes them: the start groups (direction, comparison, state), then the direction groups (state)."""
    specs = [("start", kind, direction, comp, state) for direction in ("up", "down") for _w, _o, comp in COMPARISONS for state in all_states()]
    return specs + [("direction", kind, state) for state in all_states()]


def _group_idx(D, spec):
    if spec[0] == "start":
        _t, kind, direction, comp, state = spec
        a, b, c = groups_of(D, comp, direction, state)
        return a, b, len(c)
    _t, kind, state = spec
    inside = np.array([state[0] == "all" or (D.size_state[i] if state[0] == STATES[0] else D.line_state[i]) == state[1] for i in range(D.N)], bool)
    return np.nonzero(inside & (D.direction == "up"))[0], np.nonzero(inside & (D.direction == "down"))[0], 0


class _OneDay:
    """Sets the module's trade days to one for a call and puts them back."""

    def __init__(self, days):
        self.days = tuple(days)

    def __enter__(self):
        global DAYS
        self.saved = (DAYS, lay.DAYS, lay.PAIRS)
        DAYS, lay.DAYS, lay.PAIRS = self.days, self.days, [(a, b) for a in self.days for b in self.days if a != b]

    def __exit__(self, *a):
        global DAYS
        DAYS, lay.DAYS, lay.PAIRS = self.saved


def lay_group_day(layers, out, day, kind):
    """THE FIRST OF THE TWO STEPS OF THE LAYING: for one trade day and one kind of move, read that trade day's T1 files, write the counts of every group (every reading and value a row) to `<out>/afterwards/groups/` and free
    everything. What grows with the number of moves is the readings' float matrices, now made a block of `lay.BLOCK` readings at a time, the code matrices (moves x readings, one byte each) and the book and MBO lines of the kind
    (held as tables while the readings are made)."""
    rl.refuse_unseen([day])
    out = Path(out) / AFTERWARDS / "groups"                  # made against how the moves ended: afterwards
    out.mkdir(parents=True, exist_ok=True)
    with _OneDay((day,)):
        D = MoveDay(layers, day, kind)
        R = lay.Readings({day: D})
        specs = group_specs(kind)
        tables, meta = [], []
        for i, spec in enumerate(specs):
            a, b, same = _group_idx(D, spec)
            amounts = R.Aall if spec[0] == "direction" else R.A
            c = lay.counts_rows(R, day, a, b, amounts)
            c["spec_index"] = np.full(len(c["n_a"]), i, np.int32)
            tables.append(pa.table(c))
            meta.append(dict(spec=[list(x) if isinstance(x, tuple) else x for x in spec], trades_a=int(len(a)), trades_b=int(len(b)), same_exchange_event=int(same)))
        pq.write_table(pa.concat_tables(tables), out / f"{kind.replace(' ', '_')}-{day}.parquet", compression="zstd")
        (out / f"{kind.replace(' ', '_')}-{day}.json").write_text(json.dumps(meta))
        own = own_fact_record(kind, R, D)
        (out / f"{kind.replace(' ', '_')}-{day}-own-facts.json").write_text(json.dumps(own))
        (out / f"{kind.replace(' ', '_')}-{day}-set-aside.json").write_text(json.dumps(R.aside))          # what never became a reading, with why: the merge writes it as a csv
        n = sum(t.num_rows for t in tables)
    return dict(groups=len(specs), lines=n, peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


SET_ASIDE_FILE = "research-layers-start-set-aside.csv"


def set_aside_lines(kind, by_day):
    """The lines of the set-aside csv for one kind of move: every column of every trade day that never became a reading of the laying, with its rule and why."""
    return [dict(trade_day=d, move_kind=kind, reading=n, rule=lay.ASIDE_RULE[why], why=why) for d, aside in by_day.items() for n, why in sorted(aside.items())]


def write_set_aside(out, lines):
    with open(Path(out) / SET_ASIDE_FILE, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["trade_day", "move_kind", "reading", "rule", "why"], lineterminator="\n")
        w.writeheader()
        w.writerows(lines)


def lay_merge(groups, out, kinds=KINDS, trade_days=None):
    """THE SECOND OF THE TWO STEPS (light): read the saved group tables of the trade days and write the laid tables with the codes and the six pairs: the same tables `lay_start` makes in one call."""
    trade_days = tuple(trade_days) if trade_days else DAYS
    rl.refuse_unseen(trade_days)
    groups, out = Path(groups) / AFTERWARDS / "groups", Path(out) / AFTERWARDS
    out.mkdir(parents=True, exist_ok=True)
    with _OneDay(trade_days):
        log, n_laid, n_direction = [], 0, 0
        w_laid = w_direction = None                      # the laid tables are written as they are made, a group at a time, not held (14.4 million lines held as tables peaked at 12.7 GB)
        for kind in kinds:
            stem = kind.replace(" ", "_")
            day_tab = {d: pq.read_table(groups / f"{stem}-{d}.parquet") for d in trade_days}            # the columns are read as arrays, not as lists of Python numbers
            meta = {d: json.loads((groups / f"{stem}-{d}.json").read_text()) for d in trade_days}
            specs = [tuple(tuple(x) if isinstance(x, list) else x for x in m["spec"]) for m in meta[trade_days[0]]]
            first = {}
            for d in trade_days:
                t = day_tab[d]
                sub = t.filter(pa.array(t.column("spec_index").to_numpy() == 0))
                first[d] = {k: np.array(sub.column(k).to_pylist(), object) for k in ("reading", "kind", "value")}
            skel = lay.skeleton_of(first, trade_days)
            width = {d: len(first[d]["reading"]) for d in trade_days}
            ncol = {d: (day_tab[d].column("n_a").to_numpy().astype(np.int32), day_tab[d].column("n_b").to_numpy().astype(np.int32)) for d in trade_days}
            del day_tab
            for si, spec in enumerate(specs):
                counts = {d: (ncol[d][0][si * width[d]:(si + 1) * width[d]], ncol[d][1][si * width[d]:(si + 1) * width[d]]) for d in trade_days}
                sizes = {d: (meta[d][si]["trades_a"], meta[d][si]["trades_b"]) for d in trade_days}
                if spec[0] == "start":
                    _t, _k, dr, comp, state = spec
                    t = lay.merge_counts(skel, counts, sizes, trade_days, "went_on", "over")
                    extra = [("move_kind", kind), ("move_direction", dr), ("comparison", "%s against %s" % next((w, o) for w, o, c in COMPARISONS if c == comp)), ("state_kind", state[0]), ("state_value", state[1])]
                    for d in trade_days:
                        extra.append((f"n_same_event_{d}", meta[d][si]["same_exchange_event"]))
                    for k, v in extra:
                        t = t.append_column(k, lay.pa.array([v] * t.num_rows))
                    w_laid = w_laid or pq.ParquetWriter(out / "research-layers-start-laid.parquet", t.schema, compression="zstd")
                    w_laid.write_table(t)
                    n_laid += t.num_rows
                    log.append((kind, dr, comp, state, {d: (sizes[d][0], sizes[d][1], meta[d][si]["same_exchange_event"]) for d in trade_days}))
                else:
                    _t, _k, state = spec
                    t = lay.merge_counts(skel, counts, sizes, trade_days, "up", "down")
                    for k, v in (("move_kind", kind), ("state_kind", state[0]), ("state_value", state[1])):
                        t = t.append_column(k, lay.pa.array([v] * t.num_rows))
                    w_direction = w_direction or pq.ParquetWriter(out / "research-layers-start-direction.parquet", t.schema, compression="zstd")
                    w_direction.write_table(t)
                    n_direction += t.num_rows
        w_laid.close()
        w_direction.close()
        with open(out / "research-layers-start-groups.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["move_kind", "move_direction", "took_step_number", "state_kind", "state_value"] + [f"{x}_{d}" for d in trade_days for x in ("went_on", "over", "same_exchange_event")])
            for kind, dr, comp, state, c in log:
                w.writerow([kind, dr, comp, state[0], state[1]] + [c[d][i] for d in trade_days for i in range(3)])
        own, aside = [], []
        for kind in kinds:
            stem = kind.replace(" ", "_")
            own += own_facts_merged(kind, {d: json.loads((groups / f"{stem}-{d}-own-facts.json").read_text()) for d in trade_days})
            aside += set_aside_lines(kind, {d: json.loads((groups / f"{stem}-{d}-set-aside.json").read_text()) for d in trade_days})
        write_set_aside(out, aside)
        with open(out / "research-layers-start-own-facts.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, ["move_kind", "reading", "state_kind", "the_reading_is"], lineterminator="\n")
            w.writeheader()
            w.writerows(own)
        (out / "research-layers-start-READ-FIRST.txt").write_text(START_READ_FIRST + "\n" + lay.DIRECTION_NOTE + "\nCODES: " + json.dumps(lay.CODES) + "\n")
        (out / "research-layers-start-direction-READ-FIRST.txt").write_text("READ FIRST (JOB DIRECTION, from the START readings)\n" + SHAPE_NOTE + "\n" + lay.DIRECTION_NOTE + "\n")
    return {"research-layers-start-laid.parquet": n_laid, "research-layers-start-direction.parquet": n_direction,
            "research-layers-start-own-facts.csv": len(own), "research-layers-start-groups.csv": len(log), SET_ASIDE_FILE: len(aside)}


START_READ_FIRST = """READ FIRST (JOB START; research-layers-start-laid.parquet)
0. THE KEY: the move's kind, direction and number are the research key, known at the FIRST STEP; every reading says whether it needs the move's direction (an own or other word, also written in the tape's words buy or sell, bid or ask) or does not;
   `columns-by-when-known.csv` lists every column by when its value is known (at the tick before the first step | needs the move's direction | known only afterwards)
1. what is already found, and L2-moves looks only at what is left: most moves are over at the moment they can first be known (finding 1: of 27,010 | 29,545 | 28,675 runs of the quote that ended 21,420 | 23,943 | 22,099 took one step only;
   trade legs 3,878 | 4,580 | 3,281 of 6,118 | 6,906 | 5,659); a one-step trade leg is mostly the print bouncing between bid and offer (finding 2); where the 20-second line stands AT a first step says little (finding 3);
   the larger size at the best quote goes with the quote's next change about two to one (the register's piece 12). Nothing warns BEFORE a move's first step (the paper): this table is that look.
2. each count stands BESIDE the same count inside each state of what is already found (`state_kind`, `state_value`: the larger size at the best quote at the tick before the first step: bid larger | ask larger | equal | no best bid | no best ask | no best quote on either side; the 20-second line's side at the tick before: own | other | none); `all` is the whole.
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


KEY_COLUMNS = ("trade", "onset_position_on_tape", "trade_side", "move", "move_kind", "move_direction", "move_number", "line_is_keyed_at")
OPEN_AT_THE_END_COLUMNS = ["trade_day", "move_kind", "move_direction", "moves_open_at_the_end_of_the_trade_day"]


def own_other_columns(cols):
    """(the column said own or other against the move's direction, its column in the tape's own words) for every such column of the wide line."""
    pairs = []
    for c in cols:
        if c.startswith(("prebirth |", "shape |")) and c.endswith(" | side"):
            pairs.append((c, c + " in the tape's words"))
        elif c.startswith("prebirth |") and c.endswith("| direction") and "trade leg" in c:
            pairs.append((c, c + " in the tape's words"))
        elif c.startswith("prebirth |") and c.endswith(" | change since the read before") and ("dipole 60s" in c or "exhaustion 20s" in c):
            pairs.append((c, c + " in the tape's words"))
        elif c.endswith("at the tick, own or other"):
            pairs.append((c, c.replace(", own or other", "")))
    return pairs


def prove_tape_words(cols):
    """The run checks that each own/other column has its tape-words column and fails if one is missing."""
    have = set(cols)
    missing = [(c, t) for c, t in own_other_columns(cols) if t not in have]
    if missing:
        raise ValueError(f"an own/other column has no column in the tape's own words: {missing[:5]}")
    return len(own_other_columns(cols))


WIDE_F = "research-layers-moves-<day>-part*.parquet"
BOOK_F = "research-layers-moves-<day>-book-part*.parquet"
MBO_F = "research-layers-moves-<day>-mbo-part*.parquet"
RUN_FILES = ("research-layers-moves-<day>-set-aside.csv", "research-layers-moves-<day>-receipt.json", "columns-by-when-known.csv")
RESULT_FILES = ("afterwards/research-moves-steps-<day>.parquet", "afterwards/research-moves-open-at-the-end-<day>.csv", "afterwards/research-layers-moves-<day>-receipt-afterwards.json",
                "afterwards/research-layers-moves-<day>-no-move-ticks.json")
HUMPS_TAPE_F = "afterwards/research-humps-on-the-tape-<day>.parquet"
MOVES_WHOLE_F = "afterwards/research-moves-whole-life-<day>.parquet"
HUMPS_WHOLE_F = "afterwards/research-moves-hump-whole-life-<day>.parquet"
WIDE_TICK = re.compile(r"^(span |calc-|clock_|calendar_|book_|carry_|outside once \| |outside inside \| |prebirth \| |shape \| |tick_position_on_tape$|tick_received_ns$|tick_exchange_ns$|tick_is_trade_day_row$|trade_day$|"
                       r"trade_before_had_ended_by_the_tick$|gap_seconds_since_trade_before_ended$|gap_is_negative$)")
BOOK_TICK = re.compile(r"^(trade_day$|tick_position_on_tape$|side$|level$|price$|price_from_best$|orders$|size$|size_carried_over_weekend$|orders_carried_over_weekend$|size_entered_before_written_record$|"
                       r"orders_entered_before_written_record$|oldest_|newest_|orders_with_a_|front_)")
MBO_TICK = re.compile(r"^(trade_day$|tick_position_on_tape$|span$|action$|side$|where$|what_happened$|messages$|size$|messages_with_no_size$)")
HUMP_BEGIN_FIELDS = ("side", "began_received_ns", "how_it_began", "began_on", "began_position", "best_bid_at_began", "best_ask_at_began", "dipole_60s_at_began")
FIRST_STEP_KEYS = ("move_number", "move_kind", "move_direction", "first_step_position")
MOVES_FIRST_STEP = lambda c: (c in ("move_number", "move", "direction", "move_start_position", "first_step_position", "first_step_received_ns", "first_step_price") or "_at_first_step" in c or c.endswith("_at_first_trade")
                              or c.endswith("_at_turn") or c.startswith("level_"))
FILE_NOTES = {"afterwards/research-moves-steps-<day>.parquet": "the steps of a move are its result", "afterwards/research-moves-open-at-the-end-<day>.csv": "a count of moves by how they ended (open at the end of the trade day)",
              "afterwards/research-layers-moves-<day>-receipt-afterwards.json": "counts that are results of the moves", "afterwards/research-layers-moves-<day>-no-move-ticks.json": "counts of the tape trades against the moves' first steps",
              HUMPS_WHOLE_F: "the whole life of the hump under way at each of the two reads (tick: the read at the tick before the first step; just: the read just before it): the fields of its beginning are known when it began, the rest only when it ended or at the end of the trade day",
              MOVES_WHOLE_F: "a column of the stored moves file: the first-step columns are known at the first step, the end columns only afterwards", HUMPS_TAPE_F: "the humps' place on the tape: the beginning's columns at its beginning, the end's only at its end"}


def class_of(fname, c, tape):
    """The class and note of one column, SET BY A RULE THAT NAMES IT (never by falling to a default): a column no rule names is refused."""
    if fname in RUN_FILES:
        return "how the run went: not a reading; written when the run ends", "a disposition, a count or a key of the run itself"
    if fname in ("afterwards/research-moves-steps-<day>.parquet", "afterwards/research-moves-open-at-the-end-<day>.csv", "afterwards/research-layers-moves-<day>-receipt-afterwards.json",
                 "afterwards/research-layers-moves-<day>-no-move-ticks.json"):
        return "known only afterwards", FILE_NOTES[fname]
    if fname == HUMPS_TAPE_F:
        if c in ("hump", "side") or c.startswith("began"):
            return "known at the hump's beginning", "the hump's beginning read, its moment and its place on the tape"
        if c.startswith(("end", "ended")):
            return "known only at the hump's end (later than its beginning)", "the hump's end read, its moment and its place on the tape"
    if fname == MOVES_WHOLE_F:
        return (("known at the first step (not at the tick before it)", FILE_NOTES[fname]) if MOVES_FIRST_STEP(c) else ("known only afterwards", FILE_NOTES[fname]))
    if fname == HUMPS_WHOLE_F:
        if c in FIRST_STEP_KEYS:
            return "known at the first step (not at the tick before it)", "the research key of the move"
        for tag, when in (("tick", "known at the tick before the first step"), ("just", "known before the first step; later than the tick before it on the moves marked")):
            if c == f"{tag}__hump_under_way":
                return when, "the number of the hump whose run holds the read"
            if c.startswith(f"{tag}__") and c[len(tag) + 2:] in HUMP_BEGIN_FIELDS:
                return "known at the hump's beginning (at or before the read)", "a field of the hump's beginning"
            if c.startswith(f"{tag}__"):
                return "known only afterwards", FILE_NOTES[fname]
    if fname in (WIDE_F, BOOK_F, MBO_F):
        if "just before the first step" in c or c.endswith("the two reads are the same read") or "the read just before the first step" in c:
            return ("known before the first step; later than the tick before it on the moves marked", "the read just before the first step (Reads.before), which can fall between the tick row and the first step; "
                    + ("said own or other against the move's direction (known at the first step), also in the tape's words; " if c in tape else "")
                    + "the moves where it differs from the read at the tick before are marked in `prebirth | ... | the two reads are the same read`")
        if "the last hump began at the read's own nanosecond" in c:
            return "reads later than the tick on the moves marked", "on the moves where its value is True it carries the fact that a hump began on a read placed AFTER the tick row"
        if c in KEY_COLUMNS or c in tape:
            return ("needs the move's direction (known at the first step)", f"said own or other against the move's direction; proved: its column in the tape's own words is `{tape[c]}`" if c in tape
                    else "the research key of the move, known at the first step")
        if (fname == WIDE_F and WIDE_TICK.match(c)) or (fname == BOOK_F and BOOK_TICK.match(c)) or (fname == MBO_F and MBO_TICK.match(c)):
            return "known at the tick before the first step", ""
    raise ValueError(f"no rule names column {c!r} of {fname}: a column's class is set by a rule that names it, never by default")


def columns_by_when_known(files, run_files=None, column_classes=None):
    """S-B, U3 and Z1: EVERY column of EVERY file the run writes (`files` = {file name: columns}), each with its file and its class, each class set by a rule that names the column (`class_of`; a column no rule
    names is refused): known at the tick before the first step | needs the move's direction (known at the first step) | reads later than the tick on the moves marked | known only afterwards | ... The own/other
    columns say their tape-words column only because the run has proved it (`prove_tape_words`)."""
    rows = []
    for fname, cols in files.items():
        tape = dict(own_other_columns(cols)) if fname in (WIDE_F, BOOK_F, MBO_F) else {}
        if tape:
            prove_tape_words(cols)
        for c in cols:
            rows.append((c, fname) + class_of(fname, c, tape))
    return rows


def write_columns_table(out, day):
    """The columns table from the files a finished run wrote (their schemas, the keys of the json files and the headers of the csv files): the labels can be mended after the run without making it again."""
    out = Path(out)
    parts = lambda pat: list(dict.fromkeys(c for f in sorted(out.glob(pat)) for c in pq.read_schema(f).names))
    keys = lambda f: list(json.loads(Path(f).read_text()))
    head = lambda f: next(csv.reader(open(f)))
    files = {WIDE_F: parts(f"research-layers-moves-{day}-part*.parquet"), BOOK_F: parts(f"research-layers-moves-{day}-book-part*.parquet"), MBO_F: parts(f"research-layers-moves-{day}-mbo-part*.parquet"),
             "afterwards/research-moves-steps-<day>.parquet": pq.read_schema(out / AFTERWARDS / f"research-moves-steps-{day}.parquet").names,
             "afterwards/research-moves-open-at-the-end-<day>.csv": head(out / AFTERWARDS / f"research-moves-open-at-the-end-{day}.csv"),
             "research-layers-moves-<day>-set-aside.csv": head(out / f"research-layers-moves-{day}-set-aside.csv"),
             "research-layers-moves-<day>-receipt.json": keys(out / f"research-layers-moves-{day}-receipt.json"),
             "afterwards/research-layers-moves-<day>-receipt-afterwards.json": keys(out / AFTERWARDS / f"research-layers-moves-{day}-receipt-afterwards.json"),
             "afterwards/research-layers-moves-<day>-no-move-ticks.json": keys(out / AFTERWARDS / f"research-layers-moves-{day}-no-move-ticks.json"),
             HUMPS_TAPE_F: pq.read_schema(out / AFTERWARDS / f"research-humps-on-the-tape-{day}.parquet").names,
             MOVES_WHOLE_F: pq.read_schema(out / AFTERWARDS / f"research-moves-whole-life-{day}.parquet").names,
             HUMPS_WHOLE_F: pq.read_schema(out / AFTERWARDS / f"research-moves-hump-whole-life-{day}.parquet").names,
             "columns-by-when-known.csv": ["column", "file", "when its value is known", "note"]}
    rows = columns_by_when_known(files)
    with open(out / "columns-by-when-known.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["column", "file", "when its value is known", "note"])
        w.writerows(rows)
    return len(rows)


def run_day(rows_root, out, day, moves=None, first_of_each_kind_n=None):
    """One trade day: the lines written a part at a time. `<out>/` holds the readings only; `<out>/afterwards/` holds what is known only afterwards (the steps table, the moves open at the end)."""
    rl.refuse_unseen([day])
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / AFTERWARDS).mkdir(exist_ok=True)
    folder = Path(rows_root) / day
    moves = moves if moves is not None else load_moves(folder, day)
    if first_of_each_kind_n:
        moves = first_of_each_kind(moves, first_of_each_kind_n)
    pr = prepare_moves(rows_root, day, moves, first_trades=len(moves) if first_of_each_kind_n else None)
    counts = dict(wide=0, book=0, mbo=0, aside=0)
    began = time.time()
    unseen = mismatched = same_ns = same_ns_after = 0
    differ, no_place = collections.Counter(), collections.Counter()
    part = 0
    aside_all, wide_columns, book_columns, mbo_columns, wide_all = [], [], [], [], []
    full_by = {h["hump"]: h for h in load_humps_whole(folder, day)}
    for lo in range(0, len(moves), CHUNK):
        wide, book, mbo, aside = [], [], [], []
        for k, w, bl, ml in rl.lines_for(pr, range(lo, min(lo + CHUNK, len(moves))), extra_fn=_extra(pr), key_extra=_key_extra):
            if w is None:
                aside.append(dict(move_number=moves[k]["trade"], move_kind=moves[k]["move"], move_direction=moves[k]["direction"], first_step_position=moves[k]["first_step_position"], reason=bl))
            else:
                wide.append(w)
                book += bl
                mbo += ml
                unseen += w["carry_unseen_orders"]
                mismatched += 0 if w["book_matches_the_row_totals"] else 1
                same_ns += 1 if w[f"shape | the last hump began at the read's own nanosecond {JUST_LABEL}"] else 0
                same_ns_after += 1 if (w[f"shape | the last hump began at the read's own nanosecond {JUST_LABEL} | how the line's order decides it"] or "").startswith("its beginning read comes AFTER") else 0
                for f_, n_ in (("line-20s", "20-second line"), ("lean-60s", "60-second dipole")):
                    differ[n_] += 0 if w[f"prebirth | {'exhaustion 20s' if f_ == 'line-20s' else 'dipole 60s'} | the two reads are the same read"] else 1
                    no_place[n_] += 1 if w[f"prebirth | {'exhaustion 20s' if f_ == 'line-20s' else 'dipole 60s'} | the read just before the first step has no place on the tape"] else 0
        wide_columns = list(dict.fromkeys(wide_columns + [c for w in wide for c in w]))
        wide_all += [{k_: w[k_] for k_ in ("move_number", "move_kind", "move_direction", "onset_position_on_tape", "tick_position_on_tape") + tuple(c for c in w if c.startswith(("shape | hump under way", "prebirth | exhaustion 20s | ")) and (c.endswith(("hump number", "read number", "read moment ns")))) } for w in wide]
        book_columns = list(dict.fromkeys(book_columns + [c for w in book[:1] for c in w]))
        mbo_columns = list(dict.fromkeys(mbo_columns + [c for w in mbo for c in w]))
        counts["wide"] += _flush(None, f"research-layers-moves-{day}", wide, out, part)
        counts["book"] += _flush(None, f"research-layers-moves-{day}-book", book, out, part)
        counts["mbo"] += _flush(None, f"research-layers-moves-{day}-mbo", mbo, out, part)
        counts["aside"] += len(aside)
        aside_all += aside
        part += 1
    steps = step_table(folder, day, moves=moves)
    pq.write_table(pa.table({c: pa.array([r.get(c) for r in steps]) for c in steps[0]}), out / AFTERWARDS / f"research-moves-steps-{day}.parquet", compression="zstd")
    counts["steps"] = len(steps)
    # nothing falls away without a file: the moves set aside with their reasons; the moves open at the end of the trade day; T4's counts
    with open(out / f"research-layers-moves-{day}-set-aside.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["move_number", "move_kind", "move_direction", "first_step_position", "reason"], lineterminator="\n")
        w.writeheader()
        w.writerows(aside_all)
    open_end = {}
    for r in steps:
        if r["steps_in_all"] is None:
            open_end[(r["move_kind"], r["move_direction"])] = open_end.get((r["move_kind"], r["move_direction"]), 0) + 1
    with open(out / AFTERWARDS / f"research-moves-open-at-the-end-{day}.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["trade_day", "move_kind", "move_direction", "moves_open_at_the_end_of_the_trade_day"])
        for kind in KINDS:
            for direction in ("up", "down"):
                w.writerow([day, kind, direction, open_end.get((kind, direction), 0)])
    hump_rows = humps_on_the_tape(pr.humps, pr.reads["line-20s"])
    whole_life = [hump_whole_life_line(pr, w_, full_by) for w_ in wide_all]
    pq.write_table(pa.table({c: pa.array([r[c] for r in hump_rows]) for c in HUMP_COLUMNS}), out / AFTERWARDS / f"research-humps-on-the-tape-{day}.parquet", compression="zstd")
    counts["humps"] = len(hump_rows)
    wl_cols = list(whole_life[0]) if whole_life else []
    pq.write_table(pa.table({c: pa.array([r[c] for r in whole_life]) for c in wl_cols}), out / AFTERWARDS / f"research-moves-hump-whole-life-{day}.parquet", compression="zstd")
    counts["hump_whole_life"] = len(whole_life)
    # everything the moves file stores about each move, written here too (Y6): the first-step columns are known at the first step, the end columns only afterwards
    mv_table = pq.read_table(folder / "research-threads" / f"research-moves-{day}.parquet")
    keep = [m["trade"] for m in moves]
    mv_cols = ["move_number"] + list(mv_table.schema.names)
    mv_out = pa.table({"move_number": pa.array(keep, pa.int64()), **{c: mv_table.column(c).take(pa.array(keep, pa.int64())) for c in mv_table.schema.names}})
    pq.write_table(mv_out, out / AFTERWARDS / f"research-moves-whole-life-{day}.parquet", compression="zstd")
    counts["moves_whole_life"] = len(keep)
    t4 = no_move_ticks(folder, day)
    (out / AFTERWARDS / f"research-layers-moves-{day}-no-move-ticks.json").write_text(json.dumps(dict(trade_day=day, job=JOB, counts_only=True, **t4), indent=1))
    agree = step_agreement(steps)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    counts["peak_memory_mb"] = peak
    clean = counts["aside"] == 0 and unseen == 0 and mismatched == 0 and counts["wide"] == len(moves)
    rec = dict(trade_day=day, job=JOB, moves=len(moves), lines=dict(wide=counts["wide"], book=counts["book"], mbo=counts["mbo"], steps=counts["steps"], humps_on_the_tape=counts["humps"], hump_whole_life=counts["hump_whole_life"], moves_whole_life=counts["moves_whole_life"]), moves_without_a_line=counts["aside"],
               carry_unseen_orders=unseen, book_differs_from_the_rows_totals=mismatched, hump_reads_proved_not_empty_zero_or_on_the_other_side=pr.hump_reads_proved, moves_where_the_last_hump_began_at_the_reads_own_nanosecond=same_ns, moves_where_the_read_just_before_the_first_step_is_later_than_the_tick_row=dict(differ), moves_where_the_read_just_before_the_first_step_has_no_place_on_the_tape=dict(no_place), of_them_the_hump_begins_after_the_read_in_the_lines_order=same_ns_after, humps_matched_to_runs_of_the_line=pr.humps_matched,
               seconds=round(time.time() - began, 1), peak_memory_mb=round(peak, 1),
               verdict="clean: every move has its line, no order unseen, the carried book equals the rows' totals at every tick" if clean else "NOT clean: see the counts above",
               part_run_first_of_each_kind=first_of_each_kind_n)
    (out / f"research-layers-moves-{day}-receipt.json").write_text(json.dumps(rec, indent=1))
    # what is a result of the moves (known only afterwards) is in its own receipt in afterwards/
    after = dict(trade_day=day, second_step_moment_against_the_stored_one=agree, moves_open_at_the_end={f"{k[0]} | {k[1]}": v for k, v in open_end.items()}, no_move_ticks=t4)
    (out / AFTERWARDS / f"research-layers-moves-{day}-receipt-afterwards.json").write_text(json.dumps(after, indent=1))
    rec = dict(rec, **{k: v for k, v in after.items() if k != "trade_day"})        # returned whole to the caller; written in two places
    write_columns_table(out, day)                       # every file the run wrote is in the columns table (also made alone by `--columns-table-only`)
    del pr
    gc.collect()
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", nargs="*", default=None, help="the trade days of this command (one a command for T1; the laying compares the trade days given: a pair needs two)")
    ap.add_argument("--lay-start", action="store_true", help="the laying (T2 and T5) instead of T1")
    ap.add_argument("--t1", default=None, help="the folder the T1 run wrote")
    ap.add_argument("--lay-group", action="store_true", help="step one of the two-step laying: one trade day and one kind (--days one, --kinds one): its group tables are written to <out>/groups and everything is freed")
    ap.add_argument("--lay-merge", action="store_true", help="step two (light): read the saved group tables (--groups <the folder>) and write the laid tables")
    ap.add_argument("--columns-table-only", action="store_true", help="rewrite columns-by-when-known.csv from the files a finished run wrote in --out (their schemas), one trade day in --days")
    ap.add_argument("--groups", default=None, help="the folder the --lay-group commands wrote under (its groups/ folder)")
    ap.add_argument("--kinds", nargs="*", default=None, help="only these kinds of move (a part laying)")
    ap.add_argument("--first-of-each-kind", type=int, default=None)
    a = ap.parse_args(argv)
    if a.columns_table_only:
        if not a.days or len(a.days) != 1:
            ap.error("--columns-table-only needs ONE trade day in --days")
        rl.refuse_unseen(a.days)
        print("columns-by-when-known.csv", write_columns_table(a.out, a.days[0]), "lines")
        return
    if a.lay_group:
        if not a.t1 or not a.days or len(a.days) != 1:
            ap.error("--lay-group needs --t1 and ONE trade day in --days")
        began = time.time()
        for kind in (a.kinds or KINDS):
            r = lay_group_day(a.t1, a.out, a.days[0], kind)
            print(a.days[0], kind, "groups", r["groups"], "lines", r["lines"], "| peak memory", round(r["peak_memory_mb"], 1), "MB")
        print("wall clock", round(time.time() - began, 1), "s")
        return
    if a.lay_merge:
        if not a.groups:
            ap.error("--lay-merge needs --groups")
        began = time.time()
        for name, n in lay_merge(a.groups, a.out, tuple(a.kinds) if a.kinds else KINDS, a.days).items():
            print(name, n, "lines")
        print("wall clock", round(time.time() - began, 1), "s; peak memory", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1), "MB")
        return
    if a.lay_start:
        if not a.t1:
            ap.error("--lay-start needs --t1 <the folder the T1 run wrote>")
        began = time.time()
        for name, n in lay_start(a.t1, a.out, tuple(a.kinds) if a.kinds else KINDS, a.days).items():
            print(name, n, "lines")
        print("wall clock", round(time.time() - began, 1), "s; peak memory", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1), "MB")
        return
    for d in a.days or DAYS:
        rec = run_day(a.rows_root, a.out, d, first_of_each_kind_n=a.first_of_each_kind)
        print(d, "lines:", rec["lines"], "| moves without a line:", rec["moves_without_a_line"], "| wall clock", rec["seconds"], "s | peak memory", rec["peak_memory_mb"], "MB | verdict:", rec["verdict"])


if __name__ == "__main__":
    main()
