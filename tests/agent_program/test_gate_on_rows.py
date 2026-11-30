"""Ticket 42 P9 to P12: the gate shown on real rows, the whole path end to end, the journal the session side needs, a late answer marked.

Real records only: the rows of trade day 2023-10-02 are the daily files at commit 360fdaa2ba69 (as test_row_feed_run.py reads them,
into this check's scratch folder, outside git); the questions and answers are those of the kept mailbox of the 30 minute test
(markets-data commit 83ba287f..., see test_mailbox_git.py); the journal is the kept journal of run 9c738b13 (markets-data commit named
below). Nothing is run over a stretch: P9 passes the first 12 rows of the stretch, the smallest real stretch that reaches the first
opening signal (rule CX01, buy, asked at the 11th row), and keeps nothing as a result: no order, fill or trade is read.
The platform is the link /home/user/wt/paper-trading-platform, or PLATFORM_DIR.
"""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tools.decider import answer as answer_tool
from tools.decider import mailbox_git as mg

from .test_row_feed_run import folder, DAY, FROM_NS, TO_NS, PLAN, _scratch_data     # fixtures and constants of the row checks
from .test_mailbox_git import real, world, BRANCH, sha, _tree, _branches, _runner, _session, _hand

PLATFORM = Path(os.environ.get("PLATFORM_DIR", "/home/user/wt/paper-trading-platform"))
ROWS_ASKED_FOR = 12       # the smallest N of fr.end_of_first that reaches the signal (N = 11 passes 10 rows and no signal); 12 rows are passed
ROWS_PASSED = 12
MD = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
RUN_9C73 = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
            "30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f/events.jsonl.gz")


@pytest.fixture(scope="module")
def platform():
    if not (PLATFORM / "paper_platform" / "session.py").exists():
        pytest.skip(f"no platform working copy at {PLATFORM}")
    from tools.decider import feed_rows as fr
    fr.load_engine(PLATFORM)                 # puts the platform's root and paper_platform in place as the row checks do
    return PLATFORM


def _session_on_rows(folder, platform, tmp_path, decider, rows=ROWS_ASKED_FOR):
    from tools.decider import feed_rows as fr, row_feed as rf, paper_from_rows as pr
    fr.load_engine(platform)
    to_bound = fr.end_of_first(folder, DAY, FROM_NS, TO_NS, rows)
    plan, source_name, _ = pr.read_plan(platform)
    feed = rf.RowFeed(folder, DAY, platform, rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN), to_ns=to_bound)
    source = pr.Source(feed, FROM_NS, to_bound)
    args = type("Args", (), dict(platform=platform, data=_scratch_data(tmp_path / "data"), from_ns=FROM_NS))()
    session = pr.build_session(args, DAY, plan, source_name, source, None, decider=decider)
    return session, source, to_bound, pr


def _journal(session):
    return [json.loads(l) for l in (session.folder / "events.jsonl").read_text().splitlines()]


def _answerer(mailbox, action, seen, stop):
    """Stands where the session side stands: waits for q-1/question.json, writes the answer.json `serve` would (decision-<n>)."""
    while not stop.is_set():
        q = mailbox / "q-1" / "question.json"
        if q.exists():
            seen.append(json.loads(q.read_text()))
            (mailbox / "q-1" / "answer.json").write_text(json.dumps(
                {"id": "decision-1", "action": action, "asked_at_sequence": seen[0]["sequence"], "by": "check", "why": "a check's answer"}))
            return
        time.sleep(0.01)


def test_P9_the_first_opening_signal_writes_q1_and_an_answer_placed_in_the_folder_is_read_and_acted_on(folder, platform, tmp_path):
    from paper_platform.answers import MailboxDecider
    box = tmp_path / "mailbox"
    box.mkdir()
    seen, stop = [], threading.Event()
    thread = threading.Thread(target=_answerer, args=(box, "skip", seen, stop), daemon=True)
    thread.start()
    session, source, to_bound, pr = _session_on_rows(folder, platform, tmp_path, MailboxDecider(box, 30))
    pr.run_session(session, to_bound)
    stop.set()
    thread.join()
    assert source.rows_in_stretch_run == ROWS_PASSED
    assert seen and seen[0]["sequence"] == 1 and seen[0]["rule"] == "CX01" and seen[0]["side"] == "buy"
    assert (box / "q-1" / "question.json").is_file() and (box / "q-1" / "answer.json").is_file()
    rows = _journal(session)
    asked = [r for r in rows if r["kind"] == "question" and r.get("sequence") == 1] or [r for r in rows if r["kind"] == "question"]
    given = [r for r in rows if r["kind"] == "answer"]
    assert asked and given and given[0]["action"] == "skip" and given[0]["by"] == "check" and given[0]["answer"]["id"] == "decision-1"
    assert given[0]["asked_at_sequence"] == 1 and given[0]["applied"] is True
    assert not [r for r in rows if r["kind"] == "paper order" and r.get("trade_id") == seen[0]["trade_id"]]      # a skip placed no order


def test_P9_with_no_answer_inside_a_short_wait_the_journal_line_says_none(folder, platform, tmp_path):
    from paper_platform.answers import MailboxDecider
    box = tmp_path / "mailbox"
    box.mkdir()
    session, source, to_bound, pr = _session_on_rows(folder, platform, tmp_path, MailboxDecider(box, 0.3, poll_s=0.05))
    pr.run_session(session, to_bound)
    assert (box / "q-1" / "question.json").is_file() and not (box / "q-1" / "answer.json").exists()
    given = [r for r in _journal(session) if r["kind"] == "answer"]
    assert given and given[0]["action"] == "none" and "no answer within 0.3 seconds" in json.dumps(given[0])


# ---------------------------------------------------------------------------------------------------- P12, the platform's side
def test_P12_when_the_decider_gives_up_it_writes_a_small_file_into_the_questions_folder_with_the_time(real, tmp_path, platform):
    from paper_platform.answers import MailboxDecider
    box, seqs = real
    question = json.loads((box / f"q-{seqs[0]}" / "question.json").read_text())
    ticks = iter(range(0, 100))
    decider = MailboxDecider(tmp_path, 3, clock=lambda: next(ticks), sleep=lambda s: None, wall=lambda: 1_700_000_000_123_456_789)
    answer = decider.ask(question)
    assert answer["action"] == "none"
    closed = json.loads((tmp_path / f"q-{question['sequence']}" / "closed.json").read_text())
    assert closed["closed_at_wall_ns"] == 1_700_000_000_123_456_789 and closed["waited_s"] == 3
    assert "no answer within 3 seconds" in closed["reason"]


def test_P12_an_answer_in_time_leaves_no_closing_file(real, tmp_path, platform):
    from paper_platform.answers import MailboxDecider
    box, seqs = real
    question = json.loads((box / f"q-{seqs[0]}" / "question.json").read_text())
    folder_ = tmp_path / f"q-{question['sequence']}"
    decider = MailboxDecider(tmp_path, 3, sleep=lambda s: None)
    real_answer = (box / f"q-{seqs[0]}" / "answer.json").read_text()
    def place(s):
        (folder_ / "answer.json").write_text(real_answer)
    decider.sleep = place
    assert decider.ask(question)["action"] in ("take", "skip")
    assert not (folder_ / "closed.json").exists()


def test_P12_an_answer_placed_into_a_closed_question_is_listed_apart_and_still_kept(world):
    w, seqs = world, world["seqs"]
    _runner(w)
    _session(w)
    late, ontime = seqs[0], seqs[1]
    (w["runner"] / f"q-{late}" / "closed.json").write_text(json.dumps({"closed_at_wall_ns": 1, "waited_s": 3, "reason": "no answer within 3 seconds"}))
    _hand(w, late)
    _hand(w, ontime)
    _session(w)
    report = _runner(w)
    assert report["placed_after_the_question_was_closed"] == [late]
    assert report["answers_placed"] == [ontime]
    assert (w["runner"] / f"q-{late}" / "answer.json").read_bytes() == (w["box"] / f"q-{late}" / "answer.json").read_bytes()
    assert late not in report["waiting_for_an_answer"]
    assert _runner(w)["placed_after_the_question_was_closed"] == []         # said once: it is placed now


def test_P12_with_no_closed_question_the_report_names_none(world):
    _runner(world)
    assert _runner(world)["placed_after_the_question_was_closed"] == []


# ---------------------------------------------------------------------------------------------------- P10, the whole path
def test_P10_a_question_of_the_rows_goes_to_a_bare_remote_is_answered_on_the_other_side_and_the_waiting_session_reads_it(folder, platform, tmp_path):
    """The session of the first 12 rows of trade day 2023-10-02 waits in a MailboxDecider on the runner's folder. A carrier thread runs
    `mailbox_git runner` and `mailbox_git session` against a bare repository made here; the session side answers with the decision file
    `tools.decider.answer` writes, made into answer.json by `serve.Server.answer` (the packet is not built here: that is P11)."""
    from paper_platform.answers import MailboxDecider
    from tools.decider import serve
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    runner_box, session_box = tmp_path / "runner-mailbox", tmp_path / "session-mailbox"
    runner_box.mkdir()
    stop, failures, carried = threading.Event(), [], []

    def carry():
        try:
            while not stop.is_set():
                mg.runner_pass(runner_box, tmp_path / "rwork", str(remote), "decider-mailbox/end-to-end")
                s = mg.session_pass(session_box, tmp_path / "swork", str(remote), "decider-mailbox/end-to-end")
                box = session_box / "q-1"
                if s["questions_placed"] and not (box / "decision.json").exists():
                    carried.append(json.loads((box / "question.json").read_text()))
                    assert answer_tool.main(["--mailbox", str(session_box), "--sequence", "1", "--action", "skip",
                                             "--why", "a check's answer, written as tools/decider/answer.py writes one",
                                             "--rests-on", "none-needed"]) == 0
                    q = json.loads((box / "question.json").read_text())
                    decision = json.loads((box / "decision.json").read_text())
                    serve.Server.answer(type("Side", (), dict(by="check-end-to-end"))(), box, q, decision["action"], decision["why"], None)
                time.sleep(0.05)
        except BaseException as error:          # shown by the check, not lost in the thread
            failures.append(repr(error))

    thread = threading.Thread(target=carry, daemon=True)
    thread.start()
    session, source, to_bound, pr = _session_on_rows(folder, platform, tmp_path, MailboxDecider(runner_box, 60, poll_s=0.05))
    try:
        pr.run_session(session, to_bound)
    finally:
        stop.set()
        thread.join()
    assert not failures, failures
    assert carried and carried[0]["sequence"] == 1 and carried[0]["rule"] == "CX01"
    assert (session_box / "q-1" / "question.json").read_bytes() == (runner_box / "q-1" / "question.json").read_bytes()
    assert (session_box / "q-1" / "decision.json").is_file()
    assert (runner_box / "q-1" / "answer.json").read_bytes() == (session_box / "q-1" / "answer.json").read_bytes()
    assert not (runner_box / "q-1" / "closed.json").exists()
    given = [r for r in _journal(session) if r["kind"] == "answer"]
    assert given and given[0]["action"] == "skip" and given[0]["by"] == "check-end-to-end" and given[0]["applied"] is True
    assert _tree(str(remote), "decider-mailbox/end-to-end") == ["q-1/answer.json", "q-1/question.json"]
    assert _branches(str(remote)) == ["refs/heads/decider-mailbox/end-to-end"]
