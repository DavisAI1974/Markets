"""THE BOOK AT THE QUOTE AND BEHIND IT: the size at each price level, kept from what each row says it did to a price
line, as `root.look_ahead.the_book` keeps it, forward. Every stored row of the trade day's files comes to it in tape
order. After every row it is held to the row's own totals, level counts, best prices and best sizes."""
from bisect import bisect_left, insort

from .errors import RealTimeRootError
from .names import BUY, CLEAR, LEVELS, SELL

# what the book reads of a row
BOOK_COLUMNS = ("position_on_tape", "action", "side", "best_bid", "best_ask", "best_bid_size", "best_ask_size",
                "touched_price", "touched_line_size_before", "touched_line_size_after", "left_price",
                "left_line_size_before", "left_line_size_after", "bid_total_size", "ask_total_size", "bid_levels",
                "ask_levels")
NONE = -1                                              # an empty whole number of a row
# the two readings made here, at the quote and over the best 3 levels, of the program's level counts; `wide.py` makes those
# over 2, 5 and 10 levels and of the whole book
QUOTE, THREE = LEVELS.index(1), LEVELS.index(3)


def _whole(value) -> int:
    return NONE if value is None or value != value else int(value)


class Book:
    def __init__(self, picture=None):
        """`picture`: the orders (side, price, size) of the book picture of the first stored row; None where the stored
        rows begin at the cleared book."""
        self.picture = None if picture is None else list(picture)
        self.lines, self.prices, self.total = ({}, {}), ([], []), [0, 0]
        self.seated = None                             # which seat was taken, said at the first row
        self.rows = 0
        self.last_position = None

    def _seat(self, row) -> bool:
        """True where the picture already holds the first row's own change."""
        if row["action"] == CLEAR or self.picture is None:
            self.seated = "the cleared book"
            return False
        for side, price, size in self.picture:
            s = 0 if side == BUY else 1
            self.lines[s][price] = self.lines[s].get(price, 0) + size
            self.total[s] += size
        for s in (0, 1):
            self.prices[s].extend(sorted(self.lines[s]))
        after = self._stands(row)
        self.seated = f"a book picture that stands {'after' if after else 'before'} the first stored row's own change"
        return after

    def _put(self, s: int, price: int, was: int, now: int, position: int) -> None:
        lines, prices = self.lines[s], self.prices[s]
        held = lines.get(price, 0)
        if held != was:
            raise RealTimeRootError(f"position {position}: the line at {price} holds {held} in the book and {was} on the row")
        if now:
            if not held:
                insort(prices, price)
            lines[price] = now
        elif held:
            del lines[price]
            prices.pop(bisect_left(prices, price))
        self.total[s] += now - held

    def _stands(self, row) -> bool:
        for s, (totals, levels, best, size) in enumerate((("bid_total_size", "bid_levels", "best_bid", "best_bid_size"),
                                                          ("ask_total_size", "ask_levels", "best_ask", "best_ask_size"))):
            prices = self.prices[s]
            if self.total[s] != _whole(row[totals]) or len(prices) != _whole(row[levels]):
                return False
            top = (prices[-1] if s == 0 else prices[0]) if prices else NONE
            if top != _whole(row[best]) or (top != NONE and self.lines[s][top] != _whole(row[size])):
                return False
        return True

    def row(self, row) -> None:
        position = int(row["position_on_tape"])
        if self.last_position is not None and position <= self.last_position:
            raise RealTimeRootError(f"position {position}: the row is not in tape order")
        self.last_position = position
        holds_it = self._seat(row) if not self.rows else False
        self.rows += 1
        touched = _whole(row["touched_price"])
        if row["action"] == CLEAR:
            for s in (0, 1):
                self.lines[s].clear(), self.prices[s].clear()
            self.total[0] = self.total[1] = 0
        elif touched != NONE and not holds_it:         # a picture that already holds its row's change is not changed twice
            before, after = _whole(row["touched_line_size_before"]), _whole(row["touched_line_size_after"])
            left = _whole(row["left_price"])
            if row["side"] in (BUY, SELL):
                s = 0 if row["side"] == BUY else 1
                self._put(s, touched, before, after, position)
                if left != NONE:
                    self._put(s, left, _whole(row["left_line_size_before"]), _whole(row["left_line_size_after"]), position)
            elif not (before == after and left == NONE
                      and before in (self.lines[0].get(touched, 0), self.lines[1].get(touched, 0))):
                raise RealTimeRootError(f"position {position}: a row that names no side changed a line, or the line it "
                                        "touched is not held so")
        if not self._stands(row):
            raise RealTimeRootError(f"position {position}: the book does not stand as the row's own totals, levels, best "
                                    "price and best size")

    def one_side_empty(self) -> bool:
        return not self.prices[0] or not self.prices[1]

    def readings(self) -> tuple:
        """Which side is larger at the best quote and over the best 3 price levels (all of a side's where it has fewer):
        +1 the bids, -1 the asks, 0 no reading (equal, or a side is empty). Asked at the last row of an exchange event."""
        if self.one_side_empty():
            return 0, 0
        out = []
        for k in (LEVELS[QUOTE], LEVELS[THREE]):
            bid = sum(self.lines[0][p] for p in self.prices[0][-k:])
            ask = sum(self.lines[1][p] for p in self.prices[1][:k])
            out.append((bid > ask) - (bid < ask))
        return tuple(out)
