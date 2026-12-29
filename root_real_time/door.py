"""The door of the real-time ROOT: one trade day, one row at a time, in tape order. It opens nothing and never sees a row
before it is handed."""
import datetime as dt

from .book import BOOK_COLUMNS, Book
from .calls import Calls
from .errors import RealTimeRootError
from .lines import NAMES, Line, Sided
from .members import OF_THE_FORMS, TEN, of_a_call, of_a_start, side as on_side
from .names import BUY, CLEAR, FLIPS, KINDS, NOT_FLIPS, SELL, STANDS, STEP_UNIT, TRADE
from .prints import Prints
from .starts import Starts
from .ways import WAYS, Carried, Ways
from .wide import WIDE, Wide

# the columns of section 0 of the list (the four check columns of the book among them)
COLUMNS = ("position_on_tape", "received_time_ns", "exchange_event", "ends_exchange_event", "action", "side", "size",
           "price", "best_bid", "best_ask", "best_bid_size", "best_ask_size", "touched_price", "touched_line_size_before",
           "touched_line_size_after", "left_price", "left_line_size_before", "left_line_size_after", "bid_total_size",
           "ask_total_size", "bid_levels", "ask_levels")
STARTS_TABLE, CALLS_TABLE = 0, 1                       # `table` of a line in the stack lines
MEMBERS = TEN + WIDE + OF_THE_FORMS                    # the members of a line of the stack lines, each its own column `m__`
# (column, name) of a line of the stack lines, made once: every row handed shares these column names, none makes its own
_AT_THE_ORIGIN_COLUMNS = tuple((f"at_the_origin__{x}", x) for x in WAYS)
_MEMBER_COLUMNS = tuple((f"m__{name}", name) for name in MEMBERS)


def _empty(value) -> bool:
    return value is None or value != value


class RealTimeRoot:
    def __init__(self, trade_day, closes_ns: int):
        """`closes_ns`: the trade day's close, received nanoseconds, handed by the caller."""
        if isinstance(trade_day, str):
            text = trade_day.replace("-", "")
            trade_day = dt.date(int(text[:4]), int(text[4:6]), int(text[6:8]))
        self.trade_day = trade_day
        self.closes = int(closes_ns)
        self.book = Book()
        self.sided = Sided()
        self.lines = {name: Line(name, self.sided) for name in NAMES}
        self.prints = Prints()
        self.walk = Starts()
        self.starts = []                               # every start and every line that is no start, by its number
        self.calls = Calls()
        self.ways = Ways(self.prints)
        self.wide = Wide(self.sided, self.prints, self.book, self.lines, self.calls, self.closes)
        self._humps_called = {name: 0 for name in NAMES}
        self._waiting = []                             # the starts of the exchange event now open
        self._waiting_calls = []                       # its calls
        self.counted = dict(c=[], d=[])                # the list's second thing: (line, position, received)
        self.tallies = dict(clears_inside_the_trade_day=0, ticks_with_a_side_of_the_book_empty=0,
                            most_starts_waiting=0, most_calls_waiting=0,
                            most_lines_open=0, ways_open_at_the_end={})
        self.last_position = self.last_received = None
        self.ended = False

    def seat(self, picture=None) -> None:
        """The book as it stands when the trade day's stored rows begin: the orders (side, price, size) of the picture
        of the first stored row; None where they begin at the cleared book. Before the first row."""
        if self.book.rows:
            raise RealTimeRootError("the book is seated before its first row")
        self.book = self.wide.book = Book(picture)

    def outside(self, row: dict) -> None:
        """A stored row that is not of the trade day: for the book alone, nothing is calculated on it."""
        missing = [c for c in BOOK_COLUMNS if c not in row]
        if missing:
            raise RealTimeRootError(f"a row lacks the columns {missing}")
        self.book.row(row)

    def value(self, name: str):
        """The value standing of a line (None: nothing traded, or no read yet)."""
        return self.lines[name].value

    @staticmethod
    def _steps(row, column):
        value = row[column]
        if _empty(value):
            return None
        if value % STEP_UNIT != 0:
            raise RealTimeRootError(f"position {row['position_on_tape']}: {column} is not a whole price step")
        return int(value // STEP_UNIT)

    def tick(self, row: dict) -> dict:
        missing = [c for c in COLUMNS if c not in row]
        if missing:
            raise RealTimeRootError(f"a row lacks the columns {missing}")
        position, t = int(row["position_on_tape"]), int(row["received_time_ns"])
        if self.ended or (self.last_position is not None and (position <= self.last_position or t < self.last_received)):
            raise RealTimeRootError(f"position {position}: the row is not in tape order")
        bid, ask = self._steps(row, "best_bid"), self._steps(row, "best_ask")
        is_print = row["action"] == TRADE
        steps = self._steps(row, "price") if is_print else None
        if is_print and steps is None:
            raise RealTimeRootError(f"position {position}: a print with no price is not a whole price step")
        side = row["side"]
        sided = is_print and side in (BUY, SELL)
        self.book.row(row)
        self.tallies["clears_inside_the_trade_day"] += row["action"] == CLEAR
        self.tallies["ticks_with_a_side_of_the_book_empty"] += self.book.one_side_empty()
        self.last_position, self.last_received = position, t

        if is_print:                                   # before the reads: a print of this very nanosecond counts at this tick
            signed = int(row["size"]) * ((side == BUY) - (side == SELL))
            self.prints.add(t, position, steps, signed)
        prints = (self.prints.times, self.prints.positions)
        for name, own in self.lines.items():
            own.leaving_before(t, position, prints)
        self.wide.leaving_before(t, position)
        if sided:
            for name, own in self.lines.items():
                if own.last_leaving == t:              # (c): the leaving was read at an earlier tick of this nanosecond
                    self.counted["c"].append((name, position, t))
            self.sided.add(t, side == BUY, int(row["size"]), position)
            for own in self.lines.values():
                own.trade(t, position, prints)
        else:
            for name, own in self.lines.items():
                if own.due() == t:
                    own.leaving_at(t, position, prints)
                if is_print and own.last_leaving == t:  # (d): a print with no side where trades leaving are read
                    self.counted["d"].append((name, position, t))

        self.wide.read(t, position, sided)
        # (c) or (d) of the flow over 300 seconds, counted as the two lines' are, under its own name
        if is_print and self.wide.flow.last_leaving == t:
            self.counted["c" if sided else "d"].append((self.wide.flow.name, position, t))
        if is_print:
            held = len(self.starts)
            self._print(len(self.prints.steps) - 1, steps, position, t)
            self.wide.print_row(steps, bid, ask, self.starts[held:], self.walk.earliest)
        calls = self._the_calls(position, t, steps)       # the calls first: one at an origin's own tick is its last call
        closes = self.ways.tick(is_print, position, t, on_side(self.lines["line20"].value, 1),
                                on_side(self.lines["line60"].value, 1), bool(row["ends_exchange_event"]), bid, ask)
        self.wide.closes(closes)
        if row["ends_exchange_event"]:
            self.wide.event_end(bid, ask)
        # the lines last: a line added at its origin's tick cannot close at it
        given = self._at_the_origin(position, t, bid, ask) if row["ends_exchange_event"] else []
        return {"stack-lines": given, "stack-calls": calls, "stack-closes": closes}

    def _print(self, p: int, steps: int, position: int, t: int) -> None:
        for start in self._waiting:                    # a later print of the start's own event beyond its level
            if start["sd"] * steps < start["level"]:
                start["no_start"] = True
            start["carried"].a_print(self.prints, p)
        for call in self._waiting_calls:               # the same for a call made at an earlier tick of the event
            self.calls.a_print(call, steps)
            if "carried" in call:
                call["carried"].a_print(self.prints, p)
        for prefix, sd, level in self.walk.step(p, steps):
            start = dict(number=len(self.starts), prefix=prefix, kind=KINDS[prefix], sd=sd, level=level, print=p,
                         print_position=position, print_received=t, no_start=False, origin_position=None, origin_received=None,
                         carried=Carried(sd, level, p, steps))
            self.starts.append(start)
            self._waiting.append(start)
        self.tallies["most_starts_waiting"] = max(self.tallies["most_starts_waiting"], len(self._waiting))

    def _the_calls(self, position: int, received: int, steps) -> list:
        """The calls of the humps this tick's reads began, by line then hump. `steps`: this row's print (None: no print)."""
        given = []
        for name, own in self.lines.items():
            for hump in own.humps[self._humps_called[name]:]:
                call = self.calls.make(hump, self.prints, position, received, own.value)
                self.wide.call_made(call, hump, own)
                if steps is not None:                  # the tick itself, where it is a print below the level
                    self.calls.a_print(call, steps)
                if call["level"] is not None:
                    p = len(self.prints.steps) - 1     # the print standing at the call's tick
                    call["carried"] = Carried(call["sd"], call["level"], p, self.prints.steps[p])
                self._waiting_calls.append(call)
                given.append(self.calls.handed(call))
            self._humps_called[name] = len(own.humps)
        self.tallies["most_calls_waiting"] = max(self.tallies["most_calls_waiting"], len(self._waiting_calls))
        return given

    @staticmethod
    def _line(table: int, key: int, kind: str, sd: int, apart: bool, apart_free: bool, d60, position: int, t: int, bid, ask,
              words: dict, closed: dict) -> dict:
        own, other = (bid, ask) if sd == 1 else (ask, bid)
        row = {"table": table, "key": key, "kind": kind, "side": sd, "apart": apart, "apart_free": apart_free,
               "dipole_at_the_origin": STANDS[on_side(d60, sd)], "origin_position_on_tape": position, "origin_received_ns": t,
               "origin_own_quote_steps": None if own is None else sd * own,
               "origin_other_quote_steps": None if other is None else sd * other}
        row.update({column: closed.get(x) for column, x in _AT_THE_ORIGIN_COLUMNS})
        row.update({column: words[name] for column, name in _MEMBER_COLUMNS})
        return row

    def _to_the_ways(self, table: int, key: int, sd: int, carried, d60, bid, ask) -> dict:
        """A line that is not apart, to the ways, with the own-side quote of its origin's row."""
        quote = bid if sd == 1 else ask
        return self.ways.add(table, key, carried, None if quote is None else sd * quote, on_side(d60, 1))

    def _at_the_origin(self, position: int, t: int, bid, ask) -> list:
        """What is known at the last row of an exchange event: the calls' part (b), then the lines, by table and key."""
        if not self._waiting and not self._waiting_calls:
            return []
        e20, d60 = self.lines["line20"].value, self.lines["line60"].value
        readings = self.book.readings()
        wide = self.wide.readings()
        for call in self._waiting_calls:
            call.update(origin_position=position, origin_received=t, no_way_out_read=self.calls.why(call))
            call["wide_words"] = self.wide.of_a_call(call, wide, e20, d60, bid, ask)
        given = []
        for start in self._waiting:
            start.update(origin_position=position, origin_received=t)
            start["words"], start["values"] = of_a_start(start, self.calls, e20, d60, readings)
            start["words"].update(self.wide.of_a_start(start, wide, e20, d60, bid, ask, position, t))
            carried = start.pop("carried")
            closed = {} if start["no_start"] else self._to_the_ways(STARTS_TABLE, start["number"], start["sd"], carried,
                                                                   d60, bid, ask)
            given.append(self._line(STARTS_TABLE, start["number"], start["kind"], start["sd"], start["no_start"],
                                    start["no_start"], d60, position, t, bid, ask, start["words"], closed))
        for call in sorted(self._waiting_calls, key=lambda c: c["key"]):
            call["words"], call["values"] = of_a_call(call, self.calls, e20, readings)
            call["words"].update(call["wide_words"])
            apart, apart_free = self.calls.apart(call)
            carried = call.pop("carried", None)
            closed = {} if apart else self._to_the_ways(CALLS_TABLE, call["key"], call["sd"], carried, d60, bid, ask)
            kind = (FLIPS if call["flip"] else NOT_FLIPS)[call["line"]]
            given.append(self._line(CALLS_TABLE, call["key"], kind, call["sd"], apart, apart_free, d60, position, t, bid,
                                    ask, call["words"], closed))
        self.tallies["most_lines_open"] = self.ways.most_open
        self._waiting, self._waiting_calls = [], []
        return given

    def end(self) -> dict:
        """The trade day has ended: the reads of trades leaving up to the end the stored line uses, seen by no tick. A
        hump such a read begins has no tick, so no call of it is given."""
        if not self.ended and self.last_received is not None:
            until = max(self.closes, self.last_received + 1)
            prints = (self.prints.times, self.prints.positions)
            for own in self.lines.values():
                own.leaving_before(until, None, prints)
            self.wide.leaving_before(until, None)      # the flow over 300 seconds: its reads are written beside theirs
        self.ended = True
        self.tallies["ways_open_at_the_end"] = self.ways.still_open()
        return {"stack-lines": [], "stack-calls": [], "stack-closes": []}
