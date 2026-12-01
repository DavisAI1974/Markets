"""THE PRE-BIRTH OF A TRADE (ticket 48, run 470 P9; item 13 of root-redesign-20261116/FURTHER_RESEARCH_LIST.md, the second numbered 13).

Greg, 2026-11-30: "We also need to start looking at prebirth signals and I think some combination of or singularly dipole, flow, exhaustion, momentum might be a key to
that ... let's say 60 seconds before trade starts and even the trade before and its tail". For every historic trade, one line of what stood BEFORE its start, from
stored files only (the 60-second dipole `lean-60s` and the 20-second line `line-20s` in `crypto-ng-tick/`, the humps, the arcs of `afterwards/exhaustion-shapes/`, the
stored quote runs and trade legs at every tick, the trades in order, the rules-say table). Research may use what is known later; the table is for `afterwards/`.

(a) THE FOUR MOMENTS BEFORE THE START (no stretch of anyone's choosing; a moment is a place in the stored record, not a number of seconds):
    1. the tick before the start (the last read of a line before the start tick, a read of the same moment counting only where its tape position is earlier);
    2. the start of the hump the trade began in (`hump_frame_hump_at_start` of the arcs; blank where the trade began where no hump stood);
    3. the start of the hump before that one (`hump_frame_hump_before`);
    4. the end of the trade before (its stored end moment).
    At 2 to 4 a line is read at the last read at or before that moment. Each of five readings of the lines is laid at each moment:
    the 60-second dipole and the 20-second exhaustion line, each as its SIDE (own, other or none: relative to the trade's side), its AMOUNT (the size of its value in
    three groups by place among the trades of the direction, none where there is no value) and its CHANGE (since the read before: toward the trade's side, away from
    it, the same, none), and the 20-second flow's BOUGHT, SOLD and their SUM (amount in three groups by place; change: rose, fell, the same, none). Raw values are
    beside them. MOMENTUM is read at the same four moments from the stored columns that say it: the best bid's and the best ask's run in progress
    (`quote_runs` `*_run_direction`: up or down, relative to the trade's side; `*_run_distance`: how far that run has gone so far, in the tape's price units; `*_run_moves`:
    how many moves it has made) and the trade leg under way (`leg_peaks` `leg_direction`; `leg_steps`: how many steps that leg has made so far).
(b) THE TRADE BEFORE AND ITS TAIL: its direction, side, kind of ending, length three ways with its thirds, how far the line moved in its tail (research_tail_reads'
    `tail_move`: the picture's hump frame from the start read to its last read, highest minus lowest), the gap between its end and this start in ticks, tape trades and
    seconds (0 where one ends at the other's start), and whether this trade is on the same side or the other.
(c) which pieces of the 32 spoke in the stretch between the trade before's end tick and this start tick (the ticks strictly between), by kind (research_rules_pieces),
    on this trade's side and against it.
(d) beside each line the trade's own result fields already stored: direction, length three ways with its thirds, kind of ending.

THE FIRST LAYING (`laying`, `research-prebirth-laid.csv`, `research-prebirth-lean.csv`): each pre-birth reading against the trade's direction, its third by ticks and its kind
of ending, inside all trades, `the trade before was on the same side`, `the trade before was on the other side` and `there is no trade before`; each trade day its own, side by
side in the lean file with the larger against-value of each day and whether it is the same on all three trade days. Counts only; nothing ranked or scored.

    python3 -m tools.decider.research_prebirth --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import bisect
import collections
import csv
import glob
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from root import checks
from tools.decider import research_rules_pieces as rp
from tools.decider import research_tail_reads as trd
from tools.decider import research_tick_reads as tr

DAYS = ("20231002", "20231003", "20231017")
MOMENTS = ("tick before the start", "start of the hump it began in", "start of the hump before that", "end of the trade before")
LINES = (("dipole 60s", "lean-60s", "flow"), ("exhaustion 20s", "line-20s", "flow"), ("20s flow bought", "line-20s", "bought"), ("20s flow sold", "line-20s", "sold"),
         ("20s flow sum", "line-20s", "sum"))
AGAINST = (("direction", "direction"), ("third by ticks", "third_by_ticks"), ("kind of ending", "kind_of_ending"))
AMOUNT_WORDS = ("low", "middle", "high")
FLOOR, FLOOR_NOTE = tr.FLOOR, tr.FLOOR_NOTE        # one floor, one note, in research_tick_reads
AM_DAY = "amount placed among the day's trades, known only afterwards"          # placed among every trade of the trade day, later ones included
AM_BEFORE = "amount placed among the trades before this one"    # placed among the trades of the direction that came before this one only
AM_ITSELF = "amount itself"
WHERE = ("inside the trade before", "the trade before's end tick", "in a stretch with none open")
WHERE_SPLITS = tuple("the tick before the start is " + w for w in WHERE)
SPLITS = ("all trades", "the trade before was on the same side", "the trade before was on the other side", "there is no trade before") + WHERE_SPLITS


def _third(place, n):
    k = n // 3
    return 0 if place <= k else 2 if place > n - k else 1


def _thirds(values, directions, trades):
    """Three groups by place by the size of the value inside the direction (ties by trade number); none where there is no value."""
    out = ["none"] * len(values)
    for d in ("up", "down"):
        mine = sorted((i for i in range(len(values)) if directions[i] == d and values[i] is not None), key=lambda i: (abs(values[i]), trades[i]))
        for place, i in enumerate(mine, 1):
            out[i] = AMOUNT_WORDS[_third(place, len(mine))]
    return out


class Reads:
    """One line table (the 60-second lean or the 20-second line): its reads in order, with the value of a read and the read at a moment."""

    def __init__(self, path):
        t = pq.read_table(path, columns=["moment_received_ns", "position_on_tape", "bought", "sold", "flow", "nothing_traded"]).to_pydict()
        self.m = np.array(t["moment_received_ns"], np.int64)
        self.pos = np.array([-1 if p is None else p for p in t["position_on_tape"]], np.int64)
        self.v = {"flow": [None if nt else f for f, nt in zip(t["flow"], t["nothing_traded"])],
                  "bought": [None if nt else b for b, nt in zip(t["bought"], t["nothing_traded"])],
                  "sold": [None if nt else b for b, nt in zip(t["sold"], t["nothing_traded"])]}
        self.v["sum"] = [None if b is None else b + s for b, s in zip(self.v["bought"], self.v["sold"])]

    def at(self, moment):
        """The last read at or before the moment, or -1."""
        return int(np.searchsorted(self.m, moment, "right")) - 1

    def at_before(self, moment, onset_ns, onset_pos):
        """The last read at or before the moment AND strictly before the start tick (the same limit as the tick before the start)."""
        return min(self.at(moment), self.before(onset_ns, onset_pos))

    def before(self, onset_ns, onset_pos):
        """The last read before the start tick: an earlier moment, or the same moment at an earlier tape position."""
        i = int(np.searchsorted(self.m, onset_ns, "left")) - 1
        j = int(np.searchsorted(self.m, onset_ns, "right"))
        for k in range(i + 1, j):
            if 0 <= self.pos[k] < onset_pos:
                i = k
        return i


def _relative(value, side):
    if value is None or value == 0:
        return "none"
    return "own" if (value > 0) == (side == "buy") else "other"


def _change(cur, prev, side, relative):
    if cur is None or prev is None:
        return "none"
    if cur == prev:
        return "the same"
    up = cur > prev
    if relative:
        return "toward its side" if up == (side == "buy") else "away from it"
    return "rose" if up else "fell"


def read(day_folder, rules_say=None, platform=rp.PLATFORM):
    """The line for every historic trade of a trade day (a list of dicts, the trades in order)."""
    day_folder = Path(day_folder)
    day = day_folder.name
    rules_say = Path(rules_say) if rules_say else day_folder / "afterwards" / "rules-say"
    table, names, prog, _stored = rp.load(day_folder, rules_say)
    pos, rec = table.column("position_on_tape").to_numpy(), table.column("received_time_ns").to_numpy()
    arcs = {a["trade"]: a for a in trd.load(day_folder)}
    full = {r["trade"]: r for r in pq.read_table(day_folder / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                                                 columns=["trade", "onset_received_ns", "end_received_ns"]).to_pylist()}
    humps = pq.read_table(day_folder / "crypto-ng-tick" / f"crypto-ng-tick-humps-{day}.parquet", columns=["hump", "began_received_ns"]).to_pydict()
    began = dict(zip(humps["hump"], humps["began_received_ns"]))
    tapes = pq.read_table(day_folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy()
    reads = {f: Reads(day_folder / "crypto-ng-tick" / f"crypto-ng-tick-{f}-{day}.parquet") for f in ("lean-60s", "line-20s")}
    qr = {c: [] for c in ("position_on_tape", "bid_run_direction", "bid_run_distance", "bid_run_moves", "ask_run_direction", "ask_run_distance", "ask_run_moves")}
    for f in sorted(glob.glob(str(day_folder / f"calc-quote_runs-{day}-part*.parquet"))):
        t = pq.read_table(f, columns=list(qr)).to_pydict()
        for k in qr:
            qr[k] += t[k]
    lg = {c: [] for c in ("position_on_tape", "leg_direction", "leg_steps")}
    for f in sorted(glob.glob(str(day_folder / f"calc-leg_peaks-{day}-part*.parquet"))):
        t = pq.read_table(f, columns=list(lg)).to_pydict()
        for k in lg:
            lg[k] += t[k]
    qpos, lpos = np.array(qr["position_on_tape"]), np.array(lg["position_on_tape"])
    n = len(prog)
    first = [int(np.searchsorted(pos, t["onset_position_on_tape"])) for t in prog]
    last = [int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
            else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1 for t in prog]
    lines = []
    for k, t in enumerate(prog):
        a = arcs[t["trade"]]
        l = dict(trade_day=day, trade=t["trade"], side=t["side"], direction=a["direction"], kind_of_ending=a["kind_of_ending"],
                 length_ticks=a["length_ticks"], third_by_ticks=a["third_by_ticks"], length_tape_trades=a["length_tape_trades"], third_by_tape_trades=a["third_by_tape_trades"],
                 length_seconds=a["length_seconds"], third_by_seconds=a["third"], onset_position_on_tape=t["onset_position_on_tape"], onset_received_ns=full[t["trade"]]["onset_received_ns"],
                 hump_it_began_in="" if a["hump_frame_hump_at_start"] is None else a["hump_frame_hump_at_start"],
                 hump_before_that="" if a["hump_frame_hump_before"] is None else a["hump_frame_hump_before"])
        l["moment_hump_start_received_ns"] = began.get(a["hump_frame_hump_at_start"], "") if a["hump_frame_hump_at_start"] is not None else ""
        l["moment_hump_before_received_ns"] = began.get(a["hump_frame_hump_before"], "") if a["hump_frame_hump_before"] is not None else ""
        prev = prog[k - 1] if k else None
        l["moment_trade_before_end_received_ns"] = full[prev["trade"]]["end_received_ns"] if prev else ""
        moments = [None, l["moment_hump_start_received_ns"], l["moment_hump_before_received_ns"], l["moment_trade_before_end_received_ns"]]
        # the tick of each moment, for momentum: the tick before the start; the last tick at or before the others
        ticks = [first[k] - 1 if first[k] > 0 else None]
        ticks += [None if m == "" else max(int(np.searchsorted(rec, m, "right")) - 1, 0) for m in moments[1:]]
        ticks = [None if tk is None else min(tk, first[k] - 1) for tk in ticks] if first[k] > 0 else [None] * 4     # strictly before the start tick, as the first moment
        for fname, f, which in LINES:
            r = reads[f]
            for mi, mom in enumerate(MOMENTS):
                i = r.before(l["onset_received_ns"], t["onset_position_on_tape"]) if mi == 0 else (-1 if moments[mi] == "" else r.at_before(moments[mi], l["onset_received_ns"], t["onset_position_on_tape"]))
                cur = r.v[which][i] if i >= 0 else None
                prv = r.v[which][i - 1] if i >= 1 else None
                key = f"{fname} | {mom}"
                l[key + " | read moment ns"] = int(r.m[i]) if i >= 0 else ""
                l[key + " | read position"] = ("" if i < 0 or r.pos[i] < 0 else int(r.pos[i]))
                l[key + " | value"] = cur
                if which == "flow":
                    l[key + " | side"] = _relative(cur, t["side"])
                l[key + " | change"] = _change(cur, prv, t["side"], which == "flow")
        for mi, mom in enumerate(MOMENTS):
            tk = ticks[mi]
            l[f"momentum | {mom} | tick position"] = "" if tk is None or tk < 0 else int(pos[tk])
            if tk is None or tk < 0:
                for name in ("bid run direction", "bid run distance", "bid run moves", "ask run direction", "ask run distance", "ask run moves", "leg direction", "leg steps"):
                    l[f"{name} | {mom} | value"] = None
                continue
            p = pos[tk]
            j, q = int(np.searchsorted(qpos, p)), int(np.searchsorted(lpos, p))
            checks.need(qpos[j] == p and lpos[q] == p, "a tick of the rules-say table is not in the stored quote runs or trade legs")
            for qn in ("bid", "ask"):
                d = qr[f"{qn}_run_direction"][j]
                l[f"{qn} run direction | {mom} | value"] = None if d is None else ("own" if (d == "up") == (t["side"] == "buy") else "other")
                l[f"{qn} run distance | {mom} | value"] = qr[f"{qn}_run_distance"][j]
                l[f"{qn} run moves | {mom} | value"] = qr[f"{qn}_run_moves"][j]
            d = lg["leg_direction"][q]
            l[f"leg direction | {mom} | value"] = None if d is None else ("own" if (d == "up") == (t["side"] == "buy") else "other")
            l[f"leg steps | {mom} | value"] = lg["leg_steps"][q]
        # (b) the trade before and its tail
        if prev is None:
            for c in ("trade_before", "trade_before_direction", "trade_before_side", "trade_before_kind_of_ending", "trade_before_length_ticks", "trade_before_third_by_ticks",
                      "trade_before_length_tape_trades", "trade_before_third_by_tape_trades", "trade_before_length_seconds", "trade_before_third_by_seconds",
                      "trade_before_tail_move", "gap_ticks", "gap_tape_trades", "gap_seconds", "trade_before_side_is"):
                l[c] = ""
        else:
            pa_ = arcs[prev["trade"]]
            l.update(trade_before=prev["trade"], trade_before_direction=pa_["direction"], trade_before_side=prev["side"], trade_before_kind_of_ending=pa_["kind_of_ending"],
                     trade_before_length_ticks=pa_["length_ticks"], trade_before_third_by_ticks=pa_["third_by_ticks"], trade_before_length_tape_trades=pa_["length_tape_trades"],
                     trade_before_third_by_tape_trades=pa_["third_by_tape_trades"], trade_before_length_seconds=pa_["length_seconds"],
                     trade_before_third_by_seconds=pa_["third"], trade_before_tail_move=pa_["move"],
                     gap_ticks=max(first[k] - last[k - 1], 0), gap_seconds=max(l["onset_received_ns"] - full[prev["trade"]]["end_received_ns"], 0) / 1e9,
                     gap_tape_trades=max(int(np.searchsorted(tapes, pos[first[k]], "left")) - int(np.searchsorted(tapes, pos[min(last[k - 1], first[k])], "right")), 0),
                     trade_before_side_is="the same side" if prev["side"] == t["side"] else "the other side")
        u = first[k] - 1
        l["tick_before_the_start_is"] = (WHERE[2] if k == 0 or u > last[k - 1] or u < first[k - 1] else WHERE[1] if u == last[k - 1] else WHERE[0])
        lines.append(l)
    _momentum_and_amounts(lines)
    _stretch_pieces(lines, table, names, first, last, rules_say, platform)
    return lines


def _momentum_and_amounts(lines):
    """The amounts of every value that is a size: placed among the day's trades (three groups by place by the size, inside the direction, later trades included),
    the amount itself, and placed among the trades BEFORE this one only (the trades of the direction that came earlier; none under two of them)."""
    trades, dirs = [l["trade"] for l in lines], [l["direction"] for l in lines]
    for key in [k for k in lines[0] if k.endswith(" | value") and ("20s flow" in k or "distance" in k or "moves" in k or "steps" in k or k.startswith(("dipole", "exhaustion")))]:
        vals = [l[key] if isinstance(l[key], (int, float)) else None for l in lines]
        words = _thirds(vals, dirs, trades)
        earlier = {"up": [], "down": []}
        for l, w, v in zip(lines, words, vals):
            base = key.replace(" | value", " | ")
            l[base + AM_DAY], l[base + AM_ITSELF] = w, (None if v is None else abs(v))
            e = earlier[l["direction"]]
            if v is None or len(e) < 2:
                l[base + AM_BEFORE] = "none"
            else:
                place, n = bisect.bisect_left(e, abs(v)) + 1, len(e) + 1
                l[base + AM_BEFORE] = AMOUNT_WORDS[_third(place, n)]
            if v is not None:
                bisect.insort(e, abs(v))


def _stretch_pieces(lines, table, names, first, last, rules_say, platform):
    n = table.num_rows
    kinds = rp.pieces_table(platform)
    kind_of = {(r["rule"], r["table_column"]): r["kind"] for r in kinds}
    flags = rp.piece_flags(table, names, n)
    cum = {nm: tuple(rp._cum(x) for x in flags[nm]) for nm in names}
    groups = {"entry": [nm for nm in names if nm.endswith("__fires") and kind_of[tuple(nm.split("__"))] == "entry"],
              "hold": [nm for nm in names if nm.endswith("__fires") and kind_of[tuple(nm.split("__"))] == "hold"],
              "exit": [nm for nm in names if kind_of[tuple(nm.split("__"))] == "exit" and nm.endswith(("__fires", "__closes"))]}
    for k, l in enumerate(lines):
        for kind in groups:
            for word in ("on_its_side", "against_it"):
                l[f"stretch_{kind}_{word.replace('_', '_', 1)}"] = ""
        l["stretch_first_tick_index"] = l["stretch_last_tick_index"] = ""
        if k == 0 or l["gap_ticks"] == 0:
            continue
        lo, hi = last[k - 1] + 1, first[k]
        if hi <= lo:
            continue
        l["stretch_first_tick_index"], l["stretch_last_tick_index"] = int(lo), int(hi - 1)      # the stretch ends at the tick before the start
        mine, other = (1, 2) if l["side"] == "buy" else (2, 1)
        for kind, group in groups.items():
            for which, word in ((mine, "on_its_side"), (other, "against_it")):
                l[f"stretch_{kind}_{word}"] = ";".join(nm.split("__")[0] + ("" if nm.endswith("fires") else " close") for nm in group if cum[nm][which][hi] - cum[nm][which][lo] > 0)
    for l in lines:
        for kind in groups:
            l["stretch_%s_on_its_side" % kind] = l.get("stretch_%s_on_its_side" % kind, "")
            l["stretch_%s_against_it" % kind] = l.get("stretch_%s_against_it" % kind, "")


def readings(l, before_only=False):
    """The pre-birth readings of a line that are words: name -> word (the amounts, sides and changes; the momentum's directions and amounts)."""
    out = {}
    for k, v in l.items():
        if " | " not in k:
            continue
        if k.endswith(" | " + AM_DAY) and before_only:
            continue                    # placed among the whole trade day, later trades included: known only afterwards, never a reading of what stood before the start
        if k.endswith((" | side", " | change", " | " + AM_DAY, " | " + AM_BEFORE)):
            out[k] = v
        elif k.endswith(" | value") and ("direction" in k) and v is not None:
            out[k] = v
        elif k.endswith(" | value") and "direction" in k and v is None:
            out[k] = "none"
    for k in list(out):
        if out[k] is None:
            out[k] = "none"
    return out


AFTERWARDS_FILE_NOTE = ("the readings of these files are the amounts placed among the whole trade day's trades, later trades included: known only afterwards, never a reading of what stood before the start; "
                        "they are laid in their own files and are in no file that says `before the start`")


def laying(lines_by_day, afterwards=False):
    """The first laying: each reading against the direction, the third by ticks and the kind of ending, in each split; each trade day its own. `afterwards=False` lays the readings
    known before the start; `afterwards=True` lays only the amounts placed among the whole trade day's trades (known only afterwards), in their own files."""
    rows = []
    for day, lines in lines_by_day.items():
        word = [readings(l, before_only=not afterwards) if not afterwards else {k: v for k, v in readings(l).items() if k.endswith(" | " + AM_DAY)} for l in lines]
        splits = {"all trades": lambda l: True, SPLITS[1]: lambda l: l["trade_before_side_is"] == "the same side", SPLITS[2]: lambda l: l["trade_before_side_is"] == "the other side",
                  SPLITS[3]: lambda l: l["trade_before"] == "", **{w_: (lambda l, w=w: l["tick_before_the_start_is"] == w[len("the tick before the start is "):]) for w_, w in zip(WHERE_SPLITS, WHERE_SPLITS)}}
        for sname, ok in splits.items():
            idx = [i for i, l in enumerate(lines) if ok(l)]
            for reading in sorted(word[0]):
                for aname, afield in AGAINST:
                    c = collections.Counter((word[i][reading], lines[i][afield]) for i in idx)
                    for (rv, av), cnt in sorted(c.items()):
                        rows.append(dict(trade_day=day, split=sname, reading=reading, reading_value=rv, against=aname, against_value=av, trades=cnt))
    return rows


def lean(rows, days):
    """Each trade day's counts side by side: for each split, reading, reading value and what it is laid against, the counts of the against-values by day, the larger of
    them by day and whether it is the same on all three trade days (a tie or a missing day is said, not guessed)."""
    cells = collections.defaultdict(lambda: collections.defaultdict(dict))
    for r in rows:
        cells[(r["split"], r["reading"], r["reading_value"], r["against"])][r["trade_day"]][r["against_value"]] = int(r["trades"])
    out = []
    for key in sorted(cells):
        vals = sorted({v for d in cells[key].values() for v in d})
        row = dict(split=key[0], reading=key[1], reading_value=key[2], against=key[3], against_values="|".join(vals))
        larger = []
        for d in days:
            c = cells[key].get(d, {})
            row[f"counts_{d}"] = "|".join(str(c.get(v, 0)) for v in vals)
            top = max(c.values()) if c else 0
            best = [v for v in vals if c.get(v, 0) == top and top > 0]
            row[f"larger_{d}"] = "" if not best else best[0] if len(best) == 1 else "tie"
            larger.append(row[f"larger_{d}"])
        for d in days:
            row[f"trades_{d}"] = sum(int(x) for x in row[f"counts_{d}"].split("|"))
        few = any(row[f"trades_{d}"] < FLOOR * len(vals) for d in days)
        row["larger_the_same_on_all_three_days"] = ("not on all three trade days" if "" in larger else "too few to say" if few else "no: a tie" if "tie" in larger
                                                    else "yes" if len(set(larger)) == 1 else "no")
        out.append(row)
    return out


def _write(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(rows_root, out, days=DAYS):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    made, by_day = {}, {}
    for d in days:
        by_day[d] = read(rows_root / d)
        made[f"research-prebirth-trades-{d}.csv"] = _write(out / f"research-prebirth-trades-{d}.csv", by_day[d])
    rows = laying(by_day)
    made["research-prebirth-laid.csv"] = _write(out / "research-prebirth-laid.csv", rows)
    made["research-prebirth-lean.csv"] = _write(out / "research-prebirth-lean.csv", lean(rows, days))
    late = laying(by_day, afterwards=True)
    made["research-prebirth-laid-known-only-afterwards.csv"] = _write(out / "research-prebirth-laid-known-only-afterwards.csv", late)
    made["research-prebirth-lean-known-only-afterwards.csv"] = _write(out / "research-prebirth-lean-known-only-afterwards.csv", lean(late, days))
    (out / "research-prebirth-READ-FIRST-known-only-afterwards.txt").write_text("READ FIRST\n" + AFTERWARDS_FILE_NOTE + "\n")
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.rows_root, a.out).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
