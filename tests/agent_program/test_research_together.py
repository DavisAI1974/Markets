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
        assert all(set(s) == {"slide", "columns_taken", "lines_left_on_the_wrong_side"} for s in g["slides"])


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
