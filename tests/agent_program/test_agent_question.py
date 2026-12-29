"""THE QUESTION PUT TO AN AGENT WHERE A LINE BEGINS (checks Q-1 to Q-6 and Q-9), on the REAL rows of a build day. No made-up
market number: every value held is a stored one or one the real-time ROOT made from the stored rows.

ONE walk of the trade day: the real-time feed over the wall (row files and book pictures only), the question program at every
tick, and beside it the walk's own `Day` built from the stored layers (a CHECK may; the two programs never do). What the cut
tape check (Q-7) and the sample check (Q-8) hold to is written to `$AQ_OUT`: the sha256 of every question's two writings and
the text of the last question at or before each cut.

The walk names a table-1 line by the stored table's key and the real-time ROOT by its own: `key-map.json` of the fiftieth
session's stack-trader run of the same trade day maps them. A value that cannot be matched is named and counted.

THE ANSWERS OF Q-9 ARE WRITTEN BY THIS CHECK from a question's own names. They are forms, not market data: no price or result
is made up, and nothing is laid.

    RESEARCH_DAY=20231003 AQ_OUT=<folder> python3 -m pytest tests/agent_program/test_agent_question.py -s
"""
import gzip
import json
import os
import re
import resource
import time
from pathlib import Path

import numpy as np
import pytest

from root import fitting_walk as FW
from root_real_time.door import MEMBERS
from tools.decider import agent_question as aq
from tools.decider import agent_sample as sample
from tools.decider import real_time_feed as rtf
from tools.decider import stack_trader as st
from .test_real_time_cut_tape import CUTS, DAY, ROWS, TRADE_DAY, cuts  # noqa: F401  (the cut check's own cuts)

WALL = Path(os.environ.get("AQ_WALL", "/home/user/out/s52/wall")) / DAY
OUT = Path(os.environ.get("AQ_OUT", "/home/user/out/r1125/outputs/q"))
DATA = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
STACKS = Path(os.environ.get("AQ_STACKS", DATA / "tasks/family-research-20261022/research-union-current/scratch-kept-s49-20261227/"
                             "main-session/first-paper-run/first-paper-run-stacks.json"))
KEY_MAP = DATA / f"paper-trading/the-stack-trader-on-the-real-time-root-trade-day-{DAY}-20261227/compare-facts/key-map.json"
QUESTIONS = {"20231003": 14565, "20231017": 13345}
LINE_COUNT = {"20231003": 30659, "20231017": 28593}


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


REPO = Path(__file__).resolve().parents[2]


class Held(list):
    """A list that holds `why` texts: no dump of a failing check prints what it holds."""

    def __repr__(self):
        return f"<held: {len(self)} items, not shown>"


def why_sentences(stacks: list) -> list:
    """Every `why` of the file, whole and by its sentences (held, never printed)."""
    out = set()
    for why, _ in stacks:
        out.add(why)
        out.update(s.strip() for s in re.split(r"(?<=[.!?])\s+", why) if s.strip())
    return Held(sorted(x for x in out if x))


def strings_of(v, into: set) -> None:
    if isinstance(v, str):
        into.add(v)
    elif isinstance(v, dict):
        into.update(v)
        for x in v.values():
            strings_of(x, into)
    elif isinstance(v, list):
        for x in v:
            strings_of(x, into)


def empty(v):
    """One word for an empty cell, however it is held."""
    return "empty" if v is None or (isinstance(v, str) and v in ("", "empty")) or (not isinstance(v, str) and v != v) else v


class Walk:
    """The walk's own readings of the stored layers, made once."""

    def __init__(self, stacks: list):
        self.D = D = FW.Day(DAY, ROWS, ROWS / "afterwards" / "swing-fitting")
        U = D.U
        self.kmap = {int(k): int(v) for k, v in json.loads(KEY_MAP.read_text()).items()}
        self.at = {(int(t), int(k)): n for n, (t, k) in enumerate(zip(U["table"], U["key"]))}
        keys = [(line, form, reading) for line in aq.LINES for form in aq.FORMS for reading in FW.READINGS]
        self.side = {k: FW.count_reading(U, D.K, D.C, D.Q, *k)["side"].copy() for k in keys}
        self.came = {k: FW.came_over(U, D.K, D.C, *k) for k in keys}
        self.above = {(line, s, t): FW.last_flip_at_or_above(U, D.C, line, s, t)
                      for line in aq.LINES for s in aq.STANDINGS for t in aq.TENTHS}
        self.layers = {(n, i): D.layer(layer, s["count"]) for n, s in enumerate(stacks) for i, layer in enumerate(s["layers"])}
        self.counts = {s["count"]: D.count(*s["count"])["with_it"] for s in stacks if s["count"]}
        # the walk's tables hold an origin word only for the ways that can hold one (`bq`, `x3q`): the others are empty on every line
        ten = sorted({p for s in stacks for p in s["out"] if p in FW.TEN})
        self.origin_word = {x: np.concatenate([D.S["T"][f"at_the_origin__{x}"], D.K["T"][f"at_the_origin__{x}"]])
                            for x in ten if f"at_the_origin__{x}" in D.S["T"]}
        assert {x for x in ten if x not in self.origin_word}.isdisjoint(st.ORIGIN_WAYS)

    def line(self, t: int, k: int):
        stored = self.kmap.get(k) if t == 1 else k
        return None if stored is None else self.at.get((t, stored))


def hold_state(W: Walk, content: dict, line: dict, n: int, bad: list) -> None:
    """Q-3: the question's own state against the walk's readings at this line."""
    state, sd, U, D = content["state"], int(line["side"]), W.D.U, W.D
    who = (line["table"], line["key"])
    for L in aq.LINES:
        for s in aq.STANDINGS:
            for t in aq.TENTHS:
                way = state["last_flip_at_or_above"][L][s][str(t)]
                got = FW.NONE_YET if way == FW.NONE_YET else FW.WITH if way == sd else FW.AGAINST
                if got != W.above[(L, s, t)][n]:
                    bad.append((who, "at or above", L, s, t, got, W.above[(L, s, t)][n]))
        count = state["count"][L]
        for form in aq.FORMS:
            for reading in FW.READINGS:
                name = "sign_after_the_last_call" if reading == FW.OURS else "last_side_kept_through_zero"
                got = 0 if count == FW.NONE_YET else count[name][form]
                if got != W.side[(L, form, reading)][n]:
                    bad.append((who, "count side", L, form, reading, got, int(W.side[(L, form, reading)][n])))
        flip = state["last_flip_to"][L][str(sd)]
        push = D.push(L)
        for s in aq.STANDINGS:
            got = None if flip == FW.NONE_YET else flip[s]
            if empty(got) != empty(push[s][n]):
                bad.append((who, "last flip to", L, s, got, float(push[s][n])))
        got = None if flip == FW.NONE_YET else flip["began_by"]
        if empty(got) != empty(push["began"][n]):
            bad.append((who, "began by", L, got, push["began"][n]))
    if line["table"] == 1:
        entry = [x for x in state["came_over_at_own_call"] if x["line"] == [1, line["key"]]]
        if len(entry) != 1 or "on_the_calls_of" not in entry[0]:
            bad.append((who, "came over: no entry of its own call"))
            return
        L = entry[0]["on_the_calls_of"]
        for form in aq.FORMS:
            for reading in FW.READINGS:
                if entry[0][reading][form] != bool(W.came[(L, form, reading)][n]):
                    bad.append((who, "came over", L, form, reading, entry[0][reading][form]))


def hold_stacks(W: Walk, content: dict, line: dict, n: int, stacks: list, held: list, bad: list, passing: list) -> None:
    """Q-4: every reading of every base stack on the line, passing or not, and the three flags beside `passes`."""
    U, D, who = W.D.U, W.D, (line["table"], line["key"])
    entries = [x for x in content["stacks"] if x["line"] == [line["table"], line["key"]]]
    if len(entries) != 1:
        bad.append((who, "stacks entry", len(entries)))
        return
    named = {x["stack"]: x for x in entries[0]["stacks"]}
    wanted = [i for i, s in enumerate(stacks) if line["kind"] in s["starts"]]
    if sorted(named) != wanted or str(U["kind"][n]) != line["kind"]:
        bad.append((who, "stacks named", sorted(named), wanted))
        return
    for i in wanted:
        s, got = stacks[i], named[i]
        readings, walk = got["readings"], []
        if s["count"]:
            walk.append((bool(W.counts[s["count"]][n]), int(W.side[s["count"]][n])))
        for j, layer in enumerate(s["layers"]):
            kind = layer[0]
            passes = bool(W.layers[(i, j)][n])
            if kind == "dipole":
                value = U["dipole"][n]
            elif kind == "push":
                value = D.push(layer[1])[layer[2]][n]
            elif kind == "brought":
                value = D.push(layer[1])["began"][n]
            elif kind == "member":
                value = D.members[layer[1]]["group"][n]
            elif kind == "last flip at or above":
                value = W.above[layer[1:4]][n]
            else:
                value = passes
            walk.append((passes, value))
        ours = [(r["passes"], empty(r["reading"])) for r in readings]
        theirs = [(p, empty(v)) for p, v in walk]
        if ours != theirs:
            bad.append((who, i, "readings", ours, [(p, str(v)) for p, v in theirs]))
        if got["passes"] != all(p for p, _ in walk):
            bad.append((who, i, "passes", got["passes"]))
        ten = [x for x in s["out"] if x in FW.TEN]
        flags = (bool(U["apart" if ten else "apart_free"][n]), bool(U["own0"][n] != U["own0"][n] or U["other0"][n] != U["other0"][n]),
                 any(str(W.origin_word[x][n]) != FW.E for x in ten if x in W.origin_word))
        if (got["apart"], got["quote_missing_at_the_origin"], got["closed_at_the_origin"]) != flags:
            bad.append((who, i, "flags", (got["apart"], got["quote_missing_at_the_origin"], got["closed_at_the_origin"]), flags))
        held[i] += 1
        passing[i] += got["passes"]


@pytest.fixture(scope="module")
def walked(cuts):
    began = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    loaded = Held(st.load_stacks(STACKS))
    stacks = [s for _, s in loaded]
    W = Walk(stacks)
    whys, strings = why_sentences(loaded), set()
    scratch = Path(os.environ.get("AQ_SCRATCH", OUT)) / f"walk-{DAY}"
    scratch.mkdir(parents=True, exist_ok=True)
    R = dict(questions=0, lines=0, handed_lines={}, asked_lines={}, unmatched=[], bad_state=[], bad_stacks=[], held=[0] * len(stacks),
             passing=[0] * len(stacks), closes_handed=[], closes_in=[], two_ways=[], fixed_first={}, fixed_last={}, texts_with_why=0,
             stacks=stacks, loaded=loaded, sample_content=None, whys=whys, strings=strings, words=set(), family_words=0,
             row_words=0, moved={}, later=None)
    for layout in aq.LAYOUTS:
        R["fixed_first"][layout] = aq.fixed_part(loaded, layout)
    cut_at = {what: last for what, (last, _) in cuts.items()}
    cut_text = {}
    walk = sample.Walker(WALL, TRADE_DAY, loaded, scratch)
    with gzip.open(OUT / f"q-{DAY}.jsonl.gz", "wt", encoding="utf8") as sink:
        for tick, out, content in walk:
            place = tick.position
            for row in out["stack-lines"]:
                R["handed_lines"].setdefault((row["table"], row["key"]), []).append(place)
            R["closes_handed"] += [(int(c["table"]), int(c["key"]), c["way"], int(c["close_position_on_tape"])) for c in out["stack-closes"]]
            for layer in ("stack-calls", "stack-closes"):       # one real row of each, to be handed at a later tick (B-10)
                if layer not in R["moved"] and out[layer]:
                    R["moved"][layer] = (place, dict(out[layer][0]))
            if content is None:
                continue
            number, R["questions"] = R["questions"], R["questions"] + 1
            texts = {layout: aq.write(content, layout)[0] for layout in aq.LAYOUTS}
            if any(aq.read(texts[layout], layout) != content for layout in aq.LAYOUTS):
                R["two_ways"].append(place)
            shas = [aq.sha(texts[layout]) for layout in aq.LAYOUTS]
            sink.write(json.dumps([place, *shas]) + "\n")
            for what, last in cut_at.items():
                if place <= last:
                    cut_text[what] = dict(position_on_tape=place, **texts)
            strings_of(content, strings)
            for line in content["lines"]:                       # every word a dipole or a member takes (A-2)
                R["words"].add(line["dipole_at_the_origin"])
                for name, v in line.items():
                    if name.startswith("m__") and isinstance(v, str):
                        R["words"].update(v.split("; ") if name == "m__other_kinds_at_this_print_side_and_bail_level" else [v])
                    elif name.startswith("m__") and v is None:
                        R["words"].add(None)
            if '"none yet"' in texts["named"]:
                R["words"].add("none yet")
            R["family_words"] += sum(isinstance(v, str) for _, families in json.loads(texts["tables"])["lines"] for v in families)
            R["row_words"] += texts["tables"].count('"=')
            if R["later"] is None and len(R["moved"]) == 2 and number > 2000:
                R["later"] = (tick, {layer: list(rows) for layer, rows in out.items()})
            if number % 500 == 0:
                R["texts_with_why"] += sum(1 for t in texts.values() for w in whys if w in t)
            R["closes_in"].append((place, [(c["table"], c["key"], c["way"], c["close_position_on_tape"]) for c in content["closes"]]))
            for line in content["lines"]:
                who = (line["table"], line["key"])
                R["lines"] += 1
                R["asked_lines"].setdefault(who, []).append((place, line["origin_position_on_tape"]))
                n = W.line(*who)
                if n is None:
                    R["unmatched"].append(who)
                    continue
                hold_state(W, content, line, n, R["bad_state"])
                hold_stacks(W, content, line, n, stacks, R["held"], R["bad_stacks"], R["passing"])
                if len(R["bad_state"]) > 50 or len(R["bad_stacks"]) > 50:
                    pytest.fail(f"the walk and the question differ: state {R['bad_state'][:3]} stacks {R['bad_stacks'][:3]}")
            if R["sample_content"] is None and len(content["lines"]) >= 2 and content["closes"] and number > 2000:
                R["sample_content"] = content
    for layout in aq.LAYOUTS:
        R["fixed_last"][layout] = aq.fixed_part(loaded, layout)
    R["closes_after_the_last"] = walk.closes_after_the_last_question
    (OUT / f"cut-texts-{DAY}.json").write_text(json.dumps(cut_text))
    R["outside_stacks_keys"] = (
        len([k for k in W.side if k not in {s["count"] for s in stacks}]),
        len([k for k in W.above if k not in {l[1:4] for s in stacks for l in s["layers"] if l[0] == "last flip at or above"}]))
    said(f"the walk: {R['questions']} questions, {R['lines']} lines, {time.monotonic() - began:.1f} s")
    return R


def test_q1_the_count(walked):
    R = walked
    assert R["questions"] == QUESTIONS[DAY]
    assert R["lines"] == LINE_COUNT[DAY] == len(R["handed_lines"])
    assert set(R["handed_lines"]) == set(R["asked_lines"])
    wrong = [k for k, v in R["asked_lines"].items() if len(v) != 1 or v[0][0] != v[0][1] or R["handed_lines"][k] != [v[0][0]]]
    assert not wrong, wrong[:5]
    said(f"(Q-1) {R['questions']} questions, {R['lines']} lines, each in exactly one question at its origin's place")


def test_q2_no_why(walked):
    R = walked
    assert len(R["loaded"]) == 86 and len(R["whys"]) >= 86, "there are not the 86 texts to look for"
    for layout in aq.LAYOUTS:
        assert not sum(1 for w in R["whys"] if w in R["fixed_first"][layout]), f"a why stands in the fixed part ({layout})"
    hit = [i for i, w in enumerate(R["whys"]) if any(w in s for s in R["strings"])]
    assert not hit, f"why sentences (by number) standing in a string of a question: {hit[:10]}"
    assert R["texts_with_why"] == 0
    said(f"(Q-2) {len(R['loaded'])} whys, {len(R['whys'])} texts (whole and sentences) in no fixed part and in none of "
         f"{len(R['strings'])} distinct strings of all the questions")


def test_q3_the_state_against_the_walk(walked):
    R = walked
    assert not R["unmatched"], (len(R["unmatched"]), R["unmatched"][:5])
    assert not R["bad_state"], R["bad_state"][:5]
    said(f"(Q-3) state held on {R['lines']} lines, 0 unmatched, 0 differences; keys no stack of the file uses among them: "
         f"{R['outside_stacks_keys'][0]} counts of 204, {R['outside_stacks_keys'][1]} at-or-above keys of 90")


def test_q4_every_reading_of_every_stack(walked):
    R = walked
    assert not R["bad_stacks"], R["bad_stacks"][:5]
    said(f"(Q-4) {sum(R['held'])} stack-on-line readings held, {sum(R['passing'])} passing; by stack (lines held): {R['held']}")


def test_q5_the_closes(walked):
    R = walked
    places = [p for p, _ in R["closes_in"]]
    last = places[-1]
    handed = R["closes_handed"]
    before = [c for c in handed if c[3] <= last]
    asked = [c for _, cs in R["closes_in"] for c in cs]
    assert len(set(asked)) == len(asked), "a close stands in two questions"
    assert sorted(asked) == sorted(before)
    assert all(c[3] <= p for p, cs in R["closes_in"] for c in cs)
    early = [c for i, (p, cs) in enumerate(R["closes_in"]) for c in cs if i and c[3] <= places[i - 1]]
    assert not early, f"closes that belonged to an earlier question: {early[:5]}"
    assert len(handed) - len(before) == R["closes_after_the_last"]
    per = sorted(len(cs) for _, cs in R["closes_in"])
    said(f"(Q-5) {len(asked)} closes in the questions, {R['closes_after_the_last']} handed after the last; per question least "
         f"{per[0]}, middle {per[len(per) // 2]}, most {per[-1]}")


def test_q6_the_two_ways(walked):
    R = walked
    assert not R["two_ways"], R["two_ways"][:5]
    assert R["fixed_first"] == R["fixed_last"]
    said(f"(Q-6) {R['questions']} questions read back the same from both ways; fixed parts the same bytes: "
         f"{ {k: len(v.encode()) for k, v in R['fixed_first'].items()} }")


NOTES = (r"entry [A-Z]+-\d+", r"\b[SM]\d\b", r"[Ss]ession", r"[Cc]hoice \d", r"reviewer run", r"the page's")


def no_entry(text: str) -> str:
    """The check's own leaving out of an entry's id from a stored table's words."""
    return re.sub(r" \(entry [^)]*\)", "", text)


def test_a1_the_fixed_part_says_what_each_family_is(walked):
    calls = {n: w for n, w, _ in FW.SF.CALL_OWN}
    for layout in aq.LAYOUTS:
        fixed = walked["fixed_first"][layout]
        for sentence in ("A take whose way out holds one of the ten is recorded with its reason and not laid where the line's `apart` is true",
                         "a take whose way out holds none of the ten is recorded and not laid where the line's `apart_free` is true",
                         "a take is likewise not laid where the line is closed at the origin for the way out you name, or a quote is missing at the origin",
                         "On a line that is `apart` none of the ten is read at the origin and no close of the ten comes; its row still carries its quotes, its dipole's word and its members"):
            assert sentence in fixed, (sentence, layout)
        assert "for an apart line nothing is read at the origin and no close comes" not in fixed, layout
        assert "; empty: " + FW.SF.NO_LOW in fixed, f"a call with no low is not said ({layout})"
        for name, words in FW.STR.WAYS_OUT:
            assert f"{name}: {no_entry(words)}" in fixed, f"the way out {name} ({layout})"
        for form in aq.FORMS:
            assert f"{form}: {FW.SF._count_form_said(form)}" in fixed, f"the form {form} ({layout})"
        for standing in aq.STANDINGS:
            assert calls[FW.SF.STANDING_COLUMN[standing]] in fixed, f"the standing {standing} ({layout})"
        for words in FW.SL.START_WORDS.values():
            assert words in fixed
        for member in MEMBERS:
            if not any(member == p + f for p in aq.FAMILIES for f in aq.FORMS):
                assert f"m__{member}" in fixed, f"the member {member} is not said ({layout})"
        for family in aq.FAMILIES:
            assert f"{family}<form>: " in fixed, f"the family {family} is not said ({layout})"
        hits = [(p, fixed[max(0, m.start() - 40):m.end() + 40]) for p in NOTES for m in re.finditer(p, fixed)]
        assert not hits, hits[:5]
        for sentence in ("is recorded with its reason and not laid", "can be named only on a count that is with the trade",
                         "A flip against is a list inside `out`", "1: more flips to buying; -1: to selling; 0: zero or empty",
                         "NOT names:", "no words stand for it in the stored programs"):
            assert sentence in fixed, (sentence, layout)
    said(f"(A-1) both fixed parts hold the stored words of the ten ways out, the {len(aq.FORMS)} forms, the five standings, "
         f"the kinds of start, every member and the five families; no entry id or page note")


def test_a2_every_word_is_named(walked):
    words = walked["words"]
    assert {"at zero or empty", "with the trade", "against the trade"} <= words
    for layout in aq.LAYOUTS:
        fixed = walked["fixed_first"][layout]
        missing = sorted(str(w) for w in words if w is not None and f"'{w}'" not in fixed and f'"{w}"' not in fixed)
        assert not missing, (layout, missing)
        assert "(with the trade, against the trade, or empty)" not in fixed
        assert "no flip of that line at or above that tenth has been handed" in fixed
    assert None not in words, "a member's empty is a word: none was null"
    said(f"(A-2) over {walked['questions']} questions the dipole, the members and the none-yet values take {len(words)} words, "
         f"each named in both fixed parts: {sorted(map(str, words))}")


def test_b8_the_tables_way_is_shorter_and_loses_nothing(walked):
    assert walked["family_words"] > 0 and walked["row_words"] > 0, (walked["family_words"], walked["row_words"])
    assert not walked["two_ways"]
    said(f"(B-8) over all the questions: {walked['family_words']} family values written as one word and {walked['row_words']} "
         f"rows written as a word that names a row (held equal from both ways by Q-6)")


def test_b10_a_row_handed_at_another_tick_stops(walked):
    tick, out = walked["later"]
    for layer, column in (("stack-calls", "tick_position_on_tape"), ("stack-closes", "close_position_on_tape")):
        earlier, row = walked["moved"][layer]
        assert earlier != tick.position and row[column] == earlier
        broken = dict(out, **{layer: [*out[layer], row]})
        with pytest.raises(st.StackStop, match=f"alignment error: a row of {layer} "):
            aq.Questions(walked["loaded"], TRADE_DAY.isoformat()).tick(tick, broken)
    said("(B-10) a real call row and a real close row, each handed at a later tick, stop the run")


def test_b1_none_yet_in_last_call(walked):
    for layout in aq.LAYOUTS:
        assert "in last_call, no call of that line to that way has been handed" in walked["fixed_first"][layout], layout


def test_b2_both_tables_words(walked):
    join = {n: w for n, w, _ in FW.STR.OWN}
    calls = {n: w for n, w, _ in FW.SF.CALL_OWN}
    two = [m for m in MEMBERS if m in join and m in calls and join[m] != calls[m]]
    assert two == ["start_steps_from_the_bail_level", "origin_own_quote_steps_from_the_bail_level",
                   "start_steps_above_the_trade_days_low_so_far", "start_place_in_the_trade_days_range_so_far"], two
    for layout in aq.LAYOUTS:
        for m in two:
            assert f"table 0: {join[m]}; table 1: {calls[m]}" in walked["fixed_first"][layout], (m, layout)
    said(f"(B-2) both tables' words handed for {two}")


def test_b3_words_keep_what_they_point_at(walked):
    join = {n: w for n, w, _ in FW.STR.OWN}
    for layout in aq.LAYOUTS:
        fixed = walked["fixed_first"][layout]
        assert f"m__origin_line20: {join['origin_line20']} | m__origin_line60: " in fixed, layout
        assert "where `low_line` is empty, that file's own reason (`low_line` is not handed) (that file is not handed)" in fixed, layout
        for name in ("level_at_the_event_end", "back_of_is", "back_in_own_quote_steps_from_bail_2",
                     "back_in_other_quote_steps_from_bail_2", "root.look_ahead"):
            assert f"(`{name}` is not handed)" in fixed, (name, layout)
        assert "NOT_HERE" not in fixed and "the very columns a decider is handed" not in fixed, layout
        assert "(of several at one tick the one with the highest hump number)" in fixed, layout
        assert "THE BAIL LEVEL: THE BAIL LEVEL" not in fixed and "read.);" not in fixed and "cannot be read);" in fixed, layout


def test_b4_what_a_name_is_in_the_fixed_part(walked):
    for layout in aq.LAYOUTS:
        fixed = walked["fixed_first"][layout]
        for words in ("with or without the `m__` it carries", "A layer no stack holds is named by its pieces (the member, the form, the line).",
                      '`turning` or "the count turning"', '`print across` or "the print across the trade day\'s first print"',
                      '`flip against` or "the next flip of <line> at or above 0.<tenth> in `<standing>`, against the trade"',
                      '("the count is with the trade (line, `form`, read as: reading)" among them)'):
            assert words in fixed, (words, layout)
    assert "standing__prints, standing__contracts" in walked["fixed_first"]["tables"]


# ====================================================================================================================
# the sentences typed from a stored program, held to their source (B-8 of review 1126)
# ====================================================================================================================
def stored(path: str, first: int, last: int, strings: bool) -> str:
    """The words of those lines of a stored program: of its string literals joined, or of its text, the comment marks out."""
    lines = (REPO / path).read_text().splitlines()[first - 1:last]
    if strings:
        text = "".join(m.group(2) for x in lines for m in re.finditer(r"""(["'])((?:\\.|(?!\1).)*)\1""", x))
    else:
        text = " ".join(re.sub(r"^\s*#\s?", "", x) for x in lines)
    return " ".join(text.split())


WALKF, TRADESF, FITF, COUNTF, LOOKF = ("root/fitting_walk.py", "root/swing_trades.py", "root/swing_fitting.py",
                                       "root/fitting_counts.py", "root/look_ahead.py")


def typed_sentences() -> list:
    """(label, the typed words, file, first line, last line, string literals?, cuts (stored, put in its place),
    added punctuation (typed, without it))."""
    w = aq._member_words()
    both = "; ".join(repr(x) for x in aq.FOUR_WORDS)
    four = w["line20_last_call_in_four_words"]
    assert four.endswith(": " + both)
    return [
        ("turned over", aq.TURNED_OVER, TRADESF, 13, 14, False, [], []),
        ("two lines", aq.TWO_LINES, TRADESF, 18, 20, False, [(", the very columns a decider is handed", "")], []),
        ("one line", aq.ONE_LINE, TRADESF, 23, 26, False,
         [('; the lows it stands for are named on it, the earliest of them gives the readings "at the low"', "")], []),
        ("the guard", aq.THE_GUARD, TRADESF, 45, 47, False, [], []),
        ("two readings", aq.TWO_READINGS, WALKF, 27, 29, False,
         [(": the fitting's stored columns, made again here for every line of both tables and held equal to them by the check", "")], []),
        ("not with", aq.NOT_WITH_WORDS.rstrip("."), WALKF, 325, 327, False, [], []),
        ("calls and flips", aq.CALLS_AND_FLIPS, FITF, 19, 22, False,
         [(' one line for every line of step 3\'s table of kind "a line came over" (', ": "),
          (": step 2's humps table), in step 3's order", "")], []),
        ("H1", aq.HOLD_WORDS["H1"], FITF, 118, 121, True, [], []),
        ("H2", aq.HOLD_WORDS["H2"], FITF, 118, 121, True, [], []),
        ("look ahead", aq.THE_LOOK_AHEAD, LOOKF, 13, 27, False,
         [("Greg allowed it beside the 60-second line; ", "")],
         [("size_at_the_best_quote: the", "size_at_the_best_quote the"),
          ("best ask. size_of_the_best_K_levels, K", "best ask size_of_the_best_K_levels K"),
          ("no mid price. size_of_the_whole_book: every level of each side. The", "no mid price size_of_the_whole_book every level of each side The"),
          ("line_60s_side: the stored", "line_60s_side the stored"), ("below zero. flow_300s_side: THE", "below zero flow_300s_side THE"),
          ("the exhaustion). ..._turn: which", "the exhaustion) ..._turn which"), ("not used).", "not used)")]),
        ("the members", aq.THE_MEMBERS_SAID, WALKF, 585, 587, False, [("NOT_HERE", "'not on this table'")], []),
        ("apart", "apart: no start under a way out that holds one of the ten; apart_free: no start under a way out that holds none of them.",
         WALKF, 122, 124, False, [("`", ""), ("`", ""), ("`", ""), ("`", ""), ("one of the ten. apart_free", "one of the ten; apart_free")],
         [("none of them.", "none of them")]),
        ("four words", four[:-len(": " + both)], COUNTF, 182, 182, True, [(" (S2)", ""), ("the last call of {line}", "the last call of <line>")], []),
        ("life at the quote", w["life_at_the_quote"].split(": '")[0], COUNTF, 212, 212, True,
         [("; S6", "")], []),
        ("first second", w["the_first_second_after_the_open"].split(": '")[0], COUNTF, 223, 223, True,
         [("Greg's choice 3: ", ""), (" (S4)", "")], []),
        ("back of, own", "on a line of kind 'back': `back_in_own_quote_steps_from_bail_2` of the start at the low it is the way back in of",
         COUNTF, 229, 229, True, [("back_in_{tail}", "back_in_own_quote_steps_from_bail_2"), (" (S7)", "")], []),
        ("back of, other", "on a line of kind 'back': `back_in_other_quote_steps_from_bail_2` of the start at the low it is the way back in of",
         COUNTF, 229, 229, True, [("back_in_{tail}", "back_in_other_quote_steps_from_bail_2"), (" (S7)", "")], []),
        ("back of is", w["back_of_is_at_the_origin"].split('"')[0], COUNTF, 232, 233, True, [(" (S7)", "")], []),
        ("contract figure", w["contract_figure_with_less_against"], COUNTF, 269, 269, True, [], []),
        ("count with", "the count of flips of the call's own line at the call, form `<form>`, the call's way counted up",
         COUNTF, 256, 256, True, [("form `{form}`", "form `<form>`")], []),
        ("count at origin", "the count of flips of the call's own line AT THE CALL'S ORIGIN, form `<form>`, the call's way counted up "
         "(the count turning is read from this one)", COUNTF, 265, 266, True,
         [("form `{form}`", "form `<form>`"), (": the count on the line `origin_last_call_line` names", "")], []),
    ]


WORD_LISTS = [(aq.FOUR_WORDS, COUNTF, 178, 181), (aq.FIRST_SECOND, COUNTF, 222, 222), (aq.AT_QUOTE, COUNTF, 210, 210),
              (aq.CAME_FROM, FITF, 221, 221)]
# typed with NO stored source: (the words, where they come from)
NO_SOURCE = [
    ("THE COUNT'S SIGN: 1: more flips to buying; -1: to selling; 0: zero or empty.", "the brief of run 1125 (B-9)"),
    (f"'{FW.OURS}' is OURS, '{FW.HIS}' is THE ARCHITECT'S.", "which reading's word is whose (the walk's two constants)"),
    ("A take whose way out holds one of the ten is recorded with its reason and not laid where the line's `apart` is true",
     "states the code: root/fitting_walk.py 122-124, 343-345; tools/decider/stack_trader.py 268-269"),
    ("On a line that is `apart` none of the ten is read at the origin and no close of the ten comes", "the same"),
    ("several kinds of start are written joined by '; '", "the value's form; the checks split it the same way"),
    ("THE TWO LINES: line20 is the exhaustion line (the last 20 seconds), line60 the dipole line (the last 60 seconds).",
     "the plan of the question"),
    ("`turning` closes a trade at the first call of the count's line after the origin at which the count has turned.", "the plan of the question"),
    ("`turning` can be named only on a count that is with the trade at this line in the reading named", "the brief of run 1125 (A-3)"),
    ("A numeric member is handed as its sign: ", "a label"),
    ("side: 1 a buy, -1 a sell.", "the row's own coding"),
    ("dipole_at_the_origin: the 60-second dipole read beside the trade's side", "states the code (root_real_time/door.py)"),
    ("origin_own_quote_steps and origin_other_quote_steps: in whole price steps, signed by the side", "states the code (the door)"),
    ("at_the_origin__<way>: a word where that one of the ten already stands closed at the origin", "states the code (the door, the trader)"),
]


def test_b8_of_review_1126_typed_sentences_held_to_their_source():
    loaded = Held(st.load_stacks(STACKS))
    fixed = {layout: aq.fixed_part(loaded, layout) for layout in aq.LAYOUTS}
    typed = typed_sentences()
    for label, words, path, first, last, strings, cuts, added in typed:
        assert words, label
        for layout in aq.LAYOUTS:
            assert words in fixed[layout], (label, layout)
        source = stored(path, first, last, strings)
        for old, new in cuts:
            assert old in source, (label, "a listed cut is not in the stored lines", old)
            source = source.replace(old, new, 1)
        held = words
        for have, without in added:
            assert have in held, (label, "a listed punctuation is not in the typed words", have)
            held = held.replace(have, without, 1)
        assert " ".join(held.split()) in source, (label, path, first, last)
    for words, path, first, last in WORD_LISTS:
        source = stored(path, first, last, True)
        for x in words:
            assert x in source and all(f"'{x}'" in fixed[layout] for layout in aq.LAYOUTS), (x, path)
    for words, _ in NO_SOURCE:
        for layout in aq.LAYOUTS:
            assert words in fixed[layout], (words, layout)
    said(f"(B-8, review 1126) {len(typed)} typed sentences and {sum(len(x[0]) for x in WORD_LISTS)} typed words held to their stored "
         f"lines; {len(NO_SOURCE)} listed with no stored source")


def answer(entries) -> str:
    return json.dumps(entries)


def test_q9_the_answers_reader(walked):
    content = walked["sample_content"]
    assert content is not None
    stacks = walked["loaded"]
    lines = [[x["table"], x["key"]] for x in content["lines"]]
    ten = list(FW.TEN)

    def entry(line, **kw):
        return dict(line=line, action="skip", rests_on=[0, "line20"], why="a form written by the check", **kw)

    def verdicts(entries_or_text):
        text = entries_or_text if isinstance(entries_or_text, str) else answer(entries_or_text)
        return aq.read_answer(content, text, stacks)

    def take(line, out):
        return dict(entry(line), action="take", out=out)

    rest = [entry(x) for x in lines[1:]]
    side = int(content["lines"][0]["side"])

    def counts(with_it: bool):
        for line in aq.LINES:
            held = content["state"]["count"][line]
            for form in aq.FORMS:
                value = 0 if held == FW.NONE_YET else held["sign_after_the_last_call"][form]
                if (value * side > 0) == with_it:
                    yield ["turning", line, form, FW.OURS]
    with_count, against_count = next(counts(True)), next(counts(False))
    first_layer = next(s["layers"][0] for _, s in stacks if s["layers"])
    member = next(c for c in rtf.LINE_COLUMNS if c.startswith("m__"))
    for good in ([take(lines[0], [ten[0]])], [take(lines[0], [ten[1], ["flip against", "line20", "prints", 5]])],
                 [take(lines[0], [with_count])], [take(lines[0], ["print across"])],
                 [entry(lines[0])], [dict(entry(lines[0]), rests_on=["stack 0", "stack 85"])],
                 [dict(entry(lines[0]), rests_on=[FW.layer_words(first_layer), member, "came_over_at_own_call", "call_line"])],
                 [dict(entry(lines[0]), rests_on=["the count turning", "turning", "the print across the trade day's first print",
                                                  "print across", "flip against"])],
                 [dict(entry(lines[0]), rests_on=["the next flip of <line> at or above 0.<tenth> in `<standing>`, against the trade",
                                                  "the count is with the trade (line, `form`, read as: reading)"])],
                 [dict(entry(lines[0]), rests_on=[member[3:], "life_at_the_quote", "standing__prints"])]):
        got = verdicts(good + rest)
        assert got["why_not"] is None and all(x["why_not"] is None for x in got["lines"]) and not got["not_asked"], got
    faults = {
        "a name not in the question": [dict(entry(lines[0]), rests_on=["no_such_piece_of_this_question"])],
        "a way out that is no name": [take(lines[0], ["no_such_way_out"])],
        "two of the ten (the walk refuses)": [take(lines[0], [ten[0], ten[1]])],
        "turning with no count (the walk refuses)": [take(lines[0], ["turning"])],
        "take without out": [dict(entry(lines[0]), action="take")],
        "skip with out": [dict(entry(lines[0]), out=[ten[0]])],
        "why of two lines": [dict(entry(lines[0]), why="one\ntwo")],
        "empty rests_on": [dict(entry(lines[0]), rests_on=[])],
        "turning on a count not with the trade": [take(lines[0], [against_count])],
        "a stack that is not there": [dict(entry(lines[0]), rests_on=["stack 86"])],
    }
    for name in ("5", "1", "-1", "stacks", "lines", "calls", "state", "closes", "push", "brought", "member",
                 "sign after the last call", "turned", "the count", "the print"):
        faults[f"not a name: {name}"] = [dict(entry(lines[0]), rests_on=[name])]
    for name, first in faults.items():
        got = verdicts(first + rest)
        assert got["lines"][0]["why_not"] and all(x["why_not"] is None for x in got["lines"][1:]), (name, got)
    got = verdicts(rest)                                                      # a line left out
    assert got["lines"][0]["why_not"] == "the line was left out" and got["lines"][0]["entry"] is None
    got = verdicts([entry(x) for x in lines] + [entry([1, -999999])])          # a line not asked
    assert len(got["not_asked"]) == 1 and all(x["why_not"] is None for x in got["lines"])
    got = verdicts([entry(lines[0])] + [entry(lines[0])] + rest)               # a line answered twice
    assert got["lines"][0]["why_not"]
    for text in ("not json", "{}", "```json\n" + answer([entry(x) for x in lines]) + "\n```"):
        got = verdicts(text)
        assert got["why_not"] and all(x["why_not"] for x in got["lines"])
    assert "count that is not with the trade" in verdicts([take(lines[0], [against_count])] + rest)["lines"][0]["why_not"]
    said(f"(Q-9) on one real question of {len(lines)} lines: the answers are FORMS written by this check from the question's own "
         f"names (no market data, nothing laid): 10 readable forms and {len(faults) + 6} faults each said and none mended")
