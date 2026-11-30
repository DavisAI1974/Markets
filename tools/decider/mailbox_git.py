"""A decider's mailbox carried by git: one folder of questions and answers kept the same as one named branch.

  python3 -m tools.decider.mailbox_git runner  --mailbox DIR --work DIR --remote R --branch decider-mailbox/<name> [--watch --poll-s S --stop-after-s S]
  python3 -m tools.decider.mailbox_git session --mailbox DIR --work DIR --remote R --branch decider-mailbox/<name> [--watch --poll-s S --stop-after-s S]

The folder is the one `paper_platform.answers.MailboxDecider` writes and `tools.decider.serve` reads: `q-<sequence>/question.json`
and `q-<sequence>/answer.json` (tools/decider/BUILD_NOTES.md). Two kinds of file are carried and no other:
  runner  pushes each question.json that is not yet on the branch, fetches, and puts each answer.json the branch holds beside its
          question (a file written to `.part` and moved into place whole, as the platform writes a question).
  session fetches, puts each question.json the branch holds into the folder, and pushes each answer.json the folder holds for a
          question that is on the branch (the answer `serve` wrote after `tools.decider.answer` wrote the decision).
A file that is on both sides and is not the same bytes is REFUSED and named in the report (`refused`); neither side is rewritten.
Nothing is dropped silently: each pass prints one JSON report that names every question pushed, every answer placed, every
question still without an answer and every refusal, with the sequence.

Only a branch whose name begins `decider-mailbox/` is accepted, and the push is `HEAD:refs/heads/<that branch>` and nothing else,
never forced. `--work` is a scratch git folder of this program's own (made if absent, outside the mailbox); `--remote` is a remote
name, path or URL as git takes it, given by the caller and never printed (a URL can carry a credential: none is named here, git's own
credential helper of the caller's machine answers). Nothing here starts a run, a decider or a workflow.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PREFIX = "decider-mailbox/"
BRANCH_RE = re.compile(r"decider-mailbox/[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*")
QUESTION, ANSWER, CLOSED = "question.json", "answer.json", "closed.json"
JOURNAL = "journal/events.jsonl"      # the run's journal, carried beside the questions (off unless --journal is given)
LOCAL = "mailbox"
TRIES = 5
IDENTITY = ["-c", "user.name=decider-mailbox", "-c", "user.email=decider-mailbox@invalid", "-c", "commit.gpgsign=false"]


class Refused(Exception):
    pass


def check_branch(name):
    if (not isinstance(name, str) or not name.startswith(PREFIX) or not BRANCH_RE.fullmatch(name)
            or ".." in name or name.endswith(".lock") or "//" in name):
        raise Refused(f"the branch must be named {PREFIX}<name> (letters, digits, . _ -): not {name!r}")
    return name


def _git(work, *args, check=True):
    r = subprocess.run(["git", *IDENTITY, "-C", str(work), *args], capture_output=True, text=True)
    if check and r.returncode:
        # the arguments can hold the remote: only the verb is named
        raise Refused(f"git {args[0]} failed: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}")
    return r


def _sequence(name):
    m = re.fullmatch(r"q-(\d+)", name)
    return int(m.group(1)) if m else None


def folder_files(mailbox, leaf):
    """{sequence: path} of every `q-<sequence>/<leaf>` the folder holds."""
    out = {}
    mailbox = Path(mailbox)
    if mailbox.is_dir():
        for box in mailbox.iterdir():
            n = _sequence(box.name)
            if n is not None and (box / leaf).is_file():
                out[n] = box / leaf
    return out


def seat(work, remote, branch):
    """Make `work` hold exactly what the branch holds now (an empty branch of its own if the remote has none). -> True if the remote has it."""
    work = Path(work)
    if not (work / ".git").exists():
        work.mkdir(parents=True, exist_ok=True)
        _git(work, "init", "-q")
    got = _git(work, "fetch", "-q", "--no-tags", remote, f"+refs/heads/{branch}", check=False)
    if got.returncode == 0:
        _git(work, "checkout", "-q", "-f", "-B", LOCAL, "FETCH_HEAD")
        return True
    if "couldn't find remote ref" not in got.stderr:
        raise Refused("git fetch failed: " + (got.stderr.strip().splitlines() or ["no reason given"])[-1])
    _git(work, "symbolic-ref", "HEAD", f"refs/heads/{LOCAL}")
    _git(work, "rm", "-q", "-r", "-f", "--cached", ".", check=False)
    for entry in Path(work).iterdir():
        if entry.name != ".git":
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
    return False


def held(work, leaf):
    return folder_files(work, leaf)


def push_files(work, remote, branch, wanted_for, message, journal=None):
    """Put the files `wanted_for(held_questions, held_answers)` names (a {relative path: source path} each time the branch is
    seated again) onto the branch and push. -> (the relative paths pushed, the refusals {path: reason})."""
    for attempt in range(TRIES):
        seat(work, remote, branch)
        wanted, refused = wanted_for()
        new = {}
        for rel, src in sorted(wanted.items()):
            there = Path(work) / rel
            if there.is_file():
                if there.read_bytes() != Path(src).read_bytes():
                    refused[rel] = "the branch holds this file with other bytes: neither is rewritten"
                continue
            new[rel] = src
        if journal is not None:
            # the journal only grows: what the branch holds must be the first bytes of the file; a longer file goes out whole
            mine, there = Path(journal).read_bytes(), Path(work) / JOURNAL
            if not there.is_file():
                new[JOURNAL] = journal
            elif mine == there.read_bytes():
                pass
            elif mine.startswith(there.read_bytes()):
                new[JOURNAL] = journal
            elif there.read_bytes().startswith(mine):
                pass                                   # the branch is ahead of this file: nothing is taken back
            else:
                # a journal that is not the first bytes of the kept one: nothing at all is pushed in this pass (not even the questions),
                # and every later pass says the same until the file is the kept one again
                at = next(i for i, (a, b) in enumerate(zip(mine, there.read_bytes())) if a != b)
                refused[JOURNAL] = (f"the branch holds a journal that is not the first bytes of this one (first differing byte offset {at}): "
                                    "nothing was pushed in this pass, and neither file is rewritten")
                return [], refused
        if not new:
            return [], refused
        for rel, src in new.items():
            (Path(work) / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, Path(work) / rel)
        _git(work, "add", "--", *new)
        _git(work, "commit", "-q", "-m", f"decider mailbox: {', '.join(sorted(new))}")
        pushed = _git(work, "push", "-q", remote, f"HEAD:refs/heads/{branch}", check=False)   # never forced
        if pushed.returncode == 0:
            return sorted(new), refused
    raise Refused(f"the push was refused {TRIES} times in a row (another side pushed each time)")


def _place(mailbox, sequence, leaf, source):
    box = Path(mailbox) / f"q-{sequence}"
    box.mkdir(parents=True, exist_ok=True)
    part = box / (leaf + ".part")
    shutil.copyfile(source, part)
    os.replace(part, box / leaf)


def _place_all(mailbox, work, leaf, only=None, refused=None):
    placed = []
    for n, src in sorted(held(work, leaf).items()):
        if only is not None and n not in only:
            continue
        dest = Path(mailbox) / f"q-{n}" / leaf
        if dest.is_file():
            if dest.read_bytes() != src.read_bytes() and refused is not None:
                refused[f"q-{n}/{leaf}"] = "the folder holds this file with other bytes: neither is rewritten"
            continue
        _place(mailbox, n, leaf, src)
        placed.append(n)
    return placed


def closed_by_the_journal(journal):
    """{sequence} of every question the run's own journal says it gave up on: a line of kind `answer`, action "none", by the mailbox,
    for that question. A half-written last line is not read."""
    out = set()
    if journal is None or not Path(journal).is_file():
        return out
    for line in Path(journal).read_text(encoding="utf8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if (isinstance(row, dict) and row.get("kind") == "answer" and row.get("action") == "none" and row.get("by") == "mailbox"
                and isinstance(row.get("asked_at_sequence"), int)):
            out.add(row["asked_at_sequence"])
    return out


def runner_pass(mailbox, work, remote, branch, journal=None):
    check_branch(branch)
    questions = folder_files(mailbox, QUESTION)
    pushed, refused = push_files(
        work, remote, branch, lambda: ({f"q-{n}/{QUESTION}": p for n, p in questions.items()}, {}),
        "questions", journal=journal)
    # `work` now holds what the branch held when the pass ended (the push, or the fetch when there was nothing to push)
    placed = _place_all(mailbox, work, ANSWER, only=set(questions), refused=refused)
    unanswered = sorted(n for n in folder_files(mailbox, QUESTION) if n not in folder_files(mailbox, ANSWER))
    # a question the run gave up waiting for has `closed.json` (MailboxDecider): an answer placed into it is kept and listed apart
    # it is also closed when the run's journal says it gave up (closed.json could not be written), or when closed.json is there as anything
    given_up = closed_by_the_journal(journal)
    late = [n for n in placed if (Path(mailbox) / f"q-{n}" / CLOSED).exists() or n in given_up]
    return dict(side="runner", branch=branch, questions_pushed=sorted(int(r.split("/")[0][2:]) for r in pushed if r.startswith("q-")),
                answers_placed=[n for n in placed if n not in late], placed_after_the_question_was_closed=late,
                waiting_for_an_answer=unanswered, refused=refused,
                journal_bytes_on_the_branch=(Path(work) / JOURNAL).stat().st_size if (Path(work) / JOURNAL).is_file() else None)


def session_pass(mailbox, work, remote, branch, journal_to=None):
    check_branch(branch)
    seat(work, remote, branch)
    refused = {}
    got = _place_all(mailbox, work, QUESTION, refused=refused)
    answers = folder_files(mailbox, ANSWER)

    def wanted():
        on_branch = held(work, QUESTION)
        return {f"q-{n}/{ANSWER}": p for n, p in answers.items() if n in on_branch}, {}

    pushed, more = push_files(work, remote, branch, wanted, "answers")
    refused.update(more)
    received = None
    if journal_to is not None and (Path(work) / JOURNAL).is_file():
        # what `tools.decider.serve --journal` reads: the runner's journal as the branch holds it, whole, moved into place
        journal_to = Path(journal_to)
        journal_to.parent.mkdir(parents=True, exist_ok=True)
        if not journal_to.is_file() or journal_to.read_bytes() != (Path(work) / JOURNAL).read_bytes():
            shutil.copyfile(Path(work) / JOURNAL, str(journal_to) + ".part")
            os.replace(str(journal_to) + ".part", journal_to)
        received = journal_to.stat().st_size
    off_branch = sorted(n for n in answers if n not in held(work, QUESTION))
    for n in off_branch:
        refused[f"q-{n}/{ANSWER}"] = "an answer for a question the branch does not hold: not pushed"
    waiting = sorted(n for n in held(work, QUESTION) if n not in held(work, ANSWER))
    return dict(side="session", branch=branch, questions_placed=got,
                answers_pushed=sorted(int(r.split("/")[0][2:]) for r in pushed if r.startswith("q-")), waiting_for_an_answer=waiting,
                refused=refused, journal_bytes_received=received)


def watch(one_pass, poll_s, stop_after_s, done=lambda report: False, clock=time.monotonic, sleep=time.sleep):
    """Passes until `stop_after_s` seconds (or `done`). Every pass's report is kept: -> the list of reports."""
    end, reports = clock() + stop_after_s, []
    while True:
        reports.append(one_pass())
        if done(reports[-1]) or clock() >= end:
            return reports
        sleep(poll_s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("side", choices=("runner", "session"))
    ap.add_argument("--mailbox", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True, help="a scratch git folder of this program's own, outside the mailbox")
    ap.add_argument("--remote", required=True, help="a git remote name, path or URL, as the caller's git takes it")
    ap.add_argument("--branch", required=True, help=f"must begin {PREFIX}")
    ap.add_argument("--journal", type=Path, help="runner: the run's journal file (events.jsonl), carried beside the questions, append-only")
    ap.add_argument("--journal-to", type=Path, help="session: where the carried journal is written (give it to serve --journal)")
    ap.add_argument("--watch", action="store_true", help="pass after pass; needs --stop-after-s")
    ap.add_argument("--poll-s", type=float, default=2.0)
    ap.add_argument("--stop-after-s", type=float)
    a = ap.parse_args(argv)
    try:
        check_branch(a.branch)
        if a.work.resolve() == a.mailbox.resolve() or a.mailbox.resolve() in a.work.resolve().parents:
            raise Refused("--work must be a folder outside the mailbox")
        if a.watch and (a.stop_after_s is None or a.stop_after_s <= 0 or a.poll_s <= 0):
            raise Refused("--watch needs --stop-after-s and --poll-s, both positive numbers of seconds")
        if (a.journal and a.side != "runner") or (a.journal_to and a.side != "session"):
            raise Refused("--journal is the runner's and --journal-to is the session's")
        extra = dict(journal=a.journal) if a.side == "runner" else dict(journal_to=a.journal_to)
        one = runner_pass if a.side == "runner" else session_pass
        call = lambda: one(a.mailbox, a.work, a.remote, a.branch, **extra)
        reports = watch(call, a.poll_s, a.stop_after_s) if a.watch else [call()]
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    for r in reports:
        print(json.dumps(r, sort_keys=True))
    return 1 if any(r["refused"] for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
