"""The two lines, read by read, at the tick, and the humps' beginnings, each with where its old stretch begins and
whether it is a flip (`root.swing_fitting.the_calls`, forward).

EVERY READ IS MADE BY CALLING `crypto_ng.tick.reads` ITSELF on the trades with a side still inside the line's span (and
the new one), with its end one nanosecond past the moment of the read; only the read not kept before is kept. Every
value is `crypto_ng.tick.line`. No sum of bought and sold and no formula is written here (the package's one own sum of
bought less sold is `prints.py` `Prints.bought_less_sold`, for the old stretch's contracts). A read is made at every
moment trades leave the span: at a row received at nanosecond t, first every moment before t that has no read yet, then
the read at t (a trade with a side, with the trades leaving at t folded in by `reads`; else the trades leaving at
exactly t, before the row's own action)."""
from bisect import bisect_right

import numpy as np

from crypto_ng.tick import reads, line

from .names import NS_PER_SECOND, SPANS, TURN_LINES

FIRST_ROOM = 1024                                      # the first room of the trades' arrays: they grow, nothing is dropped
NAMES = tuple(TURN_LINES)                              # line20, line60


class Sided:
    """The trades with a side, in tape order, in arrays that grow. Nothing is ever taken out."""

    def __init__(self):
        self.n = 0
        self.received = np.zeros(FIRST_ROOM, np.int64)
        self.is_buy = np.zeros(FIRST_ROOM, bool)
        self.size = np.zeros(FIRST_ROOM, np.int64)
        self.position = np.zeros(FIRST_ROOM, np.int64)

    def add(self, received: int, is_buy: bool, size: int, position: int) -> None:
        if self.n == len(self.received):
            for name in ("received", "is_buy", "size", "position"):
                old = getattr(self, name)
                new = np.zeros(2 * len(old), old.dtype)
                new[:len(old)] = old
                setattr(self, name, new)
        k = self.n
        self.received[k], self.is_buy[k], self.size[k], self.position[k] = received, is_buy, size, position
        self.n += 1


class Line:
    """One line: its reads (each as a dict), its value standing, and the humps that have begun."""

    def __init__(self, name: str, sided: Sided):
        self.name = name
        self.span = SPANS[TURN_LINES[name]][1] * NS_PER_SECOND
        self.sided = sided
        self.head = 0                                  # the first trade that has not left the span
        self.reads = []
        self.humps = []
        self.value = None                              # of the last read: None where nothing traded, or no read yet
        self.side = 0                                  # of the last read: +1, -1, 0 at zero or empty
        self.last_leaving = None                       # the moment of the last read of trades leaving
        # for each side, since the line was last on it: [the first read off it, that read's key, stood on the other]
        self.off = {1: None, -1: None}

    def due(self):
        """The moment the oldest trade inside the span leaves it (None: nothing is inside)."""
        return int(self.sided.received[self.head]) + self.span if self.head < self.sided.n else None

    def _called(self, until: int) -> dict:
        s, a, b = self.sided, self.head, self.sided.n
        return reads(s.received[a:b], s.is_buy[a:b], s.size[a:b], self.span, until)

    def _keep(self, got: dict, seen, prints) -> None:
        """Keeps the last read `reads` gave (the one not kept before)."""
        moment, trade = int(got["moment"][-1]), int(got["trade"][-1])
        leaving = trade < 0
        values, quiet = line(got["bought"][-1:], got["sold"][-1:])
        value = None if quiet[0] else float(values[0])
        read = dict(moment=moment, trade=None if leaving else self.head + trade, left=int(got["left"][-1]),
                    bought=int(got["bought"][-1]), sold=int(got["sold"][-1]), flow=value, nothing_traded=bool(quiet[0]),
                    position=None if leaving else int(self.sided.position[self.head + trade]), seen=seen)
        self.reads.append(read)
        side = 0 if value is None else (value > 0) - (value < 0)
        times, positions = prints
        k = bisect_right(times, moment) - 1            # the print standing when the read was made (never one later than the tick)
        key = 2 * k + leaving
        if side and side != self.side:
            since, since_key, flip = self.off[side] or (len(self.reads) - 1, key, False)
            first = 0 if since == 0 else (since_key + 1) // 2      # the first print of the old stretch
            self.humps.append(dict(line=self.name, hump=len(self.humps), side=side, read=len(self.reads) - 1,
                                   moment=moment, seen=seen, leaving=leaving, value=value, print=k,
                                   print_position=positions[k] if k >= 0 else None, key=key, first=first, flip=flip))
        for sd in (1, -1):
            if side == sd:
                self.off[sd] = None
            else:
                if self.off[sd] is None:
                    self.off[sd] = [len(self.reads) - 1, key, False]
                if side == -sd:
                    self.off[sd][2] = True
        self.value, self.side = value, side

    def _leave(self, moment: int) -> None:
        received = self.sided.received
        while self.head < self.sided.n and int(received[self.head]) + self.span == moment:
            self.head += 1

    def leaving_before(self, t: int, seen, prints) -> None:
        """Every moment before `t` at which trades leave and that has no read yet, each its own read."""
        due = self.due()
        while due is not None and due < t:
            self.leaving_at(due, seen, prints)
            due = self.due()

    def leaving_at(self, moment: int, seen, prints) -> None:
        self._keep(self._called(moment + 1), seen, prints)
        self.last_leaving = moment
        self._leave(moment)

    def trade(self, t: int, seen, prints) -> None:
        """The read of the trade just added at `t`: the trades leaving at `t` are folded into it by `reads`."""
        self._keep(self._called(t + 1), seen, prints)
        self._leave(t)
