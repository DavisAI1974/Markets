"""THE TICK READS SHARED BY THE TWO NEW RESEARCH PROGRAMS OF RUN 470 (P11 the fires with no historic trade open, P12 the exhaustion line as a hold piece and an exit piece).

For one trade day, from stored files only: the rules-say table's ticks (the rows gate's ticks, in tape order), the historic trades' first and last tick, the ticks with no
trade open (research_rules_pieces' own reading of "open"), the stored 60-second dipole and 20-second exhaustion line AT each tick (the `research_columns` table, as
research_combine's marks read them), and what the quote did next from each tick (the stored `after.` columns, known only afterwards: research only).

    ticks = load_day(day_folder)           # a dict, see the keys below
"""
from __future__ import annotations

import glob
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from root import checks
from tools.decider import research_rules_pieces as rp

QUOTE_WORDS = ("with", "against", "none")
FLOOR = 5
FLOOR_NOTE = ("`too few to say` stands where any trade day's cell holds fewer trades than the floor of five times the number of values in all (five times the number of values in all: two values need ten trades in all, three fifteen; one value may hold none of them; this is what the code compares): "
              "the floor is a choice of ours (reviewer 471), not a figure of Greg's, and is written here so it can be changed in one place")


def rel(value, side):
    """The line's value said relative to the trade's side: with, against or zero (no value counts as zero)."""
    if value is None or value != value or value == 0:
        return "zero"
    return "with" if (value > 0) == (side == "buy") else "against"


def _aligned(files, pos, columns):
    """The columns of stored files read by `position_on_tape`, laid on the table's own positions (None where a position is not in the files)."""
    out = {c: np.full(len(pos), np.nan) for c in columns if c != "position_on_tape"}
    for f in files:
        t = pq.read_table(f, columns=["position_on_tape"] + [c for c in columns if c != "position_on_tape"])
        p = t.column("position_on_tape").to_numpy()
        j = np.searchsorted(pos, p)
        ok = (j < len(pos)) & (pos[np.minimum(j, len(pos) - 1)] == p)
        for c in out:
            v = np.array([np.nan if x is None else x for x in t.column(c).to_pylist()], float)
            out[c][j[ok]] = v[ok]
    return out


def load_day(day_folder, rules_say=None, keep_table=False):
    """The day's ticks, trades and lines as a dict (see the keys)."""
    day_folder = Path(day_folder)
    day = day_folder.name
    table, names, trades, _stored = rp.load(day_folder, rules_say)
    pos, rec = table.column("position_on_tape").to_numpy(), table.column("received_time_ns").to_numpy()
    checks.need(bool(np.all(np.diff(pos) > 0)), "the table's positions are not in tape order")
    first = np.array([int(np.searchsorted(pos, t["onset_position_on_tape"])) for t in trades])
    last = np.array([int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
                     else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1 for t in trades])
    n = len(pos)
    covered = np.zeros(n + 1, np.int64)
    for a, b in zip(first, last):
        covered[a] += 1
        covered[b + 1] -= 1
    none_open = np.cumsum(covered[:n]) == 0
    lines = _aligned(sorted(glob.glob(str(day_folder / f"calc-research_columns-{day}-part*.parquet"))), pos, ["position_on_tape", "dipole_60s", "exhaustion_20s"])
    qcols = ["after.best_bid.next_change_direction", "after.best_ask.next_change_direction",
             "after.best_bid.next_change_ticks_between", "after.best_ask.next_change_ticks_between"]
    afs = sorted(glob.glob(str(day_folder / "afterwards" / "research-after" / f"after-ticks-{day}-part*.parquet")))
    checks.need(bool(afs), f"{day_folder}: no stored `after.` columns")
    qdir = {"best_bid": np.full(n, "", object), "best_ask": np.full(n, "", object)}
    qtk = {"best_bid": np.full(n, np.nan), "best_ask": np.full(n, np.nan)}
    for f in afs:
        t = pq.read_table(f, columns=["after.position_on_tape"] + qcols)
        p = t.column(0).to_numpy()
        j = np.searchsorted(pos, p)
        ok = (j < n) & (pos[np.minimum(j, n - 1)] == p)
        for q in ("best_bid", "best_ask"):
            d = np.array([x or "" for x in t.column(f"after.{q}.next_change_direction").to_pylist()], object)
            k = np.array([np.nan if x is None else x for x in t.column(f"after.{q}.next_change_ticks_between").to_pylist()], float)
            qdir[q][j[ok]], qtk[q][j[ok]] = d[ok], k[ok]
    tapes = pq.read_table(day_folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy()
    out = dict(day=day, n=n, pos=pos, rec=rec, trades=trades, first=first, last=last, none_open=none_open, dipole=lines["dipole_60s"],
               exhaustion=lines["exhaustion_20s"], quote_direction=qdir, quote_ticks=qtk, tape_positions=tapes)
    if keep_table:
        out["table"], out["names"] = table, names
    return out


def quote_word(d, i, side):
    """What the quote did next from tick i, relative to the side (the best bid for a buy, the best ask for a sell, as research_combine's marks): with, against or none."""
    q = "best_bid" if side == "buy" else "best_ask"
    v = d["quote_direction"][q][i]
    if v not in ("up", "down"):
        return "none"
    return "with" if (v == "up") == (side == "buy") else "against"
