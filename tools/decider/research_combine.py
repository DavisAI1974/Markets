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
import re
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


SET_ASIDE, SET_ASIDE_WHY, set_aside = rs.SET_ASIDE, rs.SET_ASIDE_WHY, rs.set_aside      # one definition, kept in research_sheet.py


THIRDS_NOTE = ("the three groups by place by length in the direction (1 = the shortest): the shortest and the longest hold n // 3 trades each and "
               "the middle the rest, so a third is up to rounding")
FIRST_TWENTY_NOTE = ("the twenty second pieces listed are a bound on the laying (the first twenty of the order are counted on another trade day), "
                     "not a finding: the whole order is kept in research-combine-order-*.csv")
TWO_TICK_COUNTS_NOTE = ("TWO WAYS OF COUNTING TICKS, both stand, neither is the other: the LENGTH in ticks (`length_ticks`, `third_by_ticks`) counts the rows the rows gate passes from the start to the end; "
                        "a MARK (50, 100, 200, 400, 800 ticks after the start) and 'twice the mark' count ALL stored rows of the daily file after the start, gated or not (a mark row that is not a gated tick "
                        "is counted out and said in `left_out`). A trade open at a mark by the one count may be ended by the other")
TICKS_NOTE = ("length in ticks counts the ticks the rows gate passes (the same ticks research_sheet counts) from the start tick to the end tick, "
              "both ends in; where no end position is stored, to the last such tick at or before the end moment")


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
    gate = list(tape.rows_for_calculations(Path(rows_folder), parse_trade_day(day), ["received_time_ns"]))   # the ticks the rows gate passes
    rows_pos = np.array([g[0] for g in gate], np.int64)
    rows_at = np.array([g[1][0] for g in gate], np.int64)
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
        ft = int(np.searchsorted(rows_pos, q["onset_position_on_tape"], "left"))      # the ticks the rows gate passes, both ends counted
        lt = (int(np.searchsorted(rows_pos, q["end_position_on_tape"], "right")) if q["end_position_on_tape"] is not None
              else int(np.searchsorted(rows_at, q["end_received_ns"], "right")))
        r["length_ticks"] = max(lt - ft, 0)             # the ticks of the rows gate from the start to the end, both counted (not the tape trades)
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


def read_at_or_before_the_start(at, pos, onset_ns, onset_pos) -> int:
    """The last read of the line at or before the start tick: an earlier moment, or the same moment at a tape position up to the start tick's own (the start tick's own row is known at the
    start tick; a read of the same nanosecond at a LATER position is not). -1 where none."""
    i = int(np.searchsorted(at, onset_ns, "left")) - 1
    for k in range(i + 1, int(np.searchsorted(at, onset_ns, "right"))):
        if 0 <= pos[k] <= onset_pos:
            i = k
    return i


WORDS_PLACED_NOTE = ("a word that has its number beside it (`<reading> (figure)`) is the number placed in three groups by place among the trades of the direction of the WHOLE trade day, later trades "
                     "included (low, middle, high; `value_thirds` / `_thirds_by_value`): the word of an early trade depends on later trades, so the WORD is known only afterwards, though the number is "
                     "read at the start read (or at the mark) and is known then")
ORDER_WORD_COLUMN = "word_placed_among_the_days_trades_known_only_afterwards"


def words_placed_among_the_day(pieces: dict) -> set:
    """The readings whose word is placed among the whole trade day's trades: those that carry their number beside them."""
    return {n for n in pieces if n + FIGURE in pieces}


def after_the_start(rows_folder: Path, day: str, trades: list, k: int) -> dict:
    """The line's own first reads after each trade's start (NOT readings at the start tick): from the last read at or before the
    start and the K reads after it: the highest minus the lowest (reads with no value left out), the seconds they took, and the trades in the
    last 20 seconds at the start read. Returns the figures (None where there is none) and their groups."""
    line = pq.read_table(Path(rows_folder) / "crypto-ng-tick" / f"crypto-ng-tick-line-20s-{day}.parquet",
                         columns=["moment_received_ns", "flow", "bought", "sold", "position_on_tape"])
    at = line.column(0).to_numpy()
    flow, bought, sold = line.column(1).to_pylist(), line.column(2).to_pylist(), line.column(3).to_pylist()
    lpos = np.array([-1 if p is None else p for p in line.column(4).to_pylist()], np.int64)
    spread, took, speed = [], [], []
    for t in trades:
        a = max(read_at_or_before_the_start(at, lpos, t["onset_received_ns"], t["onset_position_on_tape"]), 0)
        b = min(a + k + 1, len(at))                      # the read standing at the start, then the K reads after it
        vals = [v for v in flow[a:b] if v is not None and v == v]
        spread.append(max(vals) - min(vals) if vals else None)
        took.append((int(at[b - 1]) - int(at[a])) / 1e9)
        speed.append(bought[a] + sold[a])
    return {early_name(k): value_thirds(trades, spread, EARLY_WORDS), early_name(k) + FIGURE: spread,
            seconds_name(k): value_thirds(trades, took, SECONDS_WORDS), seconds_name(k) + FIGURE: took,
            TAPE_SPEED: value_thirds(trades, speed, SPEED_WORDS), TAPE_SPEED + FIGURE: speed}


REPO = Path(__file__).resolve().parents[2]
SIGN_SIDED = [  # (the reading's name, the file and the phrase of its own code comment that says which side is buyward)
    ("calc-research_columns.exhaustion_20s", "root/research_columns.py", "Above zero buying, below selling."),
    ("calc-research_columns.dipole_60s", "root/research_columns.py", "THE DIPOLE LINE at this tick: the same figure over the last 60 seconds, read the same way."),
    ("calc-flow_peak.flow_20s", "root/calcs/flow_peak.py", "The flow: bought minus sold, over bought plus sold."),
    ("calc-research_columns.info_lean_change", "root/research_excel.py", "bought minus sold over bought plus sold of the later"),
    ("calc-research_columns.info_entropy_lean", "root/research_excel.py", "ent_dipole: the entropy of the bought pieces minus the"),
]
PAIR_SOURCE = ("tools/decider/research_changes.py", 'SWAPS = (("bid", "ask"), ("buy", "sell"), ("bought", "sold"))')
SIDE_WORDS = {"bid", "ask", "buy", "sell", "bought", "sold"}
NOT_SAID = "not said relative to the trade: its buyward side is not stated in its code"


def _source(file: str, phrase: str) -> str:
    lines = (REPO / file).read_text().splitlines()
    hit = [i for i, l in enumerate(lines, 1) if phrase in l]
    checks.need(bool(hit), f"{file} no longer holds the phrase that states a buyward side: {phrase}")
    return f"{file}:{hit[0]}"


def _pair_ok(name: str) -> tuple:
    """(whether a pair `which is larger: A against B` has a buyward first side, why not). Each side's name carries exactly one side word,
    the first the buying one (bid, buy, bought) and the second its swap."""
    a, b = name[len(LARGER):].split(" against ")
    ta = [t for t in re.split(r"[._-]", a) if t in SIDE_WORDS]
    tb = [t for t in re.split(r"[._-]", b) if t in SIDE_WORDS]
    if len(ta) == 1 and len(tb) == 1 and ta[0] in ("bid", "buy", "bought") and tb[0] == dict(bid="ask", buy="sell", bought="sold")[ta[0]]:
        return True, ""
    return False, "the names carry a side word other than one buying word first and its selling swap second: " + f"{ta} against {tb}"


def sided_list(res) -> list:
    """Every sign column and every pair that gets a relative-to-the-trade form, which of its sides is buyward and where that is read from;
    the others are listed as not said relative to the trade."""
    registry = {n: (f, ph) for n, f, ph in SIGN_SIDED}
    rows = []
    for c in res["columns"]:
        if c.kind == "base" and c.read_as == "a sign" and c.ever_below:
            if c.name in registry and c.laid:
                f, ph = registry[c.name]
                rows.append(dict(reading=c.name, kind="sign column", relative_form="yes", buyward_side="above zero", source=_source(f, ph), phrase=ph, note=""))
            else:
                rows.append(dict(reading=c.name, kind="sign column", relative_form="no", buyward_side="", source="", phrase="",
                                 note=NOT_SAID if c.name not in registry else "not laid on this trade day"))
        elif c.kind == "pair":
            ok, why = _pair_ok(c.name)
            if ok and not c.laid:
                ok, why = False, "it is not laid on this trade day"
            f, ph = PAIR_SOURCE
            rows.append(dict(reading=c.name, kind="pair", relative_form="yes" if ok else "no", buyward_side="the first larger" if ok else "",
                             source=_source(f, ph) if ok else "", phrase=ph if ok else "",
                             note="" if ok else (f"{NOT_SAID} ({why})" if "side word" in why else f"not said relative to the trade: {why}")))
        elif c.kind == "change" and c.laid and c.name[len(CHANGE):] in registry:
            f, ph = registry[c.name[len(CHANGE):]]
            rows.append(dict(reading=c.name, kind="change of a sign column", relative_form="yes", buyward_side="rose", source=_source(f, ph),
                             phrase=ph, note="a rise of a sided sign column is buyward"))
    return rows


def readings_at(res, idx, side, rows_folder, day, rules_say=None):
    """Every reading research_sheet lays at the ticks `idx` of `res`, each with its relative-to-the-trade form where it has a side, the
    32 list's whole conditions (the platform's own function on the tick and the tick before it), and the dispositions."""
    disp = rs.dispositions(res)
    pieces = {}
    said = {r["reading"]: r for r in sided_list(res)}
    dispositions = [dict(reading=d["column"], table=d["table"], kind=d["kind"], disposition=d["disposition"], read_as=d["read_as"],
                         distinct_readings=d["distinct_readings"], why=d["why"], relative_to_the_trade="") for d in disp]
    where = {d["reading"]: d for d in dispositions}
    for c in res["columns"]:
        if not c.laid:
            continue
        words = np.array(c.words, object)[c.codes[idx].astype(np.int64)].tolist()
        pieces[c.name] = words
        rel = None
        if c.name in said and said[c.name]["relative_form"] == "yes":
            rel = {"sign column": (rr.ABOVE, rr.BELOW), "pair": ("the first larger", "the second larger"),
                   "change of a sign column": ("rose", "fell")}[said[c.name]["kind"]]
        elif c.name in said:
            where[c.name]["relative_to_the_trade"] = said[c.name]["note"]
        if rel is not None:
            pieces[c.name + REL] = [_side_words(s, rel[0], rel[1], [w])[0] for s, w in zip(side, words)]
            where[c.name]["relative_to_the_trade"] = "said as other, own or none; own: %s for a buy, %s for a sell" % rel
            dispositions.append(dict(reading=c.name + REL, table=c.table, kind="relative", disposition="laid", read_as="other, own or none",
                                     distinct_readings=len(set(pieces[c.name + REL])), why="", relative_to_the_trade=""))
    prev = np.where(idx > 0, res["gp"][np.maximum(idx - 1, 0)], res["gp"][idx])
    res["pairs"] = list(zip(prev.tolist(), res["gp"][idx].tolist()))
    said, missing = r32.conditions_with_missing_at(rows_folder, day, list(zip(prev.tolist(), res["gp"][idx].tolist())))
    for rid, words in said.items():                     # P13f: each CX rule's whole condition, by the platform's own function
        name = r32.RULE_READING.format(id=rid)
        pieces[name] = words
        pieces[name + REL] = [("own" if (w == "buy") == (s == "buy") and w in ("buy", "sell") else "other" if w in ("buy", "sell") else "none")
                              for w, s in zip(words, side)]
        for nm in (name, name + REL):
            dispositions.append(dict(reading=nm, table="paper_platform/rules", kind="the 32 list", disposition="laid",
                                     read_as="buy, sell or not" if nm == name else "other, own or none",
                                     distinct_readings=len(set(pieces[nm])), why="the platform's rulebook.confirmation on the tick and the tick before it",
                                     relative_to_the_trade=""))
        nm = r32.MISSING_READING.format(id=rid)         # the tick pair's own reading: the first field the rule reads that is missing
        pieces[nm] = missing[rid]
        dispositions.append(dict(reading=nm, table="paper_platform/rules", kind="the tick pair", disposition="laid",
                                 read_as="the name of the first field the rule reads that is missing, or '%s'" % r32.NONE_MISSING,
                                 distinct_readings=len(set(pieces[nm])), why="the platform's rulebook.confirmation on the tick and the tick before it",
                                 relative_to_the_trade=""))
    if rules_say is not None:                           # each rule's own saying at the start tick, from the platform's own table (all 32 rules)
        for name, words in r32.says_at(rules_say, day, res["gp"][idx]).items():
            pieces[name] = words
            col = name.split(" in the platform's own table")[0].rsplit(" ", 1)[1]
            forms = [(name, words, "buy, sell, buy+sell or none" if col != "closes" else "closes or does not close")]
            if col != "closes":
                rel = [("own" if sd in w.split("+") else "other" if w != "none" else "none") for w, sd in zip(words, side)]
                pieces[name + REL] = rel
                forms.append((name + REL, rel, "other, own or none"))
            for nm, ws, how in forms:
                dispositions.append(dict(reading=nm, table="rules-say (the platform's own table)", kind="the 32 list, the platform's own table", disposition="laid",
                                         read_as=how, distinct_readings=len(set(ws)), why="the stored rules-say table at the trade's start tick (its own pair of prints)",
                                         relative_to_the_trade=""))
    return pieces, dispositions


def default_rules_say(rows_folder):
    """The stored rules-say table of the trade day beside its daily files, or None."""
    f = Path(rows_folder) / "afterwards" / "rules-say"
    return f if f.exists() and any(f.glob("calc-rules_say-*-part*.parquet")) else None


def pieces_at_the_starts(rows_folder, day, arcs_folder, early_reads=10, rules_say=None):
    """P13a. Returns (pieces: name -> list of words, one per trade; dispositions; the ticks read)."""
    trades = _trades(rows_folder, day, arcs_folder)
    res = rs.read_columns(rows_folder, day, positions=[t["onset_position_on_tape"] for t in trades])
    idx = np.searchsorted(res["gp"], np.array([t["onset_position_on_tape"] for t in trades], np.int64))
    side = [t["side"] for t in trades]
    pieces = {k: [t[k] for t in trades] for k in TRADE_FIELDS}
    read, dispositions = readings_at(res, idx, side, rows_folder, day, rules_say)
    pieces.update(read)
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
    counts, exceptions, lean, contradicted = {}, {}, {}, []
    single_rule = len(parts) == 1 and set(value) <= {"other", "own", "none"}
    for d in ("up", "down"):
        mine = np.nonzero(direction == d)[0]
        c = collections.defaultdict(lambda: [0, 0, 0])
        for t in mine:
            c[value[t]][third[t]] += 1
        counts[d] = {k: v for k, v in sorted(c.items())}
        counted = {k: ("longest" if v[2] > v[0] else "shortest" if v[0] > v[2] else None) for k, v in counts[d].items()}
        lean[d] = {k: (LEAN_RULE.get(k) if single_rule else counted[k]) for k in counts[d]}
        for k in counts[d]:                             # a stated lean that is not in the counts has no exceptions to explain
            if single_rule and lean[d][k] is not None and counted[k] != lean[d][k]:
                contradicted.append(f"{d}: the stated lean of `{k}` ({lean[d][k]}) is not in the counts {counts[d][k]}: no exceptions are listed for it")
                lean[d][k] = None
        exceptions[d] = [int(t) for t in mine if (lean[d][value[t]] == "longest" and third[t] == 0)
                         or (lean[d][value[t]] == "shortest" and third[t] == 2)]
    base_findings.contradicted = contradicted
    return value, third, counts, lean, exceptions, single_rule


def never_holds(pieces) -> dict:
    """The 32-list readings of a CX rule that holds at no trade's start of the trade day (its words are only `not`), with the words."""
    out = {}
    for rid in r32.rule_ids():
        name = r32.RULE_READING.format(id=rid)
        if rid.startswith("CX") and name in pieces and not any(w in ("buy", "sell") for w in pieces[name]):
            out[name] = out[name + REL] = r32.NEVER_HOLDS
    return out


def second_pieces(pieces, parts, value, third, exceptions, direction, list32=frozenset()):
    """P13c for one direction: every other reading with the base, the joint counts, and the readings in order."""
    n = len(pieces["trade"])
    mine = np.array([t for t in range(n) if pieces["direction"][t] == direction], np.int64)
    ex = set(exceptions[direction])
    base_sources = set().union(*[sources(p) for p in parts])
    bcodes, bwords = _factor([value[t] for t in mine])
    th = third[mine]
    is_ex = np.array([int(t) in ex for t in mine], bool)
    rows, ordered, not_ordered = [], [], []
    never = never_holds(pieces)
    for k, name in enumerate(n_ for n_ in pieces if n_ not in TRADE_FIELDS and not n_.endswith(FIGURE)):
        if sources(name) & base_sources or set_aside(name):
            continue
        if name in never:                                # a rule that holds at no trade's start: listed with its words, no place
            not_ordered.append(dict(reading=name, why=never[name]))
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
    ordered_cells = [dict(r, cells=[[b, v, s, m, l] for b, v, s, m, l in cells(r["reading"])]) for r in ordered]       # EVERY ordered reading with its cells: all are laid on the other trade days
    return rows, dict(ordered_cells=ordered_cells, not_ordered=not_ordered, block_32=block32, block_other_first_twenty=other20, ordered=ordered, first_twenty=first_twenty, dipole_place=place(DIPOLE + REL), dipole_raw_place=place(DIPOLE),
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
        every = found["order"][d][measure].get("ordered_cells")
        if every is not None:               # EVERY reading is laid on the other trade day, none left out for its place
            listed = [("32 list" if i["in_the_32_list"] else "every other reading", i) for i in every]
        else:                               # an order file of the last session holds only the first twenty and the 32 block: make the order again to lay every reading
            listed = [("first twenty overall (this order file holds no more: made before every reading was kept)", i) for i in found["order"][d][measure]["first_twenty"]] + [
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
    rows = [r + ["", ""] for r in rows]
    f = Path(out) / f"research-combine-take-{day}.json"
    if f.exists():
        for t in json.loads(f.read_text())["takes"]:
            for dep in t["depths"][1:]:
                if dep["block"]:
                    rows.append([dep["piece"], t["base_text"], t["direction"], "ticks (the mark)", dep["block"], dep["right"], dep["wrong"],
                                 json.dumps(dep["cells"]), t["mark"], t["result"] + f" (depth {dep['depth']}: right, wrong)"])
    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3], str(r[8])))
    p = Path(out) / f"pieces-{day}.csv"
    note(p, _csv(p, ["reading", "base", "direction", "length_measure", "block", "exceptions_moved_or_right", "exceptions_or_wrong",
                     "cells", "mark_ticks", "result"], rows))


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


def run(day, rows_folder, arcs_folder, out, base=None, lay_order_folders=(), lay_order=None, early_reads=10, rules_say=None):
    started = time.monotonic()
    day = str(day).replace("-", "")
    rows_folder, arcs_folder, out = Path(rows_folder).resolve(), Path(arcs_folder).resolve(), Path(out).resolve()
    for folder, what in ((rows_folder, "--rows"), (arcs_folder, "--arcs")):
        checks.need(out != folder and folder not in out.parents, f"--out {out} is inside {what} {folder}: nothing is written")
    lay_folders = list(lay_order_folders) + list(lay_order or [])
    rules_say = Path(rules_say).resolve() if rules_say else default_rules_say(rows_folder)
    pieces, dispositions, ticks, res = pieces_at_the_starts(rows_folder, day, arcs_folder, early_reads, rules_say)
    parts = parse_base(base, set(pieces), early_reads)
    tag = tag_of(parts)
    value = [" & ".join(pieces[p][t] for p in parts) for t in range(len(pieces["trade"]))]
    list32 = (r32.readings_named() | {r32.RULE_READING.format(id=i) + x for i in r32.rule_ids() if i.startswith("CX") for x in ("", REL)}
              | set(r32.table_reading_names())) & set(pieces)
    found, second, order, counts, lean, exceptions, thirds, contra = {}, {}, {}, {}, {}, {}, {}, {}
    single_rule = False
    for measure, key in MEASURES:                       # every count by both lengths: in seconds, and in tape trades
        value, thirds[measure], counts[measure], lean[measure], exceptions[measure], single_rule = base_findings(pieces, parts, key)
        contra[measure] = list(base_findings.contradicted)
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
        p = out / f"sided-readings-{day}.csv"
        sided = sided_list(res)
        note(p, _csv(p, list(sided[0]), [list(x.values()) for x in sided]))
        p = out / f"research-combine-set-aside-{day}.csv"
        note(p, _csv(p, ["reading", "why"], [[n, SET_ASIDE_WHY] for n in pieces if set_aside(n)]))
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
        placed = words_placed_among_the_day(pieces)
        rank = {}
        for m, _k in MEASURES:
            for d in ("up", "down"):
                for blk in (True, False):
                    for j, r in enumerate((x for x in order[m][d]["ordered"] if x["in_the_32_list"] == blk), 1):
                        rank[(m, d, r["reading"])] = j
        note(p, _csv(p, ["length_measure", "direction", "block", "place_in_block", "place_overall", "reading", "exceptions_moved", "exceptions",
                         "values_of_the_reading", "listed_first_twenty_overall", "listed_without_a_place_because", ORDER_WORD_COLUMN],
                     [[m, d, "1: the 32 list" if r["in_the_32_list"] else "2: every other reading", rank[(m, d, r["reading"])], i, r["reading"],
                       r["moved"], r["exceptions"], r["values"], "yes" if i <= LISTED else "", "", "yes: " + WORDS_PLACED_NOTE if r["reading"] in placed else ""]
                      for m, _k in MEASURES for d in ("up", "down") for i, r in enumerate(order[m][d]["ordered"], 1)]
                     + [[m, d, "1: the 32 list", "", "", r["reading"], "", "", "", "", r["why"], ""]
                        for m, _k in MEASURES for d in ("up", "down") for r in order[m][d]["not_ordered"]]))
        p = out / "the-32-list-readings.csv"
        lst = r32.list_rows()
        note(p, _csv(p, list(lst[0]), [list(x.values()) for x in lst]))
        p = out / f"research-combine-order-{tag}-{day}.json"
        p.write_text(json.dumps(dict(trade_day=day, base=parts, the_order_is=ORDER_ONLY, order={d: {m: dict(
            first_twenty=order[m][d]["first_twenty"], block_32=order[m][d]["block_32"], not_ordered=order[m][d]["not_ordered"],
            block_other_first_twenty=order[m][d]["block_other_first_twenty"], ordered_cells=order[m][d]["ordered_cells"], dipole_place=order[m][d]["dipole_place"]) for m, _k in MEASURES}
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
        rules_say_table=str(rules_say) if rules_say else r32.NO_TABLE,
        the_tick_pair_reading_is="each CX rule worked over the trade's start tick and the tick before it by the platform's function: not the platform's own pair of prints; "
                                 "the platform's own saying at the start tick is in the readings named 'in the platform's own table at the start tick'",
        readings=len([k for k in pieces if k not in TRADE_FIELDS and not k.endswith(FIGURE)]), base_parts=parts, base_tag=tag,
        early_reads=early_reads, early_reads_is="a count of the line's reads after the start, Greg's to change (--early-reads)",
        two_tick_counts=TWO_TICK_COUNTS_NOTE, why_the_tape_speed=WHY_TAPE_SPEED, words_placed_among_the_days_trades=WORDS_PLACED_NOTE, readings_whose_word_is_known_only_afterwards=sorted(words_placed_among_the_day(pieces)),
        lengths="the length in ticks of the daily file (its rows from the start to the end, both counted), in tape trades (both ends counted) and in seconds; every count is given by all three, ticks first",
        lean_rule="the stated rule" if single_rule else "the side with more trades on this trade day",
        exceptions=both(lambda m: {d: len(exceptions[m][d]) for d in ("up", "down")}), the_order_is=ORDER_ONLY,
        dipole_place=both(lambda m: {d: dict(relative=order[m][d]["dipole_place"], raw=order[m][d]["dipole_raw_place"]) for d in order[m]}),
        unexplained_after_the_best_second_piece=both(lambda m: {d: order[m][d]["unexplained_after_the_best"] for d in order[m]}),
        best_second_piece=both(lambda m: {d: (order[m][d]["ordered"][0] if order[m][d]["ordered"] else None) for d in order[m]}),
        first_twenty=both(lambda m: {d: [r["reading"] for r in order[m][d]["first_twenty"]] for d in order[m]}),
        no_exceptions_because=contra,
        set_aside_readings=[n for n in pieces if set_aside(n)], set_aside_why=SET_ASIDE_WHY,
        thirds=THIRDS_NOTE, first_twenty_is=FIRST_TWENTY_NOTE, ticks_counted=TICKS_NOTE, sided_readings_file=f"sided-readings-{day}.csv",
        files=written, seconds=round(time.monotonic() - started, 1),
        peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / f"research-combine-RECEIPT-{tag}-{day}.json").write_text(json.dumps(receipt, indent=1, default=str))
    return dict(receipt=receipt, pieces=pieces, dispositions=dispositions, pairs=res["pairs"], sided=sided, exceptions={d: [r for r in ex_rows] for d in ("up", "down")},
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
    ap.add_argument("--rules-say", type=Path, help="the stored rules-say table of the trade day (default: afterwards/rules-say beside the daily files, if stored)")
    ap.add_argument("--lay-order", type=Path, nargs="+", default=[])
    ap.add_argument("--early-reads", type=int, default=10, help="the line's reads after the start that the early movement is made over")
    ap.add_argument("--after", type=Path, help="the after-ticks folder of the trade day (needed with --marks)")
    ap.add_argument("--marks", help="P14: counts of ticks after the start, e.g. 50,100,200,400,800")
    ap.add_argument("--depth", type=int, default=6, help="P14: pieces taken after the base (a bound on the work)")
    ap.add_argument("--mark-base", action="append", help="P14: a base, readings joined by ' & ' (default: the nine of the first brief)")
    a = ap.parse_args(argv)
    if a.marks:
        r = run_marks(a.trade_day, a.rows, a.arcs, a.after, a.out, tuple(int(x) for x in a.marks.split(",")), a.depth, a.mark_base, a.lay_order)["receipt"]
        print(json.dumps({k: r[k] for k in ("trade_day", "marks", "rows_by_mark", "bases", "seconds", "peak_memory_mb")}, indent=1))
        return
    r = run(a.trade_day, a.rows, a.arcs, a.out, a.base, a.lay_order, early_reads=a.early_reads, rules_say=a.rules_say)["receipt"]
    print(json.dumps({k: r[k] for k in ("trade_day", "trades", "readings", "base_parts", "exceptions", "dipole_place",
                                        "unexplained_after_the_best_second_piece", "seconds", "peak_memory_mb")}, indent=1))



# ======================================================================================================================
# P14: THE READINGS MADE WHILE A TRADE IS OPEN, laid against the program's result AND the quote's own; the combining carried on
# ======================================================================================================================
MARKS = (50, 100, 200, 400, 800)
DEFAULT_MARK_BASES = ["dipole", "dipole & bid run", "dipole & ask run", "dipole & CX03", "dipole & CX04", "dipole & bid run & CX03",
                      "dipole & bid run & CX04", "dipole & ask run & CX03", "dipole & ask run & CX04"]
BID_RUN, ASK_RUN = "calc-quote_runs.bid_run_direction", "calc-quote_runs.ask_run_direction"
PROGRAM_RESULT = "result: the program's, ended by twice the mark or still open"
QUOTE_RESULT = "result: the quote's own next change, with the trade or against it"
RUN_RESULT = "result: the quote's own run in progress, its next line a step on or its end"
RESULTS = ((PROGRAM_RESULT, ("ended", "open")), (QUOTE_RESULT, ("with", "against")), (RUN_RESULT, ("step", "ended")))
SECONDS_AT = "seconds the ticks to the mark took"
TAPE_SO_FAR = "tape trades from the start to the mark"
MOVE = {"exhaustion": ("the 20-second line", "exhaustion_20s"), "dipole": ("the 60-second dipole", "dipole_60s")}
WHY_TWO_RESULTS = ("there are two results because the program ends a trade by its own rule on turns of the same line and by a wait counted in "
                   "seconds, so its result is partly that rule; the quote's result is the market's, taken from the columns added to the daily files")
MARK_WORDS = {"seconds": ("fast", "middle", "slow"), "tape": ("few", "middle", "many"), "amount": ("small", "middle", "large")}


def _daily_rows(rows_folder, day):
    pos, at = [], []
    for path in tape.stored_row_files(Path(rows_folder), parse_trade_day(day)):
        t = pq.read_table(path, columns=[tape.ROW_POSITION, "received_time_ns"])
        pos.append(t.column(0).to_numpy())
        at.append(t.column(1).to_numpy())
    return np.concatenate(pos), np.concatenate(at)


def after_values(after_folder, day, positions) -> dict:
    """The columns added to the daily files (known only afterwards) at the given positions: position -> {column: value}."""
    want = np.unique(np.asarray(positions, np.int64))
    out = {}
    for path in sorted(Path(after_folder).glob(f"after-ticks-{day}-part*.parquet")):
        t = pq.read_table(path)
        pos = t.column("after.position_on_tape").to_numpy()
        hit = np.nonzero(np.isin(pos, want))[0]
        if not len(hit):
            continue
        sub = t.take(pa.array(hit)).to_pylist()
        for r in sub:
            out[int(r["after.position_on_tape"])] = r
    return out


def _thirds_by_value(values: list, directions: list, trades: list, words: tuple) -> list:
    out = ["none"] * len(values)
    for d in ("up", "down"):
        mine = sorted((t for t in range(len(values)) if directions[t] == d and values[t] is not None), key=lambda t: (values[t], trades[t]))
        for place, t in enumerate(mine, 1):
            out[t] = words[THIRDS.index(third_of(place, len(mine)))]
    return out


def marks_rows(rows_folder, day, arcs_folder, after_folder, marks=MARKS):
    """P14a and P14b: for each mark (ticks of the daily file after the start) one row for every trade still open at it."""
    rows_folder = Path(rows_folder)
    trades = _trades(rows_folder, day, arcs_folder)
    rows_pos, rows_at = _daily_rows(rows_folder, day)
    gate = np.fromiter((p for p, _v in tape.rows_for_calculations(rows_folder, parse_trade_day(day), [])), np.int64)
    prog = {r["trade"]: r for r in pq.read_table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                                                 columns=["trade", "end_position_on_tape", "end_received_ns"]).to_pylist()}
    tape_pos = pq.read_table(rows_folder / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_numpy()
    for t in trades:
        q = prog[t["trade"]]
        t["start_row"] = int(np.searchsorted(rows_pos, t["onset_position_on_tape"], "left"))
        t["end_row"] = (int(np.searchsorted(rows_pos, q["end_position_on_tape"], "right")) - 1 if q["end_position_on_tape"] is not None
                        else int(np.searchsorted(rows_at, q["end_received_ns"], "right")) - 1)
    chosen, left_out = {}, {}
    gated = set(gate.tolist())
    for m in marks:
        sel = []
        left_out[str(m)] = {d: dict(mark_row_not_a_gated_tick=0, mark_row_beyond_the_daily_file=0) for d in ("up", "down")}
        for k, t in enumerate(trades):
            row = t["start_row"] + m
            if t["end_row"] <= row:
                continue                                # not open at the mark
            if row >= len(rows_pos):
                left_out[str(m)][t["direction"]]["mark_row_beyond_the_daily_file"] += 1
            elif int(rows_pos[row]) not in gated:
                left_out[str(m)][t["direction"]]["mark_row_not_a_gated_tick"] += 1
            else:
                sel.append(k)
        chosen[m] = sel
    positions = sorted({int(rows_pos[trades[k]["start_row"] + m]) for m in marks for k in chosen[m]})
    res = rs.read_columns(rows_folder, day, positions=positions)
    starts = [t["onset_position_on_tape"] for t in trades]
    raw = r32.raw_rows(rows_folder, day, starts + positions)
    after = after_values(after_folder, day, positions)
    out, disp = {}, None
    for m in marks:
        sel = chosen[m]
        T = [trades[k] for k in sel]
        mark_pos = np.array([rows_pos[t["start_row"] + m] for t in T], np.int64)
        idx = np.searchsorted(res["gp"], mark_pos)
        side = [t["side"] for t in T]
        read, disp = readings_at(res, idx, side, rows_folder, day)
        row = {k: [t[k] for t in T] for k in ("trade", "side", "direction", "kind_of_ending", "onset_position_on_tape", "start_row", "end_row")}
        row["mark"] = [m] * len(T)
        row["mark_position_on_tape"] = mark_pos.tolist()
        row.update(read)
        trade_numbers, directions = row["trade"], row["direction"]
        seconds = [(int(rows_at[t["start_row"] + m]) - int(rows_at[t["start_row"]])) / 1e9 for t in T]
        tapes = [int(np.searchsorted(tape_pos, mp, "right")) - int(np.searchsorted(tape_pos, t["onset_position_on_tape"], "left")) for t, mp in zip(T, mark_pos)]
        row[SECONDS_AT + FIGURE], row[TAPE_SO_FAR + FIGURE] = seconds, tapes
        row[SECONDS_AT] = _thirds_by_value(seconds, directions, trade_numbers, MARK_WORDS["seconds"])
        row[TAPE_SO_FAR] = _thirds_by_value(tapes, directions, trade_numbers, MARK_WORDS["tape"])
        row[SECONDS_AT + " & " + TAPE_SO_FAR] = [f"{a} | {b}" for a, b in zip(row[SECONDS_AT], row[TAPE_SO_FAR])]
        for key, (words, col) in MOVE.items():
            delta = []
            for t, mp in zip(T, mark_pos):
                a, b = raw[t["onset_position_on_tape"]][col[:col.index("_")]], raw[int(mp)][col[:col.index("_")]]
                delta.append(None if a is None or b is None else b - a)
            amount = [None if d is None else abs(d) for d in delta]
            nm = f"how far {words} has moved since the start"
            row[nm + " (amount)" + FIGURE] = delta
            row[nm + " (amount)"] = _thirds_by_value(amount, directions, trade_numbers, MARK_WORDS["amount"])
            row[nm + " (direction relative to the trade)"] = ["none" if d is None or d == 0 else ("own" if (d > 0) == (s == "buy") else "other") for d, s in zip(delta, side)]
            row[nm + ": amount & direction"] = [f"{a} | {b}" for a, b in zip(row[nm + " (amount)"], row[nm + " (direction relative to the trade)"])]
        # the program's own result, in ticks of the daily file
        row[PROGRAM_RESULT] = ["ended" if t["end_row"] <= t["start_row"] + 2 * m else "open" for t in T]
        row["ticks_it_went_on"] = [t["end_row"] - (t["start_row"] + m) for t in T]
        # the quote's own result, from the columns added to the daily files, for the quote the trade would be closed at
        qres, qticks, rres = [], [], []
        for t, mp in zip(T, mark_pos):
            a = after[int(mp)]
            q = "best_bid" if t["side"] == "buy" else "best_ask"
            d = a[f"after.{q}.next_change_direction"]
            with_ = {"up": t["side"] == "buy", "down": t["side"] == "sell"}.get(d)
            qres.append("no result" if with_ is None else ("with" if with_ else "against"))
            qticks.append(None if with_ is None else a[f"after.{q}.next_change_ticks_between"] + 1)
            nl = a[f"after.move_in_progress_on_{q}.next_line"]
            rres.append(nl[0] if nl and nl[0] in ("step", "ended") else "no result")
        row[QUOTE_RESULT], row["ticks_to_the_quotes_next_change"], row[RUN_RESULT] = qres, qticks, rres
        out[m] = row
    return out, disp, len(res["gp"]), left_out


def _groups(codes_list):
    key = np.zeros(len(codes_list[0]), np.int64) if codes_list else None
    for c in codes_list:
        _u, key = np.unique(key * (int(c.max()) + 1) + c, return_inverse=True)
        key = key.reshape(-1).astype(np.int64)
    return key


def combine_take(row: dict, result_key: str, words: tuple, base_parts: list, list32: set, depth: int) -> dict:
    """P14c: a base, then the next piece that leaves the fewest rows on the wrong side (the 32 list tried first), again on what is
    left, to `depth` pieces. Rows with no result are left out (counted)."""
    a_word, b_word = words
    keep = [i for i, w in enumerate(row[result_key]) if w in (a_word, b_word)]
    n = len(keep)
    y = np.array([row[result_key][i] == b_word for i in keep], bool)
    base_sources = set().union(*[sources(b) for b in base_parts])
    names = [k for k in row if k not in TRADE_FIELDS and not k.endswith(FIGURE) and isinstance(row[k], list) and not k.startswith("result:")
             and k not in ("trade", "side", "direction", "kind_of_ending", "mark", "mark_position_on_tape", "start_row", "end_row",
                           "ticks_it_went_on", "ticks_to_the_quotes_next_change", "onset_position_on_tape")]
    cands, not_taken = [], []
    for k in names:
        if sources(k) & base_sources or k in base_parts:
            continue
        if set_aside(k):
            not_taken.append((k, SET_ASIDE_WHY))
            continue
        codes, vocab = _factor([row[k][i] for i in keep]) if n else (np.zeros(0, np.int64), [])
        if len(vocab) < 2:
            not_taken.append((k, "one reading only on these rows"))
        elif len(vocab) > n // 2:
            not_taken.append((k, "a name of the row: more readings than half the rows"))
        else:
            cands.append((k, codes, len(vocab)))
    base_codes = [_factor([row[b][i] for i in keep])[0] for b in base_parts]
    joint = _groups(base_codes) if n else np.zeros(0, np.int64)

    def wrong_of(j):
        a = np.bincount(j[~y], minlength=int(j.max()) + 1) if n else np.zeros(1, int)
        b = np.bincount(j[y], minlength=int(j.max()) + 1) if n else np.zeros(1, int)
        return int(np.minimum(a, b).sum())

    def cells(j, pieces_taken):
        out = []
        for g in range(int(j.max()) + 1 if n else 0):
            rows_g = np.nonzero(j == g)[0]
            first = keep[rows_g[0]]
            out.append([row[b][first] for b in base_parts] + [row[pn][first] for pn in pieces_taken] +
                       [int((~y[rows_g]).sum()), int(y[rows_g].sum())])
        return out
    taken, depths = [], []
    wrong = wrong_of(joint) if n else 0
    depths.append(dict(depth=0, piece="(the base)", block="", right=n - wrong, wrong=wrong, candidates_32_list=[], candidates_other=[],
                       cells=cells(joint, [])))
    for d in range(1, depth + 1):
        if wrong == 0 or n == 0:
            break
        a_ = np.bincount(joint[~y], minlength=int(joint.max()) + 1)
        b_ = np.bincount(joint[y], minlength=int(joint.max()) + 1)
        act = ((a_ > 0) & (b_ > 0))[joint]                  # rows in groups that hold both results: the only ones a piece can still move
        _u, jj = np.unique(joint[act], return_inverse=True)
        jj = jj.reshape(-1)
        ya = y[act]
        scored = []
        for order_i, (k, codes, K) in enumerate(cands):
            if k in taken:
                continue
            key = jj * K + codes[act]
            size = (int(jj.max()) + 1) * K
            w = int(np.minimum(np.bincount(key[~ya], minlength=size), np.bincount(key[ya], minlength=size)).sum())
            scored.append((w, order_i, k))
        scored.sort()
        b32 = [x for x in scored if x[2] in list32]
        other = [x for x in scored if x[2] not in list32]
        pick = next((x for x in b32 if x[0] < wrong), None) or next((x for x in other if x[0] < wrong), None)
        four = lambda L: [dict(reading=x[2], wrong_after=x[0]) for x in L]       # EVERY scored candidate's count is written, none cut to a first four
        if pick is None:
            depths.append(dict(depth=d, piece="(none leaves fewer rows on the wrong side)", block="", right=n - wrong, wrong=wrong,
                               candidates_32_list=four(b32), candidates_other=four(other), cells=cells(joint, taken)))
            break
        k = pick[2]
        codes = next(c for kk, c, K in cands if kk == k)
        taken.append(k)
        K = max(c[2] for c in cands if c[0] == k)
        _u, joint = np.unique(joint * K + codes, return_inverse=True)
        joint = joint.reshape(-1).astype(np.int64)
        wrong = pick[0]
        depths.append(dict(depth=d, piece=k, block="32 list" if k in list32 else "other", right=n - wrong, wrong=wrong,
                           candidates_32_list=four(b32), candidates_other=four(other), cells=cells(joint, taken)))
    return dict(rows=n, left_out_for_no_result=len(row[result_key]) - n, base=base_parts, pieces=taken, depths=depths, not_taken=not_taken,
                kept_rows=keep, y=y.tolist())


def _mark_bases(names: set, text_list):
    alias = {"dipole": DIPOLE_COL_REL, "bid run": BID_RUN, "ask run": ASK_RUN, "CX03": r32.RULE_READING.format(id="CX03") + REL,
             "CX04": r32.RULE_READING.format(id="CX04") + REL}
    out = []
    for text in text_list:
        parts = [alias.get(x.strip(), x.strip()) for x in text.split(" & ")]
        checks.need(all(p in names for p in parts), "a base reading is not laid: %s" % [p for p in parts if p not in names])
        out.append((text, parts))
    return out


DIPOLE_COL_REL = DIPOLE + REL


def _lean_cells(depth_cells):
    """cell words -> the result side that has more rows: 1 the second result word, 0 the first, 2 a tie (the cell leans to neither: a tie is not given to the first result word)."""
    return {tuple(c[:-2]): (2 if c[-1] == c[-2] else 1 if c[-1] > c[-2] else 0) for c in depth_cells}


def lay_one(row, result_key, words, take_found) -> list:
    """The pieces found on another trade day, in the same order, counted on this one."""
    a_word, b_word = words
    keep = [i for i, w in enumerate(row[result_key]) if w in (a_word, b_word)]
    y = np.array([row[result_key][i] == b_word for i in keep], bool)
    lines, prev_right, stop, per_depth = [], None, None, {}
    for dep in take_found["depths"]:
        names = take_found["base"] + take_found["pieces"][:dep["depth"]]
        if not all(nm in row for nm in names):
            lines.append(dict(depth=dep["depth"], right_found=dep["right"], wrong_found=dep["wrong"], right_here=None, wrong_here=None,
                              not_covered_here=None, word="a piece is not laid on this trade day", rows=len(keep)))
            continue
        lean = _lean_cells(dep["cells"])
        right = wrong = missing = 0
        bad = []
        for pos_, i in enumerate(keep):
            cell = tuple(row[nm][i] for nm in names)
            if cell not in lean:
                missing += 1
                bad.append((i, cell, "no lean found for this joint reading"))
            elif lean[cell] == 2:
                missing += 1
                bad.append((i, cell, "the joint reading's cell is a tie: it leans to neither result"))
            elif lean[cell] == int(y[pos_]):
                right += 1
            else:
                wrong += 1
                bad.append((i, cell, "on the wrong side of its joint reading's lean"))
        per_depth[dep["depth"]] = bad
        word = ("the base" if dep["depth"] == 0 else "adds right rows here" if prev_right is not None and right > prev_right else "adds no right rows here")
        if word == "adds no right rows here" and stop is None:
            stop = dep["depth"] - 1
        lines.append(dict(depth=dep["depth"], right_found=dep["right"], wrong_found=dep["wrong"], right_here=right, wrong_here=wrong,
                          not_covered_here=missing, word=word, rows=len(keep)))
        prev_right = right
    if stop is None:
        stop = take_found["depths"][-1]["depth"] if take_found["depths"] else 0
    for ln in lines:
        ln["stop_depth_here"] = stop
    return lines, [dict(zip(("row", "joint_reading", "why"), b)) for b in per_depth.get(stop, [])], stop


def run_marks(day, rows_folder, arcs_folder, after_folder, out, marks=MARKS, depth=6, bases=None, lay_order=()):
    started = time.monotonic()
    day = str(day).replace("-", "")
    rows_folder, arcs_folder, after_folder, out = Path(rows_folder).resolve(), Path(arcs_folder).resolve(), Path(after_folder).resolve(), Path(out).resolve()
    for folder, what in ((rows_folder, "--rows"), (arcs_folder, "--arcs"), (after_folder, "--after")):
        checks.need(out != folder and folder not in out.parents, f"--out {out} is inside {what} {folder}: nothing is written")
    rows, disp, ticks, left_out = marks_rows(rows_folder, day, arcs_folder, after_folder, marks)
    names = set(rows[marks[0]])
    list32 = (r32.readings_named() | {r32.RULE_READING.format(id=i) + x for i in r32.rule_ids() if i.startswith("CX") for x in ("", REL)}) & names
    chosen = _mark_bases(names, bases or DEFAULT_MARK_BASES)
    takes = []
    for text, parts in chosen:
        for m in marks:
            for d in ("up", "down"):
                sub = {k: [v[i] for i in range(len(v)) if rows[m]["direction"][i] == d] for k, v in rows[m].items() if isinstance(v, list)}
                for result_key, words in RESULTS:
                    t = combine_take(sub, result_key, words, parts, list32, depth)
                    t.update(base_text=text, mark=m, direction=d, result=result_key, words=words, tag=tag_of_marks(parts))
                    takes.append(t)
    laid, unexplained = [], []
    for folder in list(lay_order):
        for f in sorted(Path(folder).glob("research-combine-take-*.json")):
            j = json.loads(f.read_text())
            for tk in j["takes"]:
                if tk["mark"] not in rows:
                    continue
                sub = {k: [v[i] for i in range(len(v)) if rows[tk["mark"]]["direction"][i] == tk["direction"]] for k, v in rows[tk["mark"]].items() if isinstance(v, list)}
                lines, bad, stop = lay_one(sub, tk["result"], tuple(tk["words"]), tk)
                for line in lines:
                    laid.append(dict(line, found_on=j["trade_day"], base=tk["base_text"], mark=tk["mark"], direction=tk["direction"], result=tk["result"]))
                for b in bad:
                    unexplained.append([j["trade_day"], tk["base_text"], tk["mark"], tk["direction"], tk["result"], stop, sub["trade"][b["row"]],
                                        sub[tk["result"]][b["row"]], " ; ".join(b["joint_reading"]), b["why"]])
    out.mkdir(parents=True, exist_ok=True)
    written, made = [], []

    def note(path, n, **more):
        made.append(path)
        written.append(dict(path=path.name, rows=n, bytes=path.stat().st_size, sha256=_sha(path), source=SOURCE, to_be_placed=PLACE,
                            why="a trade's length and the quote's next change are known only afterwards", **more))
    try:
        keys = list(rows[marks[0]])
        stacked = {k: sum((rows[m][k] for m in marks), []) for k in keys}
        p = out / f"research-combine-marks-{day}.parquet"
        pq.write_table(pa.table({k: pa.array(v) for k, v in stacked.items()}), p, compression="zstd")
        note(p, len(stacked["trade"]))
        p = out / f"research-combine-marks-dispositions-{day}.csv"
        note(p, _csv(p, list(disp[0]), [list(d.values()) for d in disp]))
        p = out / f"research-combine-take-{day}.csv"
        lines = []
        for t in takes:
            for dep in t["depths"]:
                lines.append([t["base_text"], t["mark"], t["direction"], t["result"], t["rows"], t["left_out_for_no_result"], dep["depth"], dep["piece"],
                              dep["block"], dep["right"], dep["wrong"], json.dumps(dep["candidates_32_list"]), json.dumps(dep["candidates_other"])])
        note(p, _csv(p, ["base", "mark_ticks", "direction", "result", "rows", "rows_with_no_result", "depth", "piece_taken", "block", "right", "wrong",
                         "candidates_32_list", "candidates_other"], lines))
        p = out / f"research-combine-take-{day}.json"
        p.write_text(json.dumps(dict(trade_day=day, depth_bound=depth, marks=list(marks), takes=[
            {k: v for k, v in t.items() if k not in ("kept_rows", "y")} for t in takes]), indent=1, default=str))
        note(p, len(takes))
        p = out / f"research-combine-take-not-taken-{day}.csv"
        seen = {}
        for t in takes:
            for k, why in t["not_taken"]:
                seen.setdefault(k, why)
        note(p, _csv(p, ["reading", "why_it_is_not_taken"], [[k, v] for k, v in seen.items()]))
        if laid:
            for f in sorted({x["found_on"] for x in laid}):
                p = out / f"research-combine-take-laid-from-{f}-on-{day}.csv"
                mine = [x for x in laid if x["found_on"] == f]
                note(p, _csv(p, list(mine[0]), [list(x.values()) for x in mine]))
                p = out / f"research-combine-take-unexplained-from-{f}-on-{day}.csv.gz"
                note(p, _csv(p, ["found_on", "base", "mark_ticks", "direction", "result", "stop_depth_here", "trade", "result_here", "joint_reading", "why"],
                             [u for u in unexplained if u[0] == f], gz=True),
                     all_readings_of_each_row="in research-combine-marks-%s.parquet, by (mark, trade)" % day)
        _write_pieces_table(out, day, note)
    except BaseException:
        for q in made:
            q.unlink(missing_ok=True)
        raise
    receipt = dict(two_tick_counts=TWO_TICK_COUNTS_NOTE, words_placed_among_the_days_trades=WORDS_PLACED_NOTE,
        what="the readings made while a trade is open, laid against the program's result and the quote's own; counts only; PROVISIONAL AND GROSS",
        trade_day=day, marks=list(marks), marks_are="counts of ticks of the daily file after the trade's start, Greg's to change (--marks)",
        depth_bound=depth, depth_bound_is="a bound on the work, not a finding", why_two_results=WHY_TWO_RESULTS,
        rows_by_mark={m: len(rows[m]["trade"]) for m in marks}, trades_left_out_of_a_mark=left_out,
        trades_left_out_of_a_mark_are="trades still open at the mark whose mark row is not a tick of the rows gate, or lies beyond the daily file: counted, not read",
        thirds=THIRDS_NOTE, bases=[t for t, _p in chosen], ticks_read=ticks,
        set_aside_readings=[n for n in names if set_aside(n)], set_aside_why=SET_ASIDE_WHY,
        stop="a piece is kept only if it leans the same way on the other trade days: see the take-laid files, the first depth that adds no right rows there",
        files=written, seconds=round(time.monotonic() - started, 1),
        peak_memory_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / f"research-combine-marks-RECEIPT-{day}.json").write_text(json.dumps(receipt, indent=1, default=str))
    return dict(receipt=receipt, rows=rows, takes=takes, laid=laid)


def tag_of_marks(parts):
    return "marks-" + tag_of(parts).replace("+", "_")


if __name__ == "__main__":
    main()
