"""research_cases (ticket 48, run 966) against the real stored files of the three research trade days."""
import collections
import csv
import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_cases as rcs
from tools.decider import research_combine as rc

ROWS = Path("/home/user/out/rows")
DAYS = rcs.DAYS
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "combine").is_dir() for d in DAYS), reason="the daily files of the three trade days are not unpacked here")

# the counts the one research file states (ST-01, N-17), by trade day
ST01_TICKS_UNEXPLAINED = {"20231002": (115, 115), "20231003": (127, 108), "20231017": (95, 99)}
ST03_UNEXPLAINED = {"ticks": (208, 230, 115), "trades": (86, 106, 101), "seconds": (417, 409, 353)}
ST02_PROGRAM = {"20231002": (285, 466), "20231003": (288, 502), "20231017": (262, 446)}
N03_LINES_BY_TICKS = {"20231002": 524, "20231003": 428, "20231017": 463}
ST02_QUOTE_STORED = {"20231002": 284, "20231003": 308, "20231017": 248}
TRADES = {"20231002": 1794, "20231003": 1895, "20231017": 1672}


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    folder = tmp_path_factory.mktemp("cases")
    rcs.part_a(DAYS, ROWS, folder)
    return folder


@pytest.fixture(scope="module")
def lines(out):
    return {d: read(out / f"research-cases-{d}.csv") for d in DAYS}


def test_one_line_for_every_historic_trade_once(lines):
    for d in DAYS:
        assert len(lines[d]) == TRADES[d]
        assert len({r["trade"] for r in lines[d]}) == TRADES[d]


def test_the_cases_are_the_stored_counts(lines):
    for i, d in enumerate(DAYS):
        L = lines[d]
        got = tuple(sum(1 for r in L if r["st01_ticks_place"] == rcs.UNEXPLAINED and r["direction"] == dr) for dr in ("up", "down"))
        assert got == ST01_TICKS_UNEXPLAINED[d]
        for m, want in ST03_UNEXPLAINED.items():
            assert sum(1 for r in L if r[f"st03_{m}_place"] == rcs.UNEXPLAINED) == want[i]
        assert sum(1 for r in L if r["n03_ticks_place"] in (rcs.UNEXPLAINED, rcs.MOVED)) == N03_LINES_BY_TICKS[d]
        up = [r for r in L if r["direction"] == "up" and r["st02_program_word"] != rcs.NO_PLACE]
        assert (sum(1 for r in up if r["st02_program_word"] == rcs.RIGHT), len(up)) == ST02_PROGRAM[d]


def test_the_unexplained_counts_are_the_stored_receipts(lines):
    for d in DAYS:
        for name, tag in rcs.ST_TAGS.items():
            receipt = json.loads((ROWS / d / "afterwards" / "combine" / f"research-combine-RECEIPT-{tag}-{d}.json").read_text())
            for m, _k in rc.MEASURES:
                for dr in ("up", "down"):
                    got = sum(1 for r in lines[d] if r["direction"] == dr and r[f"{name}_{m}_place"] == rcs.UNEXPLAINED)
                    assert got == receipt["unexplained_after_the_best_second_piece"][m][dr]


def test_a_trade_in_the_middle_third_is_never_an_exception(lines):
    for d in DAYS:
        for r in lines[d]:
            for m, col in (("ticks", "third_by_ticks"), ("trades", "third_by_tape_trades"), ("seconds", "third_by_seconds")):
                for name in ("n03", "st01", "st03"):
                    assert (r[f"{name}_{m}_place"] == rcs.MIDDLE) == (r[col] == "middle")


def test_the_quote_column_is_the_stored_marks_and_the_difference_is_written(out, lines):
    for d in DAYS:
        up = [r for r in lines[d] if r["direction"] == "up" and r["st02_quote_word"] != rcs.NO_PLACE]
        assert (sum(1 for r in up if r["st02_quote_word"] == rcs.RIGHT), len(up)) == (ST02_QUOTE_STORED[d], ST02_PROGRAM[d][1])
        assert {r["st02_quote_word"] for r in lines[d]} <= {rcs.RIGHT, rcs.WRONG, rcs.NO_PLACE, rcs.TIE, rcs.NO_RESULT}
    rows = read(out / "research-cases-st02-quote-differs.csv")
    ups = {r["trade_day"]: (int(r["entry_right"]), int(r["stored_marks_right"])) for r in rows if r["direction"] == "up"}
    assert ups == {d: (rcs.QUOTE_ENTRY[d], ST02_QUOTE_STORED[d]) for d in DAYS}
    read_first = (out / "research-cases-READ-FIRST.txt").read_text()
    assert "BASE OF TWO" in read_first and "OF THE UPS" in read_first


def test_together_counts_every_trade_once(out, lines):
    rows = read(out / "research-cases-together.csv")
    for res in ("program", "quote"):
        for d in DAYS:
            for m, _k in rc.MEASURES:
                for dr in ("up", "down", "both directions"):
                    mine = [r for r in rows if (r["trade_day"], r["st02_result"], r["length_measure"], r["direction"]) == (d, res, m, dr)]
                    want = sum(1 for r in lines[d] if dr == "both directions" or r["direction"] == dr)
                    assert sum(int(r["trades"]) for r in mine) == want
        one = {r["a_case_of"]: int(r["trades"]) for r in rows
               if (r["trade_day"], r["st02_result"], r["length_measure"], r["direction"], r["st02_at_200_ticks"]) == (DAYS[0], res, "ticks", "both directions", "has a place")}
        hand = collections.Counter(rcs.cases_of(r["st01_ticks_place"], r[f"st02_{res}_word"], r["st03_ticks_place"]) for r in lines[DAYS[0]] if r[f"st02_{res}_word"] != rcs.NO_PLACE)
        assert all(one[w] == hand[w] for w in rcs.WHICH)


def test_every_column_says_when_it_is_known(out, lines):
    known = {r["column"]: r["known"] for r in read(out / "research-cases-columns.csv")}
    assert set(known) == set(lines[DAYS[0]][0])
    for col, k in known.items():
        if col.endswith(("_place", "_lean", "_result", "_word", "_leans_to", "_best_second_piece")) or col.startswith(("length_", "third_")) or col == "kind_of_ending":
            assert k.startswith("only afterwards"), col
    assert known["st01_ticks_cell"].startswith("only afterwards")
    assert known["st03_ticks_cell"] == "at the tick before the start"


def test_the_start_positions_of_the_stacks_sources_are_the_same(lines):
    for d in DAYS:
        pre = {r["trade"]: r["onset_position_on_tape"] for r in rcs.prebirth_lines(ROWS, d)}
        assert pre == {r["trade"]: r["onset_position_on_tape"] for r in lines[d]}


def test_the_test_trade_day_is_refused(tmp_path):
    for day in ("20231018", "2023-10-18"):
        with pytest.raises(checks.CheckFailed, match="refused"):
            rcs.part_a([day], ROWS, tmp_path / "x")
        with pytest.raises(checks.CheckFailed, match="refused"):
            rcs.stored_pieces(ROWS, day)
    assert not (tmp_path / "x").exists()


def test_nothing_is_written_inside_the_daily_files(tmp_path):
    with pytest.raises(checks.CheckFailed, match="inside"):
        rcs.part_a(DAYS, ROWS, ROWS / "20231002" / "x")


# -------------------------------------------------------------------------------------------------------------------- Part B
LAYERS = Path("/home/user/out/layers/L1")
partb = pytest.mark.skipif(not (LAYERS / f"research-layers-{DAYS[0]}.parquet").is_file(), reason="the L1 layers are not on this machine")


@pytest.fixture(scope="module")
def n03_part(tmp_path_factory):
    folder = tmp_path_factory.mktemp("b-n03")
    receipt = rcs.part_b(ROWS, LAYERS, folder, stacks=("n03",), measures=("ticks",), slides=1)
    return folder, receipt


@pytest.fixture(scope="module")
def built():
    L = rcs.Layers(ROWS, LAYERS)
    return L, rcs.real_pops(ROWS, L)


@partb
def test_partb_the_cases_in_the_groups_are_part_as_cases(n03_part, lines):
    folder, receipt = n03_part
    groups = read(folder / "research-cases-groups.csv")
    assert receipt["value_lines"] == len(read(folder / "research-cases-values.csv"))
    assert receipt["lines"]["research-cases-layers-n03-ticks.parquet"] == len(groups) * receipt["value_lines"]
    for d in DAYS:
        want = sum(1 for r in lines[d] if r["n03_ticks_place"] == rcs.UNEXPLAINED)
        for level in ("base cell", "kind of case"):
            assert sum(int(g[f"trades_case_{d}"]) for g in groups if g["level"] == level) == want
        for pop, word in (("explained", rcs.MOVED), ("other", rcs.MIDDLE)):
            have = sum(1 for r in lines[d] if r["n03_ticks_place"] == word or pop == "other" and r["n03_ticks_place"] == rcs.NO_LEAN)
            assert sum(int(g[f"trades_{pop}_{d}"]) for g in groups if g["level"] == "base cell") == have


@partb
def test_partb_a_value_line_is_the_hand_count_of_the_layers_column(n03_part, lines):
    folder, _r = n03_part
    groups = read(folder / "research-cases-groups.csv")
    values = read(folder / "research-cases-values.csv")
    reading = "calc-quote_runs.bid_run_direction | at the tick"
    g = next(g for g in groups if g["level"] == "base cell" and g["direction"] == "up" and g["key"] == "other & other")
    t = pq.read_table(folder / "research-cases-layers-n03-ticks.parquet", filters=[("group_id", "=", int(g["group_id"]))]).to_pydict()
    d = DAYS[0]
    wide = pq.read_table(LAYERS / f"research-layers-{d}.parquet", columns=["trade", reading]).to_pydict()
    at = dict(zip(wide["trade"], wide[reading]))
    cases = [int(r["trade"]) for r in lines[d] if r["direction"] == "up" and r["n03_ticks_cell"] == "other & other" and r["n03_ticks_place"] == rcs.UNEXPLAINED]
    assert cases
    seen = 0
    for v in values:
        if v["reading"] == reading:
            n = sum(1 for x in cases if str(at[x]) == v["value"])
            assert t[f"n_case_{d}"][int(v["value_id"])] == n
            seen += n
    assert seen == len(cases)


@partb
def test_partb_the_slid_counts_stand_beside_the_real_ones(n03_part):
    folder, _r = n03_part
    rows = read(folder / "research-cases-counts.csv")
    assert {r["slide"] for r in rows} == {"0", "1"}
    key = lambda r: tuple(r[k] for k in ("stack", "length_measure", "level", "direction", "key", "comparison", "reading_class", "day_or_pair"))
    real = {key(r): r for r in rows if r["slide"] == "0"}
    slid = {key(r): r for r in rows if r["slide"] == "1"}
    assert set(real) == set(slid)
    assert any(real[k]["value_lines_coded_1"] != slid[k]["value_lines_coded_1"] for k in real)
    per_line = collections.Counter(sum(int(r[f"value_lines_coded_{v}"]) for v in (1, -1, 0, 9, 7)) for r in real.values())
    assert len(per_line) <= 2                                  # the two reading classes: the same number of lines in every group, comparison and day or pair


@partb
def test_partb_real_thirds_give_back_the_stored_lists(built):
    L, pops = built
    thirds = {d: L.days[d].thirds for d in DAYS}
    for d in DAYS:
        pieces = rcs.stored_pieces(ROWS, d)
        parts = json.loads((ROWS / d / "afterwards" / "combine" / f"research-combine-RECEIPT-{rcs.ST_TAGS['st01']}-{d}.json").read_text())["base_parts"]
        got = rcs.combine_pops(pieces, parts, thirds[d])
        for m, _k in rc.MEASURES:
            assert got[m][2] == pops["st01"][d][m][2]
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        got = rcs.st03_pops(L.days, thirds, scratch)
    for d in DAYS:
        for m, _k in rc.MEASURES:
            assert got[d][m][2] == pops["st03"][d][m][2]


@partb
def test_partb_the_st02_results_and_the_stack_pieces(built):
    L, pops = built
    for d in DAYS:
        up = L.days[d].direction == "up"
        for name, want in (("program", ST02_PROGRAM[d][0]), ("quote", ST02_QUOTE_STORED[d])):
            said = pops["st02" + name][d]["at 200 ticks"][2]
            assert sum(1 for i, p in enumerate(said) if up[i] and p == rcs.WITH) == want
    line = next(i for i, x in enumerate(L.lines) if x[0] == "span last_20s | tape trades")
    assert L.classes("st01")[line] == rcs.CLASS_PIECE
    assert L.classes("n03")[line] != rcs.CLASS_PIECE
    assert all(k for k in L.known.values())
    assert set(L.known) == set(L.R.names)


@partb
def test_partb_up_against_down_is_made_among_the_cases(tmp_path, lines):
    rcs.part_b(ROWS, LAYERS, tmp_path, stacks=("st03",), slides=0)
    values = read(tmp_path / "research-cases-values.csv")
    for m, _k in rc.MEASURES:
        t = pq.read_table(tmp_path / f"research-cases-updown-{m}.parquet").to_pydict()
        assert len(t["value_id"]) == len(values)
        for d in DAYS:
            for dr in ("up", "down"):
                want = sum(1 for r in lines[d] if r["direction"] == dr and r[f"st03_{m}_place"] == rcs.UNEXPLAINED)
                assert t[f"trades_case_{dr}_{d}"][0] == want


@partb
def test_partb_refuses_the_test_trade_day(tmp_path):
    with pytest.raises(checks.CheckFailed):
        rcs.Layers(ROWS, LAYERS, days=("20231002", "20231003", "20231018"))
    with pytest.raises(checks.CheckFailed, match="refused"):
        rcs.st02_pops(ROWS, "20231018", [])
    with pytest.raises(checks.CheckFailed, match="inside"):
        rcs.part_b(ROWS, LAYERS, ROWS / "20231002" / "x")


# -------------------------------------------------------------------------------------------------------------------- the plan's table
@pytest.fixture(scope="module")
def plan_out(tmp_path_factory):
    folder = tmp_path_factory.mktemp("plan")
    rcs.plan(DAYS, ROWS, folder)
    return read(folder / "research-cases-plan-cells.csv"), read(folder / "research-cases-plan-would-take.csv"), read(folder / "research-cases-plan-tape-speed.csv")


def base_csv(day, stack):
    if stack == "st03":
        rows = read(ROWS / day / "afterwards" / "prebirth-combine" / "research-prebirth-combine-base.csv")
        return {(m, r["direction"], r["base_value"]): ([int(r[w]) for w in rc.THIRDS], r["lean"]) for r in rows if r["trade_day"] == day for m in [r["length_measure"]]}
    rows = read(ROWS / day / "afterwards" / "combine" / f"research-combine-base-{rcs.ST_TAGS[stack]}-{day}.csv")
    return {(m, r["direction"], r["base_value"]): ([int(r[f"{w}_{m if m != 'trades' else 'trades'}"]) for w in rc.THIRDS], r[f"lean_{m}"]) for r in rows for m, _k in rc.MEASURES}


LABEL = {base: label for label, base in rcs.PLAN_BASES}


def test_plan_counts_and_leans_equal_the_stored_base_files(plan_out):
    cells = plan_out[0]
    for stack, base in (("n03", "n03"), ("st01", "st01stored"), ("st03", "st03")):
        stored = {d: base_csv(d, stack) for d in DAYS}
        seen = 0
        for r in cells:
            if r["base"] != LABEL[base]:
                continue
            for day, names in ((r["taken_on"], ("b_first", "b_middle_or_no_result", "b_second")), (r["found_on"], ("a_first", "a_middle_or_no_result", "a_second"))):
                key = (r["length_measure"], r["direction"], r["cell"])
                want = stored[day].get(key, ([0, 0, 0], "none"))
                assert [int(r[n]) for n in names] == want[0], (day, key)
                seen += 1
            assert r["lean_on_a"] == stored[r["found_on"]].get((r["length_measure"], r["direction"], r["cell"]), ([], "none"))[1]
        assert seen


def test_plan_counts_equal_the_stored_six_pair_files(plan_out):
    cells = plan_out[0]
    for stack, base in (("n03", "n03"), ("st01", "st01stored")):
        for a, b in [(a, b) for a in DAYS for b in DAYS if a != b]:
            laid = read(ROWS / b / "afterwards" / "combine" / f"research-combine-laid-{rcs.ST_TAGS[stack]}-from-{a}-on-{b}.csv")
            sums = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
            for r in laid:
                got = sums[(r["length_measure"], r["direction"], r["base_value"], r["block"], r["reading"])]
                for i, n in enumerate(json.loads(r["found_counts"]) + json.loads(r["here_counts"])):
                    got[i] += n
            most = {}
            for key, got in sums.items():
                most[key[:3]] = [max(x, y) for x, y in zip(most.get(key[:3], [0] * 6), got)]
            mine = {(r["length_measure"], r["direction"], r["cell"]): [int(r[n]) for n in ("a_first", "a_middle_or_no_result", "a_second", "b_first", "b_middle_or_no_result", "b_second")]
                    for r in cells if r["base"] == LABEL[base] and (r["found_on"], r["taken_on"]) == (a, b)}
            assert most and all(mine[key] == got for key, got in most.items() if sum(got[:3]))


def test_plan_st02_cells_equal_the_stored_takes(plan_out):
    cells = plan_out[0]
    for b in DAYS:
        takes = json.loads((ROWS / b / "afterwards" / "combine" / f"research-combine-take-{b}.json").read_text())["takes"]
        for name, key in (("st02program", rc.PROGRAM_RESULT), ("st02quote", rc.QUOTE_RESULT)):
            for t in (t for t in takes if t["mark"] == 200 and t["base_text"] == "dipole & bid run" and t["result"] == key):
                want = {f"{c[0]} & {c[1]}": (c[2], c[3]) for c in t["depths"][0]["cells"]}
                mine = {r["cell"]: (int(r["b_first"]), int(r["b_second"])) for r in cells
                        if r["base"] == LABEL[name] and r["taken_on"] == b and r["direction"] == t["direction"] and int(r["b_trades"])}
                assert mine == want


def test_plan_tape_speed_so_far_uses_no_later_trade(plan_out):
    for d in DAYS:
        pieces = rcs.stored_pieces(ROWS, d)
        direction, speed = list(pieces["direction"]), list(pieces[rc.TAPE_SPEED + rc.FIGURE])
        words = rcs.speed_so_far(direction, speed)
        assert rcs.speed_so_far(direction[:500], speed[:500]) == words[:500]
        for dr in ("up", "down"):
            last = max(i for i in range(len(words)) if direction[i] == dr)
            assert words[last] == pieces[rc.TAPE_SPEED][last]
            row = next(r for r in plan_out[2] if r["trade_day"] == d and r["direction"] == dr)
            assert int(row["trades_whose_word_and_so_cell_differ"]) == sum(direction[i] == dr and words[i] != pieces[rc.TAPE_SPEED][i] for i in range(len(words)))


def test_plan_would_take_is_the_cells_that_lean_the_same_way_on_both_other_days(plan_out, lines):
    cells, small, _s = plan_out
    for row in small:
        b, others = row["taken_on"], row["lean_found_on"].split(" and ")
        assert b not in others and len(others) == 2
        leans = collections.defaultdict(dict)
        for r in cells:
            if (r["taken_on"], r["base"], r["direction"], r["length_measure"]) == (b, row["base"], row["direction"], row["length_measure"]):
                leans[r["cell"]][r["found_on"]] = (r["lean_on_a"], int(r["a_first"]) + int(r["a_middle_or_no_result"]) + int(r["a_second"]), r)
        floor = 1 if row["floor"] == rcs.FLOORS[0] else rcs.PLAN_FLOOR
        taken = [by for by in leans.values() if len(by) == 2 and by[others[0]][0] == by[others[1]][0] != "none" and min(by[x][1] for x in others) >= floor]
        assert int(row["trades_taken"]) == sum(int(by[others[0]][2]["b_trades"]) for by in taken)
        assert int(row["with_the_lean"]) == sum(int(by[others[0]][2]["b_with_a_lean"]) for by in taken)
        assert int(row["against_the_lean"]) == sum(int(by[others[0]][2]["b_against_a_lean"]) for by in taken)
        assert int(row["trades_taken"]) + int(row["trades_skipped"]) + int(row["trades_with_no_place_at_the_mark"]) == sum(1 for r in lines[b] if r["direction"] == row["direction"])


def test_plan_refuses_the_test_trade_day(tmp_path):
    with pytest.raises(checks.CheckFailed, match="refused"):
        rcs.plan(("20231002", "20231003", "20231018"), ROWS, tmp_path)


# -------------------------------------------------------------------------------------------------------------------- the result in price
import numpy as np                                                    # noqa: E402

T1 = Path("/home/user/out/start/T1")
DAY = DAYS[0]


@pytest.fixture(scope="module")
def ticks():
    return rcs.DayTicks(ROWS, DAY)


@pytest.fixture(scope="module")
def priced(ticks):
    return rcs.price_day(ROWS, DAY, ticks)


@pytest.fixture(scope="module")
def stored_rows():
    """The day's best quote read straight from the stored rows, by position (not through the gate)."""
    t = [pq.read_table(f, columns=["position_on_tape", "best_bid", "best_ask"]) for f in sorted((ROWS / DAY).glob(f"rows-{DAY}-part*.parquet"))]
    return tuple(np.concatenate([x.column(c).to_numpy() for x in t]) for c in range(3))


def test_price_marks_are_the_stored_marks_ticks(priced):
    marks = rcs.marks_table(ROWS, DAY)
    by = {r["trade"]: r for r in priced}
    seen = 0
    for t, m, pos, start, end in zip(marks["trade"], marks["mark"], marks["mark_position_on_tape"], marks["start_row"], marks["end_row"]):
        assert by[t][f"mark_{m}_position_on_tape"] == pos
        assert by[t]["program_end_ticks"] == end - start
        seen += 1
    assert seen > 3000


def test_price_change_is_the_change_of_the_stored_best_quote(priced, stored_rows):
    pos, bid, ask = stored_rows
    for r in priced[::37]:
        me = 1 if r["direction"] == "up" else -1
        for name in ("mark_200", "exit_state", "hold_state_ends", "program_end"):
            if r[f"{name}_position_on_tape"] == "":
                continue
            a, b = np.searchsorted(pos, [r["start_position_on_tape"], r[f"{name}_position_on_tape"]])
            for s, p in (("bid", bid), ("ask", ask)):
                assert r[f"{name}_{s}_change"] == (p[b] - p[a]) * me // r["price_step"]
                path = p[a:b + 1]
                path = path[(path > 0) & (path != rcs.NO_PRICE)]
                assert r[f"{name}_{s}_furthest_with"] >= max(r[f"{name}_{s}_change"], 0)
                assert r[f"{name}_{s}_furthest_against"] >= max(-r[f"{name}_{s}_change"], 0)
    assert priced[0]["price_step"] == 1000000                         # a thousandth, in the stored prices' billionths


def test_price_exit_state_at_200_ticks_is_the_stored_count(ticks, priced):
    """H-07 / X-04: the line against with the dipole with, at the 200th tick of the ups still open: 19 ended and 9 went on (2023-10-02)."""
    marks = rcs.marks_table(ROWS, DAY)
    idx = set(ticks.state["up"]["exit"].tolist())
    n = sum(1 for p, m, d in zip(marks["mark_position_on_tape"], marks["mark"], marks["direction"]) if m == 200 and d == "up" and int(np.searchsorted(ticks.pos, p)) in idx)
    assert n == 19 + 9
    for r in priced[:300]:
        if r["exit_state_ticks"] != "":
            k = int(np.searchsorted(ticks.pos, r["start_position_on_tape"]))
            state = ticks.state[r["direction"]]["exit"]
            assert state[(state > k) & (state <= k + r["exit_state_ticks"])].tolist() == [k + r["exit_state_ticks"]]


def test_price_cells_are_the_plan_cells(priced, lines):
    by = {int(r["trade"]): r for r in lines[DAY]}
    for r in priced:
        assert r["cell_n03"] == by[r["trade"]]["n03_ticks_cell"]


def test_price_tables_by_hand_and_the_slides_keep_the_totals(priced):
    values = np.array([-1 if r["mark_200_bid_change"] == "" else rcs.size_bucket(r["mark_200_bid_change"]) for r in priced])
    directions = np.array([r["direction"] for r in priced], object)
    moved = rcs.slid(values, directions, 0.5)
    for d in ("up", "down"):
        assert sorted(moved[directions == d]) == sorted(values[directions == d])
        assert ((moved >= 0) == (values >= 0)).all()
    assert (moved != values).any()
    data = {d: rcs.compact(rcs.price_day(ROWS, d), rcs.PRICE_BASES, rcs.exits_of_program) for d in DAYS}
    large, small = rcs.price_tables(data)
    label = dict((b, l) for l, b in rcs.PRICE_BASES)["n03"]
    row = next(r for r in large if (r["found_on"], r["taken_on"], r["base"], r["direction"], r["exit"], r["cell"]) == (DAYS[1], DAY, label, "up", "mark_200", "other & other"))
    mine = [r["mark_200_bid_change"] for r in priced if r["direction"] == "up" and r["cell_n03"] == "other & other" and r["mark_200_bid_change"] != ""]
    assert (row["bid_b_with"], row["bid_b_not_at_all"], row["bid_b_against"]) == (sum(v > 0 for v in mine), sum(v == 0 for v in mine), sum(v < 0 for v in mine))
    assert row["lean_known_in_time"] == "no"
    assert {r["lean_known_in_time"] for r in small if r["taken_on"] == DAYS[2]} == {"yes"}
    for r in small:
        assert r["with_the_lean"] + r["not_at_all"] + r["against_the_lean"] + r["no_exit_tick_or_quote"] == r["trades_taken"]


@pytest.mark.skipif(not T1.is_dir(), reason="the START run T1 is not on this machine")
def test_other_kinds_of_start(ticks, stored_rows):
    pos, bid, _ask = stored_rows
    first, second = rcs.move_starts(ROWS, T1, DAY, ticks)
    assert len(first) == 33131 and len(second) == 2856 + 2734 + 2240
    humps = rcs.hump_starts(ROWS, DAY)
    assert len(humps) == 2326
    rules = rcs.rule_starts(ROWS, DAY)
    assert len(rules) == 32
    cover = {r["rule"]: int(r["fires"]) for r in read(ROWS / DAY / "afterwards" / "rules-coverage" / f"research-rules-coverage-{DAY}.csv")}
    for rule, starts in rules.items():
        assert len(starts) - sum(q["rule_said"] == "buy+sell" for q in starts) // 2 == cover[rule]
    made = rcs.start_lines(DAY, ticks, "hump-start", humps[::50])
    for r in made:
        me = 1 if r["direction"] == "up" else -1
        a = np.searchsorted(pos, r["start_position_on_tape"])
        if r["mark_100_position_on_tape"] != "":
            b = np.searchsorted(pos, r["mark_100_position_on_tape"])
            assert r["mark_100_bid_change"] == (bid[b] - bid[a]) * me // r["price_step"]
        assert not any(c.startswith("program_end") for c in r)


def test_price_refuses_the_test_trade_day(tmp_path):
    for go in (lambda: rcs.price(("20231018",), ROWS, tmp_path), lambda: rcs.DayTicks(ROWS, "20231018"),
               lambda: rcs.price_starts(("20231018",), ROWS, T1, tmp_path, ["hump-start"]), lambda: rcs.hump_starts(ROWS, "20231018"),
               lambda: rcs.rule_starts(ROWS, "20231018"), lambda: rcs.move_starts(ROWS, T1, "20231018", None)):
        with pytest.raises(checks.CheckFailed, match="refused"):
            go()
