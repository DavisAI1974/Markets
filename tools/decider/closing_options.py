"""THE CLOSING OPTIONS (ticket 50, run 464): one register, one entry for each way of closing.

At every tick of an open trade the decider answers STAY or CLOSE from a SET OF OPTIONS. Each option is ONE ENTRY of `REGISTER`:
its name, the columns it reads, its mechanism in the plan's words, the code it calls, and one function from what stands at the
tick (`AtTick`) to its SAYING (close, stay, or no reading), with the reading it rests on. Adding an option is adding an entry
(`register`). An entry that names a column beginning `after.` (known only afterwards) is refused when it is registered.

Every entry is read at every tick and none switches another off. HOW THE DECIDER PICKS is Greg's and is not decided: a picking is
chosen by name when the driver is set up (`picking`, the names in `PICKINGS`) and says in words in every entry what it does. The
default, `picking_as_run_9c738b13`, does exactly what the run program did on run 9c738b13 (the give-back plan, 20 percent from the
highest open profit, a rule's own close sending no order).

KINDS (ticket 50, run 489; Greg 2026-11-30: entry, hold and exit pieces): every entry says which kind or kinds of piece it is (`Option.kind`). The 13 here
keep what they say (close, stay, no reading) and what `read_all` returns; the research pieces and the 32 rules' openings and closes are entries of the
registers in `tools/decider/closing_pieces.py`, which say "up" or "down" (entry), "stay" (hold) or "close" or "stay" (exit), and `read_by_kind` reads them by kind.

THE PLAN: tickets-44-20261124/PLAN_50_THE_CLOSING_OPTIONS_20261130.md (section 2 and section 6 hold). PROVISIONAL AND GROSS.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Callable

from tools.decider.programs import decider_v2

RESEARCH = "calc-research_columns"
FACTS = "calc-move_steps-facts"
PICKING_IN_FORCE = "the picking in force: as run 9c738b13, unchanged"
CARRIED = ("asked of the second decider's program on the trade's own OPENING SIGNAL LINE carried to this tick (its time and, where "
           "it reads the quote, its quote are this tick's): not a line of the tape")
SAYS = ("close", "stay", "no reading")          # what the 13 say, as read_all gives it; unchanged
KINDS = ("entry", "hold", "exit")             # the kinds of a piece (ticket 50, run 489; Greg 2026-11-30: entry, hold and exit pieces)
SAYS_BY_KIND = {"entry": ("up", "down", "no reading"),      # the side an entry piece speaks for, read at a tick with or without a trade open
                "hold": ("stay", "no reading"),
                "exit": ("close", "stay", "no reading")}


@dataclass(frozen=True)
class Option:
    name: str            # the name the seam's answer carries
    label: str           # the plan's label (O1, O2, O3a ...)
    reads: tuple         # the columns (layer.column) or question fields it reads
    mechanism: str       # in the plan's words
    code: str            # the code it calls, file:line
    says: Callable       # AtTick -> (says, reason, reading)
    kind: tuple = ()                 # a subset of KINDS ("entry", "hold", "exit"; two where the record says a piece serves two)
    kind_note: str = ""              # where the kind is not one of the three: the rule file's own words for it
    saying: str = ""                 # in words: what it says and when (entry: up or down; hold: stay; exit: close or stay)
    columns_made_by: dict = field(default_factory=dict)    # column -> the code that makes it, file:line
    says_as: dict = field(default_factory=dict)            # kind -> the saying function, for a piece of two kinds (`says` is the first kind's)


REGISTER: dict = {}


def register(option: Option, into: dict | None = None) -> Option:
    """Add one entry. Refused: a name given twice, no reads, or any column beginning `after.` (known only afterwards)."""
    into = REGISTER if into is None else into
    if not option.name or option.name in into:
        raise ValueError(f"the option {option.name!r} has no name or is registered already")
    if not option.reads or not option.mechanism or not option.code:
        raise ValueError(f"the option {option.name}: it names what it reads, its mechanism and the code it calls")
    if not set(option.kind) <= set(KINDS):
        raise ValueError(f"the option {option.name}: its kind {option.kind} is not drawn from {KINDS}")
    late = [c for c in option.reads if c.startswith("after.") or ".after." in c]
    if late:
        raise ValueError(f"the option {option.name} reads {late[0]}: a column beginning `after.` is known only afterwards "
                         "and is never handed to a decider")
    into[option.name] = option
    return option


# ----------------------------------------------------------------------------------------------- what stands at the tick
CARRIED_FIELDS = ("before_tick", "opened_tick", "opened_before_tick", "ticks_held", "signals_now", "line_signs_since_opening", "origin_tick",
                  "hump_at_origin", "hump_at_origin_ended_at", "hold_state_seen_since_origin", "opening_of_parent")
@dataclass
class AtTick:
    question: dict                  # the platform's hold-call question (rule_close and give_back readings, quote, side)
    tick: object                    # feed_rows.Tick of this tick (None: no tick of the rows gate at this message)
    before_tick: object             # the tick before it
    lines: list | None              # row_deciders.build_packet's lines for the trade's opening signal; None: no opening signal
    rule_spec: dict | None          # the rule's file (paper_platform/rules/<rule>.json)
    stretch_end_ns: int
    also_before_profit: Callable | None = None   # () -> (profit, peak, armed, closes) of the platform's _give_back_state(..., True)
    # what the run program carries to the tick for the pieces that need it (ticket 50, run 489): None where it does not carry it
    opened_tick: object = None          # feed_rows.Tick of the tick the trade opened at (a timer signal: the row before the signal)
    opened_before_tick: object = None   # the tick before it
    ticks_held: int | None = None       # the ticks of the walk since the opening tick
    signals_now: list | None = None     # the journal's signal rows (kind signal). AT A HOLD CALL: those written SINCE THE HOLD CALL BEFORE for
    #                                     this trade (or since its opening signal row): the platform makes a tick's hold calls before the engine writes
    #                                     that tick's signals, so a signal of tick k is read at the next hold call. AT A START: those journaled at its
    #                                     tick up to and including the start's own row.
    line_signs_since_opening: frozenset | None = None   # the signs (-1, 1) the 20-second line has had at any tick from the opening tick to this one
    origin_tick: object = None          # the last row of the opening tick's own exchange event (the stored row's ends_exchange_event), once reached
    hump_at_origin: int | None = None   # the sign (-1, 1) of the 20-second line's hump under way at the origin, or None
    hump_at_origin_ended_at: dict | None = None   # the first READ of the 20-second line since the origin whose sign is not hump_at_origin
    hold_state_seen_since_origin: bool | None = None   # the hold state (line with the trade, dipole against) has held at a tick since the origin
    opening_of_parent: str | None = None   # a manager's trade is carried its parent's opening: the parent's trade id
    carried_at: dict = field(default_factory=dict)   # carried field -> (received_ns, position) of the latest tick it was made from (the tick
    #                                                  fields and the line's read carry their own place)

    def __post_init__(self):
        """Nothing known only afterwards is carried to a tick: every carried field holds the place on the tape of the latest tick it was made
        from, one later than the tick is refused, and a carried thing with no tick (or no place) is refused."""
        now = None if self.tick is None else (self.tick.received_ns, self.tick.position)
        for name in CARRIED_FIELDS:
            value = getattr(self, name)
            if value is None:
                continue
            if now is None:
                raise ValueError(f"{name} is carried with no tick: it is known only at a tick")
            place = self._place(name, value)
            if place is None:
                raise ValueError(f"{name} is carried with no place on the tape: what it was made from is not known")
            if place > now:
                raise ValueError(f"{name} (position {place[1]}) is later than the tick (position {self.tick.position}): it is known only afterwards")
        if self.opened_tick is not None and self.opened_before_tick is not None and \
                (self.opened_before_tick.received_ns, self.opened_before_tick.position) > (self.opened_tick.received_ns, self.opened_tick.position):
            raise ValueError("opened_before_tick is later than opened_tick")

    def _place(self, name, value):
        if name in ("before_tick", "opened_tick", "opened_before_tick", "origin_tick"):
            return (value.received_ns, value.position)
        if name == "hump_at_origin_ended_at":
            p = value["position_on_tape"]
            return (value["moment_received_ns"], -1 if p is None else p)
        return self.carried_at.get(name)

    @property
    def long(self):
        return self.question["side"] == "long"

    @property
    def side(self):
        """"long", "short", or None where no trade is open."""
        return self.question.get("side")

    def flow(self, tick, column):
        return None if tick is None else (tick.per_tick.get(RESEARCH) or [{}])[0].get(column)

    @property
    def signal_line(self):
        return next((l for l in self.lines or [] if l.get("section") == "signal"), None)

    @property
    def prior_lines(self):
        return [l for l in self.lines or [] if l.get("section") in ("same_rule", "other_rules")]

    @property
    def state_lines(self):
        return {l["source"]: l for l in self.lines or [] if l.get("row_kind") == "state"}


# ------------------------------------------------------------------------------- the parse of the earlier lines, kept once
# An earlier journal line does not change after it is made, and the three asks of a hold call have decide() parse every one of them.
# Its parse is kept, keyed by the line's whole text: only the earlier lines' (`journal#`, `porder:`, `pfill:`), never a state line's
# or the carried signal line's, which change from tick to tick. What decide() is handed is not changed; a kept parse is only read.
_PLAIN_FIELDS = decider_v2._fields
_PARSED: dict = {}                  # a journal line's whole text -> its pairs, as decider_v2._fields reads them
_KEPT_HEADS = ("journal#", "porder:", "pfill:")


def _parse_of(line):
    """The pairs of an earlier journal line, parsed once."""
    text = line["text"]
    got = _PARSED.get(text)
    if got is None:
        got = _PLAIN_FIELDS(text)
        if text.startswith(_KEPT_HEADS):
            _PARSED[text] = got
    return got


def _kept_or_plain(text):
    got = _PARSED.get(text)
    return _PLAIN_FIELDS(text) if got is None else got


def _decide(packet):
    """decider_v2.decide, with the earlier lines' kept parse read in place of a new one for this one call."""
    for line in packet["lines"]:
        if line.get("section") in ("same_rule", "other_rules") and line["text"] not in _PARSED:
            _parse_of(line)
    before = decider_v2._fields
    decider_v2._fields = _kept_or_plain
    try:
        return decider_v2.decide(packet)
    finally:
        decider_v2._fields = before


def _edit_fields(text, drop=(), put=None):
    """A packet line's text with named `name=value` pairs dropped or given a new value (the rest byte for byte)."""
    head, sep, body = text.partition(" | ")
    marks = list(decider_v2._FIELD.finditer(body))
    out, put = [], dict(put or {})
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        seg, name = body[m.start():end], m.group(1)
        if name in drop:
            continue
        if name in put:
            seg = f"{'; ' if seg.startswith('; ') else ''}{name}={put.pop(name)}"
        out.append(seg)
    new = "".join(out)
    return head + sep + (new[2:] if new.startswith("; ") else new)


def _carried_signal(state, drop=(), quote=False):
    sig = state.signal_line
    put = {}
    if quote:
        for field_, key in (("bid", "best_bid"), ("ask", "best_offer")):
            if state.question.get(key) is not None:
                put[field_] = json.dumps(state.question[key])
            else:
                drop = tuple(drop) + (field_,)
    return dict(sig, known_at_ns=state.tick.received_ns, text=_edit_fields(sig["text"], drop, put),
                carried="the opening signal line carried to this tick")


def whole_packet(state):
    """The packet the second decider is asked at an opening signal, made at THIS tick: the carried signal line (time and quote this
    tick's), every earlier journal line and every state line of the tick. For the check of the entries against `decide`."""
    return dict(lines=[_carried_signal(state, quote=True)] + state.prior_lines + list(state.state_lines.values()),
                rule=state.question["rule"])


def _ground(state, tag, *, drop=(), quote=False, prior="none", state_sources=()):
    """Ask decide() once, on the lines this ground reads, and say close when its own tag comes back."""
    lines = [_carried_signal(state, drop, quote)]
    if prior == "all":
        lines += state.prior_lines
    elif prior == "not_suspend":
        lines += [l for l in state.prior_lines if _parse_of(l).get("action") != "suspend additions"]
    lines += [state.state_lines[s] for s in state_sources if s in state.state_lines]
    result = _decide(dict(lines=lines, rule=state.question["rule"]))
    close = result["action"] == "skip" and result["why"].startswith(tag)
    return ("close" if close else "stay"), result


def _no_opening(state):
    return ("no reading", f"the trade has no opening signal line of its own to ask with ({CARRIED})", {})


# ----------------------------------------------------------------------------------------------- the entries
def _o1(state):
    spec, rc = state.rule_spec or {}, state.question["rule_close"]
    if "close_any" in spec and not spec["close_any"] and not spec.get("directional_close"):
        return "no reading", "no reading: the rule has no written close", dict(written="none")
    kind = ("directional_close" if spec.get("directional_close") else "close_any" if spec.get("close_any")
            else "the engine (a CL rule's close is written in its specification and made by paper_platform/engine.py:96-120)")
    reading = dict(written=kind, signalled=rc["signalled"], reason=rc["reason"], received=rc["received"])
    if rc["signalled"]:
        return "close", f"the rule's own written close has been signalled: {rc['reason']}", reading
    return "stay", "the rule's own written close has not been signalled", reading


def _o2(state):
    g = state.question["give_back"]
    reading = dict(g)
    if g["would_close"]:
        return "close", (f"gave back a fifth or more of its highest open profit: open profit {g['open_profit']}, highest "
                         f"{g['highest_open_profit']}, fraction {g['fraction']}"), reading
    if not g["armed"]:
        return "stay", "not armed: the highest open profit is not above zero, and this form never closes a trade never in profit", reading
    return "stay", f"open profit {g['open_profit']} is within the give-back of its highest {g['highest_open_profit']}", reading


def _o2b(state):
    if state.also_before_profit is None:
        return "no reading", "no venue position to read the give-back from", {}
    profit, peak, armed, closes = state.also_before_profit()
    reading = dict(open_profit=profit, highest_open_profit=peak, armed=armed, would_close=closes, also_before_profit=True)
    if closes:
        return "close", f"fell a fifth or more below its best open result, whatever its sign: {profit} against {peak}", reading
    return "stay", f"open profit {profit} is within the give-back of its best open result {peak}", reading


def _flow_ground(state, tag, column, sources, eligible_in, not_read=()):
    rule = state.question["rule"]
    if state.lines is None or state.signal_line is None:
        return _no_opening(state)
    reading = dict(rule=rule)
    if rule not in eligible_in or rule in not_read:
        return "no reading", f"the second decider reads this ground only for its listed rules, not {rule} ({CARRIED})", reading
    values = {c: state.flow(state.tick, c) for c in column if c != "exhaustion_before"}
    if "exhaustion_before" in column:
        values["exhaustion_before"] = state.flow(state.before_tick, "exhaustion_20s")
    reading.update(values)
    if any(v is None for v in values.values()):
        return "no reading", f"a value this ground reads is empty at this tick ({CARRIED})", reading
    says, result = _ground(state, tag, drop=("bid", "ask", "conditions"), state_sources=sources)
    reading["program_why"] = result["why"]
    return says, (result["why"] if says == "close" else f"the ground does not hold at this tick ({CARRIED})"), reading


def _o3a(s):
    return _flow_ground(s, "[divergence-at-tick]", ("exhaustion_20s",), ("state:exhaustion",), decider_v2.WITH_THE_MOVE)


def _o3b(s):
    return _flow_ground(s, "[leader-weakening]", ("exhaustion_20s", "exhaustion_before"), ("state:exhaustion", "state:before"),
                        decider_v2.WITH_THE_MOVE)


def _o3c(s):
    return _flow_ground(s, "[dipole-against]", ("dipole_60s",), ("state:dipole",), decider_v2.WITH_THE_MOVE,
                        decider_v2.NOT_READ_ON_THE_DIPOLE)


def _o3d(s):
    if s.lines is None or s.signal_line is None:
        return _no_opening(s)
    rule = s.question["rule"]
    sizes = {side: s.tick.row.get(f"best_{side}_size") for side in ("bid", "ask")}
    if rule not in decider_v2.WITH_THE_MOVE:
        return "no reading", f"the second decider reads this ground only for its listed rules, not {rule} ({CARRIED})", sizes
    if any(v is None for v in sizes.values()):
        return "no reading", f"a size of the first level is empty at this tick ({CARRIED})", sizes
    says, result = _ground(s, "[book-against]", drop=("bid", "ask", "conditions"), state_sources=("state:book:bid:1", "state:book:ask:1"))
    return says, (result["why"] if says == "close" else f"the first level does not lean against the trade ({CARRIED})"), dict(sizes, program_why=result["why"])


def _g1(s):
    if s.lines is None or s.signal_line is None:
        return _no_opening(s)
    says, result = _ground(s, "[suspended-additions]", drop=("bid", "ask", "conditions"), prior="all")
    return says, (result["why"] if says == "close" else f"no standing warning against adding on this side ({CARRIED})"), dict(program_why=result["why"])


def _g2(s):
    if s.lines is None or s.signal_line is None:
        return _no_opening(s)
    says, result = _ground(s, "[same-run]", drop=("bid", "ask"), prior="not_suspend")
    return says, (result["why"] if says == "close" else f"no second opening of the same run ({CARRIED})"), dict(program_why=result["why"])


def _g3(s):
    if s.lines is None or s.signal_line is None:
        return _no_opening(s)
    q = dict(bid=s.question["best_bid"], ask=s.question["best_offer"])
    if None in q.values():
        return "no reading", f"no quote on one side at this tick ({CARRIED})", q
    says, result = _ground(s, "[crossed-quote]", drop=("conditions",), quote=True)
    return says, (result["why"] if says == "close" else f"the quote is not crossed or locked at this tick ({CARRIED})"), dict(q, program_why=result["why"])


def _step_against(state):
    """The move-steps facts first known at this tick: a step of the run of the quote the trade is closed at, against the trade
    (a long closes at the best bid: a step DOWN of the best bid; a short at the best ask: a step UP of the best ask)."""
    move, direction = ("run of the best bid", "down") if state.long else ("run of the best ask", "up")
    return [dict(move=r.get("move"), direction=r.get("direction"), step=r.get("step"), price=r.get("price"))
            for layer, r in state.tick.facts if layer == FACTS and r.get("fact") == "step" and r.get("move") == move
            and r.get("direction") == direction]


def _o4(state):
    if state.tick is None:
        return "no reading", "no tick of the rows gate at this message", {}
    steps = _step_against(state)
    if steps:
        return "close", f"the run of the quote the trade closes at took a step against it at this tick (step {steps[0]['step']})", dict(steps=steps)
    return "stay", "no step against the trade is first known at this tick", dict(steps=[])


def _o5(state):
    if state.tick is None:
        return "no reading", "no tick of the rows gate at this message", {}
    dip = state.flow(state.tick, "dipole_60s")
    steps = _step_against(state)
    reading = dict(steps=steps, dipole_60s=dip)
    if not steps:
        return "stay", "no step against the trade is first known at this tick", reading
    if dip is None:
        return "no reading", "a step against, and the 60-second dipole is empty at this tick", reading
    if (dip < 0) if state.long else (dip > 0):
        return "close", f"a step against with the 60-second dipole ({dip}) on its side of zero (below zero for a long, above for a short)", reading
    return "stay", f"a step against, with the 60-second dipole ({dip}) not on its side of zero", reading


def _stop(state):
    if state.tick is None:
        return "no reading", "no tick of the rows gate at this message", {}
    reading = dict(received_ns=state.tick.received_ns, stretch_end_ns=state.stretch_end_ns)
    if state.tick.received_ns >= state.stretch_end_ns:
        return "close", "the end of the stretch: what closes a trade no option closed", reading
    return "stay", "the stretch has not ended", reading


KIND_OF = {"rule_close": ("exit",), "give_back": ("exit",), "give_back_also_before_profit": ("exit",),      # the inventory's kinds
           "second_decider_ground_1_suspended_additions": ("entry",), "second_decider_ground_2_same_run": ("entry",),
           "second_decider_ground_3_crossed_quote": ("entry",), "o3a_line20_against_the_trade": ("hold",),
           "o3b_leader_weakening": ("hold", "exit"), "o3c_dipole_against_the_trade": ("entry", "hold"),
           "o3d_first_level_against_the_trade": ("entry",), "o4_step_against": ("exit",), "o5_step_against_with_the_dipole": ("exit",),
           "stop_end_of_the_stretch": ("exit",)}

for _o in (
    Option("rule_close", "O1", ("rule_close.signalled", "rule_close.reason", "rule_close.received"),
           "each rule's own written ending (close_any, or directional_close; CX05 and CX06 have none; a CL rule's is written in the engine)",
           "paper_platform/paper_execution.py:446-456 (the signal kept, line 454) from paper_platform/rulebook.py:73-85 (management); rule files' close_any, directional_close",
           _o1),
    Option("give_back", "O2", ("give_back.open_profit", "give_back.highest_open_profit", "give_back.armed", "give_back.would_close"),
           "none of the market's: a money rule, a fifth off the highest open profit, armed once the highest is above zero",
           "paper_platform/paper_execution.py:304-310 (_give_back_state) read at paper_execution.py:384-386", _o2),
    Option("give_back_also_before_profit", "O2 (also_before_profit)", ("give_back.open_profit", "give_back.highest_open_profit"),
           "the same give-back, also before the trade has been in profit: a fifth below its best open result whatever its sign",
           "paper_platform/paper_execution.py:304-310 (_give_back_state with also_before_profit True), as exit_on_give_back uses it at paper_execution.py:431",
           _o2b),
    Option("second_decider_ground_1_suspended_additions", "second decider ground 1", ("journal.signal.action", "journal.signal.side", "journal.signal.trade_id"),
           "a standing warning against adding on this side (CX13, CX14: suspend additions)", "tools/decider/programs/decider_v2.py:125-132 via decide()", _g1),
    Option("second_decider_ground_2_same_run", "second decider ground 2", ("journal.signal.conditions", "journal.signal.rule"),
           "a second opening of the same run of the quote by the same rule (CL16)", "tools/decider/programs/decider_v2.py:134-144 via decide()", _g2),
    Option("second_decider_ground_3_crossed_quote", "second decider ground 3", ("rows.best_bid", "rows.best_ask"),
           "a quote that is crossed or locked (CL06)", "tools/decider/programs/decider_v2.py:146-150 via decide()", _g3),
    Option("o3a_line20_against_the_trade", "O3a", (RESEARCH + ".exhaustion_20s",),
           "the opening question asked again: the 20-second line on the other side of zero from the trade (divergence read)",
           "tools/decider/programs/decider_v2.py:198-202 via decide()", _o3a),
    Option("o3b_leader_weakening", "O3b", (RESEARCH + ".exhaustion_20s", RESEARCH + ".exhaustion_20s (the tick before)"),
           "the opening question asked again: the leader weakening, the 20-second line moved toward balance on the trade's own side",
           "tools/decider/programs/decider_v2.py:209-214 via decide()", _o3b),
    Option("o3c_dipole_against_the_trade", "O3c", (RESEARCH + ".dipole_60s",),
           "the opening question asked again: the 60-second dipole on the other side of zero from the trade",
           "tools/decider/programs/decider_v2.py:222-227 via decide()", _o3c),
    Option("o3d_first_level_against_the_trade", "O3d", ("rows.best_bid_size", "rows.best_ask_size"),
           "the opening question asked again: the first level of the book leans against the trade",
           "tools/decider/programs/decider_v2.py:234-245 via decide()", _o3d),
    Option("o4_step_against", "O4", (FACTS + ".move", FACTS + ".fact", FACTS + ".direction", FACTS + ".step"),
           "the research's TIMING (the fine price reversal): a step of the quote the trade is closed at, against the trade",
           "tools/kgraph/known_at.py:79 (the layer's known-at placing) read from tick.facts", _o4),
    Option("o5_step_against_with_the_dipole", "O5", (FACTS + ".move", FACTS + ".fact", FACTS + ".direction", RESEARCH + ".dipole_60s"),
           "the research's divergence read: a step against with the 60-second dipole on its side of zero",
           "tools/kgraph/known_at.py:79 and root/research_columns.py:44-51 (dipole_60s)", _o5),
    Option("stop_end_of_the_stretch", "the stop", ("tick.received_ns", "run.stretch_end_ns"),
           "what closes a trade no option closed at the end of the stretch (not trade data)",
           "paper_platform/engine.py:226-236 (stop 'trade day ended'), read here against the run's stretch end", _stop),
):
    register(replace(_o, kind=KIND_OF[_o.name]))


def read_all(state: AtTick, register_: dict | None = None) -> list:
    """Every entry's saying at this tick, in register order: [dict(name, label, says, reason, read, reading)]."""
    out = []
    for o in (REGISTER if register_ is None else register_).values():
        says, reason, reading = o.says(state)
        assert says in SAYS and reason, (o.name, says)
        out.append(dict(name=o.name, label=o.label, says=says, reason=reason, read=list(o.reads), reading=reading))
    return out


PROGRAM_ORDER = ("second_decider_ground_1_suspended_additions", "second_decider_ground_2_same_run",
                 "second_decider_ground_3_crossed_quote", "o3a_line20_against_the_trade", "o3b_leader_weakening",
                 "o3c_dipole_against_the_trade", "o3d_first_level_against_the_trade")   # decide()'s own order of conditions 1 to 7
TAG_OF = {PROGRAM_ORDER[0]: "[suspended-additions]", PROGRAM_ORDER[1]: "[same-run]", PROGRAM_ORDER[2]: "[crossed-quote]",
          PROGRAM_ORDER[3]: "[divergence-at-tick]", PROGRAM_ORDER[4]: "[leader-weakening]", PROGRAM_ORDER[5]: "[dipole-against]",
          PROGRAM_ORDER[6]: "[book-against]"}


def compare_with_whole(state, entries):
    """The entries' sayings taken together against decide()'s own answer on the whole packet at this tick: the first entry (in
    decide()'s order) that says close gives the tag decide() would answer with. Returns the record; `differs` is True where they
    do not agree, and nothing is hidden: both are in the record."""
    whole = _decide(whole_packet(state))
    said = {e["name"]: e["says"] for e in entries}
    first = next((n for n in PROGRAM_ORDER if said.get(n) == "close"), None)
    why = whole["why"] if whole["action"] == "skip" else ""
    whole_tag = why.split("]")[0] + "]" if why.startswith("[") else None
    combined_tag = TAG_OF.get(first)
    return dict(program_order=list(PROGRAM_ORDER), combined_first_close=first, combined_tag=combined_tag,
                whole=dict(action=whole["action"], why=whole["why"]), whole_tag=whole_tag, differs=whole_tag != combined_tag)


# ----------------------------------------------------------------------------------------------- how the decider picks
def picking_as_run_9c738b13(entries):
    """HOW THE DECIDER PICKS: Greg's, not decided. This function does exactly what the run program did on run 9c738b13 (the plain
    give-back plan): close when, and only when, the give-back says close; no other option closes, and a rule's own close sends no
    order. Returns (action, picked name or None, the entries with `disposition` and `picking` written in)."""
    gb = next(e for e in entries if e["name"] == "give_back")
    close = gb["says"] == "close"
    out = []
    for e in entries:
        e = dict(e, picking=PICKING_IN_FORCE)
        if close and e["name"] == "give_back":
            e["disposition"] = "picked"
        elif e["name"] == "give_back":
            e["disposition"] = f"not picked: it says {e['says']}"
        else:
            e["disposition"] = (f"not picked: the picking in force closes on the give-back alone; this option says {e['says']}"
                                + ("" if close else " and the give-back says " + gb["says"]))
        out.append(e)
    return ("close" if close else "stay"), ("give_back" if close else None), out


# THE TWO PICKINGS FOR THE FIRST PAPER TEST AND THE ONE OF A NAMED EXIT (his answer 2 and "we test every possibility"): beside the first, each
# chosen by name. The exit state is the exit form of piece 16 in the options list (closing_pieces.read_forms).
EXIT_STATE = "line_against_the_trade_once_the_dipole_is_with (exit)"
DEFAULT_PICKING = "picking_as_run_9c738b13"
OR_TEXT = "the picking in force: picking_exit_state_or_give_back (the exit state or the give-back closes)"
ALONE_TEXT = "the picking in force: picking_exit_state_alone (the exit state alone closes; the give-back is journaled beside it)"
ONE_TEXT = "the picking in force: picking_one_named_exit ({name} alone closes)"


NOT_TAKEN = "said at or before the origin, not taken"


def mark_before_the_origin(entries, state):
    """THE EXIT STATE IS COUNTED FROM THE ORIGIN, as N-20 counts it: a close it says at a tick at or before the trade's origin is kept as
    said and marked, so that a picking that closes on it does not take it. A trade with no opening carried has no origin to count from and
    is left as said. The driver calls this for the pickings beside the first; piece 16's own saying and text are not changed."""
    if state.opened_tick is None:
        return entries
    origin, tick = state.origin_tick, state.tick
    if origin is not None and (tick.received_ns, tick.position) > (origin.received_ns, origin.position):
        return entries
    return [dict(e, not_taken=NOT_TAKEN) if e["name"] == EXIT_STATE and e["says"] == "close" else e for e in entries]


def _closes(entries, name):
    e = next(x for x in entries if x["name"] == name)
    return e["says"] == "close" and "not_taken" not in e


def _said(e):
    return f"it says {e['says']}" + (f"; {e['not_taken']}" if "not_taken" in e else "")


def _disposed(entries, text, picked, why):
    """(action, picked, entries): `picked` is the one name picked or None; `why(entry)` says why every other one is not picked."""
    out = [dict(e, picking=text, disposition="picked" if e["name"] == picked else f"not picked: {why(e)}") for e in entries]
    return ("close" if picked else "stay"), picked, out


def _says_of(entries, name):
    return next(e for e in entries if e["name"] == name)["says"]


def picking_exit_state_or_give_back(entries):
    """Close when the exit state says close OR the give-back says close. When both say close the exit state is the one picked."""
    give_back = _says_of(entries, "give_back")
    picked = EXIT_STATE if _closes(entries, EXIT_STATE) else "give_back" if give_back == "close" else None

    def why(e):
        if e["name"] == "give_back":
            return "the exit state says close at this tick too and is the one picked" if give_back == "close" else f"it says {give_back}"
        if e["name"] == EXIT_STATE:
            return _said(e)
        return f"the picking in force closes on the exit state or the give-back alone; this option says {e['says']}"
    return _disposed(entries, OR_TEXT, picked, why)


def _one_named(entries, name, text, closes_on):
    picked = name if _closes(entries, name) else None

    def why(e):
        if e["name"] == name:
            return _said(e)
        return f"the picking in force closes on {closes_on} alone; this option says {e['says']}"
    return _disposed(entries, text, picked, why)


def picking_exit_state_alone(entries):
    """Close when the exit state says close; the give-back's saying is kept and journaled beside it, not picked."""
    return _one_named(entries, EXIT_STATE, ALONE_TEXT, "the exit state")


def picking_one_named_exit(entries, name):
    """Close when the ONE exit option named says close, by the name it has in the options list; every other option not picked, its saying
    kept. The name is proved to be an option when the driver is set up (`picking`), never at a tick."""
    return _one_named(entries, name, ONE_TEXT.format(name=name), name)


PICKINGS = ("picking_as_run_9c738b13", "picking_exit_state_or_give_back", "picking_exit_state_alone", "picking_one_named_exit")


def picking(name, exit_name=None, exit_names=None):
    """(the words written with each hold call, the function of the entries) of the picking chosen by name. `picking_one_named_exit` takes
    `exit_name`, one of `exit_names()`; anything else is refused here, when the driver is set up."""
    if name not in PICKINGS:
        raise ValueError(f"no picking is named {name!r}: the pickings are {', '.join(PICKINGS)}")
    if name != "picking_one_named_exit":
        if exit_name is not None:
            raise ValueError(f"{name} takes no exit's name; {exit_name!r} was given")
        fixed = dict(picking_as_run_9c738b13=(PICKING_IN_FORCE, picking_as_run_9c738b13),
                     picking_exit_state_or_give_back=(OR_TEXT, picking_exit_state_or_give_back),
                     picking_exit_state_alone=(ALONE_TEXT, picking_exit_state_alone))
        return fixed[name]
    if exit_name not in (names := exit_names()):
        raise ValueError(f"{exit_name!r} is not among the exit options: {', '.join(names)}")
    return ONE_TEXT.format(name=exit_name), lambda entries: picking_one_named_exit(entries, exit_name)
