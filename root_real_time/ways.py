"""THE TEN WAYS OUT OF A LINE that is not apart, forward: the print bail and the quote bail, bail 2, bail 3 (with the
first later print beyond the level as its condition), the exit state, the ride exit, the guard that moves up (print form and
quote form), and the two made from others: the first of bail 2, bail 3 and the exit state, and the handover. The statements
of `root.swing_trades.trades`, `ride_exit` and `the_guard` (and so `root.swing_fitting.ways_out`), each as a wait that ends
at a later tick. A way closes at a tick after the line's origin, never before and never at it; the quote bail and the quote
form of the guard are also read AT the origin, on its settled quote, and said there with the line. Nothing walks back over
the prints: the lines that share a highest print since their start print are held together, and the lowest print of a span is
read from the running lay of lowest and highest prices the prints already keep.

Every price here is in steps turned the line's way (`sd * steps`), so "below" means against the trade for both ways."""
import heapq
from bisect import bisect_left, bisect_right, insort

from .errors import RealTimeRootError
from .names import AT_ORIGIN, AT_THE_ORIGIN_WORDS, NO_LIFE, OUT_NAMES, WAYS_AT_THE_ORIGIN

WAYS = tuple(OUT_NAMES)                                # THE ONE LIST OF THE WAYS, read here and by the compare
_MADE_HERE = ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q", "j1", "j2")
if sorted(WAYS) != sorted(_MADE_HERE) or sorted(WAYS_AT_THE_ORIGIN) != ["bq", "x3q"]:
    raise RealTimeRootError("the stored program's ways out are not the ones made here")
FIRST_OF = ("b2", "b3", "x1")                          # j1: whichever speaks first
BEFORE = ("b2", "b3")                                  # j2: before the dipole has come over to the trade
GUARDS = ("x3p", "x3q")


def lowest_turned(prints, sd: int, first: int, last: int) -> int:
    """The lowest, turned the line's way, of the prints `first` to `last`, both in."""
    return prints.lowest.of(first, last) if sd == 1 else -prints.highest.of(first, last)


class Carried:
    """What the ride exit and the guard carry from the start print on: the highest print since it (it in), the print that
    first stood at that highest, and the guard."""
    __slots__ = ("sd", "level", "high", "since", "guard")

    def __init__(self, sd: int, level: int, p: int, steps: int):
        self.sd, self.level = sd, level
        self.high, self.since, self.guard = sd * steps, p, level

    def a_print(self, prints, i: int) -> None:
        """A print of the start's own exchange event after the start print: the bookkeeping only, nothing closes."""
        v = self.sd * prints.steps[i]
        if v > self.high:
            dip = lowest_turned(prints, self.sd, self.since + 1, i - 1) if i - 1 >= self.since + 1 else self.high
            if dip < self.high and dip > self.guard:
                self.guard = dip
            self.high, self.since = v, i


class Wait:
    """One line that is not apart, from its origin on."""
    __slots__ = ("n", "table", "key", "sd", "level", "guard", "waiting", "b1", "come")

    def __init__(self, n: int, table: int, key: int, carried: Carried):
        self.n, self.table, self.key = n, table, key
        self.sd, self.level, self.guard = carried.sd, carried.level, carried.guard
        self.waiting = set(WAYS)
        self.b1 = None                                 # the tick of the first print beyond the level
        self.come = False                              # the dipole has been with the trade at or after the origin


class High:
    """The open lines whose highest print since the start print is the same."""

    def __init__(self):
        self.ride = []                                 # (level, line number) in order: the ride exit's waits
        self.subs = []                                 # [the print that first stood there, heap of (guard, line number)]


class Side:
    """Every wait of one way (bought: sd 1; sold: sd -1)."""

    def __init__(self, sd: int):
        self.sd = sd
        self.b2 = []                                   # heap of (-level, line number)
        self.x1 = []
        self.first_under = []                          # heap of (-level, line number): no print below the level yet
        self.awaiting_up = []                          # that print has come: the next print above the one before it
        self.below = []                                # heap of (-price, line number): the next print under that price
        self.bq = []                                   # heap of (-level, line number): the own-side quote under it
        self.guards = []                               # the print form: heap of (-guard, line number), stale ones passed over
        self.quote_guards = []                         # the quote form: the same
        self.not_come = []                             # lines whose dipole has not come over
        self.highs, self.at = [], {}                   # the highest prints in order, and each one's High


class Ways:
    def __init__(self, prints):
        self.prints = prints
        self.sides = {1: Side(1), -1: Side(-1)}
        self.lines = []                                # every line added, by its number
        self.open = 0
        self.most_open = 0
        self.b1 = {}                                   # (table, key) -> the tick of bail 1
        self._closed = []

    def add(self, table: int, key: int, carried: Carried, own, line60: int) -> dict:
        """A line at its origin. Called after the closes of that tick: nothing closes after it at its own origin. `own`: the
        own-side quote of the origin's row, turned the line's way (None: no quote); `line60`: the side of zero the 60-second
        line stands on at the origin. Gives {way: word} of the ways that close AT the origin."""
        line = Wait(len(self.lines), table, key, carried)
        self.lines.append(line)
        side = self.sides[line.sd]
        said = {}
        heapq.heappush(side.b2, (-line.level, line.n))
        heapq.heappush(side.first_under, (-line.level, line.n))
        side.x1.append(line.n)
        if own is not None and own < line.level:
            said["bq"] = AT_THE_ORIGIN_WORDS[NO_LIFE]
            line.waiting.discard("bq")
        else:
            heapq.heappush(side.bq, (-line.level, line.n))
        if own is not None and own < line.guard:
            said["x3q"] = AT_THE_ORIGIN_WORDS[AT_ORIGIN]
            line.waiting.discard("x3q")
        else:
            heapq.heappush(side.quote_guards, (-line.guard, line.n))
        if line.sd * line60 == 1:
            line.come = True
        else:
            side.not_come.append(line.n)
        group = self._high(side, carried.high)
        insort(group.ride, (line.level, line.n))
        heapq.heappush(side.guards, (-line.guard, line.n))
        group.subs.append([carried.since, [(line.guard, line.n)]])
        self.open += 1
        self.most_open = max(self.most_open, self.open)
        return said

    @staticmethod
    def _high(side: Side, high: int) -> High:
        group = side.at.get(high)
        if group is None:
            group = side.at[high] = High()
            insort(side.highs, high)
        return group

    def _close(self, line: Wait, way: str) -> None:
        """`way` closes at this tick, and with it the two ways made from it."""
        ways = [way]
        if way in FIRST_OF and "j1" in line.waiting:
            ways.append("j1")
        if "j2" in line.waiting and (way == "x1" or (way in BEFORE and not line.come)):
            ways.append("j2")
        for w in ways:
            line.waiting.discard(w)
            self._closed.append((line.table, line.key, w))
        if not line.waiting:
            self.open -= 1

    def _print(self, side: Side, i: int) -> None:
        """The part of the waits that only a print ends: the guard, then the highest print, then the ride, bail 3, bail 1."""
        sd = side.sd
        v = sd * self.prints.steps[i]
        while side.guards and -side.guards[0][0] > v:  # below the guard as it stood before this print
            guard, n = heapq.heappop(side.guards)
            line = self.lines[n]
            if "x3p" in line.waiting and line.guard == -guard:
                self._close(line, "x3p")

        if side.highs and side.highs[0] < v:           # a new highest print for the lines under it
            merged_ride, merged = [], []
            while side.highs and side.highs[0] < v:
                high = side.highs.pop(0)
                group = side.at.pop(high)
                for since, heap in group.subs:
                    if i - 1 >= since + 1:
                        dip = lowest_turned(self.prints, sd, since + 1, i - 1)
                        if dip < high:
                            raised = []
                            while heap and heap[0][0] < dip:
                                _, n = heapq.heappop(heap)
                                line = self.lines[n]
                                if "x3p" in line.waiting or "x3q" in line.waiting:
                                    line.guard = dip
                                    if "x3p" in line.waiting:
                                        heapq.heappush(side.guards, (-dip, n))
                                    if "x3q" in line.waiting:
                                        heapq.heappush(side.quote_guards, (-dip, n))
                                    raised.append(n)
                            for n in raised:
                                heapq.heappush(heap, (dip, n))
                    if len(heap) > len(merged):
                        merged, heap = heap, merged
                    for entry in heap:
                        heapq.heappush(merged, entry)
                if len(group.ride) > len(merged_ride):
                    merged_ride, group.ride = group.ride, merged_ride
                for entry in group.ride:
                    insort(merged_ride, entry)
            group = self._high(side, v)
            for entry in merged_ride:
                insort(group.ride, entry)
            if merged:
                group.subs.append([i, merged])

    def _ride(self, side: Side, i: int) -> None:
        """Both lines against the trade at this print's tick: back more than half from a highest print above the level."""
        v = side.sd * self.prints.steps[i]
        for high in side.highs[bisect_right(side.highs, v):]:
            ride = side.at[high].ride
            first = bisect_left(ride, (2 * v - high + 1, -1))
            last = bisect_left(ride, (high, -1))
            if first < last:
                for _, n in ride[first:last]:
                    self._close(self.lines[n], "x2")
                del ride[first:last]

    def _bail3(self, side: Side, i: int, position: int) -> None:
        v = side.sd * self.prints.steps[i]
        while side.below and -side.below[0][0] > v:
            _, n = heapq.heappop(side.below)
            self._close(self.lines[n], "b3")
        if side.awaiting_up:
            previous = side.sd * self.prints.steps[i - 1]
            if v > previous:
                for n in side.awaiting_up:
                    heapq.heappush(side.below, (-previous, n))
                side.awaiting_up = []
        while side.first_under and -side.first_under[0][0] > v:
            _, n = heapq.heappop(side.first_under)
            line = self.lines[n]
            line.b1 = position
            self.b1[(line.table, line.key)] = position
            side.awaiting_up.append(n)
            self._close(line, "b1")

    def _quote(self, side: Side, own: int) -> None:
        """An exchange event's end: the own-side quote against each level (quote bail) and each guard (quote form)."""
        while side.bq and -side.bq[0][0] > own:
            _, n = heapq.heappop(side.bq)
            self._close(self.lines[n], "bq")
        while side.quote_guards and -side.quote_guards[0][0] > own:
            guard, n = heapq.heappop(side.quote_guards)
            line = self.lines[n]
            if "x3q" in line.waiting and line.guard == -guard:
                self._close(line, "x3q")

    def tick(self, is_print: bool, position: int, received: int, line20: int, line60: int, ends: bool, bid, ask) -> list:
        """One tick. `line20`, `line60`: the side of zero each line's value stands on at the tick (+1, -1, 0); `ends`: the
        row ends its exchange event; `bid`, `ask`: its best quotes in steps (None: none). Gives the rows of the closes of
        this tick, by table, key, then the way's name."""
        if not self.lines:
            return []
        self._closed = []
        for sd, side in self.sides.items():
            s20, s60 = sd * line20, sd * line60
            if s60 == 1 and side.not_come:             # before this tick's closes: bail 2 or 3 at this tick is not "before"
                for n in side.not_come:
                    self.lines[n].come = True
                side.not_come = []
            if is_print:
                i = len(self.prints.steps) - 1
                self._print(side, i)
                if s20 == -1 and s60 == -1:
                    self._ride(side, i)
                self._bail3(side, i, position)
            quote = bid if sd == 1 else ask
            if ends and quote is not None:             # after this tick's print: the guard after every print up to here
                self._quote(side, sd * quote)
            if s20 == -1 and s60 != 1 and self.prints.steps and side.b2:
                standing = sd * self.prints.steps[-1]
                while side.b2 and -side.b2[0][0] > standing:
                    _, n = heapq.heappop(side.b2)
                    self._close(self.lines[n], "b2")
            if s20 == -1 and s60 == 1 and side.x1:
                for n in side.x1:
                    self._close(self.lines[n], "x1")
                side.x1 = []
        return [dict(table=table, key=key, way=way, close_position_on_tape=position, close_received_ns=received)
                for table, key, way in sorted(self._closed)]

    def still_open(self) -> dict:
        """The lines whose way has not closed, by way."""
        return {way: sum(way in line.waiting for line in self.lines) for way in WAYS}
