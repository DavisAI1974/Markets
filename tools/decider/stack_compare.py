"""RESEARCH SIDE: a run's stack trades against the walk, line by line (the plan of the first paper run with the stacks, B5's third
point, with its note N5). It is run after a run has ended; it reads `afterwards/` and builds the walk's day, so it is never
imported by the trader, the runner, the deciders or the feed.

  python3 -m tools.decider.stack_compare --rows <the daily files> --trade-day 2023-10-02 --run <the run's folder> --out <file>

For every stack of the run's file: the walk's own `Day.walked` and `Walked.go` over the lines whose origin lies in the run's
stretch (`restricted`), against the run's records line by line, with the walk's counts and each trade's seconds. It writes, for
each stack, `equal` or every differing line whole; it prints no figure of a trade. Its exit code is 1 where a stack differs.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

from root import fitting_walk as FW
from root import price_swings as PS
from tools.decider import stack_trader as st

COUNTS = ("lines_offered", "passing", "passing_while_a_trade_was_open", "passed_over_by_prove", "trades", "closed", "open")
FIRST_FOUR = ("table", "key", "side", "origin_position_on_tape", "close_event_end_position_on_tape")   # the line, the side, the
ALL_OF_A_LINE = FIRST_FOUR + ("kind", "closed_by", "no_own_side_quote_at_the_close", "own_steps", "gap_steps", "across_steps",     # origin, the row closed on
                              "seconds", "record_ends")


def restricted(D, s: dict, from_ns: int, to_ns: int, cut: str) -> tuple:
    """THE WALK RESTRICTED TO THE STRETCH: (the walk's lines of a stack whose origin's received time lies in [from, to), their
    passes). The trader takes no trade before the stretch, so no line before it is offered; a line whose close's exchange event
    ends after the stretch's last row is open there, as it is for a run that never sees that row."""
    W, count, others = D.walked(s)
    received = D.Q["received"][D.U["row"][W.off]]
    keep = (received >= from_ns) & (received < to_ns)
    R = FW.Walked(D.U, W.off[keep], D.way(s), s["prove"])
    seen = int(np.searchsorted(D.Q["received"], to_ns, "left"))                 # the gate's rows before the stretch's end
    if seen and cut == st.CUT_STRETCH:
        last = int(D.Q["position"][seen - 1])
        after = np.isin(R.cat, FW.FC.CLOSED_LATER) & (R.close > last)
        R.cat = R.cat.copy()
        R.cat[after], R.close[after], R.bailed[after] = FW.OPEN, FW.NEVER, False
    return R, (count & others)[keep]


def number(v):
    v = float(v)
    return None if v != v else v


def walk_lines(D, R, g: dict, cut: str) -> list:
    """The walk's trades of a stack as the run names them."""
    out, U = [], D.U
    for i in g["t"]:
        n = R.off[i]
        cat = R.cat[i]
        is_open = cat == FW.OPEN
        out.append(dict(table=int(U["table"][n]), key=int(U["key"][n]), kind=str(U["kind"][n]), side=int(U["sd"][n]),
                        origin_position_on_tape=int(R.origin[i]), close_event_end_position_on_tape=-1 if is_open else int(R.close[i]),
                        closed_by=FW.CLOSED_BY[FW.BY_OPEN if is_open else int(R.by[i])], no_own_side_quote_at_the_close=bool(cat == FW.NO_QUOTE),
                        own_steps=number(R.own[i]), gap_steps=number(U["gap"][n]), across_steps=number(R.across[i]),
                        seconds=number(R.seconds[i]), record_ends=cut if is_open else "closed"))
    return out


def differing(walked: list, ran: list) -> list:
    """Every line that is not the same on both sides, whole, in the order of the origins: none counted away."""
    by = lambda lines: {(x["table"], x["key"]): x for x in lines}
    W, T = by(walked), by(ran)
    out = []
    for key in sorted(set(W) | set(T), key=lambda k: ((W.get(k) or T.get(k))["origin_position_on_tape"], k)):
        w, t = W.get(key), T.get(key)
        fields = ALL_OF_A_LINE
        if t is not None and t["record_ends"] == st.CUT_STRETCH:
            fields = FIRST_FOUR
        if w is None or t is None or any(w[f] != t[f] for f in fields):
            out.append(dict(walk=w, run=t))
    if len(W) != len(walked) or len(T) != len(ran):
        out.append(dict(a_line_taken_twice=True, walk=walked, run=ran))
    return out


def compare(day: str, rows_folder: Path, run_folder: Path) -> dict:
    day = day.replace("-", "")
    date = PS.parse_trade_day(day)
    if date in st.REFUSED_DAYS:
        raise SystemExit(f"refused: trade day {date.isoformat()}: nothing is read for it")
    PS.refuse_the_test_day(date)
    rows_folder, run_folder = Path(rows_folder), Path(run_folder)
    header = json.loads((run_folder / st.HEADER_FILE).read_text())
    if header["trade_day"] != date.isoformat():
        raise SystemExit(f"the run is of trade day {header['trade_day']}, not {date.isoformat()}")
    stacks_file = Path(header["stacks_file"])
    if hashlib.sha256(stacks_file.read_bytes()).hexdigest() != header["stacks_file_sha256"]:
        raise SystemExit("the file of stacks is not the run's own (its sha256 differs)")
    ran, taken = {}, []
    with gzip.open(run_folder / st.TRADES_FILE, "rt", encoding="utf8") as f:
        for text in f:
            r = json.loads(text)
            if r["record"] == "ended":
                ran.setdefault(r["stack"], []).append(r)
            else:
                taken.append((r["stack"], r["table"], r["key"]))
    ended = [(n, r["table"], r["key"]) for n, lines in ran.items() for r in lines]
    D = FW.Day(day, rows_folder, rows_folder / "afterwards" / "swing-fitting")
    stacks, cut = st.load_stacks(stacks_file), header["the_end_of_the_run"]
    if len(stacks) != len(header["stacks"]):
        raise SystemExit("the run's header does not hold the file's stacks")
    out = []
    for n, (_, s) in enumerate(stacks):
        why = D.why_not(s)
        if why:
            out.append(dict(stack=n, verdict="not walked", why=why))
            continue
        R, passes = restricted(D, s, header["from_ns"], header["to_ns"], cut)
        g = R.go(passes)
        counts = dict(g, lines_offered=int(len(R.off)))
        said = header["stacks"][n]
        different_counts = {k: dict(walk=counts[k], run=said[k]) for k in COUNTS if counts[k] != said[k]}
        lines = differing(walk_lines(D, R, g, cut), ran.get(n, []))
        line = dict(stack=n, verdict="differs" if lines or different_counts else "equal")
        if lines:
            line["differing_lines"] = lines
        if different_counts:
            line["differing_counts"] = different_counts
        out.append(line)
    unended = sorted(set(taken) - set(ended)) + sorted(set(ended) - set(taken))
    return dict(what="a run's stack trades against the walk restricted to the run's stretch, line by line", trade_day=date.isoformat(),
                from_ns=header["from_ns"], to_ns=header["to_ns"], the_end_of_the_run=cut,
                trades_taken_and_ended_that_do_not_match=unended, stacks=out,
                all_equal=not unended and all(x["verdict"] == "equal" for x in out))


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog="python3 -m tools.decider.stack_compare", description=__doc__.split("\n")[0])
    a.add_argument("--rows", required=True, type=Path)
    a.add_argument("--trade-day", required=True)
    a.add_argument("--run", required=True, type=Path)
    a.add_argument("--out", required=True, type=Path)
    args = a.parse_args(argv)
    if args.out.exists():
        a.error(f"--out {args.out} exists: a record is never written over")
    doc = compare(args.trade_day, args.rows, args.run)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=1) + "\n")
    verdicts = [x["verdict"] for x in doc["stacks"]]
    print(json.dumps(dict(stacks=len(verdicts), equal=verdicts.count("equal"), differs=verdicts.count("differs"),
                          not_walked=verdicts.count("not walked"), all_equal=doc["all_equal"])))
    return 0 if doc["all_equal"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
