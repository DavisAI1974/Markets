"""Stage 7f: the loop and the grounding check on rule versions, using the paper record.

  python3 -m tools.kgraph.rule_versions load  [--data <markets-data>] [--platform <paper-trading-platform>]
  python3 -m tools.kgraph.rule_versions check [--record] [--reviewer run:00NN]

load   Each edit of the paper runner's rules is one git commit of DavisAI1974/paper-trading-platform that
       changed a rule file. Each becomes a trial of the experiment record (plan 7a: "each version is a
       node in the stage-2 DAG"), in the order it was made, each on the one before. It carries no
       figure: the feed is not scored. Each paper run is tied to the rule version it ran under (the
       last rule commit that is in the history of the run's own code commit), in the record (the
       version's `links`) and in the graph (each `rulever:` node of that run points at that commit).
       The old runner's two rule files are read from the platform's branch RULE_REF by name (the command
       refuses, naming the ref, when it is not in the checkout). The own platform's rule files
       (paper_platform/rules) are followed on the checkout's own head, as a separate chain after the old one:
       each edit is a trial too. Each graph rule version of the own platform is tied to the trial of the commit
       that last changed its rule file (the trial's environment lists the Entity ids) or named in a Task; the
       report prints entities_of_the_own_platform = tied + named_in_a_task.
check  The grounding check of stage 4c on every rule version: which claim or finding does the rule
       rest on? With --record each check is kept as an Evaluation node. No link from a rule to a
       claim is ever made here: a missing one is what the check reports.

The loop itself is tools/ratchet with the control file LOOP_PROGRAM. It is not run from here.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.exp_dag import ExpDag
from . import grounding
from .extract import repo_dirs
from .sources import REPOS, code_stamp, commit_node, git, link
from .store import GraphStore, sha

RULE_FILES = ("tasty/paper/rules_cl.py", "tasty/paper/rules_cx.py")
# The old runner's two rule files live on this branch of the platform, not in the history of the checkout's head.
RULE_REF = "origin/claude/tasty-runner"
OWN_RULES_DIR = "paper_platform/rules"      # the own platform's rule files, followed on the checkout's own head
REPO = "paper-trading-platform"
LOOP_PROGRAM = Path(__file__).resolve().parents[1] / "ratchet" / "programs" / "paper_rules.md"


def load(dag: ExpDag, store: GraphStore, platform_dir) -> dict:
    by = code_stamp("tools.kgraph.rule_versions")
    try:
        git(platform_dir, "rev-parse", "--verify", "--quiet", RULE_REF + "^{commit}")
    except RuntimeError:
        raise RuntimeError(f"refused: the ref {RULE_REF} is not in the checkout {platform_dir}; the old runner's rule "
                           f"files are read from that branch by name and are not walked without it") from None
    commits = git(platform_dir, "log", "--reverse", "--format=%H", RULE_REF, "--", *RULE_FILES).split()
    runs = [t for t in dag.log() if (t.get("key") or "").startswith("paper-run:") and t.get("change")]
    in_force = {}
    for run in runs:
        c = run["change"]["commit"]
        try:
            in_force[c] = git(platform_dir, "log", "-1", "--format=%H", c, "--", *RULE_FILES) or None
        except RuntimeError:
            in_force[c] = None          # the run's commit is not in this checkout: said in the report
    before, parent, ids = len(dag.lines()), None, {}
    for c in commits:
        files = git(platform_dir, "show", "--format=", "--name-only", c).split()
        under = sorted(r["id"] for r in runs if in_force.get(r["change"]["commit"]) == c)
        parent = dag.push(
            hypothesis=git(platform_dir, "log", "-1", "--format=%s", c), status="recorded", parent=parent,
            change={"repo": REPOS[REPO], "commit": c}, metrics=[], links=under,
            environment={"what": "one edit of the paper runner's rules", "rule_files_changed": [f for f in files if f in RULE_FILES],
                         "files_changed": len(files)},
            note="A rule version. It carries no figure: nothing from the sandbox feed is scored. "
                 "Linked: the paper runs that ran under it.",
            key=f"rule-version:{c}", written_by=by)
        ids[c] = parent
    own = git(platform_dir, "log", "--reverse", "--format=%H", "--", OWN_RULES_DIR).split()
    # Each graph rule version of the own platform: tied to the record node of the commit that last changed its
    # rule file at its own commit, or named in a Task node.
    tied, not_tied = {}, []
    for rv in store.nodes("Entity"):
        a = rv["attrs"]
        if a.get("entity_kind") != "rule version" or a.get("platform") != "own paper platform":
            continue
        try:
            last = git(platform_dir, "log", "-1", "--format=%H", a["commit"], "--", f"{OWN_RULES_DIR}/{a['rule']}.json")
        except RuntimeError:
            last = ""
        if last in own:
            tied.setdefault(last, []).append(rv["id"])
        else:
            not_tied.append(rv)
    parent = None                                   # a separate chain after the old one
    for c in own:
        files = [f for f in git(platform_dir, "show", "--format=", "--name-only", c).split()
                 if f.startswith(OWN_RULES_DIR + "/")]
        parent = dag.push(
            hypothesis=git(platform_dir, "log", "-1", "--format=%s", c), status="recorded", parent=parent,
            change={"repo": REPOS[REPO], "commit": c}, metrics=[],
            environment={"what": "one edit of the own paper platform's rule files", "platform": "own paper platform",
                         "rule_files_changed": files, "files_changed": len(files),
                         "graph_rule_versions": sorted(tied.get(c, []))},
            note="A rule version of the own platform. It carries no figure: nothing from the sandbox feed is scored.",
            key=f"rule-version:{c}", written_by=by)
        ids[c] = parent
    nodes = {n["id"]: n for n in (commit_node(REPO, platform_dir, c) for c in commits + own)}
    edges = []
    for rv in store.nodes("Entity"):
        if rv["attrs"].get("entity_kind") != "rule version":
            continue
        version = in_force.get(rv["attrs"]["commit"])
        if version:
            edges.append(link("DERIVED_FROM", rv["id"], f"commit:{REPO}:{version[:10]}", key="rule version in force",
                              what="the commit that last changed the rule files before the run's own code commit",
                              found_by="git log -1 <run commit> -- " + " ".join(RULE_FILES)))
    for rv in not_tied:
        reason = (f"the graph rule version {rv['id']} (rule {rv['attrs']['rule']} at commit {rv['attrs']['commit']}) "
                  f"is not the last edit of {OWN_RULES_DIR}/{rv['attrs']['rule']}.json in any of the own platform's "
                  "rule-file commits of this checkout, so it is tied to no node of the record")
        nodes[f"task:rule-version-not-tied:{sha([rv['id']])}"] = {
            "id": f"task:rule-version-not-tied:{sha([rv['id']])}", "type": "Task",
            "attrs": {"text": reason, "state": "open", "reason": reason, "rule_version": rv["id"],
                      "left_out_by": "tools.kgraph.rule_versions"}}
    # What could not be placed is kept in the graph too (open, with the reason), not only in the report.
    for run in runs:
        c = run["change"]["commit"]
        if in_force.get(c) is None:
            reason = (f"the code commit {c} of the paper run {run['id']} is not in this checkout of "
                      f"{REPOS[REPO]}, so the rule version it ran under cannot be found and its rule versions "
                      "are not tied to a commit")
            nodes[f"task:run-commit-not-in-checkout:{sha([run['id'], c])}"] = {
                "id": f"task:run-commit-not-in-checkout:{sha([run['id'], c])}", "type": "Task",
                "attrs": {"text": reason, "state": "open", "reason": reason, "trial": run["id"],
                          "code_commit": c, "left_out_by": "tools.kgraph.rule_versions"}}
    graph = store.write(list(nodes.values()), edges, written_by=by)
    if len(dag.lines()) != before:
        dag.rebuild()
    n_tied = sum(len(v) for v in tied.values())
    return {"rule_versions": commits, "own_rule_versions": own,
            "own_platform_rule_versions": {"entities_of_the_own_platform": n_tied + len(not_tied), "tied": n_tied,
                                           "named_in_a_task": len(not_tied)}, "trial_ids": ids, "in_force": in_force,
            "runs_whose_commit_is_not_in_the_checkout": sorted(c for c, v in in_force.items() if v is None),
            "written": {"trials_new_or_revised": len(dag.lines()) - before, "graph": graph}}


def check(store: GraphStore, dirs: dict | None, reviewer: str, run: str | None, record: bool = True) -> dict:
    rvs = [e for e in store.nodes("Entity") if e["attrs"].get("entity_kind") == "rule version"]
    have = {e["id"] for e in store.nodes("Evaluation")}
    out = {"checked": len(rvs), "need_evidence": 0, "evaluations_written": 0, "each": []}
    own_ids = {e["id"] for e in rvs if e["attrs"].get("platform") == "own paper platform"}
    for rv in sorted(rvs, key=lambda n: n["id"]):
        r = grounding.check_node(store, rv["id"], dirs)
        out["need_evidence"] += r["decision"] == "revise"
        out["each"].append({"rule_version": rv["id"], "decision": r["decision"], "reason": r["reason"],
                            "required_evidence": r["required_evidence"]})
        if record:
            eid = grounding.record(store, r, reviewer=reviewer, run=run)
            out["evaluations_written"] += eid not in have
            have.add(eid)
    # The two counts of the done-line, the own platform's apart from the old runner's (ticket 07 point 6): the old
    # runner's rule versions stay asking; the own platform's are the ones the ties are made for.
    for name, keep in (("own_platform", True), ("old_runner", False)):
        rows = [e for e in out["each"] if (e["rule_version"] in own_ids) == keep]
        need = sum(e["decision"] == "revise" for e in rows)
        out[name] = {"checked": len(rows), "need_evidence": need, "have_a_path": len(rows) - need}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    sub.add_parser("load")
    p = sub.add_parser("check")
    p.add_argument("--record", action="store_true")
    p.add_argument("--reviewer", default=None)
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    if a.verb == "load":
        if REPO not in dirs:
            print("no paper-trading-platform checkout: pass --platform", file=sys.stderr)
            return 2
        try:
            out = load(ExpDag(a.data), store, dirs[REPO])
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 2
        print(json.dumps({k: v for k, v in out.items() if k != "trial_ids"}, indent=1))
    else:
        reviewer = a.reviewer or code_stamp("tools.kgraph.rule_versions")
        out = check(store, dirs, reviewer, reviewer if reviewer.startswith("run:") else None, record=a.record)
        print(json.dumps({k: v for k, v in out.items() if k != "each"}, indent=1))
        for e in out["each"]:
            print(f"{e['rule_version']}: {e['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
