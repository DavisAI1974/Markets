"""THE COVERAGE MAP OF THE 32 RULES AGAINST THE HISTORIC TRADES, KEPT (ticket 48, run 470 P4 c): the scratch read recorded in markets-data
`root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md` lines 11264-11272, from a trade day's `afterwards/rules-say/calc-rules_say-<day>-partNNN.parquet`
(what each rule says at each tick: `<rule>__fires` is buy, sell, buy+sell or none) and the day's historic trades
(`crypto-ng-tick/crypto-ng-tick-program-trades-<day>.parquet`: each trade's side, start tick and end).

A historic trade is OPEN at a tick whose moment (received time) is from its start moment to its end moment, both counted; a tick where one trade ends and
the next starts belongs to the next (found by reproducing the record: counting by tick positions gives CL03 2,830 / 4,252 where the record has 2,831 / 4,251). A fire is a tick where a rule's `fires` is not none; it is counted once. For each rule:
  fires; fires while a historic trade is open; of those, on its side (the word holds the trade's side, so buy+sell counts as on its side) and on the other
  side; fires at a trade's own start tick (a part of the open ones); fires with none open.
and, one line each, every historic trade with the number of fires in its run, and the trades with no fire, with 1 to 3 and with 4 or more in a run
(a count of the lines, not a rate). Nothing is averaged; a trade day is its own.

    python3 -m tools.decider.research_rules_coverage --day-folder /home/user/out/rows/20231002 --out <a folder>
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from root import checks

OPEN_NOTE = ("a historic trade is open at a tick whose moment (received time) is from its start moment to its end moment, both counted; a tick where one "
             "trade ends and the next starts belongs to the next; a fire is 'at a trade's own start tick' where its tick position is the trade's start position")
RULE_FIELDS = ["trade_day", "rule", "fires", "fires_while_a_historic_trade_is_open", "on_the_trades_side", "on_the_other_side",
               "at_a_trades_own_start_tick", "fires_with_none_open"]
TRADE_FIELDS = ["trade_day", "trade", "side", "fires_in_its_run", "band"]


def day_of(day_folder):
    return Path(day_folder).name


def band(n):
    return "no fire" if n == 0 else "1 to 3" if n <= 3 else "4 or more"


def load(day_folder):
    day = day_of(day_folder)
    files = sorted(glob.glob(str(Path(day_folder) / "afterwards" / "rules-say" / f"calc-rules_say-{day}-part*.parquet")))
    checks.need(bool(files), f"{day_folder}: no rules-say table (afterwards/rules-say/calc-rules_say-{day}-part*.parquet)")
    names = [n for n in pq.read_schema(files[0]).names if n.endswith("__fires")]
    table = pa.concat_tables([pq.read_table(f, columns=["position_on_tape", "received_time_ns"] + names) for f in files])
    trades = pq.read_table(Path(day_folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                           columns=["trade", "side", "onset_position_on_tape", "onset_received_ns", "end_received_ns"]).to_pylist()
    return table, names, trades


def coverage(day_folder):
    day = day_of(day_folder)
    table, names, trades = load(day_folder)
    pos, rec = table.column("position_on_tape").to_numpy(), table.column("received_time_ns").to_numpy()
    checks.need(bool(np.all(np.diff(pos) > 0)), "the table's positions are not in tape order")
    onset = np.array([t["onset_received_ns"] for t in trades], np.int64)
    ended = np.array([t["end_received_ns"] for t in trades], np.int64)
    # the trade open at a tick: the last trade whose start moment is at or before the tick's moment, if its end moment is at or after it
    # (a tick where one trade ends and the next starts belongs to the next)
    k_at = np.searchsorted(onset, rec, "right") - 1
    open_at = np.where((k_at >= 0) & (rec <= ended[np.maximum(k_at, 0)]), k_at, -1)
    start_pos = np.array([t["onset_position_on_tape"] for t in trades], np.int64)
    in_run = np.zeros(len(trades), np.int64)
    rules = []
    for nm in names:
        words = np.array(table.column(nm).to_pylist(), object)
        c = dict(trade_day=day, rule=nm.split("__")[0], fires=0, fires_while_a_historic_trade_is_open=0, on_the_trades_side=0, on_the_other_side=0,
                 at_a_trades_own_start_tick=0, fires_with_none_open=0)
        for i in np.nonzero(words != "none")[0]:
            c["fires"] += 1
            k = int(open_at[i])
            if k < 0:
                c["fires_with_none_open"] += 1
                continue
            c["fires_while_a_historic_trade_is_open"] += 1
            in_run[k] += 1
            c["at_a_trades_own_start_tick"] += int(pos[i] == start_pos[k])
            if trades[k]["side"] in words[i].split("+"):
                c["on_the_trades_side"] += 1
            else:
                c["on_the_other_side"] += 1
        rules.append(c)
    lines = [dict(trade_day=day, trade=t["trade"], side=t["side"], fires_in_its_run=int(n), band=band(int(n))) for t, n in zip(trades, in_run)]
    receipt = dict(trade_day=day, ticks=int(len(pos)), trades=len(trades), how_a_trade_is_open=OPEN_NOTE,
                   trades_that_end_at_the_moment_the_next_starts=int(sum(1 for k in range(len(trades) - 1) if ended[k] >= onset[k + 1])),
                   fires_with_none_open=int(sum(r["fires_with_none_open"] for r in rules)))
    return rules, lines, receipt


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
    day = day_of(day_folder)
    rules, lines, receipt = coverage(day_folder)
    (out / f"research-rules-coverage-RECEIPT-{day}.json").write_text(json.dumps(receipt, indent=1))
    return {f"research-rules-coverage-{day}.csv": _write(out / f"research-rules-coverage-{day}.csv", RULE_FIELDS, rules),
            f"research-rules-coverage-trades-{day}.csv": _write(out / f"research-rules-coverage-trades-{day}.csv", TRADE_FIELDS, lines)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--day-folder", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.day_folder, a.out).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
