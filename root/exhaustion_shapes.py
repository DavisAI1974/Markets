"""ROOT, ticket 48 P11: THE EXHAUSTION LINE'S SHAPE OVER THE RUN OF EACH HISTORIC TRADE, in four groups by the extremes.

Greg, 2026-11-30: "I would start with exhaustion ... I would group trades in one of 4 categories up-short (duration),
up-long, down-short and down-long. There is absolutely 4 distinct exhaustion graph shapes ... I would take the extreme of
each and look at the shape"; "Yes, the run of a historic trade. No win/lose distinction. That was mislabeled."

NOTHING IS CALCULATED ANEW. The exhaustion line (`crypto-ng-tick-line-20s-<day>`: bought minus sold over bought plus sold
over the trades of the last 20 seconds, each read at its own nanosecond), the historic trades (`crypto-ng-tick-program-
trades-<day>`: only their number, side, start, end, length and how they ended are read) and the tape trades (their price)
are stored. The frame of a trade is the one `root.trade_renders` takes: from the start of the trade two before, widened to
the whole of every hump of either line it touches; the arc of a trade is the stored reads of the line from that frame's
start to the trade's end (to the last read of the trade day for a trade still open). No winner, no loser, no money result
and no price result of the program is read or written.

P11a  `research-exhaustion-arcs-<day>.parquet`: one row for EVERY trade of the trade day, with its own arc as lists.
P11b  the four groups by the extremes: no line between short and long; for each direction the `--extremes N` shortest and
      N longest trades by length (ties at the edge are all taken and counted).
P11c  one picture for each trade of the four groups, one graph in it, the trade's own arc against the time from its start.

A trade's length is known only at its end: every file is placed by the main session in `afterwards/exhaustion-shapes/` of
the trade day's daily files (the receipt says so). Nothing is averaged or smoothed; no trade's arc is combined with another.

    python3 -m root.exhaustion_shapes <day> --rows <the daily files> --out <a folder outside them> [--extremes 25]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from root import checks
from root import leg_renders as LR
from root import trade_renders as TR
from root.calendar import NS_PER_SECOND, parse_trade_day, trade_day_bounds

LINE_FILE = "crypto-ng-tick-line-20s"
DIRECTION = dict(buy="up", sell="down")
GROUPS = ("up-short", "up-long", "down-short", "down-long")
PLACE_DIGITS = 4
PLACE = "afterwards/exhaustion-shapes/"
WHY_PLACE = "a trade's length is known only at its end, so this is known only afterwards"
SOURCE = "root.exhaustion_shapes over the stored crypto-ng-tick tables of the trade day"
LINE_COLUMNS = ["moment_received_ns", "flow", "bought", "sold", "nothing_traded"]
HUMP_COLUMNS = ["hump", "side", "began_received_ns", "ended_received_ns"]
HUMP_COLOURS = dict(buy="#1f618d", sell="#b03a2e")                 # drawing only: a faint band for each hump, by its side
WEEKDAY_TITLE = "Trade day %a %b %d, %Y"


def _stored(rows_folder: Path, day: str):
    s = LR.stored(rows_folder, day)
    trades = TR.trades_as_stored(rows_folder, day)
    line = LR.table(rows_folder / "crypto-ng-tick" / f"{LINE_FILE}-{day}.parquet", LINE_COLUMNS)
    checks.need(line["moment_received_ns"] == s["exhaustion_at"].tolist(), "the stored exhaustion line differs between two readings")
    last_tick = int(max(s["time"][-1], s["exhaustion_at"][-1]))
    return s, trades, line, last_tick


def frame_starts(rows_folder, day: str) -> list:
    """Where the frame of each trade starts, as `root.trade_renders` takes it (two trades back, whole humps)."""
    rows_folder = Path(rows_folder)
    s, trades, _line, last_tick = _stored(rows_folder, day)
    opens, closes = trade_day_bounds(parse_trade_day(day))
    return [TR.edges(trades, k, s, last_tick, opens, closes)[0] for k in range(len(trades))]


def hump_frame(humps: list, onset: int, end: int, last_tick: int) -> dict:
    """THE FRAME SET BY THE LINE'S OWN HUMPS (a hump: a stretch the line stays on one side of zero). It starts at the beginning
    of the hump BEFORE the hump under way at the trade's start, and ends at the trade's end or at the end of the hump under way
    at the trade's end, whichever is later. No number of seconds is written. Where there is no hump before, it starts at the
    first hump there is (and never later than the trade's own start)."""
    began = [h["began_received_ns"] for h in humps]
    ended = [h["ended_received_ns"] for h in humps]

    def under(t):
        i = int(np.searchsorted(began, t, "right")) - 1       # the last hump begun at or before t
        return i if i >= 0 and (ended[i] is None or t < ended[i]) else None
    at_start, at_end = under(onset), under(end)
    if at_start is None:                                        # the line stood at zero or empty: the hump before is the last one over
        over = [k for k in range(len(humps)) if ended[k] is not None and ended[k] <= onset]
        before = over[-1] if over else None
    else:
        before = at_start - 1 if at_start > 0 else None
    no_hump_before = before is None
    first_hump = before if before is not None else at_start
    first = onset if first_hump is None else min(began[first_hump], onset)
    last = end if at_end is None else max(end, last_tick if ended[at_end] is None else ended[at_end])
    inside = [humps[k]["hump"] for k in range(len(humps)) if began[k] <= last and (ended[k] is None or ended[k] > first)]
    num = lambda k: None if k is None else humps[k]["hump"]
    return dict(first=int(first), last=int(last), humps=inside, no_hump_before=no_hump_before, hump_before=num(before),
                hump_at_start=num(at_start), hump_at_end=num(at_end))


def _group_of(rows: list, extremes: int) -> None:
    """Each direction's N shortest and N longest ended trades by length; ties at the edge all taken."""
    for direction in ("up", "down"):
        mine = sorted((r for r in rows if r["direction"] == direction and r["length_seconds"] is not None),
                      key=lambda r: (r["length_seconds"], r["trade"]))
        checks.need(len(mine) >= 2 * extremes, f"{direction}: {len(mine)} trades with a length are fewer than twice the extremes ({extremes})")
        for place, r in enumerate(mine, 1):
            r["place_by_length_in_direction"] = place
        low, high = mine[extremes - 1]["length_seconds"], mine[-extremes]["length_seconds"]
        checks.need(low < high, f"{direction}: the shortest and the longest groups are not apart")
        for r in mine:
            if r["length_seconds"] <= low:
                r["group"] = direction + "-short"
            elif r["length_seconds"] >= high:
                r["group"] = direction + "-long"


KINDS = {"the next turn was filled: that fill ended this trade and started the next": "lead-in",
         "the next turn was not filled; a trade on the other side came within the 30-second wait": "other-side",
         "the next turn was not filled and the wait ran out: 30 seconds after the turn, at no tick": "wait-out"}
KIND_ORDER = ("lead-in", "other-side", "wait-out")
GROUPS12 = tuple(f"{k}-{d}-{e}" for k in KIND_ORDER for d in ("up", "down") for e in ("short", "long"))
THE_30_SECONDS = ("the 30 seconds of the wait is a setting of the stored program, carried from the crypto work: the other-side and "
                  "wait-out kinds and every wait-out length rest on it")


def _group_by_ending(rows: list, extremes: int) -> list:
    """The twelve groups: inside each kind of ending and each direction, the N shortest and the N longest by length (ties at the edge
    all taken). Where a kind and direction hold fewer than 2N trades, half go to each (returned, so the receipt says so)."""
    halves = []
    for r in rows:
        checks.need(r["ended"] in KINDS, f"trade {r['trade']}: an unknown way of ending: {r['ended']}")
        r["kind_of_ending"] = KINDS[r["ended"]]
    for kind in KIND_ORDER:
        for direction in ("up", "down"):
            mine = sorted((r for r in rows if r["kind_of_ending"] == kind and r["direction"] == direction and r["length_seconds"] is not None),
                          key=lambda r: (r["length_seconds"], r["trade"]))
            for place, r in enumerate(mine, 1):
                r["place_by_length_in_kind_direction"] = place
            if len(mine) >= 2 * extremes:
                low, high = mine[extremes - 1]["length_seconds"], mine[-extremes]["length_seconds"]
                for r in mine:
                    if r["length_seconds"] <= low:
                        r["group_by_ending"] = f"{kind}-{direction}-short"
                    elif r["length_seconds"] >= high:
                        r["group_by_ending"] = f"{kind}-{direction}-long"
            else:
                halves.append(dict(kind=kind, direction=direction, trades=len(mine), short=len(mine) // 2, long=len(mine) - len(mine) // 2))
                for i, r in enumerate(mine):
                    r["group_by_ending"] = f"{kind}-{direction}-" + ("short" if i < len(mine) // 2 else "long")
    return halves


def build(rows_folder: Path, day: str, extremes: int) -> list:
    s, trades, line, last_tick = _stored(rows_folder, day)
    opens, closes = trade_day_bounds(parse_trade_day(day))
    at = np.array(line["moment_received_ns"], np.int64)
    flow = [None if v is None or v != v else v for v in line["flow"]]
    bought, sold = line["bought"], line["sold"]
    place = {int(p): k for k, p in enumerate(s["position"].tolist())}
    humps = LR.table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-humps-{day}.parquet", HUMP_COLUMNS)
    humps = [dict(zip(HUMP_COLUMNS, v)) for v in zip(*(humps[c] for c in HUMP_COLUMNS))]
    nothing = line["nothing_traded"]
    rows = []
    for k, t in enumerate(trades):
        start = t["onset_received_ns"]
        open_ = t["end_received_ns"] is None
        end = last_tick if open_ else t["end_received_ns"]
        first = TR.edges(trades, k, s, last_tick, opens, closes)[0]
        a = int(np.searchsorted(at, first, "left"))
        b = int(np.searchsorted(at, end, "right"))
        idx = range(a, b)
        stand = int(np.searchsorted(at[a:b], start, "right")) - 1       # the read standing at the start, within the arc
        values = [flow[i] for i in idx]
        far = [(abs(v), -j) for j, v in enumerate(values) if v is not None]
        far_run = [(abs(v), -j) for j, v in enumerate(values) if v is not None and j >= max(stand, 0)]
        start_price = float(s["price"][place[t["onset_position_on_tape"]]]) if t["onset_position_on_tape"] in place else None
        end_price = None
        if not open_ and t["end_position_on_tape"] is not None and t["end_position_on_tape"] in place:
            end_price = float(s["price"][place[t["end_position_on_tape"]]])
        went = ("no end price: it ended at no tick, or is still open" if end_price is None or start_price is None else
                "up" if end_price > start_price else "down" if end_price < start_price else "the same")
        hf = hump_frame(humps, start, end, last_tick)
        ha, hb = int(np.searchsorted(at, hf["first"], "left")), int(np.searchsorted(at, hf["last"], "right"))
        hidx = range(ha, hb)
        hvalues = [flow[i] for i in hidx]
        hfar = [(abs(v), -j) for j, v in enumerate(hvalues) if v is not None]
        hstand = int(np.searchsorted(at[ha:hb], start, "right")) - 1
        hend = int(np.searchsorted(at[ha:hb], end, "right")) - 1
        rows.append(dict(
            trade=t["trade"], side=t["side"], direction=DIRECTION[t["side"]], onset_received_ns=start,
            end_received_ns=t["end_received_ns"], ended=t["ended"], open_at_the_last_tick=open_,
            length_seconds=None if open_ else t["length_seconds"], place_by_length_in_direction=None, group=None,
            extremes_asked=extremes, tape_price_at_start=start_price, tape_price_at_end=end_price, price_went=went,
            arc_first_ns=int(first), arc_last_ns=int(end),
            arc_received_ns=[int(at[i]) for i in idx], arc_seconds_from_start=[(int(at[i]) - start) / NS_PER_SECOND for i in idx],
            arc_flow=values, arc_bought=[bought[i] for i in idx], arc_sold=[sold[i] for i in idx],
            arc_start_read_index=stand if stand >= 0 else None,
            arc_furthest_index=-max(far)[1] if far else None, arc_furthest_in_the_run_index=-max(far_run)[1] if far_run else None,
            hump_frame_first_ns=hf["first"], hump_frame_last_ns=hf["last"],
            hump_frame_received_ns=[int(at[i]) for i in hidx], hump_frame_seconds_from_start=[(int(at[i]) - start) / NS_PER_SECOND for i in hidx],
            hump_frame_flow=hvalues, hump_frame_bought=[bought[i] for i in hidx], hump_frame_sold=[sold[i] for i in hidx],
            hump_frame_nothing_traded=[nothing[i] for i in hidx],
            hump_frame_start_read_index=hstand if hstand >= 0 else None, hump_frame_end_read_index=hend if hend >= 0 else None,
            hump_frame_furthest_index=-max(hfar)[1] if hfar else None, hump_frame_humps=hf["humps"],
            hump_frame_hump_before=hf["hump_before"], hump_frame_hump_at_start=hf["hump_at_start"],
            hump_frame_hump_at_end=hf["hump_at_end"], hump_frame_no_hump_before=hf["no_hump_before"]))
    _group_of(rows, extremes)
    for r in rows:
        r.setdefault("group_by_ending", None)
        r.setdefault("place_by_length_in_kind_direction", None)
    build.halves = _group_by_ending(rows, extremes)
    return rows


CURVE_SAMPLES = 40                                      # drawing only: points drawn along the curve between two reads
CURVE_NOTE = "the curve between reads is drawn for the eye; the reads themselves are in the table"


def _slopes(h: list, delta: list) -> list:
    """The slope at each knot of a chain of segments that keeps the curve shape-preserving (Fritsch and Carlson: the monotone
    cubic `scipy.interpolate.PchipInterpolator` makes; written out because scipy is not on the machine)."""
    n = len(delta)
    if n == 1:
        return [delta[0], delta[0]]
    d = [0.0] * (n + 1)
    for i in range(1, n):
        if delta[i - 1] * delta[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            d[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])
    for end, (h0, h1, d0, d1) in ((0, (h[0], h[1], delta[0], delta[1])), (n, (h[-1], h[-2], delta[-1], delta[-2]))):
        m = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if m * d0 <= 0:
            m = 0.0
        elif d0 * d1 <= 0 and abs(m) > 3 * abs(d0):
            m = 3 * d0
        d[end] = m
    return d


def curve_pieces(ns: list, values: list, origin_ns: int, samples: int = CURVE_SAMPLES) -> tuple:
    """ONE UNBROKEN CURVED LINE through the reads of a trade's frame, in pieces. The curve passes through every read at its own
    moment and value; between two reads it is a shape-preserving cubic, so it never goes above the higher or below the lower of
    the two. Reads that share one moment are passed through in stored order as one upright stroke; the curve runs from the last
    read of a moment to the first read of the next. A read with no value breaks the line (no curve across a stretch with no value);
    each such stretch is returned as a gap (from, to) in seconds from `origin_ns`. Each piece: xs, ys, and its segments
    (start index, end index, value at the start, value at the end) for the checks."""
    x = [(n - origin_ns) / NS_PER_SECOND for n in ns]
    chains, gaps, chain, hole = [], [], [], None
    for k, v in enumerate(values):
        if v is None or v != v:
            if hole is None:
                hole = [x[k], x[k]]
            hole[1] = x[k]
            if chain:
                chains.append(chain)
                chain = []
            continue
        if hole is not None:
            gaps.append((hole[0], max(hole[1], x[k])))
            hole = None
        if chain and chain[-1]["x"] == x[k]:
            chain[-1]["ys"].append(float(v))
        else:
            chain.append(dict(x=x[k], ys=[float(v)]))
    if chain:
        chains.append(chain)
    if hole is not None:
        gaps.append((hole[0], hole[1]))
    pieces = []
    for groups in chains:
        h = [groups[j + 1]["x"] - groups[j]["x"] for j in range(len(groups) - 1)]
        delta = [(groups[j + 1]["ys"][0] - groups[j]["ys"][-1]) / h[j] for j in range(len(h))]
        slope = _slopes(h, delta) if h else []
        xs, ys, segments = [], [], []
        for j, g in enumerate(groups):
            for y in g["ys"]:
                xs.append(g["x"])
                ys.append(y)
            if j < len(h):
                t = np.linspace(0, 1, samples + 1)[1:-1]
                y0, y1, m0, m1 = g["ys"][-1], groups[j + 1]["ys"][0], slope[j], slope[j + 1]
                curve = ((2 * t ** 3 - 3 * t ** 2 + 1) * y0 + (t ** 3 - 2 * t ** 2 + t) * h[j] * m0
                         + (-2 * t ** 3 + 3 * t ** 2) * y1 + (t ** 3 - t ** 2) * h[j] * m1)
                a = len(xs) - 1
                xs.extend((g["x"] + t * h[j]).tolist())
                ys.extend(curve.tolist())
                segments.append((a, len(xs), y0, y1))
        # the next group's first read closes the segment: it is appended by the loop, at index len(xs) of the segment's end
        pieces.append(dict(xs=np.array(xs), ys=np.array(ys), segments=segments))
    return pieces, gaps


def draw(path: Path, row: dict, title: str, humps: list) -> dict:
    """One trade, one graph: its hump frame's reads as points joined in order, a zero line, a faint band for each hump, a mark at the
    trade's start, one at its end (always inside the frame) and a star at the read furthest from zero inside the frame."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    onset = row["onset_received_ns"]
    sec = lambda ns: (ns - onset) / NS_PER_SECOND
    x = np.array(row["hump_frame_seconds_from_start"], float)
    y = np.array([np.nan if v is None else v for v in row["hump_frame_flow"]], float)
    left, right = sec(row["hump_frame_first_ns"]), sec(row["hump_frame_last_ns"])
    end_ns = row["end_received_ns"] if row["end_received_ns"] is not None else row["arc_last_ns"]
    figure, axis = plt.subplots(figsize=(7.2, 4.2))
    for h in humps:                                                      # a faint band for each hump: its beginning and its end
        a = h["began_received_ns"]
        b = h["ended_received_ns"] if h["ended_received_ns"] is not None else row["hump_frame_last_ns"]
        if h["hump"] in row["hump_frame_humps"]:
            axis.axvspan(max(sec(a), left), min(sec(b), right), color=HUMP_COLOURS[h["side"]], alpha=0.10, lw=0)
    pieces, gaps = curve_pieces(row["hump_frame_received_ns"], row["hump_frame_flow"], onset)
    axis.axhline(0, color="#aab7b8", lw=LR.THIN)                         # the zero line
    for g0, g1 in gaps:                                                  # a stretch with no value: a faint mark on the zero line
        axis.plot([g0, g1], [0, 0], color="#7f8c8d", lw=5, alpha=0.35, solid_capstyle="butt")
    for piece in pieces:                                                 # one unbroken curved line through the reads, no dots
        if len(piece["xs"]) == 1:                                        # a read with no neighbour to join: only a small mark
            axis.plot(piece["xs"], piece["ys"], "o", color="#17202a", ms=2.5)
        else:
            axis.plot(piece["xs"], piece["ys"], "-", color="#17202a", lw=1.2)
    axis.axvline(0, color="#1e8449", lw=LR.THIN, ls="--")                # the trade's start
    end = sec(end_ns)
    axis.axvline(end, color="#922b21", lw=LR.THIN, ls="--")              # the trade's end
    far = row["hump_frame_furthest_index"]
    star = None
    if far is not None:
        star = float(x[far])
        axis.scatter([star], [y[far]], marker="*", s=120, color="#b7950b", zorder=LR.ON_TOP)   # furthest from zero in the frame
    axis.set_xlim(left, right)
    axis.set_ylim(*LR.scale(y))
    axis.set_xlabel("seconds from the trade's start (each read at its own nanosecond)")
    axis.set_ylabel("the line as stored (above zero: buying)")
    axis.grid(alpha=LR.FAINT)
    axis.set_title(title, fontsize=LR.BIG)
    axis.text(0.5, -0.2, CURVE_NOTE, transform=axis.transAxes, ha="center", fontsize=7)
    limits = tuple(float(v) for v in axis.get_xlim())
    figure.savefig(path, dpi=LR.DPI, bbox_inches="tight")
    plt.close(figure)
    raw = Path(path).read_bytes()
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), frame_first_ns=row["hump_frame_first_ns"],
                frame_last_ns=row["hump_frame_last_ns"], x_limits_seconds=list(limits), end_mark_seconds=end, star_seconds=star)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(day, rows_folder, out, extremes: int = 25) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    started = time.monotonic()
    day = str(day).replace("-", "")
    rows_folder, out = Path(rows_folder).resolve(), Path(out).resolve()
    checks.need(out != rows_folder and rows_folder not in out.parents,
                f"--out {out} is inside --rows {rows_folder}: nothing is written")
    checks.need(extremes >= 1, "--extremes is a count of one or more")
    rows = build(rows_folder, day, extremes)
    humps = LR.table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-humps-{day}.parquet", HUMP_COLUMNS)
    humps = [dict(zip(HUMP_COLUMNS, v)) for v in zip(*(humps[c] for c in HUMP_COLUMNS))]
    out.mkdir(parents=True, exist_ok=True)
    made, files = [], []
    try:
        name = f"research-exhaustion-arcs-{day}.parquet"
        types = dict(arc_received_ns=pa.list_(pa.int64()), arc_seconds_from_start=pa.list_(pa.float64()),
                     arc_flow=pa.list_(pa.float64()), arc_bought=pa.list_(pa.int64()), arc_sold=pa.list_(pa.int64()),
                     place_by_length_in_direction=pa.int64(), group=pa.string(), group_by_ending=pa.string(),
                     place_by_length_in_kind_direction=pa.int64(), end_received_ns=pa.int64(),
                     length_seconds=pa.float64(), tape_price_at_start=pa.float64(), tape_price_at_end=pa.float64(),
                     arc_start_read_index=pa.int64(), arc_furthest_index=pa.int64(), arc_furthest_in_the_run_index=pa.int64(),
                     hump_frame_received_ns=pa.list_(pa.int64()), hump_frame_seconds_from_start=pa.list_(pa.float64()),
                     hump_frame_flow=pa.list_(pa.float64()), hump_frame_bought=pa.list_(pa.int64()), hump_frame_sold=pa.list_(pa.int64()),
                     hump_frame_nothing_traded=pa.list_(pa.bool_()), hump_frame_humps=pa.list_(pa.int64()),
                     hump_frame_start_read_index=pa.int64(), hump_frame_end_read_index=pa.int64(), hump_frame_furthest_index=pa.int64(),
                     hump_frame_hump_before=pa.int64(), hump_frame_hump_at_start=pa.int64(), hump_frame_hump_at_end=pa.int64())
        table = pa.table({k: pa.array([r[k] for r in rows], types.get(k)) for k in rows[0]})
        made.append(out / name)
        pq.write_table(table, out / name, compression="zstd")
        files.append(dict(path=name, rows=len(rows), bytes=(out / name).stat().st_size, sha256=_sha256(out / name), source=SOURCE,
                          to_be_placed=PLACE, why=WHY_PLACE))
        grouped = [r for r in rows if r["group_by_ending"]]
        names = {}
        for r in sorted(grouped, key=lambda r: (GROUPS12.index(r["group_by_ending"]), r["place_by_length_in_kind_direction"])):
            pic = "exhaustion-shape-%s-%s-%0*d-trade%05d.png" % (day, r["group_by_ending"], PLACE_DIGITS,
                                                                  r["place_by_length_in_kind_direction"], r["trade"])
            title = "%s. Trade %d, group %s, %.3f seconds long, side %s." % (
                parse_trade_day(day).strftime(WEEKDAY_TITLE), r["trade"], r["group_by_ending"], r["length_seconds"], r["side"])
            made.append(out / pic)
            got = draw(out / pic, r, title, humps)
            files.append(dict(path=pic, rows=None, source=SOURCE, to_be_placed=PLACE, why=WHY_PLACE, **got))
            names[pic] = r["trade"]
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    by_group = {}
    for g in GROUPS12:
        mine = [r for r in rows if r["group_by_ending"] == g]
        by_group[g] = dict(trades=len(mine), shortest_seconds=min((r["length_seconds"] for r in mine), default=None),
                           longest_seconds=max((r["length_seconds"] for r in mine), default=None), pictures=len(mine))
    by_kind = {k: sum(r["kind_of_ending"] == k for r in rows) for k in KIND_ORDER}
    receipt = dict(
        what="the exhaustion line's own arc over the run of each historic trade, in four groups by the extremes; counts only; "
             "no winner or loser, no money or price result of the program is read or written",
        trade_day=day, trades=len(rows), trades_up=sum(r["direction"] == "up" for r in rows),
        trades_down=sum(r["direction"] == "down" for r in rows), trades_open_at_the_last_tick=sum(r["open_at_the_last_tick"] for r in rows),
        trades_that_ended_at_no_tick_with_no_end_price=sum(r["tape_price_at_end"] is None and not r["open_at_the_last_tick"] for r in rows),
        trades_with_no_hump_before=sum(r["hump_frame_no_hump_before"] for r in rows),
        trades_with_no_hump_before_numbers=[r["trade"] for r in rows if r["hump_frame_no_hump_before"]],
        frame="the hump frame: from the beginning of the hump before the hump under way at the trade's start, to the trade's end or the end of "
              "the hump under way at its end, whichever is later (crypto-ng-tick-humps); no number of seconds is written; the old frame "
              "(arc_*) is kept beside it",
        trades_by_kind_of_ending=by_kind, groups_made_by_halves=build.halves, the_30_seconds=THE_30_SECONDS,
        groups_by_ending_are="inside each kind of ending and each direction the N shortest and N longest by length; where fewer than 2N, half go to each",
        old_groups="the four groups of the first version (column `group`) stay in the table; its pictures are replaced by these",
        extremes_asked=extremes, extremes_is="a count of trades for each direction at each end, Greg's to change; ties at the edge are all taken",
        groups=by_group, pictures_asked=len(grouped), pictures_drawn=len(names),
        marks_in_a_picture="a dashed line at the trade's start (green), one at its end (red), a star where the line stood furthest from zero within the arc, a zero line",
        arc="the stored reads of the exhaustion line from the frame's start (root.trade_renders.edges) to the trade's end, or to the last read of the trade day for a trade still open",
        files=files, seconds=round(time.monotonic() - started, 1))
    (out / f"research-exhaustion-shapes-RECEIPT-{day}.json").write_text(json.dumps(receipt, indent=1, default=str))
    return receipt


def main():
    ap = argparse.ArgumentParser(description="The exhaustion line's own arc over each historic trade, in four groups by the extremes")
    ap.add_argument("trade_day")
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--extremes", type=int, default=25)
    a = ap.parse_args()
    r = run(a.trade_day, a.rows, a.out, a.extremes)
    print(json.dumps({k: r[k] for k in ("trade_day", "trades", "trades_up", "trades_down", "extremes_asked", "groups",
                                         "pictures_asked", "pictures_drawn", "seconds")}, indent=1))


if __name__ == "__main__":
    main()
