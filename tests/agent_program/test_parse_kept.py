"""Tickets 50 and 42: the parse of the earlier journal lines kept per line in `closing_options` changes no answer and no packet.

On the REAL rows of the kept journal of run 9c738b13 (trade day 2023-10-02) and real stored ticks of that trade day, reached as
reviewer run 1027 reached them: each of its 217 openings asked at another tick. NO PLATFORM SESSION IS RUN, no order is made and
nothing is kept as a result. The times are printed, not asserted."""

import gzip
import json
import os
import subprocess
import time

import pytest

from tests.agent_program import test_row_feed_run as base
from tests.agent_program import test_wiring_job_d_laid as laid
from tools.decider import closing_options as co
from tools.decider import row_deciders as rd
from tools.decider.programs import decider_v2
from tools.kgraph import signal_packet as sp

PLAIN = decider_v2._fields


def _dump(x):
    return json.dumps(x, default=str).encode()


@pytest.fixture(scope="module")
def real():
    data = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
    raw = subprocess.run(["git", "-C", data, "show", laid.KEPT], capture_output=True, check=True).stdout
    kept = [r for r in map(json.loads, gzip.decompress(raw).decode().splitlines()) if r["kind"] in sp.ROW_FIELDS]
    assert len(kept) == 2607
    openings = [r for r in kept if r["kind"] == "signal" and r["action"] == "open"]
    assert len(openings) == 217
    _, _, ticks, _ = laid.walk_the_driver(base.TO_NS)
    return kept, openings, ticks


def _state(sig, packet, tick, before):
    return co.AtTick(question=dict(rule=sig["rule"], trade_id="z", side="long" if sig["side"] == "buy" else "short",
                                   best_bid=tick.row["best_bid"], best_offer=tick.row["best_ask"]),
                     tick=tick, before_tick=before, lines=packet["lines"], rule_spec=None, stretch_end_ns=base.TO_NS)


def _switch_off(patch):
    patch.setattr(co, "_decide", decider_v2.decide)
    patch.setattr(co, "_parse_of", lambda line: PLAIN(line["text"]))


def _answers(state, packet):
    return [co._g1(state), co._g2(state), co.compare_with_whole(state, []), co._decide(packet)]


def test_the_kept_parse_changes_no_answer_and_no_packet(real, monkeypatch):
    kept, openings, ticks = real
    co._PARSED.clear()
    shared, differ, said = rd.EarlierLines(), [], set()
    for k, sig in enumerate(openings):
        i = 1 + (k * 37) % (len(ticks) - 1)
        packet = rd.build_packet(sig, kept, sig["run"], ticks[i], ticks[i - 1], None, shared)
        state = _state(sig, packet, ticks[i], ticks[i - 1])
        before = _dump(packet)
        with monkeypatch.context() as patch:
            _switch_off(patch)
            plain = _answers(state, packet)
        got = _answers(state, packet)
        assert decider_v2._fields is PLAIN
        if _dump(got) != _dump(plain):
            differ.append((k, sig["rule"], sig["sequence"]))
        assert _dump(packet) == before, "a packet's bytes changed under the asks"
        said.add(plain[2]["whole_tag"])
    print("MEASURED: openings asked", len(openings), "differ", len(differ), "whole tags", sorted(map(str, said)))
    assert not differ
    assert len(said) > 2, "the answers compared hold more than one kind"
    # the kept parses: journal lines only, no more of them than the journal rows, and none written to by a reader
    assert 0 < len(co._PARSED) <= len(kept)
    for text, pairs in co._PARSED.items():
        assert text.startswith(("journal#", "porder:", "pfill:"))
        assert pairs == PLAIN(text)
    print("MEASURED: kept parses", len(co._PARSED), "journal rows", len(kept))


def test_an_earlier_line_is_parsed_once(real, monkeypatch):
    kept, openings, ticks = real
    sig = openings[-1]
    co._PARSED.clear()
    packet = rd.build_packet(sig, kept, sig["run"], ticks[-1], ticks[-2])
    state = _state(sig, packet, ticks[-1], ticks[-2])
    earlier = {line["text"] for line in state.prior_lines}
    assert len(earlier) > 1000
    parsed = []
    monkeypatch.setattr(co, "_PLAIN_FIELDS", lambda text: parsed.append(text) or PLAIN(text))
    _answers(state, packet)
    assert sorted(t for t in parsed if t in earlier) == sorted(earlier)
    parsed.clear()
    _answers(state, packet)
    assert not [t for t in parsed if t in earlier]


def test_the_plain_parse_is_back_after_a_call_and_after_one_that_raises(monkeypatch):
    seen = []

    def raises(packet):
        seen.append(decider_v2._fields)
        raise KeyError("a check's own")

    packet = dict(lines=[], rule="CL06")
    co._decide(packet)
    assert decider_v2._fields is PLAIN
    monkeypatch.setattr(decider_v2, "decide", raises)
    with pytest.raises(KeyError):
        co._decide(packet)
    assert seen == [co._kept_or_plain]
    assert decider_v2._fields is PLAIN


def test_measured_the_three_asks_with_and_without_the_kept_parse(real, monkeypatch):
    kept, openings, ticks = real
    last = next(r for r in reversed(openings) if r["rule"] == "CL06")
    tick, before = ticks[900], ticks[899]
    for n in (50, 400, len(kept)):
        held = kept[:n]
        sig = dict(last, sequence=held[-1]["sequence"] + 1)
        packet = rd.build_packet(sig, held, sig["run"], tick, before)
        state = _state(sig, packet, tick, before)

        def ms():
            co._g1(state), co._g2(state), co.compare_with_whole(state, [])
            began = time.perf_counter()
            for _ in range(10):
                co._g1(state), co._g2(state), co.compare_with_whole(state, [])
            return round((time.perf_counter() - began) * 100, 3)

        with monkeypatch.context() as patch:
            _switch_off(patch)
            without = ms()
        co._PARSED.clear()
        print("MEASURED: earlier rows", n, "three asks ms without the kept parse", without, "with it", ms())
