"""The check of `root.swing_fitting` (the bigger swings, the fitting: the calls of the two stored lines, and the new columns
on every start). Made on the REAL stored tape of a research trade day (no made-up numbers); skipped, with its reason,
where the daily files are not on the machine.

The two tables the program WRITES are read back and made again BY SECOND METHODS:
  every call is found again by a plain walk over the line's stored reads (its side before, whether it is a flip, how it
  began), with its old stretch, its four figures, its low and which print the low is by a plain pass over the prints; its
  tick, whether the decider's column shows it there, its origin and a break inside the origin's own event by a plain walk
  along the rows the gate passes; where each figure stands among the flips before it, the count of flips in its 51 forms,
  the contract figure and the first flip by a pass that keeps only what it has seen and counts anew from that;
  THE TEN WAYS OUT of the new program, run on every start of the placed join table, give back that table on every line and
  every column of a way out;
  for one call and one start in every so many, ONE PLAIN WALK TICK BY TICK finds again every way out's closing tick, the
  hold state at the origin and at every close, every print each hold spoke at, what followed each, and the first going back;
  every start's last and next call of each line by a plain search of the written table of calls, with everything copied
  from them, and the count turning by a plain walk along the calls;
  the look-ahead's states at the origin by a walk back over the reading's own moments, and the two lines' sides there
  against the join table's own on every line;
  the clock, the later extreme, the highs still unbroken and the way back in by plain passes;
  and, with the tape CUT at an exchange event's end, everything known up to the cut is the same.
Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import collections
import hashlib
import math
import os
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from root import leg_renders as LR
from root import look_ahead as LA
from root import price_swings as PS
from root import swing_fitting as SF
from root import swing_lows as SL
from root import swing_trades as SW
from root import tape
from root.trade_renders import trade_day_bounds

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
FILES = SF.placed(ROWS, DAY)
there = pytest.mark.skipif(not all(p.exists() for p in (ROWS / "crypto-ng-tick", *FILES.values(), ROWS / "afterwards" / "look-ahead")),
                           reason="the stored tables of %s (the tick tables and the placed tables of steps 2, 3 and 6) are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}
UNIT = 10 ** 9 // PS.STEPS_PER_DOLLAR                  # a price step in the stored rows' price unit
GATE_COLUMNS = ["received_time_ns", "exchange_event", "action", "price", "best_bid", "best_ask", "best_bid_size", "best_ask_size"]
EVERY = int(os.environ.get("WALK_ONE_LINE_IN", "10"))  # the plain walks are made for one line in this many, of every kind and way
STOOD = SW.STANDS
WALKED = ("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q")
LINE_COLUMN = dict(line20="e20", line60="d60")


def empty(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def same(a, b) -> bool:
    return (empty(a) and empty(b)) or (not empty(a) and not empty(b) and a == b)


def steps_of(value):
    if value is None:
        return None
    assert value % UNIT == 0
    return value // UNIT


def side_of(value, sd) -> int:
    return 0 if empty(value) else (sd * value > 0) - (sd * value < 0)


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow as pa
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("swing-fitting")
    C, join, files = SF.read(DAY, ROWS)
    receipt = SF.write(DAY, ROWS, out, C, join, files)
    calls = pq.read_table(out / f"research-fitting-calls-{DAY}.parquet").to_pydict()
    starts = pq.read_table(out / f"research-fitting-starts-{DAY}.parquet").to_pydict()
    j = pq.read_table(FILES["join"]).to_pydict()                                          # the placed join table, whole
    position, got = [], {name: [] for name in GATE_COLUMNS}
    for at, values in tape.rows_for_calculations(ROWS, TRADE_DAY, GATE_COLUMNS):          # the rows of the trade day, through the gate, as plain lists
        position.append(at)
        for name, value in zip(GATE_COLUMNS, values):
            got[name].append(value)
    trade = [a == "T" for a in got["action"]]
    lines = pa.concat_tables([pq.read_table(p, columns=["position_on_tape", "exhaustion_20s", "dipole_60s"])
                              for p in sorted(ROWS.glob(f"calc-research_columns-{DAY}-part*.parquet"))]).to_pydict()
    where = {p: i for i, p in enumerate(lines["position_on_tape"])}                       # the columns hold every stored row; the gate's rows are taken
    lines = {name: [lines[name][where[p]] for p in position] for name in ("exhaustion_20s", "dipole_60s")}
    total, event = len(position), got["exchange_event"]
    ends = [i + 1 == total or event[i + 1] != event[i] for i in range(total)]             # an event ends where its number changes (the program reads the flag)
    g = dict(position=position, received=got["received_time_ns"], ends=ends, trade=trade,
             price=[steps_of(v) if t else None for v, t in zip(got["price"], trade)], bid=[steps_of(v) for v in got["best_bid"]],
             ask=[steps_of(v) for v in got["best_ask"]], bid_size=got["best_bid_size"], ask_size=got["best_ask_size"],
             e20=lines["exhaustion_20s"], d60=lines["dipole_60s"])
    g["row_of"] = {p: i for i, p in enumerate(position)}
    g["prints"] = [i for i, t in enumerate(trade) if t]                                   # the rows of the prints, in tape order
    g["ends_upto"] = np.cumsum(g["ends"]).tolist()                                        # exchange events ended up to and with each row
    g["prints_upto"] = np.cumsum(trade).tolist()                                          # prints up to and with each row
    folder = ROWS / "crypto-ng-tick"
    t = pq.read_table(folder / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "price", "side", "size"]).to_pydict()
    kept = len(g["prints"])                                                               # the stored tape trades of the trade day, as the gate's rows hold them
    assert t["position_on_tape"][:kept] == [position[i] for i in g["prints"]]
    prints = dict(position=t["position_on_tape"][:kept], time=t["received_time_ns"][:kept],
                  steps=[g["price"][i] for i in g["prints"]],                             # each print's price as the gate's own row holds it
                  signed=[s * (1 if b == LA.BOUGHT else -1 if b == LA.SOLD else 0) for s, b in zip(t["size"][:kept], t["side"][:kept])])
    prints["number"] = {p: k for k, p in enumerate(prints["position"])}
    assert prints["time"] == [g["received"][i] for i in g["prints"]] == C["s"]["time"].tolist()
    assert prints["steps"] == np.round(C["s"]["price"] * PS.STEPS_PER_DOLLAR).astype(np.int64).tolist()
    reads = {}
    for line, name in SF.LINES.items():                                                   # the stored lines' reads, as plain lists
        kept_reads = pq.read_table(folder / f"{LR.LINES[name][0]}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape"]).to_pydict()
        assert kept_reads["moment_received_ns"] == C["s"][name + "_at"].tolist()
        reads[line] = dict(moment=kept_reads["moment_received_ns"], made_by=kept_reads["position_on_tape"], value=C["s"][name].tolist())
    humps = pq.read_table(FILES["humps"]).to_pydict()
    kin = pq.read_table(FILES["kin"], columns=["candidate_line", "candidate", "low_line", "why_no_low_line"]).to_pydict()
    lows = pq.read_table(FILES["lows"], columns=["low_line", "direction", "print_number"]).to_pydict()
    opens, closes = trade_day_bounds(TRADE_DAY)
    return dict(receipt=receipt, calls=calls, starts=starts, j=j, g=g, prints=prints, reads=reads, humps=humps, kin=kin, lows=lows, out=out,
                opens=opens, closes=closes, C=C, join=join)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SF.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


# ---------------------------------------------------------------- the calls, by a plain walk over the reads and a plain pass over the prints

def plain_calls(made: dict, line: str) -> list:
    """Every hump's first read of one line, in order, by a plain walk over its stored reads; the old stretch, its figures and
    the low by a plain pass over the prints."""
    d, pr = made["reads"][line], made["prints"]
    steps, signed, times, number = pr["steps"], pr["signed"], pr["time"], pr["number"]
    out, prev = [], 0
    was_other = {1: False, -1: False}                       # since the line was last on this side, it has stood on the other
    off_since = {1: 0, -1: 0}                               # the first read off this side since it was last on it (0: it never was on it)
    for i, v in enumerate(d["value"]):
        x = 0 if empty(v) else (v > 0) - (v < 0)
        if x != prev and prev != 0:
            off_since[prev] = i
        if x != 0 and x != prev:
            since, by = off_since[x], d["made_by"][i]
            leaving = by is None or by not in number
            k = bisect.bisect_left(times, d["moment"][i]) - 1 if leaving else number[by]     # the call's own print, or the last print before trades leaving
            if since == 0:
                first = 0
            else:
                by_since = d["made_by"][since]
                first = number[by_since] if by_since is not None and by_since in number else bisect.bisect_left(times, d["moment"][since])
            last = k if leaving else k - 1
            f = dict(read=i, since=since, sd=x, is_a_flip=was_other[x], leaving=leaving, moment=d["moment"][i], k=k,
                     came_from="the first read" if i == 0 else "the other side" if prev == -x else "zero or empty",
                     old_stretch_prints=max(last - first + 1, 0), old_stretch_contracts_its_way=0, old_stretch_print_steps_its_way=0,
                     old_stretch_fall_into_the_low_steps=None, level=None, low_is=None, low_position_on_tape=None)
            if last >= first:
                f["old_stretch_contracts_its_way"] = -x * sum(signed[first:last + 1])
                f["old_stretch_print_steps_its_way"] = None if first == 0 else x * (steps[first - 1] - steps[last])
            if k >= 0:
                among = list(range(first, k + 1)) or [k]    # the stretch's prints and the call's own; where none, the print standing before the stretch
                level = min(x * steps[m] for m in among)
                low_at = max(m for m in among if x * steps[m] == level)
                f.update(level=level, low_position_on_tape=pr["position"][low_at],
                         low_is=SF.LOW_IS[0] if first <= low_at <= last else SF.LOW_IS[1] if not leaving and low_at == k else SF.LOW_IS[2],
                         old_stretch_fall_into_the_low_steps=max(x * steps[m] for m in range(max(first - 1, 0), low_at + 1)) - level)
            out.append(f)
        if x != 0:
            was_other[x], was_other[-x] = False, True
        prev = x
    return out


@there
def test_every_call_by_a_plain_walk_over_the_reads_and_its_figures_by_a_plain_pass_over_the_prints(made):
    c, g, kin = made["calls"], made["g"], made["kin"]
    ends, trade, price, received, position = g["ends"], g["trade"], g["price"], g["received"], g["position"]
    total = len(position)
    assert c["call_line"] == list(range(len(c["call_line"])))
    assert c["candidate_line"] == [n for n, word in enumerate(kin["candidate"]) if word == SF.A_LINE_CAME_OVER]     # one line for every such line of step 3, in its order
    lowest_before, highest_before, low, high = [None], [None], None, None      # the lowest and the highest print before each print
    for v in made["prints"]["steps"]:
        low, high = (v, v) if low is None else (min(low, v), max(high, v))
        lowest_before.append(low)
        highest_before.append(high)
    seen = collections.Counter()
    for line in SF.LINES:
        mine = sorted((n for n in range(len(c["call_line"])) if c["line"][n] == line), key=lambda n: c["hump"][n])
        walked = plain_calls(made, line)
        assert len(mine) == len(walked) and [c["hump"][n] for n in mine] == list(range(len(mine)))
        earlier = {short: [] for short, _ in SF.FIGURES}    # the figures of the flips before
        flips = []                                          # (side, its four standings and their mean, its steps, its contracts) of every flip so far
        for n, f in zip(mine, walked):
            sd = f["sd"]
            assert SIGN[c["direction"][n]] == sd and c["began_received_ns"][n] == f["moment"] and c["is_a_flip"][n] == f["is_a_flip"]
            assert c["began_by"][n] == ("trades leaving" if f["leaving"] else "a trade") and c["came_from"][n] == f["came_from"]
            for name in ("old_stretch_prints", "old_stretch_contracts_its_way", "old_stretch_print_steps_its_way", "old_stretch_fall_into_the_low_steps",
                         "low_is", "low_position_on_tape"):
                assert same(c[name][n], f[name]), (line, n, name, c[name][n], f[name])
            assert same(c["low_price"][n], None if f["level"] is None else sd * f["level"] / PS.STEPS_PER_DOLLAR)
            # step 2's three columns, copied: made again from the line's own reads (reviewer run 1057, F3)
            values, moments, a, since = made["reads"][line]["value"], made["reads"][line]["moment"], f["read"], f["since"]
            assert c["value_at_the_beginning"][n] == values[a]
            assert same(c["seconds_not_on_this_side"][n], (moments[a] - moments[since]) / NS if since < a else None)
            far = None
            for i in range(since, a):                       # the most one-sided value on the other side in the stretch off this side: the first of equals
                if not empty(values[i]) and sd * values[i] < 0 and (far is None or abs(values[i]) > abs(far)):
                    far = values[i]
            assert same(c["other_side_most_one_sided_value"][n], far), (line, n)
            assert same(c["low_line"][n], kin["low_line"][c["candidate_line"][n]]) and same(c["why_no_low_line"][n], kin["why_no_low_line"][c["candidate_line"][n]])
            if c["low_line"][n] is not None:                # and the lows table itself holds a low of that way at that price, printed no later
                low = c["low_line"][n]
                assert made["lows"]["low_line"][low] == low and made["lows"]["direction"][low] == c["direction"][n]
                k = made["lows"]["print_number"][low]
                assert sd * made["prints"]["steps"][k] == f["level"] and made["prints"]["position"][k] <= c["low_position_on_tape"][n]
            # where each figure stands among the flips before, the count in its 51 forms, the contract figure, the first flip
            stands = {}
            for short, column in SF.FIGURES:
                v, held = c[column][n], earlier[short]
                stands[short] = None if v is None or not held else Fraction(2 * sum(1 for u in held if u < v) + sum(1 for u in held if u == v), 2 * len(held))
                assert same(c[f"{column}_standing"][n], None if stands[short] is None else float(stands[short])), (line, n, column)
            four = list(stands.values())
            stands[SF.MEAN] = None if any(v is None for v in four) else sum(four) / 4
            assert same(c[SF.STANDING_COLUMN[SF.MEAN]][n], None if stands[SF.MEAN] is None else float(stands[SF.MEAN]))
            if f["is_a_flip"]:
                flips.append((sd, stands, c["old_stretch_print_steps_its_way"][n], c["old_stretch_contracts_its_way"][n]))
                for short, column in SF.FIGURES:
                    if c[column][n] is not None:
                        earlier[short].append(c[column][n])
            assert same(c["first_flip_so_far"][n], SF.TO[flips[0][0]] if flips else None)
            assert same(c["flips_buying_less_selling_every_flip"][n], sum(x[0] for x in flips) if flips else None)
            seen[line] += 1
            if seen[line] % 37 == 1 or n == mine[-1]:       # every form, counted anew from every flip so far
                for s in SF.STANDINGS:
                    held = [(x[0], x[1][s]) for x in flips if x[1][s] is not None]
                    assert same(c[f"flips_buying_less_selling_{s}_weighted"][n], float(sum((a * v for a, v in held), Fraction(0))) if flips else None)
                    for t in SF.TENTHS:
                        assert same(c[f"flips_buying_less_selling_{s}_at_0_{t}"][n], sum(a for a, v in held if v >= Fraction(t, 10)) if flips else None)
                gained = {a: sum(x[2] for x in flips if x[0] == -a and x[2] is not None) for a in (1, -1)}      # by the side whose stretch ended
                traded = {a: sum(x[3] for x in flips if x[0] == -a and x[2] is not None) for a in (1, -1)}
                moved = gained[1] / traded[1] - gained[-1] / traded[-1] if traded[1] > 0 and traded[-1] > 0 else None
                assert same(c["steps_a_contract_moved_price_buying_less_selling"][n], moved)
            # the tick, whether it is seen there, the origin, a break inside the origin's own event
            tick = bisect.bisect_left(received, f["moment"]) if f["leaving"] else g["row_of"][made["reads"][line]["made_by"][f["read"]]]
            if tick >= total:
                assert c["tick_position_on_tape"][n] is None and c["no_way_out_read"][n] == (SF.NO_LOW if f["level"] is None else SF.NO_TICK)
                assert c["seen_at_its_tick"][n] is False     # the page: false where no tick follows
                continue
            assert c["tick_position_on_tape"][n] == position[tick] and c["tick_received_ns"][n] == received[tick]
            is_seen = side_of(g[LINE_COLUMN[line]][tick], sd) == 1
            t = tick
            while not trade[t]:
                t -= 1
            assert c["seen_at_its_tick"][n] == is_seen and c["start_print_position_on_tape"][n] == position[t]
            assert c["start_print_number"][n] == g["prints_upto"][tick] - 1 and c["start_price"][n] == price[t] / PS.STEPS_PER_DOLLAR
            origin, broke = tick, f["level"] is not None and trade[tick] and sd * price[tick] < f["level"]
            while not ends[origin]:
                origin += 1
                broke = broke or (f["level"] is not None and trade[origin] and sd * price[origin] < f["level"])
            assert c["origin_position_on_tape"][n] == position[origin] and c["origin_received_ns"][n] == received[origin]
            assert c["no_way_out_read"][n] == (SF.NO_LOW if f["level"] is None else SF.NOT_SEEN if not is_seen else SF.NO_START if broke else "")
            assert c["origin_line20"][n] == STOOD[side_of(g["e20"][origin], sd)] and c["origin_line60"][n] == STOOD[side_of(g["d60"][origin], sd)]
            assert c["seconds_since_the_trade_day_opened"][n] == (received[origin] - made["opens"]) / NS
            assert c["seconds_left_in_the_trade_day"][n] == (made["closes"] - received[origin]) / NS
            # the quotes and their sizes at the origin, as the gate's own row holds them (reviewer run 1057, F3)
            own, other = (g["bid"], g["ask"]) if sd == 1 else (g["ask"], g["bid"])
            size = (g["bid_size"], g["ask_size"]) if sd == 1 else (g["ask_size"], g["bid_size"])
            assert same(c["origin_best_bid"][n], None if g["bid"][origin] is None else g["bid"][origin] / PS.STEPS_PER_DOLLAR)
            assert same(c["origin_best_ask"][n], None if g["ask"][origin] is None else g["ask"][origin] / PS.STEPS_PER_DOLLAR)
            assert same(c["origin_own_quote_size"][n], size[0][origin]) and same(c["origin_other_quote_size"][n], size[1][origin])
            p = g["prints_upto"][tick] - 1                  # the trade day's range before the start print: a plain pass kept as it goes
            if p == 0:
                assert empty(c["start_steps_above_the_trade_days_low_so_far"][n]) and empty(c["start_place_in_the_trade_days_range_so_far"][n])
            else:
                lowest, highest = (lowest_before[p], highest_before[p]) if sd == 1 else (-highest_before[p], -lowest_before[p])
                assert c["start_steps_above_the_trade_days_low_so_far"][n] == sd * price[t] - lowest
                assert same(c["start_place_in_the_trade_days_range_so_far"][n], (sd * price[t] - lowest) / (highest - lowest) if highest > lowest else None)
            if f["level"] is not None:
                assert c["start_steps_from_the_bail_level"][n] == sd * price[t] - f["level"]
                assert same(c["origin_own_quote_steps_from_the_bail_level"][n], None if own[origin] is None else sd * own[origin] - f["level"])
                assert same(c["origin_other_quote_steps_from_the_bail_level"][n], None if other[origin] is None else sd * other[origin] - f["level"])
            if c["no_way_out_read"][n] != "":               # no way out, no hold and no count turning is read on it
                assert all(c[name][n] is None for name in SF.WAY_OUT_NAMES) and c["origin_last_call_line"][n] is None
                assert c["origin_hold_state"][n] is None and c["first_going_back_position_on_tape"][n] is None and c["h1_prints_in_the_life"][n] is None
                assert all(c[f"count_{form}_turned_position_on_tape"][n] is None for form in SF.FORMS)
        # THE KEY TO THE COUNT AT THE ORIGIN (reviewer run 1057, F1): a plain walk on along the line's calls from the call itself
        for at, n in enumerate(mine):
            if c["no_way_out_read"][n] == "":
                last = at
                while last + 1 < len(mine) and c["tick_position_on_tape"][mine[last + 1]] is not None \
                        and c["tick_position_on_tape"][mine[last + 1]] <= c["origin_position_on_tape"][n]:
                    last += 1
                assert c["origin_last_call_line"][n] == mine[last], (line, n)
                seen["the last call at the origin is another call" if last != at else "the last call at the origin is the call itself"] += 1
    assert seen["line20"] > 1000 and seen["line60"] > 500
    print("\ncalls walked:", dict(seen))


# ---------------------------------------------------------------- the ten ways out give back the join table

@there
def test_the_ways_out_of_the_new_program_give_back_the_placed_join_table_on_every_line_and_every_column(made):
    C, j = made["C"], made["j"]
    row = C["ways"]["row"]
    compared = 0
    for n in range(len(j["trade_line"])):
        if j["no_start"][n]:
            continue
        sd, p = SIGN[j["direction"][n]], j["start_print_number"][n]
        level = sd * int(round(j["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
        out, tick_of, with_row = SF.ways_out(C, sd, p, int(row[p]), level)
        for name in SF.WAY_OUT_NAMES:
            assert same(out.get(name), j[name][n]), (n, name, out.get(name), j[name][n])
        assert same(None if with_row is None else int(C["r"]["position"][with_row]), j["dipole_first_with_position_on_tape"][n])
        compared += 1
    assert compared > 15000 and len(SF.WAY_OUT_NAMES) == len(SW.OUT_NAMES) * len(SW.PER_OUT) + len(SW.BAILS) * len(SW.PER_BAIL) + len(SW.EXTRA)
    print("\nstarts on which every way-out column is the join table's own:", compared, "columns:", len(SF.WAY_OUT_NAMES))


# ---------------------------------------------------------------- one plain walk tick by tick

def state(v: int, high: int, start: int, level: int, s20: int, s60: int) -> str:
    """The hold state, said again from the page: by the print standing, the trade's highest print and the two lines."""
    if v == high and v > start and s20 == -1 and s60 == -1:
        return "H1"
    if v < high and high > level and s20 == 1 and high - v <= v - level:
        return "H2"
    if v < high and high > level and s20 == -1 and s60 == -1 and high - v > v - level:
        return "the ride exit's state"
    return "none of them"


def plain_walk(g: dict, sd: int, tick: int, level: int, own: str) -> dict:
    """ONE PLAIN WALK TICK BY TICK from a tick: the origin, whether the level broke inside the origin's own event, the first
    tick each of the eight ways out says close (None: never), the hold state at the origin and at each close, every print
    each hold spoke at, and the first going back of the line `own`. Prices are turned so that the trade's way is up."""
    price, ends, trade, e20, d60, mine = g["price"], g["ends"], g["trade"], g["e20"], g["d60"], g[own]
    quote = g["bid"] if sd == 1 else g["ask"]
    total = len(price)
    t = tick
    while not trade[t]:                                     # the print standing at the tick
        t -= 1
    start = sd * price[t]
    guard, high, dip, moves, last = level, start, None, 0, start
    broke, t = t == tick and start < level, tick
    while not ends[t]:                                      # the rest of the tick's own exchange event: the bookkeeping only
        t += 1
        if trade[t]:
            v = sd * price[t]
            broke = broke or v < level
            if v > high:
                if dip is not None and dip > guard:
                    guard, moves = dip, moves + 1
                high, dip = v, None
            elif v < high and (dip is None or v < dip):
                dip = v
            last = v
    origin = t
    out = dict(origin=origin, start=start, no_start=broke, tick=dict.fromkeys(WALKED), with60=None, at_close={}, going=None)
    if broke:
        return out
    tick_of, at_close = out["tick"], out["at_close"]
    out["origin_state"] = state(last, high, start, level, side_of(e20[origin], sd), side_of(d60[origin], sd))
    if side_of(d60[origin], sd) == 1:
        out["with60"] = origin
    own_with = origin if side_of(mine[origin], sd) == 1 else None
    if quote[origin] is not None:
        if sd * quote[origin] < level:
            tick_of["bq"] = origin
        if sd * quote[origin] < guard:
            tick_of["x3q"], out["x3q_guard"] = origin, (moves, guard)
    for x in ("bq", "x3q"):
        if tick_of[x] == origin:
            at_close[x] = (0, 0, out["origin_state"])
    spoke = dict(h1=[], h2=[])                              # the rows of the prints each hold spoke at
    life = []                                               # (row, print, the trade's highest print with it) of every print after the origin before the print bail's
    bounced, new_low, going, then = False, None, None, None
    for t in range(origin + 1, total):
        s20, s60 = side_of(e20[t], sd), side_of(d60[t], sd)
        a20, now = s20 == -1, []
        if trade[t]:
            v = sd * price[t]
            if tick_of["x3p"] is None and v < guard:
                tick_of["x3p"], out["x3p_guard"] = t, (moves, guard)
                now.append("x3p")
            if tick_of["b1"] is None:
                if v < level:
                    tick_of["b1"] = t
                    now.append("b1")
            elif tick_of["b3"] is None:
                if not bounced:
                    if v > last:
                        bounced, new_low = True, last
                elif v < new_low:
                    tick_of["b3"] = t
                    now.append("b3")
            if tick_of["x2"] is None and v < high and high > level and 2 * v < high + level and a20 and s60 == -1:
                tick_of["x2"], out["x2_high"] = t, high
                now.append("x2")
            with_it = max(high, v)
            if v > high and a20 and s60 == -1:
                spoke["h1"].append(t)
            if v < with_it and with_it > level and s20 == 1 and with_it - v <= v - level:
                spoke["h2"].append(t)
            if tick_of["b1"] is None:
                life.append((t, v, with_it))
            if going is not None and then is None:
                then = SF.GOING_BACK_THEN[0] if v > going["high"] else SF.GOING_BACK_THEN[1] if v < level else None
            if v > high:
                if dip is not None and dip > guard:
                    guard, moves = dip, moves + 1
                high, dip = v, None
            elif v < high and (dip is None or v < dip):
                dip = v
            last = v
        if tick_of["b2"] is None and last < level and a20 and s60 != 1:
            tick_of["b2"] = t
            now.append("b2")
        if tick_of["x1"] is None and a20 and s60 == 1:
            tick_of["x1"] = t
            now.append("x1")
        if out["with60"] is None and s60 == 1:
            out["with60"] = t
        m = side_of(mine[t], sd)
        if own_with is None:
            if m == 1:
                own_with = t
        elif going is None and m == -1:
            going = dict(row=t, last=last, high=high, s20=s20, s60=s60, state=state(last, high, start, level, s20, s60), own_with=own_with)
            if last < level:
                then = SF.GOING_BACK_THEN[3]
        if ends[t] and quote[t] is not None:
            if tick_of["bq"] is None and sd * quote[t] < level:
                tick_of["bq"] = t
                now.append("bq")
            if tick_of["x3q"] is None and sd * quote[t] < guard:
                tick_of["x3q"], out["x3q_guard"] = t, (moves, guard)
                now.append("x3q")
        if now:
            here = state(last, high, start, level, s20, s60)
            for x in now:
                at_close[x] = (len(spoke["h1"]), len(spoke["h2"]), here)
        if out["with60"] is not None and None not in tick_of.values() and going is not None and then is not None:
            break
    out.update(going=going, then=SF.GOING_BACK_THEN[2] if going is not None and then is None else then, spoke=spoke, life=life)
    out["at_the_end"] = (moves, guard)                      # read only where a guard never closed: the walk then went to the trade day's end
    return out


def walked_ways_out(g: dict, f: dict, w: dict, sd: int, level: int, q: np.ndarray, lows_at: np.ndarray) -> None:
    """EVERY WAY-OUT COLUMN of one written line of the calls against the walk, as the join table's own check holds them on the
    starts (tests/root/test_swing_trades.py), line for line (reviewer run 1057, F3): the word, the closing tick and its time,
    the print standing and its steps, the event's end, both quotes' change and its group, the two lines, how long in four
    measures, the four bails' readings of the trade day so far, the guard, the ride's high and what came after, who spoke."""
    position, received, ends, trade, price = g["position"], g["received"], g["ends"], g["trade"], g["price"]
    origin = w["origin"]
    own, other = (g["bid"], g["ask"]) if sd == 1 else (g["ask"], g["bid"])
    tick = dict(w["tick"])
    three = [(tick[x], x) for x in ("b2", "b3", "x1") if tick[x] is not None]
    tick["j1"] = min(three)[0] if three else None
    spoke = {"j1": " and ".join(SW.SPOKE[x] for t, x in three if t == tick["j1"])}
    early = [(tick[x], x) for x in ("b2", "b3") if tick[x] is not None and (w["with60"] is None or tick[x] < w["with60"])]
    if early:
        tick["j2"] = min(early)[0]
        spoke["j2"] = " and ".join(SW.SPOKE[x] for t, x in early if t == tick["j2"])
    else:
        tick["j2"], spoke["j2"] = tick["x1"], SW.SPOKE["x1"] if tick["x1"] is not None else ""
    assert f["j1_spoke"] == spoke["j1"] and f["j2_spoke"] == spoke["j2"]
    for name in SW.OUT_NAMES:
        t = tick[name]
        if t is None:
            assert f[name] == SW.OPEN == f[f"{name}_result"], name
            assert all(empty(f[f"{name}{tail}"]) for tail, _, _ in SW.PER_OUT if tail not in ("", "_result")), name
            if name in SW.BAILS:
                assert all(empty(f[f"{name}{tail}"]) for tail, _, _ in SW.PER_BAIL), name
            continue
        word = SW.NO_LIFE if name == "bq" and t == origin else SW.AT_THE_ORIGIN if name == "x3q" and t == origin else SW.CLOSED
        assert f[name] == word and f[f"{name}_position_on_tape"] == position[t] and f[f"{name}_received_ns"] == received[t], name
        j = t
        while not trade[j]:                                 # the print standing: a plain walk back
            j -= 1
        e = t
        while not ends[e]:                                  # the end of the closing tick's own exchange event: a plain walk on
            e += 1
        assert f[f"{name}_print_position_on_tape"] == position[j] and f[f"{name}_event_end_position_on_tape"] == position[e]
        assert f[f"{name}_print_steps_from_the_start"] == sd * price[j] - w["start"]
        change = lambda quote: None if quote[origin] is None or quote[e] is None else sd * (quote[e] - quote[origin])
        moved = change(own)
        assert same(f[f"{name}_own_quote_steps_from_the_origin"], moved) and same(f[f"{name}_other_quote_steps_from_the_origin"], change(other))
        assert f[f"{name}_result"] == (SW.RESULTS[4] if moved is None else SW.RESULTS[0] if moved > 0 else SW.RESULTS[1] if moved == 0 else SW.RESULTS[2])
        assert f[f"{name}_line20"] == STOOD[side_of(g["e20"][t], sd)] and f[f"{name}_line60"] == STOOD[side_of(g["d60"][t], sd)]
        assert f[f"{name}_seconds_from_the_origin"] == (received[t] - received[origin]) / NS and f[f"{name}_ticks_from_the_origin"] == t - origin
        assert f[f"{name}_exchange_events_from_the_origin"] == g["ends_upto"][e] - g["ends_upto"][origin]
        assert f[f"{name}_prints_from_the_origin"] == g["prints_upto"][t] - g["prints_upto"][origin]
        if name in SW.BAILS:                                # the join table's A8 again at the print standing at the bail's place
            at = g["prints_upto"][j] - 1
            stand = standing_lows(q, lows_at, at)
            assert f[f"{name}_earlier_lows_unbroken"] == len(stand)
            assert f[f"{name}_earlier_lows_unbroken_distinct_prices"] == len(set(q[stand].tolist()))
            if at == 0:                                     # the print standing is the trade day's first: no print stood before it
                assert empty(f[f"{name}_steps_above_the_trade_days_low_so_far"]) and empty(f[f"{name}_place_in_the_trade_days_range_so_far"])
                continue
            lowest, highest = int(q[:at].min()), int(q[:at].max())
            assert f[f"{name}_steps_above_the_trade_days_low_so_far"] == int(q[at]) - lowest
            assert same(f[f"{name}_place_in_the_trade_days_range_so_far"], (int(q[at]) - lowest) / (highest - lowest) if highest > lowest else None)
    for name in ("x3p", "x3q"):                             # the guard at the close; where it never closed, the guard at the trade day's end
        moves, guard = w[f"{name}_guard"] if tick[name] is not None else w["at_the_end"]
        assert f[f"{name}_guard_moves"] == moves and f[f"{name}_guard_steps_from_the_bail_level"] == guard - level, name
    if tick["x2"] is None:
        assert f["x2_ride_high_steps_from_the_start"] is None and f["x2_then"] is None
    else:
        high = w["x2_high"]
        assert f["x2_ride_high_steps_from_the_start"] == high - w["start"]
        at = g["prints_upto"][tick["x2"]] - 1
        then = SW.THEN[3] if q[at] < level else SW.THEN[2]
        if q[at] >= level:
            for i in range(at + 1, len(q)):                 # a plain walk on from the close: which came first
                if q[i] > high or q[i] < level:
                    then = SW.THEN[0] if q[i] > high else SW.THEN[1]
                    break
        assert f["x2_then"] == then
    # bail 2 by the clock: its moment is after the origin's; how long before the tick is the two times' difference
    moment = f["b2_by_the_clock_received_ns"]
    assert moment is None or moment >= received[origin]
    assert same(f["b2_by_the_clock_seconds_before_the_tick"], None if moment is None or tick["b2"] is None else (received[tick["b2"]] - moment) / NS)


def walked_columns(g: dict, f: dict, w: dict, sd: int, level: int) -> None:
    """What a walk found against one written line `f` (a dict of its columns): the holds on the life, the hold state at the
    origin and at every close, and the first going back."""
    position, received, ends = g["position"], g["received"], g["ends"]
    origin, tick_of = w["origin"], w["tick"]
    assert f["origin_hold_state"] == w["origin_state"]
    life_rows = {t for t, _, _ in w["life"]}
    best_after = {}                                         # for each print of the life: the highest print after it, before the life's end
    best = None
    for t, v, _ in reversed(w["life"]):
        best_after[t] = best
        best = v if best is None or v > best else best
    with_it = {t: h for t, _, h in w["life"]}
    for h in ("h1", "h2"):
        mine = [t for t in w["spoke"][h] if t in life_rows]
        higher = sum(1 for t in mine if best_after[t] is not None and best_after[t] > with_it[t])
        assert f[f"{h}_prints_in_the_life"] == len(mine) and f[f"{h}_then_a_new_high"] == higher
        assert f[f"{h}_then_the_level_broke"] == (len(mine) - higher if tick_of["b1"] is not None else 0)
        assert f[f"{h}_then_neither"] == (len(mine) - higher if tick_of["b1"] is None else 0)
        if mine:
            t = mine[0]
            assert f[f"{h}_first_position_on_tape"] == position[t] and f[f"{h}_first_received_ns"] == received[t]
            assert f[f"{h}_first_print_steps_from_the_start"] == sd * g["price"][t] - w["start"]
            assert f[f"{h}_first_seconds_from_the_origin"] == (received[t] - received[origin]) / NS and f[f"{h}_first_ticks_from_the_origin"] == t - origin
            assert f[f"{h}_first_exchange_events_from_the_origin"] == (g["ends_upto"][t] - ends[t]) - (g["ends_upto"][origin] - 1)
            assert f[f"{h}_first_prints_from_the_origin"] == g["prints_upto"][t] - g["prints_upto"][origin]
        else:
            assert f[f"{h}_first_position_on_tape"] is None
    j1 = [tick_of[x] for x in ("b2", "b3", "x1") if tick_of[x] is not None]
    handed = [tick_of[x] for x in ("b2", "b3") if tick_of[x] is not None and (w["with60"] is None or tick_of[x] < w["with60"])]
    closes = dict(tick_of, j1=min(j1) if j1 else None, j2=min(handed) if handed else tick_of["x1"])
    for x, t in closes.items():
        assert same(f[f"{x}_position_on_tape"], None if t is None else position[t]), (x, f[f"{x}_position_on_tape"], t)
        if t is None:
            assert f[f"{x}_h1_prints_before"] is None and f[f"{x}_h2_prints_before"] is None and f[f"{x}_hold_state_at_the_close"] is None
            continue
        first = next(y for y in WALKED if tick_of[y] == t) if x in ("j1", "j2") else x     # a tick has one state, whichever way out closed at it
        assert (f[f"{x}_h1_prints_before"], f[f"{x}_h2_prints_before"], f[f"{x}_hold_state_at_the_close"]) == w["at_close"][first], (x, w["at_close"][first])
    going = w["going"]
    if going is None:
        assert f["first_going_back_position_on_tape"] is None and f["first_going_back_then"] is None
        return
    t, a = going["row"], going["own_with"]
    e = t
    while not ends[e]:
        e += 1
    own, other = (g["bid"], g["ask"]) if sd == 1 else (g["ask"], g["bid"])
    event = lambda row: g["ends_upto"][row] - ends[row]     # the number of the row's own exchange event
    want = dict(position_on_tape=position[t], received_ns=received[t], seconds_from_the_origin=(received[t] - received[origin]) / NS,
                ticks_from_the_origin=t - origin, exchange_events_from_the_origin=event(t) - event(origin),
                prints_from_the_origin=g["prints_upto"][t] - g["prints_upto"][origin], seconds_from_first_with=(received[t] - received[a]) / NS,
                ticks_from_first_with=t - a, exchange_events_from_first_with=event(t) - event(a),
                prints_from_first_with=g["prints_upto"][t] - g["prints_upto"][a], print_steps_from_the_bail_level=going["last"] - level,
                highest_print_steps_from_the_bail_level=going["high"] - level,
                share_of_the_way_up_still_held=(going["last"] - level) / (going["high"] - level) if going["high"] > level else None,
                own_quote_steps_from_the_bail_level=None if own[e] is None else sd * own[e] - level,
                other_quote_steps_from_the_bail_level=None if other[e] is None else sd * other[e] - level,
                line20=STOOD[going["s20"]], line60=STOOD[going["s60"]], hold_state=going["state"], then=w["then"])
    for name, value in want.items():
        assert same(f[f"first_going_back_{name}"], value), (name, f[f"first_going_back_{name}"], value)


@there
def test_the_ways_out_the_holds_and_the_first_going_back_by_one_plain_walk_tick_by_tick_for_one_line_in_every_so_many(made):
    c, s, j, g = made["calls"], made["starts"], made["j"], made["g"]
    walked, seen = collections.Counter(), collections.Counter()
    values = {sd: np.array([sd * v for v in made["prints"]["steps"]], np.int64) for sd in (1, -1)}
    lows_at = {sd: np.array([k for k, d in zip(made["lows"]["print_number"], made["lows"]["direction"]) if SIGN[d] == sd], np.int64) for sd in (1, -1)}
    # BAIL 2 BY THE CLOCK hangs on the way, the origin and the bail level alone: where a call stands at a start's origin, way and
    # level, its two columns are that line's of the placed join table (which its own check holds against step 5's table)
    clock = {}
    for n in range(len(j["trade_line"])):
        if not j["no_start"][n]:
            key = (j["direction"][n], j["origin_position_on_tape"][n], round(j["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
            clock[key] = (j["b2_by_the_clock_received_ns"][n], j["b2_by_the_clock_seconds_before_the_tick"][n], j["b2_position_on_tape"][n])
    for n in range(len(c["call_line"])):                    # the calls: every way out from the call's own origin, and its own line's going back
        if c["no_way_out_read"][n] != "":
            continue
        at_a_start = clock.get((c["direction"][n], c["origin_position_on_tape"][n], round(c["low_price"][n] * PS.STEPS_PER_DOLLAR)))
        if at_a_start is not None:
            mine = (c["b2_by_the_clock_received_ns"][n], c["b2_by_the_clock_seconds_before_the_tick"][n], c["b2_position_on_tape"][n])
            assert all(same(a, b) for a, b in zip(mine, at_a_start)), (n, mine, at_a_start)
            seen["calls standing at a start's origin, way and level"] += 1
        key = ("call", c["line"][n], c["direction"][n])
        seen[key] += 1
        if seen[key] % EVERY != 1:
            continue
        sd = SIGN[c["direction"][n]]
        level = sd * int(round(c["low_price"][n] * PS.STEPS_PER_DOLLAR))
        w = plain_walk(g, sd, g["row_of"][c["tick_position_on_tape"][n]], level, LINE_COLUMN[c["line"][n]])
        f = {name: c[name][n] for name in SF.CALL_NAMES}
        assert not w["no_start"] and f["origin_position_on_tape"] == g["position"][w["origin"]]
        assert same(f["dipole_first_with_position_on_tape"], None if w["with60"] is None else g["position"][w["with60"]])
        own = g["bid"] if sd == 1 else g["ask"]
        for x in WALKED:                                    # what the own-side quote did by each close, read again at the events' ends
            t = w["tick"][x]
            if t is not None:
                e = t
                while not g["ends"][e]:
                    e += 1
                assert same(f[f"{x}_own_quote_steps_from_the_origin"], None if own[w["origin"]] is None or own[e] is None else sd * (own[e] - own[w["origin"]]))
        walked_columns(g, f, w, sd, level)
        walked_ways_out(g, f, w, sd, level, values[sd], lows_at[sd])
        walked[key] += 1
    assert seen["calls standing at a start's origin, way and level"] > 100
    print("\ncalls whose bail 2 by the clock is a start's own of the join table:", seen["calls standing at a start's origin, way and level"])
    for n in range(len(s["trade_line"])):                   # the starts: the holds on the trade's own life and the dipole's first going back
        if j["no_start"][n]:
            assert s["origin_hold_state"][n] is None and s["h1_prints_in_the_life"][n] is None and s["first_going_back_position_on_tape"][n] is None
            assert s["back_in_trade_line"][n] is None
            assert all(s[f"{line}_count_{form}_turned_position_on_tape"][n] is None for line in SF.LINES for form in SF.FORMS)
            continue
        key = (j["kind"][n], j["direction"][n])
        seen[key] += 1
        if seen[key] % EVERY != 1:
            continue
        sd = SIGN[j["direction"][n]]
        level = sd * int(round(j["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
        w = plain_walk(g, sd, g["row_of"][j["start_print_position_on_tape"][n]], level, "d60")
        f = {name: s[name][n] for name in SF.START_NAMES}
        f.update({f"{x}_position_on_tape": j[f"{x}_position_on_tape"][n] for x in SW.OUT_NAMES})
        assert not w["no_start"] and j["origin_position_on_tape"][n] == g["position"][w["origin"]]
        walked_columns(g, f, w, sd, level)
        walked[key] += 1
    assert len(walked) == 14 and all(v >= 40 for v in walked.values())
    print("\nwalked tick by tick:", dict(walked))


# ---------------------------------------------------------------- every start's last and next call, and the count turning

def calls_by_line(made: dict) -> dict:
    """The written table of calls, by line, in tape order: the calls that have a tick, with their rows."""
    c, g = made["calls"], made["g"]
    out = {}
    for line in SF.LINES:
        mine = sorted((n for n in range(len(c["call_line"])) if c["line"][n] == line and c["tick_position_on_tape"][n] is not None), key=lambda n: c["hump"][n])
        ticks = [g["row_of"][c["tick_position_on_tape"][n]] for n in mine]
        assert ticks == sorted(ticks)
        out[line] = (mine, ticks)
    return out


@there
def test_every_starts_last_and_next_call_by_a_plain_search_of_the_written_calls(made):
    c, s, j, g = made["calls"], made["starts"], made["j"], made["g"]
    received, ends = g["received"], g["ends"]
    event = lambda row: g["ends_upto"][row] - ends[row]
    own = {1: g["bid"], -1: g["ask"]}
    by_line = calls_by_line(made)
    first_flip = {line: next(n for n in by_line[line][0] if c["is_a_flip"][n]) for line in SF.LINES}
    assert s["trade_line"] == j["trade_line"] == list(range(len(j["trade_line"])))
    held = collections.Counter()
    for n in range(len(s["trade_line"])):
        sd = SIGN[j["direction"][n]]
        origin = g["row_of"][j["origin_position_on_tape"][n]]
        level = sd * int(round(j["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
        for line in SF.LINES:
            mine, ticks = by_line[line]
            i = bisect.bisect_right(ticks, origin) - 1      # the last call whose tick is at or before the origin: of several at one tick the last
            get = lambda name: s[f"{line}_{name}"][n]
            if i < 0:
                assert get("last_call_line") is None and get("last_call_is") is None and s[f"origin_{line}_flips_with_less_against_every_flip"][n] is None
            else:
                m, tick = mine[i], ticks[i]
                turned = sd * SIGN[c["direction"][m]]
                assert get("last_call_line") == m and get("last_call_is") == SF.WITH[turned] and get("last_call_seen_at_its_tick") == c["seen_at_its_tick"][m]
                assert get("last_call_still_stands") == (side_of(g[LINE_COLUMN[line]][origin], sd) == turned)
                assert get("last_call_seconds_before_the_origin") == (received[origin] - received[tick]) / NS and get("last_call_ticks_before_the_origin") == origin - tick
                assert get("last_call_exchange_events_before_the_origin") == event(origin) - event(tick)
                assert get("last_call_prints_before_the_origin") == g["prints_upto"][origin] - g["prints_upto"][tick]
                assert all(same(get(f"last_call_{name}"), c[name][m]) for name in ("began_by", "came_from", "is_a_flip", *SF.STANDING_COLUMN.values()))
                low = c["low_price"][m]                     # the call's low in dollars: turned to the trade's way
                assert same(get("last_call_low_steps_from_the_bail_level"), None if low is None else sd * int(round(low * PS.STEPS_PER_DOLLAR)) - level)
                for form in SF.FORMS:
                    v = c[f"flips_buying_less_selling_{form}"][m]
                    assert same(s[f"origin_{line}_flips_with_less_against_{form}"][n], None if v is None else sd * v)
                moved = c["steps_a_contract_moved_price_buying_less_selling"][m]
                assert same(s[f"origin_{line}_steps_a_contract_moved_price_with_less_against"][n], None if moved is None else sd * moved)
                flip = first_flip[line]
                if c["first_flip_so_far"][m] is None:
                    assert s[f"origin_{line}_first_flip_is"][n] is None
                else:
                    assert s[f"origin_{line}_first_flip_is"][n] == SF.WITH[sd * SIGN[c["direction"][flip]]]
                    assert s[f"origin_{line}_first_flip_seconds_before_the_origin"][n] == (received[origin] - received[g["row_of"][c["tick_position_on_tape"][flip]]]) / NS
                held[f"{line} last"] += 1
            k, unseen = i + 1, 0                            # the next call to the trade's side seen at its tick, walked to one call at a time
            while k < len(mine) and not (SIGN[c["direction"][mine[k]]] == sd and c["seen_at_its_tick"][mine[k]]):
                unseen += SIGN[c["direction"][mine[k]]] == sd
                k += 1
            if k < len(mine):                               # calls to the trade's side not seen, at the very tick of the one that is seen, are counted too
                unseen += sum(1 for x in range(k + 1, len(mine)) if ticks[x] == ticks[k] and SIGN[c["direction"][mine[x]]] == sd and not c["seen_at_its_tick"][mine[x]])
            assert get("next_call_with_not_seen_before_it") == unseen, (n, line, get("next_call_with_not_seen_before_it"), unseen)
            if k == len(mine):
                assert get("next_call_with_line") is None and get("next_call_with_own_quote_steps_from_the_origin") is None
                continue
            m, tick = mine[k], ticks[k]
            e = tick
            while not ends[e]:
                e += 1
            t = tick
            while not g["trade"][t]:
                t -= 1
            assert get("next_call_with_line") == m and get("next_call_with_seconds_after_the_origin") == (received[tick] - received[origin]) / NS
            assert get("next_call_with_ticks_after_the_origin") == tick - origin and get("next_call_with_exchange_events_after_the_origin") == event(tick) - event(origin)
            assert get("next_call_with_prints_after_the_origin") == g["prints_upto"][tick] - g["prints_upto"][origin]
            assert all(same(get(f"next_call_with_{name}"), c[name][m]) for name in ("began_by", "is_a_flip", *SF.STANDING_COLUMN.values()))
            for mine_quote, name in ((own[sd], "own"), (own[-sd], "other")):
                a, b = mine_quote[origin], mine_quote[e]
                assert same(get(f"next_call_with_{name}_quote_steps_from_the_origin"), None if a is None or b is None else sd * (b - a))
            assert get("next_call_with_print_steps_from_the_bail_level") == sd * g["price"][t] - level
            held[f"{line} next"] += 1
    assert all(held[f"{line} {which}"] > 15000 for line in SF.LINES for which in ("last", "next"))
    print("\nstarts with a call found by the plain search:", dict(held))


@there
def test_the_count_turning_by_a_plain_walk_along_the_calls_for_one_line_in_every_so_many(made):
    c, s, j, g = made["calls"], made["starts"], made["j"], made["g"]
    received, ends, position = g["received"], g["ends"], g["position"]
    quotes = {1: (g["bid"], g["ask"]), -1: (g["ask"], g["bid"])}
    by_line = calls_by_line(made)
    found = collections.Counter()

    def check(table, n, prefix, line, sd, origin):
        mine, ticks = by_line[line]
        i = bisect.bisect_right(ticks, origin) - 1
        if table is c:                                      # on a call the count at the origin is the one on the line its key names
            assert c["origin_last_call_line"][n] == mine[i]
        for form in SF.FORMS:
            counts = c[f"flips_buying_less_selling_{form}"]
            name = f"{prefix}count_{form}_turned"
            k = None
            if i >= 0 and counts[mine[i]] is not None and sd * counts[mine[i]] > 0:
                k = i + 1
                while k < len(mine) and sd * counts[mine[k]] > 0:       # the count still with the trade after that call
                    k += 1
            if k is None or k == len(mine):
                assert all(table[f"{name}_{tail}"][n] is None for tail in ("position_on_tape", "seconds_from_the_origin", "ticks_from_the_origin",
                                                                          "exchange_events_from_the_origin", "prints_from_the_origin", "own_quote_steps_from_the_origin",
                                                                          "other_quote_steps_from_the_origin"))
                found["with it, never turned" if k is not None else "not with it"] += 1
                continue
            tick = ticks[k]
            e = tick
            while not ends[e]:
                e += 1
            assert table[f"{name}_position_on_tape"][n] == position[tick] and table[f"{name}_seconds_from_the_origin"][n] == (received[tick] - received[origin]) / NS
            assert table[f"{name}_ticks_from_the_origin"][n] == tick - origin and table[f"{name}_prints_from_the_origin"][n] == g["prints_upto"][tick] - g["prints_upto"][origin]
            assert table[f"{name}_exchange_events_from_the_origin"][n] == (g["ends_upto"][tick] - ends[tick]) - (g["ends_upto"][origin] - ends[origin])
            for quote, which in zip(quotes[sd], ("own", "other")):
                a, b = quote[origin], quote[e]
                assert same(table[f"{name}_{which}_quote_steps_from_the_origin"][n], None if a is None or b is None else sd * (b - a))
            found["turned"] += 1

    seen = collections.Counter()
    for n in range(len(s["trade_line"])):
        key = (j["kind"][n], j["direction"][n])
        seen[key] += not j["no_start"][n]
        if j["no_start"][n] or seen[key] % EVERY != 1:
            continue
        for line in SF.LINES:
            check(s, n, f"{line}_", line, SIGN[j["direction"][n]], g["row_of"][j["origin_position_on_tape"][n]])
    for n in range(len(c["call_line"])):
        key = (c["line"][n], c["direction"][n])
        seen[key] += c["no_way_out_read"][n] == ""
        if c["no_way_out_read"][n] != "" or seen[key] % EVERY != 1:
            continue
        check(c, n, "", c["line"][n], SIGN[c["direction"][n]], g["row_of"][c["origin_position_on_tape"][n]])
    assert found["turned"] > 20000 and found["not with it"] > 20000
    print("\nthe count turning, by the plain walk:", dict(found))


# ---------------------------------------------------------------- the look-ahead at the origin, and the trade day so far

@there
def test_the_look_ahead_at_the_origin_by_a_walk_back_over_the_readings_own_moments(made):
    c, s, j, g, look = made["calls"], made["starts"], made["j"], made["g"], made["C"]["look"]
    received, ends = g["received"], g["ends"]
    readings = look["readings"]                             # the look-ahead's own states (the page: none is made anew); what is checked is how they are read
    end_of = {p: i for i, p in enumerate(look["end_positions"].tolist())}
    said = {STOOD[1]: SF.WITH[1], STOOD[-1]: SF.WITH[-1], STOOD[0]: SF.WITH[0]}
    for n in range(len(s["trade_line"])):                   # the two lines' sides at the origin are the join table's own, on every line
        assert s["origin_line_20s_side"][n] == said[j["origin_line20"][n]] and s["origin_line_60s_side"][n] == said[j["origin_line60"][n]], n
    for n in range(len(c["call_line"])):
        if c["origin_position_on_tape"][n] is not None:
            assert c["origin_line_20s_side"][n] == said[c["origin_line20"][n]] and c["origin_line_60s_side"][n] == said[c["origin_line60"][n]], n
    walked = collections.Counter()

    def check(table, n, sd, origin_position):
        origin = g["row_of"][origin_position]
        for name in LA.READINGS:
            d = readings[name]
            if d["book"]:
                i = end_of[origin_position]
            else:
                i = bisect.bisect_right(d["moment"], received[origin]) - 1
                while i >= 0 and d["position"][i] != LA.NO and d["position"][i] > origin_position:
                    i -= 1
            if i < 0:
                assert table[f"origin_{name}"][n] == SF.WITH[0] and table[f"origin_{name}_seconds"][n] is None
                continue
            assert table[f"origin_{name}"][n] == SF.WITH[sd * int(d["state"][i])], (n, name)
            b = i
            while b > 0 and d["state"][b - 1] == d["state"][i]:         # back to where its unbroken state began
                b -= 1
            assert table[f"origin_{name}_seconds"][n] == (received[origin] - int(d["moment"][b])) / NS
            if d["position"][b] != LA.NO:                   # it began at a row: what came after that row
                at = g["row_of"][int(d["position"][b])]
                events, prints = g["ends_upto"][origin] - g["ends_upto"][at], g["prints_upto"][origin] - g["prints_upto"][at]
            else:                                           # it began as trades left: the rows of that nanosecond come after it
                at = bisect.bisect_left(received, int(d["moment"][b]))
                events = g["ends_upto"][origin] - (g["ends_upto"][at - 1] if at else 0)
                prints = g["prints_upto"][origin] - (g["prints_upto"][at - 1] if at else 0)
            assert table[f"origin_{name}_exchange_events"][n] == events and table[f"origin_{name}_prints"][n] == prints, (n, name)
            walked[name] += 1

    for n in range(0, len(s["trade_line"]), EVERY):
        check(s, n, SIGN[j["direction"][n]], j["origin_position_on_tape"][n])
    for n in range(0, len(c["call_line"]), EVERY):
        if c["origin_position_on_tape"][n] is not None:
            check(c, n, SIGN[c["direction"][n]], c["origin_position_on_tape"][n])
    assert all(walked[name] > 2000 for name in LA.READINGS)
    print("\nreadings of the look-ahead walked back:", dict(walked))


def standing_lows(q: np.ndarray, lows_at: np.ndarray, at: int) -> np.ndarray:
    """The lows printed before print `at` under whose price no print has come up to and including it: by a pass BACK from
    the print with the lowest print since (no table of where each low broke)."""
    lowest_after = np.minimum.accumulate(q[at::-1])[::-1]
    mine = lows_at[lows_at < at]
    return mine[q[mine] <= lowest_after[mine + 1]]


@there
def test_the_trade_day_so_far_by_plain_passes_over_the_prints(made):
    c, s, j, g, lows, pr = made["calls"], made["starts"], made["j"], made["g"], made["lows"], made["prints"]
    received = g["received"]
    values = {sd: np.array([sd * v for v in pr["steps"]], np.int64) for sd in (1, -1)}
    lows_at = {sd: np.array([k for k, d in zip(lows["print_number"], lows["direction"]) if SIGN[d] == sd], np.int64) for sd in (1, -1)}
    checked = collections.Counter()

    def check(table, n, sd, p, origin_position):
        origin, q = g["row_of"][origin_position], values[sd]
        assert table["seconds_since_the_trade_day_opened"][n] == (received[origin] - made["opens"]) / NS
        assert table["start_steps_from_the_trade_days_first_print"][n] == int(q[p] - q[0])
        stand = standing_lows(values[-sd], lows_at[-sd], p)             # the highs of the trade's way are the lows of the other
        assert table["start_earlier_highs_unbroken"][n] == len(stand)
        assert table["start_earlier_highs_unbroken_distinct_prices"][n] == len(set(values[-sd][stand].tolist()))
        if p == 0:
            assert table["later_extreme_so_far"][n] is None and table["seconds_since_the_low_so_far"][n] is None
        else:
            before = q[:p]
            low_at, high_at = p - 1 - int(np.argmin(before[::-1])), p - 1 - int(np.argmax(before[::-1]))      # the last print at each extreme
            assert table["seconds_since_the_low_so_far"][n] == (received[origin] - pr["time"][low_at]) / NS
            assert table["seconds_since_the_high_so_far"][n] == (received[origin] - pr["time"][high_at]) / NS
            assert same(table["later_extreme_so_far"][n], None if before[low_at] == before[high_at] else SF.EXTREME[0] if low_at > high_at else SF.EXTREME[1])
        checked[table is s] += 1

    for n in range(0, len(s["trade_line"]), EVERY):
        check(s, n, SIGN[j["direction"][n]], j["start_print_number"][n], j["origin_position_on_tape"][n])
    for n in range(0, len(c["call_line"]), EVERY):
        if c["origin_position_on_tape"][n] is not None:
            check(c, n, SIGN[c["direction"][n]], c["start_print_number"][n], c["origin_position_on_tape"][n])
            q, p, sd = values[SIGN[c["direction"][n]]], c["start_print_number"][n], SIGN[c["direction"][n]]
            stand = standing_lows(q, lows_at[sd], p)
            assert c["start_earlier_lows_unbroken"][n] == len(stand) and c["start_earlier_lows_unbroken_distinct_prices"][n] == len(set(q[stand].tolist()))
            if p:
                assert c["start_steps_above_the_trade_days_low_so_far"][n] == int(q[p] - q[:p].min())
    assert checked[True] > 2000 and checked[False] > 600


# ---------------------------------------------------------------- the calls beside the starts, and the way back in

@there
def test_the_starts_a_calls_low_gave_the_starts_standing_at_it_and_the_next_call_after_bail_2(made):
    c, j, g = made["calls"], made["j"], made["g"]
    received, row_of = g["received"], g["row_of"]
    event = lambda row: g["ends_upto"][row] - g["ends"][row]
    prefix_of = {word: prefix for prefix, word in SW.KINDS.items()}
    gave = collections.defaultdict(dict)                    # (the way, a low's line) -> the start of each kind that stands for it
    for m in range(len(j["trade_line"])):
        for low in j["low_lines"][m]:
            assert prefix_of[j["kind"][m]] not in gave[(j["direction"][m], low)]       # a low gives one start of a kind
            gave[(j["direction"][m], low)][prefix_of[j["kind"][m]]] = m
    alive = {way: [(row_of[j["origin_position_on_tape"][m]], None if j["b1_position_on_tape"][m] is None else row_of[j["b1_position_on_tape"][m]])
                   for m in range(len(j["trade_line"])) if j["direction"][m] == way and not j["no_start"][m]] for way in SIGN}
    by_line = calls_by_line(made)
    counted = collections.Counter()
    for n in range(len(c["call_line"])):
        if c["tick_position_on_tape"][n] is None:
            continue
        tick, way = row_of[c["tick_position_on_tape"][n]], c["direction"][n]
        mine = gave.get((way, c["low_line"][n]), {}) if c["low_line"][n] is not None else {}
        for prefix in SW.ORDER:
            m = mine.get(prefix)
            assert same(c[f"{prefix}_start_trade_line"][n], m)
            if m is not None:
                start = row_of[j["origin_position_on_tape"][m]]
                assert c[f"{prefix}_start_ticks_from_the_call"][n] == start - tick and c[f"{prefix}_start_seconds_from_the_call"][n] == (received[start] - received[tick]) / NS
                counted[prefix] += 1
        if n % EVERY == 0:                                  # the starts standing: one pass over every start of the way
            assert c["starts_standing_at_the_call"][n] == sum(1 for origin, bail in alive[way] if origin <= tick and (bail is None or bail > tick))
        if c["no_way_out_read"][n] == "" and c["b2_position_on_tape"][n] is not None:
            b2 = row_of[c["b2_position_on_tape"][n]]
            others, ticks = by_line[c["line"][n]]
            after = [(t, m) for m, t in zip(others, ticks) if t > b2 and c["direction"][m] == way and c["seen_at_its_tick"][m]]
            if not after:
                assert c["b2_next_call_same_way_line"][n] is None
            else:
                t, m = after[0]
                assert c["b2_next_call_same_way_line"][n] == m and c["b2_next_call_same_way_seconds_after_bail_2"][n] == (received[t] - received[b2]) / NS
                assert c["b2_next_call_same_way_ticks_after_bail_2"][n] == t - b2 and c["b2_next_call_same_way_exchange_events_after_bail_2"][n] == event(t) - event(b2)
                assert c["b2_next_call_same_way_prints_after_bail_2"][n] == g["prints_upto"][t] - g["prints_upto"][b2]
                counted["a next call after bail 2"] += 1
        elif c["b2_next_call_same_way_line"][n] is not None:
            raise AssertionError(n)
    assert all(counted[prefix] > 300 for prefix in SW.ORDER) and counted["a next call after bail 2"] > 1000
    print("\ncalls whose low gave a start, by kind, and with a next call after bail 2:", dict(counted))


@there
def test_the_way_back_in_after_bail_2_by_a_plain_search_of_the_join_table(made):
    s, j, g = made["starts"], made["j"], made["g"]
    received, row_of, ends = g["received"], g["row_of"], g["ends"]
    event = lambda row: g["ends_upto"][row] - ends[row]
    quotes = {1: (g["bid"], g["ask"]), -1: (g["ask"], g["bid"])}
    back, at_the_low = SW.KINDS["back"], SW.KINDS["at_the_low"]
    level_is_the_low = {SW.KINDS[x] for x in ("at_the_low", "above", "higher_under_the_low")}
    of_kind = {kind: [m for m in range(len(j["trade_line"])) if j["kind"][m] == kind] for kind in (back, at_the_low)}
    counted = collections.Counter()
    for n in range(len(s["trade_line"])):
        if j["no_start"][n]:
            continue
        way, sd, low = j["direction"][n], SIGN[j["direction"][n]], j["earliest_low_line"][n]
        if j["kind"][n] in level_is_the_low and n % EVERY == 0:
            found = [m for m in of_kind[back] if j["direction"][m] == way and low in j["low_lines"][m]]
            assert len(found) <= 1 and same(s["back_in_trade_line"][n], found[0] if found else None)
            if found:
                m = found[0]
                b2 = None if j["b2_position_on_tape"][n] is None else row_of[j["b2_position_on_tape"][n]]
                origin = row_of[j["origin_position_on_tape"][m]]
                word = (SF.BACK_IN[4] if j["no_start"][m] else SF.BACK_IN[3] if b2 is None else SF.BACK_IN[0] if origin > b2
                        else SF.BACK_IN[1] if origin == b2 else SF.BACK_IN[2])
                assert s["back_in_is"][n] == word
                counted[word] += 1
                if word in SF.BACK_IN[:3]:
                    assert s["back_in_start_print_before_bail_2"][n] == (row_of[j["start_print_position_on_tape"][m]] < b2)
                if word == SF.BACK_IN[0]:
                    e, t, u = b2, b2, row_of[j["start_print_position_on_tape"][m]]
                    while not ends[e]:
                        e += 1
                    while not g["trade"][t]:
                        t -= 1
                    assert s["back_in_seconds_after_bail_2"][n] == (received[origin] - received[b2]) / NS and s["back_in_ticks_after_bail_2"][n] == origin - b2
                    assert s["back_in_exchange_events_after_bail_2"][n] == event(origin) - event(b2)
                    assert s["back_in_prints_after_bail_2"][n] == g["prints_upto"][origin] - g["prints_upto"][b2]
                    assert s["back_in_print_steps_from_bail_2"][n] == sd * (g["price"][u] - g["price"][t])
                    for quote, which in zip(quotes[sd], ("own", "other")):
                        a, b = quote[e], quote[origin]
                        assert same(s[f"back_in_{which}_quote_steps_from_bail_2"][n], None if a is None or b is None else sd * (b - a))
                else:
                    assert s["back_in_seconds_after_bail_2"][n] is None and s["back_in_own_quote_steps_from_bail_2"][n] is None
        elif j["kind"][n] not in level_is_the_low:
            assert s["back_in_trade_line"][n] is None and s["back_in_is"][n] is None
        if j["kind"][n] == back and n % EVERY == 0:
            found = [m for m in of_kind[at_the_low] if j["direction"][m] == way and low in j["low_lines"][m]]
            assert len(found) <= 1 and same(s["back_of_at_the_low_trade_line"][n], found[0] if found else None)
            if found:
                m, origin = found[0], row_of[j["origin_position_on_tape"][n]]
                b2 = None if j["b2_position_on_tape"][m] is None else row_of[j["b2_position_on_tape"][m]]
                word = (SF.BACK_OF[4] if j["no_start"][m] else SF.BACK_OF[3] if b2 is None else SF.BACK_OF[0] if origin > b2
                        else SF.BACK_OF[1] if origin == b2 else SF.BACK_OF[2])
                assert s["back_of_is"][n] == word
                counted["a back line: " + word] += 1
        elif j["kind"][n] != back:
            assert s["back_of_at_the_low_trade_line"][n] is None and s["back_of_is"][n] is None
    assert counted[SF.BACK_IN[0]] > 300 and counted["a back line: " + SF.BACK_OF[0]] > 100
    print("\nthe way back in, by the plain search:", dict(counted))


# ---------------------------------------------------------------- the columns and the receipt

@there
def test_every_column_says_when_it_is_known_and_the_receipts_counts_are_the_tables_own(made):
    c, s, j, receipt, out = made["calls"], made["starts"], made["j"], made["receipt"], made["out"]
    for name, table, columns in ((f"research-fitting-calls-{DAY}.parquet", c, SF.CALL_COLUMNS), (f"research-fitting-starts-{DAY}.parquet", s, SF.START_COLUMNS)):
        names = [x for x, _, _ in columns]
        assert list(table) == names == [x["name"] for x in receipt["columns"][name]] and len(set(names)) == len(names)
        assert all(what and known for _, what, known in columns)
        lines = len(next(iter(table.values())))
        assert receipt["files"][name] == dict(lines=lines, columns=len(names), sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    assert len(SF.FORMS) == 51 == len(set(SF.FORMS)) and receipt["the_counts_forms"] == SF.FORMS
    assert receipt["place"] == SF.PLACE == "afterwards/swing-fitting/" and receipt["trade_day"] == DAY and receipt["provisional_and_gross"] is True
    assert receipt["the_placed_tables_read"] == {str(p.relative_to(ROWS)): hashlib.sha256(p.read_bytes()).hexdigest() for p in FILES.values()}
    words = {SF.AT_THE_CALL, SF.AT_THE_CALLS_TICK, SF.AT_THE_START, SF.AT_THE_ORIGIN_KNOWN, SF.AT_ITS_TICK, SF.AT_ITS_EVENT_END, SF.AFTERWARDS, SF.A_KEY,
             SF.AT_THE_LATER_OF_THE_TWO,
             SW.AT_ITS_TICK, SW.AT_ITS_EVENT_END, SW.AFTERWARDS}
    assert set(SF.CALL_KNOWN.values()) | set(SF.START_KNOWN.values()) <= words
    # NOTHING THAT NEEDS A LATER TICK IS SAID KNOWN AT THE CALL, ITS TICK, THE START OR THE ORIGIN: name by name
    early = {SF.AT_THE_CALL, SF.AT_THE_CALLS_TICK, SF.AT_THE_START, SF.AT_THE_ORIGIN_KNOWN}
    later = ("next_call", "_turned_", "_then", "first_going_back", "back_in_", "prints_in_the_life", "h1_first", "h2_first", "_at_the_close",
             "h1_prints_before", "h2_prints_before", "_start_trade_line", "_from_the_call", "b2_next", "dipole_first_with")
    for known in (SF.CALL_KNOWN, SF.START_KNOWN):
        assert not [name for name, word in known.items() if word in early and any(part in name for part in later) and not name.startswith("origin_")]
        assert all(known[name] in (SW.AT_ITS_TICK, SW.AT_ITS_EVENT_END, SF.AT_ITS_TICK, SF.AT_ITS_EVENT_END, SF.AFTERWARDS) for name in known
                   if any(name.startswith(x + "_") for x in SW.OUT_NAMES) or name in SW.OUT_NAMES)
    assert all(SF.START_KNOWN[f"origin_{line}_flips_with_less_against_{form}"] == SF.AT_THE_ORIGIN_KNOWN for line in SF.LINES for form in SF.FORMS)
    assert all(SF.CALL_KNOWN[f"flips_buying_less_selling_{form}"] == SF.AT_THE_CALL for form in SF.FORMS)
    assert SF.CALL_KNOWN["seen_at_its_tick"] == SF.AT_THE_CALLS_TICK and SF.CALL_KNOWN["no_way_out_read"] == SF.AT_THE_ORIGIN_KNOWN
    # ON A CALL NOTHING IS SAID KNOWN AT THE START PRINT'S OWN TICK: a call made by trades leaving has its start print before the call
    assert SF.AT_THE_START not in SF.CALL_KNOWN.values()
    for name in ("later_extreme_so_far", "start_earlier_highs_unbroken", "start_earlier_highs_unbroken_distinct_prices", "start_steps_from_the_trade_days_first_print"):
        assert SF.CALL_KNOWN[name] == SF.AT_THE_CALLS_TICK and SF.START_KNOWN[name] == SF.AT_THE_START
    for prefix in SW.ORDER:                                 # where the start came first, how far it lies from the call needs the call's tick
        assert SF.CALL_KNOWN[f"{prefix}_start_seconds_from_the_call"] == SF.CALL_KNOWN[f"{prefix}_start_ticks_from_the_call"] == SF.AT_THE_LATER_OF_THE_TWO
    assert SF.CALL_KNOWN["origin_last_call_line"] == SF.AT_THE_ORIGIN_KNOWN and receipt["the_program"]["sha256"] == hashlib.sha256(Path(SF.__file__).read_bytes()).hexdigest()
    assert SF.START_KNOWN["back_of_is"] == SF.AFTERWARDS and SF.START_KNOWN["first_going_back_then"] == SF.AFTERWARDS
    for line in SF.LINES:
        for way in SIGN:
            mine = [n for n in range(len(c["call_line"])) if c["line"][n] == line and c["direction"][n] == way]
            cell = receipt["counts"]["calls"][f"{line}, {way}"]
            assert cell["lines"] == len(mine) and cell["flips"] == sum(c["is_a_flip"][n] for n in mine)
            assert cell["seen_at_its_tick"] == sum(1 for n in mine if c["seen_at_its_tick"][n])
            assert cell["no_way_out_read"] == dict(sorted(collections.Counter(c["no_way_out_read"][n] or "the ways out are read" for n in mine).items()))
            assert cell["with_no_start_standing"] == sum(1 for n in mine if c["starts_standing_at_the_call"][n] == 0)
    for kind in SW.KINDS.values():
        for way in SIGN:
            mine = [n for n in range(len(s["trade_line"])) if j["kind"][n] == kind and j["direction"][n] == way]
            cell = receipt["counts"]["starts"][f"{kind}, {way}"]
            assert cell["lines"] == len(mine) and cell["no_start"] == sum(1 for n in mine if j["no_start"][n])
            assert cell["with_a_first_going_back"] == sum(1 for n in mine if s["first_going_back_position_on_tape"][n] is not None)
            assert cell["the_way_back_in"] == dict(sorted(collections.Counter(s["back_in_is"][n] or "none" for n in mine).items()))


# ---------------------------------------------------------------- the tape cut at an event's end

def governed_by(name: str, f, calls: dict, j: dict):
    """For a column known 'at its own tick' or 'at its event's end': the place on the tape it is known at on this line (None:
    it never came), read from the WHOLE tape's tables. `f(name)` gives this line's value of a column."""
    for x in SW.OUT_NAMES:
        if name == x or name.startswith(x + "_") and not name.startswith("b2_next_call"):
            return f(f"{x}_event_end_position_on_tape")
    if name.startswith("b2_next_call"):
        m = f("b2_next_call_same_way_line")
        return None if m is None else calls["tick_position_on_tape"][m]
    if "_turned_" in name:
        return f(name[:name.index("_turned_")] + "_turned_position_on_tape")
    for h in ("h1_first", "h2_first", "first_going_back"):
        if name.startswith(h + "_"):
            return f(f"{h}_position_on_tape")
    if "_next_call_with_" in name:
        m = f(name[:6] + "_next_call_with_line")
        return None if m is None else calls["tick_position_on_tape"][m]
    if name == "dipole_first_with_position_on_tape":
        return f(name)
    for prefix in SW.ORDER:
        if name.startswith(prefix + "_start_"):                 # the later of the call's tick and that start's origin
            m = f(f"{prefix}_start_trade_line")
            return None if m is None else max(j["origin_position_on_tape"][m], f("tick_position_on_tape"))
    if name.startswith("back_in_"):
        m = f("back_in_trade_line")
        return None if m is None else j["origin_position_on_tape"][m]
    raise AssertionError(name)


@there
def test_with_the_tape_cut_at_an_events_end_everything_known_up_to_the_cut_is_the_same(made):
    """The program's own making on the tape cut at ONE exchange event's end (the next event received strictly later), the lows
    and the join table made again on the cut tape by their own programs and the look-ahead walked to the cut: every call that
    began by the cut and every start whose print stood by it has its line; what is known at the call, its tick, the start or
    the origin is the same; what is known at its own tick is the same where that tick came by the cut."""
    C, c, s, j = made["C"], made["calls"], made["starts"], made["j"]
    S, r = C["s"], C["r"]
    e = len(r["end_rows"]) * 3 // 5
    while int(r["received"][r["end_rows"][e] + 1]) <= int(r["received"][r["end_rows"][e]]):
        e += 1
    cut_row = int(r["end_rows"][e])
    cut, cut_time = int(r["position"][cut_row]), int(r["received"][cut_row])
    kept = int((S["position"] <= cut).sum())
    short_s = {name: S[name][:kept] for name in ("position", "time", "price")}
    short_s["by_tape_place"] = {}
    for line, name in SF.LINES.items():
        reads = int(np.searchsorted(S[name + "_at"], cut_time, "right"))
        short_s[name + "_at"], short_s[name] = S[name + "_at"][:reads], S[name][:reads]
        short_s["by_tape_place"][line] = {key: values[:reads] for key, values in S["by_tape_place"][line].items()}
    short_r = SL.held({name: values[:cut_row + 1] for name, values in r.items() if name != "end_rows"})
    cut_lows = SL.lows(DAY, short_s, short_r, made["opens"], made["closes"])
    lows = {name: [f[name] for f in cut_lows] for name in SW.LOWS_COLUMNS}
    e20, d60 = C["e20"][:cut_row + 1], C["d60"][:cut_row + 1]
    short_join = SW.make(DAY, short_s, short_r, e20, d60, lows, LR.table(FILES["step3"], SW.STEP_3_COLUMNS), made["closes"])
    join = {name: [f[name] for f in short_join] for name in SF.JOIN_COLUMNS}
    step3 = dict(C["step3"], candidate=[word if at <= cut_time else "(after the cut)" for word, at in zip(C["step3"]["candidate"], C["step3"]["began_received_ns"])])
    short_C = SF.context(DAY, short_s, short_r, e20, d60, lows, C["humps"], step3, C["kin"], (C["sign"][:kept], C["size"][:kept]),
                         SF.look_ahead_of(DAY, ROWS, TRADE_DAY, cut), made["opens"], made["closes"])
    short_calls, short_starts = SF.make(short_C, join)
    assert 1000 < len(short_calls) < len(c["call_line"]) and 2000 < len(short_starts) < len(s["trade_line"])
    early = (SF.AT_THE_CALL, SF.AT_THE_CALLS_TICK, SF.AT_THE_START, SF.AT_THE_ORIGIN_KNOWN, SF.A_KEY)
    at_its_tick = (SF.AT_ITS_TICK, SF.AT_ITS_EVENT_END, SW.AT_ITS_TICK, SW.AT_ITS_EVENT_END)
    held, later = collections.Counter(), collections.Counter()
    # A CALL'S LINE NUMBER IS ITS PLACE IN THE TABLE, and the table of the cut tape is shorter: a call is the same call by its line of
    # step 3's table (`candidate_line`), and a column that holds a call's line number is read through that
    whole_of = {line: n for n, line in enumerate(c["candidate_line"])}
    to_whole = {f["call_line"]: whole_of[f["candidate_line"]] for f in short_calls}
    assert [to_whole[f["call_line"]] for f in short_calls] == sorted(to_whole.values())       # in the same order
    names_a_call = lambda name: name == "call_line" or name.endswith(("last_call_line", "next_call_with_line", "next_call_same_way_line"))
    equal = lambda name, cut_value, value: same(to_whole[cut_value] if names_a_call(name) and cut_value is not None else cut_value, value)
    for f in short_calls:                                   # the calls: the same calls, in the same order
        n = to_whole[f["call_line"]]
        assert (c["line"][n], c["hump"][n]) == (f["line"], f["hump"]) and c["began_received_ns"][n] <= cut_time
        origin = c["origin_position_on_tape"][n]
        if origin is None or origin > cut:                  # its tick or its origin lies past the cut: only what is known at the call is compared
            for name in SF.CALL_NAMES:
                if SF.CALL_KNOWN[name] in (SF.AT_THE_CALL, SF.A_KEY):
                    assert equal(name, f[name], c[name][n]), (n, name, f[name], c[name][n])
            continue
        get = lambda name: c[name][n]
        for name in SF.CALL_NAMES:
            known = SF.CALL_KNOWN[name]
            if known in early:
                assert equal(name, f[name], c[name][n]), (n, name, f[name], c[name][n])
                held[known[:22]] += 1
            elif known in at_its_tick and c["no_way_out_read"][n] == "" or name.endswith("_from_the_call"):
                at = governed_by(name, get, c, j)
                if at is not None and at <= cut:
                    assert equal(name, f[name], c[name][n]), (n, name, f[name], c[name][n])
                    held["a call, at its own tick"] += 1
                else:
                    later["a call"] += 1
                    if name in SW.OUT_NAMES:
                        assert f[name] == SF.OPEN, (n, name)     # it closed after the cut, or never: the cut tape cannot hold it
    for n, f in enumerate(short_starts):                    # the starts: the cut join table's lines are the whole one's first lines
        assert f["trade_line"] == n and join["start_print_position_on_tape"][n] == j["start_print_position_on_tape"][n] <= cut
        get = lambda name: s[name][n] if name in s else j[name][n]
        for name in SF.START_NAMES:
            known = SF.START_KNOWN[name]
            if known in early:
                assert equal(name, f[name], s[name][n]), (n, name, f[name], s[name][n])
                held["a start, " + known[:22]] += 1
            elif known in at_its_tick and not j["no_start"][n]:
                at = governed_by(name, get, c, j)
                if name.startswith("back_in_") and at is not None and at <= cut:
                    assert s["back_in_trade_line"][n] == f["back_in_trade_line"]
                if at is not None and at <= cut:
                    assert equal(name, f[name], s[name][n]), (n, name, f[name], s[name][n])
                    held["a start, at its own tick"] += 1
                else:
                    later["a start"] += 1
    assert all(v > 2000 for v in held.values()) and len(held) >= 7 and later["a call"] > 100 and later["a start"] > 100
    print("\nheld on the cut tape:", dict(held), "came after the cut or never:", dict(later))
