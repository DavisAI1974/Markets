"""The check of `root.swing_trades` (the bigger swings, step 6, part 2: the join table). Made on the REAL stored tape of a
research trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The table the program WRITES is read back and made again BY SECOND METHODS:
  every distinct start is found again by a plain pass over the placed lows table (the kind, the start print, the side, the
  bail level, the lows it stands for), and where it was first seen by a plain walk print by print from its earliest low;
  the print bail and the quote bail of EVERY line are the placed lows table's own, for every low the line stands for, and
  bail 3 and bail 2 by the clock of every line at the low are step 5's placed table's own;
  for one line in every so many, EVERY WAY OUT is found again by ONE PLAIN WALK TICK BY TICK from the start print along
  the rows the gate passes (no array search, no table of places): the origin, a break inside the start's own event, the
  print bail, the quote bail, bail 2, bail 3, the exit state, the ride exit, the guard in both its forms, J1 and the
  handover, and everything written at a close (the print standing, the settled quote's change on each side, the two
  lines, how long in seconds, ticks, exchange events and prints);
  the readings of the page's A8 by a pass back from the print with the lowest print since (no table of breaks);
  the counts of the receipt from the written table, and the record of the holds and the ride exit by a plain pass over
  step 4's placed table with the two lines read from the decider's own columns at each print's tick (the program reads
  them from step 3's table and turns them);
  and, with the tape CUT at an exchange event's end, everything known up to the cut is the same.
Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import collections
import hashlib
import math
import os
from pathlib import Path

import numpy as np
import pytest

from root import leg_renders as LR
from root import look_ahead as LA
from root import price_swings as PS
from root import swing_lows as SL
from root import swing_trades as SW
from root import swing_turns as ST
from root import tape
from root.trade_renders import trade_day_bounds

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
AFTER = ROWS / "afterwards"
LOWS = AFTER / "swing-lows" / f"research-swing-lows-{DAY}.parquet"
STEP_3 = AFTER / "swing-candidates" / f"research-swing-candidates-{DAY}.parquet"
STEP_4 = AFTER / "swing-rides" / f"research-swing-rides-{DAY}.parquet"
STEP_5 = AFTER / "swing-bails" / f"research-swing-bails-{DAY}.parquet"
there = pytest.mark.skipif(not all(p.exists() for p in (ROWS / "crypto-ng-tick", LOWS, STEP_3, STEP_4, STEP_5)),
                           reason="the stored tables of %s (the tick tables and the placed tables of steps 3, 4, 5 and 6) are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}
UNIT = 10 ** 9 // PS.STEPS_PER_DOLLAR                  # a price step in the stored rows' price unit
GATE_COLUMNS = ["received_time_ns", "exchange_event", "action", "price", "best_bid", "best_ask", "best_bid_size", "best_ask_size"]
EVERY = int(os.environ.get("WALK_ONE_LINE_IN", "10"))  # the plain walk is made for one line in this many, of every kind and way
KIND_PREFIX = {word: prefix for prefix, word in SW.KINDS.items()}
STOOD = SW.STANDS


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
    out = tmp_path_factory.mktemp("swing-trades")
    receipt = SW.run(DAY, ROWS, out)
    c = pq.read_table(out / f"research-swing-trades-{DAY}.parquet").to_pydict()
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
    lows = pq.read_table(LOWS).to_pydict()
    step5 = pq.read_table(STEP_5, columns=["bail2_fired", "bail2_received_ns", "bail3_fired", "bail3_print_position_on_tape"]).to_pydict()
    step3 = pq.read_table(STEP_3, columns=["seconds_fell", "steps_fell"]).to_pydict()
    opens, closes = trade_day_bounds(TRADE_DAY)
    return dict(receipt=receipt, c=c, g=g, lows=lows, step5=step5, step3=step3, out=out, opens=opens, closes=closes)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SW.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_every_distinct_start_by_a_plain_pass_over_the_placed_lows_table(made):
    """One line for a kind of start, a start print, a side and a bail level's price; the lows it stands for; the earliest of
    them; the other kinds at the same print, side and level; the order of the lines."""
    c, lows, g = made["c"], made["lows"], made["g"]
    found = collections.OrderedDict()
    for i in range(len(lows["low_line"])):
        for prefix, start, _ in SL.SETS:
            if start != "at_the_low" and not lows[f"{start}_given"][i]:
                continue
            at = lows["print_position_on_tape"][i] if start == "at_the_low" else lows[f"{start}_position_on_tape"][i]
            sd = SIGN[lows["direction"][i]]
            level = sd * int(round(lows["low_price"][i] * PS.STEPS_PER_DOLLAR)) + lows[f"{prefix}_bail_level_steps_from_the_low"][i]
            found.setdefault((at, SW.KINDS[prefix], lows["direction"][i], sd * level), []).append(i)
    keys = [(c["start_print_position_on_tape"][n], c["kind"][n], c["direction"][n], int(round(c["bail_level_price"][n] * PS.STEPS_PER_DOLLAR)))
            for n in range(len(c["trade_line"]))]
    assert len(set(keys)) == len(keys) == len(found) and set(keys) == set(found)
    order = [(c["start_print_position_on_tape"][n], list(SW.KINDS.values()).index(c["kind"][n]), -SIGN[c["direction"][n]],
              SIGN[c["direction"][n]] * keys[n][3]) for n in range(len(keys))]
    assert order == sorted(order) and c["trade_line"] == list(range(len(keys)))
    at_print = collections.defaultdict(list)
    for at, kind, direction, level in keys:
        at_print[(at, direction, level)].append(kind)
    for n, key in enumerate(keys):
        mine = found[key]
        sd = SIGN[key[2]]
        assert c["low_lines"][n] == mine and c["lows_it_stands_for"][n] == len(mine) and c["earliest_low_line"][n] == mine[0] == min(mine)
        assert c["other_kinds_at_this_print_side_and_bail_level"][n] == "; ".join(k for k in at_print[(key[0], key[2], key[3])] if k != key[1])
        row = g["row_of"][key[0]]
        assert g["trade"][row] and c["start_price"][n] == g["price"][row] / PS.STEPS_PER_DOLLAR and c["start_received_ns"][n] == g["received"][row]
        assert c["start_print_number"][n] == g["prints_upto"][row] - 1
        assert c["start_steps_from_the_bail_level"][n] == sd * (g["price"][row] - key[3]) >= 0
        assert c["low_level_at_the_event_end"][n] == lows["level_at_the_event_end"][mine[0]]
        assert same(c["low_level_size_before_the_print"][n], lows["level_size_before_the_print"][mine[0]])
        assert same(c["low_level_size_at_the_event_end"][n], lows["level_size_at_the_event_end"][mine[0]])
        assert same(c["low_seconds_of_the_way_in"][n], made["step3"]["seconds_fell"][mine[0]]) and same(c["low_steps_of_the_way_in"][n], made["step3"]["steps_fell"][mine[0]])
        assert c["trade_day"][n] == DAY
    print("\ndistinct starts:", len(keys), "from", len(lows["low_line"]), "lows")


@there
def test_the_print_bail_and_the_quote_bail_are_the_lows_tables_own_and_bail_3_and_the_clocks_bail_2_are_step_5s(made):
    """The second method for four things on EVERY line: the placed tables of two other checked programs. Every low a line
    stands for gives the same print bail and quote bail. EVERY KIND holds step 5's bail 3 and, beside its tick, step 5's
    bail 2 by the clock, taken from THE LOW THE BAIL LEVEL IS THE PRICE OF: the earliest low for the three kinds under the
    low, and for 'higher' under the higher low and for 'back' the low printed where the start was first seen (step 5 reads
    from that low's entry, this table from the origin: on a line that is a start no print between the two stands below the
    level). THE HANDOVER is made again on every line from the written closes of bail 2, bail 3 and the exit state and the
    first tick the dipole was with the trade: a bail closes it only STRICTLY BEFORE that tick."""
    c, lows, step5 = made["c"], made["lows"], made["step5"]
    low_at = {(lows["direction"][i], lows["print_position_on_tape"][i]): i for i in range(len(lows["low_line"]))}
    assert len(low_at) == len(lows["low_line"])
    held = collections.Counter()
    for n in range(len(c["trade_line"])):
        prefix = KIND_PREFIX[c["kind"][n]]
        if c["no_start"][n]:
            assert all(empty(c[name][n]) for name in SW.OUT_NAMES)
            held["no start"] += 1
            continue
        for i in c["low_lines"][n]:
            assert same(c["b1_position_on_tape"][n], lows[f"{prefix}_print_bail_position_on_tape"][i]), (n, i)
            assert same(c["bq_position_on_tape"][n], lows[f"{prefix}_quote_bail_position_on_tape"][i]), (n, i)
        assert (c["b1"][n] == SW.OPEN) == empty(c["b1_position_on_tape"][n]) and (c["bq"][n] == SW.OPEN) == empty(c["bq_position_on_tape"][n])
        assert (c["bq"][n] == SW.NO_LIFE) == (c["bq_position_on_tape"][n] == c["origin_position_on_tape"][n])
        if prefix in ("higher_under_the_higher_low", "back"):       # the low whose price is the bail level: printed where the start was first seen
            i = low_at[(c["direction"][n], c["first_seen_position_on_tape"][n])]
            assert int(round(lows["low_price"][i] * PS.STEPS_PER_DOLLAR)) == int(round(c["bail_level_price"][n] * PS.STEPS_PER_DOLLAR)), n
        else:
            i = c["earliest_low_line"][n]
        assert same(c["b3_print_position_on_tape"][n], step5["bail3_print_position_on_tape"][i] if step5["bail3_fired"][i] else None), n
        assert same(c["b2_by_the_clock_received_ns"][n], step5["bail2_received_ns"][i] if step5["bail2_fired"][i] else None), n
        held[c["kind"][n]] += 1                                    # every kind, "at the low" among them
        # what must hold between the ways out, whatever the tape
        place = {name: c[f"{name}_position_on_tape"][n] for name in SW.OUT_NAMES}
        later = lambda a, b: empty(place[a]) or (not empty(place[b]) and place[b] <= place[a])
        assert later("b1", "x3p") and later("bq", "x3q") and later("b2", "b1") and later("b3", "b1") and later("j2", "j1")
        three = [place[x] for x in ("b2", "b3", "x1") if not empty(place[x])]
        assert same(place["j1"], min(three) if three else None)
        came = c["dipole_first_with_position_on_tape"][n]            # the handover, made again from the written columns
        before = {x: place[x] for x in ("b2", "b3") if not empty(place[x]) and (empty(came) or place[x] < came)}
        if before:
            tick = min(before.values())
            spoke = " and ".join(SW.SPOKE[x] for x in ("b2", "b3") if before.get(x) == tick)
        else:
            tick, spoke = place["x1"], "" if empty(place["x1"]) else SW.SPOKE["x1"]
        assert same(place["j2"], tick) and c["j2_spoke"][n] == spoke, (n, place, came, c["j2_spoke"][n])
        held["the handover closed by a bail before the dipole came over"] += bool(before)
        held["a bail on the very tick the dipole came over"] += any(not empty(place[x]) and not empty(came) and place[x] == came for x in ("b2", "b3"))
        if not empty(c["b2_by_the_clock_seconds_before_the_tick"][n]):
            assert c["b2_by_the_clock_seconds_before_the_tick"][n] >= 0
        assert empty(place["b2"]) or not empty(c["b2_by_the_clock_received_ns"][n])
    assert held["at the low"] > 1000 and all(held[kind] > 500 for kind in SW.KINDS.values())
    assert held["the handover closed by a bail before the dipole came over"] > 1000
    print("\nlines held against the placed tables:", dict(held))


def plain_walk(g: dict, sd: int, start: int, level: int) -> dict:
    """ONE PLAIN WALK TICK BY TICK from the start print's row: the origin, whether the level broke inside the start's own
    event, and the first tick each of the eight ways out says close (None: never), with what the guard and the ride's
    high were there. Prices and levels are turned so that the trade's way is up."""
    price, ends, trade, e20, d60 = g["price"], g["ends"], g["trade"], g["e20"], g["d60"]
    quote = g["bid"] if sd == 1 else g["ask"]
    total = len(price)
    guard, high, dip, moves = level, sd * price[start], None, 0
    last = high                                             # the print before
    t, broke = start, False
    while not ends[t]:                                      # the rest of the start print's own exchange event: the bookkeeping only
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
    out = dict(origin=origin, no_start=broke, tick=dict.fromkeys(("b1", "bq", "b2", "b3", "x1", "x2", "x3p", "x3q")), with60=None)
    if broke:
        return out
    tick = out["tick"]
    if side_of(d60[origin], sd) == 1:
        out["with60"] = origin
    if quote[origin] is not None:
        if sd * quote[origin] < level:
            tick["bq"] = origin
        if sd * quote[origin] < guard:
            tick["x3q"], out["x3q_guard"] = origin, (moves, guard)
    bounced, new_low = False, None
    for t in range(origin + 1, total):
        a20, s60 = side_of(e20[t], sd) == -1, side_of(d60[t], sd)
        if trade[t]:
            v = sd * price[t]
            if tick["x3p"] is None and v < guard:
                tick["x3p"], out["x3p_guard"] = t, (moves, guard)
            if tick["b1"] is None:
                if v < level:
                    tick["b1"] = t
            elif tick["b3"] is None:
                if not bounced:
                    if v > last:
                        bounced, new_low = True, last
                elif v < new_low:
                    tick["b3"] = t
            if tick["x2"] is None and v < high and high > level and 2 * v < high + level and a20 and s60 == -1:
                tick["x2"], out["x2_high"] = t, high
            if v > high:
                if dip is not None and dip > guard:
                    guard, moves = dip, moves + 1
                high, dip = v, None
            elif v < high and (dip is None or v < dip):
                dip = v
            last = v
        if tick["b2"] is None and last < level and a20 and s60 != 1:
            tick["b2"] = t
        if tick["x1"] is None and a20 and s60 == 1:
            tick["x1"] = t
        if out["with60"] is None and s60 == 1:
            out["with60"] = t
        if ends[t] and quote[t] is not None:
            if tick["bq"] is None and sd * quote[t] < level:
                tick["bq"] = t
            if tick["x3q"] is None and sd * quote[t] < guard:
                tick["x3q"], out["x3q_guard"] = t, (moves, guard)
        if out["with60"] is not None and None not in tick.values():
            break
    out["at_the_end"] = (moves, guard)
    return out


def standing_lows(q: np.ndarray, lows_at: np.ndarray, at: int) -> np.ndarray:
    """The lows printed before print `at` under whose price no print has come up to and including it: by a pass BACK from
    the print with the lowest print since (no table of where each low broke)."""
    lowest_after = np.minimum.accumulate(q[at::-1])[::-1]             # for each print up to `at`: the lowest print from it to `at`
    mine = lows_at[lows_at < at]
    return mine[q[mine] <= lowest_after[mine + 1]]


@there
def test_every_way_out_by_one_plain_walk_tick_by_tick_for_one_line_in_every_so_many(made):
    c, g, lows = made["c"], made["g"], made["lows"]
    position, received, prints = g["position"], g["received"], g["prints"]
    values = {sd: np.array([sd * g["price"][i] for i in prints], np.int64) for sd in (1, -1)}
    lows_at = {sd: np.array([k for k, d in zip(lows["print_number"], lows["direction"]) if SIGN[d] == sd], np.int64) for sd in (1, -1)}
    walked, seen = collections.Counter(), collections.Counter()
    for n in range(len(c["trade_line"])):
        kind, direction = c["kind"][n], c["direction"][n]
        seen[(kind, direction)] += 1
        if seen[(kind, direction)] % EVERY != 1:
            continue
        sd, start = SIGN[direction], g["row_of"][c["start_print_position_on_tape"][n]]
        level = sd * int(round(c["bail_level_price"][n] * PS.STEPS_PER_DOLLAR))
        q, p = values[sd], c["start_print_number"][n]
        w = plain_walk(g, sd, start, level)
        origin = w["origin"]
        assert c["origin_position_on_tape"][n] == position[origin] and c["origin_received_ns"][n] == received[origin]
        assert c["no_start"][n] == (SW.NO_START if w["no_start"] else "")
        own, other = (g["bid"], g["ask"]) if sd == 1 else (g["ask"], g["bid"])
        size = (g["bid_size"], g["ask_size"]) if sd == 1 else (g["ask_size"], g["bid_size"])
        assert same(c["origin_best_bid"][n], None if g["bid"][origin] is None else g["bid"][origin] / PS.STEPS_PER_DOLLAR)
        assert same(c["origin_best_ask"][n], None if g["ask"][origin] is None else g["ask"][origin] / PS.STEPS_PER_DOLLAR)
        assert same(c["origin_own_quote_steps_from_the_bail_level"][n], None if own[origin] is None else sd * own[origin] - level)
        assert same(c["origin_other_quote_steps_from_the_bail_level"][n], None if other[origin] is None else sd * other[origin] - level)
        assert same(c["origin_own_quote_size"][n], size[0][origin]) and same(c["origin_other_quote_size"][n], size[1][origin])
        assert c["origin_line20"][n] == STOOD[side_of(g["e20"][origin], sd)] and c["origin_line60"][n] == STOOD[side_of(g["d60"][origin], sd)]
        assert c["seconds_left_in_the_trade_day"][n] == (made["closes"] - received[origin]) / NS
        for span in (20, 60):                               # the tape's speed: a plain count back from the start print
            count, i = 0, p
            while i >= 0 and received[prints[i]] > received[start] - span * NS:
                count, i = count + 1, i - 1
            assert c[f"prints_in_the_{span}_seconds_up_to_the_start"][n] == count
        # the page's A8 at the start: a pass back from the start print
        stand = standing_lows(q, lows_at[sd], p)
        assert c["start_earlier_lows_unbroken"][n] == len(stand) and c["start_earlier_lows_unbroken_distinct_prices"][n] == len(set(q[stand].tolist()))
        stood_for = {lows["print_number"][i] for i in c["low_lines"][n]}
        assert c["start_earlier_lows_unbroken_the_trades_own"][n] == sum(1 for k in stand.tolist() if k in stood_for or q[k] == level)
        if p == 0:
            assert empty(c["start_steps_above_the_trade_days_low_so_far"][n])
        else:
            lowest, highest = int(q[:p].min()), int(q[:p].max())
            assert c["start_steps_above_the_trade_days_low_so_far"][n] == int(q[p]) - lowest
            assert same(c["start_place_in_the_trade_days_range_so_far"][n], (int(q[p]) - lowest) / (highest - lowest) if highest > lowest else None)
        # first seen: a plain walk print by print from the earliest low
        k = lows["print_number"][c["earliest_low_line"][n]]
        prefix = KIND_PREFIX[kind]
        if prefix in ("at_the_low", "above"):
            first_seen = k
        elif prefix.startswith("higher"):
            top, top_at, low_at = None, None, None
            for i in range(k + 1, p):
                if q[i] == q[k] and top is None:
                    continue                                # still at the low's own price
                if top is None or q[i] > top:
                    top, top_at, low_at = q[i], i, None
                elif q[i] < top and (low_at is None or q[i] < q[low_at]):
                    low_at = i
            first_seen = low_at
        else:
            first_seen, i = None, k + 1
            while q[i] >= q[k]:
                i += 1
            for j in range(i, p):
                if first_seen is None or q[j] < q[first_seen]:
                    first_seen = j
        assert c["first_seen_position_on_tape"][n] == position[prints[first_seen]] and c["first_seen_received_ns"][n] == received[prints[first_seen]]
        assert c["seconds_from_first_seen_to_known"][n] == (received[start] - received[prints[first_seen]]) / NS
        walked[(kind, direction, "no start" if w["no_start"] else "a start")] += 1
        if w["no_start"]:
            continue
        assert c["dipole_with_at_the_origin"][n] == (w["with60"] == origin)
        assert same(c["dipole_first_with_position_on_tape"][n], None if w["with60"] is None else position[w["with60"]])
        assert same(c["dipole_first_with_seconds_from_the_origin"][n], None if w["with60"] is None else (received[w["with60"]] - received[origin]) / NS)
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
        assert c["j1_spoke"][n] == spoke["j1"] and c["j2_spoke"][n] == spoke["j2"]
        for name in SW.OUT_NAMES:
            t = tick[name]
            if t is None:
                assert c[name][n] == SW.OPEN == c[f"{name}_result"][n], (n, name)
                assert all(empty(c[f"{name}{tail}"][n]) for tail, _, _ in SW.PER_OUT if tail not in ("", "_result")), (n, name)
                continue
            word = SW.NO_LIFE if name == "bq" and t == origin else SW.AT_THE_ORIGIN if name == "x3q" and t == origin else SW.CLOSED
            assert c[name][n] == word and c[f"{name}_position_on_tape"][n] == position[t] and c[f"{name}_received_ns"][n] == received[t], (n, name)
            j = t
            while not g["trade"][j]:                        # the print standing: a plain walk back
                j -= 1
            e = t
            while not g["ends"][e]:                         # the end of the closing tick's own exchange event: a plain walk on
                e += 1
            assert c[f"{name}_print_position_on_tape"][n] == position[j] and c[f"{name}_event_end_position_on_tape"][n] == position[e]
            assert c[f"{name}_print_steps_from_the_start"][n] == sd * (g["price"][j] - g["price"][start])
            change = lambda quote: None if quote[origin] is None or quote[e] is None else sd * (quote[e] - quote[origin])
            moved = change(own)
            assert same(c[f"{name}_own_quote_steps_from_the_origin"][n], moved) and same(c[f"{name}_other_quote_steps_from_the_origin"][n], change(other))
            assert c[f"{name}_result"][n] == (SW.RESULTS[4] if moved is None else SW.RESULTS[0] if moved > 0 else SW.RESULTS[1] if moved == 0 else SW.RESULTS[2])
            assert c[f"{name}_line20"][n] == STOOD[side_of(g["e20"][t], sd)] and c[f"{name}_line60"][n] == STOOD[side_of(g["d60"][t], sd)]
            assert c[f"{name}_seconds_from_the_origin"][n] == (received[t] - received[origin]) / NS and c[f"{name}_ticks_from_the_origin"][n] == t - origin
            assert c[f"{name}_exchange_events_from_the_origin"][n] == g["ends_upto"][e] - g["ends_upto"][origin]
            assert c[f"{name}_prints_from_the_origin"][n] == g["prints_upto"][t] - g["prints_upto"][origin]
            if name in SW.BAILS:                            # the page's A8 again at the print standing at the bail's place
                at = g["prints_upto"][j] - 1
                stand = standing_lows(q, lows_at[sd], at)
                assert c[f"{name}_earlier_lows_unbroken"][n] == len(stand)
                assert c[f"{name}_earlier_lows_unbroken_distinct_prices"][n] == len(set(q[stand].tolist()))
                lowest, highest = int(q[:at].min()), int(q[:at].max())
                assert c[f"{name}_steps_above_the_trade_days_low_so_far"][n] == int(q[at]) - lowest
                assert same(c[f"{name}_place_in_the_trade_days_range_so_far"][n], (int(q[at]) - lowest) / (highest - lowest) if highest > lowest else None)
        for name in ("x3p", "x3q"):                         # the guard at the close; where it never closed, the guard at the trade day's end
            moves, guard = w[f"{name}_guard"] if tick[name] is not None else w["at_the_end"]
            assert c[f"{name}_guard_moves"][n] == moves and c[f"{name}_guard_steps_from_the_bail_level"][n] == guard - level, (n, name)
        if tick["x2"] is not None:
            high = w["x2_high"]
            assert c["x2_ride_high_steps_from_the_start"][n] == high - sd * g["price"][start]
            at = g["prints_upto"][tick["x2"]] - 1
            then = SW.THEN[3] if q[at] < level else SW.THEN[2]
            if q[at] >= level:
                for i in range(at + 1, len(q)):             # a plain walk on from the close: which came first
                    if q[i] > high or q[i] < level:
                        then = SW.THEN[0] if q[i] > high else SW.THEN[1]
                        break
            assert c["x2_then"][n] == then
    kinds = {(kind, direction) for kind, direction, word in walked if word == "a start"}
    assert len(kinds) == 2 * len(SW.KINDS) and sum(walked.values()) > 1500
    print("\nlines walked tick by tick:", sum(walked.values()), dict(sorted(walked.items())))


def tenths(values) -> list:
    values = sorted(float(v) for v in values if not empty(v))
    n = len(values)
    if not n:
        return [None] * len(LA.TENTHS)
    out = []
    for p in LA.TENTHS:
        lo, hi = 0, n - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if bisect.bisect_right(values, values[mid]) * 100 >= p * n:
                hi = mid
            else:
                lo = mid + 1
        out.append(values[lo])
    return out


@there
def test_every_column_says_when_it_is_known_and_the_counts_are_the_tables_own(made):
    c, receipt, out = made["c"], made["receipt"], made["out"]
    name = f"research-swing-trades-{DAY}.parquet"
    assert list(c) == SW.NAMES == [x["name"] for x in receipt["columns"]] and len(set(SW.NAMES)) == len(SW.NAMES)
    assert all(what and known for _, what, known in SW.COLUMNS)
    assert receipt["files"][name] == dict(lines=len(c["trade_line"]), columns=len(SW.NAMES), sha256=hashlib.sha256((out / name).read_bytes()).hexdigest())
    assert receipt["place"] == SW.PLACE == "afterwards/swing-trades/" and receipt["trade_day"] == DAY and receipt["provisional_and_gross"] is True
    assert SW.KNOWN["x2_then"] == SW.AFTERWARDS and all(SW.KNOWN[f"{x}_own_quote_steps_from_the_origin"] == SW.AT_ITS_EVENT_END for x in SW.OUT_NAMES)
    # THE EARLIEST LABEL IS PINNED, NAME BY NAME: a column said known at the start print's own tick is one of these and no other
    # (each is made from the start print, the prints before it, or the earliest low's own print and the way into it)
    assert {x for x in SW.NAMES if SW.KNOWN[x] == SW.AT_THE_START} == {
        "trade_day", "kind", "direction", "start_print_position_on_tape", "start_print_number", "start_received_ns", "start_price", "bail_level_price",
        "start_steps_from_the_bail_level", "low_lines", "lows_it_stands_for", "earliest_low_line", "other_kinds_at_this_print_side_and_bail_level",
        "first_seen_position_on_tape", "first_seen_received_ns", "seconds_from_first_seen_to_known", "prints_in_the_20_seconds_up_to_the_start",
        "prints_in_the_60_seconds_up_to_the_start", "start_earlier_lows_unbroken", "start_earlier_lows_unbroken_distinct_prices",
        "start_earlier_lows_unbroken_the_trades_own", "start_steps_above_the_trade_days_low_so_far", "start_place_in_the_trade_days_range_so_far",
        "low_level_size_before_the_print", "low_seconds_of_the_way_in", "low_steps_of_the_way_in"}
    # and the next: known at the origin, the last row of the start print's own exchange event
    assert {x for x in SW.NAMES if SW.KNOWN[x] == SW.AT_THE_ORIGIN_KNOWN} == {
        "origin_position_on_tape", "origin_received_ns", "no_start", "origin_best_bid", "origin_best_ask", "origin_own_quote_steps_from_the_bail_level",
        "origin_other_quote_steps_from_the_bail_level", "origin_own_quote_size", "origin_other_quote_size", "origin_line20", "origin_line60",
        "seconds_left_in_the_trade_day", "low_level_at_the_event_end", "low_level_size_at_the_event_end", "dipole_with_at_the_origin"}
    assert all(SW.KNOWN[x] != SW.AT_THE_START for x in SW.NAMES if x.startswith("origin_"))
    said = receipt["how_the_counts_are_named"]["the record of the holds"]
    assert "THE TWO HOLDS (H1, H2) HAVE A RECORD ONLY HERE" in said and "counted NOWHERE" in said
    lines = range(len(c["trade_line"]))
    for direction in SIGN:
        for kind in SW.KINDS.values():
            mine = [n for n in lines if c["direction"][n] == direction and c["kind"][n] == kind]
            alive = [n for n in mine if not c["no_start"][n]]
            cell = receipt["counts"][direction][kind]
            assert cell["distinct_starts"] == len(mine) and cell["the_lows_they_stand_for"] == sum(c["lows_it_stands_for"][n] for n in mine)
            assert cell["no_start_its_level_broke_inside_the_starts_own_event"] == len(mine) - len(alive)
            assert cell["the_dipole_was_with_the_trade_at_the_origin"] == sum(1 for n in alive if c["dipole_with_at_the_origin"][n])
            assert cell["the_dipole_never_came_over_by_the_trade_days_end"] == sum(1 for n in alive if empty(c["dipole_first_with_position_on_tape"][n]))
            for x in SW.OUT_NAMES:
                rec = cell["ways_out"][x]
                ended = collections.Counter(c[x][n] for n in alive)
                assert rec["by_how_it_ended"] == {word: ended.get(word, 0) for word in (SW.CLOSED, SW.AT_THE_ORIGIN, SW.NO_LIFE, SW.OPEN)}
                assert sum(rec["by_how_it_ended"].values()) == len(alive)
                shut = [n for n in alive if c[x][n] == SW.CLOSED]
                result = collections.Counter(c[f"{x}_result"][n] for n in shut)
                by_low = collections.Counter()
                for n in shut:
                    by_low[c[f"{x}_result"][n]] += c["lows_it_stands_for"][n]
                words = (SW.RESULTS[0], SW.RESULTS[1], SW.RESULTS[2], SW.RESULTS[4])
                assert rec["the_closed_by_the_own_side_quotes_change"] == {word: result.get(word, 0) for word in words}
                assert rec["the_same_counted_once_for_every_low"] == {word: by_low.get(word, 0) for word in words}
                for key, column in (("own_quote_steps", "own_quote_steps_from_the_origin"), ("other_quote_steps", "other_quote_steps_from_the_origin"),
                                    ("print_steps", "print_steps_from_the_start"), ("seconds", "seconds_from_the_origin"), ("ticks", "ticks_from_the_origin"),
                                    ("exchange_events", "exchange_events_from_the_origin"), ("prints", "prints_from_the_origin")):
                    assert rec[f"{key}_in_tenths"] == tenths(c[f"{x}_{column}"][n] for n in shut), (direction, kind, x, key)
                if x in ("j1", "j2"):
                    assert rec["which_spoke"] == dict(sorted(collections.Counter(c[f"{x}_spoke"][n] for n in shut).items()))
                if x == "x2":
                    assert rec["what_came_after_the_close"] == {word: sum(1 for n in shut if c["x2_then"][n] == word) for word in SW.THEN}
                if x in ("x3p", "x3q"):
                    assert rec["guard_moves_in_tenths"] == tenths(c[f"{x}_guard_moves"][n] for n in shut)
                if x == "b2":
                    assert rec["the_clock_came_earlier_than_the_tick"] == sum(1 for n in shut if (c["b2_by_the_clock_seconds_before_the_tick"][n] or 0) > 0)
            both = [n for n in alive if c["j1"][n] == SW.CLOSED and c["j2"][n] == SW.CLOSED]
            assert cell["j1_and_the_handover"] == dict(
                both_closed=len(both), at_the_same_tick=sum(1 for n in both if c["j1_position_on_tape"][n] == c["j2_position_on_tape"][n]),
                the_handover_later=sum(1 for n in both if c["j2_position_on_tape"][n] > c["j1_position_on_tape"][n]),
                j1_closed_and_the_handover_open=sum(1 for n in alive if c["j1"][n] == SW.CLOSED and c["j2"][n] == SW.OPEN))


@there
def test_the_record_of_the_holds_and_the_ride_exit_by_a_plain_pass_with_the_lines_read_at_each_prints_own_tick(made):
    """The program takes the two lines' sides from step 3's table and turns them to the ride; here each is read from the
    decider's own column on the row of the print, against the ride's way. What followed is read line by line."""
    import pyarrow.parquet as pq
    g, record = made["g"], made["receipt"]["the_record_of_the_holds_and_the_ride_exit"]
    rides = pq.read_table(STEP_4, columns=SW.RIDES_COLUMNS).to_pydict()
    word = {1: "with the ride", -1: "against the ride", 0: "at zero or empty"}
    names = ("a new high of the ride came", "the low broke first", "neither by the trade day's end")
    count = collections.defaultdict(collections.Counter)
    spread = collections.defaultdict(lambda: collections.defaultdict(list))
    lines = collections.Counter()
    received, prints = g["received"], g["prints"]
    for i in range(len(rides["direction"])):
        direction = rides["direction"][i]
        sd, row = SIGN[direction], g["row_of"][rides["print_position_on_tape"][i]]
        a, b = side_of(g["e20"][row], sd), side_of(g["d60"][row], sd)
        then = names[0] if not rides["the_peak"][i] and not rides["after_the_peak"][i] else names[1] if not empty(rides["seconds_to_the_low_breaking"][i]) else names[2]
        lines[direction] += 1
        cell = f"the 20-second line {word[a]}; the dipole {word[b]}"
        down, up, lower = rides["steps_below_the_high_so_far"][i], rides["steps_up_so_far"][i], rides["print_is"][i] == "lower"
        if rides["new_high_of_the_ride"][i]:
            groups = [("new", None), ("new", cell)]
            piece = "H1" if a == -1 and b == -1 else None
        elif down > 0:
            back = "back half or less" if down <= up else "back more than half"
            groups = [(back, None), (back, cell)] + ([(back + " lower", None), (back + " lower", cell)] if lower else [])
            piece = "H2" if a == 1 and down <= up else "X2" if a == -1 and b == -1 and down > up else None
        else:
            groups, piece = [("at the high again", None)], None
        for key in groups:
            count[(direction,) + key][then] += 1
        if piece:
            count[(direction, piece, None)][then] += 1
            if lower:
                count[(direction, piece, "lower")][then] += 1
            at = g["prints_upto"][row] - 1
            speed = {}
            for span in (20, 60):                           # the tape's speed: a plain count back from the print
                k, counted = at, 0
                while k >= 0 and received[prints[k]] > received[row] - span * NS:
                    k, counted = k - 1, counted + 1
                speed[span] = counted
            for key, value in (("seconds_riding", rides["seconds_riding"][i]), ("prints_riding", rides["tape_trades_riding"][i]),
                               ("steps_still_to_come", rides["steps_still_to_come"][i]), ("prints_in_the_20_seconds_up_to_it", speed[20]),
                               ("prints_in_the_60_seconds_up_to_it", speed[60])):
                spread[(direction, piece, then)][key].append(value)

    def followed(key) -> dict:
        got = count[key]
        return {"lines": sum(got.values()), **{name: got.get(name, 0) for name in names}}

    def held(rec: dict, key) -> None:
        assert {k: rec[k] for k in ("lines",) + names} == followed(key), key

    cells = [f"the 20-second line {word[a]}; the dipole {word[b]}" for a in (1, -1, 0) for b in (1, -1, 0)]
    for direction in SIGN:
        rec = record[direction]
        assert rec["lines"] == lines[direction]
        held(rec["at a new high of the ride"], (direction, "new", None))
        for cell in cells:
            held(rec["at a new high of the ride"]["by_the_two_lines"][cell], (direction, "new", cell))
        for back in ("back half or less", "back more than half"):
            part = rec["at a print below the ride's high so far"][back]
            held(part, (direction, back, None))
            held(part["the_lower_prints_only"], (direction, back + " lower", None))
            for cell in cells:
                held(part["by_the_two_lines"][cell], (direction, back, cell))
                held(part["the_lower_prints_only"]["by_the_two_lines"][cell], (direction, back + " lower", cell))
        held(rec["at a print back at the ride's high so far"], (direction, "at the high again", None))
        for piece, title in (("H1", "H1, a new high with both lines against the ride"),
                             ("H2", "H2, below the high so far, the 20-second line with the ride, back half or less"),
                             ("X2", "X2, below the high so far, both lines against the ride, back more than half")):
            part = rec[title]
            held(part, (direction, piece, None))
            if piece == "H1":
                assert part["of_them_the_peak_of_a_swing_whose_low_never_broke"] == count[(direction, "H1", None)][names[2]]
            else:
                held(part["the_lower_prints_only"], (direction, piece, "lower"))
            for name in names:
                for key, values in part[f"where {name}"].items():
                    assert values == tenths(spread[(direction, piece, name)][key[:-len("_in_tenths")]]), (direction, piece, name, key)
    print("\nlines of the rides table read:", dict(lines))


@there
def test_with_the_tape_cut_at_an_events_end_everything_known_up_to_the_cut_is_the_same(made):
    """The program's own making on the tape cut at ONE exchange event's end (the next event received strictly later), the lows
    made again on the cut tape by step 6, part 1's own program: every line whose start print stands before the cut is a line
    of the cut table; what is known at its start and at its origin is the same; a way out that closed up to the cut closed at
    the same place with the same columns; a way out that closed later, or never, is open on the cut tape. WHAT IT DOES NOT
    SHOW: the cut is at an event's end, so it cannot tell a tick from its event's end; the plain walk holds that."""
    c = made["c"]
    s = LR.stored(ROWS, DAY)
    s["by_tape_place"] = ST.by_tape_place(ROWS, DAY, s)
    r = SL.stored_rows(ROWS, TRADE_DAY)
    e20, d60 = SW.lines_at_the_ticks(ROWS, DAY, r)
    e = len(r["end_rows"]) * 3 // 5
    while int(r["received"][r["end_rows"][e] + 1]) <= int(r["received"][r["end_rows"][e]]):
        e += 1
    cut_row = int(r["end_rows"][e])
    cut, cut_time = int(r["position"][cut_row]), int(r["received"][cut_row])
    kept = int((s["position"] <= cut).sum())
    short_s = {name: s[name][:kept] for name in ("position", "time", "price")}
    short_s["by_tape_place"] = {}
    for line, name in ST.LINES.items():
        reads = int(np.searchsorted(s[name + "_at"], cut_time, "right"))
        short_s[name + "_at"], short_s[name] = s[name + "_at"][:reads], s[name][:reads]
        short_s["by_tape_place"][line] = {key: values[:reads] for key, values in s["by_tape_place"][line].items()}
    short_r = SL.held({name: values[:cut_row + 1] for name, values in r.items() if name != "end_rows"})
    cut_lows = SL.lows(DAY, short_s, short_r, made["opens"], made["closes"])
    lows = {name: [f[name] for f in cut_lows] for name in SW.LOWS_COLUMNS}
    step3 = {name: values[:len(cut_lows)] for name, values in made["step3"].items()}
    short = SW.make(DAY, short_s, short_r, e20[:cut_row + 1], d60[:cut_row + 1], lows, step3, made["closes"])
    assert 2000 < len(short) < len(c["trade_line"])
    held, later = collections.Counter(), collections.Counter()
    out_of = {f"{x}{tail}": x for x in SW.OUT_NAMES for tail, _, _ in SW.PER_OUT}
    out_of.update({f"{x}{tail}": x for x in SW.BAILS for tail, _, _ in SW.PER_BAIL})
    out_of.update(b2_by_the_clock_seconds_before_the_tick="b2", x2_ride_high_steps_from_the_start="x2", x3p_guard_moves="x3p",
                  x3p_guard_steps_from_the_bail_level="x3p", x3q_guard_moves="x3q", x3q_guard_steps_from_the_bail_level="x3q", j1_spoke="j1", j2_spoke="j2")
    for n, f in enumerate(short):
        assert f["trade_line"] == n and f["start_print_position_on_tape"] == c["start_print_position_on_tape"][n] <= cut
        for name in SW.NAMES:
            known = SW.KNOWN[name]
            if known in (SW.AT_THE_START, SW.AT_THE_ORIGIN_KNOWN, SW.A_KEY):
                assert same(f[name], c[name][n]), (n, name, f[name], c[name][n])
                held[known] += 1
            elif name in out_of and not f["no_start"]:
                x = out_of[name]
                closed_by = c[f"{x}_event_end_position_on_tape"][n]
                if not empty(closed_by) and closed_by <= cut:
                    assert same(f[name], c[name][n]), (n, name, f[name], c[name][n])
                    held[x] += 1
                elif name in (x, f"{x}_result"):
                    assert f[name] == SW.OPEN, (n, name)   # it closed after the cut, or never: the cut tape cannot hold it
                    later[x] += 1
            elif name.startswith("dipole_first_with") and not empty(c["dipole_first_with_position_on_tape"][n]) and c["dipole_first_with_position_on_tape"][n] <= cut:
                assert same(f[name], c[name][n]), (n, name)
            elif name == "b2_by_the_clock_received_ns" and not empty(c[name][n]) and c[name][n] <= cut_time:
                assert same(f[name], c[name][n]), (n, name)
    assert all(held[x] > 2000 for x in SW.OUT_NAMES) and held[SW.AT_THE_START] > 2000 and held[SW.AT_THE_ORIGIN_KNOWN] > 2000
    assert sum(later.values()) > 10
    print("\nheld on the cut tape:", dict(held), "closed later than the cut or never:", dict(later))
