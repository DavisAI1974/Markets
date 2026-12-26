"""Stage 7f: the grounding check on rule versions of the own platform. Each edit of the platform's rule files is a trial of
the experiment record (plan 7a), each graph rule version is tied to the trial of the commit that last changed its rule
file, and a rule version with no finding under it is reported. Real commits and the real kept runs only; nothing is scored."""

import subprocess

import pytest

from tools.exp_dag import ExpDag
from tools.kgraph import extract, ingest_platform, rule_versions
from tools.kgraph.store import GraphStore

from .realrecords import data_root


# the four runs of the own platform (as in test_stage7d_platform.py)
PLATFORM_RUNS = ("036ed57524584afdaeb0bc60be6aaa71", "06ce6b90c0384057997e17a22d7a4624",
                 "064df1c2b58f46999f0276304c10d49e", "058313bbf2304bb0bb14aaed3315ab0e")


def _git(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    root = data_root()
    dirs = extract.repo_dirs(root, None, None)
    if "paper-trading-platform" not in dirs:
        pytest.skip("no paper-trading-platform checkout beside Markets")
    tmp = tmp_path_factory.mktemp("g")
    store = GraphStore(root, graph_dir=tmp / "graph")
    dag = ExpDag(root, exp_dir=tmp / "experiments")
    plat = dirs["paper-trading-platform"]
    for r in PLATFORM_RUNS:
        try:
            ingest_platform.load_run(store, dag, root, r)
        except RuntimeError as e:
            pytest.skip(f"paper-runs/{r} cannot be fetched: {e}")
    report = rule_versions.load(dag, store, plat)
    return store, dag, plat, report


def test_each_edit_of_the_own_platforms_rule_files_is_a_trial_on_the_one_before(made):
    store, dag, plat, report = made
    own = _git(plat, "log", "--reverse", "--format=%H", "--", rule_versions.OWN_RULES_DIR).split()
    assert [c[:7] for c in own] == ["1757145", "95400eb", "23eb515", "ff20103"] and report["own_rule_versions"] == own
    mine = [t for t in dag.log() if (t.get("key") or "").startswith("rule-version:")]
    assert [t["change"]["commit"] for t in mine] == own
    assert [t["key"] for t in mine] == [f"rule-version:{c}" for c in own]
    assert mine[0]["parent"] is None and mine[1]["parent"] == mine[0]["id"]      # one chain
    for t, c in zip(mine, own):
        assert t["hypothesis"] == _git(plat, "log", "-1", "--format=%s", c) and t["status"] == "recorded"
        assert t["metrics"] == []
        files = [f for f in _git(plat, "show", "--format=", "--name-only", c).splitlines()
                 if f.startswith(rule_versions.OWN_RULES_DIR + "/")]
        assert t["environment"]["platform"] == "own paper platform"
        assert t["environment"]["rule_files_changed"] == files
    assert [len(t["environment"]["rule_files_changed"]) for t in mine] == [30, 2, 17, 1]


def test_each_graph_rule_version_of_the_own_platform_is_tied_to_its_record_node_or_named_in_a_task(made):
    store, dag, plat, report = made
    ents = [e for e in store.nodes("Entity") if e["attrs"].get("entity_kind") == "rule version"
            and e["attrs"].get("platform") == "own paper platform"]
    assert len(ents) == 30
    trials = {t["change"]["commit"]: t for t in dag.log() if (t.get("key") or "").startswith("rule-version:")}
    tied, untied = {}, []
    for e in ents:
        last = _git(plat, "log", "-1", "--format=%H", e["attrs"]["commit"], "--", f"{rule_versions.OWN_RULES_DIR}/{e['attrs']['rule']}.json")
        (tied.setdefault(last, []) if last in report["own_rule_versions"] else untied).append(e["id"])
    for c in report["own_rule_versions"]:
        assert trials[c]["environment"]["graph_rule_versions"] == sorted(tied.get(c, []))
    tasks = [t for t in store.nodes("Task") if t["id"].startswith("task:rule-version-not-tied:")]
    assert sorted(t["attrs"]["rule_version"] for t in tasks) == sorted(untied)
    fig = report["own_platform_rule_versions"]
    assert fig == {"entities_of_the_own_platform": 30, "tied": sum(map(len, tied.values())), "named_in_a_task": len(untied)}
    assert fig["tied"] + fig["named_in_a_task"] == fig["entities_of_the_own_platform"]


def test_loading_again_adds_nothing(made):
    store, dag, plat, report = made
    again = rule_versions.load(dag, store, plat)
    assert again["written"] == {"trials_new_or_revised": 0, "graph": {"new": 0, "revised": 0, "unchanged": again["written"]["graph"]["unchanged"]}}


def test_a_rule_version_rests_on_no_finding_yet_and_the_check_says_so(made):
    store, dag, plat, _ = made
    out = rule_versions.check(store, None, reviewer="code:test", run=None)
    rvs = [e for e in store.nodes("Entity") if e["attrs"].get("entity_kind") == "rule version"]
    # 30 = the figure the scratch graph holds, taken by: len([e for e in store.nodes("Entity") if
    # e["attrs"].get("entity_kind") == "rule version"]) after the four ingest_platform.load_run runs
    # (30 with platform == "own paper platform")
    assert out["checked"] == len(rvs) == 30 and out["need_evidence"] == 30
    evals = store.nodes("Evaluation")
    assert len(evals) == 30 and {e["dst"] for e in store.edges("EVALUATES")} == {r["id"] for r in rvs}
    one = evals[0]["attrs"]
    assert one["decision"] == "revise" and any("DERIVED_FROM" in x for x in one["required_evidence"])
    assert rule_versions.check(store, None, reviewer="code:test", run=None)["evaluations_written"] == 0   # one line a check
    assert store.check_all() == []
