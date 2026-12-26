"""THE RESEARCH PIECES AS ENTRIES OF THE OPTIONS REGISTER (ticket 50, run 489).

Greg, 2026-11-30 (Markets CLAUDE.md, "ALL RESEARCH PIECES ARE VALID, AND ALL OF THEM GET TESTED"): every piece the research has found or laid,
whatever it was labelled, is a VALID PIECE, entered as an option the deciders can be offered (an ENTRY piece, a HOLD piece or an EXIT piece).
Paper trading is where it is tested. A piece's counts stay beside it as its record and are never a gate. Valid is not proven: PROVISIONAL AND GROSS.

`closing_options.REGISTER` keeps its 13 entries and `read_all` its output byte for byte. THIS module holds the rest, in two registers of the same
`Option`:
  PIECES  the research pieces of the inventory (scout run 488), one entry or more each, and
  RULES   one entry for each rule's opening and each rule's close of the 32 (`register_rules`, made from the rule files and builder 470's kinds
          in `research_rules_pieces.pieces_table`, not typed one by one).

WHAT AN ENTRY SAYS, by its kind (`closing_options.SAYS_BY_KIND`):
  entry  "up", "down" or "no reading": the side it speaks for, read at a tick with or without a trade open;
  hold   "stay" or "no reading", for an open trade;
  exit   "close", "stay" or "no reading", for an open trade (as the 13 say).
THE READING is entered; the RESULT a piece was laid against (a quote's next change, a trade's length, any column beginning `after.`) is never read
by an entry: `closing_options.register` refuses it. A piece told by length thirds or by counts across a trade day has NO CUT-OFF invented for it: its
saying is the side or the state it reads, and the measured amount is carried in `reading`.

HOW THE DECIDER PICKS is Greg's and is not changed here: `closing_options.picking_as_run_9c738b13` closes on the give-back alone and writes the
disposition of every entry it is handed, these included.

WHAT THE RUN PROGRAM CARRIES TO THE TICK for the pieces that need it (all optional fields of `closing_options.AtTick`, `None` where it carries
none, and the piece then says "no reading" and says why): `opened_tick` and `opened_before_tick` (the tick the trade opened at and the one before it),
`ticks_held` (the ticks of the walk since the opening tick), `signals_now` (the journal's signal rows the reading holds: at a hold call those written since the hold
call before for the trade, or since its opening; at a start those journaled at its tick up to the start's own) and `line_signs_since_opening` (the signs the 20-second
line has had at any tick from the opening tick to this one; piece 21 reads it). The run program's driver (`row_deciders.Driver`) carries them; anything later than the tick is
refused when the `AtTick` is made. A manager's trade is carried its parent's opening tick, said so in the reading.

`TABLE`: one line for each piece 12 to 28 of the inventory and each question of the further-research list: the entry or entries it became, or why it is
not one yet. NONE DROPPED IN SILENCE. `claims` makes each new entry's claim, written before any outcome of the entry is seen, for the graph's own tool.
"""

from __future__ import annotations

from pathlib import Path

from tools.decider import closing_options as co
from tools.decider.closing_options import FACTS, RESEARCH, KINDS, Option, register

PLATFORM = Path("/home/user/paper-trading-platform")
PIECES: dict = {}
RULES: dict = {}
DECISIONS = ("tasks/family-research-20261022/research-union-current/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md")
RESEARCH_FILE = "tasks/family-research-20261022/research-union-current/ALL_RESEARCH_IN_ONE_PLACE.md"
NOT_BEGUN = "no reading: the start's own exchange event has not ended"
NEW_ONLY_FOR_PAPER = "N-20 already counted the ends on the three research trade days, so the claim is new only for the paper test."
LINE_20S = "crypto-ng-tick-line-20s"
NOT_CARRIED = "the run program does not carry {what} to this tick: it is not carried"
NO_TRADE = "no trade is open at this tick: this piece reads an open trade"
ROWS = "rows"
QUOTE_RUNS = "calc-quote_runs"
BID_RUN, ASK_RUN = "run of the best bid", "run of the best ask"

# the code that makes each column (file:line)
MADE = {
    "rows.best_bid_size": "root/rows.py:120 (the stored row's `best_<side>_size`, the size at the best bid)",
    "rows.best_ask_size": "root/rows.py:120 (the stored row's `best_<side>_size`, the size at the best ask)",
    f"{QUOTE_RUNS}.bid_run_direction": "root/calcs/quote_runs.py:40 (`run_direction`) made at each tick by root/calcs/quote_runs.py:120",
    f"{QUOTE_RUNS}.ask_run_direction": "root/calcs/quote_runs.py:40 (`run_direction`) made at each tick by root/calcs/quote_runs.py:120",
    f"{RESEARCH}.exhaustion_20s": "root/research_columns.py:44 and :110 (the stored 20-second line read by place on the tape), formula crypto_ng/tick.py:115-121",
    f"{RESEARCH}.dipole_60s": "root/research_columns.py:44 and :108 (the stored 60-second line read by place on the tape), formula crypto_ng/tick.py:115-121",
    f"{FACTS}.move": "root/calcs/move_steps.py:84-95 (a step line, laid at its known tick by tools/decider/feed_rows.py:259-281)",
    f"{FACTS}.fact": "root/calcs/move_steps.py:84-95",
    f"{FACTS}.direction": "root/calcs/move_steps.py:84-95",
    "run.ticks_held_since_the_opening_tick": "tools/decider/feed_rows.py:259-281 (the walk's ticks); the count since the opening tick is the run program's, carried as AtTick.ticks_held (not a stored column)",
    "run.opening_tick": "tools/decider/feed_rows.py:259-281 (the walk's ticks); the opening tick is the run program's, carried as AtTick.opened_tick (not a stored column)",
    "run.line_signs_since_the_opening_tick": "tools/decider/feed_rows.py:259-281 (the walk's ticks) with root/research_columns.py:110 (the line at each tick); the set of signs the line has had from the opening tick to this one is the run program's, carried as AtTick.line_signs_since_opening (not a stored column)",
    "run.tick_before_the_opening_tick": "tools/decider/feed_rows.py:259-281; carried as AtTick.opened_before_tick (not a stored column)",
    f"{LINE_20S}.flow": "crypto_ng/tick.py:77-122 (the 20-second line's own reads), handed at the tick by tools/decider/feed_rows.py:277 (kind moment)",
    f"{LINE_20S}.moment_received_ns": "crypto_ng/tick.py:77-122 (the moment of a read), handed at the tick by tools/decider/feed_rows.py:277 (kind moment)",
    "rows.ends_exchange_event": "root/rows.py:56 (the stored row's flag of the last row of its exchange event)",
    "run.origin_tick": "tools/decider/row_deciders.py:843 (Driver.advance): the last row of the opening tick's own exchange event, by the stored row's `ends_exchange_event`; carried as AtTick.origin_tick (not a stored column)",
    "journal.signal.rule": "paper_platform/session.py:418 and :1162 (`self.write(\"signal\", ...)`, the journal's signal row), carried to the tick as AtTick.signals_now",
    "journal.signal.action": "paper_platform/session.py:418 and :1162 (the journal's signal row), carried to the tick as AtTick.signals_now",
    "journal.signal.side": "paper_platform/session.py:418 and :1162 (the journal's signal row), carried to the tick as AtTick.signals_now",
    "run.known_at_entry_of_the_programs_trades": "tools/kgraph/known_at.py:139 (the stored program's own trades are kept out of a packet); nothing of them is read",
}


def _put(name, label, kind, reads, mechanism, saying, says, record, predicts, false_if, says_as=None, extra_code=""):
    """One entry of PIECES. `record`: (lines of the decisions file, a quote of those lines, who said it)."""
    o = Option(name=name, label=label, reads=tuple(reads), mechanism=mechanism,
               code=f"tools/decider/closing_pieces.py:{says.__name__} (the saying); the columns by `columns_made_by`" + extra_code, says=says,
               kind=tuple(kind), saying=saying, columns_made_by={c: MADE[c] for c in reads}, says_as=dict(says_as or {}))
    register(o, into=PIECES)
    RECORD[name] = dict(record=record, predicts=predicts, false_if=false_if)
    return o


RECORD: dict = {}


# ----------------------------------------------------------------------------------------------- helpers
def _sign(v):
    return None if v is None or v == 0 else (1 if v > 0 else -1)


def _me(state):
    return 1 if state.side == "long" else -1


def _tick_line(state, col):
    return state.flow(state.tick, col)


def _quote_run(state):
    return (state.tick.per_tick.get(QUOTE_RUNS) or [{}])[0] if state.tick is not None else {}


def _sizes(state):
    if state.tick is None:
        return None, None
    return state.tick.row.get("best_bid_size"), state.tick.row.get("best_ask_size")


def _no_tick():
    return "no reading", "no tick of the rows gate at this message", {}


def _no_trade(reading=None):
    return "no reading", NO_TRADE, reading or {}


# ----------------------------------------------------------------------------------------------- the sayings
def _size_larger(state):
    if state.tick is None:
        return _no_tick()
    b, a = _sizes(state)
    reading = dict(best_bid_size=b, best_ask_size=a)
    if b is None or a is None:
        return "no reading", "a size at the best bid or the best ask is empty at this tick", reading
    if b == a:
        return "no reading", f"the sizes at the best bid and the best ask are equal ({b})", reading
    if b > a:
        return "up", f"the size at the best bid ({b}) is larger than at the best ask ({a}): the record's bid-larger groups had the best bid's next change up more often", reading
    return "down", f"the size at the best ask ({a}) is larger than at the best bid ({b}): the record's ask-larger groups had the best bid's next change down more often", reading


def _run_goes_on(state):
    if state.tick is None:
        return _no_tick()
    b, a = _sizes(state)
    qr = _quote_run(state)
    reading = dict(best_bid_size=b, best_ask_size=a, bid_run_direction=qr.get("bid_run_direction"), ask_run_direction=qr.get("ask_run_direction"))
    if b is None or a is None:
        return "no reading", "a size at the best bid or the best ask is empty at this tick", reading
    if qr.get("bid_run_direction") == "up" and b > a:
        return "up", f"the run of the best bid is going up and the bid's size ({b}) is the larger ({a}): the record's runs of this kind went on more often than they ended", reading
    if qr.get("ask_run_direction") == "down" and a > b:
        return "down", f"the run of the best ask is going down and the ask's size ({a}) is the larger ({b}): the record's runs of this kind went on more often than they ended", reading
    return "no reading", "no run of a quote going the way of its own larger size at this tick (the other pairings are the record's runs that ended, and they name no side)", reading


def _run_word(side):
    key = f"{side}_run_direction"

    def says(state):
        if state.tick is None:
            return _no_tick()
        d = _quote_run(state).get(key)
        reading = {key: d}
        if d in ("up", "down"):
            return d, f"the run of the best {side} is going {d} at this tick (the record's second piece under the exhaustion-line base, for the ups)", reading
        return "no reading", f"the run of the best {side} has no direction at this tick", reading
    says.__name__ = f"_{side}_run_word"
    return says


_bid_word, _ask_word = _run_word("bid"), _run_word("ask")


def _quote_steps(state):
    return [r for layer, r in state.tick.facts if layer == FACTS and r.get("fact") == "step" and r.get("move") in (BID_RUN, ASK_RUN)]


def _step_entry(state):
    if state.tick is None:
        return _no_tick()
    steps = _quote_steps(state)
    ex = _tick_line(state, "exhaustion_20s")
    reading = dict(steps=[dict(move=s.get("move"), direction=s.get("direction"), step=s.get("step")) for s in steps], exhaustion_20s=ex)
    if not steps:
        return "no reading", "no step of a quote's run is first known at this tick", reading
    if not ex:
        return "no reading", "a step of a quote's run, and the 20-second line is empty or zero at this tick", reading
    ons = {s["direction"] for s in steps if (s["direction"] == "up") == (ex > 0)}
    if len(ons) == 1:
        d = next(iter(ons))
        return d, f"a quote's run stepped {d} at this tick with the 20-second line ({ex}) on the step's side: the record's steps of this kind went on more often", reading
    return "no reading", "the steps first known at this tick do not give one side with the line on it", reading


def _step_exit(state):
    if state.tick is None:
        return _no_tick()
    if state.side is None:
        return _no_trade()
    steps = _quote_steps(state)
    ex = _tick_line(state, "exhaustion_20s")
    against = "down" if state.long else "up"
    reading = dict(steps=[dict(move=s.get("move"), direction=s.get("direction"), step=s.get("step")) for s in steps], exhaustion_20s=ex, against=against)
    if steps and ex is None:
        return "no reading", "a step of a quote's run, and the 20-second line is empty at this tick", reading
    if ex and any(s["direction"] == against and ((against == "up") == (ex > 0)) for s in steps):
        return "close", f"a quote's run stepped {against} at this tick, against the trade, with the 20-second line ({ex}) on the step's side", reading
    return "stay", "no step against the trade with the 20-second line on its side at this tick", reading


def _line_with_dipole_against(state):
    if state.side is None:
        return _no_trade()
    if state.tick is None:
        return _no_tick()
    ex, dp = _tick_line(state, "exhaustion_20s"), _tick_line(state, "dipole_60s")
    reading = dict(exhaustion_20s=ex, dipole_60s=dp)
    if ex is None or dp is None:
        return "no reading", "the 20-second line or the 60-second dipole is empty at this tick", reading
    if _sign(ex) == _me(state) and _sign(dp) == -_me(state):
        return "stay", f"the 20-second line ({ex}) is with the trade and the 60-second dipole ({dp}) is still against it: the record's trades of this kind went on", reading
    return "no reading", "the line is not with the trade while the dipole is against it at this tick", reading


def _line_against_dipole_with(state):
    if state.side is None:
        return _no_trade()
    if state.tick is None:
        return _no_tick()
    ex, dp = _tick_line(state, "exhaustion_20s"), _tick_line(state, "dipole_60s")
    reading = dict(exhaustion_20s=ex, dipole_60s=dp)
    if ex is None or dp is None:
        return "no reading", "the 20-second line or the 60-second dipole is empty at this tick", reading
    if _sign(ex) == -_me(state) and _sign(dp) == _me(state):
        return "close", f"the 20-second line ({ex}) is back against the trade and the 60-second dipole ({dp}) is with it: the record's trades of this kind ended", reading
    return "stay", "the line is not against the trade with the dipole with it at this tick", reading


def _ticks_held(state):
    """A MEASURE handed to the deciders, not a saying (the record has no number of ticks after which a trade is safe): `no reading`, the count in the reading."""
    if state.side is None:
        return _no_trade()
    if state.ticks_held is None:
        return "no reading", NOT_CARRIED.format(what="the count of ticks held since the opening tick"), {}
    return "no reading", (f"a measure, not a saying: the trade has been held {state.ticks_held} ticks since its opening tick; the record has no number of "
                          "ticks after which a trade is safe, and no count is made a rule"), dict(ticks_held=state.ticks_held)


def _opened(state, what):
    """(tick, the reason it is missing or None)."""
    t = state.opened_tick if what == "start" else state.opened_before_tick
    if t is None:
        return None, NOT_CARRIED.format(what="the tick the trade opened at" if what == "start" else "the tick before the trade opened")
    return t, None


def _other_side_at_start(state):
    if state.side is None:
        return _no_trade()
    t, why = _opened(state, "start")
    if why:
        return "no reading", why, {}
    xo = state.flow(t, "exhaustion_20s")
    reading = dict(exhaustion_20s_at_the_start=xo)
    if _sign(xo) == -_me(state):
        return "stay", f"the 20-second line at the trade's start ({xo}) was on the other side from the trade: the record's longest tenth leaned this way", reading
    return "no reading", "the 20-second line at the trade's start was not on the other side from the trade", reading


def _both_against_at_start(state):
    if state.side is None:
        return _no_trade()
    t, why = _opened(state, "start")
    if why:
        return "no reading", why, {}
    xo, do = state.flow(t, "exhaustion_20s"), state.flow(t, "dipole_60s")
    reading = dict(exhaustion_20s_at_the_start=xo, dipole_60s_at_the_start=do)
    if _sign(xo) == -_me(state) and _sign(do) == -_me(state):
        return "stay", f"the line ({xo}) and the dipole ({do}) were both against the trade at its start: the record's trades of this kind went with the most ticks", reading
    return "no reading", "the line and the dipole were not both against the trade at its start", reading


def _dipole_against_at_start(state):
    if state.side is None:
        return _no_trade()
    t, why = _opened(state, "start")
    if why:
        return "no reading", why, {}
    xo, do = state.flow(t, "exhaustion_20s"), state.flow(t, "dipole_60s")
    reading = dict(dipole_60s_at_the_start=do, exhaustion_20s_at_the_start=xo)       # the line's side is carried: it adds little (10950)
    if _sign(do) == -_me(state):
        return "stay", f"the 60-second dipole at the trade's start ({do}) was against the trade: the record's trades of this kind went with more ticks before the end (the line at the start, {xo}, is in the reading)", reading
    return "no reading", "the dipole at the trade's start was not against the trade", reading


def _dipole_before_start(state):
    if state.side is None:
        return _no_trade()
    t, why = _opened(state, "before")
    if why:
        return "no reading", why, {}
    db = state.flow(t, "dipole_60s")
    reading = dict(dipole_60s_at_the_tick_before_the_start=db)
    if _sign(db) == -_me(state):
        return "stay", f"the 60-second dipole at the tick before the start ({db}) was against the trade: the record's lead leaned to the longest third by ticks", reading
    return "no reading", "the dipole at the tick before the start was not against the trade", reading


def _crossed_zero(state):
    """Crossed SINCE the start: the line has had the other sign at any tick from the opening tick to this one (carried as `line_signs_since_opening`)."""
    if state.side is None:
        return _no_trade()
    if state.tick is None:
        return _no_tick()
    t, why = _opened(state, "start")
    if why:
        return "no reading", why, {}
    if state.line_signs_since_opening is None:
        return "no reading", NOT_CARRIED.format(what="the signs the 20-second line has had since the opening tick"), {}
    xo, ex = state.flow(t, "exhaustion_20s"), _tick_line(state, "exhaustion_20s")
    reading = dict(exhaustion_20s_at_the_start=xo, exhaustion_20s=ex, signs_since_the_start=sorted(state.line_signs_since_opening))
    if _sign(xo) is not None and -_sign(xo) in state.line_signs_since_opening:
        return "stay", f"the 20-second line has been on the other side of zero since the start ({xo} at the start, {ex} now): the record's long trades were still open when it crossed", reading
    return "no reading", "the 20-second line has not been on the other side of zero since the trade's start", reading


def _no_origin(state):
    """None where the origin is carried; else the saying that says why it is not."""
    if state.origin_tick is not None:
        return None
    if state.opened_tick is None:
        return "no reading", NOT_CARRIED.format(what="the tick the trade opened at"), {}
    return "no reading", NOT_BEGUN, {}


def _hump_has_ended(state):
    if state.side is None:
        return _no_trade()
    if state.tick is None:
        return _no_tick()
    why = _no_origin(state)
    if why:
        return why
    reading = dict(origin_position_on_tape=state.origin_tick.position, hump_at_origin=state.hump_at_origin)
    if state.hump_at_origin is None:
        return "no reading", "no reading: no hump under way at the origin", reading
    end = state.hump_at_origin_ended_at
    if end is None:
        return "stay", "no read of the 20-second line since the origin is on another side: the hump under way at the origin goes on", reading
    reading["ended_at_read"] = dict(moment_received_ns=end["moment_received_ns"], position_on_tape=end["position_on_tape"], flow=end["flow"])
    return "close", "a read of the 20-second line since the origin is not on the origin's side: the hump under way at the origin has ended", reading


def _hold_state_has_ended(state):
    if state.side is None:
        return _no_trade()
    if state.tick is None:
        return _no_tick()
    why = _no_origin(state)
    if why:
        return why
    if state.hold_state_seen_since_origin is None:
        return "no reading", NOT_CARRIED.format(what="whether the hold state has held since the origin"), {}
    ex, dp = _tick_line(state, "exhaustion_20s"), _tick_line(state, "dipole_60s")
    holds = _sign(ex) == _me(state) and _sign(dp) == -_me(state)
    reading = dict(origin_position_on_tape=state.origin_tick.position, seen_since_the_origin=state.hold_state_seen_since_origin,
                   holds_at_this_tick=holds, exhaustion_20s=ex, dipole_60s=dp)
    if state.hold_state_seen_since_origin and not holds:
        return "close", "the hold state (the line with the trade, the dipole against) has held since the origin and does not hold at this tick", reading
    return "stay", "the hold state holds at this tick, or has not held since the origin", reading


def _other_side_of(rule):
    """The other side of a rule's start (his answer 3: the starts that lean against): up where the start is a sell, down where it is a buy."""
    def says(state):
        if state.signals_now is None:
            return "no reading", NOT_CARRIED.format(what="the journal's signal rows"), {}
        rows = [r for r in _signals(state, rule) if r.get("action") == "open"]
        sides = {r.get("side") for r in rows} - {None}
        reading = dict(rule=rule, starts=[dict(side=r.get("side"), trade_id=r.get("trade_id")) for r in rows])
        if not sides:
            return "no reading", f"no reading: no start of {rule} is among the signals this reading holds", reading
        if len(sides) > 1:
            return "no reading", f"no reading: starts of {rule} on both sides are among the signals this reading holds", reading
        side = next(iter(sides))
        word = {"buy": "down", "sell": "up"}[side]
        return word, f"a start of {rule} on the {side} side is among the signals this reading holds: the other side is {word}", reading
    says.__name__ = f"_other_side_of_{rule}"
    return says


_other_side_of_cl06, _other_side_of_cl15 = _other_side_of("CL06"), _other_side_of("CL15")


def _other_side_of_the_program(state):
    return "no reading", "no reading: the program's own trades are kept out of a packet by the known-at table", {}


# ----------------------------------------------------------------------------------------------- the entries (research pieces 12 to 23)
_SZ = ("rows.best_bid_size", "rows.best_ask_size")
_RUNS = (f"{QUOTE_RUNS}.bid_run_direction", f"{QUOTE_RUNS}.ask_run_direction")
_LINES = (f"{RESEARCH}.exhaustion_20s", f"{RESEARCH}.dipole_60s")
_PLAN = "claim registered before any outcome of the entry is seen; paper trading is where it is tested; valid is not proven"

_put("size_larger_at_the_best_quotes", "piece 12", ("entry",), _SZ,
     "the larger size at the best bid against the best ask leans the best bid's next change: bid larger, next change up 261,164 ticks and down 131,849 on trade day "
     "2023-10-02; ask larger, up 146,996 and down 235,354 (the same larger side on the other trade days in 17 of 18 first-depth groups; all six day pairs hold at depths one and two)",
     "up where the size at the best bid is larger than at the best ask, down where the ask's is larger, no reading where equal or empty; the sizes are carried in the reading",
     _size_larger, (DECISIONS, 10793, 10793, "with the ask's size larger, up at 146,996 and down at 235,354", "the main session"),
     "a price move up follows the best bid being the larger size, a move down the best ask being the larger",
     "the quote's next change after a tick with the bid larger is down as often as up, or the larger side differs from one trade day to the next")
_put("quote_run_goes_on_with_the_larger_size", "piece 13", ("entry",), _SZ + _RUNS,
     "a quote run in progress goes on rather than ends when the size at its own quote is the larger: best bid run up, bid larger went on at 66,538 and ended at 34,675, ask larger 81,173 and 162,570; "
     "best ask run down, ask larger 72,059 and 32,738, bid larger 86,342 and 169,977 (trade day 2023-10-02). The runs that open the spread mostly mark the step's own tick and are not read here",
     "up where the best bid's run is going up with the bid's size larger, down where the best ask's run is going down with the ask's size larger, no reading otherwise; both sizes and both run directions in the reading",
     _run_goes_on, (DECISIONS, 10796, 10796, "WHETHER A RUN IN PROGRESS GOES ON: best bid, run up: bid's size larger, went on at", "the main session"),
     "a run going the way of its own larger size goes on to another step more often than it ends",
     "such runs end as often as they go on, or they end more often on another trade day")
_BASE = ("THE RECORD (decisions 11253): the two quote-run direction words STAND FOR THE UPS UNDER THE EXHAUSTION-LINE BASE ONLY; for the downs by ticks they move nothing. "
         "This entry reads no exhaustion-line base and says so: it says the word at every tick, up or down, and is offered as an option to be tested (Greg, 2026-11-30)")
_put("bid_run_direction_word", "piece 14 (bid)", ("entry",), (_RUNS[0],),
     "the direction of the run of the best bid is a second piece under the exhaustion-line base: for the ups it moves 174 of 277, 49 of 133 and 51 of 114 on the three research trade days. " + _BASE,
     "up where the run of the best bid is going up, down where it is going down (the down is a widening beyond the record, kept as an option to test), no reading with no direction; no exhaustion-line base is read",
     _bid_word, (DECISIONS, 11253, 11253, "THE TWO QUOTE-RUN DIRECTION WORDS STAND FOR THE UPS UNDER THE EXHAUSTION-LINE BASE ONLY", "the main session"),
     "a price move up follows a best bid run going up where the 20-second line agrees (the record's ups under that base); the down is tested beside it, with no record that it moves anything",
     "the run's word moves no more of the trades than the base alone on another trade day, or it moves them the other way; or the down moves nothing, as the record says by ticks")
_put("ask_run_direction_word", "piece 14 (ask)", ("entry",), (_RUNS[1],),
     "the direction of the run of the best ask is the other quote-run direction word: for the ups it moves 170 of 277, 50 of 133 and 47 of 114 under the exhaustion-line base. " + _BASE,
     "up where the run of the best ask is going up, down where it is going down (the down is a widening beyond the record, kept as an option to test), no reading with no direction; no exhaustion-line base is read",
     _ask_word, (DECISIONS, 11253, 11253, "THE TWO QUOTE-RUN DIRECTION WORDS STAND FOR THE UPS UNDER THE EXHAUSTION-LINE BASE ONLY", "the main session"),
     "a price move up follows a best ask run going up where the 20-second line agrees (the record's ups under that base); the down is tested beside it, with no record that it moves anything",
     "the run's word moves no more of the trades than the base alone on another trade day, or it moves them the other way; or the down moves nothing, as the record says by ticks")
_put("step_with_the_20s_line_on_its_side", "piece 15 (basis of the lead O6a)", ("entry", "exit"), (f"{FACTS}.move", f"{FACTS}.fact", f"{FACTS}.direction") + (_LINES[0],),
     "at a step of a quote's run the 20-second line on the step's side goes with the move going on: the same way in all twelve cell-days; the 60-second dipole in eleven of twelve, less strongly. "
     "No stored column parts the two results at the step's own tick",
     "entry form: up or down where steps of a quote's run first known at this tick agree on one side and the 20-second line is on that side; exit form (a trade open): close where a quote's run steps against the trade with the line on the step's side, stay otherwise",
     _step_entry, (DECISIONS, 10550, 10550, "with the line on the step's side the move went on at more of the lines", "the main session"),
     "the move goes on from a step more often where the line is on the step's side than where it is not",
     "the move goes on as often with the line off the step's side as with it on, on another trade day or in a cell",
     says_as={"entry": _step_entry, "exit": _step_exit})
_put("line_with_the_trade_while_the_dipole_is_against", "piece 16 (hold)", ("hold",), _LINES,
     "hold while the 20-second line is on the trade's side and the dipole has not yet come round: at 50 ticks, ended / still open 6/88, 11/108, 7/78 (ups; the downs alike); the stored program ends its trades on turns of the same line, "
     "so the quote's next change is the test that is not circular",
     "stay where the 20-second line is with the trade and the 60-second dipole is against it, no reading otherwise; both lines in the reading",
     _line_with_dipole_against, (DECISIONS, 10962, 10962, "AT EVERY TICK OF AN OPEN TRADE, HOLD WHILE THE 20-SECOND LINE IS ON THE TRADE'S SIDE AND THE DIPOLE HAS NOT YET COME ROUND", "the main session"),
     "a trade in this state is still open at a later tick more often than the others, and the quote goes on its way",
     "trades in this state end as soon as the others at 50 and 100 ticks, or the quote's next change goes against the trade as often as with it")
_put("line_against_the_trade_once_the_dipole_is_with", "piece 16 (exit)", ("exit",), _LINES,
     "the line back against the trade once the dipole is with it is the sign it is over: at 200 ticks, ended / still open 19/9, 26/12, 18/8 (ups; the downs alike); at 400 ticks 12/2, 10/0, 16/1. "
     "The stored program ends its trades on turns of the same line, so the reading is also laid against what the quote did next",
     "close where the 20-second line is against the trade and the 60-second dipole is with it, stay where it is not, no reading with an empty line; both lines in the reading",
     _line_against_dipole_with, (DECISIONS, 10959, 10959, "THE LINE AGAINST THE TRADE WHILE THE DIPOLE IS WITH IT is where trades end", "the main session"),
     "a trade in this state ends soon after, and the quote's next change goes against the trade",
     "trades in this state go on as long as the others, or the quote goes on the trade's way after it")
_put("ticks_held_since_the_start", "piece 17 (a measure)", ("hold",), ("run.ticks_held_since_the_opening_tick",),
     "there is no number of ticks after which a trade is safe: half the trades end by 211 to 231 ticks; of those open at 50 ticks about five in six reach 100; at 800 about one in four reach 1,600. "
     "So no count is made a rule and the entry is a MEASURE handed to the deciders, not a saying",
     "no reading, always: the ticks held since the opening tick are carried in the reading (a measure, not a saying); no count of ticks is a rule",
     _ticks_held, (DECISIONS, 10955, 10955, "SAFE: half the trades end by 211 to 231 ticks; of those open at 50 ticks about five in six reach 100", "the main session"),
     "the count of ticks held, read with the other pieces, tells a decider something of how long the trade goes on; it says nothing alone",
     "the ticks held add nothing to the other pieces in telling how many more ticks the trade is held, on another trade day")
_put("line_on_the_other_side_at_the_start", "piece 19 (hold)", ("hold",), (_LINES[0], "run.opening_tick"),
     "where the 20-second line stood at a trade's start goes with how long it lasts: in the longest tenth of the trades the line was more often on the OTHER side (other/own: ups 49/36, 59/32, 52/30; downs 56/33, 65/29, 68/15), "
     "in the shortest tenth on the trade's own; the middle tenths are mixed",
     "stay where the line at the trade's opening tick was on the other side from the trade, no reading otherwise; the line at the start in the reading",
     _other_side_at_start, (DECISIONS, 10841, 10841, "in the longest tenth more often on the OTHER", "the main session"),
     "a trade begun with the line on the other side stays open longer than one begun with it on its own side",
     "such trades are no longer than the others on another trade day or by ticks and seconds alike")
_put("line_and_dipole_both_against_at_the_start", "piece 22 (hold)", ("hold",), _LINES + ("run.opening_tick",),
     "length in ticks with the line and the dipole: both against the trade at its start, shortest | middle | longest 91|95|120, 91|105|125, 79|70|103 (ups); the dipole's side holds in ticks, the line adds little once the tape's speed is taken out",
     "stay where the line and the dipole at the trade's opening tick were both against the trade, no reading otherwise; both in the reading",
     _both_against_at_start, (DECISIONS, 10950, 10950, "what stays is THE DIPOLE'S SIDE: against the trade goes with more ticks before the end", "the main session"),
     "a trade begun with the dipole against it is held more ticks than one begun with the dipole on its side",
     "the dipole's side at the start tells nothing of the ticks held on another trade day")
_put("dipole_against_at_the_start", "piece 22 (hold)", ("hold",), _LINES + ("run.opening_tick",),
     "length in ticks with the line and the dipole (both against the trade at its start: shortest | middle | longest 91|95|120, 91|105|125, 79|70|103, ups): the dipole's side holds in ticks and the line adds little once the tape's speed is taken out. "
     "This is the reading of O3c (the dipole against the trade, read NOW at an open trade, entry and hold) told by length and read AT THE TRADE'S OPENING TICK: the same dipole, read at the start; the line's side at the start is carried in the reading",
     "stay where the 60-second dipole at the trade's opening tick was against the trade, no reading otherwise; the line's value at the start is in the reading, not in the saying",
     _dipole_against_at_start, (DECISIONS, 10950, 10950, "what stays is THE DIPOLE'S SIDE: against the trade goes with more ticks before the end", "the main session"),
     "a trade begun with the dipole against it is held more ticks than one begun with the dipole on its side",
     "the dipole's side at the start tells nothing of the ticks held on another trade day")
_put("dipole_against_at_the_tick_before_the_start", "piece 23 (hold, a lead)", ("hold",), (_LINES[1], "run.tick_before_the_opening_tick"),
     "the 60-second dipole against the trade at the tick before its start leans to the longest third by ticks (longest | middle | shortest 324|285|247, 344|286|259, 311|269|230). The code reading of the pre-birth moments 2 to 4 is not "
     "checked (reviewer 471); the dipole's side at the tick before the start is not touched by that. A SECOND LEAD of the same record is not read by this entry: trades begun with the dipole on their side where the rule could be worked and said `not` end sooner (ups longest | middle | shortest 24|29|45, 19|26|52, 19|34|45)",
     "stay where the 60-second dipole at the tick before the opening tick was against the trade, no reading otherwise",
     _dipole_before_start, (DECISIONS, 11335, 11335, "the dipole against the trade at the tick before the start leans to the longest third", "the main session"),
     "a trade begun with the dipole against it at the tick before is held more ticks",
     "no lean to the longest third on another trade day, or the lean is the same for trades begun with the dipole on their side")
_put("line_has_crossed_zero_since_the_start", "piece 21 (hold)", ("hold",), (_LINES[0], "run.opening_tick", "run.line_signs_since_the_opening_tick"),
     "the long trades are the ones still open when the line crosses zero; the short ones end before it does: shortest third inside the same hump / later 204/80, 201/101, 189/78 (ups), longest 12/272, 25/277, 19/248. "
     "A hump seldom runs past 20 seconds, so a trade longer than that nearly has to outlast its hump",
     "stay where the 20-second line has had the other sign at any tick since the trade's opening tick (read from the signs it has had since, not from its sign now against its sign then), no reading otherwise; the line at the start and now in the reading",
     _crossed_zero, (DECISIONS, 10936, 10936, "THE LONG TRADES ARE THE ONES STILL OPEN WHEN THE LINE CROSSES ZERO", "the main session"),
     "a trade still open after the line has crossed zero is held longer than one that ended before it",
     "no difference in how long trades last after the line has crossed zero, on another trade day")


_ORIGIN = ("rows.ends_exchange_event", "run.opening_tick", "run.origin_tick")
_put("hump_of_the_line_has_ended", "N-20 hump_end", ("exit",), (f"{LINE_20S}.flow", f"{LINE_20S}.moment_received_ns") + _ORIGIN,
     "the hump of the 20-second line under way at the start's origin (the last row of the start's own exchange event) is the run of one side the start stood in; "
     "a read of the line on another side, zero and an empty read included, ends it, and a hump begun again on the same side is another hump. Read from the "
     "line's own reads, because a hump often ends between two ticks, when a trade leaves the 20 seconds. " + NEW_ONLY_FOR_PAPER,
     "close where the hump under way at the origin has ended, stay where it goes on, no reading before the origin or with no hump under way at the origin",
     _hump_has_ended, (RESEARCH_FILE, 845, 845, "AT THE END OF THE HUMP, with: a hump begun on a trade", "the main session"),
     "a trade closed where the hump it began in ends is closed while the move it stood in is over",
     "the quote goes on the trade's way after the hump under way at the origin has ended as often as against it")
_put("hold_state_has_ended", "N-20 hold_state_end", ("exit",), _LINES + _ORIGIN,
     "the hold state of piece 16 (the 20-second line with the trade while the 60-second dipole is against it) is what goes with a trade that goes on; once it has held "
     "since the start's origin and no longer holds, that reason to hold has gone. " + NEW_ONLY_FOR_PAPER,
     "close where the hold state has held at a tick since the origin and does not hold at this tick, stay where it holds or has not held, no reading before the origin",
     _hold_state_has_ended, (RESEARCH_FILE, 843, 843, "AT THE END OF THE HOLD STATE: with, CL10 up", "the main session"),
     "a trade closed where the hold state ends is closed near the end of the move",
     "the quote goes on the trade's way after the hold state has ended as often as against it")


_SIGNALS = ("journal.signal.rule", "journal.signal.action", "journal.signal.side")
_AGAINST = ("where a start leans against on all three research trade days, the other side of it is a start of its own, offered to the deciders and tested in paper "
            "trades. " + NEW_ONLY_FOR_PAPER)
_put("other_side_of_CL06_start", "the other side of CL06's start", ("entry",), _SIGNALS,
     "N-20 (g): CL06's starts lean against their own direction: in both directions at the end of the hump; at the end of the hold state only up is on record. " + _AGAINST,
     "up where a CL06 start among the signals is a sell, down where it is a buy, no reading with no such start or with both sides",
     _other_side_of_cl06, (RESEARCH_FILE, 844, 844, "AGAINST, CL06 up (1,459/753/2,125; 1,756/965/1,889; 1,451/630/2,328)", "the main session"),
     "the quote goes the way opposite to CL06's start to the ends N-20 counted", "the quote goes CL06's own way after its start as often as the other")
_put("other_side_of_CL15_start", "the other side of CL15's start", ("entry",), _SIGNALS,
     "N-20 (g): CL15's starts lean against their own direction: in both directions at the end of the hump; at the end of the hold state only up is on record. " + _AGAINST,
     "up where a CL15 start among the signals is a sell, down where it is a buy, no reading with no such start or with both sides",
     _other_side_of_cl15, (RESEARCH_FILE, 844, 845, "and CL15 up (722/252/1,012; 898/340/1,020; 767/236/1,300)", "the main session"),
     "the quote goes the way opposite to CL15's start to the ends N-20 counted", "the quote goes CL15's own way after its start as often as the other")
_put("other_side_of_the_programs_start", "the other side of the stored program's start", ("entry",), ("run.known_at_entry_of_the_programs_trades",),
     "N-20 (g): the stored program's own starts lean against its direction at the end of the hold state, of the hump, of each move and of its own trade; its "
     "trades are kept out of a packet by the known-at table, so the entry says no reading until that entry is changed, which is Greg's. " + _AGAINST,
     "no reading: the program's own trades are kept out of a packet by the known-at table",
     _other_side_of_the_program, (RESEARCH_FILE, 853, 853, "THE STORED PROGRAM'S OWN STARTS: AGAINST the program's direction", "the main session"),
     "once its start may be handed at its tick, the quote goes the way opposite to it", "the quote goes the program's own way after its start as often as the other")


# ----------------------------------------------------------------------------------------------- the 32 rules, from the rule files
def _rule_rows(platform):
    from tools.decider import research_rules_pieces as rp
    return rp.pieces_table(platform)


def _signals(state, rule):
    return [s for s in state.signals_now or [] if s.get("rule") == rule]


def _own_action(platform, rule):
    """The one action the engine journals when the rule itself FIRES: `open`, or for a manager its rule file's `when_confirmed` word."""
    import json
    return json.loads((Path(platform) / "paper_platform" / "rules" / f"{rule}.json").read_text(encoding="utf8")).get("when_confirmed") or "open"


def _opening_says(rule, kind, file_word, fires):
    word = {"entry": "opens", "hold": "keeps the trade open", "exit": "ends the trade"}.get(kind[0] if kind else "", "is not said to open or end a trade")

    def says(state):
        if state.signals_now is None:
            return "no reading", NOT_CARRIED.format(what="the journal's signal rows"), {}
        rows = [s for s in _signals(state, rule) if s.get("action") != "close"]
        # a firing is the rule's own action only; every other row stays in the reading under its own name and speaks for nothing
        sides = {s.get("side") for s in rows if s.get("action") == fires} - {None}
        reading = dict(rule=rule, signals=[dict(action=s.get("action"), side=s.get("side"), trade_id=s.get("trade_id")) for s in rows])
        if not kind:
            return "no reading", f"the rule file does not say whether {rule}'s opening keeps the trade open or ends it ({file_word}): what it journaled is in the reading", reading
        if kind == ("entry",):
            if len(sides) == 1:
                d = {"buy": "up", "sell": "down"}[next(iter(sides))]
                return d, f"{rule} fired in the signal rows this reading holds, on the {next(iter(sides))} side: its opening speaks for {d}", reading
            return "no reading", f"{rule} does not speak in the signal rows this reading holds" if not sides else f"{rule} fired on both sides in the signal rows this reading holds", reading
        if state.side is None:
            return _no_trade(reading)
        mine = "buy" if state.long else "sell"
        if kind == ("hold",):
            if mine in sides:
                return "stay", f"{rule} fired in the signal rows this reading holds on the trade's side: it keeps the trade open", reading
            return "no reading", f"{rule} does not speak on the trade's side in the signal rows this reading holds", reading
        if mine in sides:
            return "close", f"{rule} fired in the signal rows this reading holds on the trade's side: it ends the trade", reading
        return "stay", f"{rule} does not speak on the trade's side in the signal rows this reading holds", reading
    says.__name__ = f"_rule_{rule}_opening"
    return says


def _own_ending(platform, rule):
    """The action the engine journals when the rule's own trade ENDS, from its rule file: a manager whose firing is not itself an exit
    ends its own trade with `exit` (engine.manage, rulebook.management); every other rule with `close`."""
    import json
    spec = json.loads((Path(platform) / "paper_platform" / "rules" / f"{rule}.json").read_text(encoding="utf8"))
    return "exit" if spec.get("role") == "manager" and spec.get("when_confirmed") != "exit" else "close"


def _close_says(rule, has_close, ending):
    def says(state):
        if not has_close:
            return "no reading", f"{rule}'s file states no close condition", dict(rule=rule)
        if state.side is None:
            return _no_trade(dict(rule=rule))
        if state.question.get("rule") != rule:
            return "no reading", f"the open trade is a trade of {state.question.get('rule')}, not of {rule}", dict(rule=rule)
        if state.signals_now is None:
            return "no reading", NOT_CARRIED.format(what="the journal's signal rows"), dict(rule=rule)
        rows = [s for s in _signals(state, rule) if s.get("action") == ending and s.get("trade_id") == state.question.get("trade_id")]
        if rows:
            return "close", f"{rule}'s own written close is in the signal rows this reading holds, for this trade", dict(rule=rule, reason=rows[0].get("reason"))
        return "stay", f"{rule}'s own written close is not in the signal rows this reading holds", dict(rule=rule)
    says.__name__ = f"_rule_{rule}_close_says"
    return says


HELD = "(at a hold call: those written since the hold call before for the trade; at a start: those journaled at its tick up to the start's own)"
RULE_ALL = ("THE 32 RULES FIRE 44,220 TIMES on trade day 2023-10-02, 35,615 of them while a historic trade is open (decisions 11210-11218)",
            (DECISIONS, 11210, 11210, "THE 32 RULES FIRE 44,220 TIMES in the trade day", "the main session"))
# the research counted these rules on the three research trade days: kept as RECORD beside the entry, not as a gate
RULE_RECORD = {
    "CX03": ("CX03 DOES NOT STAND AS TOLD: told from the first order as moving 176 of 292 exceptions on 2023-10-02 (the downs), from the corrected outputs it moves 20 of 136, none on "
             "2023-10-03 (no lean in the base) and 15 of 139; it holds at 33, 20 and 35 trade starts of a trade day, a small piece that leans the same way on the other trade days; the "
             "platform's own table has it firing at no historic start (decisions 11255-11256, 11303)",
             [(DECISIONS, 11255, 11255, "CX03 DOES NOT STAND AS TOLD. Told from the first order", "the main session"),
              (DECISIONS, 11256, 11256, "each is a SMALL piece that leans the same way on the other trade days", "the main session")]),
    "CX04": ("CX04 holds at 16, 26 and 16 trade starts of a trade day (it moves 11, 4 and 7 for the ups), a small piece that leans the same way on the other trade days; the platform's own "
             "table has it firing at no historic start (decisions 11256, 11303)",
             [(DECISIONS, 11256, 11256, "each is a SMALL piece that leans the same way on the other trade days", "the main session")]),
    "CX11": ("CX11 is one of the only two hold pieces of the 32; a hold piece of the 32 is on the trade's side in 156, 163 and 168 trades of the three research trade days (decisions 11331-11334)",
             [(DECISIONS, 11331, 11331, "The 32 hold only two hold pieces (CX11, CX12)", "the main session")]),
    "CX12": ("CX12 is one of the only two hold pieces of the 32; a hold piece of the 32 is on the trade's side in 156, 163 and 168 trades of the three research trade days (decisions 11331-11334)",
             [(DECISIONS, 11331, 11331, "The 32 hold only two hold pieces (CX11, CX12)", "the main session")]),
}
for _r in ("CX13", "CX14"):
    RULE_RECORD[_r] = (f"{_r}: its reading has only the words `not` and `cannot`, and what the first order credited to it as a second piece was THE DIPOLE'S SIDE COUNTED A SECOND TIME (the "
                       "`cannot` reading withdrawn, decisions 11257-11259); the statement that CX13 and CX14 are not pieces was itself later withdrawn (11303-11304); the platform's own "
                       "table fires CX14 at 42 and CX13 at 41 historic starts",
                       [(DECISIONS, 11259, 11259, "THE DIPOLE'S SIDE COUNTED A SECOND TIME", "the main session"),
                        (DECISIONS, 11304, 11304, "WHAT IS WITHDRAWN: that CX13 and CX14 are not pieces", "the main session")])


def register_rules(platform=PLATFORM, into=None):
    """One entry for each rule's opening and each rule's close, kind from builder 470's table (the rule files' own words). `into`: the register to fill."""
    into = RULES if into is None else into
    sig = ("journal.signal.rule", "journal.signal.action", "journal.signal.side", "journal.signal.trade_id")
    made = {c: "paper_platform/session.py:418 and :1162 (`self.write(\"signal\", ...)`, the journal's signal row), carried to the tick as AtTick.signals_now" for c in sig}
    for r in _rule_rows(platform):
        if r["table_column"] == "armed":
            continue
        rule, opening = r["rule"], r["table_column"] == "fires"
        kind = {"entry": ("entry",), "hold": ("hold",), "exit": ("exit",)}.get(r["kind"], ())
        said = r["taken_from_the_file"]
        note = "" if kind else f"{r['kind']}: {said}"
        what = "opening" if opening else "close"
        name = f"rule_{rule}_{what}"
        beside = f" RECORD BESIDE THE ENTRY (not a gate): {RULE_ALL[0]}" + (f"; {RULE_RECORD[rule][0]}" if rule in RULE_RECORD else "")
        if opening:
            mech = (f"{rule}'s opening, kind {r['kind']} by its rule file's own words ({said}); built from paper_platform/rules/{rule}.json by "
                    "tools/decider/research_rules_pieces.py:66-93; 32 starting rules are things to build from")
            saying = ({"entry": "up or down where the rule fired on that side in the signal rows the reading holds " + HELD + " (buy up, sell down)",
                       "hold": "stay where the rule fired on the open trade's side in the signal rows the reading holds " + HELD,
                       "exit": "close where the rule fired on the open trade's side in the signal rows the reading holds " + HELD + ", stay where it did not"}[r["kind"]] if kind
                      else "no reading: the rule file does not say whether the opening keeps the trade open or ends it; the firing is carried in the reading")
            fires = _own_action(platform, rule)
            says = _opening_says(rule, kind, said, fires)
            mech += f" A FIRING is a journal signal row of the rule with its own action `{fires}`; its other rows are carried and speak for nothing."
            reads = sig[:3]
        else:
            mech = (f"{rule}'s own written close, kind {r['kind']} by its rule file's own words ({said}); built from paper_platform/rules/{rule}.json by "
                    "tools/decider/research_rules_pieces.py:66-93" + ("" if kind else "; not said in its file: the file states no close condition"))
            saying = ("close where the signal rows the reading holds " + HELD + " hold the rule's close for the open trade of this rule, stay where they do not, no reading for a trade of another rule"
                      if kind else "no reading: the rule file states no close condition")
            ending = _own_ending(platform, rule)
            says = _close_says(rule, bool(kind), ending)
            mech += f" ITS ENDING is a journal signal row of the rule for the trade with the action `{ending}`."
            reads = (sig[0], sig[1], sig[3])
        mech += beside
        register(Option(name=name, label=f"{rule} {what}", reads=reads, mechanism=mech,
                        code=f"paper_platform/rules/{rule}.json via tools/decider/research_rules_pieces.py:66-93; saying tools/decider/closing_pieces.py (_opening_says, _close_says)",
                        says=says, kind=kind, kind_note=note, saying=saying, columns_made_by={c: made[c] for c in reads}), into=into)
    return into


# ----------------------------------------------------------------------------------------------- reading
def _reading(o, says, reason, reading, kind, state=None):
    if state is not None and state.opening_of_parent is not None and any(c.startswith("run.") for c in o.reads):
        reading = dict(reading, opening_tick_is_the_parent_trades=state.opening_of_parent)
    return dict(name=o.name, label=o.label, kind=list(o.kind), says=says, reason=reason, read=list(o.reads), reading=reading, said_as=kind)


def sayings(o):
    """kind -> the saying function of one entry."""
    return dict(o.says_as) if o.says_as else ({o.kind[0]: o.says} if o.kind else {"": o.says})


def read_pieces(state, rules=False):
    """Every piece's saying at this tick, in register order (the entry's first kind's saying): [dict(name, label, kind, says, reason, read, reading)].
    `rules=True` adds the rule entries (the 32 rules' openings and closes) after them."""
    regs = [PIECES] + ([RULES if RULES else register_rules()] if rules else [])
    out = []
    for reg in regs:
        for o in reg.values():
            s, why, reading = o.says(state)
            first = o.kind[0] if o.kind else ""
            assert why and (s in co.SAYS_BY_KIND[first] if first else s == "no reading"), (o.name, s)
            out.append(_reading(o, s, why, reading, first, state))
    return out


def read_by_kind(state, kind, rules=False, thirteen=True):
    """The readings of the entries that serve `kind` ("entry", "hold" or "exit"), each in that kind's own saying. The 13 of the register say what
    `read_all` says (close, stay, no reading) whatever their kind; the pieces say in the kind's words. `thirteen=False` leaves the 13 out (they need
    the platform's hold-call readings in the question)."""
    assert kind in KINDS
    out = []
    for o in (co.REGISTER.values() if thirteen else ()):
        if kind in o.kind:
            s, why, reading = o.says(state)
            out.append(_reading(o, s, why, reading, kind, state))
    regs = [PIECES] + ([RULES if RULES else register_rules()] if rules else [])
    for reg in regs:
        for o in reg.values():
            f = sayings(o).get(kind)
            if f is not None and kind in o.kind:
                s, why, reading = f(state)
                assert why and s in co.SAYS_BY_KIND[kind], (o.name, s)
                out.append(_reading(o, s, why, reading, kind, state))
    return out


def read_forms(state):
    """WHAT A HOLD CALL READS BESIDE THE 13: (the exit and the hold form of every piece and every rule entry, each under a name of its own,
    `<name> (exit)` and `<name> (hold)`; the entry forms). The platform takes only close, stay or no reading and no name twice, so the entry
    forms, which say up or down, are recorded apart and are never among the options. A piece of two kinds is read in each of its forms."""
    options = [dict(e, name=f"{e['name']} ({kind})") for kind in ("exit", "hold") for e in read_by_kind(state, kind, rules=True, thirteen=False)]
    return options, read_by_kind(state, "entry", rules=True, thirteen=False)


def exit_option_names(platform=None):
    """The names an exit may be picked by: the 13 of the register and every exit form of a piece or a rule entry, as the options list holds them."""
    rules = load_rules(platform)
    return list(co.REGISTER) + [f"{n} (exit)" for reg in (PIECES, rules) for n, o in reg.items() if "exit" in o.kind]


def load_rules(platform=None):
    """The 32 rules' entries, made once from the rule files of the platform the run loaded."""
    if not RULES:
        if platform is None:
            import paper_platform
            platform = Path(paper_platform.__file__).resolve().parents[1]
        register_rules(platform)
    return RULES


# ----------------------------------------------------------------------------------------------- none dropped in silence
def _line(piece, what, entries=(), why_not=""):
    return dict(piece=piece, what=what, entries=list(entries), why_not=why_not)


NOT_COLUMN = "no column known at its tick holds it: needs "
QUESTION = "a question with no reading on record"
_RULE_NAMES = [f"rule_{r}_{w}" for r in [f"CL{n:02d}" for n in range(1, 18)] + [f"CX{n:02d}" for n in range(1, 16)] for w in ("opening", "close")]

TABLE = [
    _line("12", "larger size at the best bid against the best ask, against the quote's next change (first depth; the second depth is a joint reading of two columns, the book picture's sizes by level, not read here)", ["size_larger_at_the_best_quotes"]),
    _line("13", "a quote run in progress goes on or ends, by the larger size", ["quote_run_goes_on_with_the_larger_size"]),
    _line("14", "the quote runs' direction words", ["bid_run_direction_word", "ask_run_direction_word"]),
    _line("15", "step-line read of the 20-second line at the step (basis of the lead O6a)", ["step_with_the_20s_line_on_its_side"]),
    _line("16", "the exhaustion line with the trade while the dipole is against it (hold); the line back against once the dipole is with it (exit)",
          ["line_with_the_trade_while_the_dipole_is_against", "line_against_the_trade_once_the_dipole_is_with"]),
    _line("17", "ticks held, no safe count: entered as a MEASURE handed to the deciders (it says `no reading`, the ticks held in its reading), not a saying; no count made a rule", ["ticks_held_since_the_start"]),
    _line("18", "exhaustion shapes in four groups", why_not="a classification made afterwards: the four groups (up or down, shortest or longest extremes) are cut by the trade's length, known only at its end"),
    _line("19", "the line's side at the start by length tenth (the hold form; the tenth is known only afterwards, so the entry form names no side)", ["line_on_the_other_side_at_the_start"]),
    _line("20", "early movement of the line over the first ten reads (calm, middle, moving), with line and dipole both against",
          why_not=NOT_COLUMN + "the line's first ten reads after the trade's start carried to the tick, and a cut between calm, middle and moving, which is a place among all trades (no figure is on record and none is invented)"),
    _line("21", "a trade ends inside the hump it began in", ["line_has_crossed_zero_since_the_start"]),
    _line("22", "length in ticks with the line and the dipole: two entries, offered side by side, neither over the other (both against the trade at its start; the dipole against at its start, the line in its reading)", ["line_and_dipole_both_against_at_the_start", "dipole_against_at_the_start"]),
    _line("23", "pre-birth lead: the dipole against at the tick before the start (the entry reads this lead); a SECOND LEAD, trades begun with the dipole on their side where the rule could be worked and said `not` end sooner (ups longest | middle | shortest 24|29|45, 19|26|52, 19|34|45), is not read: it needs the rule's `not` or `cannot` word at the start, which no stored column holds at its tick and whose code reading is not checked", ["dipole_against_at_the_tick_before_the_start"]),
    _line("24", "the whole 32 list by kind (entry, hold, exit)", _RULE_NAMES),
    _line("25", "CX03 and CX04 (re-entry after a pullback; entry pieces)", ["rule_CX03_opening", "rule_CX04_opening", "rule_CX03_close", "rule_CX04_close"]),
    _line("26", "CX13 and CX14 (withdrawn as pieces of their own; kind not said in their files)", ["rule_CX13_opening", "rule_CX14_opening", "rule_CX13_close", "rule_CX14_close"]),
    _line("27", "lead-in categories (the next fill ended the trade; the other side within the 30-second wait; the wait ran out)",
          why_not="a classification made afterwards: how each trade ended is known at its end, and two of the three rest on the 30-second wait carried from the crypto work"),
    _line("28", "tape speed (seconds per tick; trades in the last 20 seconds)",
          why_not="a measure, not a piece: used as a base in pieces 16, 20 and 22; no per-tick column of the stored layers holds it at its tick (the 20-second flow sits on the step lines only)"),
]
TABLE.append(_line("A4", "N-20's two ends counted from the origin: the end of the hump under way there, and the end of the hold state", ["hump_of_the_line_has_ended", "hold_state_has_ended"]))
TABLE.append(_line("A6", "the other side of a start that leans against: CL06's, CL15's and the stored program's (no reading until the known-at table hands its starts)",
                   ["other_side_of_CL06_start", "other_side_of_CL15_start", "other_side_of_the_programs_start"]))
FRL_13 = ("the stacked-pair question and the pre-birth question (flow, momentum, dipole, exhaustion; 60 seconds before the start; the trade before and its tail); "
          "its dipole part is piece 23, the other parts have no reading on record")
for _n, _what in (
        (1, "the crypto operator (info_dipole): a question, not a reading"), (2, "the information ratio"), (3, "the moves' middle steps and pre-birth"),
        (4, "whether large moves come back (the stored figure is one tick back)"), (5, "orders at every level"), (6, "steps in one exchange event"),
        (7, "the one-step trade leg"), (8, "outside figures"), (9, "time of day"), (10, "the native's record"),
        (11, "the crypto divergence read before an entry (lean against drift); not built for natural gas; an entry question"),
        (12, "the five-step process"), (13, FRL_13), (14, "the best quotes as graphs"), (15, "a brief dip through zero"), (16, "the full every-tick workbooks"),
        (17, "the crypto and ng program's own trades (observation only)"), (18, "steps in one event"),
        (19, "a better quote stepping in front (the count is stored, the mechanism is not understood)"), (20, "orders of the standing best level")):
    if _n == 13:
        TABLE.append(_line("FRL 13", _what, ["dipole_against_at_the_tick_before_the_start"]))
    else:
        TABLE.append(_line(f"FRL {_n}", _what, why_not=f"{QUESTION}: {_what}"))


# ----------------------------------------------------------------------------------------------- the claims
def _rule_quote(platform, rule):
    """Words of the rule's own file for the claim's ground: its title, or where that is under six words, the first line of its text that has six
    (up to twelve words, one line of the specification, no quotation mark or escape in them)."""
    import json
    import re
    spec = json.load(open(Path(platform) / "paper_platform" / "rules" / f"{rule}.json"))["specification"].split("\n")
    title = spec[0].lstrip("# ")
    for sep in (" · ", ". "):
        if sep in title:
            title = title.split(sep, 1)[1]
            break
    for text in [title] + [re.sub(r"^[-*\s]+", "", x) for x in spec[1:]]:
        words = text.strip().split()
        if len(words) >= 6 and not re.search(r"[\"\\]", " ".join(words[:12])):
            return " ".join(words[:12])
    raise ValueError(f"{rule}: no line of its specification holds six plain words")


def claims(platform=PLATFORM, code_commit="", artifact_sha256="", rule_commit="", run=489):
    """One claim for each new entry (the pieces and the rules'), for `python3 -m tools.kgraph.defend register --claim-file ...`, written before any outcome of the
    entry is seen. [dict(entry, reads, claim)]; the claim is the claim file's JSON object."""
    regs = dict(PIECES)
    if not RULES:
        register_rules(platform)
    regs.update(RULES)
    out = []
    for name, o in regs.items():
        rec = RECORD.get(name)
        if rec:
            lines, a, b, quote, said = (lambda r: (r[0], r[1], r[2], r[3], r[4]))(rec["record"])
            rests = [dict(kind="cited", repo="markets-data", path=lines, line_start=a, line_end=b, quote=quote, said_by=said)]
            seen = dict(outcome_seen=True, what="the research's own counts on the three research trade days are on record in the cited line (the reading it was found on); no paper outcome of this entry has been seen, none exists")
            predicts, false_if = rec["predicts"], rec["false_if"]
        else:
            rule = name.split("_")[1]
            rests = [dict(kind="rule", rule_id=rule, commit=rule_commit or "0" * 40, quote=_rule_quote(platform, rule))]
            for ln in [RULE_ALL[1]] + list(RULE_RECORD.get(rule, ("", []))[1]):
                rests.append(dict(kind="cited", repo="markets-data", path=ln[0], line_start=ln[1], line_end=ln[2], quote=ln[3], said_by=ln[4]))
            seen = dict(outcome_seen=True, what="the research counted the rules' firings on the three research trade days (cited lines; for CX03, CX04, CX11, CX12, CX13 and CX14 the counts "
                                                "and their status are in the entry's mechanism, as record and not as a gate); no paper outcome of this entry has been seen, none exists")
            predicts = f"the entry says what {rule}'s own file says: its opening or its close, read from the journal's signal rows the reading holds " + HELD
            false_if = (f"the reading holds the rule's own action (opening) or its close for the trade (close) of {rule} at a tick where the entry does not say what that row calls for, "
                        "or the entry says up, down or close with no such row")
        claim = dict(
            claim_key=f"ticket50:entry:{name}",
            hypothesis=f"The entry {name} ({o.label}, kind {', '.join(o.kind) or 'not said: ' + o.kind_note}) gives, at a tick, the saying its columns call for.",
            exact_claim=f"The entry {name} reads {', '.join(o.reads)} at the tick, and says: {o.saying}. {predicts}.",
            scope="the natural gas tape, trade days 2023-10-02, 2023-10-03 and 2023-10-17 as the research read them; gross; PROVISIONAL; the entry is offered to the deciders, "
                  "paper trading is where it is tested, and no count of the record is a gate",
            mechanism=o.mechanism,
            alternatives=["the reading marks the program's own rule for where a trade starts or ends (the stored program acts on turns of the same line), not the market's next move",
                          "the reading marks the tape's speed (a slow tape makes trades long in seconds and the line jump), not the piece itself"],
            falsifiers=[dict(observation=false_if, record="the paper decision journal's hold calls and signal rows, each entry's saying laid beside the quote's next change on the same ticks (paper run, on Greg's go)"),
                        dict(observation="the entry names a column known only afterwards, or says anything at a tick from a value received after it",
                             record="the check file tests/agent_program/test_closing_options.py and the known-at table tools/kgraph/known_at.py")],
            artifact_repo="Markets", artifact_path="tools/decider/closing_pieces.py", code_commit=code_commit or "0" * 40,
            artifact_sha256=artifact_sha256 or "0" * 64,
            data_manifest_hashes={"none": "no stored data file is read by the claim itself; it is about what the entry says at a tick from columns of the daily files known at that tick"},
            outcome_visibility=seen, inference=False, rests_on=rests, proposer=f"builder run {run}")
        out.append(dict(entry=name, reads=list(o.reads), claim=claim))
    return out


# ----------------------------------------------------------------------------------------------- the kept command (W1)
CODE_FILES = ("tools/decider/closing_pieces.py", "tools/decider/closing_options.py")
RULES_DIR = "paper_platform/rules"       # the platform's rule files, which `_rule_quote` reads from the working tree


def claims_file_name(run) -> str:
    """The claims file's name follows the run it is registered under: run:0489 -> claims-ticket50-run489.json (reviewer 913, N7)."""
    return f"claims-ticket50-run{str(run).split(':')[-1].lstrip('0') or '0'}.json"


def _git(repo, *args) -> str:
    import subprocess
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def register_claims(data, platform, run, out, graph_dir=None, checkout=None, say=print, entries=None) -> dict:
    """Build `claims()` at the code commit of `checkout` (default: the checkout this module is run from) and register each with the graph's own
    registration (`tools.kgraph.defend.register`). Refuses (ValueError, nothing written) a checkout with uncommitted changes to closing_pieces.py or
    closing_options.py, and a `run` that is not an AgentRun of the graph (this command never writes a run node: on the real graph run 489 comes from
    `python3 -m tools.kgraph.ingest_agent_runs`). Also refuses a platform checkout with uncommitted changes under paper_platform/rules (the rule files are quoted from the working tree and stamped
    with the platform's HEAD). Writes into `out` the claims file `claims-ticket50-run<N>.json` (N from `run`), the claim files and one line a claim
    of the tool's output (`register-output.jsonl`). Returns the counts: registered, revised, unchanged, refused.
    `entries`: the names to register (None: every entry). THE PROPOSER IS THIS RUN's own number, so no claim is credited to another run.
    A name that is not an entry refuses the whole call, nothing written."""
    import hashlib
    import json
    from tools.kgraph import schema
    from tools.kgraph.defend import register
    from tools.kgraph.extract import repo_dirs
    from tools.kgraph.store import GraphStore
    here = Path(checkout) if checkout else Path(__file__).resolve().parents[2]
    dirty = _git(here, "status", "--porcelain", "--", *CODE_FILES).strip()
    if dirty:
        raise ValueError(f"the checkout {here} has uncommitted changes to {', '.join(CODE_FILES)}: commit them first\n{dirty}")
    dirty_platform = _git(platform, "status", "--porcelain", "--", RULES_DIR).strip()
    if dirty_platform:       # the rule files are quoted from the working tree and stamped with the platform's HEAD: both must be the same
        raise ValueError(f"the platform checkout {platform} has uncommitted changes under {RULES_DIR}: commit them first\n{dirty_platform}")
    commit = _git(here, "rev-parse", "HEAD").strip()
    sha = hashlib.sha256(__import__("subprocess").run(["git", "-C", str(here), "show", f"{commit}:{CODE_FILES[0]}"], check=True, capture_output=True).stdout).hexdigest()
    store = GraphStore(data, graph_dir=graph_dir)
    node = store.node(run)
    if not (node and node["type"] == "AgentRun"):
        raise ValueError(f"{run} is not an AgentRun of the graph: it is not written here; load it first (python3 -m tools.kgraph.ingest_agent_runs)")
    platform_commit = _git(platform, "rev-parse", "HEAD").strip()
    say(f"stamping code commit {commit}, {CODE_FILES[0]} sha256 {sha}, platform commit {platform_commit}")
    made = claims(platform, code_commit=commit, artifact_sha256=sha, rule_commit=platform_commit, run=str(run).split(":")[-1].lstrip("0") or "0")
    if entries is not None:
        unknown = sorted(set(entries) - {c["entry"] for c in made})
        if unknown:
            raise ValueError(f"no entry is named {', '.join(unknown)}")
        made = [c for c in made if c["entry"] in set(entries)]
    out = Path(out)
    (out / "claim-files").mkdir(parents=True, exist_ok=True)
    (out / claims_file_name(run)).write_text(json.dumps(made, indent=1))
    dirs = repo_dirs(Path(data), str(here), str(platform))
    counts = dict(registered=0, revised=0, unchanged=0, refused=0)
    with open(out / "register-output.jsonl", "w") as log:
        for c in made:
            f = out / "claim-files" / f"{c['entry']}.json"
            f.write_text(json.dumps(c["claim"], indent=1))
            try:
                r = register(store, f, run, dirs)
            except schema.Refused as e:
                counts["refused"] += 1
                log.write(json.dumps(dict(entry=c["entry"], refused=str(e))) + "\n")
                continue
            kind = "registered" if r.get("new") and not r.get("revised") else "revised" if r.get("revised") else "unchanged"
            counts[kind] += 1
            log.write(json.dumps(dict(entry=c["entry"], result=r)) + "\n")
    say(" ".join(f"{k} {v}" for k, v in counts.items()))
    return counts


def main(argv=None) -> int:
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="the options register's pieces: their claims")
    sub = ap.add_subparsers(dest="verb", required=True)
    rc = sub.add_parser("register-claims", help="register the claim of every new entry with the graph's own registration")
    rc.add_argument("--data", required=True, help="a markets-data checkout")
    rc.add_argument("--graph-dir", help="a scratch graph (the real graph is written when this is left out)")
    rc.add_argument("--run", required=True, help="an AgentRun of the graph, for example run:0489")
    rc.add_argument("--platform", default=str(PLATFORM), help="a paper-trading-platform checkout")
    rc.add_argument("--out", required=True, help="a folder for the claims file and the tool's output")
    rc.add_argument("--entries", nargs="+", help="the entries to register, by name (left out: every entry)")
    a = ap.parse_args(argv)
    try:
        counts = register_claims(a.data, a.platform, a.run, a.out, a.graph_dir, entries=a.entries)
    except ValueError as e:
        print(f"refused, nothing written: {e}", file=sys.stderr)
        return 2
    return 1 if counts["refused"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
