"""THE BIGGER SWINGS, STEP 4: THE RIDE. Every high made inside every swing, beside the dip that followed it.

Greg's gameplan (markets-data `GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`, step 4): "Inside a bigger swing the small dips
back are not the end. What tells a dip inside the ride from the peak: the reading of step 3, turned over." HOW IT IS READ
(his words, 2026-12-26): no right or wrong, only why and how; "We want explains it"; "Anything that goes further is
better". This program counts nothing as right or wrong and draws no line.

A RIDE is a swing of step 1's list (`root.price_swings`) from the last print at its low to the first print at the
furthest price it reached before printing beyond that low. Every swing is kept with its own size: no size is "bigger"
here, the small ones sit inside the big ones and each has its lines. A swing up is read from the low side and a swing
down from the high side, mirrored: for a down swing the words "low", "high", "rose", "dip" and "above" of the columns
mean high, low, fell, bounce and below.

ONE LINE for every FIRST PRINT AT A HIGHER PRICE THAN THE PRINT BEFORE inside the ride: the print where one who rides
the swing asks whether this is the peak. It is the very print step 3's table (`root.swing_candidates`) holds as "a new
price" candidate for the turn the other way, so EVERYTHING THAT STOOD AT ITS TICK is there, joined by
`print_position_on_tape` with `candidate` "a new price" and step 3's `direction` equal to this table's
`step_3_direction`. Nothing of step 3 is copied here and nothing is made twice.

KNOWN AT THE TICK, TO ONE RIDING FROM THE SWING'S LOW (nothing later of the tape is in these): how far the ride has come,
how long, whether this print is a new high of the ride or below its high so far, how many new highs came before, the
deepest dip so far. AFTERWARDS: which swing this is and its size, whether this print is the peak, how far the ride still
went, and the dip that followed this print (how far price came back before printing above it).

Each trade day its own. Gross: no fee, fill or cost. Trade day 2023-10-18 is refused before anything of it is read.

    python3 -m root.swing_rides <trade day> --rows <the trade day's daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from . import checks
from . import leg_renders as LR
from . import price_swings as PS
from .price_swings import NS_PER_SECOND, parse_trade_day
from .swing_candidates import _nearest
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-rides/"
WHY_PLACE = "a ride is a swing of step 1's list, and a swing is known only when it is over"
SOURCE = "root.swing_rides over the stored tape trades and the swing list of root.price_swings"
RIDING = "at the tick, to one riding from the swing's low: nothing of the tape later than this print is in it"
AFTERWARDS = "only afterwards: once the swing is over, or price has printed above this print or the trade day has ended"
OTHER_WAY = {"up": "down", "down": "up"}
GROUPS = ((1, 1, "1"), (2, 4, "2 to 4"), (5, 9, "5 to 9"), (10, 19, "10 to 19"), (20, None, "20 or more"))

COLUMNS = [   # (name, what, known)
    ("trade_day", "the trade day", RIDING),
    ("direction", "the ride's way: up (from a low) or down (from a high; mirrored)", RIDING),
    ("swing", "the swing of step 1's list this ride is (its number within its own way: a swing is named by `direction` and `swing`)", AFTERWARDS),
    ("swing_touch", "that swing's touch of its low", AFTERWARDS),
    ("swing_steps", "that swing's size in price steps, from its low to the furthest it reached", AFTERWARDS),
    ("print_position_on_tape", "this print: a first print at a higher price than the print before, inside the ride", RIDING),
    ("received_ns", "its received time", RIDING),
    ("price", "its price", RIDING),
    ("step_3_direction", "the `direction` of this same print's line in step 3's table (candidate 'a new price'): the other way", RIDING),
    ("low_price", "the price of the low the ride began at", RIDING),
    ("low_last_position_on_tape", "the last print at that low before the ride", RIDING),
    ("steps_up_so_far", "price steps from the ride's low to this print", RIDING),
    ("seconds_riding", "seconds from the last print at the low to this print", RIDING),
    ("tape_trades_riding", "prints from the last print at the low to this print", RIDING),
    ("new_high_of_the_ride", "true where this print is above every print of the ride before it", RIDING),
    ("steps_below_the_high_so_far", "price steps from the ride's high so far down to this print (0 at a new high)", RIDING),
    ("seconds_since_the_high_so_far", "seconds from the first print at the ride's high so far to this print (0 at a new high)", RIDING),
    ("new_highs_before", "how many new highs of the ride came before this print", RIDING),
    ("deepest_dip_so_far", "the most price steps the ride has come back from a high of its own before this print", RIDING),
    ("the_peak", "true where this print is the swing's furthest: the first print at the highest price of the ride", AFTERWARDS),
    ("steps_still_to_come", "price steps from this print to the ride's furthest (0 at the peak). FURTHER IS BETTER", AFTERWARDS),
    ("seconds_to_the_peak", "seconds from this print to the peak", AFTERWARDS),
    ("dip_that_followed", "price steps price came back from this print before printing above it (0: the next change of price "
                          "was higher); step 3's `steps_still_to_go` of this same print", AFTERWARDS),
    ("printed_above_again", "true where price printed above this print before the trade day ended", AFTERWARDS),
    ("seconds_to_above_again", "seconds from this print to the first print above it", AFTERWARDS),
    ("dip_went_below_the_low", "true where that dip printed below the ride's low (at the peak of a swing whose low broke: true)", AFTERWARDS),
]
NAMES = [name for name, _, _ in COLUMNS]


def rides(day: str, s: dict, swings: list) -> list:
    """One line a first print at a higher price inside every swing's ride (the columns of COLUMNS)."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    at, n = s["time"], len(s["time"])
    above = {sd: _nearest(-sd * steps)[1] for sd in (1, -1)}        # for every print, the first later print above it (mirrored)
    out = []
    for w in swings:
        sd = 1 if w["direction"] == "up" else -1
        q = sd * steps
        o, top = place[w["origin_last_position_on_tape"]], place[w["furthest_position_on_tape"]]
        checks.need(o < top and int(q[top] - q[o]) == w["steps"], f"swing {w['swing']}: its ride is not from its low to its furthest")
        seg = q[o:top + 1]
        high = np.maximum.accumulate(seg)
        new = np.r_[False, seg[1:] > high[:-1]]
        new_before = np.cumsum(new) - new
        dip = np.maximum.accumulate(high - seg)
        high_at = np.maximum.accumulate(np.where(np.r_[True, new[1:]], np.arange(len(seg)), 0))   # the first print at the high so far
        for i in np.flatnonzero(np.r_[False, seg[1:] > seg[:-1]]):
            k = o + int(i)
            again = int(above[sd][k])
            low_after = int(q[k:again].min())
            out.append(dict(
                trade_day=day, direction=w["direction"], swing=w["swing"], swing_touch=w["touch"], swing_steps=w["steps"],
                print_position_on_tape=int(s["position"][k]), received_ns=int(at[k]), price=float(s["price"][k]),
                step_3_direction=OTHER_WAY[w["direction"]], low_price=float(s["price"][o]),
                low_last_position_on_tape=int(s["position"][o]), steps_up_so_far=int(seg[i] - seg[0]),
                seconds_riding=(int(at[k]) - int(at[o])) / NS_PER_SECOND, tape_trades_riding=int(i),
                new_high_of_the_ride=bool(new[i]), steps_below_the_high_so_far=int(high[i] - seg[i]),
                seconds_since_the_high_so_far=(int(at[k]) - int(at[o + int(high_at[i])])) / NS_PER_SECOND,
                new_highs_before=int(new_before[i]), deepest_dip_so_far=int(dip[i - 1]),
                the_peak=k == top, steps_still_to_come=int(q[top] - q[k]), seconds_to_the_peak=(int(at[top]) - int(at[k])) / NS_PER_SECOND,
                dip_that_followed=int(q[k] - low_after), printed_above_again=again < n,
                seconds_to_above_again=None if again >= n else (int(at[again]) - int(at[k])) / NS_PER_SECOND,
                dip_went_below_the_low=low_after < int(q[o])))
    return out


def counts_of(lines: list) -> dict:
    """By the ride's way and its swing's size (grouped only to be read; every size is in the table): the rides, the lines,
    the new highs of the ride that were not the peak, and the peaks."""
    out = {}
    for r in lines:
        group = next(g for lo, hi, g in GROUPS if r["swing_steps"] >= lo and (hi is None or r["swing_steps"] <= hi))
        cell = out.setdefault(f"{r['direction']} | swing of {group} steps", dict(rides=set(), lines=0, new_highs_not_the_peak=0, peaks=0))
        cell["rides"].add(r["swing"])                    # a swing's number is its own within its way, and a cell is one way
        cell["lines"] += 1
        cell["new_highs_not_the_peak"] += r["new_high_of_the_ride"] and not r["the_peak"]
        cell["peaks"] += r["the_peak"]
    return {name: dict(cell, rides=len(cell["rides"])) for name, cell in sorted(out.items())}


def run(day, rows_folder, out) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    trade_day = parse_trade_day(str(day))
    PS.refuse_the_test_day(trade_day)
    day, rows_folder, out = f"{trade_day:%Y%m%d}", Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents],
                "the output folder is inside the daily files: give a folder outside them")
    began = time.time()
    s = LR.stored(rows_folder, day)
    opens, closes = trade_day_bounds(trade_day)
    checks.need(opens <= int(s["time"][0]) and int(s["time"][-1]) < closes, "a stored trade is outside the trade day")
    swings = PS.swings(day, s["position"], s["time"], s["price"])
    lines = rides(day, s, swings)
    out.mkdir(parents=True, exist_ok=True)
    name = f"research-swing-rides-{day}.parquet"
    pq.write_table(pa.table({column: [r[column] for r in lines] for column in NAMES}), out / name, compression="zstd")
    receipt = dict(
        what="the bigger swings, step 4: the ride. Every first print at a higher price inside every swing, beside the dip that followed it",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: what stood, what came, and what explains each group; "
                       "further is better (Greg, 2026-12-26)",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), swings=len(swings),
        files={name: dict(lines=len(lines), sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())},
        columns=[dict(name=n, what=w, known=k) for n, w, k in COLUMNS],
        what_stood_at_each_print="in step 3's table (afterwards/swing-candidates/): the line with candidate 'a new price', the same "
                                 "print_position_on_tape and direction equal to this table's step_3_direction",
        every_size_is_kept="a swing of one step is a ride of one line (its peak); the small rides sit inside the big ones, so one print "
                           "has a line in every ride it is inside",
        counts=counts_of(lines), seconds=round(time.time() - began, 1))
    (out / f"SWING-RIDES-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], counts=receipt["counts"], seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
