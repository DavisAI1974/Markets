"""Checks of tools/decider/research_read.py on the REAL kept table of trade day 2023-10-02 (no made-up data).

The table is read from git: markets-data, branch research-steps-20231002, commit c373dcb (kept there on Greg's word
of 2026-11-29 so it is not made again). ONLY its lines inside the half hour 18:30 to 19:00 Eastern are loaded: the
rest of the trade day is held back unseen. If that commit is not in the checkout the checks SKIP and say so.
"""
import os
import subprocess

import pytest

from tools.decider import research_read as rr

DATA = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
COMMIT = "c373dcb"
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    have = subprocess.run(["git", "-C", DATA, "cat-file", "-e", COMMIT + ":research-steps-20231002.parquet"],
                          capture_output=True)
    if have.returncode != 0:
        pytest.skip("markets-data commit %s (branch research-steps-20231002) is not in the checkout at %s" % (COMMIT, DATA))
    path = str(tmp_path_factory.mktemp("t48") / "research-steps-20231002.parquet")
    with open(path, "wb") as f:
        subprocess.run(["git", "-C", DATA, "show", COMMIT + ":research-steps-20231002.parquet"], stdout=f, check=True)
    return rr.read(path, FROM_NS, TO_NS), path


def test_only_the_lines_of_the_half_hour_are_loaded_and_each_is_its_own(result):
    res, _ = result
    lines = res["lines"]
    assert len(lines) == 248
    assert all(FROM_NS <= r["known_received_time_ns"] < TO_NS for r in lines)
    assert [r["line"] for r in lines] == list(range(1, 249))


def test_the_line_whose_move_ends_in_the_held_back_is_set_apart_and_in_no_cell(result):
    res, _ = result
    apart = [r for r in res["lines"] if r["outcome"] == rr.APART]
    assert len(apart) == 1
    laid = rr.lay(res)
    named = set()
    for row in laid:
        named.update(row["the_lines_that_went_on"].split())
        named.update(row["the_lines_that_ended_there"].split())
    assert str(apart[0]["line"]) not in named


def test_no_afterwards_column_is_laid_and_every_column_has_a_disposition(result):
    res, _ = result
    assert len(res["dispositions"]) == res["columns"] == 1656
    assert not [c for c, _a, _r in res["laid"] if c.startswith("after.")]
    after = [d for d in res["dispositions"] if d["column"].startswith("after.")]
    assert len(after) == 350 and all(d["disposition"] == "not laid" for d in after)
    assert all(d["why"] for d in res["dispositions"] if d["disposition"] == "not laid")


def test_every_reading_of_a_column_in_a_cell_names_the_lines_it_counts_and_they_add_to_the_cell(result):
    res, _ = result
    lines = res["lines"]
    in_cell = {}
    for r in lines:
        if r["outcome"] != rr.APART:
            in_cell.setdefault((r["kind"], r["direction"]), set()).add(r["line"])
    assert sum(len(v) for v in in_cell.values()) == 247
    seen = {}
    for row in rr.lay(res):
        on, ended = row["the_lines_that_went_on"].split(), row["the_lines_that_ended_there"].split()
        assert len(on) == row["lines_went_on"] and len(ended) == row["lines_ended_there"]
        seen.setdefault((row["column"], row["kind"], row["direction"]), []).extend(int(x) for x in on + ended)
    for (column, kind, direction), got in seen.items():
        assert sorted(got) == sorted(in_cell[(kind, direction)]), column


def test_a_number_is_read_only_as_which_side_of_zero_it_stands_on(result):
    res, _ = result
    for _c, read_as, readings in res["laid"]:
        if read_as == "a sign":
            for reading in set(readings):
                assert set(reading.split(" | ")) <= {rr.BELOW, rr.ZERO, rr.ABOVE, rr.NONE, rr.EMPTY}
