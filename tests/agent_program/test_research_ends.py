"""Checks of tools/decider/research_ends.py, on the real stored rows of the three research trade days only (no made-up number). The figures are reviewer 992's, counted from the stored rows with its own
script (REVIEW_RUN_992_TICKET_48_THE_READ_OF_THE_PRICE_TABLES.md); each trade day its own, in the order 2023-10-02, 2023-10-03, 2023-10-17."""
import ast
import collections
import csv
import inspect
import os
import re
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from tools.decider import research_cases as cases
from tools.decider import research_ends as E

ROWS = Path("/home/user/out/rows")
pytestmark = pytest.mark.skipif(not (ROWS / "20231002").is_dir() or not Path(E.T1).is_dir(), reason="the stored daily files and the START run T1 are not on this machine")
BY_DAY = dict(zip(E.DAYS, range(3)))
RULES = [f"rule-CL{n:02d}" for n in range(1, 18)] + [f"rule-CX{n:02d}" for n in range(1, 16)]


@pytest.fixture(scope="module")
def built():
    """{day: (Day, {kind: starts}, {kind: the lines as columns})}: every kind of start of the three trade days."""
    out = {}
    for day in E.DAYS:
        D = E.load(ROWS, day, E.T1)
        starts = E.kinds_of(D, E.T1)
        out[day] = (D, starts, {k: E.lines_of(D, k, v) for k, v in starts.items() if v})
    return out


def test_the_test_day_is_refused_before_a_path_is_built():
    D = E.Day.__new__(E.Day)
    openers = [lambda: E.Day(None, "20231018"), lambda: E.Day(None, "2023-10-18"), lambda: E.load(None, "20231018", None), lambda: E.run("starts", ("20231018",), None, None, None),
               lambda: E.run("tables", ("20231002", "20231018"), None, None, None), lambda: E.run("guard", ("20231018",), None, None, None),
               lambda: E.run("at-tick", ("20231018",), None, None, None), lambda: E.run("cells", ("20231018",), None, None, None), lambda: E.main(["20231018", "--part", "starts", "--out", "/nowhere"])]
    for opener in openers:                                      # no path can be built from None: only the refusal can come first
        with pytest.raises(Exception, match="2023-10-18 is the test and is refused"):
            opener()
    assert D is not None


def test_no_fixed_mark_in_the_source_or_in_any_column_name(built):
    banned = re.compile(r"\bMARKS?\b|mark_|exit_state_from|from200|from_50|_at_200\b|\.MARK", re.I)
    source = inspect.getsource(E)
    assert not banned.findall(source), banned.findall(source)
    names = set()
    for D, _starts, lines in built.values():
        for cols in lines.values():
            names |= set(cols)
    D, starts, _lines = built["20231002"]
    R = E.read_ends(D, "program", [D.tick_of(q["position"]) for q in starts["program"]], [q["direction"] for q in starts["program"]], starts["program"])
    for rows in E.table_rows(D, "program", R, E.ends_of("program")):
        names |= set(rows[0])
    assert not [n for n in names if banned.search(n)]


def test_the_lines_of_each_kind_are_the_reviewers(built):
    for day, (_D, starts, lines) in built.items():
        i = BY_DAY[day]
        n = lambda *kinds: sum(len(starts[k]) for k in kinds)
        assert n("program") == (1794, 1895, 1672)[i]
        assert n("bid-run-first-step", "ask-run-first-step", "leg-first-step") == (33131, 36454, 34337)[i]
        assert n("bid-run-second-step", "ask-run-second-step", "leg-second-step") == (7830, 7929, 8955)[i]
        assert n("hump-on-trade") == (2326, 2416, 2192)[i]
        assert n("hump-no-trade") == (2133, 2163, 1911)[i]
        assert sum(len(v) for k, v in starts.items() if k.startswith("rule-")) == (44221, 46900, 46153)[i]
        assert sorted(k for k in starts if k.startswith("rule-")) == RULES
        for kind, q in starts.items():                          # every start has a line
            if q:
                assert all(len(v) == len(q) for v in lines[kind].values()), kind


def test_every_column_has_its_line_in_the_columns_file(built):
    for _D, _starts, lines in built.values():
        for kind, cols in lines.items():
            rows = E.column_rows(kind, list(cols))
            assert [r["column"] for r in rows] == list(cols)
            assert {r["known"] for r in rows} <= {"at the start tick", "at the end of the start's own event", "only afterwards", E.STORED_WHEN, E.NANO_WHEN}
            known = {r["column"]: r["known"] for r in rows}
            among_stored = E.STORED_WHEN if kind == "program" else E.NANO_WHEN
            assert known["speed_word_among_program_so_far"] == known["cell_st01_speed_among_program_so_far"] == among_stored


def test_program_starts_from_the_start_tick_to_the_origin(built):
    change = {("up", "bid"): ((0, 591, 297), (0, 665, 281), (0, 549, 286)), ("down", "ask"): ((0, 642, 264), (0, 648, 301), (0, 523, 314))}
    for day, (D, _starts, lines) in built.items():
        i, L = BY_DAY[day], lines["program"]
        for (d, q), want in change.items():
            v = [x for x, dd in zip(L[f"{q}_change_start_tick_to_origin"], L["direction"]) if dd == d]
            assert (sum(x > 0 for x in v), sum(x == 0 for x in v), sum(x < 0 for x in v)) == want[i]
        micro = sorted(L["microseconds_start_to_origin"])
        assert (round(micro[len(micro) // 2]), round(micro[-1])) == ((145, 852), (141, 1953), (145, 1827))[i]


def test_the_origin_is_the_last_row_of_the_start_ticks_own_event(built):
    for _day, (D, _starts, lines) in built.items():
        for cols in lines.values():
            k = np.searchsorted(D.pos, cols["start_position_on_tape"])
            o = np.searchsorted(D.pos, cols["origin_position_on_tape"])
            assert (D.event[o] == D.event[k]).all()
            assert ((o == len(D.pos) - 1) | (D.event[np.minimum(o + 1, len(D.pos) - 1)] != D.event[o])).all()


def test_the_exit_state_and_the_hold_states_end_are_what_the_lines_say(built):
    for _day, (D, _starts, lines) in built.items():
        ex, dp = np.nan_to_num(np.sign(D.line["exhaustion_20s"])), np.nan_to_num(np.sign(D.line["dipole_60s"]))
        L = lines["program"]
        for i, d in enumerate(L["direction"]):
            me = 1 if d == "up" else -1
            o = int(np.searchsorted(D.pos, L["origin_position_on_tape"][i]))
            exit_, hold = (ex == -me) & (dp == me), (ex == me) & (dp == -me)
            if L["exit_state_status"][i] == "after the origin":
                j = int(np.searchsorted(D.pos, L["exit_state_position_on_tape"][i]))
                assert exit_[j] and not exit_[o + 1:j].any()
            if L["exit_state_begins_status"][i] == "after the origin":
                j = int(np.searchsorted(D.pos, L["exit_state_begins_position_on_tape"][i]))
                assert exit_[j] and not exit_[j - 1] and j > o
            if L["hold_state_end_status"][i] == "after the origin":
                j = int(np.searchsorted(D.pos, L["hold_state_end_position_on_tape"][i]))
                began = o if L["hold_state_stood_at_origin"][i] == "yes" else int(np.searchsorted(D.pos, L["hold_state_began_position_on_tape"][i]))
                assert hold[began] and not hold[o:began].any() and not hold[j] and hold[began:j].all()


def test_every_humps_end_tick_carries_the_quotes_the_humps_file_stores(built):
    for _day, (D, _starts, _lines) in built.items():
        for h, j in zip(D.humps, D.hump_end.tolist()):
            if j >= 0:
                assert (int(D.price["bid"][j]), int(D.price["ask"][j])) == (round(h["best_bid_at_ended"] * 1e9), round(h["best_ask_at_ended"] * 1e9)), h["hump"]


def test_a_move_steps_own_move_is_the_end_of_its_kind_and_under_way_means_first_step_to_end(built):
    for _day, (D, starts, lines) in built.items():
        L = lines["leg-second-step"]
        assert set(L["leg_end_direction"]) == {"with the trade"}
        assert L["leg_end_move_number"] == [q["move_number"] for q in starts["leg-second-step"]]
        P = lines["program"]
        for i, row in enumerate(P["leg_end_move_number"]):
            if row != "":
                m = D.moves[row]
                assert m["move"] == "trade leg" and m["first_step_position"] <= P["origin_position_on_tape"][i]
                assert m["end_position"] is None or P["origin_position_on_tape"][i] < m["end_position"]


def test_the_program_cells_are_the_stored_ones_and_the_other_kinds_way_makes_them_again(built):
    for _day, (D, starts, lines) in built.items():
        L = lines["program"]
        for i, q in enumerate(starts["program"]):
            me = 1 if q["direction"] == "up" else -1
            k = D.tick_of(q["position"])
            assert L["cell_n03"][i] == f"{E.word_of(D.line['exhaustion_20s'][k], me)} & {E.word_of(D.line['dipole_60s'][k], me)}" == D.stored["n03"][i]
            assert L["cell_st03"][i] == E.word_of(D.dipole_before(k), me) == D.stored["st03"][i]
        so_far = cases.speed_so_far(L["direction"], [D.stored["speed"][i] for i in range(len(starts["program"]))])
        assert L["speed_word_among_program_so_far"] == so_far


def test_the_settlement_window_starts(built):
    for day, (_D, _starts, lines) in built.items():
        i = BY_DAY[day]
        n = lambda *kinds: sum(lines[k]["start_tick_in_settlement_window"].count("yes") for k in kinds if k in lines)
        assert n("program") == (4, 4, 4)[i]
        assert n("hump-on-trade") == (8, 9, 16)[i]
        assert n("bid-run-first-step", "ask-run-first-step", "leg-first-step") == (560, 933, 676)[i]
        assert n(*RULES) == 0


def test_every_kinds_table_counts_add_up_to_its_lines(built):
    for day, (D, starts, lines) in built.items():
        for kind, q in starts.items():
            if not q:
                continue
            R = E.read_ends(D, kind, [D.tick_of(x["position"]) for x in q], [x["direction"] for x in q], q)
            counts, long = E.table_rows(D, kind, R, E.ends_of(kind))
            assert len(counts) == 2 * len(E.ends_of(kind)) * 3
            assert sum(r["starts"] for r in counts) == len(q) * len(E.ends_of(kind)) * 3
            for r in counts:
                assert sum(r[w] for w in E.OUTCOMES) + r["inside_settlement_window"] == r["starts"], (day, kind, r["end"])
                assert sum(r[f"overlap_out_{w}"] for w in E.OUTCOMES) == r["overlap_out_starts"]
                assert sum(r[f"far_{w}"] for w in cases.SIZES) == r["with_the_trade"] + r["no_change"] + r["against_the_trade"]
            L = lines[kind]
            for r in counts:                                    # the table's counts are the lines' own, outside the window
                if r["quote"] != "bid":
                    continue
                v = [L[f"{r['end']}_bid_change"][i] for i in range(len(q)) if L["direction"][i] == r["direction"] and L["start_tick_in_settlement_window"][i] == "no"
                     and L[f"{r['end']}_status"][i] == "after the origin"]
                v = [x for x in v if x != ""]
                assert (sum(x > 0 for x in v), sum(x == 0 for x in v), sum(x < 0 for x in v)) == (r["with_the_trade"], r["no_change"], r["against_the_trade"])
            for r in long:
                total = sum(x["starts"] for x in long if (x["direction"], x["end"], x["measure"]) == (r["direction"], r["end"], r["measure"]))
                after = next(x for x in counts if (x["direction"], x["end"], x["quote"]) == (r["direction"], r["end"], "bid"))
                assert total == after["starts_outside_window"] - after["no_such_end"] - after["end_at_or_before_the_origin"]


def test_overlap_taken_out_holds_no_start_open_on_an_end_it_does_not_have(built):
    D, starts, _lines = built["20231002"]
    q = starts["rule-CL17"]
    R = E.read_ends(D, "rule-CL17", [D.tick_of(x["position"]) for x in q], [x["direction"] for x in q], q)
    for name in E.ENDS:
        for d in ("up", "down"):
            group = np.nonzero((R["direction"] == d) & ~R["inside"])[0]
            keep = E.not_overlapped(R["k"], R["end"][name], R["nothing"][name], group)
            open_to = -1
            for i in group.tolist():
                assert bool(keep[i]) == (R["k"][i] >= open_to), (name, d, i)
                if keep[i]:
                    j = int(R["end"][name][i])
                    assert not (R["nothing"][name][i] and j >= 0), (name, d, i)          # nothing under way, so no end may be named
                    open_to = j if j >= 0 else R["k"][i] if R["nothing"][name][i] else 2**62


def test_the_thirds_are_the_programs_own_rule(built):
    D, starts, _lines = built["20231002"]
    for n in (0, 1, 2, 5, 888):
        got = E.thirds_of(np.arange(n))
        assert [E.rcm.THIRDS[t] for t in got] == [E.rcm.third_of(p, n) for p in range(1, n + 1)]


def test_the_guard_moves_the_starts_and_keeps_their_number_and_their_like(built):
    D, starts, _lines = built["20231002"]
    k = np.array([D.tick_of(q["position"]) for q in starts["program"]], np.int64)
    direction = np.array([q["direction"] for q in starts["program"]], object)
    codes = E.like_codes(D)
    sets = E.moved_sets(D, "program", k, direction, codes)
    assert len(sets) == 1 + 3 * 3 + 1
    gap = lambda t: (D.price["ask"][t] - D.price["bid"][t]) // D.step
    for share in (1, 2, 3):
        moved, ways = sets[f"any ticks moved along by {share} of 4"]
        assert len(moved) == len(k) and (ways == direction).all() and (moved == (k + int(len(D.pos) * share / 4)) % len(D.pos)).all()
        like = sets[f"like ticks moved along by {share} of 4"][0]
        same = sets[f"like ticks with the same gap moved along by {share} of 4"][0]
        assert (D.act[like] == D.act[k]).all() and (D.act[same] == D.act[k]).all() and (codes[0][like] == codes[0][k]).all() and (gap(same) == gap(k)).all()
    others, ways = sets["every other trade of the same side"]
    assert not set(others.tolist()) & set(k.tolist())
    said = {way: {D.act_words[int(a)][1] for a in D.act[others[ways == way]]} for way in ("up", "down")}      # one side of the tape for each way, and not the same one
    assert len(said["up"]) == len(said["down"]) == 1 and said["up"] != said["down"], said


def test_the_programs_tape_speed_stands_both_ways_each_labelled_truly(built):
    later_want, figure_want, word_among_later, word_in_all = (26, 28, 33), (26, 28, 33), (3, 3, 5), (11, 11, 9)
    for day, (D, starts, lines) in built.items():
        i, L, q = BY_DAY[day], lines["program"], starts["program"]
        r = D.reads["line-20s"]
        later, figure_differs, among_later, in_all, strict = 0, 0, 0, 0, []
        for n, start in enumerate(q):
            k = D.tick_of(start["position"])
            last_of_nanosecond = int(np.searchsorted(r["at"], D.at[k], "right")) - 1        # H-16's read
            assert r["bought"][last_of_nanosecond] + r["sold"][last_of_nanosecond] == D.stored["speed"][n]
            at_tick = E.rcm.read_at_or_before_the_start(r["at"], r["pos"], int(D.at[k]), int(D.pos[k]))
            assert r["pos"][at_tick] <= D.pos[k]                                             # nothing after the start tick's position is read
            strict.append(r["bought"][at_tick] + r["sold"][at_tick])
            assert L["speed_figure_at_start_tick"][n] == strict[n]
            past = bool(r["at"][last_of_nanosecond] == D.at[k] and r["pos"][last_of_nanosecond] > D.pos[k])
            differ = L["speed_word_among_program_so_far"][n] != L[E.SPEED_STRICT][n]
            later += past
            figure_differs += strict[n] != D.stored["speed"][n]
            among_later += past and differ
            in_all += differ
        assert L[E.SPEED_STRICT] == cases.speed_so_far(L["direction"], strict)
        assert L[E.ST01_STRICT] == [f"{c} & {w}" for c, w in zip(L["cell_n03"], L[E.SPEED_STRICT])]
        assert (later, figure_differs, among_later, in_all) == (later_want[i], figure_want[i], word_among_later[i], word_in_all[i])
        for kind, cols in lines.items():
            if kind != "program":
                assert E.SPEED_STRICT not in cols and E.ST01_STRICT not in cols


@pytest.fixture(scope="module")
def at_tick(built, tmp_path_factory):
    out = tmp_path_factory.mktemp("at-tick")
    E.run("at-tick", E.DAYS, ROWS, E.T1, out)
    return out


def test_what_a_start_is_at_its_tick_is_what_the_rows_and_the_other_kinds_say(built, at_tick):
    for day, (D, starts, lines) in built.items():
        for kind in E.AT_TICK:
            L = pq.read_table(at_tick / f"ends-at-tick-{kind}-{day}.parquet").to_pylist()
            assert [r["start_position_on_tape"] for r in L] == [q["position"] for q in starts[kind]]
            assert not [c for c in L[0] if re.search(r"\bMARKS?\b|mark_", c, re.I)]
            where = {}
            for other in E.BESIDE:
                for q in starts.get(other, []):
                    k = D.tick_of(q["position"])
                    where.setdefault((other, "tick", k), set()).add(q["direction"])
                    where.setdefault((other, "event", int(D.event[k])), set()).add(q["direction"])
            held = {s: D.price[s] for s in cases.SIDES}
            for r in L:
                k = D.tick_of(r["start_position_on_tape"])
                for other in E.BESIDE:
                    if other != kind:
                        assert r[f"also_{other}_same_tick"] == E.beside_word(where.get((other, "tick", k)), r["direction"])
                        assert r[f"also_{other}_same_event"] == E.beside_word(where.get((other, "event", int(D.event[k]))), r["direction"])
                me = 1 if r["direction"] == "up" else -1
                for s, p in held.items():                       # the last step, found again by walking back from the tick
                    n = r[f"{s}_ticks_since_last_step"]
                    if n is None:
                        assert len(set(p[:k + 1].tolist()) - {E.NO_PRICE}) <= 1
                        continue
                    j = k - n
                    before = p[:j][p[:j] != E.NO_PRICE]
                    assert p[j] != before[-1] and set(p[j:k + 1].tolist()) - {E.NO_PRICE} == {int(p[j])}
                    assert r[f"{s}_way_of_last_step"] == ("with the trade" if (p[j] - before[-1]) * me > 0 else "against the trade")
                    assert r[f"{s}_tape_trades_since_last_step"] == int(((D.tape > D.pos[j]) & (D.tape <= D.pos[k])).sum())
                hit = r["quote_hit_by_the_rows_trade"]
                assert (hit == "no trade on the row") == (r["start_row_action"] != "T")
                if hit in cases.SIDES:
                    assert r["hit_quote_ticks_since_last_step"] == r[f"{hit}_ticks_since_last_step"]
                else:
                    assert r["hit_quote_ticks_since_last_step"] is None and r["other_quote_ticks_since_last_step"] is None


def test_the_split_groups_of_cl14_and_cl17_add_up_to_their_tables(built, at_tick):
    for kind in E.SPLIT:
        rows = list(csv.DictReader(open(at_tick / f"ends-at-tick-split-counts-{kind}.csv")))
        for day, (D, starts, _lines) in built.items():
            q = starts[kind]
            R = E.read_ends(D, kind, [D.tick_of(x["position"]) for x in q], [x["direction"] for x in q], q)
            whole, _long = E.table_rows(D, kind, R, E.ENDS)
            for by in ("the same tick", "the same event"):
                for r in whole:
                    parts = [x for x in rows if (x["trade_day"], x["direction"], x["end"], x["quote"], x["split_by"]) == (day, r["direction"], r["end"], r["quote"], by)]
                    assert [x["group"] for x in parts] == list(E.WITH_WORDS)
                    for column in ("starts", "inside_settlement_window", "starts_outside_window") + E.OUTCOMES:
                        assert sum(int(x[column]) for x in parts) == r[column], (day, kind, by, column)
    together = list(csv.DictReader(open(at_tick / "ends-at-tick-together.csv")))
    for r in together:
        for by in ("tick", "event"):
            assert sum(int(r[f"same_{by}_{w}"]) for w in ("same_direction", "both_directions", "other_direction", "no")) == int(r["starts_outside_window"])


CELL_KINDS = ("program", "rule-CL07", "rule-CL17", "rule-CX01")


@pytest.fixture(scope="module")
def cells(tmp_path_factory):
    out = tmp_path_factory.mktemp("cells")
    E.run("cells", E.DAYS, ROWS, E.T1, out, CELL_KINDS)
    return {kind: {what: pq.read_table(out / f"ends-cells-{what}-{kind}.parquet").to_pylist() for what in ("counts", "pairs", "would-take")} for kind in CELL_KINDS}


def test_every_bases_cells_add_up_to_the_tables_and_the_guards_tables(built, cells):
    day = "20231017"
    D, starts, _lines = built[day]
    codes = E.like_codes(D)
    for kind in CELL_KINDS:
        q = starts[kind]
        k = np.array([D.tick_of(x["position"]) for x in q], np.int64)
        direction = np.array([x["direction"] for x in q], object)
        sets = E.moved_sets(D, kind, k, direction, codes)
        assert {r["set"] for r in cells[kind]["counts"]} == set(sets)
        for set_name, (moved, ways) in sets.items():
            if not (set_name == "real" or set_name.endswith("by 1 of 4") or set_name.startswith("every other")):
                continue
            R = E.read_ends(D, kind, moved, ways, q if set_name == "real" else None)
            names = E.ends_of(kind) if set_name == "real" else E.ENDS
            whole, _long = E.table_rows(D, kind, R, names)
            mine = [r for r in cells[kind]["counts"] if r["trade_day"] == day and r["set"] == set_name]
            bases = {r["base"] for r in mine}
            assert len(bases) == (8 if kind == "program" else 7)
            added = collections.Counter()
            for r in mine:
                for quote in E.QUOTES:
                    for c in E.OUTCOMES:
                        added[r["base"], r["direction"], r["end"], quote, c] += r[f"{quote}_{c}"]
                        added[r["base"], r["direction"], r["end"], quote, "overlap_out_" + c] += r[f"overlap_out_{quote}_{c}"]
                for c in ("starts", "inside_settlement_window"):
                    added[r["base"], r["direction"], r["end"], "bid", c] += r[c]
            for base in bases:
                for w in whole:
                    for c in E.OUTCOMES + tuple("overlap_out_" + x for x in E.OUTCOMES) + (("starts", "inside_settlement_window") if w["quote"] == "bid" else ()):
                        assert added[base, w["direction"], w["end"], w["quote"], c] == w[c], (kind, set_name, base, w["end"], c)


def test_the_program_cells_counts_are_the_lines_counted_by_plain_hand(built, cells):
    columns = dict((base, column) for base, column in E.BASES if column)
    for day, (_D, _starts, lines) in built.items():
        L = lines["program"]
        for base, column in columns.items():
            for end in ("exit_state", "hump_end", "program_end"):
                want = collections.Counter()
                for i, d in enumerate(L["direction"]):
                    if L["start_tick_in_settlement_window"][i] == "no" and L[f"{end}_status"][i] == "after the origin" and L[f"{end}_bid_change"][i] != "":
                        v = L[f"{end}_bid_change"][i]
                        want[d, L[column][i], "with_the_trade" if v > 0 else "against_the_trade" if v < 0 else "no_change"] += 1
                got = collections.Counter()
                for r in cells["program"]["counts"]:
                    if (r["trade_day"], r["set"], r["base"], r["end"]) == (day, "real", base, end):
                        for c in ("with_the_trade", "no_change", "against_the_trade"):
                            if r[f"bid_{c}"]:
                                got[r["direction"], r["cell"], c] += r[f"bid_{c}"]
                assert got == want, (day, base, end)


def test_the_pairs_and_the_would_take_say_what_the_cells_say(cells):
    for kind in CELL_KINDS:
        by = {(r["set"], r["direction"], r["end"], r["base"], r["trade_day"], r["cell"]): r for r in cells[kind]["counts"]}
        first = {q: (f"{q}_with_the_trade", f"{q}_no_change", f"{q}_against_the_trade") for q in E.QUOTES}
        first.update({m: tuple(f"{m}_{w}_third" for w in E.rcm.THIRDS) for m in E.MEASURES})
        leans = {}
        for r in cells[kind]["pairs"]:
            for side, day in (("a", r["found_on"]), ("b", r["taken_on"])):
                c = by.get((r["set"], r["direction"], r["end"], r["base"], day, r["cell"]))
                want = (0, 0, 0) if c is None else tuple(c[x] for x in first[r["quantity"]])
                assert (r[f"{side}_first"], r[f"{side}_middle"], r[f"{side}_second"]) == want
            words = E.words_for(r["quantity"])
            lean = words[0] if r["a_first"] > r["a_second"] else words[1] if r["a_second"] > r["a_first"] else "none"
            assert r["lean_on_a"] == lean
            assert r["b_with_the_lean"] == {words[0]: r["b_first"], words[1]: r["b_second"], "none": 0}[lean]
            leans[r["set"], r["direction"], r["end"], r["base"], r["quantity"], r["cell"], r["found_on"]] = (lean, r["a_starts_outside_window"])
        for r in cells[kind]["would-take"]:
            if r["set"] != "real" or r["end"] not in ("exit_state", "hump_end"):
                continue
            key = (r["set"], r["direction"], r["end"], r["base"])
            others = r["lean_found_on"].split(" and ")
            floor = 1 if r["floor"] == cases.FLOORS[0] else 15
            words = E.words_for(r["quantity"])
            taken = with_ = 0
            for c in {k[5] for k in by if k[:4] == key}:
                on = [leans.get(key + (r["quantity"], c, x), ("none", 0)) for x in others]
                if on[0][0] != "none" and on[0][0] == on[1][0] and min(n for _l, n in on) >= floor:
                    b = by.get(key + (r["taken_on"], c))
                    if b is not None:
                        taken += b["starts_outside_window"]
                        with_ += b[first[r["quantity"]][0 if on[0][0] == words[0] else 2]]
            assert (r["starts_taken"], r["with_the_lean"]) == (taken, with_), (kind, key, r["taken_on"], r["quantity"], r["floor"])


def test_the_hump_under_way_at_the_origin_is_on_the_20_second_lines_side_on_the_origins_row(built):
    """Every start of every kind, three trade days. A hump named: the origin row's line stands on its side. None named: that row's line is at zero or has no read."""
    for day, (D, _starts, lines) in built.items():
        line = D.line["exhaustion_20s"]
        wrong = []
        for kind, L in lines.items():
            o = np.searchsorted(D.pos, L["origin_position_on_tape"])
            for t, hump, said, direction in zip(o.tolist(), L["hump_under_way_at_origin"], L["hump_end_side"], L["direction"]):
                v = line[t]
                if hump == "":
                    ok = said == "no hump under way" and (np.isnan(v) or v == 0)
                else:
                    me = 1 if direction == "up" else -1
                    ok = not np.isnan(v) and v != 0 and said == ("with the trade" if np.sign(v) == me else "against the trade")
                if not ok:
                    wrong.append((kind, int(D.pos[t]), hump, said, float(v)))
        assert not wrong, (day, len(wrong), wrong)


def test_the_speed_figure_is_the_size_traded_and_is_described_as_size(built):
    """The figure against the stored tape trades: the sided trades up to the start tick (a program start stands on a trade) received in the 20 seconds before it. It is their SIZE, not their number."""
    number_equals = (115, 106, 84)
    for day, (D, starts, lines) in built.items():
        t = pq.read_table(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape", "received_time_ns", "size", "side"])
        pos, at, size = (t.column(n).to_numpy() for n in t.column_names[:3])
        sided = np.array([v is not None for v in t.column("side").to_pylist()])
        L = lines["program"]
        as_size, as_number = 0, 0
        for n, start in enumerate(starts["program"]):
            k = D.tick_of(start["position"])
            in_span = sided & (pos <= D.pos[k]) & (at > D.at[k] - 20_000_000_000)
            as_size += int(size[in_span].sum()) == L["speed_figure_at_start_tick"][n]
            as_number += int(in_span.sum()) == L["speed_figure_at_start_tick"][n]
        assert (as_size, as_number) == (len(starts["program"]), number_equals[BY_DAY[day]])
    for kind, cols in built["20231002"][2].items():
        text = {r["column"]: r["what"] for r in E.column_rows(kind, list(cols))}["speed_figure_at_start_tick"]
        assert text.startswith("the size bought and sold in the last 20 seconds"), (kind, text)
    assert "size bought and sold" in E.readings.__doc__


def test_a_hump_begun_on_no_trade_that_was_over_says_that_a_trade_on_the_start_tick_may_have_ended_it(built):
    want = ((718, 49), (739, 52), (633, 44))
    for day, (D, starts, lines) in built.items():
        L = lines["hump-no-trade"]
        over = [(q, D.tick_of(q["position"])) for q, said in zip(starts["hump-no-trade"], L["hump_had_ended_before_the_start_tick"]) if said == "yes"]
        on_the_tick = sum(D.humps[q["hump"] - D.humps[0]["hump"]]["ended_on"] == cases.HUMP_ON_TRADE and int(D.hump_end[q["hump"] - D.humps[0]["hump"]]) == k for q, k in over)
        assert (len(over), on_the_tick) == want[BY_DAY[day]]
        text = {r["column"]: r["what"] for r in E.column_rows("hump-no-trade", list(L))}["hump_had_ended_before_the_start_tick"]
        assert "or was ended by the trade on the start tick itself" in text, text


def test_the_tables_read_first_says_what_no_such_end_holds_and_whose_hump_is_under_way(built):
    own, another, none = (1415, 1424, 1278), (393, 407, 339), (325, 332, 294)
    for day, (_D, starts, lines) in built.items():
        L, i = lines["hump-no-trade"], BY_DAY[day]
        named = [(h, q["hump"]) for h, q in zip(L["hump_under_way_at_origin"], starts["hump-no-trade"])]
        assert (sum(h == q for h, q in named), sum(h != "" and h != q for h, q in named), sum(h == "" for h, _q in named)) == (own[i], another[i], none[i])
    for part in ("tables", "guard"):
        text = " ".join((E.READ_FIRST.format(part=part) + E.READ_FIRST_PART[part]).split())
        assert "no_such_end holds both the starts with no hump or move under way and those whose end never comes on the trade day" in text, part
        assert "1415 | 1424 | 1278" in text and "393 | 407 | 339" in text and "325 | 332 | 294" in text, part


def test_a_kind_with_no_start_on_a_trade_day_still_gets_its_file_and_is_said(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "kinds_of", lambda D, t1, wanted=E.KINDS: {"rule-CX04": []})         # the run's own path with an empty list of starts: no row is made up
    E.run("starts", ("20231002",), ROWS, E.T1, tmp_path)
    t = pq.read_table(tmp_path / "ends-starts-rule-CX04-20231002.parquet")
    assert t.num_rows == 0 and {"rule", "rule_said", "direction", "start_position_on_tape", "exit_state_status"} <= set(t.column_names)
    assert "NO START: rule-CX04 has no start on 20231002" in (tmp_path / "ends-starts-READ-FIRST.txt").read_text()
    assert (tmp_path / "ends-starts-columns-rule-CX04.csv").is_file()


def test_every_column_has_the_same_type_in_every_file_of_the_starts(built, tmp_path):
    types = {}
    for day, (_D, _starts, lines) in built.items():
        for kind, cols in lines.items():
            path = tmp_path / f"{kind}-{day}.parquet"
            E.write_parquet(path, cols)
            for field in pq.read_schema(path):
                assert str(field.type) != "null", (kind, day, field.name)
                assert types.setdefault(field.name, str(field.type)) == str(field.type), (kind, day, field.name, str(field.type), types[field.name])


def test_every_number_written_in_the_source_is_a_unit_a_code_a_third_or_a_quarter():
    """A start, a hold or an exit a fixed count away (k + 200) would put a new number here."""
    found = {n.value for n in ast.walk(ast.parse(inspect.getsource(E))) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert found <= {0, 1, 2, 3, 4, 5, 6, 10, 62, 100, 1000.0, 1000000000.0}, sorted(found)          # 10**6 and 2**62: "no gap" and "open for ever"; 1000 and 1e9: nanoseconds to micro and seconds


def test_no_guard_tables_column_name_carries_a_fixed_mark(built):
    D, starts, _lines = built["20231002"]
    q = starts["rule-CL17"]
    k = np.array([D.tick_of(x["position"]) for x in q], np.int64)
    direction = np.array([x["direction"] for x in q], object)
    for moved, ways in E.moved_sets(D, "rule-CL17", k, direction, E.like_codes(D)).values():
        for rows in E.table_rows(D, "rule-CL17", E.read_ends(D, "rule-CL17", moved, ways), E.ENDS):
            assert not [n for n in rows[0] if re.search(r"\bMARKS?\b|mark_|from200|from_50|_at_200\b", n, re.I)]


def test_the_move_and_the_hump_under_way_are_the_ones_the_stored_files_give_and_none_means_none(built):
    """Every start of every kind, found again from the stored moves and humps by plain search, not by the program's own arrays."""
    kinds_of_move = {"leg_end": "trade leg", "bid_run_end": "run of the best bid", "ask_run_end": "run of the best ask"}
    for day, (D, starts, lines) in built.items():
        placed = pq.read_table(E.Path(E.T1) / "afterwards" / f"research-humps-on-the-tape-{day}.parquet", columns=["ended_place_on_the_tape"]).column(0).to_pylist()
        begin_place = np.array([h["began_position"] if h["began_on"] == cases.HUMP_ON_TRADE else D.pos[np.searchsorted(D.at, h["began_received_ns"])] for h in D.humps])
        over_place = np.array([2**62 if h["ended_received_ns"] is None else p if h["ended_on"] == cases.HUMP_ON_TRADE else D.pos[min(np.searchsorted(D.at, h["ended_received_ns"]), len(D.pos) - 1)]
                               for h, p in zip(D.humps, placed)])
        moves = {full: sorted((r["first_step_position"], 2**62 if r["end_position"] is None else r["end_position"], n) for n, r in enumerate(D.moves) if r["move"] == full) for full in kinds_of_move.values()}
        for kind, L in lines.items():
            origin = np.array(L["origin_position_on_tape"])
            h = np.searchsorted(begin_place, origin, "right") - 1
            want = [D.humps[j]["hump"] if j >= 0 and origin[n] < over_place[j] else "" for n, j in enumerate(h.tolist())]
            assert L["hump_under_way_at_origin"] == want, (day, kind)
            for name, full in kinds_of_move.items():
                first = np.array([m[0] for m in moves[full]])
                j = np.searchsorted(first, origin, "right") - 1
                own = {q["move_number"] for q in starts[kind] if "move_number" in q and q.get("move_kind") == full}
                for n, (x, said) in enumerate(zip(j.tolist(), L[f"{name}_move_number"])):
                    if starts[kind][n].get("move_kind") == full:
                        assert said == starts[kind][n]["move_number"], (day, kind, name, n)
                    else:
                        under = moves[full][x][2] if x >= 0 and origin[n] < moves[full][x][1] else ""
                        assert said == under, (day, kind, name, n)


def test_the_guard_moves_every_kind_tried_on_every_trade_day_off_its_real_ticks(built):
    for _day, (D, starts, _lines) in built.items():
        codes = E.like_codes(D)
        for kind in ("program", "leg-second-step", "rule-CL17"):
            k = np.array([D.tick_of(q["position"]) for q in starts[kind]], np.int64)
            direction = np.array([q["direction"] for q in starts[kind]], object)
            for name, (moved, ways) in E.moved_sets(D, kind, k, direction, codes).items():
                if name.startswith("any ticks") or name.startswith("like ticks moved"):
                    assert len(moved) == len(k) and (ways == direction).all() and (moved != k).all(), (kind, name)


def test_the_furthest_the_lengths_the_gap_the_size_at_the_origin_and_the_programs_end_from_the_stored_rows(built):
    """Four program starts of each trade day (the first two of each direction whose exit state and program's end both stand after the origin), worked out from the rows gate read here."""
    from root import tape
    for day, (D, starts, lines) in built.items():
        gate = tape.rows_for_calculations(ROWS / day, cases.rc.parse_trade_day(day), ["received_time_ns", "best_bid", "best_ask", "best_bid_size", "best_ask_size", "exchange_event"])
        rows = [(p, *v) for p, v in gate]
        place = {r[0]: n for n, r in enumerate(rows)}
        tape_trades = pq.read_table(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape"]).column(0).to_pylist()
        program = pq.read_table(ROWS / day / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet", columns=["end_position_on_tape", "end_received_ns"]).to_pylist()
        L = lines["program"]
        chosen = [n for d in ("up", "down") for n in [i for i, x in enumerate(L["direction"]) if x == d and L["exit_state_status"][i] == L["program_end_status"][i] == "after the origin"][:2]]
        for n in chosen:
            me = 1 if L["direction"][n] == "up" else -1
            k = place[starts["program"][n]["position"]]
            o = place[L["origin_position_on_tape"][n]]
            for where, t in (("start_tick", k), ("origin", o)):
                assert L[f"gap_in_price_steps_at_{where}"][n] == (rows[t][3] - rows[t][2]) // D.step
            assert L["size_at_origin"][n] == cases.size_word("buy" if me > 0 else "sell", rows[o][4], rows[o][5])
            own_end = program[starts["program"][n]["program_row"]]
            want_end = own_end["end_position_on_tape"]
            if want_end is None:
                want_end = [r[0] for r in rows if r[1] <= own_end["end_received_ns"]][-1]
            assert L["program_end_position_on_tape"][n] <= want_end < rows[place[L["program_end_position_on_tape"][n]] + 1][0]
            for end in ("exit_state", "program_end"):
                j = place[L[f"{end}_position_on_tape"][n]]
                assert L[f"{end}_ticks"][n] == j - o
                assert L[f"{end}_seconds"][n] == (rows[j][1] - rows[o][1]) / 1e9
                assert L[f"{end}_tape_trades"][n] == sum(rows[o][0] <= p <= rows[j][0] for p in tape_trades)
                for side, column in (("bid", 2), ("ask", 3)):
                    path = [(rows[t][column] - rows[o][column]) * me // D.step for t in range(o, j + 1) if rows[t][column] != E.NO_PRICE]
                    assert (L[f"{end}_{side}_furthest_with"][n], L[f"{end}_{side}_furthest_against"][n], L[f"{end}_{side}_change"][n]) == (max(0, max(path)), max(0, -min(path)), path[-1])
