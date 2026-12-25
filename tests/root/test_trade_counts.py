"""The calculation `trade_counts`: the tape trades counted in the last 20 seconds, at every tick. Real tape and real
stored rows only; nothing of trade day 2023-10-18 is read. The raw tape is read for the week of 2023-10-02 alone; the
other two research trade days are read from their stored rows, through the rows gate of `root/tape.py`.

MARKETS_DATA is the markets-data checkout (the raw tape); ROOT_ROWS is the folder that holds the stored files of each
trade day, in `<yyyymmdd>/` or `rows-<yyyymmdd>/`. A missing file fails the check; nothing is skipped."""
import bisect
import datetime as dt
import itertools
import os
from pathlib import Path

import pytest

from root import part2, tape
from root.calcs import flow_peak as F
from root.calcs import trade_counts as C

REPO = Path(__file__).resolve().parents[2]
TAPE = Path(os.environ.get('MARKETS_DATA', REPO.parent / 'markets-data')) / 'data' / 'nymex_mbo' / 'ng_v0_oct2023'
ROWS = Path(os.environ.get('ROOT_ROWS', REPO.parent))
DAY = dt.date(2023, 10, 2)
DAYS = [dt.date(2023, 10, d) for d in (2, 3, 17)]
STRETCH = 60000                  # the first ticks of trade day Oct 2, as tests/root/test_flow_peak.py reads them
FURTHER_BACK_NS = 2 * F.FLOW_SPAN_NS          # a counter started at a later tick is fed from this far back
# program starts with a later trade of their own nanosecond (builder 993, and counted again here)
STARTS_WITH_LATER_TRADES = {DAYS[0]: 26, DAYS[1]: 28, DAYS[2]: 33}


def day_folder(day):
    name = f'{day:%Y%m%d}'
    return ROWS / name if (ROWS / name).is_dir() else ROWS / f'rows-{name}'


class Ticks:
    """Real ticks in tape order, (position, received, action, side), with a count of their trades made straight from
    them: by the place on the tape, or with every trade of the tick's own nanosecond."""

    def __init__(self, ticks):
        self.ticks = ticks
        self.received = [t[1] for t in ticks]
        self.trade_index, self.trade_received, self.before = [], [], [(0, 0, 0)]
        for k, (_, received, action, side) in enumerate(ticks):
            if action == F.TRADE:
                which = (side == F.BUY, side == F.SELL, side not in (F.BUY, F.SELL))
                self.trade_index.append(k)
                self.trade_received.append(received)
                self.before.append(tuple(a + int(b) for a, b in zip(self.before[-1], which)))

    def _between(self, k, high, span):
        low = bisect.bisect_right(self.trade_received, self.received[k] - span)
        return tuple(a - b for a, b in zip(self.before[high], self.before[low]))

    def by_place(self, k, span=F.FLOW_SPAN_NS):
        return self._between(k, bisect.bisect_right(self.trade_index, k), span)

    def whole_nanosecond(self, k):
        return self._between(k, bisect.bisect_right(self.trade_received, self.received[k]), F.FLOW_SPAN_NS)

    def later_trades(self, k):
        """The trades at later places of tick k's own nanosecond, each side."""
        later = [0, 0, 0]
        for i in self.trade_index[bisect.bisect_right(self.trade_index, k):]:
            if self.ticks[i][1] != self.received[k]:
                break
            side = self.ticks[i][3]
            later[0 if side == F.BUY else 1 if side == F.SELL else 2] += 1
        return tuple(later)

    def fed_from(self, k, back_ns):
        """A fresh counter fed only the ticks received within `back_ns` up to tick k's place."""
        calc, values = C.TradeCounts(), None
        first = bisect.bisect_left(self.received, self.received[k] - back_ns)
        for position, received, action, side in self.ticks[first:k + 1]:
            values = calc.tick(position, received, action, side)
        return values, calc


@pytest.fixture(scope='module')
def week():
    return tape.read_week(TAPE, DAY)


@pytest.fixture(scope='module')
def stretch(week):
    records = list(itertools.islice(part2.gated(week, DAY), STRETCH))
    ticks = Ticks([(p, int(r['ts_recv']), bytes(r['action']), bytes(r['side'])) for p, r in records])
    return records, ticks, list(C.calculate(iter(records)))


@pytest.fixture(scope='module')
def stored():
    """The stored rows of each research trade day, through the rows gate. The rows hold `action` and `side` as text;
    the calculation reads the tape's bytes."""
    held = {}

    def of(day):
        if day not in held:
            gate = tape.rows_for_calculations(day_folder(day), day, ['received_time_ns', 'action', 'side'])
            held[day] = Ticks([(p, r, a.encode(), s.encode()) for p, (r, a, s) in gate])
        return held[day]
    return of


def beside(name, day, columns):
    import pyarrow.parquet as pq
    files = sorted(day_folder(day).glob(f'{name}-{day:%Y%m%d}-part*.parquet'))
    assert files, f'no {name} of {day} under {day_folder(day)}'
    out = {}
    for path in files:
        table = pq.read_table(path, columns=['position_on_tape'] + columns)
        out.update(zip(table.column(0).to_pylist(), zip(*(table.column(c).to_pylist() for c in columns))))
    return out


def test_a_count_is_zero_exactly_where_the_size_is_zero_and_never_above_it(stretch):
    records, _, out = stretch
    sizes = ['flow_bought_20s', 'flow_sold_20s', 'flow_no_side_20s']
    kept = beside('calc-flow_peak', DAY, sizes)
    at = [F.NAMES.index(name) for name in sizes]
    seen = [set(), set(), set()]
    assert C.NAMES == ['trades_bought_20s', 'trades_sold_20s', 'trades_no_side_20s']
    assert len(out) == len(records) == STRETCH
    for (position, counts), (again, flow) in zip(out, F.calculate(iter(records))):
        assert position == again
        for side, (count, size, stored_size) in enumerate(zip(counts, (flow[k] for k in at), kept[position])):
            assert size == stored_size
            assert (count == 0) == (size == 0), (position, side, count, size)
            assert 0 <= count <= size, (position, side, count, size)
            seen[side].add(count > 0)
    assert seen == [{True, False}] * 3                  # each side is met both at zero and above it


def test_the_counts_are_the_stretchs_own_trades_counted_straight_at_every_tick(stretch):
    _, ticks, out = stretch
    assert [position for position, _ in out] == [t[0] for t in ticks.ticks]
    for k, (position, counts) in enumerate(out):
        assert counts == ticks.by_place(k), position


def test_a_row_holds_no_trade_at_a_later_place_of_its_own_nanosecond(stretch):
    _, ticks, out = stretch
    shared = 0
    for k, (position, counts) in enumerate(out):
        later = ticks.later_trades(k)
        if any(later):
            shared += 1
            assert counts == ticks.by_place(k), position
            assert tuple(a - b for a, b in zip(ticks.whole_nanosecond(k), counts)) == later, position
    assert shared == 293


@pytest.mark.parametrize('day', DAYS, ids=str)
def test_every_program_start_with_later_trades_of_its_nanosecond_is_counted_strictly(day, stored, stretch):
    import pyarrow.parquet as pq
    program = day_folder(day) / 'crypto-ng-tick' / f'crypto-ng-tick-program-trades-{day:%Y%m%d}.parquet'
    starts = pq.read_table(program, columns=['onset_position_on_tape']).column(0).to_pylist()
    ticks = stored(day)
    index = {t[0]: k for k, t in enumerate(ticks.ticks)}
    forward = dict(stretch[2]) if day == DAY else {}
    checked = left_behind = in_the_stretch = 0
    for position in starts:
        k = index[position]
        later = ticks.later_trades(k)
        if not any(later):
            continue
        checked += 1
        counts, calc = ticks.fed_from(k, FURTHER_BACK_NS)
        assert counts == ticks.by_place(k), position
        assert tuple(a - b for a, b in zip(ticks.whole_nanosecond(k), counts)) == later, position
        left_behind += calc.counts['trades'] - sum(counts)
        if position in forward:
            in_the_stretch += 1
            assert counts == forward[position], position
    assert checked == STARTS_WITH_LATER_TRADES[day]
    assert left_behind > 0                              # trades left the 20 seconds as well as entered
    assert in_the_stretch == (8 if day == DAY else 0)


@pytest.mark.parametrize('day', DAYS, ids=str)
def test_a_trade_exactly_the_span_old_is_out(day, stored, monkeypatch):
    """At 20 seconds no real tick falls exactly on the edge on the three research trade days (0, 0, 0). The edge is
    checked with the span set to a real gap between two real records; the trades and ticks are unchanged."""
    ticks = stored(day)
    trade = ticks.trade_index[bisect.bisect_left(ticks.trade_index, 1000)]
    k = next(n for n in range(trade + 500, len(ticks.ticks)) if ticks.received[n] > ticks.received[trade])
    gap = ticks.received[k] - ticks.received[trade]
    monkeypatch.setattr(F, 'FLOW_SPAN_NS', gap)
    counts, _ = ticks.fed_from(k, 2 * gap)
    closed = ticks.by_place(k, gap + 1)                 # the edge held in: every trade received at now - gap or later
    assert counts == ticks.by_place(k, gap)
    assert sum(closed) > sum(counts)


def test_a_cut_between_two_trades_of_one_nanosecond_changes_nothing_before_it(stretch):
    records, ticks, out = stretch
    pairs = [i for i, j in zip(ticks.trade_index, ticks.trade_index[1:]) if ticks.received[i] == ticks.received[j]]
    cut = pairs[len(pairs) // 2] + 1
    assert list(C.calculate(iter(records[:cut]))) == out[:cut]


def test_a_received_time_that_goes_backwards_is_refused(stretch):
    _, ticks, _ = stretch
    calc = C.TradeCounts()
    first, later = ticks.ticks[0], next(t for t in ticks.ticks if t[1] > ticks.ticks[0][1])
    calc.tick(*later)
    with pytest.raises(ValueError, match='goes backwards'):
        calc.tick(*first)                               # change: two real ticks, given in the wrong order
