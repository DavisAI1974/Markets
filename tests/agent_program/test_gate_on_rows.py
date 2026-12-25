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

from .test_row_feed_run import folder, DAY, FROM_NS, TO_NS, PLAN, _scratch_data, _check_go     # fixtures and constants of the row checks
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


def _session_on_rows(folder, platform, tmp_path, decider, rows=ROWS_ASKED_FOR, no_go=False):
    from tools.decider import feed_rows as fr, row_feed as rf, paper_from_rows as pr
    fr.load_engine(platform)
    to_bound = fr.end_of_first(folder, DAY, FROM_NS, TO_NS, rows)
    plan, source_name, _ = pr.read_plan(platform)
    feed = rf.RowFeed(folder, DAY, platform, rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN), to_ns=to_bound)
    source = pr.Source(feed, FROM_NS, to_bound)
    args = type("Args", (), dict(platform=platform, data=_scratch_data(tmp_path / "data"), from_ns=FROM_NS))()
    go = None
    if not no_go:                    # the check's own go file, held to the rows it asks for (WIRING_BUILD_PLAN C1)
        go = pr.read_go(platform, _check_go(tmp_path, rows_at_most=rows, given_by="a check of test_gate_on_rows.py"),
                        DAY, FROM_NS, TO_NS)
        assert go["a_check"] is True and go["rows_at_most"] == rows <= 50
    session = pr.build_session(args, DAY, plan, source_name, source, go, decider=decider)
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


def test_no_row_reaches_the_session_through_a_direct_call_without_a_go(folder, platform, tmp_path):
    """WIRING_BUILD_PLAN C1 [m16]: rows go through the platform's session only through a go file, a direct call included."""
    with pytest.raises(SystemExit) as e:
        _session_on_rows(folder, platform, tmp_path, None, no_go=True)
    assert "go file" in str(e.value) and "Greg's word" in str(e.value)
    assert not (tmp_path / "data" / "paper-trading").exists()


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


def test_R5_a_failed_write_of_closed_json_does_not_raise_the_answer_is_none_and_the_reason_says_it(real, tmp_path, platform):
    from paper_platform.answers import MailboxDecider
    box, seqs = real
    question = json.loads((box / f"q-{seqs[0]}" / "question.json").read_text())
    folder_ = tmp_path / f"q-{question['sequence']}"
    ticks = iter(range(0, 100))
    # change: while it waits, a folder is put where closed.json goes, so the move into place fails (OSError)
    answer = MailboxDecider(tmp_path, 3, clock=lambda: next(ticks), sleep=lambda s: (folder_ / "closed.json").mkdir(exist_ok=True)).ask(question)  # must not raise
    assert answer["action"] == "none" and answer["by"] == "mailbox"
    # the reason is what the journal line carries (test_P9 reads it there): the wait, and the failed write in its own words
    assert "no answer within 3 seconds" in answer["reason"] and "closed.json could not be written" in answer["reason"]
    assert not (folder_ / "closed.json.part").exists()      # nothing half written is left


def test_S3_after_a_failed_write_of_closed_json_a_late_answer_is_still_listed_apart(real, folder, tmp_path, platform):
    """The journal is the one a real Session wrote on the first 12 rows (no line made by this check): the question of the run's own
    first opening signal (q-1, CX01), asked of the real MailboxDecider that gives up."""
    from paper_platform.answers import MailboxDecider
    box, seqs = real
    remote, runner, sbox = _bare(tmp_path), tmp_path / "rbox", tmp_path / "sbox"
    runner.mkdir()
    n = 1
    folder_ = runner / f"q-{n}"
    ticks = iter(range(0, 100))
    # change: while the real MailboxDecider waits, a folder is put where closed.json goes, so the marker is NOT written
    decider = MailboxDecider(runner, 3, clock=lambda: next(ticks), sleep=lambda s: (folder_ / "closed.json").mkdir(parents=True, exist_ok=True))
    session, source, to_bound, pr = _session_on_rows(folder, platform, tmp_path, decider)
    pr.run_session(session, to_bound)
    journal = session.folder / "events.jsonl"
    given = [r for r in _journal(session) if r["kind"] == "answer"]
    assert given and given[0]["action"] == "none" and given[0]["by"] == "mailbox" and given[0]["asked_at_sequence"] == n
    assert "closed.json could not be written" in given[0]["reason"]
    mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=journal)                      # the question goes out
    (sbox / f"q-{n}").mkdir(parents=True)
    (sbox / f"q-{n}" / "answer.json").write_bytes((box / f"q-{seqs[0]}" / "answer.json").read_bytes())    # a real answer's bytes, too late
    mg.session_pass(sbox, tmp_path / "sw", remote, BRANCH)
    report = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=journal)
    assert report["placed_after_the_question_was_closed"] == [n] and report["answers_placed"] == []


def test_S3_a_closed_json_that_is_not_a_file_counts_as_closed_and_no_journal_line_means_not_closed(real, tmp_path):
    box, seqs = real
    n = seqs[0]
    remote, runner, session = _bare(tmp_path), tmp_path / "rbox", tmp_path / "sbox"
    (runner / f"q-{n}" / "closed.json").mkdir(parents=True)
    (runner / f"q-{n}" / "question.json").write_bytes((box / f"q-{n}" / "question.json").read_bytes())
    mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH)
    (session / f"q-{n}").mkdir(parents=True)
    (session / f"q-{n}" / "answer.json").write_bytes((box / f"q-{n}" / "answer.json").read_bytes())
    mg.session_pass(session, tmp_path / "sw", remote, BRANCH)
    report = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH)
    assert report["placed_after_the_question_was_closed"] == [n] and report["answers_placed"] == []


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


# ---------------------------------------------------------------------------------------------------- P11, the journal
@pytest.fixture(scope="module")
def kept_journal(tmp_path_factory):
    """The kept journal of run 9c738b13 (markets-data commit 05085359a2a77a60f9c4ebc9b0595ce815d78a36), unpacked into scratch."""
    r = subprocess.run(["git", "-C", str(MD), "show", f"05085359a2a77a60f9c4ebc9b0595ce815d78a36:{RUN_9C73}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit 05085359 of markets-data is not in {MD}: {r.stderr.decode()[:200]}")
    path = tmp_path_factory.mktemp("journal") / "events.jsonl"
    path.write_bytes(gzip.decompress(r.stdout))
    return path


def _bare(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    return str(remote)


def test_P11_the_runner_carries_the_journal_beside_the_questions_byte_for_byte_and_the_session_side_receives_it(kept_journal, real, tmp_path):
    box, seqs = real
    remote, runner, session = _bare(tmp_path), tmp_path / "rbox", tmp_path / "sbox"
    (runner / f"q-{seqs[0]}").mkdir(parents=True)
    (runner / f"q-{seqs[0]}" / "question.json").write_bytes((box / f"q-{seqs[0]}" / "question.json").read_bytes())
    got = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=kept_journal)
    assert got["journal_bytes_on_the_branch"] == kept_journal.stat().st_size
    there = tmp_path / "carried" / "events.jsonl"
    seen = mg.session_pass(session, tmp_path / "sw", remote, BRANCH, journal_to=there)
    assert seen["journal_bytes_received"] == kept_journal.stat().st_size and sha(there) == sha(kept_journal)
    assert "journal/events.jsonl" in _tree(remote)
    assert mg.session_pass(session, tmp_path / "sw", remote, BRANCH, journal_to=there)["journal_bytes_received"] == kept_journal.stat().st_size


def test_P11_the_journal_is_only_added_to_a_longer_file_goes_out_beside_the_shorter_one_a_changed_one_is_refused(kept_journal, tmp_path):
    whole = kept_journal.read_bytes()
    cut = whole.rfind(b"\n", 0, len(whole) // 2) + 1              # the first half, ending at a whole line
    remote, runner = _bare(tmp_path), tmp_path / "rbox"
    runner.mkdir()
    part = tmp_path / "part.jsonl"
    part.write_bytes(whole[:cut])
    assert mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=part)["journal_bytes_on_the_branch"] == cut
    assert mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=kept_journal)["journal_bytes_on_the_branch"] == len(whole)
    # change: ONE byte of the first line of the real journal is changed (the "r" of "run" becomes "R"); the rest is the real journal
    changed = tmp_path / "changed.jsonl"
    changed.write_bytes(b"{\"Run" + whole[5:])
    report = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=changed)
    assert "journal/events.jsonl" in report["refused"] and report["journal_bytes_on_the_branch"] == len(whole)
    on_branch = subprocess.run(["git", "--git-dir", remote, "show", f"{BRANCH}:journal/events.jsonl"], capture_output=True).stdout
    assert on_branch == whole


def test_R4_a_refused_journal_pushes_nothing_and_names_the_first_differing_byte_offset(kept_journal, real, tmp_path):
    box, seqs = real
    whole = kept_journal.read_bytes()
    remote, runner = _bare(tmp_path), tmp_path / "rbox"
    runner.mkdir()
    cut = whole.rfind(b"\n", 0, len(whole) // 2) + 1
    part = tmp_path / "part.jsonl"
    part.write_bytes(whole[:cut])
    mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=part)
    # change: ONE byte of the first line of the real journal ("r" of "run" becomes "R"), offset 2; and a real question is now waiting
    changed = tmp_path / "changed.jsonl"
    changed.write_bytes(b"{\"Run" + whole[5:])
    assert whole[2:3] == b"r"
    (runner / f"q-{seqs[0]}").mkdir()
    (runner / f"q-{seqs[0]}" / "question.json").write_bytes((box / f"q-{seqs[0]}" / "question.json").read_bytes())
    report = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=changed)
    assert report["questions_pushed"] == [] and f"q-{seqs[0]}/question.json" not in _tree(remote)
    why = report["refused"]["journal/events.jsonl"]
    assert "offset 2" in why and "nothing was pushed" in why
    # the same pass again says the same and still pushes nothing
    again = mg.runner_pass(runner, tmp_path / "rw", remote, BRANCH, journal=changed)
    assert again["questions_pushed"] == [] and "offset 2" in again["refused"]["journal/events.jsonl"]


def test_P11_serve_reads_the_carried_journal_when_it_is_given_one_and_the_question_names_the_runners_path(kept_journal, tmp_path):
    from tools.decider import serve
    from tools.kgraph import signal_packet as sp
    srv = serve.Server.__new__(serve.Server)
    srv.journals, srv.journal = {}, None
    carried = tmp_path / "carried.jsonl"
    carried.write_bytes(kept_journal.read_bytes())
    srv.journal = carried
    assert srv.rows("/path/on/the/runner/that/is/not/here/events.jsonl") == sp.journal_from_file(kept_journal)
    srv.journal = None
    with pytest.raises(OSError):
        srv.rows("/path/on/the/runner/that/is/not/here/events.jsonl")


def test_P11_serve_names_the_flag_and_without_it_nothing_changes():
    from tools.decider import serve
    import inspect
    assert "--journal" in inspect.getsource(serve.main)
    assert inspect.signature(serve.Server.__init__).parameters["journal"].default is None
