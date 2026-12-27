"""The prints so far, kept so that a call's old stretch is read from running sums and from a lay of lowest and highest
prices over spans of prints, never by walking back over the prints."""
from bisect import bisect_right


class Spans:
    """The lowest (or highest) of any span of the values appended so far. Row j holds, at place i, the pick of the 2^j
    values from i on; rows only grow."""

    def __init__(self, pick):
        self.pick = pick
        self.rows = [[]]

    def add(self, value: int) -> None:
        self.rows[0].append(value)
        n, j = len(self.rows[0]), 1
        while (1 << j) <= n:
            if j == len(self.rows):
                self.rows.append([])
            below = self.rows[j - 1]
            self.rows[j].append(self.pick(below[n - (1 << j)], below[n - (1 << (j - 1))]))
            j += 1

    def of(self, first: int, last: int) -> int:
        """Of the values `first` to `last`, both in."""
        j = (last - first + 1).bit_length() - 1
        return self.pick(self.rows[j][first], self.rows[j][last - (1 << j) + 1])


class Prints:
    def __init__(self):
        self.times, self.positions, self.steps = [], [], []
        self.bought_less_sold = [0]                    # running, up to each print
        self.lowest, self.highest = Spans(min), Spans(max)
        self.at_price = {}                             # price in steps -> the prints at it, in order

    def add(self, received: int, position: int, steps: int, signed_size: int) -> None:
        self.at_price.setdefault(steps, []).append(len(self.steps))
        self.times.append(received), self.positions.append(position), self.steps.append(steps)
        self.bought_less_sold.append(self.bought_less_sold[-1] + signed_size)
        self.lowest.add(steps), self.highest.add(steps)

    def old_stretch(self, sd: int, first: int, k: int, leaving: bool) -> tuple:
        """The low of a hump and the four figures of the old stretch before it: `first` the stretch's first print, `k`
        the print standing at the hump's first read, `leaving` true where trades leaving made that read. Gives (the low
        as a turned price, or None; the four figures by their short names)."""
        last = k if leaving else k - 1
        count = max(last - first + 1, 0)
        figures = dict(prints=count, contracts=0, print_steps=0, fall_into_the_low=None)
        if count:
            figures["contracts"] = -sd * (self.bought_less_sold[last + 1] - self.bought_less_sold[first])
            figures["print_steps"] = None if first == 0 else sd * (self.steps[first - 1] - self.steps[last])
        if k < 0:
            return None, figures
        from_ = min(first, k)
        price = (self.lowest if sd == 1 else self.highest).of(from_, k)
        places = self.at_price[price]
        low_at = places[bisect_right(places, k) - 1]   # the last print at that price
        top = (self.highest if sd == 1 else self.lowest).of(max(first - 1, 0), low_at)
        figures["fall_into_the_low"] = sd * (top - price)
        return sd * price, figures
