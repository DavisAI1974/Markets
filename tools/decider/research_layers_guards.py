"""THE GUARDS BESIDE THE LAYING (ticket 48, run 916, point L3; step 12 and step 8 of THE_RESEARCH_PROCESS_COMBINING_20261130.md). Research only.

The laying of `research_layers_laid.py` finds, for a cell, readings of the layers that differ between the trade days where it moves the split one way and the trade days where it moves it
the other. A clean difference found among many thousands of readings is no answer by itself. These are the guards beside it, each its own table, counts only, nothing ranked:

1. THE SAME LAYING ON RESULTS SLID ALONG IN TIME (`research-layers-slid.csv`, `research-layers-slid-words.csv`): the results (the thirds by length) of the trades of each direction are moved along
   in time order by a share of the direction's trades (`--slides` evenly spaced slides, slide 0 being the real results), each slide its own count; the cells stay the cells (their trades are the
   same trades), the cell's word for each trade day is made again from the slid thirds, and the whole laying is made again. For each slide: how many cell-and-trade-day words are toward the shortest, the longest,
   no move, too few to say; and, for every pair of trade days (found, here), how many of the laid values came out with each code of the laying (CODES of research_layers_laid). A difference that comes out as
   often on slid results as on the real ones is not evidence of anything; the real counts stand beside the slid ones and no word is made of the two. A slide that leaves every result as it was is said
   (`equal_to_the_real_results`).
2. WHAT IS TRUE BY CONSTRUCTION (`research-layers-by-construction.csv`): every reading with the reasons, by its name, why it can part the thirds without telling anything about the market:
   the stored program ends its trades on turns of the 20-second line and by a wait counted in seconds, and starts them by its 60-second lean; a length in seconds is partly set by that wait and the clock; the stretch since the trade
   before ended is empty for the trades that begin where the one before ended; the book's totals, the best level and the MBO counts at the tick are the same rows counted three ways; a figure that stands once for a trade day can only tell
   the three trade days apart. The reasons are said by name patterns (`REASONS`); a reading with none named says `none named`; nothing is removed.
3. A READING THAT IS ANOTHER'S OWN FACT AGAIN (`research-layers-own-facts.csv`): readings that are made from the same messages counted another way are laid side by side on every trade of every trade day
   (the same, or not); where they are the same on every trade the second is named as the first's own fact (the laying's `same_fact_as` names identical readings too). The counts of slide tables count a reading once:
   a reading named `same_fact_as` another is left out of the slide counts (never out of the laid tables) and the number left out is said.

    python3 -m tools.decider.research_layers_guards --rows-root /home/user/out/rows --layers <L1 folder> --out <a folder> [--slides 6] [--cells N]
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import resource
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from tools.decider import research_layers_laid as lay

DAYS = lay.DAYS
REASONS = (
    ("span since_trade_before_ended", "the stretch since the trade before ended is empty for a trade that begins where the one before ended (the program starts a trade at the next fill after an ending); its length is the program's own gap"),
    ("trade_before_had_ended_by_the_tick", "whether the trade before had ended is the program's own ending again"),
    ("gap_seconds_since_trade_before_ended", "the program's own gap between two trades"),
    ("clock_", "the program ends a trade by a wait counted in seconds and on turns of the 20-second line, so a length in seconds follows the clock partly by construction"),
    ("calendar_seconds_", "a schedule of the trade day (the settlement window), not a market reading"),
    ("calendar_", "the calendar: one value for a whole trade day, or the clock again"),
    ("outside once | ", "stands once for the whole trade day: it can tell the three trade days apart and no more"),
    ("calc-book_totals", "a running total of the same messages that the MBO counts of the span count another way (see the own-facts table)"),
    ("mbo | ", "the same messages as the book's own totals and the calculations' running totals, counted by action, side and place"),
    ("book | ", "the book at the tick is the rows carried through the book: its totals and the best level are the rows' own columns counted another way"),
    ("book_", "the totals of the carried book are the sums of its levels (own-facts table)"),
    ("calc-quote_runs", "the stored quote run under way at the tick: the program's start rule and its turns read the same quote"),
    ("calc-turn_peaks", "the run of trades on one side at the tick: the 20-second line's own input"),
    ("calc-resting-facts", "a stored fact line about orders that rested at an earlier turn: the turns are the line's own"),
    ("span ", "the length of the stretch is made from the same ticks as the counts over it"),
)


def reasons_of(name):
    return "; ".join(r for p, r in REASONS if name.startswith(p)) or "none named"


def own_facts(days, R):
    """Pairs of readings made from the same messages another way, laid on every trade with a line: (first, second, trades the same, trades not the same)."""
    out = []
    for d in DAYS:
        D = days[d]
        w = D.wide.set_index("trade")
        b = D.book
        for side, word in (("B", "bid"), ("A", "ask")):
            s = b[b.side == side].groupby("trade")["size"].sum()
            o = b[b.side == side].groupby("trade")["orders"].sum()
            lv = b[b.side == side].groupby("trade")["level"].count()
            for first, second, ser in ((f"book_{word}_size_total", f"sum of `book | {side} | level n | size`", s), (f"book_{word}_levels", f"count of `book | {side} | level n | size` lines", lv)):
                col = w[first]
                out.append(dict(trade_day=d, first=first, second=second, trades_the_same=int((col == ser.reindex(col.index)).sum()), trades_not_the_same=int((col != ser.reindex(col.index)).sum())))
        m = D.mbo
        for span in ("since_trade_before_ended", "last_20s", "last_60s", "last_50_ticks", "last_100_ticks", "last_200_ticks", "last_400_ticks", "last_800_ticks"):
            for word, side in (("bid", "B"), ("ask", "A")):
                for field, act, what in (("added", "A", ("joined",)), ("pulled", "C", ("left by cancel",))):
                    first = f"calc-book_totals.{word}_{field} | change over {span}"
                    if first not in w.columns:
                        out.append(dict(trade_day=d, first=first, second=f"mbo | {span} | {act} {side} (all places) {what[0]} | size", trades_the_same=None, trades_not_the_same=None,
                                        skipped_because=f"`{first}` is not a column of this trade day's lines"))
                        continue
                    sel = m[(m.span == span) & (m.action == act) & (m.side == side) & (m.what_happened.isin(what))].groupby("trade")["size"].sum()
                    ser = sel.reindex(w.index).fillna(0.0)
                    col = w[first].fillna(0.0)
                    out.append(dict(trade_day=d, first=first, second=f"mbo | {span} | {act} {side} (all places) {what[0]} | size", trades_the_same=int((col == ser).sum()), trades_not_the_same=int((col != ser).sum())))
    return out


def slide_counts(eng, thirds, mask_a, mask_w):
    """For one set of thirds: the cells' words and the codes of every pair, over the readings that are not another reading's own fact again."""
    words = collections.Counter()
    codes = collections.Counter()
    applies = collections.Counter()
    for c in eng.cells.itertuples():
        w, idx, cA, cW, nol, codesA, codesW = eng.lay_cell(c, thirds)
        for d in DAYS:
            words[(d, w[d])] += 1
        for pair, ca in codesA.items():
            applies[(pair, "applies" if (w[pair[0]] in lay.MOVES and w[pair[1]] in lay.MOVES and w[pair[0]] != w[pair[1]]) else "does not apply")] += 1
            vals, n = np.unique(ca[:, mask_a], return_counts=True)
            for v, k in zip(vals, n):
                codes[("amount", pair, int(v))] += int(k)
            if len(codesW[pair]):
                allw = np.concatenate([x for j, x in enumerate(codesW[pair]) if mask_w[j]]) if mask_w.any() else np.array([], np.int8)
                vals, n = np.unique(allw, return_counts=True)
                for v, k in zip(vals, n):
                    codes[("word", pair, int(v))] += int(k)
    return words, codes, applies


def run(rows_root, layers, out, slides=6, only_cells=None):
    from tools.decider import research_layers as rl
    rl.refuse_unseen(DAYS)
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    if rows_root in out.parents or out == rows_root:
        raise ValueError(f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    cells = lay.select_cells(rows_root / DAYS[0] / "afterwards" / "prebirth-combine" / "research-prebirth-combine-cells-by-trade-day.csv")
    if only_cells is not None:
        cells = cells.iloc[:only_cells]
    days = {d: lay.Day(rows_root, layers, d) for d in DAYS}
    R = lay.Readings(days)
    eng = lay.Engine(days, R, cells)
    mask_a = np.array([n not in R.same_fact_as for n in R.amount])
    mask_w = np.array([n not in R.same_fact_as for n in R.word])
    shifts = [0.0] + [k / (slides + 1) for k in range(1, slides + 1)]
    wrows, crows, equal = [], [], {}
    real = eng.real_thirds()
    for s, share in enumerate(shifts):
        thirds = real if s == 0 else eng.slid_thirds(share)
        same = all(bool((thirds[d][m] == real[d][m]).all()) for d in DAYS for m in real[d])
        equal[s] = same
        words, codes, applies = slide_counts(eng, thirds, mask_a, mask_w)
        for (d, w), n in sorted(words.items()):
            wrows.append(dict(slide=s, shift_share_of_the_direction_trades=share, trade_day=d, cell_word=w, cells=n, equal_to_the_real_results="yes: this is not a slide" if (s and same) else ("the real results" if s == 0 else "no")))
        for (kind, pair, code), n in sorted(codes.items()):
            crows.append(dict(slide=s, shift_share_of_the_direction_trades=share, kind=kind, found=pair[0], here=pair[1], code=code, meaning=lay.CODES.get(code, ""), laid_values=n))
        for (pair, ap), n in sorted(applies.items()):
            crows.append(dict(slide=s, shift_share_of_the_direction_trades=share, kind="cells whose words differ on this pair" if ap == "applies" else "cells whose words do not differ on this pair",
                              found=pair[0], here=pair[1], code="", meaning="", laid_values=n))
    _csv(out / "research-layers-slid.csv", crows)
    _csv(out / "research-layers-slid-words.csv", wrows)
    _csv(out / "research-layers-by-construction.csv", [dict(reading=n, reading_number=j, true_by_construction=reasons_of(n), same_fact_as=R.same_fact_as.get(n, "")) for j, n in enumerate(R.names)])
    facts = own_facts(days, R)
    skipped = sum(1 for f in facts if f.get("skipped_because"))
    _csv(out / "research-layers-own-facts.csv", facts)
    (out / "research-layers-guards-READ-FIRST.txt").write_text(
        "READ FIRST (research-layers-guards)\n"
        "1. the stored program ends its trades on turns of the 20-second line and by a wait counted in seconds, and starts them by its 60-second lean: a length in seconds, the clock, the line and the quote runs are partly set by that rule\n"
        "2. the slides: the same laying on results moved along in time (slide 0 is the real results); a slide that leaves every result as it was is named and is no slide\n"
        "3. a reading that is another's own fact again is named (same_fact_as, own-facts) and left out of the slide counts, never out of the laid tables\n"
        "4. no ranking, no verdict word; counts only; PROVISIONAL AND GROSS\n")
    receipt = dict(cells=len(cells), slides=slides, equal_to_the_real_results=equal, amount_readings=len(R.amount), amount_readings_left_out_as_the_same_fact=int((~mask_a).sum()),
                   word_readings=len(R.word), word_readings_left_out_as_the_same_fact=int((~mask_w).sum()), own_fact_pairs_laid=len(facts) - skipped, own_fact_pairs_skipped=skipped,
                   peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    (out / "research-layers-guards-receipt.json").write_text(json.dumps(receipt, indent=1))
    return {"research-layers-slid.csv": len(crows), "research-layers-slid-words.csv": len(wrows), "research-layers-by-construction.csv": len(R.names), "research-layers-own-facts.csv": len(facts)}


def _csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(dict.fromkeys(k for r in rows for k in r)) if rows else ["empty"], restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--layers", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--slides", type=int, default=6)
    ap.add_argument("--cells", type=int, default=None, help="only the first N cells (a part run)")
    a = ap.parse_args(argv)
    for name, n in run(a.rows_root, a.layers, a.out, a.slides, a.cells).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
