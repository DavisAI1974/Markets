"""Artifact nodes (plans, control files, decider programs, rule files, agent files, each repository's
branch and head) and Metric nodes (the measured figures of each run), so the graph can say where
things are now (ticket 25).

  python3 -m tools.kgraph.ingest_artifacts [--data <markets-data>] [--graph-dir <scratch>]
                                           [--markets <dir>] [--platform <dir>]

No model is used: every value is read from git or from the saved record agent-runs.jsonl.
Everything is read ONCE into a snapshot (`read_snapshot`) and `ingest(store, snapshot)` writes from
that snapshot alone, so the same snapshot ingested twice writes nothing new whatever the checkouts do.

WHO MADE AN ARTIFACT (`authorship`): the first of these four that holds, never guessed.
  field              exactly one run's newest line names the commit in `code_commit`, `data_commits`
                     or `commits` (items "repo:sha" or {"repo","sha"})
  outcome text of a builder   exactly one run whose agent is the builder names the commit's first 7
                     characters as a whole token in its `outcome` text, with a repository word directly
                     before it or before the list it is in, or is named for the run in NAMED_CREDITS. A commit the text only mentions, one named
                     in a `task` text, or by a reviewer, scout or auditor, is not authorship.
  the main session's commits  the commit is in markets-data, carries a Claude-Session line of a
                     session of the record, and its committer time lies inside that session's span.
                     The span is read from each run's NEWEST line (a correcting line replaces the start it
                     corrects); it begins at the earlier of the first run's start and the first markets-data
                     commit of the session that added a run plan (a plan is written and committed before its
                     run starts, and that commit is the main session's own)
  outside the agent runs      none of the above; `git_author` holds the author's name as git gives it
Two runs naming one commit by the same step: "not settled: runs N and M both name commit <sha7>".
PRODUCED from the run to the Artifact is written only for the first two.

The link from a commit to an Artifact is PRODUCED ("src (a run, a commit) made dst"); settled by the plans.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from .extract import repo_dirs
from .ingest_agent_runs import RUNS_FILE, run_id
from .sources import REPOS, code_stamp, commit_node, git, link
from .store import GraphStore, now

PAPER_REL = RUNS_FILE.rsplit("/", 1)[0]
CODEX_REF = "origin/codex/strategy-trades-and-mbo-capture"
FRANKIE = "research/kalshi/frankie_boss"


def _names(*n):
    return lambda f: f in n


# set name -> [(repo, folder, file filter)]
SETS = {
    "control files": [("Markets", "tools/ratchet/programs", lambda n: True)],
    "decider programs": [("Markets", "tools/decider/programs", lambda n: True)],
    "rule files": [("paper-trading-platform", "paper_platform/rules", lambda n: n.endswith(".json"))],
    "execution plans": [("paper-trading-platform", "paper_platform/execution_plans", lambda n: True)],
    "run plans": [("markets-data", f"{PAPER_REL}/run-plans", lambda n: n.endswith(".json"))],
    "plan files": [
        ("markets-data", f"{PAPER_REL}/tickets-44-20261124", lambda n: n.startswith("PLAN_") and n.endswith(".md")),
        ("Markets", FRANKIE, _names("CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md",
                                    "CODEX_PROMPT_AMENDMENTS_20261123.md", "README_HANDOFF_20261123.md")),
        ("Markets", "research/kalshi", _names("FRANKIE_INDEPENDENT_SCIENTIFIC_VERIFIER_PLAN.md")),
    ],
    "agent files": [("Markets", ".claude/agents", _names("scout.md", "builder.md", "reviewer.md",
                                                         "frankie-performance-auditor.md"))],
}
# files an explicit list names, so a missing one is said, not silently absent
LISTED = {"plan files": {("Markets", FRANKIE): ["CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md",
                                                  "CODEX_PROMPT_AMENDMENTS_20261123.md", "README_HANDOFF_20261123.md"],
                         ("Markets", "research/kalshi"): ["FRANKIE_INDEPENDENT_SCIENTIFIC_VERIFIER_PLAN.md"]},
          "agent files": {("Markets", ".claude/agents"): ["scout.md", "builder.md", "reviewer.md",
                                                           "frankie-performance-auditor.md"]}}

# the measured figures of a run that become Metric nodes, and the unit of each
FIGURES = {
    "tokens_reported": "tokens", "input_tokens_fresh": "tokens", "input_tokens_cache_written": "tokens",
    "input_tokens_cache_read": "tokens", "output_tokens": "tokens", "model_replies": "replies",
    "tool_calls": "calls", "wall_clock_ms": "ms",
}

# What each repository holds, in the order the session text shows them: (repo, tag, words before the branch)
LABELS = [
    ("Markets", "working-branch", "Markets (code)"),
    ("markets-data", "working-branch", "markets-data (records, graph, tickets)"),
    ("paper-trading-platform", "working-branch", "paper-trading-platform (the platform; OUR change is on this branch)"),
    ("paper-trading-platform", "codex-branch", "paper-trading-platform, Codex's branch (his; our change is NOT on it)"),
]

TAGS = ("field", "outcome text of a builder", "the main session's commits", "outside the agent runs", "two runs")
SESSION_RE = re.compile(r"Claude-Session:\s*\S*?(session_[A-Za-z0-9]+)")
HEX_RE = re.compile(r"(?<![0-9A-Za-z])([0-9a-f]{7,40})(?![0-9A-Za-z])")


def _record_lines(data_root, rev=None) -> list:
    if rev:
        return subprocess.run(["git", "-C", str(data_root), "show", f"{rev}:{RUNS_FILE}"],
                              capture_output=True, text=True, check=True).stdout.splitlines()
    with (Path(data_root) / RUNS_FILE).open(encoding="utf-8") as f:
        return f.read().splitlines()


def run_lines(data_root, rev=None) -> dict:
    """run number -> (line number, the run's NEWEST line). The newest line of a run stands.
    With `rev`, the record as markets-data held it at that commit, read with git."""
    out = {}
    for n, raw in enumerate(_record_lines(data_root, rev), 1):
        if raw.strip():
            d = json.loads(raw)
            out[d["run"]] = (n, d)
    return out


def _time(s):
    try:
        t = _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)


def _repo_name(s: str) -> str:
    return str(s).rsplit("/", 1)[-1].lower()


def _field_tokens(d: dict) -> list:
    """(repo or None, sha) for each commit the run's newest line names in a field."""
    out = [(None, d.get("code_commit"))] + [(None, c) for c in (d.get("data_commits") or [])]
    for c in d.get("commits") or []:
        if isinstance(c, dict):
            out.append((c.get("repo"), c.get("sha")))
        elif isinstance(c, str) and ":" in c:
            r, s = c.split(":", 1)
            out.append((r, s))
    return [(r, s) for r, s in out if s]


# Step (b): a builder's outcome text credits the run with a commit only where it names the commit as the run's own:
# a repository word standing DIRECTLY before the commit, or before a list of commits ("Markets 06ced22, 890c18e"). A
# list goes on over ",", "and", "then" and "to", each commit with or without a note in brackets; any other words end it.
# A commit the text only mentions ("the platform at 43bd591 holds a fourth commit ff20103") is not claimed. The words
# are those the main session's outcome texts use (read from the real record); the fields of the line are step (a).
CLAIM_LEADS = ("markets", "markets-data", "paper-trading-platform", "platform")   # "Markets 06ced22, 890c18e", "platform 227f4dd"
NOT_ITS_OWN = ("main session", "measured", "changed", "none of")           # a clause that says someone else made it, or reports a fact
NO_COMMIT = ("no commit", "before any commit", "nothing committed", "nothing was committed")   # the run made no commit: nothing is claimed


_HASH = r"`?(?<![0-9A-Za-z])([0-9a-f]{7,40})(?![0-9A-Za-z])`?"
_FIRST_RE = re.compile(r"(?<![\w-])(?i:%s)\s+%s" % ("|".join(map(re.escape, CLAIM_LEADS)), _HASH))
_NEXT_RE = re.compile(r"(?:\s*\((?:[^()]|\([^()]*\))*\))?(?:\s*,\s*(?:and\s+|then\s+)?|\s+(?:and|then|to)\s+)" + _HASH)


def _claimed_tokens(text: str) -> set:
    """The hex tokens of an outcome text that the run claims as its own commits (see CLAIM_LEADS)."""
    if any(w in text.lower() for w in NO_COMMIT):
        return set()
    out = set()
    for seg in re.split(r"\.\s|\n", text):
        if any(w in seg.lower() for w in NOT_ITS_OWN):
            continue
        for m in _FIRST_RE.finditer(seg):
            while m:
                out.add(m.group(1))
                m = _NEXT_RE.match(seg, m.end())
    return out


# Credits the text rule above does not reach and that are the run's own, read from the record once and named here: the run,
# the commit, the number of the record's line, the words of that line around the commit, and why it is the run's own. A
# merge is here only where its committer time lies inside the run's own start and end and its line says the run merged.
# The load refuses a credit whose line no longer holds those words (check_named_credits).
NAMED_CREDITS = (
    (77, "9637393", 80, "age. Committed before the stop: 9637393 ",
     "the line reports it as committed by the run before it was stopped"),
    (80, "53d46c9", 92, "ets a5b0242, the manual commit, 53d46c9.",
     "the last of the run's own listed Markets commits, behind the words 'the manual commit'"),
    (114, "ef55c31", 256, "OSED, not read by the reviewer; ef55c31 ",
     "a commit of the run's on the way to the one it named"),
    (194, "f9b1920", 243, "038 for points a to e together, f9b1920 ",
     "one of the run's three commits, the one for point f"),
    (194, "8715471", 243, "5d6 for g and h together; merge 8715471)",
     "the run's merge: made inside its start and end"),
    (195, "0abcb7d", 242, "9b301c1, marked PROPOSED; merge 0abcb7d)",
     "the run's merge: made inside its start and end"),
    (212, "3336512", 273, "he graph names placed or named (3336512)",
     "the commit of one of the run's points"),
    (212, "6d8a1d9", 273, "pts and pictures named by path (6d8a1d9)",
     "the commit of one of the run's points"),
    (213, "d2715be", 276, " takes only the read own pairs (d2715be)",
     "the commit of the run's point 2"),
    (221, "a6a4213", 381, "es), and the commit under merge a6a4213 ",
     "the run's merge: made inside its start and end"),
    (242, "9313f7f", 319, "m's branch ccr-90468471-cjaqem (9313f7f,",
     "one of the seven commits the run pushed to the platform"),
    (242, "db94e6f", 319, "h ccr-90468471-cjaqem (9313f7f, db94e6f,",
     "one of the seven commits the run pushed to the platform"),
    (242, "7a0230c", 319, "68471-cjaqem (9313f7f, db94e6f, 7a0230c,",
     "one of the seven commits the run pushed to the platform"),
    (242, "7abbc2e", 319, "qem (9313f7f, db94e6f, 7a0230c, 7abbc2e,",
     "one of the seven commits the run pushed to the platform"),
    (242, "dcbf7dd", 319, "f7f, db94e6f, 7a0230c, 7abbc2e, dcbf7dd,",
     "one of the seven commits the run pushed to the platform"),
    (242, "dca205b", 319, "7a0230c, 7abbc2e, dcbf7dd, then dca205b ",
     "one of the seven commits the run pushed to the platform"),
    (287, "23444fd", 457, "ad the graph at a named commit (23444fd)",
     "the commit of the run's fix"),
    (294, "fbe40a3", 433, "hree points pushed, Markets tip fbe40a3;",
     "the tip the run's three pushed points end on"),
    (321, "9ac0ea5", 473, "ts 9add5dd, pushed inside merge 9ac0ea5)",
     "the run's merge: made inside its start and end"),
    (327, "a20374e", 508, " record is known by what it is (a20374e)",
     "the commit of one of the run's points"),
    (327, "c19f5b3", 508, "); ticket 09 points [1] to [7] (c19f5b3,",
     "the commit of one of the run's points"),
    (327, "9e56eca", 508, " 09 points [1] to [7] (c19f5b3, 9e56eca,",
     "the commit of one of the run's points"),
    (327, "3947029", 508, "s [1] to [7] (c19f5b3, 9e56eca, 3947029,",
     "the commit of one of the run's points"),
    (327, "7484932", 508, "[7] (c19f5b3, 9e56eca, 3947029, 7484932,",
     "the commit of one of the run's points"),
    (327, "2e522b3", 508, "5b3, 9e56eca, 3947029, 7484932, 2e522b3,",
     "the commit of one of the run's points"),
    (327, "e2910a0", 508, "eca, 3947029, 7484932, 2e522b3, e2910a0,",
     "the commit of one of the run's points"),
    (468, "c5cab97", 773, "essage): Markets 2d5776c, merge c5cab97 ",
     "the run's merge: made inside its start and end"),
    (491, "bdb2c55", 1020, "ed, nothing cut; merge 8920669; bdb2c55:",
     "a commit the run had pushed"),
    (491, "8920669", 1020, "and ignored, nothing cut; merge 8920669;",
     "the run's merge: made inside its start and end"),
    (560, "6549e44", 1019, " edit), 98dadce (manual), merge 6549e44;",
     "the run's merge: made inside its start and end"),
    (916, "1a96302", 1082, "ommitted in its working copy on 1a96302,",
     "the commit the run made in its working copy and did not push"),
    (918, "11cb895", 1034, "d-backs: N1 to N11 pushed; N12 (11cb895)",
     "the commit of the run's N12"),
)


def check_named_credits(lines: list) -> None:
    """Refuse the load where a line of NAMED_CREDITS no longer holds its commit. A record that has not reached the line
    yet (an older commit of markets-data, a short copy) holds no such credit, and none is given from it."""
    for run, commit, line, words, _ in NAMED_CREDITS:
        if line > len(lines):
            continue
        d = json.loads(lines[line - 1]) if lines[line - 1].strip() else {}
        if d.get("run") != run or words not in str(d.get("outcome") or "") or commit not in words:
            raise ValueError(f"NAMED_CREDITS: run {run}, record line {line} no longer holds the commit {commit}")


def _is_builder(d: dict) -> bool:
    agent = d.get("agent_type") or re.sub(r"[^A-Za-z0-9]", "", str(d.get("role") or "").split(" ")[0].split(",")[0])
    return str(agent).lower() == "builder"


def _two(named: list, sha: str) -> dict:
    return {"authoring_run": f"not settled: runs {' and '.join(str(int(r.split(':')[1])) for r in named)} "
                             f"both name commit {sha[:7]}",
            "authoring_basis": "two runs: each of these runs' newest lines names the commit in the same way"}


def authorship(repo: str, sha: str, runs: dict, info: dict, sessions: dict) -> dict:
    """authoring_run, authoring_basis (and git_author when it is outside the runs) of one commit."""
    # (a) a field
    named = []
    for n, (_, d) in sorted(runs.items()):
        for r, s in _field_tokens(d):
            if len(s) >= 7 and sha.startswith(s) and (r is None or _repo_name(r) == repo.lower()):
                named.append(run_id(n))
                break
    if len(named) == 1:
        return {"authoring_run": named[0], "authoring_basis": "field: the run's newest line names the commit in "
                                                               "code_commit, data_commits or commits"}
    if len(named) > 1:
        return _two(named, sha)
    # (b) the outcome text of a builder
    named = [run_id(n) for n, (at, d) in sorted(runs.items())
             if _is_builder(d) and any(sha.startswith(t) for t in
                                       _claimed_tokens(str(d.get("outcome") or ""))
                                       | {c for run, c, line, _, _ in NAMED_CREDITS if run == n and at >= line})]
    if len(named) == 1:
        return {"authoring_run": named[0], "authoring_basis": "outcome text of a builder: read from the run's "
                                                               "outcome text, not from a field"}
    if len(named) > 1:
        return _two(named, sha)
    # (c) the main session's commits
    c = info.get(sha) or {}
    sid, span = c.get("session"), sessions.get(c.get("session"))
    when = _time(c.get("time"))
    if (repo == "markets-data" and sid and span and when
            and span["start"] <= when and (when <= span["end"] or span["open"])):
        return {"authoring_run": f"the main session of {sid}",
                "authoring_basis": f"the main session's commits: no run names the commit; its message carries that "
                                   f"session's Claude-Session line and its committer time {c['time']} lies inside the "
                                   f"session's span, found from {span['how']}"}
    # (d) outside the agent runs
    return {"authoring_run": "none: made outside the agent runs",
            "authoring_basis": "outside the agent runs: no run names the commit and it is not the main session's",
            "git_author": c.get("author")}


def _tag(basis: str) -> str:
    return basis.split(":", 1)[0]


def read_snapshot(data_root, dirs: dict, data_rev=None) -> dict:
    """Everything the ingest reads, read once: the run record, each checkout's branch and head, the
    files' last commits and the commits' details. `ingest` writes from this and from nothing else.
    With `data_rev` (a markets-data commit) the run record and the commit messages the sessions are
    found from are those at that commit, read with git, so the result does not move as lines are added."""
    check_named_credits(_record_lines(data_root, data_rev))
    runs = run_lines(data_root, data_rev)
    snap = {"read_at": now(), "runs": runs, "files": [], "heads": [], "skipped": [], "info": {}, "commits": {}}
    mdlog = {}
    if "markets-data" in dirs:
        # HEAD is resolved once, for both logs: a commit that lands between them is in neither, not in the second alone
        md_at = data_rev or git(dirs["markets-data"], "rev-parse", "HEAD")
        for chunk in git(dirs["markets-data"], "log", md_at, "--format=%H%x00%cI%x00%B%x01").split("\x01"):
            if chunk.strip():
                h, t, m = chunk.strip().split("\x00", 2)
                found = SESSION_RE.findall(m)
                mdlog[h] = (t, found[-1] if found else None)
    planned: dict = {}      # session -> the times of its own commits that added a run plan
    if "markets-data" in dirs:
        for h in git(dirs["markets-data"], "log", md_at, "--diff-filter=A", "--format=%H", "--",
                     f"{PAPER_REL}/run-plans/run-*.json").split():
            t, sid = mdlog[h]
            if sid and _time(t):
                planned.setdefault(sid, []).append(_time(t))
    groups: dict = {}
    for _, d in runs.values():
        if d.get("session"):
            groups.setdefault(d["session"], []).append(d)
    sessions = {}
    for sid, lines in groups.items():
        starts = [t for t in (_time(d.get("started_at")) for d in lines) if t]
        ends = [t for t in (_time(d.get("ended_at")) for d in lines) if t]
        how = ("the earliest started_at to the latest ended_at (the latest started_at where no line carries an "
               "ended_at) of the session's lines in agent-runs.jsonl")
        if starts:
            ts = starts + (ends or [])
        else:
            ts = [t for t in (_time(v[0]) for v in mdlog.values() if v[1] == sid) if t]
            how = "the first and last markets-data commits whose message ends with the session's Claude-Session line"
        if ts:
            start = min(ts)
            if starts and sid in planned and min(planned[sid]) < start:
                start = min(planned[sid])
                how += ("; it begins at the session's first commit that added a run plan, made before its first run "
                        "started")
            sessions[sid] = {"start": start, "end": max(ts), "how": how}
    for sid, sp in sessions.items():      # a session whose span no later session's start follows stays open
        sp["open"] = not any(o["start"] > sp["start"] for k, o in sessions.items() if k != sid)
        if sp["open"]:
            sp["how"] += "; no later session has a line, so a commit of its own after the span is still its own"
    snap["sessions"] = sessions

    def info(repo, sha):
        d = dirs[repo]
        an, ct, msg = git(d, "log", "-1", "--format=%an%x00%cI%x00%B", sha).split("\x00", 2)
        # the commit's own message, never a lookup in `mdlog`: that was listed before the files and heads are read, and a
        # commit landing in between was read as carrying no session line ("outside the agent runs" for the main session's own)
        found = SESSION_RE.findall(msg)
        sess = found[-1] if repo == "markets-data" and found else None
        snap["info"].setdefault(repo, {})[sha] = {"author": an, "time": ct, "session": sess}
        c = commit_node(repo, d, sha)
        snap["commits"][c["id"]] = c

    for name, sources in SETS.items():
        for repo, folder, ok in sources:
            if repo not in dirs:
                snap["skipped"].append(f"{name}: no {repo} checkout")
                continue
            d = Path(dirs[repo])
            listed = LISTED.get(name, {}).get((repo, folder))
            names = listed if listed is not None else sorted(os.listdir(d / folder))
            for f in names:
                rel = f"{folder}/{f}"
                if not (d / rel).is_file():
                    if listed is not None:
                        snap["skipped"].append(f"{repo}:{rel} (listed for {name}, not in this checkout)")
                    continue
                if not ok(f):
                    continue
                out = git(d, "log", "-1", "--format=%H%x00%cI", "--", rel)
                if not out or git(d, "status", "--porcelain", "--", rel):
                    snap["skipped"].append(f"{repo}:{rel} ({'uncommitted changes' if out else 'not committed'})")
                    continue
                sha, date = out.split("\x00")
                raw = (d / rel).read_bytes()
                if sha not in snap["info"].get(repo, {}):
                    info(repo, sha)
                snap["files"].append({"id": f"artifact:{repo}:{rel}", "repo": repo, "sha": sha, "set": name,
                                      "attrs": {"repo": REPOS.get(repo, repo), "path": rel, "version": sha, "set": name,
                                                "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                                                "commit_date": date}})
    for repo, d in dirs.items():
        heads = [("working-branch", "(the working branch of this checkout)", "HEAD")]
        if repo == "paper-trading-platform":
            heads.append(("codex-branch", f"(the ref {CODEX_REF})", CODEX_REF))
        for tag, path, ref in heads:
            try:
                sha = git(d, "rev-parse", "--verify", "-q", ref)
            except RuntimeError:
                snap["skipped"].append(f"{repo}:{tag} (no ref {ref})")
                continue
            subject, date = git(d, "log", "-1", "--format=%s%x00%cI", sha).split("\x00")
            branch = git(d, "rev-parse", "--abbrev-ref", "HEAD") if ref == "HEAD" else ref
            if sha not in snap["info"].get(repo, {}):
                info(repo, sha)
            snap["heads"].append({"id": f"artifact:{repo}:{tag}", "repo": repo, "sha": sha,
                                  "attrs": {"repo": REPOS.get(repo, repo), "path": path, "version": sha, "branch": branch,
                                            "head": sha, "head_date": date, "head_subject": subject,
                                            "read_from": Path(d).name}})
    return snap


def _node(store, nid, attrs, stamp):
    """The state read, with `first_read_at`: the time this state was first read. While nothing else has
    changed the standing line is kept as it is (its old key too), so a second read writes nothing new."""
    strip = lambda a: {k: v for k, v in a.items() if k not in ("as_read_at", "first_read_at")}
    old = store.node(nid)
    if old and strip(old["attrs"]) == attrs:
        return {"id": nid, "type": "Artifact", "attrs": old["attrs"]}
    return {"id": nid, "type": "Artifact", "attrs": dict(attrs, first_read_at=stamp)}


def ingest(store: GraphStore, snap: dict) -> dict:
    nodes, edges = [], []
    by_set = {k: 0 for k in SETS}
    by_basis = {k: 0 for k in TAGS}
    listed, no_run = [], []
    runs, sessions = snap["runs"], snap["sessions"]
    for entry in snap["files"] + snap["heads"]:
        repo, sha = entry["repo"], entry["sha"]
        who = authorship(repo, sha, runs, snap["info"][repo], sessions)
        attrs = dict(entry["attrs"], **{k: v for k, v in who.items() if v is not None})
        nid = entry["id"]
        nodes.append(_node(store, nid, attrs, snap["read_at"]))
        c = commit_node_id = f"commit:{repo}:{sha[:10]}"
        edges.append(link("PRODUCED", c, nid))
        tag = _tag(who["authoring_basis"])
        by_basis[tag] += 1
        if "set" in entry:
            by_set[entry["set"]] += 1
        if tag in ("field", "outcome text of a builder") and store.node(who["authoring_run"]):
            edges.append(link("PRODUCED", who["authoring_run"], nid))
        if tag != "field":
            listed.append(f"{nid} [{tag}] {who['authoring_run']}" + (f" (git author {who['git_author']})" if who.get("git_author") else ""))
    runs_skipped = []
    metrics = 0
    for n, (line_no, d) in sorted(runs.items()):
        if not store.node(run_id(n)):
            runs_skipped.append(run_id(n))
            continue
        for name, unit in FIGURES.items():
            v = d.get(name)
            if v is None:
                continue
            nodes.append({"id": f"metric:{run_id(n)}:{name}", "type": "Metric",
                          "attrs": {"name": name, "value": v, "of": run_id(n), "source_line": line_no, "unit": unit}})
            metrics += 1
    # a Commit node another module already wrote is left as it is
    commits = [c for cid, c in snap["commits"].items() if not store.node(cid)]
    written = store.write(commits + nodes, edges, written_by=code_stamp("tools.kgraph.ingest_artifacts"))
    return {"written": written, "by_set": by_set, "by_basis": by_basis, "branch_artifacts": len(snap["heads"]),
            "metrics": metrics, "listed": listed, "skipped": snap["skipped"], "runs_skipped": runs_skipped}


def current_versions_lines(store: GraphStore, budget_tokens: int | None = None) -> list[str]:
    """The CURRENT VERSIONS block of the session text, built from the Artifact nodes and nothing else. EVERY line is given: the four
    branch lines, every control file and decider program, the counts of the other sets and the closing sentence. No budget cuts it
    (`budget_tokens` is accepted for the callers that still pass one, and ignored: Greg, 2026-12-01, "Limits should be lifted if it
    cuts off messages or drops data")."""
    arts = {a["id"]: a for a in store.nodes("Artifact")}
    if not arts:
        return ["CURRENT VERSIONS: none on record (run tools.kgraph.ingest_artifacts)"]
    top = ["CURRENT VERSIONS (as last read into the graph):"]
    for repo, tag, label in LABELS:
        a = arts.get(f"artifact:{repo}:{tag}")
        if a:
            t = a["attrs"]
            top.append(f"- {label}: branch {t['branch']}, head {t['head'][:7]} ({str(t.get('head_date'))[:10]}), "
                       f"first read at {t.get('first_read_at') or t.get('as_read_at')}")
    files = []
    for a in sorted(arts.values(), key=lambda x: x["id"]):
        t = a["attrs"]
        if t.get("set") in ("control files", "decider programs"):
            basis = t.get("authoring_basis")
            files.append(f"- {t['path']}: version {t['version'][:7]}, authored by {t['authoring_run']}"
                         + (f" [{_tag(basis)}]" if basis else ""))
    sets: dict[str, int] = {}
    for a in arts.values():
        s = a["attrs"].get("set")
        if s in ("rule files", "execution plans", "run plans", "plan files", "agent files"):
            sets[s] = sets.get(s, 0) + 1
    order = ("rule files", "execution plans", "run plans", "plan files", "agent files")
    tail = ["- " + ", ".join(f"{sets.get(s, 0)} {s}" for s in order),
            "These are the versions as last read into the graph; check each with git before trusting it."]
    return top + files + tail


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--graph-dir", help="a scratch graph folder (checks only); left out, the real graph")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    r = ingest(store, read_snapshot(store.data_root, dirs))
    print("artifacts by set:", r["by_set"], "| branch artifacts:", r["branch_artifacts"])
    print("artifacts by authoring basis:", r["by_basis"])
    print("metrics written for", r["metrics"], "figures")
    print(f"artifacts whose basis is not a field ({len(r['listed'])}):")
    for x in r["listed"]:
        print("  ", x)
    print(f"files skipped ({len(r['skipped'])}):", *r["skipped"], sep="\n  " if r["skipped"] else " ")
    print(f"runs skipped, not an AgentRun node of the graph ({len(r['runs_skipped'])}):", ", ".join(r["runs_skipped"]) or "none")
    print("store wrote:", r["written"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
