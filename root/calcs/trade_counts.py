"""ROOT part 2, calculation `trade_counts`: the tape trades counted in the last 20 seconds, at every tick.

The wiring build plan, job B (markets-data WIRING_BUILD_PLAN_20261225.md; H-17). `flow_peak` holds the SIZE bought,
sold and with no side in those 20 seconds; this holds the COUNT of tape trades, each side its own column, none left
out, and nothing else: no level, no average, no cost.

Read strictly at the tick: a row counts the trades given to the calculation up to and including that tick, so never
one at a later place of the same nanosecond, and of those the ones received less than 20 seconds before it, by
`flow_peak`'s own rule (a trade exactly 20 seconds old is out). The span and the tape's codes are `flow_peak`'s. The
count starts at zero at the open of each trade day; one `TradeCounts` is one trade day. Ticks reach it only through
`tape.for_calculations()`.
"""
from __future__ import annotations

import collections

from root.calcs import flow_peak

COLUMNS = [
    ('trades_bought_20s', 'Tape trades bought by aggressors in the last 20 seconds, this tick included. A count, not a '
     'size.'),
    ('trades_sold_20s', 'Tape trades sold by aggressors in the last 20 seconds, this tick included. A count, not a '
     'size.'),
    ('trades_no_side_20s', 'Tape trades of the last 20 seconds that the tape gives no side for. In neither count '
     'above.'),
]
NAMES = [name for name, _ in COLUMNS]
TEXT = set()
YES_NO = set()
DECIMALS = set()
TABLES = {}                                            # this calculation keeps no table beside the rows
BOUGHT, SOLD, NO_SIDE = range(len(NAMES))              # which column a trade is counted in


class TradeCounts:
    """One trade day, forward only. `tick()` takes the next tick and gives that tick's values in NAMES order."""

    def __init__(self):
        self.window = collections.deque()              # the trades of the last 20 seconds: (received, column)
        self.held = [0] * len(NAMES)
        self.last_received = None
        self.counts = collections.Counter()

    def tick(self, position: int, received: int, action, side) -> tuple:
        if self.last_received is not None and received < self.last_received:
            raise ValueError(f'the received time goes backwards at position {position}: the 20 seconds cannot be '
                             f'measured on it')
        self.last_received = received
        while self.window and self.window[0][0] + flow_peak.FLOW_SPAN_NS <= received:
            self.held[self.window.popleft()[1]] -= 1
        if action == flow_peak.TRADE:
            column = BOUGHT if side == flow_peak.BUY else SOLD if side == flow_peak.SELL else NO_SIDE
            self.window.append((received, column))
            self.held[column] += 1
            self.counts['trades'] += 1
        self.counts['ticks'] += 1
        return tuple(self.held)

    def result(self) -> dict:
        return dict(self.counts)


def calculate(ticks, counts: dict | None = None, tables: dict | None = None):
    """(position, values in NAMES order) for every tick of ONE trade day. `ticks` gives (position, record) in tape
    order and must come from `tape.for_calculations()`. `counts`, when given, receives the counts of the run. This
    calculation keeps no table beside the rows, so `tables` is left as it is."""
    calc = TradeCounts()
    for position, record in ticks:
        yield position, calc.tick(position, int(record['ts_recv']), bytes(record['action']), bytes(record['side']))
    if counts is not None:
        counts.update(calc.result())
