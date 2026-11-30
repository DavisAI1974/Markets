"""The read of WHAT CHANGES AT THE TICK, on a stretch of the kept table of step lines (the further read's lead).

Greg, 2026-11-30: "There's something different that makes a different result". The further read
(tools/decider/research_split.py) showed that no standing reading and no one amount parts the step where a move went
on from the step where it ended: the two stand ticks apart in the same surroundings. So two kinds of reading that are
made AT the tick are laid here, each from in-play columns only, with no cut-off and no figure:

- WHICH IS LARGER, for every pair of amounts that are the two sides of one thing at the tick (a column and the column
  whose name is the same with bid and ask, buy and sell, or bought and sold changed over): "the first larger", "the
  second larger" or "the same".
- THE CHANGE SINCE THE MOVE'S STEP BEFORE, for every amount: "rose", "fell" or "the same" against the same column on the
  step line of the SAME move one step earlier. A move's first step has no step before; a later step whose step before
  lies outside the stretch has none either (the held-back is not opened). Both read "(the move's first step)".

GROUPS: each cell whole (kind of move, direction), and in each cell the steps after the first. On each group every
such reading is laid against whether the move went on or ended there (`after.steps_left`, afterwards only). Named, in
the columns' own order: each reading that parts the two results, and each that leaves two lines or fewer on the wrong
side (the lines named in the laid file, to be looked at one by one). Beside each group the same counts with the
results slid along the lines in time, each slide its own count: a clean split found among many columns is no answer
without its mechanism. The line set apart is in no group. Nothing is averaged or ranked. PROVISIONAL AND GROSS.

    python3 -m tools.decider.research_changes --table <parquet> --from-ns <ns> --to-ns <ns> --out <folder> --name <name>
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from tools.decider import research_read as rr

FIRST = "(the move's first step)"
SWAPS = (("bid", "ask"), ("buy", "sell"), ("bought", "sold"))


def _other_side(name):
    """The column name with the first side word changed over to its other side, or None when it holds none."""
    parts = re.split(r"([._-])", name)
    for i, p in enumerate(parts):
        for a, b in SWAPS:
            if p == a:
                return "".join(parts[:i] + [b] + parts[i + 1:])
    return None


def _wrong_side(codes, labels):
    """For each reading column (a row of codes): the lines left on the wrong side when each reading goes to the result
    most of its lines have (0: it parts the two results)."""
    k = int(codes.max()) + 1
    out = np.zeros(codes.shape[0], dtype=np.int64)
    on = labels.astype(bool)
    for j in range(codes.shape[0]):
        a = np.bincount(codes[j][on], minlength=k)
        b = np.bincount(codes[j][~on], minlength=k)
        out[j] = np.minimum(a, b).sum()
    return out


def changes(table_path, from_ns, to_ns):
    table = pq.read_table(table_path, filters=[(rr.KNOWN, ">=", from_ns), (rr.KNOWN, "<", to_ns)])
    n = table.num_rows
    col = {name: table.column(name).to_pylist() for name in (rr.KNOWN, rr.POSITION, rr.KIND, rr.START, rr.DIRECTION, rr.STEP, rr.LEFT)}
    order = sorted(range(n), key=lambda i: (col[rr.KNOWN][i], col[rr.POSITION][i], col[rr.KIND][i]))
    ended_moves = {(col[rr.KIND][i], col[rr.START][i], col[rr.DIRECTION][i]) for i in range(n) if col[rr.LEFT][i] == 0}
    lines, at = [], {}
    for number, i in enumerate(order, 1):
        move = (col[rr.KIND][i], col[rr.START][i], col[rr.DIRECTION][i])
        outcome = rr.ENDED if col[rr.LEFT][i] == 0 else (rr.WENT_ON if move in ended_moves else rr.APART)
        lines.append(dict(line=number, kind=move[0], direction=move[2], move_start_position=move[1],
                          step=col[rr.STEP][i], outcome=outcome))
        at[move + (col[rr.STEP][i],)] = number - 1
    before = [at.get((r["kind"], r["move_start_position"], r["direction"], r["step"] - 1)) for r in lines]
    no_step_before = [r["line"] for r, b in zip(lines, before) if r["step"] >= 2 and b is None]
    amounts = {}
    for field in table.schema:
        if field.name.startswith(rr.AFTER) or not (pa.types.is_integer(field.type) or pa.types.is_floating(field.type)):
            continue
        raw = table.column(field.name).to_pylist()
        vals = [raw[i] for i in order]
        if any(v is not None for v in vals):
            amounts[field.name] = vals
    readings, pairs = {}, []
    for name in amounts:
        other = _other_side(name)
        if other in amounts and (other, name) not in pairs:
            pairs.append((name, other))
            a, b = amounts[name], amounts[other]
            readings["which is larger: %s against %s" % (name, other)] = [
                rr.NONE if x is None or y is None else ("the first larger" if x > y else "the second larger" if x < y else "the same")
                for x, y in zip(a, b)]
    for name, vals in amounts.items():
        r = []
        for k, v in enumerate(vals):
            b = before[k]
            if b is None:
                r.append(FIRST)
            elif v is None or vals[b] is None:
                r.append(rr.NONE)
            else:
                r.append("rose" if v > vals[b] else "fell" if v < vals[b] else "the same")
        readings["change since the move's step before: %s" % name] = r
    names = list(readings)
    larger = [x for x in names if x.startswith("which is larger")]
    change = [x for x in names if x.startswith("change since")]
    groups = []
    for cell in rr.cells(lines):
        in_cell = [k for k, r in enumerate(lines) if (r["kind"], r["direction"]) == cell and r["outcome"] != rr.APART]
        for of, members, laid in (("the cell whole", in_cell, larger),
                                  ("the steps after the first", [k for k in in_cell if before[k] is not None], larger + change)):
            on = [lines[k]["line"] for k in members if lines[k]["outcome"] == rr.WENT_ON]
            ended = [lines[k]["line"] for k in members if lines[k]["outcome"] == rr.ENDED]
            if not on or not ended:
                continue
            labels = np.array([1 if lines[k]["outcome"] == rr.WENT_ON else 0 for k in members])
            codes = np.zeros((len(laid), len(members)), dtype=np.int64)
            for j, name in enumerate(laid):
                seen = {}
                for i, k in enumerate(members):
                    codes[j, i] = seen.setdefault(readings[name][k], len(seen))
            says = np.array([len(set(codes[j])) > 1 for j in range(len(laid))])
            wrong = _wrong_side(codes, labels)
            slides = []
            for s in range(1, len(members)):
                slid = np.roll(labels, s)
                w = _wrong_side(codes, slid)
                slides.append(dict(slide=s, same_as_the_real_results=bool((slid == labels).all()),
                                   lines_whose_result_moved=int((slid != labels).sum()), part=int(((w == 0) & says).sum()), one_line_wrong=int(((w == 1) & says).sum()),
                                   two_lines_wrong=int(((w == 2) & says).sum())))
            groups.append(dict(
                group="%s, %s | %s" % (cell[0], cell[1], of), kind=cell[0], direction=cell[1], of=of, went_on=on, ended=ended,
                readings_laid=len(laid), readings_that_say_more_than_one_thing=int(says.sum()),
                columns_with_two_lines_or_fewer_on_the_wrong_side=[(name, int(x)) for name, x, y in zip(laid, wrong, says) if y and x <= 2],
                slides=slides, laid=laid))
    return dict(lines=lines, readings=readings, pairs=pairs, groups=groups, amounts=len(amounts),
                no_step_before_in_the_stretch=no_step_before)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write(res, out, name, table_path, from_ns, to_ns):
    os.makedirs(out, exist_ok=True)
    number = [r["line"] for r in res["lines"]]
    p = os.path.join(out, "RESEARCH_CHANGES_LAID_%s.csv.gz" % name)
    with gzip.GzipFile(p, "wb", mtime=0) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        w = csv.writer(text, lineterminator="\n")
        w.writerow(["group", "reading_made_at_the_tick", "reading", "lines_went_on", "lines_ended_there",
                    "the_lines_that_went_on", "the_lines_that_ended_there"])
        for g in res["groups"]:
            on, ended = set(g["went_on"]), set(g["ended"])
            for col in g["laid"]:
                per = {}
                for line, reading in zip(number, res["readings"][col]):
                    if line in on or line in ended:
                        per.setdefault(reading, ([], []))[0 if line in on else 1].append(line)
                for reading in sorted(per):
                    a, b = per[reading]
                    w.writerow([g["group"], col, reading, len(a), len(b), " ".join(map(str, a)), " ".join(map(str, b))])
        text.flush()
    counts = dict(
        what="the read of what changes at the tick; PROVISIONAL AND GROSS; counts only",
        table=dict(file=os.path.basename(table_path), bytes=os.path.getsize(table_path), sha256=_sha256(table_path)),
        from_ns=from_ns, to_ns=to_ns, amounts_in_play=res["amounts"], pairs_of_two_sides=len(res["pairs"]),
        later_steps_whose_step_before_is_outside_the_stretch=res["no_step_before_in_the_stretch"],
        groups=[{k: v for k, v in g.items() if k != "laid"} for g in res["groups"]],
        files=dict(laid=dict(file=os.path.basename(p), bytes=os.path.getsize(p), sha256=_sha256(p))))
    q = os.path.join(out, "RESEARCH_CHANGES_COUNTS_%s.json" % name)
    with open(q, "w") as f:
        json.dump(counts, f, indent=1)
        f.write("\n")
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--table", required=True)
    ap.add_argument("--from-ns", type=int, required=True)
    ap.add_argument("--to-ns", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True)
    a = ap.parse_args(argv)
    c = write(changes(a.table, a.from_ns, a.to_ns), a.out, a.name, a.table, a.from_ns, a.to_ns)
    print("amounts in play", c["amounts_in_play"], "| pairs of two sides", c["pairs_of_two_sides"],
          "| later steps with no step before in the stretch", c["later_steps_whose_step_before_is_outside_the_stretch"])
    for g in c["groups"]:
        got = g["columns_with_two_lines_or_fewer_on_the_wrong_side"]
        s = [x for x in g["slides"] if not x["same_as_the_real_results"]]    # a slide equal to the real results is no slide
        if not s:
            print("%-48s every slide comes out equal to the real results: none is counted" % g["group"])
            continue
        print("%-48s on %2d ended %2d | laid %3d, say something %3d | part %d, one line wrong %d, two %d | slides: part %d..%d, one %d..%d, two %d..%d" % (
            g["group"], len(g["went_on"]), len(g["ended"]), g["readings_laid"], g["readings_that_say_more_than_one_thing"],
            sum(x == 0 for _n, x in got), sum(x == 1 for _n, x in got), sum(x == 2 for _n, x in got),
            min(x["part"] for x in s), max(x["part"] for x in s), min(x["one_line_wrong"] for x in s),
            max(x["one_line_wrong"] for x in s), min(x["two_lines_wrong"] for x in s), max(x["two_lines_wrong"] for x in s)))


if __name__ == "__main__":
    main()
