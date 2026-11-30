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
LINE_COLUMNS = ["moment_received_ns", "flow", "bought", "sold"]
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


def build(rows_folder: Path, day: str, extremes: int) -> list:
    s, trades, line, last_tick = _stored(rows_folder, day)
    opens, closes = trade_day_bounds(parse_trade_day(day))
    at = np.array(line["moment_received_ns"], np.int64)
    flow = [None if v is None or v != v else v for v in line["flow"]]
    bought, sold = line["bought"], line["sold"]
    place = {int(p): k for k, p in enumerate(s["position"].tolist())}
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
        rows.append(dict(
            trade=t["trade"], side=t["side"], direction=DIRECTION[t["side"]], onset_received_ns=start,
            end_received_ns=t["end_received_ns"], ended=t["ended"], open_at_the_last_tick=open_,
            length_seconds=None if open_ else t["length_seconds"], place_by_length_in_direction=None, group=None,
            extremes_asked=extremes, tape_price_at_start=start_price, tape_price_at_end=end_price, price_went=went,
            arc_first_ns=int(first), arc_last_ns=int(end),
            arc_received_ns=[int(at[i]) for i in idx], arc_seconds_from_start=[(int(at[i]) - start) / NS_PER_SECOND for i in idx],
            arc_flow=values, arc_bought=[bought[i] for i in idx], arc_sold=[sold[i] for i in idx],
            arc_start_read_index=stand if stand >= 0 else None,
            arc_furthest_index=-max(far)[1] if far else None, arc_furthest_in_the_run_index=-max(far_run)[1] if far_run else None))
    _group_of(rows, extremes)
    return rows


def draw(path: Path, row: dict, title: str) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x = np.array(row["arc_seconds_from_start"], float)
    y = np.array([np.nan if v is None else v for v in row["arc_flow"]], float)
    figure, axis = plt.subplots(figsize=(7.2, 4.2))
    axis.plot(x, y, "-o", color="#1f618d", lw=1, ms=2.5)                 # every read a point, joined in order, nothing smoothed
    axis.axhline(0, color="#aab7b8", lw=LR.THIN)                         # the zero line
    axis.axvline(0, color="#1e8449", lw=LR.THIN, ls="--")                # the trade's start
    end = (row["arc_last_ns"] - row["onset_received_ns"]) / NS_PER_SECOND
    axis.axvline(end, color="#922b21", lw=LR.THIN, ls="--")              # the trade's end
    far = row["arc_furthest_index"]
    if far is not None:
        axis.scatter([x[far]], [y[far]], marker="*", s=120, color="#b7950b", zorder=LR.ON_TOP)   # furthest from zero
    axis.set_xlim(float(x.min()) if len(x) else 0, end)
    axis.set_ylim(*LR.scale(y))
    axis.set_xlabel("seconds from the trade's start (each read at its own nanosecond)")
    axis.set_ylabel("the line as stored (above zero: buying)")
    axis.grid(alpha=LR.FAINT)
    axis.set_title(title, fontsize=LR.BIG)
    figure.savefig(path, dpi=LR.DPI, bbox_inches="tight")
    plt.close(figure)
    raw = Path(path).read_bytes()
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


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
    out.mkdir(parents=True, exist_ok=True)
    made, files = [], []
    try:
        name = f"research-exhaustion-arcs-{day}.parquet"
        types = dict(arc_received_ns=pa.list_(pa.int64()), arc_seconds_from_start=pa.list_(pa.float64()),
                     arc_flow=pa.list_(pa.float64()), arc_bought=pa.list_(pa.int64()), arc_sold=pa.list_(pa.int64()),
                     place_by_length_in_direction=pa.int64(), group=pa.string(), end_received_ns=pa.int64(),
                     length_seconds=pa.float64(), tape_price_at_start=pa.float64(), tape_price_at_end=pa.float64(),
                     arc_start_read_index=pa.int64(), arc_furthest_index=pa.int64(), arc_furthest_in_the_run_index=pa.int64())
        table = pa.table({k: pa.array([r[k] for r in rows], types.get(k)) for k in rows[0]})
        made.append(out / name)
        pq.write_table(table, out / name, compression="zstd")
        files.append(dict(path=name, rows=len(rows), bytes=(out / name).stat().st_size, sha256=_sha256(out / name), source=SOURCE,
                          to_be_placed=PLACE, why=WHY_PLACE))
        grouped = [r for r in rows if r["group"]]
        names = {}
        for r in sorted(grouped, key=lambda r: (GROUPS.index(r["group"]), r["place_by_length_in_direction"])):
            pic = "exhaustion-shape-%s-%s-%0*d-trade%05d.png" % (day, r["group"], PLACE_DIGITS, r["place_by_length_in_direction"], r["trade"])
            title = "%s. Trade %d, group %s, %.3f seconds long, side %s." % (
                parse_trade_day(day).strftime(WEEKDAY_TITLE), r["trade"], r["group"], r["length_seconds"], r["side"])
            made.append(out / pic)
            got = draw(out / pic, r, title)
            files.append(dict(path=pic, rows=None, source=SOURCE, to_be_placed=PLACE, why=WHY_PLACE, **got))
            names[pic] = r["trade"]
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    by_group = {}
    for g in GROUPS:
        mine = [r for r in rows if r["group"] == g]
        by_group[g] = dict(trades=len(mine), shortest_seconds=min(r["length_seconds"] for r in mine),
                           longest_seconds=max(r["length_seconds"] for r in mine), pictures=len(mine))
    receipt = dict(
        what="the exhaustion line's own arc over the run of each historic trade, in four groups by the extremes; counts only; "
             "no winner or loser, no money or price result of the program is read or written",
        trade_day=day, trades=len(rows), trades_up=sum(r["direction"] == "up" for r in rows),
        trades_down=sum(r["direction"] == "down" for r in rows), trades_open_at_the_last_tick=sum(r["open_at_the_last_tick"] for r in rows),
        trades_that_ended_at_no_tick_with_no_end_price=sum(r["tape_price_at_end"] is None and not r["open_at_the_last_tick"] for r in rows),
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
