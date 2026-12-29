"""AFTER A RUN OF `tools.decider.real_time_feed`, AND ONLY THEN (the plan's C3): what the run made against the calculations
made afterwards.

  python3 -m tools.decider.real_time_compare --run <the run's --out> --stored <the full daily files> --out <folder>
          [--stored-trades <a stored stack-trades.jsonl.gz>]

(a) Everything given back against the three placed layers (none missing, none extra, the same tick, the same value in
every column made) and what was made inside against the stored line files, the research columns, the hump table, the join
table and the fitting's two tables. CALLS ARE MATCHED by line, tick and way, then by their order inside the tick, never by
the hump's number; the map of keys is written. Reads are matched by (moment, made by a trade or by trades leaving) and
humps by (line, moment, side). A NUMBER THAT ONLY MOVED (a read's place in its line, a hump's number) is written once, where
it moves, as `number`. A row made twice, or stored twice, is a difference. WHEN a made row of the three layers was handed
is held too (its own section, `when handed`): at its origin's place, its call's tick or its close's place. (b) With
--stored-trades, the trader's records against it, field for field, the calls' keys translated by that map, and each
stack's counts of the two headers (all of `stack_trader.COUNT_NAMES`). NOT COMPARED in (b): the order of the records, `stack-differences.jsonl`, the sums a header holds
and every other field of a header.

EVERY DIFFERENCE is written whole in `differences.jsonl`, one a line, with its tick, its row and both values. THE FIRST OF
EACH LINE, named in `compare.json`, is the earliest by place on the tape over all sections, and ONE FIRST over all of
them. A counted case of the list's second thing is attached only to differences at or after it: of its own line where the
difference's label names a line, else (the stack lines and closes, the starts, the trades) the earliest of any line. A run
that stopped is said to have stopped. NAMED, each under its own name: a stored column or way not made, a stored tick of a
line's values with no made value, a call whose origin was not made, a column absent from a row (which is not an empty
one), and a file made that has nothing stored to be held to.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import gzip
import json
from pathlib import Path

import numpy as np

from root import crypto_ng_tick as CT
from root import tape
from root_real_time.calls import KEY_ROOM, NAMES
from root_real_time.ways import WAYS
from tools.decider.stack_trader import COUNT_NAMES, refuse_afterwards

FLOW_LINE = "flow300"                                  # no stored reads of it
NAMED_LINES = (*NAMES, FLOW_LINE)                      # a difference's label that names a line
CASE_OF_ITS_LINE = "counted_case_of_the_lists_second_thing_on_this_line_at_or_before_it"
CASE_OF_ANY_LINE = "counted_case_of_the_lists_second_thing_of_any_line_at_or_before_it"
LINE_FILES = {"line20": "crypto-ng-tick-line-20s-{}.parquet", "line60": "crypto-ng-tick-lean-60s-{}.parquet"}
RESEARCH_COLUMN = {"line20": "exhaustion_20s", "line60": "dipole_60s"}
HUMP_COLUMNS = ["line", "hump", "direction", "began_received_ns", "began_by", "value_at_the_beginning", "print_position_on_tape"]
FIGURE_COLUMNS = dict(prints="old_stretch_prints", contracts="old_stretch_contracts_its_way",
                      print_steps="old_stretch_print_steps_its_way", fall_into_the_low="old_stretch_fall_into_the_low_steps")
STANDING_COLUMNS = {**{s: f"{c}_standing" for s, c in FIGURE_COLUMNS.items()},
                    "the_mean_of_the_four": "old_stretch_standing_mean_of_the_four"}
FORMS = dict(line20=("the_mean_of_the_four_weighted", "print_steps_weighted", "print_steps_at_0_3",
                     "the_mean_of_the_four_at_0_9"),
             line60=("the_mean_of_the_four_at_0_9", "fall_into_the_low_at_0_8"))
LOW_STEPS = "line60_last_call_low_steps_from_the_bail_level"
AGAINST_FORMS = ("origin_line20_flips_with_less_against_the_mean_of_the_four_weighted",
                 "origin_line20_flips_with_less_against_print_steps_weighted",
                 "origin_line20_flips_with_less_against_print_steps_at_0_3",
                 "origin_line60_flips_with_less_against_the_mean_of_the_four_at_0_9")
SIZES = ("origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels")
COUNT_MEMBER = "count_at_the_origin_with_less_against_the_mean_of_the_four_at_0_9"
FORM_OF_THE_MEMBER = "the_mean_of_the_four_at_0_9"      # of the call's own line, at its origin
COUNT_COLUMN = f"flips_buying_less_selling_{FORM_OF_THE_MEMBER}"


def none(v):
    return None if isinstance(v, float) and v != v else v


def read(path: Path, columns=None) -> list:
    """The rows of one stored table as dicts (a not-a-number cell: empty)."""
    import pyarrow.parquet as pq
    t = pq.read_table(path, columns=None if columns is None else list(columns))     # `afterwards/` is opened here, after a run
    names = t.column_names
    return [dict(zip(names, (none(v) for v in values))) for values in zip(*(t.column(c).to_pylist() for c in names))]


def columns_in(path: Path) -> list:
    import pyarrow.parquet as pq
    return pq.ParquetFile(path).schema_arrow.names


class Report:
    def __init__(self, counted: dict, place_of=lambda moment: None):
        """`counted`: the counted cases of the list's second thing, {case: [(line, position, received)]}; `place_of`: the
        place on the tape of the first tick at or after a moment, for a row that holds a moment and no place."""
        self.differences, self.sections, self.first, self.counted, self.place_of = [], {}, {}, counted, place_of
        self.overall = None
        self.absent = {}                               # {section: {column: {"made" or "stored": rows without it}}}

    def differ(self, section: str, group: str, tick, row, column: str, made, stored, moment=None) -> None:
        if tick is None and moment is not None:
            tick = self.place_of(moment)
        self.differences.append(dict(section=section, line=group, tick=tick, row=row, column=column, made=made, stored=stored))

    def finish(self) -> None:
        """After every section: the first of each line, and the one first of all, are the earliest by place on the tape (a
        difference with no place stands after those that have one); a counted case is attached only to differences at or
        after it."""
        first, overall = {}, None
        for k, d in enumerate(self.differences):
            order = (d["tick"] is None, d["tick"] if d["tick"] is not None else 0, k)
            if d["line"] not in first or order < first[d["line"]][0]:
                first[d["line"]] = (order, d)
            if overall is None or order < overall[0]:
                overall = (order, d)
        earliest = {}                                  # line -> the place of its first counted case
        for case in self.counted.values():
            for name, position, _ in case:
                earliest[name] = min(position, earliest.get(name, position))
        any_line = min(((p, name) for name, p in earliest.items()), default=None)
        for d in self.differences:
            d["after_the_first_of_its_line"] = d is not first[d["line"]][1]
            if d["tick"] is None:
                continue
            if d["line"] in NAMED_LINES:
                if d["line"] in earliest and d["tick"] >= earliest[d["line"]]:
                    d[CASE_OF_ITS_LINE] = earliest[d["line"]]
            elif any_line is not None and d["tick"] >= any_line[0]:
                d[CASE_OF_ANY_LINE] = dict(line=any_line[1], position=any_line[0])
        said = lambda d: dict(tick=d["tick"], section=d["section"], row=d["row"], column=d["column"])
        self.first = {g: said(d) for g, (_, d) in first.items()}
        self.overall = None if overall is None else dict(said(overall[1]), line=overall[1]["line"])

    def said(self, section: str, **figures) -> None:
        figures["columns_absent_from_a_row"] = self.absent.get(section, {})
        figures["differences"] = sum(1 for d in self.differences if d["section"] == section)
        self.sections[section] = figures

    def values(self, section: str, group: str, tick, row, ours: dict, theirs: dict, columns) -> int:
        for c in columns:
            for side, held in (("made", ours), ("stored", theirs)):
                if c not in held:                      # absent is not empty: named apart
                    rows = self.absent.setdefault(section, {}).setdefault(c, {})
                    rows[side] = rows.get(side, 0) + 1
            if ours.get(c) != theirs.get(c):
                self.differ(section, group, tick, row, c, ours.get(c), theirs.get(c))
        return len(columns)

    def keyed(self, section: str, rows: list, key, group, tick, what: str) -> dict:
        """{key: row}; a row whose key was met before is a difference, never folded away."""
        out = {}
        for r in rows:
            k = key(r)
            if k in out:
                self.differ(section, group(r), tick(r), str(k), f"row {what} twice", out[k], r)
            out[k] = r
        return out

    def moved(self, section: str, group: str, tick, row, offsets: dict, made_number: int, stored_number: int) -> None:
        """A number that only moved: written once, where the distance between the two changes."""
        offset = made_number - stored_number
        if offsets.get(group, 0) != offset:
            self.differ(section, group, tick, row, "number", made_number, stored_number)
        offsets[group] = offset


def match_by(made: list, stored: list, made_key, stored_key) -> tuple:
    """(pairs as (made index, made, stored index, stored), made with no stored, stored with no made): by key, then by
    order inside the key."""
    there = collections.defaultdict(collections.deque)
    for j, s in enumerate(stored):
        there[stored_key(s)].append((j, s))
    pairs, extra = [], []
    for i, m in enumerate(made):
        q = there[made_key(m)]
        if q:
            pairs.append((i, m, *q.popleft()))
        else:
            extra.append(m)
    return pairs, extra, [s for q in there.values() for _, s in q]


def match_calls(made: list, stored: list) -> tuple:
    """(pairs, made with no stored, stored with no made): by line, tick and way, then by order inside the tick."""
    group = lambda r: (r["line"], r["tick_position_on_tape"], r["way"])
    there = collections.defaultdict(collections.deque)
    for s in stored:
        there[group(s)].append(s)
    pairs, extra = [], []
    for m in made:
        q = there[group(m)]
        if q:
            pairs.append((m, q.popleft()))
        else:
            extra.append(m)
    return pairs, extra, [s for q in there.values() for s in q]


def the_calls(rep: Report, run: Path, stored: Path, n: str, call_columns) -> dict:
    made = read(run / f"real-time-stack-calls-{n}.parquet")
    theirs = read(stored / f"stack-calls-{n}.parquet", [c for c in call_columns])
    pairs, extra, missing = match_calls(made, theirs)
    values, offsets = 0, {}
    for m, s in pairs:
        columns = [c for c in call_columns if c not in ("call_line", "hump")]
        values += rep.values("stack-calls", m["line"], m["tick_position_on_tape"], f"call {m['call_line']}", m, s, columns) + 1
        rep.moved("stack-calls", m["line"], m["tick_position_on_tape"], f"call {m['call_line']}", offsets, m["hump"], s["hump"])
    for m in extra:
        rep.differ("stack-calls", m["line"], m["tick_position_on_tape"], f"call {m['call_line']}", "row", "made", None)
    for s in missing:
        rep.differ("stack-calls", s["line"], s["tick_position_on_tape"], f"stored call {s['call_line']}", "row", None, "stored")
    keys = {m["call_line"]: s["call_line"] for m, s in pairs}
    ordered = sorted(keys)
    order = [keys[k] for k in ordered]
    if order != sorted(order):
        out_of_order = next(k for k, before, stored_number in zip(ordered[1:], order, order[1:]) if stored_number < before)
        rep.differ("stack-calls", NAMES[out_of_order // KEY_ROOM], None, "the keys", "order", "real-time keys",
                   "not in the stored order")
    stored_columns = columns_in(stored / f"stack-calls-{n}.parquet")
    rep.said("stack-calls", made=len(made), stored=len(theirs), matched=len(pairs), values_compared=values,
             not_made_columns=[c for c in stored_columns if c not in call_columns])
    return keys


def the_lines(rep: Report, run: Path, stored: Path, n: str, keys: dict, line_columns) -> tuple:
    """Gives (the stored lines as (table, stored key), the kinds of every stored line)."""
    made = read(run / f"real-time-stack-lines-{n}.parquet")
    theirs = read(stored / f"stack-lines-{n}.parquet", line_columns)
    ident = lambda r: (r["table"], r["key"])
    group = lambda r: f"table {r['table']}"
    place = lambda r: r["origin_position_on_tape"]
    stored_ids = rep.keyed("stack-lines", theirs, ident, group, place, "stored")
    ours_rows = [dict(m, key=m["key"] if m["table"] == 0 else keys.get(m["key"], f"unmatched {m['key']}")) for m in made]
    made_ids = rep.keyed("stack-lines", ours_rows, ident, group, place, "made")
    values = 0
    for i, m in made_ids.items():
        s = stored_ids.get(i)
        if s is None:
            rep.differ("stack-lines", group(m), place(m), str(i), "row", "made", None)
            continue
        values += rep.values("stack-lines", group(m), place(m), str(i), m, s, line_columns)
    for i, s in stored_ids.items():
        if i not in made_ids:
            rep.differ("stack-lines", group(s), place(s), str(i), "row", None, "stored")
    for a, b in zip([i for i in made_ids if i in stored_ids], [i for i in stored_ids if i in made_ids]):
        if a != b:
            rep.differ("stack-lines", f"table {a[0]}", place(made_ids[a]), str(a), "order", str(a), str(b))
    stored_columns = columns_in(stored / f"stack-lines-{n}.parquet")
    rep.said("stack-lines", made=len(made), stored=len(theirs), values_compared=values,
             not_made_columns_count=len([c for c in stored_columns if c not in line_columns]),
             not_made_columns=[c for c in stored_columns if c not in line_columns])
    return set(stored_ids), {(s["table"], s["key"]): s["kind"] for s in theirs}


def the_closes(rep: Report, run: Path, stored: Path, n: str, keys: dict, lines: set, kinds: dict, close_columns) -> None:
    made = read(run / f"real-time-stack-closes-{n}.parquet")
    theirs = read(stored / f"stack-closes-{n}.parquet", close_columns)
    ident = lambda r: (r["table"], r["key"], r["way"])
    group = lambda r: f"table {r['table']}"
    place = lambda r: r["close_position_on_tape"]
    stored_ids = rep.keyed("stack-closes", theirs, ident, group, place, "stored")
    ours_rows = [dict(m, key=m["key"] if m["table"] == 0 else keys.get(m["key"], f"unmatched {m['key']}")) for m in made]
    made_ids = rep.keyed("stack-closes", ours_rows, ident, group, place, "made")
    values = 0
    for i, m in made_ids.items():
        s = stored_ids.get(i)
        if s is None:
            rep.differ("stack-closes", group(m), place(m), str(i), "row", "made", None)
            continue
        values += rep.values("stack-closes", group(m), place(m), str(i), m, s, close_columns)
    for i, s in stored_ids.items():
        if i not in made_ids:
            rep.differ("stack-closes", group(s), place(s), str(i), "row", None, "stored")
    for a, b in zip([i for i in made_ids if i in stored_ids], [i for i in stored_ids if i in made_ids]):
        if a != b:
            rep.differ("stack-closes", f"table {a[0]}", place(made_ids[a]), str(a), "order", str(a), str(b))
    by_way = collections.Counter((s["way"], kinds.get((s["table"], s["key"]), "no line")) for s in theirs)
    rep.said("stack-closes", made=len(made), stored=len(theirs), values_compared=values,
             not_made_ways=sorted({way for way, _ in by_way} - set(WAYS)),
             not_made_columns=[c for c in columns_in(stored / f"stack-closes-{n}.parquet") if c not in close_columns],
             stored_rows_by_way_and_kind={f"{way} | {kind}": v for (way, kind), v in sorted(by_way.items())})


def the_hand_over(rep: Report, run: Path, n: str) -> None:
    """When every made row of the three layers was handed: at its origin's place, its call's tick, its close's place."""
    held = 0
    of_a_table = lambda r: f"table {r['table']}"
    for layer, own, identity, named, group in (
            ("stack-lines", "origin_position_on_tape", ("table", "key"), (), of_a_table),
            ("stack-calls", "tick_position_on_tape", ("call_line",), ("line",), lambda r: r["line"]),
            ("stack-closes", "close_position_on_tape", ("table", "key", "way"), (), of_a_table)):
        columns = [*identity, *named, own, "given_at_position_on_tape"]
        for r in read(run / f"real-time-{layer}-{n}.parquet", columns):
            held += 1
            given = r["given_at_position_on_tape"]
            if given is None or given != r[own]:
                rep.differ("when handed", group(r), r[own], f"{layer} row {tuple(r[c] for c in identity)}",
                           "given_at_position_on_tape", given, r[own])
    rep.said("when handed", rows_held=held)


def the_reads_and_values(rep: Report, run: Path, stored: Path, n: str, day: dt.date) -> None:
    for name, file in LINE_FILES.items():
        made = read(run / f"real-time-inside-reads-{name}-{n}.parquet")
        theirs = read(stored / "crypto-ng-tick" / file.format(n))
        columns = ("moment_received_ns", "what", "position_on_tape", "trades_left", "bought", "sold", "flow", "nothing_traded")
        what = lambda r: CT.RECEIVED if r["trade"] is not None else CT.LEFT
        pairs, extra, missing = match_by(made, theirs, lambda r: (r["moment"], what(r)),
                                         lambda s: (s["moment_received_ns"], s["what"]))
        values, offsets = 0, {}
        for i, r, j, s in pairs:
            ours = dict(moment_received_ns=r["moment"], what=what(r), position_on_tape=r["position"], trades_left=r["left"],
                        bought=r["bought"], sold=r["sold"], flow=r["flow"], nothing_traded=r["nothing_traded"])
            values += rep.values(f"reads {name}", name, r["seen"], f"read {i}", ours, s, columns)
            rep.moved(f"reads {name}", name, r["seen"], f"read {i}", offsets, i, j)
        for r in extra:
            rep.differ(f"reads {name}", name, r["seen"], f"made read at {r['moment']} ({what(r)})", "row", "made", None,
                       moment=r["moment"])
        for s in missing:
            rep.differ(f"reads {name}", name, s["position_on_tape"], f"stored read at {s['moment_received_ns']} ({s['what']})",
                       "row", None, "stored", moment=s["moment_received_ns"])
        rep.said(f"reads {name}", made=len(made), stored=len(theirs), values_compared=values)
    made = read(run / f"real-time-inside-values-{n}.parquet")
    research = {}
    for part in sorted(stored.glob(f"calc-research_columns-{n}-part*.parquet")):
        for r in read(part, ["position_on_tape", *RESEARCH_COLUMN.values()]):
            if r["position_on_tape"] in research:
                rep.differ("values line20", "line20", r["position_on_tape"], "tick", "row stored twice", "stored", "stored")
            research[r["position_on_tape"]] = r
    rep.keyed("values line20", made, lambda m: m["position_on_tape"], lambda m: "line20", lambda m: m["position_on_tape"], "made")
    ticks = {p for p, _ in tape.rows_for_calculations(stored, day, [])}   # the stored rows that are ticks of the trade day
    for name, column in RESEARCH_COLUMN.items():
        values = 0
        for m in made:
            s = research.get(m["position_on_tape"])
            if s is None:
                rep.differ(f"values {name}", name, m["position_on_tape"], "tick", "row", "made", None)
                continue
            values += rep.values(f"values {name}", name, m["position_on_tape"], f"tick {m['position_on_tape']}",
                                 {column: m[name]}, s, (column,))
        with_a_value = {m["position_on_tape"] for m in made}
        rep.said(f"values {name}", ticks=len(made), values_compared=values,
                 stored_ticks_with_no_made_value=sorted(p for p in research if p in ticks and p not in with_a_value))


def the_humps(rep: Report, run: Path, stored: Path, n: str) -> None:
    made = read(run / f"real-time-inside-humps-{n}.parquet")
    theirs = read(stored / "afterwards" / "swing-turns" / f"research-line-humps-and-price-{n}.parquet", HUMP_COLUMNS)
    way = lambda m: "up" if m["side"] == 1 else "down"
    pairs, extra, missing = match_by(made, theirs, lambda m: (m["line"], m["moment"], way(m)),
                                     lambda s: (s["line"], s["began_received_ns"], s["direction"]))
    values, offsets = 0, {}
    for _, m, _, s in pairs:
        ours = dict(direction=way(m), began_received_ns=m["moment"], began_by="trades leaving" if m["leaving"] else "a trade",
                    value_at_the_beginning=m["value"], print_position_on_tape=m["print_position"])
        row = str((m["line"], m["hump"]))
        values += rep.values("humps", m["line"], m["seen"], row, ours, s, tuple(ours))
        rep.moved("humps", m["line"], m["seen"], row, offsets, m["hump"], s["hump"])
    for m in extra:
        rep.differ("humps", m["line"], m["seen"], str((m["line"], m["hump"])), "row", "made", None, moment=m["moment"])
    for s in missing:
        rep.differ("humps", s["line"], s["print_position_on_tape"], str((s["line"], s["hump"])), "row", None, "stored",
                   moment=s["began_received_ns"])
    rep.said("humps", made=len(made), stored=len(theirs), values_compared=values)


def the_starts(rep: Report, run: Path, stored: Path, n: str) -> None:
    starts = read(run / f"real-time-inside-starts-{n}.parquet")
    origins = rep.keyed("starts", read(run / f"real-time-inside-starts-at-the-origin-{n}.parquet"), lambda r: r["number"],
                        lambda r: "starts", lambda r: r["origin_position"], "made")
    b1 = rep.keyed("starts", [r for r in read(run / f"real-time-inside-b1-{n}.parquet") if r["table"] == 0],
                   lambda r: r["key"], lambda r: "starts", lambda r: r["position"], "made")
    b1 = {k: r["position"] for k, r in b1.items()}
    join = read(stored / "afterwards" / "swing-trades" / f"research-swing-trades-{n}.parquet",
                ["trade_line", "kind", "direction", "bail_level_price", "start_print_number", "start_print_position_on_tape",
                 "start_received_ns", "origin_position_on_tape", "origin_received_ns", "no_start", "origin_line20",
                 "dipole_with_at_the_origin", "b1_position_on_tape"])
    fitting = read(stored / "afterwards" / "swing-fitting" / f"research-fitting-starts-{n}.parquet",
                   ["trade_line", LOW_STEPS, *AGAINST_FORMS, *SIZES])
    fit = rep.keyed("starts", fitting, lambda r: r["trade_line"], lambda r: "starts", lambda r: None, "stored")
    at = rep.keyed("starts", join, lambda r: r["trade_line"], lambda r: "starts",
                   lambda r: r["start_print_position_on_tape"], "stored")
    values = 0
    for s in starts:
        number = s["number"]
        j = at.pop(number, None)
        if j is None:
            rep.differ("starts", "starts", s["print_position"], f"start {number}", "row", "made", None)
            continue
        ours = dict(kind=s["kind"], direction="up" if s["sd"] == 1 else "down", bail_level_price=s["sd"] * s["level"] / 1000,
                    start_print_number=s["print"], start_print_position_on_tape=s["print_position"],
                    start_received_ns=s["print_received"])
        values += rep.values("starts", "starts", s["print_position"], f"start {number}", ours, j, tuple(ours))
        o = origins.get(number)
        if o is None:
            if j["origin_position_on_tape"] is not None:
                rep.differ("starts", "starts", s["print_position"], f"start {number}", "origin", None,
                           j["origin_position_on_tape"])
            continue
        ours = dict(origin_position_on_tape=o["origin_position"], origin_received_ns=o["origin_received"], no_start=o["no_start"],
                    origin_line20=o["word__origin_line20"], dipole_with_at_the_origin=o["value__dipole_with_at_the_origin"],
                    b1_position_on_tape=b1.get(number), **{LOW_STEPS: o[f"value__{LOW_STEPS}"]},
                    **{m: o[f"value__{m}"] for m in AGAINST_FORMS}, **{m: o[f"word__{m}"] for m in SIZES})
        theirs = dict(j, no_start=bool(j["no_start"]), **fit[number])
        columns = tuple(c for c in ours if not (c == "b1_position_on_tape" and o["no_start"]))
        values += rep.values("starts", "starts", o["origin_position"], f"start {number}", ours, theirs, columns)
    for number, j in at.items():
        rep.differ("starts", "starts", j["start_print_position_on_tape"], f"start {number}", "row", None, "stored")
    rep.said("starts", made=len(starts), stored=len(join), values_compared=values)


def the_fitting_calls(rep: Report, run: Path, stored: Path, n: str, keys: dict) -> None:
    made = read(run / f"real-time-inside-calls-{n}.parquet")
    origins = rep.keyed("fitting calls", read(run / f"real-time-inside-calls-at-the-origin-{n}.parquet"), lambda r: r["key"],
                        lambda r: r["line"], lambda r: r["origin_position"], "made")
    b1 = rep.keyed("fitting calls", [r for r in read(run / f"real-time-inside-b1-{n}.parquet") if r["table"] == 1],
                   lambda r: r["key"], lambda r: NAMES[r["key"] // KEY_ROOM], lambda r: r["position"], "made")
    b1 = {k: r["position"] for k, r in b1.items()}
    columns = (["call_line", "line", "hump", "direction", "is_a_flip", "tick_position_on_tape", "seen_at_its_tick", "low_price",
                "no_way_out_read", "origin_position_on_tape", "origin_line20", "origin_last_call_line", "b1_position_on_tape",
                *SIZES, *FIGURE_COLUMNS.values(), *STANDING_COLUMNS.values()]
               + [f"flips_buying_less_selling_{f}" for f in dict.fromkeys([*FORMS["line20"], *FORMS["line60"], FORM_OF_THE_MEMBER])])
    table = read(stored / "afterwards" / "swing-fitting" / f"research-fitting-calls-{n}.parquet", columns)
    at = rep.keyed("fitting calls", table, lambda r: r["call_line"], lambda r: r["line"],
                   lambda r: r["tick_position_on_tape"], "stored")
    with_a_tick = {r["call_line"] for r in table if r["tick_position_on_tape"] is not None}
    values, met, offsets, unmade = 0, set(), {}, []
    for c in made:
        line, key = c["line"], c["key"]
        s = at.get(keys.get(key))
        if s is None:
            rep.differ("fitting calls", line, c["tick"], f"call {key}", "row", "made", None)
            continue
        if s["call_line"] in met:
            rep.differ("fitting calls", line, c["tick"], f"call {key}", "row made twice", "made", None)
        met.add(s["call_line"])
        rep.moved("fitting calls", line, c["tick"], f"call {key}", offsets, c["hump"], s["hump"])
        low = s["low_price"]
        ours = dict(direction="up" if c["sd"] == 1 else "down", is_a_flip="true" if c["flip"] else "false",
                    tick_position_on_tape=c["tick"], seen_at_its_tick="true" if c["seen_at_its_tick"] else "false",
                    level=c["level"])
        theirs = {name: s[name] for name in ours if name != "level"}
        theirs["level"] = None if low is None else c["sd"] * int(round(low * 1000))
        for name in ("is_a_flip", "seen_at_its_tick"):     # the stored table holds these as words or as true and false
            if isinstance(theirs[name], bool):
                theirs[name] = "true" if theirs[name] else "false"
        for short, column in FIGURE_COLUMNS.items():
            ours[column], theirs[column] = c[f"figure__{short}"], s[column]
        for short, column in STANDING_COLUMNS.items():
            ours[column], theirs[column] = c[f"standing__{short}"], s[column]
        for form in FORMS[line]:
            name = f"flips_buying_less_selling_{form}"
            theirs[name] = s[name]
            if f"count__{form}" in c:                  # where it is not, `values` names it as absent
                ours[name] = c[f"count__{form}"]
        o = origins.get(key)
        if o is None and s["origin_position_on_tape"] is not None:
            unmade.append(s["call_line"])
            rep.differ("fitting calls", line, c["tick"], f"call {key}", "origin", None, s["origin_position_on_tape"])
        if o is not None:
            ours.update(no_way_out_read=o["no_way_out_read"], origin_position_on_tape=o["origin_position"])
            theirs.update(no_way_out_read=s["no_way_out_read"] or "", origin_position_on_tape=s["origin_position_on_tape"])
            last = s["origin_last_call_line"]
            v = (None if last is None or at[last][COUNT_COLUMN] is None
                 else (1 if s["direction"] == "up" else -1) * at[last][COUNT_COLUMN])
            ours.update({COUNT_MEMBER: o[f"value__{COUNT_MEMBER}"], "origin_line20": o["word__origin_line20"],
                         **{m: o[f"word__{m}"] for m in SIZES}})
            theirs.update({COUNT_MEMBER: v, "origin_line20": s["origin_line20"], **{m: s[m] for m in SIZES}})
            if o["no_way_out_read"] == "":
                ours["b1_position_on_tape"], theirs["b1_position_on_tape"] = b1.get(key), s["b1_position_on_tape"]
        values += rep.values("fitting calls", line, c["tick"], f"call {key}", ours, theirs, tuple(theirs)) + 1
    for number in sorted(with_a_tick - met):
        rep.differ("fitting calls", at[number]["line"], at[number]["tick_position_on_tape"], f"stored call {number}", "row",
                   None, "stored")
    rep.said("fitting calls", made=len(made), stored_with_a_tick=len(with_a_tick), values_compared=values,
             calls_whose_origin_was_not_made=unmade)


def the_trades(rep: Report, run: Path, stored_trades: Path, keys: dict) -> None:
    """(b): the trader's records against a stored run's, field for field, the calls' keys translated; and each stack's
    counts of the two headers."""
    def records(path):
        with gzip.open(path, "rt", encoding="utf8") as f:
            return [json.loads(line) for line in f if line.strip()]

    ident = lambda r: (r["record"], r["stack"], r["table"], r["key"], r["origin_position_on_tape"])
    group = lambda r: f"table {r['table']}"
    place = lambda r: r["origin_position_on_tape"]
    ours = records(run / "stack-trades.jsonl.gz")
    for r in ours:
        if r["table"] == 1:
            r["key"] = keys.get(r["key"], f"unmatched {r['key']}")
    made = rep.keyed("trades", ours, ident, group, place, "made")
    theirs = rep.keyed("trades", records(refuse_afterwards(stored_trades)), ident, group, place, "stored")
    values = 0
    for i, m in made.items():
        s = theirs.get(i)
        if s is None:
            rep.differ("trades", f"table {i[2]}", i[4], str(i), "row", "made", None)
            continue
        values += rep.values("trades", f"table {i[2]}", i[4], str(i), m, s, tuple(dict.fromkeys([*m, *s])))
    for i in theirs:
        if i not in made:
            rep.differ("trades", f"table {i[2]}", i[4], str(i), "row", None, "stored")
    headers = [run / "header.json", stored_trades.parent / "header.json"]
    counted, not_compared = 0, ["the order of the records", "stack-differences.jsonl", "the sums and the other header fields"]
    if all(p.exists() for p in headers):
        a, b = (json.loads(refuse_afterwards(p).read_text())["stacks"] for p in headers)
        if len(a) != len(b):
            rep.differ("trades", "stacks", None, "headers", "stacks", len(a), len(b))
        for k, (x, y) in enumerate(zip(a, b)):
            counted += rep.values("trades", "stacks", None, f"stack {k}", x, y, COUNT_NAMES)
    else:
        not_compared.append(f"each stack's counts: a header is missing ({[str(p) for p in headers if not p.exists()]})")
    rep.said("trades", made=len(made), stored=len(theirs), values_compared=values, counts_of_stacks_compared=counted,
             not_compared=not_compared)


def places_of_ticks(stored: Path, day: dt.date):
    """A function of a moment: the place on the tape of the first tick received at or after it (the last tick's where none
    is). The stored rows are read only if it is asked."""
    held = []

    def place(moment):
        if not held:
            got = list(tape.rows_for_calculations(stored, day, ["received_time_ns"]))
            held.append((np.array([v[0] for _, v in got], np.int64), [p for p, _ in got]))
        received, positions = held[0]
        return positions[min(int(np.searchsorted(received, moment, "left")), len(positions) - 1)]
    return place


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog="python3 -m tools.decider.real_time_compare", description="A run of the real-time ROOT "
                                "against the calculations made afterwards.")
    a.add_argument("--run", required=True)
    a.add_argument("--stored", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--stored-trades")
    args = a.parse_args(argv)
    from tools.decider.real_time_feed import CALL_COLUMNS, CLOSE_COLUMNS, HEADER, LINE_COLUMNS, Stop, refuse_day
    run, stored, out = Path(args.run), Path(args.stored), Path(args.out)
    header = json.loads((run / HEADER).read_text())
    day = dt.date.fromisoformat(header["trade_day"])
    try:
        refuse_day(day)
    except Stop as e:
        a.error(str(e))
    if "counts" not in header:
        a.error("the run made no facts (the book alone): there is nothing to compare")
    if (out / "compare.json").exists():
        a.error(f"--out {out} already holds a compare")
    n = f"{day:%Y%m%d}"
    rep = Report(header["counts"]["the_second_thing"], places_of_ticks(stored, day))
    keys = the_calls(rep, run, stored, n, CALL_COLUMNS)
    lines, kinds = the_lines(rep, run, stored, n, keys, LINE_COLUMNS)
    the_closes(rep, run, stored, n, keys, lines, kinds, CLOSE_COLUMNS)
    the_hand_over(rep, run, n)
    the_reads_and_values(rep, run, stored, n, day)
    the_humps(rep, run, stored, n)
    the_starts(rep, run, stored, n)
    the_fitting_calls(rep, run, stored, n, keys)
    if args.stored_trades:
        the_trades(rep, run, Path(args.stored_trades), keys)
    rep.finish()
    not_compared = [f"{p.name}: no stored reads of the flow over 300 seconds"
                    for p in sorted(run.glob(f"real-time-inside-reads-{FLOW_LINE}-{n}.parquet"))]
    out.mkdir(parents=True, exist_ok=True)
    (out / "key-map.json").write_text(json.dumps({str(k): v for k, v in keys.items()}) + "\n")
    with open(out / "differences.jsonl", "x", encoding="utf8") as f:
        for d in rep.differences:
            f.write(json.dumps(d, default=str) + "\n")
    (out / "compare.json").write_text(json.dumps(dict(trade_day=day.isoformat(), run=str(run.resolve()),
                                                     stored=str(stored.resolve()), sections=rep.sections,
                                                     the_run_stopped=header.get("stop"),
                                                     differences=len(rep.differences), first_difference=rep.overall,
                                                     first_difference_of_each_line=rep.first, not_compared=not_compared),
                                                indent=1, default=str) + "\n")
    print(json.dumps(dict(sections=rep.sections, not_compared=not_compared)))
    if "stop" in header:
        print(f"THE RUN STOPPED: what is compared is not a whole run: {header['stop']}")
    print(f"differences: {len(rep.differences)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
