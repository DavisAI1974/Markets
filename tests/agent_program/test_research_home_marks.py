"""G-ONE (builder run 910; Greg, 2026-12-01: "Do your graph plan."): the one research file in the graph.

Only the claims of trade day 2023-10-18 are marked (Greg, 2026-12-25): every claim that names the day and holds a figure, every row under a head line that names it,
and a list by id.

Real record: markets-data at d83c0398 (the one file, ALL_RESEARCH_IN_ONE_PLACE.md, as committed there, and its graph) and at b8d37514, in scratch copies;
nothing is written into markets-data or the real graph. The one file has NOT been read into the real graph yet, so the check that needs its claims builds them
in the separated section: three claims of the one file with their quotes taken from its own real lines by code (`# change:` below), loaded as a read of it by
the loader. No claim's figure of the test trade day is printed: claims are asked about by their id.

RUN IT WITH `--tb=short --assert=plain`: without them a failing check prints a claim's words, its figures of the test trade day among them, on the screen."""

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import context, defend, extract, grounding, platform_scope, read_driver, research_home, resolve, schema, verify
from tools.kgraph.sources import link, source_node
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root, scratch_markets_data

AT = "d83c0398"
NOW = "b8d37514"          # the commit reviewer 994 and 1000 read the graph at: their counts of the table rows under a head that names the test day are of this graph
PLATFORM = "/home/user/paper-trading-platform"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("home")
    root = scratch_markets_data(base, AT, (WORK, "graph"))
    g = base / "graphcopy"
    shutil.copytree(root / "graph", g)
    store = GraphStore(root, graph_dir=g)
    dirs = extract.repo_dirs(root, None, PLATFORM if Path(PLATFORM).exists() else None)
    return store, dirs, root


@pytest.fixture(scope="module")
def now(tmp_path_factory):
    base = tmp_path_factory.mktemp("now")
    root = scratch_markets_data(base, NOW, (WORK, "graph"))
    g = base / "graphcopy"
    shutil.copytree(root / "graph", g)
    return GraphStore(root, graph_dir=g), extract.repo_dirs(root, None, PLATFORM if Path(PLATFORM).exists() else None), root


def _head_names_the_day(a: dict, dirs: dict, seen: dict, day=None) -> bool:
    """The check's own reading: the claim's first line, in its source as it stood at its commit, is a row of a table (it begins with "|") and the first line of
    the unbroken run of such lines names trade day 2023-10-18."""
    parts = (a.get("source") or "").split(":", 2)
    if len(parts) != 3 or parts[1] not in dirs:
        return False
    key = (parts[1], parts[2], a.get("source_commit"))
    if key not in seen:
        r = subprocess.run(["git", "-C", str(dirs[key[0]]), "show", f"{key[2]}:{key[1]}"], capture_output=True)
        seen[key] = r.stdout.decode("utf-8", errors="replace").splitlines() if r.returncode == 0 else []
    lines, k = seen[key], a.get("line_start", 0) - 1
    if not 0 <= k < len(lines) or not lines[k].lstrip().startswith("|"):
        return False
    while k > 0 and lines[k - 1].lstrip().startswith("|"):
        k -= 1
    below = max(a.get("line_end") or 0, a.get("line_start", 0)) - 1 > k          # the claim reaches below the head line: it is a row under it
    return below and bool((day or TEST_DAY_WRITTEN).search(lines[k]))


def _words(a: dict) -> str:
    return (a.get("text") or "") + " \n " + (a.get("quote") or "")


# THE CHECK'S OWN FORMS, written out as plain examples of the test trade day as a claim writes it, not as a copy of the program's pattern (reviewer runs 1016 and
# 1026: a check that asks the program's pattern, or a near copy of it, cannot see what both miss). A claim names the day where one of these stands in its words,
# no digit or slash before it and no digit or colon after it (a clock time after a trade day is not the day).
FULL_DATES = ("2023-10-18", "20231018")                       # the whole date names the day wherever it stands, inside a file's name too
CHECK_EXAMPLES = ("Oct 18", "Oct-18", "Oct 18th", "October 18", "October 18th", "Oct. 18", "18 Oct", "18 October", "the 18th", "10-18",
                  "10/18", "17 and 18", "17 and 18th", "17 & 18", "17, 18", "17/18", "17 and 10-18", "17, and 18",
                  "3 and 18")
def _form(f: str) -> str:          # a list of numbers is no date where a figure pair "N / N" stands on either side of it
    pairs = f[:2] in ("17", "3 ")
    return r"(?<![\d/])" + (r"(?<!/ )" if pairs else "") + re.escape(f) + r"(?!\d|:\d)" + (r"(?! / )" if pairs else "")


CHECK_FORMS = re.compile("|".join([*map(re.escape, FULL_DATES), *map(_form, CHECK_EXAMPLES)]), re.I)
NOT_DUE = "claim:9fd301995c2f"      # read by the main session with every digit masked: three figure pairs for ups and three for downs, three research trade days


def test_each_written_form_of_the_checks_own_names_the_test_day_to_the_program():
    def written(f: str) -> str:          # a form that begins inside a list of trade days stands behind the list's own head
        return f"trade days Oct 2, {f}." if f[:2] in ("17", "3 ") else f"on {f}."
    assert [f for f in (*FULL_DATES, *CHECK_EXAMPLES) if not research_home.TEST_DAY.search(written(f))] == []


def _named_claims(store, dirs, seen=None) -> dict[str, str]:
    """The check's own walk over every claim of the graph, whoever said it and whatever its kind: {id: "own words" | "table head"} for those that name the test trade
    day in one of the written forms (CHECK_FORMS)."""
    seen = {} if seen is None else seen
    out = {}
    for c in store.nodes("Claim"):
        a = c["attrs"]
        if CHECK_FORMS.search(_words(a)):
            out[c["id"]] = "own words"
        elif _head_names_the_day(a, dirs, seen, CHECK_FORMS):
            out[c["id"]] = "table head"
    return out


def _digits_left(a: dict) -> bool:
    """The check's own rough reading of a figure: a run of digits left once the dates and trade-day lists are out. A claim with none holds no figure."""
    rest = re.sub(r"\d{4}-\d{2}-\d{2}|\b20\d{6}\b|\bOct(?:ober)?\.? +\d\d?(?:(?:\s*(?:,|and|/|&)\s*(?:and )?)\d\d?)*|\b20\d\d\b", " ", _words(a))
    return bool(re.search(r"(?<![A-Za-z_\d])\d", rest))


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    """The real graph as it stands, in a scratch copy: the checks that name claims by id (some are newer than the commits the other checks read)."""
    root = data_root()
    g = tmp_path_factory.mktemp("live") / "graph"
    shutil.copytree(Path(root) / "graph", g)
    store = GraphStore(root, graph_dir=g)
    return store, extract.repo_dirs(root, None, PLATFORM if Path(PLATFORM).exists() else None), Path(root)


def _ids(text: str) -> list[str]:
    return ["claim:" + x for x in text.split()]


# reviewer run 1016: standing decisions of the 30-minute stretch that write a clock time ("18:..") after a trade day; none names the test day
FALSE_NAMINGS = _ids("b7523b787b99 ebc36a5d11bf ec9ebe33f91f 0c084f01aebd eacb5ba8020f ec173b36a79e 7de5715308e6 ef77d52f951c 17d1f410088f "
                     "ac4053ed2f2e 70c3c69a7009 9af8779b126a 74272bd8bb07 fb80e9a595da 6e28ac8dd250")
TRUE_NAMINGS = _ids("4bcdf0387698 756a60198d02 279bf1bed1f4 d0b94fec1063 5bb8efb8fec4 4305b714e447 b65c326f103f c74b8f95cf13 c518871d06ce 19f40b9664f7")


def test_a_clock_time_after_a_trade_day_is_not_the_test_day(live):
    store, dirs, root = live
    d = research_home.due(store, dirs)
    due = {x["claim"] for x in d["marks"] + d["stays"]}
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    assert [c for c in FALSE_NAMINGS + TRUE_NAMINGS if c not in claims] == []
    assert [c for c in FALSE_NAMINGS if c in due] == []
    assert [c for c in TRUE_NAMINGS if c not in due] == []
    assert [c for c in FALSE_NAMINGS if CHECK_FORMS.search(_words(claims[c]))] == []


FIGURELESS_ROWS = _ids("a91dd5b3fd34 d71682319225 23b597249011 3260524aaa0f")          # reviewer run 1016: rows that state a reading in words only


def test_a_row_under_a_head_that_names_the_day_is_kept_out_with_or_without_a_figure(live):
    store, dirs, root = live
    d = research_home.due(store, dirs)
    marks = {m["claim"]: m for m in d["marks"]}
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    assert [c for c in FIGURELESS_ROWS if research_home.holds_figure(_words(claims[c]))] == []
    assert [c for c in FIGURELESS_ROWS if c not in marks] == []
    assert {marks[c]["why"] for c in FIGURELESS_ROWS} == {"it is a row of a table whose head line names trade day 2023-10-18: kept out with or without a figure"}
    assert "claim:d0b94fec1063" in {x["claim"] for x in d["stays"]}          # the head line itself, holding nothing but trade days, is no row under it


IN_WORDS = _ids("e1f9d339ff83 f5d0936a1792 279bf1bed1f4 e739ef470ad3")          # reviewer run 1016: a reading or a count of the test day in words
FOUR_REASON = ("four figures in the order of the four trade days, the fourth the test day's; named by reviewer run 1016 from the wording, not yet held against "
               "its source")
R1026 = "named by reviewer 1026 from the wording, not yet held against its source; found as "
TOTAL_REASON = "a total over the four trade days: the test day's figure is in it"
SPAN_REASON = "a figure taken across the four trade days: the test day's is in it"
# the ids of reviewer run 1026 by the shape each was found by, and builder 1008's own scan, written here so that the program cannot drop one unseen
BY_REASON = {
    R1026 + "four figures in the order of the four trade days": _ids(
        "c770d1485cbb fd231b4b4874 f0e75c0f302e 3d72c66cb6d2 67b2c258c3e6 b37ea43dd96c e2af1e94dad4 7abb2e9f335d 4c7251d08d33 "
        "1f1243fb50ab eed6e2d04a4a f7e92c04df5c d1e681e03218 e6b7541cb427 ef3e7c89aa5e 097f360cd632 1f5fe97c5fdd 6c7ebbaf2085 "
        "0ba3af7d24a6 8574b7bcf948 b8b79fd2673d 101b173d7fbd fe2badb9b871 4a64b411b50b 88c1216b1aaf c179332984e6 25cbbfc0b216 "
        "ecee4d6c6ac8 1efba45e9bcc f077453dd8ed 8929540ab409 f56559d26b9b 6a082ec8f3af 49f91c7a8e4d 88782c97028f a114345a495d "
        "f7dec0221d95 026a335bddc7 d2577527e531 877656d85f44 e52493cbe535 "),
    R1026 + "the test day's figure alone or in a shorter run": _ids(
        "b75641277182 b61926bd7c20 b33707223fdb b4982b5078e8 3533f3ceb9a3 cdbd72708050 "),
    R1026 + "the test day's figure in the quote only": _ids(
        "ebcfc18b5e34 ddc28ea31f77 fdcbf1e7cc42 71a26b7c1dfc "
        "2eaa20b8fae8 c8b8b5ff9b6b d92a5ed28095 9f4a8bc25fb2 d4266095e7c4 "),
    TOTAL_REASON: _ids(
        "524daf83bed9 6ca06e33202e c2bc2e399831 208db3ccfd34 c24f523480ba 877247cf5d10 8fa41197da4e f17d3514a941 7e3668cc6a72 "
        "65695537aaef 03efa64bd1eb 8e1ed98d4eb7 ce4eec173341 9d2bf41e2017 1b367c52e685 34af92fd66fc 17c973a8214a c35dc26e8eba "
        "a2f10cc4ac03 c27efe771ecd 94ee8432fa8c 5392bb1742cb c253af73d1f1 579c332fd9ec 56bcd91e0cc3 48d47c78eab6 3d91311642db "
        "9b9f5ecff055 4131dae10a2d 94f46e1d7d83 7e7547c7f5ca cb4fbb4ef718 f68b506307af 36effb27cf01 a9d4b4c43945 2e0ccfc6cde1 "
        "77da7e21e788 e1134eddd2a2 600a01c7b1a8 59ea96811ece "
        "eaef2c66280b "
        "992ebc8ea0fb b3a4bb0a2c6a a4e445bd9e41 8b7ce57f8f4f bdd4839df6c9 31e2db85397c 95e83ea14fff 51926287125d "),
    SPAN_REASON: _ids(
        "4828a49d1c12 a90d03f915e7 5cf7ee057122 a4a5fb6ee69d bd7c26ec3ffc c480dd05acdf 793c9b68b911 77a8c04f0905 "
        "5819c6a67673 c885355459e9 885a46d774eb b466da464420 0a60f48cfb13 b5cc458a08af 7dc83a48b9aa "
        "c87f673bcef7 dae1468fa5a5 413af63f12c8 74793dcf1299 bee0a6ed6ee5 ce1cfcc1a69e d908f955a561 af61cec6969d 75bf2992828c "
        "8d327c172059 8d91ff7157ba 337409d75d78 29e9e6e7d967 ef8a15feef69 4908785e0ff9 6ab1a4fedc93 1b2efd0d0547 aefab9de02b6 "
        "0b96ea39c580 8ea572692767 41fd2e807cd8 9a81050432a0 246a7ecce3fc c311973b60dc 9513193015c2 4a20fa14a0ff "),
    "the test day's own count": _ids("db9ad99cef11 0fc136c1e76e"),
    TOTAL_REASON + "; in its quote only": _ids("7935f6acd4d7"),
    "a reading taken across the four trade days, in words: the test day's is in it": _ids(
        "4339bac58ec9 b08b5b8bbb06 9e85b5b54902 207b794c8ca0 8ae38fe872c1 5afb7f37059f 7f8f39e9a6d4 19a58c2c17c0 55ae46093f72 "),
}
# taken off by reviewer run 1026's second read (none is a figure of the test day's market): not listed again unseen
TAKEN_OFF = _ids("b03866ea66bd b7e91d5593f0 3bb0bf311f3b 8ad7b83e8995 a6513142889c 9043c4138656 2457d7a20da4 275a47263876 ec78bd67de82 23d00e882e82 "
                 "6950ed0edf37 a4c690a05262 a050e6661a34 1ba405d42dee c7e3c46ca49b f168f973ad3c 78ae91a53bf5 8511216411ba dac25e580bcd 26a8731e4cae")


def test_the_claims_listed_by_id_are_kept_out_each_with_its_reason_and_every_listed_id_is_in_the_graph(live):
    """The 315: the four that state a reading in words; reviewer run 1016's 153 that give four figures in the order of the four trade days; reviewer run 1026's 56;
    the two counts of the test day's own, the nine readings in words across the four, and the 91 totals, ranges and bounds over the four trade days (the main session's decision: a total holds the test day's figure). Whether or not they name the
    day. An id that leaves the graph fails here."""
    store, dirs, root = live
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    listed = research_home.LISTED
    assert (len(listed), sum(why == FOUR_REASON for why in listed.values())) == (315, 153)
    assert [r for r, ids in BY_REASON.items() if sorted(ids) != sorted(c for c, why in listed.items() if why == r)] == []
    assert [c for c in listed if c not in claims] == []
    assert len(TAKEN_OFF) == 20 and [c for c in TAKEN_OFF if c not in claims or c in listed] == []
    assert sum(map(len, BY_REASON.values())) == 315 - 4 - 153
    assert [c for c in IN_WORDS if "in words" not in listed.get(c, "")] == []
    assert [c for c in _ids("44aad13a97d2 38ec94de5d1f 535d1d33a9b6 9695c1f9625e") if listed.get(c) != FOUR_REASON] == []
    d = research_home.due(store, dirs)
    marks = {m["claim"]: m for m in d["marks"]}
    assert len(marks) == len(d["marks"]) and d["listed_not_in_graph"] == []
    assert [c for c in listed if c not in marks] == [] and not set(listed) & {x["claim"] for x in d["stays"]}
    by_list = [m for m in d["marks"] if m["kept_for"] == "test_day_listed"]
    assert {m["claim"] for m in by_list} == set(listed) and len(by_list) == 315
    assert [m["claim"] for m in by_list if m["kept_why"] != listed[m["claim"]] + "; reachable by its id"] == []
    assert {"claim:19f40b9664f7", "claim:9988ea2c1cb3"} <= {x["claim"] for x in d["stays"]}          # the main session: these two stay, neither gives a reading


STANDING_WORDS = _ids("c74b8f95cf13 a1a6fa5cf352 7ce566baebd8 c325f8e0dff2")   # reviewer run 1016: kept out only by "30 minutes", "the 30" or "all 4 days"


def test_the_stretchs_30_minutes_and_all_4_days_are_no_figure_and_nothing_else_is_freed_by_that(live, monkeypatch):
    store, dirs, root = live
    d = research_home.due(store, dirs)
    assert [c for c in STANDING_WORDS if c not in {x["claim"] for x in d["stays"]}] == []
    name = "the standing stretch and count of days"
    assert name in dict(research_home._NOT_A_FIGURE)
    monkeypatch.setattr(research_home, "_NOT_A_FIGURE", tuple(x for x in research_home._NOT_A_FIGURE if x[0] != name))
    without = research_home.due(store, dirs)
    freed = {m["claim"] for m in without["marks"]} - {m["claim"] for m in d["marks"]}
    assert freed == set(STANDING_WORDS) and {m["claim"] for m in d["marks"]} <= {m["claim"] for m in without["marks"]}


def test_every_claim_that_names_the_test_day_is_asked_whoever_said_it_and_nothing_else_is_marked(world):
    """Greg, 2026-12-25: every claim that carries a figure of trade day 2023-10-18 is kept out of a session's text; one that names the day and holds no
    figure stays. Every claim of the graph is asked (no document rule, no line range, no kind): the check finds the claims that name the day itself."""
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    named = _named_claims(store, dirs)
    marked, stays = {m["claim"] for m in d["marks"]}, {x["claim"] for x in d["stays"]}
    assert NOT_DUE in claims and NOT_DUE not in set(named) | marked | stays | set(research_home.LISTED)    # it stays in the text, unmarked and unlisted
    assert not marked & stays and set(named) <= marked | stays                                    # each is in one of the two, exactly once
    extra = (marked | stays) - set(named) - set(research_home.LISTED)
    assert not extra, sorted(extra)                                                               # nothing that does not name the day
    assert len(d["marks"]) == len(marked) and len(d["stays"]) == len(stays)
    seen = {}
    under = {c for c, a in claims.items() if _head_names_the_day(a, dirs, seen, CHECK_FORMS)}
    assert under and sorted(under - marked) == []                              # a row under a head that names the day is kept out with or without a figure
    assert marked and stays
    his = {c for c, a in claims.items() if re.search(r"\bGreg\b", " ".join(str(a.get(k) or "") for k in ("said_by", "text", "quote")))}
    assert his & marked and his & stays                                        # his own claims are kept out by the same rule as any other
    assert not (his - set(named) - set(research_home.LISTED)) & marked
    for x in d["marks"] + d["stays"]:
        assert x["by"] == ("list by id" if x.get("kept_for") == "test_day_listed" else named[x["claim"]]) and x["why"] and x["statement_kind"] == claims[x["claim"]]["statement_kind"]
    print("name the day:", len(named), "kept out:", len(marked), "stay:", len(stays), "unread:", d["unread"])


def stand_in_read(store, dirs):
    """change: the one file read into the scratch graph: three claims whose quotes are copied by code from the one file's own lines 88 to 90 (entry S-06),
    loaded by the loader as a read of that piece under run:0018 (an AgentRun of the real graph)"""
    home = source_node("markets-data", dirs["markets-data"], research_home.HOME)
    lines = (dirs["markets-data"] / research_home.HOME).read_text(encoding="utf-8").splitlines()
    pid = f"{home['id']}@{home['attrs']['commit'][:10]}#L88-L90"
    claims = []
    for n in (88, 89, 90):
        claims.append({"line_start": n, "line_end": n, "quote": " ".join(lines[n - 1].split()[:12]), "text": f"Entry S-06 of the one file, line {n}.",
                       "statement_kind": "measurement", "inference": False, "said_by": None, "said_on": None, "mentions": []})
    listed = [{"piece": pid, "repo": "markets-data", "path": research_home.HOME, "first": 88, "last": 90, "source_id": home["id"]}]
    return extract.load_result(store, dirs, {"pieces": [{"piece": pid, "claims": claims}]}, "run:0018", listed)


def test_g_one_the_mark_refuses_until_the_one_file_is_read_into_the_graph_and_writes_nothing(world):
    store, dirs, root = world
    before = store.counts()
    with pytest.raises(schema.Refused) as e:
        research_home.mark(store, dirs)
    assert "has not been read into the graph at its current commit" in str(e.value)
    assert GraphStore(root, graph_dir=store.dir).counts() == before


REGISTERED = ("claim:reg-a8a7513e5206", "claim:reg-cf84e8fe0ed3", "claim:reg-7462ce3792e0", "claim:reg-c10adfa966f0")


def _nested_said_by(a: dict) -> list[str]:
    return [r.get("said_by") or "" for r in (a.get("rests_on") or []) + ((a.get("claim_file") or {}).get("rests_on") or [])]


def test_the_four_registered_claims_that_rest_on_greg_name_no_test_day_and_are_not_marked(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    marked = {m["claim"] for m in d["marks"]}
    for cid in REGISTERED:
        assert re.search(r"\bGreg\b", " ".join(_nested_said_by(claims[cid]))), cid
        assert not TEST_DAY_WRITTEN.search(_words(claims[cid])) and cid not in marked, cid


@pytest.fixture(scope="module")
def marked(world, tmp_path_factory):
    """The graph with the one file read (stand-in) and the marks made, ONCE for the file: the sample of grounding answers before, the mark, the mark again, the
    two texts. (It ran each of them inside one check, and the text was built several times.) The checks below read what it holds; they run after the two
    above, which ask what is true BEFORE the read."""
    store, dirs, root = world
    rep = stand_in_read(store, dirs)
    d = research_home.due(store, dirs)
    sample = [m["claim"] for i, m in enumerate(d["marks"]) if i % 25 == 0][:60]
    before = {c: grounding.check_claim(store, c, dirs) for c in sample}
    lists = tmp_path_factory.mktemp("lists")
    r = research_home.mark(store, dirs, lists)
    n_lines = store.counts()["edge_lines"]
    files = sorted(lists.glob("*.jsonl"))
    r2 = research_home.mark(store, dirs, lists)
    return {"rep": rep, "d": d, "sample": sample, "before": before, "r": r, "r2": r2, "n_lines": n_lines, "files": files, "lists": lists,
            "after_lines": store.counts()["edge_lines"], "files_after": sorted(lists.glob("*.jsonl"))}


def test_no_result_mark_is_written_on_the_real_claims_the_figure_rule_marked(world, marked):
    """Greg, 2026-12-25: no result mark is written by a rule on digits. Claims the old rule marked (a measurement, not his, every number of two digits or more
    in the one file) are found by the check's own reading: none of those that do not name the test day is due, and none is marked."""
    store, dirs, root = world
    d = marked["d"]
    held = set(re.findall(r"\d{2,}", (root / research_home.HOME).read_text(encoding="utf-8").replace(",", "")))
    named = _named_claims(store, dirs)
    old = set()
    for c in store.nodes("Claim"):
        a = c["attrs"]
        mine = set(re.findall(r"\d{2,}", _words(a).replace(",", "")))
        if a.get("statement_kind") == "measurement" and c["id"] not in named and c["id"] not in research_home.LISTED and mine and mine <= held and not re.search(r"\bGreg\b", _words(a) + str(a.get("said_by"))):
            old.add(c["id"])
    assert len(old) > 100 and {"claim:289af0302c5e", "claim:e04c81af7e3d"} & old
    assert not old & {m["claim"] for m in d["marks"]} and not old & set(research_home.kept(store))
    assert all(a.get("kept_for") in ("test_day", "test_day_listed") for a in research_home.kept(store).values())
    gone = ("held_reason", "figures", "left_reason", "RESULT_KINDS", "dec_pointers", "HEAD_LINE")
    assert not [n for n in gone if hasattr(research_home, n)] and not {"owed_test_day", "left", "not_located"} & set(d)
    print("claims of the shape the figure rule marked, all left in every text:", len(old))


def test_g_one_marks_are_one_link_each_to_the_one_files_node_and_the_command_run_twice_writes_nothing_the_second_time(world, marked):
    store, dirs, root = world
    d, r, r2 = marked["d"], marked["r"], marked["r2"]
    assert marked["rep"]["claims_written"] == 3
    assert r["marked"] == len(d["marks"]) and sum(r["by_document"].values()) == r["marked"]
    kept = research_home.kept(store)
    assert set(kept) == {m["claim"] for m in d["marks"]}
    one = next(x for x in store.edges("MEMBER_OF") if x["src"] in kept and x["attrs"].get("kept_in"))
    assert one["dst"] == source_node("markets-data", dirs["markets-data"], research_home.HOME)["id"]
    assert research_home.RULE in one["attrs"]["rule"] and "kept_in" in one["attrs"]
    assert r2["written"] == {"new": 0, "revised": 0, "unchanged": r["marked"]} and marked["after_lines"] == marked["n_lines"]     # no link written again
    assert marked["files_after"] == marked["files"] and len(marked["files"]) == 1                                                    # no new list either


def test_the_list_file_holds_a_line_with_its_reason_for_every_claim_kept_out_and_every_claim_that_stays(world, marked):
    store, dirs, root = world
    d = marked["d"]
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    assert [x["claim"] for x in lines if x.get("kept_for")] == [m["claim"] for m in d["marks"]]
    assert [x["claim"] for x in lines if x.get("left")] == [x["claim"] for x in d["stays"]]
    assert all(x["why"] for x in lines) and not [x for x in lines if "owed" in x]
    assert [x["claims"] for x in lines if x.get("passed_over") == "table head not readable"] == [d["unread"]]


def _unread(store, dirs):
    """The check's own count: claims with a source that cannot be read at its commit, so no table head is asked, and that their own words do not keep out."""
    n, seen = 0, {}
    for c in store.nodes("Claim"):
        a = c["attrs"]
        if not a.get("source") or c["id"] in research_home.LISTED or (CHECK_FORMS.search(_words(a)) and research_home.holds_figure(_words(a))):
            continue
        parts = a["source"].split(":", 2)
        key = tuple(parts[1:]) + (a.get("source_commit"),) if len(parts) == 3 else None
        if key not in seen:
            seen[key] = bool(key and key[0] in dirs and key[2] and subprocess.run(["git", "-C", str(dirs[key[0]]), "cat-file", "-e", f"{key[2]}:{key[1]}"],
                                                                                   capture_output=True).returncode == 0)
        n += not seen[key]
    return n


def test_a_claim_whose_source_cannot_be_read_is_asked_by_its_own_words_and_counted(world, marked, monkeypatch, capsys):
    store, dirs, root = world
    without = {k: v for k, v in dirs.items() if k != "paper-trading-platform"}          # as the program runs where no platform is found
    d = research_home.due(store, without)
    want = _unread(store, without)
    assert want > 0 and d["unread"] == want and want >= _unread(store, dirs)
    named = _named_claims(store, without)                                               # asked by their words whatever their repository
    got = {m["claim"] for m in d["marks"]} | {x["claim"] for x in d["stays"]}
    assert set(named) <= got and got - set(named) <= set(research_home.LISTED)
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: {**marked["r"], "unread": d["unread"]})
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        assert sum(1 for l in out if l.startswith(f"table head not readable here  {want} claims")) == 1, verb
    print("table head not readable:", want)


def test_g_one_every_marked_claim_is_still_followed_by_grounding_to_its_file_and_line(world, marked):
    store, dirs, root = world
    sample, before = marked["sample"], marked["before"]
    after = {c: grounding.check_claim(store, c, dirs) for c in sample}
    # the mark changes nothing grounding says of a claim: the whole answer is the same, claim for claim; those that had a path to their file and line still have it
    assert after == before and any(a["supporting_paths"] for a in after.values())
    assert all(bool(after[c]["supporting_paths"]) == bool(before[c]["supporting_paths"]) for c in sample)


@pytest.fixture(scope="module")
def text_of_all(world, marked):
    store, dirs, root = world
    return context.build(store, None, dirs=dirs)


ONE_FILE_LINE = re.compile(r"- (\d+) claims of (.+) are research results kept in ALL_RESEARCH_IN_ONE_PLACE\.md and are not written here; each is addressable by its id "
                           r"\(`python3 -m tools\.kgraph\.grounding claim claim:<id>` follows it to its file and line\), and the result is read in the one file\.")
TEST_DAY_LINE = re.compile(r"- (\d+) claims of (.+) name the test trade day and are kept out of this text: (.+)\.")


LISTED_LINE = re.compile(r"- (\d+) claims of (.+) are listed by id as carrying a figure or a reading of the test trade day and are kept out of this text: (.+)\.")


def _counted_out(text: str) -> int:
    """How many claims the foot says are kept out: the day's lines and the list's, one for each document and reason."""
    lines = text.split("## NOT IN THIS TEXT")[1].splitlines()
    return sum(int(m.group(1)) for l in lines for shape in (TEST_DAY_LINE, LISTED_LINE) if (m := shape.fullmatch(l)))


def _foot(text: str, shape) -> dict:
    """{document: (count, *the rest of the line)} for the foot's lines of one shape; a document with two lines of a shape fails here."""
    found = [shape.fullmatch(l) for l in text.split("## NOT IN THIS TEXT")[1].splitlines()]
    out = {m.group(2): (int(m.group(1)), *m.groups()[2:]) for m in found if m}
    assert len(out) == sum(1 for m in found if m)
    return out


def test_g_one_the_text_writes_no_marked_claim_as_a_line_and_names_their_count_by_document_at_the_foot(world, marked, text_of_all):
    store, dirs, root = world
    kept = research_home.kept(store)
    out = text_of_all
    text = out["text"]
    assert not any(f"[c:{c.split(':', 1)[1]} |" in text for c in kept)
    assert set(out["kept_in_the_one_file"]) == set(kept) and len(out["included"]) + len(out["not_reached"]) == store.counts()["nodes"]["Claim"]
    one_file, test_day = _foot(text, ONE_FILE_LINE), _foot(text, TEST_DAY_LINE)
    assert one_file == {} and "the result is read in the one file" not in text            # nothing is said to be a result left out
    assert _counted_out(text) == len(kept)                                                # every claim kept out is counted, once
    stays = [x["claim"] for x in marked["d"]["stays"]]
    for c in [*stays, "claim:289af0302c5e"]:                                              # every claim that stays, and a real measurement, is written as a line
        assert f"[c:{c.split(':', 1)[1]} |" in text, c


def test_the_foot_counts_the_claims_of_the_test_trade_day_apart_and_says_their_own_reason(world, marked, text_of_all):
    """Point 11: a claim kept out for naming trade day 2023-10-18 is not said to be a result read in the one file."""
    test = [m for m in marked["d"]["marks"] if m.get("kept_for") == "test_day"]
    lines = _foot(text_of_all["text"], TEST_DAY_LINE)
    assert test and len(lines) == len({m["document"] for m in test})
    assert {d: n for d, (n, _) in lines.items()} == {d: sum(1 for m in test if m["document"] == d) for d in lines}
    assert {why for _, why in lines.values()} == {research_home.TEST_DAY_WHY}
    print("foot:", "\n".join(l for l in text_of_all["text"].split("## NOT IN THIS TEXT")[1].splitlines() if "claims of" in l), sep="\n")


def test_g_one_a_text_for_a_task_that_reaches_marked_claims_holds_none_of_them_as_lines_and_names_their_count(world, marked):
    store, dirs, root = world
    kept = research_home.kept(store)
    for task in ("the dipole and the exhaustion line", "the decisions file of the thirty-eighth session", "paper runs", "trade day 2023-10-18, the test", "ROOT_GAMEPLAN_DECISIONS.md"):
        t = context.build(store, task, dirs=dirs)
        if t["kept_in_the_one_file"]:
            assert not any(f"[c:{c.split(':', 1)[1]} |" in t["text"] for c in kept)
            assert _foot(t["text"], ONE_FILE_LINE) == {}
            assert _counted_out(t["text"]) == len(t["kept_in_the_one_file"])
            return
    raise AssertionError("no one of these tasks reaches a marked claim in this graph")


def test_a_standing_mark_that_is_no_longer_due_is_counted_and_withdrawn_and_no_other(world, marked, tmp_path, capsys):
    """Reviewer 1000, point 7: the program only adds, so a mark it would no longer make stays until it is withdrawn. On a scratch copy of the marked graph (real
    marks of real claims). change: two more marks, on claim:289af0302c5e (a measurement that names no test day) and claim:b65c326f103f (names the day, holds no
    figure), each with the attrs a mark of the earlier program carried; neither is due."""
    store, dirs, root = world
    g = tmp_path / "graph"
    shutil.copytree(store.dir, g)
    s = GraphStore(root, graph_dir=g)
    home = marked["d"]["home"]["source"]
    stale = ["claim:289af0302c5e", "claim:b65c326f103f"]
    assert not set(stale) & {m["claim"] for m in marked["d"]["marks"]}
    s.write([], [link("MEMBER_OF", c, home, kept_in=research_home.KEPT_IN) for c in stale], written_by="code:tests")
    due_marks = {m["claim"] for m in marked["d"]["marks"]}
    assert set(research_home.kept(s)) == due_marks | set(stale)
    args = ["--data", str(root), "--graph-dir", str(g), *(["--platform", PLATFORM] if Path(PLATFORM).exists() else [])]
    line = "standing marks no longer due  "
    for verb in ("list", "mark"):
        assert research_home.main([*args, verb]) == 0
        assert [l.split(":")[0] for l in capsys.readouterr().out.splitlines() if l.startswith(line)] == [line + "2"], verb
    assert set(research_home.kept(GraphStore(root, graph_dir=g))) == due_marks | set(stale)      # listing and marking withdraw nothing
    assert research_home.main([*args, "withdraw"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert sorted(l.split()[1] for l in out if l.startswith("withdrawn ")) == stale and "2 marks withdrawn" in out
    after = GraphStore(root, graph_dir=g)
    assert set(research_home.kept(after)) == due_marks
    taken = [e for e in after.edges("MEMBER_OF", withdrawn=True) if e["src"] in stale and e["attrs"].get("withdrawn")]
    assert len(taken) == 2 and all(e["attrs"]["withdrawn_reason"] for e in taken)                # the line stays, marked withdrawn
    lines = after.counts()["edge_lines"]
    assert research_home.main([*args, "withdraw"]) == 0 and research_home.main([*args, "mark"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "0 marks withdrawn" in out and any(l.startswith(line + "0:") for l in out)
    assert GraphStore(root, graph_dir=g).counts()["edge_lines"] == lines


def test_every_command_of_the_docstring_is_one_the_program_accepts(monkeypatch):
    """Each command line of research_home's docstring, its placeholders taken as written and its brackets as given, is read by the program's own parser."""
    class Read(Exception):
        pass

    def stop(*a, **k):
        raise Read

    monkeypatch.setattr(research_home, "GraphStore", stop)
    lines = [l.strip() for l in research_home.__doc__.splitlines() if l.strip().startswith("python3 -m tools.kgraph.research_home")]
    assert len(lines) == 4
    for l in lines:
        command = re.split(r"\s{3,}", l)[0].replace("[", " ").replace("]", " ")          # what follows three spaces is a remark, not the command
        with pytest.raises(Read):
            research_home.main(command.split()[3:])


# ---- the one file's pieces for the readers: the tables (G-ONE, point 4) ----
def test_g_one_every_table_row_of_the_one_file_can_carry_a_quote_and_the_tables_are_cut_between_rows_with_their_heads_shown(world, tmp_path):
    store, dirs, root = world
    lines = (dirs["markets-data"] / research_home.HOME).read_text(encoding="utf-8").splitlines()
    rows = [(n, l) for n, l in enumerate(lines, 1) if l.startswith("|") and not re.fullmatch(r"\|[\s:\-|]+", l)]
    assert len(rows) > 600
    for n, l in rows:        # the loader's own test (six words as it counts them, the quote on its line word for word): every row passes
        c = {"line_start": n, "line_end": n, "quote": l, "text": "a row", "statement_kind": "measurement", "inference": False}
        assert extract.check_claim(c, lines, 1, len(lines)) is None, (n, l)
    from tools.kgraph import read_driver
    res = read_driver.plan_read(store, dirs, f"markets-data:{research_home.HOME}", 6000, tmp_path / "deal", None, 900, pieces_per_reader=3)
    got = [(p["first"], p["last"]) for p in res["pieces"]]
    assert got[0][0] == 1 and got[-1][1] == len(lines) and all(got[i][1] + 1 == got[i + 1][0] for i in range(len(got) - 1))     # no line lost, none twice
    assert max(sum(len(lines[i - 1].encode()) + 1 for i in range(a, b + 1)) for a, b in got) < 12000                         # no table is one piece of 36,000 bytes
    inside = [(a, b) for a, b in got if a > 1 and lines[a - 1].startswith("|") and lines[a - 2].startswith("|")]
    assert inside                                                                                                           # pieces that begin inside a table
    for a, b in inside:
        brief = next(Path(p["brief"]) for p in res["pieces"] if p["first"] == a).read_text(encoding="utf-8")
        shown = [l for l in brief.splitlines() if "| [shown] " in l]
        assert any(l.endswith(lines[a - 1 - 1 - 0][:0] + "|---|---:|---:|---:|") or "|---" in l for l in shown) and "begins inside a table" in brief
    assert not [l for a, b in got for l in (lines[a - 1],) if re.fullmatch(r"\|[\s:\-|]+", l)]                                # no piece begins on a table's rule line


# ---- separated section: cases the real record does not hold today, each a real record with exactly the named thing changed ----
def test_a_count_written_after_the_test_day_is_no_date(now):
    """change: a real claim that names the day and holds no figure (claim:279bf1bed1f4) with a count put after its words, in the shapes a list of trade days
    could swallow: a smaller number after the 18th, a colon after "lines", a number after "tickets:"; nothing else is changed."""
    store, dirs, root = now
    words = _words({c["id"]: c["attrs"] for c in store.nodes("Claim")}["claim:279bf1bed1f4"])
    plain = research_home.holds_figure(words)
    lost = [added for added in (" Oct 18, 3 in all.", " Oct 18, 17 trades.", " Oct 3, 17 ticks.", " Table 4 count in lines: 5.", " In lines: 12, 14.", " tickets: 7.")
            if not research_home.holds_figure(words + added)]
    assert (plain, lost) == (False, [])


def test_the_test_day_written_with_th_names_it(now):
    """change: a real claim that names no day and holds no figure (claim:d6bd67f190d7) with the day put after its words as "Oct 18th" and "October 18th" (no claim
    of the graph writes it so today), alone and at the end of a list; nothing else is changed."""
    store, dirs, root = now
    words = _words({c["id"]: c["attrs"] for c in store.nodes("Claim")}["claim:d6bd67f190d7"])
    assert not research_home.TEST_DAY.search(words)
    added = (" On Oct 18th.", " On October 18th.", " On Oct 2, 3, 17 and 18th.")
    assert [a for a in added if not research_home.TEST_DAY.search(words + a) or research_home.holds_figure(words + a)] == []


@pytest.mark.parametrize("error", [RuntimeError, UnicodeDecodeError])
def test_a_source_git_cannot_give_is_counted_unread(world, monkeypatch, error):
    """change: git_text raises for one real document (EVIDENCE.md of strategy-20261123-claude), as it does for a file git does not hold and for one that is not
    text; nothing else is changed."""
    store, dirs, root = world
    path = f"{WORK}/strategy-20261123-claude/EVIDENCE.md"
    real = research_home.git_text
    before = research_home.due(store, dirs)["unread"]

    def refuses(repo_dir, commit, p):
        if p == path:
            raise error(*(("change: not readable",) if error is RuntimeError else ("utf-8", b"x", 0, 1, "change: not text")))
        return real(repo_dir, commit, p)

    monkeypatch.setattr(research_home, "git_text", refuses)
    d = research_home.due(store, dirs)
    n = sum(1 for c in store.nodes("Claim") if c["attrs"].get("source") == f"src:markets-data:{path}" and not (CHECK_FORMS.search(_words(c["attrs"])) and research_home.holds_figure(_words(c["attrs"]))) and c["id"] not in research_home.LISTED)
    assert n and d["unread"] == before + n


# ---- holds a figure ----
NOT_COUNTED = {          # real claims whose only digits are of the one kind: they hold no figure
    "a date": "claim:0980e702e5ac", "a year": "claim:f30332b171d4", "a day written as an ordinal": "claim:b65c326f103f",
    "the trade day's boundary": "claim:5b8e632b0985", "a run number of an agent": "claim:364022b0c99e", "a ticket number": "claim:a824db873e4e",
    "a line, table or item number": "claim:d6bd67f190d7", "a commit id": "claim:046c12b8caa7", "a name that holds digits": "claim:d479253a272f",
    "nothing but trade days, in a table's head": "claim:d0b94fec1063", "a result written only in words": "claim:e1f9d339ff83"}
COUNTED = {"one-digit counts": "claim:802906dde33e", "a time of day that is no boundary": "claim:7de5715308e6", "figures in a table's row": "claim:c7b0d7a75c8b",
           "a run of figures with thousands commas": "claim:289af0302c5e",
           "counts of lines, written after a table's number: no line reference": "claim:00056b2cf506"}


def test_holds_a_figure_is_told_from_real_claims_of_each_kind(now):
    """A date, a run number, a ticket number, a line number and a commit id are not figures of the day (nor the other kinds listed); every other digit is."""
    store, dirs, root = now
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    # the answers are taken first, so a failure names the kind and the id and prints none of a claim's words
    wrong = [(kind, cid) for kind, cid in NOT_COUNTED.items() if research_home.holds_figure(_words(claims[cid]))]
    wrong += [(kind, cid) for kind, cid in COUNTED.items() if not research_home.holds_figure(_words(claims[cid]))]
    assert wrong == []


# ---- point 8: a claim that names trade day 2023-10-18, the test, is kept out of a text under its own reason. No file of that trade day is opened; no
# claim's words are printed here. ----
TEST_DAY_WRITTEN = re.compile(r"2023-10-18|20231018|\bOct(?:ober)? 18\b")          # the forms the counts of table heads were made with


def _names_test_day(a: dict) -> bool:
    return bool(TEST_DAY_WRITTEN.search((a.get("text") or "") + " \n " + (a.get("quote") or "")))


def test_a_claim_kept_out_is_marked_under_the_true_reason(world):
    store, dirs, root = world
    d = research_home.due(store, dirs)
    why = ("it names trade day 2023-10-18, the test, and may carry a figure of it; such a figure is not copied into the one file and stays unseen until Greg "
           "says; reachable by its id")
    assert d["marks"] and {(m["kept_for"], m["kept_why"]) for m in d["marks"] if m["kept_for"] != "test_day_listed"} == {("test_day", why)}
    assert not any("owed" in x or "figures_not_found" in x for k in ("marks", "stays") for x in d[k])


def test_the_marks_of_the_test_trade_day_say_so_on_their_links_in_the_list_and_in_both_printouts(world, marked, monkeypatch, capsys):
    store, dirs, root = world
    d = marked["d"]
    test = {m["claim"] for m in d["marks"] if m.get("kept_for") == "test_day"}
    assert test and {c for c, a in research_home.kept(store).items() if a.get("kept_for") == "test_day"} == test
    lines = [json.loads(l) for l in marked["files"][0].read_text(encoding="utf-8").splitlines()]
    assert [x["claim"] for x in lines if x.get("kept_for")] == [m["claim"] for m in d["marks"]]
    assert [x["claim"] for x in lines if x.get("kept_for") == "test_day"] == [m["claim"] for m in d["marks"] if m["claim"] in test]
    assert marked["r"]["test_day"] == len(d["marks"]) and marked["r"]["by_list"] == len(d["marks"]) - len(test)
    monkeypatch.setattr(research_home, "due", lambda *a: d)
    monkeypatch.setattr(research_home, "mark", lambda *a: marked["r"])
    for verb in ("list", "mark"):
        assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), verb]) == 0
        out = capsys.readouterr().out.splitlines()
        n_listed = sum(m["kept_for"] == "test_day_listed" for m in d["marks"])
        assert sum(1 for l in out if l.startswith(f"trade day 2023-10-18  {len(d['marks'])} claims are kept out of a session's text ({n_listed} of them by the list by id)")
                   and f"; {len(d['stays'])} name it and hold no figure" in l) == 1, verb


# ---- point 9: the mark holds nothing back from paper trading: it is read only where a session's text is built ----
MARK_NAMES = re.compile(r"\bresearch_home\b|\bkept_in\b|\bKEPT_IN\b|\bkept_for\b|\bkept_why\b")
CONTEXT_CALL = re.compile(r"\bfrom tools\.kgraph import [^\n#]*\bcontext\b|\bfrom \. import [^\n#]*\bcontext\b|\bfrom (?:tools\.kgraph|\.)\.?context import\b|\btools\.kgraph\.context\b")


def _program_files(repo: Path) -> dict[str, str]:
    """Every Python file git tracks in a tree, its tests apart: {path: its words}."""
    names = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "*.py"], capture_output=True, text=True, check=True).stdout.split("\0")
    return {n: (repo / n).read_text(encoding="utf-8", errors="replace") for n in names
            if n and not n.startswith("tests/") and not Path(n).name.startswith("test_") and (repo / n).is_file()}


def test_the_mark_is_read_only_where_a_sessions_text_is_built_and_by_nothing_that_offers_to_a_decider():
    """A file that names the mark, reads MEMBER_OF links or calls the text builder is named here; a new one fails this check until it is looked at and named."""
    code = _program_files(Path(__file__).resolve().parents[2])
    assert any(n.startswith("tools/decider/") for n in code) and "tools/kgraph/defend.py" in code
    assert {n for n, t in code.items() if MARK_NAMES.search(t)} == {
        "tools/kgraph/research_home.py",       # makes the mark
        "tools/kgraph/context.py",             # builds a session's text
        "tools/kgraph/grounding.py", "tools/kgraph/verify.py", "tools/swarm/reduce.py",    # print claim words: a marked claim is named by its id
        "tools/kgraph/platform_scope.py", "tools/kgraph/resolve.py", "tools/kgraph/read_driver.py",    # the same
        "tools/kgraph/defend.py", "tools/swarm/refute.py",                                             # the same
        "tools/decider/falsifier_checks.py"}                   # copies falsifier words into a checks file after a trial: not for a marked claim; offers nothing
    assert {n for n, t in code.items() if re.search(r"\bMEMBER_OF\b", t)} == {
        "tools/kgraph/research_home.py", "tools/kgraph/schema.py",      # makes the mark; names the link type
        "tools/kgraph/ingest_det.py",                                  # writes a manifest's own links, reads none
        "tools/kgraph/platform_scope.py", "tools/kgraph/store.py"}       # read the links to the platform-scope node only
    reads = [l.strip() for n in ("tools/kgraph/platform_scope.py", "tools/kgraph/store.py") for l in code[n].splitlines() if 'edges("MEMBER_OF")' in l]
    assert len(reads) == 2 and all("SCOPE_ID" in l or "in scopes" in l for l in reads)
    assert {n for n, t in code.items() if CONTEXT_CALL.search(t) and n != "tools/kgraph/context.py"} == {
        "tools/ratchet/proposer.py", "tools/ratchet/file_proposer.py",      # build a text for the proposer of a change
        "tools/token_test/trigger.py"}                                      # builds a text for the token test
    if Path(PLATFORM).exists():
        assert not [n for n, t in _program_files(Path(PLATFORM)).items() if MARK_NAMES.search(t) or re.search(r"\bMEMBER_OF\b", t)]


# ---- reviewer run 1016: every other place that prints a claim's words asks the mark: a marked claim is named by its id and its words are not given ----
KEPT_OUT = "kept out of a session's text; reachable by its id"


def _mark_for_the_check(monkeypatch, store, *ids):
    """change: kept() also answers these real claims with a mark's two fields (the real graph has no such claim marked); nothing else is changed."""
    real = research_home.kept(store)
    monkeypatch.setattr(research_home, "kept", lambda s: {**real, **{i: {"kept_for": "test_day", "kept_why": "change: marked for the check"} for i in ids}})


NOT_SEARCHED = "marked claims are not searched (kept out of a session's text; reachable by id)"


def _another_digit(text: str) -> str:
    """change: the last digit of the sentence made another digit; nothing else is changed. It is an input of the check, never data."""
    i = max(m.start() for m in re.finditer(r"\d", text))
    return text[:i] + str((int(text[i]) + 1) % 10) + text[i + 1:]


def test_the_check_of_a_sentence_answers_as_if_no_marked_claim_were_there(world, marked, monkeypatch):
    """Reviewer run 1026: counting a marked claim let the decision tell its figure (the same sentence with a digit changed got another answer). Each sentence,
    as written and with a digit changed, is answered exactly as on the same graph with the marked claims taken out; every answer carries the same plain line."""
    store, dirs, root = world
    kept_out = research_home.kept(store)
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    own = [claims[c]["text"] for c in sorted(kept_out) if re.search(r"\d", claims[c]["text"])][:6]
    sentences = own + [_another_digit(t) for t in own]
    got = [grounding.check_text(store, t, dirs) for t in sentences]
    nodes = store.nodes
    monkeypatch.setattr(store, "nodes", lambda t=None: [n for n in nodes(t) if n["id"] not in kept_out])   # change: the marked claims are taken out
    monkeypatch.setattr(research_home, "kept", lambda s: {})
    without = [grounding.check_text(store, t, dirs) for t in sentences]
    assert len(own) == 6 and [i for i, (x, y) in enumerate(zip(got, without)) if x != y] == []
    assert [i for i, x in enumerate(got) if x["what_was_observed"].count(NOT_SEARCHED) != 1] == []
    assert [i for i, x in enumerate(got) if set(c["claim"] for c in x["supporting_candidates"]) & set(kept_out)] == []


def test_the_list_of_registered_claims_names_a_marked_one_by_id_and_gives_none_of_its_words(live, monkeypatch):
    store, dirs, root = live
    one = sorted((c for c in store.nodes("Claim") if c["attrs"].get("registration") == defend.REGISTRATION), key=lambda n: n["id"])[0]
    before = verify.registered_lines(store)
    place = {"attrs": {"confidence": None, "quote": "change: his words", "path": "change: a file", "line_start": "change: first", "line_end": "change: last",
                       "reviewer": "change: reviewer"}}
    monkeypatch.setattr(verify, "newest_disposition", lambda s, c: place if c == one["id"] else None)   # change: a disposition is put on that one claim (the graph has none)
    _mark_for_the_check(monkeypatch, store, one["id"])
    after = verify.registered_lines(store)
    mine = [l for l in after if l.startswith(f"- {one['id']} ")]
    words = " ".join(one["attrs"]["exact_claim"].split())
    assert len(mine) == 1 and KEPT_OUT in mine[0] and words not in mine[0] and "change: his words" not in mine[0] and "change: a file" in mine[0]
    assert [l for l in after if l != mine[0]] == [l for l in before if not l.startswith(f"- {one['id']} ")]


@pytest.mark.parametrize("which", ["the claim that contradicts", "the claim contradicted"])
def test_the_open_conflicts_name_a_marked_claim_by_id_and_give_none_of_its_words(live, monkeypatch, which):
    store, dirs, root = live
    a, b = sorted((c for c in store.nodes("Claim") if c["attrs"].get("registration") == defend.REGISTRATION), key=lambda n: n["id"])[:2]
    falsifier = b["attrs"]["falsifiers"][0]
    edge = {"id": "change: a link", "src": a["id"], "dst": b["id"], "attrs": {"claim_revision": b["rev"], "check": "change: a check", "falsifier": falsifier}}
    edges = store.edges
    monkeypatch.setattr(store, "edges", lambda t=None: [edge] if t == "CONTRADICTS" else edges(t))   # change: one link and one waiting reading between two real claims
    monkeypatch.setattr(verify, "waiting", lambda s: [{"check": "change: a check", "claim": b["id"], "claim_revision": b["rev"],
                                                       "observation": {"event": "change: an event", "observed_at": {"quote": "change: observed words"}}}])
    said, quoted = " ".join(a["attrs"]["text"].split()), " ".join(str(falsifier).split())
    out = "\n".join(verify.conflicts_lines(store))
    assert said in out and quoted in out and "change: observed words" in out
    _mark_for_the_check(monkeypatch, store, (a if which == "the claim that contradicts" else b)["id"])
    out = "\n".join(verify.conflicts_lines(store))
    assert KEPT_OUT in out and a["id"] in out and b["id"] in out
    if which == "the claim that contradicts":
        assert said not in out and "change: observed words" in out
    else:
        assert said in out and quoted not in out and "change: observed words" not in out and "change: an event" not in out


# ---- reviewer run 1026, heading 3: the other places that print a claim's words ----
def _words_of(a: dict) -> str:
    return " ".join(str(a["text"]).split())


def test_the_evaluators_brief_names_a_marked_claim_by_id_and_gives_none_of_its_words(live, monkeypatch):
    store, dirs, root = live
    before = platform_scope.brief(store).split("\n")
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    line = [l for l in before if l.startswith("claim:") and len(_words_of(claims[l.split(" | ")[0]]).split()) > 6][0]
    cid = line.split(" | ")[0]
    assert _words_of(claims[cid]) in line
    _mark_for_the_check(monkeypatch, store, cid)
    after = platform_scope.brief(store).split("\n")
    mine = [l for l in after if l.startswith(cid + " | ")]
    assert len(mine) == 1 and KEPT_OUT in mine[0] and _words_of(claims[cid]) not in mine[0]
    assert [l for l in after if not l.startswith(cid + " | ")] == [l for l in before if not l.startswith(cid + " | ")]


def test_the_list_of_platform_ties_names_a_marked_claim_by_id_and_gives_none_of_its_words(live, monkeypatch, capsys):
    store, dirs, root = live
    cid = sorted(i for i in platform_scope.ties(store) if store.node(i)["type"] == "Claim")[0]
    args = ["--data", str(root), "--graph-dir", str(store.dir), "list"]
    words = store.node(cid)["attrs"]["text"]
    platform_scope.main(args)
    assert [l for l in capsys.readouterr().out.split("\n") if l.startswith(cid + " | ") and words.split("\n")[0] in l]
    _mark_for_the_check(monkeypatch, store, cid)
    platform_scope.main(args)
    mine = [l for l in capsys.readouterr().out.split("\n") if l.startswith(cid + " | ")]
    assert len(mine) == 1 and KEPT_OUT in mine[0] and words.split("\n")[0] not in mine[0]


def test_the_name_candidates_name_a_marked_example_claim_by_id_and_give_none_of_its_words(live, monkeypatch):
    store, dirs, root = live
    before = resolve.candidates(store)
    first: dict[str, str] = {}
    for e in store.edges("MENTIONS"):
        first.setdefault(e["dst"], e["src"])
    rows = [l for l in before.split("\n") if l.split(" | ")[0] in first]
    cid = [first[l.split(" | ")[0]] for l in rows if len(store.node(first[l.split(" | ")[0]])["attrs"]["text"].split()) > 6][0]
    words = store.node(cid)["attrs"]["text"]
    assert words in before
    _mark_for_the_check(monkeypatch, store, cid)
    after = resolve.candidates(store)
    assert words not in after and f"{cid}: {KEPT_OUT}" in after


def test_a_quote_found_in_several_places_is_not_given_for_a_marked_claim(live, monkeypatch):
    store, dirs, root = live
    c = [c for c in sorted(store.nodes("Claim"), key=lambda n: n["id"]) if c["attrs"].get("source") and len((c["attrs"].get("quote") or "").split()) > 6][0]
    quote = c["attrs"]["quote"]
    lines = quote.split("\n") * 2          # change: the document is the claim's own quoted words written twice, at another commit

    def printed() -> str:
        mine = [q for q in read_driver._located_detail(store, c["attrs"]["source"], "change: another commit", lines)[2] if q["claim"] == c["id"]]
        assert len(mine) == 1
        rows = read_driver._disposition_rows([{"repo": "change: a repo", "path": "change: a path", "left_out": [], "several_places": mine}], [], [])
        return read_driver._several_line("change: a document", mine[0]) + "\n" + json.dumps(rows, ensure_ascii=False)

    assert quote.split("\n")[0] in printed()
    _mark_for_the_check(monkeypatch, store, c["id"])
    out = printed()
    assert c["id"] in out and KEPT_OUT in out and quote.split("\n")[0] not in out


def test_the_falsifiers_not_checked_of_a_marked_claim_are_not_given(live, monkeypatch):
    store, dirs, root = live
    before = verify.unchecked(store)
    cid = before[0].split("  ")[0]
    words = store.node(cid)["attrs"]["falsifiers"][0]["observation"]
    mine = [l for l in before if l.startswith(cid + "  ")]
    _mark_for_the_check(monkeypatch, store, cid)
    after = verify.unchecked(store)
    now_ = [l for l in after if l.startswith(cid + "  ")]
    assert words in "\n".join(mine) and len(now_) == len(mine) and all(KEPT_OUT in l for l in now_) and words not in "\n".join(now_)
    assert [l for l in after if l not in now_] == [l for l in before if l not in mine]


# ---- reviewer run 1026: a place that reads a claim's words is held against this list, so a new one fails here until it is looked at ----
TOOL_FOLDERS = ("kgraph", "swarm", "decider", "ratchet", "token_test")
WORD_KEYS = {"text", "quote", "what_was_observed", "exact_claim", "hypothesis", "observation"}
ASKS = """kgraph/context.py:build.line kgraph/defend.py:brief kgraph/defend.py:show kgraph/defend.py:undefended kgraph/grounding.py:check_text
kgraph/platform_scope.py:brief kgraph/platform_scope.py:main kgraph/read_driver.py:_located_detail kgraph/resolve.py:candidates
kgraph/verify.py:unchecked kgraph/verify.py:conflicts_lines kgraph/verify.py:registered_lines swarm/reduce.py:synthesis.words
kgraph/verify.py:_check kgraph/verify.py:_disposition decider/falsifier_checks.py:build
swarm/refute.py:build_refute_brief_parts swarm/refute.py:_one_check"""
MAKES_THE_MARK = "kgraph/research_home.py:due"
FED = "kgraph/read_driver.py:_disposition_rows kgraph/read_driver.py:_several_line"          # given what _located_detail made, which asks
BY_ID = "kgraph/grounding.py:_result kgraph/grounding.py:_quote_now kgraph/grounding.py:record"      # the one claim asked for by its id
GIVES_NO_SESSION_A_STORED_CLAIMS_WORDS = {
    "a claim being loaded or written is checked or stored; nothing of it is printed": """kgraph/extract.py:_same_claim kgraph/extract.py:check_claim
        kgraph/extract.py:retry_claim kgraph/extract.py:marks_for kgraph/extract.py:take kgraph/extract.py:load_result kgraph/defend.py:_falsifiers
        kgraph/defend.py:_ground kgraph/defend.py:_register swarm/reduce.py:prepare_claim swarm/reduce.py:claim_nodes""",
    "words are matched or counted and none is printed": "kgraph/platform_scope.py:_due kgraph/rule_ties.py:place_claims kgraph/rule_ties.py:cited_claims "
                                                        "kgraph/ingest_decisions.py:_claims_for",
    "figures of an Evaluation, written only beside a claim line the text holds (a marked claim has none)": "kgraph/context.py:build._figures",
    "a claim node or its stored revision handed back to a function of the tools, whose own reads this walk sees":
        "kgraph/defend.py:_registered kgraph/verify.py:_rev_line",
    "a node of another kind handed back or written whole (an artifact, a dipole event, a node being validated)":
        "kgraph/ingest_artifacts.py:_node kgraph/schema.py:check_node swarm/layers.py:event_layers swarm/reduce.py:event_context",
    "not a claim's words (a packet line, a price quote, a model's or a transcript's text, a proposal)": """kgraph/packet.py:leakage_check
        kgraph/packet.py:main kgraph/run_record.py:figures_of kgraph/signal_packet.py:_fact_name kgraph/signal_packet.py:build
        kgraph/signal_packet.py:build.fill kgraph/signal_packet.py:build.fill_state_layers kgraph/signal_packet.py:render
        kgraph/signal_packet.py:plane_leak kgraph/signal_packet.py:leakage_check kgraph/signal_packet.py:main swarm/model.py:call swarm/run.py:_tokens_of
        swarm/run.py:_parse decider/closing_options.py:_carried_signal decider/closing_options.py:_parse_of decider/closing_options.py:_decide
        decider/programs/decider_v1.py:_decide
        decider/programs/decider_v2.py:_decide decider/programs/decider_v2.py:_exhaustion_now decider/programs/decider_v2.py:_dipole_now
        decider/programs/decider_v2.py:_exhaustion_before decider/programs/decider_v2.py:_book_size decider/research_cases.py:day_lines
        decider/research_exhaustion_hold.py:run decider/research_sheet.py:result_columns decider/research_sheet.py:run decider/row_deciders.py:three_counts
        decider/serve.py:make_brief ratchet/file_proposer.py:brief ratchet/file_proposer.py:__call__ ratchet/loop.py:run_loop ratchet/proposer.py:brief
        ratchet/proposer.py:__call__ token_test/baseline.py:load_output token_test/replay.py:_flat_text token_test/trigger.py:build_task
        decider/programs/decider_take_where_readable.py:decide""",
    # Job D's run record (2026-12-26): an option's fixed text is its label, the columns it reads, its kind, its saying and its picking
    # (`row_deciders.FIXED_KEYS`), made in code by the options register and written once a run; no node of the graph is read there.
    "not a claim's words: the fixed text of an option in a run's own record (its label, its columns, its kind, its saying, its picking)":
        "decider/row_deciders.py:read_texts decider/row_deciders.py:join_entry",
}


CLAIM_GETTERS = {"node", "nodes", "history", "_registered", "_rev_line", "claim_node"}
PRINTERS = {"dumps", "dump", "str", "repr", "print", "pformat", "write", "write_text", "format", "join", "_emit", "_out", "_print", "emit", "_say", "_dump", "_json"}


def _from_graph(e) -> bool:
    if not isinstance(e, ast.Call):
        return False
    name = getattr(e.func, "attr", None) or getattr(e.func, "id", "")
    other_kind = name == "nodes" and e.args and isinstance(e.args[0], ast.Constant) and e.args[0].value != "Claim"
    return name in CLAIM_GETTERS and not other_kind


def _whole_nodes(function) -> bool:
    """True where the function hands back, prints or writes a node of the graph whole: a node (or its attrs, or its list of falsifiers) that came from a
    getter of the graph, or that arrived in a parameter named claim or node."""
    names = {a.arg for a in function.args.args if a.arg in ("claim", "node", "claim_node")}
    for n in ast.walk(function):
        if isinstance(n, ast.Assign) and _from_graph(n.value):
            names |= {t.id for t in n.targets if isinstance(t, ast.Name)}
        if isinstance(n, (ast.For, ast.comprehension)) and any(_from_graph(x) for x in ast.walk(n.iter)):
            names |= {t.id for t in ast.walk(n.target) if isinstance(t, ast.Name)}

    def whole(e) -> bool:
        if isinstance(e, ast.Name):
            return e.id in names
        if _from_graph(e):
            return True
        if isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant):
            return e.slice.value == "falsifiers" or (e.slice.value == "attrs" and whole(e.value))
        if isinstance(e, (ast.List, ast.Tuple)):
            return any(map(whole, e.elts))
        if isinstance(e, (ast.Dict, ast.BoolOp)):
            return any(map(whole, e.values))
        if isinstance(e, ast.IfExp):
            return whole(e.body) or whole(e.orelse)
        if isinstance(e, (ast.ListComp, ast.GeneratorExp)):
            return whole(e.elt)
        if isinstance(e, ast.Call) and getattr(e.func, "id", "") in ("dict", "list", "sorted"):
            return any(map(whole, e.args))
        return False

    for n in ast.walk(function):
        out = []
        if isinstance(n, ast.Call) and (getattr(n.func, "attr", None) or getattr(n.func, "id", "")) in PRINTERS:
            out = n.args
        elif isinstance(n, ast.FormattedValue):
            out = [n.value]
        elif isinstance(n, (ast.Return, ast.Yield)) and n.value is not None:
            out = [n.value]
        if any(map(whole, out)):
            return True
    return False


def _word_reads(tools: Path) -> dict[str, str]:
    """{"folder/file.py:function": the source of its outermost function} for every read, by a constant key of WORD_KEYS, and for every function that hands back, prints or writes a node
    whole, in the tool folders."""
    found: dict[str, str] = {}
    for folder in TOOL_FOLDERS:
        for path in sorted((tools / folder).rglob("*.py")):
            if path.name.startswith("test_"):
                continue
            source = path.read_text(encoding="utf-8")

            def walk(node, name, outer):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name, outer = node.name if not name else f"{name}.{node.name}", outer or node
                key = None
                if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) and isinstance(node.slice, ast.Constant):
                    key = node.slice.value
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args \
                        and isinstance(node.args[0], ast.Constant):
                    key = node.args[0].value
                is_whole = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _whole_nodes(node)
                if (isinstance(key, str) and key in WORD_KEYS) or is_whole:
                    found[f"{path.relative_to(tools).as_posix()}:{name or '<module>'}"] = ast.get_source_segment(source, outer or node) or ""
                for child in ast.iter_child_nodes(node):
                    walk(child, name, outer)

            walk(ast.parse(source), "", None)
    return found


def test_every_place_that_reads_a_claims_words_is_on_the_list_and_those_that_print_them_ask_the_mark():
    found = _word_reads(Path(__file__).resolve().parents[2] / "tools")
    groups = [ASKS, MAKES_THE_MARK, FED, BY_ID, *GIVES_NO_SESSION_A_STORED_CLAIMS_WORDS.values()]
    listed = [n for g in groups for n in g.split()]
    assert len(listed) == len(set(listed))
    assert sorted(set(found) - set(listed)) == [] and sorted(set(listed) - set(found)) == []          # a new place, or one that is gone
    assert [n for n in ASKS.split() if not re.search(r"\bkept_out\b|research_home\.(kept\b|KEPT_OUT)", found[n])] == []


def test_the_walk_finds_a_new_printer(tmp_path):
    for folder in TOOL_FOLDERS:
        (tmp_path / folder).mkdir()
    (tmp_path / "swarm" / "new_printer.py").write_text("def say(claim):\n    print(claim['attrs']['text'])\n", encoding="utf-8")   # change: one new printer
    assert list(_word_reads(tmp_path)) == ["swarm/new_printer.py:say"]
    whole = {"dumped": "def dumped(store, x):\n    print(json.dumps(store.node(x)))\n",                    # change: a node printed whole, four ways
             "in_a_text": "def in_a_text(claim):\n    return f'the claim is {claim}'\n",
             "looped": "def looped(store):\n    for c in store.nodes('Claim'):\n        out.write(str(c['attrs']))\n",
             "handed": "def handed(store, x):\n    c = store.node(x)\n    return c\n",
             "another_kind": "def another_kind(store):\n    return [a for a in store.nodes('AgentRun')]\n"}
    (tmp_path / "swarm" / "new_printer.py").write_text("".join(whole.values()), encoding="utf-8")
    assert sorted(_word_reads(tmp_path)) == sorted(f"swarm/new_printer.py:{n}" for n in whole if n != "another_kind")


def test_a_reason_the_foot_does_not_know_is_still_counted_with_its_own_words(world, marked, monkeypatch):
    """change: kept() answers one real mark's claim with kept_for and kept_why changed to values the foot does not know; nothing else is changed."""
    store, dirs, root = world
    real = research_home.kept(store)
    one = sorted(c for c, a in real.items() if a["kept_for"] == "test_day")[0]
    monkeypatch.setattr(research_home, "kept", lambda s: {**real, one: {**real[one], "kept_for": "change: another", "kept_why": "change: its own words"}})
    out = context.build(store, None, dirs=dirs)
    foot = out["text"].split("## NOT IN THIS TEXT")[1].splitlines()
    mine = [l for l in foot if "change: its own words" in l]
    assert len(mine) == 1 and re.fullmatch(r"- 1 claims of .+ are kept out of this text \(change: another\): change: its own words\.", mine[0])
    assert _foot(out["text"], ONE_FILE_LINE) == {}
    assert _counted_out(out["text"]) + 1 == len(out["kept_in_the_one_file"]) == len(real)


# ---- point 12: the claims that name the test trade day and stay in a text are counted, not changed; none of their words or figures is printed ----
ROW = re.compile(r"(claim:[0-9a-z-]+) \| (\w+) \| (src:[^|]+:\d+|no source) \| named by: (own words|table head) \| number words: (yes|no)")
COUNT = re.compile(r"(\d+ claims name trade day 2023-10-18 and hold no figure: they stay in a text|table head not readable here  \d+ claims.*|by (named by|kind|number words|source document)  .+: \d+)")


def test_the_claims_naming_the_test_day_that_stay_in_a_text_are_printed_a_line_each_with_no_word_or_figure_of_theirs(world, capsys):
    store, dirs, root = world
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    d = research_home.due(store, dirs)
    want = {x["claim"] for x in d["stays"]}
    before = store.counts()
    platform = ["--platform", PLATFORM] if Path(PLATFORM).exists() else []
    assert research_home.main(["--data", str(root), "--graph-dir", str(store.dir), *platform, "test-day"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert store.counts() == before
    rows = [ROW.fullmatch(l) for l in out if l.startswith("claim:")]
    assert want and all(rows) and sorted(m.group(1) for m in rows) == sorted(want)
    assert all(COUNT.fullmatch(l) for l in out if not l.startswith("claim:"))             # nothing else is printed: no text, no quote
    assert f"{len(want)} claims name trade day 2023-10-18 and hold no figure: they stay in a text" in out
    words = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|hundred|thousand)\b", re.I)
    for m in rows:
        a = claims[m.group(1)]
        assert m.group(2) == a["statement_kind"] and (m.group(3) == "no source") == (not a.get("source"))
        if m.group(5) == "no":
            assert not words.search(_words(a)), m.group(1)
    assert {m.group(1) for m in rows if m.group(5) == "yes"} >= {"claim:ec7b46a5b35f"}
    for i, name in ((2, "kind"), (4, "named by"), (5, "number words")):
        for v in {m.group(i) for m in rows}:
            assert f"by {name}  {v}: {sum(1 for m in rows if m.group(i) == v)}" in out
    print(*[l for l in out if l.startswith("by ") and not l.startswith("by source")], sep="\n")


# ---- point 14: a claim that is a row of a table whose head names the test trade day is a test-day claim. No word or figure of such a claim is printed ----
def test_a_row_of_a_table_whose_head_names_the_test_day_is_a_test_day_claim(now):
    store, dirs, root = now
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    seen, found = {}, {}
    for c, a in claims.items():
        if not _names_test_day(a) and _head_names_the_day(a, dirs, seen):
            found.setdefault(a["source"].rsplit("/", 1)[-1], set()).add(c)
    counts, handoff = {k: len(v) for k, v in found.items()}, "NEXT_SESSION_HANDOFF_20261118Q.md"
    assert counts == {"EVIDENCE_COUNTS.md": 47, "EVIDENCE.md": 4, handoff: 30}, counts
    d = research_home.due(store, dirs)
    marks = {m["claim"]: m for m in d["marks"]}
    stays = {x["claim"] for x in d["stays"]}
    for c in set().union(*found.values()):              # reached by the old rules or not (handoff Q was not): every one kept out, with a figure or without
        assert marks[c]["by"] == "table head" and c not in stays, c
    assert "claim:c4c1720c0c10" in marks and "claim:06563d3cfd8e" in marks


def test_the_18th_written_alone_names_the_test_day(now):
    """Reviewer 1000: "the 18th" stands for the test trade day in two claims of the graph (both `state`, neither reached by the old rules). Their words are not
    printed; they are asked about by id."""
    store, dirs, root = now
    claims = {c["id"]: c["attrs"] for c in store.nodes("Claim")}
    d = research_home.due(store, dirs)
    rows = {x["claim"] for x in d["marks"] + d["stays"]}
    for cid in ("claim:4305b714e447", "claim:b65c326f103f"):
        a = claims[cid]
        words = a.get("text", "") + " \n " + a.get("quote", "")
        assert not TEST_DAY_WRITTEN.search(words) and research_home.TEST_DAY.search(words) and cid in rows, cid
