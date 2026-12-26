"""Ticket 50, W1 (run 489): the registration of the 77 claims as ONE KEPT COMMAND, `python3 -m tools.decider.closing_pieces register-claims`.

Real records only: a scratch copy of the real graph at markets-data commit c4495d2a (the graph as it stood when run 489's line was in the records),
the real markets-data checkout (the decisions file the claims cite) and the real platform checkout (the rule files). The graph is written ONLY in the
scratch copy. Whether run:0489 stands in the graph at that commit is printed; where it does not, the check runs the graph's own agent-runs ingest
(`tools.kgraph.ingest_agent_runs.agent_runs`) on the scratch copy first, which writes run:0489 from agent-runs.jsonl.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

MARKETS = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
PLATFORM = Path("/home/user/paper-trading-platform")
GRAPH_AT = "c4495d2a"
# The decisions file the claims cite is read from git at THIS markets-data commit (markets-data's HEAD on 2026-12-01), into the check's own
# scratch folder: the lines the claims cite are those of the file at this commit, and do not move when the file grows after it.
DECISIONS_AT = "c342bed5"
DECISIONS_PATH = "tasks/family-research-20261022/research-union-current/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
# the research file the claims of job A's pieces cite, at the markets-data commit whose lines they quote
RESEARCH_AT = "e8b56a23"
RESEARCH_PATH = "tasks/family-research-20261022/research-union-current/ALL_RESEARCH_IN_ONE_PLACE.md"
SCRATCH = Path("/home/user/tmp-pytest/b489w1")
RUN = "run:0489"


def _decisions_data():
    """A scratch markets-data folder holding only the two cited files, each as it stands at its own named commit."""
    held = {}
    for commit, path in ((DECISIONS_AT, DECISIONS_PATH), (RESEARCH_AT, RESEARCH_PATH)):
        r = subprocess.run(["git", "-C", str(DATA), "show", f"{commit}:{path}"], capture_output=True)
        if r.returncode:
            pytest.skip(f"markets-data at {DATA} has no commit {commit}")
        held[path] = r.stdout
    d = SCRATCH / "data-at-the-commit"
    if not (d / ".git").exists():       # the registration pins a cited file to a commit of its folder: the scratch folder commits the file, as it stands
        for path, body in held.items():
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            (d / path).write_bytes(body)
        for a in (("init", "-q"), ("add", "."), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", f"the cited files as markets-data {DECISIONS_AT} and {RESEARCH_AT} hold them")):
            subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True)
    return d


def _command(graph, out, run=RUN, entries=None):
    return [sys.executable, "-m", "tools.decider.closing_pieces", "register-claims", "--data", str(_decisions_data()), "--graph-dir", str(graph),
            "--run", run, "--platform", str(PLATFORM), "--out", str(out), *(["--entries", *entries] if entries else [])]


def _run(*a, **k):
    return subprocess.run(_command(*a, **k), cwd=MARKETS, capture_output=True, text=True)


def _digest(graph):
    h = hashlib.sha256()
    for p in sorted(Path(graph).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(graph)).encode() + p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def graph():
    if not (DATA / ".git").exists() or subprocess.run(["git", "-C", str(DATA), "cat-file", "-e", GRAPH_AT]).returncode:
        pytest.skip(f"markets-data at {DATA} has no commit {GRAPH_AT}")
    shutil.rmtree(SCRATCH, ignore_errors=True)
    g = SCRATCH / "graph"
    g.mkdir(parents=True)
    arc = subprocess.run(["git", "-C", str(DATA), "archive", GRAPH_AT, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(SCRATCH)], input=arc.stdout, check=True)
    yield g
    shutil.rmtree(SCRATCH, ignore_errors=True)


def test_w1_a_run_that_is_not_in_the_graph_is_refused_with_nothing_written(graph):
    from tools.kgraph.store import GraphStore
    here = GraphStore(DATA, graph_dir=graph).node(RUN)
    print("run:0489 stands in the graph at", GRAPH_AT, ":", here is not None)
    before = _digest(graph)
    out = SCRATCH / "out-refused"
    r = _run(graph, out, run="run:9999")
    assert r.returncode != 0 and "not an AgentRun" in (r.stderr + r.stdout), (r.returncode, r.stdout[-400:], r.stderr[-400:])
    assert _digest(graph) == before and not out.exists()


def test_w1_the_command_registers_all_82_claims_and_a_second_run_registers_nothing_new(graph):
    from tools.kgraph.ingest_agent_runs import agent_runs
    from tools.kgraph.store import GraphStore
    store = GraphStore(DATA, graph_dir=graph)
    if store.node(RUN) is None:
        # change: run:0489 is written into the SCRATCH graph by the graph's own ingest of agent-runs.jsonl (the graph at the named commit does not hold it yet)
        agent_runs(store)
    assert store.node(RUN) is not None and store.node(RUN)["type"] == "AgentRun"
    out = SCRATCH / "out"
    r = _run(graph, out)
    assert r.returncode == 0, (r.stdout[-800:], r.stderr[-800:])
    assert "registered 82" in r.stdout and "refused 0" in r.stdout and "revised 0" in r.stdout and "unchanged 0" in r.stdout, r.stdout[-600:]
    commit = subprocess.check_output(["git", "-C", str(MARKETS), "rev-parse", "HEAD"], text=True).strip()
    assert commit in r.stdout and hashlib.sha256((MARKETS / "tools/decider/closing_pieces.py").read_bytes()).hexdigest() in r.stdout
    claims = json.loads((out / "claims-ticket50-run489.json").read_text())
    lines = [json.loads(l) for l in (out / "register-output.jsonl").read_text().splitlines()]
    assert len(claims) == len(lines) == 82 and all("refused" not in l for l in lines) and [l["entry"] for l in lines] == [c["entry"] for c in claims]
    assert all(c["claim"]["code_commit"] == commit for c in claims)
    after_first = _digest(graph)
    r2 = _run(graph, out)
    assert r2.returncode == 0 and "unchanged 82" in r2.stdout and "registered 0" in r2.stdout and "refused 0" in r2.stdout, r2.stdout[-600:]
    assert _digest(graph) == after_first                        # nothing new written


def test_w1_a_checkout_with_uncommitted_changes_to_the_two_files_is_refused(tmp_path):
    from tools.decider import closing_pieces as cp
    repo = tmp_path / "checkout"
    (repo / "tools/decider").mkdir(parents=True)
    for n in ("closing_pieces.py", "closing_options.py"):
        shutil.copy(MARKETS / "tools/decider" / n, repo / "tools/decider" / n)
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    with (repo / "tools/decider/closing_options.py").open("a") as f:
        f.write("\n# an uncommitted change\n")
    with pytest.raises(ValueError, match="uncommitted"):
        cp.register_claims(DATA, PLATFORM, RUN, tmp_path / "out", checkout=repo)
    assert not (tmp_path / "out").exists()


def test_n7_the_claims_file_is_named_for_the_run():
    from tools.decider import closing_pieces as cp
    assert cp.claims_file_name("run:0489") == "claims-ticket50-run489.json"
    assert cp.claims_file_name("run:0918") == "claims-ticket50-run918.json" and cp.claims_file_name("run:0910") == "claims-ticket50-run910.json"


# ---- SEPARATED: a real platform rule file with one change
def test_n7_a_platform_checkout_with_an_uncommitted_change_to_a_rule_file_is_refused(tmp_path):
    from tools.decider import closing_pieces as cp
    rules = sorted((PLATFORM / "paper_platform" / "rules").glob("*.json"))
    assert rules, f"no rule file under {PLATFORM}"
    plat = tmp_path / "platform"
    (plat / "paper_platform" / "rules").mkdir(parents=True)
    shutil.copy(rules[0], plat / "paper_platform" / "rules" / rules[0].name)
    git = lambda *a: subprocess.run(["git", "-C", str(plat), *a], check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    # change: the real rule file's text has one line added at its end after the commit, so the working tree is not the commit
    with (plat / "paper_platform" / "rules" / rules[0].name).open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="uncommitted changes under paper_platform/rules"):
        cp.register_claims(DATA, plat, RUN, tmp_path / "out")
    assert not (tmp_path / "out").exists()


# ---- B-c: which entries, under which run; the two registrations on a scratch copy of the graph as it holds run 489's 76 claims
GRAPH_NOW = "e16f983a"
FIVE = ("hump_of_the_line_has_ended", "hold_state_has_ended", "other_side_of_CL06_start", "other_side_of_CL15_start", "other_side_of_the_programs_start")


def test_bc_two_registrations_each_under_its_own_run_with_the_entries_it_takes(tmp_path):
    from tools.decider import closing_pieces as cp
    from tools.kgraph.ingest_agent_runs import agent_runs
    from tools.kgraph.store import GraphStore
    if subprocess.run(["git", "-C", str(DATA), "cat-file", "-e", GRAPH_NOW]).returncode:
        pytest.fail(f"markets-data at {DATA} has no commit {GRAPH_NOW}")
    arc = subprocess.run(["git", "-C", str(DATA), "archive", GRAPH_NOW, "graph"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=arc.stdout, check=True)
    g = tmp_path / "graph"
    store = GraphStore(DATA, graph_dir=g)
    if store.node(RUN) is None:
        agent_runs(store)
    nodes = g / "nodes" / "AgentRun.jsonl"
    if store.node("run:1015") is None:
        # change: run 489's own AgentRun line written again under the id of run 1015, in the SCRATCH graph (the graph does not hold 1015 yet)
        line = next(l for l in nodes.read_text().splitlines() if json.loads(l)["id"] == RUN)
        with nodes.open("a") as f:
            f.write(line.replace(RUN, "run:1015") + "\n")
    assert GraphStore(DATA, graph_dir=g).node("run:1015") is not None
    every = [c["entry"] for c in cp.claims(PLATFORM)]
    rest = [n for n in every if n not in FIVE]
    assert len(every) == 82 and len(rest) == 77
    for run, names, out, want in ((RUN, rest, tmp_path / "out-489", "registered 1 revised 76 unchanged 0 refused 0"),
                                  ("run:1015", FIVE, tmp_path / "out-1015", "registered 5 revised 0 unchanged 0 refused 0")):
        r = _run(g, out, run=run, entries=names)
        assert r.returncode == 0 and want in r.stdout, (run, r.stdout[-600:], r.stderr[-600:])
        made = json.loads((out / cp.claims_file_name(run)).read_text())
        number = run.split(":")[1].lstrip("0")
        assert [c["entry"] for c in made] == [n for n in every if n in names]
        assert {c["claim"]["proposer"] for c in made} == {f"builder run {number}"}
    held = {}
    for l in (g / "nodes" / "Claim.jsonl").read_text().splitlines():
        a = json.loads(l).get("attrs", {})
        if str(a.get("claim_key", "")).startswith("ticket50:entry:"):
            held[a["claim_key"].split(":")[-1]] = a.get("proposer")
    assert len(held) == 82
    assert all(held[n] == ("builder run 1015" if n in FIVE else "builder run 489") for n in held), held


def test_bc_an_entry_that_is_not_one_is_refused_with_nothing_written(tmp_path):
    from tools.decider import closing_pieces as cp
    with pytest.raises(ValueError, match="no entry is named"):
        cp.register_claims(DATA, PLATFORM, RUN, tmp_path / "out", entries=["no_such_entry"], checkout=MARKETS)
    assert not (tmp_path / "out").exists()
