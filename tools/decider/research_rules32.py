"""THE 32 STARTING RULES' OWN READINGS (ticket 48, P13f): what each rule reads, and the same thing as a reading at a tick.

Greg, 2026-11-30: "Start with our 32 list and see if something fills more gaps. And these findings can be used for more than one
strategy." The 32 rules (CX01 to CX15, CL01 to CL17) are in the platform checkout (`paper_platform/rules/*.json`, read by
`paper_platform/rulebook.py`; the CL rules' logic lives in `paper_platform/claude_rules.py` and the engine). NOTHING THERE IS CHANGED
OR REWRITTEN: the rule files are read, and the platform's own `rulebook.confirmation` is CALLED.

THE LIST (`the-32-list-readings.csv`): for EVERY rule, each term its conditions read, the rule and the line it comes from, and the research
reading that is the same thing at a tick, or "no stored reading" with the reason. The CX rules are listed from their JSON conditions
(every operand of every condition, opening and closing); the CL rules from the terms of their trigger, decided-at, side and closing lines
(their logic is code and state, not conditions on stored values: most terms have no stored reading at a tick).

THE WHOLE CONDITION AT A TICK: for a CX rule, `rulebook.confirmation(rule, p, q)` with q = the tick and p = the tick before it (rows made
from the stored daily files the way `paper_platform/inputs.py` makes them: price and aggressor only on a trade, the best bid and offer,
the exchange event's first position, the 60-second dipole and the 20-second exhaustion). The platform pairs two PRINTS; here the pair is a
tick and the tick before it, and the list says so. The CL rules need the engine's state: no reading is laid for them.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from root import checks, tape
from root.calendar import parse_trade_day

PLATFORM = Path("/home/user/paper-trading-platform")
DIPOLE_COL, EXHAUSTION_COL = "calc-research_columns.dipole_60s", "calc-research_columns.exhaustion_20s"
CHANGE = "change since the tick before: "
RULE_READING = "rule {id}: its condition worked over this tick and the tick before it (the platform's function, not the platform's pair of prints)"
MISSING_READING = "rule {id}: a field the rule reads is missing over this tick and the tick before it (not the platform's pair of prints)"
TABLE_READING = "rule {id} {column} in the platform's own table at the start tick"
TABLE_COLUMNS = ("armed", "fires", "closes")
NO_TABLE = "no rules-say table is stored for this trade day: the readings in the platform's own table are not laid"
NONE_MISSING = "no field missing"
NEVER_HOLDS = ("says neither buy nor sell over the tick and the tick before it at any trade's start on this trade day (the tick pair is not the platform's "
               "pair of prints; see the readings in the platform's own table): listed here, no place in the order")
NO_BOUNDARY = ("no stored reading at the opening tick: it is a later tick's value (the closing tick t), not the opening tick's")

_RB = None


def rulebook(platform: Path = PLATFORM):
    """The platform's own rulebook module, loaded from its file (the platform's `root` package is not imported)."""
    global _RB
    if _RB is None:
        spec = importlib.util.spec_from_file_location("paper_platform_rulebook", Path(platform) / "paper_platform" / "rulebook.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _RB = mod
    return _RB


def rule_ids(platform: Path = PLATFORM) -> list:
    return sorted(rulebook(platform).catalogue())


# ---- what a CX term is, as a reading at a tick -----------------------------------------------------------------------------
def _term_reading(side: str, field: str, other: str) -> tuple:
    """(reading, status, why) of one operand `p.x` / `q.x` / `t.x` of a CX condition."""
    if side == "t":
        return "", "no stored reading", NO_BOUNDARY
    if field in ("dipole", "exhaustion"):
        col = DIPOLE_COL if field == "dipole" else EXHAUSTION_COL
        if side == "q":
            return col, "stored reading", "the line's side of zero at the tick (above zero, zero, below zero)"
        return "", "no stored reading", f"the {field} at the tick before: the same column read one tick earlier, not a reading at this tick"
    if field in ("bid", "ask"):
        col = "rows.best_bid" if field == "bid" else "rows.best_ask"
        if other.startswith(("p.", "q.")) and other.split(".")[1] == field:
            return CHANGE + col, "stored reading", f"{field} against the {field} at the tick before: rose, fell or the same"
        return "", "no stored reading", f"the {field} at one tick against another thing"
    if field == "event":
        return CHANGE + "rows.exchange_event", "stored reading", "the exchange event against the tick before's: the same, or not"
    if field == "aggressor":
        return "rows.action = T and rows.side", "stored reading", "the print's side (B or A) on a trade tick: two stored words, the action and the side"
    if field == "price":
        return "", "no stored reading", ("the platform's price is the trade print's price and None on a tick that is not a trade; "
                                          "the daily file's `price` holds an order's price on other ticks")
    return "", "no stored reading", "not a stored reading"


def _cx_rows(rule: dict) -> list:
    rows = []
    sections = [(k, v) for k, v in rule.items() if isinstance(v, list) and v and isinstance(v[0], str)]
    for k, v in rule.items():
        if isinstance(v, dict):
            sections += [(f"{k}.{kk}", vv) for kk, vv in v.items() if isinstance(vv, list) and vv and isinstance(vv[0], str)]
    for section, conds in sections:
        for line, cond in enumerate(conds, 1):
            left, op, right = cond.split()
            for term, other in ((left, right), (right, left)):
                if "." not in term:
                    continue
                side, field = term.split(".")
                reading, status, why = _term_reading(side, field, other)
                rows.append(dict(rule=rule["id"], role=rule["role"], where=f"{rule['id']}.json: {section}, condition {line}",
                                 condition=cond, term=term, research_reading=reading, status=status, why=why))
    return rows


# CL rules: the terms of their lines (their logic is code and state). (term, reading or "", why)
RUNS = "calc-quote_runs"
CL_TERMS = {
    "CL01": [("a run of the best offer up takes its second step (mirror: the best bid down)", RUNS + ".ask_run_direction / " + RUNS + ".ask_run_moves",
              "the run's direction is stored as a word; its step number is stored as a number read only by its side of zero, so 'second' is not a stored reading"),
             ("every order at the first level left by being FILLED", "", "engine state: the cohort of orders at the level; the row says only what happened to one order"),
             ("no step back by the end of the exchange event", "", "engine state across the event")],
    "CL02": [("a run of the best offer up takes its second step", RUNS + ".ask_run_direction / " + RUNS + ".ask_run_moves", "as CL01"),
             ("every order at the first level was PULLED, none filled", "", "engine state: the cohort of orders at the level")],
    "CL03": [("the best offer steps up (a run starts)", CHANGE + "rows.best_ask", "rose at this tick"),
             ("the order whose leaving moved it was FILLED, in an event that holds a buy", "rows.what_happened", "the word for the order's leaving; the event's buy is not one stored word")],
    "CL04": [("since the best offer took its price, size has been filled there and none pulled, added or moved", "", "engine state: the level's history since it took its price")],
    "CL05": [("a trade leg makes its first step", "", "the leg's step is stored in calc-leg_peaks facts, not as a column at each tick"),
             ("one of the two quotes is no longer where it stood at the leg's first trade", "", "needs the leg's first trade: engine state"),
             ("the exhaustion line is on the leg's side", EXHAUSTION_COL + " | relative to the trade", "the line's side at the tick, said relative to a side")],
    "CL06": [("since the last tick either quote stepped down, the best bid has stepped up and the best offer has stepped up", "", "engine state: two quotes' steps since a tick"),
             ("the best offer is not at or below the best bid", "which is larger: rows.best_bid against rows.best_ask", "the which-is-larger of the best bid against the best offer, if laid on this trade day")],
    "CL07": [("a hump of the exhaustion line begins on a trade", "", "stored as humps in crypto-ng-tick-humps, not as a column at each tick"),
             ("the dipole line just before that trade was on the hump's side", DIPOLE_COL + " | relative to the trade", "the dipole's side at a tick; 'just before' is the tick before")],
    "CL08": [("a hump begins on a trade while the dipole was on the other side", DIPOLE_COL + " | relative to the trade", "as CL07"),
             ("then the quote the hump is hitting steps away in a later event", "", "engine state: a later event")],
    "CL09": [("the best offer steps up because the order whose leaving moved it was CANCELLED, no trade in that event", CHANGE + "rows.best_ask / rows.what_happened",
              "the step is a change at the tick; the cancel is the row's word; 'no trade in the event' is not one stored word")],
    "CL10": [("a run of either quote takes its second step", RUNS + ".bid_run_direction / " + RUNS + ".ask_run_direction / " + RUNS + ".bid_run_moves / " + RUNS + ".ask_run_moves", "as CL01"),
             ("the dipole line stands on the other side", DIPOLE_COL + " | relative to the trade", "the dipole's side at the tick")],
    "CL11": [("as CL10 (the other side of CL10)", RUNS + ".bid_run_direction / " + RUNS + ".ask_run_direction / " + RUNS + ".bid_run_moves / " + RUNS + ".ask_run_moves", "as CL10"),
             ("the dipole line stands on the other side", DIPOLE_COL + " | relative to the trade", "the dipole's side at the tick")],
    "CL12": [("an order at the best offer is traded against and straight after shows the same size or more", "rows.what_happened", "an order's size after a fill: stored per message; 'the first time on that order' is engine state")],
    "CL13": [("one exchange event holds a trade that fills through more than one price level, one aggressor side", "", "engine state across the event's messages")],
    "CL14": [("the best bid has been stepping up and has not stepped back", "", "engine state: the run so far"),
             ("the first sell since its latest step prints at the level that step made", "", "engine state: the first sell since the step")],
    "CL15": [("a run of two steps or more ended; the run back made one step and ended; the quote stepped the original way again", "", "engine state: the two runs before")],
    "CL16": [("a step of the quote first shown by a print with no side", "rows.side = N and rows.action = T", "the print's side word N (no side) on a trade tick; 'first shown' is engine state")],
    "CL17": [("a print with no side trades at its own best offer, the first such print since that quote stepped", "rows.side = N and rows.action = T", "the side word N on a trade tick; 'the first since the quote stepped' is engine state")],
}
CL_ROLE = "entry"


def list_rows(platform: Path = PLATFORM) -> list:
    """Every rule, every term: nothing is left off."""
    rb = rulebook(platform)
    rows = []
    for rid, rule in sorted(rb.catalogue().items()):
        if rule["family"] == "CX":
            rows += _cx_rows(rule)
        else:
            rule_name = RULE_READING.format(id=rid)
            for term, reading, why in CL_TERMS[rid]:
                rows.append(dict(rule=rid, role=rule["role"], where=f"{rid}.json specification: trigger, decided at, side and closing lines "
                                 "(logic in paper_platform/claude_rules.py and the engine)", condition="", term=term,
                                 research_reading=reading, status="stored reading" if reading else "no stored reading",
                                 why=why if why else "needs the engine's state"))
    for rid, rule in sorted(rb.catalogue().items()):
        if rule["family"] == "CX":
            rows.append(dict(rule=rid, role=rule["role"], where=f"{rid}.json: confirm_all (the whole opening condition)", condition="all of confirm_all",
                             term="the whole condition", research_reading=RULE_READING.format(id=rid), status="stored reading",
                             why="the platform's own rulebook.confirmation called on this tick and the tick before it (a tick pair, not the platform's print pair)"))
        else:
            rows.append(dict(rule=rid, role=rule["role"], where=f"{rid}: the whole condition", condition="", term="the whole condition",
                             research_reading="", status="no stored reading", why="needs the engine's state: no reading is laid for it"))
    return rows


def readings_named(platform: Path = PLATFORM) -> set:
    """The research readings the 32 list names (for the first block of the second pieces)."""
    names = set()
    for r in list_rows(platform):
        for part in r["research_reading"].replace(" / ", "|").split("|"):
            part = part.strip()
            if part and part.startswith(("calc-", "rows.", "which is larger", CHANGE, "rule CX")):
                names.add(part)
                if part.startswith("calc-"):
                    names.add(part + " | relative to the trade")
    return names


# ---- the whole condition at a tick -----------------------------------------------------------------------------------------
def raw_rows(rows_folder: Path, day: str, positions) -> dict:
    """position -> the row the platform's inputs would hand it, from the stored daily files."""
    trade_day = parse_trade_day(day)
    want = np.unique(np.asarray(positions, np.int64))
    out = {}
    for path in tape.stored_row_files(Path(rows_folder), trade_day):
        t = pq.read_table(path, columns=["position_on_tape", "action", "side", "price", "best_bid", "best_ask", "exchange_event"])
        pos = t.column(0).to_numpy()
        idx = np.nonzero(np.isin(pos, want))[0]
        if not len(idx):
            continue
        part = path.name.replace("rows-", "calc-research_columns-")
        c = pq.read_table(Path(rows_folder) / part, columns=["position_on_tape", "dipole_60s", "exhaustion_20s"])
        checks.need(np.array_equal(c.column(0).to_numpy(), pos), f"{part} is not lined up with {path.name}")
        cols = {n: t.column(n).to_pylist() for n in t.schema.names}
        dip, exh = c.column(1).to_pylist(), c.column(2).to_pylist()
        for i in idx:
            trade = cols["action"][i] == "T"
            out[int(pos[i])] = dict(position=int(pos[i]), event=cols["exchange_event"][i], bid=cols["best_bid"][i], ask=cols["best_ask"][i],
                                    trade=trade, price=cols["price"][i] if trade else None,
                                    aggressor=cols["side"][i] if trade and cols["side"][i] in ("B", "A") else None,
                                    dipole=dip[i], exhaustion=exh[i])
    return out


def conditions_with_missing_at(rows_folder: Path, day: str, pairs: list, platform: Path = PLATFORM) -> tuple:
    """For each (p position, q position) pair, by the platform's own `rulebook.confirmation`: (said, missing). `said`: rule id -> the
    words 'buy', 'sell' or 'not' ('not' too where a field the rule reads is missing: that is read on its own in `missing`).
    `missing`: rule id -> the name of the first field the rule reads that is missing at the pair, or NONE_MISSING."""
    rb = rulebook(platform)
    rows = raw_rows(rows_folder, day, [x for pq_ in pairs for x in pq_])
    said = {rid: [] for rid, r in rb.catalogue().items() if r["family"] == "CX"}
    missing = {rid: [] for rid in said}
    for p, q in pairs:
        for rid in said:
            side, gaps = rb.confirmation(rb.catalogue()[rid], rows[p], rows[q])
            said[rid].append(side if side else "not")
            missing[rid].append(gaps[0] if not side and gaps else NONE_MISSING)
    return said, missing


def conditions_at(rows_folder: Path, day: str, pairs: list, platform: Path = PLATFORM) -> dict:
    """For each (p position, q position) pair: rule id -> 'buy', 'sell' or 'not' by the platform's own `rulebook.confirmation`."""
    return conditions_with_missing_at(rows_folder, day, pairs, platform)[0]


# ---- what each rule says in the platform's own table at the start tick ------------------------------------------------------
def table_reading_names(ids=None):
    """Every name of a reading taken from the rules-say table, for the 32 block: each rule, `armed`, `fires` (and each of them relative to the trade) and `closes`."""
    out = []
    for rid in (ids or rule_ids()):
        for col in TABLE_COLUMNS:
            out.append(TABLE_READING.format(id=rid, column=col))
            if col != "closes":
                out.append(TABLE_READING.format(id=rid, column=col) + " | relative to the trade")
    return out


def says_at(rules_say_folder, day: str, positions) -> dict:
    """position order -> {reading name: words}: each rule's `armed`, `fires` and `closes` in the stored rules-say table at the given tick positions
    (`closes` as `closes` / `does not close`). Raises where a position is not in the table."""
    import glob
    want = np.asarray(positions, np.int64)
    files = sorted(glob.glob(str(Path(rules_say_folder) / f"calc-rules_say-{day}-part*.parquet")))
    checks.need(bool(files), f"{rules_say_folder}: no rules-say table (calc-rules_say-{day}-part*.parquet)")
    names = [n for n in pq.read_schema(files[0]).names if n.endswith(tuple("__" + c for c in TABLE_COLUMNS))]
    found = {}
    for f in files:
        t = pq.read_table(f, columns=["position_on_tape"] + names)
        pos = t.column(0).to_numpy()
        j = np.nonzero(np.isin(pos, want))[0]
        if not len(j):
            continue
        sub = t.take(j)
        for k, p in enumerate(pos[j]):
            found[int(p)] = {n: sub.column(n)[k].as_py() for n in names}
    checks.need(all(int(p) in found for p in want), "a position asked for is not in the rules-say table")
    out = {}
    for n in names:
        rid, col = n.split("__")
        words = [found[int(p)][n] for p in want]
        if col == "closes":
            words = ["closes" if w else "does not close" for w in words]
        out[TABLE_READING.format(id=rid, column=col)] = words
    return out
