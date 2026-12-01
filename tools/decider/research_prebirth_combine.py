"""THE PRE-BIRTH COMBINED (ticket 48, run 470 P10): the finding that the 60-second dipole's side at the tick before a trade's start leans the same way on all three
research trade days is taken as the BASE, and what research_combine does at the start tick is done for the pre-birth: the base's exceptions (each trade on its own
line), every other pre-birth reading of P9 as a second piece with the exceptions it moves (an exception is moved only by the OTHER trades that share its joint
value), the order found on one trade day counted on each of the other two (each of the six pairs its own columns, with the plain word), a third piece carried on only for
second pieces that lean the same way on all six pairs, and what is still unexplained row by row. Then the same laying against a result that is not the program's:
what the QUOTE did next after the start tick (the stored `after.` columns, said relative to the trade's side).

Greg: "a finding's exceptions are taken out and what explains them is joined to it"; "let's not be satisfied with 7/10"; a piece is kept only where it leans the same way
on the other trade days. The research functions of research_combine are used as they are (base_findings, second_pieces, lay_order, combine_take, lay_one).

CAUTIONS (also in `research-prebirth-combine-READ-FIRST.txt` and the receipt): see `CAUTIONS`.

    python3 -m tools.decider.research_prebirth_combine --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
from pathlib import Path

import numpy as np

from root import checks
from tools.decider import research_combine as rc
from tools.decider import research_prebirth as pb
from tools.decider import research_tick_reads as tr

DAYS = pb.DAYS
BASE = "dipole 60s | tick before the start | side"
TAG = "prebirth-dipole-side"
CAUTIONS = ("the stored program's own start rule reads the 60-second lean, so the dipole's side at a start is partly set by that rule (the base is not independent of how the trades were made)",
            "a trade's length is the program's own ending (its own turn rule and its wait): a finding about length is about the program's trades, not the market; the quote's own next change is laid beside it")
RESULTS = (("result: the best bid's next change, with the trade or against it", "after.best_bid.next_change_direction", ("with", "against")),
           ("result: the best ask's next change, with the trade or against it", "after.best_ask.next_change_direction", ("with", "against")),
           ("result: the ticks to the best bid's next change", "after.best_bid.next_change_ticks_between", ("shortest", "longest")),
           ("result: the ticks to the best ask's next change", "after.best_ask.next_change_ticks_between", ("shortest", "longest")))
PAIRS = [(a, b) for a in DAYS for b in DAYS if a != b]
SAME, OTHER = "moves the base's split the same way", "moves the base's split the other way"
NO_MOVE, FEW = "does not move the base's split on one or both days", "too few to say"
CANNOT = "cannot (the base's own fact)"
NOT_LAID = "not laid: no gap, the stretch is empty"
CAUTIONS = CAUTIONS + ("a second piece is read AGAINST THE BASE, not against nothing: a reading with no information of its own takes on the base's lean in every cell, so a cell's lean alone is no evidence; "
                       "each cell is written beside the counts the base alone gives for the same trades, and the word says whether the piece MOVES the split from the base's (toward the shortest or the longest, by cross-multiplied counts) or only repeats it. "
                       "Of the earlier sixty `yes` readings, eighteen had three leaning cells, the base's values alone",
                       tr.FLOOR_NOTE,
                       "the movement word (toward the shortest, toward the longest, no move) is made from the two ends only; the middle third's own word is written beside it (`..._middle`), and the base's lean and exceptions "
                       "(research_combine) are made from the two ends only: a middle-third trade is never an exception in those files, and the middle's counts stand in every counts column",
                       "a third piece is made for EVERY second piece; whether the second piece leans the same way on all six pairs stays beside it as its record (`second_piece_leans_the_same_way_on_all_six_pairs`), not as a gate",
                       "the trades a reading cannot be laid on (the base's own fact again, or a stretch with no gap) are counted in `research-prebirth-combine-not-laid.csv`")


# ---------------------------------------------------------------------------------------------------------------- the pieces
def build_pieces(lines):
    """The trades' fields research_combine reads, then every pre-birth reading as words."""
    n = len(lines)
    P = {"trade": [l["trade"] for l in lines], "side": [l["side"] for l in lines], "direction": [l["direction"] for l in lines],
         "kind_of_ending": [l["kind_of_ending"] for l in lines], "length_seconds": [l["length_seconds"] for l in lines], "third": [l["third_by_seconds"] for l in lines],
         "onset_position_on_tape": [l["onset_position_on_tape"] for l in lines], "length_tape_trades": [l["length_tape_trades"] for l in lines],
         "third_by_tape_trades": [l["third_by_tape_trades"] for l in lines], "length_ticks": [l["length_ticks"] for l in lines], "third_by_ticks": [l["third_by_ticks"] for l in lines]}
    for place, field in (("place_by_length_in_direction", "length_seconds"), ("place_by_length_tape_trades_in_direction", "length_tape_trades"),
                         ("place_by_length_ticks_in_direction", "length_ticks")):
        P[place] = [0] * n
        for d in ("up", "down"):
            for r, i in enumerate(sorted((i for i in range(n) if lines[i]["direction"] == d), key=lambda i: (lines[i][field], lines[i]["trade"])), 1):
                P[place][i] = r
    words = [pb.readings(l, before_only=True) for l in lines]
    for k in words[0]:
        P[k] = [w[k] for w in words]
    trades, dirs = P["trade"], P["direction"]
    P["trade before | its direction"] = [l["trade_before_direction"] or "none" for l in lines]
    P["trade before | its side compared with this trade's"] = [l["trade_before_side_is"] or "none" for l in lines]
    for m, f in (("ticks", "trade_before_third_by_ticks"), ("tape trades", "trade_before_third_by_tape_trades"), ("seconds", "trade_before_third_by_seconds")):
        P[f"trade before | its third by {m}"] = [l[f] or "none" for l in lines]
    P["trade before | its kind of ending"] = [l["trade_before_kind_of_ending"] or "none" for l in lines]
    P["trade before | how far the line moved in its tail"] = ["none" if l["trade_before"] == "" else "no read" if l["trade_before_tail_move"] is None
                                                               else "1.0 or more" if l["trade_before_tail_move"] >= 1.0 else "less than 1.0" for l in lines]
    for m, f in (("ticks", "gap_ticks"), ("tape trades", "gap_tape_trades"), ("seconds", "gap_seconds")):
        vals = [None if l["trade_before"] == "" or l[f] == 0 else l[f] for l in lines]
        th = pb._thirds(vals, dirs, trades)
        P[f"trade before | the gap to this start in {m}"] = ["none" if l["trade_before"] == "" else "0" if l[f] == 0 else w for l, w in zip(lines, th)]
    # V1: a reading that is the base's own fact again (the dipole's side, change and amounts at a moment whose read is the base's own read, decided per trade by read position) cannot be a second piece
    base_read = [(l["dipole 60s | " + pb.MOMENTS[0] + " | read moment ns"], l["dipole 60s | " + pb.MOMENTS[0] + " | read position"]) for l in lines]
    for mi, mom in enumerate(pb.MOMENTS):
        for tail in ("side", "change", pb.AM_BEFORE):
            key = f"dipole 60s | {mom} | {tail}"
            if key not in P or key == BASE:
                continue
            P[key] = [CANNOT if (mi == 0 and tail != "side") or (mi > 0 and (l[f"dipole 60s | {mom} | read moment ns"], l[f"dipole 60s | {mom} | read position"]) == br and br[0] != "")
                      else v for v, l, br in zip(P[key], lines, base_read)]
    nogap = ["none" if l["trade_before"] == "" else "no gap" if l["gap_ticks"] == 0 else "a gap" for l in lines]
    P["trade before | began at the tick after the trade before ended, or after a gap"] = nogap
    for kind in ("entry", "hold", "exit"):
        for side, label in (("on_its_side", "on its side"), ("against_it", "against it")):
            toks = [set(x for x in l[f"stretch_{kind}_{side}"].split(";") if x) for l in lines]
            P[f"stretch | {kind} pieces {label}"] = [NOT_LAID if g == "no gap" else "some" if t else "none" for t, g in zip(toks, nogap)]
            for tok in sorted(set().union(*toks)):
                P[f"stretch | {tok} ({kind}) | {label}"] = [NOT_LAID if g == "no gap" else "yes" if tok in t else "no" for t, g in zip(toks, nogap)]
    return P


def list32_of(pieces):
    return {k for k in pieces if k.startswith("stretch | ")}


# ---------------------------------------------------------------------------------------------------------------- one trade day
def analyse(pieces, parts):
    """research_combine's base finding and second pieces for the parts, by all three lengths."""
    list32 = list32_of(pieces)
    out = dict(parts=parts, exceptions={}, thirds={}, counts={}, lean={}, order={}, second={}, value=None, single_rule=False)
    for m, key in rc.MEASURES:
        value, th, counts, lean, exc, single = rc.base_findings(pieces, parts, key)
        out["value"], out["single_rule"] = value, single
        out["exceptions"][m], out["thirds"][m], out["counts"][m], out["lean"][m] = exc, th, counts, lean
        out["second"][m], out["order"][m] = {}, {}
        for d in ("up", "down"):
            out["second"][m][d], out["order"][m][d] = rc.second_pieces(pieces, parts, value, th, exc, d, list32)
    return out


def moved_by(pieces, parts, a, measure, direction):
    """exception trade index -> the set of readings that move it (the formula of research_combine.second_pieces, kept per trade)."""
    m_key = dict(rc.MEASURES)[measure]
    value, th = a["value"], np.array([rc.THIRDS.index(x) for x in pieces[m_key]], np.int64)
    mine = np.array([t for t in range(len(value)) if pieces["direction"][t] == direction], np.int64)
    ex = [t for t in a["exceptions"][measure][direction]]
    base_sources = set().union(*[rc.sources(p) for p in parts])
    bcodes, bwords = rc._factor([value[t] for t in mine])
    pos = {int(t): i for i, t in enumerate(mine)}
    out = {t: set() for t in ex}
    tm = th[mine]
    for name in (n_ for n_ in pieces if n_ not in rc.TRADE_FIELDS and not n_.endswith(rc.FIGURE)):
        if rc.sources(name) & base_sources or rc.set_aside(name):
            continue
        codes, words = rc._factor([pieces[name][t] for t in mine])
        key = bcodes * len(words) + codes
        cell = np.zeros((len(bwords) * len(words), 3), np.int64)
        for j in range(3):
            cell[:, j] = np.bincount(key[tm == j], minlength=len(bwords) * len(words))
        for t in ex:
            i = pos[t]
            s_other, l_other = cell[key[i], 0] - (tm[i] == 0), cell[key[i], 2] - (tm[i] == 2)
            if (tm[i] == 0 and s_other > l_other) or (tm[i] == 2 and l_other > s_other):
                out[t].add(name)
    return out


def write_order_json(folder, day, tag, parts, a):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    o = a["order"]
    (folder / f"research-combine-order-{tag}-{day}.json").write_text(json.dumps(dict(trade_day=day, base=parts, the_order_is=rc.ORDER_ONLY, order={d: {m: dict(
        first_twenty=o[m][d]["first_twenty"], block_32=o[m][d]["block_32"], not_ordered=o[m][d]["not_ordered"],
        block_other_first_twenty=o[m][d]["block_other_first_twenty"], ordered_cells=o[m][d]["ordered_cells"], dipole_place=o[m][d]["dipole_place"]) for m, _k in rc.MEASURES} for d in ("up", "down")}), indent=1))


def movement(cell, base):
    """Does the cell move the split from the base's (cross-multiplied counts shortest against longest)? toward the shortest, toward the longest, no move, or too few to say."""
    if sum(cell) < tr.FLOOR * len(rc.THIRDS):
        return FEW
    a, b = cell[0] * base[2], cell[2] * base[0]
    return "toward the shortest" if a > b else "toward the longest" if a < b else "no move"


def middle_word(cell, base):
    """What the middle third did beside the two ends (the movement word above is made from the two ends only): the cell's middle share of its trades against the base's, cross-multiplied."""
    a, b = cell[1] * (base[0] + base[2]), (cell[0] + cell[2]) * base[1]
    return ("the middle holds more of the cell's trades than the base's split does" if a > b else
            "the middle holds fewer of the cell's trades than the base's split does" if a < b else "the middle holds the same share as the base's split does")


def not_laid_counts(pieces_by_day, parts):
    """The trades each reading cannot be laid on (the base's own fact again, or a stretch with no gap): one line for each trade day, reading, direction and reason, with the trades."""
    out = []
    for d, p in pieces_by_day.items():
        for name, col in p.items():
            if not isinstance(col, list):
                continue
            c = collections.Counter((p["direction"][t], v) for t, v in enumerate(col) if v in (CANNOT, NOT_LAID))
            for (dr, v), n in sorted(c.items()):
                out.append(dict(trade_day=d, reading=name, direction=dr, why_not_laid=v, trades=n))
    return out


SECOND_PIECE_COLUMNS = ("length_measure", "direction", "reading", "cells_leaning_the_same_way_on_all_six_pairs", "leans_the_same_way_on_all_six_pairs")


def second_pieces_for_third(qual):
    """EVERY second piece gets a third piece: the count of pairs it carries on stays beside it as its record, not as a gate (process step 11)."""
    return sorted({key[2] for key in qual})


def moves_word(mf, mh):
    if FEW in (mf, mh):
        return FEW
    if "no move" in (mf, mh):
        return NO_MOVE
    return SAME if mf == mh else OTHER


def base_alone(p, parts, measure, direction, base_value, reading):
    """The counts by third the base alone gives for the SAME trades a cell is laid on: the trades of the direction with the base value, leaving out the trades the reading cannot be laid on
    (the base's own fact again, or a stretch of a trade with no gap)."""
    key = dict(rc.MEASURES)[measure]
    c = [0, 0, 0]
    for t in range(len(p["trade"])):
        if p["direction"][t] == direction and " & ".join(p[x][t] for x in parts) == base_value and p[reading][t] not in (CANNOT, NOT_LAID):
            c[rc.THIRDS.index(p[key][t])] += 1
    return c


def lay(pieces_by_day, analyses, folders, parts, tag):
    """The order found on each day counted on each other day: research_combine.lay_order, one line per cell, with the day laid on, the counts the base alone gives for the same trades on
    each day, and whether the piece MOVES the base's split the same way on both days (the old lean word is kept as `lean_word`)."""
    rows, cache = [], {}
    for found, here in PAIRS:
        p = pieces_by_day[here]
        value = [" & ".join(p[x][t] for x in parts) for t in range(len(p["trade"]))]
        for r in rc.lay_order(p, parts, value, None, folders[found], tag):
            m, d, b = r["length_measure"], r["direction"], r["base_value"]
            if r["reading_value"] in (CANNOT, NOT_LAID):
                continue                                    # not a cell of the reading: those trades are the base's own fact or have no stretch to lay
            counts2 = []
            for day in (found, here):
                key = (day, r["reading"], m, d, b)
                if r["reading"] not in pieces_by_day[day]:
                    cache[key] = [0, 0, 0]
                elif key not in cache:
                    cache[key] = base_alone(pieces_by_day[day], parts, m, d, b, r["reading"])
                counts2.append(cache[key])
            bf, bh = counts2
            mf, mh = movement(r["found_counts"], bf), movement(r["here_counts"], bh)
            rows.append(dict(r, middle_found=middle_word(r["found_counts"], bf), middle_here=middle_word(r["here_counts"], bh), laid_on=here, lean_word=r["word"], base_found_counts=bf, base_here_counts=bh, moves_found=mf, moves_here=mh, word=moves_word(mf, mh)))
    return rows


def six_pairs(rows):
    """(measure, direction, reading) -> {pair: [words]}, and the side-by-side lines of every cell."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    cells = collections.defaultdict(dict)
    for r in rows:
        pair = (r["found_on"], r["laid_on"])
        by[(r["length_measure"], r["direction"], r["reading"])][pair].append(r["word"])
        cells[(r["length_measure"], r["direction"], r["reading"], r["base_value"], r["reading_value"])][pair] = r
    return by, cells


def qualifies(pairs):
    """Leans the same way on all six pairs: in every pair at least one cell leans the same way and none the other way."""
    return all(SAME in pairs.get(p, []) and OTHER not in pairs.get(p, []) for p in PAIRS)


# ---------------------------------------------------------------------------------------------------------------- the quote's next change
def quote_results(day, lines, rows_root):
    positions = [l["onset_position_on_tape"] for l in lines]
    after = rc.after_values(Path(rows_root) / day / "afterwards" / "research-after", day, positions)
    trades = [dict(direction=l["direction"], trade=l["trade"]) for l in lines]
    out = {}
    for key, col, words in RESULTS:
        raw = [after[p][col] if p in after else None for p in positions]
        if words[0] == "with":
            out[key] = ["none" if v not in ("up", "down") else "with" if (v == "up") == (l["side"] == "buy") else "against" for v, l in zip(raw, lines)]
        else:
            out[key] = rc.value_thirds(trades, [None if v is None else float(v) for v in raw], rc.THIRDS)
    return out


# ---------------------------------------------------------------------------------------------------------------- write
def _write(path, rows, fields=None):
    rows = list(rows)
    fields = fields or (list(rows[0]) if rows else ["empty"])
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(rows_root, out, days=DAYS):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    lines = {d: pb.read(rows_root / d) for d in days}
    for d in days:                                      # the base is a reading of the line at the tick before the start
        for l in lines[d]:
            l[BASE] = pb.readings(l, before_only=True)[BASE]
    pieces = {d: build_pieces(lines[d]) for d in days}
    an = {d: analyse(pieces[d], [BASE]) for d in days}
    folders = {d: out / d for d in days}
    for d in days:
        write_order_json(folders[d], d, TAG, [BASE], an[d])
    made = {}
    (out / "research-prebirth-combine-READ-FIRST.txt").write_text("READ FIRST\n" + "\n".join(f"{i}. {c}" for i, c in enumerate(CAUTIONS, 1)) + "\n"
                                                                  "Counts only; PROVISIONAL AND GROSS; nothing is coded as a rule or option from this.\n")
    # (a) the base and its exceptions, each trade on its own line
    base_rows, ex_rows = [], []
    for d in days:
        a = an[d]
        for m, _k in rc.MEASURES:
            for dr in ("up", "down"):
                for k, v in a["counts"][m][dr].items():
                    base_rows.append(dict(trade_day=d, length_measure=m, direction=dr, base_value=k, shortest=v[0], middle=v[1], longest=v[2], lean=a["lean"][m][dr][k] or "none"))
                for t in a["exceptions"][m][dr]:
                    ex_rows.append(dict(trade_day=d, length_measure=m, direction=dr, trade=pieces[d]["trade"][t], side=pieces[d]["side"][t], base_value=a["value"][t],
                                        third=pieces[d][dict(rc.MEASURES)[m]][t], kind_of_ending=pieces[d]["kind_of_ending"][t],
                                        third_by_ticks=pieces[d]["third_by_ticks"][t], third_by_tape_trades=pieces[d]["third_by_tape_trades"][t], third_by_seconds=pieces[d]["third"][t]))
    made["base"] = _write(out / "research-prebirth-combine-base.csv", base_rows)
    made["exceptions"] = _write(out / "research-prebirth-combine-exceptions.csv", ex_rows)
    # (b) the second pieces of each day with the exceptions they move
    ord_rows = []
    for d in days:
        for m, _k in rc.MEASURES:
            for dr in ("up", "down"):
                o = an[d]["order"][m][dr]
                for i, r in enumerate(o["ordered"], 1):
                    ord_rows.append(dict(trade_day=d, length_measure=m, direction=dr, place_overall=i, block="32 list stretch pieces" if r["in_the_32_list"] else "every other reading",
                                         reading=r["reading"], exceptions_moved=r["moved"], exceptions=r["exceptions"], values_of_the_reading=r["values"]))
    made["order"] = _write(out / "research-prebirth-combine-order.csv", ord_rows)
    # (c) found on one trade day, counted on each of the other two
    laid = lay(pieces, an, folders, [BASE], TAG)
    by, cells = six_pairs(laid)
    sp_rows = []
    for key, pairs in sorted(cells.items()):
        row = dict(length_measure=key[0], direction=key[1], reading=key[2], base_value=key[3], reading_value=key[4])
        for a_, b_ in PAIRS:
            r = pairs.get((a_, b_))
            row[f"found_{a_}_here_{b_}"] = r["word"] if r else ""
            row[f"found_{a_}_here_{b_}_counts"] = f"found {r['found_counts']} here {r['here_counts']}" if r else ""
            row[f"found_{a_}_here_{b_}_base_alone"] = f"found {r['base_found_counts']} here {r['base_here_counts']}" if r else ""
            row[f"found_{a_}_here_{b_}_lean_word"] = r["lean_word"] if r else ""
            row[f"found_{a_}_here_{b_}_middle"] = f"found: {r['middle_found']}; here: {r['middle_here']}" if r else ""
        row["leans_the_same_way_on_all_six_pairs"] = "yes" if all(row[f"found_{a_}_here_{b_}"] == SAME for a_, b_ in PAIRS) else "no"
        sp_rows.append(row)
    made["not_laid"] = _write(out / "research-prebirth-combine-not-laid.csv", not_laid_counts(pieces, [BASE]))
    made["six_pairs"] = _write(out / "research-prebirth-combine-six-pairs.csv", sp_rows)
    qual = {}
    pieces_rows = []
    for key, pairs in sorted(by.items()):
        q = qualifies(pairs)
        qual[key] = q
        pieces_rows.append(dict(length_measure=key[0], direction=key[1], reading=key[2], **{f"found_{a_}_here_{b_}_words": " | ".join(pairs.get((a_, b_), [])) for a_, b_ in PAIRS},
                                cells_leaning_the_same_way_on_all_six_pairs=sum(1 for ck, cp in cells.items() if ck[:3] == key and all(cp.get(p) and cp[p]["word"] == SAME for p in PAIRS)),
                                leans_the_same_way_on_all_six_pairs="yes" if q else "no"))
    made["second_pieces"] = _write(out / "research-prebirth-combine-second-pieces.csv", pieces_rows)
    # (d) a third piece for EVERY second piece (the count of pairs it carries on stays beside it)
    third_rows, tags = [], {}
    for k, S in enumerate(second_pieces_for_third(qual)):
        tag = f"{TAG}-third-{k:03d}"
        tags[S] = tag
        parts2 = [BASE, S]
        a2 = {d: analyse(pieces[d], parts2) for d in days}
        for d in days:
            write_order_json(folders[d], d, tag, parts2, a2[d])
        laid2 = lay(pieces, a2, folders, parts2, tag)
        by2, _c2 = six_pairs(laid2)
        for key, pairs in sorted(by2.items()):
            if (key[0], key[1], S) in qual:
                third_rows.append(dict(length_measure=key[0], direction=key[1], second_piece=S, second_piece_leans_the_same_way_on_all_six_pairs="yes" if qual[(key[0], key[1], S)] else "no", third_piece=key[2],
                                       **{f"found_{a_}_here_{b_}_words": " | ".join(pairs.get((a_, b_), [])) for a_, b_ in PAIRS},
                                       leans_the_same_way_on_all_six_pairs="yes" if qualifies(pairs) else "no"))
    made["third_pieces"] = _write(out / "research-prebirth-combine-third-pieces.csv", third_rows, ["length_measure", "direction", "second_piece", "second_piece_leans_the_same_way_on_all_six_pairs", "third_piece"] +
                                  [f"found_{a_}_here_{b_}_words" for a_, b_ in PAIRS] + ["leans_the_same_way_on_all_six_pairs"])
    # (e) what is still unexplained, row by row
    un = []
    for d in days:
        for m, _k in rc.MEASURES:
            for dr in ("up", "down"):
                mv = moved_by(pieces[d], [BASE], an[d], m, dr)
                best = an[d]["order"][m][dr]["ordered"][0]["reading"] if an[d]["order"][m][dr]["ordered"] else ""
                for t in an[d]["exceptions"][m][dr]:
                    names = sorted(x for x in mv[t] if qual.get((m, dr, x)))
                    un.append(dict(trade_day=d, length_measure=m, direction=dr, trade=pieces[d]["trade"][t], base_value=an[d]["value"][t],
                                   third=pieces[d][dict(rc.MEASURES)[m]][t], kind_of_ending=pieces[d]["kind_of_ending"][t],
                                   moved_by_the_best_second_piece_of_the_day="yes" if best in mv[t] else "no",
                                   moved_by_pieces_that_lean_the_same_way_on_all_six_pairs=" ; ".join(names),
                                   moved_by_pieces_that_do_not_lean_the_same_way_on_all_six_pairs_a_record_not_a_gate=" ; ".join(sorted(x for x in mv[t] if not qual.get((m, dr, x)))),
                                   still_unexplained="no" if names else "yes"))
    made["unexplained"] = _write(out / "research-prebirth-combine-unexplained.csv", un)
    # (f) the quote's own next change
    res = {d: quote_results(d, lines[d], rows_root) for d in days}
    qcount, qtake, qlaid = [], {}, []
    for d in days:
        for key, _c, words in RESULTS:
            for dr in ("up", "down"):
                c = collections.Counter((pieces[d][BASE][i], res[d][key][i]) for i in range(len(lines[d])) if lines[d][i]["direction"] == dr)
                for (bv, rw), n in sorted(c.items()):
                    qcount.append(dict(trade_day=d, result=key, direction=dr, base_value=bv, result_word=rw, trades=n))
    made["quote_counts"] = _write(out / "research-prebirth-combine-quote-counts.csv", qcount)
    rowsd = {d: dict(pieces[d], **res[d]) for d in days}
    takes = {}
    for d in days:
        for key, _c, words in RESULTS:
            for dr in ("up", "down"):
                sub = {k: [v[i] for i in range(len(v)) if rowsd[d]["direction"][i] == dr] for k, v in rowsd[d].items() if isinstance(v, list)}
                takes[(d, key, dr)] = rc.combine_take(sub, key, words, [BASE], list32_of(pieces[d]), 3)
    take_rows = []
    for (d, key, dr), t in takes.items():
        for dep in t["depths"]:
            take_rows.append(dict(trade_day=d, result=key, direction=dr, depth=dep["depth"], piece=dep["piece"], block=dep["block"], right=dep["right"], wrong=dep["wrong"], rows=t["rows"]))
    made["quote_takes"] = _write(out / "research-prebirth-combine-quote-takes.csv", take_rows)
    for found, here in PAIRS:
        for key, _c, words in RESULTS:
            for dr in ("up", "down"):
                sub = {k: [v[i] for i in range(len(v)) if rowsd[here]["direction"][i] == dr] for k, v in rowsd[here].items() if isinstance(v, list)}
                lines_, _bad, stop = rc.lay_one(sub, key, words, takes[(found, key, dr)])
                for ln in lines_:
                    qlaid.append(dict(found_on=found, laid_on=here, result=key, direction=dr, **ln))
    made["quote_laid"] = _write(out / "research-prebirth-combine-quote-laid.csv", qlaid)
    receipt = dict(what="the pre-birth combined: base, exceptions, second pieces, six pairs, third pieces, unexplained, the quote's next change; counts only; PROVISIONAL AND GROSS",
                   base=BASE, cautions=list(CAUTIONS), days=list(days), files=made,
                   qualified_second_pieces={f"{k[0]} {k[1]}": sorted({x[2] for x, q in qual.items() if q and x[:2] == k}) for k in {x[:2] for x in qual}})
    (out / "research-prebirth-combine-RECEIPT.json").write_text(json.dumps(receipt, indent=1))
    return dict(files=made, lines=lines, pieces=pieces, analysis=an, laid=laid, qualified=qual)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for k, n in run(a.rows_root, a.out)["files"].items():
        print(k, n, "lines")


if __name__ == "__main__":
    main()
