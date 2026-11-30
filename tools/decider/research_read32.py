"""THE 32-LIST PIECES READ ACROSS THE THREE TRADE DAYS (ticket 48, run 470 P3): the kept program of the main session's scratch read
(`scratch-read32b.py`), and what the rule readings' change (P2) moves.

It reads, for each trade day, `afterwards/combine/research-combine-order-<base>-<day>.csv` (the order of the second pieces, one line a
reading, by length measure and direction) and `research-combine-laid-<base>-from-<found>-on-<day>.csv` (the first twenty and the 32 list
of another trade day's order, counted on this trade day). For each base, direction and length measure it gives each reading of the 32
list's block (block 1) that moves an exception on at least one trade day: the exceptions it moves of the exceptions on EACH trade day and
its place there (overall, and in the block), and, for EACH of the six ordered pairs of trade days (found on one, laid on the other) ON ITS
OWN ROW, the joint values leaning the same way, the other way, and with no lean or absent. Nothing is added across the pairs, the trade
days or the bases; `moves_on_all_three_days` says which readings the scratch read listed (it listed only those).

THE P2 READ (`--p2-moves`): the CX rules whose condition holds at no trade's start on a trade day (read from the stored
`research-combine-pieces-<day>.parquet`: the rule's words there are only `not` and `cannot`), and for each such rule's reading the place and the
exceptions it moved in each stored order, so what the change (listed with its words, no place in the order) moves is counted, one line each.

Stored files only. PROVISIONAL AND GROSS. Nothing is written inside the daily files' folders.

    python3 -m tools.decider.research_read32 --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import csv
import glob
import itertools
import os
from pathlib import Path

import pyarrow.parquet as pq

from root import checks

DAYS = ("20231002", "20231003", "20231017")
MEASURES = ("ticks", "trades", "seconds")
DIRECTIONS = ("up", "down")
THE_32_BLOCK = "the 32 list"
SAME, OTHER = "the same way", "the other way"
RULE_PREFIX, RULE_AT = "rule CX", ("its condition holds at this tick", "its condition worked over this tick")


def _folder(rows_root, day):
    return Path(rows_root) / day / "afterwards" / "combine"


def bases_of(rows_root, days=DAYS):
    """The bases whose order file is stored on every one of the trade days."""
    found = [{os.path.basename(f).split("order-")[1].rsplit("-", 1)[0]
              for f in glob.glob(str(_folder(rows_root, d) / "research-combine-order-*.csv"))} for d in days]
    return sorted(set.intersection(*found))


def bases_missing(rows_root, days=DAYS):
    """base -> the trade days whose order file for it is not stored, for every base stored on at least one of the days (such a base is not read)."""
    have = {d: {os.path.basename(f).split("order-")[1].rsplit("-", 1)[0] for f in glob.glob(str(_folder(rows_root, d) / "research-combine-order-*.csv"))} for d in days}
    return {b: [d for d in days if b not in have[d]] for b in sorted(set().union(*have.values())) if any(b not in have[d] for d in days)}


def load_order(rows_root, day, base):
    """(length measure, direction) -> reading -> its line, for the readings that have a place; and the readings listed without one."""
    placed, unplaced = {}, {}
    with open(_folder(rows_root, day) / f"research-combine-order-{base}-{day}.csv", newline="") as fh:
        for x in csv.DictReader(fh):
            if x.get("listed_without_a_place_because"):
                unplaced.setdefault((x["length_measure"], x["direction"]), {})[x["reading"]] = x["listed_without_a_place_because"]
            else:
                placed.setdefault((x["length_measure"], x["direction"]), {})[x["reading"]] = x
    return placed, unplaced


def load_laid(rows_root, base, days=DAYS):
    """(length measure, direction, reading) -> (found_on, laid_on) -> [same way, other way, no lean or absent], the 32 list's lines only."""
    out = {}
    for here in days:
        for f in sorted(glob.glob(str(_folder(rows_root, here) / f"research-combine-laid-{base}-from-*-on-{here}.csv"))):
            with open(f, newline="") as fh:
                for x in csv.DictReader(fh):
                    if x["block"] != THE_32_BLOCK:
                        continue
                    i = 0 if x["word"] == SAME else 1 if x["word"] == OTHER else 2
                    out.setdefault((x["length_measure"], x["direction"], x["reading"]), {}).setdefault((x["found_on"], here), [0, 0, 0])[i] += 1
    return out


def pairs_of(days=DAYS):
    return [(a, b) for a, b in itertools.permutations(days, 2)]


def read(rows_root, days=DAYS):
    """The rows of the kept read: one line for each base, direction, length measure and 32-list reading that moves an exception on a day."""
    rows = []
    for base in bases_of(rows_root, days):
        order = {d: load_order(rows_root, d, base) for d in days}
        laid = load_laid(rows_root, base, days)
        for direction in DIRECTIONS:
            for measure in MEASURES:
                key = (measure, direction)
                names = {n for d in days for n, x in order[d][0].get(key, {}).items() if x["block"].startswith("1") and int(x["exceptions_moved"]) > 0}
                first = {d: next(iter(order[d][0].get(key, {}).values()), None) for d in days}
                for name in sorted(names):
                    row = dict(base=base, direction=direction, length_measure=measure, reading=name)
                    mine = {d: order[d][0].get(key, {}).get(name) for d in days}
                    for d in days:
                        row[f"exceptions_{d}"] = first[d]["exceptions"] if first[d] else ""
                        row[f"moved_{d}"] = mine[d]["exceptions_moved"] if mine[d] else ""
                        row[f"place_overall_{d}"] = mine[d]["place_overall"] if mine[d] else ""
                        row[f"place_in_block_{d}"] = mine[d]["place_in_block"] if mine[d] else ""
                        row[f"listed_without_a_place_{d}"] = order[d][1].get(key, {}).get(name, "")
                    row["moves_on_all_three_days"] = "yes" if all(mine[d] and int(mine[d]["exceptions_moved"]) > 0 for d in days) else "no"
                    got = laid.get((measure, direction, name), {})
                    for a, b in pairs_of(days):
                        w = got.get((a, b))
                        for j, word in enumerate(("same_way", "other_way", "no_lean_or_absent")):
                            row[f"found_{a}_laid_{b}_{word}"] = w[j] if w else ""
                    rows.append(row)
    return rows


def fields(days=DAYS):
    f = ["base", "direction", "length_measure", "reading"]
    for d in days:
        f += [f"exceptions_{d}", f"moved_{d}", f"place_overall_{d}", f"place_in_block_{d}", f"listed_without_a_place_{d}"]
    f.append("moves_on_all_three_days")
    for a, b in pairs_of(days):
        f += [f"found_{a}_laid_{b}_{w}" for w in ("same_way", "other_way", "no_lean_or_absent")]
    return f


def rules_that_never_hold(rows_root, days=DAYS):
    """day -> {rule reading name: dict(trades, words counted)} for the CX rules whose words at the trade starts hold neither buy nor sell."""
    out = {}
    for d in days:
        path = _folder(rows_root, d) / f"research-combine-pieces-{d}.parquet"
        names = [n for n in pq.read_schema(path).names if n.startswith(RULE_PREFIX) and any(a in n for a in RULE_AT) and not n.endswith("| relative to the trade")]
        t = pq.read_table(path, columns=names)
        out[d] = {}
        for n in names:
            words = t.column(n).to_pylist()
            count = {}
            for w in words:
                count[w] = count.get(w, 0) + 1
            if not {"buy", "sell"} & set(count):
                out[d][n] = dict(trades=len(words), words=count)
    return out


def p2_moves(rows_root, days=DAYS):
    """One line for each trade day, rule reading that holds at no trade's start, base, direction and length measure: its stored place and
    the exceptions it moved there (the places the change takes away from the order)."""
    never = rules_that_never_hold(rows_root, days)
    rows = []
    for d in days:
        for name, what in sorted(never[d].items()):
            for base in bases_of(rows_root, days):
                placed, _u = load_order(rows_root, d, base)
                for direction in DIRECTIONS:
                    for measure in MEASURES:
                        for nm in (name, name + " | relative to the trade"):
                            x = placed.get((measure, direction), {}).get(nm)
                            if x is None:
                                continue
                            rows.append(dict(trade_day=d, reading=nm, trades=what["trades"], words_at_the_trade_starts=repr(what["words"]), base=base,
                                             direction=direction, length_measure=measure, place_overall=x["place_overall"], block=x["block"],
                                             place_in_block=x["place_in_block"], exceptions_moved=x["exceptions_moved"], exceptions=x["exceptions"],
                                             listed_first_twenty_overall=x["listed_first_twenty_overall"]))
    return rows


P2_FIELDS = ["trade_day", "reading", "trades", "words_at_the_trade_starts", "base", "direction", "length_measure", "place_overall", "block",
             "place_in_block", "exceptions_moved", "exceptions", "listed_first_twenty_overall"]


def _write(path, names, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, names, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(rows_root, out, days=DAYS, p2=False):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root != out and rows_root not in out.parents, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    made = {}
    p = out / "research-read32-across-days.csv"
    made[p.name] = _write(p, fields(days), read(rows_root, days))
    p = out / "research-read32-bases-not-read.csv"                # a base not stored on all three trade days is named, with the days it is missing on
    made[p.name] = _write(p, ["base", "missing_on_trade_days"], [dict(base=b, missing_on_trade_days=" ".join(d)) for b, d in bases_missing(rows_root, days).items()])
    if p2:
        p = out / "research-read32-p2-moves.csv"
        made[p.name] = _write(p, P2_FIELDS, p2_moves(rows_root, days))
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    ap.add_argument("--p2-moves", action="store_true")
    a = ap.parse_args(argv)
    for name, n in run(a.rows_root, a.out, p2=a.p2_moves).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
