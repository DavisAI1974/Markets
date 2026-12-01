"""Greg, 2026-11-24: "Make sure any nee claims aren't tied to tasty platdorm issues". What the tastytrade
sandbox does and what its thin feed lacks are parked, so nothing new may rest on a claim about them.
Checked on the real claims of the graph of markets-data as it stood at 1151a50b (the commit that took the sandbox's results
out of it), read into a scratch folder: the claims it still marks are real claims of Greg's decisions and of the build. No
record of any run of the sandbox is read."""

import pytest

from tools.kgraph import context, extract, grounding, platform_scope, schema
from tools.kgraph.sources import link, source_node
from tools.kgraph.store import GraphStore

from .realrecords import data_root, graph_at_commit

GRAPH = "1151a50b"


@pytest.fixture()
def graph(tmp_path):
    root = data_root()
    store = GraphStore(root, graph_dir=graph_at_commit(root, tmp_path, GRAPH))
    dirs = extract.repo_dirs(root, None, None)
    return store, dirs


def _claim(store, words):
    return next(c for c in store.nodes("Claim") if words in c["attrs"]["quote"])


def _tied_claims(store):
    """The real claims the graph marks, in id order (nothing is picked by what they say)."""
    ties = platform_scope.ties(store)
    ids = {c["id"] for c in store.nodes("Claim")}
    return [c for c in sorted(ties) if c in ids]


def test_what_the_graph_marks_is_marked_by_a_rule_with_its_reason_and_greg_and_rules_are_not(graph):
    store, dirs = graph
    tied = platform_scope.ties(store)
    assert tied
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    names_it = lambda a: bool(platform_scope.WORDS.search(a["text"] + " " + a["quote"]))
    gregs = [i for i, a in claims.items() if a.get("said_by") == "Greg" and names_it(a)]
    rules = [i for i, a in claims.items() if a["statement_kind"] == "rule" and names_it(a)]
    assert gregs and rules and not set(gregs) & set(tied)          # Greg's own words are never marked; both kinds really occur here
    assert not set(rules) & set(tied)                              # nor is a standing rule marked for its words
    for t in tied.values():
        assert t["why"] and t["rule"] in ("the running list", "its own words", "the evaluator")
    assert platform_scope.mark(store, dirs)["new"] == 0           # marking twice marks nothing twice
    assert platform_scope.pending(store, dirs) == []


# ---- a case the real record does not hold: ONE separated section -------------------------------------------------
def test_a_claim_written_by_another_path_shows_up_as_not_marked(graph):
    """Whatever writes a claim must mark; one that does not is listed by `python3 -m tools.kgraph check`.
    # change: a copy of the first real claim the graph marks whose own words name what the scope names (and that is not Greg's own
    # words or a standing rule), with exactly one thing changed: the last character of its id
    (so it is a claim the graph holds no mark for), written straight through the store, as another path would."""
    store, dirs = graph
    real = next(c for c in map(store.node, _tied_claims(store)) if not platform_scope.exempt(c)
                and platform_scope.WORDS.search(c["attrs"]["text"] + " " + (c["attrs"].get("quote") or "")))
    sid = real["attrs"]["source"]
    src = source_node("markets-data", store.data_root, sid.split(":", 2)[2])
    new_id = real["id"][:-1] + ("0" if real["id"][-1] != "0" else "1")
    assert store.node(new_id) is None
    node = {"id": new_id, "type": "Claim", "attrs": dict(real["attrs"])}
    store.write([src, node], [link("SUPPORTS", sid, new_id)], written_by="code:test")
    waiting = platform_scope.pending(store, dirs)
    assert len(waiting) == 1 and new_id in waiting[0] and "is not marked" in waiting[0]
    assert platform_scope.mark(store, dirs)["new"] == 1 and platform_scope.pending(store, dirs) == []


def test_n11_apply_confirms_marks_lifts_and_refuses_on_real_claims_with_the_evaluators_answer_made_for_it(graph):
    """`platform_scope.apply` on real claims of the graph at 1151a50b (none of the sandbox's records): real claims, real marks and a real
    AgentRun of that graph; the evaluator's answer is the one thing this check makes.
    # change: the evaluator's answer (the JSON `apply` takes) is written by this check from real claim ids, each with a reason this check
    # wrote: one unmarked claim tied, one provisionally marked claim tied again (confirmed), one Greg's claim tied (not applied), one
    # provisionally marked claim not-tied (lifted), one unmarked claim not-tied (not applied). No claim, mark or run is changed before it."""
    store, dirs = graph
    claims = sorted(store.nodes("Claim"), key=lambda n: n["id"])
    now = platform_scope.ties(store)
    provisional = [c["id"] for c in claims if c["id"] in now and now[c["id"]]["rule"] in platform_scope.PROVISIONAL]
    unmarked = [c["id"] for c in claims if c["id"] not in now and not platform_scope.exempt(c)]
    greg = [c["id"] for c in claims if platform_scope.exempt(c) and c["id"] not in now]
    runs = sorted(n["id"] for n in store.nodes("AgentRun"))
    assert len(provisional) >= 2 and len(unmarked) >= 2 and greg and runs, (len(provisional), len(unmarked), len(greg), len(runs))
    answer = {"tied": [{"claim": unmarked[0], "why": "check's reason: it names the platform's thin feed"},
                       {"claim": provisional[0], "why": "check's reason: confirmed"},
                       {"claim": greg[0], "why": "check's reason: tied"}],
              "not_tied": [{"claim": provisional[1], "why": "check's reason: read and not about the platform"},
                           {"claim": unmarked[1], "why": "check's reason: not marked"}]}
    out = platform_scope.apply(store, answer, runs[0])
    after = platform_scope.ties(store)
    assert (out["marked"], out["confirmed"], out["lifted"], len(out["not_applied"])) == (1, 1, 1, 2), out
    assert after[unmarked[0]]["rule"] == "the evaluator" and after[provisional[0]]["rule"] == "the evaluator"
    assert provisional[1] not in after and greg[0] not in after and unmarked[1] not in after
    assert {n["item"]["claim"] for n in out["not_applied"]} == {greg[0], unmarked[1]}
    hist = store.history(platform_scope.edge_id("MEMBER_OF", provisional[1], platform_scope.SCOPE_ID, ""))
    assert hist[-1]["attrs"]["withdrawn"] and "the evaluator" in hist[-1]["attrs"]["withdrawn_reason"]
    with pytest.raises(schema.Refused):
        platform_scope.apply(store, answer, "run:9999")
# ---- end of the separated section ---------------------------------------------------------------------------------


def test_nothing_new_may_rest_on_what_is_marked(graph):
    """The links tried here are written between real nodes of the graph: a real claim it marks, a real rule version of the
    own platform, a real reading."""
    store, dirs = graph
    held = store.check_all()           # a scratch copy of a commit's graph is listed by its own manifest: only what is new counts
    marked = _tied_claims(store)
    first, second = marked[0], marked[1]
    rv = next(n for n in store.nodes("Entity") if n["attrs"].get("entity_kind") == "rule version"
              and n["attrs"].get("platform") == "own paper platform")
    with pytest.raises(schema.Refused, match="tastytrade platform"):       # a rule version may not rest on it
        store.write([], [link("DERIVED_FROM", rv["id"], first)], written_by="code:test")
    reading = next(c for c in store.nodes("Claim") if c["attrs"]["inference"] and c["id"] not in set(marked))
    with pytest.raises(schema.Refused, match="tastytrade platform"):       # nor may a reading
        store.write([], [link("DERIVED_FROM", reading["id"], first)], written_by="code:test")
    with pytest.raises(schema.Refused, match="tastytrade platform"):       # nor may a claim be written as a later wording of a marked one
        store.write([], [link("REVISES", first, second)], written_by="code:test")
    assert store.check_all() == held
    assert not [e for e in store.edges() if e["type"] in ("DERIVED_FROM", "REVISES") and e["dst"] in (first, second)]
    # a mark is lifted only on Greg's own words (none are made up here, so only the refusal is checked)
    with pytest.raises(schema.Refused, match="Greg"):
        platform_scope.untie(store, first, greg_words="", by="code:test")
    assert first in platform_scope.members(store)


def test_the_grounding_check_does_not_take_a_tied_claim_as_evidence(graph):
    store, dirs = graph
    tied = _tied_claims(store)
    # the first real claim the graph marks whose own words another claim does not carry untied is looked up by its own text
    marked = store.node(tied[0])["attrs"]
    r = grounding.check_text(store, marked["text"], dirs)
    assert r["decision"] == "revise" and "tastytrade platform" in r["reason"]
    assert any("does not come from the tastytrade" in e for e in r["required_evidence"])
    assert r["supporting_candidates"] and all(c["platform_issue"] for c in r["supporting_candidates"])   # shown, and said to be tied
    one = grounding.check_claim(store, tied[0], dirs)
    assert any("tastytrade platform" in o for o in one["what_was_observed"])
    # a real claim the graph does not mark is still found: candidates to read, never nothing
    free = _claim(store, "A trade day is 6 pm Eastern")
    ok = grounding.check_text(store, free["attrs"]["text"], dirs)
    assert ok["decision"] == "read" and any(not c["platform_issue"] for c in ok["supporting_candidates"])


def test_the_session_context_drops_nothing_and_marks_the_tied_claims(graph):
    """Greg, 2026-11-24: nothing gets replaced; what does not work is scored so it is not called."""
    store, dirs = graph
    ties = platform_scope.ties(store)
    claim_ids = {c["id"] for c in store.nodes("Claim")}
    by_words = {c for c, t in ties.items() if t["rule"] == "its own words" and c in claim_ids}
    assert by_words
    out = context.build(store, None, budget_tokens=100_000_000, dirs=dirs)     # the graph is 9,500 claims: a number no claim is cut under
    allc = {c["id"] for c in store.nodes("Claim")}
    assert set().union(out["included"], out["folded"], out["cut"], out["not_reached"]) == allc and out["cut"] == []
    text = out["text"].splitlines()
    for cid in sorted(by_words & set(out["included"]))[:10]:
        line = next(l for l in text if f"c:{cid.split(':', 1)[1]}" in l)
        assert "(names the tastytrade platform: nothing new may rest on it)" in line
    assert "Sandbox-only issues are parked" in out["text"]                    # Greg's own decision is shown, unmarked
