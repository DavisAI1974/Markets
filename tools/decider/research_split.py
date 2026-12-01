"""The further read of a stretch of the kept table of step lines: WHAT DIFFERS where the same reading has both results.

Greg, 2026-11-30: "when we have multiple results for similar data, this is when we do further research to see why it
does one thing sometimes and something else a different time. We have all of these layers of data to use. The answers
are in there somewhere. Those aren't random occasions. There's something different that makes a different result".

WHAT IT DOES. A GROUP is a set of step lines that share a cell (kind of move, direction) and, where a base column is
named, the same reading of that column, and that holds BOTH results (lines where the move went on and lines where it
ended there). Each cell whole is a group too. On each group every other IN-PLAY column of the table is laid:
- a column that holds a word, a side or a sign: each of its readings with the lines of each result (as
  tools/decider/research_read.py reads it);
- a column that holds one AMOUNT at the tick (a number): each line's own value; no cut-off is chosen: it is only
  said whether every went-on line stands above every ended line, or every one below.
A column PARTS THE TWO RESULTS in a group when no reading of it holds lines of both results (or, for an amount, when
the two results' values do not overlap). Such a column is named, in the table's own order, with nothing ranked.

AND BESIDE EACH GROUP, SO THAT A CLEAN SPLIT AMONG MANY COLUMNS IS NOT TAKEN FOR AN ANSWER: the results are slid along the
group's lines in time order (the first result moved to the second line, and so on, each slide its own count, nothing
averaged), and it is counted how many columns part the two results under each slide. Where as many columns part the
slid results as the real ones, parting alone says nothing: a column is used only with its mechanism named.

Nothing under `after.` is laid; `after.steps_left` is read as the result only. The line set apart is in no group.
PROVISIONAL AND GROSS. Stored files only. Nothing goes through the engine or the tape.

    python3 -m tools.decider.research_split --table <research-steps-YYYYMMDD.parquet> --from-ns <ns> --to-ns <ns> \
        --base <column> [--base <column> ...] --out <folder> --name <YYYYMMDD_HHMM_HHMM>
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from tools.decider import research_read as rr


PAIRS_FROM_LINES = 10


def _is_one_number(t):
    return pa.types.is_integer(t) or pa.types.is_floating(t)


def _parts_by_reading(codes, distinct, labels):
    """For each column (a row of codes): True when no reading holds lines of both results."""
    both = np.sort(codes * 2 + labels[None, :], axis=1)
    pairs = 1 + (np.diff(both, axis=1) != 0).sum(axis=1)
    return pairs == distinct


def _parts_by_amount(values, usable, labels):
    """For each column (a row of values): True when the two results' values do not overlap."""
    on = labels.astype(bool)[None, :]
    hi_on = np.where(on, values, -np.inf).max(axis=1)
    lo_on = np.where(on, values, np.inf).min(axis=1)
    hi_end = np.where(~on, values, -np.inf).max(axis=1)
    lo_end = np.where(~on, values, np.inf).min(axis=1)
    return usable & ((hi_on < lo_end) | (hi_end < lo_on))


def split(table_path, from_ns, to_ns, base_columns):
    res = rr.read(table_path, from_ns, to_ns)
    lines = res["lines"]
    table = pq.read_table(table_path, filters=[(rr.KNOWN, ">=", from_ns), (rr.KNOWN, "<", to_ns)])
    n = table.num_rows
    col = {name: table.column(name).to_pylist() for name in (rr.KNOWN, rr.POSITION, rr.KIND)}
    order = sorted(range(n), key=lambda i: (col[rr.KNOWN][i], col[rr.POSITION][i], col[rr.KIND][i]))
    readings = {name: r for name, _as, r in res["laid"]}
    read_as = {name: a for name, a, _r in res["laid"]}
    why_not = {d["column"]: d["why"] for d in res["dispositions"] if d["disposition"] == "not laid"}
    amounts, plan = {}, []
    for field in table.schema:
        name = field.name
        if name.startswith(rr.AFTER):
            continue
        hows = []
        if name in readings:
            hows.append("a reading")
        if _is_one_number(field.type):
            raw = table.column(name).to_pylist()
            vals = [raw[i] for i in order]
            if any(v is not None for v in vals):
                amounts[name] = np.array([np.nan if v is None else float(v) for v in vals])
                hows.append("an amount")
        if not hows:
            why = why_not.get(name, "")
            if not why or why.startswith("a number never below zero"):
                why = "several amounts at the tick (a list): no one amount to lay"
            plan.append((name, "not laid", why))
        for how in hows:
            plan.append((name, how, ""))
    for b in base_columns:
        if b not in readings:
            raise SystemExit("the base column %s is not a laid reading of the stretch" % b)
    inside = [k for k, r in enumerate(lines) if r["outcome"] != rr.APART]
    groups = []
    for cell in rr.cells(lines):
        of_cell = [k for k in inside if (lines[k]["kind"], lines[k]["direction"]) == cell]
        wanted = [("", "", of_cell)]
        for b in base_columns:
            for reading in sorted({readings[b][k] for k in of_cell}):
                wanted.append((b, reading, [k for k in of_cell if readings[b][k] == reading]))
        for b, reading, members in wanted:
            on = [k for k in members if lines[k]["outcome"] == rr.WENT_ON]
            ended = [k for k in members if lines[k]["outcome"] == rr.ENDED]
            if members:             # a group whose lines hold one result is written too, with that word (no group is left without a line)
                name = "%s, %s" % cell + (" | %s = %s" % (b, reading) if b else " | the cell whole")
                groups.append(dict(group=name, kind=cell[0], direction=cell[1], column=b, reading=reading,
                                   one_result="" if on and ended else "all lines went on" if on else "all lines ended",
                                   members=members, went_on=[lines[k]["line"] for k in on],
                                   ended=[lines[k]["line"] for k in ended]))
    reading_names = [name for name, how, _w in plan if how == "a reading"]
    amount_names = [name for name, how, _w in plan if how == "an amount"]
    rows = []
    for g in groups:
        m = g["members"]
        number = [lines[k]["line"] for k in m]
        labels = np.array([1 if lines[k]["outcome"] == rr.WENT_ON else 0 for k in m])
        codes = np.zeros((len(reading_names), len(m)), dtype=np.int64)
        distinct = np.zeros(len(reading_names), dtype=np.int64)
        for j, name in enumerate(reading_names):
            seen = {}
            for i, k in enumerate(m):
                codes[j, i] = seen.setdefault(readings[name][k], len(seen))
            distinct[j] = len(seen)
        values = np.array([amounts[name][m] for name in amount_names]) if amount_names else np.zeros((0, len(m)))
        usable = ~np.isnan(values).any(axis=1)
        values = np.nan_to_num(values, nan=0.0)
        real_r = _parts_by_reading(codes, distinct, labels)
        real_a = _parts_by_amount(values, usable, labels)
        if g["one_result"]:                 # one result only: no reading parts two results (the trivial True of a single result is not a finding)
            real_r, real_a = np.zeros_like(real_r), np.zeros_like(real_a)
        slides = []
        for s in range(1, len(m)):
            slid = np.roll(labels, s)
            slides.append(dict(slide=s, same_as_the_real_outcomes=bool((slid == labels).all()),
                               readings_that_part=int(_parts_by_reading(codes, distinct, slid).sum()),
                               amounts_that_part=int(_parts_by_amount(values, usable, slid).sum())))
        g["slides"] = slides
        if len(m) >= PAIRS_FROM_LINES:
            # two readings taken together, for the columns that say something in this group and are not a name of
            # the line itself (two readings or more, and no more readings than half the group's lines)
            keep = [j for j in range(len(reading_names)) if 2 <= distinct[j] <= len(m) // 2]
            g["columns_not_paired"] = [dict(column=reading_names[j], readings_in_the_group=int(distinct[j]),
                                            why="one reading only in the group" if distinct[j] < 2 else
                                            "a name of the line: more readings than half the group's lines")
                                       for j in range(len(reading_names)) if j not in keep]
            ia, ib = np.triu_indices(len(keep), k=1)
            ka, kb = np.array(keep)[ia], np.array(keep)[ib]
            joint = codes[ka] * (int(distinct.max()) + 1) + codes[kb]
            joint_sorted = np.sort(joint, axis=1)
            joint_distinct = 1 + (np.diff(joint_sorted, axis=1) != 0).sum(axis=1)
            real_p = _parts_by_reading(joint, joint_distinct, labels)
            g["columns_paired"] = len(keep)
            g["pairs_laid"] = int(len(ka))
            g["pairs_that_part"] = [(reading_names[x], reading_names[y]) for x, y, yes in zip(ka, kb, real_p) if yes]
            for one in slides:
                one["pairs_that_part"] = int(_parts_by_reading(joint, joint_distinct, np.roll(labels, one["slide"])).sum())
        if len(m) < PAIRS_FROM_LINES:
            g["columns_not_paired"] = [dict(column=name, readings_in_the_group=int(distinct[j]),
                                            why="the group has fewer than %d lines: no pairs are made" % PAIRS_FROM_LINES)
                                       for j, name in enumerate(reading_names)]
        g["readings_that_part"] = [name for name, yes in zip(reading_names, real_r) if yes]
        g["amounts_that_part"] = [name for name, yes in zip(amount_names, real_a) if yes]
        part_r = dict(zip(reading_names, real_r))
        part_a = dict(zip(amount_names, real_a))
        for name, how, why in plan:
            row = dict(group=g["group"], laid_column=name, how=how, why=why, read_as=read_as.get(name, "") if how == "a reading" else "",
                       parts_the_two_results="")
            if how == "a reading":
                per = {}
                for i, k in enumerate(m):
                    per.setdefault(readings[name][k], dict(reading=readings[name][k], went_on=[], ended=[]))[
                        "went_on" if labels[i] else "ended"].append(number[i])
                row["readings"] = [per[x] for x in sorted(per)]
                row["parts_the_two_results"] = "yes" if part_r[name] else "no"
            elif how == "an amount":
                v = amounts[name]
                row["went_on_values"] = [v[k] for i, k in enumerate(m) if labels[i] and not np.isnan(v[k])]
                row["ended_values"] = [v[k] for i, k in enumerate(m) if not labels[i] and not np.isnan(v[k])]
                row["lines_with_no_value"] = [number[i] for i, k in enumerate(m) if np.isnan(v[k])]
                row["went_on_lines"] = [number[i] for i, k in enumerate(m) if labels[i] and not np.isnan(v[k])]
                row["ended_lines"] = [number[i] for i, k in enumerate(m) if not labels[i] and not np.isnan(v[k])]
                row["parts_the_two_results"] = "yes" if part_a[name] else "no"
            if g["one_result"]:
                row["parts_the_two_results"] = "the group holds one result only (%s): there is nothing to part" % g["one_result"]
            rows.append(row)
    for g in groups:
        del g["members"]
    return dict(groups=groups, rows=rows, lines=lines, base_columns=list(base_columns))


def _num(v):
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def _detail(row):
    if row["how"] == "a reading":
        return "; ".join("%s: went on [%s] ended [%s]" % (one["reading"], " ".join(map(str, one["went_on"])),
                                                          " ".join(map(str, one["ended"]))) for one in row["readings"])
    if row["how"] == "an amount":
        on = " ".join("%d=%s" % (a, _num(b)) for a, b in zip(row["went_on_lines"], row["went_on_values"]))
        ended = " ".join("%d=%s" % (a, _num(b)) for a, b in zip(row["ended_lines"], row["ended_values"]))
        none = " ".join(map(str, row["lines_with_no_value"]))
        return "went on [%s] ended [%s] no value [%s]" % (on, ended, none)
    return ""


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write(result, out, name, table_path, from_ns, to_ns):
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, "RESEARCH_SPLIT_LAID_%s.csv.gz" % name)
    with gzip.GzipFile(p, "wb", mtime=0) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        w = csv.writer(text, lineterminator="\n")
        w.writerow(["group", "laid_column", "how", "read_as", "parts_the_two_results", "why_not_laid",
                    "each_reading_or_each_lines_value (line numbers; an amount as line=value)"])
        for row in result["rows"]:
            w.writerow([row["group"], row["laid_column"], row["how"], row["read_as"], row["parts_the_two_results"],
                        row["why"], _detail(row)])
        text.flush()
    counts = dict(
        what="the further read: what differs where the same reading has both results; PROVISIONAL AND GROSS; counts only",
        table=dict(file=os.path.basename(table_path), bytes=os.path.getsize(table_path), sha256=_sha256(table_path)),
        from_ns=from_ns, to_ns=to_ns, base_columns=result["base_columns"],
        columns_laid_on_each_group=dict(
            as_a_reading=sum(r["how"] == "a reading" for r in result["rows"]) // max(1, len(result["groups"])),
            as_an_amount=sum(r["how"] == "an amount" for r in result["rows"]) // max(1, len(result["groups"])),
            not_laid=sum(r["how"] == "not laid" for r in result["rows"]) // max(1, len(result["groups"]))),
        groups=result["groups"],
        files=dict(laid=dict(file=os.path.basename(p), bytes=os.path.getsize(p), sha256=_sha256(p))))
    q = os.path.join(out, "RESEARCH_SPLIT_COUNTS_%s.json" % name)
    with open(q, "w") as f:
        json.dump(counts, f, indent=1)
        f.write("\n")
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--table", required=True)
    ap.add_argument("--from-ns", type=int, required=True)
    ap.add_argument("--to-ns", type=int, required=True)
    ap.add_argument("--base", action="append", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True)
    a = ap.parse_args(argv)
    counts = write(split(a.table, a.from_ns, a.to_ns, a.base), a.out, a.name, a.table, a.from_ns, a.to_ns)
    print("groups", len(counts["groups"]), counts["columns_laid_on_each_group"])
    for g in counts["groups"]:
        s = [x for x in g["slides"] if not x["same_as_the_real_outcomes"]]
        print("%-95s on %2d ended %2d | part: readings %3d amounts %3d | slides: readings %d..%d amounts %d..%d" % (
            g["group"][:95], len(g["went_on"]), len(g["ended"]), len(g["readings_that_part"]), len(g["amounts_that_part"]),
            min(x["readings_that_part"] for x in s), max(x["readings_that_part"] for x in s),
            min(x["amounts_that_part"] for x in s), max(x["amounts_that_part"] for x in s)))
        if "pairs_that_part" in g:
            print("      two readings together: %d columns, %d pairs laid, %d part | slides: %d..%d" % (
                g["columns_paired"], g["pairs_laid"], len(g["pairs_that_part"]),
                min(x["pairs_that_part"] for x in s), max(x["pairs_that_part"] for x in s)))


if __name__ == "__main__":
    main()
