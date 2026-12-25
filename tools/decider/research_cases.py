"""THE TRADES THE STACKS DO NOT EXPLAIN, TRADE BY TRADE (ticket 48, run 966; the one research file, N-17 with N-03; Greg, 2026-12-02: "So next session we need to dig
into the 4 of 10 cases"). Research only: no rule, option, order, fill, trade or decision. PROVISIONAL AND GROSS. Each trade day its own; nothing pooled, averaged or ranked.

PART A, ONE LINE A HISTORIC TRADE (`research-cases-<trade day>.csv`): for each stack, rebuilt with the kept programs' own functions and checked equal to the stored files,
what the stack makes of the trade:
  N-03's base (the 20-second line with the 60-second dipole) and ST-01's base (the same with the tape's speed): the base cell, its lean and the trade's place, by ticks,
      tape trades and seconds: with the lean | in the middle | an exception moved by the best second piece | an exception still unexplained (`rc.base_findings`,
      `rc.second_pieces`, `research_prebirth_combine.moved_by`; checked against the stored base, exceptions and receipt files of `afterwards/combine/`).
  ST-03 (the pre-birth base, the dipole's side at the tick before the start): the place by the stored unexplained list of `afterwards/prebirth-combine/`.
  ST-02 (at 200 ticks, the base of three): right or wrong for the stored program, from the stored marks (`rc.combine_take` at depth 0, checked against the stored take file).
      A trade that had ended before 200 ticks has no place. The quote's next change is filled from the stored marks, in its own column (the entry's 281 | 306 | 242 are
      not met by them, 284 | 308 | 248: `research-cases-st02-quote-differs.csv`).
`research-cases-together.csv`: for each trade day, length measure and direction, the trades that are a case of one stack only, of two, of all three, and by which.
A CASE of ST-01 or ST-03 is a trade still unexplained by that measure; of ST-02 a trade the base of three puts on the wrong side.

PART B (`--part b`): the layers of L1 (read at the START tick), the trade before and what came after, laid on the cases inside each base cell and by the two kinds of case, with the same
laying on results slid along in time beside every count, and ST-03's cases up against down. A named part: `--stacks`, `--measures`, `--groups`.

Trade day 2023-10-18 is the test and is refused.

    python3 -m tools.decider.research_cases 20231002 20231003 20231017 --rows-root /home/user/out/rows --out /home/user/out/cases/A
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import resource
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from root import checks
from tools.decider import research_combine as rc
from tools.decider import research_layers_laid as lay
from tools.decider import research_layers_stack as ls
from tools.decider import research_prebirth_combine as rpc

DAYS = ("20231002", "20231003", "20231017")
TEST_DAY = "20231018"
MARK = 200                                                     # ST-02 is read at 200 ticks after the start
BID_RUN = rc.BID_RUN
ST_TAGS = {"n03": "exhaustion_20s+dipole_60s", "st01": "exhaustion_20s+dipole_60s+tape_speed"}
WITH_LEAN = "with the lean"
MIDDLE = "in the middle"
NO_LEAN = "its cell has no lean (shortest and longest counts equal)"
MOVED = "an exception moved by the best second piece"
UNEXPLAINED = "an exception still unexplained"
EXPLAINED_03 = "an exception moved by a second piece that leans the same way on all six pairs"
RIGHT, WRONG, TIE = "right", "wrong", "its cell is a tie"
NO_PLACE = "no place: ended before 200 ticks"
QUOTE_ENTRY = {"20231002": 281, "20231003": 306, "20231017": 242}        # ST-02's own words, ups; checked against the stored marks and found not met
PROGRAM_ENTRY = {"20231002": (285, 466), "20231003": (288, 502), "20231017": (262, 446)}


def refuse(day: str) -> str:
    day = str(day).replace("-", "")
    checks.need(day != TEST_DAY, "trade day 2023-10-18 is the test and is refused: nothing of it is opened")
    checks.need(day in DAYS, f"trade day {day} is not one of the three research trade days")
    return day


def _combine(rows_root, day, name):
    return Path(rows_root) / refuse(day) / "afterwards" / "combine" / name


def _csv_rows(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", newline="") as fh:
        return list(csv.DictReader(fh))


def stored_pieces(rows_root, day):
    return pq.read_table(_combine(rows_root, day, f"research-combine-pieces-{day}.parquet")).to_pydict()


def place_word(third, lean, moved, is_exception):
    if third == "middle":
        return MIDDLE
    if is_exception:
        return MOVED if moved else UNEXPLAINED
    return WITH_LEAN if lean is not None else NO_LEAN


def combine_stack(rows_root, day, pieces, tag):
    """One of the two bases of `afterwards/combine/`, rebuilt and checked. Returns ({measure: [cell, lean, place] per trade}, the parts, the best reading per measure and direction)."""
    receipt = json.loads(_combine(rows_root, day, f"research-combine-RECEIPT-{tag}-{day}.json").read_text())
    parts = receipt["base_parts"]
    checks.need(rc.tag_of(parts) == tag, f"{day}: the stored base {parts} is not {tag}")
    checks.need(all(p in pieces for p in parts), f"{day}: a base reading is not in the stored pieces")
    stored_base = _csv_rows(_combine(rows_root, day, f"research-combine-base-{tag}-{day}.csv"))
    stored_ex = {(r["length_measure"], r["direction"], int(r["trade"])) for r in _csv_rows(_combine(rows_root, day, f"research-combine-exceptions-{tag}-{day}.csv.gz"))}
    n = len(pieces["trade"])
    out, best, mine_ex = {}, {}, set()
    for measure, key in rc.MEASURES:
        value, third, counts, lean, exceptions, _single = rc.base_findings(pieces, parts, key)
        for d in ("up", "down"):
            have = {r["base_value"]: ([int(r[f"{w}_{measure}"]) for w in rc.THIRDS], r[f"lean_{measure}"]) for r in stored_base if r["direction"] == d}
            made = {k: (v, lean[d][k] or "none") for k, v in counts[d].items()}
            checks.need({k: v for k, v in have.items() if sum(v[0])} == made, f"{day} {tag} {measure} {d}: the base counts are not the stored ones")
        mine_ex |= {(measure, d, pieces["trade"][t]) for d in ("up", "down") for t in exceptions[d]}
        a = dict(value=value, exceptions={measure: exceptions})
        moved = {}
        for d in ("up", "down"):
            _rows, o = rc.second_pieces(pieces, parts, value, third, exceptions, d, frozenset())
            top = o["ordered"][0]
            want = receipt["best_second_piece"][measure][d]
            checks.need((top["reading"], top["moved"]) == (want["reading"], want["moved"]), f"{day} {tag} {measure} {d}: the best second piece is not the stored one: {top} against {want}")
            checks.need(o["unexplained_after_the_best"] == receipt["unexplained_after_the_best_second_piece"][measure][d], f"{day} {tag} {measure} {d}: the unexplained count is not the stored one")
            keep = {k: pieces[k] for k in list(rc.TRADE_FIELDS) + parts + [top["reading"]]}
            by = rpc.moved_by(keep, parts, a, measure, d)
            checks.need(sum(1 for t in by if top["reading"] in by[t]) == top["moved"], f"{day} {tag} {measure} {d}: the trades moved are not as many as the count")
            moved.update({t: top["reading"] in by[t] for t in by})
            best[(measure, d)] = top["reading"]
        ex = {t for d in ("up", "down") for t in exceptions[d]}
        lines = []
        for t in range(n):
            d = pieces["direction"][t]
            ln = lean[d][value[t]]
            lines.append((value[t], ln or "none", place_word(pieces[key][t], ln, moved.get(t, False), t in ex)))
        out[measure] = lines
    checks.need(mine_ex == stored_ex, f"{day} {tag}: the exceptions are not the stored ones ({len(mine_ex)} against {len(stored_ex)})")
    return out, parts, best


def prebirth_lines(rows_root, day):
    f = Path(rows_root) / refuse(day) / "afterwards" / "prebirth" / f"research-prebirth-trades-{day}.csv"
    return _csv_rows(f)


def st03_stack(rows_root, day, trades):
    """ST-03: the base is the dipole's side at the tick before the start; a case is in the stored unexplained list."""
    day = refuse(day)
    rows = prebirth_lines(rows_root, day)
    checks.need([int(r["trade"]) for r in rows] == trades, f"{day}: the pre-birth lines are not the same trades in the same order")
    P = dict(trade=trades, direction=[r["direction"] for r in rows], third=[r["third_by_seconds"] for r in rows],
             third_by_ticks=[r["third_by_ticks"] for r in rows], third_by_tape_trades=[r["third_by_tape_trades"] for r in rows])
    P[rpc.BASE] = [r[rpc.BASE] for r in rows]
    folder = Path(rows_root) / day / "afterwards" / "prebirth-combine"
    base = [r for r in _csv_rows(folder / "research-prebirth-combine-base.csv") if r["trade_day"] == day]
    exc = {(r["length_measure"], r["direction"], int(r["trade"])) for r in _csv_rows(folder / "research-prebirth-combine-exceptions.csv") if r["trade_day"] == day}
    un = {(r["length_measure"], r["direction"], int(r["trade"])): r["still_unexplained"] for r in _csv_rows(folder / "research-prebirth-combine-unexplained.csv")
          if r["trade_day"] == day}
    checks.need(set(un) == exc, f"{day}: the unexplained list is not one line for each exception")
    out, mine = {}, set()
    for measure, key in rc.MEASURES:
        value, _third, counts, lean, exceptions, _s = rc.base_findings(P, [rpc.BASE], key)
        for d in ("up", "down"):
            have = {r["base_value"]: ([int(r[w]) for w in rc.THIRDS], r["lean"]) for r in base if r["direction"] == d and r["length_measure"] == measure}
            made = {k: (v, lean[d][k] or "none") for k, v in counts[d].items()}
            checks.need(have == made, f"{day} ST-03 {measure} {d}: the base counts are not the stored ones: {have} against {made}")
        ex = {t for d in ("up", "down") for t in exceptions[d]}
        mine |= {(measure, P["direction"][t], trades[t]) for t in ex}
        lines = []
        for t in range(len(trades)):
            ln = lean[P["direction"][t]][value[t]]
            word = place_word(P[key][t], ln, False, t in ex)
            if t in ex:
                word = UNEXPLAINED if un[(measure, P["direction"][t], trades[t])] == "yes" else EXPLAINED_03
            lines.append((value[t], ln or "none", word))
        out[measure] = lines
    checks.need(mine == exc, f"{day} ST-03: the exceptions are not the stored ones")
    return out


def marks_table(rows_root, day):
    return pq.read_table(_combine(rows_root, day, f"research-combine-marks-{day}.parquet")).to_pydict()


ST02_RESULTS = {"program": (rc.PROGRAM_RESULT, ("ended", "open")), "quote": (rc.QUOTE_RESULT, ("with", "against"))}
NO_RESULT = "no result: the quote had no next change"


def st02_marks(rows_root, day):
    """The stored marks at 200 ticks by direction, the base of three's parts (the stored take file's own names) and the stored takes."""
    day = refuse(day)
    marks = marks_table(rows_root, day)
    receipt = json.loads(_combine(rows_root, day, f"research-combine-marks-RECEIPT-{day}.json").read_text())
    left = receipt["trades_left_out_of_a_mark"][str(MARK)]
    checks.need(all(v == 0 for d in left.values() for v in d.values()), f"{day}: trades left out of the mark are not identified by the stored marks: {left}")
    takes = json.loads(_combine(rows_root, day, f"research-combine-take-{day}.json").read_text())["takes"]
    parts = next(t["base"] for t in takes if t["base_text"] == "dipole & bid run & CX03")        # the stored file's own names: the stored marks were made by an earlier program
    checks.need(all(p in marks for p in parts), f"{day}: a base reading of the stored take is not in the stored marks")
    subs = {}
    for d in ("up", "down"):
        idx = [i for i in range(len(marks["trade"])) if marks["mark"][i] == MARK and marks["direction"][i] == d]
        subs[d] = {k: [v[i] for i in idx] for k, v in marks.items()}
    return subs, parts, takes


def st02_words(sub, parts, key, words):
    """trade -> (cell, the result word the cell leans to, the trade's result, right | wrong | tie | no result), by the kept combine_take at depth 0, and the take."""
    take = rc.combine_take(sub, key, words, parts, set(), 0)
    lean = rc._lean_cells(take["depths"][0]["cells"])
    out = {}
    for i in range(len(sub["trade"])):
        cell = tuple(sub[p][i] for p in parts)
        res = sub[key][i]
        code = lean.get(cell, 2)
        word = NO_RESULT if res not in words else TIE if code == 2 else RIGHT if res == words[code] else WRONG
        out[sub["trade"][i]] = (" & ".join(cell), "a tie" if code == 2 else words[code], res, word)
    return out, take


def st02_stack(rows_root, day, trades, onset):
    """ST-02: at the mark, the base of three (the dipole's side, the bid's run direction, CX03), right or wrong for the stored program (ended by twice the mark, or still open) and,
    in its own column, for the quote's next change. Returns ({result: lines}, the stored counts by direction)."""
    day = refuse(day)
    subs, parts, takes = st02_marks(rows_root, day)
    at = {t: i for i, t in enumerate(trades)}
    lines, counts = {}, {}
    for name, (key, words) in ST02_RESULTS.items():
        out, counts[name] = {}, {}
        for d in ("up", "down"):
            sub = subs[d]
            checks.need(all(p == onset[at[t]] for t, p in zip(sub["trade"], sub["onset_position_on_tape"])), f"{day}: a mark's trade is not at its start position")
            mine, take = st02_words(sub, parts, key, words)
            stored = [t for t in takes if t["mark"] == MARK and t["direction"] == d and t["base_text"] == "dipole & bid run & CX03" and t["result"] == key]
            checks.need(len(stored) == 1, f"{day} {d}: no one stored take")
            a, b = take["depths"][0], stored[0]["depths"][0]
            checks.need((a["right"], a["wrong"], sorted(a["cells"])) == (b["right"], b["wrong"], sorted(b["cells"])), f"{day} {d} {name}: ST-02's cells are not the stored ones")
            counts[name][d] = dict(right=a["right"], rows=take["rows"])
            said = [v[3] for v in mine.values()]                # a tie cell has no right side: the stored count takes half of its rows as right
            checks.need(said.count(RIGHT) + said.count(TIE) // 2 == a["right"], f"{day} {d} {name}: the trades put right are not the stored count {a['right']}")
            out.update(mine)
        lines[name] = [out.get(t, ("", "", "", NO_PLACE)) for t in trades]
    up = counts["program"]["up"]
    checks.need((up["right"], up["rows"]) == PROGRAM_ENTRY[day], f"{day}: the program's count is not the entry's: {up}")
    return lines, counts


def quote_differs(rows_root, day):
    """The stored marks' own count of the quote's next change for the base of three (ups and downs), beside the entry's."""
    takes = json.loads(_combine(rows_root, day, f"research-combine-take-{day}.json").read_text())["takes"]
    marks = marks_table(rows_root, day)
    cx03 = next(k for k in marks if "CX03" in k and k.endswith(rc.REL))
    out = []
    for d in ("up", "down"):
        t = [t for t in takes if t["mark"] == MARK and t["direction"] == d and t["base_text"] == "dipole & bid run & CX03" and t["result"] == rc.QUOTE_RESULT][0]
        c = collections.Counter(marks[cx03][i] for i in range(len(marks["trade"])) if marks["mark"][i] == MARK and marks["direction"][i] == d)
        out.append(dict(trade_day=day, direction=d, entry_right=QUOTE_ENTRY[day] if d == "up" else "", stored_marks_right=t["depths"][0]["right"], rows=t["rows"],
                        cx03_relative_readings_at_the_mark=" | ".join(f"{k} {v}" for k, v in sorted(c.items()))))
    return out


def cases_of(st01, st02, st03):
    which = [n for n, w, v in (("ST-01", UNEXPLAINED, st01), ("ST-02", WRONG, st02), ("ST-03", UNEXPLAINED, st03)) if v == w]
    if not which:
        return "none"
    if len(which) == 3:
        return "all three"
    return " and ".join(which) + (" only" if len(which) == 1 else "")


WHICH = ("none", "ST-01 only", "ST-02 only", "ST-03 only", "ST-01 and ST-02", "ST-01 and ST-03", "ST-02 and ST-03", "all three")


def together(day, lines):
    out = []
    for result, measure in ((r, m) for r in ST02_RESULTS for m, _k in rc.MEASURES):
        for d in ("up", "down", "both directions"):
            c = collections.Counter()
            for ln in lines:
                if d != "both directions" and ln["direction"] != d:
                    continue
                word = ln[f"st02_{result}_word"]
                w = cases_of(ln[f"st01_{measure}_place"], word, ln[f"st03_{measure}_place"])
                c[(w, {NO_PLACE: "no place", TIE: "a tie", NO_RESULT: "no result"}.get(word, "has a place"))] += 1
            for w in WHICH:
                for p in ("has a place", "no place", "a tie", "no result"):
                    if p == "no place" and ("ST-02" in w or w == "all three") or p in ("a tie", "no result") and not c[(w, p)]:
                        continue
                    out.append(dict(trade_day=day, st02_result=result, length_measure=measure, direction=d, a_case_of=w, st02_at_200_ticks=p, trades=c[(w, p)]))
    return out


def n03_beside_st01(day, lines):
    out = []
    for measure, _k in rc.MEASURES:
        for d in ("up", "down", "both directions"):
            c = collections.Counter((ln[f"n03_{measure}_place"], ln[f"st01_{measure}_place"]) for ln in lines if d == "both directions" or ln["direction"] == d)
            for (a, b), n in sorted(c.items()):
                out.append(dict(trade_day=day, length_measure=measure, direction=d, n03_place=a, st01_place=b, trades=n))
    return out


def day_lines(rows_root, day):
    day = refuse(day)
    pieces = stored_pieces(rows_root, day)
    trades = pieces["trade"]
    n03, _p, best_n = combine_stack(rows_root, day, pieces, ST_TAGS["n03"])
    st01, _p, best_1 = combine_stack(rows_root, day, pieces, ST_TAGS["st01"])
    st03 = st03_stack(rows_root, day, trades)
    st02, st02_counts = st02_stack(rows_root, day, trades, pieces["onset_position_on_tape"])
    lines = []
    for t in range(len(trades)):
        ln = {k: pieces[k][t] for k in ("trade", "side", "direction", "kind_of_ending", "onset_position_on_tape", "length_ticks", "third_by_ticks", "length_tape_trades",
                                        "third_by_tape_trades", "length_seconds", "third")}
        ln = dict(trade_day=day, **ln)
        ln["third_by_seconds"] = ln.pop("third")
        for name, st in (("n03", n03), ("st01", st01), ("st03", st03)):
            for m, _k in rc.MEASURES:
                ln[f"{name}_{m}_cell"], ln[f"{name}_{m}_lean"], ln[f"{name}_{m}_place"] = st[m][t]
        ln["st02_cell"], ln["st02_cell_leans_to"], ln["st02_program_result"], ln["st02_program_word"] = st02["program"][t]
        _cell, ln["st02_quote_cell_leans_to"], ln["st02_quote_result"], ln["st02_quote_word"] = st02["quote"][t]
        lines.append(ln)
    for name, best in (("n03", best_n), ("st01", best_1)):
        for ln in lines:
            for m, _k in rc.MEASURES:
                ln[f"{name}_{m}_best_second_piece"] = best[(m, ln["direction"])]
    return lines, st02_counts


def columns_file(fields):
    """When each column's value is known: at the start tick, at the 200th tick, or only afterwards."""
    out = []
    for f in fields:
        if f in ("trade_day", "trade", "side", "direction", "onset_position_on_tape"):
            k = "at the start tick"
        elif f in ("kind_of_ending",) or f.startswith(("length_", "third_")):
            k = "only afterwards"
        elif f.startswith(("n03_", "st03_")) and f.endswith("_cell"):
            k = "at the start tick" if f.startswith("n03_") else "at the tick before the start"
        elif f == "st02_cell":
            k = "at the 200th tick after the start"
        elif f.startswith("st01_") and f.endswith("_cell"):
            k = "only afterwards (the tape's speed word is placed among the whole trade day's trades)"
        else:
            k = "only afterwards (the lean is counted over the whole trade day; the trade's place needs its length or its result)"
        out.append(dict(column=f, known=k))
    return out


def _write(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


READ_FIRST_A = """READ FIRST (research-cases, Part A). PROVISIONAL AND GROSS; each trade day its own; nothing pooled, averaged or ranked.
1. A CASE: for ST-01, N-03 and ST-03 a trade still unexplained; for ST-02 a trade the base of three puts on the wrong side (for the stored program, and in its own column for the quote's next change).
2. THE BASE OF THREE COUNTS AS A BASE OF TWO IN THE STORED MARKS: CX03 reads `none` at 200 ticks on every line of the three trade days but one (2023-10-17, down, `other`), so the dipole's side and the
   bid's run direction make the cells.
3. THE ENTRY'S COUNTS OF ST-02 (285 of 466, 288 of 502, 262 of 446) ARE OF THE UPS. The quote's next change is filled from the stored marks (284, 308, 248 for the ups); the entry's 281 | 306 | 242
   are not met by them (research-cases-st02-quote-differs.csv).
4. When each column's value is known: research-cases-columns.csv.
"""


def part_a(days, rows_root, out):
    days = [refuse(d) for d in days]
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    made, all_together, all_n03, differs = {}, [], [], []
    for d in days:
        lines, _counts = day_lines(rows_root, d)
        made[f"research-cases-{d}.csv"] = _write(out / f"research-cases-{d}.csv", lines)
        all_together += together(d, lines)
        all_n03 += n03_beside_st01(d, lines)
        differs += quote_differs(rows_root, d)
        made["research-cases-columns.csv"] = _write(out / "research-cases-columns.csv", columns_file(list(lines[0])))
    for name, rows in (("research-cases-together.csv", all_together), ("research-cases-n03-beside-st01.csv", all_n03),
                       ("research-cases-st02-quote-differs.csv", differs)):
        made[name] = _write(out / name, rows)
    (out / "research-cases-READ-FIRST.txt").write_text(READ_FIRST_A)
    return made


# ====================================================================================================================== PART B
# THE LAYERS OF L1 (read at the START tick) LAID ON THE CASES, with the readings of the trade before and of what came after, the same laying on results slid along in time beside it,
# and ST-03's cases UP against DOWN. The readings and their thirds are research_layers_laid's own (`Day`, `Readings`, `counts_amount`, `counts_word`, `compare`, `agree`).
SHORT_IN_LONG = "a short trade in a cell that leans long"
LONG_IN_SHORT = "a long trade in a cell that leans short"
WRONG_ENDED = "wrong: the trade's result is the first word, its cell leans to the second"
WRONG_OTHER = "wrong: the trade's result is the second word, its cell leans to the first"
CASE, EXPLAINED, WITH, OTHER = "case", "explained", "with", "other"
POPS = (CASE, EXPLAINED, WITH, OTHER)
COMPARISONS = (("case against explained", CASE, EXPLAINED), ("case against with", CASE, WITH))
STACKS = ("n03", "st01", "st03", "st02program", "st02quote")
CODE_VALUES = (1, -1, 0, 9, 7)
KNOWN_L1 = "the reading at the start tick; the placing of an amount in thirds among the trade day's trades: only afterwards"
AT_TICK, AFTER = "known at the start tick", "known only afterwards"
STACK_PIECE = {"st01": {"span last_20s | tape trades": "ST-01's own piece by another name: the tape's speed (the trades in the last 20 seconds at the start read)"}}
UPDOWN_PIECE = {"trade_side": "the direction itself"}
CLASS_LAID = "laid and counted once"
CLASS_STACKING = "named by a set-aside rule of the stacking (a moment, the clock or calendar, a place on the tape, a key): laid, counted apart"
CLASS_SAME = "another reading's own fact again (same_fact_as): laid, not counted"
CLASS_PIECE = "the stack's own piece by another name: laid, not counted for this stack"


def extra_readings(rows_root, day, D):
    """{name: (when known, words over the day's trades)}: the trade before (research_prebirth_combine's own pieces), and what came after."""
    out = {}
    for name, col in D.P.items():
        if name.startswith("trade before | "):
            afterwards = "third by " in name or "the gap to this start" in name
            out[name] = (AFTER if afterwards else AT_TICK, [str(x) for x in col])
    trades = [int(t) for t in D.P["trade"]]
    n = len(trades)
    lines = [dict(onset_position_on_tape=D.P["onset_position_on_tape"][i], side=D.P["side"][i], trade=trades[i], direction=D.P["direction"][i]) for i in range(n)]
    for key, col in rpc.quote_results(refuse(day), lines, rows_root).items():
        out["after | " + key[len("result: "):]] = (AFTER, col)
    out["after | this trade's kind of ending"] = (AFTER, [str(x) for x in D.P["kind_of_ending"]])
    nxt = {"the trade after | its direction": [D.P["direction"][i + 1] if i + 1 < n else "none" for i in range(n)],
           "the trade after | its side compared with this trade's": [("same" if D.P["side"][i + 1] == D.P["side"][i] else "other") if i + 1 < n else "none" for i in range(n)],
           "the trade after | its kind of ending": [D.P["kind_of_ending"][i + 1] if i + 1 < n else "none" for i in range(n)]}
    for m, key in (("ticks", "third_by_ticks"), ("tape trades", "third_by_tape_trades"), ("seconds", "third")):
        nxt[f"the trade after | its third by {m}"] = [D.P[key][i + 1] if i + 1 < n else "none" for i in range(n)]
    for k, v in nxt.items():
        out[k] = (AFTER, [str(x) for x in v])
    return out


class Layers:
    """The days, L1's readings as codes (research_layers_laid), with the trade-before and after readings as word readings beside them, and the flat list of (reading, value) lines."""

    def __init__(self, rows_root, layers, days=DAYS):
        checks.need(tuple(days) == DAYS, "the laying is made on the three research trade days together (the pairs)")
        self.days = {d: lay.Day(rows_root, layers, refuse(d)) for d in DAYS}
        for d in DAYS:
            checks.need(bool(self.days[d].has.all()), f"{d}: a trade has no L1 line (a part run of L1)")
        R = self.R = lay.Readings(self.days)
        self.known = {n: KNOWN_L1 for n in R.names}
        extra = {d: extra_readings(rows_root, d, self.days[d]) for d in DAYS}
        names = list(extra[DAYS[0]])
        checks.need(all(list(extra[d]) == names for d in DAYS), "the trade days do not have the same extra readings")
        cols = {d: np.zeros((self.days[d].N, len(names)), np.uint16) for d in DAYS}
        for j, n in enumerate(names):
            R.labels[n] = ["none"] + sorted({x for d in DAYS for x in extra[d][n][1] if x != "none"})
            number = {v: i for i, v in enumerate(R.labels[n])}
            for d in DAYS:
                cols[d][:, j] = [number[x] for x in extra[d][n][1]]
            self.known[n] = extra[DAYS[0]][n][0]
        for d in DAYS:
            R.W[d] = np.hstack([R.W[d], cols[d]])
        R.word = R.word + names
        R.names = R.amount + R.word
        lines = [(n, "amount", v) for n in R.amount for v in lay.AMOUNT_LABELS] + [(n, "word", v) for n in R.word for v in R.labels[n]]
        self.lines = lines
        self.reading_of_line = np.array([i for i, n in enumerate(R.amount) for _v in lay.AMOUNT_LABELS]
                                        + [len(R.amount) + j for j, n in enumerate(R.word) for _v in R.labels[n]], np.int32)

    def counts(self, day, idx, amounts=None):
        R = self.R
        codes = R.A if amounts is None else amounts
        a = lay.counts_amount(codes[day], idx).T.ravel()
        w = lay.counts_word(R.W[day], idx, [R.labels[n] for n in R.word])
        return np.concatenate([a] + w).astype(np.int16)

    def classes(self, stack):
        """For each value line its class of counting for a stack (a number into CLASS names)."""
        piece = dict(STACK_PIECE.get(stack, {}))
        same = self.R.same_fact_as
        piece.update({n: "the same fact as " + o for n, o in same.items() if o in piece})
        names = [CLASS_PIECE if n in piece else CLASS_SAME if n in same else CLASS_STACKING if ls.set_aside_rule(n) else CLASS_LAID for n in self.R.names]
        return np.array(names, object)[self.reading_of_line]


# -- the trades' places, real and on slid results ---------------------------------------------------------------------------------------------------------------------
def combine_pops(pieces, parts, thirds=None):
    """The cells, leans and populations of a base of `afterwards/combine/` by the kept functions, on the stored results or on slid thirds ({measure: codes over the trades})."""
    if thirds is not None:
        pieces = dict(pieces, **{key: [rc.THIRDS[c] for c in thirds[m]] for m, key in rc.MEASURES})
    out = {}
    for measure, key in rc.MEASURES:
        value, third, _counts, lean, exceptions, _s = rc.base_findings(pieces, parts, key)
        a = dict(value=value, exceptions={measure: exceptions})
        moved = {}
        for d in ("up", "down"):
            _rows, o = rc.second_pieces(pieces, parts, value, third, exceptions, d, frozenset())
            if o["ordered"]:
                best = o["ordered"][0]["reading"]
                keep = {k: pieces[k] for k in list(rc.TRADE_FIELDS) + parts + [best]}
                by = rpc.moved_by(keep, parts, a, measure, d)
                moved.update({t: best in by[t] for t in by})
        ex = {t for d in ("up", "down") for t in exceptions[d]}
        cells, leans, pops = [], [], []
        for t in range(len(value)):
            ln = lean[pieces["direction"][t]][value[t]]
            cells.append(value[t])
            leans.append(ln or "none")
            pops.append(OTHER if pieces[key][t] == "middle" else (EXPLAINED if moved.get(t) else CASE) if t in ex else WITH if ln else OTHER)
        out[measure] = (cells, leans, pops)
    return out


def st03_pops(days, thirds, scratch, every_reading=False):
    """ST-03 on slid thirds ({day: {measure: codes}}), by research_prebirth_combine's own steps: the base, the second pieces, the six pairs, the pieces that lean the same way on all six,
    and the exceptions none of those move. THE STORED LIST WAS MADE WHEN `lay_order` LAID ONLY EACH TRADE DAY'S FIRST TWENTY SECOND PIECES AND THE 32 BLOCK (an order file with no `ordered_cells`), so the same
    is done here: with the stored results this gives the stored unexplained list (checked), and slid results are read by the same procedure. `every_reading=True` lays every reading, as the program
    lays today; it gives fewer unexplained and is not the stored list."""
    pieces = {}
    for d in DAYS:
        P = days[d].P
        pieces[d] = dict(P, **{key: [rc.THIRDS[c] for c in thirds[d][m]] for m, key in rc.MEASURES})
    an = {d: rpc.analyse(pieces[d], [rpc.BASE]) for d in DAYS}
    folders = {d: Path(scratch) / d for d in DAYS}
    for d in DAYS:
        rpc.write_order_json(folders[d], d, rpc.TAG, [rpc.BASE], an[d])
        if not every_reading:
            f = folders[d] / f"research-combine-order-{rpc.TAG}-{d}.json"
            j = json.loads(f.read_text())
            for by_measure in j["order"].values():
                for o in by_measure.values():
                    del o["ordered_cells"]
            f.write_text(json.dumps(j))
    by, _cells = rpc.six_pairs(rpc.lay(pieces, an, folders, [rpc.BASE], rpc.TAG))
    qual = {key: rpc.qualifies(pairs) for key, pairs in by.items()}
    out = {}
    for d in DAYS:
        out[d] = {}
        for measure, key in rc.MEASURES:
            value, _th, _c, lean, exceptions, _s = rc.base_findings(pieces[d], [rpc.BASE], key)
            moved = {}
            for dr in ("up", "down"):
                mv = rpc.moved_by(pieces[d], [rpc.BASE], an[d], measure, dr)
                moved.update({t: any(qual.get((measure, dr, x)) for x in mv[t]) for t in mv})
            ex = {t for dr in ("up", "down") for t in exceptions[dr]}
            cells, leans, pops = [], [], []
            for t in range(len(value)):
                ln = lean[pieces[d]["direction"][t]][value[t]]
                cells.append(value[t])
                leans.append(ln or "none")
                pops.append(OTHER if pieces[d][key][t] == "middle" else (EXPLAINED if moved.get(t) else CASE) if t in ex else WITH if ln else OTHER)
            out[d][measure] = (cells, leans, pops)
    return out


def st02_pops(rows_root, day, trades, share=None):
    """{result: (cells, the word each cell leans to, populations)} over the trades; `share`: the results at the mark slid along in trade order within the direction."""
    subs, parts, _takes = st02_marks(rows_root, day)
    at = {t: i for i, t in enumerate(trades)}
    out = {}
    for name, (key, words) in ST02_RESULTS.items():
        cells, leans, pops = [""] * len(trades), [""] * len(trades), [OTHER] * len(trades)
        results = [""] * len(trades)
        for d in ("up", "down"):
            sub = dict(subs[d])
            if share is not None:
                order = np.argsort(np.array(sub["trade"]), kind="stable")
                col = np.array(sub[key], object)
                col[order] = np.roll(col[order], max(int(len(order) * share), 1))
                sub[key] = col.tolist()
            mine, _take = st02_words(sub, parts, key, words)
            for t, (cell, leans_to, res, word) in mine.items():
                i = at[t]
                cells[i], leans[i], results[i] = cell, leans_to, res
                pops[i] = CASE if word == WRONG else WITH if word == RIGHT else OTHER
        out[name] = (cells, leans, pops, results)
    return out


# -- the groups -----------------------------------------------------------------------------------------------------------------------------------------------------
def groups_of(stack, direction, cells, leans, pops, results=None):
    """{(level, direction, key): {population: indexes}} of one trade day: inside each base cell, and by the two kinds of case (or, for ST-02, by direction and by the two kinds of wrong)."""
    direction, cells, leans, pops = (np.array(x, object) for x in (direction, cells, leans, pops))
    out = {}

    def put(key, mask_by_pop):
        out[key] = {p: np.nonzero(m)[0] for p, m in mask_by_pop.items()}

    st02 = stack.startswith("st02")
    for d in ("up", "down"):
        here = direction == d
        for v in sorted({c for c, m in zip(cells, here) if m and c != ""}):
            put(("base cell", d, v), {p: here & (cells == v) & (pops == p) for p in POPS})
        if not st02:
            for kind, ln in ((SHORT_IN_LONG, "longest"), (LONG_IN_SHORT, "shortest")):
                put(("kind of case", d, kind), {p: here & (leans == ln) & (pops == p) for p in POPS})
        else:
            words = ST02_RESULTS[stack[4:]][1]
            res = np.array(results, object)
            put(("direction", d, "all with a place; `other` is no place at 200 ticks"), {p: here & (pops == p) for p in POPS})
            for kind, leans_to, was in ((WRONG_ENDED, words[1], words[0]), (WRONG_OTHER, words[0], words[1])):
                put(("kind of case", d, kind), {CASE: here & (pops == CASE) & (leans == leans_to) & (res == was), WITH: here & (pops == WITH) & (leans == leans_to),
                                                EXPLAINED: here & np.zeros(len(pops), bool), OTHER: here & np.zeros(len(pops), bool)})
    return out


def lean_of_group(leans, idx_all):
    return " | ".join(sorted({str(leans[i]) for i in idx_all}))


# -- the laying of one stack and measure ------------------------------------------------------------------------------------------------------------------------------
def lay_groups(L, per_day, only_groups=None):
    """per_day[d] = groups_of(...). Yields (group key, {population: {day: counts over the value lines}}, {population: {day: size}}), the same groups on every trade day."""
    keys = sorted({k for d in DAYS for k in per_day[d]})
    if only_groups is not None:
        keys = keys[:only_groups]
    empty = np.zeros(0, int)
    for k in keys:
        counts, sizes = {}, {}
        for p in POPS:
            idx = {d: per_day[d].get(k, {}).get(p, empty) for d in DAYS}
            counts[p] = {d: L.counts(d, idx[d]) for d in DAYS}
            sizes[p] = {d: len(idx[d]) for d in DAYS}
        yield k, counts, sizes


def codes_of(counts, sizes):
    """{comparison: ({day: code}, {(found, here): agree})} by research_layers_laid's own compare and agree."""
    out = {}
    for name, a, b in COMPARISONS:
        code = {d: lay.compare(counts[a][d], counts[b][d], sizes[a][d], sizes[b][d]) for d in DAYS}
        out[name] = (code, {(x, y): lay.agree(code[x], code[y]) for x, y in lay.PAIRS})
    return out


def count_codes(codes, classes, head):
    """For one group: how many value lines of each class have each code (a day or a pair of trade days)."""
    rows = []
    for name, (code, agreement) in codes.items():
        for cls in (CLASS_LAID, CLASS_STACKING):
            mask = classes == cls
            for where, c in [(d, code[d]) for d in DAYS] + [(f"found {x} here {y}", agreement[(x, y)]) for x, y in lay.PAIRS]:
                row = dict(head, comparison=name, reading_class=cls, day_or_pair=where)
                c = c[mask]
                for v in CODE_VALUES:
                    row[f"value_lines_coded_{v}"] = int((c == v).sum())
                rows.append(row)
    return rows


def layer_table(group_id, counts, codes):
    n = len(codes["case against with"][0][DAYS[0]])
    t = {"group_id": np.full(n, group_id, np.int32), "value_id": np.arange(n, dtype=np.int32)}
    for p in POPS:
        for d in DAYS:
            t[f"n_{p}_{d}"] = counts[p][d]
    for name, (code, agreement) in codes.items():
        short = name.split()[-1]
        for d in DAYS:
            t[f"code_{short}_{d}"] = code[d]
        for x, y in lay.PAIRS:
            t[f"found_{x}_here_{y}_{short}"] = agreement[(x, y)]
    return pa.table(t)


class Writers:
    def __init__(self, out):
        self.out, self.w, self.rows = Path(out), {}, collections.Counter()

    def add(self, name, table):
        if name not in self.w:
            self.w[name] = pq.ParquetWriter(self.out / name, table.schema, compression="zstd")
        self.w[name].write_table(table)
        self.rows[name] += table.num_rows

    def close(self):
        for w in self.w.values():
            w.close()


def updown(L, pops_st03, writers, slide, counts_rows):
    """ST-03's cases, UP against DOWN, each trade day its own, with all trades up against down beside it (the amounts placed among all the day's trades, both directions together)."""
    for measure, _k in rc.MEASURES:
        counts, sizes = {}, {}
        for name, mask in (("case_up", ("up", True)), ("case_down", ("down", True)), ("all_up", ("up", False)), ("all_down", ("down", False))):
            idx = {}
            for d in DAYS:
                D = L.days[d]
                m = D.direction == mask[0]
                if mask[1]:
                    m = m & (np.array(pops_st03[d][measure][2], object) == CASE)
                idx[d] = np.nonzero(m)[0]
            counts[name] = {d: L.counts(d, idx[d], L.R.Aall) for d in DAYS}
            sizes[name] = {d: len(idx[d]) for d in DAYS}
        codes = {}
        for name, a, b in (("among the cases, up against down", "case_up", "case_down"), ("among all trades, up against down", "all_up", "all_down")):
            code = {d: lay.compare(counts[a][d], counts[b][d], sizes[a][d], sizes[b][d]) for d in DAYS}
            codes[name] = (code, {(x, y): lay.agree(code[x], code[y]) for x, y in lay.PAIRS})
        classes = L.classes("st03")
        classes = np.where(np.isin(L.reading_of_line, [L.R.names.index(n) for n in UPDOWN_PIECE if n in L.R.names]), CLASS_PIECE, classes)
        counts_rows += count_codes(codes, classes, dict(slide=slide, stack="st03 up against down", length_measure=measure, level="up against down", direction="both", key="", group_id=""))
        if slide:
            continue
        n = len(L.lines)
        t = {"value_id": np.arange(n, dtype=np.int32)}
        for name in counts:
            for d in DAYS:
                t[f"n_{name}_{d}"] = counts[name][d]
                t[f"trades_{name}_{d}"] = np.full(n, sizes[name][d], np.int32)
        for name, (code, agreement) in codes.items():
            short = "cases" if name.startswith("among the cases") else "all"
            for d in DAYS:
                t[f"code_{short}_{d}"] = code[d]
            for x, y in lay.PAIRS:
                t[f"found_{x}_here_{y}_{short}"] = agreement[(x, y)]
        writers.add(f"research-cases-updown-{measure}.parquet", pa.table(t))


def real_pops(rows_root, L):
    """{stack: {day: {measure: (cells, leans, populations, results)}}} from Part A's own checked lines (st02: one measure, `at 200 ticks`)."""
    out = {s: {} for s in STACKS}
    for d in DAYS:
        lines, _c = day_lines(rows_root, d)
        checks.need([ln["trade"] for ln in lines] == [int(t) for t in L.days[d].P["trade"]], f"{d}: Part A's trades are not L1's trades in order")
        for stack in ("n03", "st01", "st03"):
            out[stack][d] = {}
            for measure, key in rc.MEASURES:
                pops = []
                for ln in lines:
                    w = ln[f"{stack}_{measure}_place"]
                    pops.append(CASE if w == UNEXPLAINED else EXPLAINED if w in (MOVED, EXPLAINED_03) else OTHER if w == MIDDLE else WITH if w == WITH_LEAN else OTHER)
                out[stack][d][measure] = ([ln[f"{stack}_{measure}_cell"] for ln in lines], [ln[f"{stack}_{measure}_lean"] for ln in lines], pops, None)
        trades = [ln["trade"] for ln in lines]
        for name, v in st02_pops(rows_root, d, trades).items():
            out["st02" + name][d] = {"at 200 ticks": v}
    return out


def slid_pops(rows_root, L, share, stacks, scratch):
    eng = lay.Engine(L.days, L.R, pd.DataFrame(columns=["cell_number"]))
    thirds = eng.slid_thirds(share)
    out = {}
    for stack in ("n03", "st01"):
        if stack in stacks:
            out[stack] = {}
            for d in DAYS:
                pieces = stored_pieces(rows_root, d)
                parts = json.loads(_combine(rows_root, d, f"research-combine-RECEIPT-{ST_TAGS[stack]}-{d}.json").read_text())["base_parts"]
                out[stack][d] = {m: v + (None,) for m, v in combine_pops(pieces, parts, thirds[d]).items()}
    if "st03" in stacks:
        got = st03_pops(L.days, thirds, scratch)
        out["st03"] = {d: {m: v + (None,) for m, v in got[d].items()} for d in DAYS}
    if any(s.startswith("st02") for s in stacks):
        for d in DAYS:
            v = st02_pops(rows_root, d, [int(t) for t in L.days[d].P["trade"]], share)
            for name in ST02_RESULTS:
                out.setdefault("st02" + name, {})[d] = {"at 200 ticks": v[name]}
    return out


READ_FIRST_B = """READ FIRST (research-cases-layers, Part B). PROVISIONAL AND GROSS; counts only; nothing pooled across trade days, averaged, ranked or picked; no reading is a rule or an option.
1. EVERY READING IS WHAT STOOD AT THE START TICK (L1), with the trade before (known at the tick except its placing in thirds) and what came after (known only afterwards): research-cases-values.csv says which.
   FOR ST-02 the readings stand at the START, not at the 200th tick; no layers file was made at the 200th tick.
2. An amount is placed in thirds among the trade day's trades of the direction (later trades included: the placing is known only afterwards); in the up-against-down tables among all the day's trades.
3. Populations: case | explained | with | other (`other`: the middle third and the trades whose cell has no lean; for ST-02 the trades with no place at 200 ticks, a tie or no result). Codes (research_layers_laid.CODES): 1 more of the first
   group have the value, -1 more of the second, 0 the same, 9 too few to say (either count under the floor of five), 7 a group with no trade. Pairs: agree of the two days' codes: 1 the same way, -1 the other.
4. A CASE and what explains it: ST-01 and N-03: an exception is explained when the best second piece moves it; ST-03: when a piece leaning the same way on all six pairs moves it; ST-02 has no explained.
5. research-cases-counts.csv: for every group, comparison and day or pair, how many value lines have each code, slide 0 the real results and slides 1.. the same laying on results moved along in time order
   within the direction (the base's leans, exceptions, second pieces and, for ST-03, the six pairs made again on the slid results). A count that comes out as often slid as real tells nothing.
6. reading classes: a reading another reading's own fact again is laid and not counted; a stack's own piece by another name is laid and not counted for that stack; a reading the stacking's rules name
   (a moment, the clock or calendar, a place, a key) is laid and counted apart.
"""


def part_b(rows_root, layers, out, stacks=STACKS, measures=None, slides=3, only_groups=None, scratch=None):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    checks.need(set(stacks) <= set(STACKS), f"not stacks: {stacks}")
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(scratch or out / "scratch")
    took = {}
    start = time.monotonic()
    L = Layers(rows_root, layers)
    took["readings"] = round(time.monotonic() - start, 1)
    writers = Writers(out)
    groups_rows, counts_rows = [], []
    group_id = 0
    shares = [None] + [k / (slides + 1) for k in range(1, slides + 1)]
    for s, share in enumerate(shares):
        start = time.monotonic()
        pops = real_pops(rows_root, L) if share is None else slid_pops(rows_root, L, share, stacks, scratch / f"slide{s}")
        for stack in stacks:
            meas = ["at 200 ticks"] if stack.startswith("st02") else [m for m, _k in rc.MEASURES if measures is None or m in measures]
            for measure in meas:
                per_day = {d: groups_of(stack, L.days[d].direction, *pops[stack][d][measure]) for d in DAYS}
                classes = L.classes(stack)
                for key, counts, sizes in lay_groups(L, per_day, only_groups):
                    codes = codes_of(counts, sizes)
                    level, direction, k = key
                    head = dict(slide=s, stack=stack, length_measure=measure, level=level, direction=direction, key=k, group_id="")
                    if not s:
                        head["group_id"] = group_id
                        row = dict(group_id=group_id, stack=stack, length_measure=measure, level=level, direction=direction, key=k)
                        for d in DAYS:
                            row[f"lean_{d}"] = lean_of_group(pops[stack][d][measure][1], np.concatenate([per_day[d].get(key, {}).get(p, np.zeros(0, int)) for p in POPS]))
                            for p in POPS:
                                row[f"trades_{p}_{d}"] = sizes[p][d]
                        groups_rows.append(row)
                        writers.add(f"research-cases-layers-{stack}-{measure.replace(' ', '_')}.parquet", layer_table(group_id, counts, codes))
                        group_id += 1
                    counts_rows += count_codes(codes, classes, head)
        if "st03" in stacks and measures is None and only_groups is None:
            updown(L, pops["st03"], writers, s, counts_rows)
        took[f"slide {s}"] = round(time.monotonic() - start, 1)
    writers.close()
    shutil.rmtree(scratch, ignore_errors=True)                  # the order files of the slid ST-03 steps: work files, not outputs
    values = [dict(value_id=i, reading_number=int(L.reading_of_line[i]), reading=n, kind=k, value=v, known=L.known[n], same_fact_as=L.R.same_fact_as.get(n, ""),
                   named_by_a_stacking_rule=ls.set_aside_reason(n) or "", stack_piece=STACK_PIECE["st01"].get(n, "")) for i, (n, k, v) in enumerate(L.lines)]
    _write(out / "research-cases-values.csv", values)
    _write(out / "research-cases-groups.csv", groups_rows)
    _write(out / "research-cases-counts.csv", counts_rows)
    (out / "research-cases-layers-READ-FIRST.txt").write_text(READ_FIRST_B)
    receipt = dict(stacks=list(stacks), measures=measures, slides=slides, only_groups=only_groups, readings=len(L.R.names), amount_readings=len(L.R.amount), value_lines=len(L.lines),
                   groups=len(groups_rows), lines={**writers.rows, "research-cases-values.csv": len(values), "research-cases-groups.csv": len(groups_rows), "research-cases-counts.csv": len(counts_rows)},
                   seconds=took, peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / "research-cases-layers-receipt.json").write_text(json.dumps(receipt, indent=1))
    return receipt


# ====================================================================================================================== THE PLAN'S TABLE
# THE TRADES THE STACKS ALREADY CALL, AS A PLAN COULD TAKE THEM: a base's cell, its lean found on one trade day and tried on another (never on itself), from the stored files only.
LEANS = ("shortest", "longest")
PLAN_BASES = (("N-03 base at the start tick", "n03"), ("ST-01 base, tape speed word SO FAR (known at the tick)", "st01sofar"),
              ("ST-01 base, tape speed word as stored (placed among the whole trade day: only afterwards)", "st01stored"),
              ("ST-03 base just before the start (the last read before it)", "st03"), ("ST-02 base at 200 ticks, the program's result", "st02program"),
              ("ST-02 base at 200 ticks, the quote's next change", "st02quote"))
NEXT_QUOTE = {"bid": rpc.RESULTS[0][0], "ask": rpc.RESULTS[1][0]}
PLAN_FLOOR = 15
FLOORS = ("every cell", f"at least {PLAN_FLOOR} trades in the cell on each of the two other trade days")


def speed_so_far(direction, speed):
    """The tape's speed word placed among the trade day's trades of the same direction SO FAR (up to and including this start), by research_combine.value_thirds' own rule."""
    out = []
    for i in range(len(speed)):
        lines = [dict(direction=direction[j], trade=j) for j in range(i + 1) if direction[j] == direction[i]]
        words = rc.value_thirds(lines, [speed[j] for j in range(i + 1) if direction[j] == direction[i]], rc.SPEED_WORDS)
        out.append(words[-1])
    return out


def plan_day(rows_root, day):
    """One trade day's trades: {base: (direction, cell of each trade, {measure: result of each trade})}, the quote's own stored results of each trade, and the tape speed words."""
    day = refuse(day)
    pieces = stored_pieces(rows_root, day)
    trades = [int(t) for t in pieces["trade"]]
    direction = list(pieces["direction"])
    lengths = {m: list(pieces[key]) for m, key in rc.MEASURES}
    parts = {tag: json.loads(_combine(rows_root, day, f"research-combine-RECEIPT-{ST_TAGS[tag]}-{day}.json").read_text())["base_parts"] for tag in ("n03", "st01")}
    stored = list(pieces[rc.TAPE_SPEED])
    figure = list(pieces[rc.TAPE_SPEED + rc.FIGURE])
    lines = [dict(direction=direction[i], trade=trades[i]) for i in range(len(trades))]
    checks.need(rc.value_thirds(lines, figure, rc.SPEED_WORDS) == stored, f"{day}: the tape speed's words are not made again from the stored figure")
    sofar = speed_so_far(direction, figure)
    cells = lambda cols: [" & ".join(str(c[i]) for c in cols) for i in range(len(trades))]
    out = {"n03": (direction, cells([pieces[p] for p in parts["n03"]]), lengths),
           "st01stored": (direction, cells([pieces[p] for p in parts["st01"]]), lengths),
           "st01sofar": (direction, cells([sofar if p == rc.TAPE_SPEED else pieces[p] for p in parts["st01"]]), lengths)}
    pre = prebirth_lines(rows_root, day)
    checks.need([int(r["trade"]) for r in pre] == trades, f"{day}: the pre-birth lines are not the same trades in the same order")
    out["st03"] = (direction, [r[rpc.BASE] for r in pre], {m: [r[{"ticks": "third_by_ticks", "trades": "third_by_tape_trades", "seconds": "third_by_seconds"}[m]] for r in pre] for m, _k in rc.MEASURES})
    subs, base_parts, _takes = st02_marks(rows_root, day)
    two = [p for p in base_parts if "CX03" not in p]
    checks.need(len(two) == 2, f"{day}: the base of two is not two readings: {two}")
    at = {t: i for i, t in enumerate(trades)}
    for name, (key, _words) in ST02_RESULTS.items():
        cell, res = [""] * len(trades), [""] * len(trades)          # an empty cell: no place at the mark
        for d in ("up", "down"):
            for j, t in enumerate(subs[d]["trade"]):
                cell[at[t]] = " & ".join(str(subs[d][p][j]) for p in two)
                res[at[t]] = subs[d][key][j]
        out["st02" + name] = (direction, cell, {"at 200 ticks": res})
    # the quote's own, as stored: its next change from the start tick (each side of the book), and from each mark
    onset = [dict(onset_position_on_tape=int(p), side=pieces["side"][i], trade=trades[i], direction=direction[i]) for i, p in enumerate(pieces["onset_position_on_tape"])]
    got = rpc.quote_results(day, onset, rows_root)
    quote = {f"start_{side}": got[key] for side, key in NEXT_QUOTE.items()}
    marks = marks_table(rows_root, day)
    for mark in rc.MARKS:
        col = [""] * len(trades)
        for i, m in enumerate(marks["mark"]):
            if m == mark:
                col[at[marks["trade"][i]]] = marks[rc.QUOTE_RESULT][i]
        quote[f"mark_{mark}"] = col
    return out, quote, dict(stored=stored, sofar=sofar, direction=direction)


def words_of(base, measure):
    """The result words in the order (first, second), the word of no lean between them."""
    return (ST02_RESULTS[base[4:]][1] if base.startswith("st02") else LEANS)


def cell_counts(direction, cells, results, d):
    """{cell: Counter of results} over one trade day's trades of a direction; a trade with no cell (no place at the mark) is left out."""
    out = collections.defaultdict(collections.Counter)
    for i, c in enumerate(cells):
        if direction[i] == d and c != "":
            out[c][results[i]] += 1
    return out


def lean_of(base, measure, counted, cell=""):
    if base == "st03" and cell == "none":              # the stored ST-03 base states its lean for the dipole's own and other side; no side has none
        return "none"
    first, second = words_of(base, measure)
    return second if counted[second] > counted[first] else first if counted[first] > counted[second] else "none"


def plan_tables(days_data):
    """The large table (a line a pair of trade days, base, direction, measure, cell) and the small one (the trades of b a plan would take)."""
    large, small = [], []
    for label, base in PLAN_BASES:
        measures = ["at 200 ticks"] if base.startswith("st02") else [m for m, _k in rc.MEASURES]
        for measure in measures:
            first, second = words_of(base, measure)
            for d in ("up", "down"):
                count = {day: cell_counts(days_data[day][0][base][0], days_data[day][0][base][1], days_data[day][0][base][2][measure], d) for day in DAYS}
                for a, b in lay.PAIRS:
                    direction, cells, results = days_data[b][0][base]
                    quote = days_data[b][1]
                    for cell in sorted(set(count[a]) | set(count[b])):
                        on_a, on_b = count[a].get(cell, collections.Counter()), count[b].get(cell, collections.Counter())
                        lean = lean_of(base, measure, on_a, cell)
                        mine = [i for i, c in enumerate(cells) if direction[i] == d and c == cell]
                        other = first if lean == second else second
                        middle = len(mine) - on_b[first] - on_b[second]
                        row = dict(found_on=a, taken_on=b, base=label, direction=d, length_measure=measure, cell=cell, lean_on_a=lean,
                                   a_first_word=first, a_first=on_a[first], a_middle_or_no_result=sum(on_a.values()) - on_a[first] - on_a[second], a_second_word=second, a_second=on_a[second],
                                   b_trades=len(mine), b_first=on_b[first], b_middle_or_no_result=middle, b_second=on_b[second],
                                   b_with_a_lean=on_b[lean] if lean != "none" else "", b_against_a_lean=on_b[other] if lean != "none" else "")
                        for k, col in quote.items():
                            said = collections.Counter(col[i] for i in mine)
                            row[f"quote_{k}_with"], row[f"quote_{k}_against"] = said["with"], said["against"]
                        large.append(row)
                for b in DAYS:
                    direction, cells, results = days_data[b][0][base]
                    others = [x for x in DAYS if x != b]
                    all_b = [i for i in range(len(cells)) if direction[i] == d]
                    placed = [i for i in all_b if cells[i] != ""]
                    for floor_name, floor in zip(FLOORS, (1, PLAN_FLOOR)):
                        take = {}
                        for cell in set(cells[i] for i in placed):
                            on = [count[x].get(cell, collections.Counter()) for x in others]
                            leans = {lean_of(base, measure, c, cell) for c in on}
                            if len(leans) == 1 and "none" not in leans and all(sum(c.values()) >= floor for c in on):
                                take[cell] = leans.pop()
                        row = dict(taken_on=b, lean_found_on=" and ".join(others), base=label, direction=d, length_measure=measure, floor=floor_name, cells_taken=len(take),
                                   trades_taken=0, with_the_lean=0, middle_or_no_result=0, against_the_lean=0)
                        for w in (first, second):
                            row_w = [i for i in placed if take.get(cells[i]) == w]
                            row[f"taken_in_cells_leaning_{'first' if w == first else 'second'}"] = len(row_w)
                        for i in placed:
                            lean = take.get(cells[i])
                            if lean is None:
                                continue
                            row["trades_taken"] += 1
                            res = results[measure][i]
                            row["with_the_lean" if res == lean else "against_the_lean" if res in (first, second) else "middle_or_no_result"] += 1
                        total = collections.Counter(results[measure][i] for i in placed)
                        row.update(trades_skipped=len(placed) - row["trades_taken"], trades_with_no_place_at_the_mark=len(all_b) - len(placed), all_trades_of_the_direction=len(all_b),
                                   first_word=first, all_first=total[first], all_middle_or_no_result=len(placed) - total[first] - total[second], second_word=second, all_second=total[second])
                        small.append(row)
    return large, small


READ_FIRST_PLAN = """READ FIRST (research-cases-plan). PROVISIONAL AND GROSS. Counts only; each trade day its own; nothing pooled, averaged or ranked; no order, fill or decision is made; 2023-10-18 is refused.
1. A lean is found on one trade day and tried on another, never on itself. `b` may be an earlier trade day than `a` (date does not matter in research). The plan's table takes the trades of b in the cells
   whose lean is the SAME on BOTH other trade days, so the lean does not use b.
2. KNOWN AT THE TICK: the direction and the cell of N-03 and ST-01 so-far (at the start tick), of ST-03 (just before the start: the last read before it; `own` or `other` is against the trade's SIDE, so a plan can use it only from the start tick), of ST-02 (at 200 ticks, the base of two).
   ONLY AFTERWARDS: ST-01's tape speed word as stored (placed among the whole trade day); every result: a trade's length and its third, ended or open, the quote's next change.
3. RESULTS. N-03, ST-01, ST-03: the stored program's own length of the trade, in thirds among the day's trades of the direction: `with` = the third the cell leans to, `against` = the other end, the middle
   third apart. ST-02: the program ended by twice the mark or open; its own column of lines, the quote's next change from the mark with or against the trade (`middle`: the quote had no next change).
4. THE QUOTE'S OWN RESULT OVER A WHOLE TRADE IS NOT STORED AND IS NOT MADE. Beside each cell: the quote's next change from the start tick (best bid; best ask) and from each mark (trades still open there).
5. A cell's lean is the side with more trades (the middle not counted); a tie is no lean. ST-03's cell `none` (no dipole side) has no lean, as in its stored base.
6. ST-01's two forms differ only in the tape speed word (research-cases-plan-tape-speed.csv says how many trades change cell).
7. On the ST-02 quote lines `with_the_lean` means THE CALL WAS RIGHT, not that the quote went with the trade: `taken_in_cells_leaning_first` is where the quote is called to go WITH the trade,
   `..._second` where it is called to go against it.
8. THE FLOOR OF 15 COUNTS THE WHOLE CELL, the middle included, and is a choice of ours (the laid program's figure), not a finding.
"""


def plan(days, rows_root, out):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    checks.need(tuple(refuse(d) for d in days) == DAYS, "the plan's table is made on the three research trade days together (the pairs)")
    out.mkdir(parents=True, exist_ok=True)
    data = {d: plan_day(rows_root, d) for d in DAYS}
    speed = []
    for d in DAYS:
        w = data[d][2]
        for dr in ("up", "down"):
            idx = [i for i in range(len(w["stored"])) if w["direction"][i] == dr]
            speed.append(dict(trade_day=d, direction=dr, trades=len(idx), trades_whose_word_and_so_cell_differ=sum(w["stored"][i] != w["sofar"][i] for i in idx),
                              **{f"stored_{a}_so_far_{b}": sum((w["stored"][i], w["sofar"][i]) == (a, b) for i in idx) for a in rc.SPEED_WORDS for b in rc.SPEED_WORDS if a != b}))
    large, small = plan_tables(data)
    made = {"research-cases-plan-cells.csv": _write(out / "research-cases-plan-cells.csv", large),
            "research-cases-plan-would-take.csv": _write(out / "research-cases-plan-would-take.csv", small),
            "research-cases-plan-tape-speed.csv": _write(out / "research-cases-plan-tape-speed.csv", speed)}
    (out / "research-cases-plan-READ-FIRST.txt").write_text(READ_FIRST_PLAN)
    return made


# ====================================================================================================================== THE RESULT IN PRICE
# EVERY START OF THE STORED PROGRAM, AT EVERY EXIT A PLAN COULD USE: the change of the best bid and of the best ask from the start tick to the exit tick, in ticks of price, signed with the
# trade. No fill, spread, fee or slippage; no one price is chosen. Ticks are the ticks of the rows gate. A count, not a trading run.
EXITS = tuple(f"mark_{m}" for m in rc.MARKS) + ("exit_state", "exit_state_from_50", "hold_state_ends", "program_end")
FROM_200 = ("mark_400", "mark_800", "exit_state", "program_end")                      # ST-02 is known from the 200th tick: its results are counted from that tick, never from the start
SIDES = ("bid", "ask")
SIZES = ("with_1", "with_2_to_4", "with_5_and_more", "not_at_all", "against_1", "against_2_to_4", "against_5_and_more")
NO_PRICE = 9223372036854775807
PRICE_BASES = (("the larger size at the best quote at the start tick", "size"), ("N-03 base at the start tick", "n03"), ("ST-01 base, tape speed so far", "st01"),
               ("ST-03 base just before the start (the last read before it)", "st03"), ("N-03 with the size state", "n03+size"), ("ST-01 so far with the size state", "st01+size"),
               ("ST-03 with the size state", "st03+size"), ("N-03 with ST-01 so far (the same cells as ST-01: ST-01 holds N-03's two parts)", "n03+st01"),
               ("ST-02 base at 200 ticks (results from the 200th tick)", "st02"), ("every start", "all"))


def price_tick(*prices):
    """The contract's smallest price step, read from the data: the greatest common divisor of the differences between the trade day's best prices."""
    u = np.unique(np.concatenate([p[(p != NO_PRICE) & (p > 0)] for p in prices]))
    return int(np.gcd.reduce(np.diff(u)))


class DayTicks:
    """The ticks of one trade day (the rows gate), with the best quote, its sizes and the two lines at each."""

    def __init__(self, rows_root, day):
        from root import tape                                   # the one gate for stored rows
        day = refuse(day)
        folder = Path(rows_root) / day
        gate = tape.rows_for_calculations(folder, rc.parse_trade_day(day), ["received_time_ns", "best_bid", "best_ask", "best_bid_size", "best_ask_size"])
        got = np.array([(at, v[0], *[NO_PRICE if x is None else x for x in v[1:]]) for at, v in gate], np.int64)
        self.pos, self.at = got[:, 0], got[:, 1]
        self.price = dict(bid=got[:, 2], ask=got[:, 3])
        self.size = dict(bid=got[:, 4], ask=got[:, 5])
        self.step = price_tick(got[:, 2], got[:, 3])
        t = [pq.read_table(f, columns=["position_on_tape", "exhaustion_20s", "dipole_60s"]) for f in sorted(folder.glob(f"calc-research_columns-{day}-part*.parquet"))]
        lp = np.concatenate([x.column(0).to_numpy() for x in t])
        i = np.searchsorted(lp, self.pos)
        checks.need(bool((lp[np.minimum(i, len(lp) - 1)] == self.pos).all()), f"{day}: a tick has no line of research_columns")
        ex, dp = (np.concatenate([x.column(c).to_numpy(zero_copy_only=False) for x in t]).astype(float)[i] for c in (1, 2))
        self.line = dict(exhaustion_20s=ex, dipole_60s=dp)
        self.state = {}
        for d, me in (("up", 1), ("down", -1)):
            x, p = np.nan_to_num(np.sign(ex)) * me, np.nan_to_num(np.sign(dp)) * me          # an empty line is in neither state
            self.state[d] = dict(exit=np.nonzero((x == -1) & (p == 1))[0], hold=np.nonzero((x == 1) & (p == -1))[0], not_hold=np.nonzero(~((x == 1) & (p == -1)))[0])
        self.tape = pq.read_table(folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy()

    def first_at(self, idx, k):
        i = np.searchsorted(idx, k)
        return int(idx[i]) if i < len(idx) else None

    def exit_tick(self, name, direction, k, end):
        """The index among the day's ticks of the exit `name` for a start at index k (None: no such tick on this trade day)."""
        n, st = len(self.pos), self.state[direction]
        if name.startswith("mark_"):
            j = k + int(name[5:])
            return j if j < n else None
        if name == "exit_state":
            return self.first_at(st["exit"], k + 1)
        if name == "exit_state_from_50":
            return self.first_at(st["exit"], k + 50)
        if name == "hold_state_ends":
            began = self.first_at(st["hold"], k)                 # the first tick at or after the start at which the state holds
            return None if began is None else self.first_at(st["not_hold"], max(began, k) + 1)
        return end

    def change(self, side, me, k, j):
        """(change, furthest with, furthest against) of the best `side` from tick k to tick j, in price steps signed with the trade; None where a quote is missing at either end."""
        p = self.price[side]
        if j is None or p[k] == NO_PRICE or p[j] == NO_PRICE or j < k:
            return None
        path = p[k:j + 1]
        path = (path[path != NO_PRICE] - p[k]) * me // self.step
        return int((p[j] - p[k]) * me // self.step), int(max(path.max(), 0)), int(max(-path.min(), 0))


def size_word(side, bid, ask):
    if bid == NO_PRICE or ask == NO_PRICE:
        return "no reading"
    if bid == ask:
        return "equal sizes"
    return "larger on the trade's side" if (bid > ask) == (side == "buy") else "larger on the other side"


def add_exits(ln, T, d, base, end, names, prefix=""):
    """The columns of each exit, counted from tick `base` (None: there is no such tick, every column is empty)."""
    me = 1 if d == "up" else -1
    for name in names:
        j = None if base is None else (end if name == "program_end" else T.exit_tick(name, d, base, end))
        if j is not None and prefix and j <= base:
            j = None                                    # the program's trade had ended by the 200th tick
        key = prefix + name
        ln[f"{key}_position_on_tape"] = "" if j is None else int(T.pos[j])
        ln[f"{key}_ticks"] = "" if j is None else j - base
        ln[f"{key}_seconds"] = "" if j is None else (int(T.at[j]) - int(T.at[base])) / 1e9
        ln[f"{key}_tape_trades"] = "" if j is None else int(np.searchsorted(T.tape, T.pos[j], "right") - np.searchsorted(T.tape, T.pos[base], "left"))
        for s in SIDES:
            got = None if j is None else T.change(s, me, base, j)
            ln[f"{key}_{s}_change"], ln[f"{key}_{s}_furthest_with"], ln[f"{key}_{s}_furthest_against"] = got or ("", "", "")


def price_day(rows_root, day, T=None):
    """One line a start of the stored program."""
    day = refuse(day)
    data, _quote, _speed = plan_day(rows_root, day)
    pieces = stored_pieces(rows_root, day)
    trades = [int(t) for t in pieces["trade"]]
    prog = {r["trade"]: r for r in pq.read_table(Path(rows_root) / day / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                                                 columns=["trade", "onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist()}
    T = T or DayTicks(rows_root, day)
    lines = []
    for i, trade in enumerate(trades):
        d, side, q = data["n03"][0][i], pieces["side"][i], prog[trade]
        k = int(np.searchsorted(T.pos, q["onset_position_on_tape"], "left"))
        checks.need(k < len(T.pos) and int(T.pos[k]) == q["onset_position_on_tape"], f"{day}: trade {trade}'s start is not a tick of the rows gate")
        end = (int(np.searchsorted(T.pos, q["end_position_on_tape"], "right")) - 1 if q["end_position_on_tape"] is not None
               else int(np.searchsorted(T.at, q["end_received_ns"], "right")) - 1)
        ln = dict(trade_day=day, trade=trade, side=side, direction=d, start_position_on_tape=int(T.pos[k]), price_step=T.step,
                  best_bid_at_start=int(T.price["bid"][k]), best_ask_at_start=int(T.price["ask"][k]),
                  cell_size=size_word(side, int(T.size["bid"][k]), int(T.size["ask"][k])), cell_n03=data["n03"][1][i], cell_st01=data["st01sofar"][1][i],
                  cell_st03=data["st03"][1][i], cell_st02_at_200=data["st02program"][1][i])
        add_exits(ln, T, d, k, end, EXITS)
        add_exits(ln, T, d, T.exit_tick("mark_200", d, k, end) if ln["cell_st02_at_200"] else None, end, FROM_200, "from200_")
        lines.append(ln)
    return lines


def size_bucket(v):
    """The place among SIZES of one result in price steps."""
    if v == 0:
        return 3
    a = 0 if abs(v) == 1 else 1 if abs(v) <= 4 else 2
    return a if v > 0 else 4 + a


def cells_of(lines, base):
    """Each start's cell for a base ("" where it has none)."""
    if base == "all":
        return ["every start"] * len(lines)
    if base == "st02":
        return [ln["cell_st02_at_200"] for ln in lines]
    parts = base.split("+")
    return [" & ".join(ln[f"cell_{x}"] for x in parts) for ln in lines]


def compact(lines, bases, exits_of):
    """What the tables need of one trade day's lines of one kind of start: the direction, each base's cell and each exit's result (the place among SIZES; -1 none) of each line."""
    res = {}
    for base, names in {base: exits_of(base) for _label, base in bases}.items():
        for name in names:
            key = ("from200_" if base == "st02" else "") + name
            for s in SIDES:
                if (key, s) not in res:
                    res[key, s] = np.array([-1 if ln[f"{key}_{s}_change"] == "" else size_bucket(ln[f"{key}_{s}_change"]) for ln in lines], np.int8)
    return dict(direction=np.array([ln["direction"] for ln in lines], object),
                cells={base: np.array(cells_of(lines, base), object) for _label, base in bases}, res=res)


def slid(values, directions, share):
    """Each trade's result taken from another trade of the same trade day and direction: the results rolled along in trade order by `share` of the direction's trades that have one."""
    out = values.copy()
    for d in ("up", "down"):
        idx = np.nonzero((directions == d) & (values >= 0))[0]
        if len(idx):
            out[idx] = np.roll(values[idx], max(int(len(idx) * share), 1))
    return out


def three(counts7):
    """(with, not at all, against) from the seven size counts."""
    return int(counts7[:3].sum()), int(counts7[3]), int(counts7[4:].sum())


def lean3(c):
    w, _n, a = c
    return "with" if w > a else "against" if a > w else "none"


def exits_of_program(base):
    return FROM_200 if base == "st02" else EXITS


def price_tables(data, bases=None, exits_of=exits_of_program, slides=3):
    """The pair table (a line a pair of trade days, base, direction, exit, cell) and the would-take table, each with the same counts on slid results."""
    shares = [None] + [k / (slides + 1) for k in range(1, slides + 1)]
    directions = {d: data[d]["direction"] for d in DAYS}
    large, small = [], []
    for label, base in bases or PRICE_BASES:
        cells = {d: data[d]["cells"][base] for d in DAYS}
        for exit_name in exits_of(base):
            key = ("from200_" if base == "st02" else "") + exit_name
            res = {}
            for d in DAYS:
                for s in SIDES:
                    v = data[d]["res"][key, s].astype(int)
                    res[d, s] = [v if share is None else slid(v, directions[d], share) for share in shares]
            for direction in ("up", "down"):
                here = {d: (directions[d] == direction) & (cells[d] != "") for d in DAYS}
                names_cells = sorted({c for d in DAYS for c in cells[d][here[d]]})
                counted = {}                                    # (day, side, cell) -> a row of seven counts for the real results and each slide
                for d in DAYS:
                    for c in names_cells:
                        mask = here[d] & (cells[d] == c)
                        for s in SIDES:
                            counted[d, s, c] = [np.bincount(v[mask & (v >= 0)], minlength=7) for v in res[d, s]]
                        counted[d, "n", c] = int(mask.sum())
                for a, b in lay.PAIRS:
                    for c in names_cells:
                        row = dict(found_on=a, taken_on=b, lean_known_in_time="yes" if a < b else "no", base=label, direction=direction, exit=exit_name, cell=c, trades_on_a=counted[a, "n", c], trades_on_b=counted[b, "n", c])
                        for s in SIDES:
                            on_a, on_b = three(counted[a, s, c][0]), three(counted[b, s, c][0])
                            lean = lean3(on_a)
                            row[f"{s}_lean_on_a"] = lean
                            row[f"{s}_a_with"], row[f"{s}_a_not_at_all"], row[f"{s}_a_against"] = on_a
                            row[f"{s}_b_no_exit_tick_or_quote"] = counted[b, "n", c] - sum(on_b)
                            row[f"{s}_b_with"], row[f"{s}_b_not_at_all"], row[f"{s}_b_against"] = on_b
                            for i, w in enumerate(SIZES):
                                if i != 3:
                                    row[f"{s}_b_{w}"] = int(counted[b, s, c][0][i])
                            margin, as_large = None, ""
                            if lean != "none":
                                margin = (on_b[0] - on_b[2]) * (1 if lean == "with" else -1)
                                as_large = 0
                            for k in range(1, slides + 1):
                                sa, sb = three(counted[a, s, c][k]), three(counted[b, s, c][k])
                                sl = lean3(sa)
                                m = None if sl == "none" else (sb[0] - sb[2]) * (1 if sl == "with" else -1)
                                row[f"{s}_slide{k}_b_margin_in_its_own_lean"] = "" if m is None else m
                                if margin is not None and m is not None and m >= margin:
                                    as_large += 1
                            row[f"{s}_b_margin_in_a_lean"] = "" if margin is None else margin
                            row[f"{s}_slides_with_a_margin_as_large"] = as_large
                        large.append(row)
                for b in DAYS:
                    others = [x for x in DAYS if x != b]
                    all_b = int((directions[b] == direction).sum())
                    for floor_name, floor in zip(FLOORS, (1, PLAN_FLOOR)):
                        for s in SIDES:
                            row = dict(taken_on=b, lean_found_on=" and ".join(others), lean_known_in_time="yes" if all(x < b for x in others) else "no", base=label, direction=direction, exit=exit_name, side=s,
                                       floor=floor_name)
                            for k in range(slides + 1):
                                took, total, leaning = 0, np.zeros(7, int), collections.Counter()
                                got = np.zeros(3, int)
                                n_cells = 0
                                for c in names_cells:
                                    leans = {lean3(three(counted[x, s, c][k])) for x in others}
                                    if len(leans) != 1 or "none" in leans or any(counted[x, "n", c] < floor for x in others):
                                        continue
                                    lean = leans.pop()
                                    w, z, ag = three(counted[b, s, c][k])
                                    got += (w, z, ag) if lean == "with" else (ag, z, w)
                                    total += counted[b, s, c][k]
                                    took += counted[b, "n", c]
                                    leaning[lean] += counted[b, "n", c]
                                    n_cells += 1
                                pre = "" if k == 0 else f"slide{k}_"
                                row.update({pre + "cells_taken": n_cells, pre + "trades_taken": took, pre + "with_the_lean": int(got[0]), pre + "not_at_all": int(got[1]),
                                            pre + "against_the_lean": int(got[2])})
                                if not k:
                                    row.update(taken_in_cells_leaning_with=leaning["with"], taken_in_cells_leaning_against=leaning["against"],
                                               no_exit_tick_or_quote=took - int(got.sum()), trades_skipped=int(here[b].sum()) - took,
                                               trades_with_no_cell=all_b - int(here[b].sum()), all_trades_of_the_direction=all_b)
                                    row.update({f"taken_quote_{w}": int(total[i]) for i, w in enumerate(SIZES)})
                                    alls = three(np.bincount(res[b, s][0][here[b] & (res[b, s][0] >= 0)], minlength=7))
                                    row["all_with_the_trade"], row["all_not_at_all"], row["all_against_the_trade"] = alls
                            small.append(row)
    return large, small


def price_column_rows(names):
    out = []
    for n in names:
        if n in ("trade_day", "trade", "side", "direction", "start_position_on_tape", "price_step", "best_bid_at_start", "best_ask_at_start", "cell_size", "cell_n03", "cell_st01"):
            when = "known at the start tick"
        elif n == "cell_st03":
            when = "the dipole's side just before the start (the last read before it), own or other against the trade's side: usable from the start tick"
        elif n == "cell_st02_at_200":
            when = "known from the 200th tick after the start; empty where the program's trade had ended by then"
        elif n.startswith("program_end") or n.startswith("from200_program_end"):
            when = "known at the program's end tick; the program's ending is made with settings tuned on crypto results: observation, never a plan's exit"
        elif n.startswith("from200_"):
            when = "known at that exit's own tick (counted from the 200th tick after the start)"
        else:
            when = "known at that exit's own tick"
        out.append(dict(file="research-cases-price-<trade day>.csv", column=n, known=when))
    out.append(dict(file="research-cases-price-pairs.csv and -would-take.csv", column="every count and lean", known="only afterwards (a lean found on other trade days is known before trade day b "
               "only where those trade days are earlier)"))
    return out


READ_FIRST_PRICE = """READ FIRST (research-cases-price). PROVISIONAL AND GROSS. Counts and one line a start; each trade day its own; nothing pooled or averaged; 2023-10-18 refused. No order, fill,
spread, fee or slippage; no one price is chosen: the best bid's change and the best ask's change stand side by side. This is the change of the best price from the start tick to the exit tick, not
the stored files' `the quote's next change`.
1. STARTS: the stored program's own (its side). Ticks: the ticks of the rows gate. Changes in steps of the contract's smallest price step, read from the day's best prices (column price_step),
   signed with the trade (plus: the quote moved the trade's way). furthest_with / furthest_against: the furthest that quote went each way from the start to the exit tick, both ends in.
2. EXITS: mark_N the Nth tick after the start (none past the trade day's end); exit_state the first tick after the start with the 20-second line against the trade and the 60-second dipole with it
   (X-04, piece 16's close); exit_state_from_50 the first at or after the 50th; hold_state_ends the first tick after the HOLD state (line with, dipole against) has held at which it no longer holds
   (none where it never held); program_end the stored program's own (observation only). An exit state may come after the program's own end.
3. ST-02's cell is known at the 200th tick: its results are counted FROM the 200th tick (from200_ columns), to exits after it.
4. A cell's LEAN on a: more of its trades' quote moved with the trade than against (`with`), or the other way (`against`); a tie or neither is no lean. A lean of `against` is a lean too.
   In the would-take table `with_the_lean` means: the quote moved the way the cell leans.
5. SLIDES: the same counting on results taken from another trade of the same trade day and direction (the results rolled along in trade order by 1/4, 1/2, 3/4). pairs:
   `slides_with_a_margin_as_large` says how many of the three give, on b, a margin in their own lean at least as large as the real one. would-take: the slid counts beside the real ones.
6. Cells: every cell, and beside it cells of at least 15 trades on each of the two other trade days. No other floor. The floor counts the whole cell and is a choice of ours, not a finding.
7. lean_known_in_time: `yes` where the trade day(s) the lean was found on are EARLIER than trade day b (would-take: both others, so only b = 2023-10-17); elsewhere the lean uses a later trade day.
"""


def price(days, rows_root, out, tables=True):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    days = tuple(refuse(d) for d in days)
    checks.need(set(days) <= set(DAYS), f"not a research trade day: {days}")
    out.mkdir(parents=True, exist_ok=True)
    made, data, names = {}, {}, None
    for d in days:
        lines = price_day(rows_root, d)
        made[f"research-cases-price-{d}.csv"] = _write(out / f"research-cases-price-{d}.csv", lines)
        names = names or list(lines[0])
        data[d] = compact(lines, PRICE_BASES, exits_of_program)
    made["research-cases-price-columns.csv"] = _write(out / "research-cases-price-columns.csv", price_column_rows(names))
    if tables and days == DAYS:                                  # the pairs need the three trade days
        large, small = price_tables(data)
        made["research-cases-price-pairs.csv"] = _write(out / "research-cases-price-pairs.csv", large)
        made["research-cases-price-would-take.csv"] = _write(out / "research-cases-price-would-take.csv", small)
    (out / "research-cases-price-READ-FIRST.txt").write_text(READ_FIRST_PRICE)
    return made


# ---------------------------------------------------------------------------------------------------- the other kinds of start: the natural gas calculations' own, none of them the crypto program's
MOVE_KINDS = ("run of the best bid", "run of the best ask", "trade leg")
RULES_SIDES = {"buy": ("up",), "sell": ("down",), "buy+sell": ("up", "down")}
HUMP_ON_TRADE = "a trade was received"
OTHER_EXITS = tuple(x for x in EXITS if x != "program_end")
AT_START = (("every start", "all"), ("the larger size at the best quote at the start tick", "size"), ("the 20-second line's side at the start tick", "ex"),
            ("the 60-second dipole's side at the start tick", "dp"), ("the line's side with the dipole's side at the start tick", "n03"), ("those two with the size state", "n03+size"))
BEFORE_STEP = (("the size state at the tick before the first step", "presize"), ("the line's side at the tick before the first step", "preex"),
               ("the dipole's side at the tick before the first step", "predp"), ("line and dipole at the tick before the first step", "pren03"),
               ("line, dipole and size state at the tick before the first step", "pren03+presize"))
KIND_WHEN = {
    "move-first-step": "the move's first step: its kind and direction are known at that tick (T1 keys its line there); how many steps it goes on to take is known only afterwards",
    "move-second-step": "the move's second step, for the moves that took one: known at the second step's own tick; direction = the move's",
    "rule-opening": "a tick at which the rule's stored `fires` is not none: known at that tick; direction = the rule's side there (buy+sell: one line each way, both marked)",
    "hump-start": "the trade on which a hump of the 20-second line began: known at that tick; direction = the hump's side",
}


def bases_of(kind):
    return AT_START + BEFORE_STEP if kind.startswith("move-") else AT_START


def exits_of_other(_base):
    return OTHER_EXITS


def move_starts(rows_root, t1, day, T):
    """Every stored move of the START run T1: (first steps, second steps). Each a dict with its index among the day's ticks, direction and the readings at the tick before the first step."""
    day = refuse(day)
    t1 = Path(t1)
    cols = ["trade", "onset_position_on_tape", "tick_position_on_tape", "move_kind", "move_direction",
            "prebirth | exhaustion 20s | at the tick before the first step | side", "prebirth | dipole 60s | at the tick before the first step | side"]
    wide = [r for f in sorted(t1.glob(f"research-layers-moves-{day}-part*.parquet")) for r in pq.read_table(f, columns=cols).to_pylist()]
    steps = pq.read_table(t1 / "afterwards" / f"research-moves-steps-{day}.parquet", columns=["move_number", "move_kind", "move_direction", "first_step_position", "second_step_position"]).to_pylist()
    checks.need(len(wide) == len(steps), f"{day}: T1's lines and its moves' steps are not the same count")
    first, second = [], []
    for w, m in zip(wide, steps):
        checks.need((w["trade"], w["onset_position_on_tape"], w["move_kind"]) == (m["move_number"], m["first_step_position"], m["move_kind"]), f"{day}: T1's line {w['trade']} is not its move")
        before = int(np.searchsorted(T.pos, w["tick_position_on_tape"], "left"))
        is_tick = before < len(T.pos) and T.pos[before] == w["tick_position_on_tape"]
        side = "buy" if w["move_direction"] == "up" else "sell"
        pre = dict(cell_presize=size_word(side, int(T.size["bid"][before]), int(T.size["ask"][before])) if is_tick else "no reading",
                   cell_preex=w[cols[5]] or "no reading", cell_predp=w[cols[6]] or "no reading")
        pre["cell_pren03"] = f"{pre['cell_preex']} & {pre['cell_predp']}"
        head = dict(move_number=m["move_number"], move_kind=m["move_kind"])
        first.append(dict(head, position=m["first_step_position"], direction=m["move_direction"], pre=pre))
        if m["second_step_position"] is not None:
            second.append(dict(head, position=m["second_step_position"], direction=m["move_direction"], pre=pre))
    return first, second


def rule_starts(rows_root, day):
    """{rule: its openings in tick order}, from the stored rules-say columns of the daily files; each rule its own, never pooled."""
    day = refuse(day)
    files = sorted((Path(rows_root) / day / "afterwards" / "rules-say").glob(f"calc-rules_say-{day}-part*.parquet"))
    checks.need(bool(files), f"{day}: no rules-say table")
    names = [n for n in pq.read_schema(files[0]).names if n.endswith("__fires")]
    out = {n.split("__")[0]: [] for n in names}
    for f in files:
        t = pq.read_table(f, columns=["position_on_tape"] + names)
        pos = t.column("position_on_tape").to_numpy()
        for n in names:
            words = t.column(n).to_numpy(zero_copy_only=False)
            for i in np.nonzero(words != "none")[0]:
                said = str(words[i])
                out[n.split("__")[0]] += [dict(rule=n.split("__")[0], rule_said=said, position=int(pos[i]), direction=d) for d in RULES_SIDES[said]]
    return out


def hump_starts(rows_root, day):
    """The beginning of each hump of the 20-second line that began on a trade (S-04)."""
    day = refuse(day)
    t = pq.read_table(Path(rows_root) / day / "research-threads" / f"research-humps-{day}.parquet", columns=["hump", "side", "began_on", "began_position"]).to_pylist()
    return [dict(hump=r["hump"], position=r["began_position"], direction="up" if r["side"] == "buy" else "down") for r in t if r["began_on"] == HUMP_ON_TRADE]


def start_lines(day, T, kind, starts):
    """One line a start: its readings at the start tick and every exit but the program's own end (these starts have none)."""
    lines = []
    for q in starts:
        k = int(np.searchsorted(T.pos, q["position"], "left"))
        checks.need(k < len(T.pos) and int(T.pos[k]) == q["position"], f"{day} {kind}: a start at position {q['position']} is not a tick of the rows gate")
        d = q["direction"]
        me, side = (1, "buy") if d == "up" else (-1, "sell")
        ln = dict(trade_day=day, start_kind=kind, **{x: v for x, v in q.items() if x not in ("position", "direction", "pre")}, direction=d, start_position_on_tape=q["position"],
                  price_step=T.step, best_bid_at_start=int(T.price["bid"][k]), best_ask_at_start=int(T.price["ask"][k]),
                  cell_size=size_word(side, int(T.size["bid"][k]), int(T.size["ask"][k])))
        for col, name in (("cell_ex", "exhaustion_20s"), ("cell_dp", "dipole_60s")):
            v = T.line[name][k]
            ln[col] = "no reading" if np.isnan(v) else "none" if v == 0 else "own" if np.sign(v) == me else "other"
        ln["cell_n03"] = f"{ln['cell_ex']} & {ln['cell_dp']}"
        ln.update(q.get("pre", {}))
        add_exits(ln, T, d, k, None, OTHER_EXITS)
        lines.append(ln)
    return lines


def _write_table(path, rows):
    """A parquet of the lines (one file a kind of start and trade day): empty cells are nulls."""
    cols = {c: [None if r[c] == "" else r[c] for r in rows] for c in rows[0]}
    pq.write_table(pa.table(cols), path, compression="zstd")
    return len(rows)


def starts_column_rows(kind, names):
    out = []
    for n in names:
        if n in ("trade_day", "start_kind", "direction", "start_position_on_tape", "price_step", "best_bid_at_start", "best_ask_at_start", "rule", "rule_said", "hump", "move_number", "move_kind") \
                or n in ("cell_size", "cell_ex", "cell_dp", "cell_n03"):
            when = "known at the start tick: " + KIND_WHEN[kind]
        elif n.startswith("cell_pre"):
            when = "known at the tick before the move's first step (the size state from the row there, the sides as T1 holds them)"
        else:
            when = "known at that exit's own tick"
        out.append(dict(file=f"research-cases-starts-{kind}-<trade day>.parquet", column=n, known=when))
    return out


READ_FIRST_STARTS = """READ FIRST (research-cases-starts). PROVISIONAL AND GROSS. Each KIND of start its own files and its own tables, never mixed; each trade day its own; 2023-10-18 refused; no order, fill,
spread, fee or slippage. Columns, exits, signs, leans, slides and floor as in research-cases-price-READ-FIRST.txt (no program end: these starts have none).
1. The kinds: move-first-step, move-second-step (the START run T1's stored moves: runs of the best bid, runs of the best ask, trade legs together, each line says which), rule-opening (each of the
   32 rules its own tables), hump-start. None is made by the crypto program's trades; the humps and lines are the natural gas line.
2. STARTS OVERLAP: the starts of one kind stand close together (a rule can fire on tick after tick; many moves begin within one another's exits), so the counts are NOT independent trades: a plan
   could not take them all, and a count of thousands may be a few hundred stretches. The slid results keep the order and only move it along, so they are the guard that shares this.
3. A rule's fire that is `buy+sell` makes one line each way.
4. Cells and leans as in the price tables; `every start` is the base with no reading (what the kind's starts do by themselves).
"""


def price_starts(days, rows_root, t1, out, kinds):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    days = tuple(refuse(d) for d in days)
    checks.need(set(days) <= set(DAYS), f"not a research trade day: {days}")
    out.mkdir(parents=True, exist_ok=True)
    made, data, columns = {}, collections.defaultdict(dict), {}
    for d in days:
        T = DayTicks(rows_root, d)
        todo = []
        if "move-first-step" in kinds or "move-second-step" in kinds:
            first, second = move_starts(rows_root, t1, d, T)
            todo += [(k, k, v) for k, v in (("move-first-step", first), ("move-second-step", second)) if k in kinds]
        if "rule-opening" in kinds:
            todo += [("rule-opening", f"rule-opening-{rule}", v) for rule, v in rule_starts(rows_root, d).items()]
        if "hump-start" in kinds:
            todo.append(("hump-start", "hump-start", hump_starts(rows_root, d)))
        rule_lines = []
        for kind, name, starts in todo:
            lines = start_lines(d, T, kind, starts)
            data[name][d] = compact(lines, bases_of(kind), exits_of_other) if lines else dict(
                direction=np.array([], object), cells={b: np.array([], object) for _l, b in bases_of(kind)}, res={(x, s): np.array([], np.int8) for x in OTHER_EXITS for s in SIDES})
            if lines:
                columns.setdefault(kind, list(lines[0]))
            if kind == "rule-opening":
                rule_lines += lines
            elif lines:
                made[f"research-cases-starts-{kind}-{d}.parquet"] = _write_table(out / f"research-cases-starts-{kind}-{d}.parquet", lines)
            del lines
        if rule_lines:
            made[f"research-cases-starts-rule-opening-{d}.parquet"] = _write_table(out / f"research-cases-starts-rule-opening-{d}.parquet", rule_lines)
    rows = [r for kind, names in columns.items() for r in starts_column_rows(kind, names)]
    _write(out / f"research-cases-starts-columns-{'-'.join(kinds)}.csv", rows)
    if days == DAYS:
        for name, by_day in data.items():
            kind = "rule-opening" if name.startswith("rule-opening") else name
            large, small = price_tables(by_day, bases_of(kind), exits_of_other)
            for what, table in (("pairs", large), ("would-take", small)):
                if table:
                    made[f"research-cases-starts-{name}-{what}.parquet"] = _write_table(out / f"research-cases-starts-{name}-{what}.parquet", table)
    (out / "research-cases-starts-READ-FIRST.txt").write_text(READ_FIRST_STARTS)
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("days", nargs="*", default=list(DAYS))
    ap.add_argument("--part", choices=("a", "b", "plan", "price", "starts"), default="a")
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--layers", default="/home/user/out/layers/L1", help="part b: the folder the L1 program wrote")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stacks", default=",".join(STACKS), help="part b: a named part")
    ap.add_argument("--measures", default=None, help="part b: a named part (ticks,trades,seconds)")
    ap.add_argument("--groups", type=int, default=None, help="part b: only the first N groups of each stack and measure (a named part)")
    ap.add_argument("--slides", type=int, default=3)
    ap.add_argument("--t1", default="/home/user/out/start/T1", help="part starts: the folder of the START run T1")
    ap.add_argument("--kinds", default="move-first-step,move-second-step,rule-opening,hump-start", help="part starts")
    a = ap.parse_args(argv)
    if a.part == "a":
        for name, n in part_a(a.days, a.rows_root, a.out).items():
            print(name, n, "lines")
        return
    if a.part == "plan":
        for name, n in plan(tuple(a.days), a.rows_root, a.out).items():
            print(name, n, "lines")
        return
    if a.part == "price":
        for name, n in price(tuple(a.days), a.rows_root, a.out).items():
            print(name, n, "lines")
        return
    if a.part == "starts":
        for name, n in price_starts(tuple(a.days), a.rows_root, a.t1, a.out, a.kinds.split(",")).items():
            print(name, n, "lines")
        return
    r = part_b(a.rows_root, a.layers, a.out, tuple(a.stacks.split(",")), a.measures.split(",") if a.measures else None, a.slides, a.groups)
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
