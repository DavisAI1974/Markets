"""Every kind of start counted in price from the END of its own exchange event to ends the data gives (ticket 48; the one research file, N-20 a to d).

PROVISIONAL AND GROSS. Research on stored files: no rule, option, order, fill, trade or decision; no fee, spread cost or slippage in any figure; each trade day its own; each kind of start its own
files and its own tables; trade day 2023-10-18 is refused before a path is built. No fixed count of ticks, tape trades or seconds is a start, an origin, a hold, an exit or an end: how long a result
took is written beside it as a result, known only afterwards. What research_cases.py already codes is imported from it, never coded again.

    python3 -m tools.decider.research_ends [days] --part starts|tables|guard|at-tick|cells --out <folder>
"""
from __future__ import annotations

import argparse
import bisect
import collections
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq

from root import checks
from tools.decider import research_cases as cases
from tools.decider import research_combine as rcm

DAYS = cases.DAYS
refuse = cases.refuse
NO_PRICE = cases.NO_PRICE
ROWS_ROOT, T1 = "/home/user/out/rows", "/home/user/out/start/T1"
MOVE_OF = {"bid-run": "run of the best bid", "ask-run": "run of the best ask", "leg": "trade leg"}
MOVE_END = {"run of the best bid": "bid_run_end", "run of the best ask": "ask_run_end", "trade leg": "leg_end"}
MOVE_KINDS_OF_START = tuple(f"{m}-{n}-step" for m in MOVE_OF for n in ("first", "second"))
KINDS = ("program",) + MOVE_KINDS_OF_START + ("rule", "hump-on-trade", "hump-no-trade")              # `rule` stands for one kind a rule: rule-<name>
ENDS = ("exit_state", "exit_state_begins", "hold_state_end", "hump_end", "leg_end", "bid_run_end", "ask_run_end")
PROGRAM_END = "program_end"                                                                           # the stored program's own, for its own starts only
AFTER, AT, BEFORE, NONE = 0, 1, 2, 3
STATUS = ("after the origin", "at the origin", "before the origin", "no such end on the trade day")
QUOTES = ("bid", "ask", "both")
OUTCOMES = ("with_the_trade", "no_change", "against_the_trade", "no_such_end", "end_at_or_before_the_origin", "no_quote")
SHARES = ((1, 4), (2, 4), (3, 4))
MEASURES = ("ticks", "tape_trades", "seconds")


def ends_of(kind):
    return ENDS + ((PROGRAM_END,) if kind == "program" else ())


SPEED_STRICT = "speed_word_among_program_so_far_at_the_tick"
ST01_STRICT = "cell_st01_speed_among_program_so_far_at_the_tick"
STORED_WHEN = "as H-16 stored it: known at the end of the start tick's nanosecond"
NANO_WHEN = "at the end of the start tick's nanosecond"


def word_of(value, me):
    """A line's figure against the trade, in the stored cells' words: own (with the trade), other, none (zero), no reading."""
    if value is None or value != value:
        return "no reading"
    return "none" if value == 0 else "own" if (value > 0) == (me > 0) else "other"


SAID = {"own": "with the trade", "other": "against the trade", "none": "zero", "no reading": "no reading"}


# ====================================================================================================================== ONE TRADE DAY
class Day(cases.DayTicks):
    """A trade day's ticks (research_cases.DayTicks, through the rows gate) and what the ends and the readings need beside them."""

    def __init__(self, rows_root, day, t1=T1):
        day = refuse(day)
        super().__init__(rows_root, day)
        from root import tape                                              # the one gate for stored rows
        self.day, self.rows_root, self.t1 = day, str(rows_root), Path(t1)
        folder = Path(rows_root) / day
        gate = tape.rows_for_calculations(folder, cases.rc.parse_trade_day(day), ["exchange_event", "in_settlement_window", "action", "side", "price"])
        codes, got = {}, []
        for at, (event, settle, action, side, price) in gate:
            got.append((at, event, bool(settle), codes.setdefault((action, side), len(codes)), NO_PRICE if price is None else price))
        got = np.array(got, np.int64)
        checks.need(np.array_equal(got[:, 0], self.pos), f"{day}: the two passes of the rows gate did not give the same ticks")
        self.event, self.settle, self.act, self.row_price = got[:, 1], got[:, 2].astype(bool), got[:, 3], got[:, 4]
        self.act_words = {v: k for k, v in codes.items()}
        checks.need(bool((np.diff(self.event) >= 0).all()), f"{day}: the exchange events are not in tape order")
        self.event_end = np.searchsorted(self.event, self.event, "right") - 1     # the origin: the last row of the event the tick stands in
        self.begins = {d: self._begins(self.state[d]["exit"]) for d in ("up", "down")}
        self.reads = {name: self._reads(folder, name) for name in ("line-20s", "lean-60s")}
        self._humps(folder)
        self._moves(folder)
        self._program(folder)

    @staticmethod
    def _begins(held):
        """The ticks at which a state BEGINS: it holds at the tick and did not hold at the tick before."""
        return held[np.insert(np.diff(held) != 1, 0, True)] if len(held) else held

    def _reads(self, folder, name):
        t = pq.read_table(folder / "crypto-ng-tick" / f"crypto-ng-tick-{name}-{self.day}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "bought", "sold"])
        return dict(at=t.column(0).to_numpy(), pos=np.array([-1 if p is None else p for p in t.column(1).to_pylist()], np.int64),
                    flow=t.column(2).to_pylist(), bought=t.column(3).to_pylist(), sold=t.column(4).to_pylist())

    def tick_of(self, position):
        k = int(np.searchsorted(self.pos, position, "left"))
        checks.need(k < len(self.pos) and int(self.pos[k]) == position, f"{self.day}: position {position} is not a tick of the rows gate")
        return k

    def _humps(self, folder):
        """The humps file, with each hump's end tick as the file stores it: ended by a trade, the trade's own tick; ended at a moment with no tick, the last tick at or before that moment
        (the tick whose quotes the humps file carries as the quotes at the end)."""
        self.humps = pq.read_table(folder / "research-threads" / f"research-humps-{self.day}.parquet",
                                   columns=["hump", "side", "began_on", "began_received_ns", "began_position", "ended_on", "ended_received_ns", "best_bid_at_ended", "best_ask_at_ended"]).to_pylist()
        placed = pq.read_table(self.t1 / "afterwards" / f"research-humps-on-the-tape-{self.day}.parquet", columns=["hump", "ended_place_on_the_tape"]).to_pylist()
        checks.need([h["hump"] for h in self.humps] == [p["hump"] for p in placed], f"{self.day}: T1's humps are not the humps file's")
        end = []
        for h, p in zip(self.humps, placed):
            if h["ended_received_ns"] is None:
                end.append(-1)
            elif h["ended_on"] == cases.HUMP_ON_TRADE:
                end.append(self.tick_of(p["ended_place_on_the_tape"]))
            else:
                end.append(int(np.searchsorted(self.at, h["ended_received_ns"], "right")) - 1)
        self.hump_end = np.array(end, np.int64)
        # under way is read by PLACE on the tape: from the first tick at which the hump can be read up to the first tick at which it is known to be over. A trade that begins or ends a hump
        # does so at its own place; only a beginning or an end that has no tick is placed by its moment.
        first, over = [], []
        for h, j in zip(self.humps, end):
            first.append(self.tick_of(h["began_position"]) if h["began_on"] == cases.HUMP_ON_TRADE else int(np.searchsorted(self.at, h["began_received_ns"], "left")))
            if h["ended_received_ns"] is None:
                over.append(len(self.pos))
            elif h["ended_on"] == cases.HUMP_ON_TRADE:
                over.append(j)
            else:
                over.append(int(np.searchsorted(self.at, h["ended_received_ns"], "left")))
        self.hump_first, self.hump_over = np.array(first, np.int64), np.array(over, np.int64)
        checks.need(bool((np.diff(self.hump_first) >= 0).all() and (self.hump_over[:-1] <= self.hump_first[1:]).all()), f"{self.day}: the humps are not one after another")

    def _moves(self, folder):
        rows = pq.read_table(folder / "research-threads" / f"research-moves-{self.day}.parquet", columns=["move", "direction", "first_step_position", "end_position"]).to_pylist()
        self.moves = rows
        self.move_end = np.array([-1 if r["end_position"] is None else self.tick_of(r["end_position"]) for r in rows], np.int64)
        self.under = {}
        for kind in cases.MOVE_KINDS:
            mine = sorted((i for i, r in enumerate(rows) if r["move"] == kind), key=lambda i: rows[i]["first_step_position"])
            first = np.array([rows[i]["first_step_position"] for i in mine], np.int64)
            last = np.array([2**62 if rows[i]["end_position"] is None else rows[i]["end_position"] for i in mine], np.int64)
            checks.need(bool((last[:-1] <= first[1:]).all()), f"{self.day}: two moves of the kind {kind} are under way at once between first step and end")
            self.under[kind] = (first, last, mine)

    def _program(self, folder):
        rows = pq.read_table(folder / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{self.day}.parquet",
                             columns=["trade", "side", "onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist()
        self.program = rows
        data, _quote, _speed = cases.plan_day(self.rows_root, self.day)
        pieces = cases.stored_pieces(self.rows_root, self.day)
        checks.need([int(t) for t in pieces["trade"]] == [r["trade"] for r in rows], f"{self.day}: the stored pieces are not the program's trades in order")
        self.stored = dict(n03=data["n03"][1], st01=data["st01sofar"][1], st03=data["st03"][1], speed=pieces[rcm.TAPE_SPEED + rcm.FIGURE])
        self.program_tick = [self.tick_of(r["onset_position_on_tape"]) for r in rows]

    def program_end_tick(self, row):
        """As research_cases.price_day finds it."""
        if row["end_position_on_tape"] is not None:
            return int(np.searchsorted(self.pos, row["end_position_on_tape"], "right")) - 1
        return int(np.searchsorted(self.at, row["end_received_ns"], "right")) - 1

    def speed_at(self, k):
        """The size bought and sold in the last 20 seconds at the line's last read at or before the start tick (known at the tick); None where there is none."""
        r = self.reads["line-20s"]
        j = rcm.read_at_or_before_the_start(r["at"], r["pos"], int(self.at[k]), int(self.pos[k]))
        return None if j < 0 else r["bought"][j] + r["sold"][j]

    def dipole_before(self, k):
        """The 60-second line's last read BEFORE the start tick."""
        r = self.reads["lean-60s"]
        j = rcm.read_at_or_before_the_start(r["at"], r["pos"], int(self.at[k]), int(self.pos[k]) - 1)
        return None if j < 0 else r["flow"][j]


# ====================================================================================================================== THE STARTS
def kinds_of(D, t1, wanted=KINDS):
    """{kind of start: its starts in tape order}. A start is a dict: the tick's position, the direction and what the kind says of itself."""
    out = {}
    if "program" in wanted:
        out["program"] = [dict(position=r["onset_position_on_tape"], direction="up" if r["side"] == "buy" else "down", trade=r["trade"], program_row=i) for i, r in enumerate(D.program)]
    if set(MOVE_KINDS_OF_START) & set(wanted):
        first, second = cases.move_starts(D.rows_root, t1, D.day, D)
        for short, full in MOVE_OF.items():
            for n, found in (("first", first), ("second", second)):
                if f"{short}-{n}-step" not in wanted:
                    continue
                mine = []
                for q in found:
                    if q["move_kind"] != full:
                        continue
                    row = D.moves[q["move_number"]]
                    checks.need(row["move"] == full and row["direction"] == q["direction"], f"{D.day}: move {q['move_number']} is not the stored one")
                    mine.append(dict(position=q["position"], direction=q["direction"], move_number=q["move_number"], move_kind=full))
                out[f"{short}-{n}-step"] = mine
    if "rule" in wanted:
        for rule, found in cases.rule_starts(D.rows_root, D.day).items():
            out[f"rule-{rule}"] = [dict(position=q["position"], direction=q["direction"], rule=rule, rule_said=q["rule_said"]) for q in found]
    if "hump-on-trade" in wanted:
        out["hump-on-trade"] = [dict(position=q["position"], direction=q["direction"], hump=q["hump"]) for q in cases.hump_starts(D.rows_root, D.day)]
    if "hump-no-trade" in wanted:
        mine = []
        for h in D.humps:
            if h["began_on"] == cases.HUMP_ON_TRADE:
                continue
            k = int(np.searchsorted(D.at, h["began_received_ns"], "left"))
            checks.need(k < len(D.pos), f"{D.day}: hump {h['hump']} began after the trade day's last tick")
            ended = h["ended_received_ns"] is not None and D.at[k] >= h["ended_received_ns"]
            mine.append(dict(position=int(D.pos[k]), direction="up" if h["side"] == "buy" else "down", hump=h["hump"], hump_had_ended_before_the_start_tick="yes" if ended else "no"))
        out["hump-no-trade"] = mine
    return {k: sorted(v, key=lambda q: q["position"]) for k, v in out.items()}


# ====================================================================================================================== THE ENDS
def read_ends(D, kind, k, direction, starts=None):
    """Every end of each start, worked out at its origin (the end of the start tick's own event). `k` the start ticks, `direction` "up"/"down" for each. `starts` the real starts: a move step's
    own move is then the end of its kind, a program start has the program's end. With none (a moved-along tick) every end is read from what is under way at the origin."""
    n = len(k)
    k = np.asarray(k, np.int64)
    o = D.event_end[k]
    names = ends_of(kind) if starts is not None else ENDS
    end = {e: np.full(n, -1, np.int64) for e in names}
    hold_began, hump_at = np.full(n, -1, np.int64), np.full(n, -1, np.int64)
    move_row = {e: np.full(n, -1, np.int64) for e in MOVE_END.values()}
    for i in range(n):
        oi, d = int(o[i]), direction[i]
        got = D.exit_tick("exit_state", d, oi, None)
        end["exit_state"][i] = -1 if got is None else got
        got = D.first_at(D.begins[d], oi + 1)
        end["exit_state_begins"][i] = -1 if got is None else got
        began = D.first_at(D.state[d]["hold"], oi)
        if began is not None:
            hold_began[i] = began
            got = D.exit_tick("hold_state_ends", d, oi, None)
            end["hold_state_end"][i] = -1 if got is None else got
        h = int(np.searchsorted(D.hump_first, oi, "right")) - 1
        if h >= 0 and oi < D.hump_over[h]:
            hump_at[i] = h
            end["hump_end"][i] = D.hump_end[h]
        own = None if starts is None else starts[i].get("move_number")
        for full, name in MOVE_END.items():
            if own is not None and D.moves[own]["move"] == full:
                row = own
            else:
                first, last, rows = D.under[full]
                j = int(np.searchsorted(first, D.pos[oi], "right")) - 1
                row = rows[j] if j >= 0 and D.pos[oi] < last[j] else -1
            move_row[name][i] = row
            if row >= 0:
                end[name][i] = D.move_end[row]
        if PROGRAM_END in names:
            end[PROGRAM_END][i] = D.program_end_tick(D.program[starts[i]["program_row"]])
    nothing = {e: np.zeros(n, bool) for e in names}                     # no hump or move under way: there is nothing for the start to be open to
    nothing["hump_end"] = hump_at < 0
    for name, rows in move_row.items():
        nothing[name] = rows < 0
    return dict(k=k, o=o, direction=np.array(direction, object), me=np.where(np.array(direction, object) == "up", 1, -1), inside=D.settle[k], end=end, hold_began=hold_began, hump_at=hump_at,
                move_row=move_row, nothing=nothing)


def figures(D, R, name):
    """For one end: its status, the bid's, the ask's and the two quotes' change from the origin (with a mask where a quote is missing) and how long it took, three ways."""
    j, o, me = R["end"][name], R["o"], R["me"]
    status = np.where(j < 0, NONE, np.where(j > o, AFTER, np.where(j == o, AT, BEFORE)))
    at = np.where(status == AFTER, j, o)
    change, known = {}, {}
    for s in cases.SIDES:
        p = D.price[s]
        known[s] = (p[o] != NO_PRICE) & (p[at] != NO_PRICE)
        change[s] = np.where(known[s], (np.where(known[s], p[at], 0) - np.where(known[s], p[o], 0)) * me // D.step, 0)
    known["both"] = known["bid"] & known["ask"]
    change["both"] = change["bid"] + change["ask"]
    took = dict(ticks=at - o, tape_trades=np.searchsorted(D.tape, D.pos[at], "right") - np.searchsorted(D.tape, D.pos[o], "left"), seconds=(D.at[at] - D.at[o]) / 1e9)
    return status, change, known, took


def outcome_codes(status, change, known):
    """The place among OUTCOMES of each start for one quote."""
    code = np.where(change > 0, 0, np.where(change < 0, 2, 1))
    code = np.where(known, code, 5)
    return np.where(status == NONE, 3, np.where(status != AFTER, 4, code))


# ====================================================================================================================== THE READINGS AT THE START TICK
def readings(D, kind, R, starts):
    """The readings known at each start tick and the cells of N-03, ST-01 (the tape's speed so far, placed two ways) and ST-03. The speed figure is the size bought and sold in the last 20 seconds."""
    n = len(starts)
    names = ["size_at_start_tick", "size_at_origin", "line_20s_at_start_tick", "dipole_60s_at_start_tick", "cell_n03", "cell_st03", "speed_figure_at_start_tick",
             "speed_word_among_program_so_far", "speed_word_among_own_kind_so_far", "cell_st01_speed_among_program_so_far", "cell_st01_speed_among_own_kind_so_far"]
    if kind == "program":                                                   # beside the stored H-16 figure, the same placement made strictly at the tick
        names.insert(names.index("speed_word_among_program_so_far") + 1, SPEED_STRICT)
        names.insert(names.index("cell_st01_speed_among_program_so_far") + 1, ST01_STRICT)
    out = {c: [""] * n for c in names}
    program = sorted(range(len(D.program)), key=lambda i: D.program_tick[i])
    so_far, own, at = {"up": [], "down": []}, {"up": [], "down": []}, 0
    place_word = lambda values, v: rcm.SPEED_WORDS[rcm.THIRDS.index(rcm.third_of(bisect.bisect_right(values, v) + 1, len(values) + 1))]
    for i in range(n):                                                      # the starts are in tape order
        k, o, d = int(R["k"][i]), int(R["o"][i]), R["direction"][i]
        me, side = (1, "buy") if d == "up" else (-1, "sell")
        ex, dp = word_of(D.line["exhaustion_20s"][k], me), word_of(D.line["dipole_60s"][k], me)
        figure = D.speed_at(k)
        while at < len(program) and D.program_tick[program[at]] <= k:
            row = D.program[program[at]]
            bisect.insort(so_far["up" if row["side"] == "buy" else "down"], D.stored["speed"][program[at]])
            at += 1
        out["size_at_start_tick"][i] = cases.size_word(side, int(D.size["bid"][k]), int(D.size["ask"][k]))
        out["size_at_origin"][i] = cases.size_word(side, int(D.size["bid"][o]), int(D.size["ask"][o]))
        out["line_20s_at_start_tick"][i], out["dipole_60s_at_start_tick"][i] = SAID[ex], SAID[dp]
        out["speed_figure_at_start_tick"][i] = "" if figure is None else int(figure)
        among_own = "no reading" if figure is None else place_word(own[d], figure)
        if figure is not None:
            bisect.insort(own[d], figure)
        out["speed_word_among_own_kind_so_far"][i] = among_own
        if kind == "program":                                               # the stored cells, as N-03, H-16 and ST-03 have them
            row = starts[i]["program_row"]
            out["cell_n03"][i], out["cell_st03"][i] = D.stored["n03"][row], D.stored["st03"][row]
            out["cell_st01_speed_among_program_so_far"][i] = D.stored["st01"][row]
            out["speed_word_among_program_so_far"][i] = D.stored["st01"][row].split(" & ")[-1]
            out[SPEED_STRICT][i] = among_own                                # the program's own strict figures so far are this kind's own
            out[ST01_STRICT][i] = f"{ex} & {dp} & {among_own}"
        else:
            among_program = "no reading" if figure is None else place_word(so_far[d], figure)
            out["cell_n03"][i], out["cell_st03"][i] = f"{ex} & {dp}", word_of(D.dipole_before(k), me)
            out["speed_word_among_program_so_far"][i] = among_program
            out["cell_st01_speed_among_program_so_far"][i] = f"{ex} & {dp} & {among_program}"
        out["cell_st01_speed_among_own_kind_so_far"][i] = f"{ex} & {dp} & {among_own}"
    return out


# ====================================================================================================================== ONE LINE A START
def price_or_empty(v):
    return "" if v == NO_PRICE else int(v)


def keys_of(kind):
    """What a kind of start says of itself (the columns it has with or without a start on the trade day)."""
    if kind == "program":
        return ("trade",)
    if kind.startswith("rule-"):
        return ("rule", "rule_said")
    if kind.startswith("hump-"):
        return ("hump",) if kind == "hump-on-trade" else ("hump", "hump_had_ended_before_the_start_tick")
    return ("move_number", "move_kind")


def lines_of(D, kind, starts):
    """One line a start, as columns."""
    R = read_ends(D, kind, [D.tick_of(q["position"]) for q in starts], [q["direction"] for q in starts], starts)
    n = len(starts)
    k, o, me = R["k"], R["o"], R["me"]
    bid, ask, step = D.price["bid"], D.price["ask"], D.step
    cols = dict(trade_day=[D.day] * n, start_kind=[kind] * n)
    for x in keys_of(kind):
        cols[x] = [q[x] for q in starts]
    cols["direction"] = list(R["direction"])
    cols["side"] = ["buy" if m > 0 else "sell" for m in me]
    cols["start_position_on_tape"] = [int(x) for x in D.pos[k]]
    cols["origin_position_on_tape"] = [int(x) for x in D.pos[o]]
    cols["microseconds_start_to_origin"] = [float(x) / 1e3 for x in D.at[o] - D.at[k]]
    cols["start_row_action"] = [D.act_words[int(a)][0] for a in D.act[k]]
    cols["start_row_side"] = [D.act_words[int(a)][1] for a in D.act[k]]
    cols["price_step"] = [step] * n
    cols["start_tick_in_settlement_window"] = ["yes" if x else "no" for x in R["inside"]]
    for where, t in (("start_tick", k), ("origin", o)):
        cols[f"best_bid_at_{where}"] = [price_or_empty(x) for x in bid[t]]
        cols[f"best_ask_at_{where}"] = [price_or_empty(x) for x in ask[t]]
        cols[f"gap_in_price_steps_at_{where}"] = ["" if NO_PRICE in (b, a) else int((a - b) // step) for b, a in zip(bid[t], ask[t])]
    for s, p in (("bid", bid), ("ask", ask)):
        cols[f"{s}_change_start_tick_to_origin"] = ["" if NO_PRICE in (a, b) else int((b - a) * m // step) for a, b, m in zip(p[k], p[o], me)]
    cols.update(readings(D, kind, R, starts))
    for name in ends_of(kind):
        status, change, known, took = figures(D, R, name)
        j = R["end"][name]
        after = status == AFTER
        cols[f"{name}_status"] = [STATUS[x] for x in status]
        cols[f"{name}_position_on_tape"] = ["" if x < 0 else int(D.pos[x]) for x in j]
        for m in MEASURES:
            cols[f"{name}_{m}"] = [v.item() if a else "" for v, a in zip(took[m], after)]
        for s, price in D.price.items():
            got = [D.change(s, int(me[i]), int(o[i]), int(j[i])) if after[i] else None for i in range(n)]
            for x, word in enumerate(("change", "furthest_with", "furthest_against")):
                cols[f"{name}_{s}_{word}"] = ["" if g is None else g[x] for g in got]
        cols[f"{name}_both_change"] = [int(v) if a and g else "" for v, a, g in zip(change["both"], after, known["both"])]
        cols[f"{name}_in_settlement_window"] = ["" if x < 0 else "yes" if D.settle[x] else "no" for x in j]
        if name == "exit_state":
            cols["exit_state_stood_at_origin"] = ["yes" if i in D.state_sets[d]["exit"] else "no" for i, d in zip(o.tolist(), R["direction"])]
        if name == "hold_state_end":
            began = R["hold_began"]
            cols["hold_state_stood_at_origin"] = ["yes" if b == t else "no" for b, t in zip(began, o)]
            cols["hold_state_began_position_on_tape"] = ["" if b < 0 or b == t else int(D.pos[b]) for b, t in zip(began, o)]
        if name == "hump_end":
            at = R["hump_at"]
            cols["hump_under_way_at_origin"] = ["" if h < 0 else D.humps[h]["hump"] for h in at]
            cols["hump_end_side"] = ["no hump under way" if h < 0 else "with the trade" if (D.humps[h]["side"] == "buy") == (m > 0) else "against the trade" for h, m in zip(at, me)]
        if name in MOVE_END.values():
            rows = R["move_row"][name]
            cols[f"{name}_move_number"] = ["" if r < 0 else int(r) for r in rows]
            cols[f"{name}_direction"] = ["none under way" if r < 0 else "with the trade" if (D.moves[r]["direction"] == "up") == (m > 0) else "against the trade" for r, m in zip(rows, me)]
    checks.need(all(len(v) == n for v in cols.values()), f"{D.day} {kind}: a column has not one value a start")
    return cols


def column_rows(kind, names):
    """Every column of a kind's file: what it is and when its value is known."""
    start, origin, later = "at the start tick", "at the end of the start's own event", "only afterwards"
    program_when = STORED_WHEN if kind == "program" else NANO_WHEN
    own = {
        "trade_day": (start, "the trade day"), "start_kind": (start, "the kind of start"), "trade": (start, "the stored program's trade number"),
        "move_number": (start, "the stored move's row number (a file reference); the start is that move's step, known at the step's tick"), "move_kind": (start, "the stored move's kind"),
        "rule": (start, "the rule"), "rule_said": (start, "what the rule's stored `fires` says at the tick; buy+sell makes one line each way"),
        "hump": (start, "the hump whose beginning this is"),
        "hump_had_ended_before_the_start_tick": (start, "yes where the hump was over at the first tick after its beginning: it began and ended between ticks, or was ended by the trade on the start tick itself"),
        "direction": (start, "the plan's direction: up or down"), "side": (start, "the plan's own side: buy for up, sell for down (not the side of the tape trade at the tick: start_row_side)"),
        "start_position_on_tape": (start, "the start tick"), "start_row_action": (start, "the start tick's row: action"), "start_row_side": (start, "the start tick's row: side"),
        "origin_position_on_tape": (origin, "the origin: the last row of the exchange event the start tick stands in"),
        "microseconds_start_to_origin": (origin, "received time of the origin less that of the start tick"),
        "price_step": (later, "the smallest price step, worked out from the whole trade day's best prices"),
        "start_tick_in_settlement_window": (start, "the row's own in_settlement_window"),
        "size_at_start_tick": (start, "the larger size at the best quote on the start tick's row, against the plan's side"), "size_at_origin": (origin, "the same at the origin"),
        "line_20s_at_start_tick": (start, "the 20-second line's side at the start tick, with or against the trade"),
        "dipole_60s_at_start_tick": (start, "the 60-second dipole's side at the start tick, with or against the trade"),
        "cell_n03": (start, "N-03's cell: the 20-second line's side & the dipole's side (own = with the trade, other = against)"),
        "cell_st03": (start, "ST-03's cell: the dipole's side at its last read before the start tick (own = with the trade)"),
        "speed_figure_at_start_tick": (start, "the size bought and sold in the last 20 seconds (contracts traded, not a number of trades) at the line's last read at or before the start tick"),
        "speed_word_among_program_so_far": (program_when, "few | middle | many: placed among the stored program's trades of the trade day and direction up to this tick, by those trades' stored H-16 figures "
                                                          "(the line's last read of each start tick's own nanosecond, which can hold trades at later tape positions of that nanosecond)"
                                                          + ("; the program's own word as H-16 stored it" if kind == "program" else "; the start's own figure is speed_figure_at_start_tick")),
        SPEED_STRICT: (start, "the same placement made strictly at the tick: the figure at the line's last read at or before each start tick, the start's own and the earlier program trades'"),
        "speed_word_among_own_kind_so_far": (start, "few | middle | many: speed_figure_at_start_tick placed among this kind's own starts of the trade day and direction so far"),
        "cell_st01_speed_among_program_so_far": (program_when, "ST-01's cell: N-03's two and the speed word placed among the program's trades so far (speed_word_among_program_so_far)"),
        ST01_STRICT: (start, "ST-01's cell with the speed word made strictly at the tick (" + SPEED_STRICT + ")"),
        "cell_st01_speed_among_own_kind_so_far": (start, "ST-01's cell with the speed word placed among this kind's own starts so far"),
        "exit_state_stood_at_origin": (origin, "the exit state (line against, dipole with) already held at the origin"),
        "hold_state_stood_at_origin": (origin, "the hold state (line with, dipole against) held at the origin"),
        "hold_state_began_position_on_tape": (later, "where it did not hold at the origin, the tick at which it began"),
        "hump_under_way_at_origin": (origin, "the hump of the 20-second line under way at the origin"), "hump_end_side": (origin, "that hump's side, with or against the trade"),
    }
    for where, when in (("start_tick", start), ("origin", origin)):
        note = "as the start tick's row holds it: on a trade row this stands BEFORE the start trade's own effect" if where == "start_tick" else "at the end of the start's own event"
        for c in ("best_bid", "best_ask", "gap_in_price_steps"):
            own[f"{c}_at_{where}"] = (when, f"{c} {note}")
    for s in cases.SIDES:
        own[f"{s}_change_start_tick_to_origin"] = (origin, f"the best {s}'s change from the start tick to the origin, in price steps, plus = with the trade")
    for e in ENDS + (PROGRAM_END,):
        own[f"{e}_status"] = (later, "after the origin | at the origin | before the origin | no such end on the trade day; results are filled only for `after the origin`")
        own[f"{e}_position_on_tape"] = (later, "the end's tick")
        for m in MEASURES:
            own[f"{e}_{m}"] = (later, f"{m.replace('_', ' ')} from the origin to the end: a result, never a rule (tape trades count both end ticks)")
        for s in cases.SIDES:
            own[f"{e}_{s}_change"] = (later, f"the best {s}'s change from the origin to the end, price steps, plus = with the trade")
            own[f"{e}_{s}_furthest_with"] = (later, f"the furthest the best {s} went with the trade on the way, both ends in")
            own[f"{e}_{s}_furthest_against"] = (later, f"the furthest the best {s} went against the trade on the way, both ends in")
        own[f"{e}_both_change"] = (later, "the bid's change plus the ask's change")
        own[f"{e}_in_settlement_window"] = (later, "the end's tick stands in the settlement window")
    for e in MOVE_END.values():
        own[f"{e}_move_number"] = (origin, "the move of this kind under way at the origin (first step at or before it, end after it); for a start that is a step of a move of this kind, that move")
        own[f"{e}_direction"] = (origin, "that move's direction, with or against the trade, or none under way")
    return [dict(file=f"ends-starts-{kind}-<trade day>.parquet", column=c, what=own[c][1], known=own[c][0]) for c in names]


# ====================================================================================================================== THE TABLES
def not_overlapped(k, end, nothing, group):
    """Of the starts in `group` (in tape order), those left when a start is not counted while the last counted one before it is still open to this end. An end that never comes on the trade day
    stays open to the day's end; a start with no hump or move under way (`nothing`) has nothing to be open to and holds nothing open."""
    keep = np.zeros(len(k), bool)
    open_to = -1
    for i, ki, ji, none in zip(group.tolist(), k[group].tolist(), end[group].tolist(), nothing[group].tolist()):
        if ki >= open_to:
            keep[i] = True
            open_to = ji if ji >= 0 else ki if none else 2**62
    return keep


def thirds_of(values):
    """0 | 1 | 2 (shortest, middle, longest) for each value by place, ties in the order given: research_combine.third_of's rule."""
    n = len(values)
    out = np.ones(n, np.int8)
    order = np.argsort(values, kind="stable")
    out[order[:n // 3]] = 0
    out[order[n - n // 3:]] = 2
    return out


def table_rows(D, kind, R, names, head=None):
    """(counts rows, how-long rows) of one set of starts of one trade day, outside the settlement window."""
    counts, long = [], []
    order = np.argsort(R["k"], kind="stable")
    for d in ("up", "down"):
        mine = order[R["direction"][order] == d]
        group = mine[~R["inside"][mine]]
        for name in names:
            status, change, known, took = figures(D, R, name)
            keep = not_overlapped(R["k"], R["end"][name], R["nothing"][name], group)
            kept = group[keep[group]]
            base = dict(start_kind=kind, **(head or {}), trade_day=D.day, direction=d, end=name)
            codes = {q: outcome_codes(status, change[q], known[q]) for q in QUOTES}
            for q in QUOTES:
                row = dict(base, quote=q, starts=len(mine), inside_settlement_window=len(mine) - len(group), starts_outside_window=len(group))
                for pre, idx in (("", group), ("overlap_out_", kept)):
                    if pre:
                        row["overlap_out_starts"] = len(idx)
                    c = np.bincount(codes[q][idx], minlength=len(OUTCOMES))
                    row.update({pre + w: int(c[i]) for i, w in enumerate(OUTCOMES)})
                    sized = idx[codes[q][idx] <= 2]
                    far = collections.Counter(cases.size_bucket(v) for v in change[q][sized].tolist())
                    row.update({f"{pre}far_{w}": far[i] for i, w in enumerate(cases.SIZES)})
                counts.append(row)
            ended = group[status[group] == AFTER]
            for m in MEASURES:
                third = thirds_of(took[m][ended])
                for t, word in enumerate(rcm.THIRDS):
                    idx = ended[third == t]
                    row = dict(base, measure=m, third=word)
                    for pre, sel in (("", idx), ("overlap_out_", idx[keep[idx]])):
                        row[pre + "starts"] = len(sel)
                        row[pre + "smallest"] = took[m][sel].min().item() if len(sel) else ""
                        row[pre + "largest"] = took[m][sel].max().item() if len(sel) else ""
                        for q in QUOTES:
                            c = np.bincount(codes[q][sel], minlength=len(OUTCOMES))
                            row.update({f"{pre}{q}_{OUTCOMES[x]}": int(c[x]) for x in (0, 1, 2, 5)})
                    long.append(row)
    return counts, long


# ====================================================================================================================== THE GUARD: THE STARTS MOVED ALONG THE TAPE
def like_codes(D):
    """(like ticks, like ticks with the same gap): the row's action and side with the sign of each best price's step at the tick; the second adds the gap between bid and ask in price steps."""
    def step_of(p):
        out = np.zeros(len(p), np.int64)
        ok = (p[1:] != NO_PRICE) & (p[:-1] != NO_PRICE)
        out[1:][ok] = np.sign(p[1:][ok] - p[:-1][ok])
        return out
    bid, ask = D.price["bid"], D.price["ask"]
    like = D.act * 100 + (step_of(bid) + 1) * 10 + step_of(ask) + 1
    both = (bid != NO_PRICE) & (ask != NO_PRICE)
    gap = np.where(both, (np.where(both, ask, 0) - np.where(both, bid, 0)) // D.step, -10**6)
    _u, with_gap = np.unique(np.stack([like, gap]), axis=1, return_inverse=True)
    return like, with_gap.reshape(-1)


def moved_like(code, k, share):
    """Each tick of `k` moved `share` of the way along the ticks that carry its own code."""
    out = np.empty(len(k), np.int64)
    for c in np.unique(code[k]):
        pool = np.nonzero(code == c)[0]
        mine = code[k] == c
        out[mine] = pool[(np.searchsorted(pool, k[mine]) + int(len(pool) * share[0] / share[1])) % len(pool)]
    return out


def moved_sets(D, kind, k, direction, codes):
    """{set name: (start ticks, directions)}: the real starts and each guard's ticks."""
    n = len(D.pos)
    out = {"real": (k, direction)}
    for a, b in SHARES:
        out[f"any ticks moved along by {a} of {b}"] = ((k + int(n * a / b)) % n, direction)
        out[f"like ticks moved along by {a} of {b}"] = (moved_like(codes[0], k, (a, b)), direction)
        out[f"like ticks with the same gap moved along by {a} of {b}"] = (moved_like(codes[1], k, (a, b)), direction)
    if kind == "program":
        tr = pq.read_table(Path(D.rows_root) / D.day / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{D.day}.parquet", columns=["position_on_tape", "side"]).to_pylist()
        starts = set(k.tolist())
        ticks, ways = [], []
        for way, side in (("up", "sell"), ("down", "buy")):                  # the program's buy starts stand on sell trades, its sell starts on buy trades
            found = [D.tick_of(r["position_on_tape"]) for r in tr if r["side"] == side and r["position_on_tape"] <= D.pos[-1] and r["position_on_tape"] >= D.pos[0]]
            found = [t for t in found if t not in starts]
            ticks += found
            ways += [way] * len(found)
        out["every other trade of the same side"] = (np.array(ticks, np.int64), np.array(ways, object))
    return out


# ====================================================================================================================== WHAT A START IS AT ITS TICK (CL14, CL17, CL04, CL07, a trade leg's second step)
AT_TICK = ("rule-CL14", "rule-CL17", "rule-CL04", "rule-CL07", "leg-second-step")
SPLIT = ("rule-CL14", "rule-CL17")
BESIDE = AT_TICK + ("program", "hump-on-trade", "hump-no-trade") + tuple(k for k in MOVE_KINDS_OF_START if k not in AT_TICK)
WITH_WORDS = ("alone", "with the other, same direction", "with the other, opposite direction only")


def last_steps(price):
    """For every tick: the last tick at or before it at which this best price changed (-1: none yet on the trade day) and the sign of that change. An empty quote is no step."""
    held = np.nonzero(price != NO_PRICE)[0]
    moved = held[1:][price[held[1:]] != price[held[:-1]]]
    sign = np.sign(price[moved] - price[held[:-1]][price[held[1:]] != price[held[:-1]]])
    j = np.searchsorted(moved, np.arange(len(price)), "right") - 1
    return np.where(j < 0, -1, moved[np.maximum(j, 0)] if len(moved) else -1), np.where(j < 0, 0, sign[np.maximum(j, 0)] if len(moved) else 0)


def places_of(D, starts):
    """({tick: directions}, {exchange event: directions}) of one kind's starts."""
    tick, event = collections.defaultdict(set), collections.defaultdict(set)
    for q in starts:
        k = D.tick_of(q["position"])
        tick[k].add(q["direction"])
        event[int(D.event[k])].add(q["direction"])
    return tick, event


def beside_word(found, direction):
    if not found:
        return "no"
    return "both directions" if len(found) == 2 else "same direction" if direction in found else "other direction"


def at_tick_lines(D, kind, starts, places, steps):
    """One line a start: what it is at its tick."""
    k = np.array([D.tick_of(q["position"]) for q in starts], np.int64)
    n = len(starts)
    direction = [q["direction"] for q in starts]
    me = [1 if d == "up" else -1 for d in direction]
    bid, ask = D.price["bid"], D.price["ask"]
    action, side = [D.act_words[int(a)][0] for a in D.act[k]], [D.act_words[int(a)][1] for a in D.act[k]]
    cols = dict(trade_day=[D.day] * n, start_kind=[kind] * n, direction=direction, side=["buy" if m > 0 else "sell" for m in me], start_position_on_tape=[int(x) for x in D.pos[k]],
                start_tick_in_settlement_window=["yes" if x else "no" for x in D.settle[k]], start_row_action=action, start_row_side=side,
                best_bid_at_start_tick=[price_or_empty(x) for x in bid[k]], best_ask_at_start_tick=[price_or_empty(x) for x in ask[k]],
                best_bid_size_at_start_tick=[price_or_empty(x) for x in D.size["bid"][k]], best_ask_size_at_start_tick=[price_or_empty(x) for x in D.size["ask"][k]],
                size_at_start_tick=[cases.size_word("buy" if m > 0 else "sell", int(D.size["bid"][t]), int(D.size["ask"][t])) for t, m in zip(k, me)],
                gap_in_price_steps_at_start_tick=["" if NO_PRICE in (b, a) else int((a - b) // D.step) for b, a in zip(bid[k], ask[k])])
    hit = []
    for t, act in zip(k.tolist(), action):
        pr, b, a = int(D.row_price[t]), int(bid[t]), int(ask[t])
        hit.append("no trade on the row" if act != "T" else "ask" if a != NO_PRICE and pr != NO_PRICE and pr >= a else "bid" if b != NO_PRICE and pr != NO_PRICE and pr <= b else "neither")
    cols["quote_hit_by_the_rows_trade"] = hit
    since = {}
    for q in cases.SIDES:
        at_step, sign = steps[q]
        rows = []
        for t, m in zip(k.tolist(), me):
            j = int(at_step[t])
            rows.append(("", "", "", "no step yet on the trade day") if j < 0 else
                        (t - j, int(np.searchsorted(D.tape, D.pos[t], "right") - np.searchsorted(D.tape, D.pos[j], "right")), float(D.at[t] - D.at[j]) / 1e9,
                         "with the trade" if sign[t] * m > 0 else "against the trade"))
        since[q] = rows
    for who in ("bid", "ask", "hit_quote", "other_quote"):
        if who in cases.SIDES:
            rows = since[who]
        else:
            rows = [since[h if who == "hit_quote" else "bid" if h == "ask" else "ask"][i] if h in cases.SIDES else ("", "", "", "") for i, h in enumerate(hit)]
        for x, word in enumerate(("ticks_since_last_step", "tape_trades_since_last_step", "seconds_since_last_step", "way_of_last_step")):
            cols[f"{who}_{word}"] = [r[x] for r in rows]
    for other in BESIDE:
        if other == kind:
            continue
        tick, event = places[other]
        cols[f"also_{other}_same_tick"] = [beside_word(tick.get(int(t)), d) for t, d in zip(k, direction)]
        cols[f"also_{other}_same_event"] = [beside_word(event.get(int(D.event[t])), d) for t, d in zip(k, direction)]
    return cols


def at_tick_columns(kind, names):
    start, origin = "at the start tick", "at the end of the start's own event"
    what = {
        "trade_day": "the trade day", "start_kind": "the kind of start", "direction": "the plan's direction", "side": "the plan's own side: buy for up, sell for down",
        "start_position_on_tape": "the start tick", "start_tick_in_settlement_window": "the row's own in_settlement_window", "start_row_action": "the start tick's row: action",
        "start_row_side": "the start tick's row: side", "best_bid_at_start_tick": "as the row holds it: on a trade row before the trade's own effect", "best_ask_at_start_tick": "the same",
        "best_bid_size_at_start_tick": "size at the best bid on the row", "best_ask_size_at_start_tick": "size at the best ask on the row", "size_at_start_tick": "the larger size at the best quote against the plan's side",
        "gap_in_price_steps_at_start_tick": "best ask less best bid, price steps",
        "quote_hit_by_the_rows_trade": "a trade row: ask where the trade's price is at or above the best ask, bid where at or below the best bid, neither between; no trade on the row otherwise",
    }
    out = []
    for c in names:
        when, text = start, what.get(c)
        if c.startswith("also_"):
            when = origin if c.endswith("_same_event") else start
            text = "whether a start of that kind stands at the same " + ("exchange event" if c.endswith("_same_event") else "tick") + ": no | same direction | other direction | both directions"
        elif text is None:
            who = c.split("_ticks_since")[0].split("_tape_trades_since")[0].split("_seconds_since")[0].split("_way_of")[0]
            text = {"bid": "the best bid", "ask": "the best ask", "hit_quote": "the quote the row's trade hit (empty where there is none)", "other_quote": "the other quote than the one the row's trade hit (empty where there is none)"}[who]
            text += ": " + ("which way its last step at or before the start tick went, against the trade's direction" if c.endswith("way_of_last_step") else
                            "since its last step at or before the start tick (0 where it stepped on the tick itself): a reading, not a rule; tape trades are those after the step's tick up to the start tick")
        out.append(dict(file=f"ends-at-tick-{kind}-<trade day>.parquet", column=c, what=text, known=when))
    return out


def together_rows(kind, lines):
    """How many starts of a kind (outside the settlement window) stand with each other kind at the same tick and in the same event."""
    out = []
    n = len(lines["direction"])
    for d in ("up", "down"):
        mine = [i for i in range(n) if lines["direction"][i] == d]
        group = [i for i in mine if lines["start_tick_in_settlement_window"][i] == "no"]
        for other in BESIDE:
            if other == kind:
                continue
            row = dict(start_kind=kind, trade_day=lines["trade_day"][0], direction=d, other_kind=other, starts=len(mine), inside_settlement_window=len(mine) - len(group), starts_outside_window=len(group))
            for by in ("tick", "event"):
                c = collections.Counter(lines[f"also_{other}_same_{by}"][i] for i in group)
                row.update({f"same_{by}_{w.replace(' ', '_')}": c[w] for w in ("same direction", "both directions", "other direction", "no")})
            out.append(row)
    return out


def subset(R, mask):
    """The read ends of some of the starts."""
    return {key: ({name: v[mask] for name, v in value.items()} if isinstance(value, dict) else value[mask]) for key, value in R.items()}


def split_tables(D, kind, R, lines):
    """Point 2's tables of CL14 or CL17, split by whether the other of the two stands at the same tick (or in the same event): alone | with it the same way | with it the other way only.
    Overlap is taken out within each group."""
    other = SPLIT[1 - SPLIT.index(kind)]
    counts, long = [], []
    for by in ("tick", "event"):
        words = np.array([WITH_WORDS[0] if w == "no" else WITH_WORDS[2] if w == "other direction" else WITH_WORDS[1] for w in lines[f"also_{other}_same_{by}"]], object)
        for group in WITH_WORDS:
            got = table_rows(D, kind, subset(R, words == group), ENDS, dict(split_by=f"the same {by}", group=group))
            counts += got[0]
            long += got[1]
    return counts, long


# ====================================================================================================================== THE CELLS ON EVERY START, A LEAN FOUND ON ONE TRADE DAY TRIED ON THE OTHERS
BASES = (("every start", None), ("the larger size at the best quote at the start tick", "size_at_start_tick"), ("the larger size at the best quote at the origin", "size_at_origin"),
         ("N-03's cell", "cell_n03"), ("ST-01's cell, tape speed placed among the program's trades so far by their stored H-16 figures", "cell_st01_speed_among_program_so_far"),
         ("ST-01's cell, tape speed placed among the program's trades so far strictly at the tick (program starts only)", ST01_STRICT),
         ("ST-01's cell, tape speed placed among this kind's own starts so far", "cell_st01_speed_among_own_kind_so_far"), ("ST-03's cell", "cell_st03"))
QUANTITIES = QUOTES + MEASURES                                     # a lean in price (with | against, a quote) or in how long (shortest | longest, a measure)
N_OUT = len(OUTCOMES)
# the columns of one cell's numbers: starts, inside the window; outcomes of each quote; overlap-out starts and their outcomes; thirds of each measure
C_STARTS, C_INSIDE, C_OUT, C_KEPT = 0, 1, 2, 2 + 3 * N_OUT
C_KOUT, C_THIRD = C_KEPT + 1, C_KEPT + 1 + 3 * N_OUT
N_FIELDS = C_THIRD + 3 * 3


def speed_strictly_among_program(D, k, direction):
    """The tape's speed word of each start (in tape order) placed among the program's trades of the trade day and direction so far, every figure the one at its own tick's last read."""
    figures = [D.speed_at(t) for t in D.program_tick]
    order = sorted(range(len(D.program)), key=lambda i: D.program_tick[i])
    so_far, at, out = {"up": [], "down": []}, 0, []
    for t, d in zip(k.tolist(), direction.tolist()):
        while at < len(order) and D.program_tick[order[at]] <= t:
            i = order[at]
            if figures[i] is not None:
                bisect.insort(so_far["up" if D.program[i]["side"] == "buy" else "down"], figures[i])
            at += 1
        v = D.speed_at(t)
        out.append("no reading" if v is None else rcm.SPEED_WORDS[rcm.THIRDS.index(rcm.third_of(bisect.bisect_right(so_far[d], v) + 1, len(so_far[d]) + 1))])
    return out


def cell_numbers(D, kind, starts, k, direction, real):
    """{(direction, end, base): (cell names, numbers)} of one set of starts of one trade day."""
    order = np.argsort(k, kind="stable")
    k, direction = k[order], direction[order]
    names = ends_of(kind) if real else ENDS
    mine_starts = [starts[i] for i in order.tolist()] if real else [None] * len(k)
    R = read_ends(D, kind, k, direction, mine_starts if real else None)
    found = readings(D, kind if real else "moved along", R, mine_starts)
    if kind == "program":
        if not real:                                                        # for the real starts readings made the column (each program start's own so far)
            found[ST01_STRICT] = [f"{c} & {w}" for c, w in zip(found["cell_n03"], speed_strictly_among_program(D, k, direction))]
    labels = {}
    for base, column in BASES:
        if column is not None and column not in found:
            continue
        values = np.array(["every start"] * len(k) if column is None else found[column], dtype=str)
        labels[base] = np.unique(values, return_inverse=True)
    out = {}
    for d in ("up", "down"):
        of_d = direction == d
        group = np.nonzero(of_d & ~R["inside"])[0]
        for name in names:
            status, change, known, took = figures(D, R, name)
            codes = [outcome_codes(status, change[q], known[q])[group] for q in QUOTES]
            kept = not_overlapped(R["k"], R["end"][name], R["nothing"][name], group)[group]
            ended = status[group] == AFTER
            third = []
            for m in MEASURES:
                t = np.full(len(group), -1, np.int64)
                t[ended] = thirds_of(took[m][group][ended])
                third.append(t)
            for base, (cells, ids) in labels.items():
                n = len(cells)
                got = np.zeros((n, N_FIELDS), np.int64)
                got[:, C_STARTS] = np.bincount(ids[of_d], minlength=n)
                got[:, C_INSIDE] = np.bincount(ids[of_d & R["inside"]], minlength=n)
                g = ids[group]
                got[:, C_KEPT] = np.bincount(g[kept], minlength=n)
                for x, c in enumerate(codes):
                    got[:, C_OUT + x * N_OUT:C_OUT + (x + 1) * N_OUT] = np.bincount(g * N_OUT + c, minlength=n * N_OUT).reshape(n, N_OUT)
                    got[:, C_KOUT + x * N_OUT:C_KOUT + (x + 1) * N_OUT] = np.bincount(g[kept] * N_OUT + c[kept], minlength=n * N_OUT).reshape(n, N_OUT)
                for x, t in enumerate(third):
                    got[:, C_THIRD + x * 3:C_THIRD + (x + 1) * 3] = np.bincount(g[t >= 0] * 3 + t[t >= 0], minlength=n * 3).reshape(n, 3)
                have = got[:, C_STARTS] > 0
                out[d, name, base] = (cells[have], got[have].astype(np.int32))
    return out


class Columns:
    """A table gathered as blocks of columns."""

    def __init__(self):
        self.blocks = collections.defaultdict(list)

    def add(self, n, **cols):
        for name, v in cols.items():
            self.blocks[name].append(v if isinstance(v, np.ndarray) else np.full(n, v, object if isinstance(v, str) else np.int64))

    def table(self):
        return pa.table({name: pa.array(np.concatenate(v)) if v[0].dtype != object else pa.array(np.concatenate(v).tolist()) for name, v in self.blocks.items()})


def three_of(got, quantity):
    """(first, middle, second) of each cell for a quantity: with | no change | against for a quote; shortest | middle | longest for a measure."""
    x = QUANTITIES.index(quantity)
    at = C_OUT + x * N_OUT if x < 3 else C_THIRD + (x - 3) * 3
    return got[:, at], got[:, at + 1], got[:, at + 2]


def words_for(quantity):
    return ("with", "against") if quantity in QUOTES else (rcm.THIRDS[0], rcm.THIRDS[2])


def cell_tables(kind, counted):
    """(counts, pairs, would-take) of one kind: `counted` is {set: {day: cell_numbers}}."""
    counts, pairs, take = Columns(), Columns(), Columns()
    for set_name, by_day in counted.items():
        keys = sorted({key for day in by_day for key in by_day[day]}, key=str)
        for d, end, base in keys:
            head = dict(start_kind=kind, set=set_name, direction=d, end=end, base=base)
            names = np.array(sorted({c for day in DAYS for c in by_day[day][d, end, base][0].tolist()}), dtype=str)
            got = {}
            for day in DAYS:
                cells, numbers = by_day[day][d, end, base]
                got[day] = np.zeros((len(names), N_FIELDS), np.int64)
                got[day][np.searchsorted(names, cells)] = numbers
            for day in DAYS:
                have = got[day][:, C_STARTS] > 0
                g, n = got[day][have], int(have.sum())
                cols = dict(trade_day=day, cell=names[have].astype(object), starts=g[:, C_STARTS], inside_settlement_window=g[:, C_INSIDE], starts_outside_window=g[:, C_STARTS] - g[:, C_INSIDE])
                for x, q in enumerate(QUOTES):
                    cols.update({f"{q}_{w}": g[:, C_OUT + x * N_OUT + y] for y, w in enumerate(OUTCOMES)})
                cols["overlap_out_starts"] = g[:, C_KEPT]
                for x, q in enumerate(QUOTES):
                    cols.update({f"overlap_out_{q}_{w}": g[:, C_KOUT + x * N_OUT + y] for y, w in enumerate(OUTCOMES)})
                for x, m in enumerate(MEASURES):
                    cols.update({f"{m}_{w}_third": g[:, C_THIRD + x * 3 + y] for y, w in enumerate(rcm.THIRDS)})
                counts.add(n, **head, **cols)
            outside = {day: got[day][:, C_STARTS] - got[day][:, C_INSIDE] for day in DAYS}
            for quantity in QUANTITIES:
                first, second = words_for(quantity)
                three = {day: three_of(got[day], quantity) for day in DAYS}
                lean = {day: np.where(three[day][0] > three[day][2], 1, np.where(three[day][2] > three[day][0], -1, 0)) for day in DAYS}
                word = np.array([second, "none", first], object)
                for a, b in cases.lay.PAIRS:
                    have = (got[a][:, C_STARTS] > 0) | (got[b][:, C_STARTS] > 0)
                    n = int(have.sum())
                    la, (af, am, al), (bf, bm, bl) = lean[a][have], (v[have] for v in three[a]), (v[have] for v in three[b])
                    pairs.add(n, **head, found_on=a, taken_on=b, lean_known_in_time="yes" if a < b else "no", quantity=quantity, cell=names[have].astype(object), lean_on_a=word[la + 1],
                              a_starts_outside_window=outside[a][have], a_first=af, a_middle=am, a_second=al, b_starts_outside_window=outside[b][have], b_first=bf, b_middle=bm, b_second=bl,
                              b_no_result=outside[b][have] - bf - bm - bl, b_with_the_lean=np.where(la > 0, bf, np.where(la < 0, bl, 0)), b_against_the_lean=np.where(la > 0, bl, np.where(la < 0, bf, 0)))
                for b in DAYS:
                    others = [x for x in DAYS if x != b]
                    both = np.where((lean[others[0]] == lean[others[1]]), lean[others[0]], 0)
                    bf, bm, bl = three[b]
                    placed = outside[b]
                    for floor_name, floor in zip(cases.FLOORS, (1, cases.PLAN_FLOOR)):
                        taken = (both != 0) & (outside[others[0]] >= floor) & (outside[others[1]] >= floor)
                        up, down = taken & (both > 0), taken & (both < 0)
                        with_ = int(bf[up].sum() + bl[down].sum())
                        against = int(bl[up].sum() + bf[down].sum())
                        middle = int(bm[taken].sum())
                        took = int(placed[taken].sum())
                        take.add(1, **head, taken_on=b, lean_found_on=" and ".join(others), lean_known_in_time="yes" if all(x < b for x in others) else "no", quantity=quantity, floor=floor_name,
                                 cells_taken=int(taken.sum()), starts_taken=took, with_the_lean=with_, middle=middle, against_the_lean=against, taken_with_no_result=took - with_ - middle - against,
                                 taken_in_cells_leaning_first=int(placed[up].sum()), taken_in_cells_leaning_second=int(placed[down].sum()), starts_skipped=int(placed.sum()) - took,
                                 all_starts_outside_window=int(placed.sum()), all_first=int(bf.sum()), all_middle=int(bm.sum()), all_second=int(bl.sum()))
    return counts.table(), pairs.table(), take.table()


def run_cells(days, rows_root, t1, out, wanted):
    """One trade day in memory at a time; only the cells' numbers of the days are held for the pairs."""
    checks.need(days == DAYS, "the cells are counted on the three research trade days together (the pairs)")
    family = tuple(dict.fromkeys("rule" if w.startswith("rule-") else w for w in wanted))
    counted = {}
    for day in days:
        D = load(rows_root, day, t1)
        codes = like_codes(D)
        for kind, starts in kinds_of(D, t1, family).items():
            if kind.startswith("rule-") and "rule" not in wanted and kind not in wanted:
                continue
            k = np.array([D.tick_of(q["position"]) for q in starts], np.int64)
            direction = np.array([q["direction"] for q in starts], object)
            for set_name, (moved, ways) in moved_sets(D, kind, k, direction, codes).items():
                counted.setdefault(kind, {}).setdefault(set_name, {})[day] = cell_numbers(D, kind, starts, moved, ways, set_name == "real")
            print("cells:", day, kind, "counted", flush=True)
        del D
    made = {}
    for kind in list(counted):
        for what, table in zip(("counts", "pairs", "would-take"), cell_tables(kind, counted.pop(kind))):
            pq.write_table(table, out / f"ends-cells-{what}-{kind}.parquet", compression="zstd")
            made[f"ends-cells-{what}-{kind}.parquet"] = table.num_rows
            if kind in AT_TICK + ("program",):
                csv.write_csv(table, out / f"ends-cells-{what}-{kind}.csv")
        print("cells:", kind, "written", flush=True)
    (out / "ends-cells-READ-FIRST.txt").write_text(READ_FIRST.format(part="cells") + READ_FIRST_PART["cells"])
    return made


# ====================================================================================================================== THE PARTS
def load(rows_root, day, t1):
    D = Day(rows_root, day, t1)
    D.state_sets = {d: {"exit": set(D.state[d]["exit"].tolist())} for d in ("up", "down")}
    return D


TEXT_NAMES = ("trade_day", "start_kind", "move_kind", "rule", "rule_said", "hump_had_ended_before_the_start_tick", "direction", "side", "start_row_action", "start_row_side", "size_at_start_tick", "size_at_origin",
              "line_20s_at_start_tick", "dipole_60s_at_start_tick", "quote_hit_by_the_rows_trade", "hump_end_side", "start_tick_in_settlement_window")
TEXT_ENDINGS = ("_status", "_in_settlement_window", "_stood_at_origin", "_direction", "_way_of_last_step", "_same_tick", "_same_event")


def type_of(column):
    """The type of a column of the one-line-a-start files, by its name: the same in every file, with or without a value in it."""
    if column in TEXT_NAMES or column.endswith(TEXT_ENDINGS) or column.startswith(("cell_", "speed_word_")):
        return pa.string()
    if column.endswith(("_seconds", "seconds_since_last_step")) or column == "microseconds_start_to_origin":
        return pa.float64()
    return pa.int64()


def write_parquet(path, cols):
    pq.write_table(pa.table({c: pa.array([None if x == "" else x for x in v], type=type_of(c)) for c, v in cols.items()}), path, compression="zstd")


READ_FIRST = """READ FIRST (research_ends, {part}). PROVISIONAL AND GROSS. Counts and one line a start; each trade day its own; nothing pooled, averaged or ranked; no rule, option, order, fill, spread,
fee or slippage; NOTHING HERE IS A RULE. Trade day 2023-10-18 is refused.
THE ORIGIN. Every price result is counted from the ORIGIN: the last row of the exchange event the start tick stands in (known at the end of the start's own event). WITH THE TRADE: the quote moved
up for an up start and down for a down start; AGAINST THE TRADE: the other way; NO CHANGE: the same price at the end as at the origin. Changes are in price steps.
THE ENDS, each its own, none combined, none picked: exit_state (the first tick after the origin at which the 20-second line is against the trade and the 60-second dipole with it: X-04);
exit_state_begins (the first tick after the origin at which that state begins); hold_state_end (the first tick at or after the origin at which the line is with and the dipole against, then the first
tick after it at which that no longer holds); hump_end (the end of the hump of the 20-second line under way at the origin, as the humps file stores it: the trade's own tick, or for an end between
ticks the last tick at or before it, known at the next tick); leg_end, bid_run_end, ask_run_end (the end of the stored move of that kind under way at the origin: first step at or before it, end
after it; for a start that is a step of a move, that move's own end is the end of its kind); program_end (the stored program's own, program starts only). An end at or before the origin is said as
such and has no result. No fixed count of ticks, tape trades or seconds is used anywhere; how long is a result, known only afterwards.
THE KINDS, never mixed: program; bid-run, ask-run and leg, each first-step and second-step; rule-<name> (each rule its own; a buy+sell fire is one line each way); hump-on-trade (the trade on which a
hump began); hump-no-trade (a hump that began at a moment with no tick: its start tick is the FIRST TICK at or after that moment, the first at which it can be read; many of them had already ended by
then and say so). The hump-no-trade starts were left out of the older tables (research_cases.hump_starts takes only humps that began on a trade, and a hump with no trade has no began_position).
"""

READ_FIRST_PART = {
    "starts": """FILES. ends-starts-<kind>-<trade day>.parquet: one line a start (those inside the settlement window stay, marked). ends-starts-columns-<kind>.csv: every column, what it is, when known.
THE PROGRAM'S TAPE SPEED, BOTH READINGS (the three program files were made again for this): speed_word_among_program_so_far and its cell are as H-16 stored them, known at the end of the start tick's
nanosecond and NOT at the tick (for 26 | 28 | 33 program trades of 2023-10-02 | 03 | 17 the figure holds trades at later tape positions of that nanosecond); the columns ending _at_the_tick beside them
are made strictly at the tick. In the other kinds' files the among-program columns place the start among the program trades' stored figures and are labelled known at the end of the nanosecond.
""",
    "tables": """FILES. ends-tables-counts-<kind>.csv: a line a trade day, direction, end and quote (bid, ask, both = the two changes added): with | no change | against, no such end, end at or before the origin,
no quote, the same by size of the change (far_...), and every count again with overlap taken out (overlap_out_: a start is not counted while the last counted start before it, same kind and
direction, is still open to that same end; an end that never comes on the trade day stays open to the day's end; a start with no hump or move under way holds nothing open). Made on the starts OUTSIDE the settlement window; inside_settlement_window says how many stood
inside. ends-tables-how-long-<kind>.csv: the starts with an end after the origin in thirds by place (ticks, tape trades, seconds: each its own thirds, among that kind's starts of the trade day
and direction; known only afterwards), each third's smallest and largest and its counts in price.
TWO READINGS OF E1 FOR THE PROGRAM'S STARTS. These tables hold the first: the first tick AFTER THE ORIGIN at which the exit state holds. The second, held in no table, is the first tick after the START
tick at which it holds, the change counted from the origin, a start whose such tick falls before the origin left out; e1-two-readings.csv (beside this folder) lists the starts where the two name a
different tick.
WHAT no_such_end HOLDS. In these tables no_such_end holds both the starts with no hump or move under way and those whose end never comes on the trade day (the one-line-a-start files tell them apart:
hump_end_side and the _direction columns say where nothing is under way). For hump-no-trade the hump under way at the origin is the start's OWN hump in only 1415 | 1424 | 1278 lines of 2023-10-02 | 03
| 17, ANOTHER hump's in 393 | 407 | 339, and there is none in 325 | 332 | 294: its hump_end lines are not all the end of the hump that began.
""",
    "guard": """FILES. ends-guard-counts-<kind>.csv and ends-guard-how-long-<kind>.csv: the tables of the tables part with a column `set`: real, and the starts moved along the trade day by 1, 2 and 3 of 4:
any ticks (the same number of ticks along); like ticks (the same action and side with the same sign of the step of each best price at the tick); like ticks with the same gap (those, and the same
gap between bid and ask in price steps); for the program also every other trade of the same side (sell trades for up, buy trades for down, its own start ticks left out). A moved tick is read as a
real start is, its origin the end of its own event. A moved tick is not a step of any move, so its move ends are those of the moves under way at its origin: for a move kind's OWN end the real line
is the move's own (with the trade by construction) and the guard's is whatever is under way, so the two are not like for like there. The program's end has no guard. guard_ticks_on_the_real_tick:
moved ticks that came out on the very tick of their real start (a code with few ticks).
WHAT no_such_end HOLDS. In these tables no_such_end holds both the starts with no hump or move under way and those whose end never comes on the trade day (the one-line-a-start files tell them apart:
hump_end_side and the _direction columns say where nothing is under way). For hump-no-trade the hump under way at the origin is the start's OWN hump in only 1415 | 1424 | 1278 lines of 2023-10-02 | 03
| 17, ANOTHER hump's in 393 | 407 | 339, and there is none in 325 | 332 | 294: its hump_end lines are not all the end of the hump that began.
""",
    "at-tick": """FILES. ends-at-tick-<kind>-<trade day>.parquet: one line a start of rule-CL14, rule-CL17, rule-CL04, rule-CL07 and leg-second-step, with what it is at its tick. ends-at-tick-columns-<kind>.csv: every
column, what it is, when known (a same-event column is known only at the end of the start's own event). ends-at-tick-together.csv: of each kind's starts OUTSIDE the settlement window, how many also
stand with a start of each other kind at the same tick and in the same exchange event. ends-at-tick-split-counts-<kind>.csv and -how-long-: the tables of the tables part for CL14 and CL17, split by
whether the other of the two stands at the same tick / in the same event (alone | with it the same way | with it the other way only); overlap is taken out within each group.
THE QUOTE HIT. Only a trade row hits a quote; a start whose row is no trade has no hit quote and its hit_quote_ and other_quote_ columns are empty. The bid_ and ask_ columns stand for every start.
""",
    "cells": """FILES, one set of three a kind: ends-cells-counts-<kind>, -pairs-<kind>, -would-take-<kind> (.parquet; for program, rule-CL14, rule-CL17, rule-CL04, rule-CL07 and leg-second-step also .csv, the same rows).
counts: a line a trade day, set, direction, end, base and cell. starts, inside_settlement_window, starts_outside_window; for bid, ask and both: with | no change | against, no such end, end at or before the origin,
no quote (the starts OUTSIDE the window); the same with overlap taken out (made among all the kind's starts of the direction as in the tables, then counted by cell); and for ticks, tape trades and
seconds how many of the cell's starts stand in the shortest, middle and longest third of the tables' thirds (among the set's starts of the trade day and direction with an end after the origin).
pairs: the six pairs of trade days: a cell's lean on a (found_on) and b's (taken_on) counts. quantity bid | ask | both: the lean is the side with more starts, with or against (no change apart; a tie is
none); quantity ticks | tape_trades | seconds: shortest or longest (the middle third apart). b_with_the_lean | b_middle | b_against_the_lean are of b's starts in the cell; b_no_result: no such end, at or
before the origin, or no quote (for a length, no end after the origin).
would-take: trade day b's starts in the cells whose lean is the SAME on BOTH other trade days, with two floors: every cell; at least 15 starts (outside the window) in the cell on each of the two other
trade days. The 15 is a count of starts, a choice of ours and not a finding. Overlap is not taken out in pairs and would-take.
set: real, and the guard's moved-along starts of the guard part (the same cells worked out at the moved tick; a moved tick's speed is placed among the program's stored figures, or for the strict base the
program's figures made at the tick, and among its own set). The program's end has no guard.
A LEAN IS KNOWN IN TIME ONLY FOR 2023-10-17 (would-take: both leans come from earlier trade days). For 2023-10-02 both leans come from later trade days and for 2023-10-03 one does.
""",
}


def run_at_tick(days, rows_root, t1, out):
    made, columns, together, counts, long = {}, {}, [], collections.defaultdict(list), collections.defaultdict(list)
    for day in days:
        D = load(rows_root, day, t1)
        kinds = kinds_of(D, t1)
        steps = {q: last_steps(D.price[q]) for q in cases.SIDES}
        places = {kind: places_of(D, kinds.get(kind, [])) for kind in BESIDE}
        for kind in AT_TICK:
            starts = kinds[kind]
            lines = at_tick_lines(D, kind, starts, places, steps)
            write_parquet(out / f"ends-at-tick-{kind}-{day}.parquet", lines)
            made[f"ends-at-tick-{kind}-{day}"] = len(starts)
            columns.setdefault(kind, list(lines))
            together += together_rows(kind, lines)
            if kind in SPLIT:
                R = read_ends(D, kind, [D.tick_of(q["position"]) for q in starts], [q["direction"] for q in starts], starts)
                got = split_tables(D, kind, R, lines)
                counts[kind] += got[0]
                long[kind] += got[1]
        del D
    for kind, names in columns.items():
        made[f"ends-at-tick-columns-{kind}.csv"] = cases._write(out / f"ends-at-tick-columns-{kind}.csv", at_tick_columns(kind, names))
    made["ends-at-tick-together.csv"] = cases._write(out / "ends-at-tick-together.csv", together)
    for kind in counts:
        made[f"ends-at-tick-split-counts-{kind}.csv"] = cases._write(out / f"ends-at-tick-split-counts-{kind}.csv", counts[kind])
        made[f"ends-at-tick-split-how-long-{kind}.csv"] = cases._write(out / f"ends-at-tick-split-how-long-{kind}.csv", long[kind])
    (out / "ends-at-tick-READ-FIRST.txt").write_text(READ_FIRST.format(part="at-tick") + READ_FIRST_PART["at-tick"])
    return made


def run(part, days, rows_root, t1, out, wanted=KINDS):
    days = tuple(refuse(d) for d in days)
    checks.need(set(days) <= set(DAYS), f"not a research trade day: {days}")
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    if part == "at-tick":
        return run_at_tick(days, rows_root, t1, out)
    if part == "cells":
        return run_cells(days, rows_root, t1, out, wanted)
    made, counts, long, columns, none_found = {}, collections.defaultdict(list), collections.defaultdict(list), {}, []
    for day in days:
        D = load(rows_root, day, t1)
        codes = like_codes(D) if part == "guard" else None
        for kind, starts in kinds_of(D, t1, wanted).items():
            if part == "starts":
                cols = lines_of(D, kind, starts)                             # a kind with no start still gets its file: the columns and no line
                write_parquet(out / f"ends-starts-{kind}-{day}.parquet", cols)
                columns.setdefault(kind, list(cols))
                if not starts:
                    none_found.append(f"NO START: {kind} has no start on {day}; its file holds the columns and no line.\n")
                made[f"ends-starts-{kind}-{day}"] = len(starts)
                continue
            k = np.array([D.tick_of(q["position"]) for q in starts], np.int64)
            direction = np.array([q["direction"] for q in starts], object)
            if part == "tables":
                got = table_rows(D, kind, read_ends(D, kind, k, direction, starts), ends_of(kind))
                counts[kind] += got[0]
                long[kind] += got[1]
                continue
            for name, (moved, ways) in moved_sets(D, kind, k, direction, codes).items():
                R = read_ends(D, kind, moved, ways, starts if name == "real" else None)
                got = table_rows(D, kind, R, ENDS, dict(set=name))
                same = {d: int((moved[ways == d] == k[direction == d]).sum()) if len(moved) == len(k) and name != "real" else "" for d in ("up", "down")}
                for row in got[0]:
                    row["guard_ticks_on_the_real_tick"] = same[row["direction"]]
                counts[kind] += got[0]
                long[kind] += got[1]
        del D
    for kind, names in columns.items():
        made[f"ends-starts-columns-{kind}.csv"] = cases._write(out / f"ends-starts-columns-{kind}.csv", column_rows(kind, names))
    for kind in counts:
        for what, rows in (("counts", counts[kind]), ("how-long", long[kind])):
            made[f"ends-{part}-{what}-{kind}.csv"] = cases._write(out / f"ends-{part}-{what}-{kind}.csv", rows)
    (out / f"ends-{part}-READ-FIRST.txt").write_text(READ_FIRST.format(part=part) + READ_FIRST_PART[part] + "".join(none_found))
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("days", nargs="*", default=list(DAYS))
    ap.add_argument("--part", choices=tuple(READ_FIRST_PART), required=True)
    ap.add_argument("--rows-root", default=ROWS_ROOT)
    ap.add_argument("--t1", default=T1)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kinds", default=",".join(KINDS), help="a named part: kinds of start (`rule` is all the rules)")
    a = ap.parse_args(argv)
    for name, n in run(a.part, tuple(a.days), a.rows_root, a.t1, a.out, tuple(a.kinds.split(","))).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
