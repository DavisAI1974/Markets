"""COMBINING FINDINGS INTO ONE: what explains the times a finding does not hold (ticket 48, P13).

Greg, 2026-11-30: "We are coming up with these singular strategies that work most of the time but not others. We need to start
combining strategies together ... if we combine the exhaustion finding with one of the dipole findings that helps explain why it
works sometimes and not others is the key."

P13a  THE PIECES AT A TRADE'S START: one row for every historic trade, with, at its start tick, every reading
      tools/decider/research_sheet.py lays (each column's word or side, each which-is-larger, each change since the tick before),
      and for every reading that has a side the same reading said RELATIVE TO THE TRADE (`other`, `own`, `none`): named
      `<reading> | relative to the trade`. Sided readings: a sign reading (a number that was below zero somewhere), a which-is-larger
      (its first side is always the buying one: bid, buy, bought), and the change of a sided number (rose is buyward). Above zero,
      a first larger or a rise is `own` for a buy and `other` for a sell. The readings are made on the trades' start ticks only
      (each with the tick before it, for its change), and a reading's disposition (laid, or not laid with its reason) is of those.
P13b  A BASE FINDING AND THE TIMES IT DOES NOT HOLD (`--base`, default the exhaustion line relative to the trade): for each direction
      the counts shortest | middle | longest third (by place by length in the direction) for each value of the base; the EXCEPTIONS:
      where the base says `other` yet the trade is in the shortest third, and where it says `own` yet it is in the longest third. For
      a base that is not a single other/own reading (a pair, or another reading) the lean of each value is the side with more trades
      (shortest or longest) on this trade day, and an exception is a trade in the third that opposes its value's lean.
P13c  THE SECOND PIECE: every other reading with the base: counts of each joint value (written whole). The readings are put in order
      by how many of the exceptions they move to the side that agrees with their length: an exception is moved when the OTHER trades
      that share its joint value (leaving the exception itself out, so a value that only it holds moves nothing) lean to its third.
      The first twenty are listed; the dipole's place is said. THIS ORDER IS A FINDING OF THIS TRADE DAY ONLY.
P13d  `--lay-order <another trade day's output folder>`: the first twenty second pieces found there counted on this trade day, each
      beside its counts where it was found, with the plain word whether the lean is the same way. Nothing is added across trade days.
P13e  `--base "<reading> & <reading>"`: the base is the pair, and P13b to P13d run on it. `exhaustion` and `dipole` stand for the two
      lines relative to the trade.

The trade's length is known only at its end: the outputs are for `afterwards/combine/`. PROVISIONAL AND GROSS; counts only; nothing
averaged, ranked into a score or pooled across trade days.

    python3 -m tools.decider.research_combine <day> --rows <daily files> --arcs <exhaustion-shapes folder of the day> --out <folder> \\
        [--base "<reading>[ & <reading>]"] [--lay-order <folder> ...]
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import resource
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from root import checks, tape
from root.calendar import parse_trade_day
from tools.decider import research_read as rr
from tools.decider import research_rules32 as r32
from tools.decider import research_sheet as rs

EXHAUSTION = "calc-research_columns.exhaustion_20s"
DIPOLE = "calc-research_columns.dipole_60s"
REL = " | relative to the trade"
ALIASES = {"exhaustion": EXHAUSTION + REL, "dipole": DIPOLE + REL}
TRADE_FIELDS = ["trade", "side", "direction", "kind_of_ending", "length_seconds", "place_by_length_in_direction", "third",
                "onset_position_on_tape", "length_tape_trades", "place_by_length_tape_trades_in_direction", "third_by_tape_trades",
                "length_ticks", "place_by_length_ticks_in_direction", "third_by_ticks"]
FIGURE = " (figure)"                                         # the number a grouped reading is made from: kept beside it, never a piece
TAPE_SPEED = "trades in the last 20 seconds at the start read"
MEASURES = (("ticks", "third_by_ticks"), ("trades", "third_by_tape_trades"), ("seconds", "third"))   # the three lengths, ticks first
EARLY_WORDS, SECONDS_WORDS, SPEED_WORDS = ("calm", "middle", "moving"), ("quick", "middle", "slow"), ("few", "middle", "many")
WHY_TAPE_SPEED = ("a trade's length in seconds may be long simply because the tape is slow, and on a slow tape the line also jumps further: "
                  "the trades in the last 20 seconds at the start read and the seconds the first reads took are pieces for that")
THIRDS = ("shortest", "middle", "longest")
LEAN_RULE = {"other": "longest", "own": "shortest"}          # Greg's finding: the line against the trade goes with a trade that lasts
CHANGE = "change since the tick before: "
LARGER = "which is larger: "
LISTED = 20
SOURCE = "tools.decider.research_combine over the daily files and the exhaustion-shapes table of the trade day"
PLACE = "afterwards/combine/"
WHY = "a trade's length is known only at its end, so this is known only afterwards"
ORDER_ONLY = "this trade day only: the order is a finding of this trade day, to be laid on another trade day (--lay-order), not carried"


def early_name(k: int) -> str:
    return f"the line's movement over the first {k} reads after the start"


def seconds_name(k: int) -> str:
    return f"seconds the first {k} reads took"


def third_of(place: int, n: int) -> str:
    """Three groups by place by length in the direction (1 = the shortest): n // 3 shortest, n // 3 longest, the rest the middle."""
    k = n // 3                                          # the shortest and the longest hold n // 3 each, the middle the rest
    return THIRDS[0] if place <= k else THIRDS[2] if place > n - k else THIRDS[1]


def _side_words(side: str, rising_word: str, falling_word: str, words: list) -> list:
    """`own` where the reading points to the trade's side, `other` where it points away, `none` otherwise."""
    own = rising_word if side == "buy" else falling_word
    other = falling_word if side == "buy" else rising_word
    return [("own" if w == own else "other" if w == other else "none") for w in words]


def sources(name: str) -> set:
    """The columns a reading is made from (to leave the base's own columns out of the second pieces)."""
    name = name.replace(REL, "")
    if name.startswith(LARGER):
        return set(name[len(LARGER):].split(" against "))
    return {name[len(CHANGE):] if name.startswith(CHANGE) else name}


def _trades(rows_folder: Path, day: str, arcs_folder: Path) -> list:
    arcs = pq.read_table(Path(arcs_folder) / f"research-exhaustion-arcs-{day}.parquet",
                         columns=["trade", "side", "direction", "kind_of_ending", "length_seconds",
                                  "place_by_length_in_direction", "onset_received_ns"]).to_pylist()
    prog = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                         columns=["trade", "onset_position_on_tape"]).to_pylist()
    prog = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                         columns=["trade", "onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist()
    tape_table = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet",
                               columns=["position_on_tape", "received_time_ns"])
    tpos, tat = tape_table.column(0).to_numpy(), tape_table.column(1).to_numpy()
    by = {r["trade"]: r for r in prog}
    rows_pos, rows_at = [], []                          # the daily file's own rows (position and received moment)
    for path in tape.stored_row_files(Path(rows_folder), parse_trade_day(day)):
        t = pq.read_table(path, columns=[tape.ROW_POSITION, "received_time_ns"])
        rows_pos.append(t.column(0).to_numpy())
        rows_at.append(t.column(1).to_numpy())
    rows_pos, rows_at = np.concatenate(rows_pos), np.concatenate(rows_at)
    n = collections.Counter(r["direction"] for r in arcs if r["place_by_length_in_direction"] is not None)
    for r in arcs:
        q = by[r["trade"]]
        r["onset_position_on_tape"] = q["onset_position_on_tape"]
        first = int(np.searchsorted(tpos, q["onset_position_on_tape"], "left"))
        if q["end_position_on_tape"] is not None:
            last = int(np.searchsorted(tpos, q["end_position_on_tape"], "right"))
        else:                                           # no end position: to the last tape trade at or before the end moment
            last = int(np.searchsorted(tat, q["end_received_ns"], "right"))
        r["length_tape_trades"] = max(last - first, 0)
        ft = int(np.searchsorted(rows_pos, q["onset_position_on_tape"], "left"))      # the rows of the daily file, both ends counted
        lt = (int(np.searchsorted(rows_pos, q["end_position_on_tape"], "right")) if q["end_position_on_tape"] is not None
              else int(np.searchsorted(rows_at, q["end_received_ns"], "right")))
        r["length_ticks"] = max(lt - ft, 0)  # the tape trades from the start to the end, both counted
        r["third"] = third_of(r["place_by_length_in_direction"], n[r["direction"]]) if r["place_by_length_in_direction"] else None
    checks.need(all(r["third"] for r in arcs), "a trade has no place by length")
    for d in ("up", "down"):
        for field, place_name, third_name in (("length_tape_trades", "place_by_length_tape_trades_in_direction", "third_by_tape_trades"),
                                              ("length_ticks", "place_by_length_ticks_in_direction", "third_by_ticks")):
            mine = sorted((r for r in arcs if r["direction"] == d), key=lambda r: (r[field], r["trade"]))
            for place, r in enumerate(mine, 1):
                r[place_name] = place
                r[third_name] = third_of(place, len(mine))
    return arcs


def value_thirds(trades: list, values: list, words: tuple) -> list:
    """Three groups by place by value inside the direction (the lowest n // 3, the highest n // 3, the rest), the words in the order
    low, middle, high; a trade with no value is `none` and holds no place. Ties go in the order of the trades' numbers."""
    out = ["none"] * len(trades)
    for d in ("up", "down"):
        mine = sorted((t for t in range(len(trades)) if trades[t]["direction"] == d and values[t] is not None),
                      key=lambda t: (values[t], trades[t]["trade"]))
        for place, t in enumerate(mine, 1):
            out[t] = words[THIRDS.index(third_of(place, len(mine)))]
    return out


def after_the_start(rows_folder: Path, day: str, trades: list, k: int) -> dict:
    """The line's own first reads after each trade's start (NOT readings at the start tick): from the last read at or before the
    start and the K reads after it: the highest minus the lowest (reads with no value left out), the seconds they took, and the trades in the
    last 20 seconds at the start read. Returns the figures (None where there is none) and their groups."""
    line = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{day}.parquet",
                         columns=["moment_received_ns", "flow", "bought", "sold"])
    at = line.column(0).to_numpy()
    flow, bought, sold = line.column(1).to_pylist(), line.column(2).to_pylist(), line.column(3).to_pylist()
    spread, took, speed = [], [], []
    for t in trades:
        a = max(int(np.searchsorted(at, t["onset_received_ns"], "right")) - 1, 0)
        b = min(a + k + 1, len(at))                      # the read standing at the start, then the K reads after it
        vals = [v for v in flow[a:b] if v is not None and v == v]
        spread.append(max(vals) - min(vals) if vals else None)
        took.append((int(at[b - 1]) - int(at[a])) / 1e9)
        speed.append(bought[a] + sold[a])
    return {early_name(k): value_thirds(trades, spread, EARLY_WORDS), early_name(k) + FIGURE: spread,
            seconds_name(k): value_thirds(trades, took, SECONDS_WORDS), seconds_name(k) + FIGURE: took,
            TAPE_SPEED: value_thirds(trades, speed, SPEED_WORDS), TAPE_SPEED + FIGURE: speed}


def pieces_at_the_starts(rows_folder, day, arcs_folder, early_reads=10):
    """P13a. Returns (pieces: name -> list of words, one per trade; dispositions; the ticks read)."""
    trades = _trades(rows_folder, day, arcs_folder)
    res = rs.read_columns(rows_folder, day, positions=[t["onset_position_on_tape"] for t in trades])
    disp = rs.dispositions(res)
    idx = np.searchsorted(res["gp"], np.array([t["onset_position_on_tape"] for t in trades], np.int64))
    pieces = {k: [t[k] for t in trades] for k in TRADE_FIELDS}
    sided = {c.name for c in res["columns"] if c.kind == "base" and c.laid and c.read_as == "a sign" and c.ever_below}
    side = [t["side"] for t in trades]
    dispositions = [dict(reading=d["column"], table=d["table"], kind=d["kind"], disposition=d["disposition"], read_as=d["read_as"],
                         distinct_readings=d["distinct_readings"], why=d["why"], relative_to_the_trade="") for d in disp]
    where = {d["reading"]: d for d in dispositions}
    for c in res["columns"]:
        if not c.laid:
            continue
        words = np.array(c.words, object)[c.codes[idx].astype(np.int64)].tolist()
        pieces[c.name] = words
        rel = None
        if c.kind == "base" and c.name in sided:
            rel = (rr.ABOVE, rr.BELOW)
        elif c.kind == "pair":
            rel = ("the first larger", "the second larger")
        elif c.kind == "change" and c.name[len(CHANGE):] in sided:
            rel = ("rose", "fell")
        if rel is not None:
            pieces[c.name + REL] = [_side_words(s, rel[0], rel[1], [w])[0] for s, w in zip(side, words)]
            where[c.name]["relative_to_the_trade"] = "said as other, own or none; own: %s for a buy, %s for a sell" % rel
            dispositions.append(dict(reading=c.name + REL, table=c.table, kind="relative", disposition="laid", read_as="other, own or none",
                                     distinct_readings=len(set(pieces[c.name + REL])), why="", relative_to_the_trade=""))
    prev = np.where(idx > 0, res["gp"][np.maximum(idx - 1, 0)], res["gp"][idx])
    res["pairs"] = list(zip(prev.tolist(), res["gp"][idx].tolist()))
    said = r32.conditions_at(rows_folder, day, list(zip(prev.tolist(), res["gp"][idx].tolist())))
    for rid, words in said.items():                     # P13f: each CX rule's whole condition, by the platform's own function
        name = r32.RULE_READING.format(id=rid)
        pieces[name] = words
        pieces[name + REL] = [("own" if (w == "buy") == (s == "buy") and w in ("buy", "sell") else "other" if w in ("buy", "sell") else "none")
                              for w, s in zip(words, side)]
        for nm in (name, name + REL):
            dispositions.append(dict(reading=nm, table="paper_platform/rules", kind="the 32 list", disposition="laid",
                                     read_as="buy, sell, not or cannot (a field is missing)" if nm == name else "other, own or none",
                                     distinct_readings=len(set(pieces[nm])), why="the platform's rulebook.confirmation on the tick and the tick before it",
                                     relative_to_the_trade=""))
    for name, values in after_the_start(rows_folder, day, trades, early_reads).items():
        pieces[name] = values
        if name.endswith(FIGURE):
            dispositions.append(dict(reading=name, table="crypto-ng-tick-line-20s", kind="figure", disposition="kept, not a piece",
                                     read_as="the number the grouped reading beside it is made from", distinct_readings=len(set(values)),
                                     why="a figure, not a reading: its three groups are the piece", relative_to_the_trade=""))
        else:
            dispositions.append(dict(reading=name, table="crypto-ng-tick-line-20s", kind="after the start", disposition="laid",
                                     read_as="three groups by place in the direction: %s, %s, %s" % (
                                         EARLY_WORDS if name.startswith("the line") else SPEED_WORDS if name == TAPE_SPEED else SECONDS_WORDS),
                                     distinct_readings=len(set(values)),
                                     why="read over the first %d reads of the line after the start, not at the start tick" % early_reads
                                     if name != TAPE_SPEED else "the line's read at or before the start: its bought and sold", relative_to_the_trade=""))
    return pieces, dispositions, len(res["gp"]), res


def parse_base(base, names: set, early_reads=10) -> list:
    aliases = dict(ALIASES, **{"early movement": early_name(early_reads), "tape speed": TAPE_SPEED})
    parts = [aliases.get(x.strip(), x.strip()) for x in (base or "exhaustion").split(" & ")]
    checks.need(all(p in names for p in parts), "a base reading is not one of the readings laid: %s" % [p for p in parts if p not in names])
    return parts


def tag_of(parts: list) -> str:
    def one(p):
        if p.startswith("the line's movement"):
            return "early" + "".join(c for c in p if c.isdigit())
        if p.startswith("seconds the first"):
            return "secs" + "".join(c for c in p if c.isdigit())
        if p == TAPE_SPEED:
            return "tape_speed"
        return p.replace(REL, "").rsplit(".", 1)[-1].replace(" ", "_")
    return "+".join(one(p) for p in parts)


def _factor(words: list) -> tuple:
    seen = {}
    codes = np.array([seen.setdefault(w, len(seen)) for w in words], np.int64)
    return codes, list(seen)


def base_findings(pieces, parts, third_key="third"):
    """P13b: per direction the counts of each base value by third (of the length in seconds, or in tape trades), and the exceptions
    (indices into the trades)."""
    n = len(pieces["trade"])
    value = [" & ".join(pieces[p][t] for p in parts) for t in range(n)]
    direction = np.array(pieces["direction"], object)
    third = np.array([THIRDS.index(x) for x in pieces[third_key]], np.int64)
    counts, exceptions, lean = {}, {}, {}
    single_rule = len(parts) == 1 and set(value) <= {"other", "own", "none"}
    for d in ("up", "down"):
        mine = np.nonzero(direction == d)[0]
        c = collections.defaultdict(lambda: [0, 0, 0])
        for t in mine:
            c[value[t]][third[t]] += 1
        counts[d] = {k: v for k, v in sorted(c.items())}
        lean[d] = {k: (LEAN_RULE.get(k) if single_rule else ("longest" if v[2] > v[0] else "shortest" if v[0] > v[2] else None))
                   for k, v in counts[d].items()}
        exceptions[d] = [int(t) for t in mine if (lean[d][value[t]] == "longest" and third[t] == 0)
                         or (lean[d][value[t]] == "shortest" and third[t] == 2)]
    return value, third, counts, lean, exceptions, single_rule


def second_pieces(pieces, parts, value, third, exceptions, direction, list32=frozenset()):
    """P13c for one direction: every other reading with the base, the joint counts, and the readings in order."""
    n = len(pieces["trade"])
    mine = np.array([t for t in range(n) if pieces["direction"][t] == direction], np.int64)
    ex = set(exceptions[direction])
    base_sources = set().union(*[sources(p) for p in parts])
    bcodes, bwords = _factor([value[t] for t in mine])
    th = third[mine]
    is_ex = np.array([int(t) in ex for t in mine], bool)
    rows, ordered = [], []
    for k, name in enumerate(n_ for n_ in pieces if n_ not in TRADE_FIELDS and not n_.endswith(FIGURE)):
        if sources(name) & base_sources:
            continue
        codes, words = _factor([pieces[name][t] for t in mine])
        key = bcodes * len(words) + codes
        size = len(bwords) * len(words)
        cell = np.zeros((size, 3), np.int64)
        for j in range(3):
            cell[:, j] = np.bincount(key[th == j], minlength=size)
        for ck in np.nonzero(cell.sum(1))[0]:
            rows.append([direction, name, bwords[ck // len(words)], words[ck % len(words)], *[int(x) for x in cell[ck]]])
        s_other = cell[key, 0] - (th == 0)
        l_other = cell[key, 2] - (th == 2)
        moved = int((is_ex & (((th == 0) & (s_other > l_other)) | ((th == 2) & (l_other > s_other)))).sum())
        ordered.append(dict(reading=name, moved=moved, exceptions=int(is_ex.sum()), values=len(words), in_the_32_list=name in list32))
    ordered = sorted(ordered, key=lambda r: -r["moved"])                                  # a stable sort: ties stay in the readings' order
    cells = lambda name: [r[2:] for r in rows if r[1] == name]
    first_twenty = [dict(r, cells=[[b, v, s, m, l] for b, v, s, m, l in cells(r["reading"])]) for r in ordered[:LISTED]]
    place = lambda nm: next((i + 1 for i, r in enumerate(ordered) if r["reading"] == nm), None)
    block32 = [dict(r, cells=[[b, v, s, m, l] for b, v, s, m, l in cells(r["reading"])]) for r in ordered if r["in_the_32_list"]]
    other20 = [dict(r, cells=[[b, v, s, m, l] for b, v, s, m, l in cells(r["reading"])]) for r in ordered if not r["in_the_32_list"]][:LISTED]
    return rows, dict(block_32=block32, block_other_first_twenty=other20, ordered=ordered, first_twenty=first_twenty, dipole_place=place(DIPOLE + REL), dipole_raw_place=place(DIPOLE),
                      exceptions=int(is_ex.sum()), unexplained_after_the_best=int(is_ex.sum()) - (ordered[0]["moved"] if ordered else 0))


def _lean(s, l):
    return "longest" if l > s else "shortest" if s > l else None


def lay_order(pieces, parts, value, thirds, folder, tag):
    """P13d: the first twenty second pieces found on another trade day, counted on this one."""
    files = sorted(Path(folder).glob(f"research-combine-order-{tag}-*.json"))
    checks.need(len(files) == 1, f"{folder}: expected one research-combine-order-{tag}-<day>.json (the same base), found {len(files)}")
    found = json.loads(files[0].read_text())
    n = len(pieces["trade"])
    out = []
    for (measure, key), d in ((m, d) for m in MEASURES for d in ("up", "down")):
        mine = [t for t in range(n) if pieces["direction"][t] == d]
        listed = [("first twenty overall", i) for i in found["order"][d][measure]["first_twenty"]] + [
            ("the 32 list", i) for i in found["order"][d][measure].get("block_32", [])]
        for rank, (block, item) in enumerate(listed, 1):
            name = item["reading"]
            for b, v, s, m, l in item["cells"]:
                here = [0, 0, 0]
                if name in pieces:
                    for t in mine:
                        if value[t] == b and pieces[name][t] == v:
                            here[THIRDS.index(pieces[key][t])] += 1
                fl, hl = _lean(s, l), _lean(here[0], here[2])
                word = ("reading not laid on this trade day" if name not in pieces else
                        "no trades with this value on this trade day" if sum(here) == 0 else
                        "no lean on one or both days" if fl is None or hl is None else
                        "the same way" if fl == hl else "the other way")
                out.append(dict(found_on=found["trade_day"], length_measure=measure, block=block, direction=d, rank_found=rank, reading=name, base_value=b, reading_value=v,
                                found_counts=[s, m, l], here_counts=here, found_lean=fl, here_lean=hl, word=word))
    return out


def _write_pieces_table(out, day, note):
    """`pieces-<day>.csv`: each reading that explained exceptions of any base, with every base, direction and length it served and its
    counts there, so one piece can be seen serving several combinations (read from the order files of this folder)."""
    rows = []
    for f in sorted(Path(out).glob(f"research-combine-order-*-{day}.json")):
        j = json.loads(f.read_text())
        tag = f.name[len("research-combine-order-"):-len(f"-{day}.json")]
        for d, by in j["order"].items():
            for m, o in by.items():
                for blk, items in (("32 list", o.get("block_32", [])), ("other", o.get("block_other_first_twenty", []))):
                    for r in items:
                        if r["moved"] > 0:
                            rows.append([r["reading"], tag, d, m, blk, r["moved"], r["exceptions"], json.dumps(r["cells"])])
    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    p = Path(out) / f"pieces-{day}.csv"
    note(p, _csv(p, ["reading", "base", "direction", "length_measure", "block", "exceptions_moved", "exceptions", "cells_shortest_middle_longest"], rows))


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _csv(path, fields, rows, gz=False):
    raw = gzip.GzipFile(path, "wb", mtime=0) if gz else open(path, "wb")
    with raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
        w = csv.writer(text, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)
        text.flush()
    return len(rows)


def run(day, rows_folder, arcs_folder, out, base=None, lay_order_folders=(), lay_order=None, early_reads=10):
    started = time.monotonic()
    day = str(day).replace("-", "")
    rows_folder, arcs_folder, out = Path(rows_folder).resolve(), Path(arcs_folder).resolve(), Path(out).resolve()
    for folder, what in ((rows_folder, "--rows"), (arcs_folder, "--arcs")):
        checks.need(out != folder and folder not in out.parents, f"--out {out} is inside {what} {folder}: nothing is written")
    lay_folders = list(lay_order_folders) + list(lay_order or [])
    pieces, dispositions, ticks, res = pieces_at_the_starts(rows_folder, day, arcs_folder, early_reads)
    parts = parse_base(base, set(pieces), early_reads)
    tag = tag_of(parts)
    value = [" & ".join(pieces[p][t] for p in parts) for t in range(len(pieces["trade"]))]
    list32 = (r32.readings_named() | {r32.RULE_READING.format(id=i) + x for i in r32.rule_ids() if i.startswith("CX") for x in ("", REL)}) & set(pieces)
    found, second, order, counts, lean, exceptions, thirds = {}, {}, {}, {}, {}, {}, {}
    single_rule = False
    for measure, key in MEASURES:                       # every count by both lengths: in seconds, and in tape trades
        value, thirds[measure], counts[measure], lean[measure], exceptions[measure], single_rule = base_findings(pieces, parts, key)
        second[measure], order[measure] = {}, {}
        for d in ("up", "down"):
            second[measure][d], order[measure][d] = second_pieces(pieces, parts, value, thirds[measure], exceptions[measure], d, list32)
    laid = [r for f in lay_folders for r in lay_order_rows(pieces, parts, value, thirds, f, tag)]
    ex_rows = [dict({k: pieces[k][t] for k in pieces if not k.endswith(FIGURE)}, base_value=value[t], length_measure=m)
               for m, _k in MEASURES for d in ("up", "down") for t in exceptions[m][d]]
    out.mkdir(parents=True, exist_ok=True)
    written, made = [], []

    def note(path, n, **more):
        made.append(path)
        written.append(dict(path=path.name, rows=n, bytes=path.stat().st_size, sha256=_sha(path), source=SOURCE, to_be_placed=PLACE,
                            why=WHY, **more))
    try:
        p = out / f"research-combine-pieces-{day}.parquet"
        pq.write_table(pa.table({k: pa.array(v) for k, v in pieces.items()}), p, compression="zstd")
        note(p, len(pieces["trade"]))
        p = out / f"research-combine-dispositions-{day}.csv"
        note(p, _csv(p, list(dispositions[0]), [list(d.values()) for d in dispositions]))
        p = out / f"research-combine-base-{tag}-{day}.csv"
        rule = ("the stated rule (other goes with a long trade, own with a short one)" if single_rule
                else "the side with more trades on this trade day, by each length")
        cols = []
        for m, _k in MEASURES:
            cols += [f"shortest_{m}", f"middle_{m}", f"longest_{m}", f"lean_{m}"]
        note(p, _csv(p, ["direction", "base_value"] + cols + ["lean_rule"],
                     [[d, k] + [x for m, _k in MEASURES for x in (*counts[m][d][k], lean[m][d][k] or "none")] + [rule]
                      for d in ("up", "down") for k in counts["seconds"][d]]))
        p = out / f"research-combine-exceptions-{tag}-{day}.csv.gz"
        names = list(ex_rows[0]) if ex_rows else list(pieces)
        note(p, _csv(p, names, [[r.get(k, "") for k in names] for r in ex_rows], gz=True))
        p = out / f"research-combine-second-{tag}-{day}.csv.gz"
        merged = {}
        for measure, _k in MEASURES:
            for d in ("up", "down"):
                for r in second[measure][d]:
                    merged.setdefault(tuple(r[:4]), {})[measure] = r[4:]
        head = [f"{w}_{m}" for m, _k in MEASURES for w in ("shortest", "middle", "longest")]
        note(p, _csv(p, ["direction", "reading", "base_value", "reading_value"] + head,
                     [list(k) + [x for m, _k in MEASURES for x in v[m]] for k, v in merged.items()], gz=True))
        p = out / f"research-combine-order-{tag}-{day}.csv"
        rank = {}
        for m, _k in MEASURES:
            for d in ("up", "down"):
                for blk in (True, False):
                    for j, r in enumerate((x for x in order[m][d]["ordered"] if x["in_the_32_list"] == blk), 1):
                        rank[(m, d, r["reading"])] = j
        note(p, _csv(p, ["length_measure", "direction", "block", "place_in_block", "place_overall", "reading", "exceptions_moved", "exceptions",
                         "values_of_the_reading", "listed_first_twenty_overall"],
                     [[m, d, "1: the 32 list" if r["in_the_32_list"] else "2: every other reading", rank[(m, d, r["reading"])], i, r["reading"],
                       r["moved"], r["exceptions"], r["values"], "yes" if i <= LISTED else ""]
                      for m, _k in MEASURES for d in ("up", "down") for i, r in enumerate(order[m][d]["ordered"], 1)]))
        p = out / "the-32-list-readings.csv"
        lst = r32.list_rows()
        note(p, _csv(p, list(lst[0]), [list(x.values()) for x in lst]))
        p = out / f"research-combine-order-{tag}-{day}.json"
        p.write_text(json.dumps(dict(trade_day=day, base=parts, the_order_is=ORDER_ONLY, order={d: {m: dict(
            first_twenty=order[m][d]["first_twenty"], block_32=order[m][d]["block_32"],
            block_other_first_twenty=order[m][d]["block_other_first_twenty"], dipole_place=order[m][d]["dipole_place"]) for m, _k in MEASURES}
            for d in ("up", "down")}), indent=1))
        note(p, LISTED * 2 * len(MEASURES))
        _write_pieces_table(out, day, note)
        for f in sorted({r["found_on"] for r in laid}):
            p = out / f"research-combine-laid-{tag}-from-{f}-on-{day}.csv"
            mine = [r for r in laid if r["found_on"] == f]
            note(p, _csv(p, list(mine[0]), [[json.dumps(v) if isinstance(v, list) else v for v in r.values()] for r in mine]))
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    both = lambda f: {m: f(m) for m, _k in MEASURES}
    receipt = dict(
        what="the pieces at each historic trade's start, a base finding, its exceptions and the second pieces, by all three lengths; counts only; PROVISIONAL AND GROSS",
        trade_day=day, trades=len(pieces["trade"]), ticks_read=ticks,
        readings=len([k for k in pieces if k not in TRADE_FIELDS and not k.endswith(FIGURE)]), base_parts=parts, base_tag=tag,
        early_reads=early_reads, early_reads_is="a count of the line's reads after the start, Greg's to change (--early-reads)",
        why_the_tape_speed=WHY_TAPE_SPEED,
        lengths="the length in ticks of the daily file (its rows from the start to the end, both counted), in tape trades (both ends counted) and in seconds; every count is given by all three, ticks first",
        lean_rule="the stated rule" if single_rule else "the side with more trades on this trade day",
        exceptions=both(lambda m: {d: len(exceptions[m][d]) for d in ("up", "down")}), the_order_is=ORDER_ONLY,
        dipole_place=both(lambda m: {d: dict(relative=order[m][d]["dipole_place"], raw=order[m][d]["dipole_raw_place"]) for d in order[m]}),
        unexplained_after_the_best_second_piece=both(lambda m: {d: order[m][d]["unexplained_after_the_best"] for d in order[m]}),
        best_second_piece=both(lambda m: {d: (order[m][d]["ordered"][0] if order[m][d]["ordered"] else None) for d in order[m]}),
        first_twenty=both(lambda m: {d: [r["reading"] for r in order[m][d]["first_twenty"]] for d in order[m]}),
        thirds="by place by length in the direction (1 = the shortest): the n // 3 shortest, the n // 3 longest, the rest the middle",
        files=written, seconds=round(time.monotonic() - started, 1),
        peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / f"research-combine-RECEIPT-{tag}-{day}.json").write_text(json.dumps(receipt, indent=1, default=str))
    return dict(receipt=receipt, pieces=pieces, dispositions=dispositions, pairs=res["pairs"], exceptions={d: [r for r in ex_rows] for d in ("up", "down")},
                order={d: dict(order["seconds"][d], **{m: order[m][d] for m, _k in MEASURES}) for d in ("up", "down")},
                laid=laid,
                base_counts={d: {k: {m: counts[m][d][k] for m, _k in MEASURES} for k in counts["seconds"][d]}
                             for d in ("up", "down")})


lay_order_rows = lay_order


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trade_day")
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--arcs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base")
    ap.add_argument("--lay-order", type=Path, nargs="+", default=[])
    ap.add_argument("--early-reads", type=int, default=10, help="the line's reads after the start that the early movement is made over")
    a = ap.parse_args(argv)
    r = run(a.trade_day, a.rows, a.arcs, a.out, a.base, a.lay_order, early_reads=a.early_reads)["receipt"]
    print(json.dumps({k: r[k] for k in ("trade_day", "trades", "readings", "base_parts", "exceptions", "dipole_place",
                                        "unexplained_after_the_best_second_piece", "seconds", "peak_memory_mb")}, indent=1))


if __name__ == "__main__":
    main()
