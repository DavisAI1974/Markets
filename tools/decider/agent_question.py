"""THE QUESTION PUT TO AN AGENT WHERE A LINE BEGINS (the plan of the question, sections 2 and 3 as sections 7 and 8 correct them).

`Questions` is handed what the stack trader is handed and nothing else: each tick of the real-time feed with its facts (calls,
closes, lines) and the run's file of stacks. It opens no file. At each tick at which one line or more is handed it gives ONE
CONTENT (plain names and values) made from what was handed up to and at that tick; `write` writes it in one of two ways
(`named`; `tables`), `read` turns either writing back into the content, `fixed_part` makes the part that is the same in every
question of a run, and `read_answer` says, for each line asked, whether the answer's entry can be read. AN ANSWER IS NEVER
MENDED. Nothing is laid here, no result is held, nothing is costed; no `why` of the file of stacks is ever written.

The state is the question's own, for EVERY key (not only those the run's stacks use), made by the statements of
`stack_trader.Trader._call`. A `Trader` is held beside it, fed the calls only, for `Trader.read` of the base stacks: it makes
no trade.
"""
from __future__ import annotations

import hashlib
import json
import re

from root.fitting_walk import (A_TRADE, FC, FLIP_AGAINST, HIS, KIND_WORDS, LEAVING, NONE_YET, NOT_HERE, OURS, PRINT_ACROSS,
                               READINGS, SF, SL, STR, TEN, TURNING, layer_words, layers_words, part_words, spec, why_not_said,
                               words_of)
from root_real_time.door import MEMBERS
from root_real_time.forms import COUNT_COLUMNS
from tools.decider import real_time_feed as rtf
from tools.decider import stack_trader as st

FORMS, STANDINGS, TENTHS, LINES = tuple(SF.FORMS), tuple(SF.STANDINGS), tuple(SF.TENTHS), tuple(SF.LINES)
WAYS = (1, -1)
LAYOUTS = ("named", "tables")
PARTS = ("tick", "lines", "calls", "state", "stacks", "closes")
NOT_HANDED = "not handed"
NEVER_BEGUN = "the line was never seen to begin"
SIGN, KEPT, EMPTY_CELL = "sign_after_the_last_call", "last_side_kept_through_zero", "last_cell_was_empty"
OF_THE_LINE = ("kind", "side", "origin_position_on_tape", "origin_own_quote_steps", "origin_other_quote_steps")
STATE_PIECES = ("count", "last_flip_to", "last_flip_at_or_above", "came_over_at_own_call", SIGN, KEPT, EMPTY_CELL)

FAMILIES = tuple(m[:-len("every_flip")] for m in MEMBERS
                 if m.endswith("every_flip") and all(m[:-len("every_flip")] + f in MEMBERS for f in FORMS))
if len(FAMILIES) != 5:
    raise RuntimeError(f"the members that run over the {len(FORMS)} forms are {len(FAMILIES)} families, not five: {FAMILIES}")
_IN_A_FAMILY = {f"m__{p}{f}" for p in FAMILIES for f in FORMS}
LINE_OTHER = tuple(c for c in rtf.LINE_COLUMNS if c not in _IN_A_FAMILY)
CALL_STANDINGS = tuple(f"standing__{s}" for s in STANDINGS)
CALL_FIELDS = tuple(c for c in rtf.CALL_COLUMNS if c not in CALL_STANDINGS and c not in COUNT_COLUMNS)
TEMPLATE_LAYERS = (("dipole",), ("push", "<line>", "<standing>", "<tenth>"), ("brought", "<line>", "<what began it>"),
                   ("member", "<name>", "<value>"),
                   ("last flip at or above", "<line>", "<standing>", "<tenth>", "<with or against or none yet>"), ("came over",))


def dumps(v) -> str:
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def plain(v):
    """A handed value as a plain one: an empty cell (None or NaN) is null."""
    if hasattr(v, "item"):
        v = v.item()
    return None if isinstance(v, float) and v != v else v


def _row(row: dict, columns) -> dict:
    return {c: plain(row[c]) for c in columns}


# ====================================================================================================================
# the question at a tick
# ====================================================================================================================
class Questions:
    def __init__(self, stacks: list, trade_day: str):
        """`stacks` is `stack_trader.load_stacks`'s [(why, stack)]; the `why` is never read here."""
        self.trade_day = trade_day
        self.stacks = [s for _, s in stacks]
        self.trader = st.Trader(stacks)
        self.sign, self.kept, self.empty = {}, {}, {}      # {line: {form: ...}} after the last call of the line
        self.flip_to = {}                                  # {(line, way): the last flip call to that way}
        self.above = {}                                    # {(line, standing, tenth): the way of the last flip at or above}
        self.came_side = {}                                # {(line, form, reading): the count's side after the last call}
        self.came = {}                                     # {call_line: (line, {reading: [came over, in the forms' order]})}
        self.own_call, self.last_call, self.last_flip = {}, {}, {}
        self.begun = {}                                    # {(table, key): what a later close is handed with}
        self.pending = []                                  # closes handed since the question before

    def call(self, call: dict):
        self.trader._call(call)
        line, way = call["line"], int(call["way"])
        sign, kept = self.sign.setdefault(line, {}), self.kept.setdefault(line, {})
        empty = self.empty.setdefault(line, {})
        for column, value in call.items():
            if not column.startswith(st.COUNT_PREFIX):
                continue
            form = column[len(st.COUNT_PREFIX):]
            v = None if value is None or value != value else value
            sign[form] = 0 if v is None else (v > 0) - (v < 0)
            empty[form] = v is None
            if sign[form]:
                kept[form] = sign[form]
        if call["is_a_flip"]:
            self.flip_to[(line, way)] = call
            self.last_flip[(line, way)] = call
            for standing in STANDINGS:
                for tenth in TENTHS:
                    if st.Trader.at_or_above(call, standing, tenth):
                        self.above[(line, standing, tenth)] = way
        over = {r: [] for r in READINGS}
        for form in FORMS:
            for reading in READINGS:
                side = sign[form] if reading == OURS else kept.get(form, 0)
                before = way * self.came_side.get((line, form, reading), 0) > 0
                over[reading].append(way * side > 0 and not before)
                self.came_side[(line, form, reading)] = side
        self.came[call["call_line"]] = (line, over)
        self.own_call[call["call_line"]] = call
        self.last_call[(line, way)] = call

    def tick(self, tick, out: dict):
        """The content of the question of this tick (None where no line is handed)."""
        lines = []
        for layer, row in rtf.laid(out):
            if layer == "stack-calls":
                st.Trader.aligned("stack-calls", "tick_position_on_tape", row, tick.position)
                self.call(_row(row, rtf.CALL_COLUMNS))
            elif layer == "stack-closes":
                st.Trader.aligned("stack-closes", "close_position_on_tape", row, tick.position)
                self.pending.append(_row(row, rtf.CLOSE_COLUMNS))
            elif layer == "stack-lines":
                lines.append(_row(row, rtf.LINE_COLUMNS))
            else:
                raise ValueError(f"the feed handed a layer the question does not read: {layer}")
        if not lines:
            return None
        lines.sort(key=lambda r: (r["table"], r["key"]))
        for line in lines:
            if line["origin_position_on_tape"] != tick.position:
                raise ValueError(f"a line of origin {line['origin_position_on_tape']} was handed at the tick of place {tick.position}")
            self.begun[(line["table"], line["key"])] = {c: line[c] for c in OF_THE_LINE}
        closes, self.pending = self.pending, []
        return dict(tick=dict(trade_day=self.trade_day, position_on_tape=tick.position, received_time_ns=tick.received_ns),
                    lines=lines, calls=self._calls(out, lines), state=self._state(lines), stacks=self._stacks(tick, lines),
                    closes=[dict(c, of_the_line=self.begun.get((c["table"], c["key"]), NEVER_BEGUN)) for c in closes])

    def _calls(self, out: dict, lines: list) -> dict:
        last = lambda held: {line: {str(w): held.get((line, w), NONE_YET) for w in WAYS} for line in LINES}
        return dict(at_this_tick=[_row(c, rtf.CALL_COLUMNS) for c in out["stack-calls"]],
                    own_calls=[dict(line=[1, x["key"]], call=self.own_call.get(x["key"], NOT_HANDED)) for x in lines if x["table"] == 1],
                    last_call=last(self.last_call), last_flip=last(self.last_flip))

    def _state(self, lines: list) -> dict:
        count = {}
        for line in LINES:
            count[line] = NONE_YET if line not in self.sign else {
                SIGN: {f: self.sign[line][f] for f in FORMS}, KEPT: {f: self.kept[line].get(f, 0) for f in FORMS},
                EMPTY_CELL: {f: self.empty[line][f] for f in FORMS}}
        flips = {}
        for line in LINES:
            flips[line] = {}
            for way in WAYS:
                call = self.flip_to.get((line, way))
                flips[line][str(way)] = NONE_YET if call is None else dict(
                    {s: call[st.STANDING_PREFIX + s] for s in STANDINGS}, began_by=call["began_by"])
        above = {line: {s: {str(t): self.above.get((line, s, t), NONE_YET) for t in TENTHS} for s in STANDINGS} for line in LINES}
        came = []
        for x in lines:
            if x["table"] != 1:
                continue
            got = self.came.get(x["key"])
            if got is None:
                came.append(dict(line=[1, x["key"]], call=NOT_HANDED))
            else:
                came.append(dict({"line": [1, x["key"]], "on_the_calls_of": got[0]},
                                 **{r: dict(zip(FORMS, got[1][r])) for r in READINGS}))
        return dict(count=count, last_flip_to=flips, last_flip_at_or_above=above, came_over_at_own_call=came)

    def _stacks(self, tick, lines: list) -> list:
        row, p = tick.row, tick.position
        bid, ask = self.trader.steps(row["best_bid"], "best bid", p), self.trader.steps(row["best_ask"], "best ask", p)
        out = []
        for line in lines:
            sd = int(line["side"])
            own, other = (bid, ask) if sd == 1 else (None if ask is None else -ask, None if bid is None else -bid)
            options = []
            for n, s in enumerate(self.stacks):
                if line["kind"] not in s["starts"]:
                    continue
                ten = [x for x in s["out"] if x in TEN]
                passes, readings = self.trader.read(s, line)
                options.append(dict(
                    stack=n, passes=passes, apart=bool(line["apart" if ten else "apart_free"]),
                    quote_missing_at_the_origin=own is None or other is None,
                    closed_at_the_origin=any(line[f"at_the_origin__{x}"] is not None for x in ten),
                    readings=[dict({"reading": plain(r["reading"]), "passes": r["passes"]},
                                   **({"kind": r["kind"]} if "kind" in r else {})) for r in readings]))
            out.append(dict(line=[line["table"], line["key"]], stacks=options))
        return out


# ====================================================================================================================
# the two ways of writing one content
# ====================================================================================================================
def _pack_call(c):
    return c if isinstance(c, str) else [[c[x] for x in CALL_FIELDS], [c[x] for x in CALL_STANDINGS], [c[x] for x in COUNT_COLUMNS]]


def _unpack_call(c):
    if isinstance(c, str):
        return c
    got = dict(zip(CALL_FIELDS, c[0]))
    got.update(zip(CALL_STANDINGS, c[1]))
    got.update(zip(COUNT_COLUMNS, c[2]))
    return {x: got[x] for x in rtf.CALL_COLUMNS}


def _bits(v) -> list:
    return [1 if x else 0 for x in v]


def _pack(content: dict) -> dict:
    t, c, state = content["tick"], content["calls"], content["state"]
    def family(x, p):
        values = [x[f"m__{p}{f}"] for f in FORMS]
        return NOT_HERE if all(v == NOT_HERE for v in values) else values

    lines = [[[x[n] for n in LINE_OTHER], [family(x, p) for p in FAMILIES]] for x in content["lines"]]
    seen = {}                                             # a call row's writing: the word that names where it first stands

    def row(x, name):
        if isinstance(x, str):
            return x
        packed = _pack_call(x)
        text = dumps(packed)
        if text in seen:
            return seen[text]
        seen[text] = "=" + name
        return packed

    calls = dict(
        at_this_tick=[row(x, f"at_this_tick {i}") for i, x in enumerate(c["at_this_tick"])],
        own_calls=[[x["line"], row(x["call"], f"own_calls {i}")] for i, x in enumerate(c["own_calls"])],
        last_call=[[row(c["last_call"][line][str(w)], f"last_call {line} {w}") for w in WAYS] for line in LINES],
        last_flip=[[row(c["last_flip"][line][str(w)], f"last_flip {line} {w}") for w in WAYS] for line in LINES])
    count = [NONE_YET if state["count"][line] == NONE_YET else
             [[state["count"][line][SIGN][f] for f in FORMS], [state["count"][line][KEPT][f] for f in FORMS],
              _bits(state["count"][line][EMPTY_CELL][f] for f in FORMS)] for line in LINES]
    flips = [[state["last_flip_to"][line][str(w)] if state["last_flip_to"][line][str(w)] == NONE_YET else
              [state["last_flip_to"][line][str(w)][s] for s in (*STANDINGS, "began_by")] for w in WAYS] for line in LINES]
    above = [[[state["last_flip_at_or_above"][line][s][str(t_)] for t_ in TENTHS] for s in STANDINGS] for line in LINES]
    came = [[x["line"], x["call"]] if "call" in x else
            [x["line"], x["on_the_calls_of"], *(_bits(x[r][f] for f in FORMS) for r in READINGS)]
            for x in state["came_over_at_own_call"]]
    stacks = [[x["line"], [[o["stack"], *_bits((o["passes"], o["apart"], o["quote_missing_at_the_origin"], o["closed_at_the_origin"])),
                            [[r["reading"], 1 if r["passes"] else 0, *([r["kind"]] if "kind" in r else [])] for r in o["readings"]]]
                           for o in x["stacks"]]] for x in content["stacks"]]
    closes = [[*(x[n] for n in rtf.CLOSE_COLUMNS),
               x["of_the_line"] if isinstance(x["of_the_line"], str) else [x["of_the_line"][n] for n in OF_THE_LINE]]
              for x in content["closes"]]
    return dict(tick=[t["trade_day"], t["position_on_tape"], t["received_time_ns"]], lines=lines, calls=calls,
                state=dict(count=count, last_flip_to=flips, last_flip_at_or_above=above, came_over_at_own_call=came),
                stacks=stacks, closes=closes)


def _unpack(w: dict) -> dict:
    lines = []
    for other, families in w["lines"]:
        got = dict(zip(LINE_OTHER, other))
        for p, values in zip(FAMILIES, families):
            values = [values] * len(FORMS) if isinstance(values, str) else values
            got.update((f"m__{p}{f}", v) for f, v in zip(FORMS, values))
        lines.append({c: got[c] for c in rtf.LINE_COLUMNS})
    c, s = w["calls"], w["state"]
    rows = {}

    def row(x, name):
        if isinstance(x, str):
            return dict(rows[x[1:]]) if x.startswith("=") else x
        rows[name] = _unpack_call(x)
        return rows[name]

    at_this_tick = [row(x, f"at_this_tick {i}") for i, x in enumerate(c["at_this_tick"])]
    own_calls = [dict(line=k, call=row(x, f"own_calls {i}")) for i, (k, x) in enumerate(c["own_calls"])]
    held = lambda v, part: {line: {str(way): row(x, f"{part} {line} {way}") for way, x in zip(WAYS, v[i])}
                            for i, line in enumerate(LINES)}
    last_call = held(c["last_call"], "last_call")
    calls = dict(at_this_tick=at_this_tick, own_calls=own_calls, last_call=last_call,
                 last_flip=held(c["last_flip"], "last_flip"))
    count = {line: v if v == NONE_YET else {SIGN: dict(zip(FORMS, v[0])), KEPT: dict(zip(FORMS, v[1])),
                                            EMPTY_CELL: {f: bool(b) for f, b in zip(FORMS, v[2])}}
             for line, v in zip(LINES, s["count"])}
    flips = {line: {str(way): x if x == NONE_YET else dict(zip((*STANDINGS, "began_by"), x)) for way, x in zip(WAYS, v)}
             for line, v in zip(LINES, s["last_flip_to"])}
    above = {line: {st_: {str(t): x for t, x in zip(TENTHS, v[j])} for j, st_ in enumerate(STANDINGS)}
             for line, v in zip(LINES, s["last_flip_at_or_above"])}
    came = [dict(line=x[0], call=x[1]) if len(x) == 2 else
            dict({"line": x[0], "on_the_calls_of": x[1]}, **{r: {f: bool(b) for f, b in zip(FORMS, x[2 + i])} for i, r in enumerate(READINGS)})
            for x in s["came_over_at_own_call"]]
    stacks = [dict(line=k, stacks=[dict(stack=o[0], passes=bool(o[1]), apart=bool(o[2]), quote_missing_at_the_origin=bool(o[3]),
                                        closed_at_the_origin=bool(o[4]),
                                        readings=[dict({"reading": r[0], "passes": bool(r[1])}, **({"kind": r[2]} if len(r) > 2 else {}))
                                                  for r in o[5]]) for o in options]) for k, options in w["stacks"]]
    closes = [dict({n: x[i] for i, n in enumerate(rtf.CLOSE_COLUMNS)},
                   of_the_line=x[-1] if isinstance(x[-1], str) else dict(zip(OF_THE_LINE, x[-1]))) for x in w["closes"]]
    return dict(tick=dict(zip(("trade_day", "position_on_tape", "received_time_ns"), w["tick"])), lines=lines, calls=calls,
                state=dict(count=count, last_flip_to=flips, last_flip_at_or_above=above, came_over_at_own_call=came),
                stacks=stacks, closes=closes)


def write(content: dict, layout: str) -> tuple:
    """(the question's text, {part: its text}); a pure function of the content and the way."""
    if layout not in LAYOUTS:
        raise ValueError(f"no such way of writing a question: {layout}")
    held = content if layout == "named" else _pack(content)
    parts = {name: dumps(held[name]) for name in PARTS}
    return "{" + ",".join(f'"{name}":{text}' for name, text in parts.items()) + "}", parts


def read(text: str, layout: str) -> dict:
    """A writing back into its content."""
    if layout not in LAYOUTS:
        raise ValueError(f"no such way of writing a question: {layout}")
    held = json.loads(text)
    return held if layout == "named" else _unpack(held)


# ====================================================================================================================
# what each family is, in the stored programs' own words
# ====================================================================================================================
# Where a stored program holds the words in a table or a function, its output is used. Where they stand only in a comment, a
# docstring or inside a function, they are written here WORD FOR WORD with the file and the lines beside them. Left out of a
# sentence, and only this: an entry's id or a page note; a clause on something known only afterwards or on a member that is not
# handed; a sentence that says how a way out, a form, a member or a stack did.
NO_WORDS = "no words stand for it in the stored programs"
_CALL = {n: w for n, w, _ in SF.CALL_OWN}
_START = {n: w for n, w, _ in SF.START_COLUMNS}
_JOIN = {n: w for n, w, _ in STR.OWN}
_LOWS = {n: w for n, w, _ in SL.COLUMNS}
_THE_FORM = "<the form>"


def _no_entry(text: str) -> str:
    return re.sub(r" \(entry [A-Z]+-\d+\)", "", text)


# root/swing_trades.py lines 13-14
TURNED_OVER = ("Everything is said for a BUY AT A LOW; a SELL AT A HIGH is the same trade turned over (for it low, below, above, "
               "higher, bid, buyers mean high, above, below, lower, ask, sellers; the two lines' signs are turned with it).")
# root/swing_trades.py lines 18-20
TWO_LINES = ("THE TWO LINES AT A TICK are the columns `exhaustion_20s` and `dipole_60s` of the daily files' `calc-research_columns`"
             ": WITH a buy above zero, AGAINST it below zero, neither at zero or empty.")
# root/swing_trades.py lines 23-26 (line 22's note of the lows table and line 24's clause on the lows the line stands for are left out)
ONE_LINE = ("ONE LINE is one kind of start, one start print, one side and one bail level's price. ITS ORIGIN is the last row of the "
            "start print's own exchange event. Where a print of that event, after the start print, is below the bail level, the "
            "line is kept and says so: no way out is read on it.")
# root/swing_trades.py lines 45-47
THE_GUARD = ("THE GUARD begins at the bail level. The trade keeps its highest print (from the start print on) and, since that "
             "highest print, its lowest print below it (the dip). At a print above the highest print: where there was a dip and its "
             "lowest print is above the guard, that lowest print becomes the guard; then the print becomes the highest print and "
             "the dip is empty.")
# root/fitting_walk.py lines 27-29 (the clause on the stored columns and the check is left out)
TWO_READINGS = ("THE COUNT'S SIDE HAS TWO READINGS, both laid: OURS (the count stands above zero; it turns at the first call after "
                "which it is no longer above zero) and THE ARCHITECT'S (the count's last side, kept through zero; it turns only "
                "when the count stands on the other side).")
# root/fitting_walk.py line 327
NOT_WITH_WORDS = "where the count turning is a part, a line whose count is not with the trade cannot be read."
# root/swing_fitting.py lines 19-22 (the notes of steps 2 and 3 are left out)
CALLS_AND_FLIPS = ("THE CALLS: every hump of the stored 20-second line and of the stored 60-second line, at its first read. A call "
                   "before which the line stood on the other side since it was last on this side is A FLIP.")
# root/swing_fitting.py lines 118-121
HOLD_WORDS = dict(H1="H1 (a print above every print of the trade before it, at whose tick both lines are against the trade)",
                  H2="H2 (a print below the trade's highest print, that highest above the bail level, the 20-second line with the "
                     "trade, price back half or less: highest less print at most print less bail level; EVERY such print, one at "
                     "the price of the print before too)")
# root/look_ahead.py lines 13-27 (the note of his allowing the 300-second span is left out)
THE_LOOK_AHEAD = (
    "THE READINGS, each its own, each +1 (leans up), -1 (leans down) or 0 (no reading: equal, zero or empty): THE BOOK, read at the "
    "settled quote only (the last row of an exchange event: the book after the whole event): size_at_the_best_quote: the size at "
    "the best bid against the size at the best ask. size_of_the_best_K_levels, K = 2, 3, 5, 10: the size of the K best price levels "
    "of the bids against the asks (all of a side's levels where it has fewer); no weighting, no mid price. size_of_the_whole_book: "
    "every level of each side. The levels are walked from the stored rows themselves (what each tick did to the line it touched) "
    "and checked on EVERY row against the row's own stored totals, level count, best price and best size. THE LINES, read at every "
    "read of the line (a trade received, or the moment trades leave its span): line_20s_side, line_60s_side: the stored exhaustion "
    "(20 seconds) and dipole (60 seconds) lines: above or below zero. flow_300s_side: THE FLOW OVER 300 SECONDS, under its own "
    "name: the same figure made by the same two functions (`crypto_ng.tick.reads`, `crypto_ng.tick.line`) with a span of 300 "
    "seconds (it is not the dipole and not the exhaustion). ..._turn: which way the line last moved (it rose: up; it fell: down), "
    "of any size: NO TURN AMOUNT IS SET (the stored program's turn amount was tuned on crypto and is not used).")
# root/fitting_walk.py lines 122-124 (the clause on the page is left out)
APART_SAID = ("apart: no start under a way out that holds one of the ten; apart_free: no start under a way out that holds none of them.")
# a layer on a count, with placeholders (the fixed part's own words)
COUNT_LAYER_FORM = "the count is with the trade (line, `form`, read as: reading)"
FLIP_AGAINST_FORM = (FLIP_AGAINST, "<line>", "<standing>", "<tenth>")
# root/fitting_walk.py lines 585-587 (the sentence on members with only a third or a tenth is left out)
THE_MEMBERS_SAID = ("EVERY MEMBER OF THE TWO TABLES KNOWN AT THE ORIGIN, LAID BY ITS WORDS OR ITS SIGN: its group on every line (a "
                    f"line of the table that does not hold the member: '{NOT_HERE}').")
FOUR_WORDS = ("none yet", "against the trade", "with the trade and still standing", "with the trade and gone")  # fitting_counts.py 178-181
FIRST_SECOND = ("in the first second after 18:00", "after it")                                                # fitting_counts.py 222
AT_QUOTE = ("no life at the quote", "life at the quote")                                                      # fitting_counts.py 210
CAME_FROM = ("the other side", "zero or empty", "the first read")                              # swing_fitting.py 221

# EVERY WORD A DIPOLE, A MEMBER OR A "none yet" VALUE CAN BE, from the stored programs' own tables where they hold them
WORDS = tuple(dict.fromkeys((
    *FC.SIGN_WORDS, FC.EMPTY, NOT_HERE, NONE_YET, *STR.STANDS.values(), *SF.WITH.values(), *SF.TO.values(), *SF.LOW_IS,
    *SF.HOLD_STATES, *SF.EXTREME, SF.BACK_OF[0], SF.BACK_OF[1], FC.BACK_OF_NOT_CLOSED, SF.BACK_OF[4], *SL.LEVEL_WORDS, SL.NO_LOW,
    SL.NO_LOW_OPENING, *STR.KINDS.values(), A_TRADE, LEAVING, *FOUR_WORDS, *FIRST_SECOND, *AT_QUOTE, "true", "false", *CAME_FROM)))


def _member_words() -> dict:
    """{member outside the five families: its words}, every one from a stored table or written word for word."""
    got = {}
    for m in MEMBERS:
        if m in _IN_A_FAMILY_NAMES:
            continue
        if m.startswith(("origin_size_", "origin_line_", "origin_flow_")):
            reading = m[len("origin_"):]                     # said once for every reading, the name in its place
            got[m] = _no_entry(_START[m].replace(f"`{reading}`", "`<reading>`"))    # swing_fitting.py 157-159
        elif m in _CALL:
            other = _JOIN.get(m, _START.get(m))             # both tables' words where they differ
            got[m] = _CALL[m] if other in (None, _CALL[m]) else f"table 0: {other}; table 1: {_CALL[m]}"
        elif m in _JOIN:
            got[m] = _JOIN[m]
        elif m in _START:
            got[m] = _START[m]
    for line in LINES:                                       # fitting_counts.py 182
        got[f"{line}_last_call_in_four_words"] = f"the last call of <line> at the origin, in four words: " + "; ".join(repr(w) for w in FOUR_WORDS)
    got["life_at_the_quote"] = ("whether the own-side quote stood at or above the bail level at the origin (the quote bail's own word): "
                                + "; ".join(repr(w) for w in AT_QUOTE))                                    # fitting_counts.py 212
    got["the_first_second_after_the_open"] = ("the lines whose origin lies in the first second after 18:00 are laid apart: "
                                              + "; ".join(repr(w) for w in FIRST_SECOND))                   # fitting_counts.py 222
    for tail in ("own_quote_steps_from_bail_2", "other_quote_steps_from_bail_2"):
        got[f"back_of_{tail}"] = (f"on a line of kind 'back': `back_in_{tail}` of the start at the low it is the way back in of: "
                                  + _START[f"back_in_{tail}"])                                              # fitting_counts.py 229
    got["back_of_is_at_the_origin"] = ("`back_of_is` in words known at the back start's origin: 'it had not closed' and 'it never "
                                       "closed' are one word, " + repr(FC.BACK_OF_NOT_CLOSED) + ". The words: "   # fitting_counts.py 232-233
                                       + "; ".join(repr(w) for w in (SF.BACK_OF[0], SF.BACK_OF[1], FC.BACK_OF_NOT_CLOSED, SF.BACK_OF[4])))
    got["contract_figure_with_less_against"] = "the contract figure at the call, the call's way counted up"    # fitting_counts.py 269
    got["low_level_at_the_event_end"] += ". " + _LOWS["level_at_the_event_end"].replace(" (`print_stood`)", "")
    for m in MEMBERS:
        if m not in _IN_A_FAMILY_NAMES and m not in got:
            got[m] = NO_WORDS
    handed = {*MEMBERS, *rtf.LINE_COLUMNS, *rtf.CALL_COLUMNS}
    for m, text in got.items():                               # what the stored words name and the question does not hand
        named = [f"`{n}`" for n in re.findall(r"`([^`<>]+)`", text) if n not in handed]
        named += [n for n in ("root.look_ahead",) if n in text]
        said = [f"({n if n.startswith('`') else f'`{n}`'} is not handed)" for n in named]
        said += ["(that file is not handed)"] if "that file" in text else []
        if said:
            got[m] = text + " " + " ".join(said)
    return got


_IN_A_FAMILY_NAMES = frozenset(f"{p}{f}" for p in FAMILIES for f in FORMS)


def meanings() -> list:
    """The paragraphs of the fixed part that say what each family is: a function of the stored programs alone."""
    last_call = _START["line20_last_call_line"]              # swing_fitting.py 308-309, the tie rule with it
    kinds = []
    for prefix, start, under in SL.SETS:
        kinds.append(f"{STR.KINDS[prefix]}: {SL.START_WORDS[start]} | {under}")
    standings = []
    for s in STANDINGS:
        column = dict(SF.FIGURES).get(s)
        said = [_CALL[column]] if column else []
        standings.append(f"the standing `{s}`: " + ". ".join(said + [_CALL[SF.STANDING_COLUMN[s]]]))
    forms = "; ".join(f"{f}: {SF._count_form_said(f)}" for f in FORMS)
    the_form = lambda text: text.replace(SF._count_form_said(SF.EVERY), _THE_FORM)
    families = [
        "origin_line20_flips_with_less_against_<form>: " + the_form(_START[f"origin_line20_flips_with_less_against_{SF.EVERY}"]),
        "origin_line60_flips_with_less_against_<form>: " + the_form(_START[f"origin_line60_flips_with_less_against_{SF.EVERY}"]),
        "flips_buying_less_selling_<form>: " + the_form(_CALL[f"flips_buying_less_selling_{SF.EVERY}"]),
        # fitting_counts.py 256
        "count_with_less_against_<form>: the count of flips of the call's own line at the call, form `<form>`, the call's way counted up",
        # fitting_counts.py 265-266 (the clause on the column that is not handed is left out)
        "count_at_the_origin_with_less_against_<form>: the count of flips of the call's own line AT THE CALL'S ORIGIN, form `<form>`, "
        "the call's way counted up (the count turning is read from this one)"]
    grouped = {}
    for name, text in _member_words().items():
        grouped.setdefault(text, []).append("m__" + name)
    entries = list(grouped.items())                           # m__origin_line60 directly after m__origin_line20
    later = entries.pop(next(i for i, (_, names) in enumerate(entries) if "m__origin_line60" in names))
    entries.insert(1 + next(i for i, (_, names) in enumerate(entries) if "m__origin_line20" in names), later)
    members = [", ".join(names) + ": " + text for text, names in entries]
    return [
        "THE TEN WAYS OUT, each by its name: " + "; ".join(f"{name}: {_no_entry(words)}" for name, words in STR.WAYS_OUT) + ".",
        THE_GUARD,
        TURNED_OVER,
        _JOIN["bail_level_price"] + ". For a call: " + _CALL["low_price"] + ".",
        "THE OTHER PARTS OF A WAY OUT: " + "; ".join((part_words(TURNING), part_words((FLIP_AGAINST, "<line>", "<standing>", "<tenth>")),
                                                     part_words(PRINT_ACROSS))) + ".",
        TWO_READINGS + " " + f"'{OURS}' is OURS, '{HIS}' is THE ARCHITECT'S. THE COUNT'S SIGN: 1: more flips to buying; -1: to "
        "selling; 0: zero or empty.",
        "THE KINDS OF LINE, each in the stored programs' words: " + "; ".join(kinds) + ". " + ONE_LINE + " " + CALLS_AND_FLIPS
        + " " + _CALL["line"] + ". " + _CALL["is_a_flip"] + ".",
        TWO_LINES,
        "THE FIVE STANDINGS: " + " | ".join(standings),
        f"THE {len(FORMS)} FORMS OF THE COUNT: " + forms + ".",
        "THE FIVE FAMILIES OF MEMBERS: " + " | ".join(families),
        THE_MEMBERS_SAID + " A numeric member is handed as its sign: " + ", ".join(repr(w) for w in FC.SIGN_WORDS) + ".",
        "THE LAST CALL: " + last_call.split(": its `call_line`")[0].replace(SF.LINES["line20"], "<line>") + " ("
        + last_call.split("(empty: none; ")[1] + ".",
        "THE COLUMNS OF A CALL the members copy: " + "; ".join(f"{n}: {_CALL[n]}" for n in ("began_by", "came_from", "is_a_flip", "seen_at_its_tick")) + ".",
        THE_LOOK_AHEAD,
        "THE HOLD STATES: " + HOLD_WORDS["H1"] + "; " + HOLD_WORDS["H2"] + "; 'the ride exit's state': " + NO_WORDS
        + "; 'none of them': " + NO_WORDS + ".",
        "THE MEMBERS, by column name, several with the same words said once: " + " | ".join(members),
        "THE WORDS A VALUE CAN BE: " + ", ".join(f"'{w}'" for w in WORDS) + " (several kinds of start are written joined by '; ').",
    ]


# ====================================================================================================================
# the fixed part
# ====================================================================================================================
ANSWER_FORM = ('For EACH line of the question, one entry: {"line": [table, key], "action": "take" | "skip", "out": [...], '
               '"rests_on": [...], "why": "<one sentence>"}.')


def fixed_part(stacks: list, layout: str) -> str:
    """The part that is the same in every question of a run: a function of the file of stacks and the way of writing."""
    if layout not in LAYOUTS:
        raise ValueError(f"no such way of writing a question: {layout}")
    say = [
        "WHAT YOU ARE ASKED. A question is put to you at a tick at which one line or more begins (a line: a start of a trade to take "
        "or not; its side is the line's own). For each line, say take or skip, and, where you take it, which way out. Everything in "
        "the question was known at its tick; nothing later is in it and nothing later is known to you. A line you take is laid at its "
        "origin at the quote, in both readings (own; across), and closed by its way out. A take whose way out holds one of the ten "
        "is recorded with its reason and not laid where the line's `apart` is true; a take whose way out holds none of the ten is "
        "recorded and not laid where the line's `apart_free` is true; a take is likewise not laid where the line is closed at the "
        "origin for the way out you name, or a quote is missing at the origin. On a line that is `apart` none of the ten is read at "
        "the origin and no close of the ten comes; its row still carries its quotes, its dipole's word and its members. Gross: no "
        "fee, no fill, no slippage, no mid price.",
        "FRAMES. The stacks are the base, options never answers. Every piece apart too: a piece may be used alone or joined into a "
        "new stack. Gross. Nothing known later. \"no possible layer or strategy gets dropped. Everything should be available and the "
        "agents decide which to chose\". No fixed count of ticks, trades or seconds is a start, a hold or an exit.",
        "THE ANSWER. Answer with ONE JSON LIST and no other text. " + ANSWER_FORM,
        '`out` (only with take) is a LIST, a way out IN THE WALK\'S OWN FORM, the form a stack\'s way out has: one or more of the ten (by name), '
        f'["turning", line, form, reading] (the count turning, with the count it turns on; reading is "{OURS}" or "{HIS}"), '
        f'["{FLIP_AGAINST}", line, standing, tenth] (the next flip of the line at or above the tenth in the standing, against the trade), '
        f'or "{PRINT_ACROSS}". At most one of the ten. So an answer is a stack of one line. With skip there is no `out`. A flip '
        'against is a list inside `out`. The form, with placeholders: "out": ["<one of the ten>", ["turning", "<line>", "<form>", '
        '"<reading>"], ["flip against", "<line>", "<standing>", <tenth>]]. `turning` can be named only on a count that is with the '
        "trade at this line in the reading named (" + NOT_WITH_WORDS.rstrip(".") + "); a take that names another is not laid. "
        "`rests_on` names the pieces or base stacks you rested on, one at least, and holds NOTHING BUT THESE: a stack by its number "
        'as an integer (or "stack N" as a string, the same thing); a member by its column name, with or without the `m__` it '
        "carries; any other column of a line's row by its column name; a column of a call's row by its name; a line (line20, "
        "line60), a form or a standing by its name; a way out's part by its name OR by its words as this text gives them "
        f"(`turning` or \"{part_words(TURNING)}\"; `print across` or \"{part_words(PRINT_ACROSS)}\"; `{FLIP_AGAINST}` or "
        f"\"{part_words(FLIP_AGAINST_FORM)}\", and the words a stack's own way out stands in); a piece of the state by its name ("
        + ", ".join(STATE_PIECES) + "); a layer by its own words as they stand in this text for a stack, or by its form with "
        f"placeholders (\"{COUNT_LAYER_FORM}\" among them). A layer no stack holds is named by its pieces (the member, the form, "
        "the line). NOT names: a number-like key (a way, a tenth), a container word (stacks, lines, calls, state, closes), a word "
        "that stands only inside another word. `why` is one line. An answer that cannot be read is kept as it came and the line "
        "counts as not answered; it is never mended.",
        "THE QUESTION'S PARTS. tick: its place on the tape, its received time, the trade day. lines: each line that begins at the "
        "tick, every column of its row. calls: every call handed at this tick; for each line of table 1 its own call's row; the last "
        "call and the last flip of each of the two lines and each way (1 and -1). state: the count of each line in every form, the "
        "last flip to each way, the last flip at or above every standing and tenth, and for each line of table 1 whether the count came "
        "over at its own call. stacks: for each line, the base stacks that name its kind as a start, read on it. closes: the closes of "
        "earlier lines handed since the question before, each once.",
        "A VALUE. null is an empty cell and stands only where a null is written. \"none yet\": no flip of that line at or above that "
        "tenth has been handed (and, for a line with no call yet, that no call has been handed; in last_call, no call of that line "
        "to that way has been handed; in last_flip and last_flip_to, no flip of that line to that way). A member's empty is a word: 'empty', 'no reading', 'at zero or empty' or 'not on this "
        "table' (the line's table does not hold the member). \"not handed\": the line's own call was not handed.",
        "A LINE'S ROW. table 0: the starts' lines; table 1: the calls' lines. kind: the kind of line. side: 1 a buy, -1 a sell. "
        + APART_SAID + " "
        "dipole_at_the_origin: the 60-second dipole read beside the trade's side ('with the trade', 'against the trade' or 'at zero or empty'). origin_own_quote_steps and origin_other_quote_steps: in "
        "whole price steps, signed by the side (side 1: the best bid and the best ask; side -1: minus the best ask and minus the best "
        "bid). at_the_origin__<way>: a word where that one of the ten already stands closed at the origin; only bq and x3q can hold a "
        "word at the origin, and an empty cell of the other eight says nothing about a later close. m__<name>: the member <name> of "
        "the line, and a layer on it reads: `<name>` is '<value>'.",
        "THE KINDS OF LINE: " + "; ".join(KIND_WORDS) + ".",
        "THE TWO LINES: line20 is the exhaustion line (the last 20 seconds), line60 the dipole line (the last 60 seconds). THE "
        "STANDINGS (five): " + ", ".join(STANDINGS) + ". THE TENTHS: " + ", ".join(str(t) for t in TENTHS) + ".",
        "THE PIECES OF THE STATE, by name: " + ", ".join(STATE_PIECES) + ".",
        f"THE COUNT: flips buying less selling, in {len(FORMS)} forms, listed here: " + ", ".join(FORMS) + ". A count is read as: "
        + " or ".join(f"'{r}'" for r in READINGS) + f". A layer on a count reads: {COUNT_LAYER_FORM}. "
        "`turning` closes a trade at the first call of the count's line after the origin at which the count has turned.",
        "THE MEMBERS THAT RUN OVER EVERY FORM are five families, each <prefix><form>: " + ", ".join(FAMILIES) + ".",
        "THE LAYERS OF A STACK, in the walk's own words: " + "; ".join(layer_words(layer) for layer in TEMPLATE_LAYERS) + ".",
        *meanings(),
        "THE BASE STACKS. Each stands by its number and its own words (starts | layers, the count first | way out). All of them were "
        "fitted on trade days that include the one asked. `passes` is the stack's layers read on the line, not \"the stack traded "
        "it\". The readings of a stack on a line stand in the order of the layers in its words, the count first. `apart`, "
        "quote_missing_at_the_origin and closed_at_the_origin say what `passes` does not know.",
        "THE CLOSES are places at which a way out of an EARLIER line fired, never a result of your own trades; no result in price is "
        "given with them; each is told once. of_the_line is what the line's own row held (kind, side, origin place, the two origin "
        "quotes).",
        "\n".join(f"stack {n}: {words_of(s)}" for n, (_, s) in enumerate(stacks)),
    ]
    if layout == "tables":
        say += [
            "THIS QUESTION IS WRITTEN AS TABLES: a row of values in the order of the names listed here. 1 is yes, 0 is no.",
            "tick: [trade_day, position_on_tape, received_time_ns].",
            "lines: each [other, [family values]]. other, in order: " + ", ".join(LINE_OTHER) + ". The family values are five rows, "
            "one for each family named above, each in the order of the forms.",
            "A call row is [fields, standings, counts]. fields: " + ", ".join(CALL_FIELDS) + ". standings, in the order of the five "
            "standings (the call's standing columns " + ", ".join(CALL_STANDINGS) + "); counts, in the order of the forms.",
            "calls: at_this_tick [call rows]; own_calls [[line, call row or \"not handed\"]]; last_call and last_flip: for line20 then "
            "line60, [the row of way 1, the row of way -1].",
            "A family row of a line that is \"not on this table\" for every one of its names is written as that one word. A call row "
            "equal to a call row already written in the question is written as a short word that names it: \"=at_this_tick N\" or "
            "\"=own_calls N\" (the N-th, from 0), \"=last_call line way\", \"=last_flip line way\".",
            "state: count: for line20 then line60, [" + ", ".join((SIGN, KEPT, EMPTY_CELL)) + "], each in the order of the forms (or "
            "\"none yet\"). last_flip_to: for each line, [way 1, way -1], each the five standings and "
            "began_by. last_flip_at_or_above: for each line, for each standing, the tenths 1 to 9, each the way (1, -1) or \"none "
            "yet\". came_over_at_own_call: [line, the call's line, one row of the forms read as '" + OURS + "', one row read as '"
            + HIS + "'] (or [line, \"not handed\"]).",
            "stacks: [line, [[stack, passes, apart, quote_missing_at_the_origin, closed_at_the_origin, [[reading, passes, kind]]]]] "
            "(kind only where a layer has no reading).",
            "closes: [" + ", ".join(rtf.CLOSE_COLUMNS) + ", [" + ", ".join(OF_THE_LINE) + "] or \"" + NEVER_BEGUN + "\"].",
        ]
    return "\n\n".join(say) + "\n"


# ====================================================================================================================
# the answer's reader
# ====================================================================================================================
NAMED_BY_ITS_NAME = frozenset((*rtf.LINE_COLUMNS, *rtf.CALL_COLUMNS, *LINES, *FORMS, *STANDINGS, *TEN, TURNING, PRINT_ACROSS,
                               FLIP_AGAINST, *STATE_PIECES, *(c[3:] for c in rtf.LINE_COLUMNS if c.startswith("m__")),
                               part_words(TURNING), part_words(PRINT_ACROSS), part_words(FLIP_AGAINST_FORM), COUNT_LAYER_FORM))
NOT_WITH_SAID = "`turning` names a count that is not with the trade on this line, in the reading named: the walk cannot read it"
ENTRY_KEYS = ("line", "action", "out", "rests_on", "why")


def names_of(stacks: list) -> frozenset:
    """Every name `rests_on` may hold as a string, as the fixed part lists them."""
    names = set(NAMED_BY_ITS_NAME)
    names.update(f"stack {n}" for n in range(len(stacks)))
    for _, s in stacks:
        if s["count"]:
            names.add(layers_words(dict(count=s["count"], layers=[])))
        names.update(layer_words(layer) for layer in s["layers"])
        names.update(part_words(x) for x in s["out"] if isinstance(x, tuple) and x[0] == FLIP_AGAINST)
    names.update(layer_words(layer) for layer in TEMPLATE_LAYERS)
    return frozenset(names)


def _why_not_entry(entry: dict, kind: str, side: int, state: dict, names: frozenset, n_stacks: int):
    extra = [k for k in entry if k not in ENTRY_KEYS]
    if extra:
        return f"a key that is not of the form: {extra}"
    if entry.get("action") not in ("take", "skip"):
        return "`action` is neither take nor skip"
    rests = entry.get("rests_on")
    if not isinstance(rests, list) or not rests:
        return "`rests_on` holds no name"
    for x in rests:
        if not ((type(x) is int and 0 <= x < n_stacks) or (isinstance(x, str) and x in names)):
            return f"`rests_on` holds a name that does not stand in the question: {x!r}"
    why = entry.get("why")
    if not isinstance(why, str) or not why.strip() or "\n" in why:
        return "`why` is not one line"
    out = entry.get("out")
    if entry["action"] == "skip":
        return None if not out else "`out` with skip"
    if not isinstance(out, list) or not out:
        return "take with no `out`"
    parts, count = [], None
    for part in out:
        if isinstance(part, str) and part in (*TEN, TURNING, PRINT_ACROSS):
            parts.append(part)
        elif isinstance(part, list) and len(part) == 4 and part[0] == TURNING:
            if count is not None:
                return "two counts turning"
            parts.append(TURNING)
            count = tuple(part[1:])
        elif isinstance(part, list) and len(part) == 4 and part[0] == FLIP_AGAINST:
            parts.append(tuple(part))
        else:
            return f"a part of `out` that is no name of the question: {part!r}"
    try:
        said = why_not_said(spec((kind,), count=count, out=parts))
    except TypeError:
        return "a part of `out` cannot be read"
    if said is not None:
        return f"the walk refuses the way out: {said}"
    if count is not None:
        line, form, reading = count
        held = state["count"][line]
        value = 0 if held == NONE_YET else held[SIGN if reading == OURS else KEPT][form]
        if value * side <= 0:
            return NOT_WITH_SAID
    return None


def read_answer(content: dict, text: str, stacks: list) -> dict:
    """For each line asked, whether its entry can be read and why not. `stacks` is `stack_trader.load_stacks`'s. Nothing of the
    answer is changed."""
    asked = [(x["table"], x["key"]) for x in content["lines"]]
    kind = {(x["table"], x["key"]): x["kind"] for x in content["lines"]}
    side = {(x["table"], x["key"]): int(x["side"]) for x in content["lines"]}
    n_stacks = len(stacks)

    def whole(why):
        return dict(why_not=why, lines=[dict(line=list(k), entry=None, why_not=why) for k in asked], not_asked=[])

    try:
        got = json.loads(text)
    except (ValueError, RecursionError):
        return whole("the text is not JSON")
    if not isinstance(got, list):
        return whole("the text is not one JSON list")
    names, entries, not_asked = names_of(stacks), {}, []
    for e in got:
        key = e.get("line") if isinstance(e, dict) else None
        key = tuple(key) if isinstance(key, list) and len(key) == 2 and all(type(x) is int for x in key) else None
        if key in kind:
            entries.setdefault(key, []).append(e)
        else:
            not_asked.append(e)
    lines = []
    for k in asked:
        had = entries.get(k, [])
        if not had:
            lines.append(dict(line=list(k), entry=None, why_not="the line was left out"))
        elif len(had) > 1:
            lines.append(dict(line=list(k), entry=had, why_not="the line was answered more than once"))
        else:
            lines.append(dict(line=list(k), entry=had[0], why_not=_why_not_entry(had[0], kind[k], side[k], content["state"], names, n_stacks)))
    return dict(why_not=None, lines=lines, not_asked=not_asked)
