"""THE THREE LAYERS A STACK READS AT A START, BESIDE THE ROWS (the plan of the first paper run with the stacks, B1, with its dated
note of 2026-12-27: M1, N2). It makes NOTHING NEW: it builds the walk's own day (`root.fitting_walk.Day`, not changed: its `U`, `C`,
`members` and `one_of_the_ten`) and writes what the walk read AT A START, each row with the time it is known.

  stack-lines-<yyyymmdd>.parquet   one row for every line of the walk's two tables that has an origin, PLACED AT ITS ORIGIN
                                   (`origin_received_ns`, `origin_position_on_tape`), sorted by (time, place, table, key)
  stack-calls-<yyyymmdd>.parquet   one row for every call of the two stored lines that has a tick, PLACED AT THE CALL'S TICK
                                   (`tick_received_ns`, `tick_position_on_tape`), sorted by (time, place, line, hump)
  stack-closes-<yyyymmdd>.parquet  one row for every line and each of the ten ways out that closed it AFTER its origin, PLACED AT
                                   THE CLOSING TICK (`close_received_ns`, `close_position_on_tape`), sorted by (time, place,
                                   table, key, way). No result is in it: the quote at a close is read from the feed's rows.
  STACK-LAYERS-<yyyymmdd>.json     the receipt: the tables read and the program by sha256, every column's source and known-at
                                   word as the tables' own receipts give it, the rows of each layer, the lines with no origin

Times are the stored rows' received time at the row the gate passes. The two quote columns of the lines are the walk's own
(`U["own0"]`, `U["other0"]`): in price steps and MIRRORED for a sell (own = the best bid for a buy, minus the best ask for a sell).

A REFUSAL STOPS THE PROGRAM: a column of a layer whose known-at word is later than the layer's time; a member `Day.members` does
not hold; a third, a tenth; the trade day's own net way; `at_the_origin__<x>` filled for a way out that does not read the settled
quote at the origin; a close at or before its line's origin; a tick, an origin or a closing tick that is not a stored row the gate
passes. Trade days: 2023-10-02, 2023-10-03 and 2023-10-17 only; 2023-10-18 and 2023-10-16 are refused before anything is read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from . import checks
from . import fitting_counts as FC
from . import fitting_walk as FW
from . import price_swings as PS
from . import swing_fitting as SF
from . import swing_lows as SL
from . import swing_trades as STR

DAYS = ("20231002", "20231003", "20231017")
LAYERS = ("stack-lines", "stack-calls", "stack-closes")
ROW_GROUP = 2000
# THE KNOWN-AT WORDS A COLUMN MAY HOLD, layer by layer (a key holds no reading).
LINES_MAY = frozenset(FC.EARLY) | {SF.A_KEY}
CALLS_MAY = frozenset({SF.AT_THE_CALL, SF.AT_THE_CALLS_TICK, SF.A_KEY})
CLOSES_MAY = frozenset({STR.AT_ITS_TICK, SF.A_KEY})
# M1 of the plan's note: `at_the_origin__<x>` is the one derived column whose source column's word is later than the origin.
WAYS_AT_THE_ORIGIN = ("bq", "x3q")                      # the two that read the settled quote at the origin
AT_THE_ORIGIN_WORDS = {FW.AT_ORIGIN: "closed at the origin", FW.NO_LIFE: "no life at the quote"}
CLOSED_WORD = "closed"                                  # the word of a way out's own column where it closed after the origin
CALL_STORED = ("line", "began_by")                      # the calls' columns written as the walk holds them, beside those made below
LINE_TABLE = ("starts", "calls")                        # `table` 0 and 1


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def refuse(layer: str, name: str, source: dict, may: frozenset) -> None:
    """Every known-at word of every source column of `source` ({table: {column: word}}) must be one the layer may hold."""
    for table, columns in source.items():
        for column, word in columns.items():
            checks.need(word in may, f"{layer}.{name}: its source `{column}` of the {table} table is known `{word}`: later than the layer's own time, or unsaid")


def words_array(values) -> "np.ndarray":
    out = np.empty(len(values), dtype=object)
    out[:] = [None if v is None else str(v) for v in values]
    return out


def arrow(values):
    import pyarrow as pa
    if values.dtype == object:
        return pa.array(values.tolist(), pa.string())
    if values.dtype.kind == "f":
        return pa.array(values, pa.float64(), from_pandas=True)        # nan: an empty cell
    return pa.array(values)


def placing(D, ticks: np.ndarray, said: str) -> tuple:
    """(row, received time) of places on the tape: each must be a stored row the gate passes."""
    position = D.Q["position"]
    row = np.minimum(np.searchsorted(position, ticks), len(position) - 1)
    checks.need(bool(np.all(position[row] == ticks)), f"{said} is not a stored row the gate passes")
    return row, D.Q["received"][row]


def in_both(D, column: str) -> dict:
    """{table: {column: its known word}} of a column each of the two tables holds."""
    return {name: {column: X["known"].get(column)} for name, X in zip(LINE_TABLE, (D.S, D.K))}


def lines_layer(D) -> tuple:
    """(columns {name: array}, sources {name: {...}}, lines with no origin by table and kind)."""
    U, S, K = D.U, D.S, D.K
    there = np.flatnonzero(U["there"])
    place = U["origin"][there].astype(np.int64)
    row, received = placing(D, place, "an origin")
    checks.need(np.array_equal(row, U["row"][there]), "an origin is not on the walk's own row")
    stored = np.concatenate([S["T"]["origin_received_ns"], K["T"]["origin_received_ns"]])[there]
    checks.need(bool(np.all(stored == received.astype(np.float64))), "a table's origin received time is not the stored row's")
    order = there[np.lexsort((U["key"][there], U["table"][there], place, received))]
    row = U["row"][order]
    columns, sources = {}, {}

    def put(name, values, source):
        refuse("stack-lines", name, source, LINES_MAY)
        columns[name], sources[name] = values, dict(known=source)

    put("table", U["table"][order].astype(np.int8), {t: {"the line's table": SF.A_KEY} for t in LINE_TABLE})
    put("key", U["key"][order].astype(np.int64), dict(starts={"trade_line": S["known"].get("trade_line")}, calls={"call_line": K["known"].get("call_line")}))
    put("kind", words_array(U["kind"][order]), dict(starts={"kind": S["known"].get("kind")},
                                                    calls={c: K["known"].get(c) for c in ("line", "is_a_flip")}))
    put("side", U["sd"][order].astype(np.int8), in_both(D, "direction"))
    put("apart", U["apart"][order].astype(bool), dict(starts={"no_start": S["known"].get("no_start")}, calls={"no_way_out_read": K["known"].get("no_way_out_read")}))
    put("apart_free", U["apart_free"][order].astype(bool), dict(starts={"no_start": S["known"].get("no_start")},
                                                               calls={c: K["known"].get(c) for c in ("seen_at_its_tick", "no_way_out_read", "tick_position_on_tape")}))
    put("dipole_at_the_origin", words_array(U["dipole"][order]), in_both(D, "origin_line60"))
    quotes = {name: {c: X["known"].get(c) for c in ("direction", "origin_best_bid", "origin_best_ask")} for name, X in zip(LINE_TABLE, (S, K))}
    put("origin_own_quote_steps", U["own0"][order], quotes)
    put("origin_other_quote_steps", U["other0"][order], quotes)
    put("origin_received_ns", D.Q["received"][row].astype(np.int64), in_both(D, "origin_received_ns"))
    put("origin_position_on_tape", U["origin"][order].astype(np.int64), in_both(D, "origin_position_on_tape"))

    for x in FW.TEN:
        w = FW.one_of_the_ten(U, S, K, D.Q, x)
        cat = w["cat"][order]
        values = np.full(len(order), None, dtype=object)
        for code, word in AT_THE_ORIGIN_WORDS.items():
            values[cat == code] = word
        filled = bool(np.any(values != None))           # noqa: E711 (elementwise)
        checks.need(x in WAYS_AT_THE_ORIGIN or not filled, f"stack-lines.at_the_origin__{x} is filled: only {WAYS_AT_THE_ORIGIN} read the settled quote at the origin")
        name = f"at_the_origin__{x}"
        columns[name] = values
        sources[name] = dict(known=SF.AT_THE_ORIGIN_KNOWN, derived_from=f"the walk's `cat` AT_ORIGIN and NO_LIFE under `{x}`, nothing else of it",
                             source_column_word={name_: {x: X["known"].get(x)} for name_, X in zip(LINE_TABLE, (S, K))},
                             why="the source column's word is later than the origin; what is written is only that the way out closed at the origin, or that there was "
                                 "no life at the quote: the quote bail's and the settled quote's own reading at the origin. Every other line is empty, and an empty "
                                 "cell says nothing of a later close")

    members = dict(D.members)
    for name, held in members.items():
        checks.need(name != FW.NET_WAY[0], "the trade day's own net way is known only afterwards and is no layer of a stack")
        checks.need(name in D.members, f"`{name}` is not a member the walk's day holds")
        checks.need(held["how"] in ("words", "sign"), f"`{name}` is laid by `{held['how']}`: a third and a tenth hold the whole trade day")
        put(f"m__{name}", words_array(held["group"][order]), {t: {name: held["known"][t]} for t in LINE_TABLE if t in held["known"]})
        sources[f"m__{name}"]["derived_from"] = f"Day.members['{name}']['group'] (laid by its {held['how']}; a line of a table that does not hold it: '{FW.NOT_HERE}')"

    missing = ~U["there"]
    no_origin = {LINE_TABLE[code]: {k: int((missing & (U["table"] == code) & (U["kind"] == k)).sum()) for k in FW.KIND_WORDS if (missing & (U["table"] == code) & (U["kind"] == k)).any()}
                 for code in (0, 1)}
    return columns, sources, no_origin


def calls_layer(D) -> tuple:
    K, C = D.K, D.C
    T = K["T"]
    idx = np.concatenate([C[line]["idx"] for line in SF.LINES])
    ticks = T["tick_position_on_tape"][idx].astype(np.int64)
    _, received = placing(D, ticks, "a call's tick")
    checks.need(bool(np.all(T["tick_received_ns"][idx] == received.astype(np.float64))), "a call's tick received time is not the stored row's")
    order = np.lexsort((T["hump"][idx], T["line"][idx].astype(str), ticks, received))
    idx, ticks, received = idx[order], ticks[order], received[order]
    columns, sources = {}, {}
    one = lambda column: {"calls": {column: K["known"].get(column)}}

    def put(name, values, source):
        refuse("stack-calls", name, source, CALLS_MAY)
        columns[name], sources[name] = values, dict(known=source)

    put("call_line", T["call_line"][idx].astype(np.int64), one("call_line"))
    put("hump", T["hump"][idx].astype(np.int64), one("hump"))
    for name in CALL_STORED:
        put(name, words_array(T[name][idx]), one(name))
    checks.need(bool(np.all(np.isin(T["direction"][idx], ("up", "down")))), "a call's direction is neither up nor down")
    put("way", np.where(T["direction"][idx] == "up", 1, -1).astype(np.int8), one("direction"))
    for name in ("is_a_flip", "seen_at_its_tick"):
        checks.need(bool(np.all(np.isin(T[name][idx], ("true", "false")))), f"a call's `{name}` is neither true nor false")
        put(name, T[name][idx] == "true", one(name))
    for s in SF.STANDINGS:
        put(f"standing__{s}", T[SF.STANDING_COLUMN[s]][idx].astype(np.float64), one(SF.STANDING_COLUMN[s]))
    for form in SF.FORMS:
        put(f"flips_buying_less_selling_{form}", T[f"flips_buying_less_selling_{form}"][idx].astype(np.float64), one(f"flips_buying_less_selling_{form}"))
    put("tick_received_ns", received.astype(np.int64), one("tick_received_ns"))
    put("tick_position_on_tape", ticks, one("tick_position_on_tape"))
    return columns, sources


def closes_layer(D) -> tuple:
    U, S, K = D.U, D.S, D.K
    parts = []
    for x in FW.TEN:
        w = FW.one_of_the_ten(U, S, K, D.Q, x)
        closed = w["closed"]
        said = np.concatenate([S["T"][x], K["T"][x]])
        checks.need(np.array_equal(closed, (said == CLOSED_WORD) & ~U["apart"]),
                    f"the lines `{x}` closed after the origin are not those its own column, known at its tick, says closed")
        tick = w["tick"]
        at = np.flatnonzero(closed)
        checks.need(bool(U["there"][at].all()), f"a line closed under `{x}` has no origin")
        checks.need(bool(np.all(tick[at] > U["origin"][at])), f"a close under `{x}` is at or before its line's origin")
        parts.append((x, at, tick[at].astype(np.int64)))
    line = np.concatenate([at for _, at, _ in parts])
    way = np.concatenate([np.full(len(at), x, dtype=object) for x, at, _ in parts])
    tick = np.concatenate([t for _, _, t in parts])
    _, received = placing(D, tick, "a closing tick")
    table, key = U["table"][line], U["key"][line]
    order = np.lexsort((way.astype(str), key, table, tick, received))
    columns, sources = {}, {}

    def put(name, values, source):
        refuse("stack-closes", name, source, CLOSES_MAY)
        columns[name], sources[name] = values, dict(known=source)

    at_tick = {name: {f"{x}_position_on_tape": X["known"].get(f"{x}_position_on_tape") for x in FW.TEN} | {x: X["known"].get(x) for x in FW.TEN}
               for name, X in zip(LINE_TABLE, (S, K))}
    put("table", table[order].astype(np.int8), {t: {"the line's table": SF.A_KEY} for t in LINE_TABLE})
    put("key", key[order].astype(np.int64), dict(starts={"trade_line": S["known"].get("trade_line")}, calls={"call_line": K["known"].get("call_line")}))
    put("way", way[order], at_tick)
    put("close_received_ns", received[order].astype(np.int64), at_tick)
    put("close_position_on_tape", tick[order], at_tick)
    return columns, sources


def layers(D) -> tuple:
    """({layer: {column: array}}, {layer: {column: its source}}, the lines with no origin). Every refusal is made here."""
    lines, lines_from, no_origin = lines_layer(D)
    calls, calls_from = calls_layer(D)
    closes, closes_from = closes_layer(D)
    made = dict(zip(LAYERS, (lines, calls, closes)))
    for name, columns in made.items():
        checks.need(not [c for c in columns if c.startswith("after.")], f"{name}: a column whose name begins `after.`")
    return made, dict(zip(LAYERS, (lines_from, calls_from, closes_from))), no_origin


def run(day: str, rows_folder: Path, out: Path) -> dict:
    import pyarrow as pa
    import pyarrow.parquet as pq
    began = time.time()
    day = day.replace("-", "")
    PS.refuse_the_test_day(PS.parse_trade_day(day))
    checks.need(day in DAYS, f"trade day {day} is not one of the three research trade days {DAYS}: nothing is read")
    rows_folder, out = Path(rows_folder), Path(out)
    checks.need(rows_folder.resolve() not in [out.resolve(), *out.resolve().parents], "the output folder is inside the daily files: give a folder outside them")
    D = FW.Day(day, rows_folder, rows_folder / "afterwards" / "swing-fitting")
    made, sources, no_origin = layers(D)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, columns in made.items():
        path = out / f"{name}-{day}.parquet"
        pq.write_table(pa.table({c: arrow(v) for c, v in columns.items()}), path, compression="zstd", row_group_size=ROW_GROUP)
        files[path.name] = dict(sha256=sha(path), bytes=path.stat().st_size, rows=len(next(iter(columns.values()))))
    tables = {k: dict(file=p.name, sha256=sha(p)) for k, p in D.files.items()}
    tables["the stored rows"] = {p.name: sha(p) for p in FW.SL.tape.stored_row_files(rows_folder, PS.parse_trade_day(day))}
    tables["the stored prints (the walk's net way reads them; nothing of it is written)"] = D.net["read_from"]
    receipt = dict(
        what="the three layers a stack reads at a start, beside the rows: each row with the time it is known; from the walk's own day, unchanged",
        trade_day=day,
        the_program=dict(file="root/stack_layers.py", sha256=sha(Path(__file__))),
        the_walks_program=dict(file="root/fitting_walk.py", sha256=sha(Path(FW.__file__))),
        the_counts_program=dict(file="root/fitting_counts.py", sha256=sha(Path(FC.__file__))),
        the_tables_read=tables,
        the_quotes_of_the_lines="price steps, MIRRORED for a sell: own = best bid (buy), minus best ask (sell); other = best ask (buy), minus best bid (sell)",
        placed=dict(zip(LAYERS, (["origin_received_ns", "origin_position_on_tape"], ["tick_received_ns", "tick_position_on_tape"],
                                 ["close_received_ns", "close_position_on_tape"]))),
        order_of_each_file=dict(zip(LAYERS, ("origin time, origin place, table, key", "tick time, tick place, line, hump", "closing time, closing place, table, key, way"))),
        columns=sources,
        the_closes_rows="the lines each of the ten closed after its origin (the walk's `one_of_the_ten` `closed`, held equal to the way out's own column being "
                        f"'{CLOSED_WORD}' and the line not apart, a word known at the origin); the walk's `cat` also reads `<x>_result`, known at the end of the "
                        "closing tick's event, and no result is in the file",
        members=len(D.members),
        rows={name: len(next(iter(made[name].values()))) for name in LAYERS},
        lines_with_no_origin_by_kind=no_origin,
        files=files, seconds=round(time.time() - began, 1))
    (out / f"STACK-LAYERS-{day}.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("trade_day")
    parser.add_argument("--rows", required=True, type=Path, help="the trade day's daily files")
    parser.add_argument("--out", required=True, type=Path, help="a folder outside the daily files")
    a = parser.parse_args()
    receipt = run(a.trade_day, a.rows, a.out)
    print(json.dumps({k: receipt[k] for k in ("trade_day", "rows", "members", "lines_with_no_origin_by_kind", "seconds")}))


if __name__ == "__main__":
    main()
