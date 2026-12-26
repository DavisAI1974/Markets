"""Job D of the wiring build plan (ticket 50; builder run 1019), D1: every start laid beside every exit, checked against the stored ends.

NO PLATFORM SESSION IS RUN AND NO DECIDER IS ASKED: the run program's own Driver is handed REAL stored ticks of trade day 2023-10-02 (with
them the real reads of the stored line), and the platform's engine alone (feed_rows.Feeder's engine and message maker) gives the rules'
signals, journaled in the journal's form; its warming rows are cleared as the session clears them. The stretch is 18:30 up to 19:00 Eastern
(2,271 rows of the stretch, 6,959 before it from the trade day's first row). The stored lines `afterwards/ends-20261225/starts/` of the
daily files are read BY THIS CHECK ONLY, never by the driver. Nothing is kept as a result and no order is made."""

import collections
import json
import sys
import types
from pathlib import Path

import pytest

from tests.agent_program import test_closing_options as base_co
from tests.agent_program import test_row_feed_run as base

DAY_FOLDER = Path(base_co.DAY_FOLDER)
STORED = DAY_FOLDER / "afterwards" / "ends-20261225" / "starts"
CUT_NS = 1696200000000000000                     # 18:40 Eastern: a shorter stretch, for the proof that no line rests on a later tick
EXIT_OF = {"exit_state": "line_against_the_trade_once_the_dipole_is_with (exit)", "hold_state_end": "hold_state_has_ended (exit)",
           "hump_end": "hump_of_the_line_has_ended (exit)"}
# kinds whose starts the engine alone cannot give as the stored table holds them; every difference of theirs is listed with its reason
CANNOT_ARM = ("rule-CL01", "rule-CL02")


def _reason(kind):
    if kind in CANNOT_ARM:
        return "the engine alone hands entered_levels {}: CL01 and CL02 cannot arm (feed_rows.HEADER); the platform session arms them"
    if kind.startswith("rule-CX"):
        return ("the stored table walked the whole trade day; a session clears its open ideas at every warming row and a CX rule is "
                "blocked while its own idea stands")
    return None


def walk_the_driver(to_ns):
    """(the driver after the stretch, its laid lines, its ticks of the stretch, what each tick's laid step took)."""
    import time
    from tools.decider import feed_rows as fr
    from tools.decider import paper_from_rows as pf
    from tools.decider import row_deciders as rd
    feeder = fr.Feeder(base.PLATFORM, base.DAY)
    source = types.SimpleNamespace(pace=None, on_message=None)
    d = rd.Driver(DAY_FOLDER, base.DAY, base.FROM_NS, to_ns, None, source)
    lines, ticks, taken, n = [], [], [], 0
    d.laid.sink = lines.append
    d.laid.price_step = int(float(pf.read_plan(base.PLATFORM)[0]["instrument"]["price_increment"]) * 10 ** 9 + 0.5)

    def journal(events):
        nonlocal n
        for e in events:
            n += 1
            d.on_event(dict(e, kind="signal", sequence=n, run="check"))

    engine = feeder.engine
    for tick in d.walk:
        d.advance(tick)
        message = feeder.maker.make(tick.row)
        while (expiry := engine.next_expiry_ns) is not None and expiry < tick.received_ns:
            got = engine.advance_clock(expiry)
            if tick.in_stretch:
                journal(got)
        events = engine.tick(message)
        if tick.in_stretch:
            ticks.append(tick)
            journal(events)
        else:                                    # as paper_platform/session.py `step` does on a warming row
            engine.open.clear()
            engine.unmonitored.clear()
            engine.managers.clear()
            engine.responses.pending.clear()
        began = time.perf_counter_ns()
        d.laid.step()
        if tick.in_stretch:
            taken.append(time.perf_counter_ns() - began)
    d.laid.finish()
    d.walk.close()
    return d, lines, ticks, taken


@pytest.fixture(scope="module", autouse=True)
def engine_path():
    from tools.decider import feed_rows as fr
    fr.load_engine(base.PLATFORM)


@pytest.fixture(scope="module")
def walked():
    return walk_the_driver(base.TO_NS)


def _split(lines):
    starts = [x for x in lines if x["line"] == "laid start"]
    results = [x for x in lines if x["line"] == "paper result"]
    return starts, results


def _key(x):
    return (x["start_kind"], x["start_position_on_tape"], x["direction"])


def _stored(lo, hi):
    """{(kind, start position, direction): the stored lines, each one (several humps can begin at one tick)} of the stretch's starts."""
    import pyarrow.parquet as pq
    out = {}
    for path in sorted(STORED.glob("ends-starts-*-20231002.parquet")):
        kind = path.name[len("ends-starts-"):-len("-20231002.parquet")]
        if kind == "program":
            continue
        for row in pq.read_table(path).to_pylist():
            if lo <= row["start_position_on_tape"] <= hi:
                out.setdefault((kind, row["start_position_on_tape"], row["direction"]), []).append(row)
    return out


def _journaled(d):
    """(kind, place, direction, trade) of every opening and every manager's firing the engine journaled in the stretch; a firing is the
    one action the rule's own file gives for it, read as job A's B-a reads it."""
    from tools.decider import closing_pieces as cp
    out = []
    for x, place in d.signal_log:
        fires = "open" if (d._rule_spec(x["rule"]) or {}).get("role") != "manager" else cp._own_action(base.PLATFORM, x["rule"])
        if x.get("action") == fires and x.get("trade_id") is not None and x.get("side") in ("buy", "sell"):
            out.append((f"rule-{x['rule']}", place[1], {"buy": "up", "sell": "down"}[x["side"]], x["trade_id"]))
    return out


def test_g1_the_managers_firings_are_kinds_of_start_and_their_own_ending_closes_a_laid_one(walked):
    d, lines, ticks, _ = walked
    starts, results = _split(lines)
    managers = {s["rule"] for s in starts if s["rule"] and (d._rule_spec(s["rule"]) or {}).get("role") == "manager"}
    fired = sorted(x for x in _journaled(d) if (d._rule_spec(x[0][len("rule-"):]) or {}).get("role") == "manager")
    laid = sorted((*_key(s), s["trade_id"]) for s in starts if s["laid"] and s["rule"] in managers)
    assert fired and laid == fired
    assert ("rule-CX13", 8811, "up") in {x[:3] for x in laid}, "the reviewer's concrete case"
    # its own ending: closed where the journal holds the manager's `exit` row of its own trade after the origin, open where it holds none
    result = {(r["laid_number"], r["exit"]): r for r in results}
    own = {}
    for s in starts:
        if not (s["laid"] and s["rule"] in managers):
            continue
        r = result[(s["laid_number"], f"rule_{s['rule']}_close (exit)")]
        ends = [place[1] for x, place in d.signal_log if (x["rule"], x.get("trade_id"), x["action"]) == (s["rule"], s["trade_id"], "exit")
                and place[1] > r["origin_position_on_tape"]]
        assert (r["status"], r["exit_position_on_tape"]) == (("closed", ends[0]) if ends else ("open at the end of the stretch", None)), r
        own.setdefault(s["rule"], []).append(r["status"])
    print("MEASURED managers' laid starts by kind:", dict(collections.Counter(x[0] for x in laid)), "| their own endings:",
          {k: dict(collections.Counter(v)) for k, v in own.items()}, "| all laid lines:", len(lines), "starts", len(starts),
          "results", len(results))


def test_d1_no_program_of_the_run_names_the_folder_of_what_is_known_afterwards():
    root = Path(__file__).resolve().parents[2] / "tools" / "decider"
    for name in ("row_deciders.py", "paper_from_rows.py", "programs/decider_take_where_readable.py"):
        assert "afterwards/" not in (root / name).read_text(), name


def test_d1_every_start_is_beside_every_exit_and_a_laid_trade_says_what_it_cannot_read(walked):
    from tools.decider import row_deciders as rd
    d, lines, ticks, _ = walked
    starts, results = _split(lines)
    exits = [x[0] for x in d.laid.exits]
    laid = [s for s in starts if s["laid"]]
    assert laid and len(starts) == d.laid.counts["starts"] + d.laid.counts["starts_not_laid"]
    assert all(s["why"] for s in starts if not s["laid"])
    assert [s["laid_number"] for s in starts] == list(range(1, len(starts) + 1)), "each start its own number"
    by_number = {s["laid_number"]: s for s in laid}
    per = {}
    for r in results:
        assert (_key(r), r["trade_id"]) == (_key(by_number[r["laid_number"]]), by_number[r["laid_number"]]["trade_id"])
        per.setdefault(r["laid_number"], []).append(r["exit"])
    assert len(per) == len(laid) and all(sorted(v) == sorted(exits) for v in per.values()), "each start beside each exit, once"
    for r in results:
        if r["exit"] in ("give_back", "give_back_also_before_profit"):
            assert r["status"] == rd.NO_POSITION and r["exit_position_on_tape"] is None
        if r["status"] == "closed":
            assert r["exit_position_on_tape"] > r["origin_position_on_tape"] >= r["start_position_on_tape"] - 1
        else:
            assert r["exit_position_on_tape"] is None and r["bid_change"] is None and r["ask_change"] is None
    kinds = {s["start_kind"] for s in laid}
    assert {"hump-on-trade", "hump-no-trade", "leg-first-step", "bid-run-second-step", "rule-CL14", "other-side-of-CL06"} <= kinds
    assert not any(k.startswith("program") for k in kinds)
    assert {s["direction"] for s in laid} == {"up", "down"}
    # a rule start's own written close is read from the journal's close signal of its rule
    closed_by_own = [r for r in results if r["exit"] == "rule_close" and r["status"] == "closed"]
    closes = [(x["rule"], x.get("trade_id"), place) for x, place in d.signal_log          # each close signal with the place it was journaled at
              if x.get("action") in ("close", "exit") and x.get("trade_data") is not False and x.get("reason") != "trade day ended"]
    assert closes and not [c for c in closes if c[2] is None], "a close signal with no place"
    assert closed_by_own and all(any(c[:2] == (r["rule"], r["trade_id"]) and c[2][1] <= r["exit_position_on_tape"] for c in closes) for r in closed_by_own)   # a place is (received_ns, position on the tape)
    assert not any(r["status"] == "closed" for r in results if r["exit"] == "rule_close" and r["rule"] is None)


def test_d1_the_laid_starts_and_their_ends_against_the_stored_lines(walked):
    import pyarrow.parquet as pq
    from tools.decider import research_cases as cases
    d, lines, ticks, _ = walked
    starts, results = _split(lines)
    at = {t.position: t for t in ticks}
    lo, hi = ticks[0].position, ticks[-1].position
    stored = _stored(lo, hi)
    mine = {}
    for s in starts:
        if s["laid"] and not s["start_kind"].startswith("other-side-of-"):
            mine.setdefault(_key(s), []).append(s)
    other_sides = [s for s in starts if s["start_kind"].startswith("other-side-of-")]
    rules = set(mine)
    for s in other_sides:           # job A6: the other side stands at the rule's own start tick, the other way
        rule = "rule-" + s["start_kind"].rsplit("-", 1)[1]
        assert (rule, s["start_position_on_tape"], {"up": "down", "down": "up"}[s["direction"]]) in rules

    # ---- the starts: every one that differs is listed with its reason; a difference with none is a failure
    differ = [("stored, not laid", k) for k in stored if k not in mine] + [("laid, not stored", k) for k in mine if k not in stored]
    differ += [("stored and laid a different number of times", k, len(stored[k]), len(mine[k])) for k in stored if k in mine and len(stored[k]) != len(mine[k])]
    listed = [(w, k, _reason(k[0]), *more) for w, k, *more in differ]
    for line in listed:
        print("DIFFERS:", *line)
    assert not [x for x in listed if x[2] is None], "a start differs from the stored one with no reason"
    counts = {}
    for k in sorted(set(stored) | set(mine)):
        c = counts.setdefault(k[0], [0, 0, 0])
        c[0] += len(stored.get(k, []))
        c[1] += len(mine.get(k, []))
        c[2] += min(len(stored.get(k, [])), len(mine.get(k, [])))
    print("STARTS (kind: stored, laid, both):", counts, "| other sides laid:", len(other_sides))

    # G-1: a reason above never covers a start the engine journaled here and the driver did not lay
    unlaid = collections.Counter(_journaled(d)) - collections.Counter((*_key(s), s["trade_id"]) for k in mine for s in mine[k])
    assert not unlaid, f"journaled by the engine and not laid: {sorted(unlaid)[:40]}"

    # ---- the ends
    result = {(r["laid_number"], r["exit"]): r for r in results}
    assert len(result) == len(results), "one line a start and exit"
    humps = {h["hump"]: h for h in pq.read_table(DAY_FOLDER / "research-threads" / "research-humps-20231002.parquet",
                                                  columns=["hump", "ended_on", "ended_received_ns"]).to_pylist()}
    step = d.laid.price_step
    compared, hump_listed, wrong = {e: [0, 0] for e in EXIT_OF}, [], []
    pairs = [(key, row, s) for key, held in stored.items() for row, s in zip(held, mine.get(key, []))]
    for key, row, start in pairs:
        origin = row["origin_position_on_tape"]
        for end, exit_name in EXIT_OF.items():
            r = result[(start["laid_number"], exit_name)]
            assert r["origin_position_on_tape"] == origin, (key, r["origin_position_on_tape"], origin)
            status, pos = row[f"{end}_status"], row[f"{end}_position_on_tape"]
            if end != "hump_end":
                expect = int(pos) if status == "after the origin" and int(pos) <= hi else None
            else:
                expect = None
                number = row["hump_under_way_at_origin"]
                if number in ("", None):
                    if not r["status"].startswith("no reading: no hump under way"):
                        wrong.append((key, end, "no hump under way stored", r["status"]))
                    continue
                h = humps[int(number)]
                if h["ended_received_ns"] is not None:       # the first tick at or after the stored end's moment
                    if h["ended_on"] == cases.HUMP_ON_TRADE:         # ended by a trade: the stored end IS that trade's tick
                        expect = int(pos) if pos not in ("", None) and origin < int(pos) <= hi else None
                    else:
                        expect = next((t.position for t in ticks if t.received_ns >= h["ended_received_ns"] and t.position > origin), None)
            if expect is None:
                compared[end][1] += 1
                if r["status"] != "open at the end of the stretch":
                    wrong.append((key, end, "open at the end", r["status"], r["exit_position_on_tape"]))
                continue
            compared[end][0] += 1
            if r["status"] != "closed" or r["exit_position_on_tape"] != expect:
                wrong.append((key, end, "tick", expect, r["status"], r["exit_position_on_tape"]))
                continue
            for quote in ("bid", "ask"):
                stored_change = row[f"{end}_{quote}_change"]
                if stored_change in ("", None):
                    hump_listed.append((key, end, quote, "no stored result for this status: " + status, r[f"{quote}_change"]))
                    continue
                if end == "hump_end" and expect != int(pos):
                    a, b = at[expect].row[f"best_{quote}"], at.get(int(pos))
                    if b is None or b.row[f"best_{quote}"] != a:
                        hump_listed.append((key, end, quote, "the quote differs between the stored tick and the first tick after the moment",
                                            int(pos), expect, stored_change, r[f"{quote}_change"]))
                        continue
                if r[f"{quote}_change"] != int(stored_change):
                    wrong.append((key, end, quote, "change", stored_change, r[f"{quote}_change"]))
    for x in hump_listed:
        print("RESULT LISTED, NOT COMPARED:", x)
    print("ENDS (compared at the same tick, compared as open at the end):", compared, "| price step", step)
    assert not wrong, f"{len(wrong)} of the ends differ: {wrong[:40]}"
    assert all(v[0] for v in compared.values()), compared


def test_d1_no_line_rests_on_a_later_tick_a_shorter_stretch_writes_the_same_lines_up_to_its_end(walked):
    _, full, _, _ = walked
    _, short, ticks, _ = walk_the_driver(CUT_NS)
    hi = ticks[-1].position
    full_starts, full_results = _split(full)
    short_starts, short_results = _split(short)
    assert [s for s in full_starts if s["start_position_on_tape"] <= hi] == short_starts
    closed = lambda rs: sorted(json.dumps(r, sort_keys=True) for r in rs if r["status"] == "closed" and r["exit_position_on_tape"] <= hi)
    assert closed(short_results) == closed(full_results) and closed(short_results)
    opened = {(r["laid_number"], r["exit"]) for r in short_results if r["status"] != "closed"}
    assert not opened & {(r["laid_number"], r["exit"]) for r in full_results if r["status"] == "closed" and r["exit_position_on_tape"] <= hi}


def test_d1_measured_the_bytes_and_the_time_a_tick_takes(walked):
    d, lines, ticks, taken = walked
    size = lambda o, seen: 0 if id(o) in seen else (seen.add(id(o)) or sys.getsizeof(o) + (
        sum(size(k, seen) + size(v, seen) for k, v in o.items()) if isinstance(o, dict) else
        sum(size(v, seen) for v in o) if isinstance(o, (list, tuple, set)) else size(vars(o), seen) if hasattr(o, "__dict__") else 0))
    held = [r["opening"] for r in d.trades.values() if r["opening"] is not None]
    seen = set()
    kept = sum(size(o["tick"], seen) + (size(o["before"], seen) if o["before"] is not None else 0) for o in held)
    text = sum(len(json.dumps(x, default=str)) + 1 for x in lines)
    print("LAID:", len(ticks), "ticks;", d.laid.counts, "; exits", len(d.laid.exits), "; bytes", text, "=", round(text / len(ticks)), "a tick,",
          round(text / max(d.laid.counts["starts"], 1)), "a start; laid step ns a tick: total", sum(taken), "mean", sum(taken) // len(taken),
          "most", max(taken))
    ticks_held = {o["tick"].position for o in held} | {o["before"].position for o in held if o["before"] is not None}
    print("THE DRIVER'S OPENING RECORDS:", len(d.trades), "open signals keep", len(ticks_held), "ticks,", kept, "bytes")


def test_fe_the_count_for_planning_on_the_half_hour_and_its_refusals(walked, tmp_path, capsys):
    from tools.decider import count_for_planning as plan
    _, lines, _, _ = walked
    laid = tmp_path / "laid.jsonl"
    laid.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf8")
    args = ["--laid", str(laid), "--stored", str(STORED), "--rows", str(DAY_FOLDER), "--from-ns", str(base.FROM_NS),
            "--to-ns", str(base.TO_NS), "--platform", str(base.PLATFORM), "--picking", "picking_exit_state_alone"]
    assert plan.main(args + ["--trade-day", base.DAY.isoformat()]) == 0
    got = json.loads(capsys.readouterr().out)
    assert (got["starts_that_send_an_order"], got["trade_ticks"], got["not_counted"]) == (217, 117710, [])
    # G-2: the three managers' trades beside every start
    assert (got["trades"], got["trade_ticks_with_the_managers"], got["most_open_at_once"]) == (868, 470840, 404)
    assert plan.main(args + ["--trade-day", base.DAY.isoformat(), "--order-rules", "CL06"]) == 0
    one = json.loads(capsys.readouterr().out)
    assert 0 < one["trades"] == one["starts_that_send_an_order"] < 217 and one["trade_ticks"] == one["trade_ticks_with_the_managers"]
    walk, stored = got["from_the_laid_lines"], got["from_the_stored_lines"]
    assert (walk["starts_that_send_an_order"], walk["trade_ticks"], walk["open_at_the_end"]) == (200, 107159, 83)
    assert (stored["starts_that_send_an_order"], stored["trade_ticks"]) == (17, 10551)
    assert got["ticks_of_the_stretch"] == 2271
    # the sealed trade day is refused before a file is opened: every path given here does not exist
    nowhere = str(tmp_path / "nowhere")
    with pytest.raises(SystemExit) as refused:
        plan.main(["--laid", nowhere, "--stored", nowhere, "--rows", nowhere, "--from-ns", "1", "--to-ns", "2", "--picking",
                   "picking_exit_state_alone", "--platform", nowhere, "--trade-day", "2023-10-18"])
    assert refused.value.code == 2 and "trade day 2023-10-18 is not opened" in capsys.readouterr().err
    # and by count() and stretch_places() called from Python: every path given here does not exist either
    with pytest.raises(ValueError, match="trade day 2023-10-18 is not opened"):
        plan.stretch_places(nowhere, plan.SEALED, 1, 2)
    with pytest.raises(ValueError, match="trade day 2023-10-18 is not opened"):
        plan.count(nowhere, nowhere, [], plan.SEALED, "line_against_the_trade_once_the_dipole_is_with (exit)", set(), {})
    assert plan.SEALED.isoformat() == "2023-10-18"


# the kept journal of run 9c738b13 (trade day 2023-10-02): real rows of the platform's session
KEPT = ("05085359:tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
        "30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f/events.jsonl.gz")


def test_g3_the_earlier_lines_made_once_are_byte_for_byte_those_made_at_every_call(walked):
    import gzip, os, subprocess, time
    from tools.decider import closing_options as co, row_deciders as rd
    from tools.decider.programs import decider_take_where_readable as take, decider_v2
    from tools.kgraph import signal_packet as sp
    data = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
    raw = subprocess.run(["git", "-C", data, "show", KEPT], capture_output=True, check=True).stdout
    kept = [r for r in map(json.loads, gzip.decompress(raw).decode().splitlines()) if r["kind"] in sp.ROW_FIELDS]
    assert len(kept) == 2607
    _, _, ticks, _ = walked
    tick, before = ticks[-1], ticks[-2]
    openings = {r["rule"]: r for r in kept if r["kind"] == "signal" and r["action"] == "open"}
    assert "CL06" in openings and len(openings) > 2
    first = {}
    for r in kept:
        if r["kind"] == "signal" and r["action"] == "open":
            first.setdefault(r["rule"], r)
    dump = lambda x: json.dumps(x, default=str).encode()

    def answers(packet, sig):
        state = co.AtTick(question=dict(rule=sig["rule"], trade_id="z", side="long" if sig["side"] == "buy" else "short",
                                        best_bid=tick.row["best_bid"], best_offer=tick.row["best_ask"]),
                          tick=tick, before_tick=before, lines=packet["lines"], rule_spec=None, stretch_end_ns=base.TO_NS)
        asks = [f(state) for f in (co._g1, co._g2, co._o3a, co._o3b, co._o3c, co._o3d)]
        return dump([decider_v2.decide(packet), take.decide(packet), asks, co.compare_with_whole(state, [])])

    def timed(f, times):
        began = time.perf_counter()
        for _ in range(times):
            f()
        return round((time.perf_counter() - began) / times * 1e3, 3)

    held, shared, table = [], rd.EarlierLines(), []
    for n in (50, 400, len(kept)):
        held += kept[len(held):n]                 # one list that grows as rows arrive, as the driver's does
        # a call standing after all n rows (its trade's opening at the end), and each rule's first opening (a call with fewer before it)
        calls = [dict(openings[rule], sequence=held[-1]["sequence"] + 1) for rule in openings]
        calls += [s for s in first.values() if s["sequence"] <= held[-1]["sequence"]]
        for sig in calls:
            old = rd.build_packet(sig, held, sig["run"], tick, before)
            new = rd.build_packet(sig, held, sig["run"], tick, before, shared=shared)
            assert dump(new) == dump(old), (n, sig["rule"], sig["sequence"])
        sig = dict(openings["CL06"], sequence=held[-1]["sequence"] + 1)
        old = rd.build_packet(sig, held, sig["run"], tick, before)
        new = rd.build_packet(sig, held, sig["run"], tick, before, shared=shared)
        assert answers(new, sig) == answers(old, sig)
        assert dump(new) == dump(old), "a program wrote to what it was handed"
        assert len(new["lines"]) > n
        table.append(dict(earlier_rows=n, build_ms_before=timed(lambda: rd.build_packet(sig, held, sig["run"], tick, before), 20),
                          build_ms_after=timed(lambda: rd.build_packet(sig, held, sig["run"], tick, before, shared=shared), 20),
                          three_asks_ms=timed(lambda: [co._g1(s), co._g2(s), co.compare_with_whole(s, [])] if (s := co.AtTick(
                              question=dict(rule="CL06", trade_id="z", side="long" if sig["side"] == "buy" else "short",
                                            best_bid=tick.row["best_bid"], best_offer=tick.row["best_ask"]), tick=tick,
                              before_tick=before, lines=new["lines"], rule_spec=None, stretch_end_ns=base.TO_NS)) else None, 10)))
    for row in table:
        print("MEASURED G-3:", row)
