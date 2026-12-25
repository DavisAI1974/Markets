"""Checks of T6, the stacking of the START and DIRECTION pieces (tools/decider/research_layers_stack.py), on the real stored files of the three trade days (50 moves of the kind on each, as the laying's checks do);
no made-up number. Every check of this file is run in the research lane before a push."""
from __future__ import annotations

import collections
import csv
import json
import os
import re
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from tools.decider import research_layers as rl
from tools.decider import research_layers_laid as lay
from tools.decider import research_layers_moves as lm
from tools.decider import research_layers_stack as st

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
KIND = "trade leg"
pytestmark = pytest.mark.skipif(not all((ROWS / d / "research-threads").exists() and (ROWS / d / "crypto-ng-tick").exists() for d in DAYS), reason="the stored files of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def stacked(tmp_path_factory):
    layers = tmp_path_factory.mktemp("stack50")
    for d in DAYS:
        lm.run_day(ROWS, layers, d, first_of_each_kind_n=50)
    out = tmp_path_factory.mktemp("stackout")
    ran = {}
    for job in ("start", "direction"):
        for d in DAYS:
            ran[(job, d)] = st.stack_heavy(layers, out, d, KIND, job, "named", 2)
        ran[(job, "merge")] = st.merge(out, KIND, job, DAYS)
    return layers, out, ran


PLACE_OR_IDENTIFIER = re.compile(r"_position( \||$)|position_on_tape|place_used|order_number|exchange_event$|sequence_number|_id$|__first_trade_leg|__last_trade_leg|hump number|read number|move_number|oldest_temperature_reading")
NOT_SET_ASIDE = re.compile(r"age_ns|since_|still_to_run|(^|\| )size|messages|orders|(^|\| )side|lines in |length_seconds|trades_inside|trade_legs_under_way|furthest_flow|price")


def _readings_json(out, job, d):
    return json.loads(next((Path(out) / "afterwards" / "stack").glob(f"stack-readings-trade_leg-{d}-{job}-slice0of1.json")).read_text())


def _plain_moved(base, y, labels, exc):
    """A plain read of research_combine.second_pieces for one reading: an exception is moved when among the OTHER moves with its base value and its reading value more share its result than the other result."""
    out = []
    for e in np.nonzero(exc)[0]:
        same = [i for i in range(len(y)) if i != e and base[i] == base[e] and labels[i] == labels[e]]
        mine = sum(1 for i in same if y[i] == y[e])
        other = sum(1 for i in same if y[i] != y[e])
        out.append(mine > other)
    return out


@pytest.mark.parametrize("job", ["start", "direction"])
def test_the_exceptions_and_the_moved_ones_equal_a_plain_read_of_the_kept_formula_on_real_moves(stacked, job):
    layers, out, ran = stacked
    d = DAYS[0]
    D, R = st.load(layers, d, KIND)
    C, names, ks = st.code_matrix(R, D, job)
    comp = lm.COMPARISONS[0][2]
    idx, y, left = st.results(D, job, comp, "up" if job == "start" else "all")
    assert len(idx) > 10
    base = st.joint_labels(R, D, ["@size_state"], job)[idx]
    values, bcode, counts, lean, exc = st.base_lean_and_exceptions(base, y)
    # the base's counts against a plain count; a tie has no lean and no exception
    for bi, v in enumerate(values):
        assert counts[bi, 1] == sum(1 for i in range(len(y)) if base[i] == v and y[i] == 1) and counts[bi, 0] == sum(1 for i in range(len(y)) if base[i] == v and y[i] == 0)
        if counts[bi, 1] == counts[bi, 0]:
            assert lean[bi] == -1 and not any(exc[bcode == bi])
        else:
            assert lean[bi] == (1 if counts[bi, 1] > counts[bi, 0] else 0)
    assert exc.sum() == sum(1 for i in range(len(y)) if lean[bcode[i]] >= 0 and lean[bcode[i]] != y[i])
    cells, moved, ex = st.lay_pieces(bcode, len(values), y, exc, C[idx], ks)
    assert len(cells) == len(names) and moved.shape == (int(exc.sum()), len(names))
    picks = list(range(0, len(names), max(len(names) // 60, 1)))[:60] + [i for i, n in enumerate(names) if n.startswith("afterwards |")][:10]
    for j in picks:
        lab = st.labels_of(R, D, names[j], job)[idx]
        assert list(moved[:, j]) == _plain_moved(base, y, lab, exc), names[j]
    assert sum(len(x) for x in left.values()) >= 0


def test_the_base_alone_and_the_left_out_moves_equal_the_laying_groups(stacked):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    for d in DAYS:
        D = lm.MoveDay(layers, d, KIND)
        rows = list(csv.DictReader(open(next(folder.glob(f"stack-base-trade_leg-{d}-start-slice0of1.csv")))))
        for comp_name, (w, o, c) in ((f"{w} against {o}", (w, o, c)) for w, o, c in lm.COMPARISONS):
            for direction in ("up", "down"):
                a, b, same = lm.groups_of(D, c, direction, None)
                sel = [r for r in rows if r["comparison"] == comp_name and r["direction"] == direction and r["base"].startswith("the larger size")]
                assert sum(int(r["n_one"]) for r in sel) == len(a) and sum(int(r["n_other"]) for r in sel) == len(b)
                left = [r for r in csv.DictReader(open(next(folder.glob(f"stack-left-out-trade_leg-{d}-start-slice0of1.csv")))) if r["comparison"] == comp_name and r["direction"] == direction
                        and r["why"].startswith("same exchange")]
                assert int(left[0]["count"]) == len(same)


def test_the_moves_that_stopped_at_one_are_listed_where_a_third_step_is_asked_against_stopped_at_two(stacked):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    for d in DAYS:
        D = lm.MoveDay(layers, d, KIND)
        rows = list(csv.DictReader(open(next(folder.glob(f"stack-left-out-trade_leg-{d}-start-slice0of1.csv")))))
        for w, o, c in lm.COMPARISONS:
            for direction in ("up", "down"):
                want = [int(D.trade[i]) for i, r in enumerate(D.steps) if D.direction[i] == direction and r["steps_in_all"] is not None and r["steps_in_all"] < c - 1]
                got = [r for r in rows if r["comparison"] == f"{w} against {o}" and r["direction"] == direction and r["why"].startswith("stopped before the step")]
                assert len(got) == 1 and int(got[0]["count"]) == len(want) and [int(x) for x in got[0]["moves"].split(",") if x] == want
                if c == 3:
                    one = [int(D.trade[i]) for i, r in enumerate(D.steps) if D.direction[i] == direction and r["steps_in_all"] == 1]
                    assert one == want and len(want) > 0, "a third step against stopped at two: the moves that stopped at one are listed"


def test_every_exception_is_a_line_and_every_slide_is_its_own_count(stacked):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    for job in ("start", "direction"):
        for d in DAYS:
            meta = _readings_json(out, job, d)
            n_read = len(meta["readings"])
            exc = pq.read_table(next(folder.glob(f"stack-exceptions-trade_leg-{d}-{job}-slice0of1.parquet"))).to_pandas()
            base = list(csv.DictReader(open(next(folder.glob(f"stack-base-trade_leg-{d}-{job}-slice0of1.csv")))))
            slid = list(csv.DictReader(open(next(folder.glob(f"stack-slid-trade_leg-{d}-{job}-slice0of1.csv")))))
            groups = {(r["comparison"], r["direction"], r["base"]) for r in base}
            assert len(slid) == 2 * len(groups)                       # two slides each, each its own line
            assert all(len(json.loads(r["moved_by_each_reading"])) == n_read for r in slid)
            assert len(exc) == ran[(job, d)]["lines"]["exceptions"]
            assert (exc.how_many_readings_move_it >= 0).all() and (exc.how_many_readings_move_it <= n_read).all()
            assert exc.base_class.str.len().min() > 0                 # the base's class is on every exception line
            assert len(meta["bases_laid"]) + len(meta["bases_not_present"]) == len(st.named_bases(KIND))


def test_every_reading_carries_its_class_the_afterwards_ones_say_so_and_the_direction_job_leaves_out_what_needs_the_direction(stacked):
    layers, out, ran = stacked
    for d in DAYS:
        ms, md = _readings_json(out, "start", d), _readings_json(out, "direction", d)
        for meta in (ms, md):
            assert all(r["reading_class"] and r["reading_class"] != "no rule names it" for r in meta["readings"])
            late = [r for r in meta["readings"] if r["reading"].startswith("afterwards |")]
            assert late and all(r["reading_class"] != "known at the tick before the first step" or r["reading"].split(" | ")[-1].split("__")[0] in ("tick", "just") for r in late)
            assert any(c.startswith("known only afterwards") for c in meta["classes_of_readings_not_known_at_the_tick"])
        assert not any(r["raw_class"].startswith("needs the move's direction") for r in md["readings"])
        assert any(r["raw_class"].startswith("needs the move's direction") for r in ms["readings"])
        for meta in (ms, md):          # S4: an amount is laid as its third of the trade day, known only afterwards, and says so beside its raw class
            amt = [r for r in meta["readings"] if r["kind"] == "amount"]
            assert amt and all(r["reading_class"] == f"the reading {r['raw_class']}; its third of the trade day known only afterwards" for r in amt)
            assert all(r["reading_class"] == r["raw_class"] for r in meta["readings"] if r["kind"] == "word")
        assert any("the result of the DIRECTION job is that direction" in s["why"] for s in md["set_aside"])
        assert not [s for s in ms["set_aside"] if "DIRECTION job" in s["why"]]
        names = {s["reading"] for s in ms["set_aside"]}
        assert all(st.set_aside_rule(n) for n in names)                        # every reading set aside is named by a rule that says why
        assert {s["rule"] for s in ms["set_aside"]} <= {r[0] for r in st.SET_ASIDE_RULES}
        assert not [s for s in ms["set_aside"] if "age_ns" in s["reading"] or "since_start_ns" in s["reading"]]          # K1: an age or a duration is laid, never set aside by part of its name
        assert any("_age_ns" in r["reading"] for r in ms["readings"]) and any("since_start_ns" in r["reading"] for r in ms["readings"])
        assert not [r for r in ms["readings"] if st.set_aside_rule(r["reading"])]                     # and nothing a rule names is laid


def test_the_merge_words_equal_a_plain_reading_of_the_cells_and_the_unexplained_are_listed_move_by_move(stacked):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    pairs = [(a, b) for a in DAYS for b in DAYS if a != b]
    for job in ("start", "direction"):
        cells = pq.read_table(folder / f"stack-cells-trade_leg-{job}.parquet").to_pandas()
        assert len(cells) == ran[(job, "merge")]["cells"]
        assert not cells.duplicated(["comparison", "direction", "base", "base_value", "reading", "reading_value"]).any()          # every cell is one line
        def plain(c, b):
            if sum(c) < lay.FLOOR * 2:
                return "too few to say"
            return "toward the one result" if c[0] * b[1] > c[1] * b[0] else "toward the other result" if c[0] * b[1] < c[1] * b[0] else "no move"
        for r in cells.iloc[:: max(len(cells) // 2000, 1)].to_dict("records"):
            mv = {d: plain((r[f"{d}_n_one"], r[f"{d}_n_other"]), (r[f"{d}_base_n_one"], r[f"{d}_base_n_other"])) for d in DAYS}
            assert all(r[f"{d}_movement"] == mv[d] for d in DAYS)
            for a, b in pairs:
                mf, mh = mv[a], mv[b]
                want = (st.rpc.FEW if "too few to say" in (mf, mh) else st.rpc.NO_MOVE if "no move" in (mf, mh) else st.rpc.SAME if mf == mh else st.rpc.OTHER)
                assert r[f"pair_{a}_to_{b}"] == want
            assert r["reading_class"]
        exc = list(csv.DictReader(open(folder / f"stack-exceptions-all-trade_leg-{job}.csv")))
        un = list(csv.DictReader(open(folder / f"stack-still-unexplained-trade_leg-{job}.csv")))
        assert len(exc) == ran[(job, "merge")]["exceptions"] and len(un) == sum(1 for r in exc if int(r["how_many_readings_move_it"]) == 0) == ran[(job, "merge")]["unexplained"]
        assert all(r["base_class"] for r in exc)
        # K4: WHICH readings move each exception are in the parquet beside, as many as the count says
        mb = pq.read_table(folder / f"stack-exceptions-moved-by-trade_leg-{job}.parquet").to_pandas()
        assert len(mb) == len(exc) and [int(c) for c in mb.how_many_readings_move_it] == [int(r["how_many_readings_move_it"]) for r in exc]
        assert all(len(a) == c == len(b) for a, b, c in zip(mb.readings_that_move_it, mb.classes_of_the_readings_that_move_it, mb.how_many_readings_move_it))
        assert (mb.base_class.str.len() > 0).all()
        q = list(csv.DictReader(open(folder / f"stack-readings-six-pairs-trade_leg-{job}.csv")))
        assert all(r["reading_class"] for r in q)
        # a reading qualifies when in every pair at least one cell is the same way and none the other: counted again from the cells
        for r in q[:: max(len(q) // 200, 1)]:
            sub = cells[(cells.comparison == r["comparison"]) & (cells.direction == r["direction"]) & (cells.base == r["base"]) & (cells.reading == r["reading"])]
            ok = all((sub[f"pair_{a}_to_{b}"] == st.rpc.SAME).any() and not (sub[f"pair_{a}_to_{b}"] == st.rpc.OTHER).any() for a, b in pairs)
            assert (r["leans_the_same_way_on_all_pairs"] == "True") == (ok and not r["note"])
        third = json.loads((folder / f"stack-third-bases-trade_leg-{job}.json").read_text())
        assert len(third[KIND]) == ran[(job, "merge")]["joint_bases"]
        assert sum(1 for r in q if r["leans_the_same_way_on_all_pairs"] == "True") == ran[(job, "merge")]["qualifying"]
        # K3: no gate: every joint base is listed with its facts and `not yet laid`, qualifying or not; the counts equal a count from the moved-by parquet
        facts = list(csv.DictReader(open(folder / f"stack-third-bases-facts-trade_leg-{job}.csv")))
        assert len(facts) == ran[(job, "merge")]["joint_base_lines"] and {f["status"] for f in facts} <= {"not yet laid"}
        assert {(f["base"], f["reading"]) for f in facts} == {(f"{n.split(' joined with ')[0]}", rs[-1]) for n, rs in third[KIND]}
        assert any(f["this_reading_leans_the_same_way_on_all_pairs"] == "False" for f in facts) or not facts
        by = collections.Counter()
        for r in mb.to_dict("records"):
            for name in r["readings_that_move_it"]:
                by[(r["trade_day"], r["comparison"], r["direction"], r["base"], name)] += 1
        tot = collections.Counter((r["trade_day"], r["comparison"], r["direction"], r["base"]) for r in mb.to_dict("records"))
        for f in facts[:: max(len(facts) // 100, 1)]:
            for d in DAYS:
                k = (d, f["comparison"], f["direction"], f["base"])
                assert int(f[f"exceptions_of_the_base_{d}"]) == tot[k] and int(f[f"exceptions_this_reading_moves_{d}"]) == by[k + (f["reading"],)]
                assert int(f[f"exceptions_left_{d}"]) == tot[k] - by[k + (f["reading"],)]
        assert (cells.base_class.str.len() > 0).all()
        # K6: each slide has the same movement and pair words as the real results (read again from the heavy step's own slid counts), and a mark where its counts are the real ones on every trade day
        key = ["comparison", "direction", "base", "base_value", "reading", "reading_value"]
        sec = {}
        for d in DAYS:
            t = pq.read_table(next(folder.glob(f"stack-second-trade_leg-{d}-{job}-slice0of1.parquet"))).to_pandas()
            for c in key:
                t[c] = t[c].astype(str)
            sec[d] = t.set_index(key)
        bases = {d: {(r["comparison"], r["direction"], r["base"], r["base_value"]): r for r in csv.DictReader(open(next(folder.glob(f"stack-base-trade_leg-{d}-{job}-slice0of1.csv"))))} for d in DAYS}
        for r in cells.iloc[:: max(len(cells) // 1500, 1)].to_dict("records"):
            k = tuple(str(r[c]) for c in key)
            for s_ in (1, 2):
                mvs, same_as_real = {}, True
                for d in DAYS:
                    if k in sec[d].index:
                        row = sec[d].loc[k]
                        so, sx, ro, rx = int(row[f"slide{s_}_n_one"]), int(row[f"slide{s_}_n_other"]), int(row["n_one"]), int(row["n_other"])
                    else:
                        so = sx = ro = rx = 0
                    bs = bases[d].get(k[:3] + (k[3],))
                    bo, bx = (int(bs[f"slide{s_}_n_one"]), int(bs[f"slide{s_}_n_other"])) if bs else (0, 0)
                    mvs[d] = plain((so, sx), (bo, bx))
                    same_as_real &= (so, sx) == (ro, rx)
                    assert r[f"slide{s_}_{d}_movement"] == mvs[d]
                assert r[f"slide{s_}_counts_equal_the_real_ones_on_every_trade_day"] == same_as_real
                for a_, b_ in pairs:
                    mf, mh = mvs[a_], mvs[b_]
                    want = (st.rpc.FEW if "too few to say" in (mf, mh) else st.rpc.NO_MOVE if "no move" in (mf, mh) else st.rpc.SAME if mf == mh else st.rpc.OTHER)
                    assert r[f"slide{s_}_pair_{a_}_to_{b_}"] == want
        assert all(f"slide{s_}_leans_the_same_way_on_all_pairs" in q[0] for s_ in (1, 2))


def test_a_reading_that_is_the_bases_own_fact_or_constant_is_named_and_not_counted(stacked):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    q = list(csv.DictReader(open(folder / "stack-readings-six-pairs-trade_leg-start.csv")))
    noted = [r for r in q if r["note"]]
    assert noted and all(r["leans_the_same_way_on_all_pairs"] == "False" for r in noted)
    assert {r["note"].split(":")[0] for r in noted} <= {"constant", "the base's own fact again"}
    # the size state's own fact: the base's own reading is never counted as moving its own base
    own = [r for r in q if r["base"].startswith("the larger size") and r["reading"].startswith("book | ") and r["note"].startswith("the base's own fact")]
    assert all(r["leans_the_same_way_on_all_pairs"] == "False" for r in own)


def test_the_third_piece_is_laid_on_a_joint_base_the_merge_wrote_and_nothing_is_dropped(stacked, tmp_path):
    layers, out, ran = stacked
    folder = Path(out) / "afterwards" / "stack"
    third = json.loads((folder / "stack-third-bases-trade_leg-start.json").read_text())
    if not third[KIND]:
        pytest.skip("no reading of the 50-move sample leans the same way on all six pairs: the third piece has no joint base here (listed, not made up)")
    spec = tmp_path / "third.json"
    spec.write_text(json.dumps({KIND: third[KIND][:2]}))
    got = st.stack_heavy(layers, tmp_path, DAYS[0], KIND, "start", f"file:{spec}", 1)
    assert got["bases"] == [b[0] for b in third[KIND][:2]]


def test_the_unseen_trade_day_is_refused_by_name_and_the_command_prints_lines_wall_clock_and_peak_memory(stacked, tmp_path, capsys):
    layers, out, ran = stacked
    with pytest.raises(Exception, match="2023-10-18 is refused by name"):
        st.stack_heavy(layers, tmp_path, "20231018", KIND)
    with pytest.raises(Exception, match="2023-10-18 is refused by name"):
        st.merge(tmp_path, KIND, "start", ("20231017", "20231018"))                 # the function refuses by itself, not only the command
    with pytest.raises(Exception, match="2023-10-18 is refused by name"):
        st.main(["--stack-merge", "--out", str(tmp_path), "--kinds", KIND, "--days", "20231018"])
    st.main(["--stack-heavy", "--t1", str(layers), "--out", str(tmp_path), "--days", DAYS[0], "--kinds", KIND, "--job", "start", "--slides", "1"])
    text = capsys.readouterr().out
    assert "wall clock" in text and "peak memory" in text and "cells" in text and "exceptions" in text
    with pytest.raises(SystemExit):
        st.main(["--stack-heavy", "--t1", str(layers), "--out", str(tmp_path), "--days", *DAYS, "--kinds", KIND])


def test_the_read_first_says_what_was_changed_from_the_kept_definitions_and_why():
    for word in ("TWO-VALUED", "numpy.bincount", "FLOOR", "OWN OR OTHER", "SAME EXCHANGE EVENT", "SLID", "BASE'S OWN FACT", "a test does not", "NOTHING IS CUT AND NOTHING IS ORDERED"):
        assert word in st.__doc__, word
    assert not any(w in Path(st.__file__).read_text().lower() for w in ("boto3", "slippage"))


def test_a_place_or_an_identifier_is_set_aside_and_an_age_a_duration_a_size_a_count_or_a_side_is_laid_on_the_real_T1_schema_and_the_real_readings(stacked):
    layers, out, ran = stacked
    # the readings of the real files: what is laid is no place on the tape and no identifier; what a rule set aside (but the time of day and the calendar) is no age, duration, size, count or side
    for job in ("start", "direction"):
        for d in DAYS:
            meta = _readings_json(out, job, d)
            assert not [r["reading"] for r in meta["readings"] if PLACE_OR_IDENTIFIER.search(r["reading"])]
            assert not [s["reading"] for s in meta["set_aside"] if s["rule"] != "the time of day or the calendar" and NOT_SET_ASIDE.search(s["reading"]) and not s["rule"].startswith("the direction job")]
    # the real T1 schema (the stored files of this machine, if there): the moves' own columns, the book's fields and the MBO's
    t1 = Path("/home/user/out/start/T1")
    files = sorted(t1.glob("research-layers-moves-20231002-part*.parquet"))
    if not files:
        pytest.skip("the real T1 files are not on this machine")
    wide = pq.read_schema(files[0]).names
    assert len(wide) > 1000
    for c in wide:
        if c in lay.KEYS:
            continue
        if PLACE_OR_IDENTIFIER.search(c):
            assert st.set_aside_rule(c), c
        if NOT_SET_ASIDE.search(c) and not c.startswith(("clock_", "calendar_")):
            assert not st.set_aside_rule(c), c
    book = pq.read_schema(next(t1.glob("research-layers-moves-20231002-book-part*.parquet"))).names
    for f in book:
        if PLACE_OR_IDENTIFIER.search(f) and f not in lay.KEYS + ("tick_position_on_tape", "onset_position_on_tape"):
            assert f in lay.NOT_FIGURES, f                                   # the laying's own list of identifiers: front_order_number
    assert st.set_aside_rule("tick_is_trade_day_row") is None and "tick_is_trade_day_row" in wide     # a flag: laid (constant on the trade days, so the constant-reading guard names it)


def _determined(classes, up):
    """True where every populated class holds moves of one direction only and more than one class is populated."""
    values, codes = np.unique(np.asarray(classes), return_inverse=True)
    ups, downs = np.bincount(codes[up], minlength=len(values)), np.bincount(codes[~up], minlength=len(values))
    return len(values) > 1 and not ((ups > 0) & (downs > 0)).any()


def _direction_by_another_name(t1, day, kind, at_a_time=100):
    """A plain read of the wide and hump-whole-life columns of one kind of move on one trade day, a few columns at a time: the columns whose values, whose thirds (amounts) or whose SIGN (amounts) sort up from down without one exception."""
    parts = sorted(t1.glob(f"research-layers-moves-{day}-part*.parquet"))
    held = {p: set(pq.read_schema(p).names) for p in parts}                 # each part's schema read once
    names = list(dict.fromkeys(c for p in parts for c in pq.read_schema(p).names))
    key = pa.concat_tables([pq.read_table(p, columns=["move_kind", "move_number", "move_direction"]) for p in parts]).to_pandas()
    sel = (key.move_kind == kind).to_numpy()
    number, up = key.move_number.to_numpy()[sel], (key.move_direction.to_numpy()[sel] == "up")
    found, read = set(), set()

    def look(name, col):
        if st.set_aside_rule(name) or name in lay.LINE_KEY_FIELDS or lay.SENTENCE.match(name):
            return
        read.add(name)
        if lay._is_amount(col):
            v = col.to_numpy(float)
            thirds = lay._thirds_codes(v[:, None], np.full(len(v), "all"), number, groups=("all",))[:, 0]
            sign = np.where(np.isnan(v), 9.0, np.sign(v))
            if _determined(thirds, up) or _determined(sign, up):
                found.add(name)
        elif _determined(np.array(["none" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x) for x in col.tolist()]), up):
            found.add(name)

    for lo in range(0, len(names), at_a_time):
        some = names[lo:lo + at_a_time]
        t = pa.concat_tables([pq.read_table(p, columns=[c for c in some if c in held[p]]) for p in parts], promote_options="permissive").to_pandas()
        t = t[sel]
        for c in t.columns:
            look(c, t[c])
    whole = pq.read_table(t1 / lm.AFTERWARDS / f"research-moves-hump-whole-life-{day}.parquet").to_pandas().set_index("move_number").reindex(number)
    for c in whole.columns:
        if not (c.endswith("__hump_under_way") or c in lm.FIRST_STEP_KEYS):
            look(f"afterwards | hump whole life | {c}", whole[c])
    return found, read


def test_every_direction_by_another_name_is_set_aside_for_direction_and_laid_for_start_in_each_kind(stacked, tmp_path):
    layers, out, ran = stacked
    for kind in st.DIRECTION_BY_ANOTHER_NAME:
        stem = kind.replace(" ", "_")
        for job in ("start", "direction"):
            if kind == KIND:
                folder = out
            else:
                folder = tmp_path
                st.stack_heavy(layers, folder, DAYS[0], kind, job, "named", 1)
            meta = json.loads((folder / "afterwards" / "stack" / f"stack-readings-{stem}-{DAYS[0]}-{job}-slice0of1.json").read_text())
            aside = {s["reading"] for s in meta["set_aside"]}
            laid = {r["reading"] for r in meta["readings"]}
            for name in st.DIRECTION_BY_ANOTHER_NAME[kind]:
                assert (name in aside and name not in laid) if job == "direction" else (name in laid and name not in aside), (kind, job, name)
            if kind != KIND and job == "direction":
                other = "ask" if kind == "run of the best bid" else "bid"
                assert f"calc-quote_runs.{other}_run_distance | at the tick" in laid            # the other quote's run distance is not the move's direction: laid


def test_on_the_real_files_the_columns_that_sort_up_from_down_are_the_ones_the_rule_names():
    t1 = Path("/home/user/out/start/T1")
    if not (t1 / "research-layers-moves-20231002-part000.parquet").exists():
        pytest.skip("the real T1 files are not on this machine")
    for kind, named in st.DIRECTION_BY_ANOTHER_NAME.items():
        per = []
        for d in DAYS:
            found, read = _direction_by_another_name(t1, d, kind)
            assert set(named) <= read
            per.append(found)
        assert set.intersection(*per) == set(named), (kind, sorted(set.intersection(*per)))


def test_no_key_field_of_a_line_is_a_reading_and_no_laid_reading_is_the_moves_direction_by_another_name(stacked):
    layers, out, ran = stacked
    for job in ("start", "direction"):
        for d in DAYS:
            meta = _readings_json(out, job, d)
            assert not [r["reading"] for r in meta["readings"] if re.search(r"\| (move|move_direction|move_kind|move_number|trade_side|trade)$|^(move|move_kind|move_direction|move_number|trade_side)$", r["reading"])]
            # EVERY key field of the START run's three kinds of line has its own line: exactly what a plain read of the parquet schemas gives
            want = set()
            for kind_of_line, prefix, tail in (("wide", "", ""), ("book", "book | ", "-book"), ("mbo", "mbo | ", "-mbo")):
                files = sorted(layers.glob(f"research-layers-moves-{d}{tail}-part*.parquet"))
                assert files
                want |= {prefix + c for f in files for c in pq.read_schema(f).names if c in lay.LINE_KEY_FIELDS}
                assert any(n.startswith(prefix) for n in want)
            keyed = meta["set_aside_keys_of_the_lines"]
            assert len(keyed) == len(want) and {s["reading"] for s in keyed} == want and {s["why"] for s in keyed} == {lay.KEY_REASON}
            assert ran[(job, d)]["lines"]["key_fields_of_the_lines_set_aside"] == len(want)
            with open(out / "afterwards" / "stack" / f"stack-set-aside-trade_leg-{job}.csv") as fh:
                listed = [r for r in csv.DictReader(fh) if r["trade_day"] == d and r["why"] == lay.KEY_REASON]
            assert len(listed) == len(want) and {r["reading"] for r in listed} == want
            # and what else never became a reading: the order number on both sides of the book, the two hump sentences
            rest = {f"book | {side} | level n | front_order_number" for side in "AB"} | {f"shape | hump under way {w} | how it was decided" for w in ("at the tick before the first step", "just before the first step")}
            assert {s["reading"] for s in meta["set_aside_not_readings"]} == rest
            assert not rest & {r["reading"] for r in meta["readings"]}
            with open(out / "afterwards" / "stack" / f"stack-set-aside-trade_leg-{job}.csv") as fh:
                assert rest <= {r["reading"] for r in csv.DictReader(fh) if r["trade_day"] == d}
    t1 = Path("/home/user/out/start/T1")
    if not (t1 / "research-layers-moves-20231002-part000.parquet").exists():
        pytest.skip("the real T1 files are not on this machine")
    # on the real files (all the moves of the kind on each of the three trade days): a reading whose every value holds moves of one direction only, on every trade day
    per = {}
    for d in DAYS:
        D, R = st.load(t1, d, KIND)
        C, names, ks = st.code_matrix(R, D, "direction")
        up = np.asarray(D.direction).astype(str) == "up"
        found = set()
        for j, n in enumerate(names):
            if st.set_aside_rule(n):
                continue
            col = C[:, j].astype(np.int64)
            cu, cd = np.bincount(col[up], minlength=int(ks[j])), np.bincount(col[~up], minlength=int(ks[j]))
            if (cu + cd > 0).sum() > 1 and not ((cu > 0) & (cd > 0)).any():
                found.add(n)
        per[d] = found
        del D, R, C
    every_day = set.intersection(*per.values())
    assert every_day <= set(st.DIRECTION_BY_ANOTHER_NAME[KIND]), sorted(every_day)        # any found is named by the rule: the check lists it
    assert not any(st.set_aside_rule(n) is None and n not in st.DIRECTION_BY_ANOTHER_NAME[KIND] for n in every_day)
