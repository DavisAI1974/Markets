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
    r = base._run(base._command(folder, data, platform, "--first", str(base.FIRST), "--plan", CALL_PLAN))
    assert r.returncode == 0, r.stderr[-2000:]
    (folder_run,) = list((data / "paper-trading").iterdir())
    rows = [json.loads(l) for l in (folder_run / "events.jsonl").read_text().splitlines()]
    holds = [json.loads(l) for l in (folder_run / "holds.jsonl").read_text().splitlines()]
    ticks = [json.loads(l) for l in (folder_run / "ticks.jsonl").read_text().splitlines()]
    return folder_run, rows, holds, ticks


def test_p2_every_entry_gives_a_saying_on_every_tick_of_an_open_trade(run):
    from tools.decider import closing_options as co
    _, rows, holds, ticks = run
    calls = [r for r in rows if r["kind"] == "hold call"]
    assert calls, "no trade was held at any of the first 50 rows: there is no tick of an open trade to read"
    for c in calls:
        assert c["outcome"] in ("stay", "close") and [e["name"] for e in c["options"]] == EXPECTED, c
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
            [(e["name"], e["says"]) for e in c["options"] if e["name"] != "give_back_also_before_profit"]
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
        assert [e["name"] for e in h["entries"]] == EXPECTED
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
        assert [e["name"] for e in offered] == [n for n in EXPECTED if n not in ("rule_close", "give_back")]
        assert set(q) >= {"rule_close", "give_back"}                       # the two the platform reads itself
        for e in offered:
            assert {"says", "reason", "read", "reading"} <= set(e) and "disposition" not in e   # a reading, before any picking
        answered = {e["name"]: e for e in c["options"]}
        assert list(answered) == EXPECTED
        for e in offered:                                                  # the question's reading is the answer's entry's reading
            a = answered[e["name"]]
            assert all(a[k] == e[k] for k in ("says", "reason", "read", "reading"))
            assert a["disposition"] == "picked" or a["disposition"].startswith("not picked: ")
