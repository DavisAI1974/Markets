"""The check of `root.look_ahead` (the natural gas look-ahead time, counted fresh: entry N-24). Made on the REAL stored
tape of a research trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the
machine.

The two tables the program WRITES are read back and counted again BY SECOND METHODS:
  the levels of the book the program walks from the rows are held against the stored BOOK PICTURES (every order of the
  whole book, summed here by price) at every trade message that opens its exchange event;
  every move of price is found again by a plain walk along the stored rows and the stored tape trades, and how far it
  went by a plain search forward from it;
  where each reading stood before each move, since when, and when it came with it, by plain walks (no running
  maximum, no look-up table of places);
  the side of the 20-second line, of the 60-second line and of the flow over 300 seconds straight from the tape trades
  inside the span (running totals and two look-ups on the clock at the move's own moment, with no reads at all);
  every line of the readings table by a plain walk;
  the counts of the receipt from the written tables;
  and, with the tape CUT at an exchange event's end, everything known at a move and at a reading is the same.
Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import collections
import math
import os
from pathlib import Path

import numpy as np
import pytest

from root import look_ahead as LA
from root import price_swings as PS
from root import tape
from root.trade_renders import trade_day_bounds

DAY = os.environ.get("RESEARCH_DAY", "20231002")
TRADE_DAY = PS.parse_trade_day(DAY)
PS.refuse_the_test_day(TRADE_DAY)                      # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
there = pytest.mark.skipif(not TICK.exists(), reason="the stored crypto-ng-tick tables of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SPANS = {"line_20s": 20 * NS, "line_60s": 60 * NS, "flow_300s": LA.FLOW_SECONDS * NS}
SIGN = {"up": 1, "down": -1}
STORED_ROWS = ["received_time_ns", "exchange_event", "ends_exchange_event", "action", "best_bid", "best_ask", "best_bid_size", "best_ask_size",
               "bid_total_size", "ask_total_size"]


def sign(x) -> int:
    return (x > 0) - (x < 0)


def empty(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def same(a, b) -> bool:
    return (empty(a) and empty(b)) or (not empty(a) and not empty(b) and a == b)


def read_back(path) -> dict:
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    return {name: table.column(name).to_numpy(zero_copy_only=False) for name in table.column_names}      # an empty cell reads as not-a-number (or None)


def steps_of(price):
    if price is None:
        return None
    assert price % LA.STEP_UNIT == 0
    return price // LA.STEP_UNIT


def began_of(state: list) -> list:
    """A plain walk: for every place, the place its unbroken state began at."""
    out, start = [], 0
    for i, s in enumerate(state):
        if i and s != state[i - 1]:
            start = i
        out.append(start)
    return out


def next_of(state: list, want: int) -> list:
    """A plain walk back: for every place (and one past the end), the first place at or after it where the state is `want`."""
    n = len(state)
    out, nxt = [n] * (n + 1), n
    for i in range(n - 1, -1, -1):
        if state[i] == want:
            nxt = i
        out[i] = nxt
    return out


def next_change_of(state: list) -> list:
    n = len(state)
    out, nxt = [n] * n, n
    for i in range(n - 1, -1, -1):
        out[i] = nxt
        if i and state[i] != state[i - 1]:
            nxt = i
    return out


def turn_of(flow: list, quiet: list) -> list:
    """A plain walk: which way the line last moved (it rose 1, it fell -1); 0 while it is empty and at the first read after an empty one."""
    out, turn = [], 0
    for k in range(len(flow)):
        if quiet[k] or k == 0 or quiet[k - 1]:
            turn = 0
        elif flow[k] > flow[k - 1]:
            turn = 1
        elif flow[k] < flow[k - 1]:
            turn = -1
        out.append(turn)
    return out


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("look-ahead")
    w = LA.make(DAY, ROWS, TRADE_DAY)
    receipt = LA.write(DAY, w, out)
    moves = read_back(out / f"research-look-ahead-moves-{DAY}.parquet")
    came = read_back(out / f"research-look-ahead-readings-{DAY}.parquet")
    position, got = [], {name: [] for name in STORED_ROWS}
    for at, values in tape.rows_for_calculations(ROWS, TRADE_DAY, STORED_ROWS):          # the stored rows of the trade day, through the gate
        position.append(at)
        for name, value in zip(STORED_ROWS, values):
            got[name].append(value)
    ends = [i for i, last in enumerate(got["ends_exchange_event"]) if last]
    assert ends[-1] == len(position) - 1
    received = got["received_time_ns"]
    ev = dict(row=ends, position=[position[i] for i in ends], time=[received[i] for i in ends],
              first_time=[received[0]] + [received[i + 1] for i in ends[:-1]], id=[got["exchange_event"][i] for i in ends],
              bid=[steps_of(got["best_bid"][i]) for i in ends], ask=[steps_of(got["best_ask"][i]) for i in ends],
              bid_size=[got["best_bid_size"][i] for i in ends], ask_size=[got["best_ask_size"][i] for i in ends],
              bid_total=[got["bid_total_size"][i] for i in ends], ask_total=[got["ask_total_size"][i] for i in ends])
    opens_event = {}                                   # a trade row that is the first row of its exchange event: the event before its own
    for e in range(1, len(ends)):
        first = ends[e - 1] + 1
        if got["action"][first] == "T":
            opens_event[position[first]] = e - 1
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "side", "size", "price"]).to_pydict()
    prints = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], side=kept["side"], size=kept["size"],
                  steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]])
    assert prints["position"] == [position[i] for i, a in enumerate(got["action"]) if a == "T"]
    both = [b is not None and a is not None for b, a in zip(ev["bid"], ev["ask"])]
    plain = {"size_at_the_best_quote": dict(book=True, state=[sign(b - a) if ok else 0 for b, a, ok in zip(ev["bid_size"], ev["ask_size"], both)]),
             "size_of_the_whole_book": dict(book=True, state=[sign(b - a) if ok else 0 for b, a, ok in zip(ev["bid_total"], ev["ask_total"], both)])}
    depth = w["r"]["depth"]                            # held against the stored book pictures in a check of its own
    for k, levels in enumerate(LA.LEVELS):
        if levels > 1:
            plain[f"size_of_the_best_{levels}_levels"] = dict(book=True, state=[sign(int(b) - int(a)) if ok else 0
                                                                               for b, a, ok in zip(depth[0][k], depth[1][k], both)])
    for name, file in (("line_20s", "crypto-ng-tick-line-20s"), ("line_60s", "crypto-ng-tick-lean-60s"), ("flow_300s", None)):
        if file:                                       # the two stored lines, as stored
            t = pq.read_table(TICK / f"{file}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow", "nothing_traded"]).to_pydict()
            moment, at, flow, quiet = t["moment_received_ns"], t["position_on_tape"], t["flow"], t["nothing_traded"]
        else:                                          # the flow over 300 seconds is made by the program only; its side is counted again from the tape trades below
            line = w["lines"]["flow_300s"]
            moment, flow, quiet = line["moment"].tolist(), line["value"].tolist(), line["quiet"].tolist()
            at = [None if p == LA.NO else p for p in line["position"].tolist()]
        plain[f"{name}_side"] = dict(book=False, moment=moment, position=at, state=[0 if q else sign(f) for f, q in zip(flow, quiet)])
        plain[f"{name}_turn"] = dict(book=False, moment=moment, position=at, state=turn_of(flow, quiet))
    for name in LA.READINGS:
        g = plain[name]
        if g["book"]:
            g["moment"], g["position"] = ev["time"], ev["position"]
        g["began"], g["next"], g["next_change"] = began_of(g["state"]), {1: next_of(g["state"], 1), -1: next_of(g["state"], -1)}, next_change_of(g["state"])
    kinds = {}
    for kind in LA.KINDS:                              # the written moves table, kind by kind, as plain lists
        pick = np.flatnonzero(moves["kind"] == kind)
        k = {name: moves[name][pick].tolist() for name in ("position_on_tape", "event_began_received_ns", "event_ended_received_ns", "way", "steps",
                                                            "went_on_steps", "exchange_event")}
        k["rows"], k["sign"] = pick.tolist(), [SIGN[x] for x in k["way"]]
        k["event"] = [bisect.bisect_left(ev["position"], p) for p in k["position_on_tape"]]      # the place of the move's exchange event among the events
        kinds[kind] = k
    opens, closes = trade_day_bounds(TRADE_DAY)
    return dict(w=w, receipt=receipt, moves=moves, came=came, ev=ev, prints=prints, plain=plain, kinds=kinds, opens_event=opens_event, out=out,
                opens=opens, closes=closes)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        LA.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    with pytest.raises(SystemExit, match="2023-10-18"):
        LA.make("20231018", tmp_path / "no-such-daily-files", PS.parse_trade_day("20231018"))
    assert not (tmp_path / "out").exists()


@there
def test_the_walked_levels_are_the_stored_book_pictures_own_at_every_trade_that_opens_an_exchange_event(made):
    """The second method for the book: the stored pictures hold every ORDER of the whole book at every trade message. Summed
    here by price, the best 1, 2, 3, 5 and 10 levels and the whole of each side must be what the program's walk held at
    the end of the exchange event before (a trade message changes no line, so the picture at a trade that opens its event
    is the book as the event before left it). A picture cut by the end of a stored part is left to its other half."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    ev, depth, opens_event = made["ev"], made["w"]["r"]["depth"], made["opens_event"]
    compared = set()
    for path in sorted(ROWS.glob(f"book-pictures-{DAY}-part*.parquet")):
        t = pq.read_table(path, columns=["picture_position", "why", "side", "price", "size"])
        at = t.column("picture_position").to_numpy()
        pick = pc.equal(t.column("why"), "trade").to_numpy(zero_copy_only=False) & (at != at[0]) & (at != at[-1])
        at, price, size = at[pick], t.column("price").to_numpy()[pick], t.column("size").to_numpy()[pick]
        asks = (~pc.equal(t.column("side"), "B").to_numpy(zero_copy_only=False)[pick]).astype(np.int64)
        del t
        key = np.where(asks == 1, price, -price)                                # best first on each side
        order = np.lexsort((key, asks, at))
        at, asks, key, size = at[order], asks[order], key[order], size[order]
        new_level = np.r_[True, (at[1:] != at[:-1]) | (asks[1:] != asks[:-1]) | (key[1:] != key[:-1])]
        starts = np.flatnonzero(new_level)
        level_size, level_at, level_side = np.add.reduceat(size, starts), at[starts], asks[starts]
        new_side = np.r_[True, (level_at[1:] != level_at[:-1]) | (level_side[1:] != level_side[:-1])]
        side_starts = np.flatnonzero(new_side)
        side_lengths = np.diff(np.r_[side_starts, len(level_size)])
        running = np.cumsum(level_size)
        before = np.r_[0, running][side_starts]
        best = {levels: running[side_starts + np.minimum(side_lengths, levels) - 1] - before for levels in LA.LEVELS}
        whole = running[side_starts + side_lengths - 1] - before
        held = {}
        for j, (p, s) in enumerate(zip(level_at[side_starts].tolist(), level_side[side_starts].tolist())):
            held[(p, s)] = ([int(best[levels][j]) for levels in LA.LEVELS], int(whole[j]))
        for p in sorted(set(level_at[side_starts].tolist())):
            if p not in opens_event:
                continue
            e = opens_event[p]
            for s, total in ((0, ev["bid_total"][e]), (1, ev["ask_total"][e])):
                levels, all_of_it = held.get((p, s), ([0] * len(LA.LEVELS), 0))
                assert levels == [int(depth[s][k][e]) for k in range(len(LA.LEVELS))], (p, s)
                assert all_of_it == total, (p, s)
            compared.add(p)
    assert compared and len(compared) > len(opens_event) - 2 * len(list(ROWS.glob(f"book-pictures-{DAY}-part*.parquet"))) - 1
    print("\npictures held against the walk:", len(compared), "of", len(opens_event), "trades that open an exchange event")


@there
def test_every_move_of_price_is_a_line_by_a_plain_walk_and_how_far_it_went_by_a_plain_search_forward(made):
    ev, prints, moves, kinds = made["ev"], made["prints"], made["moves"], made["kinds"]
    for kind in LA.KINDS:
        if kind == "print":
            series, place, clock = prints["steps"], prints["position"], prints["time"]
        else:
            series, place, clock = ev[kind], ev["position"], ev["time"]
        k, n = kinds[kind], 0
        values = np.array([np.nan if v is None else v for v in series], float)
        for i in range(1, len(series)):
            a, b = series[i - 1], series[i]
            if a is None or b is None or a == b:
                continue
            row, way = k["rows"][n], 1 if b > a else -1
            assert k["position_on_tape"][n] == place[i] and k["way"][n] == ("up" if way > 0 else "down") and k["steps"][n] == abs(b - a), (kind, i)
            if kind == "print":                             # a print's moment is its own; its event ends where the event it lies in ends
                e = bisect.bisect_left(ev["position"], place[i])
                assert moves["received_ns"][row] == clock[i] == k["event_began_received_ns"][n] and k["event_ended_received_ns"][n] == ev["time"][e]
            else:
                e = i
                assert moves["received_ns"][row] == clock[i] == k["event_ended_received_ns"][n] and k["event_began_received_ns"][n] == ev["first_time"][i]
            assert k["exchange_event"][n] == ev["id"][e] and k["event"][n] == e
            j, width, undone = i + 1, 64, None             # a plain search forward: the first place it stands back at or beyond where it stood before
            while j < len(series) and undone is None:
                hit = np.flatnonzero(way * values[j:j + width] <= way * a)
                if len(hit):
                    undone = j + int(hit[0])
                j, width = j + width, width * 8
            stop = len(series) if undone is None else undone
            assert k["went_on_steps"][n] == int(np.nanmax(way * values[i:stop]) - way * a), (kind, i)
            assert bool(moves["undone"][row]) == (undone is not None)
            assert same(moves["undone_after_ns"][row], None if undone is None else clock[undone] - clock[i])
            n += 1
        assert n == len(k["rows"]) == made["receipt"]["moves"][kind]["lines"], kind
    order = [(int(p), LA.KINDS.index(kd)) for p, kd in zip(moves["position_on_tape"], moves["kind"])]
    assert order == sorted(order) and len(order) == sum(len(kinds[kind]["rows"]) for kind in LA.KINDS)


@there
def test_where_each_reading_stood_before_each_move_since_when_and_when_it_came_with_it_by_plain_walks(made):
    ev, prints, moves, kinds, plain = made["ev"], made["prints"], made["moves"], made["kinds"], made["plain"]
    seen = 0
    for name in LA.READINGS:
        g = plain[name]
        state, moment, began = g["state"], g["moment"], g["began"]
        col = {part: moves[f"{name}_{part}"] for part in ("stood", "since_ns", "since_events", "since_prints", "came_with", "came_with_after_ns",
                                                           "came_with_after_events", "came_with_after_prints")}
        for kind in LA.KINDS:
            k = kinds[kind]
            for n, row in enumerate(k["rows"]):
                e, way, begins, ended = k["event"][n], k["sign"][n], k["event_began_received_ns"][n], k["event_ended_received_ns"][n]
                if g["book"]:
                    before, at_end = e - 1, e
                else:
                    before, at_end = bisect.bisect_left(moment, begins) - 1, bisect.bisect_right(moment, ended) - 1
                stood = state[before] * way if before >= 0 else 0
                assert col["stood"][row] == stood, (name, kind, n)
                if before < 0:
                    assert all(empty(col[part][row]) for part in ("since_ns", "since_events", "since_prints"))
                else:
                    since = moment[began[before]]
                    assert col["since_ns"][row] == begins - since
                    assert col["since_events"][row] == (e - began[before] if g["book"] else bisect.bisect_left(ev["time"], begins) - bisect.bisect_left(ev["time"], since))
                    assert col["since_prints"][row] == bisect.bisect_left(prints["time"], begins) - bisect.bisect_left(prints["time"], since)
                if stood == 1:
                    word, after = "", None
                else:
                    j = g["next"][way][before + 1]
                    word = LA.NEVER if j >= len(state) else LA.TOGETHER if j <= at_end else LA.AFTER
                    after = j if word == LA.AFTER else None
                assert col["came_with"][row] == word, (name, kind, n)
                if after is None:
                    assert all(empty(col[part][row]) for part in ("came_with_after_ns", "came_with_after_events", "came_with_after_prints"))
                else:
                    assert col["came_with_after_ns"][row] == moment[after] - ended
                    assert col["came_with_after_events"][row] == (after - e if g["book"] else bisect.bisect_right(ev["time"], moment[after]) - bisect.bisect_right(ev["time"], ended))
                    assert col["came_with_after_prints"][row] == bisect.bisect_right(prints["time"], moment[after]) - bisect.bisect_right(prints["time"], ended)
                seen += 1
    assert seen == len(LA.READINGS) * len(moves["kind"])


def tape_sides(prints: dict):
    """The sided tape trades and their running totals, for the second method of a line's side: bought and sold inside a span, straight from the trades."""
    sided = [(t, s == "buy", z) for t, s, z in zip(prints["time"], prints["side"], prints["size"]) if s in ("buy", "sell")]
    at = np.array([t for t, _, _ in sided], np.int64)
    bought = np.r_[0, np.cumsum([z if b else 0 for _, b, z in sided])]
    sold = np.r_[0, np.cumsum([0 if b else z for _, b, z in sided])]
    return at, bought, sold


def side_before(tape_side, span: int, when: np.ndarray) -> np.ndarray:
    """Just before the moment: the trades received from `span` before it up to, not at, it."""
    at, bought, sold = tape_side
    lo, hi = np.searchsorted(at, when - span, "left"), np.searchsorted(at, when, "left")
    return np.sign((bought[hi] - bought[lo]) - (sold[hi] - sold[lo]))


def side_at(tape_side, span: int, when: np.ndarray) -> np.ndarray:
    """At the moment: the trades received after `span` before it, up to and at it."""
    at, bought, sold = tape_side
    lo, hi = np.searchsorted(at, when - span, "right"), np.searchsorted(at, when, "right")
    return np.sign((bought[hi] - bought[lo]) - (sold[hi] - sold[lo]))


def beside(lean, slid_lean) -> str:
    """Above every slid count, below every one, or inside them: said by its side, by this file's own comparison."""
    if all(lean > x for x in slid_lean):
        return "above every slid count"
    return "below every slid count" if all(lean < x for x in slid_lean) else "inside the slid counts"


def three(stood) -> dict:
    stood = np.asarray(stood)
    return {LA.STOOD[1]: int((stood == 1).sum()), LA.STOOD[-1]: int((stood == -1).sum()), LA.STOOD[0]: int((stood == 0).sum())}


@there
def test_the_side_of_each_line_before_a_move_and_at_every_distance_read_straight_from_the_tape_trades(made):
    """No reads at all: the size bought and sold inside the span at the moment itself. It holds the stored 20-second and
    60-second lines and the flow over 300 seconds made here, the column of every move, and the receipt's counts at every
    distance before and after a move and for the first and the last slide. Size at the best quote and the whole book are
    held the same way from the stored rows."""
    ev, kinds, moves, counts = made["ev"], made["kinds"], made["moves"], made["receipt"]["counts"]["moves"]
    tape_side, opens, span_day = tape_sides(made["prints"]), made["opens"], made["closes"] - made["opens"]
    ev_time = np.array(ev["time"], np.int64)
    book = {name: np.array(made["plain"][name]["state"], np.int64) for name in ("size_at_the_best_quote", "size_of_the_whole_book")}

    def before(name, when):
        if name in book:
            at = np.searchsorted(ev_time, when, "left") - 1
            return np.where(at >= 0, book[name][np.maximum(at, 0)], 0)
        return side_before(tape_side, SPANS[name[:-5]], when)

    def after(name, when):                             # nothing is read from the trade day's halt on
        if name in book:
            at = np.searchsorted(ev_time, when, "right") - 1
            return np.where((at >= 0) & (when < made["closes"]), book[name][np.maximum(at, 0)], 0)
        return np.where(when < made["closes"], side_at(tape_side, SPANS[name[:-5]], when), 0)

    names = [f"{line}_side" for line in SPANS] + list(book)
    for kind in LA.KINDS:
        k = kinds[kind]
        begins, ended, way = np.array(k["event_began_received_ns"], np.int64), np.array(k["event_ended_received_ns"], np.int64), np.array(k["sign"])
        for line in SPANS:
            assert np.array_equal(moves[f"{line}_side_stood"][k["rows"]], side_before(tape_side, SPANS[line], begins) * way), (kind, line)
        for sd, word in LA.WAYS.items():
            pick = way == sd
            for name in names:
                profile = counts[f"{kind} {word}"]["readings"][name]["at_each_distance_read"]
                assert [p["seconds"] for p in profile] == list(LA.READ_AT_SECONDS)
                for p in profile:
                    d = int(round(p["seconds"] * NS))
                    assert p["before_the_move"] == three(before(name, begins[pick] - d) * sd), (kind, word, name, p["seconds"])
                    assert p["after_the_move"] == three(after(name, ended[pick] + d) * sd), (kind, word, name, p["seconds"])
                    for slide in (1, LA.SLIDES):
                        turn = (span_day * slide) // (LA.SLIDES + 1)
                        slid = three(before(name, opens + (begins[pick] - opens + turn) % span_day - d) * sd)
                        assert p["slid_with_the_move_each"][slide - 1] == slid[LA.STOOD[1]] and p["slid_against_the_move_each"][slide - 1] == slid[LA.STOOD[-1]]
                        slid = three(after(name, opens + (ended[pick] - opens + turn) % span_day + d) * sd)
                        assert p["slid_after_with_the_move_each"][slide - 1] == slid[LA.STOOD[1]], (kind, word, name, p["seconds"], slide)
                        assert p["slid_after_against_the_move_each"][slide - 1] == slid[LA.STOOD[-1]], (kind, word, name, p["seconds"], slide)
                    for part, each, real in (("", "", "before"), ("after_", "after_", "after")):
                        lean = [a - b for a, b in zip(p[f"slid_{each}with_the_move_each"], p[f"slid_{each}against_the_move_each"])]
                        mine = p[f"{real}_the_move"][LA.STOOD[1]] - p[f"{real}_the_move"][LA.STOOD[-1]]
                        assert len(lean) == LA.SLIDES and p[f"slid_{part}with_less_against_lowest"] == min(lean) and p[f"slid_{part}with_less_against_highest"] == max(lean)
                        assert p[f"with_less_against_{real}_the_move"] == mine
                        assert p[f"{real}_the_move_beside_its_slid_counts"] == beside(mine, lean)


@there
def test_every_line_of_the_readings_table_by_a_plain_walk(made):
    ev, prints, came, kinds, plain = made["ev"], made["prints"], made["came"], made["kinds"], made["plain"]
    total = 0
    for name in LA.READINGS:
        g = plain[name]
        state, moment, where, change = g["state"], g["moment"], g["position"], g["next_change"]
        rows = np.flatnonzero(came["reading"] == name).tolist()
        n = 0
        for i, s in enumerate(state):
            if s == 0 or (i and s == state[i - 1]):
                continue
            row, t = rows[n], moment[i]
            n += 1
            assert came["moment_received_ns"][row] == t and came["came_to"][row] == ("up" if s > 0 else "down"), (name, i)
            assert came["came_from"][row] == ("no reading" if i == 0 or state[i - 1] == 0 else "up" if state[i - 1] > 0 else "down")
            assert same(came["position_on_tape"][row], where[i])
            ended = change[i]
            if ended >= len(state):
                assert all(empty(came[part][row]) for part in ("stood_ns", "stood_events", "stood_prints"))
            else:
                assert came["stood_ns"][row] == moment[ended] - t
                assert came["stood_events"][row] == (ended - i if g["book"] else bisect.bisect_left(ev["time"], moment[ended]) - bisect.bisect_left(ev["time"], t))
                assert came["stood_prints"][row] == bisect.bisect_left(prints["time"], moment[ended]) - bisect.bisect_left(prints["time"], t)
            for kind in LA.KINDS:
                k = kinds[kind]
                count = len(k["rows"])
                if g["book"]:                               # by the events' own order
                    first = bisect.bisect_left(k["event"], i)
                    together = first if first < count and k["event"][first] == i else None
                    nxt = bisect.bisect_right(k["event"], i)
                else:                                       # by the clock
                    last = bisect.bisect_right(k["event_began_received_ns"], t) - 1
                    together = last if last >= 0 and k["event_ended_received_ns"][last] >= t else None
                    nxt = last + 1
                assert came[f"{kind}_moved_together"][row] == ("" if together is None else "with the reading" if k["sign"][together] == s else "against the reading")
                if nxt >= count:
                    assert came[f"{kind}_next"][row] == LA.NONE_BY_THE_END
                    assert all(empty(came[f"{kind}_next_{part}"][row]) for part in ("after_ns", "after_events", "after_prints", "steps", "went_on_steps", "reading_still_stood"))
                else:
                    begins = k["event_began_received_ns"][nxt]
                    assert came[f"{kind}_next"][row] == ("with the reading" if k["sign"][nxt] == s else "against the reading"), (name, kind, i)
                    assert came[f"{kind}_next_after_ns"][row] == begins - t
                    assert came[f"{kind}_next_after_events"][row] == (k["event"][nxt] - i - 1 if g["book"] else bisect.bisect_left(ev["time"], begins) - bisect.bisect_left(ev["time"], t))
                    assert came[f"{kind}_next_after_prints"][row] == bisect.bisect_left(prints["time"], begins) - bisect.bisect_left(prints["time"], t)
                    assert came[f"{kind}_next_steps"][row] == k["steps"][nxt] and came[f"{kind}_next_went_on_steps"][row] == k["went_on_steps"][nxt]
                    still = ended >= len(state) or (k["event"][nxt] <= ended if g["book"] else begins <= moment[ended])
                    assert bool(came[f"{kind}_next_reading_still_stood"][row]) == still, (name, kind, i)
                for label, want in (("with", s), ("against", -s)):
                    j = nxt
                    while j < count and k["sign"][j] != want:
                        j += 1
                    assert same(came[f"{kind}_next_{label}_after_ns"][row], None if j >= count else k["event_began_received_ns"][j] - t)
        assert n == len(rows) == made["receipt"]["times_each_reading_came_over"][name], name
        total += n
    assert total == len(came["reading"])
    order = [(int(t), LA.READINGS.index(r)) for t, r in zip(came["moment_received_ns"], came["reading"])]
    assert order == sorted(order)


def tenths(values) -> list:
    """The tenths by their own meaning, in whole numbers: for each, the smallest value such that the count of values at or
    below it, times 100, is at least that many hundredths of them all (the lowest at 0)."""
    values = sorted(float(v) for v in values if not empty(v))
    n = len(values)
    if not n:
        return [None] * len(LA.TENTHS)
    out = []
    for p in LA.TENTHS:
        lo, hi = 0, n - 1                                  # the first place whose value has enough of the values at or below it
        while lo < hi:
            mid = (lo + hi) // 2
            if bisect.bisect_right(values, values[mid]) * 100 >= p * n:
                hi = mid
            else:
                lo = mid + 1
        out.append(values[lo])
    return out


@there
def test_the_counts_of_the_receipt_are_the_written_tables_own(made):
    moves, came, counts = made["moves"], made["came"], made["receipt"]["counts"]
    for kind in LA.KINDS:
        for way in LA.WAYS.values():
            pick = (moves["kind"] == kind) & (moves["way"] == way)
            cell = counts["moves"][f"{kind} {way}"]
            assert cell["moves"] == int(pick.sum()) and cell["undone_by_the_end"] == int(moves["undone"][pick].sum())
            assert cell["steps_of_the_move_in_tenths"] == tenths(moves["steps"][pick]) and cell["went_on_steps_in_tenths"] == tenths(moves["went_on_steps"][pick])
            for name in LA.READINGS:
                rec, stood, word = cell["readings"][name], moves[f"{name}_stood"][pick], moves[f"{name}_came_with"][pick]
                assert rec["just_before_the_move"] == three(stood) and sum(rec["just_before_the_move"].values()) == cell["moves"]
                for value in (1, -1):
                    of = stood == value
                    since = rec["stood_since"][LA.STOOD[value]]
                    assert since["seconds_in_tenths"] == tenths(moves[f"{name}_since_ns"][pick][of] / NS)
                    assert since["exchange_events_in_tenths"] == tenths(moves[f"{name}_since_events"][pick][of])
                    assert since["prints_in_tenths"] == tenths(moves[f"{name}_since_prints"][pick][of])
                assert [rec["came_with"][x] for x in (LA.TOGETHER, LA.AFTER, LA.NEVER)] == [int((word == x).sum()) for x in (LA.TOGETHER, LA.AFTER, LA.NEVER)]
                assert int((word == "").sum()) == rec["just_before_the_move"][LA.STOOD[1]]
                assert rec["came_with"]["after_seconds_in_tenths"] == tenths(moves[f"{name}_came_with_after_ns"][pick][word == LA.AFTER] / NS)
    for name in LA.READINGS:
        for way in LA.WAYS.values():
            pick = (came["reading"] == name) & (came["came_to"] == way)
            cell = counts["readings"][f"{name} came {way}"]
            assert cell["times_it_came_over"] == int(pick.sum())
            assert cell["stood_to_the_end"] == sum(empty(v) for v in came["stood_ns"][pick]) and cell["stood_seconds_in_tenths"] == tenths(came["stood_ns"][pick] / NS)
            for kind in LA.KINDS:
                rec, nxt, together = cell[kind], came[f"{kind}_next"][pick], came[f"{kind}_moved_together"][pick]
                assert rec["moved_together_with_the_reading"] == int((together == "with the reading").sum())
                assert rec["moved_together_against_the_reading"] == int((together == "against the reading").sum())
                assert rec["next_move_with_the_reading"] == int((nxt == "with the reading").sum())
                assert rec["next_move_against_the_reading"] == int((nxt == "against the reading").sum())
                assert rec["none_by_the_end"] == int((nxt == LA.NONE_BY_THE_END).sum())
                assert rec["with_less_against"] == rec["next_move_with_the_reading"] - rec["next_move_against_the_reading"]
                for word in ("with", "against"):
                    of = nxt == f"{word} the reading"
                    part = rec[f"the_next_moves_{word}_the_reading"]
                    assert part["of_them_the_reading_still_stood"] == sum(bool(v) for v in came[f"{kind}_next_reading_still_stood"][pick][of])
                    assert part["after_seconds_in_tenths"] == tenths(came[f"{kind}_next_after_ns"][pick][of] / NS)
                    assert part["after_exchange_events_in_tenths"] == tenths(came[f"{kind}_next_after_events"][pick][of])
                    assert part["after_prints_in_tenths"] == tenths(came[f"{kind}_next_after_prints"][pick][of])
                    assert part["went_on_steps_in_tenths"] == tenths(came[f"{kind}_next_went_on_steps"][pick][of])


@there
def test_the_slid_count_of_what_price_did_next_by_a_plain_walk_for_the_first_and_the_last_slide(made):
    came, kinds, counts, opens, span_day = made["came"], made["kinds"], made["receipt"]["counts"]["readings"], made["opens"], made["closes"] - made["opens"]
    for name in LA.READINGS:
        for sd, way in LA.WAYS.items():
            pick = (came["reading"] == name) & (came["came_to"] == way)
            moments = came["moment_received_ns"][pick].tolist()
            for kind in LA.KINDS:
                k, rec = kinds[kind], counts[f"{name} came {way}"][kind]
                for slide in (1, LA.SLIDES):
                    with_it = against = 0
                    for t in moments:
                        turned = opens + (t - opens + (span_day * slide) // (LA.SLIDES + 1)) % span_day
                        j = bisect.bisect_right(k["event_began_received_ns"], turned)
                        if j < len(k["rows"]):
                            with_it += k["sign"][j] == sd
                            against += k["sign"][j] == -sd
                    assert rec["slid_next_move_with_the_reading_each"][slide - 1] == with_it and rec["slid_next_move_against_the_reading_each"][slide - 1] == against
                lean = [a - b for a, b in zip(rec["slid_next_move_with_the_reading_each"], rec["slid_next_move_against_the_reading_each"])]
                assert len(lean) == LA.SLIDES and rec["slid_with_less_against_lowest"] == min(lean) and rec["slid_with_less_against_highest"] == max(lean)
                assert rec["beside_its_slid_counts"] == beside(rec["with_less_against"], lean)


@there
def test_every_distance_every_slide_and_every_reading_counted_again_from_the_two_written_tables_alone(made):
    """No array of the program: a reading's state at any moment is laid from the WRITTEN readings table (when it came over, to
    which side, how long it stood) and the moves from the WRITTEN moves table. Every count of the receipt at every distance,
    before and after a move, the real one and each of the 20 slid ones, for all 12 readings; and every slid count of what
    price did next. (A reviewer's changed copies showed the first-and-last-slide checks let the middle slides and the turns
    and best-K-level readings at a distance go by: run 1051.)"""
    moves, came, counts, opens, closes = made["moves"], made["came"], made["receipt"]["counts"], made["opens"], made["closes"]
    span_day, slides = closes - opens, range(1, LA.SLIDES + 1)
    turned = lambda when, k: opens + (when - opens + (span_day * k) // (LA.SLIDES + 1)) % span_day
    of_kind = {}
    for kind in LA.KINDS:
        pick = moves["kind"] == kind
        of_kind[kind] = (moves["event_began_received_ns"][pick].astype(np.int64), moves["event_ended_received_ns"][pick].astype(np.int64),
                         np.where(moves["way"][pick] == "up", 1, -1))
    counted = 0
    for name in LA.READINGS:
        mine = came["reading"] == name
        at, side = came["moment_received_ns"][mine].astype(np.int64), np.where(came["came_to"][mine] == "up", 1, -1)
        until = np.array([2 ** 62 if empty(v) else int(a) + int(v) for a, v in zip(at.tolist(), came["stood_ns"][mine].tolist())], np.int64)

        def before(when):                                  # as it stood strictly before the moment
            i = np.searchsorted(at, when, "left") - 1
            j = np.maximum(i, 0)
            return np.where((i >= 0) & (until[j] >= when), side[j], 0)

        def after(when):                                   # as it stood at the moment; nothing from the trade day's halt on
            i = np.searchsorted(at, when, "right") - 1
            j = np.maximum(i, 0)
            return np.where((i >= 0) & (until[j] > when) & (when < closes), side[j], 0)

        for kind in LA.KINDS:
            begins, ended, way = of_kind[kind]
            for sd, word in LA.WAYS.items():
                b, e = begins[way == sd], ended[way == sd]
                for p in counts["moves"][f"{kind} {word}"]["readings"][name]["at_each_distance_read"]:
                    d = int(round(p["seconds"] * NS))
                    assert p["before_the_move"] == three(before(b - d) * sd) and p["after_the_move"] == three(after(e + d) * sd), (kind, word, name, p["seconds"])
                    for k in slides:
                        x, y = before(turned(b, k) - d) * sd, after(turned(e, k) + d) * sd
                        assert p["slid_with_the_move_each"][k - 1] == int((x == 1).sum()) and p["slid_against_the_move_each"][k - 1] == int((x == -1).sum()), (kind, word, name, p["seconds"], k)
                        assert p["slid_after_with_the_move_each"][k - 1] == int((y == 1).sum()) and p["slid_after_against_the_move_each"][k - 1] == int((y == -1).sum()), (kind, word, name, p["seconds"], k)
                    counted += 2 + 2 * LA.SLIDES
            for sd, word in LA.WAYS.items():
                moments, rec = at[side == sd], counts["readings"][f"{name} came {word}"][kind]
                for k in slides:
                    j = np.searchsorted(begins, turned(moments, k), "right")
                    j = j[j < len(begins)]
                    assert rec["slid_next_move_with_the_reading_each"][k - 1] == int((way[j] == sd).sum()), (name, word, kind, k)
                    assert rec["slid_next_move_against_the_reading_each"][k - 1] == int((way[j] == -sd).sum()), (name, word, kind, k)
                    counted += 1
    print("\ncounts made again from the written tables alone:", counted)


@there
def test_the_best_k_levels_at_every_exchange_events_end_by_an_own_walk_seated_from_a_stored_picture(made):
    """The program's walk keeps sorted prices and is seated at the files' first row. Here the book is a plain dict a side,
    SEATED FROM A STORED PICTURE inside the trade day (every order of the whole book at a trade that opens an exchange
    event: the book as the event before left it) and walked on from the rows the gate passes; at EVERY exchange event's end
    after it the best 1, 2, 3, 5 and 10 levels of each side are found afresh and must be what the program held. (The
    pictures check holds the levels only at the trades that open an event; a reviewer's changed copy that spoiled them
    elsewhere went by: run 1051.) What it shares with the program: the rows' own 'size after' of the touched line."""
    import heapq
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    ev, depth, opens_event = made["ev"], made["w"]["r"]["depth"], made["opens_event"]
    t = pq.read_table(sorted(ROWS.glob(f"book-pictures-{DAY}-part*.parquet"))[0], columns=["picture_position", "why", "side", "price", "size"])
    at = t.column("picture_position").to_numpy()
    whole = pc.equal(t.column("why"), "trade").to_numpy(zero_copy_only=False) & (at != at[0]) & (at != at[-1])
    start = next(p for p in sorted(set(at[whole].tolist())) if p in opens_event)
    pick = at == start
    book = {"B": collections.defaultdict(int), "A": collections.defaultdict(int)}
    for side, price, size in zip(t.column("side").to_numpy(zero_copy_only=False)[pick].tolist(), t.column("price").to_numpy()[pick].tolist(),
                                 t.column("size").to_numpy()[pick].tolist()):
        book["B" if side == "B" else "A"][price] += size
    del t
    book = {side: dict(lines) for side, lines in book.items()}

    def best(e):
        bids, asks = heapq.nlargest(LA.LEVELS[-1], book["B"]), heapq.nsmallest(LA.LEVELS[-1], book["A"])
        for s, side, prices in ((0, "B", bids), (1, "A", asks)):
            sizes = [book[side][x] for x in prices]
            assert [sum(sizes[:levels]) for levels in LA.LEVELS] == [int(depth[s][k][e]) for k in range(len(LA.LEVELS))], (e, side)

    e = opens_event[start]                                 # the picture is the book as this event left it
    best(e)
    held, last = 1, None
    columns = ["exchange_event", "action", "side", "touched_price", "touched_line_size_after", "left_price", "left_line_size_after"]
    for position, (event, action, side, touched, now, left, left_now) in tape.rows_for_calculations(ROWS, TRADE_DAY, columns):
        if position < start:
            continue
        if last is not None and event != last:             # the event before has ended: the levels at its end
            e += 1
            best(e)
            held += 1
        last = event
        if action == "R":
            book["B"].clear(), book["A"].clear()
        elif side in book and touched is not None:         # a fill of the opening names no side and changes no line
            for price, size in ((touched, now), (left, left_now)):
                if price is None:
                    continue
                if size:
                    book[side][price] = size
                else:
                    book[side].pop(price, None)
    e += 1
    best(e)
    assert e == len(ev["row"]) - 1 and held + 1 > len(ev["row"]) * 9 // 10
    print("\nexchange events' ends at which the best K levels were found afresh:", held + 1, "of", len(ev["row"]))


@there
def test_every_column_says_when_it_is_known_and_the_files_hold_exactly_those_columns(made):
    import hashlib
    receipt, out = made["receipt"], made["out"]
    for file, table, columns, key in ((f"research-look-ahead-moves-{DAY}.parquet", made["moves"], LA.MOVES_COLUMNS, "columns_of_the_moves_table"),
                                      (f"research-look-ahead-readings-{DAY}.parquet", made["came"], LA.READINGS_COLUMNS, "columns_of_the_readings_table")):
        assert list(table) == [name for name, _, _, _ in columns] == [c["name"] for c in receipt[key]]
        assert all(what and known and holds in (LA.TEXT, LA.WHOLE, LA.YES_NO) for _, what, known, holds in columns)
        assert receipt["files"][file] == dict(lines=len(table["trade_day"]), columns=len(columns), sha256=hashlib.sha256((out / file).read_bytes()).hexdigest())
        assert set(table["trade_day"].tolist()) == {DAY}
    known = {name: when for name, _, when, _ in LA.MOVES_COLUMNS}
    for name in LA.READINGS:                               # nothing later than the move is said to be known at it
        assert known[f"{name}_stood"] == known[f"{name}_since_ns"] == known[f"{name}_since_events"] == known[f"{name}_since_prints"] == LA.BEFORE_THE_MOVE
        assert known[f"{name}_came_with_after_ns"] == LA.AFTERWARDS
    assert known["went_on_steps"] == known["undone"] == known["undone_after_ns"] == LA.AFTERWARDS
    assert known["event_ended_received_ns"] == LA.AT_THE_MOVES_EVENT_END != LA.AT_THE_MOVE and "print" in LA.BEFORE_THE_MOVE
    moves, came = made["moves"], made["came"]
    of_print = moves["kind"] == "print"                    # a print's event ends at or after the print's own tick, and mostly after it
    assert bool(np.all(moves["event_ended_received_ns"] >= moves["received_ns"])) and bool(np.all(moves["event_began_received_ns"][of_print] == moves["received_ns"][of_print]))
    assert int((moves["event_ended_received_ns"][of_print] > moves["received_ns"][of_print]).sum()) > of_print.sum() // 2
    assert bool(np.all(moves["event_ended_received_ns"][~of_print] == moves["received_ns"][~of_print]))
    said = {name: what for name, what, _, _ in LA.READINGS_COLUMNS}
    by_a_trade = np.array([name.startswith(("line_", "flow_")) and not empty(at) for name, at in zip(came["reading"], came["position_on_tape"])], bool)
    for kind in LA.KINDS:                                  # a line's read made by a trade counts its own print: never 0 there
        some = np.array([not empty(v) for v in came[f"{kind}_next_after_prints"]], bool)
        assert "never 0" in said[f"{kind}_next_after_prints"] and "NOT LAID SIDE BY SIDE" in said[f"{kind}_next_after_events"]
        assert "UP TO" in said[f"{kind}_next_reading_still_stood"] and "FIRST" in said[f"{kind}_moved_together"]
        assert int((by_a_trade & some).sum()) > 1000 and min(came[f"{kind}_next_after_prints"][by_a_trade & some].tolist()) >= 1
    assert receipt["place"] == LA.PLACE == "afterwards/look-ahead/" and receipt["trade_day"] == DAY and receipt["provisional_and_gross"] is True
    assert receipt["rows_of_the_trade_day"] == made["ev"]["row"][-1] + 1 and receipt["exchange_events"] == len(made["ev"]["row"])
    assert receipt["prints"] == len(made["prints"]["position"])


@there
def test_with_the_tape_cut_at_an_exchange_events_end_what_is_known_at_a_move_and_at_a_reading_is_the_same(made):
    """The program is run again on the tape cut at the end of an exchange event near three fifths of the trade day (the
    next event received strictly later). Every move up to the cut is a line of the cut table with the same columns
    known at the move; every reading that came over up to the cut is a line with the same columns known at it; and a
    line's 20-second, 60-second and 300-second reads on the cut tape are the whole tape's own up to the cut."""
    ev, moves, came, w = made["ev"], made["moves"], made["came"], made["w"]
    e = len(ev["row"]) * 3 // 5
    while ev["first_time"][e + 1] <= ev["time"][e]:
        e += 1
    cut, cut_time = ev["position"][e], ev["time"][e]
    c = LA.make(DAY, ROWS, TRADE_DAY, upto=cut)
    for line in SPANS:
        whole, part = w["lines"][line], c["lines"][line]
        n = part["reads"]
        assert n and int(part["moment"][-1]) <= cut_time and (n == whole["reads"] or int(whole["moment"][n]) > cut_time)
        for key in ("moment", "position", "side", "turn"):
            assert np.array_equal(part[key], whole[key][:n]), (line, key)
    cut_moves = LA.joined(c["made"], "position_on_tape", LA.MOVES_COLUMNS)
    n = len(cut_moves["position_on_tape"])
    assert n and int(moves["position_on_tape"][n - 1]) <= cut < int(moves["position_on_tape"][n])
    for name, _, known, _ in LA.MOVES_COLUMNS:
        if known in (LA.AT_THE_MOVE, LA.BEFORE_THE_MOVE, LA.AT_THE_MOVES_EVENT_END):       # the cut is an event's end: the move's event has ended by it
            assert all(same(a, b) for a, b in zip(cut_moves[name].tolist(), moves[name][:n].tolist())), name
        elif name.endswith("_came_with"):                  # 'together' and 'it stood with the move already' are known at the end of the move's event
            for a, b in zip(cut_moves[name].tolist(), moves[name][:n].tolist()):
                assert (a == LA.TOGETHER) == (b == LA.TOGETHER) and (a == "") == (b == "")
    cut_came = LA.joined(c["came"], "moment_received_ns", LA.READINGS_COLUMNS)
    n = len(cut_came["moment_received_ns"])
    assert n and int(came["moment_received_ns"][n - 1]) <= cut_time < int(came["moment_received_ns"][n])
    for name, _, known, _ in LA.READINGS_COLUMNS:
        if known == LA.AT_THE_READING or name.endswith("_moved_together"):
            assert all(same(a, b) for a, b in zip(cut_came[name].tolist(), came[name][:n].tolist())), name
