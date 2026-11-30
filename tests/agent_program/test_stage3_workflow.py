"""Ticket 24: the workflow file that starts one loop of the stage 3 harness on a runner, BUILT AND NOT DISPATCHED.

What is read: the workflow file itself (text and YAML), the real control files in tools/ratchet/programs/, the
workflow files already in this checkout, and the harness's own ready check run on a real control file. Nothing is
started, no GitHub API is called, no model, no run of any engine.

The ready check says "repository is complete (not shallow)" is not ready on a shallow checkout. The machines the
builders work on are shallow; the workflow checks out the whole history (`fetch-depth: 0`, asserted below), so the
one entry that may be not ready here is that one, and only when this checkout is shallow.
"""

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from tools.ratchet import ready
from tools.ratchet.program import load

from .realrecords import data_root

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
FILE = WORKFLOWS / "ratchet_loop_dispatch.yml"
PROGRAMS = REPO / "tools" / "ratchet" / "programs"
SHALLOW_ENTRY = "repository is complete (not shallow)"


def _doc():
    return yaml.safe_load(FILE.read_text(encoding="utf8"))


def _triggers(doc):
    return doc.get("on", doc.get(True))           # YAML 1.1 reads a bare `on` as true


def _secrets(text):
    return set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", text))


def _allowed_secrets():
    """The secrets that other workflow files of this checkout name (in use on the branch the workflow files are on)."""
    out = set()
    for p in WORKFLOWS.glob("*.yml"):
        if p != FILE:
            out |= _secrets(p.read_text(encoding="utf8"))
    return out


def test_the_file_exists_and_parses():
    assert FILE.is_file(), f"{FILE} is not there"
    assert isinstance(_doc(), dict)


def test_no_trigger_but_a_hand_dispatch():
    trig = _triggers(_doc())
    assert isinstance(trig, dict) and set(trig) == {"workflow_dispatch"}, f"triggers: {trig}"
    text = FILE.read_text(encoding="utf8")
    for word in ("schedule:", "cron:", "push:", "pull_request", "workflow_run", "repository_dispatch", "workflow_call"):
        assert word not in re.sub(r"(?m)#.*$", "", text), word


def test_the_loops_name_is_an_input_with_no_default():
    inputs = _triggers(_doc())["workflow_dispatch"]["inputs"]
    assert "loop" in inputs
    assert inputs["loop"].get("required") is True
    for name, spec in inputs.items():
        assert "default" not in spec, f"input {name} has a default"


def test_no_secret_outside_the_allowed_list():
    used = _secrets(FILE.read_text(encoding="utf8"))
    allowed = _allowed_secrets()
    assert allowed, "no other workflow of this checkout names a secret: the allowed list is empty"
    assert used <= allowed, f"secrets named that no other workflow uses: {sorted(used - allowed)}"
    assert used == set(), f"this workflow needs none and names: {sorted(used)}"
    text = FILE.read_text(encoding="utf8").lower()
    for word in ("boto3", "aws ", "s3://", "ssm", "bedrock", "anthropic", "openai"):
        assert word not in text, word


def test_inputs_reach_the_shell_only_through_env():
    for job in _doc()["jobs"].values():
        for step in job["steps"]:
            assert "${{ inputs." not in step.get("run", ""), step.get("name")
            assert "github.event.inputs" not in step.get("run", ""), step.get("name")


def test_the_job_is_guarded_and_checks_out_the_whole_history():
    doc = _doc()
    assert doc["permissions"] == {"contents": "read"}
    (job,) = doc["jobs"].values()
    assert job["if"] == "github.repository == 'DavisAI1974/Markets'"
    assert job["runs-on"] == "ubuntu-24.04"
    checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert checkouts and checkouts[0]["with"]["fetch-depth"] == 0
    assert "persist-credentials" in checkouts[0]["with"] and checkouts[0]["with"]["persist-credentials"] is False


def test_the_job_runs_ready_then_the_loop_with_the_control_files_own_budget():
    (job,) = _doc()["jobs"].values()
    runs = "\n".join(s.get("run", "") for s in job["steps"])
    i_ready, i_loop = runs.find("tools.ratchet.ready"), runs.find("tools.ratchet.loop")
    assert 0 <= i_ready < i_loop, "the ready check must come before the loop"
    assert "--replay" in runs and "--mailbox" not in runs.replace("# --mailbox", "")
    for flag in ("--max-trials", "--budget", "--max-wall-clock", "--max_trials"):
        assert flag not in runs, f"{flag}: the budget is the control file's, not the workflow's"
    assert "gh workflow" not in runs and "gh api" not in runs and "curl" not in runs


def test_the_markets_data_step_fails_closed_without_a_token():
    (job,) = _doc()["jobs"].values()
    step = next(s for s in job["steps"] if "markets-data" in s.get("run", ""))
    assert "exit 1" in step["run"]
    assert "token" in FILE.read_text(encoding="utf8").lower()       # the comment that says why


def test_a_loop_name_finds_its_control_file(tmp_path):
    from tools.ratchet.by_name import control_file, NoSuchLoop
    for p in sorted(PROGRAMS.glob("*.md")):
        assert control_file(load(p).loop, PROGRAMS) == p
    for bad in ("", "nothing-of-the-kind", "../../x", "packet-graph-v1 ", "PACKET-GRAPH-V1"):
        with pytest.raises(NoSuchLoop):
            control_file(bad, PROGRAMS)


def test_the_ready_check_on_the_control_file_the_workflow_points_at():
    data = data_root()
    path = PROGRAMS / "packet_graph_v1.md"
    runs = "\n".join(s.get("run", "") for s in next(iter(_doc()["jobs"].values()))["steps"])
    assert "tools/ratchet/programs" in runs                         # the folder the workflow finds control files in
    rep = ready.check(path, str(data))
    shallow = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True).stdout.strip() == "true"
    allowed = [SHALLOW_ENTRY] if shallow else []
    assert rep["not_ready"] == allowed, json.dumps(rep["not_ready"])
    if not shallow:
        assert rep["ready"] is True


# ---- ticket 23: the control file of the extraction-prompt loop (built, not run) ---------------------------------
def test_the_extraction_prompt_loop_is_found_by_name_and_passes_the_ready_check():
    from tools.ratchet.by_name import control_file
    path = control_file("extraction-prompt-v1", PROGRAMS)
    assert path == PROGRAMS / "extraction_prompt_v1.md"
    prog = load(path)
    assert prog.mutable == ["tools/kgraph/extract.py"]
    assert prog.metric_direction is None and prog.metric_name == "brief_bytes"   # Greg has chosen no figure: record only
    assert prog.budget["max_model_calls"] is None and prog.budget["max_graph_writes"] == 0
    rep = ready.check(path, str(data_root()))
    shallow = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True).stdout.strip() == "true"
    assert rep["not_ready"] == ([SHALLOW_ENTRY] if shallow else []), json.dumps(rep["not_ready"])
    metric = next(e for e in rep["entries"] if e["name"] == "metric")
    assert metric["found"]["direction"] is None and "none is kept or reverted" in metric["found"]["meaning"]


def test_the_extraction_prompt_loops_command_measures_the_brief_and_writes_nothing():
    prog = load(PROGRAMS / "extraction_prompt_v1.md")
    before = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True, text=True).stdout
    import os
    import shlex
    r = subprocess.run(shlex.split(prog.command), cwd=REPO, capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, MARKETS_DATA=str(data_root())))
    assert r.returncode == 0, r.stderr
    figs = json.loads(r.stdout)
    assert set(figs) == {"brief_bytes", "pieces"} and figs["brief_bytes"] > 0 and figs["pieces"] >= 1
    after = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert after == before


def test_the_granite_structured_output_plan_has_no_file_here_so_it_has_no_control_file():
    hits = subprocess.run(["git", "-C", str(REPO), "grep", "-l", "BOSS_GRANITE_STRUCTURED_OUTPUT_PLAN_V1", "--",
                           "*.md", "*.json", "*.py", "*.yml"], capture_output=True, text=True).stdout.split()
    hits = [h for h in hits if not h.startswith("tests/") and not h.startswith("tools/ratchet/programs/")]
    assert hits == ["research/kalshi/frankie_boss/CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md"]
    assert not [p for p in PROGRAMS.glob("*") if "granite" in p.name.lower()]


# ---- the reviewer's read of run 465: the commits input, and no step that pushes -------------------------------
def _loop_step_script():
    (job,) = _doc()["jobs"].values()
    return next(s for s in job["steps"] if "tools.ratchet.loop" in s.get("run", ""))["run"]


def _run_loop_step(commits, tmp_path):
    """The loop step's own script, run by bash with `python` replaced by a function that only prints its arguments."""
    import os
    import shutil
    if shutil.which("bash") is None:
        pytest.skip("no bash on this machine")
    (tmp_path / "decoy-file-1").write_text("")                   # a `*` that was expanded would name this file
    script = "python() { echo \"PYTHON $*\"; }\n" + _loop_step_script()
    env = {"PATH": os.environ["PATH"], "COMMITS": commits, "PROGRAM": "p.md", "RUNNER_TEMP": "/rt", "MARKETS_DATA": "/md"}
    return subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True)


def test_the_commits_input_is_refused_unless_every_word_is_a_commit_id(tmp_path):
    for bad in ("*", "abc1234 *", "abc123", "xyz1234", "abc1234;ls", "abc1234 $(ls)", "", "   ", "a" * 41,
                "abc1234\n*"):
        r = _run_loop_step(bad, tmp_path)
        assert r.returncode != 0 and "PYTHON" not in r.stdout, (bad, r.stdout, r.stderr)
        assert r.stderr.strip(), f"no plain message for {bad!r}"
    ok = "abc1234 0123456789abcdef0123456789abcdef01234567\nABCDEF1"
    r = _run_loop_step(ok, tmp_path)
    assert r.returncode == 0, r.stderr
    assert "--replay abc1234 0123456789abcdef0123456789abcdef01234567 ABCDEF1 --scratch" in r.stdout, r.stdout


def test_the_commits_variable_is_never_used_unquoted():
    script = _loop_step_script()
    assert "{7,40}" in script and "exit 1" in script
    for m in re.finditer(r"\$\{?COMMITS\}?", script):
        before = script[:m.start()]
        assert before.endswith('"'), f"unquoted use of COMMITS at {m.start()}: {script[max(0, m.start() - 30):m.end() + 5]!r}"


def test_no_step_pushes_commits_to_a_remote_or_posts():
    (job,) = _doc()["jobs"].values()
    for step in job["steps"]:
        run = step.get("run", "")
        for word in ("git push", "git commit", "git remote", "git tag", "git config", "gh ", "curl", "wget", "http://",
                     "git -C", "--force"):
            assert word not in run, (step.get("name"), word)
        assert not re.search(r"https://(?!github\.com/DavisAI1974/markets-data\.git)", run), step.get("name")
        if "uses" in step:
            assert re.match(r"actions/(checkout|setup-python|upload-artifact)@", step["uses"]), step["uses"]
