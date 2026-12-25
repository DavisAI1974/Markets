"""THE DECIDERS AT THE TICK (tickets 40, 41, 05). Added to the platform's own session by `tools.decider.paper_from_rows`.

AT EVERY TICK of the run (every row the rows gate passes, the warm-up before 18:30 included, marked) the decider is handed:
the tick's row through the known-at table (`tools.decider.feed_rows.Walk`: the row's at-tick columns, each column file's row,
the fact rows known since the tick before; what the table keeps `afterwards` or `out` is never handed; nothing cut), the
venue's own paper position (paper_execution RuleVenue.inventory), and the journal rows written since the tick before. Its
answer is read from those rows: nothing; open (naming the rule); stay; close (naming the rule). One line of ticks.jsonl for
every tick, the whole tick timed (the row's read and join, the book, the venue, the rules, the decider).

AT A RULE'S OPENING SIGNAL the platform asks its decider at its own hook (session.py `_ask_decider`); the answer is the second
decider's own program, `tools/decider/programs/decider_v2.decide`, NOT CHANGED. Its packet is made here from the stored row and
the rows before it: each `state:` line carries the row's own known time (its received nanosecond); no line's text is cut and no
budget is applied (signal_packet.py's 110-character cut and token budget are not used). A skip places no order, a take lets the
platform place it (session.py `record`). The guard is the fingerprint of the stored row the question names.

A signal fired by a timer between two rows has no row at its own moment: it is handed the LAST ROW BEFORE IT, marked, and
counted; the program as it stands answers that it cannot read it.

HIS "A": three counts are written beside every signal's answer, from what the program was handed (the program untouched):
  earlier_read: decider_v2.py:283, `type(t) is not int or type(tick) is not int or t > tick` on the `state:before` line's own
                `known_at_ns`. Tests only that the line holds a whole-number time not after the signal's tick. The line's time is
                handed as the signal's tick (decider_v2.py:168 skips any state line whose time is not the signal's tick), so the
                earlier read has no time of its own as the program sees it; the read's own time rides in the line's text.
  book_fallback: decider_v2.py:310, in `_book_size`: when there is no `state:book:<side>:1` line it takes
                `packet.state.book[side][0].size` with no check of the level or the price. Counted per side: whether the
                program was handed no such line and a `state` it would fall back on, and whether the line's price equals the
                signal's own quote (a check the program never makes).
  width_as_text: decider_v2.py:292, `str(flow_lines.exhaustion.width_s) == "20"`, and :288, `width_s` of the `state:exhaustion`
                line, compared as the TEXT of the line. Counts the widths handed as anything but line text (a `flow_lines`
                entry, a `state.inputs...exhaustion.width` number): this packet hands none.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import time
from pathlib import Path

from tools.decider import feed_rows as fr
from tools.decider import closing_options as co
from tools.decider import closing_pieces as cp
from tools.decider import row_feed as rf
from tools.decider.programs import decider_v2
from tools.decider.programs import decider_take_where_readable
from tools.kgraph import known_at as ka
from tools.kgraph import signal_packet as sp

BY = "decider_v2 from the stored rows"
# THE DECIDER PROGRAMS, chosen by name (D2); the first is the default. Each is one function `decide(packet)`.
PROGRAMS = {"decider_v2": decider_v2, decider_take_where_readable.NAME: decider_take_where_readable}
DEFAULT_PROGRAM = "decider_v2"


def program_named(name):
    """The program module of this name; anything else is refused when the run is set up."""
    if name not in PROGRAMS:
        raise ValueError(f"no decider program is named {name!r}: the programs are {', '.join(PROGRAMS)}")
    return PROGRAMS[name]
RESEARCH = "calc-research_columns"
FLOW = "calc-flow_peak"                       # the size bought and sold in the last 20 seconds at every tick (root/calcs/flow_peak.py:33-35)
SIZE_COLUMNS = ("flow_bought_20s", "flow_sold_20s")
WORDS = ("few", "middle", "many")             # by thirds of the starts of the kind and direction so far (research_combine.third_of's places)
LINE_READS = "crypto-ng-tick-line-20s"      # the 20-second line's own reads (kind moment), handed at the tick by the walk
ROWS_USED = ("best_bid", "best_ask", "best_bid_size", "best_bid_orders", "best_ask_size", "best_ask_orders", "price", "side", "action")


class AlignmentError(RuntimeError):
    pass


def fingerprint(row: dict) -> str:
    """The fingerprint of a stored row: sha256 of its book columns (place, both times, action, side, price, size, order number,
    flags, sequence, best bid and offer, the raw file's own fingerprint and the label), canonical JSON."""
    return hashlib.sha256(json.dumps({c: row[c] for c in rf.BOOK_COLUMNS}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _v(x):
    return "null" if x is None else json.dumps(x, sort_keys=True, ensure_ascii=False)


def _flow(tick, column, width_s):
    value = (tick.per_tick.get(RESEARCH) or [{}])[0].get(column)
    return value, f"{'exhaustion' if column.startswith('exh') else 'dipole'}; value={'empty' if value is None else _v(value)}; width_s={width_s}"


def state_lines(tick, before_tick, marked=None):
    """The `state:` lines of one stored row, each with the row's own known time (its received nanosecond). `before_tick` is the
    tick before it (the earlier read of the lines), or None."""
    known = tick.received_ns
    out = []

    def add(src, body):
        line = {"section": "data_at_signal", "text": f"{src} | {body}", "source": src, "sequence": None, "run": None,
                "known_at_ns": known, "basis": "the stored row's own received nanosecond", "row_kind": "state"}
        if marked:
            line["marked"] = marked
        out.append(line)
    dipole, dipole_text = _flow(tick, "dipole_60s", 60)
    exhaustion, exhaustion_text = _flow(tick, "exhaustion_20s", 20)
    add("state:dipole", dipole_text)
    add("state:exhaustion", exhaustion_text)
    r = tick.row
    add("state:tick", f"bid={_v(r['best_bid'])}; ask={_v(r['best_ask'])}; trade={_v(r['price'] if r['action'] == 'T' else None)}; "
                      f"price={_v(r['price'])}; aggressor={_v(r['side'])}; action={_v(r['action'])}")
    if before_tick is not None:
        before = (before_tick.per_tick.get(RESEARCH) or [{}])[0]
        add("state:before", f"dipole_before={_v(before.get('dipole_60s'))}; exhaustion_before={_v(before.get('exhaustion_20s'))}; "
                            f"read_at_ns={before_tick.received_ns}")
    for side in ("bid", "ask"):
        add(f"state:book:{side}:1", f"side={side}; level=1; price={_v(r[f'best_{side}'])}; size={_v(r[f'best_{side}_size'])}; "
                                    f"orders={_v(r[f'best_{side}_orders'])}")
    return out


def build_packet(sig_row, prior_rows, run, tick, before_tick, marked=None):
    """The packet decider_v2.decide reads: the signal's own journal line, every earlier journal line of the run (signal, paper
    order, fill; the same rule's in `same_rule`), and the state lines of the stored row. Nothing is cut."""
    sl = sp.row_line(sig_row, run)
    sl["section"] = "signal"
    lines = [sl]
    if marked:
        sl["marked"] = marked
    for r in prior_rows:
        if r["kind"] in sp.ROW_FIELDS and r["sequence"] < sig_row["sequence"]:
            line = sp.row_line(r, run)
            line["section"] = "same_rule" if r.get("rule") == sig_row.get("rule") else "other_rules"
            lines.append(line)
    lines += state_lines(tick, before_tick, marked)
    packet = {"lines": lines, "rule": sig_row.get("rule")}
    if marked:
        packet["marked"] = marked
    return packet


def three_counts(packet, tick_ns):
    """HIS "A": the three counts, from the packet the program was handed (see the module's words)."""
    by_id = {l["source"]: l for l in packet["lines"]}
    before = by_id.get("state:before")
    t = before.get("known_at_ns") if before else None
    sig = next((l for l in packet["lines"] if l.get("section") == "signal"), {})
    f = decider_v2._fields(sig.get("text", ""))
    quote = dict(bid=decider_v2._int(f.get("bid")), ask=decider_v2._int(f.get("ask")))
    flow = packet.get("flow_lines")
    state = packet.get("state")
    return dict(
        earlier_read=dict(line_handed=before is not None, time_a_whole_number=type(t) is int,
                          time_not_after_the_signals_tick=type(t) is int and t <= tick_ns,
                          time_is_its_own=type(t) is int and t != tick_ns,
                          own_time_in_text=decider_v2._fields(before["text"]).get("read_at_ns") if before else None),
        book_fallback={side: dict(fell_back=f"state:book:{side}:1" not in by_id and isinstance(state, dict)
                                  and isinstance(state.get("book"), dict) and bool(state["book"].get(side)),
                                  line_handed=f"state:book:{side}:1" in by_id,
                                  line_price_equals_signal_quote=(decider_v2._int(decider_v2._fields(by_id[f"state:book:{side}:1"]["text"]).get("price"))
                                                                  == quote[side]) if f"state:book:{side}:1" in by_id else None)
                       for side in ("bid", "ask")},
        width_as_text=dict(widths_handed_as_line_text=sum(1 for i in ("state:exhaustion", "state:dipole") if i in by_id),
                           widths_handed_as_anything_else=int(isinstance(flow, dict)) + int(isinstance(state, dict))),
    )


def check_packet(packet, sig_row, tick_ns, timer):
    """Nothing known afterwards: every line's time is not after the signal's tick (a timer's: the signal's own moment); every
    journal line's sequence is below the signal's; every state line carries the row's own time. Returns the problems."""
    problems = []
    moment = sig_row["received"]
    for l in packet["lines"]:
        t = l.get("known_at_ns")
        if type(t) is not int or t > moment:
            problems.append(f"{l['source']}: known at {t}, after the signal's moment {moment}")
        if l.get("row_kind") == "state" and t != tick_ns:
            problems.append(f"{l['source']}: not the row's own time {tick_ns}")
        if l.get("section") != "signal" and l.get("sequence") is not None and l["sequence"] >= sig_row["sequence"]:
            problems.append(f"{l['source']}: not before the signal's sequence")
    return problems


_KINDS: dict = {}


def columns_in_packet_kind(layer, columns):
    """Every column named by this build is one the known-at table hands (kind in IN_PACKET): proved with the table."""
    for c in columns:
        _KINDS.setdefault((layer, c), ka.resolve(layer, [c])[c]["kind"])
        if _KINDS[(layer, c)] not in ka.IN_PACKET:
            raise AlignmentError(f"{layer}.{c} is kept {_KINDS[(layer, c)]}: it is never handed")
    return {c: _KINDS[(layer, c)] for c in columns}


def reading_key(question, row):
    """The key of the readings kept for a call: the trade, the call's own received time AND THE PLACE of the message the call is
    asked at (several messages may carry one received time; two of them never share a place), so a call never gets another
    message's readings (reviewer 913, N1)."""
    return (question["rule"], question["trade_id"], question["received"], None if row is None else row[rf.POSITION])


def _sign(v):
    """The sign of a stored line value: 0 where it is empty or zero (neither side)."""
    return 0 if v is None or v == 0 else (1 if v > 0 else -1)


def size_word(values, value):
    """few | middle | many: `value` placed by thirds among the starts of its own kind and direction seen so far (`values`, in order), the
    current one among them (its place is after the values not above it, as N-20 placed: research_combine.third_of). None where the starts so
    far, this one included, cannot be cut in three."""
    n = len(values) + 1
    if n < len(WORDS):               # three groups cannot be made of fewer than three
        return None
    place, k = bisect.bisect_right(values, value) + 1, n // 3
    return WORDS[0] if place <= k else WORDS[2] if place > n - k else WORDS[1]


def _place(tick):
    return (tick.received_ns, tick.position)


def carried_places(state):
    """What was carried to the call, as places on the tape: the proof that nothing later than the tick was carried."""
    out = {name: None if getattr(state, name) is None else list(state._place(name, getattr(state, name))) for name in co.CARRIED_FIELDS}
    out["ticks_held_count"] = state.ticks_held
    out["signal_sequences"] = None if state.signals_now is None else [r.get("sequence") for r in state.signals_now]
    return out


class Decider:
    """The platform's `decider`: `.ask(question)` -> the answer. The program the driver was set up with (default decider_v2, as it stands)."""

    def __init__(self, driver):
        self.d = driver

    def ask(self, question):
        d = self.d
        started = time.perf_counter_ns()
        sequence = question["sequence"]
        sig = next(r for r in reversed(d.rows) if r["kind"] == "signal" and r["sequence"] == sequence)
        timer = question["tape_received_ns"] != d.tick.received_ns
        tick, before = (d.prev_tick, d.prev_before) if timer else (d.tick, d.prev_tick)
        fed = d.prev_row if timer else d.cur_row
        marked = "timer signal: the last row before it" if timer else None
        guard = [] if tick is not None and all(tick.row[c] == fed[c] for c in rf.BOOK_COLUMNS) else ["the tick's row is not the row the feed made the message from"]
        if tick is None:
            answer, packet, problems, counts, size = dict(action="none", reason="no row before this timer signal"), None, ["no row"], None, 0
            conditions = None
        else:
            columns_in_packet_kind("rows", ROWS_USED)
            columns_in_packet_kind(RESEARCH, ("exhaustion_20s", "dipole_60s"))
            packet = build_packet(sig, d.rows, sig["run"], tick, before, marked)
            problems = guard + check_packet(packet, sig, tick.received_ns, timer)
            counts = three_counts(packet, tick.received_ns)
            size = len(json.dumps(packet, default=str, separators=(",", ":")).encode())
            if problems:
                answer = dict(action="none", reason="the guard refused the question: " + "; ".join(problems[:3]))
            else:
                program = d.program.decide(packet)
                answer = dict(action=program["action"], why=program["why"], asked_at_sequence=sequence, by=d.by,
                              packet=dict(sha256=hashlib.sha256(json.dumps(packet, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest(),
                                          tokens=0))     # the platform wants {sha256, tokens}; no model reads this packet: tokens 0
            conditions = None
            if getattr(d.program, "READS_THE_CONDITIONS", False) and not problems:
                conditions = d.condition_readings(sig, packet, tick, before)
        ns = time.perf_counter_ns() - started
        d.decider_ns += ns
        # P7: the platform's answer row cannot hold the lines the answer rested on (its keys are fixed), so the page reads them
        # from this companion row, written between the question row and the answer row.
        start = d.start_readings(sig, tick, before)
        size_reading = d.size_readings.get(sequence)
        d.session.write("decider reading", start_readings=start, size_so_far=size_reading, signal_sequence=sequence, rule=question["rule"], trade_id=question["trade_id"],
                        answer=answer.get("action"), rests_on=[] if packet is None or problems else list(program["rests_on"]),
                        timer_signal=timer, marked=marked, row_named=None if tick is None else tick.position,
                        row_fingerprint=None if tick is None else fingerprint(tick.row), guard_problems=problems, by=d.by,
                        **({} if conditions is None else dict(conditions=conditions)))
        d.signals.append(dict(
            sequence=sequence, rule=question["rule"], side=question["side"], trade_id=question["trade_id"],
            tape_received_ns=question["tape_received_ns"], timer_signal=timer, row_named=None if tick is None else tick.position,
            row_fingerprint=None if tick is None else fingerprint(tick.row), guard_problems=problems,
            answer=answer.get("action"), why=answer.get("why", answer.get("reason")),
            rests_on=None if packet is None or problems else program["rests_on"],
            counts=counts, question_bytes=size, lines=None if packet is None else
            [dict(source=l["source"], known_at_ns=l["known_at_ns"], row_kind=l.get("row_kind")) for l in packet["lines"]],
            decider_ns=ns, entry_readings=start, size_so_far=size_reading, **({} if conditions is None else dict(conditions=conditions))))
        return answer


class Driver:
    """The tick-by-tick side of the run: the walk (known-at handing), the venue's position, the journal rows since the tick
    before, the second decider, one record line per tick."""

    def __init__(self, rows_folder, trade_day, from_ns, to_ns, feed, source, scratch=None, picking=co.DEFAULT_PICKING, picked_exit=None,
                 program=DEFAULT_PROGRAM):
        # THE PROGRAM asked at a start, by name (the default: decider_v2); a name that is not one is refused here
        self.program_name, self.program = program, program_named(program)
        self.by = f"{program} from the stored rows"
        # HOW THE DECIDER PICKS, chosen by name (the default: run 9c738b13's); a name that is not one is refused here, never at a tick
        self.picking_name, self.picked_exit = picking, picked_exit
        self.picking_text, self.pick = co.picking(picking, picked_exit, cp.exit_option_names)
        self.walk = fr.Walk(rows_folder, trade_day, from_ns, to_ns, warm_ns=None, scratch=scratch)
        self.to_ns = to_ns
        self.holds, self._catalogue = [], None
        self.ticks_iter = iter(self.walk)
        self.feed, self.source, self.from_ns = feed, source, from_ns
        self.decider = Decider(self)
        self.rows, self.signals, self.differences = [], [], []
        self.tick = self.prev_tick = self.prev_before = None
        self.cur_row = self.prev_row = None
        self.fresh = False
        self.decider_ns = self.walk_ns = 0
        self.session = None
        self.covered = 0
        self.seat_rows = self.gate_ticks = 0
        self._start_state()
        source.on_message = self.on_message

    def _start_state(self):
        # WHAT IS CARRIED TO A TICK (wiring items 1 to 3), made from ticks at or before it only
        self.trades: dict = {}          # (rule, trade_id) -> the trade's opening and its own cursor into signal_log
        self.signal_log: list = []      # (journal signal row, place of the tick it was journaled at; a timer signal: the row before)
        self.at_place, self.at_rows = None, []   # the signal rows journaled at one tick, in journal order
        self.tick_no = 0                # ticks of the walk handed to the deciders so far
        self.snaps: dict = {}           # position -> what stood at that tick, for the last three ticks
        self.read_sign = 0              # the sign of the 20-second line's latest read
        self.sign_changes: list = []    # every read whose sign differs from the read before it
        self.last_sign = {1: 0, -1: 0}  # the latest tick number at which the line's value at the tick had that sign
        self.last_hold = {"long": 0, "short": 0}   # the latest tick number at which the hold state held for that side
        self.waiting_origin: list = []  # openings whose own exchange event has not ended
        self._start = None              # (the signal's sequence, its entry readings) of the start read last
        self.sizes: dict = {}           # (kind of start, "up" | "down") -> the sizes of the starts seen so far in this run, in order
        self.size_readings: dict = {}   # a rule start's signal sequence -> its size reading
        self.files: dict = {}
        self.start_ns = 0
        self.line_compared = self.line_differences = 0
        self.timings = dict(max_wall_ns=0, total_wall_ns=0, not_kept_up=0)

    # --- the feed side
    def on_message(self, message):
        started = time.perf_counter_ns()
        row = self.feed.last_row
        self.prev_row, self.cur_row = self.cur_row, row
        for column, made in (("best_bid", message["best_bid"]), ("best_ask", message["best_ask"])):
            if row[column] != made:
                self.differences.append(dict(position=row[rf.POSITION], column=column, stored=row[column], platform=made))
        tick = None
        if message["in_session"]:
            tick = next(self.ticks_iter, None)
            if tick is None or tick.position != row[rf.POSITION]:
                raise AlignmentError(f"the platform marked place {row[rf.POSITION]} in session; the rows gate's next place is "
                                     f"{None if tick is None else tick.position}")
        self.advance(tick)
        self.fresh = True
        self.walk_ns += time.perf_counter_ns() - started

    def advance(self, tick):
        """The next message's tick (None where the message is not the rows gate's): the reads of the 20-second line it hands, the lines'
        states at it and the trades waiting for the end of their own exchange event."""
        self.prev_before, self.prev_tick, self.tick = self.prev_tick, self.tick, tick
        if tick is None:
            return
        self.tick_no += 1
        for layer, read in tick.facts:
            if layer == LINE_READS:
                sign = _sign(read["flow"])
                if sign != self.read_sign:
                    self.sign_changes.append(read)
                    self.read_sign = sign
        values = (tick.per_tick.get(RESEARCH) or [{}])[0]
        line, dipole = _sign(values.get("exhaustion_20s")), _sign(values.get("dipole_60s"))
        if line:
            self.last_sign[line] = self.tick_no
        if line == 1 and dipole == -1:
            self.last_hold["long"] = self.tick_no
        if line == -1 and dipole == 1:
            self.last_hold["short"] = self.tick_no
        self.snaps[tick.position] = dict(no=self.tick_no, tick=tick, changes=len(self.sign_changes), sign=self.read_sign,
                                         last_sign=dict(self.last_sign), last_hold=dict(self.last_hold))
        for position in list(self.snaps)[:-3]:
            del self.snaps[position]
        if tick.row.get("ends_exchange_event"):
            for opening in self.waiting_origin:
                opening["origin"] = self.snaps[tick.position]
            self.waiting_origin.clear()

    def _signal(self, row):
        """A journal signal row: kept with the place of the tick it was journaled at (a timer signal: the row before it), and, for an
        opening, the trade's own opening is kept from that tick."""
        timer = self.tick is None or (row.get("received") is not None and row["received"] != self.tick.received_ns)
        tick, before = (self.prev_tick, self.prev_before) if timer else (self.tick, self.prev_tick)
        place = None if tick is None else _place(tick)
        self.signal_log.append((row, place))
        if place != self.at_place:
            self.at_place, self.at_rows = place, []
        self.at_rows.append(row)
        if row.get("action") != "open" or row.get("trade_id") is None:
            return
        key = (row["rule"], row["trade_id"])
        if key not in self.trades:
            self._open(key, row, tick, before, timer)
        size = self.size_readings[row["sequence"]] = self.size_so_far(f"rule-{row['rule']}", {"buy": "up", "sell": "down"}.get(row.get("side")), tick)
        self.start_readings(row, tick, before)
        line = dict(sequence=row["sequence"], rule=row["rule"], side=row.get("side"), trade_id=row["trade_id"],
                    tape_received_ns=row.get("received"), timer_signal=timer, position=None if tick is None else tick.position,
                    entry_readings=self._start[1], size_so_far=size)
        if "starts" in self.files:
            self.files["starts"].write(json.dumps(line, default=str) + "\n")

    def size_so_far(self, kind, direction, tick):
        """THE SIZE TRADED AT A START, PLACED AMONG THE STARTS OF ITS OWN KIND AND DIRECTION SO FAR IN THIS RUN (D3): known at the start's tick.
        The size is flow_bought_20s + flow_sold_20s of calc-flow_peak at the tick. A start with no size there is not counted among the others;
        it is said so. Every start the driver sees is counted, its warm-up rows' included."""
        reading = dict(kind=kind, direction=direction, size_traded_20s=None, word="no reading", starts_so_far=None)
        values = None if tick is None else (tick.per_tick.get(FLOW) or [{}])[0]
        if tick is None or direction is None or any(values.get(c) is None for c in SIZE_COLUMNS):
            why = "no tick of the rows gate" if tick is None else "no direction" if direction is None else f"no size of {FLOW} at this tick"
            return dict(reading, text=f"no reading: {why}; not counted among the starts so far in this run")
        columns_in_packet_kind(FLOW, SIZE_COLUMNS)
        size = sum(values[c] for c in SIZE_COLUMNS)
        held = self.sizes.setdefault((kind, direction), [])
        word, n = size_word(held, size), len(held) + 1
        bisect.insort(held, size)
        reading.update(size_traded_20s=size, starts_so_far=n)
        if word is None:
            return dict(reading, text=f"no reading: {n} start{'s' if n != 1 else ''} of this kind and direction so far in this run, "
                                     "too few to be cut in three")
        return dict(reading, word=word, text=f"{word}: the size traded in the last 20 seconds ({size}) among the {n} starts of kind {kind} "
                                             f"going {direction} so far in this run")

    def _open(self, key, row, tick, before, timer):
        opening = None
        if tick is not None:
            snap = self.snaps[tick.position]
            opening = dict(tick=tick, before=before, no=snap["no"], signal=row, origin=None)
            if tick.row.get("ends_exchange_event"):
                opening["origin"] = snap
            elif timer and self.tick is not None and self.tick.row.get("ends_exchange_event"):
                opening["origin"] = self.snaps[self.tick.position]
            else:
                self.waiting_origin.append(opening)
        self.trades[key] = dict(opening=opening, cursor=len(self.signal_log), parent=None)

    def start_readings(self, signal, tick, before):
        """AT A START every entry piece and every rule entry of kind entry is read at the start's tick (a timer signal's: the row before
        it), BEFORE ANY PICKING: a function of the driver, outside `Decider.ask`, because a rule whose orders are switched off never
        reaches `ask`; `ask` calls it for the starts it is asked about. `signals_now` is the signal rows journaled at that tick up to and
        including the start's own. None where there is no row to read. Kept for the start read last."""
        if self._start is not None and self._start[0] == signal["sequence"]:
            return self._start[1]
        readings = None
        if tick is not None:
            began = time.perf_counter_ns()
            record = self.trades.get((signal["rule"], signal.get("trade_id")))
            opening = None if record is None else record["opening"]
            kw = {}
            if opening is not None and opening["tick"] is tick:
                kw = self._carried(opening, tick, {"buy": "long", "sell": "short"}.get(signal.get("side")))
            kw["signals_now"] = [r for r in self.at_rows if r.get("sequence") <= signal["sequence"]]
            kw.setdefault("carried_at", {})["signals_now"] = _place(tick)
            cp.load_rules()
            state = co.AtTick(question=dict(rule=signal["rule"], trade_id=signal.get("trade_id")), tick=tick, before_tick=before,
                              lines=None, rule_spec=self._rule_spec(signal["rule"]), stretch_end_ns=self.to_ns, **kw)
            readings = cp.read_by_kind(state, "entry", rules=True, thirteen=False)
            self.start_ns += time.perf_counter_ns() - began
        self._start = (signal["sequence"], readings)
        return readings

    def condition_readings(self, signal, packet, tick, before):
        """THE SEVEN CONDITIONS OF THE SECOND DECIDER at a start, each read as the piece of the options register it is, in decide()'s order:
        journaled beside the start and skipping nothing. The packet's own signal line and state lines are the ones decide() would read."""
        quote = {k: signal.get(v) for k, v in (("best_bid", "bid"), ("best_offer", "ask"))}
        state = co.AtTick(question=dict(rule=signal["rule"], side={"buy": "long", "sell": "short"}.get(signal.get("side")),
                                        trade_id=signal.get("trade_id"), **quote),
                          tick=tick, before_tick=before, lines=packet["lines"], rule_spec=self._rule_spec(signal["rule"]),
                          stretch_end_ns=self.to_ns)
        out = []
        for name in co.PROGRAM_ORDER:
            o = co.REGISTER[name]
            says, reason, reading = o.says(state)
            out.append(dict(name=o.name, label=o.label, says=says, reason=reason, read=list(o.reads), reading=reading))
        return out

    def _rule_spec(self, rule):
        if self._catalogue is None:
            from paper_platform.rulebook import catalogue
            self._catalogue = catalogue()
        return self._catalogue.get(rule)

    def _trade(self, rule, trade_id):
        """The carried record of an open trade. A MANAGER'S TRADE (`<parent's id>/<manager>`) has no opening signal line of its own: it is
        carried its PARENT's opening; None where the parent's is not known."""
        record = self.trades.get((rule, trade_id))
        if record is not None or "/" not in str(trade_id):
            return record
        parent_id = str(trade_id).rsplit("/", 1)[0]
        parents = [(r, t) for (r, t) in self.trades if t == parent_id]
        if not parents:
            return None
        followers = getattr(getattr(self.session, "execution", None), "followers", {}) or {}
        key = next((k for k in reversed(parents) if rule in followers.get(k[0], ())), parents[-1])
        parent = self.trades[key]
        first = next((n + 1 for n, (r, _) in enumerate(self.signal_log) if r.get("trade_id") == parent_id and r["rule"] == key[0]
                      and r.get("action") == "open"), len(self.signal_log))
        record = self.trades[(rule, trade_id)] = dict(opening=parent["opening"], cursor=first, parent=parent_id)
        return record

    def _carried(self, opening, tick, side):
        """The carried fields that rest on a trade's opening, read at `tick` (at or after the opening tick); {} where there is none."""
        if opening is None or tick is None:
            return {}
        snap, now = self.snaps[tick.position], _place(tick)
        out = dict(opened_tick=opening["tick"], opened_before_tick=opening["before"], ticks_held=snap["no"] - opening["no"],
                   line_signs_since_opening=frozenset(s for s in (1, -1) if snap["last_sign"][s] >= opening["no"]))
        at = dict(ticks_held=now, line_signs_since_opening=now)
        origin = opening["origin"]
        if origin is not None and _place(origin["tick"]) <= now:
            out["origin_tick"] = origin["tick"]
            if origin["sign"]:
                out["hump_at_origin"], at["hump_at_origin"] = origin["sign"], _place(origin["tick"])
                if origin["changes"] < snap["changes"]:
                    out["hump_at_origin_ended_at"] = self.sign_changes[origin["changes"]]
            if side in ("long", "short"):
                out["hold_state_seen_since_origin"], at["hold_state_seen_since_origin"] = snap["last_hold"][side] >= origin["no"], now
        out["carried_at"] = at
        return out

    def hold_state(self, question, *, lines=None, rule_spec=None, also_before_profit=None):
        """What stands at this hold call: the tick, what is carried of the trade's opening, and the signal rows journaled since the hold
        call before for this trade (or since its opening). Asked once a call: it moves the trade's cursor."""
        tick = self.tick
        record = self._trade(question["rule"], question["trade_id"])
        kw = {}
        if tick is not None and record is not None:
            kw = self._carried(record["opening"], tick, question.get("side"))
            rows = self.signal_log[record["cursor"]:]
            record["cursor"] = len(self.signal_log)
            kw["signals_now"] = [r for r, _ in rows]
            places = [p for _, p in rows if p is not None]
            kw.setdefault("carried_at", {})["signals_now"] = max(places) if places else _place(tick)
            if record["parent"] is not None and record["opening"] is not None:
                kw["opening_of_parent"] = record["parent"]
                kw["carried_at"]["opening_of_parent"] = _place(record["opening"]["tick"])
        return co.AtTick(question=question, tick=tick, before_tick=None if tick is None else self.prev_tick, lines=lines, rule_spec=rule_spec,
                         stretch_end_ns=self.to_ns, also_before_profit=also_before_profit, **kw)

    # --- the session side
    def attach(self, session):
        self.session = session
        self.files = {n: (session.folder / f"{n}.jsonl").open("x", encoding="utf8", newline="\n") for n in ("ticks", "signals", "holds", "starts")}
        self.pending = None
        for name in ("market",):
            setattr(session.execution, name, self._timed(getattr(session.execution, name), "venue_ns"))
        session.engine.tick = self._timed(session.engine.tick, "rules_ns")

    def _timed(self, fn, key):
        def timed(*a, **k):
            t = time.perf_counter_ns()
            try:
                return fn(*a, **k)
            finally:
                setattr(self, key, getattr(self, key, 0) + time.perf_counter_ns() - t)
        return timed

    def on_event(self, event):
        self.rows.append(event)
        if event.get("kind") == "signal":
            self._signal(event)

    def _read(self, question):
        """Every entry read at this tick: (state, lines, options, entry readings). The options are the 13 of the register and the exit and
        hold forms of every piece and rule entry; the entry forms are apart (closing_pieces.read_forms). Kept for the call's own `hold`, so
        that the readings in the question and the answer are the same readings."""
        key = reading_key(question, self.cur_row)
        if getattr(self, "_read_key", None) == key:
            return self._read_value
        tick = self.tick
        ex = self.session.execution
        rule, tid = question["rule"], question["trade_id"]
        sig = next((r for r in reversed(self.rows) if r["kind"] == "signal" and r.get("action") == "open"
                    and r.get("trade_id") == tid and r.get("rule") == rule), None)
        lines = None
        if tick is not None and sig is not None:
            lines = build_packet(sig, self.rows, sig["run"], tick, self.prev_tick, None)["lines"]
        venue = ex.venues[rule]
        held = venue.inventory[tid]
        quote = question["best_bid"] if held > 0 else question["best_offer"]
        state = self.hold_state(question, lines=lines, rule_spec=self._rule_spec(rule),
                                also_before_profit=lambda: ex._give_back_state(venue, tid, held, quote, ex.decider_give_back, True))
        cp.load_rules()
        forms, entry_readings = cp.read_forms(state)
        self._read_key, self._read_value = key, (state, lines, co.read_all(state) + forms, entry_readings)
        return self._read_value

    def hold_readings(self, question):
        """P6: the readings of every option the platform does not read itself (all but rule_close and give_back), handed to the platform
        with the question: it records them in the question of its own hold-call row. A reading, before any picking."""
        _, _, entries, _ = self._read(question)
        return [e for e in entries if e["name"] not in ("rule_close", "give_back")]

    def hold(self, question):
        """THE HAND-OVER (ticket 50, P3): the platform's hold call, asked at every tick of an open trade under the decider-call plan
        (paper_execution.ask_hold_calls). Every entry of the register (tools/decider/closing_options.py) is read at this tick (the
        readings the question carries) and the answer holds every entry with its disposition; HOW IT PICKS is
        `closing_options.picking_as_run_9c738b13`, unchanged from the run 9c738b13. A stay is journaled by the platform like a close.
        The record of the call, with the entries' sayings against the second decider's own answer on the whole packet at this tick,
        goes to holds.jsonl."""
        tick = self.tick
        rule, key = question["rule"], question["trade_id"]
        state, lines, entries, entry_readings = self._read(question)
        action, picked, options = self.pick(entries)
        record = dict(trade_id=key, rule=rule, position=None if tick is None else tick.position,
                      received=question["received"], entries=options,   # every entry with its saying, reason, columns read, reading and disposition: the platform's own journal line holds the same
                      picking=self.picking_text, compared=lines is not None, carried=carried_places(state), entry_readings=entry_readings)
        if lines is not None:
            record.update(co.compare_with_whole(state, entries))
        else:      # a manager's trade (id "<parent's>/<manager>") has no opening signal line of its own: its entries say so
            record["not_compared"] = "no opening signal line of the trade's own to ask the second decider with"
        self.holds.append(record)
        return dict(action=action, picked=picked, options=options, picking=self.picking_text)

    def position_now(self):
        return [dict(rule=rule, trade=str(key), quantity=qty) for rule, venue in self.session.execution.venues.items()
                for key, qty in venue.inventory.items() if qty]

    def answer_of(self, new_rows, tick):
        """The answer read from the journal rows written since the tick before."""
        items = []
        for r in new_rows:
            if r["kind"] == "signal" and r.get("action") == "open":
                items.append(dict(kind="open", rule=r["rule"], trade_id=r.get("trade_id"), sequence=r["sequence"],
                                  timer_signal=r.get("received") != tick.received_ns))
            elif r["kind"] == "paper order" and r.get("action") != "open":
                items.append(dict(kind="close", rule=r["rule"], trade_id=r.get("trade_id"), sequence=r["sequence"],
                                  by="an order that closes the trade (the give-back exit when the plan has one)"))
            elif r["kind"] == "signal" and r.get("action") in ("close", "exit"):
                items.append(dict(kind="close", rule=r["rule"], trade_id=r.get("trade_id"), sequence=r["sequence"],
                                  by="the rule's own close signal (it places no order under the give-back plan)"))
        if not items:
            held = self.position_now()
            if held:
                items.append(dict(kind="stay", rules=sorted({h["rule"] for h in held})))
        return items

    def step(self, cursor):
        """One step of the session, timed whole, and its record line."""
        pace = self.source.pace
        waited = pace.waited_ns if pace else 0
        self.venue_ns = self.rules_ns = self.decider_ns = self.walk_ns = 0
        self.fresh = False
        mark = len(self.rows)
        started = time.perf_counter_ns()
        result = self.session.step(cursor)
        if not self.fresh:
            return result
        tick = self.tick
        if tick is None:
            self.seat_rows += 1
            return result
        new = self.rows[mark:]
        answer = self.answer_of(new, tick)
        t = self.session.engine.last
        stored = (tick.per_tick.get(RESEARCH) or [{}])[0]
        for name, column in fr.LINES:
            if t is not None and column in stored:
                self.line_compared += 1
                if fr.differs(stored[column], t[name]):
                    self.line_differences += 1
                    self.differences.append(dict(position=tick.position, column=column, stored=stored[column], platform=t[name]))
        self.gate_ticks += 1
        record = dict(
            n=self.gate_ticks, position=tick.position, received=tick.received_ns, exchange=tick.exchange_ns,
            in_stretch=tick.in_stretch, warm_up=not tick.in_stretch,
            handed=dict(row_columns=len(tick.row),
                        per_tick={layer: dict(rows=len(rows), columns=len(rows[0])) for layer, rows in tick.per_tick.items()},
                        fact_rows={layer: sum(1 for l, _ in tick.facts if l == layer) for layer in {l for l, _ in tick.facts}},
                        carried_in=tick.carried_in, question_bytes=fr.question_bytes(tick)),
            said="+".join(dict.fromkeys(i["kind"] for i in answer)) or "nothing", answer=answer,
            journal_rows=[dict(sequence=r["sequence"], kind=r["kind"], rule=r.get("rule"), action=r.get("action")) for r in new],
            position_now=self.position_now(), best_bid=tick.row["best_bid"], best_ask=tick.row["best_ask"],
            book_ns=self.feed.last_apply_ns, rows_ns=self.walk_ns, venue_ns=self.venue_ns, rules_ns=self.rules_ns,
            decider_ns=self.decider_ns, wall_ns=None, gap_ns=None, kept_up=None)
        json.dumps(record, default=str)
        record["wall_ns"] = time.perf_counter_ns() - started - ((pace.waited_ns - waited) if pace else 0)
        self._flush(record)
        if tick.in_stretch:
            # P6: the page draws these two lines from the journal: one row a tick of the stretch, the STORED values of the
            # sheet as the known-at table hands them at the tick (nothing smoothed, averaged or put on a time grid).
            self.session.write("flow line", received=tick.received_ns, position=tick.position,
                               dipole=stored.get("dipole_60s"), exhaustion=stored.get("exhaustion_20s"),
                               dipole_width_s=60, exhaustion_width_s=20,
                               source="calc-research_columns of the trade day's sheet, as the known-at table hands them at the tick")
            # F4: a row for each trade that holds a contract at this tick (the venue's own position), its open profit against the
            # price its exit reads (a long the best bid, a short the best offer: paper_execution.py exit_on_give_back), gross, and
            # its highest open profit so far; the tick's own stored quote, nothing known afterwards.
            for rule, venue in self.session.execution.venues.items():
                for key in sorted(venue.holding):
                    held = venue.inventory[key]
                    quote = tick.row["best_bid"] if held > 0 else tick.row["best_ask"]
                    if not held or quote is None:
                        continue
                    profit = venue.cash[key] + held * quote
                    self.session.write("open trade", rule=rule, trade_id=key, received=tick.received_ns, position=tick.position,
                                       held=held, quote_side="bid" if held > 0 else "ask", quote=quote, open_profit=profit,
                                       highest_open_profit=max(venue.peak.get(key, profit), profit),
                                       source="the venue's own position and the tick's stored best bid and best offer, gross")
        self.covered = len(self.rows)
        return result

    def _flush(self, record):
        if self.pending is not None:
            self.pending["gap_ns"] = record["received"] - self.pending["received"]
            self.pending["kept_up"] = "yes" if self.pending["wall_ns"] < self.pending["gap_ns"] else "no"
            self._write(self.pending)
        self.pending = record

    def _write(self, record):
        self.files["ticks"].write(json.dumps(record, default=str) + "\n")
        w = record["wall_ns"]
        self.timings["total_wall_ns"] += w
        self.timings["max_wall_ns"] = max(self.timings["max_wall_ns"], w)
        self.timings["not_kept_up"] += record["kept_up"] == "no"

    def finish(self):
        if self.pending is not None:
            self.pending["kept_up"] = "no next tick"
            self._write(self.pending)
        for s in self.signals:
            self.files["signals"].write(json.dumps(s, default=str) + "\n")
        for h in self.holds:
            self.files["holds"].write(json.dumps(h, default=str) + "\n")
        for f in self.files.values():
            f.close()
        if next(self.ticks_iter, None) is not None:
            raise AlignmentError("the rows gate holds ticks the platform was never fed")
        self.walk.close()
        return dict(
            ticks=self.gate_ticks, seat_rows_not_handed_to_rules_or_deciders=self.seat_rows,
            journal_rows_written_at_the_stop_after_the_last_tick=len(self.rows) - self.covered, questions=len(self.signals),
            timer_signals=sum(1 for s in self.signals if s["timer_signal"]),
            answers={a: sum(1 for s in self.signals if s["answer"] == a) for a in ("take", "skip", "none")},
            row_for_row_differences=len(self.differences), row_for_row_difference_places_first_ten=[d["position"] for d in self.differences[:10]],
            lines_compared=self.line_compared, lines_differ=self.line_differences,
            tick_timing_ns=self.timings, question_bytes_each_in_signals_jsonl=True,
            largest_question_bytes=max((s["question_bytes"] for s in self.signals), default=0),
            not_handed=self.walk.not_handed, kept_back=self.walk.kept_back, handed=self.walk.handed)
