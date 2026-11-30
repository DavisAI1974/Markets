"""Ticket 42 P3: the gate (a decider's mailbox) in a paced run, `paper_platform/run.py --decider-mailbox`.

What is read: the platform's run.py at the working copy PLATFORM_DIR (default the link /home/user/wt/paper-trading-platform) and run.py as the
platform stood before the flags (commit 8cfba00, read with git show into this check's scratch folder). `main()` of each is
driven with the same command line, with only the things outside it replaced (the go file reader, the git remote, the notices,
the plan reader) and `Session` replaced by a recorder that stops the run at its first call: the check holds what `main()` hands
the Session, and the arguments the go file is read against. No tape file is opened, no row is read, no engine is started, no
decider is asked, no order, fill or trade is made, no answer is read. The 50-row session of tests/agent_program/test_row_feed_run.py
is the row feed's own run (tools/decider/paper_from_rows.py), which does not pass through run.py: run.py's own call of Session is
what this check holds the same.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PLATFORM = Path(os.environ.get("PLATFORM_DIR", "/home/user/wt/paper-trading-platform"))
BEFORE = "8cfba00"
DAY = "2023-10-02"


class Stop(BaseException):
    """Raised by the recording Session: main() has handed over everything it was going to hand it."""


@pytest.fixture(scope="module")
def modules(tmp_path_factory):
    if not (PLATFORM / "paper_platform" / "run.py").exists():
        pytest.skip(f"no platform working copy at {PLATFORM}")
    if str(PLATFORM) not in sys.path:
        sys.path.append(str(PLATFORM))      # after the Markets checkout: `root` is the Markets one, as the row checks have it
    import paper_platform.run as new
    text = subprocess.run(["git", "-C", str(PLATFORM), "show", f"{BEFORE}:paper_platform/run.py"],
                          capture_output=True, text=True)
    if text.returncode:
        pytest.skip(f"commit {BEFORE} is not in {PLATFORM}: {text.stderr[:200]}")
    path = tmp_path_factory.mktemp("before") / "run_before.py"
    path.write_text(text.stdout, encoding="utf8")
    spec = importlib.util.spec_from_file_location("paper_platform.run_before", path)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    return old, new


def _drive(module, argv, monkeypatch, tmp_path):
    """-> (what main() gave read_go, what it gave Session) or the SystemExit of a refusal."""
    seen = {}

    def read_go(path, program, facts):
        seen["go"] = dict(path=str(path), program=program, facts=facts)
        return {"go_id": "check"}

    def session(*a, **k):
        seen["session"] = dict(args=a, **k)
        raise Stop

    plan = tmp_path / "plan.json"
    plan.write_text("{}")
    monkeypatch.setattr(module, "read_go", read_go)
    monkeypatch.setattr(module, "Session", session)
    monkeypatch.setattr(module, "writer_remote", lambda data: "remote")
    monkeypatch.setattr(module, "notify", lambda *a, **k: None)
    monkeypatch.setattr(module, "run_start_ns", lambda: 1_700_000_000_000_000_000)   # the run's own start clock: held still
    monkeypatch.setattr(module, "read_execution_plan", lambda args: ({}, "plan"))
    for key in ("PUSHOVER_APP_TOKEN", "PUSHOVER_USER_KEY"):
        monkeypatch.setenv(key, "x")
    monkeypatch.setattr(sys, "argv", ["run"] + argv)
    try:
        module.main()
    except Stop:
        pass
    return seen["go"], seen["session"]


def _line(tmp_path, *more):
    return ["--data", str(tmp_path / "data"), "--trade-day", DAY, "--message-budget", "50", "--event-budget", "50",
            "--execution-plan", str(tmp_path / "plan.json"), "--greg-go", "--no-phone-page", "--go", str(tmp_path / "go.json"),
            "--start-after-minutes", "30", *more]


def test_with_none_of_the_flags_main_hands_the_go_and_the_session_what_it_handed_them_before(modules, monkeypatch, tmp_path):
    old, new = modules
    before = _drive(old, _line(tmp_path), monkeypatch, tmp_path)
    after = _drive(new, _line(tmp_path), monkeypatch, tmp_path)
    assert after[0] == before[0]
    assert after[1].pop("decider") is None and after[1].pop("decider_mbo_window_s") is None
    assert json.dumps(after[1], sort_keys=True, default=str) == json.dumps(before[1], sort_keys=True, default=str)
    assert before[0]["facts"]["answers"] is False


def test_with_a_mailbox_the_session_is_given_the_same_decider_a_trial_gives_it(modules, monkeypatch, tmp_path):
    from paper_platform.answers import MailboxDecider
    old, new = modules
    box = tmp_path / "mailbox"
    go, session = _drive(new, _line(tmp_path, "--decider-mailbox", str(box), "--decider-timeout-s", "90",
                                    "--decider-mbo-window-s", "5"), monkeypatch, tmp_path)
    assert isinstance(session["decider"], MailboxDecider)
    assert session["decider"].folder == box and session["decider"].timeout_s == 90
    assert session["decider_mbo_window_s"] == 5.0 and session["answers"] is None
    assert go["facts"]["answers"] is True and go["program"] == "paper_platform.run"
    _, plain = _drive(new, _line(tmp_path, "--decider-mailbox", str(box)), monkeypatch, tmp_path)
    assert plain["decider"].timeout_s == 600 and plain["decider_mbo_window_s"] is None      # trial.py's default
    other, _ = _drive(old, _line(tmp_path), monkeypatch, tmp_path)
    assert {k: v for k, v in go["facts"].items() if k != "answers"} == {k: v for k, v in other["facts"].items() if k != "answers"}


@pytest.mark.parametrize("more, words", [
    (["--decider-mailbox", "{box}", "--decider-timeout-s", "0"], "positive number of seconds"),
    (["--decider-mbo-window-s", "5"], "needs --decider-mailbox"),
    (["--decider-mailbox", "{box}", "--decider-mbo-window-s", "0"], "positive number of seconds"),
    (["--decider-mailbox", "{used}"], "already holds q-1"),
])
def test_a_flag_that_cannot_be_taken_refuses_before_the_session_is_made(modules, monkeypatch, tmp_path, capsys, more, words):
    _, new = modules
    (tmp_path / "used" / "q-1").mkdir(parents=True)
    argv = _line(tmp_path, *[m.format(box=tmp_path / "mailbox", used=tmp_path / "used") for m in more])
    with pytest.raises(SystemExit) as stop:
        _drive(new, argv, monkeypatch, tmp_path)
    assert stop.value.code == 2 and words in capsys.readouterr().err


def test_a_receipt_replay_takes_no_decider(modules, monkeypatch, tmp_path, capsys):
    _, new = modules
    argv = ["--data", str(tmp_path), "--trade-day", DAY, "--message-budget", "50", "--event-budget", "50", "--greg-go",
            "--no-phone-page", "--replay-capture", str(tmp_path / "c"), "--replay-receipt", str(tmp_path / "r.json"),
            "--decider-mailbox", str(tmp_path / "mailbox")]
    with pytest.raises(SystemExit):
        _drive(new, argv, monkeypatch, tmp_path)
    assert "takes no decider" in capsys.readouterr().err
