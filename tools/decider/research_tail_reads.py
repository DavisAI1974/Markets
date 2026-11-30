"""TWO READS OF THE EXHAUSTION PICTURES, KEPT (ticket 48, run 470 P4 a and b): the scratch reads recorded in markets-data
`root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md` lines 10963-10972 and 10984-10993, made into one program from the stored arcs table
(`afterwards/exhaustion-shapes/research-exhaustion-arcs-<day>.parquet`) and the stored pieces (`afterwards/combine/research-combine-pieces-<day>.parquet`,
only the trade columns: the three lengths and their thirds).

(a) HOW FAR THE 20-SECOND LINE MOVES IN A PICTURE'S TAIL: the picture is the hump frame (`hump_frame_flow`); the tail runs from the read at the
    trade's start (`hump_frame_start_read_index`) to the picture's last read; the move is the highest read minus the lowest (the scale runs 0 to 2);
    a read with nothing traded (none) is not a read. Counted (1) on the 25 shortest and 25 longest of each kind of ending and direction, as the
    pictures hold them (`group_by_ending`), and (2) on EVERY trade, in the three equal groups by place by length in the direction (n // 3 shortest,
    n // 3 longest, the rest the middle), by ticks, tape trades and seconds. Each line: the trades, those whose tail moves 1.0 or more, those that move
    less, those with no read in the tail.
(b) WHETHER A TRADE ENDS INSIDE THE HUMP IT BEGAN IN: the hump at the start and the hump at the end (`hump_frame_hump_at_start`, `_at_end`); inside
    the same hump where they are the same number, in a later hump where they are not (a trade that ends where no hump stands is in a later hump).
    The three groups are made among the trades that begin inside a hump (a trade that begins where no hump stands has no hump to end in: counted
    on its own line, in no third), by place by length in the direction, ties in the order of the trade numbers, each of the three lengths.

Stored files only; nothing is averaged or pooled across trade days or directions; each trade day, direction and third its own line. PROVISIONAL AND GROSS.

    python3 -m tools.decider.research_tail_reads --day-folder /home/user/out/rows/20231002 --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
from pathlib import Path

import pyarrow.parquet as pq

from root import checks

THIRDS = ("shortest", "middle", "longest")
LENGTHS = (("ticks", "length_ticks"), ("tape trades", "length_tape_trades"), ("seconds", "length_seconds"))
MOVE = 1.0
TAIL_COLUMNS = ["trade", "direction", "kind_of_ending", "group_by_ending", "hump_frame_flow", "hump_frame_start_read_index", "hump_frame_hump_before",
                "hump_frame_hump_at_start", "hump_frame_hump_at_end"]
TAIL_FIELDS = ["trade_day", "part", "kind_of_ending", "direction", "group", "length_measure", "trades", "move_1_or_more", "move_less_than_1",
               "no_read_in_the_tail"]
HUMP_FIELDS = ["trade_day", "length_measure", "direction", "third", "trades", "ends_inside_the_same_hump", "ends_in_a_later_hump",
               "begins_where_no_hump_stands"]


def day_of(day_folder):
    return Path(day_folder).name


def third_of(place, n):
    k = n // 3
    return THIRDS[0] if place <= k else THIRDS[2] if place > n - k else THIRDS[1]


def tail_move(flow, start):
    """The highest read minus the lowest from the read at the start to the picture's last read; None where no read in the tail has a value."""
    reads = [x for x in flow[start:] if x is not None]
    return max(reads) - min(reads) if reads else None


def load(day_folder):
    day = day_of(day_folder)
    arcs = pq.read_table(Path(day_folder) / "afterwards" / "exhaustion-shapes" / f"research-exhaustion-arcs-{day}.parquet", columns=TAIL_COLUMNS).to_pylist()
    pieces = pq.read_table(Path(day_folder) / "afterwards" / "combine" / f"research-combine-pieces-{day}.parquet",
                           columns=["trade", "third", "third_by_ticks", "third_by_tape_trades", "length_seconds", "length_tape_trades", "length_ticks"]).to_pylist()
    by = {p["trade"]: p for p in pieces}
    checks.need(len(by) == len(arcs) and all(a["trade"] in by for a in arcs), "the arcs table and the pieces do not hold the same trades")
    for a in arcs:
        a.update({k: v for k, v in by[a["trade"]].items() if k != "trade"})
        a["move"] = tail_move(a["hump_frame_flow"], a["hump_frame_start_read_index"])
    return arcs


def _count(moves):
    return dict(trades=len(moves), move_1_or_more=sum(m is not None and m >= MOVE for m in moves),
                move_less_than_1=sum(m is not None and m < MOVE for m in moves), no_read_in_the_tail=sum(m is None for m in moves))


def tail_lines(day_folder, arcs=None):
    day = day_of(day_folder)
    arcs = arcs or load(day_folder)
    out = []
    groups = collections.defaultdict(list)
    for a in arcs:
        if a["group_by_ending"]:
            groups[(a["kind_of_ending"], a["direction"], a["group_by_ending"].rsplit("-", 1)[1])].append(a["move"])
    for (kind, d, g), moves in sorted(groups.items()):
        out.append(dict(trade_day=day, part="the pictured extremes", kind_of_ending=kind, direction=d, group=g, length_measure="seconds", **_count(moves)))
    for (m, _f), key in zip(LENGTHS, ("third_by_ticks", "third_by_tape_trades", "third")):
        for d in ("up", "down"):
            for t in THIRDS:
                out.append(dict(trade_day=day, part="every trade", kind_of_ending="", direction=d, group=t, length_measure=m,
                                **_count([a["move"] for a in arcs if a["direction"] == d and a[key] == t])))
    return out


def hump_lines(day_folder, arcs=None):
    day = day_of(day_folder)
    arcs = arcs or load(day_folder)
    out = []
    for m, field in LENGTHS:
        for d in ("up", "down"):
            mine = [a for a in arcs if a["direction"] == d]
            inside = sorted((a for a in mine if a["hump_frame_hump_at_start"] is not None), key=lambda a: (a[field], a["trade"]))
            no_hump = len(mine) - len(inside)
            c = collections.Counter()
            for place, a in enumerate(inside, 1):
                c[(third_of(place, len(inside)), "same" if a["hump_frame_hump_at_end"] == a["hump_frame_hump_at_start"] else "later")] += 1
            for t in THIRDS:
                out.append(dict(trade_day=day, length_measure=m, direction=d, third=t, trades=c[(t, "same")] + c[(t, "later")],
                                ends_inside_the_same_hump=c[(t, "same")], ends_in_a_later_hump=c[(t, "later")], begins_where_no_hump_stands=""))
            out.append(dict(trade_day=day, length_measure=m, direction=d, third="in no third", trades=no_hump, ends_inside_the_same_hump="",
                            ends_in_a_later_hump="", begins_where_no_hump_stands=no_hump))
    return out


def _write(path, fields, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(day_folder, out):
    day_folder, out = Path(day_folder).resolve(), Path(out).resolve()
    checks.need(out != day_folder and day_folder not in out.parents, f"--out {out} is inside {day_folder}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    day, arcs = day_of(day_folder), load(day_folder)
    return {f"research-tail-moves-{day}.csv": _write(out / f"research-tail-moves-{day}.csv", TAIL_FIELDS, tail_lines(day_folder, arcs)),
            f"research-hump-ends-{day}.csv": _write(out / f"research-hump-ends-{day}.csv", HUMP_FIELDS, hump_lines(day_folder, arcs))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--day-folder", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.day_folder, a.out).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
