"""Ticket 50 (run 464), P1 to P3: the closing options are ONE ENTRY EACH of a register, and the run program hands the whole
set through the platform's seam (the hold call) at every tick of an open trade.

Real records only: the daily files of trade day 2023-10-02 at Markets-record commit 360fdaa2ba69 (MARKETS_PLANES_GIT), the first
50 rows of the stretch (received nanoseconds 1696199400000000000 up to 1696201200000000000), the platform given by PLATFORM_DIR
(the decider-call plan). Nothing is kept as a result: the run is made into this check's own scratch folder under
/home/user/tmp-pytest/464/ and no decision, order or fill is read as a finding.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from tests.agent_program import test_row_feed_run as base

SCRATCH = Path("/home/user/tmp-pytest/464")
CALL_PLAN = "ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-decidercall.json"
EXPECTED = ["rule_close", "give_back", "give_back_also_before_profit", "second_decider_ground_1_suspended_additions",
            "second_decider_ground_2_same_run", "second_decider_ground_3_crossed_quote", "o3a_line20_against_the_trade",
            "o3b_leader_weakening", "o3c_dipole_against_the_trade", "o3d_first_level_against_the_trade",
            "o4_step_against", "o5_step_against_with_the_dipole", "stop_end_of_the_stretch"]


def _forms():
    """The names of the exit and hold forms, from what is registered: every piece and rule entry that serves the kind."""
    from tools.decider import closing_pieces as cp
    rules = cp.load_rules(Path("/home/user/paper-trading-platform"))
    return [f"{n} ({kind})" for kind in ("exit", "hold") for reg in (cp.PIECES, rules) for n, o in reg.items() if kind in o.kind]


def _options():
    return EXPECTED + _forms()


# ================================================================================================ P1: the register
def test_p1_an_option_is_one_entry_and_every_entry_names_what_it_reads_and_why():
    from tools.decider import closing_options as co
    assert list(co.REGISTER) == EXPECTED
    for name, o in co.REGISTER.items():
        assert o.name == name and o.label and o.reads and o.mechanism and o.code and callable(o.says)
        assert not [c for c in o.reads if c.startswith("after.") or ".after." in c]


def test_p1_an_entry_that_names_a_column_beginning_after_is_refused_when_it_is_registered():
    from tools.decider import closing_options as co
    mk = lambda reads, name="x": co.Option(name=name, label="X", reads=reads, mechanism="m", code="c.py:1", says=lambda s: ("stay", "r", {}))
    scratch = {}
    for reads in (("after.steps_left",), ("calc-research_columns.dipole_60s", "after.steps_left"),
                  ("calc-move_steps-facts.after.steps_left",)):
        with pytest.raises(ValueError, match="after"):
            co.register(mk(reads), into=scratch)
    assert scratch == {}
    co.register(mk(("rows.best_bid",)), into=scratch)                  # adding an option is adding an entry
    assert list(scratch) == ["x"]
    with pytest.raises(ValueError):
        co.register(mk(("rows.best_bid",)), into=scratch)               # a name given twice


# ============================================================================== P2 and P3: the run, the first 50 rows
@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return _folder(tmp_path_factory)


def _folder(tmp_path_factory):
    names = base._git("ls-tree", "-r", "--name-only", base.COMMIT).splitlines()
    dest = tmp_path_factory.mktemp("rows")
    for name in names:
        if any(f"-part{n:03d}" in name for n in range(1, 40)):
            continue
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base._git("show", f"{base.COMMIT}:{name}", binary=True))
    return dest


@pytest.fixture(scope="module")
def run(folder):
    platform = base.PLATFORM
    if not (platform / "paper_platform" / "execution_plans" / CALL_PLAN).exists():
        pytest.skip(f"no decider-call plan at {platform}")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    data = base._scratch_data(Path(tempfile.mkdtemp(dir=SCRATCH)) / "data")
    go = base._check_go(data.parent, given_by="a check of test_closing_options.py")
    r = base._run(base._command(folder, data, platform, "--first", str(base.FIRST), "--plan", CALL_PLAN, "--go", str(go)))
    assert r.returncode == 0, r.stderr[-2000:]
    from tools.decider import row_deciders as rd
    (folder_run,) = list((data / "paper-trading").iterdir())
    rows = rd.read_events(folder_run)
    holds = rd.read_record(folder_run, "holds.jsonl")
    ticks = rd.read_record(folder_run, "ticks.jsonl")
    return folder_run, rows, holds, ticks


def test_p2_every_entry_gives_a_saying_on_every_tick_of_an_open_trade(run):
    from tools.decider import closing_options as co
    _, rows, holds, ticks = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls, "no trade was held at any of the first 50 rows: there is no tick of an open trade to read"
    for c in calls:
        assert c["outcome"] in ("stay", "close") and [e["name"] for e in c["options"]] == _options(), c
        for e in c["options"]:
            assert e["says"] in ("close", "stay", "no reading") and e["reason"] and isinstance(e["read"], list) and e["read"]
            assert e["disposition"] == "picked" or e["disposition"].startswith("not picked: ")
            assert e["picking"] == co.PICKING_IN_FORCE == "the picking in force: as run 9c738b13, unchanged"


def test_p2_the_second_deciders_entries_say_they_were_asked_on_the_carried_opening_line(run):
    _, rows, _, _ = run
    for c in [r for r in rows if r["kind"] == "hold call"]:
        for e in c["options"]:
            if e["name"].startswith(("second_decider", "o3")):
                assert "carried to this tick" in e["reason"] and "not a line of the tape" in e["reason"], e["name"]


def test_a1_on_the_real_run_no_hold_call_is_carried_a_tick_later_than_its_own_and_reads_the_signals_since_the_call_before(run):
    """THE REAL RECORD: for every hold call of the first 50 rows, every carried place is at or before the call's own tick, and the signal
    rows it read are exactly the journal's signal rows written since the call before for the trade (or since its opening signal row)."""
    _, rows, holds, _ = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls and len(holds) == len(calls)
    signals = [r for r in rows if r["kind"] == "signal"]
    last, some_signal_read = {}, False
    for c, h in zip(calls, holds):
        now = [h["received"], h["position"]]
        carried = h["carried"]
        for name, place in carried.items():
            if name not in ("ticks_held_count", "signal_sequences") and place is not None:
                assert place <= now, (name, place, now, h["trade_id"])
        parent = h["trade_id"].split("/")[0]
        opening = next(s for s in signals if s["action"] == "open" and s["trade_id"] == parent)
        since = last.get((c["rule"], c["trade_id"]), opening["sequence"])
        want = [s["sequence"] for s in signals if since < s["sequence"] < c["sequence"]]
        assert carried["signal_sequences"] == want, (c["trade_id"], since, c["sequence"])
        some_signal_read = some_signal_read or bool(want)
        last[(c["rule"], c["trade_id"])] = c["sequence"]
        assert carried["opened_tick"] == [opening["received"], carried["opened_tick"][1]] and carried["ticks_held_count"] >= 0
    assert some_signal_read, "no hold call read a signal of the tick before: the case is not held by these rows"


def test_a3_the_platforms_own_refusal_function_takes_a_hold_call_with_every_register_read_and_it_ends_in_a_close(run):
    """Real hold calls of the run, every register read: the platform's own refusal function takes each as journaled, and takes one that
    ends in a close. The entry forms are in the holds record apart; put among the options they are refused."""
    from tools.decider import closing_options as co, feed_rows as fr
    fr.load_engine(base.PLATFORM)
    from paper_platform.paper_execution import PaperExecution
    _, rows, holds, _ = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls
    refusal = PaperExecution._refusal
    for c, h in zip(calls, holds):
        offered = ["rule_close", "give_back"] + [e["name"] for e in c["question"]["offered"]]
        answer = dict(action=c["outcome"], picked=c["picked"], options=c["options"])
        assert refusal(answer, offered) is None
        assert h["entry_readings"] and not [e for e in c["options"] if e["says"] in ("up", "down")]
    # change: ONE saying of one real call, the give-back's, is set to close; the picking in force then closes on it
    c = calls[0]
    bare = [{k: v for k, v in e.items() if k not in ("disposition", "picking")} for e in c["options"]]
    for e in bare:
        if e["name"] == "give_back":
            e["says"] = "close"
    action, picked, options = co.picking_as_run_9c738b13(bare)
    offered = ["rule_close", "give_back"] + [e["name"] for e in c["question"]["offered"]]
    assert action == "close" and refusal(dict(action=action, picked=picked, options=options), offered) is None
    said = [e for h in holds for e in h["entry_readings"] if e["says"] in ("up", "down")]
    assert said, "no entry form spoke on these real calls"
    with_entry = options + [dict(said[0], name="an entry form", disposition="not picked: it is an entry form")]
    assert "close, stay or no reading" in refusal(dict(action=action, picked=picked, options=with_entry), offered)


def test_a2_on_the_real_run_every_start_has_its_entry_readings_and_a_start_that_is_asked_carries_them_into_its_row(run):
    from tools.decider import row_deciders as rd
    folder_run, rows, _, _ = run
    starts = rd.read_record(folder_run, "starts.jsonl")
    opens = [r for r in rows if r["kind"] == "signal" and r["action"] == "open"]
    assert opens and [s["sequence"] for s in starts] == [r["sequence"] for r in opens]
    by = {s["sequence"]: s for s in starts}
    assert all(s["entry_readings"] and {e["said_as"] for e in s["entry_readings"]} == {"entry"} for s in starts)
    asked = [r for r in rows if r["kind"] == "decider reading"]
    assert asked and all(r["start_readings"] == by[r["signal_sequence"]]["entry_readings"] for r in asked)
    signals = rd.read_record(folder_run, "signals.jsonl")
    assert [s["entry_readings"] for s in signals] == [by[s["sequence"]]["entry_readings"] for s in signals]


def test_p3_every_call_is_journaled_a_stay_included_and_a_close_rests_on_the_give_back_alone(run):
    _, rows, holds, ticks = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert len(holds) == len(calls) and all(c["outcome"] != "refused" for c in calls)
    assert [c for c in calls if c["outcome"] == "stay"], "no stay was journaled"
    for c in calls:
        picked = [e for e in c["options"] if e["disposition"] == "picked"]
        gb = next(e for e in c["options"] if e["name"] == "give_back")
        assert (c["outcome"] == "close") == (gb["says"] == "close")
        assert [e["name"] for e in picked] == (["give_back"] if c["outcome"] == "close" else [])
        assert all(e["disposition"].startswith("not picked: ") for e in c["options"] if e["name"] != "give_back" or c["outcome"] == "stay")


# THE NAMED, EXPLAINED LIST of ticks where the entries taken together and decide()'s whole answer disagree: {(trade_id, position): why}.
# Empty: on the first 50 rows no such tick has appeared. A tick that appears and is not written here, with its why, fails the check.
EXPLAINED_DIFFERENCES: dict = {}


def _disagreements(records):
    """Recomputed from the entries and decide()'s own why, NOT read from the record's `differs`: [(trade_id, position, whole_tag, combined_tag)]."""
    from tools.decider import closing_options as co
    out = []
    for h in records:
        if not h["compared"]:
            continue
        said = {e["name"]: e["says"] for e in h["entries"]}
        first = next((n for n in co.PROGRAM_ORDER if said.get(n) == "close"), None)
        why = h["whole"]["why"] if h["whole"]["action"] == "skip" else ""
        whole_tag = why.split("]")[0] + "]" if why.startswith("[") else None
        if whole_tag != co.TAG_OF.get(first):
            out.append((h["trade_id"], h["position"], whole_tag, co.TAG_OF.get(first)))
    return out


def _fails_on_unexplained(records):
    listed = _disagreements(records)
    unexplained = [d for d in listed if (d[0], d[1]) not in EXPLAINED_DIFFERENCES]
    assert not unexplained, f"ticks where the entries together and decide()'s whole answer disagree, not in the explained list: {unexplained}"
    return listed


def test_p3_the_sayings_taken_together_against_the_second_deciders_answer_on_the_whole_packet(run):
    _, _, holds, _ = run
    assert [h for h in holds if h["compared"]], "no trade held at these ticks had an opening signal line of its own"
    listed = _fails_on_unexplained(holds)
    print("TICKS WHERE THE ENTRIES AND THE WHOLE PACKET DIFFER:", len(listed), "OF", len([h for h in holds if h["compared"]]),
          "COMPARED;", len([h for h in holds if not h["compared"]]), "calls of managers' trades not compared;", listed)


def test_p3_the_check_above_fails_on_a_tick_where_they_disagree(run):
    # change: one real compared record of the run, with ONE entry's saying changed (the first entry of decide()'s order that said
    # stay is made to say close): the entries taken together then name a ground decide() did not answer with.
    from tools.decider import closing_options as co
    _, _, holds, _ = run
    real = next(h for h in holds if h["compared"])
    entries = [dict(e) for e in real["entries"]]
    target = next(e for e in entries if e["name"] == co.PROGRAM_ORDER[0])
    assert target["says"] != "close"
    target["says"] = "close"
    changed = dict(real, entries=entries)
    assert _disagreements([real]) == []
    with pytest.raises(AssertionError, match="not in the explained list"):
        _fails_on_unexplained([changed])


def _ticks_and_signals(folder, rows):
    from tools.decider import feed_rows as fr
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, base.FIRST)
    w = fr.walk(folder, base.DAY, base.FROM_NS, to_ns)
    try:
        ticks = list(w)
    finally:
        w.close()
    return to_ns, ticks, [r for r in rows if r["kind"] == "signal" and r.get("action") == "open"]


def _lay(rows, ticks, to_ns, sig, call_question):
    from tools.decider import closing_options as co, row_deciders as rd
    i = next(k for k, t in enumerate(ticks) if t.received_ns == call_question["received"])
    before = ticks[i - 1] if i else None
    lines = rd.build_packet(sig, rows, sig["run"], ticks[i], before, None)["lines"]
    st = co.AtTick(question=call_question, tick=ticks[i], before_tick=before, lines=lines, rule_spec=None, stretch_end_ns=to_ns)
    entries = co.read_all(st)
    return entries, co.compare_with_whole(st, entries)


def test_p3_real_hold_call_questions_of_a_trade_with_an_opening_signal_of_its_own_laid_against_the_whole_packet(run, folder):
    """THE REAL RECORD, NOTHING CHANGED: each real hold-call question the run wrote (events.jsonl) for a trade that has its own
    opening signal line is laid on its own real tick. On the first 50 rows no hold call was made for a trade of CX01, CL09 or CL10
    (their followers' trades were held, which have no signal line of their own): the trades that do exist are CL11's."""
    _, rows, holds, _ = run
    to_ns, ticks, signals = _ticks_and_signals(folder, rows)
    by_trade = {s["trade_id"]: s for s in signals}
    calls = [r for r in rows if r["kind"] == "hold call" and r["trade_id"] in by_trade]
    assert calls and {c["rule"] for c in calls} == {"CL11"}
    listed = []
    for c in calls:
        entries, cmp = _lay(rows, ticks, to_ns, by_trade[c["trade_id"]], c["question"])
        # as the journal says, but for the entry that needs the venue's own position (give_back_also_before_profit: not laid here)
        assert [(e["name"], e["says"]) for e in entries if e["name"] != "give_back_also_before_profit"] == \
            [(e["name"], e["says"]) for e in c["options"] if e["name"] in EXPECTED and e["name"] != "give_back_also_before_profit"]
        if cmp["differs"]:
            listed.append((c["trade_id"], c["received"], cmp))
    assert not [d for d in listed if (d[0], d[1]) not in EXPLAINED_DIFFERENCES], listed
    print("REAL CALLS LAID:", len(calls), "DIFFER:", len(listed))


# ------------------------------------------------------------------------------------------------ SEPARATED: a real record changed
def test_p3_a_real_hold_call_question_with_the_trade_changed_to_a_trade_the_second_decider_reads_on_the_grounds_4_to_6(run, folder):
    # change: a real hold-call question of CL11's trade (real quote, real give-back and rule-close readings, real tick), with
    # EXACTLY THREE fields changed: `rule` (CL11 -> CL10), `trade_id` (-> the trade id of CL10's own real opening signal of the same
    # 50 rows) and `side` (-> the side of that signal). Laid only on the real calls at or after that signal's received time. CL10 is the
    # one rule of the 50 rows the grounds 4 to 6 read (decider_v2.WITH_THE_MOVE); no hold call was made for it in the real run.
    _, rows, _, _ = run
    to_ns, ticks, signals = _ticks_and_signals(folder, rows)
    sig = next(s for s in signals if s["rule"] == "CL10")
    real = [r for r in rows if r["kind"] == "hold call" and r["rule"] == "CL11" and r["trade_id"] in {s["trade_id"] for s in signals}
            and r["received"] >= sig["received"]]
    if not real:
        pytest.skip("no real hold call of CL11's trade at or after CL10's opening signal in these rows")
    seen, listed = {}, []
    for c in real:
        q = dict(c["question"], rule="CL10", trade_id=sig["trade_id"], side="long" if sig["side"] == "buy" else "short")
        entries, cmp = _lay(rows, ticks, to_ns, sig, q)
        for e in entries:
            seen[(e["name"], e["says"])] = seen.get((e["name"], e["says"]), 0) + 1
        if cmp["differs"]:
            listed.append((q["trade_id"], q["received"], cmp))
    assert not [d for d in listed if (d[0], d[1]) not in EXPLAINED_DIFFERENCES], listed
    print("CHANGED-TRADE CALLS LAID:", len(real), "DIFFER:", len(listed), sorted(k for k in seen if k[0].startswith("o3")))


def test_p4_the_journal_line_of_a_real_call_holds_every_entry_with_its_reading_and_its_disposition(run):
    folder_run, rows, holds, _ = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls and len(holds) == len(calls)
    keys = {"name", "label", "says", "reason", "read", "reading", "disposition", "picking"}
    for c, h in zip(calls, holds):
        assert [e["name"] for e in h["entries"]] == _options()
        for e in h["entries"]:
            assert keys <= set(e) and isinstance(e["reading"], dict) and e["disposition"]
        # the two journals agree entry for entry (the platform's hold-call row and the run program's holds.jsonl)
        assert h["entries"] == c["options"]


def test_p6_the_platforms_hold_call_row_names_every_entry_with_its_reading_in_the_question_and_its_disposition_in_the_answer(run):
    _, rows, holds, _ = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls
    for c in calls:
        q = c["question"]
        offered = q["offered"]
        assert [e["name"] for e in offered] == [n for n in _options() if n not in ("rule_close", "give_back")]
        assert set(q) >= {"rule_close", "give_back"}                       # the two the platform reads itself
        for e in offered:
            assert {"says", "reason", "read", "reading"} <= set(e) and "disposition" not in e   # a reading, before any picking
        answered = {e["name"]: e for e in c["options"]}
        assert list(answered) == _options()
        for e in offered:                                                  # the question's reading is the answer's entry's reading
            a = answered[e["name"]]
            assert all(a[k] == e[k] for k in ("says", "reason", "read", "reading"))
            assert a["disposition"] == "picked" or a["disposition"].startswith("not picked: ")


# ====================================================================================================================
# TICKET 50, RUN 489: EVERY RESEARCH PIECE AN ENTRY OF THE OPTIONS REGISTER (entry, hold and exit pieces)
# Real records only: the same 50 rows of trade day 2023-10-02 as above, walked (no engine, no run program), and the stored rules-say table
# of that trade day (afterwards/rules-say) for the rules' own words at those ticks.
# ====================================================================================================================
RULES_SAY = Path("/home/user/out/rows/20231002/afterwards/rules-say")
PLATFORM_RULES = Path("/home/user/paper-trading-platform")
KIND_OF_THE_13 = {"rule_close": ("exit",), "give_back": ("exit",), "give_back_also_before_profit": ("exit",),
                  "second_decider_ground_1_suspended_additions": ("entry",), "second_decider_ground_2_same_run": ("entry",),
                  "second_decider_ground_3_crossed_quote": ("entry",), "o3a_line20_against_the_trade": ("hold",),
                  "o3b_leader_weakening": ("hold", "exit"), "o3c_dipole_against_the_trade": ("entry", "hold"),
                  "o3d_first_level_against_the_trade": ("entry",), "o4_step_against": ("exit",),
                  "o5_step_against_with_the_dipole": ("exit",), "stop_end_of_the_stretch": ("exit",)}
NEW_PIECES = ["size_larger_at_the_best_quotes", "quote_run_goes_on_with_the_larger_size", "bid_run_direction_word",
              "ask_run_direction_word", "step_with_the_20s_line_on_its_side", "line_with_the_trade_while_the_dipole_is_against",
              "line_against_the_trade_once_the_dipole_is_with", "ticks_held_since_the_start", "line_on_the_other_side_at_the_start",
              "line_and_dipole_both_against_at_the_start", "dipole_against_at_the_start", "dipole_against_at_the_tick_before_the_start",
              "line_has_crossed_zero_since_the_start"]
WIRING_PIECES = ["hump_of_the_line_has_ended", "hold_state_has_ended", "other_side_of_CL06_start", "other_side_of_CL15_start",
                 "other_side_of_the_programs_start"]                             # job A of the wiring build plan: A4, then A6


@pytest.fixture(scope="module")
def walked(folder):
    from tools.decider import feed_rows as fr
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, base.FIRST)
    w = fr.walk(folder, base.DAY, base.FROM_NS, to_ns)
    try:
        ticks = list(w)
    finally:
        w.close()
    return to_ns, ticks


def _at(co, ticks, i, side="long", **more):
    q = dict(side=side, rule="CL11", trade_id="t", best_bid=ticks[i].row.get("best_bid"), best_offer=ticks[i].row.get("best_ask"))
    return co.AtTick(question=q, tick=ticks[i], before_tick=ticks[i - 1] if i else None, lines=None, rule_spec=None,
                     stretch_end_ns=10 ** 30, **more)


def test_n1_the_readings_kept_for_a_call_are_keyed_by_the_place_of_the_message_too(run, folder):
    """Reviewer 913, N1: rows of the stored daily file that share one received time get different keys. The question is a real hold
    call's (rule and trade id as the run wrote them); the two rows are real stored rows with one received time."""
    from tools.decider import row_deciders as rd, row_feed as rf
    _, rows, _, _ = run
    q = next(r for r in rows if r["kind"] == "hold call")["question"]
    stored = list(rf.stored_rows(folder, base.DAY, base.FROM_NS))
    first_of = {}
    pair = None
    for r in stored:
        t = r[rf.RECEIVED]
        if t in first_of:
            pair = (first_of[t], r)
            break
        first_of[t] = r
    assert pair, "no two stored rows of the 2023-10-02 rows before 18:30 share a received time"
    a, b = pair
    assert a[rf.RECEIVED] == b[rf.RECEIVED] and a[rf.POSITION] != b[rf.POSITION]
    asked = dict(q, received=a[rf.RECEIVED])           # the question's own received time set to the pair's (a real value of a real row)
    assert rd.reading_key(asked, a) != rd.reading_key(asked, b)
    assert rd.reading_key(asked, a)[:3] == rd.reading_key(asked, b)[:3]     # what the old key held is the same for the two: the case


def _line(t, col):
    return (t.per_tick.get("calc-research_columns") or [{}])[0].get(col)


def test_p7_each_of_the_13_entries_has_the_kind_the_inventory_gives_and_nothing_else_of_the_13_changed():
    from tools.decider import closing_options as co
    assert list(co.REGISTER) == EXPECTED                                    # the 13, in order, no more
    assert {n: o.kind for n, o in co.REGISTER.items()} == KIND_OF_THE_13
    assert co.KINDS == ("entry", "hold", "exit")
    assert co.SAYS == ("close", "stay", "no reading")                       # the 13 say what they said


def test_p7_a_kind_outside_entry_hold_exit_is_refused_when_registered():
    from tools.decider import closing_options as co
    scratch = {}
    mk = lambda kind: co.Option(name="k", label="K", reads=("rows.best_bid",), mechanism="m", code="c.py:1", says=lambda s: ("stay", "r", {}), kind=kind)
    with pytest.raises(ValueError, match="kind"):
        co.register(mk(("buy",)), into=scratch)
    assert scratch == {}
    co.register(mk(("entry", "exit")), into=scratch)


def test_p8_the_new_pieces_are_entries_of_the_pieces_register_each_with_kind_mechanism_columns_and_the_code_that_makes_each_column():
    from tools.decider import closing_options as co, closing_pieces as cp
    assert [n for n in cp.PIECES if not n.startswith("rule_")] == NEW_PIECES + WIRING_PIECES
    for n, o in cp.PIECES.items():
        assert o.mechanism and o.saying and o.code and o.reads
        assert (o.kind and set(o.kind) <= set(co.KINDS)) or o.kind_note, n      # a kind, or the rule file's own words for it
        assert not [c for c in o.reads if c.startswith("after.") or ".after." in c]
        if not n.startswith("rule_"):
            assert set(o.columns_made_by) == set(o.reads), (n, set(o.reads) ^ set(o.columns_made_by))
            assert all(":" in v for v in o.columns_made_by.values())
    assert not set(cp.PIECES) & set(co.REGISTER)


# ---- the sayings worked BY HAND from the stored values of named real ticks of trade day 2023-10-02 (offsets are ticks from the trade's start tick).
# TRADE 36 of the program's own trades (a trade of the record, used only for where it starts and which side): a sell, start tick position 18481
# (received 1696207854088231194), 47 ticks; the tick before its start is position 18480. TRADE 1071: a sell, start position 500204, its end tick 500259.
# The values below were printed from the stored rows and the stored per-tick layers; the expected saying beside each is worked from them, not by the module.
DAY_FOLDER = Path("/home/user/out/rows/20231002")
T36_START_NS, T36_END_NS, T36_POS = 1696207854088231194, 1696207878965709489, 18481
T1071_FROM_NS, T1071_TO_NS, T1071_POS = 1696260243318564784, 1696260243738082960, 500204
#   offset  sizes(bid,ask)  runs(bid,ask)  line exh_20s  dipole_60s  steps first known (move, direction)
#    -1       3  3           down down      0.714         0.333
#     0       3  3           down down      0.733         0.312       twelve steps of the quote runs, up and down
#     2       3  2           down down      0.733         0.312       none
#     3       1  2           up   down      0.733         0.312       (bid, up)
#     5       2  2           up   down      0.733         0.312       none
#    32       2  3           up   down     -0.333         0.733       none
#    39       6  3           down down     -0.333         0.733       (bid, down)
#    43       3  3           down down      1.000         0.733       none
#  trade 1071: 53  5 12  up up  -0.056  0.067 none | 55  5 13  up up  0.071  -0.015 none
HAND = [
    # (piece, which window, offset, side of the open trade or None, expected saying)
    ("size_larger_at_the_best_quotes", 36, 2, None, "up"),            # bid 3 against ask 2
    ("size_larger_at_the_best_quotes", 36, 3, None, "down"),          # bid 1 against ask 2
    ("size_larger_at_the_best_quotes", 36, 0, None, "no reading"),    # 3 and 3
    ("quote_run_goes_on_with_the_larger_size", 36, 3, None, "down"),  # the ask's run is down and the ask's size 2 is the larger of 1 and 2
    ("quote_run_goes_on_with_the_larger_size", 36, 39, None, "no reading"),   # both runs down, but the ask's 3 is the smaller of 6 and 3
    ("bid_run_direction_word", 36, 3, None, "up"), ("bid_run_direction_word", 36, 0, None, "down"),
    ("ask_run_direction_word", 36, 3, None, "down"), ("ask_run_direction_word", 1071, 53, None, "up"),
    ("step_with_the_20s_line_on_its_side", 36, 3, None, "up"),        # bid step up, line 0.733 above zero
    ("step_with_the_20s_line_on_its_side", 36, 39, None, "down"),     # bid step down, line -0.333 below zero
    ("step_with_the_20s_line_on_its_side", 36, 5, None, "no reading"),  # no step at this tick
    ("line_with_the_trade_while_the_dipole_is_against", 36, 32, "short", "stay"),       # line -0.333 with a short, dipole 0.733 against it
    ("line_with_the_trade_while_the_dipole_is_against", 1071, 53, "short", "stay"),     # line -0.056 with, dipole 0.067 against
    ("line_with_the_trade_while_the_dipole_is_against", 36, 5, "short", "no reading"),  # line 0.733 is against the short
    ("line_against_the_trade_once_the_dipole_is_with", 1071, 55, "short", "close"),     # line 0.071 against a short, dipole -0.015 with it
    ("line_against_the_trade_once_the_dipole_is_with", 36, 5, "short", "stay"),         # line against, dipole 0.312 also against
    ("ticks_held_since_the_start", 36, 7, "short", "no reading"),     # a measure: 7 ticks held in the reading, no saying
    ("line_on_the_other_side_at_the_start", 36, 10, "short", "stay"),       # line 0.733 at the start, above zero, the other side from a short
    ("line_and_dipole_both_against_at_the_start", 36, 10, "short", "stay"),   # line 0.733 and dipole 0.312 at the start, both against a short
    ("dipole_against_at_the_start", 36, 10, "short", "stay"),         # dipole 0.312 at the start, against a short
    ("dipole_against_at_the_tick_before_the_start", 36, 10, "short", "stay"),       # dipole 0.333 at the tick before, against a short
    ("line_has_crossed_zero_since_the_start", 36, 32, "short", "stay"),     # 0.733 at the start, -0.333 now: crossed
    ("line_has_crossed_zero_since_the_start", 36, 43, "short", "stay"),     # 1.000 now, back on the start's side, but it was below zero at 32 to 42: crossed SINCE
    ("line_has_crossed_zero_since_the_start", 36, 5, "short", "no reading"),   # above zero at every tick so far
]
EXTRA_FIGURES = {   # a figure carried in the reading, worked by hand from the values above
    ("ticks_held_since_the_start", 36, 7): dict(ticks_held=7),
    ("line_on_the_other_side_at_the_start", 36, 10): dict(exhaustion_20s_at_the_start=0.733),
    ("line_and_dipole_both_against_at_the_start", 36, 10): dict(dipole_60s_at_the_start=0.312, exhaustion_20s_at_the_start=0.733),
    ("dipole_against_at_the_start", 36, 10): dict(dipole_60s_at_the_start=0.312, exhaustion_20s_at_the_start=0.733),
}


@pytest.fixture(scope="module")
def real_windows():
    from tools.decider import feed_rows as fr
    out = {}
    for key, a, b, base_pos in ((36, T36_START_NS - 60_000_000_000, T36_END_NS + 1, T36_POS), (1071, T1071_FROM_NS - 1, T1071_TO_NS + 1, T1071_POS)):
        w = fr.walk(DAY_FOLDER, base.DAY, a, b)
        try:
            ticks = list(w)
        finally:
            w.close()
        out[key] = {t.position - base_pos: t for t in ticks}
    return out


def _state(co, win, off, side, opened_off=0):
    """AtTick at tick `off` of a window, the opening fields carried from the window's own start tick (offset 0) when it has one."""
    ticks = win
    kw = {}
    if opened_off in ticks and off >= opened_off:
        signs = {(1 if v > 0 else -1) for o in range(opened_off, off + 1) if o in ticks
                 for v in [(ticks[o].per_tick["calc-research_columns"][0]["exhaustion_20s"])] if v}
        now = (ticks[off].received_ns, ticks[off].position)
        kw = dict(opened_tick=ticks[opened_off], opened_before_tick=ticks.get(opened_off - 1), ticks_held=off - opened_off,
                  line_signs_since_opening=frozenset(signs), carried_at=dict(ticks_held=now, line_signs_since_opening=now))
    q = dict(side=side) if side else {}       # trades 36 and 1071 are sells: the side is the trade's own; the pieces read no rule or trade id here
    return co.AtTick(question=q, tick=ticks[off], before_tick=ticks.get(off - 1), lines=None, rule_spec=None, stretch_end_ns=10 ** 30, **kw)


def test_p8_each_new_piece_says_what_is_worked_by_hand_from_the_stored_values_of_named_real_ticks(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    for piece, win, off, side, want in HAND:
        got = {e["name"]: e for e in cp.read_pieces(_state(co, real_windows[win], off, side))}[piece]
        assert got["says"] == want, (piece, win, off, side, got["says"], got["reason"], got["reading"])
        for k, v in EXTRA_FIGURES.get((piece, win, off), {}).items():
            assert got["reading"][k] == pytest.approx(v, abs=1e-3), (piece, k)
    print("HAND-WORKED SAYINGS LAID ON REAL TICKS:", len(HAND), "of", len({h[0] for h in HAND}), "pieces")
    assert {h[0] for h in HAND} == set(NEW_PIECES)


# ---- SEPARATED SECTION: the same real windows, the trade's opening read at another real tick of the window.
# Trades 36 and 1071 are sells and every real start tick of them is against (or, for 1071, not in the window), so the case where a piece
# says "no reading" for a sell is read here on real ticks of the same windows, each with ONE thing changed.
# change: (all three) the opening tick is NOT the trade's own start: it is the real tick at the offset named, and the tick before it
# is the real tick before that one; the trade's side stays the sell it is; nothing else of any tick is changed.
# Worked by hand from the stored values printed above: trade 36 at offset 32 has line -0.333 (below zero: a short's own side);
# trade 1071 at offset 56 has dipole -0.015 (negative: with a short) and at offset 55 (the tick before) dipole -0.015.
HAND_OPENED_ELSEWHERE = [
    # (piece, window, opened at offset, read at offset, side, expected saying)
    ("line_on_the_other_side_at_the_start", 36, 32, 40, "short", "no reading"),
    ("line_and_dipole_both_against_at_the_start", 36, 32, 40, "short", "no reading"),     # line -0.333 is a short's own side
    ("line_and_dipole_both_against_at_the_start", 1071, 56, 56, "short", "no reading"),   # dipole -0.015 is with a short
    ("dipole_against_at_the_start", 1071, 56, 56, "short", "no reading"),
    ("dipole_against_at_the_tick_before_the_start", 1071, 56, 56, "short", "no reading"),
]


def test_n5_a_sell_whose_opening_is_on_its_own_side_or_with_the_dipole_says_no_reading_on_real_ticks(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    for piece, win, opened, off, side, want in HAND_OPENED_ELSEWHERE:
        got = {e["name"]: e for e in cp.read_pieces(_state(co, real_windows[win], off, side, opened_off=opened))}[piece]
        assert got["says"] == want, (piece, win, opened, off, got["says"], got["reason"], got["reading"])


def test_p8_every_piece_has_a_real_tick_where_it_speaks_and_one_where_it_does_not_but_the_two_run_words_and_ticks_held():
    speaks = {h[0] for h in HAND if h[4] != "no reading"}
    silent = {h[0] for h in HAND if h[4] == "no reading"} | {h[0] for h in HAND_OPENED_ELSEWHERE}
    # the two run direction words say up or down at every tick of these real windows (each holds a run direction at every tick), so no real tick
    # was found where they say nothing; line_against_the_trade_once_the_dipole_is_with says `stay` (not `no reading`) where it does not close;
    # ticks_held_since_the_start is a measure (U5) and never says anything but `no reading`, its figure is in the reading (EXTRA_FIGURES)
    assert set(NEW_PIECES) - speaks == {"ticks_held_since_the_start"}, set(NEW_PIECES) - speaks
    assert set(NEW_PIECES) - silent == {"bid_run_direction_word", "ask_run_direction_word", "line_against_the_trade_once_the_dipole_is_with"}, set(NEW_PIECES) - silent


def test_p8_piece_21_reads_since_the_opening_not_the_two_signs_and_the_field_is_carried(real_windows):
    """U1: at offset 43 of trade 36 the line (1.000) is back on the side it had at the start (0.733) after being below zero at ticks 32 to 42."""
    from tools.decider import closing_options as co, closing_pieces as cp
    win = real_windows[36]
    st = _state(co, win, 43, "short")
    assert st.line_signs_since_opening == frozenset({-1, 1})
    e = next(x for x in cp.read_pieces(st) if x["name"] == "line_has_crossed_zero_since_the_start")
    assert e["says"] == "stay"
    never = _state(co, win, 31, "short")
    assert never.line_signs_since_opening == frozenset({1})
    assert next(x for x in cp.read_pieces(never) if x["name"] == "line_has_crossed_zero_since_the_start")["says"] == "no reading"
    solo = co.AtTick(question=dict(side="short"), tick=win[43], before_tick=win[42], lines=None, rule_spec=None, stretch_end_ns=10 ** 30, opened_tick=win[0])
    assert "not carried" in next(x for x in cp.read_pieces(solo) if x["name"] == "line_has_crossed_zero_since_the_start")["reason"]


def test_p8_an_opening_tick_later_than_the_tick_is_refused(real_windows):
    """U2."""
    from tools.decider import closing_options as co
    win = real_windows[36]
    mk = lambda **kw: co.AtTick(question=dict(side="short"), tick=win[10], before_tick=win[9], lines=None, rule_spec=None, stretch_end_ns=10 ** 30, **kw)
    mk(opened_tick=win[0], opened_before_tick=win[-1])               # earlier: carried
    mk(opened_tick=win[10])                                          # the tick itself: the trade opens at this tick
    with pytest.raises(ValueError, match="known only afterwards"):
        mk(opened_tick=win[11])
    with pytest.raises(ValueError, match="known only afterwards"):
        mk(opened_tick=win[0], opened_before_tick=win[12])
    with pytest.raises(ValueError, match="later than opened_tick"):
        mk(opened_tick=win[0], opened_before_tick=win[5])


def test_p8_a_piece_that_needs_the_opening_tick_says_no_reading_when_it_is_not_carried(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    got = {e["name"]: e for e in cp.read_pieces(_state(co, real_windows[36], 10, "short", opened_off=99))}
    for n in ("ticks_held_since_the_start", "line_on_the_other_side_at_the_start", "dipole_against_at_the_start",
              "dipole_against_at_the_tick_before_the_start", "line_has_crossed_zero_since_the_start"):
        assert got[n]["says"] == "no reading" and "not carried" in got[n]["reason"], n


def test_p8_an_entry_piece_is_read_with_no_trade_open_and_a_hold_or_exit_piece_says_no_reading_then(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    got = {e["name"]: e for e in cp.read_pieces(_state(co, real_windows[36], 3, None))}
    assert [got[n]["says"] for n in ("size_larger_at_the_best_quotes", "quote_run_goes_on_with_the_larger_size", "bid_run_direction_word",
                                     "ask_run_direction_word", "step_with_the_20s_line_on_its_side")] == ["down", "down", "up", "down", "up"]
    for n, o in cp.PIECES.items():
        if o.kind and "entry" not in o.kind:
            assert got[n]["says"] == "no reading" and "no trade is open" in got[n]["reason"], n


def test_p8_the_exit_form_of_the_step_piece_by_hand(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    f = lambda off, side: next(x for x in cp.read_by_kind(_state(co, real_windows[36], off, side), "exit", thirteen=False)
                               if x["name"] == "step_with_the_20s_line_on_its_side")["says"]
    assert f(3, "short") == "close"       # bid steps up (against a short) with the line 0.733 above zero
    assert f(39, "short") == "stay"       # bid steps down (with a short)
    assert f(5, "short") == "stay"        # no step at this tick


# change: the real sell, trade 36, is read as the long it is NOT (only its side word is changed; every tick is as stored), to give the long side of the exit form
def test_n5_the_exit_form_of_the_step_piece_with_the_side_word_changed_to_long_on_the_real_ticks_of_a_sell(real_windows):
    from tools.decider import closing_options as co, closing_pieces as cp
    f = lambda off, side: next(x for x in cp.read_by_kind(_state(co, real_windows[36], off, side), "exit", thirteen=False)
                               if x["name"] == "step_with_the_20s_line_on_its_side")["says"]
    assert f(3, "long") == "stay"         # bid steps up: not against a long
    assert f(39, "long") == "close"       # bid steps down (against a long) with the line -0.333 below zero


def test_p9_the_32_rules_are_entered_one_for_each_opening_and_each_close_with_builder_470s_kinds():
    from tools.decider import closing_options as co, closing_pieces as cp
    from tools.decider import research_rules_pieces as rp
    scratch = {}
    cp.register_rules(PLATFORM_RULES, into=scratch)
    assert len(scratch) == 64
    kinds = {(r["rule"], r["table_column"]): r["kind"] for r in rp.pieces_table(PLATFORM_RULES)}
    said = {"entry": ("entry",), "hold": ("hold",), "exit": ("exit",)}
    for rule in sorted({k[0] for k in kinds}):
        for what, col in (("opening", "fires"), ("close", "closes")):
            o = scratch[f"rule_{rule}_{what}"]
            k = kinds[(rule, col)]
            assert (o.kind == said[k]) if k in said else (o.kind == () and k in o.kind_note and "not said in its file" in o.mechanism), (rule, what, k, o.kind)
    n = {"entry": 0, "hold": 0, "exit": 0, "not said": 0}
    for o in scratch.values():
        n[o.kind[0] if o.kind else "not said"] += 1
    assert n == {"entry": 26, "hold": 2, "exit": 32, "not said": 4}, n      # 26 + CX11 and CX12; 30 closes + CX05 and CX06 openings; the 4 not said
    assert {o.name for o in scratch.values() if not o.kind} == {"rule_CX13_opening", "rule_CX14_opening", "rule_CX05_close", "rule_CX06_close"}
    for o in scratch.values():
        assert o.reads and o.mechanism and o.code and o.saying and not [c for c in o.reads if "after." in c]


# SEPARATED: a real record changed. change: the rules-say table's own word for a rule at a real tick (`buy`, `sell`, `buy+sell`, `none`; its
# `closes` column True) is written as the journal's signal row of that rule at that tick (kind signal, rule, side, action `open` for an entry rule,
# the file's own `when_confirmed` word for a manager, `close` for a close, the tick's received time): the run program hands these rows as `signals_now`.
def _signals_from_the_table(ticks, platform):
    import glob
    import pyarrow.parquet as pq
    pos = [t.position for t in ticks]
    files = sorted(glob.glob(str(RULES_SAY / "calc-rules_say-20231002-part*.parquet")))
    if not files:
        pytest.skip(f"no rules-say table at {RULES_SAY}")
    names = [n for n in pq.read_schema(files[0]).names if n.endswith(("__fires", "__closes"))]
    out = {}
    for f in files:
        t = pq.read_table(f, columns=["position_on_tape"] + names, filters=[("position_on_tape", ">=", min(pos)), ("position_on_tape", "<=", max(pos))]).to_pydict()
        for k, p in enumerate(t["position_on_tape"]):
            out[p] = {n: t[n][k] for n in names}
    return out


def test_p9_each_rule_entry_says_on_real_ticks_what_the_rules_say_table_holds_for_that_rule(walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    import json
    _, ticks = walked
    table = _signals_from_the_table(ticks, PLATFORM_RULES)
    manager = {r: json.load(open(PLATFORM_RULES / "paper_platform" / "rules" / f"{r}.json")).get("when_confirmed") for r in
               [p.stem for p in (PLATFORM_RULES / "paper_platform" / "rules").glob("*.json")]}
    spoke, closes = {}, {}
    for i, t in enumerate(ticks):
        row = table.get(t.position)
        assert row is not None, t.position
        now = []
        for key, v in row.items():
            rule, col = key.split("__")
            if col == "fires" and v != "none":
                for side in v.split("+"):
                    now.append(dict(kind="signal", rule=rule, side=side, action=manager[rule] or "open", received=t.received_ns, trade_id="t"))
            if col == "closes" and v:
                ending = "exit" if manager[rule] not in (None, "exit") else "close"        # the action the engine journals for this rule's ending
                now.append(dict(kind="signal", rule=rule, action=ending, received=t.received_ns, trade_id="t", side=None))
        st = _at(co, ticks, i, "long", signals_now=now, carried_at=dict(signals_now=(t.received_ns, t.position)))
        got = {e["name"]: e for e in cp.read_pieces(st, rules=True)}
        for key, v in row.items():
            rule, col = key.split("__")
            if col != "fires":
                continue
            e = got[f"rule_{rule}_opening"]
            sides = set(v.split("+")) - {"none"}
            kind = e["kind"]
            if not sides:
                want = {"entry": "no reading", "hold": "no reading", "exit": "stay"}.get(kind[0] if kind else "", "no reading")
            elif kind == ["entry"]:
                want = {"buy": "up", "sell": "down"}[next(iter(sides))] if len(sides) == 1 else "no reading"
            elif kind == ["hold"]:
                want = "stay" if "buy" in sides else "no reading"            # the trade here is a long: a hold piece on its side
            elif kind == ["exit"]:
                want = "close" if "buy" in sides else "stay"                 # an exit piece on the trade's side (a long: buy)
            else:
                want = "no reading"
            assert e["says"] == want, (rule, v, kind, e["says"], want, i)
            spoke[(rule, e["says"])] = spoke.get((rule, e["says"]), 0) + 1
        for key, v in row.items():                                          # the closes: only the rule of the open trade (CL11 here) reads its own close
            rule, col = key.split("__")
            if col == "closes":
                e = got[f"rule_{rule}_close"]
                want = "no reading" if rule != "CL11" or e["kind"] == [] else ("close" if v else "stay")
                assert e["says"] == want, (rule, v, e["says"], want, i)
                closes[(rule, e["says"])] = closes.get((rule, e["says"]), 0) + 1
    print("RULE OPENINGS THAT SPOKE ON THESE TICKS (rule, saying): count", sorted(spoke.items()), "CLOSES:", sorted(closes.items()))
    assert any(k[1] not in ("no reading", "stay") for k in spoke), "no rule spoke on these 50 ticks"


def test_p10_the_table_has_a_line_for_each_piece_and_question_every_named_entry_exists_and_each_reason_begins_with_one_of_its_four_phrases():
    from tools.decider import closing_options as co, closing_pieces as cp
    keys = [r["piece"] for r in cp.TABLE]
    assert keys == [str(n) for n in range(12, 29)] + ["A4", "A6"] + [f"FRL {n}" for n in range(1, 21)], keys
    every = {**co.REGISTER, **cp.PIECES}
    scratch = {}
    cp.register_rules(PLATFORM_RULES, into=scratch)
    for r in cp.TABLE:
        assert bool(r["entries"]) != bool(r["why_not"]), r["piece"]            # an entry or a reason, never both and never neither
        for n in r["entries"]:
            assert n in every or n in scratch, (r["piece"], n)
        if r["why_not"]:
            assert r["why_not"].startswith(("no column known at its tick holds it: needs ", "a classification made afterwards",
                                            "a question with no reading on record", "a measure, not a piece")), r["piece"]
    assert {n for r in cp.TABLE for n in r["entries"]} >= set(NEW_PIECES + WIRING_PIECES)


def test_p11_how_the_decider_picks_is_unchanged_on_the_real_hold_calls_with_every_new_piece_read_beside_the_13(run, walked):
    """THE REAL RECORD, NOTHING CHANGED: each real hold call the run wrote for the first 50 rows (the ticks this check file already reads). The picking is
    given the 13 entries as the journal holds them and gives what the journal says; given the 13 and every new piece it gives the same action, the same
    picked name and the same 13 dispositions, and writes `not picked` and the picking in force on every other entry."""
    from tools.decider import closing_options as co, closing_pieces as cp
    _, rows, _, _ = run
    _, ticks = walked
    by_ns = {t.received_ns: i for i, t in enumerate(ticks)}
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls
    for c in calls:
        journaled = c["options"]
        bare = [{k: v for k, v in e.items() if k not in ("disposition", "picking")} for e in journaled]
        action, picked, plain = co.picking_as_run_9c738b13(bare)
        assert plain == journaled and action == c["outcome"] and (picked == "give_back") == (action == "close")
        i = by_ns[c["question"]["received"]]
        st = co.AtTick(question=c["question"], tick=ticks[i], before_tick=ticks[i - 1] if i else None, lines=None, rule_spec=None, stretch_end_ns=10 ** 30)
        pieces = cp.read_pieces(st, rules=True)
        action2, picked2, more = co.picking_as_run_9c738b13(bare + pieces)
        assert (action2, picked2) == (action, picked)
        assert more[:len(bare)] == journaled                                  # the 13's dispositions byte for byte
        assert len(more) == len(bare) + len(NEW_PIECES) + len(WIRING_PIECES) + 64
        assert all(e["disposition"].startswith("not picked: ") and e["picking"] == co.PICKING_IN_FORCE for e in more[len(bare):])
    print("REAL HOLD CALLS HELD TO THE PICKING:", len(calls))


# SEPARATED: a real record changed. change: ONE new entry's saying, read at a real tick of a real hold call whose give-back says stay, is changed from
# what the module gave to `close` (the entry's `says` only); nothing else of the call, the 13 or the picking is touched.
def test_p11_a_new_entry_saying_close_while_the_give_back_says_stay_does_not_close_the_trade(run, walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, rows, _, _ = run
    _, ticks = walked
    by_ns = {t.received_ns: i for i, t in enumerate(ticks)}
    stays = [c for c in rows if c["kind"] == "hold call" and next(e for e in c["options"] if e["name"] == "give_back")["says"] == "stay"]
    assert stays
    c = stays[0]
    bare = [{k: v for k, v in e.items() if k not in ("disposition", "picking")} for e in c["options"]]
    i = by_ns[c["question"]["received"]]
    st = co.AtTick(question=c["question"], tick=ticks[i], before_tick=ticks[i - 1] if i else None, lines=None, rule_spec=None, stretch_end_ns=10 ** 30)
    pieces = cp.read_pieces(st, rules=True)
    changed = [dict(e, says="close") if e["name"] == "step_with_the_20s_line_on_its_side" else e for e in pieces]
    assert [e["says"] for e in changed].count("close") == 1 and not [e for e in pieces if e["says"] == "close"]
    action, picked, out = co.picking_as_run_9c738b13(bare + changed)
    assert (action, picked) == ("stay", None) == (c["outcome"], None)
    said = next(e for e in out if e["name"] == "step_with_the_20s_line_on_its_side")
    assert said["says"] == "close" and said["disposition"].startswith("not picked: ") and "give-back" in said["disposition"] and said["picking"] == co.PICKING_IN_FORCE


def test_p12_each_new_entry_has_its_claim_written_beforehand_with_mechanism_falsifiers_and_the_columns_it_reads():
    from tools.decider import closing_options as co, closing_pieces as cp
    claims = cp.claims(PLATFORM_RULES, code_commit="0" * 40, artifact_sha256="0" * 64)
    scratch = {}
    cp.register_rules(PLATFORM_RULES, into=scratch)
    assert sorted(c["entry"] for c in claims) == sorted({**cp.PIECES, **scratch})
    for c in claims:
        o = {**cp.PIECES, **scratch}[c["entry"]]
        assert c["claim"]["claim_key"] == f"ticket50:entry:{o.name}"
        assert c["claim"]["mechanism"] and c["claim"]["falsifiers"] and c["claim"]["alternatives"]
        assert list(o.reads) == c["reads"] and not [x for x in c["reads"] if "after." in x]
        assert c["claim"]["outcome_visibility"]["outcome_seen"] in (True, False) and c["claim"]["rests_on"]


def test_p12_the_record_beside_the_entries_all_thirteen_pieces_and_the_counted_rules_declare_the_outcome_seen_and_carry_their_status():
    from tools.decider import closing_pieces as cp
    by = {c["entry"]: c["claim"] for c in cp.claims(PLATFORM_RULES, code_commit="0" * 40, artifact_sha256="0" * 64)}
    assert all(c["outcome_visibility"]["outcome_seen"] is True for c in by.values()), "the research counted every piece and every rule on the three research trade days"
    assert "DOES NOT STAND AS TOLD" in by["rule_CX03_opening"]["mechanism"] and "20 of 136" in by["rule_CX03_opening"]["mechanism"]
    for r in ("CX13", "CX14"):
        m = by[f"rule_{r}_opening"]["mechanism"]
        assert "THE DIPOLE'S SIDE COUNTED A SECOND TIME" in m and "withdrawn" in m
    for r in ("CX11", "CX12", "CX04"):
        assert any("11331" in g.get("quote", "") or g.get("line_start") in (11331, 11256) for g in by[f"rule_{r}_opening"]["rests_on"])
    assert all(any(g.get("line_start") == 11210 for g in c["rests_on"]) for n, c in by.items() if n.startswith("rule_"))
    for n in ("bid_run_direction_word", "ask_run_direction_word"):
        m = by[n]["mechanism"]
        assert "UNDER THE EXHAUSTION-LINE BASE ONLY" in m and "reads no exhaustion-line base" in m and "for the downs by ticks they move nothing" in m
    assert "a MEASURE" in by["ticks_held_since_the_start"]["mechanism"] and "no reading, always" in by["ticks_held_since_the_start"]["exact_claim"]
    assert "SECOND LEAD" in by["dipole_against_at_the_tick_before_the_start"]["mechanism"]
    assert "both against the trade at its start" in by["line_and_dipole_both_against_at_the_start"]["mechanism"]      # kept beside it, not replaced
    assert "same dipole" in by["dipole_against_at_the_start"]["mechanism"] and "O3c" in by["dipole_against_at_the_start"]["mechanism"]

