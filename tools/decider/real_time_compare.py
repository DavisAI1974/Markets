"""AFTER A RUN OF `tools.decider.real_time_feed`, AND ONLY THEN (the plan's C3): what the run made against the calculations
made afterwards.

  python3 -m tools.decider.real_time_compare --run <the run's --out> --stored <the full daily files> --out <folder>
          [--stored-trades <a stored stack-trades.jsonl.gz>]

(a) Everything given back against the three placed layers (none missing, none extra among the rows made, the same tick,
the same value in every column made) and what was made inside against the stored line files, the research columns, the
hump table, the join table and the fitting's two tables. CALLS ARE MATCHED by line, tick and way, then by their order
inside the tick, never by the hump's number; the map of keys is written. (b) With --stored-trades, the trader's records
against it, field for field, the calls' keys translated by that map.

EVERY DIFFERENCE is written whole in `differences.jsonl`, one a line, with its tick, its row and both values; the first of
each line is named in `compare.json`. What the stored layers hold that is not made is listed with its counts.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import gzip
import json
from pathlib import Path

from root import crypto_ng_tick as CT
from tools.decider.stack_trader import refuse_afterwards

FLIPS60 = "the flips of line60"
FIVE = ("b2", "b3", "x1", "x2", "x3p")
LINE_FILES = {"line20": "crypto-ng-tick-line-20s-{}.parquet", "line60": "crypto-ng-tick-lean-60s-{}.parquet"}
RESEARCH_COLUMN = {"line20": "exhaustion_20s", "line60": "dipole_60s"}
HUMP_COLUMNS = ["line", "hump", "direction", "began_received_ns", "began_by", "value_at_the_beginning", "print_position_on_tape"]
FIGURE_COLUMNS = dict(prints="old_stretch_prints", contracts="old_stretch_contracts_its_way",
                      print_steps="old_stretch_print_steps_its_way", fall_into_the_low="old_stretch_fall_into_the_low_steps")
STANDING_COLUMNS = {**{s: f"{c}_standing" for s, c in FIGURE_COLUMNS.items()},
                    "the_mean_of_the_four": "old_stretch_standing_mean_of_the_four"}
FORMS = dict(line20=("the_mean_of_the_four_weighted", "print_steps_weighted", "print_steps_at_0_3"),
             line60=("the_mean_of_the_four_at_0_9", "fall_into_the_low_at_0_8"))
LOW_STEPS = "line60_last_call_low_steps_from_the_bail_level"
AGAINST_FORMS = ("origin_line20_flips_with_less_against_the_mean_of_the_four_weighted",
                 "origin_line20_flips_with_less_against_print_steps_weighted",
                 "origin_line20_flips_with_less_against_print_steps_at_0_3",
                 "origin_line60_flips_with_less_against_the_mean_of_the_four_at_0_9")
SIZES = ("origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels")
COUNT_MEMBER = "count_at_the_origin_with_less_against_the_mean_of_the_four_at_0_9"
COUNT_COLUMN = "flips_buying_less_selling_the_mean_of_the_four_at_0_9"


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
    def __init__(self, counted: dict):
        self.differences, self.sections, self.first, self.counted = [], {}, {}, counted

    def differ(self, section: str, group: str, tick, row, column: str, made, stored) -> None:
        first = self.first.setdefault(group, dict(tick=tick, section=section, row=row, column=column))
        d = dict(section=section, line=group, tick=tick, row=row, column=column, made=made, stored=stored,
                 after_the_first_of_its_line=first["row"] != row or first["column"] != column or first["section"] != section)
        cases = [t for case in self.counted.values() for name, _, t in case if name == group]
        if cases:
            d["counted_case_of_the_lists_second_thing_on_this_line"] = min(cases)
        self.differences.append(d)

    def said(self, section: str, **figures) -> None:
        figures["differences"] = sum(1 for d in self.differences if d["section"] == section)
        self.sections[section] = figures

    def values(self, section: str, group: str, tick, row, ours: dict, theirs: dict, columns) -> int:
        for c in columns:
            if ours.get(c) != theirs.get(c):
                self.differ(section, group, tick, row, c, ours.get(c), theirs.get(c))
        return len(columns)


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
    values = 0
    for m, s in pairs:
        columns = [c for c in call_columns if c != "call_line" and (m["line"] == "line60" or not c.startswith("flips_"))]
        values += rep.values("stack-calls", m["line"], m["tick_position_on_tape"], f"call {m['call_line']}", m, s, columns)
    for m in extra:
        rep.differ("stack-calls", m["line"], m["tick_position_on_tape"], f"call {m['call_line']}", "row", "made", None)
    for s in missing:
        rep.differ("stack-calls", s["line"], s["tick_position_on_tape"], f"stored call {s['call_line']}", "row", None, "stored")
    keys = {m["call_line"]: s["call_line"] for m, s in pairs}
    order = [keys[k] for k in sorted(keys)]
    if order != sorted(order):
        rep.differ("stack-calls", "line20", None, "the keys", "order", "real-time keys", "not in the stored order")
    stored_columns = columns_in(stored / f"stack-calls-{n}.parquet")
    rep.said("stack-calls", made=len(made), stored=len(theirs), matched=len(pairs), values_compared=values,
             not_made_columns=[c for c in stored_columns if c not in call_columns])
    return keys


def the_lines(rep: Report, run: Path, stored: Path, n: str, keys: dict, line_columns) -> tuple:
    """Gives (the made lines as (table, stored key), those apart, the kinds of every stored line)."""
    back = {v: k for k, v in keys.items()}
    made = read(run / f"real-time-stack-lines-{n}.parquet")
    theirs = read(stored / f"stack-lines-{n}.parquet", line_columns)
    wanted = [s for s in theirs if s["table"] == 0 or s["kind"] == FLIPS60]
    left = collections.Counter((s["table"], s["kind"]) for s in theirs if not (s["table"] == 0 or s["kind"] == FLIPS60))
    stored_ids = {(s["table"], s["key"]): s for s in wanted}
    made_ids = {}
    for m in made:
        key = m["key"] if m["table"] == 0 else keys.get(m["key"], f"unmatched {m['key']}")
        made_ids[(m["table"], key)] = dict(m, key=key)
    values = 0
    for i, m in made_ids.items():
        s = stored_ids.get(i)
        if s is None:
            rep.differ("stack-lines", f"table {i[0]}", m["origin_position_on_tape"], str(i), "row", "made", None)
            continue
        values += rep.values("stack-lines", f"table {i[0]}", m["origin_position_on_tape"], str(i), m, s, line_columns)
    for i, s in stored_ids.items():
        if i not in made_ids:
            rep.differ("stack-lines", f"table {i[0]}", s["origin_position_on_tape"], str(i), "row", None, "stored")
    ours = [i for i in made_ids if i in stored_ids]
    order = [i for i in stored_ids if i in made_ids]
    for a, b in zip(ours, order):
        if a != b:
            rep.differ("stack-lines", f"table {a[0]}", made_ids[a]["origin_position_on_tape"], str(a), "order", str(a), str(b))
    stored_columns = columns_in(stored / f"stack-lines-{n}.parquet")
    rep.said("stack-lines", made=len(made), stored_rows_of_the_kinds_made=len(wanted), values_compared=values,
             not_made_rows_by_table_and_kind={str(k): v for k, v in left.items()},
             not_made_columns_count=len([c for c in stored_columns if c not in line_columns]),
             not_made_columns=[c for c in stored_columns if c not in line_columns])
    apart = {(t, k if t == 0 else keys.get(back.get(k), k)) for t, k in
             ((s["table"], s["key"]) for s in theirs if s["apart"])}
    kinds = {(s["table"], s["key"]): s["kind"] for s in theirs}
    return set(stored_ids), apart, kinds


def the_closes(rep: Report, run: Path, stored: Path, n: str, keys: dict, made_lines: set, kinds: dict, close_columns) -> None:
    made = read(run / f"real-time-stack-closes-{n}.parquet")
    theirs = read(stored / f"stack-closes-{n}.parquet", close_columns)
    wanted = [s for s in theirs if s["way"] in FIVE and (s["table"], s["key"]) in made_lines]
    other = collections.Counter((s["way"], kinds.get((s["table"], s["key"]), "no line")) for s in theirs
                                if not (s["way"] in FIVE and (s["table"], s["key"]) in made_lines))
    ident = lambda r: (r["table"], r["key"], r["way"])
    stored_ids = {ident(s): s for s in wanted}
    made_ids = {}
    for m in made:
        key = m["key"] if m["table"] == 0 else keys.get(m["key"], f"unmatched {m['key']}")
        made_ids[(m["table"], key, m["way"])] = dict(m, key=key)
    values = 0
    for i, m in made_ids.items():
        s = stored_ids.get(i)
        if s is None:
            rep.differ("stack-closes", f"table {i[0]}", m["close_position_on_tape"], str(i), "row", "made", None)
            continue
        values += rep.values("stack-closes", f"table {i[0]}", m["close_position_on_tape"], str(i), m, s, close_columns)
    for i, s in stored_ids.items():
        if i not in made_ids:
            rep.differ("stack-closes", f"table {i[0]}", s["close_position_on_tape"], str(i), "row", None, "stored")
    ours = [i for i in made_ids if i in stored_ids]
    for a, b in zip(ours, [i for i in stored_ids if i in made_ids]):
        if a != b:
            rep.differ("stack-closes", f"table {a[0]}", made_ids[a]["close_position_on_tape"], str(a), "order", str(a), str(b))
    rep.said("stack-closes", made=len(made), stored_rows_of_the_five_ways_of_lines_made=len(wanted), values_compared=values,
             not_made_rows_by_way_and_kind={f"{way} | {kind}": v for (way, kind), v in sorted(other.items())})


def the_reads_and_values(rep: Report, run: Path, stored: Path, n: str) -> None:
    for name, file in LINE_FILES.items():
        made = read(run / f"real-time-inside-reads-{name}-{n}.parquet")
        theirs = read(stored / "crypto-ng-tick" / file.format(n))
        columns = ("moment_received_ns", "what", "position_on_tape", "trades_left", "bought", "sold", "flow", "nothing_traded")
        values = 0
        for i in range(max(len(made), len(theirs))):
            if i >= len(made) or i >= len(theirs):
                have = made[i] if i < len(made) else theirs[i]
                rep.differ(f"reads {name}", name, have.get("position_on_tape", have.get("position")), f"read {i}", "row",
                           "made" if i < len(made) else None, "stored" if i < len(theirs) else None)
                continue
            r = made[i]
            ours = dict(moment_received_ns=r["moment"], what=CT.RECEIVED if r["trade"] is not None else CT.LEFT,
                        position_on_tape=r["position"], trades_left=r["left"], bought=r["bought"], sold=r["sold"],
                        flow=r["flow"], nothing_traded=r["nothing_traded"])
            values += rep.values(f"reads {name}", name, r["seen"], f"read {i}", ours, theirs[i], columns)
        rep.said(f"reads {name}", made=len(made), stored=len(theirs), values_compared=values)
    made = read(run / f"real-time-inside-values-{n}.parquet")
    research = {}
    for part in sorted(stored.glob(f"calc-research_columns-{n}-part*.parquet")):
        for r in read(part, ["position_on_tape", *RESEARCH_COLUMN.values()]):
            research[r["position_on_tape"]] = r
    for name, column in RESEARCH_COLUMN.items():
        values = 0
        for m in made:
            s = research.get(m["position_on_tape"])
            if s is None:
                rep.differ(f"values {name}", name, m["position_on_tape"], "tick", "row", "made", None)
                continue
            values += rep.values(f"values {name}", name, m["position_on_tape"], f"tick {m['position_on_tape']}",
                                 {column: m[name]}, s, (column,))
        rep.said(f"values {name}", ticks=len(made), values_compared=values)


def the_humps(rep: Report, run: Path, stored: Path, n: str) -> None:
    made = read(run / f"real-time-inside-humps-{n}.parquet")
    theirs = read(stored / "afterwards" / "swing-turns" / f"research-line-humps-and-price-{n}.parquet", HUMP_COLUMNS)
    at = {(s["line"], s["hump"]): s for s in theirs}
    values = 0
    for m in made:
        i = (m["line"], m["hump"])
        s = at.pop(i, None)
        if s is None:
            rep.differ("humps", m["line"], m["seen"], str(i), "row", "made", None)
            continue
        ours = dict(direction="up" if m["side"] == 1 else "down", began_received_ns=m["moment"],
                    began_by="trades leaving" if m["leaving"] else "a trade", value_at_the_beginning=m["value"],
                    print_position_on_tape=m["print_position"])
        values += rep.values("humps", m["line"], m["seen"], str(i), ours, s, tuple(ours))
    for i, s in at.items():
        rep.differ("humps", i[0], None, str(i), "row", None, "stored")
    rep.said("humps", made=len(made), stored=len(theirs), values_compared=values)


def the_starts(rep: Report, run: Path, stored: Path, n: str) -> None:
    starts = read(run / f"real-time-inside-starts-{n}.parquet")
    origins = {r["number"]: r for r in read(run / f"real-time-inside-starts-at-the-origin-{n}.parquet")}
    b1 = {r["key"]: r["position"] for r in read(run / f"real-time-inside-b1-{n}.parquet") if r["table"] == 0}
    join = read(stored / "afterwards" / "swing-trades" / f"research-swing-trades-{n}.parquet",
                ["trade_line", "kind", "direction", "bail_level_price", "start_print_number", "start_print_position_on_tape",
                 "start_received_ns", "origin_position_on_tape", "origin_received_ns", "no_start", "origin_line20",
                 "dipole_with_at_the_origin", "b1_position_on_tape"])
    fitting = read(stored / "afterwards" / "swing-fitting" / f"research-fitting-starts-{n}.parquet",
                   ["trade_line", LOW_STEPS, *AGAINST_FORMS, *SIZES])
    fit = {r["trade_line"]: r for r in fitting}
    at = {r["trade_line"]: r for r in join}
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
    origins = {r["key"]: r for r in read(run / f"real-time-inside-calls-at-the-origin-{n}.parquet")}
    b1 = {r["key"]: r["position"] for r in read(run / f"real-time-inside-b1-{n}.parquet") if r["table"] == 1}
    columns = (["call_line", "hump", "direction", "is_a_flip", "tick_position_on_tape", "seen_at_its_tick", "low_price",
                "no_way_out_read", "origin_position_on_tape", "origin_line20", "origin_last_call_line", "b1_position_on_tape",
                *SIZES, *FIGURE_COLUMNS.values(), *STANDING_COLUMNS.values()]
               + [f"flips_buying_less_selling_{f}" for forms in FORMS.values() for f in forms])
    table = read(stored / "afterwards" / "swing-fitting" / f"research-fitting-calls-{n}.parquet", columns)
    at = {r["call_line"]: r for r in table}
    with_a_tick = {r["call_line"] for r in table if r["tick_position_on_tape"] is not None}
    values, met = 0, set()
    for c in made:
        line, key = c["line"], c["key"]
        s = at.get(keys.get(key))
        if s is None:
            rep.differ("fitting calls", line, c["tick"], f"call {key}", "row", "made", None)
            continue
        met.add(s["call_line"])
        low = s["low_price"]
        ours = dict(hump=c["hump"], direction="up" if c["sd"] == 1 else "down", is_a_flip="true" if c["flip"] else "false",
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
            ours[name], theirs[name] = c.get(f"count__{form}"), s[name]
        o = origins.get(key)
        if o is not None:
            ours.update(no_way_out_read=o["no_way_out_read"], origin_position_on_tape=o["origin_position"])
            theirs.update(no_way_out_read=s["no_way_out_read"] or "", origin_position_on_tape=s["origin_position_on_tape"])
            if line == "line60" and c["flip"]:
                last = s["origin_last_call_line"]
                v = None if last is None or at[last][COUNT_COLUMN] is None else (1 if s["direction"] == "up" else -1) * at[last][COUNT_COLUMN]
                ours.update({COUNT_MEMBER: o[f"value__{COUNT_MEMBER}"], "origin_line20": o["word__origin_line20"],
                             **{m: o[f"word__{m}"] for m in SIZES}})
                theirs.update({COUNT_MEMBER: v, "origin_line20": s["origin_line20"], **{m: s[m] for m in SIZES}})
                if o["no_way_out_read"] == "":
                    ours["b1_position_on_tape"], theirs["b1_position_on_tape"] = b1.get(key), s["b1_position_on_tape"]
        values += rep.values("fitting calls", line, c["tick"], f"call {key}", ours, theirs, tuple(ours))
    for number in sorted(with_a_tick - met):
        rep.differ("fitting calls", "line20", at[number]["tick_position_on_tape"], f"stored call {number}", "row", None, "stored")
    rep.said("fitting calls", made=len(made), stored_with_a_tick=len(with_a_tick), values_compared=values)


def the_trades(rep: Report, run: Path, stored_trades: Path, keys: dict) -> None:
    """(b): the trader's records against a stored run's, field for field, the calls' keys translated."""
    def records(path):
        with gzip.open(path, "rt", encoding="utf8") as f:
            return [json.loads(line) for line in f if line.strip()]

    ident = lambda r: (r["record"], r["stack"], r["table"], r["key"], r["origin_position_on_tape"])
    made = {}
    for r in records(run / "stack-trades.jsonl.gz"):
        if r["table"] == 1:
            r["key"] = keys.get(r["key"], f"unmatched {r['key']}")
        made[ident(r)] = r
    theirs = {ident(r): r for r in records(refuse_afterwards(stored_trades))}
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
    rep.said("trades", made=len(made), stored=len(theirs), values_compared=values)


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
    rep = Report(header["counts"]["the_second_thing"])
    keys = the_calls(rep, run, stored, n, CALL_COLUMNS)
    made_lines, _, kinds = the_lines(rep, run, stored, n, keys, LINE_COLUMNS)
    the_closes(rep, run, stored, n, keys, made_lines, kinds, CLOSE_COLUMNS)
    the_reads_and_values(rep, run, stored, n)
    the_humps(rep, run, stored, n)
    the_starts(rep, run, stored, n)
    the_fitting_calls(rep, run, stored, n, keys)
    if args.stored_trades:
        the_trades(rep, run, Path(args.stored_trades), keys)
    out.mkdir(parents=True, exist_ok=True)
    (out / "key-map.json").write_text(json.dumps({str(k): v for k, v in keys.items()}) + "\n")
    with open(out / "differences.jsonl", "x", encoding="utf8") as f:
        for d in rep.differences:
            f.write(json.dumps(d, default=str) + "\n")
    (out / "compare.json").write_text(json.dumps(dict(trade_day=day.isoformat(), run=str(run.resolve()),
                                                     stored=str(stored.resolve()), sections=rep.sections,
                                                     differences=len(rep.differences), first_difference_of_each_line=rep.first),
                                                indent=1, default=str) + "\n")
    print(json.dumps({s: {k: v for k, v in f.items() if not k.startswith("not_made")} for s, f in rep.sections.items()}))
    print(f"differences: {len(rep.differences)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
