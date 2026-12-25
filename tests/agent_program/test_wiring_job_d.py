"""Job D of the wiring build plan (ticket 50; builder run 1019): the book in the packet (D4), which starts send an order and the program that
does not skip (D2), the size among the kind's own starts so far in this run (D3).

Real records only: the stored rows of trade day 2023-10-02 read from the record git dir as test_closing_options.py reads them. Every
platform-session check here puts AT MOST 50 STORED ROWS of the stretch through the session, through a check's own go file
(rows_at_most). Nothing of the whole stretch is run and nothing is kept as a result. The platform is read, never written."""

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

from tests.agent_program import test_closing_options as base_co
from tests.agent_program import test_row_feed_run as base

CALL_PLAN = base_co.CALL_PLAN
SCRATCH = Path("/home/user/tmp-pytest/b1019-jobd")


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return base_co._folder(tmp_path_factory)


def _argv(folder, data, go, *more):
    return ["--rows", str(folder), "--platform", str(base.PLATFORM), "--data", str(data), "--trade-day", base.DAY.isoformat(),
            "--from-ns", str(base.FROM_NS), "--to-ns", str(base.TO_NS), "--expect-rows", "2271", "--first", str(base.FIRST),
            "--plan", CALL_PLAN, "--go", str(go), *more]


def _in_process(folder, work, *more):
    """The run program in this process (at most 50 rows, a check's go), with every question its decider was asked kept."""
    from tools.decider import paper_from_rows as pf
    from tools.decider import row_deciders as rd
    data = base._scratch_data(work / "data")
    go = base._check_go(work, given_by="a check of test_wiring_job_d.py")
    asked, was = [], rd.Decider.ask

    def ask(self, question):
        asked.append(json.loads(json.dumps(question)))       # what the decider was handed, as the platform handed it
        return was(self, question)

    rd.Decider.ask = ask
    try:
        assert pf.main(_argv(folder, data, go, *more)) == 0
    finally:
        rd.Decider.ask = was
    (run,) = list((data / "paper-trading").iterdir())
    rows = [json.loads(l) for l in (run / "events.jsonl").read_text().splitlines()]
    return dict(folder=run, rows=rows, asked=asked, header=json.loads((run / "program-header.json").read_text()))


@pytest.fixture(scope="module")
def default_run(folder, tmp_path_factory):
    return _in_process(folder, tmp_path_factory.mktemp("default"))


# ================================================================================================================= D4 the book
def test_d4_every_question_holds_every_level_of_the_book_at_its_tick_and_the_guard_passes(default_run):
    from tools.kgraph import signal_packet as sp
    journal = {r["signal_sequence"]: r for r in default_run["rows"] if r["kind"] == "question"}
    assert default_run["asked"] and len(journal) == len(default_run["asked"])
    for q in default_run["asked"]:
        row = journal[q["sequence"]]
        state = q.get("state")
        assert state is not None and "state_left_out" not in row, row.get("state_left_out")
        left = [x for x in state["left_out"] if x["name"] == "book"]
        assert state["book"] is not None and not left, left
        assert row["book_levels_bid"] == len(state["book"]["bid"]) > 1 and row["book_levels_ask"] == len(state["book"]["ask"]) > 1
        # every order at every level, and the level's size is its queue's
        assert all(sum(s for _, s in lv["queue"]) == lv["size"] and lv["orders"] == len(lv["queue"]) for side in ("bid", "ask") for lv in state["book"][side])
        assert state["book"]["bid"][0]["price"] == state["inputs"]["tick"]["bid"] and state["book"]["ask"][0]["price"] == state["inputs"]["tick"]["ask"]
        assert sp.state_sha256(state) == row["state_sha256"], "job C's hash is the platform's with the book in the state"
    print("D4: questions", len(journal), "all with the book; levels bid", sorted({r["book_levels_bid"] for r in journal.values()}))
