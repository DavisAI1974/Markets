"""THE BIGGER SWINGS, STEP 3: every candidate for a turn, with everything that stood at its tick beside how far price then went.

Greg's gameplan (markets-data `GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`, step 3): "Every new low made on a way down is a
candidate. What stood at the tick at the lows that turned that did not stand at the lows that kept falling." HOW IT IS
READ (his words, 2026-12-26): "There is no right or wrong answers in this portion. There is only why and how"; "We want
explains it"; "Anything that goes further is better". So this program COUNTS NOTHING AS RIGHT OR WRONG AND DRAWS NO LINE:
it lays one line a candidate, what stood beside what came, and how far price went is carried as the amount it is.

TWO KINDS OF CANDIDATE, both ways, none left out:
  "a new price"       every FIRST PRINT at a price below the print before it (a candidate for a turn UP: a new low on a way
                      down, however short the way) and every first print at a price above the print before it (a candidate
                      for a turn DOWN). A turn up is read from the low side and a turn down from the high side, mirrored:
                      the words "low", "fell" and "below" of the columns mean, for a down candidate, high, rose and above.
  "a line came over"  every hump of the stored 20-second line and of the stored 60-second line at its first read: step 2's
                      table as `root.swing_turns.humps` makes it (an up candidate where the line came to the buying side).

BESIDE EACH CANDIDATE, KNOWN AT ITS TICK (nothing later of the tape is in any of these; a read of a line and a row are
laid by their place on the tape, never by the nanosecond alone):
  the row             THE STORED ROW THAT STOOD: for a candidate made by a trade, the row of that trade's own tick; for a
                      line that came over as trades left its span, with no tick of its own, the last stored row received up
                      to that moment. THE ROW OF A TRADE SHOWS THE BOOK BEFORE THE TRADE TOOK FROM IT: the tape's trade
                      message changes nothing in the book, and the fills of the same exchange event are counted on the rows
                      that follow (thousandths of a second later; reviewer run 1038, B). So at a new low the best bid, its
                      size and its orders are those the trade met WHERE THE PRINT IS AT THE BEST BID (`print_price` against
                      `at.rows.best_bid` tells which: some prints are below it, at the ask or between; reviewer run 1039,
                      G), and a stretch's tape sums hold the candidate's own trade
                      while the book's `filled` columns do not yet. For a line that came over as trades left, the `at.`
                      columns stand at that row, before the line came over: they differ from `line20_value_at` and rightly.
  at.<layer>.<column> every column of every stored per-tick layer that the known-at table places at the row's own tick
                      (`tools/kgraph/known_at.py`, kind `tick`), on that row. Nothing of them is chosen and none is left out
                      but the one named in `LATER_THAN_ITS_TICK` (filled only when the next row arrives).
  line20_*, line60_*  each stored line as it stood at the candidate, and how long it had stood so.
  fell_from_*         the way in: the high price fell from since it last printed at or below the candidate's price.
  over.<stretch>.*    what was traded on the tape and what was done to the book over four stretches that END AT the candidate:
                      `20s` and `60s` (the spans of the two lines' own formulas; no other span is used) and `off20` and `off60`
                      (since each line was last on the candidate's side).
AFTERWARDS (known only once price has printed beyond the low, or the trade day has ended): how far price went the
candidate's way before that, when, and whether the low was passed. FURTHER IS BETTER; there is no pass mark.

The dipole is the stored 60-second line and the exhaustion the stored 20-second line; no line is made here. Each trade day
its own. Gross: no fee, fill or cost. Trade day 2023-10-18 is refused before anything of it is read.

    python3 -m root.swing_candidates <trade day> --rows <the trade day's daily files> --out <a folder outside them>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from . import checks, tape
from . import leg_renders as LR
from . import price_swings as PS
from . import swing_turns as ST
from .price_swings import NS_PER_SECOND, parse_trade_day
from .trade_renders import trade_day_bounds

PLACE = "afterwards/swing-candidates/"
WHY_PLACE = "the table holds what came after each candidate beside what stood at it; what came is known only afterwards"
SOURCE = ("root.swing_candidates over the stored tape trades, the stored 20-second and 60-second lines, step 2's humps "
          "(root.swing_turns) and every stored per-tick layer of the daily files")
KINDS = ("a new price", "a line came over")
SPANS = {"20s": 20, "60s": 60}                     # the spans of the two lines' own formulas (root.leg_renders.LINES); no other
STRETCHES = ("20s", "60s", "off20", "off60")
STANDS = {1: "on this side", -1: "on the other side", 0: "at zero or empty"}
AT_THE_TICK = "at the candidate's tick: nothing of the tape later than the candidate is in it"
AFTERWARDS = "only afterwards: once price has printed beyond the low or the trade day has ended"
TAPE_SIDES = ("bought", "sold", "no_side")
GROUPS = ((0, 0, "0"), (1, 1, "1"), (2, 4, "2 to 4"), (5, 9, "5 to 9"), (10, 19, "10 to 19"), (20, None, "20 or more"))

OWN = [   # (name, what, known)
    ("trade_day", "the trade day", AT_THE_TICK),
    ("candidate", "the kind of candidate: 'a new price' or 'a line came over'", AT_THE_TICK),
    ("direction", "up: a candidate for a turn up (read from the low side); down: for a turn down (mirrored)", AT_THE_TICK),
    ("line", "for 'a line came over': which line (line20 the 20-second exhaustion line, line60 the 60-second dipole line)", AT_THE_TICK),
    ("hump", "for 'a line came over': the hump's number in step 2's table", AT_THE_TICK),
    ("began_received_ns", "the candidate's moment: its print's received time, or the moment trades left the line's span", AT_THE_TICK),
    ("began_by", "'a trade' or 'trades leaving' (a line came over with no tick of its own)", AT_THE_TICK),
    ("print_position_on_tape", "the print standing at the candidate: its own print, or the last before trades leaving", AT_THE_TICK),
    ("print_price", "that print's price", AT_THE_TICK),
    ("row_position_on_tape", "the stored row that stood (see the head of the program)", AT_THE_TICK),
    ("row_received_ns", "that row's received time", AT_THE_TICK),
    ("row_shares_the_moment", "for 'trades leaving': true where that row was received in the very nanosecond of the moment", AT_THE_TICK),
    ("low_price", "the low the candidate stands on: for 'a new price' its own price; for 'a line came over' the low of the "
                  "stretch the line was off this side (step 2)", AT_THE_TICK),
    ("low_position_on_tape", "the last print at that low up to the candidate", AT_THE_TICK),
    ("steps_from_the_low", "price steps from that low to the candidate's print (0 for 'a new price')", AT_THE_TICK),
    ("seconds_from_the_low", "seconds from that low's print to the candidate", AT_THE_TICK),
    ("tape_trades_from_the_low", "prints from that low's print to the candidate's", AT_THE_TICK),
    ("price_last_at_or_below", "where price last printed at or below the candidate's price before the way in: 'at this price' "
                               "(the price is one it came away from before), 'below it', or 'not on this trade day'; empty "
                               "where the print before was already at or below it", AT_THE_TICK),
    ("fell_from_price", "the high of the way in: the highest print since price last printed at or below the candidate's price", AT_THE_TICK),
    ("fell_from_position_on_tape", "the last print at that high", AT_THE_TICK),
    ("steps_fell", "price steps from that high down to the candidate's print", AT_THE_TICK),
    ("seconds_fell", "seconds from that high's print to the candidate", AT_THE_TICK),
    ("tape_trades_fell", "prints from that high's print to the candidate's", AT_THE_TICK),
]
PER_LINE = [
    ("value_at", "the line's value at the candidate (the last read up to it by place on the tape)"),
    ("stands", "where the line stands at the candidate: on this side (the candidate's), on the other side, at zero or empty"),
    ("stood_so_since_received_ns", "the first read of the line's present stay (the same side of zero, or zero or empty)"),
    ("seconds_stood_so", "seconds from that read to the candidate"),
    ("off_this_side_since_received_ns", "the first read since the line was last on the candidate's side: where the line stands "
                                        "off it, the beginning of that stretch; for a hump's own line, of the stretch before it "
                                        "came over; empty where the line stood on this side without that"),
    ("seconds_off_this_side", "seconds from that read to the candidate"),
    ("off_since_the_days_first_read", "true where that stretch begins at the line's first read of the trade day: the line had not "
                                      "stood on the candidate's side before on this trade day"),
    ("most_one_sided_off_this_side", "the line's value furthest from zero on the other side inside that stretch (empty where "
                                     "it never stood on the other side in it)"),
]
OVER_TAPE = [
    ("seconds", "the stretch's length in seconds"),
    ("bought", "size bought on the tape in the stretch"), ("sold", "size sold"), ("no_side", "size printed with no side"),
    ("prints_bought", "prints bought"), ("prints_sold", "prints sold"), ("prints_no_side", "prints with no side"),
    ("steps_moved", "price steps from the print standing before the stretch to the candidate's print, the candidate's way "
                    "counted up (below zero: price moved against the candidate's way over the stretch)"),
    ("steps_above_the_low_inside", "price steps from the lowest print inside the stretch to the candidate's print"),
    ("steps_below_the_high_inside", "price steps from the highest print inside the stretch down to the candidate's print"),
]
CAME = [
    ("steps_still_to_go", "price steps from the candidate's print to the furthest price went its way before printing beyond "
                          "the low (0: it went no further). FURTHER IS BETTER", AFTERWARDS),
    ("furthest_position_on_tape", "the first print at that furthest price", AFTERWARDS),
    ("seconds_to_the_furthest", "seconds from the candidate to that print (below zero where a line came over as trades left and "
                                "price went no further: the furthest print is then the one already standing)", AFTERWARDS),
    ("steps_dipped_first", "price steps price went back toward the low after the candidate before that furthest print", AFTERWARDS),
    ("low_broken", "true where price printed beyond the low before the trade day ended", AFTERWARDS),
    ("seconds_to_the_break", "seconds from the candidate to the first print beyond the low", AFTERWARDS),
    ("low_is_swing", "the swing of step 1's list (root.price_swings) whose origin this low is, where it is one: for 'a new price', "
                     "the swing whose origin stay holds the candidate's print", AFTERWARDS),
    ("low_swing_touch", "that swing's touch of its low", AFTERWARDS),
    ("low_swing_steps", "that swing's size in price steps", AFTERWARDS),
]
LATER_THAN_ITS_TICK = {     # placed at the tick by the known-at table, yet filled only when the next row arrives (reviewer run 1038, A)
    ("calc-research_columns", "humps_begun_between_ticks"):
        "its own writer counts the humps begun AFTER this tick and BEFORE THE NEXT (root/research_columns.py): on the row of a tick "
        "it is settled only when the next row arrives, so it is NOT laid as standing at the tick. The known-at table's entry for it "
        "is to be changed to afterwards (a builder's job, before any run)",
}
NOT_LAID = {
    "the facts layers (calc-*-facts, calc-chain_peaks-before, calc-resting-ahead, dipole-peaks-facts)":
        "each holds lines known at their own moments, not one line a tick. The per-tick count of each calc facts layer (how many of "
        "its lines are known at the row) IS laid; of dipole-peaks only the place is (its four count columns are placed afterwards by "
        "the known-at table). The lines themselves are laid on the candidates in a later pass and are gone back to",
    "book-pictures (every level of the book)":
        "made at trades, 47 million lines a trade day: the best quote, its sizes and orders, the totals of each side and the "
        "level columns of the stored rows ARE laid; the deeper levels are laid in a later pass and are gone back to",
    "the columns of calc-research_columns that begin leg__, bid_run__, ask_run__, hump__, hump_between_ticks__":
        "the known-at table places them afterwards (they are filled when a later thing is known), so they are not laid as "
        "standing at the tick",
    "calc-research_columns.humps_begun_between_ticks": LATER_THAN_ITS_TICK[("calc-research_columns", "humps_begun_between_ticks")],
    "the calc-*-open-at-the-end tables": "each holds what was still open when the trade day ended: known only then",
    "info-measure (the twenty bought and twenty sold pieces and their counts)":
        "not one line a tick; the measure's own columns (info_*) of calc-research_columns ARE laid. Gone back to",
    "crypto-ng-tick-humps, research-threads, research-trace":
        "lines of humps and moves, each known when its hump or move is over; the two lines themselves are laid as they stood "
        "(line20_*, line60_*). Gone back to in a later pass",
    "native-episodes, vendor-restatements, the trade-legs-6pm-to-8pm tables, the desktop files, the picture folders":
        "not one line a tick, or pictures: not laid in this step; gone back to where a piece needs them",
    "everything under afterwards/": "known only afterwards: never laid as standing at a tick",
    "the crypto and ng program's own trades and turns": "made with its fill rule and fee settings: not laid",
}


def _f(value):
    return None if value is None or (isinstance(value, float) and np.isnan(value)) else float(value)


def tick_layers(rows_folder: Path, day: str) -> list:
    """Every stored per-tick layer and its columns that the known-at table places at the row's own tick, as (layer, parts,
    columns): the stored rows first, then the others in the table's order."""
    import pyarrow.parquet as pq
    from tools.kgraph import known_at
    out = []
    for layer in known_at.layers():
        parts = sorted(rows_folder.glob(f"{layer}-{day}-part*.parquet"))
        entry = known_at.placing_entry(layer)
        if not parts or entry is None or entry["kind"] != "tick":
            continue
        names = pq.ParquetFile(parts[0]).schema_arrow.names
        columns = [c for c in known_at.split(layer, names)["tick"] if (layer, c) not in LATER_THAN_ITS_TICK]
        if "position_on_tape" not in columns:         # not one line a tick (the book pictures): named in NOT_LAID, gone back to
            checks.need(layer == "book-pictures", f"{layer}: a per-tick layer with no place on the tape among its columns")
            continue
        out.append((layer, parts, columns))
    checks.need(out and out[0][0] == "rows", "the stored rows are not the first per-tick layer")
    return out


def stored_rows(rows_folder: Path, trade_day, layers: list) -> dict:
    """The place on the tape and the received time of EVERY stored row (the rows layer), which of them the rows gate
    passes, and the book totals so far on every row. Every per-tick layer is held to the same places."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    read = lambda parts, columns: pa.concat_tables([pq.read_table(p, columns=columns) for p in parts])
    rows = read(layers[0][1], ["position_on_tape", "received_time_ns"])
    position = rows.column("position_on_tape").to_numpy()
    received = rows.column("received_time_ns").to_numpy()
    checks.need(bool(np.all(np.diff(position) > 0)) and bool(np.all(np.diff(received) >= 0)), "the stored rows are not in tape order")
    for layer, parts, _ in layers[1:]:
        checks.need(np.array_equal(read(parts, ["position_on_tape"]).column("position_on_tape").to_numpy(), position),
                    f"{layer}: its rows are not the stored rows' places on the tape")
    gated = np.fromiter((p for p, _ in tape.rows_for_calculations(rows_folder, trade_day, [])), np.int64)
    book = [(l, p, c) for l, p, c in layers if l == "calc-book_totals"]
    checks.need(len(book) == 1, "the stored book totals are not among the per-tick layers")
    names = [c for c in book[0][2] if c != "position_on_tape"]
    totals = read(book[0][1], names)
    return dict(position=position, received=received, gated=np.isin(position, gated), book_names=names,
                book=np.column_stack([totals.column(c).to_numpy(zero_copy_only=False).astype(float) for c in names]))


def tape_trades(rows_folder: Path, day: str, s: dict) -> dict:
    """The stored tape trades' side and size, held to the trades `root.leg_renders.stored` read; with running sums."""
    kept = LR.table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", ["position_on_tape", "side", "size"])
    checks.need(np.array_equal(np.array(kept["position_on_tape"], np.int64), s["position"]), "the stored tape trades were read twice and differ")
    size = np.array(kept["size"], np.int64)
    which = {"bought": "buy", "sold": "sell", "no_side": None}
    checks.need(set(kept["side"]) <= set(which.values()), "a stored tape trade has a side that is not buy, sell or none")
    out = {}
    for name, word in which.items():
        mine = np.array([v == word for v in kept["side"]], bool)
        out[name] = np.r_[0, np.cumsum(np.where(mine, size, 0))]
        out["prints_" + name] = np.r_[0, np.cumsum(mine)]
    return out


def new_prices(s: dict) -> list:
    """Every 'a new price' candidate, as (the print, +1 up or -1 down), in tape order."""
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    change = np.sign(np.diff(steps))
    return [(int(k) + 1, int(-change[k])) for k in np.flatnonzero(change != 0)]


def _nearest(q: np.ndarray) -> tuple:
    """For every print: the last print before it at or below its price (-1: none) and the first print after it below its
    price (len: none), on the mirrored price steps `q`."""
    n = len(q)
    before, after, stack = np.full(n, -1, np.int64), np.full(n, n, np.int64), []
    for k in range(n):
        while stack and q[stack[-1]] > q[k]:
            after[stack.pop()] = k
        before[k] = stack[-1] if stack else -1
        stack.append(k)
    return before, after


def line_states(s: dict) -> dict:
    """For each line: its reads' moments, values, sides and places among the prints, the first read of each read's present
    stay, and for each way the first read of the stretch off that side each read stands in (-1: it stands on that side)."""
    out = {}
    for line, name in ST.LINES.items():
        values = s[name]
        side = ST.sides_of(values)
        index = np.arange(len(side))
        new = np.r_[True, side[1:] != side[:-1]]
        d = dict(moments=s[name + "_at"], values=values, side=side, stay=np.maximum.accumulate(np.where(new, index, 0)),
                 humps=ST.humps_of(values)[1], **s["by_tape_place"][line])
        for sd in (1, -1):
            off = side != sd
            first = off & np.r_[True, ~off[:-1]]
            d[("off", sd)] = np.where(off, np.maximum.accumulate(np.where(first, index, 0)), -1)
        out[line] = d
    return out


def read_at(d: dict, key: int, moment: int) -> int:
    """The last read of a line up to a place on the tape (`key` as `root.swing_turns.by_tape_place` numbers it; among
    reads of trades leaving after the same print, those up to `moment`). -1: none yet."""
    if key % 2 == 0:
        return int(np.searchsorted(d["key"], key, "right")) - 1
    lo, hi = int(np.searchsorted(d["key"], key, "left")), int(np.searchsorted(d["key"], key, "right"))
    return lo + int(np.searchsorted(d["moments"][lo:hi], moment, "right")) - 1


def candidates(day: str, s: dict, stored: dict, trades: dict, found: list, swings: list) -> list:
    """One line a candidate: the columns of OWN, PER_LINE for both lines, `over.` for the four stretches, and CAME."""
    place = {int(p): i for i, p in enumerate(s["position"])}
    origins = {}                                        # step 1's swings of each way, by the prints their origin stays at
    for sd, way in ((1, "up"), (-1, "down")):
        mine = [w for w in swings if w["direction"] == way]
        origins[sd] = (np.array([place[w["origin_first_position_on_tape"]] for w in mine], np.int64),
                       np.array([place[w["origin_last_position_on_tape"]] for w in mine], np.int64), mine)
    row_of = {int(p): i for i, p in enumerate(stored["position"])}
    steps = np.round(s["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64)
    at, n = s["time"], len(s["time"])
    lines = line_states(s)
    nearest = {sd: _nearest(sd * steps) for sd in (1, -1)}
    made = []
    for k, sd in new_prices(s):
        made.append(dict(candidate=KINDS[0], sd=sd, k=k, key=2 * k, began=int(at[k]), leaving=False, line=None, hump=None, a=None, step2=None))
    for f in found:
        d = lines[f["line"]]
        a, _, side = d["humps"][f["hump"]]              # the hump's own first read, by its number in step 2's table
        checks.need(int(d["moments"][a]) == f["began_received_ns"] and ST.SIDE[side] == f["side"],
                    "a hump of step 2 was not found among the line's reads")
        made.append(dict(candidate=KINDS[1], sd=1 if f["direction"] == "up" else -1, k=int(d["print"][a]), key=int(d["key"][a]),
                         began=f["began_received_ns"], leaving=bool(d["leaving"][a]), line=f["line"], hump=f["hump"], a=a, step2=f))
    out = []
    for c in made:
        sd, k, began = c["sd"], c["k"], c["began"]
        q = sd * steps
        r = {name: None for name, _, _ in OWN + CAME}
        if c["leaving"] or k < 0:
            row = int(np.searchsorted(stored["received"], began, "right")) - 1
        else:
            row = row_of[int(s["position"][k])]
        checks.need(row >= 0 and bool(stored["gated"][row]), "a candidate's row is not one the rows gate passes")
        r.update(trade_day=day, candidate=c["candidate"], direction="up" if sd == 1 else "down", line=c["line"], hump=c["hump"],
                 began_received_ns=began, began_by="trades leaving" if c["leaving"] else "a trade",
                 row_position_on_tape=int(stored["position"][row]), row_received_ns=int(stored["received"][row]),
                 row_shares_the_moment=bool(stored["received"][row] == began) if c["leaving"] else None, _row=row)
        if k >= 0:
            r.update(print_position_on_tape=int(s["position"][k]), print_price=float(s["price"][k]))
            j = int(nearest[sd][0][k])
            if j < k - 1:                               # a way in: prints above the candidate's price since price was last at or below it
                high = int(q[j + 1:k].max())
                high_at = j + 1 + int(np.flatnonzero(q[j + 1:k] == high)[-1])
                r.update(price_last_at_or_below="not on this trade day" if j < 0 else "at this price" if q[j] == q[k] else "below it",
                         fell_from_price=float(s["price"][high_at]), fell_from_position_on_tape=int(s["position"][high_at]),
                         steps_fell=int(high - q[k]), seconds_fell=(began - int(at[high_at])) / NS_PER_SECOND, tape_trades_fell=k - high_at)
        f = c["step2"]
        if f is not None:
            for name in ("low_price", "low_position_on_tape", "steps_from_the_low", "seconds_from_the_low", "tape_trades_from_the_low",
                         "steps_still_to_go", "furthest_position_on_tape", "seconds_to_the_furthest", "steps_dipped_first", "low_broken",
                         "seconds_to_the_break", "low_is_swing", "low_swing_touch", "low_swing_steps"):
                r[name] = f[name]
        else:
            broke = int(nearest[sd][1][k])
            top_at = k + int(np.argmax(q[k:broke]))
            r.update(low_price=float(s["price"][k]), low_position_on_tape=int(s["position"][k]), steps_from_the_low=0,
                     seconds_from_the_low=0.0, tape_trades_from_the_low=0, steps_still_to_go=int(q[top_at] - q[k]),
                     furthest_position_on_tape=int(s["position"][top_at]), seconds_to_the_furthest=(int(at[top_at]) - began) / NS_PER_SECOND,
                     steps_dipped_first=0, low_broken=broke < n, seconds_to_the_break=None if broke >= n else (int(at[broke]) - began) / NS_PER_SECOND)
            first, last, mine = origins[sd]
            w = int(np.searchsorted(first, k, "right")) - 1
            if w >= 0 and k <= last[w]:                 # the candidate's print is in the stay a swing of step 1 came out of
                r.update(low_is_swing=mine[w]["swing"], low_swing_touch=mine[w]["touch"], low_swing_steps=mine[w]["steps"])
        starts = {}                                     # each stretch: (its first print, the last row before it, its first moment)
        for span, seconds in SPANS.items():
            starts[span] = (int(np.searchsorted(at, began - seconds * NS_PER_SECOND, "right")),
                            int(np.searchsorted(stored["received"], began - seconds * NS_PER_SECOND, "right")) - 1,
                            began - seconds * NS_PER_SECOND)
        for line, d in lines.items():
            i = c["a"] if c["line"] == line else read_at(d, c["key"], began)
            starts["off" + line[4:]] = None
            if i < 0:
                continue
            here = int(d["side"][i])
            stay = int(d["stay"][i])
            r.update({f"{line}_value_at": _f(d["values"][i]), f"{line}_stands": STANDS[here * sd],
                      f"{line}_stood_so_since_received_ns": int(d["moments"][stay]),
                      f"{line}_seconds_stood_so": (began - int(d["moments"][stay])) / NS_PER_SECOND})
            before = i - 1 if (c["line"] == line and i > 0) else i if here != sd else -1
            since = int(d[("off", sd)][before]) if before >= 0 else -1
            if since < 0:
                continue
            last = before
            other = [x for x in range(since, last + 1) if d["side"][x] == -sd]
            far = max(other, key=lambda x: abs(d["values"][x])) if other else None
            moment = int(d["moments"][since])
            r.update({f"{line}_off_this_side_since_received_ns": moment, f"{line}_seconds_off_this_side": (began - moment) / NS_PER_SECOND,
                      f"{line}_off_since_the_days_first_read": since == 0,
                      f"{line}_most_one_sided_off_this_side": None if far is None else float(d["values"][far])})
            key = int(d["key"][since])
            if key % 2 == 0:                            # a trade took the line off this side: the stretch begins with that trade's tick
                starts["off" + line[4:]] = (key // 2, row_of[int(s["position"][key // 2])] - 1, moment)
            else:                                       # trades leaving took it off: the stretch begins after that moment
                starts["off" + line[4:]] = ((key + 1) // 2, int(np.searchsorted(stored["received"], moment, "right")) - 1, moment)
        for stretch in STRETCHES:
            if starts[stretch] is None or k < 0:
                continue
            w, row0, moment = starts[stretch]
            w = min(w, k + 1)
            o = {"seconds": (began - moment) / NS_PER_SECOND}
            for name in TAPE_SIDES:
                o[name] = int(trades[name][k + 1] - trades[name][w])
                o["prints_" + name] = int(trades["prints_" + name][k + 1] - trades["prints_" + name][w])
            o["steps_moved"] = int(q[k] - q[w - 1]) if w >= 1 else None
            inside = q[w:k + 1]
            o["steps_above_the_low_inside"] = int(q[k] - inside.min()) if len(inside) else None
            o["steps_below_the_high_inside"] = int(inside.max() - q[k]) if len(inside) else None
            if 0 <= row0 <= row:                        # empty where the stretch reaches back before the trade day's first tick
                o.update({name: None if np.isnan(v) else int(v)
                          for name, v in zip(stored["book_names"], stored["book"][row] - stored["book"][row0])})
            r.update({f"over.{stretch}.{name}": v for name, v in o.items()})
        out.append(r)
    return out


def own_columns(stored: dict) -> list:
    """Every column this program makes itself, as (name, what, known), in the table's order (the `at.` columns follow them)."""
    names = list(OWN)
    for line in ST.LINES:
        names += [(f"{line}_{name}", f"{ST.LINES[line]} ({line}): {what}", AT_THE_TICK) for name, what in PER_LINE]
    for stretch in STRETCHES:
        what = (f"over the {SPANS[stretch]} seconds up to the candidate" if stretch in SPANS else
                f"since the {stretch[3:]}-second line was last on the candidate's side, up to the candidate")
        names += [(f"over.{stretch}.{name}", f"{what}: {text}" + ("" if name == "seconds" else " (where the stretch reaches back before "
                   "the trade day's first tick: only what printed since that tick, though `seconds` still says the whole span)"),
                   AT_THE_TICK) for name, text in OVER_TAPE]
        names += [(f"over.{stretch}.{name}", f"{what}: the change of the stored book total `{name}` (calc-book_totals: a fill is "
                                             "counted on the row where the book shows it, after its trade's own row, so the fills of the candidate's "
                                             "own trade are not yet in it and those of the trades just before the stretch can be); empty where "
                                             "the stretch reaches back before the trade day's first tick", AT_THE_TICK)
                  for name in stored["book_names"]]
    return names + list(CAME)


def how_far(lines: list) -> dict:
    """How many candidates of each kind, line and way went how far (the amounts, grouped only to be read; no line is drawn)."""
    out = {}
    for r in lines:
        name = " | ".join(str(v) for v in (r["candidate"], r["line"] or "-", r["direction"]))
        cell = out.setdefault(name, dict(candidates=0, steps_still_to_go={g: 0 for _, _, g in GROUPS}, low_broken=0))
        cell["candidates"] += 1
        cell["low_broken"] += bool(r["low_broken"])
        if r["steps_still_to_go"] is not None:
            cell["steps_still_to_go"][next(g for lo, hi, g in GROUPS if r["steps_still_to_go"] >= lo and (hi is None or r["steps_still_to_go"] <= hi))] += 1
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
    s["by_tape_place"] = ST.by_tape_place(rows_folder, day, s)
    found = ST.humps(day, swings, s, ST.quote_rows(rows_folder, trade_day))
    layers = tick_layers(rows_folder, day)
    stored = stored_rows(rows_folder, trade_day, layers)
    lines = candidates(day, s, stored, tape_trades(rows_folder, day, s), found, swings)
    columns = own_columns(stored)
    table = pa.table({name: [r.get(name) for r in lines] for name, _, _ in columns})
    rows = np.array([r["_row"] for r in lines], np.int64)
    order = np.argsort(rows, kind="stable")              # the candidates by row, so each stored part is read once and alone
    back = pa.array(np.argsort(order, kind="stable"))
    laid = []
    for layer, parts, names in layers:
        edges = np.r_[0, np.cumsum([pq.ParquetFile(p).metadata.num_rows for p in parts])]
        checks.need(int(edges[-1]) == len(stored["position"]), f"{layer}: its parts do not hold one line a stored row")
        for i in range(0, len(names), 48):
            some, taken = names[i:i + 48], []
            for p, lo, hi in zip(parts, edges[:-1], edges[1:]):
                mine = rows[order][(rows[order] >= lo) & (rows[order] < hi)] - lo
                taken.append(pq.read_table(p, columns=some).take(pa.array(mine)))
            taken = pa.concat_tables(taken).take(back)
            for name in some:
                table = table.append_column(f"at.{layer}.{name}", taken.column(name))
        laid.append(dict(layer=layer, columns=len(names)))
    out.mkdir(parents=True, exist_ok=True)
    name = f"research-swing-candidates-{day}.parquet"
    pq.write_table(table, out / name, compression="zstd")
    receipt = dict(
        what="the bigger swings, step 3: every candidate for a turn, with everything that stood at its tick beside how far price then went",
        how_it_is_read="nothing is counted right or wrong and no line is drawn: what stood, what came, and what explains each group; "
                       "further is better (Greg, 2026-12-26)",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), stored_rows=int(len(stored["position"])),
        files={name: dict(lines=len(lines), columns=table.num_columns, sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())},
        columns=[dict(name=n, what=w, known=k) for n, w, k in columns],
        at_columns="at.<layer>.<column>: the column of that stored per-tick layer on the candidate's row; known " + AT_THE_TICK
                   + " (the known-at table, tools/kgraph/known_at.py, kind tick, but the one column named in "
                     "not_laid_in_this_step as filled when the next row arrives); what each column is: the layer's own CALC file "
                     "and FILES.md of the daily files",
        layers_laid=laid, not_laid_in_this_step=NOT_LAID,
        how_far_they_went=how_far(lines), seconds=round(time.time() - began, 1))
    (out / f"SWING-CANDIDATES-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, help="the trade day's daily files")
    parser.add_argument("--out", required=True, help="a folder outside the daily files")
    args = parser.parse_args()
    receipt = run(args.trade_day, args.rows, args.out)
    print(json.dumps(dict(files=receipt["files"], how_far_they_went=receipt["how_far_they_went"], seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
