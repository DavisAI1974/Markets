"""THE COVERAGE MAP OF THE 32 RULES BY KIND OF PIECE AND BY PART OF A HISTORIC TRADE (ticket 48, run 470 P5).

Greg, 2026-11-30: "part of the 32 list is just rules for what happens in the trade. That was by intent. We wanted some trade entry pieces, some exit
pieces and some hold pieces. So part of our research should be putting parts of those 3 different pieces of a trade together to make better strategies".

(a) THE PIECES, named from the rule files themselves (`<platform>/paper_platform/rules/<rule>.json`), written to `research-pieces-of-the-32.csv`:
    each rule's OPENING (the table's `armed` and `fires` columns) and each rule's own CLOSE (the `closes` column) is one piece.
      - a rule whose file says `"role": "entry"`: its opening is an ENTRY piece;
      - a rule whose file says `"role": "manager"`: its opening is read from the file's own `"when_confirmed"` word: `exit` is an EXIT piece, `hold` a
        HOLD piece; any other word (CX13 and CX14 say `suspend additions`) does not say that the trade is kept open or ended: "not said in its file";
      - the close of a rule is an EXIT piece where its file states one (a CX rule's `close_any` or `directional_close`; a CL rule's `CLOSES` lines),
        "not said in its file" where it states none (CX05 and CX06).
    The table gives each piece's rule, kind and the file's own words it was taken from.
(b) THE PARTS OF A HISTORIC TRADE (no figure chosen): the tick before its start; its start tick; while it is open, the ticks strictly between its start and
    its end tick in three equal parts by the trade's own ticks (n // 3 first, n // 3 last, the rest the middle); its end tick (the tick of its stored end
    position; for a trade ended by the wait, the last tick at or before its end moment); and the ticks with no historic trade open (no trade's start tick
    to end tick). A tick where one trade ends and the next starts is the end tick of the one and the start tick of the other: each trade counts it in its own part.
(c) THE MAP `research-pieces-map-<day>.csv`: for each piece, the column it speaks in (`fires` or `armed` for an opening, `closes` for a close) and each part,
    how many times it speaks, on the trade's side and against it. A word `buy+sell` is on its side and against. A close has no word: its side is the
    side of the rule's own notional ideas standing at that tick (every fire starts one, the first close ends them all: the rules-say table's own
    reading); a close with no idea standing is counted as `no side`. Counts only; a trade day is its own.
(d) ONE LINE FOR EVERY HISTORIC TRADE `research-pieces-trades-<day>.csv` (it holds the trade's end: for `afterwards/`): direction, side, length three
    ways with its third in each, the stored kind of ending, and, from the `fires` column (an opening) and the `closes` column, the pieces that spoke:
    entry pieces at the tick before the start or the start tick, on its side and against it; hold pieces in each part while open; exit pieces in each part
    while open and at the end tick; and how many ticks before its end tick the first exit piece on its side spoke after the start tick (0 = at the end tick).

Stored files only (the rules-say table, the day's historic trades and the stored combine pieces for the lengths and thirds). PROVISIONAL AND GROSS.
Nothing is coded as a rule or option from it.

    python3 -m tools.decider.research_rules_pieces --day-folder /home/user/out/rows/<day> [--rules-say <folder of the table>] --out <a folder>
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import re
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from root import checks

PLATFORM = Path("/home/user/paper-trading-platform")
NOT_SAID = "not said in its file"
ENTRY, HOLD, EXIT = "entry", "hold", "exit"
PARTS = ("tick before the start", "start tick", "open, first part", "open, middle part", "open, last part", "end tick")
NONE_OPEN = "no historic trade open"
CLOSE_SIDE_NOTE = ("a close has no word of its own: its side is the union of that rule's fires since its previous close (the sides of its own fires) (every fire starts a notional idea, the "
                   "first close ends them all; closes come before fires at the same tick); a close with nothing fired before it has no side (`no side`); a `buy+sell` word counts on both sides; "
                   "the headline counts are an entry piece on its side at or before the start, a hold piece on its side while open, and an exit piece on its side in the last part or at the end "
                   "tick (the fields `entry_on_its_side_at_or_before_the_start`, `hold_on_its_side_while_open`, `exit_on_its_side_in_the_last_part_or_at_the_end_tick`, "
                   "`all_three_on_its_side_headline`); the wider window of research_pieces_joined counts an exit piece in ANY part or at the end tick "
                   "(`exit_on_its_side_in_any_part_or_at_the_end_tick`)")
OPEN_NOTE = ("a historic trade is open from the tick of its start position to the tick of its stored end position, both counted (a trade ended by the wait: "
             "to the last tick at or before its end moment); a tick where one trade ends and the next starts is the end tick of the one and the start tick of "
             "the next, and each counts it in its own part; a tick is `no historic trade open` where no trade's start tick to end tick holds it")
PIECE_FIELDS = ["rule", "piece", "table_column", "kind", "taken_from_the_file"]
MAP_FIELDS = ["trade_day", "piece", "rule", "table_column", "kind", "part", "speaks", "on_the_trades_side", "against_the_trades_side", "no_side", "buy_word", "sell_word"]
THIRD_FIELDS = [("ticks", "length_ticks", "third_by_ticks"), ("tape_trades", "length_tape_trades", "third_by_tape_trades"), ("seconds", "length_seconds", "third")]


def pieces_table(platform=PLATFORM):
    """Every rule's opening and close as pieces, kind from the rule file's own words."""
    rows = []
    for f in sorted(glob.glob(str(Path(platform) / "paper_platform" / "rules" / "*.json"))):
        d = json.load(open(f))
        rid, role, spec = d["id"], d["role"], d["specification"]
        if role == "entry":
            rows.append(dict(rule=rid, piece=f"{rid} opening", table_column="fires", kind=ENTRY, taken_from_the_file='"role": "entry"'))
            rows.append(dict(rule=rid, piece=f"{rid} opening", table_column="armed", kind=ENTRY, taken_from_the_file='"role": "entry"'))
        else:
            word = d.get("when_confirmed", "")
            m = re.search(r"\*\*Manage\.\*\*([^\n]*)", spec)
            kind = EXIT if word == "exit" else HOLD if word == "hold" else NOT_SAID
            for col in ("fires", "armed"):
                rows.append(dict(rule=rid, piece=f"{rid} opening", table_column=col, kind=kind,
                                 taken_from_the_file=f'"role": "manager", "when_confirmed": "{word}"; Manage:{m.group(1) if m else ""}'))
        close = None
        if d.get("close_any"):
            close = f'"close_any": {json.dumps(d["close_any"])}'
        elif d.get("directional_close"):
            close = f'"directional_close": {json.dumps(d["directional_close"])}'
        else:
            lines = re.findall(r"(?m)^- (CLOSES[^\n]*)", spec)
            if lines:
                close = " | ".join(x.strip() for x in lines)
        rows.append(dict(rule=rid, piece=f"{rid} close", table_column="closes", kind=EXIT if close else NOT_SAID,
                         taken_from_the_file=close or "the file states no close condition"))
    return rows


def _files(rules_say, day):
    fs = sorted(glob.glob(str(Path(rules_say) / f"calc-rules_say-{day}-part*.parquet"))) or \
        sorted(glob.glob(str(Path(rules_say) / "**" / f"calc-rules_say-{day}-part*.parquet"), recursive=True))
    checks.need(bool(fs), f"{rules_say}: no rules-say table (calc-rules_say-{day}-part*.parquet)")
    return fs


def load(day_folder, rules_say=None):
    day = Path(day_folder).name
    rules_say = Path(rules_say) if rules_say else Path(day_folder) / "afterwards" / "rules-say"
    fs = _files(rules_say, day)
    names = [n for n in pq.read_schema(fs[0]).names if n.endswith(("__fires", "__armed", "__closes"))]
    table = pa.concat_tables([pq.read_table(f, columns=["position_on_tape", "received_time_ns"] + names) for f in fs])
    trades = pq.read_table(Path(day_folder) / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet",
                           columns=["trade", "side", "onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist()
    pieces = {p["trade"]: p for p in pq.read_table(
        Path(day_folder) / "afterwards" / "combine" / f"research-combine-pieces-{day}.parquet",
        columns=["trade", "direction", "kind_of_ending", "length_ticks", "third_by_ticks", "length_tape_trades", "third_by_tape_trades", "length_seconds", "third"]).to_pylist()}
    return table, names, trades, pieces


def third_of(place, n):
    k = n // 3
    return 0 if place <= k else 2 if place > n - k else 1


def _words(table, name):
    return np.array(table.column(name).to_pylist(), object)


def _flags(table, name):
    """(speaks, buy in the word, sell in the word) for a fires or armed column, by arrow's own string match."""
    import pyarrow.compute as pc
    col = table.column(name).combine_chunks()
    return (np.asarray(pc.not_equal(col, "none").to_numpy(zero_copy_only=False), bool), np.asarray(pc.match_substring(col, "buy").to_numpy(zero_copy_only=False), bool),
            np.asarray(pc.match_substring(col, "sell").to_numpy(zero_copy_only=False), bool))


def _cum(mask):
    return np.concatenate([[0], np.cumsum(mask, dtype=np.int64)])


def _close_sides(fire_words, closes):
    """The side of the rule's own notional ideas standing at each close tick: every fire starts one, the first close ends them all (closes come
    before fires at the same tick, as a close needs an idea that already stands)."""
    out = {}
    stand = set()
    fi = np.nonzero(fire_words != "none")[0]
    j = 0
    for c in np.nonzero(closes)[0]:
        while j < len(fi) and fi[j] < c:
            stand.update(fire_words[fi[j]].split("+"))
            j += 1
        out[int(c)] = "+".join(sorted(stand)) if stand else ""
        stand = set()
    return out


def piece_flags(table, names, n):
    """piece column -> (speaks, buy in the word, sell in the word, no side) as boolean arrays over the table's ticks (a close's side: the side of the rule's own
    notional ideas standing at that tick)."""
    flags = {}
    for nm in names:
        rule, col = nm.split("__")
        if col == "closes":
            sides = _close_sides(_words(table, f"{rule}__fires"), np.array(table.column(nm).to_pylist(), bool))
            sp = np.zeros(n, bool); cb = np.zeros(n, bool); cs = np.zeros(n, bool); cn = np.zeros(n, bool)
            for i, sd in sides.items():
                sp[i] = True
                cb[i], cs[i], cn[i] = "buy" in sd.split("+"), "sell" in sd.split("+"), sd == ""
            flags[nm] = (sp, cb, cs, cn)
        else:
            sp, cb, cs = _flags(table, nm)
            flags[nm] = (sp, cb, cs, np.zeros(n, bool))
    return flags


def read(day_folder, rules_say=None, platform=PLATFORM):
    day = Path(day_folder).name
    table, names, trades, stored = load(day_folder, rules_say)
    pos, rec = table.column("position_on_tape").to_numpy(), table.column("received_time_ns").to_numpy()
    checks.need(bool(np.all(np.diff(pos) > 0)), "the table's positions are not in tape order")
    n = len(pos)
    first = np.array([int(np.searchsorted(pos, t["onset_position_on_tape"])) for t in trades])
    last = np.array([int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None
                     else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1 for t in trades])
    checks.need(bool(np.all(last >= first)), "a trade ends before it starts")
    covered = np.zeros(n + 1, np.int64)
    for a, b in zip(first, last):
        covered[a] += 1
        covered[b + 1] -= 1
    none_open = np.cumsum(covered[:n]) == 0
    # the bounds of the parts of each trade, as tick indexes [a, b)
    bounds = []
    for a, b in zip(first, last):
        inner = int(b - a - 1)
        k = inner // 3
        s = a + 1
        bounds.append({PARTS[0]: (a - 1, a) if a > 0 else (0, 0), PARTS[1]: (a, a + 1), PARTS[2]: (s, s + k), PARTS[3]: (s + k, s + inner - k),
                       PARTS[4]: (s + inner - k, s + inner), PARTS[5]: (b, b + 1) if b > a else (0, 0)})
    kinds = pieces_table(platform)
    kind_of = {(r["rule"], r["table_column"]): r for r in kinds}
    flags = piece_flags(table, names, n)
    map_rows, cum = [], {}
    for nm in names:
        rule, col = nm.split("__")
        cum[nm] = tuple(_cum(x) for x in flags[nm])
        info = kind_of[(rule, col)]
        for part in PARTS:
            tot = [0, 0, 0, 0]
            for t, bd in zip(trades, bounds):
                a, b = bd[part]
                if b <= a:
                    continue
                c = [x[b] - x[a] for x in cum[nm]]
                mine, other = (c[1], c[2]) if t["side"] == "buy" else (c[2], c[1])
                tot[0] += c[0]; tot[1] += mine; tot[2] += other; tot[3] += c[3]
            map_rows.append(dict(trade_day=day, piece=info["piece"], rule=rule, table_column=col, kind=info["kind"], part=part, speaks=tot[0],
                                 on_the_trades_side=tot[1], against_the_trades_side=tot[2], no_side=tot[3], buy_word="", sell_word=""))
        c = [int(x[none_open].sum()) for x in flags[nm]]
        map_rows.append(dict(trade_day=day, piece=info["piece"], rule=rule, table_column=col, kind=info["kind"], part=NONE_OPEN, speaks=c[0],
                             on_the_trades_side="", against_the_trades_side="", no_side=c[3], buy_word=c[1], sell_word=c[2]))
    lines = trade_lines(day, trades, stored, bounds, first, last, names, cum, kind_of)
    receipt = dict(trade_day=day, ticks=int(n), trades=len(trades), how_a_trade_is_open=OPEN_NOTE, how_a_closes_side_is_decided=CLOSE_SIDE_NOTE,
                   trades_ending_at_the_tick_the_next_starts=int(sum(1 for k in range(len(trades) - 1) if last[k] == first[k + 1])),
                   ticks_with_no_trade_open=int(none_open.sum()), platform=str(platform), rules_say_folder=str(rules_say or Path(day_folder) / "afterwards" / "rules-say"))
    return kinds, map_rows, lines, receipt


def trade_lines(day, trades, stored, bounds, first, last, names, cum, kind_of):
    """(d): one line for each historic trade, from the cumulative counts of each piece's speaking ticks."""
    def pieces_of(kind, columns):
        return sorted(nm for nm in names if nm.split("__")[1] in columns and kind_of[tuple(nm.split("__"))]["kind"] == kind)
    entry, hold, exit_ = pieces_of(ENTRY, ("fires",)), pieces_of(HOLD, ("fires",)), pieces_of(EXIT, ("fires", "closes"))
    out = []
    for t, bd, a, b in zip(trades, bounds, first, last):
        p = stored[t["trade"]]
        mine = 1 if t["side"] == "buy" else 2           # the cumulative index of its side's word (buy 1, sell 2)
        other = 3 - mine

        def spoke(nm, lo, hi, which):
            return hi > lo and cum[nm][which][hi] - cum[nm][which][lo] > 0

        def named(group, part_names, which):
            lo, hi = min(bd[x][0] for x in part_names), max(bd[x][1] for x in part_names)
            return ";".join(nm.split("__")[0] + ("" if nm.endswith("fires") else " close") for nm in group if spoke(nm, lo, hi, which))
        line = dict(trade_day=day, trade=t["trade"], side=t["side"], direction=p["direction"], kind_of_ending=p["kind_of_ending"],
                    open_ticks_between_start_and_end=int(b - a - 1))
        for m, lf, tf in THIRD_FIELDS:
            line[f"length_{m}"], line[f"third_by_{m}"] = p[lf], p[tf]
        line["entry_pieces_on_its_side_at_or_before_the_start"] = named(entry, PARTS[:2], mine)
        line["entry_pieces_against_it_at_or_before_the_start"] = named(entry, PARTS[:2], other)
        for label, group in (("hold", hold), ("exit", exit_)):
            for part in PARTS[2:5] + ((PARTS[5],) if label == "exit" else ()):
                for which, word in ((mine, "on_its_side"), (other, "against_it")):
                    line[f"{label}_pieces_{word}_{part.replace(', ', '_').replace(' ', '_')}"] = named(group, [part], which)
        # the first exit piece on its side after the start tick: the latest distance to the end tick among the pieces' first speaking ticks
        best = ""
        for nm in exit_:
            c = cum[nm][mine]
            if b > a and c[b + 1] - c[a + 1] > 0:
                i = int(np.searchsorted(c, c[a + 1], "right")) - 1      # the first tick after the start tick where the count rises
                d = int(b - i)
                best = d if best == "" else max(best, d)
        line["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] = best
        yn = lambda x: "yes" if x else "no"
        e_ = line["entry_pieces_on_its_side_at_or_before_the_start"]
        h_ = any(line[f"hold_pieces_on_its_side_open_{p_}_part"] for p_ in ("first", "middle", "last"))
        x_last = line["exit_pieces_on_its_side_open_last_part"] or line["exit_pieces_on_its_side_end_tick"]
        x_any = x_last or line["exit_pieces_on_its_side_open_first_part"] or line["exit_pieces_on_its_side_open_middle_part"]
        line["entry_on_its_side_at_or_before_the_start"], line["hold_on_its_side_while_open"] = yn(e_), yn(h_)
        line["exit_on_its_side_in_the_last_part_or_at_the_end_tick"], line["exit_on_its_side_in_any_part_or_at_the_end_tick"] = yn(x_last), yn(x_any)
        line["all_three_on_its_side_headline"] = yn(e_ and h_ and x_last)
        out.append(line)
    return out


def _write(path, fields, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def run(day_folder, out, rules_say=None, platform=PLATFORM):
    day_folder, out = Path(day_folder).resolve(), Path(out).resolve()
    checks.need(out != day_folder and day_folder not in out.parents, f"--out {out} is inside {day_folder}: nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    day = day_folder.name
    kinds, map_rows, lines, receipt = read(day_folder, rules_say, platform)
    made = {"research-pieces-of-the-32.csv": _write(out / "research-pieces-of-the-32.csv", PIECE_FIELDS, kinds),
            f"research-pieces-map-{day}.csv": _write(out / f"research-pieces-map-{day}.csv", MAP_FIELDS, map_rows),
            f"research-pieces-trades-{day}.csv": _write(out / f"research-pieces-trades-{day}.csv", list(lines[0]), lines)}
    (out / f"research-pieces-RECEIPT-{day}.json").write_text(json.dumps(receipt, indent=1))
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--day-folder", required=True)
    ap.add_argument("--rules-say")
    ap.add_argument("--platform", default=str(PLATFORM))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    for name, n in run(a.day_folder, a.out, a.rules_say, Path(a.platform)).items():
        print(name, n, "lines")


if __name__ == "__main__":
    main()
