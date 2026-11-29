"""decider_v2 on real questions: the real journal of run 036ed575 (trade day 2023-10-02, its first minutes), read from the
markets-data record branch at the NAMED commit below, and packets made by the packet's own code (tools.kgraph.signal_packet).
No engine, no tape. Skipped with the reason when a checkout or the commit is missing.

WHAT IS REAL AND WHAT IS NOT. No real question carries a `state` yet (nothing has been run on the tape with the data depth in:
tests/agent_program/test_decider.py says so above its stand-in state). So each case below is a REAL question (a real signal row of the
journal: its rule, side, trade_id, received time, quote) with exactly one thing ADDED: a `state` and its two `lines`. The values in that
state are NOT market data; they are named inputs of a logic check (a sign, a size), used only inside a test's scratch folder, never
written to any record. Each case's `# change:` line names everything added or set."""

import ast
import copy
import json
import subprocess
from pathlib import Path

import pytest

from tools.decider.programs import decider_v1, decider_v2
from tools.decider.programs.decider_v2 import decide
from tools.kgraph import signal_packet as sp
from tools.kgraph.store import GraphStore

from .realrecords import data_root

RUN = "036ed57524584afdaeb0bc60be6aaa71"
# markets-data commit the journal is read at: the tip of origin/paper-runs/<RUN> when this file was written (a record branch; it holds the
# run's journal and nothing else, so it does not grow).
COMMIT = "55d8ab3d6590f4ab4403281793b7a39421c3ec61"
PLATFORM = Path("/home/user/paper-trading-platform")
SRC = Path(decider_v2.__file__)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = data_root()
    if not PLATFORM.exists():
        pytest.skip(f"no paper-trading-platform checkout at {PLATFORM}")
    r = subprocess.run(["git", "-C", str(root), "show", f"{COMMIT}:paper-trading/{RUN}/events.jsonl"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"the commit {COMMIT} is not in the markets-data checkout")
    path = tmp_path_factory.mktemp("j") / "events.jsonl"
    path.write_bytes(r.stdout)
    rows = sp.journal_from_file(path)
    return {"rows": rows, "opens": sp.open_sequences(rows), "store": GraphStore(root), "journal": path}


def _plain(world, rule, side):
    """A real open signal of this rule and side that v2's three state-free conditions do not skip (so what a case shows is the
    state's). Its packet is built with no question."""
    for s in world["opens"]:
        sig = next(r for r in world["rows"] if r["sequence"] == s)
        if sig["rule"] == rule and sig.get("side") == side:
            pk = sp.build(world["rows"], s, 6000, store=world["store"], platform_dir=PLATFORM)
            if not decide(pk)["why"].startswith("["):      # no state in this packet: the answer is the cannot-read skip, not a condition's
                return s, sig
    pytest.skip(f"no real open signal of {rule} {side} that is not already skipped")


def _state(m, now, before, bid_size, ask_size, width=20, dip=None, dip_width=60):
    flow = {"width": width * 10**9, "trades": [], "size": [0, 0], "value": now}
    return {"inputs": {"strategy_inputs": {"dipole": {"width": dip_width * 10**9, "trades": [], "size": [0, 0], "value": dip},
                                           "exhaustion": flow},
                       "tick": {"received": m, "bid": 10, "ask": 11, "trade": True, "price": 10, "aggressor": "B",
                                "dipole": dip, "exhaustion": now, "dipole_before": None, "exhaustion_before": before,
                                "exhaustion_prior_read": None, "settlement": False, "quote_facts": [], "leg": None},
                       "previous_trade_tick": {}},
            "book": {"bid": [dict(price=10, size=bid_size, orders=1, queue=[])] if bid_size is not None else [],
                     "ask": [dict(price=11, size=ask_size, orders=1, queue=[])] if ask_size is not None else []},
            "left_out": [], "known_at_tape_ns": m}


def case(world, rule, side, now=None, before=None, bid_size=5, ask_size=5, width=20, dip=None, dip_width=60):
    # change: the real signal row's question gets `state` (a stand-in: exhaustion value `now`, its value just before `before`, first-level
    # sizes `bid_size` and `ask_size`, the line's width `width`, the 60-second line's value `dip` and width `dip_width`) and `lines` (the same two values); every one of these values is
    # named by the case and is not market data. Nothing else of the question or the journal is changed.
    s, sig = _plain(world, rule, side)
    m = sig["received"]
    q = dict(sequence=s, rule=rule, side=side, trade_id=sig["trade_id"], tape_received_ns=m, exchange_ns=m - 5,
             journal=str(world["journal"]),
             lines={"dipole": {"value": dip, "width_s": dip_width}, "exhaustion": {"value": now, "width_s": width}},
             state=_state(m, now, before, bid_size, ask_size, width, dip, dip_width))
    pk = sp.build(world["rows"], s, 6000, store=world["store"], platform_dir=PLATFORM, question=q)
    assert sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"]) == []
    return pk


def _valid(a, pk):
    assert set(a) == {"action", "why", "rests_on"} and a["action"] in ("take", "skip")
    assert isinstance(a["why"], str) and a["why"] and "\n" not in a["why"]
    ids = {l["source"] for l in pk["lines"]}
    assert a["rests_on"] and set(a["rests_on"]) <= ids


def test_a_packet_with_no_state_is_answered_as_v1_answers_it_except_its_divergence_skip_and_its_take(world):
    n = 0
    for s in world["opens"]:
        pk = sp.build(world["rows"], s, 6000, store=world["store"], platform_dir=PLATFORM)
        a, b = decide(pk), decider_v1.decide(pk)
        _valid(a, pk)
        assert decide(pk) == a
        if b["why"].startswith("[divergence]"):
            continue
        n += 1
        assert a["rests_on"][:1] == b["rests_on"][:1]
        if b["action"] == "skip":
            assert a["action"] == "skip" and a["why"] == b["why"]
        else:       # v1 takes here; v2 cannot read the state at the tick, so it skips and says what is missing (Greg, 2026-11-29)
            assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ) and "holds no state" in a["why"]
    assert n


def test_a_real_signal_row_whose_packet_holds_no_state_gives_skip_with_the_cannot_read_why(world):
    for s in world["opens"]:
        pk = sp.build(world["rows"], s, 6000, store=world["store"], platform_dir=PLATFORM)
        a = decide(pk)
        if not a["why"].startswith("["):        # not skipped by one of the three state-free conditions
            break
    else:
        pytest.skip("every real open signal is skipped by a state-free condition")
    assert not any(l["source"].startswith("state:") for l in pk["lines"]) and not pk.get("state")
    _valid(a, pk)
    assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ)
    assert "holds no state at the signal's tick" in a["why"] and not a["why"].startswith(decider_v2.TAKE_WHY)


def test_a_packet_with_no_signal_line_gives_skip_with_the_cannot_read_why(world):
    pk = copy.deepcopy(case(world, "CL03", "buy"))
    pk["lines"] = [l for l in pk["lines"] if l.get("section") != "signal"]
    a = decide(pk)
    assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ) and "holds no signal line" in a["why"]
    assert a["rests_on"] == []


def test_divergence_at_the_tick_is_a_sign_for_a_with_the_move_rule(world):
    for rule, side, against, with_it in (("CL03", "buy", -0.1, 0.1), ("CL03", "sell", 0.1, -0.1), ("CL01", "sell", 0.3, -0.3),
                                         ("CL06", "buy", -0.9, 0.9)):
        pk = case(world, rule, side, now=against)
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith("[divergence-at-tick]") and "state:exhaustion" in a["rests_on"]
        assert decide(case(world, rule, side, now=with_it))["action"] == "take"


def test_divergence_has_no_threshold_the_smallest_nonzero_value_counts_and_zero_or_empty_does_not(world):
    assert decide(case(world, "CL03", "buy", now=-1e-9))["why"].startswith("[divergence-at-tick]")
    assert decide(case(world, "CL03", "buy", now=0.0))["action"] == "take"
    a = decide(case(world, "CL03", "buy", now=None))
    assert a["action"] == "take" and a["why"].startswith(decider_v2.TAKE_WHY)


def test_divergence_is_read_only_for_the_20_second_line_and_only_for_the_with_the_move_rules(world):
    assert decide(case(world, "CL03", "buy", now=-0.5, width=60))["action"] == "take"       # not the 20-second line
    for rule, side in (("CL04", "buy"), ("CL05", "sell"), ("CL17", "buy")):   # not in WITH_THE_MOVE
        pk = case(world, rule, side, now=-0.5 if side == "buy" else 0.5)
        assert not decide(pk)["why"].startswith("[divergence-at-tick]")
    # CL10's own SIDE line reads "BUY for a run up. SELL for a run down. (With the price.)" (platform rules/CL10.json at 28d4dbb): its
    # trade is with the move, so conditions 4, 5 and 6 read it; condition 7 does not (its trigger is the dipole on the other side).
    assert "CL10" in decider_v2.WITH_THE_MOVE
    for kw, start in ((dict(now=-0.5), "[divergence-at-tick]"), (dict(now=0.2, before=0.6), "[leader-weakening]"),
                      (dict(bid_size=5, ask_size=7), "[book-against]")):
        assert decide(case(world, "CL10", "buy", **kw))["why"].startswith(start)


def test_the_leader_weakening_is_a_move_toward_balance_on_the_trades_own_side_not_a_crossing(world):
    for rule, side, before, now in (("CL03", "buy", 0.6, 0.2), ("CL03", "sell", -0.6, -0.2), ("CL16", "buy", 0.6, 0.0)):
        pk = case(world, rule, side, now=now, before=before)
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith("[leader-weakening]")
        assert {"state:exhaustion", "state:before"} <= set(a["rests_on"])
    for side, before, now in (("buy", 0.6, 0.6), ("buy", 0.2, 0.6), ("buy", -0.6, 0.2), ("buy", None, 0.2), ("sell", 0.6, -0.2)):
        assert decide(case(world, "CL03", side, now=now, before=before))["action"] == "take"
    crossed = decide(case(world, "CL03", "buy", now=-0.1, before=0.6))          # crossing: the divergence read, not this one
    assert crossed["why"].startswith("[divergence-at-tick]")


def test_the_dipole_line_against_the_trade_is_a_sign_of_the_60_second_line(world):
    for rule, side, against, with_it in (("CL03", "buy", -0.1, 0.1), ("CL03", "sell", 0.1, -0.1), ("CL16", "buy", -0.9, 0.9),
                                         ("CL01", "sell", 0.4, -0.4)):
        pk = case(world, rule, side, dip=against)
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith("[dipole-against]") and "state:dipole" in a["rests_on"]
        assert decide(case(world, rule, side, dip=with_it))["action"] == "take"
    assert decide(case(world, "CL03", "buy", dip=-1e-9))["why"].startswith("[dipole-against]")      # no threshold
    assert decide(case(world, "CL03", "buy", dip=0.0))["action"] == "take"
    assert decide(case(world, "CL03", "buy", dip=None))["action"] == "take"
    assert decide(case(world, "CL03", "buy", dip=-0.5, dip_width=20))["action"] == "take"          # not the 60-second line


def test_the_dipole_condition_is_for_the_with_the_move_rules_and_the_20_second_divergence_comes_first(world):
    for rule, side in (("CL10", "buy"), ("CL04", "buy"), ("CL05", "sell"), ("CL17", "buy")):
        assert not decide(case(world, rule, side, dip=-0.5 if side == "buy" else 0.5))["why"].startswith("[dipole-against]")
    both = decide(case(world, "CL03", "buy", now=-0.2, dip=-0.5))
    assert both["why"].startswith("[divergence-at-tick]")


def test_the_book_leaning_against_the_trade_is_a_sign_of_the_first_levels(world):
    for rule, side, bid, ask in (("CL03", "buy", 5, 7), ("CL03", "sell", 7, 5), ("CL15", "sell", 2, 1)):
        pk = case(world, rule, side, bid_size=bid, ask_size=ask)
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith("[book-against]")
        assert {"state:book:bid:1", "state:book:ask:1"} <= set(a["rests_on"])
    for side, bid, ask in (("buy", 7, 5), ("buy", 5, 5), ("sell", 5, 7), ("sell", 5, 5)):
        assert decide(case(world, "CL03", side, bid_size=bid, ask_size=ask))["action"] == "take"
    for bid, ask in ((None, 7), (5, None)):                                       # a side with no level: nothing to read
        assert decide(case(world, "CL03", "buy", bid_size=bid, ask_size=ask))["action"] == "take"


def test_a_book_level_cut_from_the_text_is_read_from_the_packets_structure(world):
    pk = case(world, "CL03", "buy", bid_size=5, ask_size=7)
    cut = copy.deepcopy(pk)
    cut["lines"] = [l for l in cut["lines"] if not l["source"].startswith("state:book")]
    a = decide(cut)
    _valid(a, cut)       # rests_on names only ids that are in the packet: the cut lines are not
    assert a["action"] == "skip" and a["why"].startswith("[book-against]") and "state:book:ask:1" not in a["rests_on"]
    assert "state.book" in a["why"]       # the field the sizes were read from is named in the why


def test_a_value_read_from_a_field_and_not_a_line_names_that_field_and_no_line_that_is_not_in_the_packet(world):
    # change: the real packet's `state:` lines (dipole, exhaustion, both book levels) are cut out of its `lines`, so the values are read
    # from `flow_lines` and `state.book`; the stand-in values are those of the case; nothing else is changed.
    for kw, start, field in ((dict(now=-0.5), "[divergence-at-tick]", "flow_lines"), (dict(dip=-0.5), "[dipole-against]", "flow_lines"),
                             (dict(bid_size=5, ask_size=7), "[book-against]", "state.book")):
        pk = case(world, "CL03", "buy", **kw)
        cut = copy.deepcopy(pk)
        cut["lines"] = [l for l in cut["lines"] if not l["source"].startswith(("state:dipole", "state:exhaustion", "state:book"))]
        a = decide(cut)
        _valid(a, cut)
        assert a["action"] == "skip" and a["why"].startswith(start) and field in a["why"], a
        assert not any(i.startswith("state:") and i not in {l["source"] for l in cut["lines"]} for i in a["rests_on"])
    cut = copy.deepcopy(case(world, "CL03", "buy", now=0.4, dip=0.3, bid_size=7, ask_size=5))
    cut["lines"] = [l for l in cut["lines"] if not l["source"].startswith(("state:dipole", "state:exhaustion", "state:book"))]
    a = decide(cut)
    _valid(a, cut)
    assert a["action"] == "take" and not {"state:dipole", "state:exhaustion", "state:book:bid:1", "state:book:ask:1"} & set(a["rests_on"])


def test_the_two_no_ground_cases_are_two_named_things_and_a_signal_with_its_state_and_nothing_against_is_take(world):
    assert decider_v2.CANNOT_READ_ACTION == "skip" and decider_v2.STANDS_ACTION == "take"
    pk = case(world, "CL03", "buy")        # the state is there (a stand-in, marked), nothing in it speaks against the signal
    a = decide(pk)
    _valid(a, pk)
    assert a["action"] == "take" and a["why"] == decider_v2.TAKE_WHY       # the words tools/kgraph/ingest_decisions.py ties a take by
    assert decider_v2.TAKE_WHY == "no ground in the packet to skip; the rule's own signal stands"


def test_a_take_names_every_line_it_read(world):
    a = decide(case(world, "CL03", "buy", now=0.4, before=0.4, bid_size=7, ask_size=5, dip=0.3))
    assert a["action"] == "take" and {"state:exhaustion", "state:before", "state:dipole", "state:book:bid:1",
                                                      "state:book:ask:1"} <= set(a["rests_on"])


def test_an_earlier_read_counts_only_if_it_is_of_the_20_second_line_and_not_later_than_the_signals_tick(world):
    base = case(world, "CL03", "buy", now=0.2, before=0.6)
    assert decide(base)["why"].startswith("[leader-weakening]")
    # change: the real packet's `state.inputs.strategy_inputs.exhaustion.width` (the width of the flow `exhaustion_before` was read
    # from) is set to 60 seconds in nanoseconds; the 20-second `state:exhaustion` line and every other field stay as they were.
    pk = copy.deepcopy(base)
    pk["state"]["inputs"]["strategy_inputs"]["exhaustion"]["width"] = 60 * 10**9
    a = decide(pk)
    assert a["action"] == "take" and "state:before" not in a["rests_on"]          # as an absent earlier read: no leader-weakening
    # change: the packet's `flow_lines.exhaustion.width_s` is set to 60 (the line stays at 20); nothing else is changed.
    pk = copy.deepcopy(base)
    pk["flow_lines"]["exhaustion"]["width_s"] = 60
    assert decide(pk)["action"] == "take"
    # change: the `state:exhaustion` line's `width_s` text is set to 60 (the `flow_lines` stay); with no 20-second line
    # at the tick there is no earlier read of it either (the divergence, which also needs the line, is not read).
    pk = copy.deepcopy(base)
    next(l for l in pk["lines"] if l["source"] == "state:exhaustion")["text"] = "state:exhaustion | exhaustion; value=0.2; width_s=60"
    assert decide(pk)["action"] == "take"
    # the time: `_exhaustion_before` on a `state:before` line that is known after the signal's tick is an absent read; at or before it, read.
    by_id = {l["source"]: l for l in base["lines"]}
    t = _tick(base)
    # change: the `state:before` line's `known_at_ns` is set to the tick plus one, then the tick minus one (a direct call; `decide`
    # would stop earlier on the state's time, so this is the reader's own check).
    for when, counted in ((t + 1, False), (t, True), (t - 1, True), (None, False)):
        by = {k: dict(v) for k, v in by_id.items()}
        by["state:before"]["known_at_ns"] = when
        got = decider_v2._exhaustion_before(base, by, t)
        assert got == ((0.6, "state:before") if counted else (None, None)), (when, got)


def _tick(pk):
    return next(l for l in pk["lines"] if l.get("section") == "signal")["known_at_ns"]


def test_a_state_whose_time_is_not_the_signals_tick_is_not_read_the_cannot_read_skip(world):
    base = case(world, "CL03", "buy", now=-0.5)         # read on its own, this state skips on the divergence
    t = _tick(base)
    assert decide(base)["why"].startswith("[divergence-at-tick]") and all(
        l["known_at_ns"] == t for l in base["lines"] if l["source"].startswith("state:"))
    # change: every `state:` line of the real packet gets `known_at_ns` set (earlier than the signal's tick by one, later by one, or
    # holding no time) and so does the packet's `state` `known_at_tape_ns`; nothing else of the packet is changed.
    for new_time in (t - 1, t + 1, None):
        pk = copy.deepcopy(base)
        for l in pk["lines"]:
            if l["source"].startswith("state:"):
                l["known_at_ns"] = new_time
        pk["state"]["known_at_tape_ns"] = new_time
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ), a
        assert "time" in a["why"] and not a["why"].startswith("[")
    # change: one single `state:` line (state:book:ask:1) gets its `known_at_ns` set to the tick plus one; nothing else is changed.
    pk = copy.deepcopy(base)
    next(l for l in pk["lines"] if l["source"] == "state:book:ask:1")["known_at_ns"] = t + 1
    a = decide(pk)
    assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ) and "state:book:ask:1" in a["rests_on"]
    # change: the packet's `lines` lose every `state:` line and its `state` gets `known_at_tape_ns` set to the tick plus one.
    pk = copy.deepcopy(base)
    pk["lines"] = [l for l in pk["lines"] if not l["source"].startswith("state:")]
    pk["state"]["known_at_tape_ns"] = t + 1
    assert decide(pk)["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ)


def test_a_signal_with_no_buy_or_sell_side_cannot_be_read_the_cannot_read_skip(world):
    base = case(world, "CL03", "buy")
    assert decide(base)["action"] == "take"
    # change: the real signal line's text loses its `side=buy` field (once cut out whole, once set to `side=empty`, once to a word
    # that is neither buy nor sell); nothing else of the packet is changed.
    for repl in ("", "side=empty; ", "side=hold; "):
        pk = copy.deepcopy(base)
        sig = next(l for l in pk["lines"] if l.get("section") == "signal")
        assert "side=buy; " in sig["text"]
        sig["text"] = sig["text"].replace("side=buy; ", repl)
        a = decide(pk)
        _valid(a, pk)
        assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ) and "side" in a["why"], a


def test_pure_and_never_raises(world):
    pk = case(world, "CL03", "buy", now=-0.2)
    before = json.dumps(pk, sort_keys=True)
    assert decide(pk) == decide(pk) and json.dumps(pk, sort_keys=True) == before
    for bad in (None, {}, {"lines": None}, {"lines": [None, 3]}, {"lines": [{"text": 5, "source": "x"}]},
                {"lines": [{"section": "signal", "text": "x", "source": "s"}]}, "text", 7,
                {"lines": [{"section": "signal", "text": "p | rule=CL03; side=buy", "source": "s"}], "state": "x",
                 "flow_lines": 5}):
        a = decide(bad)
        assert a["action"] == "skip" and a["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ)


def test_the_program_carries_no_number_but_zero_and_one():
    """No threshold: every number in the code is 0 or 1 (an index, a sign, a count); the 20-second line is named by the string "20"."""
    nums = {n.value for n in ast.walk(ast.parse(SRC.read_text())) if isinstance(n, ast.Constant)
            and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}
    assert nums <= {0, 1}, nums
    text = SRC.read_text()
    assert "-0.20" not in text and "65" not in text
    assert "import tools" not in text and "from tools" not in text      # run in -I mode with no Markets code on the path
