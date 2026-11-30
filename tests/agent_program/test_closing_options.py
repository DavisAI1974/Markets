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
              "line_and_dipole_both_against_at_the_start", "dipole_against_at_the_tick_before_the_start",
              "line_has_crossed_zero_since_the_start"]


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
    assert [n for n in cp.PIECES if not n.startswith("rule_")] == NEW_PIECES
    for n, o in cp.PIECES.items():
        assert o.mechanism and o.saying and o.code and o.reads
        assert (o.kind and set(o.kind) <= set(co.KINDS)) or o.kind_note, n      # a kind, or the rule file's own words for it
        assert not [c for c in o.reads if c.startswith("after.") or ".after." in c]
        if not n.startswith("rule_"):
            assert set(o.columns_made_by) == set(o.reads), (n, set(o.reads) ^ set(o.columns_made_by))
            assert all(":" in v for v in o.columns_made_by.values())
    assert not set(cp.PIECES) & set(co.REGISTER)


def _ref(t, tb, side_long, opened=None, opened_before=None, held=None):
    """The saying each new piece should give from the stored values alone, written here apart from the module: {name: says}."""
    bs, as_ = t.row.get("best_bid_size"), t.row.get("best_ask_size")
    qr = (t.per_tick.get("calc-quote_runs") or [{}])[0]
    ex, dp = _line(t, "exhaustion_20s"), _line(t, "dipole_60s")
    sign = lambda v: None if v is None or v == 0 else (1 if v > 0 else -1)
    me = 1 if side_long else -1
    out = {}
    out["size_larger_at_the_best_quotes"] = "no reading" if None in (bs, as_) or bs == as_ else "up" if bs > as_ else "down"
    out["quote_run_goes_on_with_the_larger_size"] = ("up" if None not in (bs, as_) and qr.get("bid_run_direction") == "up" and bs > as_ else
                                                      "down" if None not in (bs, as_) and qr.get("ask_run_direction") == "down" and as_ > bs else "no reading")
    out["bid_run_direction_word"] = qr.get("bid_run_direction") if qr.get("bid_run_direction") in ("up", "down") else "no reading"
    out["ask_run_direction_word"] = qr.get("ask_run_direction") if qr.get("ask_run_direction") in ("up", "down") else "no reading"
    out["line_with_the_trade_while_the_dipole_is_against"] = ("no reading" if None in (ex, dp) or not ex or not dp else
                                                               "stay" if sign(ex) == me and sign(dp) == -me else "no reading")
    out["line_against_the_trade_once_the_dipole_is_with"] = ("no reading" if None in (ex, dp) else
                                                              "close" if sign(ex) == -me and sign(dp) == me else "stay")
    out["ticks_held_since_the_start"] = "no reading" if held is None else "stay"
    xo = None if opened is None else _line(opened, "exhaustion_20s")
    do = None if opened is None else _line(opened, "dipole_60s")
    out["line_on_the_other_side_at_the_start"] = "stay" if sign(xo) == -me else "no reading"
    out["line_and_dipole_both_against_at_the_start"] = "stay" if sign(xo) == -me and sign(do) == -me else "no reading"
    db = None if opened_before is None else _line(opened_before, "dipole_60s")
    out["dipole_against_at_the_tick_before_the_start"] = "stay" if sign(db) == -me else "no reading"
    out["line_has_crossed_zero_since_the_start"] = "stay" if sign(xo) is not None and sign(ex) == -sign(xo) else "no reading"
    return out


def test_p8_each_new_piece_says_on_every_real_tick_what_the_stored_values_say_for_a_long_and_for_a_short(walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, ticks = walked
    seen = {}
    for side in ("long", "short"):
        for i in range(2, len(ticks)):
            st = _at(co, ticks, i, side, opened_tick=ticks[1], opened_before_tick=ticks[0], ticks_held=i - 1)
            want = _ref(ticks[i], ticks[i - 1], side == "long", ticks[1], ticks[0], i - 1)
            got = {e["name"]: e for e in cp.read_pieces(st) if e["name"] in want}
            assert {k: v["says"] for k, v in got.items()} == want, (side, i)
            for e in got.values():
                assert e["reason"] and e["kind"] and isinstance(e["reading"], dict)
                seen[(e["name"], e["says"])] = seen.get((e["name"], e["says"]), 0) + 1
    print("SAYINGS SEEN ON THE REAL TICKS (piece, saying): count", sorted(seen.items()))
    silent = [n for n in NEW_PIECES if not any(k[0] == n and k[1] != "no reading" for k in seen)]
    print("PIECES THAT SAID ONLY `no reading` ON THESE 50 REAL TICKS (their saying is laid against the stored values in the tests that follow):", silent)
    assert len(silent) < len(NEW_PIECES) // 2, silent        # the sayings above were laid against the stored values tick by tick, for most pieces on both sides


def test_p8_a_piece_that_needs_the_opening_tick_says_no_reading_when_it_is_not_carried(walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, ticks = walked
    got = {e["name"]: e for e in cp.read_pieces(_at(co, ticks, 10))}
    for n in ("ticks_held_since_the_start", "line_on_the_other_side_at_the_start", "line_and_dipole_both_against_at_the_start",
              "dipole_against_at_the_tick_before_the_start", "line_has_crossed_zero_since_the_start"):
        assert got[n]["says"] == "no reading" and "not carried" in got[n]["reason"], n


def test_p8_an_entry_piece_is_read_with_no_trade_open_and_a_hold_or_exit_piece_says_no_reading_then(walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, ticks = walked
    for i in range(1, len(ticks)):
        st = co.AtTick(question={}, tick=ticks[i], before_tick=ticks[i - 1], lines=None, rule_spec=None, stretch_end_ns=10 ** 30)
        got = {e["name"]: e for e in cp.read_pieces(st)}
        want = _ref(ticks[i], ticks[i - 1], True)
        for n in ("size_larger_at_the_best_quotes", "quote_run_goes_on_with_the_larger_size", "bid_run_direction_word", "ask_run_direction_word"):
            assert got[n]["says"] == want[n] and got[n]["says"] in ("up", "down", "no reading")
        for n, o in cp.PIECES.items():
            if o.kind and "entry" not in o.kind and not n.startswith("rule_"):
                assert got[n]["says"] == "no reading" and "no trade is open" in got[n]["reason"], n


def test_p8_the_step_piece_reads_the_quote_runs_step_lines_first_known_at_the_tick(walked):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, ticks = walked
    n_steps = 0
    for i in range(1, len(ticks)):
        steps = [r for l, r in ticks[i].facts if l == co.FACTS and r.get("fact") == "step" and r.get("move") in ("run of the best bid", "run of the best ask")]
        ex = _line(ticks[i], "exhaustion_20s")
        st = co.AtTick(question={}, tick=ticks[i], before_tick=ticks[i - 1], lines=None, rule_spec=None, stretch_end_ns=10 ** 30)
        e = next(x for x in cp.read_pieces(st) if x["name"] == "step_with_the_20s_line_on_its_side")
        ons = {s["direction"] for s in steps if ex and ((s["direction"] == "up") == (ex > 0))}
        assert e["says"] == (next(iter(ons)) if len(ons) == 1 else "no reading"), i
        n_steps += len(steps)
        for side in ("long", "short"):                                      # the exit form: a step against the trade, the line on the step's side
            ex_ = next(x for x in cp.read_by_kind(_at(co, ticks, i, side), "exit", thirteen=False) if x["name"] == "step_with_the_20s_line_on_its_side")
            against = "down" if side == "long" else "up"
            want = "close" if any(s["direction"] == against and ex and ((against == "up") == (ex > 0)) for s in steps) else \
                "no reading" if steps and ex is None else "stay"
            assert ex_["says"] == want, (side, i)
    assert n_steps, "no step line of a quote run was first known on these ticks"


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
                now.append(dict(kind="signal", rule=rule, action="close", received=t.received_ns, trade_id="t", side=None))
        st = _at(co, ticks, i, "long", signals_now=now)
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


def test_p10_none_dropped_in_silence_every_piece_12_to_28_and_every_further_research_item_has_its_line():
    from tools.decider import closing_options as co, closing_pieces as cp
    keys = [r["piece"] for r in cp.TABLE]
    assert keys == [str(n) for n in range(12, 29)] + [f"FRL {n}" for n in range(1, 21)], keys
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
    assert {n for r in cp.TABLE for n in r["entries"]} >= set(NEW_PIECES)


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
        assert len(more) == len(bare) + 12 + 64
        assert all(e["disposition"].startswith("not picked: ") and e["picking"] == co.PICKING_IN_FORCE for e in more[len(bare):])
    print("REAL HOLD CALLS HELD TO THE PICKING:", len(calls))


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
