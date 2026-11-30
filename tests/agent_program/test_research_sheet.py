"""Checks of tools/decider/research_sheet.py on the REAL stored rows of trade day 2023-10-02: the first 3,000 ticks the
rows gate passes (no made-up data). The daily files are at /home/user/out/rows/20231002, the afterwards columns at
/home/user/out/after/20231002; a check is skipped, with its reason, where they are not on the machine.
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
from tools.decider import research_read as rr
from tools.decider import research_sheet as rs

DAY = "20231002"
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
AFTER = Path(os.environ.get("RESEARCH_AFTER", "/home/user/out/after")) / DAY
TICKS, DEPTH, SLIDES = 3000, 6, 4

pytestmark = pytest.mark.skipif(not (ROWS.exists() and AFTER.exists()),
                                reason="the stored daily files of %s are not on this machine" % DAY)


def _listing(folder):
    return sorted((str(p.relative_to(folder)), p.stat().st_size, p.stat().st_mtime_ns) for p in folder.rglob("*") if p.is_file())


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    before = _listing(ROWS)
    out = tmp_path_factory.mktemp("sheet") / "out"
    got = rs.run(DAY, ROWS, AFTER, out, depth=DEPTH, slides=SLIDES, first_ticks=TICKS)
    got["out"], got["before"] = out, before
    return got


@pytest.fixture(scope="module")
def reading(made):
    return {c.name: c for c in made["res"]["columns"]}


def _words(c):
    return np.array(c.words, object)[c.codes.astype(np.int64)]


def test_a_ticks_readings_are_the_same_when_the_rows_after_it_are_cut_off(made):
    short = rs.read_columns(ROWS, DAY, first_ticks=2000)
    full = {c.name: c for c in made["res"]["columns"]}
    assert len(short["columns"]) == len(full)
    for c in short["columns"]:
        if c.codes is None:
            assert full[c.name].codes is None
            continue
        assert _words(c).tolist() == _words(full[c.name])[:2000].tolist(), c.name


def test_the_readings_are_those_of_research_read_on_the_same_ticks(made, reading):
    gp = made["res"]["gp"]
    for name, table in (("rows.what_happened", "rows"), ("rows.best_bid_size", "rows"), ("rows.best_bid", "rows")):
        t = pq.read_table(ROWS / ("rows-%s-part000.parquet" % DAY), columns=["position_on_tape", name.split(".", 1)[1]])
        pos = t.column(0).to_numpy()
        keep = np.isin(pos, gp)
        col = t.column(1).to_pylist()
        values = [v for v, k in zip(col, keep) if k][:TICKS]
        _as, want, why = rr.read_column(t.schema.field(1), values)
        if want is None:
            assert not reading[name].laid
            continue
        assert _words(reading[name]).tolist() == want, name


def test_every_column_has_a_line_in_the_disposition_list_in_the_daily_files_order(made):
    disp = made["disp"]
    names = [d["column"] for d in disp]
    assert len(names) == len(set(names))
    daily = pq.ParquetFile(ROWS / ("rows-%s-part000.parquet" % DAY)).schema_arrow.names
    assert names[:len(daily)] == ["rows." + n for n in daily]
    assert all(d["disposition"] in ("laid", "not laid") and (d["disposition"] == "laid" or d["why"]) for d in disp)
    assert "calc-research_columns" in made["res"]["tables"] and "calc-quote_runs" in made["res"]["tables"]
    assert not any(d["column"].startswith("after.") for d in disp)


def _plain_cell(direction, quote="best_bid"):
    """The ticks of one run cell and the unit and result of each, counted from the stored files by a second route."""
    q = "bid" if quote == "best_bid" else "ask"
    gp = rs.read_columns(ROWS, DAY, first_ticks=TICKS)["gp"]
    runs = pq.read_table(ROWS / ("calc-quote_runs-%s-part000.parquet" % DAY)).to_pandas().set_index("position_on_tape")
    a = pq.read_table(AFTER / ("after-ticks-%s-part000.parquet" % DAY)).to_pandas().set_index("after.position_on_tape")
    out = []
    for i, p in enumerate(gp):
        if runs.loc[p, "%s_run_direction" % q] != direction:
            continue
        line = a.loc[p, "after.move_in_progress_on_%s.next_line" % quote]
        between = a.loc[p, "after.move_in_progress_on_%s.next_line_ticks_between" % quote]
        out.append((int(p), line[0], (int(runs.loc[p, "%s_run_start_position" % q]), i + int(between[0]) + 1)))
    return out


def test_one_column_counts_equal_a_plain_second_count(made, reading):
    rows = made["one"]
    cell = "best_bid | the run in progress | up"
    ticks = _plain_cell("up")
    pos_index = {int(p): i for i, p in enumerate(made["res"]["gp"])}
    for name in ("rows.what_happened", "change since the tick before: rows.best_bid_size",
                 "which is larger: rows.best_bid_size against rows.best_ask_size"):
        c = reading[name]
        assert c.laid, name
        w = _words(c)
        want = {}
        for p, line, unit in ticks:
            d = want.setdefault(w[pos_index[p]], dict(t=[0, 0], u=[set(), set()], r=[set(), set()]))
            side = 0 if line == "step" else 1
            d["t"][side] += 1
            d["u"][side].add(unit)
            d["r"][side].add(unit[0])
        got = {r[2]: [int(x) for x in r[5:]] for r in rows if r[0] == cell and r[1] == name}
        assert set(got) == set(want), name
        for word, d in want.items():
            assert got[word] == [d["t"][0], d["t"][1], len(d["u"][0]), len(d["u"][1]), len(d["r"][0]), len(d["r"][1])], (name, word)
        assert sum(g[0] + g[1] for g in got.values()) == len(ticks)


def test_slide_0_is_the_real_results_and_each_slide_has_its_own_line(made):
    cells = [c for f in made["families"] for c in f["cells"]]
    assert cells
    lines = [r for r in made["rows"] if r["line_kind"] == "slide"]
    for cell in cells:
        assert np.array_equal(rs.slid_results(cell, 0), cell["res"])
        mine = [r for r in lines if r["cell"] == cell["name"]]
        assert [r["slide"] for r in mine] == list(range(SLIDES + 1))
        for s in range(1, SLIDES + 1):                      # whole units move: a unit's ticks still share one result
            slid = rs.slid_results(cell, mine[s]["shift_in_units"])
            for u in range(cell["U"]):
                assert len(set(slid[cell["unit"] == u].tolist())) == 1
        cands, _n, _c = rs.candidates(made["res"], cell)
        t = rs.take(cell, cands, cell["res"], DEPTH)
        s0 = mine[0]
        assert [s0["depth%d_column" % (d + 1)] for d in range(len(t["taken"]))] == [cands[j][0].name for j in t["taken"]]
        assert [s0["depth%d_ticks_on_the_smaller_side" % (d + 1)] for d in range(len(t["taken"]))] == t["wrongs"]
        assert s0["shift_in_units"] == 0 and "bound" in s0 and str(DEPTH) in s0["bound"]


def test_the_groups_count_every_tick_of_the_cell_at_each_depth(made):
    groups = [r for r in made["rows"] if r["line_kind"] == "group"]
    for f in made["families"]:
        for cell in f["cells"]:
            for d in {r["depth"] for r in groups if r["cell"] == cell["name"]}:
                mine = [r for r in groups if r["cell"] == cell["name"] and r["depth"] == d]
                assert sum(r["ticks_a"] + r["ticks_b"] for r in mine) == len(cell["members"])


def test_the_groups_laid_on_their_own_trade_day_give_back_their_own_counts(made, tmp_path):
    p = made["out"] / ("research-daily-together-%s.csv.gz" % DAY)
    got = rs.run(DAY, ROWS, AFTER, tmp_path / "again", depth=DEPTH, slides=SLIDES, first_ticks=TICKS, lay=p)["laid"]
    assert got
    for r in got:
        assert r["note"] == ""
        for k in ("ticks_a", "ticks_b", "units_a", "units_b", "runs_a", "runs_b"):
            assert str(r["this_" + k]) == str(r["first_" + k]), (r["cell"], r["joint_reading"], k)


def test_the_files_of_a_trade_days_own_taking_are_after_files_and_say_why(made):
    out = made["out"]
    own = sorted(out.glob("after-ticks-research-own-choice-%s-part*.parquet" % DAY))
    res = sorted(out.glob("after-ticks-research-%s-part*.parquet" % DAY))
    assert [f.name for f in own] == ["after-ticks-research-own-choice-%s-part000.parquet" % DAY]
    assert [f.name for f in res] == ["after-ticks-research-%s-part000.parquet" % DAY]
    assert not list(out.glob("calc-research_together-%s-part*.parquet" % DAY))
    for f in own + res:
        t = pq.read_table(f)
        assert t.num_rows == TICKS and t.schema.names[0] == "after.position_on_tape"
        assert t.column(0).to_numpy().tolist() == made["res"]["gp"].tolist()
        assert all(n.startswith("after.research.") for n in t.schema.names[1:])
    to = pq.read_table(own[0])
    for q in rs.QUOTES:
        assert "after.research.own_choice.%s_run_depth%d" % (q, DEPTH) in to.schema.names
        assert "after.research.%s.run.result" % q in pq.read_table(res[0]).schema.names
    receipt = json.loads((out / ("research-daily-RECEIPT-%s.json" % DAY)).read_text())
    byname = {f["path"]: f for f in receipt["files"]}
    for f in own + res:
        assert byname[f.name]["rows"] == TICKS and byname[f.name]["bytes"] == f.stat().st_size and "afterwards/" in byname[f.name]["to_be_placed"]
    assert "chosen with this trade day's own results" in byname[own[0].name]["why"]
    assert all(set(f) >= {"path", "rows", "bytes", "sha256", "source"} for f in receipt["files"])
    assert receipt["depth_bound"] == DEPTH and receipt["tables_lined_up"][0] == "rows"
    assert "another trade day" in receipt["research_together_note"]


def _lay_only(found_file, out, ticks):
    return rs.run(DAY, ROWS, AFTER, out, first_ticks=ticks, lay=[found_file], lay_only=True)


def test_the_file_beside_the_rows_is_made_by_laying_another_trade_days_taking(found_on_the_third, tmp_path):
    got = _lay_only(found_on_the_third, tmp_path / "o", TICKS)
    f = tmp_path / "o" / ("calc-research_together-found-on-20231003-%s-part000.parquet" % DAY)
    t = pq.read_table(f)
    assert t.num_rows == TICKS and t.schema.names[0] == "position_on_tape"
    assert t.column(0).to_numpy().tolist() == got["res"]["gp"].tolist()
    assert not [n for n in t.schema.names if n.startswith("after.") or "result" in n]
    receipt = json.loads(next((tmp_path / "o").glob("research-daily-laid-RECEIPT-*.json")).read_text())
    entry = [x for x in receipt["files"] if x["path"] == f.name][0]
    assert "beside the rows" in entry["to_be_placed"] and entry["found_on_trade_day"] == "20231003"
    assert "nothing of this trade day's results enters it" in entry["why"]
    assert not list((tmp_path / "o").glob("calc-research_together-%s-*" % DAY))


def test_the_file_beside_the_rows_holds_the_same_stored_values_when_every_row_after_the_tick_is_cut_off(found_on_the_third, tmp_path):
    """THE GATE. The file as a run wrote it on the first 3,000 ticks against the file a run writes when every row after
    tick 2,000 is cut off: the same stored values (the indices and the word list's start), not only the same words. A tick
    that takes the next row's codes, or a word list numbered over the whole part, breaks it."""
    name = "calc-research_together-found-on-20231003-%s-part000.parquet" % DAY
    _lay_only(found_on_the_third, tmp_path / "full", TICKS)
    _lay_only(found_on_the_third, tmp_path / "cut", 2000)
    full, cut = pq.read_table(tmp_path / "full" / name), pq.read_table(tmp_path / "cut" / name)
    assert full.schema.names == cut.schema.names and cut.num_rows == 2000 and not [n for n in cut.schema.names if n.startswith("after.")]
    seen = 0
    for n in cut.schema.names:
        a, b = full.column(n).combine_chunks(), cut.column(n).combine_chunks()
        if hasattr(a, "indices"):
            assert a.indices.to_pylist()[:2000] == b.indices.to_pylist(), n
            assert a.dictionary.to_pylist()[:len(b.dictionary)] == b.dictionary.to_pylist(), n
            used = sorted({i for i in b.indices.to_pylist() if i is not None})          # the word list holds only words a written row used,
            assert used == list(range(len(b.dictionary))), n
            first_seen = sorted({i for i in a.indices.to_pylist()[:2000] if i is not None})   # and it is exactly the words the first 2,000 rows used
            assert b.dictionary.to_pylist() == [a.dictionary.to_pylist()[i] for i in first_seen], n
            seen += len(b.dictionary)
        else:
            assert a.to_pylist()[:2000] == b.to_pylist(), n
    assert seen > 0


def test_nothing_is_written_under_the_rows_folder_and_an_out_inside_it_is_refused(made, tmp_path):
    assert _listing(ROWS) == made["before"]
    for bad in (ROWS / "inside", AFTER / "inside"):
        with pytest.raises(checks.CheckFailed):
            rs.run(DAY, ROWS, AFTER, bad, first_ticks=50)
        assert not bad.exists()
    assert _listing(ROWS) == made["before"]


def test_the_guard_breaks_when_the_slides_are_counted_against_the_real_results(made):
    """A slide line is made from the slid results: its tick counts are those of the slid results, which are the real units'
    results moved along (a permutation of them) and are not the real ones. Counting the real results in a slide leaves
    every slide line equal to slide 0's, which this check refuses."""
    lines = [r for r in made["rows"] if r["line_kind"] == "slide"]
    differs = 0
    for f in made["families"]:
        for cell in f["cells"]:
            mine = [r for r in lines if r["cell"] == cell["name"]]
            real = (mine[0]["ticks_a"], mine[0]["ticks_b"])
            assert real == (int((cell["res"] == 0).sum()), int((cell["res"] == 1).sum()))
            for r in mine[1:]:
                slid = rs.slid_results(cell, r["shift_in_units"])
                assert sorted(cell["unit_res"].tolist()) == sorted(
                    slid[np.unique(cell["unit"], return_index=True)[1]].tolist())          # a permutation of the real units' results
                assert (r["ticks_a"], r["ticks_b"]) == (int((slid == 0).sum()), int((slid == 1).sum()))
                if not np.array_equal(slid, cell["res"]):
                    assert not r["equal_to_the_real_results"]
                    differs += (r["ticks_a"], r["ticks_b"]) != real
                else:
                    assert r["equal_to_the_real_results"].startswith("yes")
    assert differs > 0, "every slide counts the same ticks as slide 0: the slides are the real results"
    assert all(r["what_the_slide_cannot_show"].startswith("what a slide cannot show") for r in lines)


def test_each_turn_names_the_column_taken_and_the_next_four_and_every_column_left_out_of_a_cell_is_named(made):
    turns = [r for r in made["rows"] if r["line_kind"] == "turn" and r["slide"] == 0]
    assert turns
    for cell in {r["cell"] for r in turns}:
        for d in {r["depth"] for r in turns if r["cell"] == cell}:
            mine = [r for r in turns if r["cell"] == cell and r["depth"] == d]
            assert [r["rank"] for r in mine] == list(range(1, len(mine) + 1)) and len(mine) <= 5
            assert [r["ticks_on_the_smaller_side"] for r in mine] == sorted(r["ticks_on_the_smaller_side"] for r in mine)
    names = {c.name for c in made["res"]["columns"]}
    for f in made["families"]:
        for cell in f["cells"]:
            cands, _n, _c = rs.candidates(made["res"], cell)
            left = {r["column"] for r in made["cell_disp"] if r["cell"] == cell["name"]}
            assert left | {c.name for c, _r, _k in cands} == names and not left & {c.name for c, _r, _k in cands}
    assert all(r["not_taken_because"] for r in made["cell_disp"])


@pytest.fixture(scope="module")
def found_on_the_third(tmp_path_factory):
    """A real groups file of another trade day (2023-10-03, its first 3,000 ticks), made by this program."""
    rows, after = ROWS.parent / "20231003", AFTER.parent / "20231003"
    if not (rows.exists() and after.exists()):
        pytest.skip("the stored daily files of 20231003 are not on this machine")
    out = tmp_path_factory.mktemp("third") / "out"
    rs.run("20231003", rows, after, out, depth=DEPTH, slides=SLIDES, first_ticks=TICKS)
    return out / "research-daily-together-20231003.csv.gz"


def test_lay_only_gives_back_the_own_counts_and_two_groups_files_give_two_blocks(made, found_on_the_third, monkeypatch):
    own = made["out"] / ("research-daily-together-%s.csv.gz" % DAY)
    first = {(r["cell"], r["depth"], r["joint_json"]): r for r in csv.DictReader(gzip.open(own, "rt", newline=""))
             if r["line_kind"] == "group"}
    kept = {p.name: p.read_bytes() for p in made["out"].iterdir()}

    def no_taking(*a, **k):
        raise AssertionError("--lay-only does the day's own taking again")
    monkeypatch.setattr(rs, "together", no_taking)
    got = rs.run(DAY, ROWS, AFTER, made["out"], depth=DEPTH, slides=SLIDES, first_ticks=TICKS, lay=[own, found_on_the_third],
                 lay_only=True)
    laid = got["laid"]
    mine = [r for r in laid if r["found_on_trade_day"] == DAY]
    other = [r for r in laid if r["found_on_trade_day"] == "20231003"]
    assert len(mine) == len(first) and other and {r["found_on_trade_day"] for r in laid} == {DAY, "20231003"}
    for r in mine:                                      # its own groups file gives back its own counts
        assert r["note"] == "" and r["larger_side_is_the_same"] in ("the same side", "equal counts on a side: no larger side")
        for k in ("ticks_a", "ticks_b", "units_a", "units_b", "runs_a", "runs_b"):
            assert str(r["this_" + k]) == str(r["first_" + k]) == first[(r["cell"], str(r["depth"]), r["joint_json"])][k]
    words = {"the same side", "the other side", "no ticks with this joint reading on this trade day",
             "equal counts on a side: no larger side"}
    assert all(r["larger_side_is_the_same"] in words for r in laid)
    for r in other:                                     # each block has its own counts, nothing added across blocks
        want = "no ticks with this joint reading on this trade day" if int(r["this_ticks_a"]) + int(r["this_ticks_b"]) == 0 else None
        assert want is None or r["larger_side_is_the_same"] == want
    names = sorted(p.name for p in made["out"].iterdir() if "laid-from" in p.name and p.suffix == ".gz")
    assert names == ["research-daily-laid-from-%s-on-%s.csv.gz" % (d, DAY) for d in ("20231002", "20231003")]
    for n, b in kept.items():                           # nothing of the day's own run is replaced
        assert (made["out"] / n).read_bytes() == b
    new = [p.name for p in made["out"].iterdir() if p.name not in kept]       # only laid files, found-on files and their receipt
    assert new and not [n for n in new if n.startswith(("research-daily-together", "research-daily-one-column", "after-ticks"))]


def test_the_command_with_lay_only_prints_what_it_has_and_exits_zero(found_on_the_third, tmp_path, capsys):
    rs.main([DAY, "--rows", str(ROWS), "--after", str(AFTER), "--out", str(tmp_path / "o"), "--first-ticks", str(TICKS), "--lay-only",
             "--lay-groups", str(found_on_the_third)])
    printed = capsys.readouterr().out
    assert '"trade_day"' in printed and "named groups" not in printed
    rs.main([DAY, "--rows", str(ROWS), "--after", str(AFTER), "--out", str(tmp_path / "p"), "--first-ticks", str(TICKS)])
    assert "named groups:" in capsys.readouterr().out


def test_the_outside_columns_are_set_aside_by_name_in_the_taking_and_named_in_the_receipt(made):
    """P1 of run 470: a column rows.x01_ to rows.x13_ is not chosen from in any cell, is listed among the not taken with
    the one reason research_combine uses, and is named in the receipt; its change since the tick before is still laid."""
    from tools.decider import research_combine as rc
    assert rs.SET_ASIDE is rc.SET_ASIDE and rs.SET_ASIDE_WHY == rc.SET_ASIDE_WHY       # one definition for both programs
    outside = [c.name for c in made["res"]["columns"] if rs.SET_ASIDE.match(c.name)]
    assert any(n.startswith("rows.x10_oldest_temperature_reading") for n in outside)
    assert made["receipt"]["set_aside_readings"] == outside and made["receipt"]["set_aside_why"] == rs.SET_ASIDE_WHY
    for f in made["families"]:
        for cell in f["cells"]:
            cands, names, _c = rs.candidates(made["res"], cell)
            assert not {c.name for c, _r, _k in cands} & set(outside) and not set(names) & set(outside)
            mine = {r["column"]: r for r in made["cell_disp"] if r["cell"] == cell["name"]}
            for n in outside:
                assert mine[n]["not_taken_because"] == rs.SET_ASIDE_WHY
    taken = {r["column"] for r in made["rows"] if r["line_kind"] == "turn"}
    assert not taken & set(outside)
    assert any(c.name == "change since the tick before: rows.x10_gw_temp_f" and c.laid for c in made["res"]["columns"])


def test_a_groups_file_made_before_the_outside_columns_were_set_aside_is_not_laid_with_one_as_a_standing_value(made, tmp_path):
    """A real groups file of this trade day with ONE line changed: # change: the first group line's joint_json names rows.x10_gw_temp_f (a real outside column
    of the daily files) in place of its first column, the word and every count as they were; the other lines are as made."""
    src = made["out"] / ("research-daily-together-%s.csv.gz" % DAY)
    with gzip.open(src, "rt", newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys())
    g = next(r for r in rows if r["line_kind"] == "group")
    pairs = json.loads(g["joint_json"])
    pairs[0][0] = "rows.x10_gw_temp_f"                   # change
    g["joint_json"] = json.dumps(pairs)
    old = tmp_path / ("research-daily-together-%s.csv.gz" % DAY)
    with gzip.open(old, "wt", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(checks.CheckFailed, match="set aside by name"):
        rs.takings_from_file(old)
    lines = rs.lay_groups(made["res"], made["families"], old)
    one = [x for x in lines if x["joint_json"] == g["joint_json"]][0]
    assert one["note"].startswith("an outside column set aside by name") and one["this_ticks_a"] == one["this_ticks_b"] == 0
