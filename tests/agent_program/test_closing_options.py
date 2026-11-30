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


def test_p3_the_sayings_taken_together_against_the_second_deciders_answer_on_the_whole_packet(run):
    """Every tick where they differ is listed with both; none is hidden: the count printed is the count of the lines flagged."""
    _, _, holds, _ = run
    assert [h for h in holds if h["compared"]], "no trade held at these ticks had an opening signal line of its own"
    listed = []
    for h in [h for h in holds if h["compared"]]:
        closes = [e["name"] for e in h["entries"] if e["says"] == "close" and e["name"] in h["program_order"]]
        first = next((n for n in h["program_order"] if n in closes), None)
        assert h["combined_first_close"] == first
        assert h["differs"] == (h["whole_tag"] != h["combined_tag"])
        if h["differs"]:
            listed.append((h["position"], h["whole"], h["entries"]))
    print("TICKS WHERE THE ENTRIES AND THE WHOLE PACKET DIFFER:", len(listed), "OF", len([h for h in holds if h["compared"]]), "COMPARED;", len([h for h in holds if not h["compared"]]), "calls of managers' trades not compared")
    for item in listed:
        print(json.dumps(item))


# ------------------------------------------------------------------------------------------------ SEPARATED: a trade held
# change: the real opening signals of the first 50 rows (the journal rows of the run above) are carried to each LATER real tick
# of the 50 rows, as if the trade they opened were held there. The ONLY stand-in is the platform's question: its quote is the
# tick's own real best bid and best offer, the trade is one contract held on the signal's side, and its give-back and rule-close
# readings are blank (no open profit, no signal), because those two readings are the platform's and not what is laid here. The
# 50 rows hold the opening signals of CX01, CL09, CL10 and CL11; of these only CL10 is a rule the second decider's grounds 4 to 6
# read, and the check lays every entry on each of them.
def test_p3_the_second_deciders_entries_against_the_whole_packet_on_real_ticks_with_real_opening_signals(run, folder):
    from tools.decider import closing_options as co, feed_rows as fr, row_deciders as rd
    folder_run, rows, _, _ = run
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, base.FIRST)
    w = fr.walk(folder, base.DAY, base.FROM_NS, to_ns)
    try:
        ticks = list(w)
    finally:
        w.close()
    signals = [r for r in rows if r["kind"] == "signal" and r.get("action") == "open"]
    assert {s["rule"] for s in signals} >= {"CL10"}
    differ, said, n = [], {}, 0
    for sig in signals:
        for i, t in enumerate(ticks):
            if t.received_ns < sig["received"]:
                continue
            q = dict(rule=sig["rule"], trade_id=sig["trade_id"], side="long" if sig["side"] == "buy" else "short", contracts=1,
                     received=t.received_ns, best_bid=t.row["best_bid"], best_offer=t.row["best_ask"],
                     rule_close=dict(signalled=False, reason=None, received=None),
                     give_back=dict(fraction="1/5", open_profit=0, highest_open_profit=0, armed=False, would_close=False))
            lines = rd.build_packet(sig, rows, sig["run"], t, ticks[i - 1] if i else None, None)["lines"]
            st = co.AtTick(question=q, tick=t, before_tick=ticks[i - 1] if i else None, lines=lines, rule_spec=None, stretch_end_ns=to_ns)
            entries = co.read_all(st)
            cmp = co.compare_with_whole(st, entries)
            n += 1
            for e in entries:
                said[(sig["rule"], e["name"], e["says"])] = said.get((sig["rule"], e["name"], e["says"]), 0) + 1
            if cmp["differs"]:
                differ.append((sig["rule"], t.position, cmp, [(e["name"], e["says"]) for e in entries]))
    assert n > 50
    print("ENTRIES AGAINST THE WHOLE PACKET, REAL TICKS AFTER REAL OPENING SIGNALS:", n, "asked;", len(differ), "differ")
    for d in differ:
        print(json.dumps(d))
    for k in sorted(said):
        if k[1].startswith(("o3", "second")):
            print(k, said[k])
    assert not differ or all(d[2]["whole_tag"] != d[2]["combined_tag"] for d in differ)
