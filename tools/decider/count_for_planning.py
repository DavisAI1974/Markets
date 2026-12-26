"""THE COUNT FOR PLANNING a run of a stretch: the starts that would send an order and the trade-ticks they would be held for under a
named picking. NOT A RUN: no rule fires, no order is made. It reads laid lines (`laid.jsonl` or `.jsonl.gz`, of a walk or of a run),
the stored ends of the starts (`afterwards/ends-20261225/starts/` of a trade day's daily files) and the stretch's tick places (the rows
gate's own, by received time). Trade day 2023-10-18 is refused before a file is opened.

    python3 -m tools.decider.count_for_planning --laid <laid.jsonl[.gz]> --stored <folder of ends-starts-*.parquet> --rows <rows folder>
        --trade-day 2023-10-02 --from-ns <ns> --to-ns <ns> --picking picking_exit_state_alone [--picked-exit <name>] [--order-rules CL14,CL17]

A trade is counted from its start's place to the place of the tick the picking's exit first says close on (the laid line), in ticks of
the stretch; one still open is counted to the stretch's last tick. CL01 and CL02 cannot arm on an engine-alone walk: where the laid lines
hold no start of theirs, their starts are taken from the stored lines (a platform session arms them). The pickings that close on the
give-back are refused: a laid trade has no order and no open profit, so no laid line holds it. A COUNT, not a result: nothing of price."""

import argparse
import datetime as dt
import gzip
import json
from pathlib import Path

from root import tape
from tools.decider import closing_options as co
from tools.decider import row_feed as rf

SEALED = dt.date(2023, 10, 18)
NOT_ARMED_ON_A_WALK = ("CL01", "CL02")
# the laid exit -> the stored end that is that exit's own tick (the stored hump end is a tick earlier than the piece's close: not used)
STORED_END_OF = {co.EXIT_STATE: "exit_state", "hold_state_has_ended (exit)": "hold_state_end"}
PICKINGS = ("picking_exit_state_alone", "picking_one_named_exit")


def stretch_places(rows_folder, day, from_ns, to_ns):
    out = []
    for position, (received,) in tape.rows_for_calculations(rows_folder, day, [rf.RECEIVED]):
        if received >= to_ns:
            break
        if received >= from_ns:
            out.append(position)
    return out


def count(laid_path, stored_folder, places, day, exit_name, order_rules=None):
    opener = gzip.open if str(laid_path).endswith(".gz") else open
    starts, ends, laid_kinds = {}, {}, set()
    with opener(laid_path, "rt", encoding="utf8") as f:
        for line in map(json.loads, f):
            if line["line"] == "laid start" and line["laid"] and line["start_kind"].startswith("rule-"):
                laid_kinds.add(line["start_kind"][len("rule-"):])
                if order_rules is None or line["rule"] in order_rules:
                    starts[line["laid_number"]] = line["start_position_on_tape"]
            elif line["line"] == "paper result" and line["exit"] == exit_name:
                ends[line["laid_number"]] = line["exit_position_on_tape"]
    if not laid_kinds:
        raise SystemExit("refused: the laid lines hold no rule's start")
    at = {p: i for i, p in enumerate(places)}
    spans, not_counted = {"laid": [], "stored": []}, []
    for number, start in starts.items():
        if start not in at:
            raise SystemExit(f"refused: the laid start at place {start} is not a tick of the stretch: these laid lines are another stretch's")
        if number not in ends:
            raise SystemExit(f"refused: the exit {exit_name!r} has no laid line for the start at place {start}")
        spans["laid"].append((at[start], ends[number]))
    for rule in NOT_ARMED_ON_A_WALK:
        if rule in laid_kinds or (order_rules is not None and rule not in order_rules):
            continue
        path = Path(stored_folder) / f"ends-starts-rule-{rule}-{day.isoformat().replace('-', '')}.parquet"
        import pyarrow.parquet as pq
        rows = [r for r in pq.read_table(path).to_pylist() if r["start_position_on_tape"] in at]
        end = STORED_END_OF.get(exit_name)
        if end is None:
            not_counted.append(f"{rule}: {len(rows)} stored starts; no stored end is the tick of {exit_name!r}: their trade-ticks are not counted")
            continue
        for r in rows:
            pos = r[f"{end}_position_on_tape"] if r[f"{end}_status"] == "after the origin" else None
            spans["stored"].append((at[r["start_position_on_tape"]], None if pos in (None, "") else int(pos)))
    out = dict(exit_that_closes=exit_name, ticks_of_the_stretch=len(places), not_counted=not_counted)
    open_now = [0] * (len(places) + 1)
    total = dict(starts_that_send_an_order=0, trade_ticks=0, open_at_the_end=0)
    for name, held in spans.items():
        part = dict(starts_that_send_an_order=len(held), trade_ticks=0, open_at_the_end=0)
        for start, end in held:
            last = at.get(end) if end is not None else None
            if last is None:
                part["open_at_the_end"] += 1
            stop = len(places) - 1 if last is None else last
            part["trade_ticks"] += stop - start
            open_now[start] += 1
            open_now[len(places) if last is None else last] -= 1
        out[f"from_the_{name}_lines"] = part
        for key in total:
            total[key] += part[key]
    n = most = 0
    for change in open_now:
        n += change
        most = max(most, n)
    return dict(out, most_open_at_once=most, **total)


def main(argv=None):
    a = argparse.ArgumentParser(prog="tools.decider.count_for_planning", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--laid", "--stored", "--rows", "--trade-day"):
        a.add_argument(name, required=True)
    a.add_argument("--from-ns", required=True, type=int)
    a.add_argument("--to-ns", required=True, type=int)
    a.add_argument("--picking", required=True, choices=PICKINGS)
    a.add_argument("--picked-exit", help="for picking_one_named_exit: the exit's name as the laid lines hold it")
    a.add_argument("--order-rules", help="rules whose starts send an order, comma separated; without it every rule's")
    args = a.parse_args(argv)
    day = dt.date.fromisoformat(args.trade_day)
    if day == SEALED:
        a.error("trade day 2023-10-18 is not opened")
    if (args.picking == "picking_one_named_exit") != (args.picked_exit is not None):
        a.error("--picked-exit goes with picking_one_named_exit, and only with it")
    out = count(args.laid, args.stored, stretch_places(args.rows, day, args.from_ns, args.to_ns), day,
                args.picked_exit or co.EXIT_STATE, None if args.order_rules is None else set(args.order_rules.split(",")))
    print(json.dumps(dict(program="tools.decider.count_for_planning", trade_day=day.isoformat(), stretch=[args.from_ns, args.to_ns],
                          picking=args.picking, a_count_from_laid_and_stored_lines_not_a_run=True, **out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
