"""The research read of a stretch of a kept table of step lines (ticket 48's table), for ticket 50.

Greg, 2026-11-29: "We started with 32 initial strategies with the expectation that we would do research on everything
in the excel sheets to build the rest of them"; "Go research in the next chat".

WHAT IT DOES. It opens the kept table with a filter on `step_line.known_received_time_ns` (no line outside the stretch
is loaded), and for every column that was IN PLAY at the tick (everything not under `after.`) it writes down what the
column read on each step line as a word, a side or a sign, and lays that reading against whether the line's move went
on after it or ended there (`after.steps_left`, known only afterwards, read here and nowhere handed to a decider), in
each cell (kind of move, direction). Each line is its own: every count is given with the lines it counts. Nothing is
averaged, pooled, ranked or turned into a rate, and no column is picked or left out because of how it lays: every
column of the table gets a disposition, in the table's own order.

A line whose move has no last step inside the stretch (its end lies in what is held back) is SET APART: it is written
on its own and enters no cell's count.

PROVISIONAL AND GROSS. Stored files only. Nothing goes through the engine or the tape.

    python3 -m tools.decider.research_read --table <research-steps-YYYYMMDD.parquet> \
        --from-ns <first ns> --to-ns <ns after the last> --out <folder> --name <YYYYMMDD_HHMM_HHMM>
"""
import argparse
import collections
import csv
import gzip
import hashlib
import json
import os

import pyarrow as pa
import pyarrow.parquet as pq

KNOWN = "step_line.known_received_time_ns"
POSITION = "step_line.known_position"
KIND = "step_line.move"
START = "step_line.move_start_position"
DIRECTION = "step_line.direction"
STEP = "step_line.step"
LEFT = "after.steps_left"
AFTER = "after."

NONE = "(none)"
EMPTY = "(empty)"
BELOW, ZERO, ABOVE = "below zero", "zero", "above zero"

WENT_ON, ENDED, APART = "went on", "ended there", "set apart"


def _is_number(t):
    return pa.types.is_integer(t) or pa.types.is_floating(t)


def _is_word(t):
    return pa.types.is_string(t) or pa.types.is_large_string(t)


def _sign(v):
    if v is None or v != v:
        return NONE
    return BELOW if v < 0 else (ZERO if v == 0 else ABOVE)


def _word(v):
    if v is None:
        return NONE
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def read_column(field, values):
    """What one column read on each line, and what it was read as. Returns (read_as, readings or None, why_not)."""
    t = field.type
    inner = t.value_type if (pa.types.is_list(t) or pa.types.is_large_list(t)) else None
    base = inner if inner is not None else t
    if _is_word(base) or pa.types.is_boolean(base):
        as_ = "a word" if _is_word(base) else "a side (true or false)"
        if inner is None:
            return as_, [_word(v) for v in values], None
        return as_, [NONE if v is None else (EMPTY if len(v) == 0 else " | ".join(_word(x) for x in v)) for v in values], None
    if _is_number(base):
        flat = values if inner is None else [x for v in values if v for x in v]
        if not any(x is not None and x == x and x < 0 for x in flat):
            return None, None, "a number never below zero on any line of the stretch: it holds no sign"
        if inner is None:
            return "a sign", [_sign(v) for v in values], None
        return "a sign", [NONE if v is None else (EMPTY if len(v) == 0 else " | ".join(_sign(x) for x in v)) for v in values], None
    return None, None, "not a word, a side or a sign (its type is %s)" % t


def read(table_path, from_ns, to_ns):
    """The stretch's lines, each with its cell, what came afterwards, and every in-play column's reading."""
    table = pq.read_table(table_path, filters=[(KNOWN, ">=", from_ns), (KNOWN, "<", to_ns)])
    schema = table.schema
    n = table.num_rows
    col = {name: table.column(name).to_pylist() for name in (KNOWN, POSITION, KIND, START, DIRECTION, STEP, LEFT)}
    order = sorted(range(n), key=lambda i: (col[KNOWN][i], col[POSITION][i], col[KIND][i]))
    ended_moves = {(col[KIND][i], col[START][i], col[DIRECTION][i]) for i in range(n) if col[LEFT][i] == 0}
    lines = []
    for number, i in enumerate(order, 1):
        move = (col[KIND][i], col[START][i], col[DIRECTION][i])
        if col[LEFT][i] == 0:
            outcome = ENDED
        elif move in ended_moves:
            outcome = WENT_ON
        else:
            outcome = APART
        lines.append(dict(line=number, known_received_time_ns=col[KNOWN][i], known_position=col[POSITION][i],
                          kind=col[KIND][i], direction=col[DIRECTION][i], move_start_position=col[START][i],
                          step=col[STEP][i], outcome=outcome))
    dispositions, laid = [], []
    for field in schema:
        name = field.name
        if name.startswith(AFTER):
            dispositions.append(dict(column=name, type=str(field.type), disposition="not laid", read_as="",
                                     distinct_readings="", why="an afterwards column: never in play at the tick"))
            continue
        values = table.column(name).to_pylist()
        read_as, readings, why = read_column(field, values)
        if readings is None:
            dispositions.append(dict(column=name, type=str(field.type), disposition="not laid", read_as="",
                                     distinct_readings="", why=why))
            continue
        readings = [readings[i] for i in order]
        distinct = sorted(set(readings))
        if set(distinct) <= {NONE, EMPTY}:
            dispositions.append(dict(column=name, type=str(field.type), disposition="not laid", read_as=read_as,
                                     distinct_readings=len(distinct), why="no value on any line of the stretch"))
            continue
        why = "the same reading on every line of the stretch: %s" % distinct[0] if len(distinct) == 1 else ""
        dispositions.append(dict(column=name, type=str(field.type), disposition="laid", read_as=read_as,
                                 distinct_readings=len(distinct), why=why))
        laid.append((name, read_as, readings))
    return dict(lines=lines, dispositions=dispositions, laid=laid, columns=len(schema.names))


def cells(lines):
    """The cells in a fixed order (kind of move, then direction), not in an order of any count."""
    return sorted({(r["kind"], r["direction"]) for r in lines})


def lay(result):
    """One row for each column, cell and reading: the lines where the move went on and where it ended, each named."""
    lines = result["lines"]
    rows = []
    for name, read_as, readings in result["laid"]:
        per = collections.OrderedDict()
        for r, reading in zip(lines, readings):
            if r["outcome"] == APART:
                continue
            per.setdefault((r["kind"], r["direction"]), collections.OrderedDict()).setdefault(
                reading, {WENT_ON: [], ENDED: []})[r["outcome"]].append(r["line"])
        for cell in cells(lines):
            for reading in sorted(per.get(cell, {})):
                got = per[cell][reading]
                rows.append(dict(column=name, read_as=read_as, kind=cell[0], direction=cell[1], reading=reading,
                                 lines_went_on=len(got[WENT_ON]), lines_ended_there=len(got[ENDED]),
                                 the_lines_that_went_on=" ".join(map(str, got[WENT_ON])),
                                 the_lines_that_ended_there=" ".join(map(str, got[ENDED]))))
    return rows


def _write_csv_gz(path, fieldnames, rows):
    with gzip.GzipFile(path, "wb", mtime=0) as raw:
        import io
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        w = csv.DictWriter(text, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(row)
        text.flush()


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write(result, out, name, table_path, from_ns, to_ns):
    os.makedirs(out, exist_ok=True)
    lines = result["lines"]
    line_fields = ["line", "known_received_time_ns", "known_position", "kind", "direction", "move_start_position",
                   "step", "outcome"]
    wide = []
    for k, r in enumerate(lines):
        row = dict(r)
        for col_name, _read_as, readings in result["laid"]:
            row[col_name] = readings[k]
        wide.append(row)
    files = {}
    p = os.path.join(out, "RESEARCH_READ_LINES_%s.csv.gz" % name)
    _write_csv_gz(p, line_fields + [c for c, _a, _r in result["laid"]], wide)
    files["lines"] = p
    p = os.path.join(out, "RESEARCH_READ_LAID_%s.csv.gz" % name)
    laid_rows = lay(result)
    _write_csv_gz(p, ["column", "read_as", "kind", "direction", "reading", "lines_went_on", "lines_ended_there",
                      "the_lines_that_went_on", "the_lines_that_ended_there"], laid_rows)
    files["laid"] = p
    p = os.path.join(out, "RESEARCH_READ_DISPOSITIONS_%s.csv" % name)
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["column", "type", "disposition", "read_as", "distinct_readings", "why"],
                           lineterminator="\n")
        w.writeheader()
        for d in result["dispositions"]:
            w.writerow(d)
    files["dispositions"] = p
    by_cell = collections.OrderedDict()
    for cell in cells(lines):
        inside = [r for r in lines if (r["kind"], r["direction"]) == cell and r["outcome"] != APART]
        by_cell["%s, %s" % cell] = {WENT_ON: sum(r["outcome"] == WENT_ON for r in inside),
                                    ENDED: sum(r["outcome"] == ENDED for r in inside)}
    why = collections.Counter(d["why"] if d["disposition"] == "not laid" else "laid as " + d["read_as"]
                              for d in result["dispositions"])
    counts = dict(
        what="the research read of a stretch of the kept table of step lines; PROVISIONAL AND GROSS; counts only",
        table=dict(file=os.path.basename(table_path), bytes=os.path.getsize(table_path), sha256=_sha256(table_path)),
        from_ns=from_ns, to_ns=to_ns, step_lines=len(lines),
        set_apart=[r for r in lines if r["outcome"] == APART],
        lines_in_the_cells=sum(r["outcome"] != APART for r in lines),
        by_cell=by_cell, columns_of_the_table=result["columns"],
        columns_by_disposition=collections.OrderedDict(sorted(why.items())),
        rows_of_the_laid_file=len(laid_rows),
        files={k: dict(file=os.path.basename(v), bytes=os.path.getsize(v), sha256=_sha256(v)) for k, v in files.items()})
    p = os.path.join(out, "RESEARCH_READ_COUNTS_%s.json" % name)
    with open(p, "w") as f:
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
    counts = write(read(a.table, a.from_ns, a.to_ns), a.out, a.name, a.table, a.from_ns, a.to_ns)
    print(json.dumps({k: counts[k] for k in ("step_lines", "lines_in_the_cells", "by_cell", "columns_of_the_table",
                                              "columns_by_disposition", "rows_of_the_laid_file")}, indent=1))
    print("set apart:", [(r["line"], r["known_received_time_ns"], r["kind"], r["direction"]) for r in counts["set_apart"]])


if __name__ == "__main__":
    main()
