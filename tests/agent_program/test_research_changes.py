"""Checks of tools/decider/research_changes.py on the REAL kept table of trade day 2023-10-02 (no made-up data).

The further read's lead (2026-11-30): what differs between a step where the move went on and one where it ended is
looked for in WHAT CHANGES AT THE TICK. The table is read from git (markets-data c373dcb); only the half hour's lines.
"""
import os
import subprocess

import pyarrow.parquet as pq
import pytest

from tools.decider import research_read as rr
from tools.decider import research_changes as rc

DATA = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
COMMIT = "c373dcb"
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    have = subprocess.run(["git", "-C", DATA, "cat-file", "-e", COMMIT + ":research-steps-20231002.parquet"],
                          capture_output=True)
    if have.returncode != 0:
        pytest.skip("markets-data commit %s (branch research-steps-20231002) is not in the checkout at %s" % (COMMIT, DATA))
    path = str(tmp_path_factory.mktemp("t48") / "research-steps-20231002.parquet")
    with open(path, "wb") as f:
        subprocess.run(["git", "-C", DATA, "show", COMMIT + ":research-steps-20231002.parquet"], stdout=f, check=True)
    return rc.changes(path, FROM_NS, TO_NS), path


def test_the_bid_and_the_ask_of_one_thing_are_laid_against_each_other(got):
    res, path = got
    pair = ("step_line.best_bid_size", "step_line.best_ask_size")
    assert pair in res["pairs"]
    t = pq.read_table(path, columns=[rr.KNOWN, rr.POSITION, rr.KIND, pair[0], pair[1]],
                      filters=[(rr.KNOWN, ">=", FROM_NS), (rr.KNOWN, "<", TO_NS)]).to_pylist()
    t.sort(key=lambda r: (r[rr.KNOWN], r[rr.POSITION], r[rr.KIND]))
    want = ["the first larger" if r[pair[0]] > r[pair[1]] else "the second larger" if r[pair[0]] < r[pair[1]] else "the same" for r in t]
    assert res["readings"]["which is larger: %s against %s" % pair] == want


def test_a_change_is_read_from_the_same_moves_step_before_and_a_first_step_has_none(got):
    res, _ = got
    lines = res["lines"]
    name = "change since the move's step before: step_line.best_bid_size"
    r = res["readings"][name]
    assert all((x == rc.FIRST) == (line["step"] == 1 or line["line"] in res["no_step_before_in_the_stretch"])
               for x, line in zip(r, lines))
    assert set(r) <= {rc.FIRST, "rose", "fell", "the same", rr.NONE}


def test_the_groups_are_the_cells_and_the_later_steps_of_each_cell_and_the_line_set_apart_is_in_none(got):
    res, _ = got
    whole = [g for g in res["groups"] if g["of"] == "the cell whole"]
    assert sum(len(g["went_on"]) + len(g["ended"]) for g in whole) == 247
    assert not [g for g in res["groups"] if 243 in g["went_on"] + g["ended"]]
    step = {r["line"]: r["step"] for r in res["lines"]}
    for g in res["groups"]:
        if g["of"] == "the steps after the first":
            assert all(step[x] >= 2 for x in g["went_on"] + g["ended"])


def test_what_is_said_to_part_or_to_part_all_but_a_few_lines_does(got):
    res, _ = got
    number = [r["line"] for r in res["lines"]]
    for g in res["groups"]:
        on, ended = set(g["went_on"]), set(g["ended"])
        for name, wrong in g["columns_with_two_lines_or_fewer_on_the_wrong_side"]:
            per = {}
            for line, reading in zip(number, res["readings"][name]):
                if line in on or line in ended:
                    per.setdefault(reading, [0, 0])[0 if line in on else 1] += 1
            assert sum(min(a, b) for a, b in per.values()) == wrong <= 2
        assert len(g["slides"]) == len(on) + len(ended) - 1


def test_the_slides_are_the_real_results_moved_and_a_slide_equal_to_the_real_ones_is_marked(got):
    """Breaks when the slid results are the real ones: every slide would then be marked as equal, and none would differ."""
    import numpy as np
    res, _ = got
    differing = 0
    for g in res["groups"]:
        lines = sorted(g["went_on"] + g["ended"])
        labels = np.array([1 if x in set(g["went_on"]) else 0 for x in lines])
        for s, one in enumerate(g["slides"], 1):
            slid = np.roll(labels, s)
            assert one["same_as_the_real_results"] == bool((slid == labels).all()), g["group"]
            assert one["lines_whose_result_moved"] == int((slid != labels).sum())
            differing += not one["same_as_the_real_results"]
    assert differing > 0


def test_no_after_column_is_read_into_a_reading(got):
    res, path = got
    schema = pq.read_schema(path)
    afters = [f.name for f in schema if f.name.startswith(rr.AFTER) and (f.type.to_pandas_dtype() is not object)]
    assert afters, "the table holds no numeric `after.` column: this check would be empty"
    used = set()
    for name in res["readings"]:
        for part in name.split(": ", 1)[1].replace(" against ", "|").split("|"):
            used.add(part)
    assert used and not [u for u in used if u.startswith(rr.AFTER)]
    assert not [a for a in afters if a in used]


def test_each_slides_counts_are_those_of_the_slid_results_counted_again_here(got):
    """Breaks when a slide is counted against the real results (the slid results made but not the ones counted)."""
    import numpy as np
    res, _ = got
    checked = 0
    for g in res["groups"]:
        members = sorted(g["went_on"] + g["ended"])
        labels = np.array([1 if x in set(g["went_on"]) else 0 for x in members])
        codes = np.zeros((len(g["laid"]), len(members)), dtype=np.int64)
        for j, name in enumerate(g["laid"]):
            seen = {}
            for i, line in enumerate(members):
                codes[j, i] = seen.setdefault(res["readings"][name][line - 1], len(seen))
        says = np.array([len(set(codes[j])) > 1 for j in range(len(g["laid"]))])
        for one in g["slides"]:
            w = rc._wrong_side(codes, np.roll(labels, one["slide"]))
            assert one["part"] == int(((w == 0) & says).sum()), (g["group"], one["slide"])
            assert one["one_line_wrong"] == int(((w == 1) & says).sum())
            assert one["two_lines_wrong"] == int(((w == 2) & says).sum())
            checked += 1
    assert checked > 0
