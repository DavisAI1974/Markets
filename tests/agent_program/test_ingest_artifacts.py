"""Ticket 25: Artifact nodes and Metric nodes, and the session text that shows current versions.

Every check runs on ONE scratch copy of the real graph with the real files of the three checkouts, and
on ONE snapshot of what the ingest reads (checkouts move while the checks run: other builders push).
Expectations are stated from facts of the record (named in each check) or from git called here.
"""

import contextlib
import io
import functools
import json
import os
import re
import shutil
import subprocess
import types
from pathlib import Path

import pytest

from tools.kgraph import context, extract, ingest_agent_runs, ingest_artifacts
from tools.kgraph.ingest_agent_runs import RUNS_FILE
from tools.kgraph.store import GraphStore

from .realrecords import data_root, graph_at_commit, scratch_markets_data

MARKETS = Path(__file__).resolve().parents[2]
PLATFORM = Path("/home/user/paper-trading-platform")
CODEX = "origin/codex/strategy-trades-and-mbo-capture"
OUTSIDE = "none: made outside the agent runs"


def git(d, *a):
    r = subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True)
    return r.stdout.strip()


def _heads(root):
    return {r: (git(d, "rev-parse", "--abbrev-ref", "HEAD"), git(d, "rev-parse", "HEAD"), git(d, "log", "-1", "--format=%s"))
            for r, d in (("Markets", MARKETS), ("paper-trading-platform", PLATFORM), ("markets-data", root))}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = data_root()
    if not PLATFORM.exists():
        pytest.skip("no paper-trading-platform checkout beside Markets")
    g = tmp_path_factory.mktemp("artgraph") / "graph"
    shutil.copytree(root / "graph", g)
    store = GraphStore(root, graph_dir=g)
    ingest_agent_runs.agent_runs(store)          # the newer runs become nodes of the scratch copy
    dirs = extract.repo_dirs(root, str(MARKETS), str(PLATFORM))
    before_problems = store.check_all()
    # the "before" text is built from the graph at markets-data f9c4212a, the last commit with no Artifact node (a83fd9bc added them)
    gb = graph_at_commit(root, tmp_path_factory.mktemp("artgraph_before"), "f9c4212a")
    store_b = GraphStore(root, graph_dir=gb)
    ingest_agent_runs.agent_runs(store_b)
    text_before = context.build(store_b, None, 6000, dirs=dirs)["text"]
    git_before = _heads(root)
    snap = ingest_artifacts.read_snapshot(root, dirs)
    git_after = _heads(root)
    ingest_artifacts.ingest(store, snap)                                 # the scratch copy of the real graph holds the Artifact nodes the checks read
    # the idempotence checks run on the graph of f9c4212a (no Artifact node yet), never on the real graph as it stands: once a real
    # ingest_artifacts has brought the real graph to the current versions, a first ingest into it writes nothing new
    first = ingest_artifacts.ingest(store_b, snap)
    second = ingest_artifacts.ingest(store_b, snap)                      # the same snapshot twice
    third = ingest_artifacts.ingest(store_b, dict(snap, read_at="2099-01-01T00:00:00Z"))   # same state, read later
    store = GraphStore(root, graph_dir=g)
    return {"store": store, "fresh": store_b, "root": root, "dirs": dirs, "snap": snap, "before_problems": before_problems,
            "text_before": text_before, "git": (git_before, git_after), "ingests": (first, second, third),
            "after_problems": store.check_all(),
            "text_after": context.build(store, None, 6000, dirs=dirs)["text"]}


def _node(world, repo, rel):
    return world["store"].node(f"artifact:{repo}:{rel}")


def test_decider_v1_has_its_last_commit_and_the_four_required_attrs(world):
    # fact: tools/decider/programs/decider_v1.py was last changed by Markets commit 9173ca4 (04f43786 before ticket 49)
    n = _node(world, "Markets", "tools/decider/programs/decider_v1.py")
    assert n["type"] == "Artifact"
    # change: the asserted id is now the file's LAST commit, 9173ca4, which deleted the crypto flow cut-off condition (ticket 49 [4]); it was 04f43786 before
    assert n["attrs"]["version"] == "9173ca4078c342fad84059da944e831733aea963"
    for k in ("repo", "path", "version", "authoring_run"):
        assert n["attrs"].get(k)
    assert n["attrs"]["set"] == "decider programs"
    assert len(n["attrs"]["sha256"]) == 64 and n["attrs"]["bytes"] > 0


def test_a_builders_outcome_text_names_the_author(world):
    # record: run 87 (role "builder, as the writer") has outcome "finished. Markets 04f4378, 073f43d. 4 checks passed ..."
    # change: decider_v1.py and decider_v1.md no longer show an author taken from an outcome text. Their last commits are now
    # 9173ca4 and c00a448, both made by builder run 407, whose newest line carries `commits` with ten "Markets:<sha>" entries
    # (markets-data 7f6bab33), so the author is run:0407 on a basis that opens "field:". It was run:0087 on the basis "outcome
    # text of a builder ... not from a field" (ticket 49, run 407). What this check was written to hold, that the outcome
    # text of a builder names the author when no field does, is held below on run 88 (loop_decider.py, `authorship` of 131a9dc).
    for f in ("decider_v1.py", "decider_v1.md"):
        a = _node(world, "Markets", f"tools/decider/programs/{f}")["attrs"]
        assert a["authoring_run"] == "run:0407", f
        assert a["authoring_basis"].startswith("field:"), f
    # record: run 88 (builder) outcome names Markets 6fdd4e1, ad57e2b, 131a9dc, 1e9a7c5
    assert _node(world, "Markets", "tools/decider/programs/loop_decider.py")["attrs"]["authoring_run"] == "run:0088"
    # platform_decider.md was added by 131a9dc (run 88) and changed since (904506f, point 9 of ticket 39, which the newest
    # line of its run no longer names): its LAST commit is no longer run 88's. What stays true is that the node holds the
    # file's last commit as git gives it, and that the ingest's rule gives run 88 the commit run 88 pushed.
    pd = _node(world, "Markets", "tools/ratchet/programs/platform_decider.md")["attrs"]
    assert pd["version"] == git(MARKETS, "log", "-1", "--format=%H", "--", "tools/ratchet/programs/platform_decider.md")
    added = git(MARKETS, "rev-parse", "131a9dc")
    got = ingest_artifacts.authorship("Markets", added, world["snap"]["runs"], {}, {})
    assert got["authoring_run"] == "run:0088" and got["authoring_basis"].startswith("outcome text of a builder")
    mine = [e["src"] for e in world["store"].edges("PRODUCED") if e["dst"] == "artifact:Markets:tools/decider/programs/decider_v1.py"]
    # change: the edges into decider_v1.py were ["commit:Markets:04f4378612", "run:0087"] (run 87 and its own commit, the last
    # commit then). They are now those two, still true as run 87's work, and the last commit 9173ca4 and run 407 beside them
    # (ticket 49, run 407).
    assert sorted(mine) == ["commit:Markets:04f4378612", "commit:Markets:9173ca4078", "run:0087", "run:0407"]


def test_a_builders_text_must_claim_a_commit_not_merely_name_it(world):
    runs = world["snap"]["runs"]
    text = lambda n: str(runs[n][1].get("outcome") or "")
    # run 229 names 1757145 and 95400eb as measured facts and says it was blocked before any commit
    assert "before any commit" in text(229).lower() and {"1757145", "95400eb"} <= set(ingest_artifacts.HEX_RE.findall(text(229)))
    assert ingest_artifacts._claimed_tokens(text(229)) == set()
    # run 130 pushed Markets b245ee3 and 6de2e47; run 88 pushed 6fdd4e1, ad57e2b, 131a9dc, 1e9a7c5
    assert {"b245ee3", "6de2e47"} <= ingest_artifacts._claimed_tokens(text(130))
    assert {"6fdd4e1", "ad57e2b", "131a9dc", "1e9a7c5"} <= ingest_artifacts._claimed_tokens(text(88))
    # run 90: "committed and pushed by the main session as platform a646619": the run did not make it
    assert "a646619" in text(90) and "a646619" not in ingest_artifacts._claimed_tokens(text(90))


def test_a_reviewers_task_text_is_not_authorship(world):
    # record: the task texts of five reviewer runs (79, 82, 86, 101, 103) name Codex's head 47fa1c5; they read it
    a = world["store"].node("artifact:paper-trading-platform:codex-branch")["attrs"]
    named = [n for n, (_, d) in world["snap"]["runs"].items() if "47fa1c5" in str(d.get("task"))]
    assert named and all(not ingest_artifacts._is_builder(world["snap"]["runs"][n][1]) for n in named)
    assert a["authoring_run"] == OUTSIDE
    assert a["authoring_basis"].startswith("outside the agent runs")
    assert a["git_author"] == git(PLATFORM, "log", "-1", "--format=%an", a["head"])
    assert not [e for e in world["store"].edges("PRODUCED") if e["dst"] == "artifact:paper-trading-platform:codex-branch"
                and e["src"].startswith("run:")]


def test_platform_rule_files_were_made_outside_the_agent_runs(world):
    rules = sorted(os.listdir(PLATFORM / "paper_platform/rules"))
    assert len(rules) == 32 and rules[0].startswith("CL01") and rules[-1].startswith("CX15")
    for f in rules:
        n = _node(world, "paper-trading-platform", f"paper_platform/rules/{f}")
        a = n["attrs"]
        assert a["authoring_run"] == OUTSIDE, f
        assert a["git_author"] == git(PLATFORM, "log", "-1", "--format=%an", a["version"]), f


def test_every_listed_file_has_an_artifact_and_a_missing_one_is_named(world):
    # the nodes are read from the graph of f9c4212a that held no Artifact node before this ingest (world["fresh"]): a file the ingest
    # leaves out is missing there, where the real graph (world["store"]) may already hold a node an earlier ingest wrote
    fresh = lambda rel: world["fresh"].node(f"artifact:Markets:{rel}")
    for f in ("packet_graph_v1.md", "platform_decider.md", "platform_exit.md"):
        assert fresh(f"tools/ratchet/programs/{f}"), f
    decider = [p for p in os.listdir(MARKETS / "tools/decider/programs") if (MARKETS / "tools/decider/programs" / p).is_file()]
    # the five of the first decider (record: the folder held these five when ticket 25 was written; decider_v2 added two since)
    assert {"README.md", "decider_v1.md", "decider_v1.py", "loop_decider.py", "skip_all.py"} <= set(decider)
    for f in decider:
        assert fresh(f"tools/decider/programs/{f}"), f
    for f in ("scout.md", "builder.md", "reviewer.md", "frankie-performance-auditor.md"):
        n = _node(world, "Markets", f".claude/agents/{f}")
        assert n and n["attrs"]["set"] == "agent files", f
    for rel in ("research/kalshi/frankie_boss/CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md",
                "research/kalshi/frankie_boss/CODEX_PROMPT_AMENDMENTS_20261123.md",
                "research/kalshi/frankie_boss/README_HANDOFF_20261123.md",
                "research/kalshi/FRANKIE_INDEPENDENT_SCIENTIFIC_VERIFIER_PLAN.md"):
        if (MARKETS / rel).is_file():
            assert _node(world, "Markets", rel)["attrs"]["set"] == "plan files", rel
        else:
            assert any(rel in s and "not in this checkout" in s for s in world["snap"]["skipped"]), rel


@pytest.mark.parametrize("repo,where", [("Markets", MARKETS), ("paper-trading-platform", PLATFORM),
                                        ("markets-data", Path("/home/user/markets-data"))])
def test_working_branch_artifact_holds_the_branch_and_head_git_gives(world, repo, where):
    a = world["store"].node(f"artifact:{repo}:working-branch")["attrs"]
    before, after = world["git"][0][repo], world["git"][1][repo]
    # git, called by this test before and after the snapshot: the stored head is one of the two
    assert a["branch"] in (before[0], after[0]) and a["head"] in (before[1], after[1]) and a["version"] == a["head"]
    assert a["head_subject"] in (before[2], after[2])
    assert a["read_from"] == where.name and a["first_read_at"] and "as_read_at" not in a
    assert a["authoring_run"] and a["authoring_basis"]


def test_codex_branch_artifact_from_the_remote_ref(world):
    tip = git(PLATFORM, "rev-parse", "--verify", "-q", CODEX)
    assert tip, (f"the platform checkout {PLATFORM} holds no ref {CODEX}: this check compares the Codex-branch node's head with "
                 "that ref's tip, and needs the ref to be there (fetched by whoever may fetch)")
    n = world["store"].node("artifact:paper-trading-platform:codex-branch")
    assert n["attrs"]["head"] == tip and n["attrs"]["branch"] == CODEX


# The text rule of step (b) was narrowed (reviewer 1021's read, run 1009's red check): a commit is claimed only where a
# repository word stands directly before it or before the list it is in. The credits that rule drops and that are the
# run's own are kept by name in ingest_artifacts.NAMED_CREDITS. BEFORE_THE_NARROWING is the program as it stood (Markets),
# read with git; RECORD_OF_THE_NARROWING the record both are read on (markets-data). Every token the old rule credited
# and no field of its run holds, that neither the new rule nor the table credits, is named here, run by run: nothing
# falls away unseen. It holds the tokens that are no commit (dates, branch ids, a paper run's id), the commits a line
# only mentions, and six merges not shown to be the run's own: runs 128, 130, 137 and 147 (their lines carry no start
# or end), 470 (its line names the commit as its tip and says no merge), 919 (made after the run's end).
BEFORE_THE_NARROWING = "b157f32"
RECORD_OF_THE_NARROWING = "fa6d6962"
FALLS_AWAY = {
    30: "d2f8f826",
    37: "1696206142",
    78: "0ac78691",
    84: "0ac78691",
    89: "0ac78691",
    106: "0ac78691",
    128: "cd9c7fd",
    130: "74006f2",
    137: "931b2b3",
    147: "b12d8ef",
    185: "20261124",
    192: "20261124 557a3b0 a3b0687",
    194: "20261124",
    195: "20261124",
    212: "20261124",
    213: "20261124 4f0757c",
    242: "036ed57524584afdaeb0bc60be6aaa71 20261124 90468471",
    248: "20261124",
    252: "20261124",
    287: "20261124",
    289: "20261124",
    294: "20261124",
    298: "20261124",
    321: "20261124",
    327: "20261124",
    470: "ce6deb7",
    919: "d7fe0a7",
    995: "20261124 2a84c8f",
    1009: "43bd591 ff20103",
    1013: "43bd591",
}


def test_what_the_narrowed_text_rule_no_longer_credits_is_named_run_by_run():
    old_src = subprocess.run(["git", "-C", str(MARKETS), "show", f"{BEFORE_THE_NARROWING}:tools/kgraph/ingest_artifacts.py"],
                             capture_output=True, text=True, check=True).stdout
    old = types.ModuleType("tools.kgraph._ingest_artifacts_before")
    old.__package__ = "tools.kgraph"
    exec(compile(old_src, "before", "exec"), old.__dict__)
    gone, added = {}, {}
    for n, (_, d) in ingest_artifacts.run_lines(data_root(), RECORD_OF_THE_NARROWING).items():
        if not ingest_artifacts._is_builder(d):
            continue
        text = str(d.get("outcome") or "")
        was, is_ = old._claimed_tokens(text), ingest_artifacts._claimed_tokens(text)
        held = [s for _, s in ingest_artifacts._field_tokens(d)]          # step (a) credits these whatever the text says
        is_ = is_ | {c for run, c, *_ in ingest_artifacts.NAMED_CREDITS if run == n}
        lost = {t for t in was - is_ if not any(t.startswith(h) or h.startswith(t) for h in held)}
        if lost:
            gone[n] = " ".join(sorted(lost))
        if is_ - was:
            added[n] = is_ - was
    assert added == {} and gone == FALLS_AWAY


def test_a_commit_a_run_only_mentions_is_not_claimed_and_a_list_behind_the_repository_word_is():
    runs = ingest_artifacts.run_lines(data_root(), RECORD_OF_THE_NARROWING)
    claimed = lambda n: ingest_artifacts._claimed_tokens(str(runs[n][1].get("outcome") or ""))
    assert "ff20103" in str(runs[1009][1]["outcome"]) and not claimed(1009) & {"ff20103", "43bd591"}
    assert {"923a016", "2fc12c7", "3a98333"} <= claimed(121)          # a list, each with its note in brackets
    assert {"dfb5879", "313c7da", "d7962d0", "643ca97"} <= claimed(128) and "cd9c7fd" not in claimed(128)


def test_a_credit_named_in_the_table_is_given_to_its_run_and_refused_where_its_line_no_longer_holds_it(tmp_path):
    table = ingest_artifacts.NAMED_CREDITS
    assert len(table) == 32 and len({c for _, c, *_ in table}) == 32
    runs = ingest_artifacts.run_lines(data_root(), RECORD_OF_THE_NARROWING)
    for run, commit, *_ in table:
        assert ingest_artifacts.authorship("Markets", commit, runs, {}, {})["authoring_run"] == f"run:{run:04d}", commit
    record = subprocess.run(["git", "-C", str(data_root()), "show", f"{RECORD_OF_THE_NARROWING}:{ingest_agent_runs.RUNS_FILE}"],
                            capture_output=True, text=True, check=True).stdout.splitlines()
    copy = tmp_path / ingest_agent_runs.RUNS_FILE
    copy.parent.mkdir(parents=True)
    copy.write_text("\n".join(record) + "\n", encoding="utf-8")
    ingest_artifacts.read_snapshot(tmp_path, {})                      # the real record loads
    run, commit, line, words, _ = next(c for c in table if c[0] == 916)
    changed = list(record)
    assert commit in changed[line - 1]
    changed[line - 1] = changed[line - 1].replace(commit, "0" * len(commit))
    copy.write_text("\n".join(changed) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=rf"run {run}.*line {line}.*{commit}"):
        ingest_artifacts.read_snapshot(tmp_path, {})


def test_authoring_run_from_a_field_in_the_real_record(world):
    s = world["snap"]
    # record: run 119's newest line lists data_commits 11fe552 and 9079b22 (markets-data)
    full = git("/home/user/markets-data", "rev-parse", "11fe552")
    got = ingest_artifacts.authorship("markets-data", full, s["runs"], s["info"].get("markets-data", {}), s["sessions"])
    assert got["authoring_run"] == "run:0119" and got["authoring_basis"].startswith("field")
    # record: only run 114's newest line names code_commit 68d65a6
    full = git(MARKETS, "rev-parse", "68d65a6") or git(PLATFORM, "rev-parse", "68d65a6")
    assert full
    got = ingest_artifacts.authorship("Markets", full, s["runs"], {}, s["sessions"])
    assert got["authoring_run"] == "run:0114" and got["authoring_basis"].startswith("field")


@functools.lru_cache(maxsize=None)
def _plan_commits(root):
    """(committer time, session of its Claude-Session line) of every markets-data commit that added a run plan, read once."""
    out = []
    for chunk in git(root, "log", "--diff-filter=A", "--format=%cI%x00%B%x01", "--",
                     f"{ingest_artifacts.PAPER_REL}/run-plans/run-*.json").split("\x01"):
        if chunk.strip():
            t, msg = chunk.strip().split("\x00", 1)
            ids = re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)", msg)
            out.append((t, ids[-1] if ids else None))
    return tuple(out)


def _expected_basis(root, runs_text, sha):
    """From the raw record text and git alone (not from ingest_artifacts): 'main' when the commit's own
    message ends with the Claude-Session line of a session of the record and its committer time is from that
    session's beginning to its latest ended_at (latest started_at where no line has one), or later while no
    later session has a line; otherwise 'outside'. Each run is read from its NEWEST line (a correcting line
    replaces what it corrects). A session with starts begins at the earlier of its first start and its first
    commit that added a run plan."""
    lines = list({d["run"]: d for d in (json.loads(l) for l in runs_text.splitlines() if l.strip())}.values())
    msg = git(root, "log", "-1", "--format=%B", sha)
    ids = re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)", msg)
    if not ids:
        return "outside"
    sid = ids[-1]
    def when(x):
        return ingest_artifacts._time(x)
    sess = {}
    for d in lines:
        if d.get("session"):
            sess.setdefault(d["session"], []).append(d)
    if sid not in sess:
        return "outside"
    def start_of(k):
        st = [when(d.get("started_at")) for d in sess[k] if when(d.get("started_at"))]
        if st:
            plans = [when(t) for t, sid_ in _plan_commits(str(root)) if sid_ == k]
            return min(st + plans)
        own = [when(git(root, "log", "-1", "--format=%cI", h)) for h in
               git(root, "log", "--format=%H", f"--grep={k}").split()]
        return min(own) if own else None
    starts = {k: start_of(k) for k in sess}
    st = starts[sid]
    t = when(git(root, "log", "-1", "--format=%cI", sha))
    ends = [when(d.get("ended_at")) for d in sess[sid] if when(d.get("ended_at"))]
    sts = [when(d.get("started_at")) for d in sess[sid] if when(d.get("started_at"))]
    if sts:
        end = max(ends or sts)
    else:
        own = [when(git(root, "log", "-1", "--format=%cI", h)) for h in git(root, "log", "--format=%H", f"--grep={sid}").split()]
        end = max(own)
    later = any(v and v > st for k, v in starts.items() if k != sid)
    return "main" if st <= t and (t <= end or not later) else "outside"


# The fortieth session's first run plan (run 993's) was committed nine seconds before its first run started, by the newest
# lines of the record: the lines of f5c89c62 corrected that start from 12:13:37 to 12:25:59.9. The twenty-first session's
# first plans (runs 157 to 161) were committed by d70527a2, before its first run too; 1189bc3a is a commit of the same
# session made before that, which added no plan.
CORRECTED_RECORD = "f5c89c62"                # markets-data: the record with the correcting lines
PLAN_BEFORE_THE_START = "b6c6b380"           # markets-data: the commit that added run-plans/run-0993.json
EARLIER_PLAN, BEFORE_ANY_PLAN = "d70527a2", "1189bc3a"


def test_a_session_plan_committed_before_its_first_run_started_is_the_main_sessions_own(world):
    root = world["root"]

    def read(rev):
        full = git(root, "rev-parse", rev)
        return full, ingest_artifacts.read_snapshot(root, {"markets-data": str(root)}, data_rev=full)

    def of(commit, snap):
        sha = git(root, "rev-parse", commit)
        sid = re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)", git(root, "log", "-1", "--format=%B", sha))[-1]
        stamp = git(root, "log", "-1", "--format=%cI", sha)
        info = {sha: {"author": git(root, "log", "-1", "--format=%an", sha), "time": stamp, "session": sid}}
        got = ingest_artifacts.authorship("markets-data", sha, snap["runs"], info, snap["sessions"])
        first = min(ingest_artifacts._time(d["started_at"]) for _, d in snap["runs"].values()
                    if d.get("session") == sid and d.get("started_at"))
        return sha, sid, ingest_artifacts._time(stamp) < first, got["authoring_run"]

    for rev, before_the_start in ((CORRECTED_RECORD + "^", False), (CORRECTED_RECORD, True)):
        full, snap = read(rev)
        record = git(root, "show", f"{full}:{RUNS_FILE}")
        sha, sid, before, who = of(PLAN_BEFORE_THE_START, snap)
        assert before is before_the_start      # the case: by the newest lines the first start is after the plan
        assert who == f"the main session of {sid}" and _expected_basis(root, record, sha) == "main", rev
    for commit, expected in ((EARLIER_PLAN, "main"), (BEFORE_ANY_PLAN, "outside")):
        sha, sid, before, who = of(commit, snap)
        assert before, commit
        assert who == (f"the main session of {sid}" if expected == "main" else "none: made outside the agent runs"), commit
        assert _expected_basis(root, record, sha) == expected, commit


def test_the_main_sessions_commits_and_those_outside_the_runs_hold_against_git(world):
    runs_text = (world["root"] / RUNS_FILE).read_text(encoding="utf-8")
    seen = {"main": 0, "outside": 0}
    for a in [n["attrs"] for n in world["store"].nodes("Artifact")]:
        if a["repo"] != "DavisAI1974/markets-data" or "authoring_basis" not in a:
            continue
        msg = git("/home/user/markets-data", "log", "-1", "--format=%B", a["version"])
        ids = re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)", msg)
        tag = a["authoring_basis"].split(":")[0]
        if tag == "the main session's commits":
            assert ids and a["authoring_run"] == f"the main session of {ids[-1]}", a["path"]
            assert _expected_basis(world["root"], runs_text, a["version"]) == "main", a["path"]
            seen["main"] += 1
        elif tag == "outside the agent runs":
            assert _expected_basis(world["root"], runs_text, a["version"]) == "outside", a["path"]
            assert a["git_author"] == git("/home/user/markets-data", "log", "-1", "--format=%an", a["version"])
            seen["outside"] += 1
    assert seen["main"] + seen["outside"] > 0
    # the run plans of 0180 to 0185 (committed 2026-11-24T17:46:24Z, inside the span of session_017eY1WSS3...,
    # which runs from 17:30:40Z) were made by the main session: they are no longer "outside the agent runs".
    # Plans 0157 to 0161 were committed at 17:28:54Z, before the session's first start, by the commit that added them: the
    # main session's own too (a plan is committed before its run starts).
    for n in (180, 181, 182, 183, 184, 185, 186, 187, 188, 189):
        a = _node(world, "markets-data", f"{ingest_artifacts.PAPER_REL}/run-plans/run-{n:04d}.json")
        if a:
            assert not a["attrs"]["authoring_basis"].startswith("outside the agent runs"), n


def test_a_commit_the_listed_log_does_not_hold_keeps_its_own_session_line(world):
    # the snapshot lists markets-data's log first and reads the heads after hundreds of files: a commit that lands in between is a
    # head the list does not hold, and was read as carrying no session line. Read with the record one commit back, the head is
    # such a commit, on the real history.
    root = world["root"]
    snap = ingest_artifacts.read_snapshot(root, world["dirs"], data_rev=git(root, "rev-parse", "HEAD~1"))
    sha = next(h["sha"] for h in snap["heads"] if h["id"] == "artifact:markets-data:working-branch")
    ids = re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)", git(root, "log", "-1", "--format=%B", sha))
    assert ids, sha      # the case needs a commit that carries a session line: without one the old reading passes too
    assert snap["info"]["markets-data"][sha]["session"] == ids[-1]


EARLIER_RECORD = "b0c1f81"      # a markets-data commit: the record as it stood there, read with git


def test_a_run_plan_committed_between_the_two_reads_of_the_log_does_not_stop_the_snapshot(tmp_path, monkeypatch):
    """`read_snapshot` reads markets-data's log twice (every commit, then the commits that added a run plan): both at one
    commit, resolved once, so a plan committed in between is in neither."""
    d = scratch_markets_data(tmp_path, CORRECTED_RECORD, (RUNS_FILE, f"{ingest_artifacts.PAPER_REL}/run-plans",
                                                          f"{ingest_artifacts.PAPER_REL}/tickets-44-20261124"))
    plans, real, added = d / ingest_artifacts.PAPER_REL / "run-plans", ingest_artifacts.git, []

    def git_then_a_commit(repo, *args):
        out = real(repo, *args)
        if args[0] == "log" and "--diff-filter=A" not in args and not added and str(repo) == str(d):
            # change: the real plan of run 993 under a number no run has, committed in the scratch clone with a real session line
            (plans / "run-9999.json").write_bytes((plans / "run-0993.json").read_bytes())
            git(d, "read-tree", "HEAD")
            git(d, "add", "--", f"{ingest_artifacts.PAPER_REL}/run-plans/run-9999.json")
            git(d, "-c", "user.name=scratch", "-c", "user.email=scratch@example.invalid", "commit", "-q", "-m",
                "a plan\n\nClaude-Session: https://claude.ai/code/session_017eY1WPWdR2YNJdoTKdkycA")
            added.append(git(d, "rev-parse", "HEAD"))
        return out

    monkeypatch.setattr(ingest_artifacts, "git", git_then_a_commit)
    snap = ingest_artifacts.read_snapshot(d, {"markets-data": str(d)})
    assert added and added[0] != git(d, "rev-parse", "HEAD~1") and snap["sessions"]      # the commit landed


def test_the_same_rule_holds_on_the_record_read_at_an_earlier_commit(world):
    root = world["root"]
    full = git(root, "rev-parse", EARLIER_RECORD)
    assert full
    runs_text = git(root, "show", f"{full}:{RUNS_FILE}")
    snap = ingest_artifacts.read_snapshot(root, {"markets-data": str(root)}, data_rev=full)
    assert snap["runs"] == {k: v for k, v in ingest_artifacts.run_lines(root, full).items()}
    shas = git(root, "log", full, "--format=%H", "--", f"{ingest_artifacts.PAPER_REL}/run-plans").split()
    assert len(shas) > 30
    mdlog = {}
    got = {"main": 0, "outside": 0}
    for sha in shas:
        info = {sha: {"author": git(root, "log", "-1", "--format=%an", sha), "time": git(root, "log", "-1", "--format=%cI", sha),
                      "session": (re.findall(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)",
                                             git(root, "log", "-1", "--format=%B", sha)) or [None])[-1]}}
        who = ingest_artifacts.authorship("markets-data", sha, snap["runs"], info, snap["sessions"])
        tag = ingest_artifacts._tag(who["authoring_basis"])
        if tag in ("the main session's commits", "outside the agent runs"):
            want = "main" if tag.startswith("the main") else "outside"
            assert _expected_basis(root, runs_text, sha) == want, sha
            got[want] += 1
    assert got["main"] > 0 and got["outside"] >= 0


def test_metric_of_run_0114_tool_calls(world):
    # record: run 114's newest line has tool_calls 26 and output_tokens 20871
    m = world["store"].node("metric:run:0114:tool_calls")
    assert m["type"] == "Metric" and m["attrs"]["value"] == 26 and m["attrs"]["of"] == "run:0114"
    assert m["attrs"]["unit"] == "calls" and m["attrs"]["source_line"] > 0
    assert world["store"].node("metric:run:0114:output_tokens")["attrs"]["value"] == 20871


def test_every_metric_is_of_one_run_and_none_is_a_sum(world):
    ms = world["store"].nodes("Metric")
    assert ms
    for m in ms:
        a = m["attrs"]
        assert a["of"].startswith("run:") and a["of"].count("run:") == 1 and "," not in a["of"]
        assert m["id"] == f"metric:{a['of']}:{a['name']}"
        assert world["store"].node(a["of"])["type"] == "AgentRun"
    assert {m["attrs"]["name"] for m in ms} <= set(ingest_artifacts.FIGURES)


def test_a_null_figure_writes_no_metric(world):
    newest = {n: d for n, (_, d) in world["snap"]["runs"].items()}
    pairs = [(r, k) for r, d in newest.items() for k in ingest_artifacts.FIGURES if d.get(k) is None]
    assert pairs
    for r, k in pairs[:200]:
        assert world["store"].node(f"metric:run:{r:04d}:{k}") is None


def test_the_same_snapshot_ingested_twice_writes_nothing_new(world):
    first, second, third = world["ingests"]
    assert first["written"]["new"] > 0      # into the graph of f9c4212a, which holds no Artifact node
    assert second["written"]["new"] == 0 and second["written"]["revised"] == 0
    # the same state read at a later time: still nothing new (first_read_at is the first read of a state)
    assert third["written"]["new"] == 0 and third["written"]["revised"] == 0
    assert set(world["after_problems"]) <= set(world["before_problems"])


def test_an_existing_commit_node_is_left_as_it_is(world):
    sha = world["snap"]["heads"][0]["sha"]
    cid = f"commit:{world['snap']['heads'][0]['repo']}:{sha[:10]}"
    assert len(world["store"].history(cid)) == 1


def test_main_prints_the_counts_by_basis_and_the_listing(tmp_path):
    root = data_root()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ingest_artifacts.main(["--data", str(root), "--graph-dir", str(tmp_path / "graph"),
                                      "--markets", str(MARKETS), "--platform", str(PLATFORM)])
    text = out.getvalue()
    assert code == 0 and "artifacts by authoring basis:" in text and "runs skipped" in text and "store wrote:" in text
    # change: the printed list holds only artifacts whose basis is not a field; decider_v1.py is no longer one of them (its
    # author, run:0407, comes from a field: the `commits` of run 407's newest line), so its line is not printed. It was
    # "decider_v1.py [outcome text of a builder] run:0087" (ticket 49, run 407). The listing is held on run 88's
    # loop_decider.py, whose author still comes from an outcome text, and decider_v1.py is held out of it.
    assert "artifact:Markets:tools/decider/programs/loop_decider.py [outcome text of a builder] run:0088" in text
    assert "artifact:Markets:tools/decider/programs/decider_v1.py" not in text
    assert "[field]" not in text


def test_session_text_shows_the_markets_branch_and_head(world):
    before, after = world["git"][0]["Markets"], world["git"][1]["Markets"]
    text = world["text_after"]
    line = next(l for l in text.splitlines() if l.startswith("- Markets (code)"))
    assert before[0] in line and before[1][:7] in line and "first read at" in line
    assert "check each with git before trusting it" in text


def test_the_block_says_which_repository_holds_what_and_ours_first(world):
    lines = [l for l in ingest_artifacts.current_versions_lines(world["store"], 6000) if l.startswith("- ") and "branch " in l]
    assert [l.split(":")[0] for l in lines] == [
        "- Markets (code)", "- markets-data (records, graph, tickets)",
        "- paper-trading-platform (the platform; OUR change is on this branch)",
        "- paper-trading-platform, Codex's branch (his; our change is NOT on it)"]
    assert "ccr-0ac78691" in lines[2] or "branch " in lines[2]
    assert CODEX in lines[3]


def test_session_text_without_artifacts_says_none_on_record(world):
    assert "CURRENT VERSIONS: none on record (run tools.kgraph.ingest_artifacts)" in world["text_before"]
    assert "artifact:" not in world["text_before"]


def test_session_text_holds_every_claim_and_the_whole_block_at_any_budget(world):
    """(Was: the text is within its budget with the block counted.) Greg, 2026-11-30: "token budget doesn't apply to the build"
    (commit d4a0724): the text holds every claim reached, whole, and the CURRENT VERSIONS block, and the budget argument changes
    nothing. Held from the graph's own claims (not from the lists the program returns alone): every claim is written or is one
    the one research file keeps, and each written claim's line is in the text, in exactly one part."""
    block = ingest_artifacts.current_versions_lines(world["store"])
    claims = {c["id"]: c["attrs"]["text"] for c in world["store"].nodes("Claim")}
    first = None
    for budget in (2500, 3000, 4000, 6000):
        r = context.build(world["store"], None, budget, dirs=world["dirs"])
        assert "\n".join(block) in r["text"], budget                                # the block whole, every line, in order
        assert r["reached"] and sorted(r["included"] + r["kept_in_the_one_file"]) == sorted(claims), budget
        assert not r["cut"] and not r["folded"], budget
        assert r["not_reached"] == r["kept_in_the_one_file"], budget               # nothing else is left out, marks or none
        if first is None:
            first = r
            tag = lambda c: f"[c:{c.split(':', 1)[1]} | "
            lines = {}
            for i, part in enumerate(r["parts"]):
                for l in part.splitlines():
                    for t in re.findall(r"\[c:[^ \]|]+ \| ", l):
                        lines.setdefault(t, []).append(i)
            for c in r["included"]:
                assert f"{claims[c]} {tag(c)}" in r["text"], c                        # the claim's own words, whole, before its tag
                assert len(lines.get(tag(c), [])) == 1, c                             # written in one part, once
        else:
            assert r["text"] == first["text"] and r["parts"] == first["parts"], budget


def test_the_block_takes_no_room_from_the_claims(world, monkeypatch):
    """(Was: the block is counted in the room the claims are chosen from.) No room is chosen from any more (commit d4a0724):
    with the block and without it, at the same budget, the claims written are the same and are every claim reached, and the two
    texts differ by exactly the block's lines, in the whole text and in every part. Held at the two budgets near which the
    reviewer once saw a difference."""
    block = ingest_artifacts.current_versions_lines(world["store"])
    assert len(block) > 8
    everything = sorted(c["id"] for c in world["store"].nodes("Claim"))
    joined = "".join(l + "\n" for l in block)
    monkeypatch.setattr(context, "CHARS_PER_TOKEN", 1)
    for budget in (11000, 17000):
        monkeypatch.setattr(context, "current_versions_lines", lambda store, b: list(block))
        with_block = context.build(world["store"], None, budget, dirs=world["dirs"])
        monkeypatch.setattr(context, "current_versions_lines", lambda store, b: [])
        without = context.build(world["store"], None, budget, dirs=world["dirs"])
        assert with_block["included"] == without["included"], budget
        assert sorted(with_block["included"] + with_block["kept_in_the_one_file"]) == everything, budget
        assert with_block["text"].count(joined) == 1 and with_block["text"].replace(joined, "") == without["text"], budget
        assert len(with_block["parts"]) == len(without["parts"]), budget
        for a, b in zip(with_block["parts"], without["parts"]):
            assert a.count(joined) == 1 and a.replace(joined, "") == b, budget


def test_at_any_budget_every_line_of_the_block_is_given_and_none_is_said_to_be_not_shown(world):
    """(Was: held to a tenth of the budget and says what it cut.) Greg, 2026-12-01: "Limits should be lifted if it cuts off messages or drops
    data": the block holds every control file and decider program whatever the budget, and the same lines at every budget."""
    full = ingest_artifacts.current_versions_lines(world["store"], 400000)
    nfiles = sum(1 for d in ("tools/ratchet/programs", "tools/decider/programs") for p in os.listdir(MARKETS / d) if (MARKETS / d / p).is_file())
    assert len([l for l in full if l.startswith("- tools/")]) >= 8 and len(full) > 8
    for budget in (None, 0, 1000, 1500, 1800, 2000, 2300, 2500, 3000):
        lines = ingest_artifacts.current_versions_lines(world["store"], budget)
        assert lines == full, budget                                                    # nothing hidden, whatever the budget
        assert len([l for l in lines if ": branch " in l and l.startswith("- ")]) == 4
        assert not any("not shown" in l or "branch lines are kept whole" in l for l in lines), budget
        assert lines[-1].endswith("check each with git before trusting it.")


def test_current_versions_block_names_every_file_with_its_version_and_author(world):
    full = ingest_artifacts.current_versions_lines(world["store"], 400000)
    # change: the line for decider_v1.py named version 04f4378 and run:0087; it now names version 9173ca4 and run:0407 and
    # the basis [field] (ticket 49, run 407)
    assert any("decider_v1.py" in l and "9173ca4" in l and "run:0407" in l and "[field]" in l for l in full)
    assert any("32 rule files" in l and "agent files" in l for l in full)


# ---------------------------------------------------------------------------------------------------------
# CASES THE REAL RECORD DOES NOT HOLD: each uses the real record with exactly the change named in the
# case's own comment (a real run line re-appended to a scratch copy of the record).
# ---------------------------------------------------------------------------------------------------------
def _scratch_record(tmp_path, world, *changes):
    """A scratch markets-data root holding a copy of the real record plus the re-appended lines.
    `changes` are (run number to take the real newest line of, {field: value}) pairs."""
    root = tmp_path / "md"
    dst = root / RUNS_FILE
    dst.parent.mkdir(parents=True)
    shutil.copy(world["root"] / RUNS_FILE, dst)
    with dst.open("a", encoding="utf-8") as f:
        for n, edit in changes:
            line = dict(world["snap"]["runs"][n][1], **edit)
            f.write(json.dumps(line) + "\n")
    return ingest_artifacts.run_lines(root)


# Put-backs run by the builder (run 234), each on the unchanged check file: (c) `len(named) == 1` to `>= 1` in the
# field step of `authorship` is noticed by test_case_two_runs_name_one_commit_in_a_field (and by the task-text
# case); (f) step (b) also reading the task text is noticed by test_case_a_builders_task_text_is_not_authorship.
# No new check was needed for either.
def test_case_two_runs_name_one_commit_in_a_field(tmp_path, world):
    # change: run 121's real line re-appended with its code_commit set to 68d65a6, which run 114's real line names
    runs = _scratch_record(tmp_path, world, (121, {"code_commit": "68d65a6"}))
    full = git(MARKETS, "rev-parse", "68d65a6") or git(PLATFORM, "rev-parse", "68d65a6")
    got = ingest_artifacts.authorship("Markets", full, runs, {}, world["snap"]["sessions"])
    assert got["authoring_run"] == "not settled: runs 114 and 121 both name commit 68d65a6"
    assert got["authoring_basis"].startswith("two runs")


def test_case_two_builders_name_one_commit_in_their_outcome(tmp_path, world):
    # change: run 88's real line re-appended as run 87 (its outcome names 131a9dc, as run 88's own does)
    runs = _scratch_record(tmp_path, world, (88, {"run": 87}))
    full = git(MARKETS, "rev-parse", "131a9dc")
    got = ingest_artifacts.authorship("Markets", full, runs, {}, world["snap"]["sessions"])
    assert got["authoring_run"] == "not settled: runs 87 and 88 both name commit 131a9dc"
    assert got["authoring_basis"].startswith("two runs")


def test_case_the_commits_field_in_both_forms_and_the_repo_it_names(tmp_path, world):
    # change: run 121's real line re-appended with a `commits` list naming 04f4378 as "Markets:<sha>",
    # 073f43d as {"repo","sha"}, and 131a9dc under the wrong repository
    f04, f07, f13 = (git(MARKETS, "rev-parse", s) for s in ("04f4378", "073f43d", "131a9dc"))
    runs = _scratch_record(tmp_path, world, (121, {"commits": [f"Markets:{f04}", {"repo": "Markets", "sha": f07},
                                                               {"repo": "paper-trading-platform", "sha": f13}]}))
    sess = world["snap"]["sessions"]
    assert ingest_artifacts.authorship("Markets", f04, runs, {}, sess)["authoring_run"] == "run:0121"
    assert ingest_artifacts.authorship("Markets", f07, runs, {}, sess)["authoring_run"] == "run:0121"
    got = ingest_artifacts.authorship("Markets", f13, runs, {}, sess)      # the field names the platform, not Markets
    assert got["authoring_run"] == "run:0088" and got["authoring_basis"].startswith("outcome text of a builder")


def test_case_a_builders_task_text_is_not_authorship(tmp_path, world):
    # change: run 119's real line (a builder) re-appended with " 1757145" added to its task text; 1757145 is a real
    # platform commit that no line names in a field or an outcome
    full = git(PLATFORM, "rev-parse", "1757145")
    assert full
    runs = _scratch_record(tmp_path, world, (119, {"task": str(world["snap"]["runs"][119][1].get("task")) + " 1757145"}))
    got = ingest_artifacts.authorship("paper-trading-platform", full, runs, {}, world["snap"]["sessions"])
    assert got["authoring_run"] == OUTSIDE
