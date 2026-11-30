"""Ticket 42 P4: `tools/decider/mailbox_git.py`, a decider's mailbox carried by git between a session and a run on a runner.

Real records only: the questions and answers are those of the kept mailbox of the 30 minute test, `decider-mailbox.tar.gz` in
markets-data at commit 83ba287f62352bbc5e71565c760773f65ead0006 (folder trials-20261129/30-minute-test-decider-v2-89be2dcca36f406aa4490669cadbcdaf),
unpacked into this check's own scratch folder (outside git); the first FIVE questions by sequence, each with the answer.json `serve`
wrote for it. The remote is a bare git repository made in the check's scratch folder; nothing reaches any other remote. No run, no
decider, no workflow, no engine, no tape is started; no answer is read for what it says.
The one case the real record does not hold (a file on both sides with other bytes) is in the SEPARATED section at the end.
"""

import hashlib
import json
import os
import subprocess
import tarfile
from pathlib import Path

import pytest

from tools.decider import mailbox_git as mg

MD_COMMIT = "83ba287f62352bbc5e71565c760773f65ead0006"
TAR = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
       "30-minute-test-decider-v2-89be2dcca36f406aa4490669cadbcdaf/decider-mailbox.tar.gz")
BRANCH = "decider-mailbox/check-0001"
FIVE = 5


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    data = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
    r = subprocess.run(["git", "-C", str(data), "show", f"{MD_COMMIT}:{TAR}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {MD_COMMIT[:8]} of markets-data is not in {data}: {r.stderr.decode()[:200]}")
    scratch = tmp_path_factory.mktemp("kept")
    (scratch / "k.tar.gz").write_bytes(r.stdout)
    with tarfile.open(scratch / "k.tar.gz") as tf:
        tf.extractall(scratch / "x", filter="data")
    box = scratch / "x" / "decider-mailbox"
    return box, sorted(int(p.name[2:]) for p in box.glob("q-*"))[:FIVE + 1]


@pytest.fixture
def world(real, tmp_path):
    """-> the runner's folder (the questions only: the platform wrote them), the session's folder (empty at first), the answers `serve`
    wrote (kept apart until the session side is asked to push), the bare remote, a scratch work folder for each side."""
    box, seqs = real
    runner, session = tmp_path / "runner-mailbox", tmp_path / "session-mailbox"
    answers = tmp_path / "answers"
    for n in seqs:
        (runner / f"q-{n}").mkdir(parents=True)
        (runner / f"q-{n}" / "question.json").write_bytes((box / f"q-{n}" / "question.json").read_bytes())
        (answers / f"q-{n}").mkdir(parents=True)
        (answers / f"q-{n}" / "answer.json").write_bytes((box / f"q-{n}" / "answer.json").read_bytes())
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    return dict(box=box, seqs=seqs, runner=runner, session=session, answers=answers, remote=str(remote),
                rwork=tmp_path / "rwork", swork=tmp_path / "swork")


def _hand(world, n):
    """The session's `serve` writes the answer into the session's own folder."""
    dest = world["session"] / f"q-{n}"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "answer.json").write_bytes((world["answers"] / f"q-{n}" / "answer.json").read_bytes())


def _branches(remote):
    out = subprocess.run(["git", "--git-dir", remote, "for-each-ref", "--format=%(refname)"], capture_output=True, text=True)
    return out.stdout.split()


def _tree(remote, branch=BRANCH):
    out = subprocess.run(["git", "--git-dir", remote, "ls-tree", "-r", "--name-only", f"refs/heads/{branch}"],
                         capture_output=True, text=True, check=True)
    return out.stdout.split()


def _runner(w, branch=BRANCH):
    return mg.runner_pass(w["runner"], w["rwork"], w["remote"], branch)


def _session(w, branch=BRANCH):
    return mg.session_pass(w["session"], w["swork"], w["remote"], branch)


def test_questions_go_out_answers_come_back_and_every_file_is_the_real_one_byte_for_byte(world):
    w, seqs = world, world["seqs"]
    r1 = _runner(w)
    assert r1["questions_pushed"] == seqs and r1["waiting_for_an_answer"] == seqs and not r1["refused"]
    s1 = _session(w)
    assert s1["questions_placed"] == seqs and s1["waiting_for_an_answer"] == seqs and s1["answers_pushed"] == []
    for n in seqs:
        assert sha(w["session"] / f"q-{n}" / "question.json") == sha(w["box"] / f"q-{n}" / "question.json")
        _hand(w, n)
    s2 = _session(w)
    assert s2["answers_pushed"] == seqs and s2["waiting_for_an_answer"] == [] and not s2["refused"]
    r2 = _runner(w)
    assert r2["answers_placed"] == seqs and r2["waiting_for_an_answer"] == [] and r2["questions_pushed"] == []
    for n in seqs:
        assert sha(w["runner"] / f"q-{n}" / "answer.json") == sha(w["box"] / f"q-{n}" / "answer.json")
        assert not list((w["runner"] / f"q-{n}").glob("*.part"))
    assert _tree(w["remote"]) == sorted(f"q-{n}/{leaf}" for n in seqs for leaf in ("answer.json", "question.json"))
    assert _branches(w["remote"]) == [f"refs/heads/{BRANCH}"]            # no other branch is made or touched


def test_what_stands_on_the_branch_is_each_files_own_bytes_under_its_own_name(world):
    w, seqs = world, world["seqs"]
    _runner(w)
    _session(w)
    for n in seqs:
        _hand(w, n)
    _session(w)
    for n in seqs:
        for leaf, mine in (("question.json", w["runner"]), ("answer.json", w["session"])):
            on_branch = subprocess.run(["git", "--git-dir", w["remote"], "show", f"{BRANCH}:q-{n}/{leaf}"],
                                       capture_output=True, check=True).stdout
            assert on_branch == (mine / f"q-{n}" / leaf).read_bytes() == (w["box"] / f"q-{n}" / leaf).read_bytes()
    assert (w["box"] / f"q-{seqs[0]}" / "question.json").read_bytes() != (w["box"] / f"q-{seqs[0]}" / "answer.json").read_bytes()


def test_a_later_question_pushes_only_itself_and_the_history_is_only_added_to(world):
    w, seqs = world, world["seqs"]
    first, last = seqs[:-1], seqs[-1]
    (w["runner"] / f"q-{last}" / "question.json").rename(w["runner"] / "held.json")      # not asked yet
    assert _runner(w)["questions_pushed"] == first
    before = subprocess.run(["git", "--git-dir", w["remote"], "rev-parse", BRANCH], capture_output=True, text=True).stdout.strip()
    (w["runner"] / "held.json").rename(w["runner"] / f"q-{last}" / "question.json")
    assert _runner(w)["questions_pushed"] == [last]
    assert subprocess.run(["git", "--git-dir", w["remote"], "merge-base", "--is-ancestor", before, BRANCH]).returncode == 0
    assert _runner(w)["questions_pushed"] == []                         # a second pass with nothing new pushes nothing


def test_only_question_and_answer_files_are_carried_whatever_else_the_folder_holds(world):
    w, seqs = world, world["seqs"]
    for n in seqs:
        for other in ("refused.json", "decision.json", "brief.md"):
            src = w["box"] / f"q-{n}" / other
            (w["runner"] / f"q-{n}" / other).write_bytes(src.read_bytes() if src.exists() else b"a note\n")
    _runner(w)
    assert {t.split("/")[1] for t in _tree(w["remote"])} == {"question.json"}


def test_an_answer_for_a_question_the_branch_does_not_hold_is_not_pushed_and_is_named(world):
    w, seqs = world, world["seqs"]
    _runner(w)
    _session(w)
    _hand(w, seqs[0])
    stray = seqs[-1] + 1000
    (w["session"] / f"q-{stray}").mkdir()
    (w["session"] / f"q-{stray}" / "answer.json").write_bytes((w["answers"] / f"q-{seqs[0]}" / "answer.json").read_bytes())
    report = _session(w)
    assert report["answers_pushed"] == [seqs[0]]
    assert f"q-{stray}/answer.json" in report["refused"]
    assert f"q-{stray}/answer.json" not in _tree(w["remote"])


def test_the_runner_polls_until_the_answer_is_there_and_stops_at_its_time(world):
    w, seqs = world, world["seqs"]
    clock, slept = [0.0], []
    first = seqs[0]

    def sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds
        if len(slept) == 2:                      # the session reads the question and answers it while the runner waits
            _session(w)
            _hand(w, first)
            _session(w)

    reports = mg.watch(lambda: mg.runner_pass(w["runner"], w["rwork"], w["remote"], BRANCH), 2.0, 7.0,
                       clock=lambda: clock[0], sleep=sleep)
    assert [r["answers_placed"] for r in reports].count([first]) == 1
    assert reports[0]["answers_placed"] == [] and first in reports[0]["waiting_for_an_answer"]
    assert first not in reports[-1]["waiting_for_an_answer"] and clock[0] >= 7.0 and len(reports) == 5
    assert sha(w["runner"] / f"q-{first}" / "answer.json") == sha(w["box"] / f"q-{first}" / "answer.json")


@pytest.mark.parametrize("name", ["main", "master", "", "decider-mailbox", "decider-mailbox/", "decider-mailbox/../main",
                                  "decider-mailbox/a b", "decider-mailbox//x", "decider-mailbox/x.lock", "Decider-mailbox/x",
                                  "refs/heads/decider-mailbox/x", "ratchet/x", "decider-mailbox/-x"])
def test_a_branch_that_does_not_begin_decider_mailbox_slash_is_refused_and_nothing_is_pushed(world, name):
    with pytest.raises(mg.Refused):
        _runner(world, name)
    with pytest.raises(mg.Refused):
        _session(world, name)
    assert _branches(world["remote"]) == []
    assert mg.main(["runner", "--mailbox", str(world["runner"]), "--work", str(world["rwork"]), "--remote", world["remote"],
                    "--branch", name]) == 2
    assert _branches(world["remote"]) == []


def test_the_command_line_runs_both_sides_and_the_work_folder_may_not_be_in_the_mailbox(world, capsys):
    base = ["--remote", world["remote"], "--branch", BRANCH]
    assert mg.main(["runner", "--mailbox", str(world["runner"]), "--work", str(world["rwork"]), *base]) == 0
    assert mg.main(["session", "--mailbox", str(world["session"]), "--work", str(world["swork"]), *base]) == 0
    out = [json.loads(l) for l in capsys.readouterr().out.splitlines()]
    assert out[0]["questions_pushed"] == world["seqs"] and out[1]["questions_placed"] == world["seqs"]
    assert mg.main(["runner", "--mailbox", str(world["runner"]), "--work", str(world["runner"] / "w"), *base]) == 2
    assert mg.main(["runner", "--mailbox", str(world["runner"]), "--work", str(world["rwork"]), *base, "--watch"]) == 2


def test_the_program_names_no_secret_and_no_cloud_service():
    text = Path(mg.__file__).read_text(encoding="utf8").lower()
    for word in ("token", "password", "secret", "boto3", "aws", "s3://", "ssm", "force", "--force", "rebase"):
        assert word not in text.replace("never forced", "").replace("a secret", ""), word


# ------------------------------------------------------------------------------------------ SEPARATED: a real file changed
def test_a_file_on_both_sides_with_other_bytes_is_refused_named_and_neither_side_is_rewritten(world):
    # change: the session's folder holds q-<first> question.json with ONE byte of the real file's text appended (a newline); every
    # other file, and every other byte, is the real one. The pass must name that file and rewrite neither side.
    w, seqs = world, world["seqs"]
    _runner(w)
    _session(w)
    first = seqs[0]
    mine = w["session"] / f"q-{first}" / "question.json"
    mine.write_bytes(mine.read_bytes() + b"\n")
    report = _session(w)
    assert f"q-{first}/question.json" in report["refused"]
    assert mine.read_bytes() == (w["box"] / f"q-{first}" / "question.json").read_bytes() + b"\n"
    on_branch = subprocess.run(["git", "--git-dir", w["remote"], "show", f"{BRANCH}:q-{first}/question.json"], capture_output=True).stdout
    assert on_branch == (w["box"] / f"q-{first}" / "question.json").read_bytes()
    # and the runner side, the runner's own question changed after it was pushed
    changed = w["runner"] / f"q-{first}" / "question.json"
    changed.write_bytes(changed.read_bytes() + b"\n")
    assert f"q-{first}/question.json" in _runner(w)["refused"]
