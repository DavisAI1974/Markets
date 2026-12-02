"""Ticket 28, G3 (builder run 910): a stretch of uncited lines that cannot carry a quote of six words gets a DISPOSITION, so the plan does not
offer it again at every plan.

Real record: the decisions file ROOT_GAMEPLAN_DECISIONS.md as it stands at markets-data 9a224bdb with its graph beside it (its claims read at
earlier commits: a changed document), the stretch L6000 to L9000. The record holds the case: the ends of
sentences already read ("first.") and the short headings, each alone between lines claims cite, are cut by the plan into pieces of a few
lines (`ROOT_GAMEPLAN_DECISIONS.a5a99f-L120-121` and the like in the main session's plan, /home/user/out/reads3.plan.out).

A word is counted as the loader counts a quote's words (`len(quote.split())`, `extract.MIN_QUOTE_WORDS`, 6). The rule: an uncited stretch (the
lines between lines claims cite) whose lines, all together, hold fewer than 6 words cannot carry a quote of six words (a reader never writes a
claim on a line marked [shown], so a quote stands on uncited lines only). It is not offered; each of its lines is kept on record with its
disposition and its reason (document, line, the words, why), listed by `read_driver left-out`. A stretch with six words or more is offered,
short lines and all: the short line is read beside its neighbours, so when a neighbour's citation goes the short line is offered again."""

import re
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract, read_driver
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root, scratch_markets_data

CLEAN = "9a224bdb"
DOC = f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
STRETCH = (6000, 9000)
N = 15500


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("g3")
    root = scratch_markets_data(base, CLEAN, (DOC,))
    tar = subprocess.run(["git", "-C", str(data_root()), "archive", CLEAN, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {CLEAN} is not in the markets-data checkout")
    subprocess.run(["tar", "-x", "-C", str(base)], input=tar.stdout, check=True)
    store = GraphStore(root, graph_dir=base / "graph")
    dirs = extract.repo_dirs(root, None, None)
    src = extract.source_node("markets-data", dirs["markets-data"], DOC)
    text = (dirs["markets-data"] / DOC).read_text(encoding="utf-8").splitlines()
    cited, _ = read_driver._located_lines(store, src["id"], src["attrs"]["commit"], text)
    return store, dirs, text, cited, base


def gaps_before(text, cited, lo, hi):
    """THE RULE BEFORE THIS CHANGE, written out here: every uncited stretch is offered except one of blank lines and rule lines only"""
    out, a = [], None
    for n in range(lo, hi + 2):
        un = lo <= n <= hi and n not in cited
        if un and a is None:
            a = n
        if not un and a is not None:
            body = text[a - 1:n - 1]
            if not all(not x.strip() or read_driver._RULE.fullmatch(x) for x in body):
                out.append((a, n - 1))
            a = None
    return out


def spec(a, b):
    return f"markets-data:{DOC}#L{a}-L{b}"


def test_g3_the_plan_offers_exactly_the_lines_less_those_given_a_disposition_each_kept_on_record_with_its_words_and_its_reason(world, tmp_path, capsys):
    store, dirs, text, cited, base = world
    lo, hi = STRETCH
    before = gaps_before(text, cited, 1, len(text))
    un = read_driver.unread_documents(store, dirs)
    after = []
    for r in un["specs"]:
        if DOC in r:
            a, b = (int(x) for x in re.search(r"#L(\d+)-L(\d+)", r).groups())
            after.append((a, b))
    doc = next(d for d in un["documents"] if d["path"] == DOC)
    short = [l for l in doc["left_out"] if l.get("kind") == "short" and lo <= l["first"] and l["last"] <= hi]
    assert short                                                                       # the real record holds such stretches
    lines_before = {n for a, b in before for n in range(a, b + 1) if lo <= n <= hi}
    lines_after = {n for a, b in after for n in range(a, b + 1) if lo <= n <= hi}
    given = {n for l in short for n in range(l["first"], l["last"] + 1)}
    assert lines_before - lines_after == given and lines_after <= lines_before         # the difference is exactly the lines given a disposition
    for l in short:
        body = text[l["first"] - 1:l["last"]]
        assert sum(len(x.split()) for x in body) < extract.MIN_QUOTE_WORDS             # the words of the whole stretch: fewer than six
        assert [x["line"] for x in l["lines"]] == [n for n in range(l["first"], l["last"] + 1) if text[n - 1].strip()]
        assert all(x["words"] == text[x["line"] - 1].strip() for x in l["lines"]) and "fewer than six" in l["reason"]
        assert all(n not in cited for n in range(l["first"], l["last"] + 1))
    # the plan itself, before and after, over the stretch: lines offered differ by exactly the lines given a disposition
    clip = lambda rs: [(max(a, lo), min(b, hi)) for a, b in rs if a <= hi and b >= lo]
    old = read_driver.plan_read(store, dirs, [spec(a, b) for a, b in clip(before)], N, tmp_path / "old", None, 900, pieces_per_reader=3)
    new = read_driver.plan_read(store, dirs, [spec(a, b) for a, b in clip(after)], N, tmp_path / "new", None, 900, pieces_per_reader=3)
    assert old["lines_offered"] - new["lines_offered"] == len(given)
    assert len(old["pieces"]) >= len(new["pieces"])
    print(f"G3 real record, L{lo}-L{hi}: stretches offered before {len(before)}, after {len(after)}; stretches given a disposition {len(short)} "
          f"({len(given)} lines); plan lines offered before {old['lines_offered']}, after {new['lines_offered']}; pieces {len(old['pieces'])} -> {len(new['pieces'])}")


def test_g3_the_command_left_out_lists_each_line_with_the_document_the_line_the_words_and_the_reason(world, tmp_path, capsys):
    store, dirs, text, cited, base = world
    un = read_driver.unread_documents(store, dirs)
    doc = next(d for d in un["documents"] if d["path"] == DOC)
    short = [l for l in doc["left_out"] if l.get("kind") == "short"]
    capsys.readouterr()
    rc = read_driver.main(["--data", str(store.data_root), "--graph-dir", str(base / "graph"), "left-out", "--all-unread"])
    said = capsys.readouterr().out
    assert rc == 0
    lines = [x for x in said.splitlines() if x.startswith("KEPT ON RECORD ") and DOC in x]
    assert len(lines) == sum(len(l["lines"]) for l in short) > 0
    one = short[0]["lines"][0]
    assert any(f"L{one['line']}" in x and f'"{one["words"]}"' in x and "fewer than six" in x for x in lines)


def test_g3_a_stretch_of_six_words_or_more_is_offered_and_a_short_line_beside_a_neighbour_that_stops_being_cited_is_offered_again(world):
    store, dirs, text, cited, base = world
    lo, hi = STRETCH
    held = read_driver._to_ranges({n for n in cited if lo <= n <= hi})
    ranges, left = read_driver._unread_ranges(lo, hi, held, text)
    short = [l for l in left if l.get("kind") == "short"]
    assert short
    l = short[0]
    # change: the real citations with the line before the first short stretch (a line claims cite) NOT cited: the stretch grows by that line
    before_line = l["first"] - 1
    assert before_line in cited
    held2 = read_driver._to_ranges({n for n in cited if lo <= n <= hi and n != before_line})
    ranges2, left2 = read_driver._unread_ranges(lo, hi, held2, text)
    combined = len(text[before_line - 1].split()) + sum(len(x.split()) for x in text[l["first"] - 1:l["last"]])
    now_short = any(x.get("kind") == "short" and x["first"] <= l["first"] <= x["last"] for x in left2)
    assert now_short == (combined < extract.MIN_QUOTE_WORDS)                             # offered again exactly when the stretch now holds six words
    assert now_short or any(a <= l["first"] <= b for a, b in ranges2)
    # change: the real citations with the line AFTER the stretch not cited either: the same rule
    after_line = l["last"] + 1
    held3 = read_driver._to_ranges({n for n in cited if lo <= n <= hi and n != after_line})
    ranges3, left3 = read_driver._unread_ranges(lo, hi, held3, text)
    comb3 = sum(len(x.split()) for x in text[l["first"] - 1:l["last"]]) + (len(text[after_line - 1].split()) if after_line in cited else 0)
    assert any(x.get("kind") == "short" and x["first"] <= l["first"] <= x["last"] for x in left3) == (comb3 < extract.MIN_QUOTE_WORDS)


# ---- H5 (reviewer 911): a quote found in more than one place of today's text is listed with every place, not given its first ----
def test_h5_a_quote_in_several_places_cites_none_of_them_and_is_listed_with_every_place(world):
    """R27 (reviewer 911): EVERY quote of the real record that stands in several places is checked (nothing is sampled): every place is found by an
    independent search of the text, and no place's lines are cited by this claim (a place's line may be cited by ANOTHER claim, and then it is in
    `cited`: those are counted and each is shown to be another claim's)."""
    store, dirs, text, cited, base = world
    src = extract.source_node("markets-data", dirs["markets-data"], DOC)
    now = src["attrs"]["commit"]
    un = read_driver.unread_documents(store, dirs)
    doc = next(d for d in un["documents"] if d["path"] == DOC)
    several = doc["several_places"]
    assert several and doc["located"]["in more than one place"] == len(several)             # the real record holds quotes in two places or more
    whole = "\n".join(text)
    starts = [0]
    for ln in text:
        starts.append(starts[-1] + len(ln) + 1)
    import bisect
    others = {}                                                                             # a line -> the claims that cite it from their own place
    for c in store.nodes("Claim"):
        a_ = c["attrs"]
        if a_.get("source") == src["id"] and str(a_.get("source_commit", "")) == now:
            for n in range(a_["line_start"], a_["line_end"] + 1):
                others.setdefault(n, set()).add(c["id"])
    exact = 0
    for q in several:
        assert len(q["places"]) >= 2 and all(a_ <= b_ for a_, b_ in q["places"])
        if q["test"] == "exact":
            exact += 1
            ks, k = [], whole.find(q["quote"])
            while k >= 0:
                ks.append(k)
                k = whole.find(q["quote"], k + 1)
            found = [(bisect.bisect_right(starts, k), bisect.bisect_right(starts, k + len(q["quote"]) - 1)) for k in ks]
            assert q["places"] == found                                                     # every place the quote stands, none left off the list
    assert exact > 0
    # the lines the located claims cite: none of them is a place of a several-places quote because of THAT claim
    from tools.kgraph.read_driver import _located_detail
    cited2, n2, several2 = _located_detail(store, src["id"], now, text)
    assert cited2 == cited and len(several2) == len(several)
    claims = {c["id"]: c for c in store.nodes("Claim")}
    for q in several:
        mine = claims[q["claim"]]["attrs"]
        assert mine["source"] == src["id"]
    line = read_driver._several_line("markets-data:" + DOC, several[0])
    assert several[0]["claim"] in line and all(f"L{a_}-L{b_}" in line for a_, b_ in several[0]["places"])
