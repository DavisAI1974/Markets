"""The loop on the decider program: replay_questions, trial_with_decider --dry, MailboxFileProposer, the control file.

Real records only: the journal of run 0f33fec4... from its record branch (git show into a scratch folder), the real
graph, the real starting program and contract file in a scratch repository. No engine, no tape, no model; no trial, session or loop
is run on the stored tape. The only command run through the loop prints a count of lines of a file.
markets-data is only read.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import yaml

from tools.decider import replay_questions, trial_with_decider
from tools.exp_dag import ExpDag
from tools.kgraph import signal_packet as sp
from tools.kgraph.store import GraphStore, markets_data_root
from tools.ratchet import program as prog
from tools.ratchet.file_proposer import MailboxFileProposer, source_problem
from tools.ratchet.loop import ProposalFailed, guard, run_loop

from .realrecords import data_root

REPO = Path(__file__).resolve().parents[2]
R0 = "0f33fec49f8c4905b6c212912077d439"
JOURNAL_COMMIT = "2caade96e057a4d07f78db40a028c84abfcb5f71"     # markets-data: the commit the journal of R0 is read at (the tip of its record branch)
DATA_COMMIT = "831772b965f29d9bd1dfca7ad9c32cf286efede4"        # markets-data: the commit the graph and agent-runs.jsonl are read at
PLATFORM = Path("/home/user/paper-trading-platform")
PROGRAMS = REPO / "tools" / "decider" / "programs"
LOOP_FILE = "tools/decider/programs/loop_decider.py"
CONTROL = REPO / "tools" / "ratchet" / "programs" / "platform_decider.md"
LIMIT = None                                       # all of the run's 217 opening signals, in order
CLAIM_PLAIN = "claim:70038adffed2"                # a real claim of the real graph
PRINT_CMD = ("python3 -c \"import json;print(json.dumps({'figures':{'program_lines':"
             f"len(open('{LOOP_FILE}').readlines())}}}}))\"")


@pytest.fixture(scope="module")
def root():
    return data_root()


@pytest.fixture(scope="module")
def journal(root, tmp_path_factory):
    r = subprocess.run(["git", "-C", str(root), "show", f"{JOURNAL_COMMIT}:paper-trading/{R0}/events.jsonl"],
                       capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {JOURNAL_COMMIT[:8]} with the journal of {R0} is not in {root}")
    p = tmp_path_factory.mktemp("journal") / "events.jsonl"
    p.write_bytes(r.stdout)
    return p


@pytest.fixture(scope="module")
def graph(root, tmp_path_factory):
    d = tmp_path_factory.mktemp("graph")
    tar = subprocess.run(["git", "-C", str(root), "archive", DATA_COMMIT, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {DATA_COMMIT[:8]} is not in {root}")
    subprocess.run(["tar", "-x", "-C", str(d)], input=tar.stdout, check=True)
    return d / "graph"


def replay(root, journal, tmp_path, program, limit=LIMIT):
    out = tmp_path / "out"
    a = replay_questions.argparse.Namespace(data=str(root), run=None, journal=str(journal), platform=str(PLATFORM),
                                            budget=3000, program=str(program), mailbox_only=False, out=str(out),
                                            from_sequence=None, limit=limit, graph_dir=None, poll_s=0.05, timeout_s=5)
    return out, replay_questions.run(a)


# ---- piece 1: replay_questions ---------------------------------------------------------------------------
@pytest.mark.skipif(not PLATFORM.exists(), reason="no platform checkout")
@pytest.mark.parametrize("name,action", [("skip_all.py", "skip"), ("loop_decider.py", "take")])
def test_replay_over_real_signals_one_line_a_signal_and_the_counts_add_up(root, journal, tmp_path, name, action):
    out, c = replay(root, journal, tmp_path, PROGRAMS / name)
    lines = [json.loads(l) for l in (out / "decisions.jsonl").read_text().splitlines()]
    opens = sp.open_sequences(sp.journal_from_file(journal))
    assert len(opens) == 217
    assert [l["sequence"] for l in lines] == opens                  # one line a signal, in order
    assert c["signals_asked"] == c["answered"] == len(opens)
    assert c["take"] + c["skip"] == c["answered"]
    assert c["skip_answered_by_this_code"] == sum(l["answered_by"] == "this code" for l in lines)
    assert sum(c["skip_answered_by_this_code_reasons"].values()) == c["skip_answered_by_this_code"]
    assert c["packets_refused_by_the_leak_check"] == 0
    assert (c["take"] if action == "take" else c["skip"]) == len(opens)
    sizes = {l["sequence"]: l["packet_tokens_estimated_chars_div_4"] for l in lines}
    assert c["smallest_packet_tokens"] == min(sizes.values()) and sizes[c["smallest_packet_sequence"]] == c["smallest_packet_tokens"]
    assert c["largest_packet_tokens"] == max(sizes.values()) and sizes[c["largest_packet_sequence"]] == c["largest_packet_tokens"]
    assert c["packet_tokens_total_chars_div_4"] == sum(sizes.values())
    assert c["brief_tokens_total_chars_div_4"] > c["packet_tokens_total_chars_div_4"] > 0
    assert "NOT A TRIAL" in c["what_this_is_not"]
    print("\n", name, json.dumps(c, sort_keys=True))


@pytest.mark.skipif(not PLATFORM.exists(), reason="no platform checkout")
def test_replay_main_prints_the_counts_as_its_last_line(root, journal, tmp_path, capsys):
    rc = replay_questions.main(["--data", str(root), "--journal", str(journal), "--platform", str(PLATFORM),
                                "--budget", "3000", "--program", str(PROGRAMS / "skip_all.py"),
                                "--out", str(tmp_path / "o"), "--limit", "3"])
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["signals_asked"] == 3 and "NOT A TRIAL" in last["what_this_is_not"]


# ---- piece 2: trial_with_decider --dry -------------------------------------------------------------------
def test_dry_prints_the_two_commands_and_starts_nothing(root, tmp_path, monkeypatch, capsys):
    if not PLATFORM.exists():
        pytest.skip("no platform checkout")
    plan = PLATFORM / "paper_platform" / "execution_plans" / "loop-trial.json"
    if not plan.exists():
        pytest.skip("no loop-trial.json")
    mailboxes = lambda: sorted(p.name for p in Path(tempfile.gettempdir()).glob("decider-mailbox-*"))
    before = mailboxes()

    real_popen, started = subprocess.Popen, []

    def only_the_shallow_read(argv, *a, **k):
        # the one process --dry may run is git's read of whether the platform checkout is shallow
        started.append(list(argv))
        assert argv[0] == "git" and argv[-1] == "--is-shallow-repository", f"--dry started {argv}"
        return real_popen(argv, *a, **k)
    monkeypatch.setattr(subprocess, "Popen", only_the_shallow_read)
    keep = tmp_path / "keep"
    rc = trial_with_decider.main(["--program", str(PROGRAMS / LOOP_FILE.split("/")[-1]), "--platform", str(PLATFORM),
                                  "--data", str(root), "--trade-day", "2023-10-02", "--plan", str(plan),
                                  "--from-minute", "30", "--minutes", "30", "--budget", "3000", "--keep", str(keep),
                                  "--dry"])
    out = capsys.readouterr().out.splitlines()
    doc = json.loads(out[-1])
    assert rc == 0 and doc["dry"] is True and doc["started"] == "nothing"
    assert any(l.startswith("door ") and "tools.decider.serve" in l and "--program" in l for l in out)
    assert any(l.startswith("trial ") and "paper_platform.trial" in l and "--decider-mailbox" in l for l in out)
    assert all(c["ok"] for c in doc["checks"]) and any("tape file of UTC clock day" in c["check"] for c in doc["checks"])
    assert len(started) == 1 and mailboxes() == before and not keep.exists()                       # no mailbox, no kept folder


def test_dry_reports_a_program_without_decide(root, tmp_path, capsys):
    bad = tmp_path / "p.py"
    bad.write_text("def other(packet):\n    return 1\n")
    rc = trial_with_decider.main(["--program", str(bad), "--platform", str(PLATFORM), "--data", str(root),
                                  "--trade-day", "2023-10-02", "--plan", str(tmp_path / "none.json"),
                                  "--from-minute", "30", "--minutes", "30", "--budget", "3000", "--dry"])
    doc = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert rc == 1 and [c["check"] for c in doc["checks"] if not c["ok"]][:2] == [
        "the program file compiles and defines decide", "the plan file exists"]


# ---- piece 3: MailboxFileProposer ------------------------------------------------------------------------
@pytest.fixture()
def clone(tmp_path):
    """A scratch repository holding the real starting program and the real contract file at their own paths, as
    committed here (a full clone of this checkout would copy gigabytes of working files for every check)."""
    dest = tmp_path / "markets"
    for rel in (LOOP_FILE, "tools/decider/programs/README.md"):
        out = subprocess.run(["git", "-C", str(REPO), "show", f"HEAD:{rel}"], capture_output=True)
        if out.returncode:
            pytest.skip(f"{rel} is not committed here")
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        (dest / rel).write_bytes(out.stdout)
    git = lambda *a: subprocess.run(["git", "-C", str(dest), "-c", "user.name=check", "-c", "user.email=check@localhost",
                                     "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "the real files as committed")
    return dest


def control(clone, **over):
    d = {"loop": "decider-trials", "repo": str(clone), "mutable": [LOOP_FILE], "protected": ["tests/**"],
         "proposer": {"kind": "file"},
         "metric": {"name": "program_lines", "direction": None, "unit": "lines"},
         "figures": [{"name": "program_lines", "unit": "lines", "parse": {"kind": "json", "key": "figures.program_lines"}}],
         "run": {"command": PRINT_CMD, "cwd": ".", "timeout_s": 60, "env": {}},
         "budget": {k: None for k in prog.BUDGET_KEYS},
         "crash": {"max_consecutive_crashes": 3}, "keep": "strictly_better",
         "stop": {"after_trials": None, "after_trials_without_a_keep": None}}
    d.update(over)
    return d


def load(tmp_path, clone, **over):
    p = tmp_path / "program.md"
    p.write_text("---\n" + yaml.safe_dump(control(clone, **over)) + "---\nnotes\n")
    return prog.load(p)


VALID = '''def decide(packet):
    # INFERENCE: a check's own program, not a rule of the platform
    return {"action": "take", "why": "a change for the check", "rests_on": [packet["lines"][0]["source"]]}
'''


def answer(mb, n, source=VALID, hypothesis=None, rests_on=(CLAIM_PLAIN,), inference=None, usage=True, stop=False):
    d = mb / f"trial-{n}"
    d.mkdir(parents=True, exist_ok=True)
    hypothesis = hypothesis or real_run_119()["task"]
    if stop:
        (d / "answer.json").write_text(json.dumps({"stop": True, "reason": "nothing more"}))
        return
    if source is not None:
        (d / "proposed.py").write_text(source)
    (d / "answer.json").write_text(json.dumps({"hypothesis": hypothesis, "rests_on": list(rests_on), "inference": inference}))
    if usage:
        (d / "usage.json").write_text(json.dumps(real_usage_119()))


def proposer(mb, program, root, graph, timeout_s=0.5):
    return MailboxFileProposer(mb, program, data_root=root, graph_dir=graph, context_budget=3000,
                               timeout_s=timeout_s, poll_s=0.05)


def test_the_brief_holds_the_present_file_the_contract_and_every_earlier_trial(tmp_path, root, graph, clone):
    mb = tmp_path / "mb"
    answer(mb, 1)
    answer(mb, 2, stop=True)
    program = load(tmp_path, clone)
    assert program.proposer_kind == "file"
    rep = run_loop(program, proposer(mb, program, root, graph), scratch=tmp_path / "scratch", data_root=root,
                   exp_dir=tmp_path / "experiments")
    dag = ExpDag(root, exp_dir=tmp_path / "experiments")
    t0, t1 = rep["trials"]
    assert rep["recorded"] == [t0, t1] and rep["stopped_because"] == "the proposer has nothing more to try"
    present = PRESENT
    b1 = (mb / "trial-1" / "brief.md").read_text()
    assert present.rstrip("\n") in b1 and "decide(packet: dict)" in b1 and "Standard library only" in b1
    assert "marked INFERENCE" in b1 or "marked INFERENCE" in b1.replace("is marked", "marked")
    assert "(none yet)" not in b1 and "- trial 0:" in b1                        # trial 0 is already a line of its own
    b2 = (mb / "trial-2" / "brief.md").read_text()
    lines = [l for l in b2.splitlines() if l.startswith("- trial ")]
    # trial 1 rests only on CLAIM_PLAIN, a claim that is not registered: by the ruling of 2026-11-29 (ticket 04) it is held,
    # shown by its number and why, each such rest named as that; nothing of its hypothesis or figures
    assert len(lines) == 2 and lines[1].startswith("- trial 1: held: ")
    assert "none of its rests is a registered claim" in lines[1] and f"{CLAIM_PLAIN}: not a registered claim" in lines[1]
    assert real_run_119()['task'] not in lines[1] and "program_lines=" not in lines[1]
    assert VALID.rstrip("\n") in b2                                              # the file as it now stands
    assert "counts of what each trial wrote, not results" in b2 and "Claim ids in the text above: claim:" in b2
    # the file was applied, applied.json holds the diff, and the proposal is in the trial's record
    ap = json.loads((mb / "trial-1" / "applied.json").read_text())
    assert ap["old_sha256"] != ap["new_sha256"] and "+++ b/" + LOOP_FILE in ap["diff"] and "-    return" in ap["diff"]
    assert ap["rests_on"] == [CLAIM_PLAIN] and ap["grounding"][0]["claim"] == CLAIM_PLAIN
    env = dag.latest()[t1]["environment"]
    assert env["proposal"] == ap and "proposal" not in dag.latest()[t0]["environment"]
    c = dag.latest()[t1]["change"]["commit"]
    assert subprocess.run(["git", "-C", str(clone), "show", f"{c}:{LOOP_FILE}"], capture_output=True, text=True).stdout == VALID


PRESENT = (REPO / LOOP_FILE).read_text() if (REPO / LOOP_FILE).exists() else ""


@pytest.mark.parametrize("source,reason", [
    ("def decide(packet:\n    return 1\n", "does not compile"),
    ("def other(packet):\n    return 1\n", "defines no `decide`"),
    (PRESENT, "byte-identical"),
    ("import os\n\ndef decide(packet):\n    return 1\n", "not allowed"),
    ("import numpy\n\ndef decide(packet):\n    return 1\n", "not allowed"),
    ("def decide(packet):\n    return open('x').read()\n", "'open'"),
    ("def decide(packet):\n    return eval('1')\n", "'eval'"),
    ("from pathlib import Path\n\ndef decide(packet):\n    return 1\n", "not allowed"),
    # the three ways round the first check that the 2026-11-29 read named (a file read, a network read, a raw file object)
    ("import linecache\n\ndef decide(packet):\n    return linecache.getline('/x/events.jsonl', 1)\n", "linecache"),
    ("import urllib.request\n\ndef decide(packet):\n    return urllib.request.urlopen('http://x')\n", "urllib"),
    ("import io\n\ndef decide(packet):\n    return io.FileIO('/x/events.jsonl').read()\n", "FileIO"),
    ("from io import FileIO\n\ndef decide(packet):\n    return FileIO('/x/events.jsonl')\n", "FileIO"),
])
def test_a_file_that_breaks_a_rule_is_refused_with_its_reason(tmp_path, root, graph, clone, source, reason):
    # the check itself (the brief, which reads the graph, is exercised by the checks around this one)
    mb = tmp_path / "mb"
    answer(mb, 1, source)
    program = load(tmp_path, clone)
    px = proposer(mb, program, root, graph)
    ans = json.loads((mb / "trial-1" / "answer.json").read_text())
    with pytest.raises(ProposalFailed, match=reason) as e:
        px(clone, 1, [])                                                   # the proposer's own entry path
    assert e.value.hypothesis == real_run_119()["task"]
    assert (clone / LOOP_FILE).read_text() == PRESENT                      # nothing was changed
    assert not (mb / "trial-1" / "applied.json").exists()


@pytest.mark.parametrize("kw,reason", [
    (dict(rests_on=[], inference=None), "no source"),
    (dict(rests_on=["claim:000000000000"]), "is not a claim of the graph"),
])
def test_a_proposal_without_a_source_or_with_an_unknown_claim_is_refused(tmp_path, root, graph, clone, kw, reason):
    mb = tmp_path / "mb"
    answer(mb, 1, **kw)
    program = load(tmp_path, clone)
    ans = json.loads((mb / "trial-1" / "answer.json").read_text())
    with pytest.raises(ProposalFailed, match=reason):
        proposer(mb, program, root, graph)(clone, 1, [])                   # the proposer's own entry path
    assert (clone / LOOP_FILE).read_text() == PRESENT


def test_source_problem_accepts_a_plain_program():
    assert source_problem(VALID, PRESENT) is None


def test_a_refused_file_is_a_recorded_crash_through_the_loop(tmp_path, root, graph, clone):
    mb = tmp_path / "mb"
    answer(mb, 1, "import os\n\ndef decide(packet):\n    return 1\n")
    answer(mb, 2, stop=True)
    program = load(tmp_path, clone)
    rep = run_loop(program, proposer(mb, program, root, graph), scratch=tmp_path / "scratch", data_root=root,
                   exp_dir=tmp_path / "experiments")
    t0, t1 = rep["trials"]
    assert rep["crashed"] == [t1] and rep["recorded"] == [t0]
    assert "not allowed" in ExpDag(root, exp_dir=tmp_path / "experiments").latest()[t1]["note"]


# ---- piece 4: the control file ---------------------------------------------------------------------------
def test_platform_decider_loads_and_the_guard_splits_mutable_from_protected():
    p = prog.load(CONTROL)
    assert p.loop == "platform-decider" and p.proposer_kind == "file" and p.metric_direction is None
    assert p.mutable == [LOOP_FILE] and len(p.figures) == 11
    assert guard(p, [LOOP_FILE]) == ([], [])                               # the one mutable file: nothing
    for f in ("tools/decider/serve.py", "tools/ratchet/loop.py", "tools/decider/programs/skip_all.py", "root/book.py",
              "tests/agent_program/test_decider_loop.py", "CLAUDE.md"):
        assert guard(p, [f]) == ([f], []), f
    assert guard(p, ["tools/decider/programs/new_file.py"]) == ([], ["tools/decider/programs/new_file.py"])


def test_an_existing_control_file_still_loads_with_the_default_proposer():
    p = prog.load(REPO / "tools" / "ratchet" / "programs" / "platform_exit.md")
    assert p.proposer_kind == "plan"


# ---- trial_with_decider: nothing of the door's mailbox is lost after a trial -------------------------------
@pytest.mark.skipif(not PLATFORM.exists(), reason="no platform checkout")
def test_the_whole_mailbox_is_kept_and_what_was_rejected_keeps_its_reason(root, journal, tmp_path):
    """The mailbox is the real one the door wrote for real signals (replay_questions, limit 3). One file of it is
    changed, in the copy only: q-<first>/decision.rejected.json, in the shape serve.py writes it."""
    out, _ = replay(root, journal, tmp_path, PROGRAMS / "skip_all.py", limit=3)
    first = sorted(p.name for p in out.glob("q-*"))[0]
    # change: one decision.rejected.json written in serve.py's own shape ({"reason", "decision"}) in the first question's folder
    (out / first / "decision.rejected.json").write_text(json.dumps({"reason": "action is not take or skip", "decision": {"action": "maybe"}}))
    before = {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    kept = tmp_path / "kept"
    kept.mkdir()
    facts = trial_with_decider.mailbox_facts(out)
    trial_with_decider.keep_mailbox(out, kept)
    after = {str(p.relative_to(kept / "decider-mailbox")): p.read_bytes() for p in (kept / "decider-mailbox").rglob("*") if p.is_file()}
    assert after == before and any(k.endswith("layers.json") for k in after) and any(k.endswith("decision.rejected.json") for k in after)
    assert facts["decider_rejected"] == [{"question": first, "reason": "action is not take or skip"}]
    assert facts["decider_answered"] == 3


@pytest.mark.skipif(not PLATFORM.exists(), reason="no platform checkout")
def test_an_answer_with_no_decision_line_is_counted_not_lost(root, journal, tmp_path):
    out, _ = replay(root, journal, tmp_path, PROGRAMS / "skip_all.py", limit=3)
    log = out / "decisions.jsonl"
    lines = log.read_text().splitlines()
    assert len(lines) == 3
    # change: the last decision line of the real log is taken away (the door had written the answer, not yet the line)
    log.write_text("\n".join(lines[:-1]) + "\n")
    facts = trial_with_decider.mailbox_facts(out)
    assert facts["decider_answered"] == 3 and facts["decider_lines_written"] == 2
    assert facts["decider_answers_without_a_line"] == 1


# ---- file_proposer: no outcome path of a trial that rested on inference alone ------------------------------------
def test_an_inference_only_trial_has_no_outcome_path_shown(tmp_path, root, graph, clone):
    keep = tmp_path / "keep"
    program = load(tmp_path, clone, run={"command": PRINT_CMD + f" --keep {keep}", "cwd": ".", "timeout_s": 60, "env": {}})
    # change: the two kept run folders and the two history rows are written here in the shape the loop writes them
    # (trial-id file; id, n, rests_on of the row); the folders hold empty files with the three names the brief lists.
    history = []
    for n, rests in ((1, []), (2, [CLAIM_PLAIN])):
        d = keep / f"run-{n}"
        d.mkdir(parents=True)
        (d / "trial-id").write_text(json.dumps({"id": f"t{n}", "n": n}) + "\n")
        for f in ("events.jsonl", "trades.jsonl", "decisions.jsonl"):
            (d / f).write_text("")
        history.append({"id": f"t{n}", "n": n, "rests_on": rests})
    out = proposer(tmp_path / "mb", program, root, graph).kept_records(history)
    assert len(out) == 2
    assert "the folder made by trial 1 is held" in out[0] and "inference" in out[0] and str(keep / "run-1") not in out[0]
    # trial 2 rests only on a claim that is not registered: its folder is held the same way (ruling 2026-11-29)
    assert "the folder made by trial 2 is held" in out[1] and "none of its rests is a registered claim" in out[1]
    assert f"{CLAIM_PLAIN}: not a registered claim" in out[1] and str(keep / "run-2") not in out[1]


# ---- the lock: no trial through the platform's engine without a go file from Greg ----------------------------------
ARGS = lambda root, tmp_path, *more: ["--program", str(PROGRAMS / "loop_decider.py"), "--platform", str(PLATFORM), "--data", str(root),
                                      "--trade-day", "2023-10-02", "--plan", str(tmp_path / "plan.json"), "--from-minute", "30",
                                      "--minutes", "30", "--budget", "3000", *more]


def _nothing_may_start(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError(f"something was started: {a[:1]}")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)


def test_a_trial_without_a_go_is_refused_before_anything_starts(root, tmp_path, monkeypatch, capsys):
    _nothing_may_start(monkeypatch)
    before = sorted(p.name for p in Path(tempfile.gettempdir()).glob("decider-mailbox-*"))
    rc = trial_with_decider.main(ARGS(root, tmp_path))
    err = capsys.readouterr().err
    assert rc == 2 and "go from Greg" in err and "--go" in err
    assert sorted(p.name for p in Path(tempfile.gettempdir()).glob("decider-mailbox-*")) == before
    rc = trial_with_decider.main(ARGS(root, tmp_path, "--go", str(tmp_path / "no-such-go.json")))
    assert rc == 2 and "go from Greg" in capsys.readouterr().err


def test_a_given_go_is_passed_to_the_platforms_entry_and_dry_needs_none(root, tmp_path, monkeypatch, capsys):
    go = tmp_path / "go.json"
    go.write_text("{}")                                   # its content is the platform's to check (read_go), not read here
    a = trial_with_decider.argparse.Namespace(program="p", platform="x", data="d", trade_day="2023-10-02", plan="pl", from_minute=30.0,
                                              minutes=30.0, budget=3000, keep=None, decider_timeout_s=600, go=str(go))
    _, trial = trial_with_decider.commands(a, "mb")
    assert trial[-2:] == ["--go", str(go)] and trial[1:3] == ["-m", "paper_platform.trial"]
    a.go = None
    assert "--go" not in trial_with_decider.commands(a, "mb")[1]
    # --dry: no go given, nothing started beyond git's shallow read, the go (when given) shown in the trial command
    rc = trial_with_decider.main(ARGS(root, tmp_path, "--dry", "--go", str(go)))
    doc = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert doc["dry"] is True and doc["trial_command"][-2:] == ["--go", str(go)]


def test_the_loop_on_the_platform_decider_is_refused_without_a_go_and_passes_a_given_one(tmp_path, monkeypatch, capsys):
    from tools.ratchet import loop as ratchet_loop
    _nothing_may_start(monkeypatch)
    scratch = tmp_path / "scratch"
    rc = ratchet_loop.main(["--program", str(CONTROL), "--mailbox", str(tmp_path / "mb"), "--scratch", str(scratch)])
    err = capsys.readouterr().err
    assert rc == 2 and "go from Greg" in err and not scratch.exists() and not (tmp_path / "mb").exists()
    p = prog.load(CONTROL)
    go = tmp_path / "go.json"
    go.write_text("{}")
    assert ratchet_loop.go_needed(p, None) and ratchet_loop.go_needed(p, str(tmp_path / "none.json"))
    assert ratchet_loop.go_needed(p, str(go)) is None
    q = ratchet_loop.with_go(p, str(go))
    assert q.command == p.command + f" --go {go}" and q.loop == p.loop
    other = prog.load(REPO / "tools" / "ratchet" / "programs" / "platform_exit.md")
    assert ratchet_loop.go_needed(other, None) is None and ratchet_loop.with_go(other, None).command == other.command


# ---- THE ONE SEPARATED SECTION: a real record with exactly the named thing changed -----------------------------------
# No kept proposer answer.json or usage.json of a real loop trial exists in markets-data (experiments/trials.jsonl holds
# platform-run rows only). A real proposer run does: run 119 ("as proposer, write the claim files of decider_v1"), its row in
# agent-runs.jsonl at DATA_COMMIT.
def real_run_119():
    """The last line of agent-runs.jsonl for run 119 (the one that carries the figures from the kept transcript)."""
    path = "tasks/family-research-20261022/research-union-current/paper-trading-20261123/agent-runs.jsonl"
    r = subprocess.run(["git", "-C", str(data_root()), "show", f"{DATA_COMMIT}:{path}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {DATA_COMMIT[:8]} is not in the markets-data checkout")
    rows = [json.loads(l) for l in r.stdout.decode().splitlines() if l.strip()]
    return [x for x in rows if x["run"] == 119][-1]


def real_usage_119():
    # change: the row's own figures put under the four names usage.json takes (model_replies -> model_calls,
    # tokens_reported -> tokens, tool_calls -> tool_calls, sub_agent_calls -> sub_agents) and run 119 -> "run:0119".
    # Nothing else is changed: the numbers are the row's.
    x = real_run_119()
    return {"agent_run": "run:0119", "model_calls": x["model_replies"], "tokens": x["tokens_reported"],
            "tool_calls": x["tool_calls"], "sub_agents": x["sub_agent_calls"]}
