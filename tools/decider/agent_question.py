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

from root.fitting_walk import (FLIP_AGAINST, HIS, KIND_WORDS, NONE_YET, OURS, PRINT_ACROSS, READINGS, SF, TEN, TURNING,
                               layer_words, spec, why_not_said, words_of)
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

FAMILIES = tuple(m[:-len("every_flip")] for m in MEMBERS
                 if m.endswith("every_flip") and all(m[:-len("every_flip")] + f in MEMBERS for f in FORMS))
if len(FAMILIES) != 5:
    raise RuntimeError(f"the members that run over the {len(FORMS)} forms are {len(FAMILIES)} families, not five: {FAMILIES}")
_IN_A_FAMILY = {f"m__{p}{f}" for p in FAMILIES for f in FORMS}
LINE_OTHER = tuple(c for c in rtf.LINE_COLUMNS if c not in _IN_A_FAMILY)
CALL_STANDINGS = tuple(f"standing__{s}" for s in STANDINGS)
CALL_FIELDS = tuple(c for c in rtf.CALL_COLUMNS if c not in CALL_STANDINGS and c not in COUNT_COLUMNS)
LAYER_KINDS = ("count", "dipole", "push", "brought", "member", "last flip at or above", "came over")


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
                self.call(_row(row, rtf.CALL_COLUMNS))
            elif layer == "stack-closes":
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
    lines = [[[x[n] for n in LINE_OTHER], [[x[f"m__{p}{f}"] for f in FORMS] for p in FAMILIES]] for x in content["lines"]]
    calls = dict(
        at_this_tick=[_pack_call(x) for x in c["at_this_tick"]],
        own_calls=[[x["line"], _pack_call(x["call"])] for x in c["own_calls"]],
        last_call=[[_pack_call(c["last_call"][line][str(w)]) for w in WAYS] for line in LINES],
        last_flip=[[_pack_call(c["last_flip"][line][str(w)]) for w in WAYS] for line in LINES])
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
            got.update((f"m__{p}{f}", v) for f, v in zip(FORMS, values))
        lines.append({c: got[c] for c in rtf.LINE_COLUMNS})
    c, s = w["calls"], w["state"]
    held = lambda v: {line: {str(way): _unpack_call(x) for way, x in zip(WAYS, v[i])} for i, line in enumerate(LINES)}
    calls = dict(at_this_tick=[_unpack_call(x) for x in c["at_this_tick"]],
                 own_calls=[dict(line=k, call=_unpack_call(x)) for k, x in c["own_calls"]],
                 last_call=held(c["last_call"]), last_flip=held(c["last_flip"]))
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
        "origin at the quote, in both readings (own; across), and closed by its way out. Gross: no fee, no fill, no slippage, no mid "
        "price.",
        "FRAMES. The stacks are the base, options never answers. Every piece apart too: a piece may be used alone or joined into a "
        "new stack. Gross. Nothing known later. \"no possible layer or strategy gets dropped. Everything should be available and the "
        "agents decide which to chose\". No fixed count of ticks, trades or seconds is a start, a hold or an exit.",
        "THE ANSWER. Answer with ONE JSON LIST and no other text. " + ANSWER_FORM,
        '`out` (only with take) is a way out IN THE WALK\'S OWN FORM, the form a stack\'s way out has: one or more of the ten (by name), '
        f'["turning", line, form, reading] (the count turning, with the count it turns on; reading is "{OURS}" or "{HIS}"), '
        f'["{FLIP_AGAINST}", line, standing, tenth] (the next flip of the line at or above the tenth in the standing, against the trade), '
        f'or "{PRINT_ACROSS}". At most one of the ten. So an answer is a stack of one line. With skip there is no `out`. '
        "`rests_on` names the pieces or base stacks you rested on, one at least: a stack as its number (an integer), a piece by its "
        "name (a string) as it stands in this text or in the question. `why` is one line. An answer that cannot be read is kept as it "
        "came and the line counts as not answered; it is never mended.",
        "THE QUESTION'S PARTS. tick: its place on the tape, its received time, the trade day. lines: each line that begins at the "
        "tick, every column of its row. calls: every call handed at this tick; for each line of table 1 its own call's row; the last "
        "call and the last flip of each of the two lines and each way (1 and -1). state: the count of each line in every form, the "
        "last flip to each way, the last flip at or above every standing and tenth, and for each line of table 1 whether the count came "
        "over at its own call. stacks: for each line, the base stacks that name its kind as a start, read on it. closes: the closes of "
        "earlier lines handed since the question before, each once.",
        "A VALUE. null is an empty cell. \"none yet\": no call or flip has been handed. \"not on this table\": the line's table does "
        "not hold the member. \"not handed\": the line's own call was not handed.",
        "A LINE'S ROW. table 0: the starts' lines; table 1: the calls' lines. kind: the kind of line. side: 1 a buy, -1 a sell. apart: "
        "no start under a way out that holds one of the ten; apart_free: no start under a way out that holds none of them. "
        "dipole_at_the_origin: the 60-second dipole read beside the trade's side (with the trade, against the trade, or empty). origin_own_quote_steps and origin_other_quote_steps: in "
        "whole price steps, signed by the side (side 1: the best bid and the best ask; side -1: minus the best ask and minus the best "
        "bid). at_the_origin__<way>: a word where that one of the ten already stands closed at the origin; only bq and x3q can hold a "
        "word at the origin, and an empty cell of the other eight says nothing about a later close. m__<name>: the member <name> of "
        "the line, and a layer on it reads: `<name>` is '<value>'.",
        "THE KINDS OF LINE: " + "; ".join(KIND_WORDS) + ".",
        "THE TWO LINES: line20 is the exhaustion line (the last 20 seconds), line60 the dipole line (the last 60 seconds). THE "
        "STANDINGS (five): " + ", ".join(STANDINGS) + ". THE TENTHS: " + ", ".join(str(t) for t in TENTHS) + ".",
        f"THE COUNT: flips buying less selling, in {len(FORMS)} forms, listed here: " + ", ".join(FORMS) + ". A count is read as: "
        + " or ".join(f"'{r}'" for r in READINGS) + ". A layer on a count reads: the count is with the trade (line, `form`, read as: reading). "
        "`turning` closes a trade at the first call of the count's line after the origin at which the count has turned.",
        "THE MEMBERS THAT RUN OVER EVERY FORM are five families, each <prefix><form>: " + ", ".join(FAMILIES) + ".",
        "THE LAYERS OF A STACK, in the walk's own words: " + "; ".join(
            layer_words(layer) for layer in (("dipole",), ("push", "<line>", "<standing>", "<tenth>"),
                                             ("brought", "<line>", "<what began it>"), ("member", "<name>", "<value>"),
                                             ("last flip at or above", "<line>", "<standing>", "<tenth>", "<with or against or none yet>"),
                                             ("came over",))) + ".",
        "THE TEN WAYS OUT, each by its name: " + ", ".join(TEN) + ".",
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
            "standings; counts, in the order of the forms.",
            "calls: at_this_tick [call rows]; own_calls [[line, call row or \"not handed\"]]; last_call and last_flip: for line20 then "
            "line60, [the row of way 1, the row of way -1].",
            "state: count: for line20 then line60, [sign after the last call, last side kept through zero, last cell was empty], each in "
            "the order of the forms (or \"none yet\"). last_flip_to: for each line, [way 1, way -1], each the five standings and "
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
_FIXED_NAMES = frozenset((*FORMS, *STANDINGS, *LINES, *TEN, *MEMBERS, *rtf.LINE_COLUMNS, *rtf.CALL_COLUMNS, *rtf.CLOSE_COLUMNS,
                          *KIND_WORDS, *READINGS, *LAYER_KINDS, TURNING, PRINT_ACROSS, FLIP_AGAINST, *FAMILIES, "stacks", "lines",
                          "calls", "state", "closes"))
ENTRY_KEYS = ("line", "action", "out", "rests_on", "why")


def names_of(content: dict) -> set:
    """Every name that stands in the question or its fixed part."""
    names = set(_FIXED_NAMES)

    def keys(v):
        if isinstance(v, dict):
            names.update(v)
            for x in v.values():
                keys(x)
        elif isinstance(v, list):
            for x in v:
                keys(x)

    keys(content)
    return names


def _why_not_entry(entry: dict, kind: str, names: set, n_stacks: int):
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
    return None if said is None else f"the walk refuses the way out: {said}"


def read_answer(content: dict, text: str, n_stacks: int) -> dict:
    """For each line asked, whether its entry can be read and why not. Nothing of the answer is changed."""
    asked = [(x["table"], x["key"]) for x in content["lines"]]
    kind = {(x["table"], x["key"]): x["kind"] for x in content["lines"]}

    def whole(why):
        return dict(why_not=why, lines=[dict(line=list(k), entry=None, why_not=why) for k in asked], not_asked=[])

    try:
        got = json.loads(text)
    except (ValueError, RecursionError):
        return whole("the text is not JSON")
    if not isinstance(got, list):
        return whole("the text is not one JSON list")
    names, entries, not_asked = names_of(content), {}, []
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
            lines.append(dict(line=list(k), entry=had[0], why_not=_why_not_entry(had[0], kind[k], names, n_stacks)))
    return dict(why_not=None, lines=lines, not_asked=not_asked)
