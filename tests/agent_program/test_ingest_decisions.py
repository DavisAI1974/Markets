"""Ticket 09: a decider's decisions and their after-the-fact records as nodes of the graph (`ingest_decisions`).

No engine, no tape, no model, no paper run. The decisions are REAL: `tools.decider.replay_questions` puts the real opening
signals of the finished run 0f33fec4... through the door with the real program decider_v1.py and writes a real
`decisions.jsonl` (NOT A TRIAL); `tools.decider.afterwards` makes the after-the-fact lines from the same journal, as
test_decider_afterwards.py does. The graph is a scratch copy of the real graph READ FROM GIT at a NAMED markets-data commit
(GRAPH_COMMIT): 5cf761e2 is the commit that holds the ten registered claims of decider_v1 and their challenges, and a commit
that is named does not move as the record is added to. Writes go to the scratch folder only.
A case the real record does not hold is in the one separated section at the end, each with a `# change:` comment.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from tools.kgraph import schema

from .realrecords import data_root, graph_at_commit

GRAPH_COMMIT = "5cf761e2"          # markets-data: the ten claims of decider_v1 (registered cc4c9a36) and their challenges are on it
R0 = "0f33fec49f8c4905b6c212912077d439"


def test_decision_and_afterwards_are_node_types_with_the_required_attrs_and_nothing_was_removed():
    assert schema.NODE_TYPES["Decision"][0] == ("run", "sequence", "action")
    assert schema.NODE_TYPES["Afterwards"][0] == ("run", "sequence", "known_only_afterwards")
    assert {"Order", "Fill", "Claim", "Task", "Source"} <= set(schema.NODE_TYPES)
    ok = {"run": R0, "sequence": 1, "action": "take"}
    schema.check_node({"id": "decision:x", "type": "Decision", "attrs": ok})
    for k in ok:
        with pytest.raises(schema.Refused):
            schema.check_node({"id": "decision:x", "type": "Decision", "attrs": {a: v for a, v in ok.items() if a != k}})
    aok = {"run": R0, "sequence": 1, "known_only_afterwards": True}
    schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": aok})
    with pytest.raises(schema.Refused):
        schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": {**aok, "known_only_afterwards": False}})
    with pytest.raises(schema.Refused):
        schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": {"run": R0, "sequence": 1}})


# ---- the real records: a real decisions.jsonl and the real after-the-fact lines of the same run ------------------------
@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from tools.decider import afterwards as aw
    from tools.decider import replay_questions as rq
    from tools.kgraph.extract import repo_dirs
    root = data_root()
    r = subprocess.run(["git", "-C", str(root), "show", f"origin/paper-runs/{R0}:paper-trading/{R0}/events.jsonl"], capture_output=True)
    if r.returncode:
        pytest.skip(f"no record branch for {R0} in {root}")
    platform = repo_dirs(root, None, None).get("paper-trading-platform")
    if platform is None:
        pytest.skip("no paper-trading-platform checkout")
    d = tmp_path_factory.mktemp("ingdec")
    graph0 = graph_at_commit(root, d, GRAPH_COMMIT)
    journal = d / "events.jsonl"
    journal.write_bytes(r.stdout)
    program = "tools/decider/programs/decider_v1.py"
    outs = []
    for name, extra in (("first", ["--limit", "12"]), ("same-run", ["--from-sequence", "1671", "--limit", "1"])):
        g = d / f"graph-{name}"
        shutil.copytree(graph0, g)
        out = d / name
        rq.main(["--data", str(root), "--journal", str(journal), "--platform", str(platform), "--budget", "20000",
                 "--program", program, "--out", str(out), "--graph-dir", str(g), *extra])
        outs.append(out / "decisions.jsonl")
    decisions = d / "decisions.jsonl"
    decisions.write_text("".join(p.read_text(encoding="utf8") for p in outs), encoding="utf8")
    after = d / "afterwards.jsonl"
    aw.main(["--journal", str(journal), "--out", str(after)])
    rows = [json.loads(t) for t in decisions.read_text(encoding="utf8").splitlines()]
    return dict(root=root, d=d, graph0=graph0, journal=journal, decisions=decisions, after=after, rows=rows)


@pytest.fixture()
def store(world, tmp_path):
    from tools.kgraph.store import GraphStore
    g = tmp_path / "graph"
    shutil.copytree(world["graph0"], g)
    return GraphStore(world["root"], graph_dir=g)


def test_the_real_decisions_hold_takes_and_a_skip_with_its_tag(world):
    acts = [(r["sequence"], r["action"]) for r in world["rows"]]
    assert len(acts) == 13 and acts[-1] == (1671, "skip") and {a for _, a in acts[:-1]} == {"take"}
    assert world["rows"][-1]["why"].startswith("[same-run]")


# ---- [2]: the loader: one Decision node for each line, the line whole -------------------------------------------------
def test_each_line_of_decisions_jsonl_is_one_decision_node_holding_the_line_whole(world, store):
    import hashlib
    from tools.kgraph import ingest_decisions as ing
    res = ing.load(store, R0, world["decisions"])
    nodes = [n for n in store.nodes("Decision") if n["attrs"]["run"] == R0]
    assert len(nodes) == len(world["rows"]) == res["decisions"]
    sha = hashlib.sha256(world["decisions"].read_bytes()).hexdigest()
    for n, (i, row) in zip(sorted(nodes, key=lambda x: x["attrs"]["line_number"]), enumerate(world["rows"], 1)):
        a = n["attrs"]
        assert a["line"] == row and a["sequence"] == row["sequence"] and a["action"] == row["action"]
        assert a["line_number"] == i and a["file_sha256"] == sha
        assert n["id"] == f"decision:{R0}:{row['sequence']}"
    again = ing.load(store, R0, world["decisions"])
    assert again["decisions"] == res["decisions"] and again["written"]["new"] == again["written"]["revised"] == 0     # adds nothing


def test_every_line_is_loaded_a_refused_or_an_unreadable_one_too_with_its_reason(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    refused = [r for r in world["rows"] if r["action"] == "skip"][-1]
    # change: the real skip line of sequence 1671 gets `skip_reason` set to a refusal's words ("the packet failed its own leak
    # check"), `answered_by` set to "this code" (as `Server.refuse` writes them) and `sequence` set to 5001; a second real line
    # (the first) is cut to its first 60 characters so that it is not JSON; a third real line (the second) has `action` taken
    # out and keeps its own sequence. Nothing else of any line is changed.
    r2 = {**refused, "sequence": 5001, "skip_reason": "the packet failed its own leak check: x", "answered_by": "this code"}
    cut = json.dumps(world["rows"][0], sort_keys=True)[:60]
    r3 = {k: v for k, v in world["rows"][1].items() if k != "action"}
    f = tmp_path / "decisions.jsonl"
    f.write_text("".join(t + "\n" for t in (json.dumps(r2), cut, json.dumps(r3))), encoding="utf8")
    res = ing.load(store, R0, f)
    by = {n["id"]: n["attrs"] for n in store.nodes("Decision")}
    assert len(by) == 3 and res["decisions"] == 3 and res["invalid"] == 2
    assert by[f"decision:{R0}:5001"]["line"] == r2 and by[f"decision:{R0}:5001"]["line"]["skip_reason"].startswith("the packet failed")
    bad = by[f"decision:{R0}:line-2"]
    assert bad["action"] == "invalid" and "not JSON" in bad["invalid_reason"] and bad["raw"] == cut
    bad3 = by[f"decision:{R0}:{r3['sequence']}"]
    assert bad3["action"] == "invalid" and "action" in bad3["invalid_reason"] and bad3["line"] == r3


def test_an_invalid_line_says_bears_on_none_registered_and_that_nothing_could_be_looked_for_and_why(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    # change: the first real line of decisions.jsonl is cut to its first 60 characters so that it is not JSON; the second real
    # line has `action` taken out (it keeps its own sequence). Nothing else of either line is changed.
    cut = json.dumps(world["rows"][0], sort_keys=True)[:60]
    r3 = {k: v for k, v in world["rows"][1].items() if k != "action"}
    f = tmp_path / "decisions.jsonl"
    f.write_text("".join(t + "\n" for t in (cut, json.dumps(r3))), encoding="utf8")
    assert ing.load(store, R0, f)["invalid"] == 2
    for nid in (f"decision:{R0}:line-1", f"decision:{R0}:{r3['sequence']}"):
        a = store.node(nid)["attrs"]
        assert a["action"] == "invalid" and a["bears_on"] == "none registered"
        assert a["looked_for"] == {"nothing_could_be_looked_for": a["invalid_reason"]}
        assert not [e for e in store.edges("DERIVED_FROM") if e["src"] == nid]


# ---- the one separated section: cases the real record does not hold ---------------------------------------------------
def test_a_second_line_for_the_same_sequence_is_its_own_revision_and_the_first_is_kept(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    first = world["rows"][0]
    # change: the real line of sequence 1 is written a second time with `why` changed to another sentence and `action`
    # changed to "skip"; nothing else of the line is changed.
    second = {**first, "action": "skip", "why": "[same-run] a later line for the same sequence"}
    f = tmp_path / "decisions.jsonl"
    f.write_text(json.dumps(first, sort_keys=True) + "\n" + json.dumps(second, sort_keys=True) + "\n", encoding="utf8")
    res = ing.load(store, R0, f)
    nid = f"decision:{R0}:{first['sequence']}"
    hist = store.history(nid)
    assert [h["attrs"]["line"] for h in hist] == [first, second] and [h["attrs"]["line_number"] for h in hist] == [1, 2]
    assert store.node(nid)["rev"] == 2 and res["decisions"] == 2


# ---- [3]: the tie to the claim: the program that answered and the reason tag, and nothing else -----------------------
PROGRAM = "tools/decider/programs/decider_v1.py"


def _registered_on_program(store):
    from tools.kgraph import defend
    return [c for c in store.nodes("Claim") if c["attrs"].get("registration") == defend.REGISTRATION
            and c["attrs"].get("artifact_path") == PROGRAM]


def test_a_decision_is_tied_to_each_registered_claim_of_its_program_whose_text_names_its_reason_tag(world, store):
    from tools.kgraph import ingest_decisions as ing
    claims = _registered_on_program(store)
    assert len(claims) == 10                                              # the ten claims of decider_v1 at GRAPH_COMMIT
    ing.load(store, R0, world["decisions"])
    skip = store.node(f"decision:{R0}:1671")
    want = sorted(c["id"] for c in claims if "[same-run]" in c["attrs"]["text"])
    assert len(want) >= 2                                                 # the real claim of the tag and the real inference naming it
    ties = sorted(e["dst"] for e in store.edges("DERIVED_FROM") if e["src"] == skip["id"])
    assert ties == want and skip["attrs"]["bears_on"] == want
    assert skip["attrs"]["looked_for"] == {"program": "decider_v1.py", "tag": "[same-run]"}
    e = [e for e in store.edges("DERIVED_FROM") if e["src"] == skip["id"]][0]
    assert e["attrs"]["tag"] == "[same-run]" and e["attrs"]["program"] == "decider_v1.py"


def test_a_decision_that_matches_no_registered_claim_is_loaded_and_says_so_with_what_was_looked_for(world, store):
    from tools.kgraph import ingest_decisions as ing
    ing.load(store, R0, world["decisions"])
    take = store.node(f"decision:{R0}:{world['rows'][0]['sequence']}")
    assert take["attrs"]["bears_on"] == "none registered"
    assert take["attrs"]["looked_for"] == {"program": "decider_v1.py", "tag": "no ground in the packet to skip"}
    assert not [e for e in store.edges("DERIVED_FROM") if e["src"] == take["id"]]
    assert len(store.nodes("Decision")) == len(world["rows"])              # not one dropped


def test_no_tie_is_guessed_a_line_of_another_program_or_with_no_tag_bears_on_none(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    skip = world["rows"][-1]
    # change: the real skip line of sequence 1671 is written twice more, each with `sequence` changed (7001, 7002): the first
    # with `by` naming another program ("program:decider_v9.py@", the real commit kept), the second with `why` replaced by the
    # same sentence stripped of its tag; nothing else of either line is changed.
    other = {**skip, "sequence": 7001, "by": "program:decider_v9.py@" + skip["by"].split("@")[1]}
    bare = {**skip, "sequence": 7002, "why": "same-run: this rule already opened a trade on this run"}
    f = tmp_path / "decisions.jsonl"
    f.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in (other, bare)), encoding="utf8")
    ing.load(store, R0, f)
    for seq in (7001, 7002):
        n = store.node(f"decision:{R0}:{seq}")
        assert n["attrs"]["bears_on"] == "none registered" and not [e for e in store.edges("DERIVED_FROM") if e["src"] == n["id"]]
    assert store.node(f"decision:{R0}:7001")["attrs"]["looked_for"]["program"] == "decider_v9.py"


def test_a_claim_registered_on_another_folders_file_of_the_same_name_is_not_tied(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    from tools.kgraph.sources import link
    real = [c for c in _registered_on_program(store) if "[same-run]" in c["attrs"]["text"]][0]
    # change: the real claim node of the [same-run] condition is written again under a new id with `artifact_path` changed to
    # "other/decider_v1.py" (the file name is the same, the folder is not); nothing else of the claim is changed.
    other = "claim:reg-other-folder-case"
    store.write([{"id": other, "type": "Claim", "attrs": {**real["attrs"], "artifact_path": "other/decider_v1.py"}}],
                [link("SUPPORTS", real["attrs"]["source"], other)], written_by="run:0307")
    ing.load(store, R0, world["decisions"])
    skip = store.node(f"decision:{R0}:1671")
    want = sorted(c["id"] for c in _registered_on_program(store) if "[same-run]" in c["attrs"]["text"])
    assert other not in skip["attrs"]["bears_on"] and skip["attrs"]["bears_on"] == want
    assert other not in [e["dst"] for e in store.edges("DERIVED_FROM") if e["src"] == skip["id"]]


def test_the_tie_carries_the_commit_of_the_program_that_answered_and_a_later_commit_of_the_same_file_still_ties(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    skip = world["rows"][-1]
    commit = skip["by"].split("@")[1]
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ing.REPO).stdout.strip()
    assert len(head) == 40
    # change: the real skip line of sequence 1671 is written once more with `sequence` changed to 7003 and the commit of `by`
    # changed to the commit this working copy stands on (a real commit whose tree holds the same bytes of the file, so its
    # `program_sha256` is kept); nothing else of the line is changed.
    later = {**skip, "sequence": 7003, "by": skip["by"].split("@")[0] + "@" + head}
    f = tmp_path / "decisions.jsonl"
    f.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in (skip, later)), encoding="utf8")
    ing.load(store, R0, f)
    want = sorted(c["id"] for c in _registered_on_program(store) if "[same-run]" in c["attrs"]["text"])
    for seq, c in ((1671, commit), (7003, head)):
        n = store.node(f"decision:{R0}:{seq}")
        assert n["attrs"]["bears_on"] == want and n["attrs"]["program_path"] == PROGRAM and n["attrs"]["program_commit"] == c
        es = [e for e in store.edges("DERIVED_FROM") if e["src"] == n["id"]]
        assert sorted(e["dst"] for e in es) == want and {e["attrs"]["program_commit"] for e in es} == {c}
        assert {e["attrs"]["program_path"] for e in es} == {PROGRAM}


def test_a_line_with_no_commit_of_the_program_is_tied_to_nothing_and_says_why(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    skip = world["rows"][-1]
    # change: the real skip line of sequence 1671 is written with `sequence` changed to 7004 and `by` changed to
    # "program:decider_v1.py@uncommitted" (as `serve.program_identity` writes it for a file not committed); nothing else changed.
    f = tmp_path / "decisions.jsonl"
    f.write_text(json.dumps({**skip, "sequence": 7004, "by": "program:decider_v1.py@uncommitted"}, sort_keys=True) + "\n", encoding="utf8")
    ing.load(store, R0, f)
    a = store.node(f"decision:{R0}:7004")["attrs"]
    assert a["bears_on"] == "none registered" and a["program_path"] is None and "no commit" in a["program_path_not_found"]


def test_a_take_bears_on_the_programs_no_ground_claim_when_one_is_registered(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    real = [c for c in _registered_on_program(store) if "[same-run]" in c["attrs"]["text"]][0]
    # change: the real claim node of the [same-run] condition is written again under a new id with its `text` replaced by
    # a sentence that holds the program's own no-ground words ("no ground in the packet to skip"); nothing else is changed.
    # The ten real claims hold no claim about the no-ground take.
    attrs = {**real["attrs"], "text": "decider_v1 takes, with no ground in the packet to skip, every opening signal no condition skips."}
    from tools.kgraph.sources import link
    store.write([{"id": "claim:reg-noground-case", "type": "Claim", "attrs": attrs}],
                [link("SUPPORTS", real["attrs"]["source"], "claim:reg-noground-case")], written_by="run:0307")
    ing.load(store, R0, world["decisions"])
    take = store.node(f"decision:{R0}:{world['rows'][0]['sequence']}")
    assert take["attrs"]["bears_on"] == ["claim:reg-noground-case"]
    assert [e["dst"] for e in store.edges("DERIVED_FROM") if e["src"] == take["id"]] == ["claim:reg-noground-case"]


# ---- [4]: an Afterwards node goes through the one rule: only for a decision whose claims have a release on record --------
REVIEWER = "run:0307"          # the real reviewer run that made the ten real challenges of decider_v1 (on the graph at GRAPH_COMMIT)


def _release(world, store, tmp_path, claim, spec=None, name="out"):
    from tools.kgraph import outcome
    spec = spec or f"markets-data:paper-trading/{R0}/events.jsonl@origin/paper-runs/{R0}"
    return outcome.release(store, claim, REVIEWER, [spec], tmp_path / name)


def _afterwards(store):
    return {n["attrs"]["sequence"]: n for n in store.nodes("Afterwards")}


def test_with_no_release_on_record_the_decisions_are_loaded_and_every_afterwards_line_is_held_and_named(world, store):
    from tools.kgraph import ingest_decisions as ing
    res = ing.load(store, R0, world["decisions"], world["after"])
    assert len(store.nodes("Decision")) == len(world["rows"]) and not store.nodes("Afterwards")
    after = [json.loads(t) for t in world["after"].read_text(encoding="utf8").splitlines()][1:]
    held = {h["sequence"]: h["reason"] for h in res["afterwards_held"]}
    assert sorted(held) == sorted(l["sequence"] for l in after)            # every line is accounted for, none dropped
    assert "outcome release" in held[1671] and "6d8dc1215509" in held[1671]
    assert "bears on no registered claim" in held[world["rows"][0]["sequence"]]
    assert "no decision" in held[after[-1]["sequence"]]                    # a line of a sequence that has no decision loaded
    assert res["afterwards_loaded"] == 0


def test_afterwards_is_loaded_when_every_claim_the_decision_bears_on_has_a_release_naming_the_run_and_added_by_a_later_load(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    first = ing.load(store, R0, world["decisions"], world["after"])
    ties = sorted(store.node(f"decision:{R0}:1671")["attrs"]["bears_on"])
    _release(world, store, tmp_path, ties[0])
    mid = ing.load(store, R0, world["decisions"], world["after"])
    why = [h for h in mid["afterwards_held"] if h["sequence"] == 1671][0]["reason"]
    assert mid["afterwards_loaded"] == 0 and ties[1] in why and ties[0] not in why
    assert not store.nodes("Afterwards")                                   # one of the two claims is released: still held
    _release(world, store, tmp_path, ties[1], name="out2")
    before = {n["id"]: n["rev"] for n in store.nodes("Decision")}
    last = ing.load(store, R0, world["decisions"], world["after"])
    nodes = _afterwards(store)
    assert list(nodes) == [1671] and last["afterwards_loaded"] == 1
    n = nodes[1671]
    after = {l["sequence"]: l for l in (json.loads(t) for t in world["after"].read_text(encoding="utf8").splitlines()[1:])}
    assert n["id"] == f"afterwards:{R0}:1671" and n["attrs"]["line"] == after[1671] and n["attrs"]["known_only_afterwards"] is True
    assert [(e["src"], e["dst"]) for e in store.edges("DERIVED_FROM") if e["src"] == n["id"]] == [(n["id"], f"decision:{R0}:1671")]
    assert {n["id"]: n["rev"] for n in store.nodes("Decision")} == before   # the decisions were not rewritten
    assert last["written"]["new"] >= 2 and first["afterwards_loaded"] == 0


def test_a_release_of_other_records_or_of_another_revision_does_not_release_the_afterwards(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    import subprocess as sp
    ing.load(store, R0, world["decisions"])
    ties = store.node(f"decision:{R0}:1671")["attrs"]["bears_on"]
    from .realrecords import PAPER
    c = sp.run(["git", "-C", str(world["root"]), "log", "-1", "--format=%H", "--", f"{PAPER}/agent-runs.jsonl"], capture_output=True, text=True).stdout.strip()
    for i, t in enumerate(ties):                       # each claim is handed a record that is not of this run
        _release(world, store, tmp_path, t, f"markets-data:{PAPER}/agent-runs.jsonl@{c}", f"o{i}")
    res = ing.load(store, R0, world["decisions"], world["after"])
    assert not store.nodes("Afterwards") and res["afterwards_loaded"] == 0
    assert all("names no record of the run" in h["reason"] for h in res["afterwards_held"] if h["sequence"] == 1671)


def test_an_afterwards_line_that_is_json_but_not_an_object_is_held_with_its_line_number_and_its_reason_and_printed(world, store, tmp_path, capsys):
    from tools.kgraph import ingest_decisions as ing
    lines = world["after"].read_text(encoding="utf8").splitlines()
    # change: the real after-the-fact file of R0 has its last line replaced by `[1]` (valid JSON, not an object); nothing
    # else of the file is changed.
    lines[-1] = "[1]"
    f = tmp_path / "afterwards.jsonl"
    f.write_text("".join(t + "\n" for t in lines), encoding="utf8")
    g = tmp_path / "graph2"
    shutil.copytree(world["graph0"], g)
    ing.load(store, R0, world["decisions"])
    res = ing.load(store, R0, world["decisions"], f)
    mine = [h for h in res["afterwards_held"] if h["line_number"] == len(lines)]
    assert len(mine) == 1 and "not an object" in mine[0]["reason"] and mine[0]["sequence"] is None
    assert len(res["afterwards_held"]) == len(lines) - 1                       # the header line (line 1) is no decision's; every other line is held with its reason
    ing.main(["--data", str(world["root"]), "--run", R0, "--decisions", str(world["decisions"]), "--afterwards", str(f), "--graph-dir", str(g)])
    assert f"HELD afterwards line {len(lines)} (sequence None): the line is not an object" in capsys.readouterr().out


# ---- [5]: nothing a decider is handed reads either type ----------------------------------------------------------------
def _with_both_types(world, store, tmp_path):
    """The store with every Decision of the real decisions and the Afterwards of the skip loaded (its two claims are released)."""
    from tools.kgraph import ingest_decisions as ing
    ing.load(store, R0, world["decisions"], world["after"])
    for i, c in enumerate(store.node(f"decision:{R0}:1671")["attrs"]["bears_on"]):
        _release(world, store, tmp_path, c, name=f"o{i}")
    res = ing.load(store, R0, world["decisions"], world["after"])
    assert res["afterwards_loaded"] == 1 and store.nodes("Afterwards") and store.nodes("Decision")


def _bytes(x):
    return json.dumps(x, sort_keys=True, default=str).encode("utf8")


def test_the_packets_a_decider_is_handed_are_the_same_bytes_with_the_new_node_types_in_the_graph(world, store, tmp_path):
    import shutil as sh
    from tools.kgraph import packet, signal_packet as sp
    from tools.kgraph.extract import repo_dirs
    from tools.kgraph.store import GraphStore
    plat = repo_dirs(world["root"], None, None)["paper-trading-platform"]
    plain = GraphStore(world["root"], graph_dir=_copy(world, tmp_path, "plain"))
    _with_both_types(world, store, tmp_path)
    assert not plain.nodes("Decision") and not plain.nodes("Afterwards")
    rows = sp.journal_from_file(world["journal"])
    for seq in (world["rows"][0]["sequence"], 1671):
        a = sp.build(rows, seq, 20000, store=plain, platform_dir=plat)
        b = sp.build(rows, seq, 20000, store=store, platform_dir=plat)
        assert _bytes(a) == _bytes(b) and a["sha256"] == b["sha256"]
        assert "afterwards:" not in json.dumps(b) and '"Afterwards"' not in json.dumps(b)
    ev = sorted(n["id"] for n in plain.nodes("DipoleEvent"))
    assert ev, "the graph at GRAPH_COMMIT holds dipole events"
    for e in (ev[0], ev[len(ev) // 2]):
        assert _bytes(packet.build_packet(plain, e, 6000)) == _bytes(packet.build_packet(store, e, 6000))


def _copy(world, tmp_path, name):
    g = tmp_path / name
    shutil.copytree(world["graph0"], g)
    return g


def _without_the_claims_own_words(text, claims, included):
    """`text` with the quoted words taken out of each claim's own line: a claim the graph held BEFORE the two loads, written
    in the text with its own words and its own id. Every claim of `included` has that line, exactly once. Only the words
    go: the line's marks, id, file, speaker and date stay, so they are searched too."""
    for cid in included:
        own = re.compile(r"^(- (?:\([^\n]*\) )*)" + re.escape(claims[cid]["attrs"]["text"])
                         + r"( \[c:" + re.escape(cid.split(":", 1)[1]) + r" \| [^\n]*\])$", re.M)
        text, n = own.subn(r"\1\2", text)
        assert n == 1, (cid, n)
    return text


def test_the_session_text_names_no_afterwards_node(world, store, tmp_path):
    from tools.kgraph import context
    claims = {c["id"]: c for c in store.nodes("Claim")}          # read before the loads: a claim a load added is not taken out
    _with_both_types(world, store, tmp_path)
    ties = store.node(f"decision:{R0}:1671")["attrs"]["bears_on"]
    for task in (None, "decider_v1 same-run skip " + ties[0]):
        r = context.build(store, task, 20000)
        t = r["text"]
        assert "afterwards:" not in t and "Afterwards" not in t
        # the run's id stands in the words of claims read out of documents; it is required in nothing else of the text
        assert R0 not in _without_the_claims_own_words(t, claims, r["included"])


OTHER_RUN = "036ed57524584afdaeb0bc60be6aaa71"    # a real run of the graph at GRAPH_COMMIT: it holds 579 orders and 574 fills on the trade day of R0


def _with_nodes_of_another_run(world, store):
    """Every real decision line and every real after-the-fact line of R0, written as Decision and Afterwards nodes whose `run`
    is OTHER_RUN, straight into the scratch graph (no release is asked: the nodes are there, which is the case to look at)."""
    from tools.kgraph import ingest_decisions as ing
    from tools.kgraph.sources import link
    nodes, edges = [], []
    for n, text in enumerate(world["decisions"].read_text(encoding="utf8").splitlines(), 1):
        nodes.append(ing._decision(OTHER_RUN, n, text, "0" * 64, "decisions.jsonl"))
    for n, text in enumerate(world["after"].read_text(encoding="utf8").splitlines(), 1):
        line = json.loads(text)
        if not line.get("header"):
            a = ing._afterwards_node(OTHER_RUN, line, n, "0" * 64, "afterwards.jsonl")
            nodes.append(a)
    have = {n["id"] for n in nodes}
    edges = [link("DERIVED_FROM", n["id"], f"decision:{OTHER_RUN}:{n['attrs']['sequence']}") for n in nodes
             if n["type"] == "Afterwards" and f"decision:{OTHER_RUN}:{n['attrs']['sequence']}" in have]
    store.write(nodes, edges, written_by="run:0307")
    assert store.nodes("Afterwards") and all(n["attrs"]["run"] == OTHER_RUN for n in store.nodes("Afterwards"))


def test_nodes_of_either_type_of_ANOTHER_run_change_no_byte_of_the_packets_or_the_session_text_either(world, store, tmp_path, monkeypatch):
    """The same-run test above cannot trip on a count of Afterwards nodes with the fills: the packet counts, as `others`, only
    the runs that are NOT its own (signal_packet.py `others`), so nodes of its own run are never in that line. A leak through
    the per-run counts reaches the packet only for the nodes of another run."""
    from tools.kgraph import context, packet, signal_packet as sp
    from tools.kgraph.extract import repo_dirs
    from tools.kgraph.store import GraphStore
    plat = repo_dirs(world["root"], None, None)["paper-trading-platform"]
    plain = GraphStore(world["root"], graph_dir=_copy(world, tmp_path, "plain"))
    monkeypatch.setattr(context, "code_stamp", lambda module: f"code:{module}@fixed")     # the text says which code built it (it said when, before d4a0724); that alone could differ between two builds
    _with_nodes_of_another_run(world, store)
    assert not plain.nodes("Decision") and not plain.nodes("Afterwards") and store.nodes("Decision")
    rows = sp.journal_from_file(world["journal"])
    for seq in (world["rows"][0]["sequence"], 1671):
        a = sp.build(rows, seq, 20000, store=plain, platform_dir=plat)
        b = sp.build(rows, seq, 20000, store=store, platform_dir=plat)
        assert "every other run of the same tape: their orders and fills" in json.dumps(a) and "5 runs hold" not in json.dumps(a)
        assert _bytes(a) == _bytes(b) and a["sha256"] == b["sha256"]
    ev = sorted(n["id"] for n in plain.nodes("DipoleEvent"))
    for e in (ev[0], ev[len(ev) // 2]):
        assert _bytes(packet.build_packet(plain, e, 6000)) == _bytes(packet.build_packet(store, e, 6000))
    ties = _registered_on_program(plain)[0]["id"]
    for task in (None, "decider_v1 same-run skip " + ties):
        assert _bytes(context.build(plain, task, 20000)) == _bytes(context.build(store, task, 20000))


# ---- [6]: the check after a trial names the Decision node of an event that is a decision ---------------------------------
def _observed(world, store, tmp_path, events):
    """The real claim of the [same-run] condition is released the real records of R0 and checked on a real check file whose every
    falsifier is observed on `events` (not seen); returns {event: the observation as the check wrote it} of one evaluation."""
    from tools.kgraph import verify
    cid = [c for c in _registered_on_program(store) if "[same-run]" in c["attrs"]["text"]][0]["id"]
    _release(world, store, tmp_path, cid)
    c = store.node(cid)["attrs"]
    journal = {"what": "the journal of the run", "repo": "markets-data", "path": f"paper-trading/{R0}/events.jsonl",
               "commit": f"origin/paper-runs/{R0}", "outcome_record": True}
    program = {"what": "the decider program", "repo": c["artifact_repo"], "path": c["artifact_path"], "commit": c["code_commit"]}
    entries = [{"falsifier": f["observation"], "check_type": "deterministic", "method": "read of the program text",
                "method_version": "reviewer reading, 1", "location": c["artifact_path"], "scope": "the program file at the claim's commit",
                "what_was_checked": ["the program"], "what_was_observed": ["no line read holds such a skip"],
                "what_remains_open": ["how it behaves on the tape"], "reproducibility": "open the file at the commit and read",
                "exceptions": [], "observations": [{"event": e, "seen": False} for e in events]}
               for f in store.node(cid)["attrs"]["falsifiers"]]
    f = tmp_path / "check.json"
    f.write_text(json.dumps({"inputs": [program, journal], "checks": entries}), encoding="utf8")
    verify.check(store, cid, f, REVIEWER)
    evs = verify.checks_of(store, cid)
    assert len(evs) == len(entries)
    return cid, [{o["event"]: o for o in ev["attrs"]["observations"]} for ev in evs]


def test_an_observation_of_an_event_that_is_a_decision_carries_the_decision_node_id_when_the_node_exists(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    ing.load(store, R0, world["decisions"])
    events = [f"decision:{R0}:1671", f"decision:{R0}:{world['rows'][0]['sequence']}", f"decision:{R0}:99999", "journal line 3"]
    _, evs = _observed(world, store, tmp_path, events)
    for obs in evs:
        assert {e: o.get("decision") for e, o in obs.items()} == {events[0]: events[0], events[1]: events[1], events[2]: None, events[3]: None}
        assert set(obs[events[2]]) == {"event", "seen"}      # the line is as it was: one field is added, only where the node exists


def test_an_event_that_names_a_node_of_another_type_gets_no_decision_field(world, store, tmp_path):
    _with_both_types(world, store, tmp_path)
    claim = _registered_on_program(store)[0]["id"]                          # a real Claim node of the graph
    event = sorted(n["id"] for n in store.nodes("DipoleEvent"))[0]          # a real DipoleEvent node of the graph
    after = f"afterwards:{R0}:1671"                                         # a real Afterwards node of R0 (it holds run = R0 too)
    assert [store.node(x)["type"] for x in (claim, event, after)] == ["Claim", "DipoleEvent", "Afterwards"]
    assert store.node(after)["attrs"]["run"] == R0
    _, evs = _observed(world, store, tmp_path, [claim, event, after])
    for obs in evs:
        assert all(set(obs[x]) == {"event", "seen"} for x in (claim, event, after))


def test_an_event_that_names_a_decision_of_another_run_gets_no_decision_field(world, store, tmp_path):
    from tools.kgraph import ingest_decisions as ing
    other = "00000000000000000000000000000000"
    ing.load(store, R0, world["decisions"])
    # change: the real decisions.jsonl is loaded a second time under the run id `00000000000000000000000000000000` instead of
    # R0 (the `run` of the loader's argument); no line of the file is changed. The records released to the checker are the
    # real records of R0 only.
    ing.load(store, other, world["decisions"])
    assert store.node(f"decision:{other}:1671")["type"] == "Decision" and store.node(f"decision:{other}:1671")["attrs"]["run"] == other
    events = [f"decision:{R0}:1671", f"decision:{other}:1671"]
    _, evs = _observed(world, store, tmp_path, events)
    for obs in evs:
        assert obs[events[0]]["decision"] == events[0]
        assert set(obs[events[1]]) == {"event", "seen"}


# ---- [7]: the manual names the loader, each of its flags, and the rule of the Afterwards node ---------------------------
def test_the_manual_names_the_loader_and_each_of_its_flags_and_the_held_afterwards_lines():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "tools" / "README_AGENT_PROGRAM.md").read_text(encoding="utf8")
    assert "python3 -m tools.kgraph.ingest_decisions" in text
    flags = ["--data", "--run", "--decisions", "--afterwards", "--graph-dir"]
    para = text[text.index("tools/kgraph/ingest_decisions.py"):][:3000]
    assert all(f in para for f in flags)
    for words in ("Decision", "Afterwards", "bears_on: none registered", "held", "outcome release"):
        assert words in para
