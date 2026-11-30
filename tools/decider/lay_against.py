"""Lay two kept runs' sheets of every trade against each other, a line for each trade or each pair.

  python3 -m tools.decider.lay_against --a <folder of run a> --b <folder of run b> --out <laid.csv>

Each folder holds `TRADES_EACH_ITS_OWN_LINE.csv`. Trades are matched by signal rule, rule, side and opening tape
nanosecond. A trade in one run only is its own line (the other run's columns empty). A matched pair is one line with
both runs' close (time, by what, result in ticks, highest open profit). No total, no rate, no average, no ranking.

Two things the sheets make necessary, said on the lines:
  - several trades can share one key (signals at one nanosecond for one rule); they are paired in the order they
    stand in each sheet, and the line says how many shared the key (`key_trades_in_a`, `key_trades_in_b`);
  - a sheet whose `signal_rule` column is empty (last time's is, on every line) cannot be matched on it: such a trade
    is matched on rule, side and opening nanosecond, and the line says so in `matched_on`. A trade that has a signal
    rule is never paired with one that has a different one.
Nothing is read but the two sheets; no tape, no engine, no model.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

SHEET = "TRADES_EACH_ITS_OWN_LINE.csv"
FIRST = "signal rule, rule, side, opening ns"
SECOND = "rule, side, opening ns (last time's sheet has no signal rule)"
CLOSE = (("closed_eastern", "closed_eastern"), ("closed_ns", "closed_ns"), ("closed_by", "closed_by"),
         ("pl_ticks", "pl_ticks"), ("highest_open_profit_ticks", "highest_open_profit_ticks"))
COLUMNS = (["where", "matched_on", "signal_rule", "rule", "side", "opened_ns", "key_trades_in_a", "key_trades_in_b"]
           + [f"{p}_{n}" for p in ("a", "b") for n in ["trade_id"] + [c for c, _ in CLOSE]])


def _fields(prefix, row):
    if row is None:
        return {f"{prefix}_{n}": "" for n in ["trade_id"] + [c for c, _ in CLOSE]}
    out = {f"{prefix}_trade_id": row["trade_id"]}
    out.update({f"{prefix}_{c}": row.get(src, "") for c, src in CLOSE})
    return out


def lay(rows_a, rows_b):
    shared_a, shared_b = defaultdict(int), defaultdict(int)
    for r in rows_a:
        shared_a[(r["rule"], r["side"], r["opened_ns"])] += 1
    for r in rows_b:
        shared_b[(r["rule"], r["side"], r["opened_ns"])] += 1
    paired = {}  # index in a -> (index in b, basis)
    used_b = set()
    by_first = defaultdict(list)
    for j, r in enumerate(rows_b):
        if r.get("signal_rule"):
            by_first[(r["signal_rule"], r["rule"], r["side"], r["opened_ns"])].append(j)
    for i, r in enumerate(rows_a):
        if r.get("signal_rule"):
            key = (r["signal_rule"], r["rule"], r["side"], r["opened_ns"])
            free = [j for j in by_first.get(key, ()) if j not in used_b]
            if free:
                paired[i] = (free[0], FIRST)
                used_b.add(free[0])
    by_second = defaultdict(list)
    for j, r in enumerate(rows_b):
        if j not in used_b:
            by_second[(r["rule"], r["side"], r["opened_ns"])].append(j)
    # A trade with no signal rule is paired first, with a row of b that has none, so that a trade with a signal rule
    # never takes the row that belongs to a's own unlabelled trade; then every trade left, as before.
    for only_unlabelled in (True, False):
        for i, r in enumerate(rows_a):
            if i in paired or (only_unlabelled and r.get("signal_rule")):
                continue
            for j in by_second.get((r["rule"], r["side"], r["opened_ns"]), ()):
                other = rows_b[j].get("signal_rule")
                if j in used_b or (only_unlabelled and other):
                    continue
                if not r.get("signal_rule") or not other or other == r["signal_rule"]:
                    paired[i] = (j, SECOND)
                    used_b.add(j)
                    break
    lines = []
    for i, r in enumerate(rows_a):
        key = (r["rule"], r["side"], r["opened_ns"])
        j, basis = paired.get(i, (None, ""))
        other = None if j is None else rows_b[j]
        lines.append(dict(where="both" if other else "only in a", matched_on=basis,
                          signal_rule=r.get("signal_rule") or (other or {}).get("signal_rule", ""),
                          rule=r["rule"], side=r["side"], opened_ns=r["opened_ns"],
                          key_trades_in_a=shared_a[key], key_trades_in_b=shared_b[key],
                          **_fields("a", r), **_fields("b", other)))
    for j, r in enumerate(rows_b):
        if j in used_b:
            continue
        key = (r["rule"], r["side"], r["opened_ns"])
        lines.append(dict(where="only in b", matched_on="", signal_rule=r.get("signal_rule", ""), rule=r["rule"],
                          side=r["side"], opened_ns=r["opened_ns"], key_trades_in_a=shared_a[key],
                          key_trades_in_b=shared_b[key], **_fields("a", None), **_fields("b", r)))
    return lines


def write(lines, out):
    with Path(out).open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True, type=Path)
    p.add_argument("--b", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    rows = [list(csv.DictReader((d / SHEET).open(encoding="utf8"))) for d in (args.a, args.b)]
    write(lay(*rows), args.out)


if __name__ == "__main__":
    main()
