"""ENTRY, HOLD AND EXIT PIECES JOINED, THE GAPS, AND WHERE THE FIRST EXIT SPOKE (ticket 48, run 470 P8), read from the P5 table of each trade day
(`research-pieces-trades-<day>.csv`, made by tools.decider.research_rules_pieces) and the stored combine pieces (the dipole's and the exhaustion line's side at the
start, relative to the trade: own, other or none).

Greg, 2026-11-30: "putting parts of those 3 different pieces of a trade together to make better strategies and to use the pieces to fill gaps in other strategies".

A piece SPOKE ON THE TRADE'S SIDE: an entry piece at the tick before the start or at the start tick; a hold piece in any part while the trade was open; an exit piece
(a rule's close, or the opening of CX05 and CX06) in any part while open or at the end tick. Each piece is `<kind> <rule>` (a close: `exit <rule> close`).

(a) `research-pieces-joined.csv`: for every pair of pieces of different kinds (entry with hold, entry with exit, hold with exit) and every triple (one of each) that
    occurs on some trade day: for each trade day its own, the trades, their thirds by ticks, tape trades and seconds (shortest | middle | longest), their kind of
    ending (lead-in | other-side | wait-out), the larger third by each length (tie where equal) and whether it is the same on all three trade days. The trades
    themselves are in `research-pieces-joined-trades.csv`. A combination is never pooled with another or across trade days.
(b) `research-pieces-gaps.csv`: the trades with NO piece of a kind on their side (for each kind), by direction with third by ticks and kind of ending, by the dipole's
    side and the exhaustion line's side at the start, and the pieces that spoke AGAINST them; beside each count the count of all trades with the same key.
(c) `research-pieces-first-exit.csv`: where the first exit piece on its side spoke (after the start tick), in the trade's own three parts of its open ticks (and its
    end tick), by the trade's third by ticks; and the trades that went on for more than their own last third after it (its distance to the end tick > n // 3 of the
    open ticks); and the trades with none.
Counts only; nothing ranked or scored; nothing is coded as a rule or option. PROVISIONAL AND GROSS.

    python3 -m tools.decider.research_pieces_joined --pieces-root <folder holding <day>/research-pieces-trades-<day>.csv> --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
import itertools
from pathlib import Path

import pyarrow.parquet as pq

from root import checks
from tools.decider import research_tick_reads as tr

DAYS = ("20231002", "20231003", "20231017")
THIRDS = ("shortest", "middle", "longest")
ENDINGS = ("lead-in", "other-side", "wait-out")
LENGTHS = (("ticks", "third_by_ticks"), ("tape_trades", "third_by_tape_trades"), ("seconds", "third_by_seconds"))
DIPOLE = "calc-research_columns.dipole_60s | relative to the trade"
EXHAUSTION = "calc-research_columns.exhaustion_20s | relative to the trade"
PARTS = ("first", "middle", "last")
WENT_ON = "the trade went on for more than its own last third after it (by construction the first part plus the middle part of the first exit piece's place)"
TICKS_AFTER = "ticks of the trade's own that came after the first exit piece on its side, in thirds of that count (among the trades that have one)"
HEAD = ("READ FIRST\n"
        "A piece SPOKE ON THE TRADE'S SIDE: an entry piece at the tick before the start or at the start tick; a hold piece in any open part; an exit piece in ANY open part or at the end tick "
        "(the headline counts of the pieces table, P5, use an exit piece in the last part or at the end tick: the two windows are told apart by the fields "
        "`exit_on_its_side_in_the_last_part_or_at_the_end_tick` and `exit_on_its_side_in_any_part_or_at_the_end_tick` there).\n"
        "How a close's side is decided: the union of that rule's fires since its previous close; a close with nothing fired before it has no side; a `buy+sell` word counts on both sides.\n"
        "'" + WENT_ON + "' is, by construction, the first part plus the middle part of where the first exit piece spoke (so 1,375 + 202 and the like): it is not a second finding. "
        "The count that is not by construction is the ticks after the first exit piece, in thirds of that count (what `" + TICKS_AFTER + "` holds).\n"
        "A `yes` or `no` for the larger third being the same is written only where every trade day's cell holds at least five times the number of values in all (fifteen trades for three values; "
        "the floor of five is a choice of ours, not a figure of Greg's); else `too few to say`. Counts only.\n")


def _tokens(cells):
    return {x.strip() for c in cells for x in c.split(";") if x.strip()}


def pieces_on_side(r):
    """(entry, hold, exit) piece names on the trade's side, each `<kind> <rule>[ close]`."""
    e = {"entry " + t for t in _tokens([r["entry_pieces_on_its_side_at_or_before_the_start"]])}
    h = {"hold " + t for t in _tokens([r[f"hold_pieces_on_its_side_open_{p}_part"] for p in PARTS])}
    x = {"exit " + t for t in _tokens([r[f"exit_pieces_on_its_side_open_{p}_part"] for p in PARTS] + [r["exit_pieces_on_its_side_end_tick"]])}
    return e, h, x


def pieces_against(r):
    e = {"entry " + t for t in _tokens([r["entry_pieces_against_it_at_or_before_the_start"]])}
    h = {"hold " + t for t in _tokens([r[f"hold_pieces_against_it_open_{p}_part"] for p in PARTS])}
    x = {"exit " + t for t in _tokens([r[f"exit_pieces_against_it_open_{p}_part"] for p in PARTS] + [r["exit_pieces_against_it_end_tick"]])}
    return e, h, x


def load(pieces_root, rows_root, days=DAYS):
    out = {}
    for d in days:
        trades = list(csv.DictReader(open(Path(pieces_root) / d / f"research-pieces-trades-{d}.csv")))
        side = pq.read_table(Path(rows_root) / d / "afterwards" / "combine" / f"research-combine-pieces-{d}.parquet", columns=["trade", DIPOLE, EXHAUSTION]).to_pylist()
        by = {s["trade"]: s for s in side}
        for r in trades:
            r["dipole_rel"], r["exhaustion_rel"] = by[int(r["trade"])][DIPOLE], by[int(r["trade"])][EXHAUSTION]
        out[d] = trades
    return out


def _count(trades, field, order):
    c = collections.Counter(r[field] for r in trades)
    return "|".join(str(c[w]) for w in order)


def _larger(trades, field):
    c = collections.Counter(r[field] for r in trades)
    if not trades:
        return ""
    top = max(c.values())
    best = [w for w in THIRDS if c[w] == top]
    return best[0] if len(best) == 1 else "tie"


def joined(data, days=DAYS):
    combos = collections.defaultdict(lambda: {d: [] for d in days})
    for d in days:
        for r in data[d]:
            e, h, x = pieces_on_side(r)
            for a, b in itertools.product(e, h):
                combos[(a, b)][d].append(r)
            for a, c in itertools.product(e, x):
                combos[(a, c)][d].append(r)
            for b, c in itertools.product(h, x):
                combos[(b, c)][d].append(r)
            for a, b, c in itertools.product(e, h, x):
                combos[(a, b, c)][d].append(r)
    rows, trade_rows = [], []
    for key in sorted(combos, key=lambda k: (len(k), k)):
        row = dict(combination=" + ".join(key), pieces=len(key), kinds=" + ".join(k.split(" ", 1)[0] for k in key))
        for d in days:
            ts = combos[key][d]
            row[f"trades_{d}"] = len(ts)
            for m, f in LENGTHS:
                row[f"third_by_{m}_{d}"] = _count(ts, f, THIRDS)
            row[f"kind_of_ending_{d}"] = _count(ts, "kind_of_ending", ENDINGS)
            for m, f in LENGTHS:
                row[f"larger_third_by_{m}_{d}"] = _larger(ts, f)
            for r in ts:
                trade_rows.append(dict(trade_day=d, combination=row["combination"], trade=r["trade"], side=r["side"], direction=r["direction"],
                                       third_by_ticks=r["third_by_ticks"], third_by_tape_trades=r["third_by_tape_trades"], third_by_seconds=r["third_by_seconds"],
                                       kind_of_ending=r["kind_of_ending"]))
        for m, _f in LENGTHS:
            larger = [row[f"larger_third_by_{m}_{d}"] for d in days]
            row[f"larger_third_the_same_by_{m}"] = ("not on all three trade days" if any(row[f"trades_{d}"] == 0 for d in days) else
                                                    "too few to say" if any(row[f"trades_{d}"] < tr.FLOOR * len(THIRDS) for d in days) else
                                                    "yes" if len(set(larger)) == 1 and "tie" not in larger else "no")
        rows.append(row)
    return rows, trade_rows


def gaps(data, days=DAYS):
    out = []
    for d in days:
        trades = data[d]
        for ki, kind in enumerate(("entry", "hold", "exit")):
            gap = [r for r in trades if not pieces_on_side(r)[ki]]
            keyed = {
                "direction, third by ticks, kind of ending": lambda r: f"{r['direction']} | {r['third_by_ticks']} | {r['kind_of_ending']}",
                "the dipole's side at the start": lambda r: r["dipole_rel"],
                "the exhaustion line's side at the start": lambda r: r["exhaustion_rel"],
                "the dipole's and the exhaustion line's side together": lambda r: f"dipole {r['dipole_rel']} | exhaustion {r['exhaustion_rel']}"}
            for what, fn in keyed.items():
                a, b = collections.Counter(fn(r) for r in gap), collections.Counter(fn(r) for r in trades)
                for k in sorted(b):
                    out.append(dict(trade_day=d, gap_kind=kind, what=what, key=k, trades_in_the_gap=a[k], trades_with_this_key_in_all_trades=b[k]))
            a = collections.Counter(p for r in gap for p in pieces_against(r)[ki])
            b = collections.Counter(p for r in trades for p in pieces_against(r)[ki])
            for k in sorted(b):
                out.append(dict(trade_day=d, gap_kind=kind, what="pieces of this kind that spoke against the trade", key=k, trades_in_the_gap=a[k],
                                trades_with_this_key_in_all_trades=b[k]))
    return out


def first_exit(data, days=DAYS):
    out = []
    for d in days:
        c = collections.Counter()
        after = []
        for r in data[d]:
            v = r["ticks_before_its_end_of_the_first_exit_piece_on_its_side"]
            inner = int(r["open_ticks_between_start_and_end"])
            k = inner // 3
            if v == "":
                c[("no exit piece on its side after the start tick", r["third_by_ticks"], "")] += 1
                continue
            dist = int(v)
            p = inner + 1 - dist                         # the tick's place after the start tick: 1 .. inner, inner + 1 is the end tick
            part = "end tick" if dist == 0 else "first" if p <= k else "last" if p > inner - k else "middle"
            c[("where the first exit piece on its side spoke", r["third_by_ticks"], part)] += 1
            if dist > k:
                c[(WENT_ON, r["third_by_ticks"], "")] += 1
            after.append((dist, r["third_by_ticks"]))
        for (what, third, part), n in sorted(c.items()):
            out.append(dict(trade_day=d, what=what, third_by_ticks=third, part_of_the_trade=part, trades=n))
        order = sorted(range(len(after)), key=lambda i: after[i][0])                  # thirds by place by the count of ticks after (ties in the trades' order)
        words = {}
        kk = len(after) // 3
        for place, i in enumerate(order, 1):
            words[i] = "fewest ticks after" if place <= kk else "most ticks after" if place > len(after) - kk else "middle"
        cc = collections.Counter((after[i][1], words[i]) for i in range(len(after)))
        for (third, w), n in sorted(cc.items()):
            out.append(dict(trade_day=d, what=TICKS_AFTER, third_by_ticks=third, part_of_the_trade=w, trades=n))
    return out


def _write(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(pieces_root, rows_root, out, days=DAYS):
    pieces_root, rows_root, out = Path(pieces_root).resolve(), Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    data = load(pieces_root, rows_root, days)
    j, jt = joined(data, days)
    (out / "research-pieces-joined-READ-FIRST.txt").write_text(HEAD)
    return {"research-pieces-joined.csv": _write(out / "research-pieces-joined.csv", j), "research-pieces-joined-trades.csv": _write(out / "research-pieces-joined-trades.csv", jt),
            "research-pieces-gaps.csv": _write(out / "research-pieces-gaps.csv", gaps(data, days)),
            "research-pieces-first-exit.csv": _write(out / "research-pieces-first-exit.csv", first_exit(data, days))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pieces-root", required=True)
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.pieces_root, a.rows_root, a.out).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
