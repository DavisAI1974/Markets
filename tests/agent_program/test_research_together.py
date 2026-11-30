"""Checks of tools/decider/research_together.py on the REAL kept table of trade day 2023-10-02 (no made-up data).

Greg, 2026-11-30: "it's probably a multitude of columns on the excel sheet happening at the same time".
The table is read from git (markets-data c373dcb); only the half hour's lines. A missing commit is a skip that says so.
"""
import os
import subprocess

import pytest

from tools.decider import research_read as rr
from tools.decider import research_together as rt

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
    return rt.together(path, FROM_NS, TO_NS)


def test_the_six_cells_whole_and_each_slide_has_its_own_count(got):
    assert sum(len(g["went_on"]) + len(g["ended"]) for g in got["groups"]) == 247
    for g in got["groups"]:
        assert len(g["slides"]) == len(g["went_on"]) + len(g["ended"]) - 1
        assert all(set(s) == {"slide", "same_as_the_real_results", "columns_taken", "lines_left_on_the_wrong_side"} for s in g["slides"])


def test_the_columns_taken_together_leave_exactly_the_lines_said_on_the_wrong_side(got):
    number = [r["line"] for r in got["lines"]]
    for g in got["groups"]:
        on, ended = set(g["went_on"]), set(g["ended"])
        per = {}
        for k, line in enumerate(number):
            if line in on or line in ended:
                key = tuple(got["readings"][c][k] for c in g["columns_taken"])
                per.setdefault(key, [0, 0])[0 if line in on else 1] += 1
        assert sum(min(a, b) for a, b in per.values()) == g["lines_left_on_the_wrong_side"]
        assert len(g["columns_taken"]) == len(set(g["columns_taken"]))


def test_a_column_that_names_the_line_is_not_taken(got):
    for g in got["groups"]:
        n = len(g["went_on"]) + len(g["ended"])
        inside = set(g["went_on"]) | set(g["ended"])
        for c in g["columns_taken"]:
            distinct = {r for r, line in zip(got["readings"][c], [x["line"] for x in got["lines"]]) if line in inside}
            assert 2 <= len(distinct) <= n // 2


def test_the_slides_are_the_real_results_moved_and_a_slide_equal_to_the_real_ones_is_marked(got):
    """Breaks when the slid results are the real ones: every slide would then be marked as equal, and none would differ."""
    import numpy as np
    differing = 0
    for g in got["groups"]:
        lines = sorted(g["went_on"] + g["ended"])
        labels = np.array([1 if x in set(g["went_on"]) else 0 for x in lines])
        want = [bool((np.roll(labels, s) == labels).all()) for s in range(1, len(lines))]
        assert [x["same_as_the_real_results"] for x in g["slides"]] == want, g["group"]
        differing += sum(not w for w in want)
    assert differing > 0


def test_each_column_left_out_by_the_half_cap_is_named_with_its_reason(got):
    for g in got["groups"]:
        left = g["columns_left_out"]
        assert all(x["why"] for x in left) and len({x["column"] for x in left}) == len(left)
        n = len(g["went_on"]) + len(g["ended"])
        assert all((x["readings_in_the_group"] < 2) or (x["readings_in_the_group"] > n // 2) for x in left)
        assert len(left) + g["columns_that_say_something"] == len(got["readings"])


def test_each_slides_taking_is_that_of_the_slid_results_made_again_here(got):
    """Breaks when the taking of a slide is made against the real results."""
    import numpy as np
    checked = 0
    differs = 0
    for g in got["groups"]:
        members = sorted(g["went_on"] + g["ended"])
        labels = np.array([1 if x in set(g["went_on"]) else 0 for x in members])
        rows = []
        for name, r in got["readings"].items():
            seen = {}
            code = [seen.setdefault(r[line - 1], len(seen)) for line in members]
            if 2 <= len(seen) <= len(members) // 2:
                rows.append(code)
        codes = np.array(rows, dtype=np.int64)
        real = rt._take(codes, labels)
        for one in g["slides"]:
            t, w = rt._take(codes, np.roll(labels, one["slide"]))
            assert (one["columns_taken"], one["lines_left_on_the_wrong_side"]) == (len(t), w), (g["group"], one["slide"])
            differs += (len(t), w) != (len(real[0]), real[1])
            checked += 1
    assert checked > 0 and differs > 0
