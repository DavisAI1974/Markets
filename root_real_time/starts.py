"""The lows and the five kinds of start, both ways, one print at a time: the statements of `root.swing_candidates.
new_prices` and `root.swing_lows.the_starts`, read forward.

For each way the prices are turned over (`q = way * steps`), so "low", "below" and "above" mean the trade's way. A LOW
is a print at a price different from the print before it, below it on the turned prices. Every low is carried:
  unbroken  in a pile ordered by price, until a print below it breaks it;
  pending   until the first print at another price (the `above` start);
  higher    in groups of lows that share the highest print since their `above` print (and where it first printed): a
            print above it either meets a dip whose lowest print stayed above the low (the `higher` start) or makes the
            new highest print;
  broken    until a print is back at or above it (the `back` start), with the deepest print of the stay below."""
import heapq
from bisect import bisect_left

from .names import ORDER

WAYS = (1, -1)                                         # a buy at a low first, then a sell at a high (the number's order)


class Low:
    __slots__ = ("level", "print", "broken")

    def __init__(self, level: int, number: int):
        self.level, self.print = level, number
        self.broken = False


class Way:
    """Everything carried for one way."""

    def __init__(self, sd: int):
        self.sd = sd
        self.previous = None                           # the turned price of the print before
        self.unbroken = []                             # lows, price never falling from bottom to top
        self.pending = None                            # the low waiting for the first print at another price
        self.broken = []                               # heap of (level, order, the print that broke it, the low's print)
        self.groups = []                               # [highest, the print it first printed, heap of (level, order, low)]
        self.lowest_values, self.lowest_prints = [], []        # for "the lowest print from print b on"
        self.order = 0

    def _lowest_from(self, print_number: int) -> int:
        return self.lowest_values[bisect_left(self.lowest_prints, print_number)]

    def step(self, p: int, steps: int, emit) -> bool:
        """One print, number `p`. `emit(prefix, way, level, the low's print)` for every start decided at it. True: the print is a low."""
        q = self.sd * steps
        while self.unbroken and self.unbroken[-1].level > q:
            low = self.unbroken.pop()
            low.broken = True
            self.order += 1
            heapq.heappush(self.broken, (low.level, self.order, p, low.print))
        while self.broken and self.broken[0][0] <= q:
            _, _, broke, of = heapq.heappop(self.broken)
            emit("back", self.sd, self._lowest_from(broke), of)
        self._higher(p, q, emit)
        if self.pending is not None and q != self.pending.level:
            low, self.pending = self.pending, None
            if q > low.level:
                emit("above", self.sd, low.level, low.print)
                self.order += 1
                if self.groups and self.groups[-1][0] == q and self.groups[-1][1] == p:
                    heapq.heappush(self.groups[-1][2], (low.level, self.order, low))
                else:
                    self.groups.append([q, p, [(low.level, self.order, low)]])
        while self.lowest_values and self.lowest_values[-1] >= q:
            self.lowest_values.pop(), self.lowest_prints.pop()
        self.lowest_values.append(q), self.lowest_prints.append(p)
        is_low = self.previous is not None and q < self.previous
        if is_low:
            low = Low(q, p)
            self.unbroken.append(low)
            self.pending = low
            emit("at_the_low", self.sd, q, p)
        self.previous = q
        return is_low

    def _higher(self, p: int, q: int, emit) -> None:
        """The groups whose highest print this print passes: each either gives `higher` starts (its dip stayed above
        their lows) or joins the new highest print."""
        passed = None
        while self.groups and self.groups[-1][0] < q:
            highest, at, lows = self.groups.pop()
            dip = self._lowest_from(at)                 # the lowest print since that highest print, this print not in it
            if dip < highest:
                while lows and lows[0][0] < dip:
                    _, _, low = heapq.heappop(lows)
                    if not low.broken:
                        emit("higher_under_the_low", self.sd, low.level, low.print)
                        emit("higher_under_the_higher_low", self.sd, dip, low.print)
            if passed is None or len(passed) < len(lows):
                passed, lows = lows, passed or []
            for entry in lows:
                heapq.heappush(passed, entry)
        if passed:
            self.groups.append([q, p, passed])


class Starts:
    """Both ways. `step` gives the starts decided at a print, in the order of their number, each once."""

    def __init__(self):
        self.ways = [Way(sd) for sd in WAYS]
        self.lows = []                                 # (print number, way +1 up or -1 down), in tape order
        self.earliest = {}                             # of the last print: (kind, way, level) -> its earliest low's print

    def step(self, p: int, steps: int) -> list:
        found = {}

        def emit(prefix, sd, level, of):
            key = (ORDER.index(prefix), -sd, level)
            found[key] = min(of, found.get(key, of))
        for way in self.ways:
            if way.step(p, steps, emit):
                self.lows.append((p, way.sd))
        self.earliest = {(ORDER[kind], -minus, level): found[(kind, minus, level)] for kind, minus, level in found}
        return [(ORDER[kind], -minus, level) for kind, minus, level in sorted(found)]
