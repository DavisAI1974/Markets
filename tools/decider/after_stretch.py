"""AFTER THE STRETCH, never handed to a decider (tickets 40, 41, 05, P5).

Read once the run is over, from the journal and the stored rows of the stretch, by `tools/decider/afterwards.py` AS IT STANDS
(`build_lines`: the decision, the trade's own later rows, the market after the signal). This module imports nothing of it into
the deciders: `row_deciders` does not import this file or `afterwards`.

For every take and every skip (an answer row the platform applied) the line carries WITH or AGAINST: the first change of the one
price the trade depends on, read from the quotes series after the signal, each side by itself (afterwards.py: "nothing is made
from the bid and the ask together"): a BUY reads the best offer, a SELL the best bid; the first quote line at or after the signal
whose price differs from the signal's own quote on that side is the move; a buy is WITH when it moved up, a sell when it moved
down; none in the series (the stretch ends) is named "no change in the series". This is the one reading this module adds; the
series, the signal's quote and the first index are afterwards.py's own. `steps_left` is NAMED AND EMPTY on every line (it is
laid from ticket 48's table later, by the tick's place); it is never an input.
"""

from __future__ import annotations

import json
from pathlib import Path

from root import tape
from tools.decider import afterwards as aw
from tools.decider import row_deciders

COLUMNS = ["received_time_ns", "best_bid", "best_ask", "action", "price", "size", "side"]


def series(rows_folder, trade_day, from_ns, to_ns):
    """(quotes lines, prints lines) of the stretch's rows through the rows gate: a quote line at every change of the best bid or
    best offer, a print line at every print; each with its received time."""
    quotes, prints, last = [], [], None
    for position, (received, bid, ask, action, price, size, side) in tape.rows_for_calculations(rows_folder, trade_day, COLUMNS):
        if received < from_ns:
            continue
        if received >= to_ns:
            break
        if (bid, ask) != last:
            quotes.append(dict(received_ns=received, bid=bid, ask=ask, position=position))
            last = (bid, ask)
        if action == "T":
            prints.append(dict(received_ns=received, price=price, size=size, side=side, position=position))
    return quotes, prints


def with_or_against(line, quotes, times):
    """WITH, AGAINST or "no change in the series" for one opening signal's line (afterwards.build_lines' own fields)."""
    side = line["side"]
    key, ref = ("ask", line["ask"]) if side == "buy" else ("bid", line["bid"])
    start = line.get("market_after", {}).get("first_quote_index_at_or_after_signal")
    if ref is None:
        return dict(reading="no quote on this side at the signal", price_read=key)
    if start is None:        # no quote line at or after the signal: the series holds no change after it
        return dict(reading="no change in the series", price_read=key, signal_quote=ref)
    for i in range(start, len(quotes)):
        v = quotes[i].get(key)
        if isinstance(v, (int, float)) and v != ref:
            up = v > ref
            return dict(reading="WITH" if up == (side == "buy") else "AGAINST", price_read=key, signal_quote=ref, first_changed_to=v,
                        first_changed_at_ns=times[i])
    return dict(reading="no change in the series", price_read=key, signal_quote=ref)


def write(folder: Path, rows, signals, rows_folder, trade_day, from_ns, to_ns, run_header, by="decider_v2 from the stored rows"):
    """afterwards.jsonl (afterwards.py's header line, then one line for every opening signal) and header.json in `folder`."""
    quotes, prints = series(rows_folder, trade_day, from_ns, to_ns)
    qt, pt = [q["received_ns"] for q in quotes], [p["received_ns"] for p in prints]
    answers = {r["asked_at_sequence"]: r for r in rows if r["kind"] == "answer"}
    decisions = {s["sequence"]: dict(sequence=s["sequence"], action=s["answer"], why=s["why"], by=by)
                 for s in signals}
    lines = aw.build_lines(rows, decisions, (quotes, qt), (prints, pt))
    for line in lines:
        a = answers.get(line["sequence"])
        asked = a is not None and a.get("applied") is True
        line["with_or_against"] = with_or_against(line, quotes, qt) if asked else dict(reading="not asked or not answered take or skip")
        line["answer_was"] = a["action"] if a else None
        line["steps_left"] = None            # named and left empty: laid from ticket 48's table later
    header = {"header": True, "known_only_afterwards": True, "text": aw.HEADER_TEXT, "run": rows[0].get("run") if rows else None,
              "opening_signals": len(lines), "market_series_kept": True, "prints_kept": True, "decisions_file_given": True,
              "steps_left": "a column named and left empty on every line"}
    aw.write_lines(Path(folder) / "afterwards.jsonl", header, lines)
    taken = [l for l in lines if l["answer_was"] in ("take", "skip")]
    counts = {}
    for l in taken:
        k = (l["answer_was"], l["with_or_against"]["reading"])
        counts[f"{k[0]}:{k[1]}"] = counts.get(f"{k[0]}:{k[1]}", 0) + 1
    out = dict(afterwards_file="afterwards.jsonl", opening_signals=len(lines), takes_and_skips=len(taken),
               each_take_or_skip_laid_against_what_came_after=counts, steps_left="named, empty",
               quote_lines=len(quotes), print_lines=len(prints))
    return out


def run_header(session, driver, program_header):
    """The run's own header (header.json): what the run took, the row-for-row differences, the count of timer signals and the
    three counts, each a count of signals; nothing averaged."""
    d = program_header["deciders"]
    signals = driver.signals
    counts = dict(
        earlier_read_had_a_time_of_its_own=sum(1 for s in signals if s["counts"] and s["counts"]["earlier_read"]["time_is_its_own"]),
        earlier_read_line_handed=sum(1 for s in signals if s["counts"] and s["counts"]["earlier_read"]["line_handed"]),
        book_fell_back_to_the_first_level_unchecked=sum(1 for s in signals if s["counts"] and any(
            x["fell_back"] for x in s["counts"]["book_fallback"].values())),
        book_line_price_differs_from_the_signals_quote=sum(1 for s in signals if s["counts"] and any(
            x["line_price_equals_signal_quote"] is False for x in s["counts"]["book_fallback"].values())),
        width_reached_as_anything_but_line_text=sum(1 for s in signals if s["counts"] and
                                                    s["counts"]["width_as_text"]["widths_handed_as_anything_else"]),
        signals_with_no_counts_because_no_row_before_a_timer=sum(1 for s in signals if not s["counts"]),
        of_signals=len(signals))
    return dict(
        took=dict(time_for_each_tick="ticks.jsonl.gz: book_ns, rows_ns, venue_ns, rules_ns, decider_ns, wall_ns, gap_ns, kept_up",
                  time_in_all_s=program_header["wall_s"], tick_wall_ns_total=d["tick_timing_ns"]["total_wall_ns"],
                  longest_single_tick_ns=d["tick_timing_ns"]["max_wall_ns"], ticks_not_kept_up=d["tick_timing_ns"]["not_kept_up"],
                  memory_high_water_kb=program_header["max_rss_kb"],
                  question_bytes_for_each_in_signals_jsonl=[dict(sequence=s["sequence"], bytes=s["question_bytes"]) for s in signals]),
        row_for_row=dict(differences=d["row_for_row_differences"], every_one_in=d["row_for_row_differences_file"],
                         lines_compared=d["lines_compared"], lines_differ=d["lines_differ"]),
        timer_signals=d["timer_signals"], the_three_counts=counts)


def finish(session, driver, program_header, rows_folder, trade_day, from_ns, to_ns):
    # one row at a time: the hold calls, open trade and flow line rows are the journal's bulk and none of them is read here
    rows = [r for r in row_deciders.iter_events(session.folder) if r["kind"] not in ("hold call", "open trade", "flow line")]
    out = write(session.folder, rows, driver.signals, rows_folder, trade_day, from_ns, to_ns, program_header, by=driver.by)
    head = run_header(session, driver, program_header)
    (session.folder / "header.json").write_text(json.dumps(head, indent=1, default=str) + "\n")
    return dict(afterwards=out, run_header="header.json")
