"""The Markets side of the mailbox handshake (tools/decider). Real records only: the journal of run 0f33fec4... from
its record branch (git show into a scratch folder). No engine, no tape, no model. An answer written by a check is
not market data; everything else here is the real journal. markets-data is only read."""

import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from tools.decider import answer as answer_cmd, next as next_cmd, serve
from tools.kgraph import signal_packet as sp
from tools.kgraph.store import GraphStore, markets_data_root

R0 = "0f33fec49f8c4905b6c212912077d439"
BUDGET = 6000
PLATFORM_CHECKOUT = Path("/home/user/paper-trading-platform")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    try:
        root = markets_data_root()
    except FileNotFoundError as e:
        pytest.skip(f"no markets-data checkout: {e}")
    plat = root.parent / "paper-trading-platform"
    if not (plat / ".git").exists():
        pytest.skip(f"no paper-trading-platform checkout at {plat}")
    r = subprocess.run(["git", "-C", str(root), "show",
                        f"origin/paper-runs/{R0}:paper-trading/{R0}/events.jsonl"], capture_output=True)
    if r.returncode:
        pytest.skip(f"no record branch for {R0} in {root}")
    journal = tmp_path_factory.mktemp("journal") / "events.jsonl"
    journal.write_bytes(r.stdout)
    rows = sp.journal_from_file(journal)
    opens = sp.open_sequences(rows)
    return dict(root=root, plat=str(plat), journal=journal, rows=rows, store=GraphStore(root),
                picks=[opens[0], opens[len(opens) // 2], opens[-1]])


def _question(world, box_root, seq):
    """question.json as the platform writes it: its own MailboxDecider when it imports cleanly, else its keys."""
    sig = next(r for r in world["rows"] if r["sequence"] == seq)
    q = dict(sequence=seq, rule=sig["rule"], side=sig.get("side"), trade_id=sig["trade_id"],
             tape_received_ns=sig["received"], journal=str(world["journal"]))
    try:
        sys.path.insert(0, str(PLATFORM_CHECKOUT))
        from paper_platform.answers import MailboxDecider
    except Exception:
        MailboxDecider = None
    finally:
        if str(PLATFORM_CHECKOUT) in sys.path:
            sys.path.remove(str(PLATFORM_CHECKOUT))
    if MailboxDecider is None:
        (box_root / f"q-{seq}").mkdir(parents=True)
        serve.write_json(box_root / f"q-{seq}" / "question.json", q)       # by its documented keys
        return q
    t = threading.Thread(target=lambda: MailboxDecider(box_root, 0.3, poll_s=0.05).ask(q))
    t.start()
    t.join()
    return q


def _mailbox(world, tmp_path, seqs=None):
    mb = tmp_path / "mb"
    mb.mkdir()
    for s in (seqs or world["picks"]):
        q = _question(world, mb, s)
        # the platform's own ask timed out and left its question; its none answer is not the file under check
    for s in (seqs or world["picks"]):
        (mb / f"q-{s}" / "answer.json").unlink(missing_ok=True)
    return mb


def _server(world, mb):
    return serve.Server(mb, world["root"], world["plat"], BUDGET, "run:0090")


def _decide(mb, seq, **d):
    serve.write_json(mb / f"q-{seq}" / "decision.json", d)


def _lines(mb):
    return [json.loads(l) for l in (mb / "decisions.jsonl").read_text().splitlines()]


def test_brief_holds_the_packet_and_passes_the_leak_check(world, tmp_path, capsys):
    mb = _mailbox(world, tmp_path)
    _server(world, mb).once()
    sizes = []
    for s in world["picks"]:
        brief = (mb / f"q-{s}" / "brief.md").read_text()
        q = json.loads((mb / f"q-{s}" / "question.json").read_text())
        pk = sp.build(world["rows"], s, BUDGET, store=world["store"], platform_dir=world["plat"], question=q)
        assert pk["text"] in brief and pk["sha256"] in brief
        assert sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"]) == []
        assert "hold until the trade gives back 20% of its highest open profit" in brief
        assert not (mb / f"q-{s}" / "answer.json").exists()
        sizes.append((s, len(brief) // 4, pk["tokens_estimated"]))
    print("\nbrief tokens (chars/4), packet tokens:", sizes)


def test_valid_decision_becomes_an_answer_the_platform_accepts(world, tmp_path):
    mb = _mailbox(world, tmp_path)
    srv = _server(world, mb)
    srv.once()
    s = world["picks"][0]
    ids = json.loads((mb / f"q-{s}" / "packet.json").read_text())["ids"]
    _decide(mb, s, action="take", why="The signal line stands and the rule line fits it.", rests_on=ids[:2])
    srv.once()
    a = json.loads((mb / f"q-{s}" / "answer.json").read_text())
    assert a["id"] == f"decision-{s}" and a["action"] == "take" and a["asked_at_sequence"] == s and a["by"] == "run:0090"
    assert set(a["packet"]) == {"sha256", "tokens"}
    try:
        sys.path.insert(0, str(PLATFORM_CHECKOUT))
        from paper_platform.answers import validate, validate_decision
    except Exception as e:
        pytest.skip(f"the platform checkout cannot be imported: {type(e).__name__}")
    finally:
        if str(PLATFORM_CHECKOUT) in sys.path:
            sys.path.remove(str(PLATFORM_CHECKOUT))
    assert validate(a) is None and validate_decision(a, s) is None


@pytest.mark.parametrize("which,decision,reason", [
    ("id", dict(action="take", why="Because.", rests_on=["journal#999999999"]), "not in the packet"),
    ("none", dict(action="take", why="Because."), "rests_on"),
    ("empty", dict(action="take", why="Because.", rests_on=[]), "rests_on"),
    ("action", dict(action="close", why="Because.", rests_on=["X"]), "take or skip"),
])
def test_invalid_decision_is_kept_and_answered_skip(world, tmp_path, which, decision, reason):
    s = world["picks"][1]
    mb = _mailbox(world, tmp_path, [s])
    srv = _server(world, mb)
    srv.once()
    _decide(mb, s, **decision)
    srv.once()
    box = mb / f"q-{s}"
    assert reason in json.loads((box / "decision.rejected.json").read_text())["reason"]
    a = json.loads((box / "answer.json").read_text())
    assert a["action"] == "skip" and a["why"].startswith("the decider's answer was not valid: ") and reason in a["why"]
    line, = _lines(mb)
    assert line["answered_by"] == "this code" and line["action"] == "skip"


def test_a_breaching_packet_is_refused_and_answered_skip(world, tmp_path, monkeypatch):
    s = world["picks"][1]
    mb = _mailbox(world, tmp_path, [s])
    later = next(r for r in world["rows"] if r["sequence"] > s and r["kind"] == "signal")

    def breaching(rows, sequence, budget, store, platform_dir, question=None):
        pk = sp.build(rows, sequence, budget, store=store, platform_dir=platform_dir, question=question)
        ln = sp.row_line(later, later["run"])           # a later row, handed over through the seam
        ln["section"] = "same_rule"
        pk["lines"].append(ln)
        pk["text"] = sp.render(pk)
        return pk

    monkeypatch.setattr(serve, "build_packet", breaching)
    _server(world, mb).once()
    box = mb / f"q-{s}"
    assert not (box / "brief.md").exists()
    assert json.loads((box / "refused.json").read_text())["breach"]
    a = json.loads((box / "answer.json").read_text())
    assert a["action"] == "skip" and a["why"].startswith("the packet failed its own leak check: ")
    line, = _lines(mb)
    assert line["answered_by"] == "this code" and line["skip_reason"].startswith("the packet failed")


KEYS = {"sequence", "rule", "side", "trade_id", "tape_received_ns", "packet_sha256",
        "packet_tokens_estimated_chars_div_4", "lines_in", "lines_cut", "action", "why", "rests_on", "by",
        "wall_ms_question_to_decision", "answered_by", "skip_reason", "program_sha256",
        "state_given", "state_sha256", "state_matches_journal", "book_levels_bid", "book_levels_ask", "dipole",
        "exhaustion", "layers_in_packet", "rests_on_layers"}


def test_one_line_a_question_and_a_second_pass_writes_nothing_new(world, tmp_path):
    mb = _mailbox(world, tmp_path)
    srv = _server(world, mb)
    srv.once()
    for s in world["picks"]:
        ids = json.loads((mb / f"q-{s}" / "packet.json").read_text())["ids"]
        _decide(mb, s, action="skip", why="The packet gives no ground to take.", rests_on=ids[:1])
    srv.once()
    lines = _lines(mb)
    assert [l["sequence"] for l in lines] == world["picks"]
    assert all(set(l) == KEYS and l["answered_by"] == "the decider" and l["by"] == "run:0090" for l in lines)
    before = {p: p.read_bytes() for p in mb.rglob("*") if p.is_file()}
    assert _server(world, mb).once() == 0
    assert before == {p: p.read_bytes() for p in mb.rglob("*") if p.is_file()}


def test_next_and_answer_round_trip(world, tmp_path, capsys):
    mb = _mailbox(world, tmp_path, world["picks"][:2])
    srv = _server(world, mb)
    assert next_cmd.main(["--mailbox", str(mb)]) == 0
    assert "none is waiting" in capsys.readouterr().out
    srv.once()
    first = world["picks"][0]
    assert next_cmd.main(["--mailbox", str(mb)]) == 0
    out = capsys.readouterr().out
    assert f"signal journal sequence {first};" in out
    ids = json.loads((mb / f"q-{first}" / "packet.json").read_text())["ids"]
    assert answer_cmd.main(["--mailbox", str(mb), "--sequence", str(first), "--action", "skip",
                            "--why", "No ground to take.", "--rests-on", ids[0]]) == 0
    capsys.readouterr()
    srv.once()
    assert json.loads((mb / f"q-{first}" / "answer.json").read_text())["action"] == "skip"
    assert next_cmd.main(["--mailbox", str(mb)]) == 0
    assert f"signal journal sequence {world['picks'][1]};" in capsys.readouterr().out


# ---- piece 4: a decider program, the same door ------------------------------------------------------------

import hashlib

REPO = Path(__file__).resolve().parents[2]
SKIP_ALL = REPO / "tools" / "decider" / "programs" / "skip_all.py"


def _program_server(world, mb, path, timeout=5.0):
    return serve.Server(mb, world["root"], world["plat"], BUDGET, "unused", program=path, program_timeout_s=timeout)


def test_skip_all_answers_three_real_questions_through_the_same_door(world, tmp_path):
    mb = _mailbox(world, tmp_path)
    srv = _program_server(world, mb, SKIP_ALL)
    srv.once()
    lines = _lines(mb)
    assert [l["sequence"] for l in lines] == world["picks"]
    sha = hashlib.sha256(SKIP_ALL.read_bytes()).hexdigest()
    for l in lines:
        assert set(l) == KEYS and l["action"] == "skip" and l["answered_by"] == "the program"
        assert l["program_sha256"] == sha and l["by"].startswith("program:skip_all.py@")
        a = json.loads((mb / f"q-{l['sequence']}" / "answer.json").read_text())
        assert a["action"] == "skip" and a["by"] == l["by"] and a["why"] == "no decider logic has been written yet"
        assert l["rests_on"][0].startswith(("journal#", "rule:"))
    assert srv.once() == 0


@pytest.mark.parametrize("name,body,reason", [
    ("raises", "def decide(packet):\n    raise RuntimeError('boom')\n", "raised"),
    ("sleeps", "import time\ndef decide(packet):\n    time.sleep(30)\n", "longer than"),
    ("badid", "def decide(packet):\n    return {'action': 'take', 'why': 'Because.', 'rests_on': ['nope#1']}\n",
     "not in the packet"),
])
def test_a_bad_program_is_answered_skip_with_the_reason(world, tmp_path, name, body, reason):
    prog = tmp_path / f"{name}.py"
    prog.write_text(body)
    s = world["picks"][0]
    mb = _mailbox(world, tmp_path, [s])
    _program_server(world, mb, prog, timeout=1.5).once()
    a = json.loads((mb / f"q-{s}" / "answer.json").read_text())
    assert a["action"] == "skip" and a["why"].startswith("the decider's answer was not valid: ") and reason in a["why"]
    line, = _lines(mb)
    assert line["answered_by"] == "this code" and line["by"].endswith("@uncommitted")


def test_the_program_is_handed_the_packet_and_nothing_a_path_or_a_store_can_come_from(world, tmp_path):
    prog = tmp_path / "echo.py"
    prog.write_text("import json, os, sys\n"
                    "def decide(packet):\n"
                    "    assert set(os.environ) <= {'LC_CTYPE'} and not os.listdir('.') and 'tools' not in sys.modules\n"
                    "    return {'action': 'skip', 'why': 'Echo.', 'rests_on': [packet['lines'][0]['source']]}\n")
    s = world["picks"][0]
    pk = sp.build(world["rows"], s, BUDGET, store=world["store"], platform_dir=world["plat"])
    got, reason = serve.run_program(prog, pk, 5)
    assert reason is None and got["action"] == "skip"
    assert pk["path"] == "signal_v1"                     # the packet's own name, not a place on disk
    assert not any(w in k for k in pk for w in ("store", "journal", "dir", "platform", "file")), sorted(pk)
    assert "/home/" not in json.dumps(pk) and "markets-data" not in json.dumps(pk)


# ---- the data depth: the engine's state at the signal, and every layer ---------------------------------------------
#
# THE REAL SHAPE OF A REAL STATE IS NOT KNOWN until one pass of the tape has been taken (nothing has been run on tape,
# so no real question carries a `state` yet). Everything below uses a STAND-IN state, built here by hand in the shape
# the platform's `_state_at` builds (and its own test_answers.py stand-ins): `inputs` {strategy_inputs, tick,
# previous_trade_tick}, `book` {bid, ask} of {price, size, orders, queue}, `left_out`, `known_at_tape_ns`. Its values
# are NOT market data: they are named stand-ins, used only inside a test's scratch folder, never written to any
# record. The real journal rows (and their real times) are the only real data used here.

STAND_IN_LEVELS = 150


def _stand_in_state(moment, levels=STAND_IN_LEVELS):
    """A STAND-IN state (not market data), shaped as session._state_at builds it."""
    trades = [[moment - i, 0, 1, ["stand-in", i]] for i in range(300)]
    return {
        "inputs": {
            "strategy_inputs": {
                "dipole": {"width": 60 * 10**9, "trades": trades, "size": [300, 0], "value": 1.0},
                "exhaustion": {"width": 20 * 10**9, "trades": [], "size": [0, 0], "value": None},
                "quotes": {"counts": {"stand_in": 1}}, "start": 1, "end": 2, "end_of_day": 3, "last_received": moment},
            "tick": {"position": 5, "received": moment, "exchange": moment - 5, "bid": 10, "ask": 11, "trade": True,
                     "price": 10, "aggressor": "B", "dipole": 1.0, "exhaustion": None, "dipole_before": 0.5,
                     "exhaustion_before": None, "exhaustion_prior_read": None, "settlement": False,
                     "quote_facts": [{"quote": "best bid", "fact": "run started", "direction": "up", "price_now": 10},
                                     {"quote": "best ask", "fact": "run started", "direction": "up", "price_now": 11}],
                     "leg": [3, "up", 4, 9, 10, 2]},
            "previous_trade_tick": {"position": 4}},
        "book": {"bid": [dict(price=10 - i, size=5, orders=1, queue=[[i, 5]]) for i in range(levels)],
                 "ask": [dict(price=11 + i, size=5, orders=1, queue=[[i, 5]]) for i in range(levels)]},
        "left_out": [{"name": "engine.cl", "reason": "stand-in"}],
        "known_at_tape_ns": moment,
        "conditions": {"stand_in_layer_added_later": 1},        # a layer the platform adds later is passed through
    }


def _stand_in_question(world, seq, **over):
    sig = next(r for r in world["rows"] if r["sequence"] == seq)
    m = sig["received"]
    q = dict(sequence=seq, rule=sig["rule"], side=sig.get("side"), trade_id=sig["trade_id"], tape_received_ns=m,
             exchange_ns=m - 5, journal=str(world["journal"]),
             lines={"dipole": {"value": 1.0, "width_s": 60}, "exhaustion": {"value": None, "width_s": 20}},
             state=_stand_in_state(m))
    q.update(over)
    return q


def _build(world, q, budget=BUDGET):
    return sp.build(world["rows"], q["sequence"], budget, store=world["store"], platform_dir=world["plat"], question=q)


def test_stand_in_state_text_holds_the_two_lines_first_then_facts_leg_and_the_book_with_ids(world):
    q = _stand_in_question(world, world["picks"][1])
    pk = _build(world, q)
    text = pk["text"]
    assert sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"]) == []
    heads = [i for i, l in enumerate(text.splitlines()) if l.isupper() or l.startswith("THE ")]
    assert text.index("THE DATA AT THE SIGNAL") < text.index("THE TWO LINES AT THIS RUN'S EARLIER") < text.index("THE SIGNAL:")
    body = text.split("THE DATA AT THE SIGNAL")[1].splitlines()[1:]
    assert body[0].startswith("state:dipole | ") and body[1].startswith("state:exhaustion | ")
    assert "value=1.0; width_s=60; bought=300; sold=0" in body[0] and "value=empty; width_s=20" in body[1]
    ids = {l["source"] for l in pk["lines"]}
    assert {"state:dipole", "state:exhaustion", "state:tick", "state:before", "state:leg", "state:book:bid:1",
            "state:book:ask:1", "state:fact:best_bid:run_started", "state:fact:best_ask:run_started"} <= ids
    assert all(l["known_at_ns"] == pk["moment_ns"] for l in pk["lines"] if l["source"].startswith("state"))
    assert "bid=10; ask=11" in text and "leg_number=3; direction=\"up\"" in text
    assert "mid" not in text.split("NOT IN THIS PACKET")[0].lower().replace("middle", "")      # no mid price anywhere
    # the book is cut for want of budget, and the foot counts it, per side, with the whole in state.json named
    shown_bid = sum(1 for i in ids if i.startswith("state:book:bid:"))
    assert 0 < shown_bid < STAND_IN_LEVELS
    assert f"bid {STAND_IN_LEVELS - shown_bid} of {STAND_IN_LEVELS}" in pk["foot"][3 - 1 + 1 - 1 + 1] or \
        any(f"bid {STAND_IN_LEVELS - shown_bid} of {STAND_IN_LEVELS}" in f for f in pk["foot"])
    assert pk["tokens_estimated"] <= BUDGET
    # the packet carries the state whole and unchanged, the two lines and the exchange time, as structure
    assert pk["state"] == q["state"] and pk["flow_lines"] == q["lines"] and pk["exchange_ns"] == q["exchange_ns"]


def test_no_layer_is_cut_to_nothing_and_every_layer_says_where_the_rest_is(world):
    q = _stand_in_question(world, world["picks"][1])
    pk = _build(world, q)
    assert {"state.inputs.strategy_inputs", "state.inputs.tick", "state.inputs.previous_trade_tick", "state.book.bid",
            "state.book.ask", "state.left_out", "state.known_at_tape_ns", "state.conditions"} <= set(pk["layers"])
    for name, lay in pk["layers"].items():
        assert lay["where"] in ("layers.json", "state.json"), name
        if lay["count"]:
            assert lay["in_text"] >= 1, f"{name} was cut to nothing"
    for name in pk["layers"]:
        if name.startswith("state."):
            assert f"layer:{name} | {pk['layers'][name]['count']} lines in all" in pk["text"]
    assert pk["layers"]["same_rule"]["rows"] and len(pk["layers"]["other_rules"]["rows"]) == pk["layers"]["other_rules"]["count"]
    assert pk["layers"]["other_rules"]["count"] > pk["layers"]["other_rules"]["in_text"]       # cut from the text, whole here
    # a small budget still gives every layer its name, its count and a line
    small = _build(world, q, 2600)
    assert all(l["in_text"] >= 1 for l in small["layers"].values() if l["count"])
    assert sp.leakage_check(small, store=world["store"], journal_rows=world["rows"]) == []


def test_the_two_lines_at_earlier_signals_come_from_the_journals_own_question_rows(world):
    opens = sp.open_sequences(world["rows"])
    s = opens[-1]
    rows = list(world["rows"])
    earlier = opens[-4:-1]
    for k, e in enumerate(earlier):                  # STAND-IN question rows (stand-in lines, the signals' real times)
        sig = next(r for r in rows if r["sequence"] == e)
        rows.append(dict(kind="question", sequence=e + 0.5, run=sig["run"], signal_sequence=e, rule=sig["rule"],
                         side=sig.get("side"), received=sig["received"],
                         lines={"dipole": {"value": 0.25 * k, "width_s": 60}, "exhaustion": {"value": None, "width_s": 20}}))
    rows.sort(key=lambda r: r["sequence"])
    q = _stand_in_question(world, s)
    pk = sp.build(rows, s, BUDGET, store=world["store"], platform_dir=world["plat"], question=q)
    qs = [l for l in pk["lines"] if l["section"] == "earlier_q"]
    assert [l["source"] for l in qs] == [f"q:{e}" for e in reversed(earlier)]                  # newest first
    assert "dipole=0.5; exhaustion=empty" in qs[0]["text"] and all(l["known_at_ns"] <= pk["moment_ns"] for l in qs)
    assert sp.leakage_check(pk, store=world["store"], journal_rows=rows) == []
    # a question row of a LATER signal is never a line; and a q line known after the moment breaches
    bad = json.loads(json.dumps(pk))
    bad["layers"]["earlier_q"]["rows"].append(dict(qs[0], source=f"q:{s - 1}", sequence=s - 1,
                                                    known_at_ns=pk["moment_ns"] + 1, text=f"q:{s - 1} | x"))
    assert any("after the moment" in b for b in sp.leakage_check(bad, store=world["store"]))


def test_a_state_from_another_tick_fails_the_leak_check_naming_both_times(world):
    s = world["picks"][1]
    q = _stand_in_question(world, s)
    other = dict(q["state"], known_at_tape_ns=q["tape_received_ns"] + 7)
    pk = _build(world, dict(q, state=other))
    out = sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"])
    assert any(str(q["tape_received_ns"] + 7) in b and str(q["tape_received_ns"]) in b and "another tick" in b for b in out), out
    pk2 = _build(world, dict(q, tape_received_ns=q["tape_received_ns"] - 3))
    assert any("tape_received_ns" in b for b in sp.leakage_check(pk2, store=world["store"]))


def test_a_row_known_after_the_moment_in_the_whole_layers_fails_the_check_even_when_not_in_the_text(world):
    pk = _build(world, _stand_in_question(world, world["picks"][1]))
    bad = json.loads(json.dumps(pk))
    row = dict(bad["layers"]["same_rule"]["rows"][-1])
    row.update(source="journal#999999", sequence=999999, known_at_ns=pk["moment_ns"] + 1)
    bad["layers"]["same_rule"]["rows"].append(row)
    out = sp.leakage_check(bad, store=world["store"])
    assert any("journal#999999" in b for b in out)
    bad2 = json.loads(json.dumps(pk))
    bad2["lines"][0]["known_at_ns"] = pk["moment_ns"] + 1                  # a state line known at another time
    assert any("not the signal's own tick" in b for b in sp.leakage_check(bad2, store=world["store"]))


EXPECTED_PLANES_2023_10_02 = {
    "calc-book_totals", "calc-chain_peaks", "calc-flow_peak", "calc-leg_peaks", "calc-move_steps", "calc-open_stories",
    "calc-outside_changes", "calc-peak_links", "calc-peak_story", "calc-quote_peaks", "calc-quote_runs", "calc-refills",
    "calc-research_columns", "calc-resting", "calc-sweeps", "calc-together", "calc-turn_peaks",
    "flow-60s-before-and-after-20231002.parquet", "old-defs-on-peaks-20231002.parquet", "peak-lives-20231002.parquet",
    "peaks-by-place-in-the-move-20231002.parquet",
}


def test_every_stored_plane_of_the_trade_day_is_named_in_the_foot_with_its_reason_and_none_is_placed(world):
    """ROOT's per-tick calc parquet parts live on the branches root-rows-<day> of markets-data, which are not in the
    checkout, so no row of them is placed (and none is read). Every layer found is named, with its reason."""
    names_wanted = EXPECTED_PLANES_2023_10_02
    for s in world["picks"]:
        pk = _build(world, _stand_in_question(world, s))
        named = {p["layer"] for p in pk["planes_not_placed"]}
        assert names_wanted <= named, sorted(names_wanted - named)
        extra = named - names_wanted
        # the rest are names a rule text's READS gives with no file of the day anywhere; each carries its reason
        assert all(p["reason"] for p in pk["planes_not_placed"])
        foot = "\n".join(pk["foot"])
        for n in named:
            assert n in foot, f"{n} is in no foot line"
        assert {"crypto-ng-tick-lean-60s", "research-humps"} <= named or {"crypto-ng-tick-lean-60s", "research-humps"} <= extra | named
        assert not any(l["section"] == "planes" for l in pk["lines"])
        print(f"\nseq {s}: layers {{name: rows}} =", {n: l["count"] for n, l in pk["layers"].items()})


def _afterwards_root(mb):
    """The root of the after-the-fact files (ruling on F3, 2026-11-29): beside the mailbox a decider is handed, not in it."""
    return mb.parent / f"{mb.name}-afterwards"


def _after_file(box):
    """Where the door writes the after-the-fact file of a question: under a root of its own, outside the mailbox."""
    return _afterwards_root(box.parent) / f"afterwards-{box.name}" / "afterwards_layers.json"


def _after_file_of_decision(mb, decision_id):
    """The after-the-fact file found from a decision's id alone (the learning side's way in), under the root of its own."""
    return _afterwards_root(mb) / f"afterwards-q-{int(decision_id.removeprefix('decision-'))}" / "afterwards_layers.json"


def _the_mailbox_holds_no_afterwards_file_and_names_no_path_to_the_root(mb):
    """No `afterwards` file is under the mailbox, and no file under it names the root (its path, or its name), read in
    1 MB pieces so that planes_since.json (hundreds of MB) is read whole too."""
    root = _afterwards_root(mb)
    assert root.exists() and mb.resolve() not in root.resolve().parents and root.resolve() not in mb.resolve().parents
    needles = [str(root).encode(), root.name.encode(), str(root.resolve()).encode()]
    keep = max(len(n) for n in needles) - 1
    for f in mb.rglob("*"):
        assert "afterwards" not in f.name, f
        if not f.is_file():
            continue
        tail = b""
        with open(f, "rb") as fh:
            while True:
                piece = fh.read(1 << 20)
                if not piece:
                    break
                chunk = tail + piece
                for n in needles:
                    assert n not in chunk, (f.name, n)
                tail = chunk[-keep:]


def _nothing_in_the_folder_points_to_the_afterwards_file(box):
    for f in box.rglob("*"):
        if f.is_file():
            t = f.read_text(errors="ignore").lower()
            assert "afterwards_layers" not in t and f"afterwards-{box.name}" not in t, f.name
            assert "afterwards" not in f.name


def _scratch_question(mb, q):
    box = mb / f"q-{q['sequence']}"
    box.mkdir(parents=True)
    serve.write_json(box / "question.json", q)
    return box


def test_the_door_writes_the_whole_layers_beside_the_brief_and_a_decision_may_name_any_id(world, tmp_path):
    s = world["picks"][1]
    q = _stand_in_question(world, s)
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    srv = _server(world, mb)
    srv.once()
    assert json.loads((box / "state.json").read_text()) == q["state"]
    layers = json.loads((box / "layers.json").read_text())
    pk = _build(world, q)
    assert len(layers["other_rules"]["rows"]) == pk["layers"]["other_rules"]["count"] > pk["layers"]["other_rules"]["in_text"]
    brief = (box / "brief.md").read_text()
    assert "state.json" in brief and "layers.json" in brief
    cut_book = f"state:book:ask:{STAND_IN_LEVELS}"                       # not in the text, in the packet
    assert cut_book not in brief
    cut_row = layers["other_rules"]["rows"][-1]["source"]
    _decide(mb, s, action="skip", why="Named across layers.",
            rests_on=["state:dipole", cut_book, "state.inputs.strategy_inputs/dipole.trades[299]", cut_row])
    srv.once()
    a = json.loads((box / "answer.json").read_text())
    assert a["action"] == "skip" and a["by"] == "run:0090"
    line, = _lines(mb)
    assert line["rests_on_layers"] == {"state:dipole": "data_at_signal", cut_book: "data_at_signal",
                                       "state.inputs.strategy_inputs/dipole.trades[299]": "state.inputs.strategy_inputs",
                                       cut_row: "other_rules"}
    assert line["layers_in_packet"] == {n: l["count"] for n, l in pk["layers"].items()}
    assert line["state_given"] is True and line["state_sha256"] == sp.state_sha256(q["state"])
    assert line["book_levels_bid"] == line["book_levels_ask"] == STAND_IN_LEVELS
    assert line["dipole"] == 1.0 and line["exhaustion"] is None and line["state_matches_journal"] is None
    # an id that is in no layer is still refused
    s2 = world["picks"][0]
    box2 = _scratch_question(mb, _stand_in_question(world, s2))
    srv.once()
    _decide(mb, s2, action="skip", why="Wrong id.", rests_on=["state.book.bid/[9999]"])
    srv.once()
    assert "not in the packet" in json.loads((box2 / "answer.json").read_text())["why"]


def test_the_journals_state_digest_must_agree_with_the_questions_state(world, tmp_path):
    s = world["picks"][1]
    q = _stand_in_question(world, s)
    sig = next(r for r in world["rows"] if r["sequence"] == s)
    for good in (True, False):
        journal = tmp_path / f"events-{good}.jsonl"                     # a scratch copy with a stand-in question row
        rows = [json.dumps(r) for r in world["rows"] if r["sequence"] <= s]
        rows.append(json.dumps(dict(kind="question", sequence=s + 1, run=sig["run"], signal_sequence=s, rule=sig["rule"],
                                    received=sig["received"],
                                    state_sha256=sp.state_sha256(q["state"]) if good else "0" * 64)))
        journal.write_text("\n".join(rows) + "\n")
        mb = tmp_path / f"mb-{good}"
        box = _scratch_question(mb, dict(q, journal=str(journal)))
        _server(world, mb).once()
        if good:
            assert (box / "brief.md").exists()
        else:
            assert not (box / "brief.md").exists() and "state_sha256" in json.dumps(json.loads((box / "refused.json").read_text()))
        line = [l for l in _lines(mb)] if not good else None
        if line:
            assert line[0]["state_matches_journal"] is False and line[0]["state_given"] is True


def test_a_program_is_handed_the_state_whole_and_the_two_lines(world, tmp_path):
    q = _stand_in_question(world, world["picks"][1])
    pk = _build(world, q)
    prog = tmp_path / "state_echo.py"
    prog.write_text("import json, hashlib\n"
                    "def decide(packet):\n"
                    "    s = json.dumps(packet['state'], sort_keys=True, separators=(',', ':')).encode()\n"
                    "    ok = packet['flow_lines']['dipole']['value'] == 1.0 and packet['exchange_ns'] and 'layers' in packet\n"
                    "    return {'action': 'skip', 'why': hashlib.sha256(s).hexdigest() + (' ok' if ok else ' bad'),\n"
                    "            'rests_on': ['state:dipole']}\n")
    got, reason = serve.run_program(prog, pk, 10)
    assert reason is None and got["why"] == sp.state_sha256(q["state"]) + " ok"


def test_without_a_question_the_packet_is_what_it_was(world):
    s = world["picks"][1]
    a = sp.build(world["rows"], s, BUDGET, store=world["store"], platform_dir=world["plat"])
    assert "layers" not in a and "state" not in a and "sections" not in a
    assert "THE DATA AT THE SIGNAL" not in a["text"] and sp.leakage_check(a, store=world["store"], journal_rows=world["rows"]) == []


def test_the_afterwards_file_is_written_beside_the_question_and_reaches_no_decider(world, tmp_path):
    """afterwards_layers.json: ROOT's after-the-fact columns, the events not yet known at the moment and the Peaks of the
    trade day, for learning after the fact. Not in the brief, not in the packet a program gets, and no id of it passes
    validation as a rests_on id."""
    s = world["picks"][2]
    q = _stand_in_question(world, s)
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    srv = _server(world, mb)
    srv.once()
    assert not (box / "afterwards_layers.json").exists() and _after_file(box).exists()
    _nothing_in_the_folder_points_to_the_afterwards_file(box)
    _the_mailbox_holds_no_afterwards_file_and_names_no_path_to_the_root(mb)
    doc = json.loads(_after_file(box).read_text())
    # joined by id: the file found from the decision's id is the one written for that question
    decision_id = f"decision-{q['sequence']}"
    found = _after_file_of_decision(mb, decision_id)
    assert found == _after_file(box) and json.loads(found.read_text())["decision_id"] == decision_id
    assert json.loads(found.read_text())["moment_ns"] == doc["moment_ns"]
    assert json.loads((box / "question.json").read_text())["sequence"] == q["sequence"] == int(decision_id.split("-")[1])
    assert doc["notice"] == sp.AFTERWARDS_NOTICE      # the file is written with its keys sorted, so it is the value that says it
    assert doc["known_only_afterwards"] is True and "may be given to a decider at the instant it decides" in doc["notice"]
    pk = _build(world, q)
    assert sp.afterwards_check(doc, pk["moment_ns"]) == []
    assert doc["dipole_cells_afterwards_columns"] and doc["peaks"] and doc["dipole_cells_held_back_columns"]
    assert {r["layer"] for r in doc["stored_planes_rows_later_than_the_moment_not_split"]} >= EXPECTED_PLANES_2023_10_02
    brief = (box / "brief.md").read_text()
    assert "afterwards" not in brief.lower().split("not in this packet")[0] and "afterwards_layers" not in brief
    assert "afterwards_layers" not in json.dumps(pk) and not any(k.startswith("afterwards") for k in pk)
    assert any("kept apart for learning after the fact" in f for f in pk["foot"])
    after_ids = [r["id"] for k in ("dipole_cells_afterwards_columns", "dipole_cells_held_back_columns", "peaks",
                                    "dipole_events_made_known_at_or_after_the_moment") for r in doc[k]]
    ids = serve.packet_ids(pk)
    assert after_ids and not any(i in ids for i in after_ids)
    _decide(mb, s, action="skip", why="Trying an id of the afterwards file.", rests_on=[after_ids[0]])
    srv.once()
    assert "not in the packet" in json.loads((box / "answer.json").read_text())["why"]
    # all three real signals of the run are in the first hour of the trade day, before its first dipole event, so every event
    # is "later" for them. The file's check must still refuse an event that WAS known: ask it of a later moment.
    late = 1696206036 * 10**9 + 100 * 10**9
    assert any("known before the moment" in b for b in sp.afterwards_check(dict(doc, moment_ns=late), late))


# ---- ROOT's stored planes known by the moment (the record branch root-rows-<day> of markets-data) ----------------
#
# The branch is read through git objects into memory. It is not in a markets-data checkout (a bare mirror of it is):
# set MARKETS_PLANES_GIT to a git dir that holds refs/.../root-rows-20231002, or the check is skipped with the reason.
# The three real opening signals are the first, middle and last of run 0f33fec4; the question state is the STAND-IN
# above (named, scratch only). The planes are real stored rows.

PLANES_BUDGET = None      # no budget: nothing is cut (tickets 44 and 50, F2); the foot alone holds every file of the branch
EXPECTED_ROOT_LAYERS = {
    'book-pictures', 'calc-book_totals', 'calc-chain_peaks', 'calc-chain_peaks-before', 'calc-chain_peaks-facts',
    'calc-chain_peaks-open-at-the-end', 'calc-flow_peak', 'calc-leg_peaks', 'calc-leg_peaks-facts',
    'calc-leg_peaks-open-at-the-end', 'calc-move_steps', 'calc-move_steps-facts', 'calc-open_stories',
    'calc-outside_changes', 'calc-outside_changes-facts', 'calc-peak_links', 'calc-peak_links-facts',
    'calc-peak_links-open-at-the-end', 'calc-peak_story', 'calc-peak_story-facts', 'calc-peak_story-open-at-the-end',
    'calc-quote_peaks', 'calc-quote_peaks-facts', 'calc-quote_runs', 'calc-quote_runs-facts',
    'calc-quote_runs-open-at-the-end', 'calc-refills', 'calc-refills-facts', 'calc-research_columns', 'calc-resting',
    'calc-resting-ahead', 'calc-resting-facts', 'calc-sweeps', 'calc-sweeps-facts', 'calc-sweeps-open-at-the-end',
    'calc-together', 'calc-together-facts', 'calc-together-open-at-the-end', 'calc-turn_peaks', 'calc-turn_peaks-facts',
    'calc-turn_peaks-open-at-the-end', 'crypto-ng-tick-humps', 'crypto-ng-tick-lean-60s', 'crypto-ng-tick-line-20s',
    'crypto-ng-tick-program-trades', 'crypto-ng-tick-tape-trades', 'crypto-ng-tick-turns', 'dipole-peaks',
    'dipole-peaks-facts', 'dipoles-pinned', 'info-measure', 'leg-renders-index', 'native-episodes', 'peak-lives',
    'research-humps', 'research-moves', 'research-trace-first-steps', 'rows', 'trade-legs-6pm-to-8pm-legs',
    'trade-legs-6pm-to-8pm-stretches', 'trade-legs-6pm-to-8pm-trades', 'trade-renders-index', 'vendor-restatements',
    # the three layers a stack reads at a start, placed beside the rows on 2026-12-27 (root-rows-20231002 16990a8)
    'stack-calls', 'stack-closes', 'stack-lines',
}


@pytest.fixture(scope="module")
def planes(world):
    import os
    for c in (os.environ.get("MARKETS_PLANES_GIT"), str(world["root"] / ".git")):
        if c and Path(c).exists():
            src = sp.PlaneSource(c)
            if src.commit("2023-10-02"):
                return src
    pytest.skip("no git dir holds the record branch root-rows-20231002 (set MARKETS_PLANES_GIT)")


def _build_p(world, planes, q):
    return sp.build(world["rows"], q["sequence"], PLANES_BUDGET, store=world["store"], platform_dir=world["plat"],
                    question=q, planes=planes)


def test_stored_planes_hold_only_rows_known_by_the_moment_and_every_layer_of_the_day_is_placed_or_named(world, planes):
    from tools.kgraph import known_at as ka
    commit, groups, _ = sp.plane_catalog(planes, "2023-10-02")
    apart = {k for k, ps_ in groups.items() if any(p.startswith("afterwards/") for p in ps_)}
    beside = set(groups) - apart
    assert beside == EXPECTED_ROOT_LAYERS, (sorted(beside - EXPECTED_ROOT_LAYERS), sorted(EXPECTED_ROOT_LAYERS - beside))
    # 2026-12-27: 650 layers, 584 of them apart (the 25 research layers placed under afterwards/ since 2026-12-25 had left the figures 622 and 559
    # behind the branch before the three stack layers were placed: reviewer run 1070); the three stack layers are placed by their entries
    assert len(groups) == 650 and len(apart) == 584
    by_entry = {k for k in groups if ka.placing_entry(k) is not None}        # the layers the table places in the packet
    # 50 of the 63 before, the program's trades with them now; 8 stored apart, two of those as CSV, which the packet does not read
    assert len(by_entry & beside) == 54 and len(by_entry & apart) == 8
    unread = {k for k in by_entry if sp.plane_layer(planes, commit, k, groups[k]) is None}
    assert unread == {"research-cases-price.csv", "research-cases.csv"}
    for s in world["picks"]:
        q = _stand_in_question(world, s)
        pk = _build_p(world, planes, q)
        assert sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"], planes=planes) == []
        placed = set(pk["planes"])
        named = {p["layer"] for p in pk["planes_not_placed"]}
        assert placed | named >= EXPECTED_ROOT_LAYERS and not placed & named
        assert placed == by_entry - unread and EXPECTED_ROOT_LAYERS - by_entry <= named   # each of the 63 layers: placed by its entry, or named
        assert not named & (apart - placed)                     # one stored apart and not placed is not named in a packet
        foot = "\n".join(pk["foot"])
        # a layer is in the foot by its name; a receipt or picture by its folder (said once, then "{") and its file name
        assert all((n in foot) if "/" not in n else (n.rpartition("/")[0] + "/{" in foot and n.rpartition("/")[2] in foot)
                   for n in named)
        assert {"crypto-ng-tick-lean-60s", "research-humps", "calc-quote_runs-facts", "calc-resting-facts",
                "calc-leg_peaks-facts", "calc-research_columns", "rows", "book-pictures"} <= placed
        assert "crypto-ng-tick-program-trades" in placed and "trade-renders-index" in named    # prices and fees stay out
        program_line = next(l["text"] for l in pk["lines"] if l.get("plane") == "crypto-ng-tick-program-trades")
        assert not [c for c in ("program_open_px", "program_close_px", "program_close_maker", "program_gross_bps",
                                "program_net_bps", "program_swing_bps", "end_received_ns") if f"{c}=" in program_line]
        plane_lines = [l for l in pk["lines"] if l["section"] == "planes"]
        assert {l["plane"] for l in plane_lines} == placed          # every placed layer: a line, its head
        assert [l["plane"] for l in plane_lines] == sorted(placed, key=sp.plane_order)      # the sheet's order
        assert all(l["known_at_ns"] <= pk["moment_ns"] for l in plane_lines)
        assert "mid" not in " ".join(l["text"] for l in plane_lines).replace("middle", "").lower()      # no mid price in any plane line, whole text
        assert pk["budget_tokens"] is None and pk["cut"] and not any(pk["cut"].values())
        # the whole of each layer's rows made known since the start, re-read from the stored files and checked a chunk at a time
        ps = sp.plane_state(planes, pk["trade_day"], pk["moment_ns"], pk["moment_position"])
        head = {"moment_ns": pk["moment_ns"], "moment_position": pk["moment_position"], "since_moment_ns": None,
                "since_position": None}
        got = {}
        for key in ps["layers"]:
            masks = sp.plane_since_masks(key, head, pk["moment_ns"], planes, pk["plane_source"])
            got[key] = 0
            for chunk in sp.plane_since_layer(planes, ps, key, None, pk["moment_ns"], pk["moment_position"]):
                assert sp.plane_since_rows_check(key, chunk, head, pk["moment_ns"], planes, pk["plane_source"], masks) == []
                got[key] += len(chunk)
        assert got == {k: i["count"] for k, i in ps["layers"].items()}
        print(f"\nseq {s} moment {pk['moment_ns']}: rows held {{layer: count}} =",
              {k: i['count'] for k, i in ps['layers'].items()}, "| named:", sorted(named))


def test_a_plane_row_one_after_the_moment_fails_the_check_and_is_no_id(world, planes):
    import numpy as np
    q = _stand_in_question(world, world["picks"][1])
    pk = _build_p(world, planes, q)
    key = "calc-resting-facts"
    info = pk["plane_ids"][key]
    lay = sp.plane_layer(planes, pk["plane_source"]["commit"], key, pk["plane_source"]["layers"][key]["paths"])
    nxt = int(np.flatnonzero(lay.eligible & (lay.known > pk["moment_ns"]))[0])           # the layer's first real row known after the moment
    assert lay.known[nxt] > pk["moment_ns"] and not sp._in_ranges(info["ranges"], nxt)
    bad = json.loads(json.dumps(pk))
    ln = next(l for l in bad["lines"] if l.get("plane") == key)
    ln.update(source=sp.plane_id(key, nxt), plane_row=nxt, known_at_ns=int(lay.known[nxt]),
              text=sp.plane_row_text(lay, key, nxt) + "; rest: planes_since.json")
    out = sp.leakage_check(bad, store=world["store"], planes=planes)
    assert any(f"row {nxt} of {key}" in b and "not at or before the signal's own tick" in b for b in out), out
    ids = serve.packet_ids(pk)
    newest = sp.plane_id(key, pk["plane_ids"][key]["ranges"][-1][1] - 1)
    assert newest in ids and sp.plane_id(key, nxt) not in ids      # the placed rows are the bound
    # a delta file carrying that row fails too
    doc = {"moment_ns": pk["moment_ns"], "since_moment_ns": None, "layers": {key: [
        {"id": sp.plane_id(key, nxt), "known_at_ns": int(lay.known[nxt]), "row": lay.row(nxt)}]}}
    assert any("after the moment" in b for b in sp.plane_since_check(doc, pk["moment_ns"]))
    # a layer whose count is wrong fails
    bad2 = json.loads(json.dumps(pk))
    bad2["plane_ids"][key]["count"] += 1
    assert any("counts" in b for b in sp.leakage_check(bad2, store=world["store"], planes=planes))


def test_a_real_row_within_256_ns_after_a_real_moment_is_not_placed(world, planes):
    """Times are whole nanoseconds. A stored row of calc-resting-facts that became known at T (read from its own cell
    known_received_time_ns, as a Python integer, not from the layer's `known`) is not placed at a moment of T-k for k = 1 to
    255: as float64 the two numbers at about 1.7e18 can compare equal (the spacing there is 256 ns)."""
    import numpy as np
    pk = _build_p(world, planes, _stand_in_question(world, world["picks"][1]))
    key = "calc-resting-facts"
    lay = sp.plane_layer(planes, pk["plane_source"]["commit"], key, pk["plane_source"]["layers"][key]["paths"])
    nxt = int(np.flatnonzero(lay.eligible & (lay.known > pk["moment_ns"]))[0])     # the layer's real next row: known after the moment
    t = int(lay.rows_at([nxt], columns=["known_received_time_ns"])[0]["known_received_time_ns"])
    assert t > pk["moment_ns"]
    for k in (1, 100, 255):
        moment = t - k
        assert not bool(lay.placed_mask(moment)[nxt]), f"row {nxt} known at {t} is placed at the moment {moment} ({k} ns before it)"
        assert t not in {int(x) for x in lay.known[lay.placed_mask(moment)]}, (t, moment)
        one = sp.plane_state(planes, pk["trade_day"], moment)["layers"][key]
        assert sp.plane_id(key, nxt) not in {
            r["id"] for ch in sp.plane_since_layer(planes, {"commit": pk["plane_source"]["commit"], "layers": {key: one}}, key,
                                                   None, moment) for r in ch}, (t, moment)
    assert bool(lay.placed_mask(t)[nxt])       # and the instant itself is placed


def _keys_of(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys_of(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys_of(v)


def test_no_text_or_file_a_decider_is_handed_carries_the_whole_day_row_count_of_a_placed_layer(world, planes, tmp_path):
    """A decider is told how many rows of a layer are placed, never how many are still to come. The count of the stored
    file for the whole trade day stays in the afterwards file (as rows_after, for learning only)."""
    import re as _re
    s = world["picks"][1]
    q = _stand_in_question(world, s)
    pk = _build_p(world, planes, q)
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes).once()
    handed_to_a_program = {k: v for k, v in pk.items() if k not in ("plane_ids", "plane_source")}
    texts = {"program packet": json.dumps(handed_to_a_program, sort_keys=True), "packet text": pk["text"]}
    docs = {}
    for f in box.iterdir():
        if f.is_file() and f.name != "question.json":
            if f.name == "planes_since.json":
                # the rows' own cells (hundreds of megabytes): its header is parsed; the whole text is searched for the two
                # names the whole-day count had, and no number in it is a count (every number in a row is a stored cell)
                t = f.read_text()
                assert '"of": ' not in t and '"of_in_the_stored_file"' not in t
                docs[f.name], bad = serve.read_planes_head(f)
                assert not bad
                continue
            texts[f.name] = f.read_text()
            if f.suffix == ".json":
                docs[f.name] = json.loads(texts[f.name])
    docs["program packet"] = handed_to_a_program
    for name, d in docs.items():
        bad = {k for k in _keys_of(d) if k in ("of", "of_in_the_stored_file")}
        assert not bad, (name, bad)
    big = 0
    for key, info in pk["plane_ids"].items():
        lay = sp.plane_layer(planes, pk["plane_source"]["commit"], key, pk["plane_source"]["layers"][key]["paths"])
        for name, t in texts.items():
            assert not _re.search(rf"\b{info['count']} of {lay.n}\b|\({lay.n} later|\bof {lay.n}\b", t), (name, key, lay.n)
            if lay.n >= 100000 and name in ("brief.md", "packet text", "program packet", "layers.json", "packet.json"):
                big += 1
                # no file of a decider names any layer with a row count, placed or not (tickets 44 and 50, F1): nothing is
                # taken out of the text before looking for the number
                assert not _re.search(r"\(\d+ rows\)", t), (name, _re.search(r".{0,150}\(\d+ rows\)", t).group(0))
                m = _re.search(rf"(?<![\d.:]){lay.n}(?![\d])", t)
                assert not m, (name, key, lay.n, t[max(0, m.start() - 150):m.end() + 60])
    assert all(x["rows"] is None for x in pk["planes_not_placed"])
    assert big > 0         # the check did look at layers of 100,000 rows or more


def test_every_calculation_and_read_the_graph_names_for_the_trade_day_is_placed_or_named(world, planes):
    """Each CalcOutput of the trade day in the graph, and each name of a rule text's READS, is a placed layer or is named in
    the list of what is not placed: none is missing from both."""
    day = "2023-10-02"
    calcs = [f"calc-{n['attrs']['calc']}" for n in world["store"].nodes("CalcOutput") if n["attrs"].get("trade_day") == day]
    reads = [n for n, _, _ in sp.planes_named(world["store"], day, world["plat"]) if not n.endswith(".parquet")]
    assert calcs and reads
    for s in world["picks"]:
        pk = _build_p(world, planes, _stand_in_question(world, s))
        have = set(pk["plane_ids"]) | {x["layer"] for x in pk["planes_not_placed"]}
        missing = sorted(set(calcs + reads) - have)
        assert not missing, (s, missing)


# ---- the one separated section: a real record with exactly one thing changed ---------------------------------------------
class _StoreWithOneMoreCalc:
    """The real graph store, whose CalcOutput nodes of the trade day also hold a copy of a real one."""
    # change: the copy of a real CalcOutput node of 2023-10-02 has attrs["calc"] set to "no_file_of_its_own_20231002" (a
    # calculation the graph names for the trade day with nothing written on the record branch); no other attribute differs
    def __init__(self, store):
        self._s = store

    def __getattr__(self, name):
        return getattr(self._s, name)

    def nodes(self, *a, **k):
        out = list(self._s.nodes(*a, **k))
        if a and a[0] == "CalcOutput":
            real = next(n for n in out if n["attrs"].get("trade_day") == "2023-10-02")
            out.append({**real, "attrs": {**real["attrs"], "calc": "no_file_of_its_own_20231002"}})
        return out


def test_a_calculation_the_graph_names_with_nothing_written_is_named_in_the_list_of_what_is_not_placed(world, planes):
    day = "2023-10-02"
    store = _StoreWithOneMoreCalc(world["store"])
    q = _stand_in_question(world, world["picks"][0])
    pk = sp.build(world["rows"], q["sequence"], PLANES_BUDGET, store=store, platform_dir=world["plat"], question=q, planes=planes)
    named = {x["layer"] for x in pk["planes_not_placed"]}
    assert "calc-no_file_of_its_own_20231002" in named, sorted(named)


def test_a_receipt_beside_the_rows_is_named_in_the_foot_one_stored_apart_is_not_and_the_afterwards_file_names_all(world, planes):
    day = "2023-10-02"
    commit, _, other = sp.plane_catalog(planes, day)
    assert len(other) > 100 and any(p.endswith(".png") or "-render-" in p for p in other) and any(p.endswith(".json") for p in other)
    q = _stand_in_question(world, world["picks"][0])
    pk = _build_p(world, planes, q)
    named = {x["layer"] for x in pk["planes_not_placed"]}
    hidden = [p for p in other if sp.not_for_the_packet(p)]
    beside = [p for p in other if not sp.not_for_the_packet(p)]
    assert any(p.startswith("afterwards/") for p in hidden) and any("-render-" in p for p in hidden) and len(beside) > 20
    assert not [p for p in beside if p not in named], [p for p in beside if p not in named][:5]
    # in the foot each folder is said once and then each file name of it, each in the folder's braces
    assert not [p for p in beside if p.rpartition("/")[2] not in pk["text"] or (p.rpartition("/")[0] + "/{") not in pk["text"]][:5]
    # stored apart, or a picture numbered by an event of the day: not by path, and not by a file name no file beside the rows has
    words = _words([pk["text"]])
    hidden_names = {p.rpartition("/")[2] for p in hidden} - {p.rpartition("/")[2] for p in beside}
    assert not [p for p in hidden if p in named] and not words & hidden_names and "afterwards/" not in pk["text"]
    assert sp.NAMED_ELSEWHERE in "\n".join(pk["foot"])
    ps = sp.plane_state(planes, day, pk["moment_ns"])
    after = sp.plane_afterwards(planes, day, pk["moment_ns"], ps)
    assert not [p for p in other if p not in after], [p for p in other if p not in after][:5]
    assert sp.afterwards_check(sp.afterwards_layers(world["store"], day, pk["moment_ns"], plane_after=after), pk["moment_ns"]) == []


# ---- the one separated section: a real record with exactly one thing changed ---------------------------------------------
class _SourceWithOneFileRenamed:
    """The real planes source of 2023-10-02."""
    # change: one real path of the layer calc-book_totals, "calc-book_totals-20231002.parquet" (any path of it that ends
    # .parquet), is listed under the same name ending ".csv" instead; blob() hands back the real bytes of the real path;
    # nothing else differs
    def __init__(self, src):
        self._s, self.git_dir = src, src.git_dir
        self._back = {}

    def commit(self, day):
        return self._s.commit(day)

    def names(self, commit):
        out = []
        for p in self._s.names(commit):
            if sp.plane_key(p) == "calc-book_totals" and p.endswith(".parquet"):
                self._back[p[:-8] + ".csv"] = p
                p = p[:-8] + ".csv"
            out.append(p)
        return out

    def blob(self, commit, path):
        return self._s.blob(commit, self._back.get(path, path))


def test_the_reason_a_layer_is_not_a_parquet_file_is_given_only_to_a_layer_that_is_not_one(world, planes):
    src = _SourceWithOneFileRenamed(planes)
    ps = sp.plane_state(src, "2023-10-02", _stand_in_question(world, world["picks"][0])["tape_received_ns"])
    mine = [(k, r) for k, _, r in ps["not_placed"] if "book_totals" in k]
    assert mine, "the renamed layer is not named at all"
    for k, r in mine:
        assert "Native" not in r and "episode" not in r, (k, r)
    for k, _, r in ps["not_placed"]:
        if "Native's own episode lines" in r:
            assert k.startswith("native-episodes"), (k, r)


# ---- the one separated section: a real record with exactly one thing changed ---------------------------------------------
def test_the_door_refuses_a_question_whose_planes_since_file_breaks_its_own_check(world, planes, tmp_path, monkeypatch):
    # change: the first row of the first layer of the real planes_since.json is set to be known at the moment plus 1 ns
    # (a real row, one number changed); nothing else
    real = sp.plane_since_layer
    done = []

    def since(src, ps, key, prev, moment, *a, **kw):
        for ch in real(src, ps, key, prev, moment, *a, **kw):
            if ch and not done:
                done.append(1)
                ch = [dict(ch[0], known_at_ns=moment + 1)] + ch[1:]
            yield ch
    monkeypatch.setattr(sp, "plane_since_layer", since)
    q = _stand_in_question(world, world["picks"][1])
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes).once()
    refused = json.loads((box / "refused.json").read_text())
    assert any("after the moment" in b for b in refused["breach"]), refused
    assert json.loads((box / "answer.json").read_text())["action"] == "skip" and not (box / "brief.md").exists()


def test_the_door_refuses_a_question_whose_afterwards_file_breaks_its_own_check(world, planes, tmp_path, monkeypatch):
    # change: the real afterwards file's moment_ns is set to the moment plus 1; nothing else
    real = sp.afterwards_layers
    monkeypatch.setattr(sp, "afterwards_layers", lambda *a, **k: dict(real(*a, **k), moment_ns=a[2] + 1))
    q = _stand_in_question(world, world["picks"][1])
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes).once()
    refused = json.loads((box / "refused.json").read_text())
    assert any("another moment" in b for b in refused["breach"]), refused
    assert not (box / "brief.md").exists()


def test_an_earlier_planes_since_file_is_taken_only_of_the_same_trade_day_and_source_commit(world, planes, tmp_path):
    a, b = world["picks"][0], world["picks"][1]
    mb = tmp_path / "mb"
    ba = _scratch_question(mb, _stand_in_question(world, a))
    srv = serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes)
    srv.once()
    f = ba / "planes_since.json"
    real_text = f.read_text()
    doc, bad = serve.read_planes_head(f)
    assert not bad and doc["since_moment_ns"] is None
    real_commit = doc["source"]["commit"]
    # change: the source commit written in the earlier question's real planes_since.json is set to forty zeros (the file's text
    # is the real one with that one string replaced; its rows are not read)
    f.write_text(real_text.replace(real_commit, "0" * 40, 1))
    bb = _scratch_question(mb, _stand_in_question(world, b))
    srv.once()
    assert serve.read_planes_head(bb / "planes_since.json")[0]["since_moment_ns"] is None
    # change: instead the trade day written in it is another one, and the commit is the real one again
    f.write_text(real_text.replace('"trade_day": "2023-10-02"', '"trade_day": "2023-10-03"', 1))
    shutil.rmtree(bb)
    bb = _scratch_question(mb, _stand_in_question(world, b))
    srv.once()
    assert serve.read_planes_head(bb / "planes_since.json")[0]["since_moment_ns"] is None


def test_the_door_writes_planes_afterwards_references_and_one_decision_per_line(world, planes, tmp_path):
    from collections import Counter
    mb = tmp_path / "mb"
    qs = {s: _stand_in_question(world, s) for s in world["picks"]}
    boxes = {s: _scratch_question(mb, qs[s]) for s in world["picks"]}
    srv = serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes)
    srv.once()
    docs, counts = {}, {}
    total_before = 0       # the question before: its packet's count of the plane's rows
    for s in world["picks"]:
        box = boxes[s]
        for f in ("state.json", "layers.json", "planes_since.json", "brief.md", "packet.json"):
            assert (box / f).exists(), (s, f)
        docs[s], bad = serve.read_planes_head(box / "planes_since.json")
        assert not bad
        pk = _build_p(world, planes, qs[s])
        # the file's rows, one at a time: the header and each layer's rows checked against the stored file
        counts[s] = Counter()
        by_layer = {}
        for key, r in serve.planes_since_rows(box / "planes_since.json"):
            by_layer.setdefault(key, []).append(r)
            counts[s][key] += 1
            if len(by_layer[key]) >= 20000:
                assert sp.plane_since_rows_check(key, by_layer.pop(key), docs[s], pk["moment_ns"], planes, pk["plane_source"]) == []
        for key, rows in by_layer.items():
            assert sp.plane_since_rows_check(key, rows, docs[s], pk["moment_ns"], planes, pk["plane_source"]) == []
        assert sp.plane_since_header_check(docs[s], pk["moment_ns"]) == []
        layers = json.loads((box / "layers.json").read_text())
        assert {f"plane:{k}" for k in pk["planes"]} <= set(layers) and "other_rules" in layers
        brief = (box / "brief.md").read_text()
        assert "afterwards_layers" not in brief and "afterwards:" not in brief
        assert str(_after_file(box)) not in brief and "root-rows" not in brief
        assert _after_file(box).exists() and not (box / "afterwards_layers.json").exists()
        _nothing_in_the_folder_points_to_the_afterwards_file(box)
        aw = json.loads(_after_file(box).read_text())
        assert aw["known_only_afterwards"] is True and aw["notice"] == sp.AFTERWARDS_NOTICE and aw["decision_id"] == f"decision-{s}"
        assert sp.afterwards_check(aw, pk["moment_ns"]) == []
        assert aw["stored_planes"] and all(v["id_prefix"].startswith("afterwards:plane:") for v in aw["stored_planes"].values())
        rr = aw["stored_planes"]["calc-resting-facts"]
        last = pk["plane_ids"]["calc-resting-facts"]["ranges"][-1][1]
        assert rr["row_ranges"][-1][0] == last and counts[s]["calc-resting-facts"] == pk["plane_ids"]["calc-resting-facts"]["count"] - total_before
        total_before = pk["plane_ids"]["calc-resting-facts"]["count"]       # a question's file holds the rows new since the one before
    _the_mailbox_holds_no_afterwards_file_and_names_no_path_to_the_root(mb)         # the ruling on F3: the whole mailbox, once
    # the chain: each file holds only the rows made known since the previous question, and names the earlier files
    a, b, c = (docs[s] for s in world["picks"])
    assert a["since_moment_ns"] is None and a["earlier_files"] == []
    assert b["since_moment_ns"] == a["moment_ns"] and b["earlier_files"] == [f"../q-{world['picks'][0]}/planes_since.json"]
    assert c["since_moment_ns"] == b["moment_ns"] and len(c["earlier_files"]) == 2
    assert b["since_position"] == a["moment_position"] and c["since_position"] == b["moment_position"]
    pk_last = _build_p(world, planes, qs[world["picks"][2]])
    whole = {k: sum(counts[s][k] for s in world["picks"]) for k in pk_last["plane_ids"]}
    assert whole == {k: i["count"] for k, i in pk_last["plane_ids"].items()} and sum(counts[world["picks"][0]].values()) > 0
    # a decision may name a plane id that is in a delta file and not in the text, and one past the count or from the
    # afterwards file is refused
    s = world["picks"][1]
    box = boxes[s]
    pk = _build_p(world, planes, qs[s])
    s0 = world["picks"][0]
    pk0 = _build_p(world, planes, qs[s0])
    first = pk0["plane_ids"]["calc-resting-facts"]["ranges"][0][0]
    cut_id = sp.plane_id("calc-resting-facts", first)
    assert cut_id not in {l["source"] for l in pk["lines"]}
    assert any(r["id"] == cut_id for k, r in serve.planes_since_rows(boxes[s0] / "planes_since.json") if k == "calc-resting-facts")
    _decide(mb, s, action="skip", why="Named a plane row in an earlier delta file.", rests_on=["state:dipole", cut_id])
    past = sp.plane_id("calc-resting-facts", pk0["plane_ids"]["calc-resting-facts"]["ranges"][-1][1])      # first row past the placed ones
    _decide(mb, s0, action="skip", why="Past the count.", rests_on=[past])
    aw_id = "afterwards:plane:calc-resting-facts:" + str(pk["plane_ids"]["calc-resting-facts"]["ranges"][-1][1])
    s2 = world["picks"][2]
    _decide(mb, s2, action="skip", why="An id of the afterwards file.", rests_on=[aw_id])
    srv.once()
    ans = {q: json.loads((boxes[q] / "answer.json").read_text()) for q in world["picks"]}
    assert ans[s]["action"] == "skip" and "not valid" not in ans[s]["why"]
    assert "not in the packet" in ans[s0]["why"] and past in ans[s0]["why"]
    assert "not in the packet" in ans[s2]["why"] and aw_id in ans[s2]["why"]
    lines = {l["sequence"]: l for l in _lines(mb)}
    ok = lines[s]
    assert ok["rests_on_layers"] == {"state:dipole": "data_at_signal", cut_id: "plane:calc-resting-facts"}
    assert ok["layers_in_packet"]["plane:calc-resting-facts"] == pk["plane_ids"]["calc-resting-facts"]["count"]
    assert set(ok["layers_in_packet"]) >= {f"plane:{k}" for k in pk["planes"]} | {"data_at_signal", "other_rules"}
    assert ok["state_sha256"] == sp.state_sha256(qs[s]["state"]) and ok["book_levels_bid"] == STAND_IN_LEVELS


def test_a_program_is_handed_each_plane_by_count_and_head_never_its_rows_or_paths(world, planes, tmp_path):
    pk = _build_p(world, planes, _stand_in_question(world, world["picks"][1]))
    prog = tmp_path / "planes_echo.py"
    prog.write_text("import json\n"
                    "def decide(packet):\n"
                    "    ok = 'planes' in packet and 'plane_ids' not in packet and 'plane_source' not in packet\n"
                    "    return {'action': 'skip', 'why': ('ok ' if ok else 'bad ') + str(sorted(packet['planes'])[0]),\n"
                    "            'rests_on': ['state:dipole']}\n")
    mb = tmp_path / "mb"
    box = _scratch_question(mb, _stand_in_question(world, world["picks"][1]))
    srv = serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "unused", program=prog, planes=planes)
    srv.once()
    assert json.loads((box / "answer.json").read_text())["why"].startswith("ok ")
    handed = {k: v for k, v in pk.items() if k not in ("plane_ids", "plane_source")}
    text = json.dumps(handed)
    paths = [x for v in pk["plane_source"]["layers"].values() for x in v["paths"]]
    assert paths and not any(x in text for x in paths) and "root-rows" not in text and pk["plane_source"]["commit"] not in text


# ---- B2: the signal's own tick (ticket 38): the time first, the tape position to break a tie ------------------------------

def test_a_tick_of_the_signals_own_nanosecond_is_placed_only_at_or_before_the_signals_tape_position(world, planes):
    """Real stored rows of the trade day 2023-10-02: the first two ticks that share one received nanosecond (found in the
    rows plane's own received_time_ns). With the first tick's own place as the signal's tick, the first is placed and the
    second, of the same nanosecond and a later position, is not; with the second's place as the signal's, both are. And the
    three real opening signals carry their own place on the tape in the packet, which places the row at that very place."""
    import numpy as np
    commit, groups, _ = sp.plane_catalog(planes, "2023-10-02")
    lay = sp.plane_layer(planes, commit, "rows", groups["rows"])
    same = np.diff(lay.known) == 0
    i = int(np.flatnonzero(same & lay.eligible[:-1] & lay.eligible[1:])[0])      # a pair of ticks of the trade day itself
    t, p0, p1 = int(lay.known[i]), int(lay.pos[i]), int(lay.pos[i + 1])
    assert int(lay.known[i + 1]) == t and p1 > p0
    print(f"\nthe ticks at row {i} and {i + 1} of the rows plane share the nanosecond {t}; their positions are {p0} and {p1}")
    m = lay.placed_mask(t, p0)
    assert bool(m[i]) and not bool(m[i + 1])
    m = lay.placed_mask(t, p1)
    assert bool(m[i]) and bool(m[i + 1])
    assert bool(lay.placed_mask(t)[i + 1])            # by the nanosecond alone (no position given) the later tick of that nanosecond is placed: why the position is carried
    assert not lay.placed_mask(t - 1, p1)[i]
    for s in world["picks"]:
        q = _stand_in_question(world, s)
        pk = _build_p(world, planes, q)
        sig = next(r for r in world["rows"] if r["sequence"] == s)
        assert pk["moment_position"] == sig["position"] and pk["moment_ns"] == sig["received"]
        at = np.flatnonzero(lay.pos == sig["position"])      # the row of the signal's own tick, found by its place on the tape
        assert len(at) == 1
        at = int(at[0])
        assert int(lay.known[at]) == sig["received"]
        m = lay.placed_mask(sig["received"], sig["position"])
        assert bool(m[at]) and not bool(m[at + 1:].any())
        assert pk["plane_ids"]["rows"]["count"] == int(m.sum())


# ---- A: every column, a part at a time (ticket 38) ---------------------------------------------------------------------

def test_a_questions_folder_holds_every_column_of_every_row_made_known_since_the_previous_question(world, planes, tmp_path):
    """The stored rows are read with all their 408 columns (no ten-column projection); a question's folder holds each row's every
    cell; the brief still shows the count and head and says where the rest is. The size of the folder is measured."""
    import io
    import pyarrow.parquet as pq
    from tools.kgraph import known_at as ka
    assert not hasattr(sp, "PLANE_PROJECT") and not hasattr(sp, "PLANE_COLUMNS_OUT")
    s = world["picks"][0]
    q = _stand_in_question(world, s)
    mb = tmp_path / "mb"
    box = _scratch_question(mb, q)
    serve.Server(mb, world["root"], world["plat"], PLANES_BUDGET, "run:0090", planes=planes).once()
    pk = _build_p(world, planes, q)
    keys, first, n = {}, {}, {}
    for key, r in serve.planes_since_rows(box / "planes_since.json"):
        keys.setdefault(key, set()).add(tuple(sorted(r["row"])))
        first.setdefault(key, r)
        n[key] = n.get(key, 0) + 1
    assert n == {k: i["count"] for k, i in pk["plane_ids"].items() if i["count"]}          # a layer with no row placed has none in the file
    for key, ks in keys.items():
        assert len(ks) == 1 and list(ks)[0] == tuple(sorted(pk["plane_source"]["layers"][key]["columns"])), key     # every row holds every column
    commit, groups, _ = sp.plane_catalog(planes, "2023-10-02")
    footer = pq.ParquetFile(io.BytesIO(planes.blob(commit, groups["rows"][0]))).schema_arrow.names
    assert len(footer) == 408 and sorted(first["rows"]["row"]) == sorted(footer) == sorted(pk["plane_source"]["layers"]["rows"]["columns"])
    # a stored cell of each section, read again with pyarrow itself (not through the layer): the first placed row of the rows plane
    cols = ["position_on_tape", "received_time_ns", "best_bid_moved_from", "x10_precip_in_phl", "x02_gfs_hour_9_gw_temp_f", "row_label"]
    cols = [c for c in cols if c in footer]
    got = pq.ParquetFile(io.BytesIO(planes.blob(commit, groups["rows"][0]))).read(columns=cols)
    i = int(first["rows"]["id"].rsplit(":", 1)[1])
    lay = sp.plane_layer(planes, commit, "rows", groups["rows"])
    i = i if lay.stored is None else int(lay.stored[i])        # the row the id names, where the stored file holds it
    assert i < got.num_rows
    for c in cols:
        v = got.column(c)[i].as_py()
        assert first["rows"]["row"][c] == (None if v != v else v), c
    brief = (box / "brief.md").read_text()
    assert "planes_since.json" in brief and "not copied" not in brief and "398 columns" not in brief
    sizes = sorted(((f.stat().st_size, f.name) for f in box.iterdir() if f.is_file()), reverse=True)
    whole = sum(x for x, _ in sizes)
    print(f"\nthe folder of question {s} (the first of the trade day) holds {whole} bytes; its files by size: {sizes[:5]}")
    assert sizes[0][1] == "planes_since.json" and sizes[0][0] > 0.9 * whole


# ---- B4: the afterwards groups are kept, the program's own trades are in neither place -----------------------------------

def test_every_group_the_table_sends_to_the_afterwards_layer_is_kept_and_the_programs_own_are_in_neither_place(world, planes):
    import io
    import pyarrow.parquet as pq
    from tools.kgraph import known_at as ka
    q = _stand_in_question(world, world["picks"][1])
    pk = _build_p(world, planes, q)
    ps = sp.plane_state(planes, pk["trade_day"], pk["moment_ns"], pk["moment_position"])
    after = sp.plane_afterwards(planes, pk["trade_day"], pk["moment_ns"], ps, pk["moment_position"])
    commit, groups, _ = sp.plane_catalog(planes, "2023-10-02")
    copied = by_ref = 0
    unread = 0
    for layer in sorted(groups):                             # every layer of the trade day's branch
        lay = sp.plane_layer(planes, commit, layer, groups[layer])
        if lay is None:                                      # not rows the packet reads: named in the afterwards file
            unread += 1
            assert layer in after, layer
            continue
        want = ka.split(layer, lay.all_columns)
        if want["afterwards"]:
            e = after[layer]
            assert e["id_prefix"] == f"afterwards:plane:{layer}:"
            assert e.get("columns_afterwards_for_every_row", want["afterwards"]) == want["afterwards"], layer
            assert ("rows" in e) != ("by_reference" in e), layer          # copied, or named by branch, file and rows by position
            if "rows" in e:
                copied += 1
                assert len(e["rows"]) == lay.n and all(list(r["row"]) == want["afterwards"] or not lay.docs for r in e["rows"]), layer
            else:
                by_ref += 1
                ref = e["by_reference"]
                assert ref["branch"] == "root-rows-20231002" and ref["commit"] == commit and ref["stored_file"] == groups[layer]
                assert ref["sha256"] == lay.sha256 and "not copied" in ref["why"], layer
        if want["out"]:
            assert layer not in after or not any(c in json.dumps(after[layer]) for c in (f'"{x}"' for x in want["out"])), layer
            name = next(p for p in pk["planes_not_placed"] if p["layer"] == layer) if layer not in pk["planes"] else None
            assert name is None or name["reason"] == sp.PLANE_OUT_WHY
    assert copied > 0 and by_ref > 0 and unread > 0
    # made with the fill rule or the fees: in no entry of the afterwards file, named in the foot with that as the reason
    assert "trade-renders-index" not in after and "crypto-ng-tick-program-trades" in after and "crypto-ng-tick-program-trades" in pk["planes"]
    named = {p["layer"] for p in pk["planes_not_placed"]}
    assert "trade-renders-index" in named and "crypto-ng-tick-program-trades" not in named
    foot = "\n".join(pk["foot"])
    assert sp.PLANE_OUT_WHY in foot and "crypto-ng-tick-turns (" in foot and "crypto-ng-tick-tape-trades (" in foot
    assert "crypto-ng-tick-program-trades (" in foot
    # one copied layer against pyarrow's own read of the stored file: dipoles-pinned (741 rows, 24 columns, all afterwards)
    e = after["dipoles-pinned"]
    stored = pq.ParquetFile(io.BytesIO(planes.blob(commit, groups["dipoles-pinned"][0]))).read().to_pylist()
    assert len(e["rows"]) == len(stored) == 741 and e["rows"][0]["id"] == "afterwards:plane:dipoles-pinned:0"
    for c in ("born_eastern", "dipole", "native_known_second_ns"):
        v = stored[0].get(c)
        assert e["rows"][0]["row"].get(c) == (v.isoformat() if hasattr(v, "isoformat") else v), c


# ---- E3: no row ahead of its time (ticket 38) ------------------------------------------------------------------------------

E3_LAYERS = {"tick": "rows", "tick, time from the rows": "calc-book_totals", "known": "calc-resting-facts",
             "moment": "crypto-ng-tick-lean-60s", "end": "research-moves", "end, strictly earlier": "research-humps"}


def test_a_real_row_known_just_after_a_real_signals_tick_is_not_in_that_packet_and_is_in_the_packet_of_a_later_signal(world, planes):
    """For one layer of each placement kind (E3_LAYERS), on the real rows of trade day 2023-10-02: the first real row of the layer
    that is placed by the tick of the LAST of the three real opening signals and not by the tick of the FIRST is, by the layer's own
    time and position, the earliest row after the first signal's tick. It is not placed in the first question's packet, and it is
    in the packet of the last. The instants and positions used (printed with the check): the first signal is received at
    1696199400005347961, position 7438; the last at 1696201106451754059, position 9679; the row each layer gives is
      rows row 6970 and calc-book_totals row 6970 (a row's number is its place in the order known): known at 1696199400005347961, position 7439 (the first signal's own
        nanosecond, a LATER position: the tie the position breaks);
      calc-resting-facts row 1296: known at 1696199400005519527, position 7440;
      crypto-ng-tick-lean-60s row 492: known at 1696199400648391639, position 7469;
      research-moves row 399: end known at 1696199400005758321, position 7443;
      research-humps row 60: ended at 1696199415831929010 (no position on the row; placed only strictly before a nanosecond)."""
    import numpy as np
    first, last = world["picks"][0], world["picks"][2]
    s1 = next(r for r in world["rows"] if r["sequence"] == first)
    s2 = next(r for r in world["rows"] if r["sequence"] == last)
    assert (s1["received"], s1["position"], s2["received"], s2["position"]) == (
        1696199400005347961, 7438, 1696201106451754059, 9679)
    pk1, pk2 = _build_p(world, planes, _stand_in_question(world, first)), _build_p(world, planes, _stand_in_question(world, last))
    ids1, ids2 = serve.packet_ids(pk1), serve.packet_ids(pk2)
    for kind, key in E3_LAYERS.items():
        lay = sp.plane_layer(planes, pk1["plane_source"]["commit"], key, pk1["plane_source"]["layers"][key]["paths"])
        m1, m2 = lay.placed_mask(s1["received"], s1["position"]), lay.placed_mask(s2["received"], s2["position"])
        cand = np.flatnonzero(lay.eligible & ~m1 & m2)
        assert len(cand), (kind, key)
        order = np.lexsort((cand, lay.pos[cand] if lay.pos is not None else cand, lay.known[cand]))
        r = int(cand[order[0]])
        t, pos = int(lay.known[r]), None if lay.pos is None else int(lay.pos[r])
        print(f"\\n{kind}: {key} row {r} is known at {t} (position {pos}); the first tick is ({s1['received']}, {s1['position']}), "
              f"the last ({s2['received']}, {s2['position']})")
        assert t > s1["received"] or (t == s1["received"] and pos is not None and pos > s1["position"]), (kind, key)
        assert t <= s2["received"] and not bool(m1[r]) and bool(m2[r])
        assert not sp._in_ranges(pk1["plane_ids"][key]["ranges"], r) and sp._in_ranges(pk2["plane_ids"][key]["ranges"], r)
        assert sp.plane_id(key, r) not in ids1 and sp.plane_id(key, r) in ids2, (kind, key, r)
        if lay.entry["strict"]:
            assert t < s2["received"]            # a strict group is placed only strictly before the signal's nanosecond


# ---- the one separated section: a real record with exactly one thing changed (ticket 38, F1) ------------------------------

def test_a_row_of_the_research_trace_first_steps_at_a_signals_own_nanosecond_is_not_placed_at_that_signal(world, planes):
    """The by-time read of a first step stands on the last trade of its nanosecond (root/research_trace.py:8-11, :162-177), so
    the layer is placed strictly before the signal's nanosecond. The real record holds no row of the layer that shares a real
    signal's nanosecond on trade day 2023-10-02 (the count of such rows is asserted below, found by
    np.intersect1d over every real signal's received time and the layer's first_step_received_ns), so the case is a real row with
    exactly one thing changed."""
    import numpy as np
    commit, groups, _ = sp.plane_catalog(planes, "2023-10-02")
    key = "research-trace-first-steps"
    lay = sp.plane_layer(planes, commit, key, groups[key])
    assert lay.entry["strict"] is True
    sigs = [r for r in world["rows"] if r["kind"] == "signal"]
    shared = np.flatnonzero(lay.eligible & np.isin(lay.known, [r["received"] for r in sigs]))
    for i in shared:                                  # a real row at a signal's nanosecond, if the record ever holds one
        for r in sigs:
            if r["received"] == int(lay.known[i]):
                assert not bool(lay.placed_mask(r["received"], r["position"])[i])
    print(f"\nrows of {key} sharing a real signal's nanosecond: {len(shared)}")
    sig = next(r for r in world["rows"] if r["sequence"] == world["picks"][1])
    i = int(np.flatnonzero(lay.eligible & (lay.known < sig["received"]))[0])
    # change: the real row i of research-trace-first-steps has first_step_received_ns set to the signal's own received
    # nanosecond and first_step_position set to the position just before the signal's; nothing else of it
    lay._t = lay.known.copy()
    lay.pos = lay.pos.copy()
    lay._t[i], lay.pos[i] = sig["received"], sig["position"] - 1
    assert not bool(lay.placed_mask(sig["received"], sig["position"])[i])
    assert bool(lay.placed_mask(sig["received"] + 1, sig["position"])[i])           # placed by a later nanosecond
    lay.entry = dict(lay.entry, strict=False)                                       # the same row, placed with the tie-break
    assert bool(lay.placed_mask(sig["received"], sig["position"])[i])


# ---- F4 (reviewer run 286): a row exactly at the previous moment is in exactly one delta file ------------------------------

def test_a_row_exactly_at_the_previous_moment_of_a_strict_layer_is_in_the_next_delta_and_not_the_previous(world, planes):
    """Real rows of trade day 2023-10-02, no change: research-humps is placed strictly before a moment. Take a real row of it as
    ended at the nanosecond T, the earlier header as one with no moment_position and its moment as T: the row is not placed
    at T (strict), so it is in no earlier file, and at the last real signal's moment it is placed. Each row placed at that
    moment is then either placed at T or in the delta file, never both and never neither."""
    import numpy as np
    pk = _build_p(world, planes, _stand_in_question(world, world["picks"][2]))
    ps, key = pk["plane_source"], "research-humps"
    lay = sp.plane_layer(planes, ps["commit"], key, ps["layers"][key]["paths"])
    assert lay.entry["strict"]
    moment = pk["moment_ns"]
    i = int(np.flatnonzero(lay.eligible & (lay.known < moment))[len(np.flatnonzero(lay.eligible & (lay.known < moment))) // 2])
    T = int(lay.known[i])
    ids = [r["id"] for ch in sp.plane_since_layer(planes, ps, key, T, moment, pk["moment_position"], None) for r in ch]
    assert sp.plane_id(key, i) in ids and not bool(lay.placed_mask(T)[i])
    now, before = lay.placed_mask(moment, pk["moment_position"]), lay.placed_mask(T)
    assert sorted(ids) == sorted(sp.plane_id(key, int(j)) for j in np.flatnonzero(now & ~before))
    assert len(ids) + int((now & before).sum()) == int(now.sum()) and len(set(ids)) == len(ids)


# ---- ticket 14, the packet's own leak check (reviewer runs 183 and 233) -------------------------------------------------------

def test_a_line_of_the_state_is_known_at_the_states_own_time_not_the_moment_given_to_it(world):
    """Run 183, signal_packet.py:307: the lines of the state took the signal's moment by assertion. They take the state's own
    known_at_tape_ns, so a state of another tick shows it on every one of its lines."""
    q = _stand_in_question(world, world["picks"][1])
    t = q["tape_received_ns"] + 7
    pk = _build(world, dict(q, state=dict(q["state"], known_at_tape_ns=t)))
    state_lines = [l for l in pk["lines"] if l["section"] in ("data_at_signal", "state_layers")]
    assert state_lines and all(l["known_at_ns"] == t for l in state_lines) and all("known_at_tape_ns" in l["basis"] for l in state_lines)
    out = sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"])
    assert any(f"known at {t}" in b and "state" in b for b in out), out
    ok = _build(world, q)
    assert all(l["known_at_ns"] == ok["moment_ns"] for l in ok["lines"] if l["section"] in ("data_at_signal", "state_layers"))
    assert sp.leakage_check(ok, store=world["store"], journal_rows=world["rows"]) == []


def test_the_leak_check_recomputes_the_digest_and_the_counts_of_the_state_it_is_handed(world):
    """Run 233, :1308-1320 and :1206/:1326: the state in the packet is read again, not the copies build made of it."""
    a, b = (_stand_in_question(world, world["picks"][i]) for i in (0, 1))
    pk = _build(world, b)
    swapped = json.loads(json.dumps(pk))
    swapped["state"] = a["state"]                                  # another tick's state, the question_state kept
    out = sp.leakage_check(swapped, store=world["store"], journal_rows=world["rows"])
    assert any("state_sha256" in x for x in out), out
    cut = json.loads(json.dumps(pk))
    del cut["state"]["book"]["bid"][-1]                            # a leaf gone from the state, its digest made to agree
    cut["question_state"]["state_sha256"] = sp.state_sha256(cut["state"])
    out = sp.leakage_check(cut, store=world["store"], journal_rows=world["rows"])
    assert any("state.book.bid" in x and "leaves" in x for x in out), out
    assert sp.leakage_check(pk, store=world["store"], journal_rows=world["rows"]) == []


def test_an_earlier_question_line_with_no_question_row_in_the_journal_is_a_breach(world):
    """Run 233, :1328/:1361-1363: a q: line whose sequence no question row of the journal has used to pass."""
    opens = sp.open_sequences(world["rows"])
    s, e = opens[-1], opens[-2]
    sig = next(r for r in world["rows"] if r["sequence"] == e)
    rows = list(world["rows"]) + [dict(kind="question", sequence=e + 0.5, run=sig["run"], signal_sequence=e, rule=sig["rule"],
                                       side=sig.get("side"), received=sig["received"],
                                       lines={"dipole": {"value": 0.25, "width_s": 60}, "exhaustion": {"value": None, "width_s": 20}})]
    rows.sort(key=lambda r: r["sequence"])
    pk = sp.build(rows, s, BUDGET, store=world["store"], platform_dir=world["plat"], question=_stand_in_question(world, s))
    assert any(l["section"] == "earlier_q" for l in pk["lines"])
    assert sp.leakage_check(pk, store=world["store"], journal_rows=rows) == []
    without = [r for r in rows if r.get("kind") != "question"]          # the journal the line is said to come from, without its row
    out = sp.leakage_check(pk, store=world["store"], journal_rows=without)
    assert any(f"q:{e}" in x and "no question row" in x for x in out), out


# ---- ticket 14, the door (reviewer runs 183, serve.py): nothing a program or a file says is dropped silently -----------------

@pytest.mark.parametrize("name,body,reason,decision_kept", [
    ("raises", "def decide(packet):\n    raise RuntimeError('boom')\n", "raised", False),
    ("badid", "def decide(packet):\n    return {'action': 'take', 'why': 'Because.', 'rests_on': ['nope#1']}\n", "not in the packet", True),
])
def test_a_rejected_program_answer_is_kept_beside_the_question_as_the_decider_files_are(world, tmp_path, name, body, reason, decision_kept):
    prog = tmp_path / f"{name}.py"
    prog.write_text(body)
    s = world["picks"][0]
    mb = _mailbox(world, tmp_path, [s])
    _program_server(world, mb, prog, timeout=5).once()
    kept = json.loads((mb / f"q-{s}" / "decision.rejected.json").read_text())
    assert reason in kept["reason"]
    if decision_kept:
        assert kept["decision"]["rests_on"] == ["nope#1"] and kept["decision"]["action"] == "take"
    else:
        assert kept["decision"] is None and "RuntimeError: boom" in kept["stderr"]


def test_a_question_or_a_decision_that_is_not_readable_is_recorded_once_for_each_state_of_the_file(world, tmp_path):
    s = world["picks"][0]
    mb = _mailbox(world, tmp_path, [s])
    box = mb / f"q-{s}"
    q = (box / "question.json").read_text()
    (box / "question.json").write_text("{not json")
    srv = _server(world, mb)
    srv.once()
    srv.once()
    seen = [json.loads(l) for l in (mb / "unreadable.jsonl").read_text().splitlines()]
    assert len(seen) == 1 and seen[0]["box"] == f"q-{s}" and seen[0]["file"] == "question.json" and seen[0]["size"] == len("{not json")
    assert not (box / "answer.json").exists()                              # no answer is made up for a file that may be half written
    (box / "question.json").write_text("{still not")
    srv.once()
    assert len((mb / "unreadable.jsonl").read_text().splitlines()) == 2    # a new state of the file is a new line
    (box / "question.json").write_text(q)
    srv.once()
    assert (box / "brief.md").exists()
    (box / "decision.json").write_text("[1,")
    srv.once()
    last = [json.loads(l) for l in (mb / "unreadable.jsonl").read_text().splitlines()][-1]
    assert last["file"] == "decision.json" and last["box"] == f"q-{s}" and not (box / "answer.json").exists()


# ---- F1 (tickets 44 and 50): the packet names nothing of afterwards/ and no whole-trade-day count (reviewer run 1018, finding A) --
RESEARCH_DAYS = ("2023-10-02", "2023-10-03", "2023-10-17")
NUMBERED_PICTURES = {"2023-10-02": 295, "2023-10-03": 300, "2023-10-17": 300}   # exhaustion-shape-<day>-...-trade<N>.png


# What the check found (two rows of dipole-peaks-facts holding native_recognized_ns after the last tick) is mended: the layer is
# placed by the later of the two (tools/kgraph/known_at.py). No breach at any tick of the three research trade days.
KNOWN_LATE: list = []


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


def _words(strings):
    import re
    return {w.rstrip(".") for s in strings for w in re.findall(r"[\w.+-]+", s)}


def _packet_at_tick(world, planes, day, which):
    """A packet with the stored planes at a real tick of the trade day: its first, its middle or its last."""
    import numpy as np
    commit, groups, _ = sp.plane_catalog(planes, day)
    lay = sp.plane_layer(planes, commit, "rows", groups["rows"])
    idx = np.flatnonzero(lay.eligible)
    i = int({"first": idx[0], "middle": idx[len(idx) // 2], "last": idx[-1]}[which])
    s = world["picks"][1]
    # change: the real signal row of this sequence has `received` and `position` set to the stored tick's own; nothing else
    rows = [dict(r, received=int(lay.known[i]), position=int(lay.pos[i])) if r["sequence"] == s else r for r in world["rows"]]
    q = {"sequence": s, "tape_received_ns": int(lay.known[i]), "state": None, "lines": None, "exchange_ns": None}
    pk = sp.build(rows, s, store=world["store"], platform_dir=world["plat"], question=q, planes=planes)   # no budget given
    assert pk["budget_tokens"] is None and pk["cut"] and not any(pk["cut"].values()), pk["cut"]
    row = lay.row(i)
    text = sp.plane_row_text(lay, "rows", i)                                     # a stored row's text is given whole
    assert "more characters" not in text and all(f"{k}={sp._v(v)}" in text for k, v in row.items() if v is not None)
    return rows, pk


@pytest.mark.parametrize("day", RESEARCH_DAYS)
def test_the_packet_names_nothing_of_afterwards_and_no_whole_day_count_at_any_tick(world, planes, day):
    import re
    commit = planes.commit(day)
    assert commit, f"the planes source holds no branch of {day}"
    tree = planes.names(commit)
    _, groups, other = sp.plane_catalog(planes, day)
    pictures = [p for p in tree if re.search(r"/exhaustion-shape-.*-trade\d+\.png$", p)]
    assert len(pictures) == NUMBERED_PICTURES[day]
    renders = [p for p in tree if re.search(r"-render-\d{8}-\d+\.png$", p)]
    assert renders
    ends = sorted(k for k, ps in groups.items() if k.startswith("ends-starts-"))
    assert ends and all(p.startswith("afterwards/") for k in ends for p in groups[k])
    for which in ("first", "middle", "last"):
        rows, pk = _packet_at_tick(world, planes, day, which)
        assert sp.leakage_check(pk, store=world["store"], journal_rows=rows, planes=planes) == KNOWN_LATE
        handed = list(_strings({k: v for k, v in pk.items() if k not in ("plane_ids", "plane_source")}))
        words = _words(handed)
        hidden = {p.rpartition("/")[2] for p in pictures + renders}
        hidden |= {k for k, ps in groups.items() if k not in pk["planes"] and any(p.startswith("afterwards/") for p in ps)}
        hidden |= set(ends)
        assert not words & hidden, sorted(words & hidden)[:5]
        assert not [s for s in handed if "afterwards/" in s]
        assert all(p["rows"] is None for p in pk["planes_not_placed"])
        foot = "\n".join(pk["foot"])
        for figure in (r"\(\d+ rows\)", r"peaks: \d", r"\d+ (AFTERWARDS|HELD_BACK) cells", r"\d+ dipole events made known",
                       r"dipole events made known at or after the moment: \d", r"\d+ orders and \d+", r"claims: \d+ are out",
                       r"\d+ name this trade day", r"known after the moment: \d", r"later than the moment: \d"):
            assert not re.search(figure, foot), (which, figure)
        print(f"\n{day} {which} tick: {len(pk['text'])} characters")
        if which != "middle":
            continue
        ps = sp.plane_state(planes, day, pk["moment_ns"], pk["moment_position"])
        after = sp.plane_afterwards(planes, day, pk["moment_ns"], ps, pk["moment_position"])
        assert not [p for p in pictures + renders if p not in after]
        assert not [k for k, paths in groups.items() if k not in pk["planes"] and k not in after
                    and any(p.startswith("afterwards/") for p in paths)]
        doc = sp.afterwards_layers(world["store"], day, pk["moment_ns"], plane_after=after, journal_rows=rows,
                                   sequence=pk["sequence"])
        assert sp.afterwards_check(doc, pk["moment_ns"]) == []
        figures = doc["figures_left_out_of_the_packet"]
        assert {"peaks_of_the_trade_day", "dipole_events_made_known_at_or_after_the_moment", "claims_written_after_the_moment_or_undated",
                "trials_of_the_experiment_record", "runs_of_this_tape", "earlier_question_rows_with_no_usable_time_or_later",
                "rows_of_lower_sequence_known_after_the_moment"} <= set(figures)
        assert figures["peaks_of_the_trade_day"] == len(doc["peaks"])
        # change: the real packet with one real picture name of the trade day written into its foot, then one row count into
        # its list of what is not placed; nothing else: the leak check must name each
        bad = json.loads(json.dumps(pk))
        bad["foot"].append(f"- {pictures[0].rpartition('/')[2]}")
        bad["text"] = sp.render(bad)
        out = sp.leakage_check(bad, planes=planes)
        assert any(pictures[0].rpartition("/")[2] in b for b in out), out
        bad = json.loads(json.dumps(pk))
        bad["planes_not_placed"][0]["rows"] = 2
        out = sp.leakage_check(bad)
        assert any("whole trade day" in b for b in out), out
