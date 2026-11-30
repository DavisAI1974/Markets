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

from root import checks
from tools.decider import research_read as rr
from tools.decider import research_sheet as rs

EXHAUSTION = "calc-research_columns.exhaustion_20s"
DIPOLE = "calc-research_columns.dipole_60s"
REL = " | relative to the trade"
ALIASES = {"exhaustion": EXHAUSTION + REL, "dipole": DIPOLE + REL}
TRADE_FIELDS = ["trade", "side", "direction", "kind_of_ending", "length_seconds", "place_by_length_in_direction", "third",
                "onset_position_on_tape"]
THIRDS = ("shortest", "middle", "longest")
LEAN_RULE = {"other": "longest", "own": "shortest"}          # Greg's finding: the line against the trade goes with a trade that lasts
CHANGE = "change since the tick before: "
LARGER = "which is larger: "
LISTED = 20
SOURCE = "tools.decider.research_combine over the daily files and the exhaustion-shapes table of the trade day"
PLACE = "afterwards/combine/"
WHY = "a trade's length is known only at its end, so this is known only afterwards"
ORDER_ONLY = "this trade day only: the order is a finding of this trade day, to be laid on another trade day (--lay-order), not carried"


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
                                  "place_by_length_in_direction"]).to_pylist()
    prog = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                         columns=["trade", "onset_position_on_tape"]).to_pylist()
    onset = {r["trade"]: r["onset_position_on_tape"] for r in prog}
    n = collections.Counter(r["direction"] for r in arcs if r["place_by_length_in_direction"] is not None)
    for r in arcs:
        r["onset_position_on_tape"] = onset[r["trade"]]
        r["third"] = third_of(r["place_by_length_in_direction"], n[r["direction"]]) if r["place_by_length_in_direction"] else None
    checks.need(all(r["third"] for r in arcs), "a trade has no place by length")
    return arcs


def pieces_at_the_starts(rows_folder, day, arcs_folder):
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
    return pieces, dispositions, len(res["gp"]), res


def parse_base(base, names: set) -> list:
    parts = [ALIASES.get(x.strip(), x.strip()) for x in (base or "exhaustion").split(" & ")]
    checks.need(all(p in names for p in parts), "a base reading is not one of the readings laid: %s" % [p for p in parts if p not in names])
    return parts


def tag_of(parts: list) -> str:
    return "+".join(p.replace(REL, "").rsplit(".", 1)[-1].replace(" ", "_") for p in parts)


def _factor(words: list) -> tuple:
    seen = {}
    codes = np.array([seen.setdefault(w, len(seen)) for w in words], np.int64)
    return codes, list(seen)


def base_findings(pieces, parts):
    """P13b: per direction the counts of each base value by third, and the exceptions (indices into the trades)."""
    n = len(pieces["trade"])
    value = [" & ".join(pieces[p][t] for p in parts) for t in range(n)]
    direction = np.array(pieces["direction"], object)
    third = np.array([THIRDS.index(x) for x in pieces["third"]], np.int64)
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


def second_pieces(pieces, parts, value, third, exceptions, direction):
    """P13c for one direction: every other reading with the base, the joint counts, and the readings in order."""
    n = len(pieces["trade"])
    mine = np.array([t for t in range(n) if pieces["direction"][t] == direction], np.int64)
    ex = set(exceptions[direction])
    base_sources = set().union(*[sources(p) for p in parts])
    bcodes, bwords = _factor([value[t] for t in mine])
    th = third[mine]
    is_ex = np.array([int(t) in ex for t in mine], bool)
    rows, ordered = [], []
    for k, name in enumerate(n_ for n_ in pieces if n_ not in TRADE_FIELDS):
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
        ordered.append(dict(reading=name, moved=moved, exceptions=int(is_ex.sum()), values=len(words)))
    ordered = sorted(ordered, key=lambda r: -r["moved"])                                  # a stable sort: ties stay in the readings' order
    cells = lambda name: [r[2:] for r in rows if r[1] == name]
    first_twenty = [dict(r, cells=[[b, v, s, m, l] for b, v, s, m, l in cells(r["reading"])]) for r in ordered[:LISTED]]
    place = lambda nm: next((i + 1 for i, r in enumerate(ordered) if r["reading"] == nm), None)
    return rows, dict(ordered=ordered, first_twenty=first_twenty, dipole_place=place(DIPOLE + REL), dipole_raw_place=place(DIPOLE),
                      exceptions=int(is_ex.sum()), unexplained_after_the_best=int(is_ex.sum()) - (ordered[0]["moved"] if ordered else 0))


def _lean(s, l):
    return "longest" if l > s else "shortest" if s > l else None


def lay_order(pieces, parts, value, third, folder, tag):
    """P13d: the first twenty second pieces found on another trade day, counted on this one."""
    files = sorted(Path(folder).glob(f"research-combine-order-{tag}-*.json"))
    checks.need(len(files) == 1, f"{folder}: expected one research-combine-order-{tag}-<day>.json (the same base), found {len(files)}")
    found = json.loads(files[0].read_text())
    n = len(pieces["trade"])
    out = []
    for d in ("up", "down"):
        mine = [t for t in range(n) if pieces["direction"][t] == d]
        for rank, item in enumerate(found["order"][d]["first_twenty"], 1):
            name = item["reading"]
            for b, v, s, m, l in item["cells"]:
                here = [0, 0, 0]
                if name in pieces:
                    for t in mine:
                        if value[t] == b and pieces[name][t] == v:
                            here[THIRDS.index(pieces["third"][t])] += 1
                fl, hl = _lean(s, l), _lean(here[0], here[2])
                word = ("reading not laid on this trade day" if name not in pieces else
                        "no trades with this value on this trade day" if sum(here) == 0 else
                        "no lean on one or both days" if fl is None or hl is None else
                        "the same way" if fl == hl else "the other way")
                out.append(dict(found_on=found["trade_day"], direction=d, rank_found=rank, reading=name, base_value=b, reading_value=v,
                                found_counts=[s, m, l], here_counts=here, found_lean=fl, here_lean=hl, word=word))
    return out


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


def run(day, rows_folder, arcs_folder, out, base=None, lay_order_folders=(), lay_order=None):
    started = time.monotonic()
    day = str(day).replace("-", "")
    rows_folder, arcs_folder, out = Path(rows_folder).resolve(), Path(arcs_folder).resolve(), Path(out).resolve()
    for folder, what in ((rows_folder, "--rows"), (arcs_folder, "--arcs")):
        checks.need(out != folder and folder not in out.parents, f"--out {out} is inside {what} {folder}: nothing is written")
    lay_folders = list(lay_order_folders) + list(lay_order or [])
    pieces, dispositions, ticks, res = pieces_at_the_starts(rows_folder, day, arcs_folder)
    parts = parse_base(base, set(pieces))
    tag = tag_of(parts)
    value, third, counts, lean, exceptions, single_rule = base_findings(pieces, parts)
    second, order = {}, {}
    for d in ("up", "down"):
        second[d], order[d] = second_pieces(pieces, parts, value, third, exceptions, d)
    laid = [r for f in lay_folders for r in lay_order_rows(pieces, parts, value, third, f, tag)]
    ex_rows = {d: [dict({k: pieces[k][t] for k in pieces}, base_value=value[t]) for t in exceptions[d]] for d in exceptions}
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
        note(p, _csv(p, ["direction", "base_value", "shortest", "middle", "longest", "lean", "lean_rule"],
                     [[d, k, *v, lean[d][k] or "none", "the stated rule (other goes with a long trade, own with a short one)" if single_rule
                       else "the side with more trades on this trade day"] for d in counts for k, v in counts[d].items()]))
        p = out / f"research-combine-exceptions-{tag}-{day}.csv.gz"
        names = list(ex_rows["up"][0]) if ex_rows["up"] else list(pieces)
        note(p, _csv(p, names, [[r.get(k, "") for k in names] for d in ex_rows for r in ex_rows[d]], gz=True))
        p = out / f"research-combine-second-{tag}-{day}.csv.gz"
        note(p, _csv(p, ["direction", "reading", "base_value", "reading_value", "shortest", "middle", "longest"],
                     second["up"] + second["down"], gz=True))
        p = out / f"research-combine-order-{tag}-{day}.csv"
        note(p, _csv(p, ["direction", "place", "reading", "exceptions_moved", "exceptions", "values_of_the_reading", "listed_first_twenty"],
                     [[d, i, r["reading"], r["moved"], r["exceptions"], r["values"], "yes" if i <= LISTED else ""]
                      for d in order for i, r in enumerate(order[d]["ordered"], 1)]))
        p = out / f"research-combine-order-{tag}-{day}.json"
        p.write_text(json.dumps(dict(trade_day=day, base=parts, the_order_is=ORDER_ONLY, order={d: dict(
            first_twenty=order[d]["first_twenty"], dipole_place=order[d]["dipole_place"]) for d in order}), indent=1))
        note(p, LISTED * 2)
        if laid:
            for f in sorted({r["found_on"] for r in laid}):
                p = out / f"research-combine-laid-{tag}-from-{f}-on-{day}.csv"
                mine = [r for r in laid if r["found_on"] == f]
                note(p, _csv(p, list(mine[0]), [[json.dumps(v) if isinstance(v, list) else v for v in r.values()] for r in mine]))
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    receipt = dict(
        what="the pieces at each historic trade's start, a base finding, its exceptions and the second pieces; counts only; PROVISIONAL AND GROSS",
        trade_day=day, trades=len(pieces["trade"]), ticks_read=ticks, readings=len(pieces) - len(TRADE_FIELDS), base_parts=parts, base_tag=tag,
        lean_rule="the stated rule" if single_rule else "the side with more trades on this trade day",
        exceptions={d: len(exceptions[d]) for d in exceptions}, the_order_is=ORDER_ONLY,
        dipole_place={d: dict(relative=order[d]["dipole_place"], raw=order[d]["dipole_raw_place"]) for d in order},
        unexplained_after_the_best_second_piece={d: order[d]["unexplained_after_the_best"] for d in order},
        best_second_piece={d: (order[d]["ordered"][0] if order[d]["ordered"] else None) for d in order},
        first_twenty={d: [r["reading"] for r in order[d]["first_twenty"]] for d in order},
        thirds="by place by length in the direction (1 = the shortest): the n // 3 shortest, the n // 3 longest, the rest the middle",
        files=written, seconds=round(time.monotonic() - started, 1),
        peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / f"research-combine-RECEIPT-{tag}-{day}.json").write_text(json.dumps(receipt, indent=1, default=str))
    return dict(receipt=receipt, pieces=pieces, dispositions=dispositions, exceptions=ex_rows, order=order, laid=laid,
                base_counts={d: {k: v for k, v in counts[d].items()} for d in counts})


lay_order_rows = lay_order


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trade_day")
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--arcs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base")
    ap.add_argument("--lay-order", type=Path, nargs="+", default=[])
    a = ap.parse_args(argv)
    r = run(a.trade_day, a.rows, a.arcs, a.out, a.base, a.lay_order)["receipt"]
    print(json.dumps({k: r[k] for k in ("trade_day", "trades", "readings", "base_parts", "exceptions", "dipole_place",
                                        "unexplained_after_the_best_second_piece", "seconds", "peak_memory_mb")}, indent=1))


if __name__ == "__main__":
    main()
