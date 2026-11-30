"""MANY COLUMNS TAKEN TOGETHER, on a stretch of the kept table of step lines.

Greg, 2026-11-30: "Dipole is just a piece of the puzzle ... it's probably a multitude of columns on the excel sheet
happening at the same time to influence trades".

WHAT IT DOES. In each cell (kind of move, direction) the in-play readings of the step lines are taken TOGETHER, one
column after another, until the lines where the move went on and the lines where it ended stand apart (no joint
reading holds lines of both results) or no further column moves a line. The readings are those of
tools/decider/research_read.py (words, sides, signs) and the "which is larger" readings of
tools/decider/research_changes.py; a column that reads differently on more than half the cell's lines is a name of
the line and is not taken. At each turn the column taken is the one that leaves the fewest lines on the wrong side
(the first such in the table's own order).

WHAT IT IS NOT. It is not a rule and it finds no rule. With enough columns together ANY set of results can be parted,
real or not. So the SAME taking-together is made with the results slid along the cell's lines in time, each slide its
own count: how many columns it takes, how many lines are left. Only where the real results part with FEWER columns
than the slid ones do the columns together say something about this cell; and what they say is then a lead whose
mechanism is named and whose test is different data.

Nothing under `after.` is read but `after.steps_left` as the result. The line set apart is in no cell. PROVISIONAL AND
GROSS. Stored files only.

    python3 -m tools.decider.research_together --table <parquet> --from-ns <ns> --to-ns <ns> --out <folder> --name <name>
"""
import argparse
import json
import os

import numpy as np

from tools.decider import research_changes as rc
from tools.decider import research_read as rr


def _take(codes, labels):
    """Columns taken one after another. Returns (indices taken, lines left on the wrong side)."""
    on = labels.astype(bool)
    joint = np.zeros(codes.shape[1], dtype=np.int64)
    wrong = int(min(on.sum(), (~on).sum()))
    taken = []
    while wrong > 0:
        best, best_wrong, best_joint = None, wrong, None
        for j in range(codes.shape[0]):
            if j in taken:
                continue
            _u, cand = np.unique(joint * (int(codes[j].max()) + 1) + codes[j], return_inverse=True)
            k = int(cand.max()) + 1
            w = int(np.minimum(np.bincount(cand[on], minlength=k), np.bincount(cand[~on], minlength=k)).sum())
            if w < best_wrong:
                best, best_wrong, best_joint = j, w, cand
        if best is None:
            break
        taken.append(best)
        joint, wrong = best_joint, best_wrong
    return taken, wrong


def together(table_path, from_ns, to_ns):
    res = rr.read(table_path, from_ns, to_ns)
    ch = rc.changes(table_path, from_ns, to_ns)
    lines = res["lines"]
    readings = {name: r for name, _as, r in res["laid"]}
    for name, r in ch["readings"].items():
        if name.startswith("which is larger"):
            readings[name] = r
    names = list(readings)
    groups = []
    for cell in rr.cells(lines):
        members = [k for k, r in enumerate(lines) if (r["kind"], r["direction"]) == cell and r["outcome"] != rr.APART]
        labels = np.array([1 if lines[k]["outcome"] == rr.WENT_ON else 0 for k in members])
        rows, kept, left_out = [], [], []
        for name in names:
            seen = {}
            code = [seen.setdefault(readings[name][k], len(seen)) for k in members]
            if 2 <= len(seen) <= len(members) // 2:
                rows.append(code)
                kept.append(name)
            else:
                left_out.append(dict(column=name, readings_in_the_group=len(seen),
                                     why="one reading only in the group" if len(seen) < 2 else
                                     "a name of the line: more readings than half the group's lines"))
        codes = np.array(rows, dtype=np.int64)
        taken, wrong = _take(codes, labels)
        slides = []
        for s in range(1, len(members)):
            slid = np.roll(labels, s)
            t, w = _take(codes, slid)
            slides.append(dict(slide=s, same_as_the_real_results=bool((slid == labels).all()), columns_taken=len(t),
                               lines_left_on_the_wrong_side=w))
        groups.append(dict(group="%s, %s" % cell, kind=cell[0], direction=cell[1],
                           went_on=[lines[k]["line"] for k in members if lines[k]["outcome"] == rr.WENT_ON],
                           ended=[lines[k]["line"] for k in members if lines[k]["outcome"] == rr.ENDED],
                           columns_that_say_something=len(kept), columns_left_out=left_out, columns_taken=[kept[j] for j in taken],
                           lines_left_on_the_wrong_side=wrong, slides=slides))
    return dict(lines=lines, readings=readings, groups=groups)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--table", required=True)
    ap.add_argument("--from-ns", type=int, required=True)
    ap.add_argument("--to-ns", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True)
    a = ap.parse_args(argv)
    res = together(a.table, a.from_ns, a.to_ns)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "RESEARCH_TOGETHER_COUNTS_%s.json" % a.name), "w") as f:
        json.dump(dict(what="many columns taken together on the step lines; PROVISIONAL AND GROSS; counts only; no rule",
                       from_ns=a.from_ns, to_ns=a.to_ns, groups=res["groups"]), f, indent=1)
        f.write("\n")
    for g in res["groups"]:
        s = [x for x in g["slides"] if not x["same_as_the_real_results"]]    # a slide equal to the real results is no slide
        parted = [x["columns_taken"] for x in s if x["lines_left_on_the_wrong_side"] == 0]
        print("%-28s on %2d ended %2d | of %3d columns, %d taken together leave %d lines on the wrong side | slides: %d of %d part; "
              "columns taken by those %s; fewer than the real: %d, the same: %d, more: %d" % (
                  g["group"], len(g["went_on"]), len(g["ended"]), g["columns_that_say_something"], len(g["columns_taken"]),
                  g["lines_left_on_the_wrong_side"], len(parted), len(s),
                  ("%d..%d" % (min(parted), max(parted))) if parted else "-",
                  sum(x < len(g["columns_taken"]) for x in parted), sum(x == len(g["columns_taken"]) for x in parted),
                  sum(x > len(g["columns_taken"]) for x in parted)))
        print("      taken, in turn: " + " + ".join(g["columns_taken"]))


if __name__ == "__main__":
    main()
