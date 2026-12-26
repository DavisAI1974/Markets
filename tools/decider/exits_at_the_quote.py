"""THE QUOTE BESIDE EVERY FIRST CLOSE (job EXIT, PT-02): the two tables of `tools.decider.exits_from_holds`, each trade
and each exit piece its own, with the best bid and the best ask of the stored rows standing at the ticks they name.

    python3 -m tools.decider.exits_at_the_quote --tables <the folder of those tables> --run <the kept run's folder>
        --rows <the trade day's daily files> --out <a folder outside the run's folder and outside the daily files>

THE QUOTE STANDING AT A TICK is that of the last stored row that had one, with a place on the tape at or before the
tick's (`root.swing_turns.quote_rows`, through the rows gate). THE ROW OF A TRADE SHOWS THE BOOK BEFORE THE TRADE TOOK
FROM IT. Quotes and changes are whole price steps (round(price in dollars * 1000); a step is 0.001 dollar); a change is
counted WITH THE TRADE AS PLUS (buy: later minus earlier; sell: earlier minus later); the bid's and the ask's each their
own.
The run's trade day is read from its `start.json` and the test's trade day is refused before anything else is opened.
The quote columns and the change columns hold no fill, fee or cost, and nothing between two fills is USED in any figure;
BUT the two give-back pieces (`give_back`, `give_back_also_before_profit`) read their open profit from the paper venue's
opening FILL (the platform's `paper_execution.py`, `profit = venue.cash[key] + held * quote`), so (a) WHICH TICK is their
first close, and with it their change columns, their moments and their counts, and (b) the `open_profit` and
`highest_open_profit` inside their `first_close_reason` and `first_close_reading`, rest on that fill.
Plain counts only. PROVISIONAL AND GROSS.
"""

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from root import swing_turns, tape
from tools.decider.exits_from_holds import (BY_TRADE, BY_TRADE_AND_PIECE, PIECE_COLUMNS, RECEIPT, TRADE_COLUMNS,
                                            seconds_after, write_csv)
from tools.decider.feed_rows import refuse_the_test_day

KEPT_TABLE = Path("readings-s41") / "order-trades-each-its-own.csv"
QUOTE_BY_TRADE = "exits-at-the-quote-by-trade.csv"
QUOTE_BY_TRADE_AND_PIECE = "exits-at-the-quote-by-trade-and-piece.csv"
QUOTE_MOMENTS = "exits-at-the-quote-moments.csv"
QUOTE_RECEIPT = "EXITS-AT-THE-QUOTE.json"
STEPS_PER_DOLLAR = 1000
SIGN = {"buy": 1, "sell": -1}
PIECES_WHOSE_SAYING_RESTS_ON_A_FILL = ("give_back", "give_back_also_before_profit")

QUOTE_TRADE_COLUMNS = TRADE_COLUMNS + (
    "side", "closed_by", "parent_start", "opening_fill_received_ns",
    "seconds_from_the_opening_fill_to_the_first_hold_call",
    "bid_steps_at_the_first_hold_call", "ask_steps_at_the_first_hold_call",
    "bid_steps_at_the_last_hold_call", "ask_steps_at_the_last_hold_call",
    "bid_steps_at_the_first_close", "ask_steps_at_the_first_close",
    "bid_change_first_hold_call_to_first_close", "ask_change_first_hold_call_to_first_close",
    "bid_change_first_hold_call_to_last_hold_call", "ask_change_first_hold_call_to_last_hold_call")
QUOTE_PIECE_COLUMNS = PIECE_COLUMNS + (
    "side", "closed_by", "parent_start", "bid_steps_at_the_first_close", "ask_steps_at_the_first_close",
    "bid_change_first_hold_call_to_first_close", "ask_change_first_hold_call_to_first_close",
    "bid_change_first_close_to_last_hold_call", "ask_change_first_close_to_last_hold_call",
    "said_close_on_every_call_from_its_first", "first_close_is_the_trades_last_hold_call")
MOMENT_COLUMNS = ("piece", "side", "first_close_position", "first_close_received_ns", "bid_steps", "ask_steps", "trades",
                  "distinct_parent_starts", "trade_ids")


def held(what: str, wrong: list):
    """Stops with the count and five examples where something that must hold does not."""
    if wrong:
        raise SystemExit(f"failed: {what}: {len(wrong)}; five examples: {wrong[:5]}; nothing written")


def inside(path: Path, folder: Path):
    return path == folder or folder in path.parents


def read_table(path: Path, columns):
    """The lines of a table as dicts, and its sha256 and line count."""
    data = path.read_bytes()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        head = next(reader)
        if columns is not None and tuple(head) != tuple(columns):
            raise SystemExit(f"failed: the columns of {path} are not the first program's: nothing written")
        lines = [dict(zip(head, line, strict=True)) for line in reader]
    return lines, {"sha256": hashlib.sha256(data).hexdigest(), "lines": data.count(b"\n")}


def kept_trades(trades: list, kept: list):
    """side, closed_by and the opening fill's time of every trade: each found once in the kept table."""
    found = {}
    for r in kept:
        found.setdefault(r["trade_id"], []).append((r["side"], r["closed_by"], r["opening_fill_received"]))
    held("trades not found once in the kept table", [(t["trade_id"], len(found.get(t["trade_id"], ())))
                                                     for t in trades if len(found.get(t["trade_id"], ())) != 1])
    held("trades whose side is neither buy nor sell", [(t["trade_id"], found[t["trade_id"]][0][0])
                                                       for t in trades if found[t["trade_id"]][0][0] not in SIGN])
    return {t["trade_id"]: found[t["trade_id"]][0] for t in trades}


def named_ticks(trades: list, pieces: list):
    """Every (position, received ns) the two tables name."""
    named = set()
    for lines, stems in ((trades, ("first_hold_call", "last_hold_call", "first_close")), (pieces, ("first_close",))):
        for line in lines:
            for stem in stems:
                if line[stem + "_position"] != "":
                    named.add((int(line[stem + "_position"]), int(line[stem + "_received_ns"])))
    return sorted(named)


def quote_at(named: list, rows_folder: Path, day: dt.date):
    """{position: (bid steps, ask steps)} standing at every named tick, held against the stored rows' own times."""
    wanted = {position for position, _ in named}
    times = {position: values[0]
             for position, values in tape.rows_for_calculations(rows_folder, day, ["received_time_ns"])
             if position in wanted}
    held("named ticks without a stored row of that position and that received time",
         [(position, ns, times.get(position)) for position, ns in named if times.get(position) != ns])
    positions = np.array(sorted(wanted), np.int64)
    quote = swing_turns.quote_rows(rows_folder, day)
    sides = []
    for name in ("bid", "ask"):
        at = np.searchsorted(quote[name]["position"], positions, "right") - 1
        held(f"named ticks with no {name} standing", [int(p) for p in positions[at < 0]])
        sides.append(np.round(quote[name]["price"][at] * STEPS_PER_DOLLAR).astype(np.int64))
    return {int(p): (int(b), int(a)) for p, b, a in zip(positions, *sides)}


def change(side: str, earlier, later):
    """The bid's change and the ask's change, with the trade as plus; empty where either end is."""
    if earlier == ("", "") or later == ("", ""):
        return ("", "")
    return tuple(SIGN[side] * (b - a) for a, b in zip(earlier, later))


def tables(trades: list, pieces: list, kept: dict, quote: dict):
    """The three tables, as lists of lines."""
    def standing(position: str):
        return ("", "") if position == "" else quote[int(position)]

    one, about = [], {}
    for t in trades:
        tid = t["trade_id"]
        side, closed_by, opening = kept[tid]
        parent = tid.split("/")[0]
        first, last, close = (standing(t[s + "_position"]) for s in ("first_hold_call", "last_hold_call", "first_close"))
        about[tid] = (t, side, closed_by, parent, first, last)
        one.append([*(t[c] for c in TRADE_COLUMNS), side, closed_by, parent, opening,
                    seconds_after(int(t["first_hold_call_received_ns"]), int(opening)), *first, *last, *close,
                    *change(side, first, close), *change(side, first, last)])
    two, moments = [], {}
    for p in pieces:
        t, side, closed_by, parent, first, last = about[p["trade_id"]]
        position = p["first_close_position"]
        close = standing(position)
        if position == "":
            flags = ("", "")
        else:
            went_on = int(p["said_close"]) == int(p["hold_calls"]) - int(p["first_close_hold_calls_before"])
            flags = ("true" if went_on else "false", "true" if position == t["last_hold_call_position"] else "false")
            moment = moments.setdefault((p["piece"], side, position),
                                        {"ns": p["first_close_received_ns"], "quote": close, "trades": [], "parents": set()})
            moment["trades"].append(p["trade_id"])
            moment["parents"].add(parent)
        two.append([*(p[c] for c in PIECE_COLUMNS), side, closed_by, parent, *close, *change(side, first, close),
                    *change(side, close, last), *flags])
    three = [[piece, side, position, m["ns"], *m["quote"], len(m["trades"]), len(m["parents"]), ";".join(m["trades"])]
             for (piece, side, position), m in moments.items()]
    return one, two, three


def piece_counts(trades: list, two: list, three: list):
    """For each piece name its own counts, the pieces that never said close, and the pairs of names that are one reading."""
    lines = [dict(zip(QUOTE_PIECE_COLUMNS, line)) for line in two]
    names = list(dict.fromkeys(line["piece"] for line in lines))
    by_name = {n: [line for line in lines if line["piece"] == n] for n in names}
    alone, others = Counter(), Counter()
    for t in trades:
        closers = json.loads(t["first_close_pieces"]) if t["first_close_pieces"] else []
        for n in closers:
            (alone if len(closers) == 1 else others)[n] += 1
    counts = {}
    for n in names:
        said = [line for line in by_name[n] if line["first_close_position"] != ""]
        never_read = [line for line in by_name[n] if int(line["said_no_reading"]) == int(line["hold_calls"])]
        changes = {}
        for way in ("bid", "ask"):
            changes[way] = {}
            for side in SIGN:
                each = Counter(line[way + "_change_first_hold_call_to_first_close"] for line in said if line["side"] == side)
                changes[way][side] = {str(v): each[v] for v in sorted(each)}
        counts[n] = {
            "trades_it_ever_said_close_on": len(said),
            "distinct_moments": {side: sum(1 for m in three if m[0] == n and m[1] == side) for side in SIGN},
            "trades_it_was_the_earliest_to_say_close_on_alone": alone[n],
            "trades_it_was_the_earliest_to_say_close_on_with_others": others[n],
            "trades_on_which_every_call_was_no_reading_by_the_words_of_the_first_reason":
                dict(Counter(line["first_no_reading_reason"] for line in never_read)),
            "trades_it_went_on_saying_close_from_its_first_close":
                sum(1 for line in said if line["said_close_on_every_call_from_its_first"] == "true"
                    and line["first_close_is_the_trades_last_hold_call"] == "false"),
            "trades_it_fell_silent_again":
                sum(1 for line in said if line["said_close_on_every_call_from_its_first"] == "false"),
            "trades_its_first_close_was_the_trades_last_hold_call":
                sum(1 for line in said if line["first_close_is_the_trades_last_hold_call"] == "true"),
            "trades_by_the_bids_change_from_first_hold_call_to_first_close": changes["bid"],
            "trades_by_the_asks_change_from_first_hold_call_to_first_close": changes["ask"]}
    ticks = {n: {line["trade_id"]: line["first_close_position"] for line in by_name[n]
                 if line["first_close_position"] != ""} for n in names}
    pairs = [{"names": [a, b], "trades": len(ticks[a])}
             for i, a in enumerate(names) for b in names[i + 1:] if ticks[a] and ticks[a] == ticks[b]]
    return counts, [n for n in names if not ticks[n]], pairs


def rule_close_beside_the_trades_own(trades: list, two: list):
    """`rule_close` and the trade's own rule's close, trade by trade, from table two."""
    ticks, rules = {}, {t["trade_id"]: t["rule"] for t in trades}
    for line in two:
        line = dict(zip(QUOTE_PIECE_COLUMNS, line))
        ticks[line["trade_id"], line["piece"]] = line["first_close_position"]
    either = same = 0
    without = Counter()
    for tid, rule in rules.items():
        own = (tid, f"rule_{rule}_close (exit)")
        if own not in ticks:
            without[rule] += 1
        a, b = ticks.get((tid, "rule_close"), ""), ticks.get(own, "")
        if a or b:
            either += 1
            same += a == b
    return {"trades_where_either_has_a_first_close": either,
            "trades_where_both_have_one_at_the_same_tick": same,
            "trades_where_the_ticks_differ_or_only_one_has_one": either - same,
            "rules_with_no_such_piece_of_their_own_and_their_trades": {r: without[r] for r in sorted(without)}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name in ("--tables", "--run", "--rows", "--out"):
        ap.add_argument(name, required=True, type=Path)
    args = ap.parse_args(argv)
    folder, run, rows_folder, out = (p.resolve() for p in (args.tables, args.run, args.rows, args.out))
    trade_day = json.loads((run / "start.json").read_text(encoding="utf-8")).get("trade_day")
    refuse_the_test_day(trade_day)
    if inside(out, run):
        raise SystemExit(f"refused: --out {out} is inside the run's folder: a kept run is never written into")
    if inside(out, rows_folder):
        raise SystemExit(f"refused: --out {out} is inside the daily files: they are never written into")
    day = dt.date.fromisoformat(str(trade_day).strip())
    for name in (QUOTE_BY_TRADE, QUOTE_BY_TRADE_AND_PIECE, QUOTE_MOMENTS, QUOTE_RECEIPT):
        if (out / name).exists():
            raise SystemExit(f"refused: {out / name} is already there: an output is never rewritten")
    named_run = json.loads((folder / RECEIPT).read_text(encoding="utf-8")).get("run")
    if named_run != run.name:
        raise SystemExit(f"refused: the tables' receipt names the run {named_run!r}, not {run.name!r}")

    csv.field_size_limit(sys.maxsize)
    read = {}
    trades, read[BY_TRADE] = read_table(folder / BY_TRADE, TRADE_COLUMNS)
    pieces, read[BY_TRADE_AND_PIECE] = read_table(folder / BY_TRADE_AND_PIECE, PIECE_COLUMNS)
    kept_lines, read[KEPT_TABLE.name] = read_table(run / KEPT_TABLE, None)
    kept = kept_trades(trades, kept_lines)
    quote = quote_at(named_ticks(trades, pieces), rows_folder, day)
    one, two, three = tables(trades, pieces, kept, quote)
    counts, never, pairs = piece_counts(trades, two, three)
    ended = Counter(closed_by for _, closed_by, _ in kept.values())
    hold_pieces = [n for n in counts if n.endswith("(hold)")]
    no_single_pair = ("the pairs of names in one_reading_under_two_names have the same first-close tick on every trade"
                      if pairs else "no single pair of names has the same first-close tick on every trade")

    out.mkdir(parents=True, exist_ok=True)
    written = {QUOTE_BY_TRADE: write_csv(out / QUOTE_BY_TRADE, QUOTE_TRADE_COLUMNS, one),
               QUOTE_BY_TRADE_AND_PIECE: write_csv(out / QUOTE_BY_TRADE_AND_PIECE, QUOTE_PIECE_COLUMNS, two),
               QUOTE_MOMENTS: write_csv(out / QUOTE_MOMENTS, MOMENT_COLUMNS, three)}
    receipt = {
        "run": run.name, "trade_day": trade_day, "standing": "PROVISIONAL AND GROSS",
        "no_cost": "the quote columns and the change columns hold no fill, fee or cost, and nothing between two fills is "
                   "USED in any figure; BUT the two give-back pieces read their open profit from the paper venue's opening "
                   "FILL (the platform's paper_execution.py, profit = venue.cash[key] + held * quote), so (a) WHICH TICK "
                   "is their first close, and with it their change columns, their moments and their counts, and (b) the "
                   "open_profit and highest_open_profit inside their first_close_reason and first_close_reading, rest on "
                   "that fill",
        "pieces_whose_saying_rests_on_a_fill": list(PIECES_WHOSE_SAYING_RESTS_ON_A_FILL),
        "sign_and_unit": "a change is counted WITH THE TRADE AS PLUS (for a buy later minus earlier, for a sell earlier "
                         "minus later); a price step is 0.001 dollar; the quote columns of the tables are in whole price "
                         "steps; table two holds the quote only at the piece's first close, and the first-call and "
                         "last-call quotes of the same trade are in table one by trade_id",
        "quote": "the best bid and ask of the stored rows standing at the tick, in price steps; THE ROW OF A TRADE SHOWS "
                 "THE BOOK BEFORE THE TRADE TOOK FROM IT",
        "where_a_trades_rows_end": "A TRADE'S ROWS END WHERE THE RUN'S OWN PICKING CLOSED IT OR THE HALF HOUR ENDED, so "
                                   "'never said close' means 'not before the trade ended'",
        "how_much": f"ONE HALF HOUR of one trade day: the half hour 18:30 to 19:00 Eastern of trade day {trade_day}",
        "trades_by_closed_by": {word: ended[word] for word in sorted(ended)},
        "seconds": "the seconds to a first close (first_close_seconds_from_first_hold_call) are counted from the trade's "
                   "first hold call, not from its opening",
        "tables_read": read, "tables_written": written, "trades": len(one),
        "every_call_no_reading": "'every call no reading' is several different things: the piece was read and its state "
                                 "did not hold; a measure that is not a saying; another rule's close; no opening signal "
                                 "line; an empty line; the rule has no written close; reads this ground only for its listed "
                                 "rules; no hump under way at the origin; the start's own exchange event has not ended; does "
                                 "not speak on the trade's side. The per-piece counts hold every reason word for word. The "
                                 "table holds only the FIRST reason of a trade and piece",
        "went_on_and_fell_silent": "trades_it_went_on_saying_close_from_its_first_close counts only trades whose first "
                                   "close was NOT the last hold call; with trades_it_fell_silent_again and "
                                   "trades_its_first_close_was_the_trades_last_hold_call it adds up to "
                                   "trades_it_ever_said_close_on; 'fell silent again' means at least one later call was "
                                   "not a close, not that the piece stopped for good",
        "by_piece_name": counts,
        "pieces_that_never_said_close": {
            "note": f"a zero here is not a finding about an exit; {sum(1 for n in never if n in hold_pieces)} of the "
                    f"{len(hold_pieces)} (hold) pieces are among these", "names": never},
        "one_reading_under_two_names": pairs,
        "rule_close_and_the_trades_own_rule_close": rule_close_beside_the_trades_own(trades, two),
        "one_reading_under_two_names_note":
            f"{no_single_pair}, BUT rule_close and the trade's own rule's close are ONE reading under two names where the "
            "count above (rule_close_and_the_trades_own_rule_close) says so; they are not two pieces that agree, and "
            "every 'with others' count of these names holds the other name of the same reading"}
    with open(out / QUOTE_RECEIPT, "x", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"trades {len(one)}, trade and piece lines {len(two)}, moments {len(three)}; written to {out}")


if __name__ == "__main__":
    main()
