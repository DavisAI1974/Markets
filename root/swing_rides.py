"""THE BIGGER SWINGS, STEP 4: THE RIDE. Every print at a new price inside every swing's life, on the way up and on the way back.

Greg's gameplan (markets-data `GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`, step 4): "Inside a bigger swing the small dips
back are not the end. What tells a dip inside the ride from the peak: the reading of step 3, turned over." HOW IT IS READ
(his words, 2026-12-26): no right or wrong, only why and how; "We want explains it"; "Anything that goes further is
better". This program counts nothing as right or wrong and draws no line.

A swing of step 1's list (`root.price_swings`) is read from the low side, a swing down mirrored: for a down swing the
words "low", "high", "up", "higher", "lower", "dip", "above" and "below" of the columns mean high, low, down, lower,
higher, bounce, below and above. Every swing is kept with its own size: no size is "bigger" here, the small ones sit
inside the big ones and each has its lines, so ONE PRINT HAS A LINE IN EVERY SWING IT IS INSIDE: lines are not prints,
and a count of lines counts a print once for each of them.

A swing's LIFE runs from the last print at its low until the first print beyond that low (the low breaks) or the trade
day's end. Its RIDE is the part up to the first print at the furthest price it reached: THE PEAK. What follows the peak
is the way back that ended it.

ONE LINE for every print inside the life WHOSE PRICE DIFFERS FROM THE PRINT BEFORE:
  higher   the print where one who rides the swing asks: is this the peak?
  lower    the print where one asks: is this a dip inside the ride, or is the high so far the peak?
It is the very print step 3's table (`root.swing_candidates`) holds as "a new price" candidate, so EVERYTHING THAT
STOOD AT ITS TICK is there, joined by `print_position_on_tape` with `candidate` "a new price" and step 3's `direction`
equal to this table's `step_3_direction` (a higher print is step 3's candidate for a turn the other way; a lower print
is step 3's candidate for a turn the ride's own way). Nothing of step 3 is copied here and nothing is made twice.

WHEN A COLUMN IS KNOWN. "To one who took this low as his start": the columns so marked hold nothing of the tape later
than the line's print. The low is known as a low from the first print away from it, never at the low itself; from then
until it breaks, every print at a new price has a line, so THAT A LINE IS HERE is chosen by nothing later either
(reviewer run 1039, A: a table cut at the peak held the prints below the high only where the ride later went higher).
Many unbroken lows stand at once and each has its own lines; nothing at the tick says which of them is the bigger
swing's. LATER THAN THE PRINT, at three different moments said column by column: when the swing is over (which swing
this is, its size, the peak, how far the ride still went); when price has printed above this print (what followed it);
at whichever of the two comes first. This table lies in `afterwards/` and is never handed to a decider as it is.

WHOSE A COLUMN IS. `dip_that_followed`, `printed_above_again` and `seconds_to_above_again` are THE PRINT'S and repeat on
every line of that print OF THE SAME `direction` (a print has lines in up swings and in down swings, and there they are
mirrored), as do the print's place, time, price, `print_is` and `step_3_direction`; the others are THE SWING'S (one
print can be the peak of one swing and not of another).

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
SOURCE = ("root.swing_rides over the stored tape trades and the swing list of root.price_swings (the stored helper also opens the two "
          "stored line files; nothing of them is used here)")
RIDING = ("at the tick, to one who took this low as his start: nothing of the tape later than this print is in it. The low is known as a "
          "low from the first print away from it, never at the low itself; nothing at the tick says which unbroken low is the bigger swing's")
WHEN_THE_SWING_IS_OVER = "only afterwards: when the swing is over (its low has broken, or the trade day has ended)"
WHEN_PRICE_PRINTS_ABOVE = ("only afterwards: when price has printed above this print, or the trade day has ended (for a peak that is after "
                           "its swing is already over)")
WHICHEVER_FIRST = ("only afterwards: at the first print below the swing's low or the first print above this print, whichever comes first, "
                   "or when the trade day has ended")
AFTERWARDS = (WHEN_THE_SWING_IS_OVER, WHEN_PRICE_PRINTS_ABOVE, WHICHEVER_FIRST)
THE_PRINTS_OWN = ("dip_that_followed", "printed_above_again", "seconds_to_above_again")     # the same on every line of one print and way
OTHER_WAY = {"up": "down", "down": "up"}
PRINT_IS = ("higher", "lower")
GROUPS = ((1, 1, "1"), (2, 4, "2 to 4"), (5, 9, "5 to 9"), (10, 19, "10 to 19"), (20, None, "20 or more"))

COLUMNS = [   # (name, what, known)
    ("trade_day", "the trade day", RIDING),
    ("direction", "the swing's way: up (from a low) or down (from a high; mirrored)", RIDING),
    ("swing", "the swing of step 1's list (its number within its own way: a swing is named by `direction` and `swing`)", WHEN_THE_SWING_IS_OVER),
    ("swing_touch", "that swing's touch of its low", WHEN_THE_SWING_IS_OVER),
    ("swing_steps", "that swing's size in price steps, from its low to the furthest it reached", WHEN_THE_SWING_IS_OVER),
    ("print_position_on_tape", "this print: a print inside the swing's life whose price differs from the print before", RIDING),
    ("received_ns", "its received time", RIDING),
    ("price", "its price", RIDING),
    ("print_is", "higher or lower than the print before", RIDING),
    ("step_3_direction", "the `direction` of this same print's line in step 3's table (candidate 'a new price'): the other way for a "
                         "higher print, the swing's own way for a lower print", RIDING),
    ("low_price", "the price of the low the swing began at", RIDING),
    ("low_last_position_on_tape", "the last print at that low before the swing", RIDING),
    ("steps_up_so_far", "price steps from the swing's low to this print", RIDING),
    ("seconds_riding", "seconds from the last print at the low to this print", RIDING),
    ("tape_trades_riding", "prints from the last print at the low to this print", RIDING),
    ("new_high_of_the_ride", "true where this print is above every print of the swing before it", RIDING),
    ("steps_below_the_high_so_far", "price steps from the swing's high so far down to this print (0 at a new high, and 0 where price is back AT "
                                    "the high so far: `new_high_of_the_ride` tells the two apart)", RIDING),
    ("seconds_since_the_high_so_far", "seconds from the first print at the swing's high so far to this print (0 at a new high)", RIDING),
    ("new_highs_before", "how many new highs of the swing came before this print", RIDING),
    ("deepest_dip_so_far", "the most price steps the swing had come back from a high of its own BEFORE this print (the dip this print "
                           "itself makes is `steps_below_the_high_so_far`: at a lower print the deepest dip up to and including it is the larger of the two)", RIDING),
    ("the_peak", "true where this print is the swing's furthest: the first print at the highest price of its life (where the low never "
                 "broke, `seconds_to_the_low_breaking` empty, it is only the furthest by the trade day's end)", WHEN_THE_SWING_IS_OVER),
    ("after_the_peak", "true where this print comes after the peak: the high so far is the peak, and this is the way back that ended "
                       "the swing (or ran to the trade day's end)", WHEN_THE_SWING_IS_OVER),
    ("steps_still_to_come", "price steps from this print to the peak (0 at the peak; EMPTY AFTER IT: the ride went no further. Those lines are "
                            "kept beside the others in any count: to drop the empty cells is to choose the lines by what came later). FURTHER IS BETTER", WHEN_THE_SWING_IS_OVER),
    ("seconds_to_the_peak", "seconds from this print to the peak (empty after it)", WHEN_THE_SWING_IS_OVER),
    ("dip_that_followed", "price steps price went below this print before printing above it, or to the trade day's end (0: the next "
                          "change of price was higher). For a higher print it is step 3's `steps_still_to_go` of this same print", WHEN_PRICE_PRINTS_ABOVE),
    ("printed_above_again", "true where price printed above this print before the trade day ended", WHEN_PRICE_PRINTS_ABOVE),
    ("seconds_to_above_again", "seconds from this print to the first print above it", WHEN_PRICE_PRINTS_ABOVE),
    ("dip_went_below_the_low", "true where price printed below the swing's low before printing above this print", WHICHEVER_FIRST),
    ("seconds_to_the_low_breaking", "seconds from this print to the first print below the swing's low (empty where the low never broke)",
     WHEN_THE_SWING_IS_OVER),
]
NAMES = [name for name, _, _ in COLUMNS]
RIDING_COLUMNS = [name for name, _, known in COLUMNS if known == RIDING]


def rides(day: str, s: dict, swings: list) -> dict:
    """One line a print at a new price inside every swing's life: the columns of COLUMNS, each an array or a list."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    at, n = s["time"].astype(np.int64), len(s["time"])
    again, low_after = {}, {}                  # for every print: the first later print above it, and the lowest print before that one
    for sd in (1, -1):
        q = sd * steps
        again[sd] = _nearest(-q)[1].astype(np.int64)
        low_after[sd] = np.array([q[k:a].min() for k, a in enumerate(again[sd])], np.int64)
    parts = {name: [] for name in NAMES}
    for w in swings:
        sd = 1 if w["direction"] == "up" else -1
        o, top = place[w["origin_last_position_on_tape"]], place[w["furthest_position_on_tape"]]
        end = place[w["break_position_on_tape"]] if w["broken"] else n          # the life: up to the print that breaks the low
        q = sd * steps[o:end]
        checks.need(o < top < end and int(q[top - o] - q[0]) == w["steps"] == int(q.max() - q[0]) and int(q.min()) == int(q[0]),
                    f"swing {w['swing']}: its life is not from its low to the print that breaks it")
        high = np.maximum.accumulate(q)
        new = np.r_[False, q[1:] > high[:-1]]
        new_before = np.cumsum(new) - new
        dip = np.maximum.accumulate(high - q)
        high_at = np.maximum.accumulate(np.where(np.r_[True, new[1:]], np.arange(len(q)), 0))     # the first print at the high so far
        i = np.flatnonzero(np.r_[False, q[1:] != q[:-1]])
        k, m = o + i, len(i)
        higher, to_peak = q[i] > q[i - 1], k <= top
        low = int(q[0])
        line = dict(
            trade_day=np.full(m, day), direction=np.full(m, w["direction"]), swing=np.full(m, w["swing"]), swing_touch=np.full(m, w["touch"]),
            swing_steps=np.full(m, w["steps"]), print_position_on_tape=s["position"][k], received_ns=at[k], price=s["price"][k],
            print_is=np.where(higher, *PRINT_IS), step_3_direction=np.where(higher, OTHER_WAY[w["direction"]], w["direction"]),
            low_price=np.full(m, float(s["price"][o])), low_last_position_on_tape=np.full(m, int(s["position"][o])),
            steps_up_so_far=q[i] - low, seconds_riding=(at[k] - at[o]) / NS_PER_SECOND, tape_trades_riding=i,
            new_high_of_the_ride=new[i], steps_below_the_high_so_far=high[i] - q[i],
            seconds_since_the_high_so_far=(at[k] - at[o + high_at[i]]) / NS_PER_SECOND, new_highs_before=new_before[i],
            deepest_dip_so_far=dip[i - 1], the_peak=k == top, after_the_peak=k > top,
            steps_still_to_come=np.where(to_peak, (q[top - o] - q[i]).astype(float), np.nan),
            seconds_to_the_peak=np.where(to_peak, (at[top] - at[k]) / NS_PER_SECOND, np.nan),
            dip_that_followed=q[i] - low_after[sd][k], printed_above_again=again[sd][k] < n,
            seconds_to_above_again=np.where(again[sd][k] < n, (at[np.minimum(again[sd][k], n - 1)] - at[k]) / NS_PER_SECOND, np.nan),
            dip_went_below_the_low=low_after[sd][k] < low,
            seconds_to_the_low_breaking=(at[end] - at[k]) / NS_PER_SECOND if w["broken"] else np.full(m, np.nan))
        for name in NAMES:
            parts[name].append(line[name])
    return {name: np.concatenate(parts[name]) for name in NAMES}


def counts_of(lines: dict) -> dict:
    """By the swing's way and its size (grouped only to be read; every size is in the table): the swings, the LINES (a print inside
    several swings is a line in each: these are not counts of prints), and the lines by what they are."""
    size = np.select([(lines["swing_steps"] >= lo) & (lines["swing_steps"] <= (hi or 10 ** 9)) for lo, hi, _ in GROUPS], [g for _, _, g in GROUPS], "")
    way, higher = lines["direction"], lines["print_is"] == "higher"
    out = {}
    for direction in ("up", "down"):
        for _, _, group in GROUPS:
            m = (way == direction) & (size == group)
            if m.any():
                out[f"{direction} | swing of {group} steps"] = dict(
                    swings=int(len(np.unique(lines["swing"][m]))), lines=int(m.sum()),
                    distinct_prints=int(len(np.unique(lines["print_position_on_tape"][m]))),
                    distinct_peak_prints=int(len(np.unique(lines["print_position_on_tape"][m & lines["the_peak"]]))),
                    higher_prints_that_are_new_highs_and_not_the_peak=int((m & lines["new_high_of_the_ride"] & ~lines["the_peak"]).sum()),
                    higher_prints_not_a_new_high_before_the_peak=int((m & higher & ~lines["new_high_of_the_ride"] & ~lines["after_the_peak"]).sum()),
                    peaks=int((m & lines["the_peak"]).sum()),
                    lower_prints_before_the_peak=int((m & ~higher & ~lines["after_the_peak"]).sum()),
                    lower_prints_after_the_peak=int((m & ~higher & lines["after_the_peak"]).sum()),
                    higher_prints_after_the_peak=int((m & higher & lines["after_the_peak"]).sum()))
    return out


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
    floats = ("steps_still_to_come", "seconds_to_the_peak", "seconds_to_above_again", "seconds_to_the_low_breaking")       # empty where not a number
    table = pa.table({column: pa.array(lines[column], from_pandas=True) if column in floats else pa.array(lines[column]) for column in NAMES})
    table = table.set_column(NAMES.index("steps_still_to_come"), "steps_still_to_come", table.column("steps_still_to_come").cast(pa.int64()))
    pq.write_table(table, out / name, compression="zstd")
    receipt = dict(
        what="the bigger swings, step 4: the ride. Every print at a new price inside every swing's life, on the way up and on the way back",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: what stood, what came, and what explains each group; "
                       "further is better (Greg, 2026-12-26)",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), swings=len(swings),
        files={name: dict(lines=table.num_rows, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())},
        columns=[dict(name=n, what=w, known=k) for n, w, k in COLUMNS],
        what_stood_at_each_print="in step 3's table (afterwards/swing-candidates/): the line with candidate 'a new price', the same "
                                 "print_position_on_tape and direction equal to this table's step_3_direction",
        every_size_is_kept="the small swings sit inside the big ones, so ONE PRINT HAS A LINE IN EVERY SWING IT IS INSIDE: in the counts "
                           "below `lines` and the six kinds are counts of lines, not of prints; `distinct_prints` and `distinct_peak_prints` "
                           "are counts of prints",
        whose_a_column_is=dict(the_prints_own=list(THE_PRINTS_OWN), note="they repeat on every line of one print of the same direction (the two "
                               "ways are mirrored), as do the print's place, time, price, print_is and step_3_direction; the other columns are "
                               "the swing's: one print can be the peak of one swing and not of another, and the swings of a low's later "
                               "touches lie inside the swing of its first touch and can end at the same peak"),
        not_known_at_the_tick="a low is known as a low only from the first print away from it, and nothing at the tick says which unbroken "
                              "low is the bigger swing's; this table lies in afterwards/ and is never handed to a decider as it is",
        lines_are_chosen_by_nothing_later="from the first print away from a low until that low breaks, every print at a new price has a line",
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
