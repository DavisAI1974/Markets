"""Checks of tools/decider/research_combine.py on the REAL stored tables of trade days 2023-10-02 and 2023-10-17 (no made-up
data): the daily files at /home/user/out/rows/<day>, the exhaustion-shapes table at /home/user/out/exhaustion-shapes/<day>.
A check is skipped, with its reason, where they are not on the machine.
"""
import csv
import gzip
import json
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_combine as rc

BASE = Path(os.environ.get("RESEARCH_OUT", "/home/user/out"))
EXH, DIP = rc.EXHAUSTION, rc.DIPOLE


def _have(day):
    return (BASE / "rows" / day).exists() and (BASE / "exhaustion-shapes" / day).exists()


@pytest.fixture(scope="module")
def first(tmp_path_factory):
    if not _have("20231002"):
        pytest.skip("the stored files of 20231002 are not on this machine")
    out = tmp_path_factory.mktemp("combine") / "out"
    return dict(out=out, got=rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", out))


def _joint(got, direction):
    """(exhaustion relative, dipole relative) -> (shortest, middle, longest), counted plainly from the pieces."""
    p = got["pieces"]
    out = {}
    for t in range(len(p["trade"])):
        if p["direction"][t] != direction:
            continue
        key = (p[EXH + rc.REL][t], p[DIP + rc.REL][t])
        out.setdefault(key, [0, 0, 0])["shortest middle longest".split().index(p["third"][t])] += 1
    return out


def test_every_trade_has_one_row_and_the_counts_quoted_for_the_first_trade_day_come_out_the_same(first):
    arcs = pq.read_table(BASE / "exhaustion-shapes" / "20231002" / "research-exhaustion-arcs-20231002.parquet",
                         columns=["trade"]).column(0).to_pylist()
    assert first["got"]["pieces"]["trade"] == arcs
    j = _joint(first["got"], "up")
    want = {("other", "other"): [82, 103, 121], ("other", "own"): [26, 26, 24], ("own", "other"): [27, 34, 45], ("own", "own"): [142, 121, 88]}
    assert {k: j[k] for k in want} == want


def test_the_counts_quoted_for_the_second_trade_day_come_out_the_same(tmp_path):
    if not _have("20231017"):
        pytest.skip("the stored files of 20231017 are not on this machine")
    got = rc.run("20231017", BASE / "rows" / "20231017", BASE / "exhaustion-shapes" / "20231017", tmp_path / "o")
    j = _joint(got, "up")
    want = {("other", "other"): [58, 75, 119], ("other", "own"): [36, 29, 15], ("own", "other"): [19, 32, 43], ("own", "own"): [156, 126, 78]}
    assert {k: j[k] for k in want} == want


def test_an_exceptions_readings_equal_a_plain_second_read_of_its_start_tick(first):
    got = first["got"]
    ex = got["exceptions"]["up"]
    assert ex
    p = got["pieces"]
    row = ex[0]
    t = p["trade"].index(row["trade"])
    prog = pq.read_table(BASE / "rows" / "20231002" / "crypto-ng-tick" / "crypto-ng-tick-program-trades-20231002.parquet",
                         columns=["trade", "onset_position_on_tape"]).to_pylist()
    position = {r["trade"]: r["onset_position_on_tape"] for r in prog}[row["trade"]]
    # a plain read: the daily row and the lined-up table's row at that position, the sign said as a word
    daily = pq.read_table(BASE / "rows" / "20231002" / "rows-20231002-part000.parquet", columns=["position_on_tape", "best_bid_size", "best_ask_size"])
    pos = daily.column(0).to_numpy()
    i = int(np.nonzero(pos == position)[0][0]) if position in pos else None
    cr = pq.read_table(BASE / "rows" / "20231002" / "calc-research_columns-20231002-part000.parquet", columns=["position_on_tape", "exhaustion_20s", "dipole_60s"])
    if i is not None:
        bid, ask = daily.column(1)[i].as_py(), daily.column(2)[i].as_py()
        want = "the same" if bid == ask else ("the first larger" if bid > ask else "the second larger")
        assert p["which is larger: rows.best_bid_size against rows.best_ask_size"][t] == want
        e = cr.column(1)[i].as_py()
        side = 1 if row["side"] == "buy" else -1
        assert p[EXH + rc.REL][t] == ("none" if not e else ("own" if e * side > 0 else "other"))
        assert row[EXH + rc.REL] == p[EXH + rc.REL][t]
    assert set(row) >= {"trade", "direction", "third", "kind_of_ending", "length_seconds", "side"}


def test_every_reading_has_a_disposition_line_and_the_relative_readings_are_named(first):
    got = first["got"]
    names = [d["reading"] for d in got["dispositions"]]
    assert len(names) == len(set(names))
    pieces = [k for k in got["pieces"] if k not in rc.TRADE_FIELDS]
    assert set(pieces) <= set(names)
    assert EXH + rc.REL in pieces and DIP + rc.REL in pieces
    assert all(d["disposition"] and (d["disposition"] == "laid" or d["why"]) for d in got["dispositions"])


def test_the_exceptions_are_the_shortest_third_where_the_base_says_other_and_the_longest_where_it_says_own(first):
    got = first["got"]
    p = got["pieces"]
    for direction, rows in got["exceptions"].items():
        rows = [r for r in rows if r["length_measure"] == "seconds" and r["direction"] == direction]
        want = {p["trade"][t] for t in range(len(p["trade"])) if p["direction"][t] == direction and (
            (p[EXH + rc.REL][t] == "other" and p["third"][t] == "shortest") or (p[EXH + rc.REL][t] == "own" and p["third"][t] == "longest"))}
        assert {r["trade"] for r in rows} == want and want


def test_the_order_lists_the_first_twenty_says_the_dipoles_place_and_is_this_trade_days_only(first):
    o = first["got"]["order"]["up"]
    assert len(o["first_twenty"]) == 20
    assert [r["moved"] for r in o["ordered"]] == sorted((r["moved"] for r in o["ordered"]), reverse=True)
    assert o["dipole_place"] >= 1 and "this trade day only" in first["got"]["receipt"]["the_order_is"]


def test_laying_the_order_on_its_own_trade_day_gives_back_its_own_counts(first, tmp_path):
    got = rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", tmp_path / "o2", lay_order=[first["out"]])
    laid = got["laid"]
    assert laid
    for r in laid:
        assert r["found_counts"] == r["here_counts"] and r["word"] in ("the same way", "no lean on one or both days")


def test_a_base_of_two_readings_joined_by_and_is_the_pair_and_an_out_inside_the_rows_is_refused(first, tmp_path):
    got = rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", tmp_path / "o3", base="exhaustion & dipole")
    assert got["receipt"]["base_parts"] == [EXH + rc.REL, DIP + rc.REL]
    rows = got["base_counts"]["up"]
    assert {k for k in rows} >= {"other & other", "own & own"}
    with pytest.raises(checks.CheckFailed):
        rc.run("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", BASE / "rows" / "20231002" / "inside")


def _line_and_tape(day="20231002"):
    d = BASE / "rows" / day / "crypto-ng-tick"
    line = pq.read_table(d / f"crypto-ng-tick-line-20s-{day}.parquet", columns=["moment_received_ns", "flow", "bought", "sold"]).to_pylist()
    tape = pq.read_table(d / f"crypto-ng-tick-tape-trades-{day}.parquet", columns=["position_on_tape", "received_time_ns"]).to_pylist()
    prog = pq.read_table(d / f"crypto-ng-tick-program-trades-{day}.parquet",
                         columns=["trade", "onset_position_on_tape", "onset_received_ns", "end_position_on_tape", "end_received_ns"]).to_pylist()
    return line, tape, {r["trade"]: r for r in prog}


def _by_third(got, name, direction="up", mask=None):
    p = got["pieces"]
    out = {}
    for t in range(len(p["trade"])):
        if p["direction"][t] == direction and (mask is None or mask(t)):
            out.setdefault(p[name][t], [0, 0, 0])[THIRDS.index(p["third"][t])] += 1
    return out


THIRDS = ("shortest", "middle", "longest")


def test_the_lines_early_movement_over_the_first_reads_after_the_start_comes_out_as_the_scratch_figures(first):
    got = first["got"]
    name = rc.early_name(10)
    assert "after the start" in name and got["receipt"]["early_reads"] == 10
    assert _by_third(got, name) == {"calm": [96, 100, 100], "middle": [111, 105, 80], "moving": [89, 91, 116]}
    both = lambda t: got["pieces"][EXH + rc.REL][t] == "other" and got["pieces"][DIP + rc.REL][t] == "other"
    assert _by_third(got, name, mask=both) == {"calm": [32, 44, 46], "middle": [33, 30, 28], "moving": [17, 29, 47]}


def test_the_early_movement_and_the_tape_speed_equal_a_plain_second_read_of_the_line(first):
    got = first["got"]
    line, tape, prog = _line_and_tape()
    p = got["pieces"]
    moments = [x["moment_received_ns"] for x in line]
    for t in (0, 1, 50, 700, 1500):
        trade = p["trade"][t]
        a = max(i for i, m in enumerate(moments) if m <= prog[trade]["onset_received_ns"])
        reads = line[a:a + 11]                      # the read standing at the start and the 10 after it
        flows = [x["flow"] for x in reads if x["flow"] is not None]
        assert p[rc.early_name(10) + rc.FIGURE][t] == (max(flows) - min(flows) if flows else None)
        assert p[rc.seconds_name(10) + rc.FIGURE][t] == (reads[-1]["moment_received_ns"] - reads[0]["moment_received_ns"]) / 1e9
        assert p[rc.TAPE_SPEED + rc.FIGURE][t] == line[a]["bought"] + line[a]["sold"]
    assert "the tape is slow" in got["receipt"]["why_the_tape_speed"]


def test_the_length_in_tape_trades_equals_a_plain_count_and_every_count_is_given_by_both_lengths(first):
    got = first["got"]
    line, tape, prog = _line_and_tape()
    p = got["pieces"]
    pos = [x["position_on_tape"] for x in tape]
    for t in (0, 1, 2, 300, 1200):
        r = prog[p["trade"][t]]
        end = r["end_position_on_tape"]
        if end is None:
            end = max(x["position_on_tape"] for x in tape if x["received_time_ns"] <= r["end_received_ns"])
        assert p["length_tape_trades"][t] == sum(1 for q in pos if r["onset_position_on_tape"] <= q <= end), p["trade"][t]
    ups = sorted((p["length_tape_trades"][t], p["trade"][t]) for t in range(len(p["trade"])) if p["direction"][t] == "up")
    k = len(ups) // 3
    short = {tr for _l, tr in ups[:k]}
    assert {p["trade"][t] for t in range(len(p["trade"])) if p["direction"][t] == "up" and p["third_by_tape_trades"][t] == "shortest"} == short
    row = got["base_counts"]["up"]["other"]
    assert set(row) == {"ticks", "seconds", "trades"} and sum(row["trades"]) == sum(row["seconds"]) == sum(row["ticks"])
    assert {r["length_measure"] for d in got["exceptions"] for r in got["exceptions"][d]} == {"ticks", "seconds", "trades"}
    assert set(got["order"]["up"]) >= {"ticks", "seconds", "trades"}


def test_the_length_in_ticks_of_the_daily_file_comes_out_as_the_scratch_figures_and_equals_a_plain_count(first):
    got = first["got"]
    p = got["pieces"]
    both = lambda v: (lambda t: p[EXH + rc.REL][t] == v and p[DIP + rc.REL][t] == v)
    count = lambda mask, key: [sum(1 for t in range(len(p["trade"])) if p["direction"][t] == "up" and mask(t) and p[key][t] == w) for w in THIRDS]
    assert count(both("other"), "third_by_ticks") == [91, 95, 120]
    assert count(both("other"), "third_by_tape_trades") == [91, 94, 121]
    assert count(both("other"), "third") == [82, 103, 121]
    assert count(both("own"), "third_by_ticks") == [121, 120, 110]
    assert count(both("own"), "third") == [142, 121, 88]
    _line, _tape, prog = _line_and_tape()
    from root import tape
    from root.calendar import parse_trade_day
    rows = [dict(position_on_tape=q, received_time_ns=v[0]) for q, v in
            tape.rows_for_calculations(BASE / "rows" / "20231002", parse_trade_day("20231002"), ["received_time_ns"])]    # the ticks the rows gate passes
    for t in (0, 1, 2, 300, 1200):
        r = prog[p["trade"][t]]
        end = r["end_position_on_tape"]
        mine = [x for x in rows if x["position_on_tape"] >= r["onset_position_on_tape"] and
                (x["position_on_tape"] <= end if end is not None else x["received_time_ns"] <= r["end_received_ns"])]
        assert p["length_ticks"][t] == len(mine), p["trade"][t]
    assert "ticks the rows gate passes" in got["receipt"]["ticks_counted"] and "both ends" in got["receipt"]["ticks_counted"]
    row = got["base_counts"]["up"]["other"]
    assert set(row) == {"ticks", "seconds", "trades"} and {r["length_measure"] for d in got["exceptions"] for r in got["exceptions"][d]} == {"ticks", "seconds", "trades"}


def test_every_one_of_the_32_rules_is_on_the_list_and_every_term_without_a_reading_says_why(first):
    from tools.decider import research_rules32 as r32
    ids = r32.rule_ids()
    assert len(ids) == 32 and ids[0] == "CL01" and "CX15" in ids
    rows = r32.list_rows()
    assert {r["rule"] for r in rows} == set(ids)
    assert all(r["why"] for r in rows if r["status"] == "no stored reading")
    assert all(r["research_reading"] for r in rows if r["status"] == "stored reading")
    written = list(csv.DictReader(open(first["out"] / "the-32-list-readings.csv")))
    assert {r["rule"] for r in written} == set(ids) and len(written) == len(rows)


def _by_mapped_reading(row, term_rows, pieces, t):
    """A condition worked out from the research reading the list names for its terms, at trade t's start tick."""
    left, op, right = row["condition"].split()
    word = lambda name: pieces[name][t]
    mine = [r for r in term_rows if r["condition"] == row["condition"] and r["rule"] == row["rule"]]
    if any(r["status"] != "stored reading" for r in mine):
        return None
    if right == "0":                                    # a line against zero
        side = word(mine[0]["research_reading"])
        if side == "(none)":
            return None
        return {">": side == "above zero", "<": side == "below zero", ">=": side != "below zero", "<=": side != "above zero",
                "==": side == "zero", "!=": side != "zero"}[op]
    change = word(mine[0]["research_reading"])           # a quote or the event against the same at the tick before
    if change in ("(none)", "(the first tick)"):
        return None
    if left.endswith("event") or right.endswith("event"):
        return {"!=": change != "the same", "==": change == "the same"}[op]
    return {">": change == "rose", "<": change == "fell", ">=": change != "fell", "<=": change != "rose", "==": change == "the same",
            "!=": change != "the same"}[op]


def test_a_term_mapped_to_a_reading_gives_the_platforms_yes_or_no_on_ten_real_ticks(first):
    from tools.decider import research_rules32 as r32
    from tools.decider import research_sheet as rs
    got = first["got"]
    rb = r32.rulebook()
    daily = pq.read_table(BASE / "rows" / "20231002" / "rows-20231002-part000.parquet", columns=["position_on_tape", "best_bid", "best_ask"])
    pos, bid, ask = daily.column(0).to_numpy(), daily.column(1).to_pylist(), daily.column(2).to_pylist()
    rows_ = range(1000, 20000)
    moved_bid = [int(pos[i]) for i in rows_ if bid[i] != bid[i - 1]][:4]            # ten named real ticks: four where the bid moved,
    moved_ask = [int(pos[i]) for i in rows_ if ask[i] != ask[i - 1] and int(pos[i]) not in moved_bid][:4]   # four where the offer moved,
    named = moved_bid + moved_ask + [int(pos[1000]), int(pos[5000])]                # and two where neither need have
    assert len(named) == 10
    res = rs.read_columns(BASE / "rows" / "20231002", "20231002", positions=named)
    gp = res["gp"]
    index = {c.name: c for c in res["columns"]}
    idx = np.searchsorted(gp, np.array(named))
    pieces = {n: [c.words[int(c.codes[i])] for i in idx] for n, c in index.items()}
    pairs = [(int(gp[i - 1]) if i else int(gp[0]), int(gp[i])) for i in idx]
    rows = r32.raw_rows(BASE / "rows" / "20231002", "20231002", [x for pr in pairs for x in pr])
    term_rows = [r for r in r32.list_rows() if r["condition"] and r["status"] == "stored reading" and r["term"].startswith("q.")]
    checked = 0
    for t, (pp, qq) in enumerate(pairs):
        for r in term_rows:
            if r["research_reading"].startswith("rows.action"):
                continue                                   # the print's side is two words: not laid as one reading
            mine = _by_mapped_reading(r, [x for x in r32.list_rows() if x["rule"] == r["rule"]], pieces, t)
            if mine is None:
                continue
            ok, missing = rb.evaluate([r["condition"]], {"p": rows[pp], "q": rows[qq], "t": rows[qq]}, conjunction=True)
            if missing:
                continue
            assert mine == ok, (named[t], r["rule"], r["condition"])
            checked += 1
    assert checked >= 100
    for t in range(0, 10):                                # and the whole condition: the platform's own function, called
        for rid, words in r32.conditions_at(BASE / "rows" / "20231002", "20231002", [pairs[t]]).items():
            assert words[0] in ("buy", "sell", "not")                  # `cannot` is read as `not` here (run 470, P2)


# ---------------------------------------------------------------- P14: the readings made while a trade is open
AFTER = BASE / "after" / "20231002"
BASES = ["dipole", "dipole & bid run"]


@pytest.fixture(scope="module")
def marks(tmp_path_factory):
    if not (_have("20231002") and AFTER.exists()):
        pytest.skip("the stored files of 20231002 are not on this machine")
    out = tmp_path_factory.mktemp("marks") / "out"
    return dict(out=out, got=rc.run_marks("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", AFTER, out,
                                          marks=(50, 200, 800), depth=3, bases=BASES))


def _count(rows, mask, key):
    out = {}
    for t in range(len(rows["trade"])):
        if rows["direction"][t] == "up" and mask(t):
            out[rows[key][t]] = out.get(rows[key][t], 0) + 1
    return out


def test_the_scratch_figures_for_the_trades_open_at_200_ticks_come_out_the_same(marks):
    r = marks["got"]["rows"][200]
    line, dip = r[EXH + rc.REL], r[DIP + rc.REL]
    res = rc.PROGRAM_RESULT
    ct = lambda mask: [_count(r, mask, res).get("ended", 0), _count(r, mask, res).get("open", 0)]
    assert ct(lambda t: line[t] == "other") == [100, 83]
    assert ct(lambda t: line[t] == "own") == [123, 150]
    assert ct(lambda t: line[t] == "other" and dip[t] == "own") == [19, 9]
    sec = r[rc.SECONDS_AT]
    assert ct(lambda t: sec[t] == "fast") == [58, 97] and ct(lambda t: sec[t] == "slow") == [104, 51]
    assert ct(lambda t: sec[t] == "fast" and line[t] == "own") == [32, 62]
    assert ct(lambda t: sec[t] == "slow" and line[t] == "other") == [41, 17]
    assert "the program ends a trade by its own rule" in marks["got"]["receipt"]["why_two_results"]


def test_a_rows_readings_equal_a_plain_second_read_of_its_tick_and_nothing_comes_from_a_later_tick(marks):
    from tools.decider import research_sheet as rs
    got = marks["got"]
    r = got["rows"][200]
    line, tape, prog = _line_and_tape()
    for t in (0, 40, 150):
        position = r["mark_position_on_tape"][t]
        cr = pq.read_table(BASE / "rows" / "20231002" / "calc-research_columns-20231002-part000.parquet", columns=["position_on_tape", "exhaustion_20s"])
        pos = cr.column(0).to_numpy()
        ex = cr.column(1)[int(np.nonzero(pos == position)[0][0])].as_py() if position in pos else None
        if position in pos:
            side = 1 if r["side"][t] == "buy" else -1
            assert r[EXH + rc.REL][t] == ("none" if not ex else ("own" if ex * side > 0 else "other"))
        alone = rs.read_columns(BASE / "rows" / "20231002", "20231002", positions=[position])    # a read that holds no later tick at all
        index = {c.name: c for c in alone["columns"]}
        i = int(np.searchsorted(alone["gp"], position))
        for name in ("rows.best_bid_size", "calc-research_columns.exhaustion_20s", rc.CHANGE + "rows.best_bid", "rows.what_happened"):
            if name in r:
                assert r[name][t] == index[name].words[int(index[name].codes[i])], (t, name)


def test_the_quotes_result_on_a_named_row_equals_the_stored_after_values_at_that_position(marks):
    r = marks["got"]["rows"][200]
    for t in (0, 10, 60, 120):
        position = r["mark_position_on_tape"][t]
        q = "best_bid" if r["side"][t] == "buy" else "best_ask"
        for k in range(4):
            a = pq.read_table(AFTER / f"after-ticks-20231002-part{k:03d}.parquet", columns=["after.position_on_tape", f"after.{q}.next_change_direction",
                                                                                         f"after.{q}.next_change_ticks_between"]).to_pylist()
            hit = [x for x in a if x["after.position_on_tape"] == position]
            if hit:
                break
        d = hit[0][f"after.{q}.next_change_direction"]
        want = {"up": "with" if r["side"][t] == "buy" else "against", "down": "against" if r["side"][t] == "buy" else "with"}.get(d)
        assert r[rc.QUOTE_RESULT][t] == (want or "no result"), (t, d)
        assert r["ticks_to_the_quotes_next_change"][t] == (hit[0][f"after.{q}.next_change_ticks_between"] + 1 if want else None)


def test_the_marks_lay_order_on_its_own_trade_day_gives_back_its_own_counts_and_the_combining_never_loses_rows(marks, tmp_path):
    got = marks["got"]
    again = rc.run_marks("20231002", BASE / "rows" / "20231002", BASE / "exhaustion-shapes" / "20231002", AFTER, tmp_path / "o", marks=(50, 200, 800),
                         depth=3, bases=BASES, lay_order=[marks["out"]])
    assert again["laid"]
    for line in again["laid"]:
        assert line["right_here"] == line["right_found"] and line["wrong_here"] == line["wrong_found"], line
    for t in got["takes"]:
        assert t["depths"][0]["right"] + t["depths"][0]["wrong"] == t["rows"]
        assert all(d["right"] >= t["depths"][0]["right"] for d in t["depths"])
        assert all("candidates_32_list" in d and "candidates_other" in d for d in t["depths"])      # every scored candidate is written: no first four


# ---------------------------------------------------------------- P15: the one pass on the reviewer's read
def test_a_mark_row_that_is_not_a_gated_tick_is_counted_not_dropped(marks):
    left = marks["got"]["receipt"]["trades_left_out_of_a_mark"]
    for m, by in left.items():
        assert set(by) == {"up", "down"} and all(set(v) == {"mark_row_not_a_gated_tick", "mark_row_beyond_the_daily_file"} for v in by.values())
    assert set(left) == {str(m) for m in marks["got"]["rows"]}


def test_every_sided_reading_says_where_its_buyward_side_is_read_from_and_the_rest_are_not_said_relative(first):
    got = first["got"]
    sided = got["sided"]
    by = {r["reading"]: r for r in sided}
    assert EXH in by and DIP in by
    root = Path(rc.__file__).resolve().parents[2]
    for nm in (EXH, DIP):
        assert by[nm]["relative_form"] == "yes" and by[nm]["buyward_side"] == "above zero"
        path, line = by[nm]["source"].rsplit(":", 1)
        assert by[nm]["phrase"] in (root / path).read_text().splitlines()[int(line) - 1]
    assert all((r["relative_form"] == "yes") == (r["reading"] + rc.REL in got["pieces"]) for r in sided)
    no = [r for r in sided if r["relative_form"] == "no"]
    assert no and all("not said relative to the trade" in r["note"] for r in no)
    assert any(r["kind"] == "sign column" and r["relative_form"] == "no" for r in sided)
    side_words = {"bid", "ask", "buy", "sell", "bought", "sold"}
    for r in sided:                                     # a pair gets a relative form only when each side's name carries exactly one side word, the first a buying one
        if r["kind"] == "pair":
            a, b = r["reading"][len(rc.LARGER):].split(" against ")
            ta = [t for t in rc.re.split(r"[._-]", a) if t in side_words]
            tb = [t for t in rc.re.split(r"[._-]", b) if t in side_words]
            ok = len(ta) == 1 and len(tb) == 1 and ta[0] in ("bid", "buy", "bought")
            assert (r["relative_form"] == "yes") == (ok and r["reading"] in got["pieces"]), r["reading"]    # laid, and the names say it
    assert any(r["kind"] == "pair" and r["relative_form"] == "no" for r in sided)


def test_the_lines_and_three_named_pairs_come_out_right_for_a_buy_and_for_a_sell(first):
    p = first["got"]["pieces"]
    sides = p["side"]
    pairs = ["which is larger: rows.best_bid_size against rows.best_ask_size", "which is larger: rows.bid_total_size against rows.ask_total_size",
             "which is larger: rows.bid_orders against rows.ask_orders"]
    seen = {"buy": 0, "sell": 0}
    for nm in pairs:
        for t, side in enumerate(sides):
            w = p[nm][t]
            want = "none" if w not in ("the first larger", "the second larger") else ("own" if (w == "the first larger") == (side == "buy") else "other")
            assert p[nm + rc.REL][t] == want, (nm, t)
            seen[side] += w in ("the first larger", "the second larger")
    for nm in (EXH, DIP):
        for t, side in enumerate(sides):
            w = p[nm][t]
            want = "none" if w not in ("above zero", "below zero") else ("own" if (w == "above zero") == (side == "buy") else "other")
            assert p[nm + rc.REL][t] == want, (nm, t)
    assert seen["buy"] > 0 and seen["sell"] > 0


def test_the_receipt_says_what_the_thirds_and_the_twenty_and_the_ticks_are(first):
    r = first["got"]["receipt"]
    assert "up to rounding" in r["thirds"] and "n // 3" in r["thirds"]
    assert "bound on the laying" in r["first_twenty_is"] and "not a finding" in r["first_twenty_is"]


# ---------------------------------------------------------------- run 470, P2: a rule reading says whether the rule holds
def test_a_rule_reading_has_only_buy_sell_and_not_and_a_missing_field_is_its_own_named_reading_of_the_tick_pair(first):
    from tools.decider import research_rules32 as r32
    p = first["got"]["pieces"]
    cx = [i for i in r32.rule_ids() if i.startswith("CX")]
    for rid in cx:
        words = p[r32.RULE_READING.format(id=rid)]
        assert set(words) <= {"buy", "sell", "not"}, rid
        miss = p[r32.MISSING_READING.format(id=rid)]
        assert len(miss) == len(words)
        assert all(m == r32.NONE_MISSING or "." in m for m in miss)           # a field's name: `p.dipole`, `q.best_bid`
        assert all(m == r32.NONE_MISSING for w, m in zip(words, miss) if w in ("buy", "sell"))
    disp = {d["reading"]: d for d in csv.DictReader(open(first["out"] / "research-combine-dispositions-20231002.csv"))}
    assert all(r32.MISSING_READING.format(id=i) in disp for i in cx)
    assert "cannot" not in disp[r32.RULE_READING.format(id="CX13")]["read_as"]


def test_the_missing_field_reading_equals_a_plain_second_read_of_the_platforms_confirmation_on_real_tick_pairs(first):
    from tools.decider import research_rules32 as r32
    rows = BASE / "rows" / "20231002"
    pairs = first["got"]["pairs"]
    assert pairs
    said, miss = r32.conditions_with_missing_at(rows, "20231002", pairs)
    rb = r32.rulebook()
    raw = r32.raw_rows(rows, "20231002", [x for pr in pairs for x in pr])
    for rid in said:
        for k, (a, b) in enumerate(pairs):
            side, gaps = rb.confirmation(rb.catalogue()[rid], raw[a], raw[b])
            assert said[rid][k] == (side if side else "not")
            assert miss[rid][k] == (gaps[0] if not side and gaps else r32.NONE_MISSING)
    assert any(m != r32.NONE_MISSING for v in miss.values() for m in v)         # the real pairs hold at least one missing field


def test_a_rule_that_holds_at_no_trades_start_is_listed_with_the_words_and_has_no_place_in_the_order(first):
    from tools.decider import research_combine as rc
    from tools.decider import research_rules32 as r32
    p = first["got"]["pieces"]
    never = [i for i in r32.rule_ids() if i.startswith("CX") and not {"buy", "sell"} & set(p[r32.RULE_READING.format(id=i)])]
    assert never                                                               # the brief: CX13 and CX14 hold at no trade's start
    order = first["got"]["order"]
    for measure, _k in rc.MEASURES:
        for d in ("up", "down"):
            o = order[d][measure]
            listed = {r["reading"]: r["why"] for r in o["not_ordered"]}
            placed = {r["reading"] for r in o["ordered"]}
            for rid in never:
                nm = r32.RULE_READING.format(id=rid)
                assert listed[nm] == listed[nm + rc.REL] == r32.NEVER_HOLDS and not {nm, nm + rc.REL} & placed
            for rid in set(r32.rule_ids()) - set(never):                       # a rule that does hold keeps its place
                if rid.startswith("CX"):
                    assert r32.RULE_READING.format(id=rid) not in listed
    files = sorted(first["out"].glob("research-combine-order-*-20231002.csv"))
    assert files
    rows = list(csv.DictReader(open(files[0])))
    assert any(r["listed_without_a_place_because"] == r32.NEVER_HOLDS and r["place_overall"] == "" for r in rows)


# ---------------------------------------------------------------- run 470, P6a: the platform's own saying at a trade's start, beside the tick-pair reading
def test_the_tick_pair_readings_are_named_for_what_they_are_and_the_listing_says_it(first):
    from tools.decider import research_rules32 as r32
    p = first["got"]["pieces"]
    assert "not the platform's pair of prints" in r32.RULE_READING and "not the platform's pair of prints" in r32.MISSING_READING
    assert r32.RULE_READING.format(id="CX13") in p and "pair of prints" in r32.NEVER_HOLDS and "holds" not in r32.NEVER_HOLDS
    assert first["got"]["receipt"]["the_tick_pair_reading_is"].startswith("each CX rule worked over the trade's start tick and the tick before it")


def test_each_rules_saying_in_the_platforms_own_table_is_laid_at_every_trades_start_beside_the_tick_pair_reading(first):
    import glob
    from tools.decider import research_rules32 as r32
    got = first["got"]
    p = got["pieces"]
    names = r32.table_reading_names()
    assert len(names) == 32 * 5 and all(n in p for n in names)
    assert got["receipt"]["rules_say_table"].endswith("afterwards/rules-say")
    fs = sorted(glob.glob(str(BASE / "rows" / "20231002" / "afterwards" / "rules-say" / "calc-rules_say-20231002-part*.parquet")))
    at = {}
    for f in fs:
        t = pq.read_table(f, columns=["position_on_tape", "CX13__fires", "CX11__fires", "CL03__closes", "CX14__armed"]).to_pydict()
        for i, pos in enumerate(t["position_on_tape"]):
            at[pos] = {k: v[i] for k, v in t.items()}
    starts = p["onset_position_on_tape"]
    for rid, col, key in (("CX13", "fires", "CX13__fires"), ("CX11", "fires", "CX11__fires"), ("CX14", "armed", "CX14__armed")):
        assert p[r32.TABLE_READING.format(id=rid, column=col)] == [at[x][key] for x in starts]
    assert p[r32.TABLE_READING.format(id="CL03", column="closes")] == ["closes" if at[x]["CL03__closes"] else "does not close" for x in starts]
    fired = lambda rid: sum(w != "none" for w in p[r32.TABLE_READING.format(id=rid, column="fires")])
    assert (fired("CX11"), fired("CX12"), fired("CX13"), fired("CX14")) == (35, 30, 41, 42)       # the record's start-tick fires
    assert {r32.RULE_READING.format(id=i) for i in ("CX03", "CX04")} <= set(p)                       # the tick-pair reading stays beside it
    disp = {d["reading"]: d for d in csv.DictReader(open(first["out"] / "research-combine-dispositions-20231002.csv"))}
    assert all(n in disp for n in names)
    order = list(csv.DictReader(open(sorted(first["out"].glob("research-combine-order-*-20231002.csv"))[0])))
    assert any(r["reading"] in names and r["block"].startswith("1") for r in order)                  # in the 32 block


def test_a_trade_day_with_no_rules_say_table_says_so_in_the_receipt_and_lays_no_table_reading(tmp_path):
    from tools.decider import research_rules32 as r32
    if not _have("20231002"):
        pytest.skip("the stored files of 20231002 are not on this machine")
    view = tmp_path / "rows" / "20231002"
    view.mkdir(parents=True)
    for f in (BASE / "rows" / "20231002").iterdir():     # change: every entry of the real daily files is linked except `afterwards/` (no table beside them)
        if f.name != "afterwards":
            (view / f.name).symlink_to(f)
    assert rc.default_rules_say(view) is None
    got = rc.run("20231002", view, BASE / "exhaustion-shapes" / "20231002", tmp_path / "out")
    assert got["receipt"]["rules_say_table"] == r32.NO_TABLE
    assert not any("in the platform's own table" in k for k in got["pieces"])


def test_the_command_takes_the_rules_say_folder_and_passes_it_to_the_run(monkeypatch, tmp_path):
    """run 470 P7: the command line names the stored rules-say table, which the run lays beside the tick-pair readings (the run itself is stubbed here)."""
    seen = {}

    def fake(day, rows, arcs, out, base, lay, early_reads=10, rules_say=None):
        seen.update(day=day, rules_say=rules_say, base=base, lay=lay)
        return dict(receipt=dict(trade_day=day, trades=0, readings=0, base_parts=[], exceptions={}, dipole_place={}, unexplained_after_the_best_second_piece={},
                                 seconds=0, peak_memory_mb=0))
    monkeypatch.setattr(rc, "run", fake)
    rc.main(["20231002", "--rows", str(tmp_path), "--arcs", str(tmp_path), "--out", str(tmp_path / "o"), "--rules-say", str(tmp_path / "t"), "--base", "a & b"])
    assert seen == dict(day="20231002", rules_say=tmp_path / "t", base="a & b", lay=[])
