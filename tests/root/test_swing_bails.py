"""The check of `root.swing_bails` (the bigger swings, step 5: the way out when wrong). Made on the REAL stored tape of a
research trade day (no made-up numbers); skipped, with its reason, where the daily files are not on the machine.

The table the program WRITES is read back and counted again BY A SECOND METHOD: plain walks print by print from each
entry (no stack, no array search), the two lines laid among the prints by a merged walk of this file's own over the
stored reads, and what could never come after a print said by one plain walk backward along the tape. The table is held
line for line against step 3's PLACED table of the daily files. Trade day 2023-10-18 is refused before anything is read.
"""
import bisect
import json
import math
import os
from pathlib import Path

import pytest

from root import price_swings as PS
from root import swing_bails as SB
from root import tape

DAY = os.environ.get("RESEARCH_DAY", "20231002")
PS.refuse_the_test_day(PS.parse_trade_day(DAY))        # before any path of that trade day is built or a file is read
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
TICK = ROWS / "crypto-ng-tick"
STEP_3 = ROWS / "afterwards" / "swing-candidates" / f"research-swing-candidates-{DAY}.parquet"
there = pytest.mark.skipif(not (TICK.exists() and STEP_3.exists()),
                           reason="the stored crypto-ng-tick tables or step 3's placed table of %s are not on this machine" % DAY)
NS = PS.NS_PER_SECOND
SIGN = {"up": 1, "down": -1}
LINE_FILES = {"line20": "crypto-ng-tick-line-20s", "line60": "crypto-ng-tick-lean-60s"}
STANDS = {1: "with the trade", -1: "against the trade", 0: "at zero or empty"}


def empty(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def same(a, b) -> bool:
    return (empty(a) and empty(b)) or (not empty(a) and not empty(b) and a == b)


def side_of(value) -> int:
    return 0 if empty(value) or value == 0 else (1 if value > 0 else -1)


def merged_walk(plain: dict, reads: dict) -> list:
    """For every print, in tape order: the places from the print itself up to the next print, each as (moment, the
    20-second line's value, the 60-second line's value, True where trades leaving made it). The first is the print with
    the reads it made; the others are the moments trades left a span before the next print, in time order."""
    n, at, position = len(plain["time"]), plain["time"], plain["position"]
    i = {line: 0 for line in reads}
    value = {line: None for line in reads}
    out = []
    for t in range(n):
        for line, r in reads.items():                       # the read this print made, where it made one
            if i[line] < len(r["moment"]) and r["position"][i[line]] == position[t]:
                assert r["moment"][i[line]] == at[t]
                value[line] = r["flow"][i[line]]
                i[line] += 1
        places = [(at[t], value["line20"], value["line60"], False)]
        nxt = at[t + 1] if t + 1 < n else None
        while True:                                         # the moments trades left a span before the next print
            due = [r["moment"][i[line]] for line, r in reads.items()
                   if i[line] < len(r["moment"]) and r["position"][i[line]] is None and (nxt is None or r["moment"][i[line]] < nxt)]
            if not due:
                break
            m = min(due)
            assert m > at[t]
            for line, r in reads.items():
                while i[line] < len(r["moment"]) and r["position"][i[line]] is None and r["moment"][i[line]] == m:
                    value[line] = r["flow"][i[line]]
                    i[line] += 1
            places.append((m, value["line20"], value["line60"], True))
        out.append(places)
    assert all(i[line] == len(r["moment"]) for line, r in reads.items())      # every stored read has its place
    return out


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    import pyarrow.parquet as pq
    out = tmp_path_factory.mktemp("bails")
    receipt = SB.run(DAY, ROWS, out)
    table = pq.read_table(out / f"research-swing-bails-{DAY}.parquet")
    columns = {name: table.column(name).to_pylist() for name in table.column_names}
    kept = pq.read_table(TICK / f"crypto-ng-tick-tape-trades-{DAY}.parquet", columns=["position_on_tape", "received_time_ns", "price"]).to_pydict()
    plain = dict(position=kept["position_on_tape"], time=kept["received_time_ns"], price=kept["price"],
                 steps=[int(round(float(v) * PS.STEPS_PER_DOLLAR)) for v in kept["price"]])
    plain["place"] = {pos: i for i, pos in enumerate(plain["position"])}
    reads = {}
    for line, file in LINE_FILES.items():
        r = pq.read_table(TICK / f"{file}-{DAY}.parquet", columns=["moment_received_ns", "position_on_tape", "flow"]).to_pydict()
        reads[line] = dict(moment=r["moment_received_ns"], position=r["position_on_tape"], flow=r["flow"])
    plain["places"] = merged_walk(plain, reads)
    n = len(plain["steps"])
    for sd in (1, -1):                                      # one plain walk backward: the lowest and the highest print from each print on
        low, high, lowest, highest = [0] * (n + 1), [0] * (n + 1), math.inf, -math.inf
        low[n], high[n] = math.inf, -math.inf
        for j in range(n - 1, -1, -1):
            lowest, highest = min(lowest, sd * plain["steps"][j]), max(highest, sd * plain["steps"][j])
            low[j], high[j] = lowest, highest
        plain[("lowest_from", sd)], plain[("highest_from", sd)] = low, high
    step3 = pq.read_table(STEP_3, columns=["candidate", "direction", "line", "hump", "began_received_ns", "began_by", "print_position_on_tape",
                                           "print_price", "low_price", "low_position_on_tape", "steps_from_the_low", "low_broken",
                                           "seconds_to_the_break", "steps_still_to_go"]).to_pydict()
    return dict(receipt=receipt, table=table, columns=columns, plain=plain, step3=step3, out=out)


def test_the_test_day_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(SystemExit, match="2023-10-18"):
        SB.run("20231018", tmp_path / "no-such-daily-files", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@there
def test_the_table_is_step_3s_placed_table_line_for_line(made):
    c, s3 = made["columns"], made["step3"]
    assert made["table"].num_rows == len(s3["candidate"]) > 10000
    for name, theirs in (("candidate", "candidate"), ("direction", "direction"), ("line", "line"), ("hump", "hump"),
                         ("began_received_ns", "began_received_ns"), ("began_by", "began_by"), ("print_position_on_tape", "print_position_on_tape"),
                         ("entry_price", "print_price"), ("low_price", "low_price"), ("low_position_on_tape", "low_position_on_tape"),
                         ("steps_from_the_low", "steps_from_the_low")):
        assert c[name] == s3[theirs], name
    assert c["candidate_line"] == list(range(len(s3["candidate"]))) and set(c["trade_day"]) == {DAY}
    assert c["bail1_fired"] == s3["low_broken"]            # bail 1 is the low breaking: step 3's own column, made there another way
    for n, seconds in enumerate(s3["seconds_to_the_break"]):
        assert same(c["bail1_seconds_from_the_entry"][n], seconds), n


def entry_of(c: dict, p: dict, n: int) -> tuple:
    """A line's trade as the plain walks need it: the way, the print standing at the entry, the entry in price steps, the low."""
    sd, k = SIGN[c["direction"][n]], p["place"][c["print_position_on_tape"][n]]
    low = sd * int(round(c["low_price"][n] * PS.STEPS_PER_DOLLAR))
    assert sd * p["steps"][k] - low == c["steps_from_the_low"][n] >= 0 and c["entry_price"][n] == p["price"][k]
    return sd, k, sd * p["steps"][k], low


@there
def test_the_three_bails_by_a_plain_walk_from_each_entry(made):
    p, c = made["plain"], made["columns"]
    steps, at, total = p["steps"], p["time"], len(p["steps"])
    seen = {1: 0, 2: 0, 3: 0, "leaving": 0, "bail 2 after bail 1": 0, "never": 0, "walked to the end": 0}
    for n in range(made["table"].num_rows):
        sd, k, entry, low = entry_of(c, p, n)
        lowest_from, highest_from = p[("lowest_from", sd)], p[("highest_from", sd)]
        began = c["began_received_ns"][n]
        assert (began == at[k]) if c["began_by"][n] == "a trade" else (at[k] < began and (k + 1 == total or began < at[k + 1]))
        found, hi, lo, since_hi, since_lo = {}, None, None, None, None
        new_low, new_low_at, bounced, bounce_hi, been_back = None, None, False, None, False

        def fire(b, j, idx):                                # what the walk knows where a bail fires: nothing later than that place
            moment, v20, v60, away = p["places"][j][idx]
            here = sd * steps[j]
            best, worst, best_since, worst_since = hi, lo, since_hi, since_lo
            if idx:                                         # trades leaving after print j: that print stands before the place
                best, worst = (here if best is None else max(best, here)), (here if worst is None else min(worst, here))
                if j > found[1]["j"]:
                    best_since = here if best_since is None else max(best_since, here)
                    worst_since = here if worst_since is None else min(worst_since, here)
            found[b] = dict(j=j, idx=idx, moment=moment, away=away, v20=v20, v60=v60, best=best, worst=worst,
                            best_since=best_since, worst_since=worst_since, first_stay=not been_back)

        j = k + 1
        while j < total:
            if 1 not in found and lowest_from[j] >= low:    # no print below the low from here to the last print
                break
            if 1 in found and (2 in found or lowest_from[j] >= low) and (3 in found or lowest_from[j] >= new_low):
                break
            here = sd * steps[j]
            if 1 in found and here >= low:
                been_back = True                            # price printed back at or above the low: the first stay is over
            if 1 not in found:
                if here < low:                              # BAIL 1: the first print below the low
                    fire(1, j, 0)
                    new_low, new_low_at = here, j
            elif 3 not in found:
                if here < new_low:
                    if bounced:                             # BAIL 3: a bounce, then a print below the low before it
                        fire(3, j, 0)
                        found[3].update(new_low=new_low, new_low_at=new_low_at, bounce_hi=bounce_hi)
                    else:
                        new_low, new_low_at = here, j       # still falling: no bounce yet
                elif here > new_low:
                    bounced, bounce_hi = True, here if bounce_hi is None else max(bounce_hi, here)
                elif not bounced:
                    new_low_at = j                          # the last print at the new low before the bounce
            if 2 not in found and here < low:               # BAIL 2: below the low while the sellers are back, at any place
                for idx, (_, v20, v60, _) in enumerate(p["places"][j]):
                    if side_of(v20) * sd == -1 and side_of(v60) * sd != 1:
                        fire(2, j, idx)
                        break
            hi, lo = (here if hi is None else max(hi, here)), (here if lo is None else min(lo, here))
            if 1 in found and j > found[1]["j"]:
                since_hi, since_lo = (here if since_hi is None else max(since_hi, here)), (here if since_lo is None else min(since_lo, here))
            j += 1
        seen["walked to the end"] += j == total
        for b in (1, 2, 3):
            name = lambda column: c[f"bail{b}_{column}"][n]
            if b not in found:
                assert name("fired") is False, (n, b)
                for column in ("by", "received_ns", "print_position_on_tape", "print_price", "steps_from_the_entry", "steps_below_the_low",
                               "seconds_from_the_entry", "tape_trades_from_the_entry", "best_steps_before", "worst_steps_before",
                               "line20_value", "line20_stands", "line60_value", "line60_stands", "best_bid", "best_ask", "steps_came_back"):
                    assert empty(name(column)), (n, b, column)
                continue
            f = found[b]
            here = sd * steps[f["j"]]
            seen[b] += 1
            seen["leaving"] += f["away"]
            assert name("fired") is True and name("by") == ("trades leaving" if f["away"] else "a trade"), (n, b)
            assert b == 2 or not f["away"]
            assert name("received_ns") == f["moment"] and name("print_position_on_tape") == p["position"][f["j"]], (n, b)
            assert name("print_price") == p["price"][f["j"]] and name("steps_from_the_entry") == here - entry, (n, b)
            assert name("steps_below_the_low") == low - here >= 1, (n, b)
            assert name("seconds_from_the_entry") == (f["moment"] - began) / NS and name("tape_trades_from_the_entry") == f["j"] - k, (n, b)
            assert same(name("best_steps_before"), None if f["best"] is None else f["best"] - entry), (n, b)
            assert same(name("worst_steps_before"), None if f["worst"] is None else f["worst"] - entry), (n, b)
            assert same(name("line20_value"), f["v20"]) and same(name("line60_value"), f["v60"]), (n, b)
            assert name("line20_stands") == STANDS[side_of(f["v20"]) * sd] and name("line60_stands") == STANDS[side_of(f["v60"]) * sd], (n, b)
            if b == 1:
                assert name("worst_steps_before") is None or name("worst_steps_before") >= low - entry      # nothing below the low before bail 1
            if b == 2:                                      # the state that fires it, said from the table's own columns
                assert name("line20_stands") == "against the trade" and name("line60_stands") != "with the trade", n
        if 1 not in found:
            assert c["closed_by"][n] == "neither by the trade day's end" and empty(c["closed_steps_from_the_entry"][n])
            for b in (2, 3):
                for column in ("seconds_after_bail1", "steps_past_bail1", "best_steps_since_bail1", "worst_steps_since_bail1", "before_it_went_on",
                               "in_the_first_stay"):
                    assert empty(c[f"bail{b}_{column}"][n]), (n, b, column)
            seen["never"] += 1
            continue
        j1 = found[1]["j"]
        assert c["bail1_steps_from_the_entry"][n] <= -1 - c["steps_from_the_low"][n]
        for b in (2, 3):
            name = lambda column: c[f"bail{b}_{column}"][n]
            if b in found:
                f = found[b]
                assert f["j"] >= j1 and name("seconds_after_bail1") == (f["moment"] - at[j1]) / NS >= 0, (n, b)
                assert name("steps_past_bail1") == sd * (steps[f["j"]] - steps[j1]), (n, b)
                assert name("in_the_first_stay") is f["first_stay"], (n, b)
                seen[("later stay", b)] = seen.get(("later stay", b), 0) + (not f["first_stay"])
                best, worst = f["best_since"], f["worst_since"]
            else:
                assert empty(name("seconds_after_bail1")) and empty(name("steps_past_bail1")) and empty(name("in_the_first_stay")), (n, b)
                best = highest_from[j1 + 1] if j1 + 1 < total else None       # to the trade day's end, from the walk backward
                worst = lowest_from[j1 + 1] if j1 + 1 < total else None
            assert same(name("best_steps_since_bail1"), None if best is None else best - entry), (n, b)
            assert same(name("worst_steps_since_bail1"), None if worst is None else worst - entry), (n, b)
        seen["bail 2 after bail 1"] += 2 in found and (found[2]["j"], found[2]["idx"]) != (j1, 0)
        if 3 in found:
            f = found[3]
            assert f["j"] > j1 and c["bail3_new_low_price"][n] == p["price"][f["new_low_at"]], n
            assert c["bail3_new_low_position_on_tape"][n] == p["position"][f["new_low_at"]], n
            assert c["bail3_new_low_steps_below_the_low"][n] == low - f["new_low"] >= 1, n
            assert c["bail3_bounce_steps"][n] == f["bounce_hi"] - f["new_low"] >= 1, n
            assert c["bail3_bounce_reached_the_low"][n] == (f["bounce_hi"] >= low), n
            assert c["bail3_steps_below_the_low"][n] > c["bail3_new_low_steps_below_the_low"][n], n      # a second LOWER low
        else:
            for column in ("bail3_new_low_price", "bail3_new_low_position_on_tape", "bail3_new_low_steps_below_the_low",
                           "bail3_bounce_steps", "bail3_bounce_reached_the_low"):
                assert empty(c[column][n]), (n, column)
        two = (found[2]["j"], found[2]["idx"]) if 2 in found else None
        three = (found[3]["j"], 0) if 3 in found else None
        if two is None and three is None:
            word, closing = "neither by the trade day's end", None
        elif two == three:
            word, closing = "bail 2 and bail 3 at the same print", 2
        elif three is None or (two is not None and two < three):
            word, closing = "bail 2", 2
        else:
            word, closing = "bail 3", 3
        assert c["closed_by"][n] == word, n
        assert same(c["closed_steps_from_the_entry"][n], None if closing is None else sd * steps[found[closing]["j"]] - entry), n
    assert seen[1] > 5000 and seen[2] > 5000 and seen[3] > 5000 and seen["leaving"] > 0 and seen["bail 2 after bail 1"] > 100
    assert seen["never"] > 0 and seen[1] + seen["never"] == made["table"].num_rows
    assert seen[("later stay", 2)] > 1000 and seen[("later stay", 3)] > 1000


@there
def test_the_first_stay_below_the_low_and_how_far_price_then_went_on_by_a_plain_walk(made):
    p, c = made["plain"], made["columns"]
    steps, at, total = p["steps"], p["time"], len(p["steps"])
    stays, came, ended, not_ended = {}, {}, 0, 0
    for n in range(made["table"].num_rows):
        sd, k, entry, low = entry_of(c, p, n)
        for b in (1, 2, 3):                                 # what came after each bail: a plain walk forward from its print
            if c[f"bail{b}_fired"][n]:
                t = p["place"][c[f"bail{b}_print_position_on_tape"][n]]
                if (sd, t) not in came:
                    here, top, j = sd * steps[t], sd * steps[t], t + 1
                    while j < total and sd * steps[j] >= here:
                        top, j = max(top, sd * steps[j]), j + 1
                    came[(sd, t)] = top - here
                assert c[f"bail{b}_steps_came_back"][n] == came[(sd, t)], (n, b)
        names = ("below_ended", "below_seconds", "below_tape_trades", "below_deepest_steps", "below_deepest_position_on_tape",
                 "below_line20_most_against_value", "below_line20_most_with_value", "below_line60_most_against_value",
                 "below_line60_most_with_value", "went_on_steps_from_the_entry", "went_on_position_on_tape", "went_on_seconds_from_bail1",
                 "went_on_then_broke_lower")
        if not c["bail1_fired"][n]:
            assert all(empty(c[name][n]) for name in names), n
            continue
        j1 = p["place"][c["bail1_print_position_on_tape"][n]]
        if (sd, j1, low) not in stays:
            j, deepest, deepest_at, values = j1, sd * steps[j1], j1, {"line20": [], "line60": []}
            while j < total and sd * steps[j] < low:        # the stay: every print below the low, and every place while it stands
                if sd * steps[j] < deepest:
                    deepest, deepest_at = sd * steps[j], j
                for _, v20, v60, _ in p["places"][j]:
                    values["line20"].append(v20), values["line60"].append(v60)
                j += 1
            back = j
            top, top_at, j = deepest, deepest_at, deepest_at + 1
            while j < total and sd * steps[j] >= deepest:   # from the deepest print: how far, before a print below it
                if sd * steps[j] > top:
                    top, top_at = sd * steps[j], j
                j += 1
            lines = {}
            for line, seen in values.items():
                against = [v for v in seen if side_of(v) * sd == -1]
                with_it = [v for v in seen if side_of(v) * sd == 1]
                lines[line] = (min(against, key=lambda v: v * sd) if against else None, max(with_it, key=lambda v: v * sd) if with_it else None)
            stays[(sd, j1, low)] = (back, deepest, deepest_at, top, top_at, j < total, lines)
        back, deepest, deepest_at, top, top_at, broke_lower, lines = stays[(sd, j1, low)]
        ended, not_ended = ended + (back < total), not_ended + (back == total)
        assert c["below_ended"][n] == (back < total) and c["below_tape_trades"][n] == back - j1 >= 1, n
        assert same(c["below_seconds"][n], (at[back] - at[j1]) / NS if back < total else None), n
        assert c["below_deepest_steps"][n] == low - deepest >= 1 and c["below_deepest_position_on_tape"][n] == p["position"][deepest_at], n
        for line in ("line20", "line60"):
            assert same(c[f"below_{line}_most_against_value"][n], lines[line][0]), (n, line)
            assert same(c[f"below_{line}_most_with_value"][n], lines[line][1]), (n, line)
        assert c["went_on_steps_from_the_entry"][n] == top - entry and c["went_on_position_on_tape"][n] == p["position"][top_at], n
        assert c["went_on_seconds_from_bail1"][n] == (at[top_at] - at[j1]) / NS and c["went_on_then_broke_lower"][n] == broke_lower, n
        for b in (2, 3):                                    # did the bail fire at or before the print price went on to
            fired = c[f"bail{b}_fired"][n]
            t = p["place"][c[f"bail{b}_print_position_on_tape"][n]] if fired else None
            by_then = fired and (t < top_at or (t == top_at and c[f"bail{b}_by"][n] == "a trade"))
            assert c[f"bail{b}_before_it_went_on"][n] == by_then, (n, b)
    for n in range(made["table"].num_rows):
        sd, k, entry, low = entry_of(c, p, n)
        last = total - 1
        assert c["end_print_position_on_tape"][n] == p["position"][last] and c["end_steps_from_the_entry"][n] == sd * steps[last] - entry
        assert c["end_below_the_low"][n] == (sd * steps[last] < low)
        best = p[("highest_from", sd)][k + 1] - entry if k < last else None
        worst = p[("lowest_from", sd)][k + 1] - entry if k < last else None
        assert same(c["best_steps_to_the_end"][n], best) and same(c["worst_steps_to_the_end"][n], worst), n
        assert c["bail1_fired"][n] == (worst is not None and worst < low - entry)
    assert ended > 5000 and not_ended > 0 and len(stays) > 1000


@there
def test_the_quote_at_each_bail_is_the_gates_row_that_stood(made):
    p, c = made["plain"], made["columns"]
    trade_day = PS.parse_trade_day(DAY)
    at_print, moments = {}, set()
    for n in range(made["table"].num_rows):                 # the entry's own row
        if c["began_by"][n] == "a trade":
            at_print[c["print_position_on_tape"][n]] = None
        else:
            moments.add(c["began_received_ns"][n])
    for b in (1, 2, 3):
        for n in range(made["table"].num_rows):
            if c[f"bail{b}_fired"][n]:
                if c[f"bail{b}_by"][n] == "a trade":
                    at_print[c[f"bail{b}_print_position_on_tape"][n]] = None
                else:
                    moments.add(c[f"bail{b}_received_ns"][n])
    moments = sorted(moments)
    at_moment, due, bid, ask = {}, 0, None, None
    for position, (received, row_bid, row_ask) in tape.rows_for_calculations(ROWS, trade_day, ["received_time_ns", "best_bid", "best_ask"]):
        while due < len(moments) and moments[due] < received:      # the last row received by that moment is the one before this row
            at_moment[moments[due]] = (bid, ask)
            due += 1
        bid, ask = (bid if row_bid is None else row_bid), (ask if row_ask is None else row_ask)      # held from the last row that had one
        if position in at_print:
            at_print[position] = (bid, ask)
    for m in moments[due:]:
        at_moment[m] = (bid, ask)
    dollars = lambda v: None if v is None else v / 10 ** 9
    thousandths = lambda v: None if v is None else int(round(v / 10 ** 6))      # the gate's billionths of a dollar, in price steps
    checked = changes = 0
    entry = []
    for n in range(made["table"].num_rows):
        held = at_print[c["print_position_on_tape"][n]] if c["began_by"][n] == "a trade" else at_moment[c["began_received_ns"][n]]
        assert held is not None, n
        assert same(c["entry_best_bid"][n], dollars(held[0])) and same(c["entry_best_ask"][n], dollars(held[1])), n
        entry.append(held)
    for b in (1, 2, 3):
        for n in range(made["table"].num_rows):
            if not c[f"bail{b}_fired"][n]:
                assert empty(c[f"bail{b}_bid_steps_from_the_entry"][n]) and empty(c[f"bail{b}_ask_steps_from_the_entry"][n]), (n, b)
                continue
            held = at_print[c[f"bail{b}_print_position_on_tape"][n]] if c[f"bail{b}_by"][n] == "a trade" else at_moment[c[f"bail{b}_received_ns"][n]]
            assert held is not None, (n, b)                 # the bail's print has a stored row of its own tick
            assert same(c[f"bail{b}_best_bid"][n], dollars(held[0])) and same(c[f"bail{b}_best_ask"][n], dollars(held[1])), (n, b)
            sd = SIGN[c["direction"][n]]
            for side, was, now in (("bid", entry[n][0], held[0]), ("ask", entry[n][1], held[1])):      # each its own, the trade's way up
                change = None if was is None or now is None else sd * (thousandths(now) - thousandths(was))
                assert same(c[f"bail{b}_{side}_steps_from_the_entry"][n], change), (n, b, side)
                changes += change is not None
            checked += 1
    assert checked > 15000 and changes > 30000 and len(moments) > 0


@there
def test_every_column_says_when_it_is_known_and_the_counts_are_the_tables_own(made):
    c, receipt = made["columns"], made["receipt"]
    kept = json.loads((made["out"] / f"SWING-BAILS-{DAY}.json").read_text())
    assert kept == json.loads(json.dumps(receipt))
    assert [col["name"] for col in receipt["columns"]] == made["table"].column_names == SB.NAMES
    assert all(col["what"] and col["known"] for col in receipt["columns"])
    afterwards = {col["name"] for col in receipt["columns"] if col["known"] == SB.AFTERWARDS}
    assert {"bail1_steps_came_back", "bail2_steps_came_back", "bail3_steps_came_back", "went_on_steps_from_the_entry",
            "end_steps_from_the_entry", "bail2_before_it_went_on", "bail3_before_it_went_on"} <= afterwards
    assert not afterwards & {name for b in SB.BAILS for name in SB.AT_THE_BAIL_COLUMNS[b]}
    known = {col["name"]: col["known"] for col in receipt["columns"]}
    assert known["candidate_line"] == SB.A_KEY != SB.AT_THE_ENTRY and "only when the trade day is over" in SB.A_KEY
    assert "ONLY `bail<n>_fired` says whether it fired" in SB.AT_THE_BAIL
    assert receipt["how_the_counts_are_named"] and "BEFORE THAT TRADE TOOK FROM IT" in receipt["the_quote_at_a_bail"]
    broke_lines = [n for n in range(made["table"].num_rows) if c["bail1_fired"][n]]
    assert receipt["lines_whose_low_broke"] == len(broke_lines)
    assert receipt["distinct_first_breaks_each_way"] == len({(c["direction"][n], c["bail1_print_position_on_tape"][n]) for n in broke_lines})
    assert receipt["place"] == "afterwards/swing-bails/" and receipt["provisional_and_gross"] is True
    groups = lambda v: "not back to the entry" if v < 0 else "0" if v == 0 else "1" if v == 1 else "2 to 4" if v <= 4 else \
        "5 to 9" if v <= 9 else "10 to 19" if v <= 19 else "20 or more"
    tally = {}
    for n in range(made["table"].num_rows):
        cell = tally.setdefault(" | ".join(str(v) for v in (c["candidate"][n], c["line"][n] or "-", c["direction"][n])), {})
        add = lambda *path: cell.__setitem__(path, cell.get(path, 0) + 1)
        add("candidates")
        if not c["bail1_fired"][n]:
            add("never")
            add("never", "no print after the entry" if c["best_steps_to_the_end"][n] is None else groups(c["best_steps_to_the_end"][n]))
            continue
        add("broke")
        cell.setdefault("breaks", set()).add(c["bail1_print_position_on_tape"][n])
        add("closed_by", c["closed_by"][n])
        g = groups(c["went_on_steps_from_the_entry"][n])
        add("went", g, "candidates")
        for b in (2, 3):
            if c[f"bail{b}_fired"][n]:
                add(f"bail{b}_fired")
                add(f"bail{b}_fired_in_the_first_stay" if c[f"bail{b}_in_the_first_stay"][n] else f"bail{b}_fired_in_a_later_stay")
            if c[f"bail{b}_before_it_went_on"][n]:
                add("went", g, f"bail{b}_before_it_went_on")
        if c["bail2_fired"][n] and c["bail2_print_position_on_tape"][n] == c["bail1_print_position_on_tape"][n] and c["bail2_by"][n] == "a trade":
            add("bail2_at_bail1s_own_print")
        add("went", g, "closed_before_it_went_on" if (c["bail2_before_it_went_on"][n] or c["bail3_before_it_went_on"][n]) else "not_closed_by_the_print_it_went_on_to")
        had = c["bail1_best_steps_before"][n]
        h = "no print between" if had is None else "never above the entry" if had < 0 else groups(had)
        add("had", h, "candidates")
        add("had", h, g, "candidates")
        add("had", h, g, "closed_before_it_went_on" if (c["bail2_before_it_went_on"][n] or c["bail3_before_it_went_on"][n]) else "not_closed_by_the_print_it_went_on_to")
    assert set(tally) == set(receipt["counts"]) and len(tally) == 6
    for name, cell in tally.items():
        r = receipt["counts"][name]
        assert r["candidates"] == cell[("candidates",)]
        assert r["the_low_never_broke"]["candidates"] == cell.get(("never",), 0)
        for g, count in r["the_low_never_broke"]["by_best_steps_to_the_end"].items():
            assert count == cell.get(("never", g), 0), (name, g)
        assert sum(r["the_low_never_broke"]["by_best_steps_to_the_end"].values()) == r["the_low_never_broke"]["candidates"]      # none falls out
        broke = r["the_low_broke"]
        assert broke["candidates"] == cell.get(("broke",), 0) == r["candidates"] - r["the_low_never_broke"]["candidates"]
        assert broke["bail2_fired"] == cell.get(("bail2_fired",), 0) and broke["bail3_fired"] == cell.get(("bail3_fired",), 0)
        assert broke["distinct_first_breaks"] == len(cell.get("breaks", ()))
        for b in (2, 3):
            for where in ("in_the_first_stay", "in_a_later_stay"):
                assert broke[f"bail{b}_fired_{where}"] == cell.get((f"bail{b}_fired_{where}",), 0), (name, b, where)
            assert broke[f"bail{b}_fired_in_the_first_stay"] + broke[f"bail{b}_fired_in_a_later_stay"] == broke[f"bail{b}_fired"]
        assert broke["bail2_at_bail1s_own_print"] == cell.get(("bail2_at_bail1s_own_print",), 0)
        assert sum(broke["closed_by"].values()) == broke["candidates"]
        for word, count in broke["closed_by"].items():
            assert count == cell.get(("closed_by", word), 0), (name, word)
        assert sum(g["candidates"] for g in broke["by_how_far_price_then_went_on"].values()) == broke["candidates"]
        for g, counts in broke["by_how_far_price_then_went_on"].items():
            assert counts["closed_before_it_went_on"] + counts["not_closed_by_the_print_it_went_on_to"] == counts["candidates"]
            for column, count in counts.items():
                assert count == cell.get(("went", g, column), 0), (name, g, column)
        assert sum(h["candidates"] for h in broke["by_how_far_price_had_gone_before_the_low_broke"].values()) == broke["candidates"]
        for h, had in broke["by_how_far_price_had_gone_before_the_low_broke"].items():
            assert had["candidates"] == cell.get(("had", h, "candidates"), 0), (name, h)
            for g, counts in had["then_went_on"].items():
                for column, count in counts.items():
                    assert count == cell.get(("had", h, g, column), 0), (name, h, g, column)


@there
def test_with_the_tape_cut_at_a_bail_everything_of_the_bails_up_to_the_cut_is_the_same(made):
    """EVERYTHING OF A BAIL IS KNOWN AT ITS OWN TICK: the program's own making on the tape cut at a place (the prints, the
    reads of both lines and the stored rows up to that place and nothing after) gives, for every bail fired by the cut,
    the very columns of the whole table; and a bail fired after the cut has not fired on the cut tape."""
    from root import leg_renders as LR
    from root import swing_turns as ST
    c, p = made["columns"], made["plain"]
    s = LR.stored(ROWS, DAY)
    s["by_tape_place"] = ST.by_tape_place(ROWS, DAY, s)
    quotes = ST.quote_rows(ROWS, PS.parse_trade_day(DAY))
    total = made["table"].num_rows
    place_of = lambda position, by, moment: (p["place"][position], int(by == "trades leaving"), moment if by == "trades leaving" else 0)
    bail_at = {b: [place_of(c[f"bail{b}_print_position_on_tape"][n], c[f"bail{b}_by"][n], c[f"bail{b}_received_ns"][n])
                   if c[f"bail{b}_fired"][n] else None for n in range(total)] for b in SB.BAILS}
    entry_at = [place_of(c["print_position_on_tape"][n], c["began_by"][n], c["began_received_ns"][n]) for n in range(total)]
    identity = lambda get: tuple(get(name) for name in ("candidate", "direction", "line", "hump", "began_received_ns", "print_position_on_tape"))
    line_of = {identity(lambda name: c[name][n]): n for n in range(total)}
    assert len(line_of) == total
    twos = sorted({x for x in bail_at[2] if x is not None})
    leaving = [x for x in twos if x[1]]
    ones, threes = sorted({x for x in bail_at[1] if x is not None}), sorted({x for x in bail_at[3] if x is not None})
    cuts = [twos[len(twos) * i // 10] for i in (1, 3, 5, 7, 9)] + [leaving[len(leaving) // 2], ones[len(ones) * 2 // 5], threes[len(threes) * 3 // 5]]
    assert len(set(cuts)) == 8 and any(x[1] for x in cuts) and any(not x[1] for x in cuts)
    own = [name for name, _, _ in SB.OWN if name != "candidate_line"]       # a line's number is its place in the WHOLE table
    by_the_cut = after_the_cut = 0
    for cut in cuts:
        T, away, m = cut
        short = dict(position=s["position"][:T + 1], time=s["time"][:T + 1], price=s["price"][:T + 1], by_tape_place={})
        for line, name in ST.LINES.items():
            laid, moments = s["by_tape_place"][line], s[name + "_at"]
            keep = (laid["key"] <= 2 * T) | ((laid["key"] == 2 * T + 1) & (moments <= m) & bool(away))
            short[name], short[name + "_at"] = s[name][keep], moments[keep]
            short["by_tape_place"][line] = {key: values[keep] for key, values in laid.items()}
        rows = {}
        for name, q in quotes.items():
            keep = (q["received"] <= m) if away else (q["position"] <= int(s["position"][T]))
            rows[name] = {key: values[keep] for key, values in q.items()}
        lines = SB.make(DAY, short, rows)
        assert {identity(r.get) for r in lines} == {i for i, n in line_of.items() if entry_at[n] <= cut}      # the candidates up to the cut, no other
        for r in lines:
            n = line_of[identity(r.get)]
            assert all(same(r[name], c[name][n]) for name in own), n
            for b in SB.BAILS:
                names = SB.AT_THE_BAIL_COLUMNS[b] + ([f"bail{b}_best_steps_since_bail1", f"bail{b}_worst_steps_since_bail1"] if b > 1 else [])
                if bail_at[b][n] is not None and bail_at[b][n] <= cut:
                    assert r[f"bail{b}_fired"] is True and all(same(r[name], c[name][n]) for name in names), (cut, n, b)
                    by_the_cut += 1
                else:
                    assert r[f"bail{b}_fired"] is False and all(empty(r[name]) for name in SB.AT_THE_BAIL_COLUMNS[b]), (cut, n, b)
                    after_the_cut += bail_at[b][n] is not None
            closes = [x for x in (bail_at[2][n], bail_at[3][n]) if x is not None]
            if closes and min(closes) <= cut:               # the close by his rule is known at its own tick too
                assert r["closed_by"] == c["closed_by"][n] and r["closed_steps_from_the_entry"] == c["closed_steps_from_the_entry"][n], (cut, n)
    assert by_the_cut > 20000 and after_the_cut > 100
