"""Job A of the wiring build plan (ticket 50; builder run 1015): what the decider is carried and handed at a start and during a hold.

No platform session is run here: the run program's own Driver is handed REAL stored ticks (and with them the real reads of the stored
20-second line, as the walk hands them) of the daily files of trade day 2023-10-02. Where a check needs a journal signal row, its rule and side
are the rules-say table's own words at that real tick (afterwards/rules-say), written in the journal's form: SEPARATED, a real record written
as the named thing, said at each place with `# change:`. Nothing is kept as a result and no order is made.
"""

import types

import pytest

from tests.agent_program import test_closing_options as base_co
from tests.agent_program import test_row_feed_run as base

DAY_FOLDER = base_co.DAY_FOLDER
FROM_NS = base.FROM_NS
# a real hump of the 20-second line that ends between two ticks and begins again on the same side (found by reading the stored reads):
# ticks 8037 and 8038 both hold the line below zero, and between them the stored line was read zero and then below zero again
HUMP_TICK, HUMP_TO_NS = 8037, 1696199562544434296 + 1


def _driver(to_ns):
    from tools.decider import row_deciders as rd
    d = rd.Driver(DAY_FOLDER, base.DAY, FROM_NS, to_ns, None, types.SimpleNamespace(pace=None))
    return d, list(d.walk)


@pytest.fixture(scope="module")
def real():
    """The ticks from the trade day's first row up to the hump's own window, and the Driver class's walk that gave them."""
    d, ticks = _driver(HUMP_TO_NS + 60_000_000_000)
    by_position = {t.position: i for i, t in enumerate(ticks)}
    yield d, ticks, by_position
    d.walk.close()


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


def _signal(tick, sequence, rule="CL11", side="buy", trade_id="t1", action="open", received=None):
    # change: the journal's signal row written here (rule, side, trade id, sequence); its received time is the real tick's own
    return dict(kind="signal", sequence=sequence, rule=rule, side=side, trade_id=trade_id, action=action,
                received=tick.received_ns if received is None else received, reason="check")


def _ask(rule="CL11", trade_id="t1", side="long"):
    return dict(rule=rule, trade_id=trade_id, side=side)


def _values(t):
    return (t.per_tick.get("calc-research_columns") or [{}])[0]


def _signs(ticks, a, b):
    return frozenset(1 if v > 0 else -1 for t in ticks[a:b + 1] for v in [_values(t).get("exhaustion_20s")] if v)


# ======================================================================================================================= A1
def test_a1_the_opening_tick_the_ticks_held_and_the_line_signs_are_carried_from_the_opening(real):
    d0, ticks, by = real
    k = by[HUMP_TICK] - 300
    d = _fresh(d0, ticks, k)
    d.on_event(_signal(ticks[k], 10))
    for n, j in enumerate(range(k + 1, k + 250), start=1):
        d.advance(ticks[j])
        st = d.hold_state(_ask())
        assert st.opened_tick is ticks[k] and st.opened_before_tick is ticks[k - 1] and st.ticks_held == n
        assert st.line_signs_since_opening == _signs(ticks, k, j)
    assert st.line_signs_since_opening == frozenset({1, -1}), "these real ticks hold both sides of the line"


def test_a1_a_signal_of_tick_k_is_read_by_the_hold_call_at_k_plus_1_and_only_there(real):
    d0, ticks, by = real
    k = by[HUMP_TICK] - 300
    d = _fresh(d0, ticks, k)
    d.on_event(_signal(ticks[k], 10))
    seen = []
    for j in (k + 1, k + 2, k + 3):
        d.advance(ticks[j])
        st = d.hold_state(_ask())              # the platform makes a tick's hold calls before the engine writes that tick's signals
        seen.append([r["sequence"] for r in st.signals_now])
        d.on_event(_signal(ticks[j], 100 + j - k, rule="CL07", side="sell", trade_id=f"o{j}"))
    assert seen == [[], [101], [102]]


def test_a1_a_timer_signals_carried_things_begin_at_the_row_before(real):
    d0, ticks, by = real
    k = by[HUMP_TICK] - 300
    d = _fresh(d0, ticks, k + 1)        # as the platform does it: the message of the next row is in hand before its due timers fire
    # change: the signal's received time is set between the two rows' own received times, as a timer's is
    d.on_event(_signal(ticks[k], 10, received=ticks[k + 1].received_ns - 1))
    st = d.hold_state(_ask())
    assert st.opened_tick is ticks[k] and st.opened_before_tick is ticks[k - 1] and st.ticks_held == 1
    assert st.line_signs_since_opening == _signs(ticks, k, k + 1)
    for name in ("opened_tick", "opened_before_tick"):
        assert getattr(st, name).position < ticks[k + 1].position


def test_a1_a_managers_trade_is_carried_its_parents_opening_and_none_where_the_parent_is_not_known(real):
    d0, ticks, by = real
    k = by[HUMP_TICK] - 300
    d = _fresh(d0, ticks, k)
    d.on_event(_signal(ticks[k], 10))
    d.advance(ticks[k + 5])
    st = d.hold_state(_ask(rule="CX05", trade_id="t1/CX05"))
    assert st.opened_tick is ticks[k] and st.opening_of_parent == "t1"
    from tools.decider import closing_pieces as cp
    e = next(x for x in cp.read_pieces(st) if x["name"] == "line_on_the_other_side_at_the_start")
    assert e["reading"]["opening_tick_is_the_parent_trades"] == "t1"
    lost = d.hold_state(_ask(rule="CX05", trade_id="nobody/CX05"))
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
