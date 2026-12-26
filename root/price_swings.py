"""ROOT, the bigger swings, steps 1 and 1b: PRICE'S OWN SWINGS, WITH NO FIXED SIZE, and one picture a swing.

Greg, 2026-12-26: "For buy side, we Ideally would like to buy it at the bottom of a valley and then ride it to the top of
the peak and then sell before it flips and goes back down. Opposite for shorting it."; "And yes we want the bigger swings."
The plan and his answers: markets-data `research-union-current/GAMEPLAN_THE_BIGGER_SWINGS_20261226.md`.

THE LIST (step 1). Price is the TRADE PRINTS of the trade day in tape order (his words: "before it traded below that
low"), in whole price steps. Trades that follow each other at one price are one stay at that price. FOR EVERY LOW (a stay
whose price is below the stay before it and below the stay after it): how far price rose before it traded below that low,
and how long that took. THE SAME FOR EVERY HIGH, turned over. No least size, no least time: a swing of one step is a line
like any other; small swings sit inside big ones and each keeps its own size. A swing whose origin price was not traded
beyond by the trade day's last print is kept and marked (`broken` false): nothing is followed into another trade day.
The trade day's first stay is taken as an origin where the next stay moves away from it, and marked (what stood before
it is another trade day's).

A LINE IS NOT A TURN. When price leaves a low and comes back to that same price without trading below it, each
return is a low of its own and has its own line ("for every low"). `touch` numbers them (1 the first time price stood
at that low, 2 the next time it came back to it unbroken, and so on), `touches` says how many there were in all and
`first_touch_swing` names the first: a count of TURNS takes the lines whose `touch` is 1.

Several lows may rise to one and the same top. `farthest_to_its_peak` marks, among the swings that END AT THAT SAME
PRINT, the one that came furthest to it (the lowest low; where two lows of one price reach it, the earlier). It does
not say no lower low stood further back: a second top at the same price is another print and has its own mark.
`far_end_read_back` says the low is the lowest print since price last stood above the top (read back from the top, the
low is its far end). `whole_both_ways` is both marks together: a valley and its peak, each the other's, taken once.
Where `whole_both_ways` is false, either the origin is a turn inside a larger move (`far_end_read_back` false: price
had already come from further), or it is a later touch of the same low (`far_end_read_back` true, `touch` above 1).
Every swing stays in the list; the marks only say what each one is.

HOW FAR PRICE CAME INTO THE ORIGIN stands beside how far it went from it (`steps_into_the_origin`): read back from a
low, the highest print since price last stood below that low. A valley price fell far into and rose far out of is a
turn of a bigger swing; a low price fell one step into is a pause inside a move, however far price went on from it.

THE PICTURES (step 1b). One picture a swing, three graphs on one clock: the trade prints with the best bid and the best
ask, the 20-second line and the 60-second line as stored (the crypto formulas on the natural gas tape; above zero buying,
below zero selling; nothing is worked out anew). Three frames side by side: the whole swing, the valley close up and the
peak close up. NO FRAME IS A NUMBER OF SECONDS: the whole swing is shown with as long before its origin and after its
furthest print as it took to get from one to the other, widened to the whole of the 20-second humps at its edges; a
close-up is the 60-second line's own hump at the turn with the hump before it and the hump after it.

EVERYTHING HERE IS KNOWN ONLY AFTERWARDS (how far a swing went is known when it is over): the files belong in
`afterwards/price-swings/` of the trade day's daily files and are never handed to a decider. WHEN EACH COLUMN IS KNOWN
is said column by column (`KNOWN`, and in the receipt). NO LINE EXISTS AT ITS ORIGIN'S OWN TICK: that a price was a low
is known only at the first print that leaves it (`left_received_ns`); a join on the origin's own moment looks ahead.
PROVISIONAL AND GROSS: no
order, fill, fee or slippage; nothing is averaged; each swing its own line; each trade day its own.

    python3 -m root.price_swings <trade day> --rows <the daily files> --out <a folder outside them> [--pictures 6]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from root import checks
from root import leg_renders as LR
from root.calendar import NS_PER_SECOND, parse_trade_day, trade_day_bounds
from root.crypto_ng_tick import clock, clock_text, whole_humps

TEST_DAY = dt.date(2023, 10, 18)                       # the test's trade day: unseen until Greg says
STEPS_PER_DOLLAR = 1000                                # the contract's price step is a tenth of a cent
PLACE = "afterwards/price-swings/"
WHY_PLACE = "how far a swing went is known only when it is over, so this is known only afterwards"
SOURCE = "root.price_swings over the stored crypto-ng-tick tables and the stored rows' best bid and best ask"
WAYS = dict(up=1, down=-1)                             # a down swing is an up swing of the price turned over
ORIGIN = dict(up="valley", down="peak")
FURTHEST = dict(up="peak", down="valley")
COLUMNS = [
    ("trade_day", "the trade day, YYYYMMDD"),
    ("direction", "up: from a low to the highest print before price traded below that low; down: the same turned over"),
    ("swing", "the swing's number among the trade day's swings of its direction, in tape order of the origin"),
    ("origin_price", "the price of the origin (the low of an up swing, the high of a down swing), dollars"),
    ("origin_first_position_on_tape", "the first trade of the stay at the origin price: its place on the tape"),
    ("origin_first_received_ns", "and the moment it was received"),
    ("origin_last_position_on_tape", "the last trade of the stay at the origin price (price leaves the origin after it)"),
    ("origin_last_received_ns", "and the moment it was received"),
    ("origin_trades", "tape trades in the stay at the origin price"),
    ("left_position_on_tape", "the first print after the stay at the origin, away from it: its place on the tape. ONLY AT "
                              "THIS PRINT is the origin known to be a low (a high): the line does not exist before it"),
    ("left_received_ns", "and the moment it was received"),
    ("furthest_price", "the furthest price traded before price traded beyond the origin (or by the last print), dollars"),
    ("furthest_position_on_tape", "the first trade at the furthest price: its place on the tape"),
    ("furthest_received_ns", "and the moment it was received"),
    ("steps", "how far: price steps of a tenth of a cent from the origin to the furthest price"),
    ("seconds_to_the_furthest", "from the last trade at the origin to the first trade at the furthest price, seconds"),
    ("tape_trades_to_the_furthest", "tape trades after the last trade at the origin, to the first at the furthest price"),
    ("ticks_to_the_furthest", "places on the tape between those two trades"),
    ("broken", "true: price traded beyond the origin by the trade day's last print (that print included); false: it had not"),
    ("break_price", "the first print beyond the origin, dollars (empty where not broken)"),
    ("break_position_on_tape", "its place on the tape (empty where not broken)"),
    ("break_received_ns", "the moment it was received (empty where not broken)"),
    ("seconds_to_the_break", "from the last trade at the origin to the first print beyond it, seconds (empty where not broken)"),
    ("tape_trades_to_the_break", "tape trades after the last trade at the origin, to that print (empty where not broken)"),
    ("begins_at_the_first_print", "true: the origin is the trade day's first stay (what stood before it is not this trade day's)"),
    ("farthest_to_its_peak", "true: of the swings that end at this same furthest print, the one that came furthest"),
    ("far_end_read_back", "true: read BACK from the furthest print the origin is the far end: no print since price last "
                          "stood beyond the furthest price is beyond the origin"),
    ("whole_both_ways", "true: farthest_to_its_peak AND far_end_read_back (a valley and its peak, each the other's, taken "
                        "once: a later touch of the same low is false here though its far_end_read_back is true)"),
    ("touch", "which time price stood at this origin price without having traded beyond it in between: 1 the first, 2 the "
              "next time it came back to it, and so on (lines with the same direction, origin price and break are one low)"),
    ("touches", "how many such times there were in all for this low (known only when the low is broken or the trade day ends)"),
    ("first_touch_swing", "the swing number of touch 1 of this low (its own number where touch is 1)"),
    ("steps_into_the_origin", "how far price CAME to the origin: price steps from the furthest price on the other side since "
                              "price last stood beyond the origin, to the origin (empty for the trade day's first stay)"),
    ("came_from_price", "that furthest price on the other side, dollars"),
    ("came_from_position_on_tape", "the last trade at it before the origin: its place on the tape"),
    ("came_from_received_ns", "and the moment it was received"),
    ("seconds_into_the_origin", "from that trade to the first trade at the origin, seconds"),
    ("came_from_is_read_from_the_first_print", "true: price never stood beyond the origin earlier in the trade day, so how far "
                                               "it came is read from the trade day's first print on (what stood before is not this trade day's)"),
]
NAMES = [name for name, _ in COLUMNS]
AT_THE_LEAVING = ("at the print that leaves the origin (left_received_ns), never earlier: only then is the origin a low "
                  "or a high and only then does the line exist; it uses nothing received after that print")
AT_THE_END = "only when the swing is over: at its break, or at the trade day's last print where it was not broken"
_OVER = {"furthest_price", "furthest_position_on_tape", "furthest_received_ns", "steps", "seconds_to_the_furthest",
         "tape_trades_to_the_furthest", "ticks_to_the_furthest", "broken", "break_price", "break_position_on_tape",
         "break_received_ns", "seconds_to_the_break", "tape_trades_to_the_break", "farthest_to_its_peak",
         "far_end_read_back", "whole_both_ways", "touches"}
KNOWN = {name: "the trade day" if name == "trade_day" else AT_THE_END if name in _OVER else AT_THE_LEAVING for name in NAMES}
INCHES, DPI = (22, 11), 110                            # drawing only
FRAMES = ("whole", "origin", "furthest")
GRAPHS = ("price", "exhaustion", "dipole")
SHADE = dict(buy="#d6eaf8", sell="#fadbd8")            # drawing only: a faint fill on the line's own side of zero
FILL = dict(buy="#2e86de", sell="#e74c3c")             # drawing only: where a frame is crowded the fill alone is drawn,
CROWDED = 600                                          # in full colour (the line itself would be one black band)


def refuse_the_test_day(trade_day: dt.date) -> None:
    if trade_day == TEST_DAY:
        raise SystemExit(f"refused: trade day {TEST_DAY.isoformat()} is the test and unseen until Greg says: nothing is read")


def stays(steps: np.ndarray) -> tuple:
    """Trades that follow each other at one price are one stay: the first and the last trade of each stay."""
    first = np.r_[0, np.flatnonzero(np.diff(steps) != 0) + 1]
    return first, np.r_[first[1:] - 1, len(steps) - 1]


def one_way(q: np.ndarray) -> list:
    """Every low of the stays' prices `q` and how far price rose before it traded below that low: (the low's stay, the
    stay of the highest price reached, the first stay below the low or None, whether the low is also the lowest stay
    since price last stood above that highest price, the last stay at the highest price since price last stood below
    the low (None for the trade day's first stay), whether price never stood below the low earlier in the trade day)."""
    n, beyond, waiting = len(q), np.full(len(q), -1), []
    for i in range(n):                                 # the first later stay below each stay
        while waiting and q[i] < q[waiting[-1]]:
            beyond[waiting.pop()] = i
        waiting.append(i)
    above, waiting = np.full(n, -1), []                # the last earlier stay above each stay
    for i in range(n):
        while waiting and q[waiting[-1]] <= q[i]:
            waiting.pop()
        above[i] = waiting[-1] if waiting else -1
        waiting.append(i)
    under, waiting = np.full(n, -1), []                # the last earlier stay below each stay
    for i in range(n):
        while waiting and q[waiting[-1]] >= q[i]:
            waiting.pop()
        under[i] = waiting[-1] if waiting else -1
        waiting.append(i)
    out = []
    for r in range(n - 1):
        if q[r + 1] > q[r] and (r == 0 or q[r - 1] > q[r]):
            k = int(beyond[r]) if beyond[r] >= 0 else n
            j = r + 1 + int(np.argmax(q[r + 1:k]))
            back = int(above[j])                       # read back from the top: is this low the lowest since then?
            since = int(under[r])                      # read back from the low: the highest stay since price was below it
            came = None if r == 0 else r - 1 - int(np.argmax(q[since + 1:r][::-1]))
            out.append((r, j, k if k < n else None, bool(r > back and q[r] == q[back + 1:j].min()), came, since < 0))
    return out


def swings(day: str, position: np.ndarray, at: np.ndarray, price: np.ndarray) -> list:
    """The trade day's swings, up then down, each its own line (the columns of COLUMNS)."""
    steps = np.round(price * STEPS_PER_DOLLAR).astype(np.int64)
    checks.need(bool(np.all(np.abs(price * STEPS_PER_DOLLAR - steps) < 1e-6)), "a trade's price is not a whole price step")
    first, last = stays(steps)
    seconds = lambda a, b: (int(at[b]) - int(at[a])) / NS_PER_SECOND
    rows = []
    for direction, turn in WAYS.items():
        found = one_way(turn * steps[first])
        best = {}                                      # for each furthest stay: the swing that came furthest to it
        lows = {}                                      # one low: the same origin price and the same break (or none)
        for number, (r, j, k, *_) in enumerate(found):
            far = abs(int(steps[first[j]] - steps[first[r]]))
            if j not in best or far > best[j][0]:
                best[j] = (far, number)
            lows.setdefault((int(steps[first[r]]), k), []).append(number)
        touch = {number: (place, len(some), some[0]) for some in lows.values() for place, number in enumerate(some, 1)}
        for number, (r, j, k, back, came, never) in enumerate(found):
            o, f = int(last[r]), int(first[j])
            b = None if k is None else int(first[k])
            c = None if came is None else int(last[came])
            rows.append(dict(
                trade_day=day, direction=direction, swing=number,
                origin_price=float(price[o]), origin_first_position_on_tape=int(position[first[r]]),
                origin_first_received_ns=int(at[first[r]]), origin_last_position_on_tape=int(position[o]),
                origin_last_received_ns=int(at[o]), origin_trades=o - int(first[r]) + 1,
                left_position_on_tape=int(position[o + 1]), left_received_ns=int(at[o + 1]),
                furthest_price=float(price[f]), furthest_position_on_tape=int(position[f]), furthest_received_ns=int(at[f]),
                steps=abs(int(steps[f] - steps[o])), seconds_to_the_furthest=seconds(o, f),
                tape_trades_to_the_furthest=f - o, ticks_to_the_furthest=int(position[f] - position[o]),
                broken=b is not None, break_price=None if b is None else float(price[b]),
                break_position_on_tape=None if b is None else int(position[b]),
                break_received_ns=None if b is None else int(at[b]),
                seconds_to_the_break=None if b is None else seconds(o, b),
                tape_trades_to_the_break=None if b is None else b - o,
                begins_at_the_first_print=r == 0, farthest_to_its_peak=best[j][1] == number,
                far_end_read_back=back, whole_both_ways=back and best[j][1] == number,
                touch=touch[number][0], touches=touch[number][1], first_touch_swing=touch[number][2],
                steps_into_the_origin=None if c is None else abs(int(steps[c] - steps[o])),
                came_from_price=None if c is None else float(price[c]),
                came_from_position_on_tape=None if c is None else int(position[c]),
                came_from_received_ns=None if c is None else int(at[c]),
                seconds_into_the_origin=None if c is None else seconds(c, int(first[r])),
                came_from_is_read_from_the_first_print=never))
    return rows


def side(r: dict) -> int:
    """The smaller of a swing's two sides: how far price came into its origin and how far it went from it. The trade
    day's first stay has only the one side this trade day shows."""
    return r["steps"] if r["steps_into_the_origin"] is None else min(r["steps"], r["steps_into_the_origin"])


def picks(rows: list, direction: str, pictures: int) -> list:
    """Which swings are drawn for a first look, by HOW FAR price moved (Greg, 2026-12-26). A swing is read here as A TURN
    with two sides: how far price came into its origin and how far it went from it. Taken from the turns whose two
    sides are both more than one step; where one turn was touched again (the same price came from and the same furthest
    print) the first touch is taken. Laid from the farthest to the nearest by the SMALLER side, then the more even
    turn first (the larger side), then tape order: the FARTHEST; THE MIDDLE OF THE FARTHEST THIRD (our choice, said on
    the page: of the turns whose smaller side is that of the middle turn of the farthest third, the most even ones,
    spread evenly through the trade day); THE MIDDLE OF THE LIST and THE NEAREST the same way (the nearest only where
    its smaller side is not the middle's).
    A swing is drawn once. Returns (group, swing line) pairs."""
    larger = lambda r: max(r["steps"], r["steps_into_the_origin"] or 0)
    seen, turns = set(), []
    for r in sorted((r for r in rows if r["direction"] == direction and side(r) > 1), key=lambda r: r["swing"]):
        touch = (r["came_from_position_on_tape"], r["furthest_position_on_tape"])
        if touch[0] is None or touch not in seen:
            seen.add(touch)
            turns.append(r)
    laid = sorted(turns, key=lambda r: (-side(r), larger(r), r["swing"]))
    if not laid:
        return []
    out, taken = [], set()

    def take(group, some):
        for r in some:
            if r["swing"] not in taken:
                taken.add(r["swing"])
                out.append((group, r))

    def most_even(size):
        some = [r for r in laid if side(r) == size and r["swing"] not in taken]
        kept = []
        for r in some:                                 # laid already puts the more even turn first
            if len(kept) >= pictures and larger(r) != larger(kept[-1]):
                break
            kept.append(r)
        kept.sort(key=lambda r: r["swing"])
        return kept if len(kept) <= pictures else [kept[int(v)] for v in np.linspace(0, len(kept) - 1, pictures).round()]

    take("farthest", laid[:pictures])
    third = laid[:len(laid) // 3]
    if third:
        take("middle-of-the-farthest-third", most_even(side(third[len(third) // 2])))
    at_the_middle, at_the_end = side(laid[len(laid) // 2]), side(laid[-1])
    take("middle-of-the-list", most_even(at_the_middle))
    if at_the_end != at_the_middle:
        take("nearest", most_even(at_the_end))
    return out


def three_humps(moments, values, first: int, last: int, opens: int, closes: int) -> tuple:
    """A close-up's two edges, said by the line itself: its hump at the turn, the hump before and the hump after."""
    left, right = whole_humps(moments, values, first, last, opens, closes)
    return whole_humps(moments, values, left, right, opens, closes)


def frames(row: dict, s: dict, opens: int, closes: int) -> dict:
    o_first, o_last, far = row["origin_first_received_ns"], row["origin_last_received_ns"], row["furthest_received_ns"]
    took = far - o_last
    whole = whole_humps(s["exhaustion_at"], s["exhaustion"], max(o_first - took, opens), min(far + took, closes), opens, closes)
    return dict(whole=whole,
                origin=three_humps(s["dipole_at"], s["dipole"], o_first, o_last, opens, closes),
                furthest=three_humps(s["dipole_at"], s["dipole"], far, far, opens, closes))


def draw(path: Path, row: dict, group: str, s: dict, quotes: dict, opens: int, closes: int) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    direction = row["direction"]
    origin, furthest = ORIGIN[direction], FURTHEST[direction]
    marks = {origin: (row["origin_last_received_ns"], row["origin_price"]), furthest: (row["furthest_received_ns"], row["furthest_price"])}
    look = dict(valley=("^", "#1e8449"), peak=("v", "#922b21"))
    figure, axes = plt.subplots(len(GRAPHS), len(FRAMES), figsize=INCHES, sharex="col", gridspec_kw=dict(hspace=0.12, wspace=0.16))
    edges = frames(row, s, opens, closes)
    for c, frame in enumerate(FRAMES):
        first, last = edges[frame]
        zero = dict(whole=None, origin=row["origin_last_received_ns"], furthest=row["furthest_received_ns"])[frame]
        x = (lambda ns: [clock(int(v)) for v in np.atleast_1d(ns)]) if zero is None else \
            (lambda ns: (np.atleast_1d(ns).astype(np.int64) - zero) / NS_PER_SECOND)
        axis = axes[0][c]
        a, b = np.searchsorted(s["time"], first, "left"), np.searchsorted(s["time"], last, "right")
        for name, colour in (("bid", "#2e86de"), ("ask", "#e74c3c")):
            qa, qv = LR.cut(quotes[name + "_at"], quotes[name], first, last)
            axis.step(x(qa), qv, where="post", color=colour, lw=1.0, label="best " + name)
        axis.plot(x(s["time"][a:b]), s["price"][a:b], color="#7f8c8d", lw=0.4, zorder=3)
        axis.plot(x(s["time"][a:b]), s["price"][a:b], color="#17202a", ls="none", marker=".", ms=3.5, zorder=4,
                  label="trade prints (joined in tape order)")
        for name, (moment, where) in marks.items():
            if first <= moment <= last:
                axis.scatter(x(moment), [where], marker=look[name][0], s=90, color=look[name][1], zorder=5,
                             label=f"the {name}: {where:.3f} at {clock_text(moment)[:12]}")
        axis.set_ylabel("price, dollars")
        axis.legend(fontsize=6, loc="best")
        whole_words = "THE WHOLE SWING, with as long before and after as it took (Eastern clock)"
        axis.set_title(dict(whole=whole_words,
                            origin=f"THE {origin.upper()} CLOSE UP: the 60-second line's hump at it, the one before, the one after",
                            furthest=f"THE {furthest.upper()} CLOSE UP: the same at the {furthest}")[frame], fontsize=9, loc="left")
        for g, name in ((1, "exhaustion"), (2, "dipole")):
            axis = axes[g][c]
            la, lv = LR.cut(s[name + "_at"], s[name], first, last)
            xs = x(la)
            crowded = len(la) > CROWDED                # drawing only: a long frame holds thousands of reads
            filled = np.nan_to_num(lv)
            axis.fill_between(xs, 0, filled, where=filled > 0, step="post", color=FILL["buy"] if crowded else SHADE["buy"], lw=0)
            axis.fill_between(xs, 0, filled, where=filled < 0, step="post", color=FILL["sell"] if crowded else SHADE["sell"], lw=0)
            if not crowded:
                axis.step(xs, lv, where="post", color="#17202a", lw=0.7)
            axis.axhline(0, color="#7f8c8d", lw=0.5)
            axis.set_ylim(-LR.LEAN_LIMIT, LR.LEAN_LIMIT)
            axis.set_ylabel(f"the {LR.LINES[name][1]}-second line\n(above zero buying, below selling)", fontsize=8)
        for g in range(len(GRAPHS)):
            for name, (moment, _) in marks.items():
                if first <= moment <= last:
                    axes[g][c].axvline(x(moment)[0], color=look[name][1], lw=0.7, ls=":")
            if row["broken"] and first <= row["break_received_ns"] <= last:
                axes[g][c].axvline(x(row["break_received_ns"])[0], color="#7f8c8d", lw=0.7, ls="--")
            axes[g][c].grid(alpha=0.25)
            axes[g][c].tick_params(labelsize=7)
        axes[-1][c].set_xlabel("Eastern clock" if zero is None else
                               f"seconds from the {origin if frame == 'origin' else furthest} (each read at its own nanosecond)", fontsize=8)
    day = parse_trade_day(row["trade_day"])
    ending = (f"price traded beyond the {origin} {row['seconds_to_the_break']:,.1f} s after it (grey dashes)" if row["broken"]
              else f"the {origin} was NOT traded beyond by the trade day's last print")
    figure.suptitle(
        f"Trade day {day:%a %b %d, %Y}: {direction.upper()} swing {row['swing']} ({group}): {row['steps']} price steps, "
        f"{row['origin_price']:.3f} to {row['furthest_price']:.3f}, in {row['seconds_to_the_furthest']:,.1f} s, "
        f"{row['tape_trades_to_the_furthest']:,} tape trades, {row['ticks_to_the_furthest']:,} ticks;\n{ending}"
        + ("; begins at the trade day's first print" if row["begins_at_the_first_print"] else
           f"; price had come {row['steps_into_the_origin']} steps into the {origin} in {row['seconds_into_the_origin']:,.1f} s"
           + (" (read from the trade day's first print)" if row["came_from_is_read_from_the_first_print"] else ""))
        + ("" if row["whole_both_ways"] else f"; read back from the {furthest} this {origin} is not its far end")
        + ".  PROVISIONAL AND GROSS; known only afterwards.", fontsize=10, y=0.94)
    figure.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(figure)
    raw = path.read_bytes()
    return dict(file=path.name, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def _count(values) -> dict:
    seen = {}
    for v in values:
        seen[v] = seen.get(v, 0) + 1
    return {str(k): seen[k] for k in sorted(seen)}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(day, rows_folder, out, pictures: int = 6) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    trade_day = parse_trade_day(str(day))
    refuse_the_test_day(trade_day)
    day, rows_folder, out = f"{trade_day:%Y%m%d}", Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents],
                "the output folder is inside the daily files: give a folder outside them")
    began = time.time()
    s = LR.stored(rows_folder, day)
    opens, closes = trade_day_bounds(trade_day)
    checks.need(opens <= int(s["time"][0]) and int(s["time"][-1]) < closes, "a stored trade is outside the trade day")
    rows = swings(day, s["position"], s["time"], s["price"])
    out.mkdir(parents=True, exist_ok=True)
    earlier = sorted(out.glob(f"price-swing-{day}-*.png"))  # this program's own earlier pictures of this trade day: a
    for path in earlier:                                    # picture never stays beside a receipt that does not name it
        path.unlink()
    table = out / f"research-price-swings-{day}.parquet"
    pq.write_table(pa.table({name: [r[name] for r in rows] for name in NAMES}), table)
    counts = {}
    for direction in WAYS:
        mine = [r for r in rows if r["direction"] == direction]
        by_steps = {}
        for r in mine:
            by_steps[r["steps"]] = by_steps.get(r["steps"], 0) + 1
        farthest = [r for r in mine if r["farthest_to_its_peak"]]
        counts[direction] = dict(
            swings=len(mine), not_broken_by_the_last_print=sum(not r["broken"] for r in mine),
            first_touches=sum(r["touch"] == 1 for r in mine), later_touches_of_the_same_low=sum(r["touch"] > 1 for r in mine),
            lows_by_touches=_count(r["touches"] for r in mine if r["touch"] == 1),
            far_end_read_back=sum(r["far_end_read_back"] for r in mine),
            farthest_to_its_peak=len(farthest), farthest_to_its_peak_of_more_than_one_step=sum(r["steps"] > 1 for r in farthest),
            both_sides_more_than_one_step=sum(side(r) > 1 for r in mine),
            both_sides_more_than_one_step_by_the_smaller_side=_count(side(r) for r in mine if side(r) > 1),
            whole_both_ways=sum(r["whole_both_ways"] for r in mine),
            whole_both_ways_of_more_than_one_step=sum(r["whole_both_ways"] and r["steps"] > 1 for r in mine),
            whole_both_ways_by_steps=dict(sorted(((str(k), sum(r["whole_both_ways"] and r["steps"] == k for r in mine))
                                                  for k in sorted(by_steps)), key=lambda kv: int(kv[0]))),
            swings_by_steps={str(k): by_steps[k] for k in sorted(by_steps)})
    drawn = []
    if pictures:
        from root import trade_renders as TR
        quotes = TR.quotes(rows_folder, trade_day)
        for direction in WAYS:
            for place, (group, row) in enumerate(picks(rows, direction, pictures), 1):
                name = f"price-swing-{day}-{direction}-{place:03d}-{group}-swing{row['swing']:05d}.png"
                made = draw(out / name, row, group, s, quotes, opens, closes)
                drawn.append(dict(made, direction=direction, group=group, swing=row["swing"], steps=row["steps"],
                                  steps_into_the_origin=row["steps_into_the_origin"]))
    receipt = dict(
        what="price's own swings of the trade day, with no fixed size, each its own line; and one picture a swing for a first look",
        trade_day=day, source=SOURCE, place=PLACE, why_there=WHY_PLACE, provisional_and_gross=True,
        trades_read=int(len(s["price"])), table=dict(file=table.name, lines=len(rows), sha256=_sha256(table)),
        columns=[dict(name=name, what=what, known=KNOWN[name]) for name, what in COLUMNS], counts=counts, pictures=drawn,
        a_line_is_not_a_turn="a low price came back to without breaking it has a line for each time (touch 1, 2, ...): "
                             "a count of turns takes the lines whose touch is 1",
        earlier_pictures_of_this_trade_day_replaced=len(earlier),
        seconds=round(time.time() - began, 1))
    (out / f"PRICE-SWINGS-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("day")
    parser.add_argument("--rows", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--pictures", type=int, default=6, help="pictures a group for the first look; 0 for the list alone")
    args = parser.parse_args()
    receipt = run(args.day, args.rows, args.out, args.pictures)
    print(json.dumps(dict(counts=receipt["counts"], lines=receipt["table"]["lines"], pictures=len(receipt["pictures"]),
                          seconds=receipt["seconds"]), indent=1))


if __name__ == "__main__":
    main()
