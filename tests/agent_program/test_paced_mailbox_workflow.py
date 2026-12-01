"""Ticket 42 P13: the workflow file that would start a paced run with a decider's mailbox carried over a `decider-mailbox/<run>` branch.
BUILT AND NOT DISPATCHED. What is read: the workflow file itself (text and YAML) and the other workflow files of this checkout. Nothing is
started, no GitHub API is called, no run, no model. The branch step's own script is run by bash with only a branch name in its environment.

Each rule is a function of the file's text, and each is shown to fail when the thing it forbids is put back: the file's text is changed
(a schedule, a default, a push trigger, another branch name, a secret) and the same function must then name a violation.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
FILE = WORKFLOWS / "paced_run_decider_mailbox.yml"
DISPATCH = WORKFLOWS / "ratchet_loop_dispatch.yml"


def _code(text):
    return re.sub(r"(?m)#.*$", "", text)


def _doc(text):
    return yaml.safe_load(text)


def _triggers(doc):
    return doc.get("on", doc.get(True))


def _secrets(text):
    return set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", text))


def _allowed():
    out = set()
    for p in WORKFLOWS.glob("*.yml"):
        if p != FILE:
            out |= _secrets(p.read_text(encoding="utf8"))
    return out


def branch_step(text):
    (job,) = _doc(text)["jobs"].values()
    return next(s for s in job["steps"] if "decider-mailbox/" in s.get("run", "") and "BRANCH" in s.get("run", ""))["run"]


def run_branch_step(text, branch, tmp_path):
    if shutil.which("bash") is None:
        pytest.skip("no bash on this machine")
    return subprocess.run(["bash", "-e", "-c", branch_step(text)], cwd=tmp_path, capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "BRANCH": branch})


# ---- the rules, each a function of the text: -> the list of what is wrong --------------------------------------------
def trigger_violations(text):
    doc, bad = _doc(text), []
    trig = _triggers(doc)
    if not isinstance(trig, dict) or set(trig) != {"workflow_dispatch"}:
        bad.append(f"triggers: {trig}")
    for word in ("schedule:", "cron:", "push:", "pull_request", "workflow_run", "repository_dispatch", "workflow_call"):
        if word in _code(text):
            bad.append(word)
    return bad


def input_violations(text):
    inputs = (_triggers(_doc(text)) or {}).get("workflow_dispatch", {}).get("inputs") or {}
    bad = [f"{n}: not required" for n, s in inputs.items() if s.get("required") is not True]
    bad += [f"{n}: has a default" for n, s in inputs.items() if "default" in s]
    if "mailbox_branch" not in inputs:
        bad.append("no mailbox_branch input")
    return bad


def secret_violations(text):
    used = _secrets(text)
    bad = [f"secret not used by another workflow: {s}" for s in sorted(used - _allowed())]
    bad += [f"names a secret: {s}" for s in sorted(used)]
    bad += [w for w in ("boto3", "aws ", "s3://", "ssm", "bedrock", "anthropic", "openai") if w in text.lower()]
    return bad


def branch_violations(text, tmp_path):
    bad = []
    for name in ("main", "master", "", "decider-mailbox", "decider-mailbox/", "decider-mailbox/../main", "ratchet/x",
                 "Decider-mailbox/x", "decider-mailbox/a b", "decider-mailbox/x;ls", "refs/heads/decider-mailbox/x",
                 "decider-mailbox/$(ls)", "decider-mailbox/x\nmain"):
        if run_branch_step(text, name, tmp_path).returncode == 0:
            bad.append(f"accepted {name!r}")
    for name in ("decider-mailbox/run-0001", "decider-mailbox/a/b.c_d"):
        if run_branch_step(text, name, tmp_path).returncode != 0:
            bad.append(f"refused {name!r}")
    return bad


def shell_violations(text):
    bad = []
    (job,) = _doc(text)["jobs"].values()
    for step in job["steps"]:
        run = step.get("run", "")
        if "${{ inputs." in run or "github.event.inputs" in run:
            bad.append(f"an input reaches the shell directly: {step.get('name')}")
    if re.search(r"git (?:-C \S+ )?push|--force|\+refs", _code(text)):
        bad.append("a git push or a force outside mailbox_git")
    return bad


def _steps(text):
    return next(iter(_doc(text)["jobs"].values()))["steps"]


def _logical_lines(run):
    return re.sub(r"\\\n\s*", " ", _code(run)).splitlines()


# the ONE line that may name the token in a script: it builds the header the carrier's git is given; and an unset of the names
HEADER_LINE = re.compile(r"HEADER=\"AUTHORIZATION: basic \$\(printf 'x-access-token:%s' \"\$GITHUB_TOKEN\" \| base64 -w0\)\"")
UNSET_LINE = re.compile(r"unset GITHUB_TOKEN HEADER")


# EVERY line of the workflow that holds the word sudo, whole (a full match, not a start): what a sudo line may do is exactly these
SUDO_LINES = [re.escape(l) for l in (
    'sudo groupadd --system "$SHARE"',
    'sudo useradd --system --create-home --shell /usr/sbin/nologin --gid "$SHARE" "$RUN_USER"',
    'sudo chown -R "$RUN_USER:$SHARE" "$MAILBOX" "$DATA" "$PLATFORM"',
    'sudo chmod -R g+rwX "$MAILBOX" "$DATA" "$PLATFORM"',
    'sudo find "$MAILBOX" "$DATA" "$PLATFORM" -type d -exec chmod g+s {} +',
    'sudo setfacl -R -m "u:$(id -un):rwX" -m "d:u:$(id -un):rwX" "$MAILBOX" "$DATA"',
    'while [ "$p" != / ]; do sudo chmod o+x "$p"; p="$(dirname "$p")"; done',
)]


def run_user_violations(text):
    """S1: the paced run is started as its own unix user (not the runner's user, no sudo), with only the named variables."""
    bad, steps = [], _steps(text)
    run_step = next(s["run"] for s in steps if "paper_platform.run" in s.get("run", ""))
    lines = [l for l in _logical_lines(run_step) if "paper_platform.run" in l]
    if len(lines) != 1:
        return [f"the run is started on {len(lines)} lines"]
    line = lines[0]
    if not re.search(r'sudo -u "\$RUN_USER" env -i PATH="\$PATH" HOME="/home/\$RUN_USER" LANG=C\.UTF-8 ', line):
        bad.append("the run is not started by sudo -u $RUN_USER env -i with only PATH, HOME and LANG")
    whole = "\n".join(_code(s.get("run", "")) for s in steps)
    users = set(re.findall(r"(?m)^\s*RUN_USER=(\S+)", whole))
    if len(users) != 1 or users & {"runner", "root", "$USER", '"$USER"', "$(id -un)", '"$(id -un)"'} or not re.fullmatch(r"[a-z][a-z0-9-]+", next(iter(users), "")):
        bad.append(f"the run's user is not a user of its own: {users}")
    if not re.search(r'sudo useradd --system [^\n]*"\$RUN_USER"', whole):
        bad.append("the run's user is not made in the file")
    if re.search(r"sudoers|NOPASSWD|visudo|(?:-aG|-G|--groups|--append|gpasswd -a|adduser)[^\n]*\b(?:sudo|wheel|admin|adm|docker|root)\b", whole):
        bad.append("the run's user is given sudo or a privileged group")
    for l in _logical_lines(whole):
        if re.search(r"\bsudo\b", l) and not any(re.fullmatch(a, l.strip()) for a in SUDO_LINES) \
                and not re.match(r'sudo -u "\$RUN_USER" env -i ', l.strip()):
            bad.append(f"sudo used for something else: {l.strip()[:80]}")
    return bad


def permission_violations(text):
    """R1: no write permission for the whole workflow; the one job holds it; the token is in the carrier's step only, never in the
    run's step, and never on a command line (the carrier's git gets it from its own environment as a header)."""
    doc, bad = _doc(text), []
    (job,) = doc["jobs"].values()
    if doc.get("permissions") not in (None, {}):
        bad.append(f"the whole workflow holds permissions: {doc.get('permissions')}")
    if job.get("permissions") != {"contents": "write"}:
        bad.append(f"the job's permissions: {job.get('permissions')}")
    for step in job["steps"]:
        run, mentions = step.get("run", ""), "github.token" in json.dumps(step) or "GITHUB_TOKEN" in json.dumps(step)
        if mentions and "mailbox_git" not in run:
            bad.append(f"the token is in a step that does not carry the mailbox: {step.get('name')}")
        if mentions and "paper_platform.run" in run:
            bad.append("the token is in the run's step")
        for line in _logical_lines(run):
            if "GITHUB_TOKEN" in line and not (HEADER_LINE.fullmatch(line.strip()) or UNSET_LINE.fullmatch(line.strip())):
                bad.append(f"the token is on a line: {line.strip()[:60]}")
            if "--remote" in line and ("@" in line or "TOKEN" in line or "token" in line):
                bad.append("the token is in the remote handed to the carrier on its command line")
    if "github.token" not in text:
        bad.append("the carrier is given no token at all")
    return bad + run_user_violations(text)


def wait_violations(text):
    """R2: the wait for the journal ends when the run's own process has exited (a marker written by an exit trap), and the run's step
    fails plainly if the run ended without writing one."""
    bad = []
    steps = _steps(text)
    carry = next(s["run"] for s in steps if "mailbox_git" in s.get("run", ""))
    run = next(s["run"] for s in steps if "paper_platform.run" in s.get("run", ""))
    until = re.search(r"until compgen[^\n]*events\.jsonl[^\n]*\n(?P<body>.*?)\n\s*done", carry, re.S)
    if not until or "run-exited" not in until.group("body") or "exit 1" not in until.group("body"):
        bad.append("the wait for the journal does not stop when the run has exited")
    if not re.search(r"trap '[^']*run-exited[^']*' EXIT", run):
        bad.append("the run's step does not write the marker on every exit")
    if not re.search(r"if ! compgen -G [^\n]*events\.jsonl[^\n]*; then.*?exit 1", run, re.S):
        bad.append("the run's step does not fail when the run left no journal")
    return bad


FILE_TEXT = FILE.read_text(encoding="utf8") if FILE.is_file() else ""


def test_the_file_exists_parses_and_is_a_job_of_this_repository_only():
    assert FILE.is_file(), f"{FILE} is not there"
    job = next(iter(_doc(FILE_TEXT)["jobs"].values()))
    assert job["if"] == "github.repository == 'DavisAI1974/Markets'"
    assert permission_violations(FILE_TEXT) == []


def test_the_head_says_what_must_be_supplied_and_that_the_first_dispatch_is_gregs():
    head = FILE_TEXT.split("\non:")[0].lower()
    for words in ("not dispatched", "token decision", "greg", "first dispatch", "paper-trading-platform", "markets-data", "pushover"):
        assert words in head, words
    # R3: said plainly that run.py asks for both Pushover keys even with --no-phone-page, so a first dispatch refuses there
    flat = " ".join(head.replace("#", " ").split())
    for words in ("paper_platform/run.py:323", "even with --no-phone-page", "refuses there", "until greg has supplied them or said the run may go without"):
        assert words in flat, words


def test_the_dispatch_workflow_of_the_ratchet_is_left_as_it_was():
    base = "36d7675"          # the tip this ticket started from
    r = subprocess.run(["git", "-C", str(REPO), "diff", "--quiet", base, "--", ".github/workflows/ratchet_loop_dispatch.yml"])
    if subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", base]).returncode:
        pytest.skip(f"commit {base} is not in this checkout")
    assert r.returncode == 0 and DISPATCH != FILE


def test_only_a_hand_dispatch_starts_it():
    assert trigger_violations(FILE_TEXT) == []


def test_every_input_is_required_and_has_no_default():
    assert input_violations(FILE_TEXT) == []


def test_no_secret_is_named_and_none_of_the_cloud_is_used():
    assert secret_violations(FILE_TEXT) == []


def test_the_step_that_carries_the_mailbox_refuses_any_branch_that_does_not_begin_decider_mailbox_slash(tmp_path):
    assert branch_violations(FILE_TEXT, tmp_path) == []


def test_inputs_reach_the_shell_only_through_env_and_nothing_pushes_but_mailbox_git():
    assert shell_violations(FILE_TEXT) == []
    run = "\n".join(s.get("run", "") for s in next(iter(_doc(FILE_TEXT)["jobs"].values()))["steps"])
    assert "tools.decider.mailbox_git runner" in run and "--decider-mailbox" in run and '--branch "$BRANCH"' in run


def test_R1_the_permission_is_the_one_job_s_and_the_token_is_the_carrier_s_only():
    assert permission_violations(FILE_TEXT) == []


def test_R2_the_wait_for_the_journal_ends_when_the_run_has_exited_and_the_step_fails_plainly():
    assert wait_violations(FILE_TEXT) == []


def test_the_carrier_is_started_in_a_step_before_the_step_of_the_run():
    texts = [s.get("run", "") for s in _steps(FILE_TEXT)]
    carry = next(i for i, t in enumerate(texts) if "mailbox_git" in t)
    run = next(i for i, t in enumerate(texts) if "paper_platform.run" in t)
    assert carry < run and carry != run


def test_the_branch_step_comes_before_the_step_that_carries_and_the_run():
    steps = next(iter(_doc(FILE_TEXT)["jobs"].values()))["steps"]
    texts = [s.get("run", "") for s in steps]
    first = next(i for i, t in enumerate(texts) if "decider-mailbox/" in t and "exit 1" in t and "mailbox_git" not in t)
    carry = next(i for i, t in enumerate(texts) if "mailbox_git" in t)
    run = next(i for i, t in enumerate(texts) if "paper_platform.run" in t)
    assert first < carry and first < run


# ---- SEPARATED: each thing put back must be named by its rule (the real file's text, with exactly the named thing changed) --------
def _put_back(how):
    text = FILE_TEXT
    # change: a schedule trigger is added next to workflow_dispatch
    if how == "schedule":
        return text.replace("on:\n  workflow_dispatch:", "on:\n  schedule:\n    - cron: '0 3 * * *'\n  workflow_dispatch:", 1)
    # change: a push trigger is added next to workflow_dispatch
    if how == "push":
        return text.replace("on:\n  workflow_dispatch:", "on:\n  push:\n    branches: [main]\n  workflow_dispatch:", 1)
    # change: the first input is given a default
    if how == "default":
        return re.sub(r"(?m)^(      [a-z_]+:\n        description: [^\n]*\n)", r"\1        default: 'x'\n", text, count=1)
    # change: the first input is no longer required
    if how == "not_required":
        return text.replace("required: true", "required: false", 1)
    # change: the branch test accepts any branch name
    if how == "branch":
        return re.sub(r"\^decider-mailbox/[^\n]*\$'?", ".*", text, count=1)
    # change: a secret that other workflows of this checkout use is named in the file
    if how == "secret":
        return text.replace("run: |", "env:\n          T: ${{ secrets.RUNPOD_API_KEY }}\n        run: |", 1)
    # change: an input reaches the shell directly
    if how == "input_in_shell":
        return text.replace('"$BRANCH"', "${{ inputs.mailbox_branch }}", 1)
    # change: the permission stands for the whole workflow again
    if how == "whole_workflow":
        return text.replace("jobs:\n", "permissions:\n  contents: write\njobs:\n", 1)
    # change: the run's step is given the token in its environment
    if how == "token_in_run":
        return text.replace("          GO_FILE: ${{ inputs.go_file }}\n", "          GO_FILE: ${{ inputs.go_file }}\n          GITHUB_TOKEN: ${{ github.token }}\n", 1)
    # change: the token is inside the remote URL handed to python as an argument
    if how == "token_in_url":
        return text.replace('"https://github.com/${GITHUB_REPOSITORY}.git"', '"https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"', 1)
    # change: the wait for the journal has no end again
    if how == "unbounded_wait":
        return text.replace("run-exited", "never-written")
    # change: the run is started under the runner's own user again (no sudo -u)
    if how == "run_as_runner":
        return text.replace('sudo -u "$RUN_USER" env -i', 'env -i', 1)
    # change: the run's user is given sudo
    if how == "run_user_sudo":
        return text.replace('sudo groupadd', 'sudo usermod -aG sudo "$RUN_USER"\n          sudo groupadd', 1)
    # change: a sudo line the allow-list's old start-of-line test passed: a setuid bit on the interpreter (reviewer 913's case)
    if how == "sudo_setuid":
        return text.replace('sudo groupadd', 'sudo chmod 4755 /usr/bin/python3\n          sudo groupadd', 1)
    # change: a loop that begins with `while` and copies a shell out under sudo (reviewer 913's second case)
    if how == "sudo_in_while":
        return text.replace('sudo groupadd', 'while :; do sudo cp /bin/bash /tmp/x; break; done\n          sudo groupadd', 1)
    # change: the token is echoed through base64 into the log (the exemption must not pass any line that holds `| base64`)
    if how == "echo_token":
        return text.replace('          (\n            export GIT_CONFIG_COUNT', '          echo "$GITHUB_TOKEN" | base64\n          (\n            export GIT_CONFIG_COUNT', 1)
    raise AssertionError(how)


@pytest.mark.parametrize("how, rule", [("schedule", "trigger"), ("push", "trigger"), ("default", "input"), ("not_required", "input"),
                                        ("secret", "secret"), ("input_in_shell", "shell"),
                                        ("whole_workflow", "permission"), ("run_as_runner", "permission"), ("run_user_sudo", "permission"), ("sudo_setuid", "permission"), ("sudo_in_while", "permission"), ("echo_token", "permission"), ("token_in_run", "permission"), ("token_in_url", "permission"),
                                        ("unbounded_wait", "wait")])
def test_a_thing_put_back_is_named(how, rule):
    text = _put_back(how)
    assert text != FILE_TEXT, f"the put-back {how} changed nothing"
    found = dict(trigger=trigger_violations, input=input_violations, secret=secret_violations, shell=shell_violations,
                 permission=permission_violations, wait=wait_violations)[rule](text)
    assert found, f"the rule {rule} did not notice {how}"


def test_another_branch_name_put_back_is_named(tmp_path):
    text = _put_back("branch")
    assert text != FILE_TEXT
    assert branch_violations(text, tmp_path)
