"""The door of the real-time ROOT: one trade day, one row at a time, in tape order. It opens nothing and never sees a row
before it is handed."""
import datetime as dt

from .lines import NAMES, Line, Sided
from .names import BUY, EASTERN, HALT_EASTERN, KINDS, NS_PER_SECOND, SELL, STANDS, STEP_UNIT, TRADE
from .starts import Starts

# the columns of section 0 of the list (the four check columns of the book among them)
COLUMNS = ("position_on_tape", "received_time_ns", "exchange_event", "ends_exchange_event", "action", "side", "size",
           "price", "best_bid", "best_ask", "best_bid_size", "best_ask_size", "touched_price", "touched_line_size_before",
           "touched_line_size_after", "left_price", "left_line_size_before", "left_line_size_after", "bid_total_size",
           "ask_total_size", "bid_levels", "ask_levels")
STARTS_TABLE = 0                                       # `table` of a start in the stack lines


class RealTimeRootError(Exception):
    """A row the real-time ROOT cannot take: out of tape order, not a whole price step, or a column is missing."""


def _empty(value) -> bool:
    return value is None or value != value


class RealTimeRoot:
    def __init__(self, trade_day):
        if isinstance(trade_day, str):
            text = trade_day.replace("-", "")
            trade_day = dt.date(int(text[:4]), int(text[4:6]), int(text[6:8]))
        self.trade_day = trade_day
        halts = dt.datetime.combine(trade_day, HALT_EASTERN, tzinfo=EASTERN)
        since = halts - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
        self.closes = (since.days * 86400 + since.seconds) * NS_PER_SECOND
        self.book = None                               # kept: the book is the next run's
        self.sided = Sided()
        self.lines = {name: Line(name, self.sided) for name in NAMES}
        self.print_times, self.print_positions = [], []
        self.walk = Starts()
        self.starts = []                               # every start and every line that is no start, by its number
        self._waiting = []                             # the starts of the exchange event now open
        self.counted = dict(c=[], d=[])                # the list's second thing: (line, position, received)
        self.last_position = self.last_received = None
        self.ended = False

    def seat(self, book=None) -> None:
        self.book = book

    def outside(self, row) -> None:
        """A stored row that is not of the trade day: for the book alone, which is the next run's."""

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
        self.last_position, self.last_received = position, t

        if is_print:                                   # before the reads: a print of this very nanosecond counts at this tick
            self.print_times.append(t), self.print_positions.append(position)
        prints = (self.print_times, self.print_positions)
        for name, own in self.lines.items():
            own.leaving_before(t, position, prints)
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

        if is_print:
            self._print(len(self.print_times) - 1, steps, position, t)
        given = self._at_the_origin(position, t, bid, ask) if row["ends_exchange_event"] else []
        return {"stack-lines": given, "stack-calls": [], "stack-closes": []}

    def _print(self, p: int, steps: int, position: int, t: int) -> None:
        for start in self._waiting:                    # a later print of the start's own event beyond its level
            if start["sd"] * steps < start["level"]:
                start["no_start"] = True
        for prefix, sd, level in self.walk.step(p, steps):
            start = dict(number=len(self.starts), prefix=prefix, kind=KINDS[prefix], sd=sd, level=level, print=p,
                         print_position=position, print_received=t, no_start=False, origin_position=None, origin_received=None)
            self.starts.append(start)
            self._waiting.append(start)

    def _at_the_origin(self, position: int, t: int, bid, ask) -> list:
        value = self.lines["line60"].value
        given = []
        for start in self._waiting:
            sd = start["sd"]
            start.update(origin_position=position, origin_received=t)
            stands = 0 if value is None else ((sd * value) > 0) - ((sd * value) < 0)
            own, other = (bid, ask) if sd == 1 else (ask, bid)
            given.append({"table": STARTS_TABLE, "key": start["number"], "kind": start["kind"], "side": sd,
                          "apart": start["no_start"], "apart_free": start["no_start"], "dipole_at_the_origin": STANDS[stands],
                          "origin_position_on_tape": position, "origin_received_ns": t,
                          "origin_own_quote_steps": None if own is None else sd * own,
                          "origin_other_quote_steps": None if other is None else sd * other})
        self._waiting = []
        return given

    def end(self) -> dict:
        """The trade day has ended: the reads of trades leaving up to the end the stored line uses, seen by no tick."""
        if not self.ended and self.last_received is not None:
            until = max(self.closes, self.last_received + 1)
            prints = (self.print_times, self.print_positions)
            for own in self.lines.values():
                own.leaving_before(until, None, prints)
        self.ended = True
        return {"stack-lines": [], "stack-calls": [], "stack-closes": []}
