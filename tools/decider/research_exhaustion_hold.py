"""THE EXHAUSTION LINE AS A HOLD PIECE AND AN EXIT PIECE (ticket 48, run 470 P12; Greg, 2026-11-30: "Can we use exhaustion for the hold pieces on those too?").

The 32 hold only two hold pieces (CX11, CX12). The pieces here are FOUND BY THE RESEARCH (all research pieces are valid pieces, Greg, 2026-11-30: they all get tested); each is the
JOINT STATE of the two lines relative to the trade at a tick of an open historic trade: the 20-second exhaustion line with, against or zero, and the 60-second dipole with, against or
zero (the stored `research_columns` values at the tick, said relative to the trade's side as research_combine's marks read them). Nine states. Where it comes from is written in the
pieces table (`research-exhaustion-pieces-table.csv`, the same fields as `research-pieces-of-the-32.csv` plus `where_it_comes_from`).

Counts only, each trade day its own and side by side (three trade days):
 (a) `research-exhaustion-states.csv`: for each part of a trade (first, middle, last third of its own open ticks, and its end tick): the ticks and the trades in each state;
 (b) AS A HOLD PIECE: `research-exhaustion-hold-marks.csv`: at a mark (50, 100, 200, 400, 800 ticks after the start tick) the trades still open, by the state at the mark: how many ended
     by twice the mark and how many were still open (the thirty-sixth session's form), against the trades not in that state; and `research-exhaustion-hold-parts.csv`: of the trades in a state
     somewhere in a part, how many are still open through the next part (BY CONSTRUCTION every trade with a next part is: the parts are thirds of the trade's own ticks; kept because it was asked,
     and said so in the file);
 (c) AS AN EXIT PIECE: `research-exhaustion-exit.csv`: how many ticks before the trade's end the state first stood (after the start tick), in which part of the trade, and in thirds by place of
     the ticks that came after it; and how many trades never showed it;
 (d) FILLING THE GAPS: the same inside the trades with a hold piece of the 32 on their side (CX11 or CX12 spoke while open) and inside those with none (the groups of the marks file also hold
     the joined ones: a hold piece of the 32 on its side AND the line with the trade, against each alone);
 (e) against what the QUOTE did next from the tick (the stored `after.` columns, known only afterwards; the best bid for a buy, the best ask for a sell; with the trade, against it, or none):
     `research-exhaustion-quote.csv` (at every open tick, by part) and the marks file (at the mark).
The stored program ends its trades on turns of this same line, so a state's lean on how long a trade went on is partly the program's own rule: the quote's next change is laid beside it.
`research-exhaustion-lean.csv` lays each day's counts side by side with `too few to say` where any trade day's cell holds fewer trades in all than five times the number of values (a choice of ours). Nothing is coded as a rule or option.

    python3 -m tools.decider.research_exhaustion_hold --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

import numpy as np

from root import checks
from tools.decider import research_rules_pieces as rp
from tools.decider import research_tick_reads as tr

DAYS = ("20231002", "20231003", "20231017")
MARKS = (50, 100, 200, 400, 800)
SIDE = ("with", "against", "zero")
STATES = tuple(f"line {a}, dipole {b}" for a in SIDE for b in SIDE)
HOLD_STATE, EXIT_STATE = "line with, dipole against", "line against, dipole with"
PARTS = ("first", "middle", "last", "end tick")
NEXT_PART = {"first": "middle", "middle": "last", "last": "end tick"}
SPLITS = ("all trades", "a hold piece of the 32 on its side while open", "no hold piece of the 32 on its side")
GROUPS = ("all trades", "a hold piece of the 32 on its side", "no hold piece of the 32 on its side", "the line with the trade at the mark",
          "joined: a hold piece of the 32 on its side AND the line with the trade", "a hold piece of the 32 on its side, the line not with the trade",
          "no hold piece of the 32, the line with the trade", "no hold piece of the 32, the line not with the trade")
QW = ("with", "against", "none")


def parts_known_at_the_mark(group):
    """Which parts of a mark row are known at the mark: the state at the mark is; the quote's next change is an `after.` column (known only afterwards); a group set by the hold pieces of the 32 is set by
    the pieces over the WHOLE trade (known only afterwards), the groups `all trades` and `the line with the trade at the mark` are known at the mark."""
    return dict(state_at_the_mark_known_at_the_mark="yes", quote_next_change_known="only afterwards (the stored `after.best_bid` and `after.best_ask` next_change_direction)",
                group_known_at_the_mark="yes" if group in ("all trades", "the line with the trade at the mark") else "only afterwards: set by the hold pieces of the 32 over the whole trade")

BY_CONSTRUCTION = "by construction: the parts are thirds of the trade's own ticks, so a trade with a next part is open through it"
CIRCLE = ("THE CIRCLE: the stored program ends its trades on turns of this same 20-second line, so `the line against the trade, fewer still open` may be the program's own ending read back; "
          "the count that is not circular is the quote's next change (`research-exhaustion-quote.csv`, and by mark `research-exhaustion-quote-by-mark.csv`).")
PARTS_NOTE = ("the parts of a trade (first, middle, last third of its own ticks, its end tick) are known only afterwards: a trade's length is known only at its end; "
              "what is known at the tick is the state at a mark (50, 100, 200, 400, 800 ticks after the start)")
FROM = "found by the research"
FROM_32 = "one of the 32"


def pieces_table(platform=rp.PLATFORM):
    """The same fields as research-pieces-of-the-32.csv: the 32's hold pieces and the research's states, each marked by where it comes from."""
    rows = [dict(r, where_it_comes_from=FROM_32) for r in rp.pieces_table(platform) if r["kind"] == rp.HOLD and r["table_column"] == "fires"]
    for s in STATES:
        kind = rp.HOLD if s == HOLD_STATE else rp.EXIT if s == EXIT_STATE else "reading (no kind said until a day's counts say)"
        rows.append(dict(rule="research", piece=s, table_column="research_columns.exhaustion_20s and dipole_60s at the tick", kind=kind,
                         taken_from_the_file="the stored 20-second line and 60-second dipole at each tick of an open historic trade, relative to the trade's side "
                                             "(the thirty-sixth session: the line with the trade while the dipole is against goes with the trade going on; the line back against once "
                                             "the dipole is with it goes with its ending)", where_it_comes_from=FROM))
    return rows


def _sign(x):
    return np.where(np.isnan(x), 0, np.sign(x)).astype(np.int64)


def _codes(d):
    """The state code of every tick for a BUY trade and for a SELL trade (a sell is the buy with the signs turned), and the quote word codes."""
    sl, sd = _sign(d["exhaustion"]), _sign(d["dipole"])
    def one(s):
        w = lambda x: np.where(x * s == 1, 0, np.where(x * s == -1, 1, 2))
        return 3 * w(sl) + w(sd)
    bid, ask = d["quote_direction"]["best_bid"], d["quote_direction"]["best_ask"]
    qb = np.where(bid == "up", 0, np.where(bid == "down", 1, 2))
    qs = np.where(ask == "down", 0, np.where(ask == "up", 1, 2))
    return {"buy": one(1), "sell": one(-1)}, {"buy": qb, "sell": qs}


def _bounds(a, b):
    inner = int(b - a - 1)
    k = inner // 3
    s = a + 1
    return {"first": (s, s + k), "middle": (s + k, s + inner - k), "last": (s + inner - k, s + inner), "end tick": (b, b + 1) if b > a else (0, 0)}, inner, k


def read(d, hold32):
    """Every count of one trade day (see the module head). hold32: trade -> yes/no."""
    code, qw = _codes(d)
    tick, mark, part_, exit_, quote = (collections.Counter() for _ in range(5))
    firsts = collections.defaultdict(list)
    for t, a, b in zip(d["trades"], d["first"], d["last"]):
        a, b = int(a), int(b)
        side = t["side"]
        c, q = code[side], qw[side]
        has = hold32[t["trade"]]
        splits = ("all trades", SPLITS[1] if has == "yes" else SPLITS[2])
        bd, inner, k = _bounds(a, b)
        present = {}
        for p in PARTS:
            lo, hi = bd[p]
            if hi <= lo:
                present[p] = np.zeros(9, bool)
                continue
            n9 = np.bincount(c[lo:hi], minlength=9)
            j27 = np.bincount(c[lo:hi] * 3 + q[lo:hi], minlength=27)
            present[p] = n9 > 0
            for sp in splits:
                for s in range(9):
                    tick[(sp, p, STATES[s], "ticks")] += int(n9[s])
                    tick[(sp, p, STATES[s], "trades")] += int(n9[s] > 0)
                    for w in range(3):
                        quote[(sp, p, STATES[s], QW[w])] += int(j27[s * 3 + w])
        for p in ("first", "middle", "last"):
            nxt = NEXT_PART[p]
            has_next = bd[nxt][1] > bd[nxt][0]
            for sp in splits:
                for s in range(9):
                    key = (sp, p, STATES[s], "in the state" if present[p][s] else "not in the state")
                    part_[key + ("trades",)] += 1
                    part_[key + ("open through the next part",)] += int(has_next)
        # marks: the trades open at the mark
        for m in MARKS:
            i = a + m
            if b <= i:
                continue
            s = int(c[i])
            ended = "ended by twice the mark" if b <= a + 2 * m else "still open"
            line_with = STATES[s].startswith("line with")
            groups = ["all trades", GROUPS[1] if has == "yes" else GROUPS[2]]
            if line_with:
                groups.append(GROUPS[3])
            groups.append((GROUPS[4] if line_with else GROUPS[5]) if has == "yes" else (GROUPS[6] if line_with else GROUPS[7]))
            for g in groups:
                mark[(g, m, STATES[s], ended)] += 1
                mark[(g, m, STATES[s], "quote next change " + QW[int(q[i])])] += 1
        # exit: the first tick after the start tick where each state stood
        if b > a:
            seg = c[a + 1:b + 1]
            for s in range(9):
                hit = np.nonzero(seg == s)[0]
                if not len(hit):
                    for sp in splits:
                        exit_[(sp, STATES[s], "never showed it", "")] += 1
                    continue
                i = a + 1 + int(hit[0])
                dist = b - i
                p = i - a
                where = "end tick" if dist == 0 else "first" if p <= k else "last" if p > inner - k else "middle"
                for sp in splits:
                    exit_[(sp, STATES[s], "where it first stood", where)] += 1
                    firsts[(sp, STATES[s])].append(dist)
    for (sp, st), ds in firsts.items():                       # thirds by place of the ticks that came after the first stand
        order = sorted(range(len(ds)), key=lambda i: ds[i])
        kk = len(ds) // 3
        for place, i in enumerate(order, 1):
            exit_[(sp, st, "ticks after the first stand, in thirds of that count", "fewest" if place <= kk else "most" if place > len(ds) - kk else "middle")] += 1
    return dict(ticks=tick, marks=mark, parts=part_, exit=exit_, quote=quote)


# ---------------------------------------------------------------------------------------------------------------- the files
def _write(path, rows):
    rows = list(rows)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]) if rows else ["empty"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def lean_marks(by_day, days=DAYS):
    """In the state against not in it, at each mark and group: the counts of each trade day, and whether the state's share still open is larger, smaller or the same as the rest's
    (cross-multiplied counts, no ratio); the same on all three trade days, or too few to say where a cell holds fewer trades in all than five times the number of values (ten for two values; the floor of five is a choice of ours, not a figure of Greg's)."""
    out = []
    for g in GROUPS:
        for m in MARKS:
            for s in STATES:
                row = dict(group=g, mark=m, state=s, where_it_comes_from=FROM)
                words, few = [], False
                for day in days:
                    mk = by_day[day]["marks"]
                    e_in, o_in = mk[(g, m, s, "ended by twice the mark")], mk[(g, m, s, "still open")]
                    e_all = sum(mk[(g, m, x, "ended by twice the mark")] for x in STATES)
                    o_all = sum(mk[(g, m, x, "still open")] for x in STATES)
                    e_out, o_out = e_all - e_in, o_all - o_in
                    row[f"in_the_state_ended_open_{day}"] = f"{e_in} / {o_in}"
                    row[f"not_in_it_ended_open_{day}"] = f"{e_out} / {o_out}"
                    n_in, n_out = e_in + o_in, e_out + o_out
                    few = few or n_in < tr.FLOOR * 2 or n_out < tr.FLOOR * 2
                    if n_in == 0 or n_out == 0:
                        w = "no trades in one of the two"
                    else:
                        l, r = o_in * n_out, o_out * n_in
                        w = "more of them still open than of the rest" if l > r else "fewer still open than of the rest" if l < r else "the same share still open"
                    row[f"word_{day}"] = w
                    words.append(w)
                row["the_same_on_all_three_days"] = ("not on all three trade days" if any(w.startswith("no trades") for w in words)
                                                    else "too few to say" if few else "yes" if len(set(words)) == 1 else "no")
                out.append(row)
    return out


def run(rows_root, out, days=DAYS, platform=rp.PLATFORM):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    by_day = {}
    for day in days:
        _k, _m, lines, _r = rp.read(rows_root / day, platform=platform)
        hold32 = {l["trade"]: l["hold_on_its_side_while_open"] for l in lines}
        del _m
        d = tr.load_day(rows_root / day)
        by_day[day] = read(d, hold32)
        by_day[day]["n_trades"] = len(d["trades"])
        del d
    made = {"research-exhaustion-pieces-table.csv": _write(out / "research-exhaustion-pieces-table.csv", pieces_table(platform))}
    rows = [dict(trade_day=day, where_it_comes_from=FROM, parts_are_known_only_afterwards="yes", trade_group=sp, part_of_the_trade=p, state=s, ticks=by_day[day]["ticks"][(sp, p, s, "ticks")],
                 trades=by_day[day]["ticks"][(sp, p, s, "trades")]) for day in days for sp in SPLITS for p in PARTS for s in STATES]
    made["research-exhaustion-states.csv"] = _write(out / "research-exhaustion-states.csv", rows)
    rows = [dict(trade_day=day, where_it_comes_from=FROM, group=g, mark=m, state=s, **parts_known_at_the_mark(g), **{w: by_day[day]["marks"][(g, m, s, w)] for w in
                 ("ended by twice the mark", "still open", "quote next change with", "quote next change against", "quote next change none")})
            for day in days for g in GROUPS for m in MARKS for s in STATES]
    made["research-exhaustion-hold-marks.csv"] = _write(out / "research-exhaustion-hold-marks.csv", rows)
    rows = [dict(trade_day=day, where_it_comes_from=FROM, trade_group=sp, part_of_the_trade=p, state=s, trades_in_the_state=by_day[day]["parts"][(sp, p, s, "in the state", "trades")],
                 of_them_open_through_the_next_part=by_day[day]["parts"][(sp, p, s, "in the state", "open through the next part")],
                 trades_not_in_the_state=by_day[day]["parts"][(sp, p, s, "not in the state", "trades")],
                 of_them_open_through_the_next_part_not_in=by_day[day]["parts"][(sp, p, s, "not in the state", "open through the next part")], note=BY_CONSTRUCTION)
            for day in days for sp in SPLITS for p in ("first", "middle", "last") for s in STATES]
    made["research-exhaustion-hold-parts.csv"] = _write(out / "research-exhaustion-hold-parts.csv", rows)
    rows = [dict(trade_day=day, where_it_comes_from=FROM, parts_are_known_only_afterwards="yes", trade_group=sp, state=s, what=w, where_or_third=x, trades=n)
            for day in days for (sp, s, w, x), n in sorted(by_day[day]["exit"].items())]
    made["research-exhaustion-exit.csv"] = _write(out / "research-exhaustion-exit.csv", rows)
    rows = [dict(trade_day=day, where_it_comes_from=FROM, parts_are_known_only_afterwards="yes", trade_group=sp, part_of_the_trade=p, state=s, **{f"ticks_quote_next_change_{w}": by_day[day]["quote"][(sp, p, s, w)] for w in QW})
            for day in days for sp in SPLITS for p in PARTS for s in STATES]
    made["research-exhaustion-quote.csv"] = _write(out / "research-exhaustion-quote.csv", rows)
    rows = [dict(trade_day=day, where_it_comes_from=FROM, group=g, mark=m, state=s, **parts_known_at_the_mark(g),
                 **{f"trades_quote_next_change_{w}": by_day[day]["marks"][(g, m, s, "quote next change " + w)] for w in QW})
            for day in days for g in GROUPS for m in MARKS for s in STATES]
    made["research-exhaustion-quote-by-mark.csv"] = _write(out / "research-exhaustion-quote-by-mark.csv", rows)
    (out / "research-exhaustion-READ-FIRST.txt").write_text("READ FIRST\n1. " + CIRCLE + "\n2. " + PARTS_NOTE + " (the files that count by part: states, hold-parts, exit, quote).\n3. " + tr.FLOOR_NOTE + ".\nCounts only; PROVISIONAL AND GROSS; nothing is coded as a rule or option.\n")
    made["research-exhaustion-lean.csv"] = _write(out / "research-exhaustion-lean.csv", lean_marks(by_day, days))
    receipt = dict(what="the exhaustion line and the dipole as hold pieces and exit pieces; counts only; PROVISIONAL AND GROSS", days=list(days), marks=list(MARKS), states=list(STATES),
                   trades={d: by_day[d]["n_trades"] for d in days}, files=made, hold_parts_note=BY_CONSTRUCTION, the_circle=CIRCLE, parts_known_only_afterwards=PARTS_NOTE)
    (out / "research-exhaustion-RECEIPT.json").write_text(json.dumps(receipt, indent=1))
    return dict(files=made, by_day=by_day)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for k, n in run(a.rows_root, a.out)["files"].items():
        print(k, n, "lines")


if __name__ == "__main__":
    main()
