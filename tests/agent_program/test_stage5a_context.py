"""Stage 5a: a session starts from the graph, not from the pile of handoffs. The context builder is
checked on the real reads kept in markets-data graph/reads/. Nothing is dropped in silence: every
claim is either in the text, folded into a line that says the same words, superseded, or on the cut list."""

import json
import re

import pytest

from tools.kgraph import context, extract, grounding, ingest_agent_runs, resolve, schema
from tools.kgraph.sources import link
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root

READS = {
    "run:0018": "graph/reads/run-0018-NEXT_SESSION_HANDOFF_20261124X.json",
    "run:0021": "graph/reads/run-0021-NEXT_SESSION_HANDOFF_20261124W.json",
    "run:0022": "graph/reads/run-0022-ROOT_GAMEPLAN_DECISIONS_L5853-L6152.json",
}


@pytest.fixture(scope="module")
def graph(tmp_path_factory):
    root = data_root()
    store = GraphStore(root, graph_dir=tmp_path_factory.mktemp("g") / "graph")
    ingest_agent_runs.agent_runs(store)
    dirs = extract.repo_dirs(root, None, None)
    for run, rel in READS.items():
        if not (root / rel).exists():
            pytest.skip(f"{rel} is not in this markets-data checkout")
        extract.load_result(store, dirs, json.loads((root / rel).read_text(encoding="utf-8")), run)
    return store, dirs


def _cited(text):
    """The claim each line is: the id in the line's own bracket (a mark may name another claim)."""
    return set(re.findall(r"\[c:([\w-]+) \|", text))


def _accounted(store, out):
    """Every claim of the graph is in exactly one place."""
    all_ids = {c["id"] for c in store.nodes("Claim")}
    placed = [set(out["included"]), set(out["folded"]), set(out["cut"]), set(out["not_reached"])]
    assert set().union(*placed) == all_ids
    assert sum(len(p) for p in placed) == len(all_ids)          # and in one place only



def _parts(out):
    """The numbered parts of a build (a build with no parts is one text)."""
    return out.get("parts") or [out["text"]]


def _claim_lines(text):
    """claim id -> its line, for every claim line of a text (a line that starts with '- ' and ends with its bracket)"""
    got = {}
    for l in text.splitlines():
        m = re.search(r" \[c:([\w-]+) \| [^|]*\| [^|]*\| [^|\]]*\]$", l)
        if l.startswith("- ") and m:
            got.setdefault(m.group(1), []).append(l)
    return got


def test_a_session_start_holds_every_claim_whole_and_accounts_for_every_claim(graph):
    store, dirs = graph
    out = context.build(store, None, budget_tokens=6000, dirs=dirs)          # the budget is accepted and ignored
    _accounted(store, out)
    assert out["not_reached"] == [] and out["cut"] == [] and out["folded"] == []     # a session start holds every claim
    assert _cited(out["text"]) == {i.split(":", 1)[1] for i in out["included"]}
    lines = _claim_lines(out["text"])
    for cid in out["included"]:
        a = store.node(cid)["attrs"]
        (line,) = lines[cid.split(":", 1)[1]]
        assert f"{a['text']} [c:{cid.split(':', 1)[1]} | {a['source'].rsplit('/', 1)[-1]}:{a['line_start']} |" in line     # whole words, file and line
    # Greg's direction is there, as his, from the file it was said in
    line = next(l for l in out["text"].splitlines() if "everything for the agents" in l)
    assert "Greg" in line and re.search(r"NEXT_SESSION_HANDOFF_20261124X\.md:7|ROOT_GAMEPLAN_DECISIONS\.md:\d+", line)


def test_no_token_budget_applies_a_small_budget_gives_the_same_text_as_none(graph):
    """(Was: a smaller budget cuts more and says what it cut.) Now the budget is ignored."""
    store, dirs = graph
    none = context.build(store, None, dirs=dirs)
    for budget in (100, 2500, 9000):
        again = context.build(store, None, budget_tokens=budget, dirs=dirs)
        assert again["text"] == none["text"] and again["cut"] == [] and again["included"] == none["included"]
    assert "claims are not shown for want of budget" not in none["text"]
    _accounted(store, none)


def test_a_task_brings_the_claims_about_the_things_it_names(graph):
    store, dirs = graph
    out = context.build(store, "Build stage 5a, the context builder that starts a session from the graph.",
                        budget_tokens=4000, dirs=dirs)
    assert "entity:stage-5a" in out["entities"]
    text = out["text"]
    assert "convert the handoffs into graphs" in text or "converted into graphs" in text     # what Greg asked for
    # a claim about Native's record names none of the task's things: it is not reached at one hop
    native = next(c["id"] for c in store.nodes("Claim") if "Native's record is built on predetermined windows" in c["attrs"]["quote"])
    assert native in out["not_reached"] and native not in out["included"]
    _accounted(store, out)
    # every claim reached is in the text, by the hops and by nothing else: no fill by words
    assert out["by_words"] == [] and set(out["included"]) == set(out["reached"])
    two = context.build(store, "Build stage 5a, the context builder that starts a session from the graph.",
                        budget_tokens=4000, hops=2, dirs=dirs)
    assert set(two["reached"]) > set(out["reached"])


def test_a_claim_with_a_later_claim_over_it_stands_in_the_text_beside_it_and_is_not_called_last(graph):
    """Greg, 2026-11-30: no ranking. (Was: marked and called last.) A SUPERSEDES link makes the two a group written under
    'these differ; both stand', each whole, each with its date and source, and nothing says which holds."""
    store, dirs = graph
    old = next(c for c in store.nodes("Claim") if "markets-data has no `graph/` folder" in c["attrs"]["quote"])
    new = next(c for c in store.nodes("Claim")
               if ("STAGES 2 AND 4a BUILT" in c["attrs"]["quote"] or "stages 2 and 4a" in c["attrs"]["text"].lower())
               and "built" in c["attrs"]["text"].lower() and c["attrs"]["source"].endswith("ROOT_GAMEPLAN_DECISIONS.md"))
    with pytest.raises(schema.Refused, match="says why"):
        resolve.supersede(store, new["id"], old["id"], why="", run="run:0018")
    with pytest.raises(schema.Refused, match="later"):                       # an earlier claim is not set over a later one
        resolve.supersede(store, old["id"], new["id"], why="the wrong way round", run="run:0018", dirs=dirs)
    edge = resolve.supersede(store, new["id"], old["id"], why="the layout was built later the same day", run="run:0018", dirs=dirs)
    out = context.build(store, None, budget_tokens=200000, dirs=dirs)
    assert old["id"] in out["included"] and new["id"] in out["included"] and out["called_last"] == []
    lines = out["text"].splitlines()
    at = lambda c: next(i for i, l in enumerate(lines) if f"[c:{c['id'].split(':', 1)[1]} |" in l)
    head = max(i for i in range(min(at(old), at(new))) if lines[i].startswith("## "))
    assert lines[head] == "## these differ; both stand" and abs(at(old) - at(new)) <= 2
    assert "says otherwise" not in out["text"] and "called last" not in out["text"]
    _accounted(store, out)
    # the grounding check of the earlier claim still says a later one stands over it; the claim itself stays
    seen = grounding.check_claim(store, old["id"], dirs)
    assert any(new["id"] in o and "says otherwise" in o for o in seen["what_was_observed"])
    assert store.node(old["id"]) is not None
    store.withdraw_edge(edge, reason="check only", written_by="code:test")
    assert "## these differ; both stand" not in context.build(store, None, budget_tokens=60000, dirs=dirs)["text"]


def test_the_same_words_said_in_two_files_are_two_lines_each_whole(graph):
    """(Was: one line that cites both.) Nothing is folded: every claim has its own line with its own source."""
    store, dirs = graph
    words = "finish building everything for the agents"
    same = [c for c in store.nodes("Claim") if words in c["attrs"]["quote"]]
    assert len({c["attrs"]["source"] for c in same}) >= 2         # handoff X and the decisions file both quote him
    out = context.build(store, None, budget_tokens=60000, dirs=dirs)
    assert out["folded"] == [] and all(c["id"] in out["included"] for c in same)
    lines = _claim_lines(out["text"])
    for c in same:
        (line,) = lines[c["id"].split(":", 1)[1]]
        assert c["attrs"]["text"] in line and c["attrs"]["source"].rsplit("/", 1)[-1] in line and " also " not in line


def test_every_claim_has_its_own_line_and_none_is_folded_into_another(graph):
    """(Was: a fold joins only the same kind and speaker.) No line stands for others."""
    store, dirs = graph
    out = context.build(store, None, budget_tokens=200000, dirs=dirs)
    assert out["folded"] == []
    cited = _claim_lines(out["text"])
    assert set(cited) == {c.split(":", 1)[1] for c in out["included"]}
    assert all(len(v) == 1 and not re.search(r"also \S+:\d+ \(c:[\w-]+\)", v[0]) for v in cited.values())


def test_every_claim_has_its_marks_and_a_contradicted_pair_is_written_together_both_standing(graph):
    """(Was: contradicted but not called last.) Two claims that differ stand together under one plain heading, each whole."""
    store, dirs = graph
    out = context.build(store, None, budget_tokens=200000, dirs=dirs)
    assert set(out["marks"]) == {c["id"] for c in store.nodes("Claim")}
    assert all(isinstance(v, list) for v in out["marks"].values())
    decisions = [c for c in store.nodes("Claim") if c["attrs"]["statement_kind"] == "decision" and c["id"] in out["included"]]
    a, b = decisions[0], decisions[1]
    store.write([], [link("CONTRADICTS", b["id"], a["id"])], written_by="code:test")
    again = context.build(store, None, budget_tokens=200000, dirs=dirs)
    lines = again["text"].splitlines()
    at = lambda c: next(i for i, l in enumerate(lines) if f"[c:{c['id'].split(':', 1)[1]} |" in l)
    assert lines[max(i for i in range(min(at(a), at(b))) if lines[i].startswith("## "))] == "## these differ; both stand"
    assert a["attrs"]["text"] in lines[at(a)] and b["attrs"]["text"] in lines[at(b)]
    assert again["called_last"] == [] and "contradicted by" not in again["text"]
    _accounted(store, again)


def test_the_head_names_the_manual_and_the_foot_names_what_was_read_to_where(graph):
    """F7.2 / F7.3, on the real reads: the manual and the document count in the head; the foot names each
    document read at an earlier wording with its last line, and counts the reasons and the checks by decision."""
    store, dirs = graph
    out = context.build(store, None, budget_tokens=6000, dirs=dirs)
    text = out["text"]
    assert "Manual of the agent program: Markets tools/README_AGENT_PROGRAM.md" in text
    docs = {c["attrs"]["source"] for c in store.nodes("Claim")}
    assert f"built from those {len(docs)} documents" in text
    for t in store.nodes("Task"):
        if t["id"].startswith("task:extract:") and t["attrs"]["state"] == "open":
            name = t["attrs"]["source"].rsplit("/", 1)[-1]
            assert (f"{name}: read to line {t['attrs']['last_line_with_a_claim']} of {t['attrs']['lines']}; "
                    "the lines after are not in this text") in text
    thrown = [t for t in store.nodes("Task") if t["id"].startswith("task:thrown-out:")]
    for reason in {t["attrs"]["reason"] for t in thrown}:
        n = sum(t["attrs"]["reason"] == reason for t in thrown)
        assert f"{n} {reason}" in text
    evals = store.nodes("Evaluation")
    if evals:
        assert f"{len(evals)} checks on record" in text
    assert "the order is the documents' own" in text.lower() and "ranks nothing" in text


def test_the_marks_of_checks_on_record_show_where_such_checks_exist():
    """A claim with an Evaluation 'text against its lines v1' or 'said by v1' carries the mark; the checks are
    being written by another builder, so this reads the saved graph and is skipped while none is there."""
    root = data_root()
    saved = GraphStore(root)
    rubrics = [e for e in saved.nodes("Evaluation") if (e["attrs"].get("rubric") or "").startswith(("text against its lines v1", "said by v1"))]
    if not rubrics:
        pytest.skip("markets-data holds no Evaluation 'text against its lines v1' or 'said by v1' yet")
    out = context.build(saved, None, dirs=extract.repo_dirs(root, None, None))
    for ev in rubrics:
        for e in saved.edges("EVALUATES"):
            if e["src"] == ev["id"] and e["dst"] in out["marks"]:
                want = ("not on its lines" if ev["attrs"]["rubric"].startswith("text") else "his name is not on its lines")
                assert any(want in m for m in out["marks"][e["dst"]])


# ---- the real graph of markets-data at GRAPH_COMMIT, read out of git into the check's own scratch folder ----
import io
import shutil
import subprocess
import tarfile

from tools.kgraph.resolve import canonical

GRAPH_COMMIT = "12d680ef"
TASK = "Who answers at the tick?"


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    root = data_root()
    if subprocess.run(["git", "-C", str(root), "cat-file", "-e", GRAPH_COMMIT + "^{commit}"], capture_output=True).returncode:
        pytest.skip(f"markets-data holds no commit {GRAPH_COMMIT}")
    tar = subprocess.run(["git", "-C", str(root), "archive", GRAPH_COMMIT, "graph"], capture_output=True, check=True).stdout
    scratch = tmp_path_factory.mktemp("graph-at-commit")
    tarfile.open(fileobj=io.BytesIO(tar)).extractall(scratch, filter="data")
    store = GraphStore(root, graph_dir=scratch / "graph")
    dirs = extract.repo_dirs(root, None, None)
    return {"store": store, "dirs": dirs, "root": root, "scratch": scratch,
            "start": context.build(store, None, 6000, dirs=dirs),
            "task": context.build(store, TASK, 6000, dirs=dirs)}


def _sections(text):
    """section title -> its lines (a title that comes again adds to the same list)"""
    out, cur = {}, None
    for l in text.splitlines():
        if l.startswith("## "):
            cur = l[3:]
            out.setdefault(cur, [])
        elif cur and cur != "NOT IN THIS TEXT" and l.startswith("- "):
            out[cur].append(l)
    return out


def _ids(lines):
    return {m.group(1) for l in lines for m in [re.search(r"\[c:([\w-]+) \|", l)] if m}


def test_every_claim_reached_is_in_exactly_one_part_whole_for_a_task_and_for_no_task(real):
    store = real["store"]
    for out in (real["start"], real["task"]):
        parts = _parts(out)
        per_part = [_claim_lines(p) for p in parts]
        seen = [i for d in per_part for i, v in d.items() for _ in v]
        assert len(seen) == len(set(seen))                                   # in one part only, once
        want = {c.split(":", 1)[1] for c in out["reached"]}
        assert set(seen) == want and set(out["included"]) == set(out["reached"])
        assert out["cut"] == [] and out["folded"] == [] and out["called_last"] == [] and out["by_words"] == []
        everything = {c["id"] for c in store.nodes("Claim")}
        assert set(out["reached"]) | set(out["not_reached"]) == everything
        for d in per_part:                                                   # whole: the claim's own words, byte for byte
            for i, (line,) in d.items():
                a = store.node("claim:" + i)["attrs"]
                where = f"{a['source'].rsplit('/', 1)[-1]}:{a['line_start']}" if a.get("source") else "no source line"
                assert f"{a['text']} [c:{i} | {where} | {a.get('said_by') or '-'} | " in line
        # every part has the same head and says which part of how many it is
        heads = [p.split("\n## ")[0].splitlines() for p in parts]
        label = [next(l for l in h if l.startswith("No token budget applies")) for h in heads]
        for i, (h, l) in enumerate(zip(heads, label), 1):
            assert (f"part {i} of {len(parts)}" in l) if len(parts) > 1 else ("one whole piece" in l)
            assert [x for x in h if x != l] == [x for x in heads[0] if x != label[0]]
    start = real["start"]
    assert start["not_reached"] == [] and len(start["included"]) == start["claims_in_graph"]     # no task: every claim


def test_the_text_is_in_the_documents_own_order_and_ranks_nothing(real):
    for out in (real["start"], real["task"]):
        store = real["store"]
        docs, last = [], None
        for l in out["text"].splitlines():
            if l.startswith("## ") and l not in ("## NOT IN THIS TEXT", "## these differ; both stand"):
                docs.append(l[3:])
                last = (l[3:], -1)
            elif l.startswith("- ") and " [c:" in l and last:
                cid = re.search(r"\[c:([\w-]+) \|", l).group(1)
                a = store.node("claim:" + cid)["attrs"]
                src = a.get("source") or ""
                assert ((src.split(":", 2)[2] if src.count(":") >= 2 else (src or "no source")) == last[0]) and (a.get("line_start") or 0) >= last[1]
                last = (last[0], a.get("line_start") or 0)
        assert docs == sorted(docs)                                          # the documents in their own order, each once
        assert len(docs) == len(set(docs))
        assert "WHAT GREG DECIDED" not in out["text"] and "RULES THAT STAND" not in out["text"]
        assert "restated in" not in out["text"] and "(earlier;" not in out["text"] and "(by words)" not in out["text"]


def test_two_builds_of_the_same_graph_are_the_same_text(real):
    again = context.build(real["store"], TASK, 6000, dirs=real["dirs"])
    assert _parts(again) == _parts(real["task"])


def test_a_graph_with_two_claims_dates_swapped_gives_the_same_parts_but_those_two_dates(real, tmp_path):
    store, root, dirs = real["store"], real["root"], real["dirs"]
    out = real["start"]                                                       # no task: every claim, with many dates
    dated = [c for c in out["reached"] if store.node(c)["attrs"].get("said_on")]
    a = dated[0]
    b = next(c for c in dated if store.node(c)["attrs"]["said_on"] != store.node(a)["attrs"]["said_on"])
    da, db = store.node(a)["attrs"]["said_on"], store.node(b)["attrs"]["said_on"]
    # change: the `said_on` of two claims (the first dated claim and the next with another date) swapped with each
    #         other; no other field of any claim, no edge and no other node is changed.
    other = tmp_path / "graph"
    shutil.copytree(real["scratch"] / "graph", other)
    path = other / "nodes" / "Claim.jsonl"
    rows = []
    for l in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(l)
        if d["id"] == a:
            d["attrs"]["said_on"] = db
        elif d["id"] == b:
            d["attrs"]["said_on"] = da
        rows.append(json.dumps(d, sort_keys=True))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    swapped = context.build(GraphStore(root, graph_dir=other), None, 6000, dirs=dirs)
    assert swapped["included"] == out["included"] and _ids(swapped["text"].splitlines()) == _ids(out["text"].splitlines())
    pa, pb = _parts(out), _parts(swapped)
    assert len(pa) == len(pb)
    changed = 0
    for x, y in zip(pa, pb):
        for lx, ly in zip(x.splitlines(), y.splitlines()):
            if lx != ly:
                changed += 1
                assert lx.rsplit(" | ", 1)[0] == ly.rsplit(" | ", 1)[0]       # only the date field of the line differs
        assert len(x.splitlines()) == len(y.splitlines())
    assert changed == 2


def test_budget_100_gives_the_same_text_as_no_budget_on_the_command_line(real, tmp_path):
    root, graph = real["root"], real["scratch"] / "graph"
    base = ["--data", str(root), "--graph-dir", str(graph), "--task", TASK]
    context.main(base + ["--out", str(tmp_path / "none.md")])
    context.main(base + ["--budget", "100", "--out", str(tmp_path / "hundred.md")])
    names = sorted(p.name for p in tmp_path.iterdir())
    a = [p for p in names if p.startswith("none")]
    b = [p for p in names if p.startswith("hundred")]
    assert len(a) == len(b) >= 1
    for x, y in zip(a, b):
        assert (tmp_path / x).read_bytes() == (tmp_path / y).read_bytes()
    assert b"".join((tmp_path / x).read_bytes() for x in a)


def test_the_session_start_holds_the_things_a_new_session_must_know(real):
    """Claims found in the real graph first. A trade day: the definition. The keys: where they are named. The phone page:
    never deployed during a run. With nothing cut, every one of them is in the text."""
    store = real["store"]
    must = ("claim:7e55ab655aad", "claim:4fe669f664dc", "claim:989d1139f7b9", "claim:22762fb637ed", "claim:931e6c72c604")
    for cid in must:
        assert store.node(cid) is not None                              # they are claims of the graph
    shown = {"claim:" + i for l in _sections(real["start"]["text"]).values() for i in _ids(l)}
    assert set(must) <= shown


def test_every_line_carries_a_date_never_a_bare_dash(real):
    for out in (real["start"], real["task"]):
        n = 0
        for lines in _sections(out["text"]).values():
            for l in lines:
                parts = l.rsplit(" [c:", 1)[1].rstrip("]").split(" | ")
                when = parts[3]
                n += 1
                assert re.fullmatch(r"\d{4}-\d\d-\d\d|doc \d{4}-\d\d-\d\d|doc, date not known", when), l
        assert n > 20 or out is real["task"]


def test_a_line_without_its_own_date_shows_the_commit_date_of_its_document(real):
    store, dirs = real["store"], real["dirs"]
    clock = context._Clock(store, dirs)
    text = real["start"]["text"]
    undated = [c for c in real["start"]["included"] if not store.node(c)["attrs"].get("said_on")]
    assert undated
    cid = undated[0]
    src = store.node(cid)["attrs"]["source"]
    want = clock.commit_date(src)[:10] or context._doc_date(src)[:10]
    line = next(l for l in text.splitlines() if f"[c:{cid.split(':', 1)[1]} |" in l)
    assert f"| doc {want}" in line


def test_a_claim_that_names_the_tastytrade_platform_is_written_where_it_falls_with_its_mark_as_a_fact(real):
    """Greg's earlier decision of the platform scope meets today's: the mark is printed, and nothing calls the claim last or leaves it out."""
    store = real["store"]
    from tools.kgraph import platform_scope
    ties = platform_scope.ties(store)
    marked = [c for c in real["start"]["included"] if c in ties]
    assert marked
    lines = _claim_lines(real["start"]["text"])
    for c in marked[:50]:
        (line,) = lines[c.split(":", 1)[1]]
        assert "tastytrade platform" in line
    assert real["start"]["called_last"] == []


def test_the_module_holds_no_section_shares_and_no_budget_machinery():
    """(Was: the shares are declared in one constant and rules hold the largest.) The shares, the sections, the fold and the
    hub limit were ways of ranking and cutting; they are gone."""
    for name in ("SECTION_SHARES", "SECTIONS", "COMMON_SHARE", "FOLD_WORDS", "HUB_LIMIT"):
        assert not hasattr(context, name), name


def test_the_foot_says_what_is_not_in_the_text_and_the_counts_add_up(real):
    for out in (real["start"], real["task"]):
        text, total = out["text"], out["claims_in_graph"]
        n = lambda pat: int(m.group(1)) if (m := re.search(pat, text)) else 0
        unnamed = n(r"- (\d+) claims are about things the task does not name")
        assert len(out["included"]) + unnamed == total
        assert unnamed == len(out["not_reached"])
        foot = text.split("## NOT IN THIS TEXT")[1]
        assert "claims are not shown for want of budget" not in foot and "folded into a line" not in foot
        _accounted(real["store"], out)
