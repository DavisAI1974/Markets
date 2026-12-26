"""Job A of the wiring build plan (ticket 50; builder run 1015): what the decider is carried and handed at a start and during a hold.

No platform session is run here: the run program's own Driver is handed REAL stored ticks (and with them the real reads of the stored
20-second line, as the walk hands them) of the daily files of trade day 2023-10-02. Every journal signal row is a row of the journal of kept
run 9c738b13, read from markets-data git at the commit that kept it, handed over unchanged except at the places marked `# change:`, each of
which names the field or fields changed and why. The platform's hold-call question is written here for the real tick (marked the same way),
and one A5 check sets the sayings of two real entries. Nothing is kept as a result and no order is made.
"""

import gzip
import json
import os
import subprocess
import types

import pytest

from tests.agent_program import test_closing_options as base_co
from tests.agent_program import test_row_feed_run as base

DAY_FOLDER = base_co.DAY_FOLDER
FROM_NS = base.FROM_NS
# a real hump of the 20-second line that ends between two ticks and begins again on the same side (found by reading the stored reads):
# ticks 8037 and 8038 both hold the line below zero, and between them the stored line was read zero and then below zero again
HUMP_TICK, HUMP_TO_NS = 8037, 1696199562544434296 + 1
# the journal of kept run 9c738b13 and the markets-data commit that keeps it
KEPT_COMMIT = "05085359"
KEPT_JOURNAL = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
                "30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f/events.jsonl.gz")
RUN_END_NS = HUMP_TO_NS + 1_650_000_000_000       # past the last row of the kept run's journal


@pytest.fixture(scope="module")
def kept():
    """Every journal signal row of kept run 9c738b13, in journal order."""
    r = subprocess.run(["git", "-C", str(os.environ.get("MARKETS_DATA", "/home/user/markets-data")), "show",
                        f"{KEPT_COMMIT}:{KEPT_JOURNAL}"], capture_output=True)
    if r.returncode:
        pytest.fail(f"markets-data has no commit {KEPT_COMMIT} that keeps run 9c738b13: {r.stderr.decode()}")
    return [x for x in map(json.loads, gzip.decompress(r.stdout).decode().splitlines()) if x["kind"] == "signal"]


def _driver(to_ns):
    from tools.decider import row_deciders as rd
    d = rd.Driver(DAY_FOLDER, base.DAY, FROM_NS, to_ns, None, types.SimpleNamespace(pace=None))
    return d, list(d.walk)


@pytest.fixture(scope="module")
def real():
    """The ticks from the trade day's first row past the end of kept run 9c738b13, and the Driver class's walk that gave them."""
    d, ticks = _driver(RUN_END_NS)
    by_position = {t.position: i for i, t in enumerate(ticks)}
    yield d, ticks, by_position
    d.walk.close()


@pytest.fixture(scope="module", autouse=True)
def engine():
    from tools.decider import feed_rows as fr
    fr.load_engine(base.PLATFORM)


def _fresh(walk_driver, ticks, upto):
    """A Driver that has been handed the ticks up to index `upto`, taken without a walk of its own."""
    from tools.decider import row_deciders as rd
    d = rd.Driver.__new__(rd.Driver)
    d._start_state()
    d.rows = []
    d.to_ns, d.session, d._catalogue = walk_driver.to_ns, None, None
    d.tick = d.prev_tick = d.prev_before = None
    for t in ticks[:upto + 1]:
        d.advance(t)
    return d


def _opens(kept, by, rule=None, side=None):
    """The kept run's opening rows as (index of the tick each was journaled at, row), in journal order."""
    return [(by[r["position"]], r) for r in kept
            if r["action"] == "open" and r["position"] in by and rule in (None, r["rule"]) and side in (None, r["side"])]


def _side(row):
    return {"buy": "long", "sell": "short"}[row["side"]]


def _asks(row):
    # change: the platform's hold-call question for a real row's trade, written here (its rule, trade id and side are the row's)
    return dict(rule=row["rule"], trade_id=row["trade_id"], side=_side(row))


def _rows_at(kept, ticks, i):
    return [r for r in kept if r["position"] == ticks[i].position]


# change: the platform's hold-call question written here, not one the platform made
def _ask(rule="CL11", trade_id="t1", side="long"):
    return dict(rule=rule, trade_id=trade_id, side=side)


def _values(t):
    return (t.per_tick.get("calc-research_columns") or [{}])[0]


def _signs(ticks, a, b):
    return frozenset(1 if v > 0 else -1 for t in ticks[a:b + 1] for v in [_values(t).get("exhaustion_20s")] if v)


# ======================================================================================================================= A1
def test_a1_the_opening_tick_the_ticks_held_and_the_line_signs_are_carried_from_the_opening(real, kept):
    d0, ticks, by = real
    k, row = next((i, r) for i, r in _opens(kept, by) if i + 250 < len(ticks) and _signs(ticks, i, i + 249) == frozenset({1, -1}))
    d = _fresh(d0, ticks, k)
    d.on_event(row)
    for n, j in enumerate(range(k + 1, k + 250), start=1):
        d.advance(ticks[j])
        st = d.hold_state(_asks(row))
        assert st.opened_tick is ticks[k] and st.opened_before_tick is ticks[k - 1] and st.ticks_held == n
        assert st.line_signs_since_opening == _signs(ticks, k, j)
    assert st.line_signs_since_opening == frozenset({1, -1}), "these real ticks hold both sides of the line"


def test_a1_a_signal_of_tick_k_is_read_by_the_hold_call_at_k_plus_1_and_only_there(real, kept):
    d0, ticks, by = real
    k, row = _opens(kept, by)[0]
    d = _fresh(d0, ticks, k)
    here = _rows_at(kept, ticks, k)
    for r in here:
        d.on_event(r)
    want = [r["sequence"] for r in here[here.index(row) + 1:]]       # the rows of the opening's own tick journaled after it
    seen = 0
    for j in range(k + 1, k + 600):
        d.advance(ticks[j])
        st = d.hold_state(_asks(row))          # the platform makes a tick's hold calls before the engine writes that tick's signals
        assert [r["sequence"] for r in st.signals_now] == want, j
        seen += bool(want)
        for r in _rows_at(kept, ticks, j):
            d.on_event(r)
        want = [r["sequence"] for r in _rows_at(kept, ticks, j)]
    assert seen >= 3, "real rows of several ticks are read"


def test_a1_a_timer_signals_carried_things_begin_at_the_row_before(real, kept):
    d0, ticks, by = real
    k, row = _opens(kept, by)[0]
    d = _fresh(d0, ticks, k + 1)        # as the platform does it: the message of the next row is in hand before its due timers fire
    # change: `received` of the real opening row is set between the two rows' own received times, as a timer's is (no kept run holds a
    # timer opening)
    d.on_event(dict(row, received=ticks[k + 1].received_ns - 1))
    st = d.hold_state(_asks(row))
    assert st.opened_tick is ticks[k] and st.opened_before_tick is ticks[k - 1] and st.ticks_held == 1
    assert st.line_signs_since_opening == _signs(ticks, k, k + 1)
    for name in ("opened_tick", "opened_before_tick"):
        assert getattr(st, name).position < ticks[k + 1].position


def test_a1_a_managers_trade_is_carried_its_parents_opening_and_none_where_the_parent_is_not_known(real, kept):
    d0, ticks, by = real
    k, row = _opens(kept, by)[0]
    d = _fresh(d0, ticks, k)
    d.on_event(row)
    d.advance(ticks[k + 5])
    tid = row["trade_id"]
    # change: the platform's hold-call question for a manager's trade, written here
    st = d.hold_state(dict(rule="CX05", trade_id=f"{tid}/CX05", side=_side(row)))
    assert st.opened_tick is ticks[k] and st.opening_of_parent == tid
    from tools.decider import closing_pieces as cp
    e = next(x for x in cp.read_pieces(st) if x["name"] == "line_on_the_other_side_at_the_start")
    assert e["reading"]["opening_tick_is_the_parent_trades"] == tid
    # change: the platform's hold-call question for a manager's trade, written here
    lost = d.hold_state(dict(rule="CX05", trade_id="nobody/CX05", side=_side(row)))
    assert lost.opened_tick is None and lost.signals_now is None and lost.ticks_held is None


def test_a1_the_guard_refuses_every_carried_field_holding_a_later_tick_and_any_carried_thing_with_no_tick_or_place(real):
    from tools.decider import closing_options as co
    _, ticks, _ = real
    now, later = ticks[500], ticks[501]
    place = (later.received_ns, later.position)
    read = dict(moment_received_ns=later.received_ns, position_on_tape=later.position, flow=0.0)
    cases = dict(before_tick=(later, None), opened_tick=(later, None), opened_before_tick=(later, None), origin_tick=(later, None),
                 hump_at_origin_ended_at=(read, None), ticks_held=(1, place), signals_now=([], place),
                 line_signs_since_opening=(frozenset({1}), place), hump_at_origin=(1, place), hold_state_seen_since_origin=(True, place),
                 opening_of_parent=("p", place))
    assert set(cases) == set(co.CARRIED_FIELDS)
    base_kw = dict(question={}, tick=now, before_tick=None, lines=None, rule_spec=None, stretch_end_ns=10 ** 30)
    for name, (value, at) in cases.items():
        kw = dict(base_kw, **{name: value}, carried_at={} if at is None else {name: at})
        with pytest.raises(ValueError, match="only afterwards"):
            co.AtTick(**kw)
        with pytest.raises(ValueError, match="no tick"):
            co.AtTick(**dict(kw, tick=None))
        if at is not None:
            with pytest.raises(ValueError, match="no place"):
                co.AtTick(**dict(kw, carried_at={}))
            co.AtTick(**dict(kw, carried_at={name: (now.received_ns, now.position)}))


# ======================================================================================================================= A2
def _entry_names():
    from tools.decider import closing_pieces as cp
    rules = cp.load_rules(base.PLATFORM)
    return [n for reg in (cp.PIECES, rules) for n, o in reg.items() if "entry" in o.kind], rules


def _entry_kind(rules, rule):
    o = rules.get(f"rule_{rule}_opening")
    return o is not None and o.kind == ("entry",)


def test_a2_every_entry_piece_is_read_at_a_starts_tick_by_the_driver_outside_the_question(real, kept):
    d0, ticks, by = real
    names, rules = _entry_names()
    k, row = next((i, r) for i, r in _opens(kept, by, side="sell") if _entry_kind(rules, r["rule"]))
    d = _fresh(d0, ticks, k)
    d.on_event(row)                                       # no session and no decider: a start that never reaches ask
    sequence, readings = d._start
    assert sequence == row["sequence"] and [e["name"] for e in readings] == names
    assert all(e["said_as"] == "entry" and e["says"] in ("up", "down", "no reading") and e["reason"] for e in readings)
    by_name = {e["name"]: e for e in readings}
    assert by_name[f"rule_{row['rule']}_opening"]["says"] == "down", "the start's own row is among the signals its reading holds"
    assert d.start_readings(row, ticks[k], ticks[k - 1]) is readings


def test_a2_a_timer_starts_readings_are_made_at_the_row_before_and_hold_the_signals_of_that_tick_up_to_its_own(real, kept):
    d0, ticks, by = real
    _, rules = _entry_names()
    k, first = next((i, r) for i, r in _opens(kept, by, side="buy") if _entry_kind(rules, r["rule"]))
    second = next(r for _, r in _opens(kept, by) if r["sequence"] > first["sequence"] and r["rule"] != first["rule"])
    d = _fresh(d0, ticks, k)
    d.on_event(first)                                     # journaled at tick k by the engine
    d.advance(ticks[k + 1])
    # change: `received` of the second real opening is set between the two rows' own received times, as a timer's is
    d.on_event(dict(second, received=ticks[k + 1].received_ns - 1))
    sequence, readings = d._start
    mine = next(e for e in readings if e["name"] == f"rule_{first['rule']}_opening")
    assert sequence == second["sequence"] and mine["says"] == "up" and [s["trade_id"] for s in mine["reading"]["signals"]] == [first["trade_id"]]
    size = next(e for e in readings if e["name"] == "size_larger_at_the_best_quotes")
    assert size["reading"] == dict(best_bid_size=ticks[k].row["best_bid_size"], best_ask_size=ticks[k].row["best_ask_size"])


# ======================================================================================================================= A4
def _says(state, name):
    from tools.decider import closing_pieces as cp
    return next(x for x in cp.read_pieces(state) if x["name"] == name)


def _reads():
    """Every read of the stored 20-second line of the trade day, by (moment, place on the tape): read by the check itself."""
    import pyarrow.parquet as pq
    t = pq.read_table(DAY_FOLDER / "crypto-ng-tick" / "crypto-ng-tick-line-20s-20231002.parquet",
                      columns=["moment_received_ns", "position_on_tape", "flow"]).to_pydict()
    return sorted(((m, -1 if p is None else p), f) for m, p, f in zip(t["moment_received_ns"], t["position_on_tape"], t["flow"]))


def _sg(v):
    return 0 if v is None or v == 0 else (1 if v > 0 else -1)


def test_a4_a_hump_that_ends_between_two_ticks_and_begins_again_on_the_same_side_is_read_as_ended(real, kept):
    d0, ticks, by = real
    h = by[HUMP_TICK]
    a, b = ticks[h], ticks[h + 1]
    assert a.row["ends_exchange_event"] and _sg(_values(a)["exhaustion_20s"]) == _sg(_values(b)["exhaustion_20s"]) == -1
    reads = _reads()
    between = [f for key, f in reads if (a.received_ns, a.position) < key <= (b.received_ns, b.position)]
    assert 0 in [_sg(f) for f in between] and _sg(between[-1]) == -1, "the stored reads between the two ticks: ended, then begun again"

    def in_this_hump(i):                                  # the line's latest read at the origin and every read from there to `a` are below zero
        o = next(j for j in range(i, len(ticks)) if ticks[j].row["ends_exchange_event"])
        upto = [f for key, f in reads if key <= (ticks[o].received_ns, ticks[o].position)]
        since = [f for key, f in reads if (ticks[o].received_ns, ticks[o].position) < key <= (a.received_ns, a.position)]
        return o <= h and upto and _sg(upto[-1]) == -1 and all(_sg(f) == -1 for f in since)

    k, row = next((i, r) for i, r in _opens(kept, by, side="sell") if i < h and in_this_hump(i))
    o = next(j for j in range(k, len(ticks)) if ticks[j].row["ends_exchange_event"])
    d = _fresh(d0, ticks, k)
    d.on_event(row)
    for i in range(k + 1, h + 1):
        d.advance(ticks[i])
    st = d.hold_state(_asks(row))
    assert st.origin_tick is ticks[o] and st.hump_at_origin == -1 and _says(st, "hump_of_the_line_has_ended")["says"] == "stay"
    d.advance(b)
    st = d.hold_state(_asks(row))
    e = _says(st, "hump_of_the_line_has_ended")
    assert e["says"] == "close" and _sg(e["reading"]["ended_at_read"]["flow"]) == 0
    read = st.hump_at_origin_ended_at
    assert a.received_ns < read["moment_received_ns"] <= b.received_ns


def test_a4_both_ends_counted_from_the_origin_say_at_every_tick_what_the_stored_reads_and_values_give(real, kept):
    """Every opening of the kept run up to a minute past the hump, each against the check's own reading of the stored reads and line values."""
    import bisect
    d0, ticks, by = real
    reads = _reads()
    keys = [key for key, _ in reads]
    last = next(i for i, t in enumerate(ticks) if t.received_ns > HUMP_TO_NS + 60_000_000_000)
    rows = {}
    for i, r in _opens(kept, by):
        if i < last:
            rows.setdefault(i, []).append(r)
    first = min(rows)
    d = _fresh(d0, ticks, first - 1)
    openings = {}
    for i in range(first, last):
        d.advance(ticks[i])
        for r in rows.get(i, ()):
            d.on_event(r)
            openings[r["trade_id"]] = (i, r)
        if (i - first) % 13:
            continue
        for tid, (k, row) in openings.items():
            if i == k:
                continue
            side = _side(row)
            st = d.hold_state(_asks(row))
            o = next((j for j in range(k, i + 1) if ticks[j].row["ends_exchange_event"]), None)
            hump, hold = _says(st, "hump_of_the_line_has_ended"), _says(st, "hold_state_has_ended")
            if o is None:
                assert hump["reason"] == hold["reason"] == "no reading: the start's own exchange event has not ended"
                continue
            assert st.origin_tick is ticks[o]
            at = bisect.bisect_right(keys, (ticks[o].received_ns, ticks[o].position))
            now = bisect.bisect_right(keys, (ticks[i].received_ns, ticks[i].position))
            side_at_origin = _sg(reads[at - 1][1]) if at else 0
            if not side_at_origin:
                assert hump["says"] == "no reading" and "no hump under way at the origin" in hump["reason"]
            else:
                ended = any(_sg(f) != side_at_origin for _, f in reads[at:now])
                assert hump["says"] == ("close" if ended else "stay"), (tid, i)
            me = 1 if side == "long" else -1
            held = [_sg(_values(t)["exhaustion_20s"]) == me and _sg(_values(t)["dipole_60s"]) == -me for t in ticks[o:i + 1]]
            assert hold["says"] == ("close" if any(held) and not held[-1] else "stay"), (tid, i)
    assert {_side(r) for _, r in openings.values()} == {"long", "short"} and len(openings) >= 32


def test_a4_the_two_ends_say_no_reading_before_the_starts_own_event_has_ended(real, kept):
    d0, ticks, by = real
    k, row = next((i, r) for i, r in _opens(kept, by) if not ticks[i].row["ends_exchange_event"])
    d = _fresh(d0, ticks, k)
    d.on_event(row)
    st = d.hold_state(_asks(row))
    assert st.origin_tick is None and st.hump_at_origin is None and st.hold_state_seen_since_origin is None
    for name in ("hump_of_the_line_has_ended", "hold_state_has_ended"):
        assert _says(st, name)["reason"] == "no reading: the start's own exchange event has not ended"
    j = next(i for i in range(k + 1, len(ticks)) if ticks[i].row["ends_exchange_event"])
    for i in range(k + 1, j + 1):
        d.advance(ticks[i])
    assert d.hold_state(_asks(row)).origin_tick is ticks[j]


# ======================================================================================================================= A5
def _hold_call(d, question, lines=None, also_before_profit=None):
    """One hold call of the driver on the real tick in hand: the entries read and the picking in force, as Driver.hold makes them. The two
    readings the platform makes itself (rule_close, give_back) are not signalled here."""
    from tools.decider import closing_options as co, closing_pieces as cp
    cp.load_rules(base.PLATFORM)
    st = d.hold_state(question)
    forms, _ = cp.read_forms(st)
    return co.read_all(st) + forms


def _platform_question(tick, rule, trade_id, side):
    # change: the platform's own hold-call question, written here for the real tick: its quotes are the tick's; no rule close is signalled
    # and the give-back holds no profit, so neither of the two says close
    return dict(rule=rule, trade_id=trade_id, side=side, contracts=1, received=tick.received_ns, best_bid=tick.row["best_bid"],
                best_offer=tick.row["best_ask"], rule_close=dict(signalled=False, reason=None, received=None),
                give_back=dict(fraction="0.2", open_profit=0, highest_open_profit=0, armed=False, would_close=False))


def _close_on(d0, ticks, by, kept, name):
    """The first real hold call at which the option `name` says close, the kept run's journal rows handed at their own ticks and every
    opening of the run followed (a rule's option: that rule's trades; another: the long trades): (entries, question)."""
    rule = name.split("_")[1] if name.startswith("rule_") else None
    start = _opens(kept, by, rule=rule)[0][0]
    d = _fresh(d0, ticks, start - 1)
    at = {}
    for r in kept:
        if r["position"] in by:
            at.setdefault(by[r["position"]], []).append(r)
    open_trades = []
    for i in range(start, len(ticks)):
        d.advance(ticks[i])
        for row in open_trades:
            q = _platform_question(ticks[i], row["rule"], row["trade_id"], _side(row))
            entries = _hold_call(d, q)
            if next(e for e in entries if e["name"] == name)["says"] == "close":
                return entries, q
        for r in at.get(i, ()):
            d.on_event(r)
            if r["action"] == "open" and (r["rule"] == rule if rule else r["side"] == "buy"):
                open_trades.append(r)
    raise AssertionError(f"{name} said close at no tick of these")


def test_a5_each_of_three_named_exits_closes_on_that_one_and_no_other_through_the_platforms_refusal(real, kept):
    from tools.decider import closing_options as co, closing_pieces as cp
    from paper_platform.paper_execution import PaperExecution
    d0, ticks, by = real
    rules = cp.load_rules(base.PLATFORM)
    rule_exit = next(f"{n} (exit)" for n, o in rules.items() if n.endswith("_close") and o.kind == ("exit",))
    for name in ("o4_step_against", "step_with_the_20s_line_on_its_side (exit)", rule_exit):
        entries, q = _close_on(d0, ticks, by, kept, name)
        text, pick = co.picking("picking_one_named_exit", name, cp.exit_option_names)
        action, picked, options = pick(entries)
        assert (action, picked) == ("close", name) and [e["name"] for e in options if e["disposition"] == "picked"] == [name]
        assert all(e["says"] == o["says"] and o["picking"] == text and name in text for e, o in zip(entries, options))
        offered = ["rule_close", "give_back"] + [e["name"] for e in entries if e["name"] not in ("rule_close", "give_back")]
        assert PaperExecution._refusal(dict(action=action, picked=picked, options=options), offered) is None, name


def test_a5_the_two_pickings_of_the_paper_test_on_real_entries(real, kept):
    from tools.decider import closing_options as co
    from paper_platform.paper_execution import PaperExecution
    d0, ticks, by = real
    entries, _ = _close_on(d0, ticks, by, kept, co.EXIT_STATE)
    offered = ["rule_close", "give_back"] + [e["name"] for e in entries if e["name"] not in ("rule_close", "give_back")]
    # change: the give-back's saying is set to close on the real entries, so that both say close
    both = [dict(e, says="close") if e["name"] == "give_back" else e for e in entries]
    for pick, want in ((co.picking_exit_state_or_give_back, "the exit state says close at this tick too and is the one picked"),
                       (co.picking_exit_state_alone, "the picking in force closes on the exit state alone; this option says close")):
        action, picked, options = pick(both)
        gb = next(e for e in options if e["name"] == "give_back")
        assert (action, picked, gb["says"], gb["disposition"]) == ("close", co.EXIT_STATE, "close", "not picked: " + want)
        assert PaperExecution._refusal(dict(action=action, picked=picked, options=options), offered) is None
    # change: the exit state's saying set to stay and the give-back's to close: the give-back closes under `or` only
    only = [dict(e, says="stay") if e["name"] == co.EXIT_STATE else e for e in both]
    action, picked, options = co.picking_exit_state_or_give_back(only)
    assert (action, picked) == ("close", "give_back") and PaperExecution._refusal(dict(action=action, picked=picked, options=options), offered) is None
    action, picked, options = co.picking_exit_state_alone(only)
    assert (action, picked) == ("stay", None) and PaperExecution._refusal(dict(action=action, picked=picked, options=options), offered) is None


def test_a5_the_driver_takes_the_picking_by_name_the_default_is_run_9c738b13s_and_a_wrong_name_is_refused_when_it_is_set_up():
    from tools.decider import closing_options as co, closing_pieces as cp, row_deciders as rd
    cp.load_rules(base.PLATFORM)
    mk = lambda **kw: rd.Driver(DAY_FOLDER, base.DAY, FROM_NS, FROM_NS + 1_000_000_000, None, types.SimpleNamespace(pace=None), **kw)
    d = mk()
    assert (d.picking_name, d.picking_text, d.pick) == ("picking_as_run_9c738b13", co.PICKING_IN_FORCE, co.picking_as_run_9c738b13)
    d.walk.close()
    d = mk(picking="picking_exit_state_alone")
    assert d.pick is co.picking_exit_state_alone and "picking_exit_state_alone" in d.picking_text
    d.walk.close()
    for kw in (dict(picking="picking_that_is_not"), dict(picking="picking_one_named_exit"),
               dict(picking="picking_one_named_exit", picked_exit="hold_state_has_ended"),        # the name it has is `... (exit)`
               dict(picking="picking_one_named_exit", picked_exit="size_larger_at_the_best_quotes (hold)"),
               dict(picking="picking_exit_state_alone", picked_exit="give_back")):
        with pytest.raises(ValueError):
            mk(**kw)


# ======================================================================================================================= A6
def test_a6_the_other_side_of_cl06_and_cl15_is_read_at_their_real_starts_and_says_no_reading_elsewhere(real, kept):
    d0, ticks, by = real
    firsts = sorted((_opens(kept, by, rule=rule)[0] for rule in ("CL06", "CL15")), key=lambda x: x[1]["sequence"])
    d = _fresh(d0, ticks, 0)
    done = 1
    for i, row in firsts:
        for t in ticks[done:i + 1]:
            d.advance(t)
        done = max(done, i + 1)
        d.on_event(row)
        readings = {e["name"]: e for e in d._start[1]}
        other = {"buy": "down", "sell": "up"}[row["side"]]
        assert readings[f"other_side_of_{row['rule']}_start"]["says"] == other, (row["rule"], row["side"], i)
        program = readings["other_side_of_the_programs_start"]
        assert program["says"] == "no reading" and program["reason"] == "no reading: the program's own trades are kept out of a packet by the known-at table"
    i, row = next((i, r) for i, r in _opens(kept, by, rule="CL11") if i >= done)
    for t in ticks[done:i + 1]:
        d.advance(t)
    d.on_event(row)
    readings = {e["name"]: e for e in d._start[1]}
    for rule in ("CL06", "CL15"):
        e = readings[f"other_side_of_{rule}_start"]
        assert e["says"] == "no reading" and e["reason"] == f"no reading: no start of {rule} is among the signals this reading holds"


def test_a6_the_other_side_takes_the_word_opposite_to_the_starts_on_both_sides(real, kept):
    d0, ticks, by = real
    for rule in ("CL06", "CL15"):
        for side, other in (("buy", "down"), ("sell", "up")):
            k, row = _opens(kept, by, rule=rule, side=side)[0]
            d = _fresh(d0, ticks, k)
            d.on_event(row)
            assert next(e for e in d._start[1] if e["name"] == f"other_side_of_{rule}_start")["says"] == other


# ======================================================================================================================= A-a
def _at_row(ticks, by, row, rows):
    """An AtTick at the real tick a journal row was journaled at, holding `rows`, for a trade on the row's own side."""
    from tools.decider import closing_options as co
    t = ticks[by[row["position"]]]
    return co.AtTick(question=dict(rule="CL03", trade_id="x", side=_side(row)), tick=t, before_tick=None, lines=None, rule_spec=None,
                     stretch_end_ns=10 ** 30, signals_now=rows, carried_at=dict(signals_now=(t.received_ns, t.position)))


def test_aa_only_a_rules_own_action_is_read_as_it_firing(real, kept):
    from tools.decider import closing_pieces as cp
    _, ticks, by = real
    rules = cp.load_rules(base.PLATFORM)
    other = [r for r in kept if r["action"] not in ("open", "close", "exit", "hold", "suspend additions") and r.get("side")]
    assert len(other) == 13, "the kept run's rows with a side that are no opening, no close and no manager's own action"
    for r in other:
        o = rules[f"rule_{r['rule']}_opening"]
        says, _, reading = o.says(_at_row(ticks, by, r, [r]))
        assert says == o.says(_at_row(ticks, by, r, []))[0] and says in ("no reading", "stay"), (r["sequence"], r["rule"], r["action"], says)
        if o.kind in (("entry",), ("hold",)):
            assert says == "no reading", (r["sequence"], says)
        assert [s["action"] for s in reading["signals"]] == [r["action"]], "the row stays in the reading under its own name"
    spoke = 0
    for r in kept:                  # the real openings, and CX13's own action, still make the forms speak
        if r["action"] not in ("open", "suspend additions"):
            continue
        o = rules[f"rule_{r['rule']}_opening"]
        want = {("entry",): {"buy": "up", "sell": "down"}[r["side"]], ("hold",): "stay", ("exit",): "close", (): "no reading"}[o.kind]
        assert o.says(_at_row(ticks, by, r, [r]))[0] == want, (r["sequence"], r["rule"])
        spoke += want != "no reading"
    assert spoke >= 200
    printed = next(r for r in other if r["action"] == "print observed" and r["side"] == "buy")
    warned = next(r for r in other if r["action"] == "release warning")
    # change: the real row's `rule` only, to a manager of the exit kind and one of the hold kind (the kept run holds no row of CX05 or CX11)
    for row, rule, want in ((printed, "CX05", "stay"), (warned, "CX11", "no reading")):
        r = dict(row, rule=rule)
        assert rules[f"rule_{rule}_opening"].says(_at_row(ticks, by, r, [r]))[0] == want, rule


# ======================================================================================================================= A-c
def test_ac_cl15s_quote_holds_cl15s_own_figures_and_both_mechanisms_say_both_directions_at_the_humps_end():
    from tools.decider import closing_pieces as cp
    by_entry = {c["entry"]: json.dumps(c["claim"]) for c in cp.claims(base.PLATFORM)}
    assert "and CL15 up (722/252/1,012; 898/340/1,020; 767/236/1,300)" in by_entry["other_side_of_CL15_start"]
    assert "1,451/630/2,328" not in by_entry["other_side_of_CL15_start"]
    for rule in ("CL06", "CL15"):
        o = cp.PIECES[f"other_side_of_{rule}_start"]
        assert "both directions at the end of the hump" in o.mechanism and "at the end of the hold state only up is on record" in o.mechanism


# ======================================================================================================================= A-d
def test_ad_a_signal_row_with_no_place_on_the_tape_is_refused(real, kept):
    d0, ticks, by = real
    k, row = _opens(kept, by)[0]
    d = _fresh(d0, ticks, k)
    d.on_event(row)
    later = next(r for r in kept if r["sequence"] > row["sequence"] and r["received"] > row["received"])
    d.advance(None)                        # two messages in a row that are not the rows gate's: no tick in hand and none before it
    d.advance(None)
    d.on_event(later)                      # after real ticks it takes the last gate tick as its place (E-b)
    assert d.signal_log[-1] == (later, (ticks[k].received_ns, ticks[k].position))
    d = _fresh(d0, ticks, -1)              # change: a driver that has seen no tick: the one place a row can still have no place
    d.on_event(row)
    d.on_event(later)
    assert d.signal_log[-1] == (later, None)
    d.advance(ticks[k + 1])
    with pytest.raises(ValueError, match="no place"):
        d.hold_state(_asks(row))


# ======================================================================================================================= A-f
def test_af_a_close_said_by_the_exit_state_at_or_before_the_origin_is_journaled_and_not_taken(real, kept):
    from tools.decider import closing_options as co, closing_pieces as cp
    d0, ticks, by = real
    cp.load_rules(base.PLATFORM)

    def held(k):                           # a tick whose own event has not ended, the exit state holding at its origin
        if ticks[k].row["ends_exchange_event"]:
            return None
        o = next((j for j in range(k + 1, len(ticks)) if ticks[j].row["ends_exchange_event"]), None)
        if o is None:
            return None
        line, dipole = _sg(_values(ticks[o]).get("exhaustion_20s")), _sg(_values(ticks[o]).get("dipole_60s"))
        return (k, o, dipole) if line and dipole and line == -dipole else None

    k, o, s = next(x for x in map(held, range(by[kept[0]["position"]], len(ticks))) if x)
    row = next(r for _, r in _opens(kept, by, side={1: "buy", -1: "sell"}[s]))
    for name, one in (("picking_exit_state_alone", None), ("picking_exit_state_or_give_back", None), ("picking_one_named_exit", co.EXIT_STATE)):
        d = _fresh(d0, ticks, k)
        d.picking_name, d.holds = name, []
        d.picking_text, d.pick = co.picking(name, one, cp.exit_option_names)
        # change: `received` of the real opening row is set to this tick's, a start whose own exchange event has not ended
        d.on_event(dict(row, received=ticks[k].received_ns))

        def read(question, d=d):
            st = d.hold_state(question)
            return st, None, co.read_all(st) + cp.read_forms(st)[0], []
        d._read = read
        taken = None
        for i in range(k + 1, len(ticks)):
            d.advance(ticks[i])
            q = _platform_question(ticks[i], row["rule"], row["trade_id"], _side(row))
            got = d.hold(q)
            e = next(x for x in got["options"] if x["name"] == co.EXIT_STATE)
            if i <= o:
                assert got["action"] == "stay" and got["picked"] is None, (name, i)
                if i == o:
                    assert e["says"] == "close" and "said at or before the origin, not taken" in e["disposition"], e
            elif e["says"] == "close":
                assert got["action"] == "close" and got["picked"] == co.EXIT_STATE
                taken = i
                break
        assert taken is not None and taken > o


# ======================================================================================================================= B-a
def test_ba_a_managers_own_ending_closes_its_trade_in_its_close_form(real, kept):
    from tools.decider import closing_options as co, closing_pieces as cp
    _, ticks, by = real
    rules = cp.load_rules(base.PLATFORM)
    base_row = next(r for r in kept if r["action"] == "suspend additions" and r["position"] in by)

    def says(rule, action):
        # change: `rule`, `action` and the trade id's last part of the kept run's CX13 row, to another manager's row as the engine journals
        # it (`<parent's id>/<manager>`); the kept run holds no manager's own ending
        r = dict(base_row, rule=rule, action=action, trade_id=base_row["trade_id"].rsplit("/", 1)[0] + "/" + rule)
        t = ticks[by[r["position"]]]
        st = co.AtTick(question=dict(rule=rule, trade_id=r["trade_id"], side=_side(r)), tick=t, before_tick=None, lines=None, rule_spec=None,
                       stretch_end_ns=10 ** 30, signals_now=[r], carried_at=dict(signals_now=(t.received_ns, t.position)))
        return rules[f"rule_{rule}_close"].says(st)[0]

    for rule in ("CX11", "CX12", "CX13", "CX14"):
        assert says(rule, "exit") == "close", rule
        assert says(rule, "release warning") == "stay", rule
    for rule in ("CX05", "CX06"):
        assert says(rule, "exit") == "no reading", "exit is their firing and their files state no close"


# ======================================================================================================================= B-b
def test_bb_a_managers_own_action_speaks_on_the_real_ticks_where_the_rules_say_table_has_it_firing(kept):
    import datetime as dt
    import pyarrow.parquet as pq
    from root import tape
    from tools.decider import closing_options as co, closing_pieces as cp, feed_rows as fr
    rules = cp.load_rules(base.PLATFORM)
    managers = dict(CX05=("exit", "close"), CX06=("exit", "close"), CX11=("hold", "stay"), CX12=("hold", "stay"))
    firing = {}                                          # position -> [(rule, side)]
    for f in sorted((DAY_FOLDER / "afterwards" / "rules-say").glob("calc-rules_say-20231002-part*.parquet")):
        for row in pq.read_table(f, columns=["position_on_tape"] + [f"{r}__fires" for r in managers]).to_pylist():
            for rule in managers:
                if row[f"{rule}__fires"] not in (None, "none"):
                    firing.setdefault(row["position_on_tape"], []).extend((rule, s) for s in row[f"{rule}__fires"].split("+"))
    counts = {r: sum(x == r for v in firing.values() for x, _ in v) for r in managers}
    assert counts == dict(CX05=21, CX06=21, CX11=247, CX12=245)
    base_row = next(r for r in kept if r["action"] == "open")
    seen = 0
    # NO WALK to the end of the trade day (it holds the whole stretch in memory): the stored rows through the rows gate, one at a time,
    # and a tick built from the row only where the table has a firing
    for position, (received,) in tape.rows_for_calculations(DAY_FOLDER, dt.date(2023, 10, 2), ["received_time_ns"]):
        if position not in firing:
            continue
        t = fr.Tick(position, received, None, True, {}, {}, [])
        for rule, side in firing[position]:
            action, want = managers[rule]
            seen += 1
            for act in (action, "open", "not scored", "release warning"):
                # change: `rule`, `action`, `side`, `received` and the trade id of a kept opening row, to the manager's row at this tick
                # as the engine journals it (no kept run holds a row of these four)
                r = dict(base_row, rule=rule, action=act, side=side, received=t.received_ns, trade_id=f"{base_row['trade_id']}/{rule}")
                st = co.AtTick(question=dict(rule=rule, trade_id=r["trade_id"], side={"buy": "long", "sell": "short"}[side]), tick=t,
                               before_tick=None, lines=None, rule_spec=None, stretch_end_ns=10 ** 30, signals_now=[r],
                               carried_at=dict(signals_now=(t.received_ns, t.position)))
                says = rules[f"rule_{rule}_opening"].says(st)[0]
                silent = "stay" if action == "exit" else "no reading"
                assert says == (want if act == action else silent), (rule, side, act, t.position, says)
    assert seen == sum(counts.values()), "every firing of the table is a tick of the stored rows"
