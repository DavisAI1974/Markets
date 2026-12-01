"""THE FIRES WITH NO HISTORIC TRADE OPEN (ticket 48, run 470 P11; Greg: "see what types of trades our initial list covers ... and start building for a new group").

Over each trade day's rules-say table: every fire of a rule of the 32 (its `fires` column; each line says the kind of the rule's opening piece: entry, hold, exit or not said in its file,
so the entry pieces and the others are told apart and none is left out) at a tick where no historic trade is open (research_rules_pieces' own reading of open). ONE LINE A FIRE (rule, tick, side; a `buy+sell` word is one fire on both sides and gets ONE line, side `buy+sell`, counted in its own column and in no with / against cell or base): the stretch it falls in (ticks, tape trades and seconds since the historic trade before ended and until the next one starts, and whether the next one is
on its side), the 60-second dipole's and the 20-second exhaustion line's side relative to the fire's side at that tick (with, against or zero: the stored `research_columns`
values), and what the quote did next from that tick (the stored `after.` columns, known only afterwards; the best bid for a buy fire, the best ask for a sell fire, with the
fire or against it). Then, each trade day its own and side by side, counts only: by rule, the quote's next change with or against the fire; the same inside dipole with
and inside dipole against; and how many fires are followed by a historic trade on their side (the next trade of the stretch's end).
The `lean` file lays the larger word of each day beside its counts; `too few to say` stands where any trade day's cell holds fewer fires in all than five times the number of values (the floor of five is a choice of ours, not a figure of Greg's).
Research only; PROVISIONAL AND GROSS; nothing is coded as a rule or option from it.

    python3 -m tools.decider.research_uncovered_fires --rows-root /home/user/out/rows --out <a folder>
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

import numpy as np

from root import checks
from tools.decider import research_rules_pieces as rp
from tools.decider import research_tick_reads as tr

DAYS = ("20231002", "20231003", "20231017")
HEAD = ("READ FIRST\n"
        "A fire is a tick where a rule's `fires` column speaks; `kind_of_its_opening_piece` is what the rule's own file says (entry, hold, exit, or not said in its file). A fire counts here only where no historic trade is open "
        "(a trade is open from its start tick to its stored end tick, both counted). A `buy+sell` word is one fire on both sides: it has ONE line (side `buy+sell`) and is counted in its own column, in no with / against cell and no base. "
        " The quote's next change is read from the stored `after.` columns (known only afterwards): the best bid for a buy fire, the best ask for a sell "
        "fire. `none` is no next change stored. The dipole and the line are the stored values at the fire's own tick, relative to the fire's side. `followed by a historic trade on its side` "
        "is the next historic trade after the fire: it starts where the stretch ends, so `within the stretch` is by construction. Counts only; PROVISIONAL AND GROSS; nothing is coded as a rule or option.\n")
RESULTS = ("with", "against", "none")
BOTH, BOTH_WORD = "buy+sell", "not said (both sides)"
BASE_A = "a: every tick with no historic trade open"
BASE_B = "b: the ticks with no historic trade open at which any rule fired on this side"
BASE_C = "c: the rule's own fires with a historic trade open"
ABOVE, BELOW, SAME = "above the base", "below the base", "the same share as the base"
BASE_HEAD = ("THE BASE (P13). `most rules lean with` is NOT a finding until it is read against the base: the quote's next change from any tick is not even between up and down, so a fire's `with` share "
             "means something only beside the same count over the ticks the fires are chosen from. The base (a) is every tick of the trade day with no historic trade open, counted for a buy reading "
             "(the best bid's next change, `with` = up) and for a sell reading (the best ask's next change, `with` = down) apart; the base (b) is the same count over those ticks at which any rule fired on "
             "that side; (c) is each rule's own fires with a historic trade open (the fires this program leaves out of its lines), with and against. Nothing is averaged: each is its own count. "
             "`research-uncovered-fires-lean-against-base.csv` writes, for each rule, side and trade day, the four counts (the rule's with / against, the base's with / against) and says above the base, "
             "below it, or the same share, by cross-multiplying those counts (the rule's with times the base's total against the base's with times the rule's total); no band is chosen, so `the same share` "
             "means exactly equal. A fire whose word is `buy+sell` is one fire on both sides: it has ONE line (side `buy+sell`), is counted in its own column (`fires_on_both_sides_<day>`) and is in no with / against cell and in no base. `too few to say` stands where the rule's cell or the base's cell holds fewer trades in all than five times the number of values (ten for two values; the floor of five is a choice of ours, not a figure of Greg's). `the same side of the base on all three trade days` is `yes` only "
             "where all three trade days stand on the same side of their own trade day's base (a).\n")


def fire_lines(d, entry_cols, kind_of=None):
    """One line a fire with no trade open."""
    table, pos, rec, first, last, trades = d["table"], d["pos"], d["rec"], d["first"], d["last"], d["trades"]
    lastmax = np.maximum.accumulate(last)
    tapes = d["tape_positions"]
    out = []
    for nm in entry_cols:
        rule = nm.split("__")[0]
        speaks, buy, sell = rp._flags(table, nm)
        for i in np.nonzero(speaks & d["none_open"])[0]:
            i = int(i)
            j = int(np.searchsorted(lastmax, i, "left"))             # trades 0..j-1 have ended before this tick
            nx = int(np.searchsorted(first, i, "right"))              # the next trade to start
            e = int(lastmax[j - 1]) if j > 0 else None
            word = "buy+sell" if buy[i] and sell[i] else "buy" if buy[i] else "sell"
            for side in ((BOTH,) if word == "buy+sell" else (word,)):          # a buy+sell fire is ONE line with its own side word, counted in its own column
                l = dict(trade_day=d["day"], rule=rule, kind_of_its_opening_piece=(kind_of or {}).get(rule, ""), position_on_tape=int(pos[i]), side=side, fire_word=word)
                if e is None:
                    l.update(stretch_ticks_since_the_trade_before_ended="", stretch_tape_trades_since="", stretch_seconds_since="")
                else:
                    l.update(stretch_ticks_since_the_trade_before_ended=i - e,
                             stretch_tape_trades_since=int(np.searchsorted(tapes, pos[i], "right")) - int(np.searchsorted(tapes, pos[e], "right")),
                             stretch_seconds_since=(int(rec[i]) - int(rec[e])) / 1e9)
                if nx >= len(trades):
                    l.update(stretch_ticks_until_the_next_trade_starts="", stretch_tape_trades_until="", stretch_seconds_until="", next_trade_is="no trade after")
                else:
                    s = int(first[nx])
                    l.update(stretch_ticks_until_the_next_trade_starts=s - i,
                             stretch_tape_trades_until=int(np.searchsorted(tapes, pos[s], "left")) - int(np.searchsorted(tapes, pos[i], "right")),
                             stretch_seconds_until=(int(rec[s]) - int(rec[i])) / 1e9,
                             next_trade_is=BOTH_WORD if side == BOTH else "on its side" if trades[nx]["side"] == side else "on the other side")
                l["dipole_60s_relative_to_the_fire"] = BOTH_WORD if side == BOTH else tr.rel(d["dipole"][i], side)
                l["exhaustion_20s_relative_to_the_fire"] = BOTH_WORD if side == BOTH else tr.rel(d["exhaustion"][i], side)
                l["quote_next_change"] = BOTH_WORD if side == BOTH else tr.quote_word(d, i, side)
                l["followed_by_a_historic_trade_on_its_side"] = BOTH_WORD if side == BOTH else "yes" if l["next_trade_is"] == "on its side" else "no"
                out.append(l)
    return out


def counts(day, lines):
    """Counts only: rule x split x result."""
    c = collections.Counter()
    for l in lines:
        for split in ("all fires", f"dipole {l['dipole_60s_relative_to_the_fire']}"):
            c[(l["rule"], split, "quote_next_change", l["quote_next_change"])] += 1
            c[(l["rule"], split, "followed_by_a_historic_trade_on_its_side", l["followed_by_a_historic_trade_on_its_side"])] += 1
    return [dict(trade_day=day, rule=r, split=s, what=w, word=v, fires=n) for (r, s, w, v), n in sorted(c.items())]


def lean(rows, days=DAYS):
    """Each rule x split x what: the larger word of each trade day, the counts beside it, same on all three or too few to say."""
    cells = collections.defaultdict(lambda: collections.defaultdict(dict))
    for r in rows:
        cells[(r["rule"], r["split"], r["what"])][r["trade_day"]][r["word"]] = r["fires"]
    out = []
    for (rule, split, what), by in sorted(cells.items()):
        vals = ("yes", "no") if what.startswith("followed") else ("with", "against")
        row = dict(rule=rule, split=split, what=what, values=" | ".join(vals))
        larger, few = [], False
        for d in days:
            c = by.get(d, {})
            n = sum(c.get(v, 0) for v in vals)
            row[f"counts_{d}"] = " | ".join(str(c.get(v, 0)) for v in vals) + (f" | other {c.get('none', 0)}" if what == "quote_next_change" else "")
            row[f"fires_{d}"] = n
            top = max(c.get(v, 0) for v in vals)
            best = [v for v in vals if c.get(v, 0) == top and top > 0]
            w = "" if not best else best[0] if len(best) == 1 else "tie"
            row[f"larger_{d}"] = w
            larger.append(w)
            few = few or n < tr.FLOOR * len(vals)
        row["larger_the_same_on_all_three_days"] = ("not on all three trade days" if "" in larger else "too few to say" if few else "no: a tie" if "tie" in larger
                                                   else "yes" if len(set(larger)) == 1 else "no")
        out.append(row)
    return out


def _dirs(d, idx, side):
    q = "best_bid" if side == "buy" else "best_ask"
    v = d["quote_direction"][q][idx]
    up, down = int((v == "up").sum()), int((v == "down").sum())
    return up, down, len(idx) - up - down


def _base_row(day, base, rule, side, up, down, none):
    w, a = (up, down) if side == "buy" else (down, up)
    return dict(trade_day=day, base=base, rule=rule, side=side, next_up=up, next_down=down, next_none=none, **{"with": w, "against": a})


def base_rows(d, lines, entry_cols):
    """The base for the quote's next change (a, b, c), counts only."""
    day, pos, none_open = d["day"], d["pos"], d["none_open"]
    out = []
    ticks = np.nonzero(none_open)[0]
    for side in ("buy", "sell"):
        out.append(_base_row(day, BASE_A, "", side, *_dirs(d, ticks, side)))
        fired = np.unique(np.searchsorted(pos, [int(l["position_on_tape"]) for l in lines if l["side"] == side]))
        out.append(_base_row(day, BASE_B, "", side, *_dirs(d, fired, side)))
    for nm in entry_cols:
        speaks, buy, sell = rp._flags(d["table"], nm)
        for side, m in (("buy", buy & ~sell), ("sell", sell & ~buy)):          # a buy+sell fire is in neither side's base
            out.append(_base_row(day, BASE_C, nm.split("__")[0], side, *_dirs(d, np.nonzero(speaks & m & ~none_open)[0], side)))
    return out


def rule_side_counts(day, lines):
    """(rule, side) -> [with, against, none] over the P11 fires of a trade day."""
    c = collections.defaultdict(lambda: [0, 0, 0])
    for l in lines:
        if l["side"] == BOTH:
            c[(l["rule"], BOTH)][0] += 1                    # its own column: the fires on both sides
            continue
        c[(l["rule"], l["side"])][RESULTS.index(l["quote_next_change"])] += 1
    return c


def _stand(rw, ra, bw, ba):
    if min(rw + ra, bw + ba) < tr.FLOOR * 2:
        return "too few to say"
    l, r = rw * (bw + ba), bw * (rw + ra)
    return ABOVE if l > r else BELOW if l < r else SAME


def lean_against_base(rule_counts, bases, kinds, days=DAYS):
    """Each rule and side: the four counts per trade day and where the rule's with share stands against base (a) and base (b)."""
    out = []
    for rule in sorted(kinds):
        for side in ("buy", "sell"):
            row = dict(rule=rule, kind_of_its_opening_piece=kinds[rule], side=side)
            words = {"a": [], "b": []}
            for day in days:
                rw, ra, _n = rule_counts[day].get((rule, side), [0, 0, 0])
                for key, base in (("a", BASE_A), ("b", BASE_B)):
                    b = bases[day][(base, "", side)]
                    row[f"four_counts_{day}" if key == "a" else f"four_counts_b_{day}"] = f"{rw} / {ra} / {b['with']} / {b['against']}"
                    w = _stand(rw, ra, b["with"], b["against"])
                    row[f"against_base_{key}_{day}"] = w
                    words[key].append(w)
                row[f"fires_on_both_sides_{day}"] = rule_counts[day].get((rule, BOTH), [0])[0]
                c = bases[day][(BASE_C, rule, side)]
                row[f"inside_a_trade_with_against_{day}"] = f"{c['with']} / {c['against']}"
            for key in ("a", "b"):
                ws = words[key]
                row["the_same_side_of_the_base_on_all_three_days" if key == "a" else "the_same_side_of_base_b_on_all_three_days"] = (
                    "too few to say" if "too few to say" in ws else "yes" if len(set(ws)) == 1 and ws[0] != SAME else "no")
            out.append(row)
    return out


def _write(path, rows):
    rows = list(rows)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]) if rows else ["empty"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(rows_root, out, days=DAYS, platform=rp.PLATFORM):
    rows_root, out = Path(rows_root).resolve(), Path(out).resolve()
    checks.need(rows_root not in out.parents and out != rows_root, f"--out {out} is inside --rows-root {rows_root}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    kind_of = {(r["rule"], r["table_column"]): r["kind"] for r in rp.pieces_table(platform)}
    made, allc, summary, allbase, rcounts, allkinds = {}, [], {}, [], {}, {}
    for day in days:
        d = tr.load_day(rows_root / day, keep_table=True)
        entry = sorted(nm for nm in d["names"] if nm.endswith("__fires"))        # every rule's fires: the 8,605 / 8,083 / 9,424 the main session counted; the kind is on each line
        kinds = {nm.split("__")[0]: kind_of[tuple(nm.split("__"))] for nm in entry}
        lines = fire_lines(d, entry, kinds)
        made[f"research-uncovered-fires-{day}.csv"] = _write(out / f"research-uncovered-fires-{day}.csv", lines)
        allc += counts(day, lines)
        br = base_rows(d, lines, entry)
        allbase += br
        rcounts[day] = rule_side_counts(day, lines)
        allkinds.update(kinds)
        summary[day] = dict(rules=len(entry), fires_by_kind=dict(collections.Counter(kinds[r] for r, _p in {(l["rule"], l["position_on_tape"]) for l in lines})), lines=len(lines), fires=len({(l["rule"], l["position_on_tape"]) for l in lines}),
                            ticks_with_no_trade_open=int(d["none_open"].sum()))
        del d
    made["research-uncovered-fires-counts.csv"] = _write(out / "research-uncovered-fires-counts.csv", allc)
    made["research-uncovered-fires-lean.csv"] = _write(out / "research-uncovered-fires-lean.csv", lean(allc, days))
    made["research-uncovered-fires-base.csv"] = _write(out / "research-uncovered-fires-base.csv", allbase)
    bases = collections.defaultdict(dict)
    for r in allbase:
        bases[r["trade_day"]][(r["base"], r["rule"], r["side"])] = r
    made["research-uncovered-fires-lean-against-base.csv"] = _write(out / "research-uncovered-fires-lean-against-base.csv", lean_against_base(rcounts, bases, allkinds, days))
    (out / "research-uncovered-fires-READ-FIRST.txt").write_text(HEAD + BASE_HEAD)
    (out / "research-uncovered-fires-RECEIPT.json").write_text(json.dumps(dict(what="the fires of the entry pieces of the 32 with no historic trade open; counts only; PROVISIONAL AND GROSS",
                                                                                days=list(days), per_day=summary, files=made), indent=1))
    return dict(files=made, summary=summary)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows-root", default="/home/user/out/rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    r = run(a.rows_root, a.out)
    for k, n in r["files"].items():
        print(k, n, "lines")
    print(json.dumps(r["summary"]))


if __name__ == "__main__":
    main()
