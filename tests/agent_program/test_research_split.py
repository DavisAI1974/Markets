"""Checks of tools/decider/research_split.py on the REAL kept table of trade day 2023-10-02 (no made-up data).

Greg, 2026-11-30: "when we have multiple results for similar data, this is when we do further research to see why it
does one thing sometimes and something else a different time ... Those aren't random occasions."
The table is read from git: markets-data, branch research-steps-20231002, commit c373dcb. ONLY its lines inside the
half hour 18:30 to 19:00 Eastern are loaded. If that commit is not in the checkout the checks SKIP and say so.
"""
import os
import subprocess

import pytest

from tools.decider import research_read as rr
from tools.decider import research_split as rs

DATA = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
COMMIT = "c373dcb"
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000
DIPOLE = "calc-research_columns.dipole_60s"


@pytest.fixture(scope="module")
def split(tmp_path_factory):
    have = subprocess.run(["git", "-C", DATA, "cat-file", "-e", COMMIT + ":research-steps-20231002.parquet"],
                          capture_output=True)
    if have.returncode != 0:
        pytest.skip("markets-data commit %s (branch research-steps-20231002) is not in the checkout at %s" % (COMMIT, DATA))
    path = str(tmp_path_factory.mktemp("t48") / "research-steps-20231002.parquet")
    with open(path, "wb") as f:
        subprocess.run(["git", "-C", DATA, "show", COMMIT + ":research-steps-20231002.parquet"], stdout=f, check=True)
    return rs.split(path, FROM_NS, TO_NS, [DIPOLE])


def _group(split, kind, direction, column="", reading=""):
    got = [g for g in split["groups"] if (g["kind"], g["direction"], g["column"], g["reading"]) == (kind, direction, column, reading)]
    assert len(got) == 1
    return got[0]


def test_each_cell_whole_is_a_group_and_the_line_set_apart_is_in_none(split):
    whole = {(g["kind"], g["direction"]): g for g in split["groups"] if g["column"] == ""}
    assert {k: len(g["went_on"]) + len(g["ended"]) for k, g in whole.items()} == {
        ("run of the best ask", "down"): 67, ("run of the best ask", "up"): 75, ("run of the best bid", "down"): 32,
        ("run of the best bid", "up"): 34, ("trade leg", "down"): 19, ("trade leg", "up"): 20}
    assert not [g for g in split["groups"] if 243 in g["went_on"] + g["ended"]]


def test_a_group_is_a_reading_with_both_results_in_its_cell(split):
    g = _group(split, "run of the best bid", "down", DIPOLE, rr.BELOW)
    assert (len(g["went_on"]), len(g["ended"])) == (7, 6)
    assert all(g["went_on"] and g["ended"] for g in split["groups"])


def test_no_afterwards_column_is_laid_on_a_group_and_every_column_has_its_line(split):
    g = _group(split, "run of the best bid", "down", DIPOLE, rr.BELOW)
    rows = [r for r in split["rows"] if r["group"] == g["group"]]
    assert len({r["laid_column"] for r in rows}) == 1656 - 350
    assert not [r for r in rows if r["laid_column"].startswith("after.")]
    assert all(r["how"] in ("a reading", "an amount", "not laid") for r in rows)
    assert all(r["why"] for r in rows if r["how"] == "not laid")


def test_a_column_said_to_part_the_two_results_does_part_them(split):
    by_group = {g["group"]: g for g in split["groups"]}
    seen = 0
    for r in split["rows"]:
        if r["parts_the_two_results"] != "yes":
            continue
        seen += 1
        g = by_group[r["group"]]
        if r["how"] == "a reading":
            for one in r["readings"]:
                assert not (set(one["went_on"]) and set(one["ended"]))
            named = sorted(x for one in r["readings"] for x in one["went_on"] + one["ended"])
            assert named == sorted(g["went_on"] + g["ended"])
        else:
            on, ended = r["went_on_values"], r["ended_values"]
            assert len(on) == len(g["went_on"]) and len(ended) == len(g["ended"])
            assert max(on) < min(ended) or max(ended) < min(on)
    assert seen > 0


def test_each_slide_of_the_outcomes_along_time_has_its_own_count(split):
    for g in split["groups"]:
        n = len(g["went_on"]) + len(g["ended"])
        assert len(g["slides"]) == n - 1
        assert all({"slide", "same_as_the_real_outcomes", "readings_that_part", "amounts_that_part"} <= set(s) for s in g["slides"])


def test_two_columns_said_to_part_the_two_results_together_do_part_them(split):
    """Where no one column parts a group, two readings taken together are laid the same way (groups of ten lines or more)."""
    by = {(r["group"], r["laid_column"]): r for r in split["rows"] if r["how"] == "a reading"}
    asked = [g for g in split["groups"] if "pairs_that_part" in g]
    assert asked and all(len(g["went_on"]) + len(g["ended"]) >= 10 for g in asked)
    assert all("pairs_that_part" in s for g in asked for s in g["slides"])
    for g in asked:
        on, ended = set(g["went_on"]), set(g["ended"])
        for a, b in g["pairs_that_part"]:
            where = {}
            for name, slot in ((a, 0), (b, 1)):
                for one in by[(g["group"], name)]["readings"]:
                    for line in one["went_on"] + one["ended"]:
                        where.setdefault(line, [None, None])[slot] = one["reading"]
            together = {}
            for line, pair in where.items():
                together.setdefault(tuple(pair), set()).add(line)
            assert all(not (lines & on and lines & ended) for lines in together.values())


def test_the_slides_are_the_real_outcomes_moved_and_a_slide_equal_to_the_real_ones_is_marked(split):
    """Breaks when the slid results are the real ones: every slide would then be marked as equal, and none would differ."""
    import numpy as np
    differing = 0
    for g in split["groups"]:
        lines = sorted(g["went_on"] + g["ended"])
        labels = np.array([1 if x in set(g["went_on"]) else 0 for x in lines])
        want = [bool((np.roll(labels, s) == labels).all()) for s in range(1, len(lines))]
        assert [x["same_as_the_real_outcomes"] for x in g["slides"]] == want, g["group"]
        differing += sum(not w for w in want)
    assert differing > 0


def test_each_column_left_out_of_the_pairs_is_named_with_its_reason(split):
    named = 0
    for g in split["groups"]:
        left = g["columns_not_paired"]
        assert all(x["why"] for x in left)
        if "columns_paired" in g:
            assert g["columns_paired"] + len(left) == len(set(x["column"] for x in left)) + g["columns_paired"]
            assert len({x["column"] for x in left}) == len(left)
        named += len(left)
    assert named > 0
