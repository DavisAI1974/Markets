"""Tickets 05 and 06 of the 44 (`defend check`, `unchecked`, the CONTRADICTS link, `withdraw-link`, `conflicts`, `disposition`).

Checks without the engine. The graph is a scratch copy of the real graph READ FROM GIT at a NAMED markets-data commit
(COMMIT, below: the main session writes into the real graph all day, so nothing here reads it as it stands). The claim
is a real claim file at that commit, the artifact is the real tools/decider/programs/decider_v1.py, the challenge is made
by a real reviewer run of the record. Nothing is shown on a real trial. Writes go to a scratch folder only.
A case the record does not hold is in the one separated section at the end, each with a `# change:` comment.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tarfile

import pytest

from tools.kgraph import defend, outcome, research_home, verify
from tools.kgraph.store import GraphStore

from .realrecords import PAPER, data_root

COMMIT = "e7aa593e"          # markets-data: the commit the scratch graph and the claim files are read at, so the check does not move as the record grows
PROPOSER, REVIEWER, REVIEWER2 = "run:0002", "run:0003", "run:0005"
CLAIMS = f"{PAPER}/claims-20261124/decider_v1"
ART = "tools/decider/programs/decider_v1.py"
# a real record tracked in markets-data (the journal of the own platform's kept run 89be2dcca36f406aa4490669cadbcdaf on trade day 2023-10-02):
# the outcome record of these checks; it was added at JOURNAL_AT, later than COMMIT
JOURNAL = f"{PAPER}/trials-20261129/30-minute-test-decider-v2-89be2dcca36f406aa4490669cadbcdaf/events.jsonl"
JOURNAL_AT = "83ba287f"


def _git(root, *a):
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True)


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    root = data_root()
    if _git(root, "cat-file", "-t", COMMIT).stdout.strip() != b"commit":
        pytest.skip(f"markets-data commit {COMMIT} is not in this checkout")
    d = tmp_path_factory.mktemp("graph0")
    tar = _git(root, "archive", COMMIT, "graph").stdout
    p = d / "g.tar"
    p.write_bytes(tar)
    with tarfile.open(p) as t:
        t.extractall(d, filter="data")
    return {"root": root, "graph0": d / "graph", "claims": {}}


@pytest.fixture()
def w(pristine, tmp_path):
    g = tmp_path / "graph"
    shutil.copytree(pristine["graph0"], g)
    (tmp_path / "f").mkdir()
    out = dict(pristine, graph=g, tmp=tmp_path / "f", n=0)
    for run in (PROPOSER, REVIEWER, REVIEWER2):
        if not fresh(out).node(run):
            pytest.skip(f"{run} is not in the graph at {COMMIT}")
    return out


def fresh(w):
    return GraphStore(w["root"], graph_dir=w["graph"])


def reg(w, name="condition-1"):
    raw = _git(w["root"], "show", f"{COMMIT}:{CLAIMS}/{name}.json").stdout
    w["n"] += 1
    src = w["tmp"] / f"{name}-{w['n']}.json"
    src.write_bytes(raw)
    return defend.register(fresh(w), src, PROPOSER)["claim"]


def chal(w, cid, run=REVIEWER):
    s = fresh(w)
    w["n"] += 1
    b, f = w["tmp"] / f"b{w['n']}.md", w["tmp"] / f"c{w['n']}.json"
    b.write_text(defend.brief(s, cid), encoding="utf-8")
    f.write_text(json.dumps({
        "alternatives": ["the program reads differently than the condition says"],
        "falsifiers": [{"observation": "a line of the program that does the opposite", "record": "the program file"}],
        "distinguishing_observation": "the line of the program the condition is about",
        "what_was_checked": ["the artifact in the brief"], "what_was_observed": ["the lines named stand in the file"],
        "what_remains_open": ["how it behaves on the tape"], "objections": ["none beyond what remains open"],
        "saw_proposer_reasoning": False, "what_i_opened": ["the brief only"]}), encoding="utf-8")
    return defend.challenge(s, cid, f, run, b)["evaluation"]


def program_input(w, cid):
    c = fresh(w).node(cid)["attrs"]
    return {"what": "the decider program", "repo": c["artifact_repo"], "path": c["artifact_path"], "commit": c["code_commit"]}


def journal_input(w):
    c = _git(w["root"], "log", "-1", "--format=%H", JOURNAL_AT, "--", JOURNAL).stdout.decode().strip()
    if not c:
        pytest.skip(f"{JOURNAL} is not tracked at {JOURNAL_AT}")
    return {"what": "the journal of the own platform's kept run", "repo": "markets-data", "path": JOURNAL, "commit": c, "outcome_record": True}


def release(w, cid, run=REVIEWER):
    j = journal_input(w)
    w["n"] += 1
    return outcome.release(fresh(w), cid, run, [f"markets-data:{JOURNAL}@{j['commit']}"], w["tmp"] / f"out{w['n']}")


def ready(w, cid, run=REVIEWER):
    """The reviewer's own challenge, then the release of the outcome records to it: the order the plan says."""
    chal(w, cid, run)
    return release(w, cid, run)


def check_file(w, cid, name="check.json", mutate=None):
    """A check file in the shape of the plan: one entry for EACH falsifier of the claim, over the real program."""
    s = fresh(w)
    entries = []
    for i, f in enumerate(s.node(cid)["attrs"]["falsifiers"]):
        entries.append({
            "falsifier": f["observation"], "check_type": "deterministic", "method": "read of the program text",
            "method_version": "reviewer reading, 1", "location": ART, "scope": "the program file at the claim's commit",
            "what_was_checked": [f"the program file for falsifier {i}"],
            "what_was_observed": ["the lines read hold no such skip"], "what_remains_open": ["how it behaves on the tape"],
            "reproducibility": "open the file at the commit named in inputs and read the lines named",
            "exceptions": [],
            "observations": [{"event": f"{JOURNAL} line {k}", "seen": False} for k in (1, 2, 3)]})
    d = {"inputs": [program_input(w, cid), journal_input(w)], "checks": entries}
    if mutate:
        mutate(d)
    p = w["tmp"] / name
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def run_check(w, cid, path, run=REVIEWER):
    return verify.check(fresh(w), cid, path, run)


def kept(w, verb):
    return [t for t in fresh(w).nodes("Task") if t["attrs"].get("verb") == verb]


# ---- ticket 05: `defend check` ---------------------------------------------------------------------------------
def test_a_check_is_refused_until_an_independent_challenge_is_on_record_and_the_refusal_is_kept(w):
    cid = reg(w)
    f = check_file(w, cid)
    with pytest.raises(defend.schema.Refused, match="independent challenge"):
        run_check(w, cid, f)
    assert len(kept(w, "check")) == 1 and kept(w, "check")[0]["attrs"]["state"] == "blocked"
    assert not verify.checks_of(fresh(w), cid)


def test_a_check_is_refused_from_the_proposer_and_from_a_run_that_is_not_a_reviewer(w):
    cid = reg(w)
    ready(w, cid)
    f = check_file(w, cid)
    with pytest.raises(defend.schema.Refused, match="registered"):
        run_check(w, cid, f, PROPOSER)
    scout = next(r["id"] for r in fresh(w).nodes("AgentRun") if str(r["attrs"].get("role", "")).lower().startswith("scout"))
    with pytest.raises(defend.schema.Refused, match="reviewer"):
        run_check(w, cid, f, scout)
    assert not verify.checks_of(fresh(w), cid) and len(kept(w, "check")) == 2


def test_one_evaluation_for_each_falsifier_with_no_verdict_and_the_hashes_code_computed(w):
    cid = reg(w)
    ready(w, cid)
    s = fresh(w)
    fals = s.node(cid)["attrs"]["falsifiers"]
    assert len(fals) == 2
    res = run_check(w, cid, check_file(w, cid))
    evs = verify.checks_of(fresh(w), cid)
    assert len(evs) == 2 and sorted(res["evaluations"]) == sorted(e["id"] for e in evs)
    art = subprocess.run(["git", "-C", str(verify.repo_dirs(w["root"], None, None)["Markets"]), "show",
                          f"{s.node(cid)['attrs']['code_commit']}:{ART}"], capture_output=True).stdout
    import hashlib
    for e in sorted(evs, key=lambda x: x["attrs"]["falsifier_index"]):
        a = e["attrs"]
        assert a["rubric"].startswith("falsifier check v1") and a["reviewer"] == REVIEWER
        assert a["expected_observation"] == fals[a["falsifier_index"]]["observation"]      # copied by code from the registration
        assert a["inputs"][0]["sha256"] == hashlib.sha256(art).hexdigest() and a["inputs"][0]["bytes"] == len(art)
        assert a["claim_revision"] == s.node(cid)["rev"] and a["input_hash"]
        assert not {"verdict", "passed", "failed", "pass", "result", "status", "confidence"} & set(a)
        assert any(x["src"] == REVIEWER and x["dst"] == e["id"] for x in fresh(w).edges("PRODUCED"))
    assert {e["attrs"]["falsifier_index"] for e in evs} == {0, 1}


def test_a_check_needs_one_entry_for_each_falsifier_and_names_only_those_of_the_revision(w):
    cid = reg(w)
    ready(w, cid)
    for name, mut, why in (("one.json", lambda d: d["checks"].pop(), "no entry for the falsifier"),
                           ("odd.json", lambda d: d["checks"][0].update(falsifier="a falsifier nobody registered"), "not one of revision"),
                           ("dup.json", lambda d: d["checks"].append(dict(d["checks"][0])), "twice"),
                           ("key.json", lambda d: d["checks"][0].update(confidence="high"), "unknown key confidence"),
                           ("top.json", lambda d: d.update(verdict="x"), "unknown key verdict"),
                           ("type.json", lambda d: d["checks"][0].update(check_type="by eye"), "check_type")):
        with pytest.raises(defend.schema.Refused, match=why):
            run_check(w, cid, check_file(w, cid, name, mut))
    assert not verify.checks_of(fresh(w), cid)


def test_unchecked_lists_each_falsifier_with_no_check_and_a_check_removes_it(w):
    cid = reg(w)
    ready(w, cid)
    lines = [l for l in verify.unchecked(fresh(w)) if l.startswith(cid)]
    assert len(lines) == 2 and "falsifier 0:" in lines[0] and "falsifier 1:" in lines[1]
    run_check(w, cid, check_file(w, cid))
    assert not [l for l in verify.unchecked(fresh(w)) if l.startswith(cid)]
    cid2 = reg(w, "condition-2")
    assert [l for l in verify.unchecked(fresh(w)) if l.startswith(cid2)]
    assert defend.main(["unchecked", "--data", str(w["root"]), "--graph-dir", str(w["graph"])]) == 0


# ---- [9]: the check answers the revision named in the release, and only records named in a release --------------
def test_a_check_is_refused_when_no_release_of_records_to_the_run_is_on_record(w):
    cid = reg(w)
    chal(w, cid)                               # challenged, nothing handed over
    with pytest.raises(defend.schema.Refused, match="no release"):
        run_check(w, cid, check_file(w, cid))
    assert not verify.checks_of(fresh(w), cid)


def test_an_outcome_record_input_must_be_named_in_a_release_to_that_run(w):
    cid = reg(w)
    ready(w, cid)
    other = lambda d: d["inputs"][1].update(path=f"{PAPER}/agent-runs.jsonl", what="a record that was never released")
    with pytest.raises(defend.schema.Refused, match="not named in a release"):
        run_check(w, cid, check_file(w, cid, "o.json", other))
    assert not verify.checks_of(fresh(w), cid)
    run_check(w, cid, check_file(w, cid, "ok.json"))            # the same record, named in the release: written
    assert len(verify.checks_of(fresh(w), cid)) == 2


def _two_claims(w):
    """cid_a is released an agent record other than the journal; cid_b is released the journal (to the same reviewer)."""
    cid_a, cid_b = reg(w), reg(w, "condition-2")
    chal(w, cid_b)
    release(w, cid_b)
    chal(w, cid_a)
    other = f"{CLAIMS}/condition-2.json"
    c = _git(w["root"], "log", "-1", "--format=%H", COMMIT, "--", other).stdout.decode().strip()
    outcome.release(fresh(w), cid_a, REVIEWER, [f"markets-data:{other}@{c}"], w["tmp"] / "out-a")
    return cid_a, cid_b, other, c


def test_a_record_of_another_release_listed_without_outcome_record_is_refused_unless_this_release_names_it(w):
    cid_a, cid_b, other, c = _two_claims(w)
    drop = lambda d: d["inputs"][1].pop("outcome_record")        # the check file does not say the journal is an outcome record
    with pytest.raises(defend.schema.Refused, match="not named in a release"):
        run_check(w, cid_a, check_file(w, cid_a, "k.json", drop))     # it is one: the release of cid_b names it, not that of cid_a
    assert not verify.checks_of(fresh(w), cid_a)
    kept_it = lambda d: d["inputs"][1].update(what="the record this release names", path=other, commit=c)
    run_check(w, cid_a, check_file(w, cid_a, "ok.json", lambda d: (drop(d), kept_it(d))))     # named in the release of cid_a: written
    assert len(verify.checks_of(fresh(w), cid_a)) == 2


def test_a_record_that_says_it_is_not_an_outcome_record_is_still_one_when_a_release_names_its_path(w):
    cid_a, cid_b, other, c = _two_claims(w)
    says_no = lambda d: d["inputs"][1].update(outcome_record=False)
    with pytest.raises(defend.schema.Refused, match="not named in a release"):
        run_check(w, cid_a, check_file(w, cid_a, "n.json", says_no))


def _scratch_repo(w, files):
    """A scratch git repo holding the given {path: bytes}; (dirs with it as 'scratch', {path: its commit})."""
    r = w["tmp"] / "scratch-repo"
    r.mkdir()
    _git(r, "init", "-q")
    for path, raw in files.items():
        (r / path).parent.mkdir(parents=True, exist_ok=True)
        (r / path).write_bytes(raw)
    _git(r, "add", "-A")
    _git(r, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", "scratch")
    return {**verify.repo_dirs(w["root"], None, None), "scratch": r}, _git(r, "rev-parse", "HEAD").stdout.decode().strip()


# change (the next test): the real file `condition-2.json` at COMMIT is copied, byte for byte, into a scratch repo at the
# path the door gives an after-the-fact file (`afterwards-q-0001/afterwards_layers.json` under a root `<mailbox>-afterwards`,
# tools/decider/serve.py:416) and, for the control, at a path that is not one; and at a path beside a `trial-id` file (the
# file the loop writes into a folder a trial kept, tools/ratchet/loop.py:64, with the shape `{"id": ...}`). Only the path
# and the repo differ; the real record holds no such file in git.
@pytest.mark.parametrize("path, extra, refused", [
    ("q-1-afterwards/afterwards-q-0001/afterwards_layers.json", {}, True),
    ("runs/q-1-afterwards/anything.json", {}, True),
    ("kept/run-7/trades.jsonl", {"kept/run-7/trial-id": b'{"id": "trial-7"}\n'}, True),
    ("kept/run-7/trades.jsonl", {}, False),
    ("notes/condition-2.json", {}, False)])
def test_a_record_under_an_afterwards_root_or_a_trials_kept_folder_is_an_outcome_record_by_where_it_lies(w, path, extra, refused):
    cid = reg(w)
    ready(w, cid)
    raw = _git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-2.json").stdout
    dirs, c = _scratch_repo(w, {path: raw, **extra})
    put = lambda d: d["inputs"][1].update(what="a file of a scratch repo", repo="scratch", path=path, commit=c, outcome_record=False)
    f = check_file(w, cid, "s.json", put)
    if refused:
        with pytest.raises(defend.schema.Refused, match="not named in a release"):
            verify.check(fresh(w), cid, f, REVIEWER, dirs)
        assert not verify.checks_of(fresh(w), cid)
    else:
        verify.check(fresh(w), cid, f, REVIEWER, dirs)
        assert verify.checks_of(fresh(w), cid)


# A real kept after-the-fact file of run 9c738b13 (its afterwards.jsonl.gz, in a folder that holds no `trial-id` file and has no
# folder named `afterwards-*` or `*-afterwards`), read at markets-data 532abd56: it is an outcome record by what it HOLDS (the
# header line the afterwards writer puts first: `known_only_afterwards` true), whatever its path. The control is the same trial's
# signals.jsonl.gz, which holds no such header and is named in no release: it is not one (no change of the record).
TRIAL = f"{PAPER}/trials-20261129/30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f"


@pytest.mark.parametrize("name, refused", [("afterwards.jsonl.gz", True), ("signals.jsonl.gz", False)])
def test_a_kept_file_that_holds_the_afterwards_header_is_an_outcome_record_whatever_its_path(w, name, refused):
    cid = reg(w)
    ready(w, cid)
    put = lambda d: d["inputs"][1].update(what=f"{name} of the trial", path=f"{TRIAL}/{name}", commit="532abd56")
    put_flag = lambda d: (put(d), d["inputs"][1].pop("outcome_record", None))
    f = check_file(w, cid, "t.json", put_flag)
    if refused:
        with pytest.raises(defend.schema.Refused, match="not named in a release"):
            run_check(w, cid, f)
        assert not verify.checks_of(fresh(w), cid)
    else:
        run_check(w, cid, f)
        assert verify.checks_of(fresh(w), cid)


def test_a_check_answers_the_released_revision_not_the_one_current_later(w):
    cid = reg(w)
    ready(w, cid)
    raw = json.loads(_git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-1.json").stdout)
    raw["scope"] += " (reworded after the release)"
    raw["falsifiers"][0]["observation"] += " (reworded)"
    raw["outcome_visibility"] = {"outcome_seen": True, "what": "the released records were handed to a reviewer"}
    f = w["tmp"] / "rev2.json"
    f.write_text(json.dumps(raw))
    assert defend.register(fresh(w), f, PROPOSER)["claim"] == cid
    s = fresh(w)
    assert s.node(cid)["rev"] == 2 and s.node(cid)["attrs"]["registered_after_outcome_release"] is True
    assert "registered_after_outcome_release" not in s.history(cid)[0]["attrs"]
    old = s.history(cid)[0]["attrs"]["falsifiers"]
    entries = lambda d: [e.update(falsifier=old[i]["observation"]) for i, e in enumerate(d["checks"])]
    run_check(w, cid, check_file(w, cid, "old.json", entries))
    assert {e["attrs"]["claim_revision"] for e in verify.checks_of(fresh(w), cid)} == {1}
    assert any("reworded" in l for l in verify.unchecked(fresh(w)))         # revision 2 is still unchecked


def test_a_later_revision_after_a_release_without_outcome_seen_is_refused(w):
    cid = reg(w)
    ready(w, cid)
    raw = json.loads(_git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-1.json").stdout)
    raw["scope"] += " (reworded after the release)"
    raw["outcome_visibility"] = {"outcome_seen": False, "what": "nothing of an outcome had been seen"}
    f = w["tmp"] / "rev2.json"
    f.write_text(json.dumps(raw))
    with pytest.raises(defend.schema.Refused, match="after a release"):
        defend.register(fresh(w), f, PROPOSER)
    assert fresh(w).node(cid)["rev"] == 1


# ---- [11]: one line for each event looked at, each its own; no yes or no for the falsifier as a whole ----------------
def test_each_event_looked_at_is_its_own_line_on_the_evaluation_and_nothing_is_added_up(w):
    cid = reg(w)
    ready(w, cid)
    run_check(w, cid, check_file(w, cid))
    for e in verify.checks_of(fresh(w), cid):
        a = e["attrs"]
        assert a["observations"] == [{"event": f"{JOURNAL} line {k}", "seen": False} for k in (1, 2, 3)]
        assert not {"seen", "seen_count", "n_seen", "total", "rate", "any_seen"} & set(a)


@pytest.mark.parametrize("name,mutate,why", [
    ("none.json", lambda d: d["checks"][0].pop("observations"), "observations"),
    ("empty.json", lambda d: d["checks"][0].update(observations=[]), "observations"),
    ("event.json", lambda d: d["checks"][0]["observations"][0].update(event=" "), "event"),
    ("seenstr.json", lambda d: d["checks"][0]["observations"][0].update(seen="yes"), "seen must be true or false"),
    ("noseen.json", lambda d: d["checks"][0]["observations"][0].pop("seen"), "seen must be true or false"),
    ("unseenat.json", lambda d: d["checks"][0]["observations"][0].update(observed_at={"input": "x"}), "observed_at"),
    ("noat.json", lambda d: d["checks"][0]["observations"][0].update(seen=True), "observed_at"),
    ("badkey.json", lambda d: d["checks"][0]["observations"][0].update(verdict="no"), "unknown key verdict"),
    ("badinput.json", lambda d: d["checks"][0]["observations"][0].update(
        seen=True, observed_at={"input": "no such input", "lines": "1-1", "quote": "x"}), "names no input"),
    ("badquote.json", lambda d: d["checks"][0]["observations"][0].update(
        seen=True, observed_at={"input": "the decider program", "lines": "1-1", "quote": "words that are not on that line"}), "quote"),
])
def test_an_observation_that_breaks_the_shape_is_refused_and_nothing_is_written(w, name, mutate, why):
    cid = reg(w)
    ready(w, cid)
    with pytest.raises(defend.schema.Refused, match=why):
        run_check(w, cid, check_file(w, cid, name, mutate))
    assert not verify.checks_of(fresh(w), cid)


# ---- [12]: a quoted line is not searched for verdict words; the reviewer's own words are --------------------------
# ---- the one separated section: cases the real record does not hold -------------------------------------------------
PLAN = "research/kalshi/FRANKIE_INDEPENDENT_SCIENTIFIC_VERIFIER_PLAN.md"


def _label_line(w):
    """(commit, line number, the real line) of a real file of this repository whose own words hold a verifier-plan label."""
    here = verify.repo_dirs(w["root"], None, None)["Markets"]
    c = subprocess.run(["git", "-C", str(here), "log", "-1", "--format=%H", "--", PLAN], capture_output=True, text=True).stdout.strip()
    if not c:
        pytest.skip(f"{PLAN} is not in this Markets checkout")
    for n, l in enumerate(_git(here, "show", f"{c}:{PLAN}").stdout.decode().splitlines(), 1):
        if "SUPPORTED_WITHIN_SCOPE" in l:
            return c, n, l
    pytest.skip("no line of the plan holds a label")


def _quoting(w, cid, name, extra=None):
    c, n, line = _label_line(w)

    def mut(d):
        # change: the first observation of the first entry is marked seen:true at a real line of the verifier plan that
        # holds the words SUPPORTED_WITHIN_SCOPE (the real record holds no seen observation); nothing else is changed.
        d["inputs"].append({"what": "the verifier plan", "repo": "Markets", "path": PLAN, "commit": c})
        d["checks"][0]["observations"][0] = {"event": "the plan's own line", "seen": True, "observed_at": {
            "input": "the verifier plan", "lines": f"{n}-{n}", "quote": line}}
        if extra:
            extra(d)
    return check_file(w, cid, name, mut)


def test_a_quoted_line_is_not_searched_for_verdict_words_and_the_reviewers_own_words_are(w):
    cid = reg(w)
    ready(w, cid)
    for name, extra, why in (("w1.json", lambda d: d["checks"][0]["what_was_observed"].append("the line says SUPPORTED_WITHIN_SCOPE"), "SUPPORTED_WITHIN_SCOPE"),
                             ("w2.json", lambda d: d["checks"][0]["observations"][1].update(event="REFUTED_WITH_EVIDENCE"), "REFUTED_WITH_EVIDENCE"),
                             ("w3.json", lambda d: d["checks"][0]["observations"][0]["observed_at"].update(statement="it is SUPPORTED_WITHIN_SCOPE"), "SUPPORTED_WITHIN_SCOPE")):
        with pytest.raises(defend.schema.Refused, match=why):
            run_check(w, cid, _quoting(w, cid, name, extra))
    assert not verify.checks_of(fresh(w), cid)
    run_check(w, cid, _quoting(w, cid, "w4.json"))                     # the same words in `quote`: written
    ev = [e for e in verify.checks_of(fresh(w), cid) if e["attrs"]["falsifier_index"] == 0][0]
    assert "SUPPORTED_WITHIN_SCOPE" in ev["attrs"]["observations"][0]["observed_at"]["quote"]


def test_a_check_is_refused_when_a_release_names_a_revision_no_challenge_of_which_is_on_record(w):
    cid = reg(w)
    ready(w, cid)                               # revision 1: its own challenge, then the release of the journal to REVIEWER
    raw = json.loads(_git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-1.json").stdout)
    raw["scope"] += " (reworded after the release)"
    raw["outcome_visibility"] = {"outcome_seen": True, "what": "the released records were handed to a reviewer"}
    f = w["tmp"] / "rev2.json"
    f.write_text(json.dumps(raw))
    defend.register(fresh(w), f, PROPOSER)      # revision 2 stands; the only challenge on record is of revision 1
    s = fresh(w)
    (rel,) = outcome.releases_of(s, cid)
    # change: the release Task of revision 1 (the real record `ready` wrote) is written again with `claim_revision` 2 and
    # nothing else changed: the real record holds no release of a revision that has no challenge (`outcome.release`
    # refuses to write one), and this is the one case that reaches the refusal in `verify._check` for it.
    s.write([{"id": rel["id"], "type": "Task", "attrs": {**rel["attrs"], "claim_revision": 2}}], [], written_by=REVIEWER)
    s = fresh(w)
    assert [r["attrs"]["claim_revision"] for r in outcome.releases_of(s, cid)] == [2]
    assert {e["attrs"]["claim_revision"] for e in defend.challenges_of(s, cid)} == {1}
    with pytest.raises(defend.schema.Refused, match="no independent challenge of .* revision 2"):
        run_check(w, cid, check_file(w, cid))
    assert not verify.checks_of(fresh(w), cid)


# ---- ticket 06 [13]: a seen observation of a deterministic check is a counter Claim and a CONTRADICTS link ----------
def test_a_seen_observation_of_a_deterministic_check_writes_a_counter_claim_and_a_contradicts_link_both_standing(w):
    cid = reg(w)
    ready(w, cid)
    before = fresh(w)
    claim_before = before.node(cid)
    res = run_check(w, cid, _quoting(w, cid, "seen.json"))
    s = fresh(w)
    ev = [e for e in verify.checks_of(s, cid) if e["attrs"]["falsifier_index"] == 0][0]
    links = [e for e in s.edges("CONTRADICTS") if e["dst"] == cid]
    assert len(links) == 1                                  # one link for the one seen observation; the two unseen write none
    l = links[0]
    assert (l["attrs"]["claim_revision"], l["attrs"]["check"], l["attrs"]["falsifier"]) == (1, ev["id"], ev["attrs"]["falsifier"])
    counter = s.node(l["src"])
    obs = ev["attrs"]["observations"][0]["observed_at"]
    assert counter["type"] == "Claim" and counter["attrs"]["statement_kind"] == "measurement" and counter["attrs"]["inference"] is False
    assert counter["attrs"]["text"] == obs["quote"] and counter["attrs"]["quote"] == obs["quote"]
    assert (counter["attrs"]["line_start"], counter["attrs"]["line_end"]) == (obs["line_start"], obs["line_end"])
    src = s.node(counter["attrs"]["source"])
    assert src and src["type"] == "Source" and src["attrs"]["path"] == PLAN
    assert any(e["src"] == src["id"] and e["dst"] == counter["id"] for e in s.edges("SUPPORTS"))     # write rule 1's link
    assert s.node(cid) == claim_before and s.node(cid)["rev"] == 1                                    # the claim is untouched: both stand
    assert not any(e["attrs"].get("withdrawn") for e in s.edges("CONTRADICTS", withdrawn=True))
    assert res["contradicts"] == [l["id"]]
    again = run_check(w, cid, _quoting(w, cid, "seen.json"))           # the same file again: the same nodes, one link
    assert len([e for e in fresh(w).edges("CONTRADICTS") if e["dst"] == cid]) == 1


def test_a_model_assisted_check_writes_no_link_and_its_seen_observations_wait_for_a_human_reading(w):
    cid = reg(w)
    ready(w, cid)
    mut = lambda d: d["checks"][0].update(check_type="model-assisted")
    run_check(w, cid, _quoting(w, cid, "ma.json", mut))
    s = fresh(w)
    assert not [e for e in s.edges("CONTRADICTS") if e["dst"] == cid]
    waiting = verify.waiting(s)
    assert len(waiting) == 1 and waiting[0]["claim"] == cid and waiting[0]["observation"]["seen"] is True
    assert "SUPPORTED_WITHIN_SCOPE" in waiting[0]["observation"]["observed_at"]["quote"]


# ---- [18]: an objection stays an unresolved objection on the challenge; it writes no CONTRADICTS link ----------------
def test_an_objection_in_a_challenge_stays_on_the_challenge_and_writes_no_contradicts_link(w):
    cid = reg(w)
    s = fresh(w)
    w["n"] += 1
    b, f = w["tmp"] / f"b{w['n']}.md", w["tmp"] / f"c{w['n']}.json"
    b.write_text(defend.brief(s, cid), encoding="utf-8")
    objection = "the program's skip may not look at the trade id, which the condition says it does"
    f.write_text(json.dumps({
        "alternatives": ["the program reads differently than the condition says"],
        "falsifiers": [{"observation": "a line of the program that does the opposite", "record": "the program file"}],
        "distinguishing_observation": "the line of the program the condition is about",
        "what_was_checked": ["the artifact in the brief"], "what_was_observed": ["the lines named stand in the file"],
        "what_remains_open": ["how it behaves on the tape"], "objections": [objection],
        "saw_proposer_reasoning": False, "what_i_opened": ["the brief only"]}), encoding="utf-8")
    contra, claims = len(s.edges("CONTRADICTS", withdrawn=True)), len(s.nodes("Claim"))
    eid = defend.challenge(s, cid, f, REVIEWER, b)["evaluation"]
    s = fresh(w)
    assert s.node(eid)["attrs"]["objections"] == [objection]                      # kept, unresolved, on the challenge's record
    assert objection in defend.show(s, cid, REVIEWER)
    assert len(s.edges("CONTRADICTS", withdrawn=True)) == contra and len(s.nodes("Claim")) == claims


# ---- [14]: `defend withdraw-link`: a link is taken back, its reason and run kept, its earlier line stays --------------
def _seen_link(w):
    cid = reg(w)
    ready(w, cid)
    run_check(w, cid, _quoting(w, cid, "seen.json"))
    return cid, next(e for e in fresh(w).edges("CONTRADICTS") if e["dst"] == cid)


def _cli(w, *a):
    return defend.main([*a, "--data", str(w["root"]), "--graph-dir", str(w["graph"])])


def test_withdraw_link_takes_a_link_back_keeping_the_reason_the_run_and_the_earlier_line(w):
    cid, l = _seen_link(w)
    why = "the quoted line is the plan's own text about labels, not a line of the program"
    assert _cli(w, "withdraw-link", "--edge", l["id"], "--reason", why, "--run", REVIEWER2) == 0
    s = fresh(w)
    assert not [e for e in s.edges("CONTRADICTS") if e["id"] == l["id"]]                # no longer a live link
    h = s.history(l["id"])
    assert len(h) == 2 and "withdrawn" not in h[0]["attrs"]                             # the earlier line stands
    assert h[1]["attrs"]["withdrawn"] is True and h[1]["attrs"]["withdrawn_reason"] == why and h[1]["written_by"] == REVIEWER2
    assert h[1]["attrs"]["check"] == l["attrs"]["check"]
    assert s.node(l["src"]) is not None and s.node(cid) is not None                    # the counter Claim and the claim stay
    assert _cli(w, "withdraw-link", "--edge", l["id"], "--reason", "again", "--run", REVIEWER2) == 2     # already withdrawn


@pytest.mark.parametrize("args,why", [
    (("--reason", " "), "reason"),
    ((), "reason"),
])
def test_withdraw_link_refuses_without_a_reason_or_a_run_or_a_link_and_keeps_the_refusal(w, args, why, capsys):
    cid, l = _seen_link(w)
    n = len(kept(w, "withdraw-link"))
    assert _cli(w, "withdraw-link", "--edge", l["id"], *args, "--run", REVIEWER2) == 2
    assert why in capsys.readouterr().err and len(kept(w, "withdraw-link")) == n + 1
    assert _cli(w, "withdraw-link", "--edge", l["id"], "--reason", "x") == 2                # no run
    assert _cli(w, "withdraw-link", "--edge", "e:nothinglikeit", "--reason", "x", "--run", REVIEWER2) == 2
    assert [e for e in fresh(w).edges("CONTRADICTS") if e["id"] == l["id"]]                  # still live


# ---- [15]: OPEN CONFLICTS in the session text, `defend conflicts`; each registered claim's place in the process -----
from tools.kgraph import context as kcontext      # noqa: E402


def _section(text, title):
    """The lines of a block of the session text's head: they follow the title line, up to the next blank line. (The block
    does not begin with '## ': a '- ' line under a '## ' title is a claim line to the other checks of the session text.)"""
    lines = text.splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith(title))
    j = next((k for k in range(i + 1, len(lines)) if not lines[k].strip()), len(lines))
    return lines[i + 1:j]


def test_the_session_text_says_no_open_conflict_is_on_record_when_there_is_none(w):
    s = fresh(w)
    live = len(s.edges("CONTRADICTS"))
    sec = _section(kcontext.build(s, None, 20000)["text"], "OPEN CONFLICTS:")
    if live:
        pytest.skip(f"the graph at {COMMIT} already holds {live} live CONTRADICTS links")
    assert sec == ["- No open conflict is on record."]


def test_open_conflicts_show_each_live_link_and_each_model_assisted_observation_waiting(w):
    cid, l = _seen_link(w)
    ma = reg(w, "condition-2")
    ready(w, ma)
    run_check(w, ma, _quoting(w, ma, "ma2.json", lambda d: d["checks"][0].update(check_type="model-assisted")))
    s = fresh(w)
    sec = _section(kcontext.build(s, None, 20000)["text"], "OPEN CONFLICTS:")
    mine = [x for x in sec if l["id"] in x]
    assert len(mine) == 1 and l["src"] in mine[0] and cid in mine[0] and "revision 1" in mine[0] and l["attrs"]["check"] in mine[0]
    wait = [x for x in sec if x.startswith("- waiting for a human reading") and ma in x]
    assert len(wait) == 1 and "SUPPORTED_WITHIN_SCOPE" in wait[0]
    assert "No open conflict is on record" not in "\n".join(sec)
    assert _cli_out(w) == verify.conflicts_lines(s)                                  # `defend conflicts` lists them all
    assert _cli(w, "withdraw-link", "--edge", l["id"], "--reason", "a reading of the wrong file", "--run", REVIEWER2) == 0
    sec2 = _section(kcontext.build(fresh(w), None, 20000)["text"], "OPEN CONFLICTS:")
    assert not [x for x in sec2 if l["id"] in x]                                       # a withdrawn link is no longer an open conflict


def _cli_out(w):
    import io, contextlib
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        assert _cli(w, "conflicts") == 0
    return b.getvalue().splitlines()


def test_open_conflicts_are_all_given_at_any_budget(w):
    """(Was: held to eight per cent of the budget and says how many are not shown.) No budget cuts the open conflicts: every line at every budget."""
    cid, l = _seen_link(w)
    s = fresh(w)
    full = verify.conflicts_lines(s)
    assert len(full) >= 1
    for budget in (None, 0, 10, 100000):
        out = verify.open_conflicts_lines(s, budget)
        assert out == ["", "OPEN CONFLICTS:"] + full, budget
        assert not any("more not shown" in x for x in out)


def test_each_registered_claim_is_shown_with_its_place_in_the_process_in_plain_words(w):
    cid = reg(w)
    place = lambda: [x for x in _section(kcontext.build(fresh(w), None, 20000)["text"], "REGISTERED CLAIMS") if cid in x]
    assert len(place()) == 1 and "registered and not yet challenged" in place()[0]
    ready(w, cid)
    assert "challenged and not yet checked after a trial" in place()[0]
    run_check(w, cid, check_file(w, cid))
    assert "checked, with 2 checks on record" in place()[0]


# ---- [19] [20] [21]: `defend disposition`: a person's reading, quoted from a file in git; no agent states a confidence ----
PLAN06 = f"{PAPER}/tickets-44-20261124/PLAN_03b_04_05_06_v2.md"


def _words(w):
    """(source spec, commit) of a real file of markets-data at COMMIT whose line 107 holds the words 'highly confident'.
    # change: these words (Greg's on confidence in general, in the plan) stand in for his disposition ON ONE CLAIM, which the
    # record does not hold yet: the real file and the real lines, the claim they are recorded against is the changed thing."""
    return f"markets-data:{PLAN06}@{COMMIT}"


def _disp(w, cid, *extra, run=REVIEWER2, lines="107-107"):
    return _cli(w, "disposition", "--claim", cid, "--source", _words(w), "--lines", lines, "--run", run, *extra)


def _checked(w):
    cid = reg(w)
    ready(w, cid)
    run_check(w, cid, check_file(w, cid))
    return cid


def test_a_disposition_is_one_evaluation_quoting_the_file_naming_the_challenges_and_checks_and_writes_no_new_revision(w):
    cid = _checked(w)
    s0 = fresh(w)
    claim, revisions, withdrawn = s0.node(cid), len(s0.history(cid)), len(s0.edges(withdrawn=True)) - len(s0.edges())
    assert _disp(w, cid, "--confidence", "highly confident") == 0
    s = fresh(w)
    ds = [e for e in s.nodes("Evaluation") if str(e["attrs"].get("rubric", "")).startswith("human-reviewed disposition v1")
          and any(x["src"] == e["id"] and x["dst"] == cid for x in s.edges("EVALUATES"))]
    assert len(ds) == 1
    a = ds[0]["attrs"]
    raw = _git(w["root"], "show", f"{COMMIT}:{PLAN06}").stdout.decode().splitlines()
    assert a["quote"] == raw[106] and "highly confident" in a["quote"] and a["confidence"] == "highly confident"
    assert (a["line_start"], a["line_end"], a["repo"], a["path"]) == (107, 107, "markets-data", PLAN06)
    assert a["commit"] == _git(w["root"], "rev-parse", COMMIT).stdout.decode().strip() and len(a["sha256"]) == 64
    assert sorted(a["challenges"]) == sorted(e["id"] for e in defend.challenges_of(s, cid))
    assert sorted(a["checks"]) == sorted(e["id"] for e in verify.checks_of(s, cid)) and len(a["checks"]) == 2
    assert a["claim_revision"] == claim["rev"] and a["reviewer"] == REVIEWER2 and a["what_remains_open"]
    assert not {"verdict", "passed", "failed"} & set(a)
    assert s.node(cid) == claim and len(s.history(cid)) == revisions                       # no new revision of the claim
    assert len(s.edges(withdrawn=True)) - len(s.edges()) == withdrawn                      # nothing was withdrawn


def test_a_disposition_with_no_confidence_given_records_none_and_a_low_one_removes_nothing(w):
    cid = _checked(w)
    assert _disp(w, cid) == 0
    d = next(e for e in fresh(w).nodes("Evaluation") if str(e["attrs"].get("rubric", "")).startswith("human-reviewed"))
    assert d["attrs"]["confidence"] is None
    assert _disp(w, cid, "--confidence", "0 confidence") == 0                        # a claim at none stays with everything
    s = fresh(w)
    assert s.node(cid) and len(verify.checks_of(s, cid)) == 2 and len(defend.challenges_of(s, cid)) == 1


@pytest.mark.parametrize("stage", ["registered", "challenged", "one_falsifier"])
def test_a_disposition_is_refused_until_the_claim_is_contested_and_every_falsifier_has_a_check(w, stage, capsys):
    cid = reg(w)
    if stage != "registered":
        ready(w, cid)
    if stage == "one_falsifier":
        run_check(w, cid, check_file(w, cid, "one.json", lambda d: None))     # both entries written; then a revision with a third falsifier
        raw = json.loads(_git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-1.json").stdout)
        raw["falsifiers"].append({"observation": "a third falsifier written after the checks", "record": "the program file"})
        raw["outcome_visibility"] = {"outcome_seen": True, "what": "the released records were handed to a reviewer"}
        f = w["tmp"] / "rev2.json"
        f.write_text(json.dumps(raw))
        defend.register(fresh(w), f, PROPOSER)
        chal(w, cid, REVIEWER2)                                                  # contested at revision 2, but not checked
    n = len(kept(w, "disposition"))
    assert _disp(w, cid, "--confidence", "highly confident") == 2
    assert len(kept(w, "disposition")) == n + 1
    assert not [e for e in fresh(w).nodes("Evaluation") if str(e["attrs"].get("rubric", "")).startswith("human-reviewed")]
    assert "refused" in capsys.readouterr().err


def test_a_marked_claims_falsifier_words_are_in_no_refusal_of_a_disposition_or_of_a_check(w, monkeypatch, capsys):
    """change: the mark is answered for one registered claim; the same two calls with the claim unmarked give its words."""
    cid = reg(w)
    ready(w, cid)
    words = [f["observation"] for f in fresh(w).node(cid)["attrs"]["falsifiers"]]
    short = check_file(w, cid, "one.json", lambda d: d["checks"].pop())
    for marked in (False, True):
        monkeypatch.setattr(research_home, "kept", lambda s: {cid: {}} if marked else {})
        assert _disp(w, cid) == 2
        said = capsys.readouterr().err
        with pytest.raises(defend.schema.Refused) as e:
            verify.check(fresh(w), cid, short, REVIEWER)
        for text in (said, str(e.value)):
            assert cid in said and (research_home.KEPT_OUT in text) == marked and any(x in text for x in words) != marked


@pytest.mark.parametrize("extra,lines,why", [
    (("--confidence", "certain beyond doubt"), "107-107", "confidence"),          # his words only: the confidence must stand in the quoted lines
    ((), "107-9999", "lines"),
    ((), "0-3", "lines"),
    ((), "x", "lines"),
])
def test_a_disposition_quotes_real_lines_and_a_confidence_that_is_in_them(w, extra, lines, why, capsys):
    cid = _checked(w)
    assert _disp(w, cid, *extra, lines=lines) == 2 and why in capsys.readouterr().err
    assert not [e for e in fresh(w).nodes("Evaluation") if str(e["attrs"].get("rubric", "")).startswith("human-reviewed")]


def test_no_agent_states_a_confidence_in_a_claim_a_challenge_or_a_check_and_nothing_of_the_kind_is_in_the_brief(w):
    raw = json.loads(_git(w["root"], "show", f"{COMMIT}:{CLAIMS}/condition-1.json").stdout)
    raw["confidence"] = "high"
    f = w["tmp"] / "conf.json"
    f.write_text(json.dumps(raw))
    with pytest.raises(defend.schema.Refused, match="unknown key confidence"):
        defend.register(fresh(w), f, PROPOSER)
    cid = reg(w)
    assert "confidence" not in defend.brief(fresh(w), cid).lower()
    s = fresh(w)
    w["n"] += 1
    b, c = w["tmp"] / f"b{w['n']}.md", w["tmp"] / f"c{w['n']}.json"
    b.write_text(defend.brief(s, cid), encoding="utf-8")
    c.write_text(json.dumps({"alternatives": ["a"], "falsifiers": [{"observation": "o", "record": "r"}], "distinguishing_observation": "d",
                             "what_was_checked": ["x"], "what_was_observed": ["y"], "what_remains_open": ["z"], "objections": [],
                             "saw_proposer_reasoning": False, "what_i_opened": [], "confidence": "high"}))
    with pytest.raises(defend.schema.Refused, match="unknown key confidence"):
        defend.challenge(s, cid, c, REVIEWER, b)
    ready(w, cid)
    with pytest.raises(defend.schema.Refused, match="unknown key confidence"):
        run_check(w, cid, check_file(w, cid, "k.json", lambda d: d.update(confidence="high")))


def test_the_session_text_shows_the_newest_disposition_beside_the_claims_place_in_the_process(w):
    cid = _checked(w)
    assert _disp(w, cid, "--confidence", "highly confident") == 0
    line = [x for x in _section(kcontext.build(fresh(w), None, 20000)["text"], "REGISTERED CLAIMS") if cid in x]
    assert len(line) == 1 and "checked, with 2 checks on record" in line[0]
    assert "newest disposition" in line[0] and "highly confident" in line[0] and PLAN06.rsplit("/", 1)[1] in line[0]
    assert _disp(w, cid) == 0                                                          # a later one with no confidence given
    line = [x for x in _section(kcontext.build(fresh(w), None, 20000)["text"], "REGISTERED CLAIMS") if cid in x][0]
    assert "no confidence given" in line
