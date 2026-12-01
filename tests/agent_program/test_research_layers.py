"""Checks of tools/decider/research_layers.py (run 916, ticket 48, point L1) on the REAL stored files of the three research trade days. Light: every check reads
at most the first 50 historic trades of a trade day; no trade day is run whole. Second reads are plain (pandas / datetime), not the program's own functions."""
import collections
import datetime as dt
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from tools.decider import research_layers as rl

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
N = 50
pytestmark = pytest.mark.skipif(not all((ROWS / d / "crypto-ng-tick").exists() for d in DAYS), reason="the stored files of the three trade days are not on this machine")
NOT_PROVED = ("calendar_seconds_to_the_settlement_window_start", "calendar_seconds_since_the_settlement_window_end")


@pytest.fixture(scope="module", params=DAYS)
def built(request):
    day = request.param
    wide, book, mbo, aside, ctx, cols = rl.build(ROWS, day, N)
    return day, wide, book, mbo, aside, ctx, cols


def test_the_first_50_trades_each_have_a_line_and_none_is_set_aside(built):
    day, wide, book, mbo, aside, ctx, cols = built
    assert len(wide) == N and aside == []
    assert [w["trade"] for w in wide] == [t["trade"] for t in ctx.trades]
    assert all(w["tick_position_on_tape"] == w["onset_position_on_tape"] - 1 for w in wide)


def test_the_carried_book_equals_the_next_stored_picture_order_by_order(built):
    """From a stored picture carried through the rows to the next stored picture: every order, its side, price, size, four clocks, flags and place in its line."""
    day, wide, book, mbo, aside, ctx, cols = built
    folder = ROWS / day
    R = ctx.R
    pics = rl.Pictures(folder, day)
    first_pos = int(R["position_on_tape"][0])
    start = pics.last_at_or_before(int(R["position_on_tape"][3000]))
    assert start is not None
    checked = 0
    cur = start
    for _ in range(12):
        nxt = pics.last_at_or_before(cur + 1 if False else min(int(R["position_on_tape"][-1]), cur + 400))
        if nxt is None or nxt == cur:
            cur += 1
            continue
        b = rl.Book()
        b.seat(pics.picture(cur))
        i0 = int(np.searchsorted(R["position_on_tape"], cur, "right"))
        i1 = int(np.searchsorted(R["position_on_tape"], nxt, "right"))
        for i in range(i0, i1):
            b.row(R, i)
        want = pics.picture(nxt)
        got = {no: o for no, o in b.o.items()}
        assert set(got) == set(int(x) for x in want["order_number"]), (cur, nxt)
        line = collections.defaultdict(list)
        for i in range(len(want["order_number"])):
            no = int(want["order_number"][i])
            o = got[no]
            assert (o[0], o[1], o[2]) == (want["side"][i], int(want["price"][i]), int(want["size"][i])), (nxt, no)
            assert (o[3], o[4], o[5], o[6]) == tuple(int(want[c][i]) for c in ("first_entered_exchange_time_ns", "first_entered_received_time_ns",
                                                                                  "took_place_exchange_time_ns", "took_place_received_time_ns")), (nxt, no)
            assert (o[7], o[8]) == (bool(want["carried_over_weekend"][i]), bool(want["entered_before_written_record"][i]))
            line[(want["side"][i], int(want["price"][i]))].append((int(want["place_in_line"][i]), no))
        for key, members in line.items():
            order_in_book = [no for _, no in sorted(members)]
            assert [no for no, o in sorted(((no, got[no]) for no in order_in_book), key=lambda x: x[1][9])] == order_in_book, (nxt, key)
        assert b.unseen == 0
        checked += 1
        cur = nxt
    assert checked >= 8


def test_the_book_at_every_tick_matches_the_rows_own_totals_orders_and_levels(built):
    day, wide, book, mbo, aside, ctx, cols = built
    assert all(w["book_matches_the_row_totals"] for w in wide)
    assert sum(w["carry_unseen_orders"] for w in wide) == 0
    by = collections.defaultdict(list)
    for l in book:
        by[(l["trade"], l["side"])].append(l)
    for w in wide:
        for side, n in (("B", w["book_bid_levels"]), ("A", w["book_ask_levels"])):
            ls = sorted(by[(w["trade"], side)], key=lambda l: l["level"])
            assert [l["level"] for l in ls] == list(range(n)), "every level from the best, none cut off"
            assert ls[0]["price_from_best"] == 0 and all(a["price_from_best"] < b["price_from_best"] for a, b in zip(ls, ls[1:]))
            for l in ls:
                for c, _ in rl.CLOCKS:
                    if l[f"oldest_{c}_age_ns"] is not None:
                        assert l[f"oldest_{c}_age_ns"] >= l[f"newest_{c}_age_ns"]


def test_the_best_level_and_its_front_order_equal_the_rows_own_best_columns(built):
    day, wide, book, mbo, aside, ctx, cols = built
    t = pq.read_table(rl.part_files(ROWS / day, "rows", day)[0], columns=["position_on_tape", "best_bid", "best_ask", "best_bid_size", "best_bid_orders", "best_bid_front_size",
                                                                             "best_ask_size", "best_ask_orders", "best_ask_front_size"]).to_pandas().set_index("position_on_tape")
    best = {(l["trade"], l["side"]): l for l in book if l["level"] == 0}
    for w in wide:
        r = t.loc[w["tick_position_on_tape"]]
        b, a = best[(w["trade"], "B")], best[(w["trade"], "A")]
        assert (b["price"], b["size"], b["orders"], b["front_size"]) == (r.best_bid, r.best_bid_size, r.best_bid_orders, r.best_bid_front_size)
        assert (a["price"], a["size"], a["orders"], a["front_size"]) == (r.best_ask, r.best_ask_size, r.best_ask_orders, r.best_ask_front_size)


def test_every_reading_is_known_at_its_tick_the_same_readings_made_from_arrays_cut_at_the_tick_are_identical(built):
    day, wide, book, mbo, aside, ctx, cols = built
    pics = rl.Pictures(ROWS / day, day)
    ticks = rl.trade_ticks(ctx)
    for k in (0, 1, 2, 7, 19, 33, 49):
        tick, prev_end = ticks[k]
        cut = ctx.cut(tick + 1)
        assert len(cut.pos) == tick + 1
        b, p, carried = rl.book_at(cut.R, pics, tick)
        lines = rl.level_lines(b, int(cut.exch[tick]), int(cut.recv[tick]))
        full = [{kk: v for kk, v in l.items() if kk not in ("trade_day", "trade", "onset_position_on_tape", "trade_side", "tick_position_on_tape")}
                for l in book if l["trade"] == wide[k]["trade"]]
        assert lines == full
        summary = {c: wide[k][c] for c in wide[k] if c.startswith(("book_", "carry_"))}
        w2 = rl.wide_line(cut, k, tick, prev_end if prev_end is not None and prev_end <= tick else None, summary)
        w2["trade_day"] = day
        for c, v in w2.items():
            if c in NOT_PROVED:
                continue
            assert wide[k][c] == v or (v is None and wide[k][c] is None) or (isinstance(v, float) and np.isnan(v) and np.isnan(wide[k][c])), (k, c)
        m2 = [{kk: v for kk, v in m.items()} for m in rl.mbo_lines(cut, tick, rl.span_bounds(cut, tick, prev_end))]
        m1 = [{kk: v for kk, v in m.items() if kk not in ("trade_day", "trade", "onset_position_on_tape", "trade_side", "tick_position_on_tape")} for m in mbo if m["trade"] == wide[k]["trade"]]
        assert m1 == m2


def test_the_outside_columns_are_known_at_the_tick_and_the_stands_once_columns_are_one_value(built):
    day, wide, book, mbo, aside, ctx, cols = built
    for w in wide:
        for c, v in w.items():
            if c.startswith("outside inside | ") and c.endswith("_known_from_ns | at the tick") and v is not None:
                assert v <= w["tick_received_ns"], (w["trade"], c)
    for c in cols["once"]:
        assert len({w[f"outside once | {c}"] for w in wide}) == 1, c
    proof = rl.constant_proof(ROWS / day, day, ["x01_nymex_funds_net", "x11_storage_change_bcf", "x06_sessions_since_front_expiry", "x13_curve_settled_regime"])
    assert {v for c, v in proof.items() if not c.endswith("(every stored row)")} == {1}, proof


def test_the_spans_equal_a_plain_read_of_the_rows(built):
    day, wide, book, mbo, aside, ctx, cols = built
    t = pq.read_table(rl.part_files(ROWS / day, "rows", day)[0], columns=["position_on_tape", "received_time_ns", "action", "side", "what_happened", "levels_from_best", "row_label", "size"]).to_pandas()
    for k in (1, 5, 30, 49):
        w = wide[k]
        tick = int(np.nonzero(t.position_on_tape.values == w["tick_position_on_tape"])[0][0])
        for name, rows in (("last_50_ticks", t.iloc[max(tick - 49, 0):tick + 1]),
                           ("last_20s", t[(t.received_time_ns > w["tick_received_ns"] - 20 * 10 ** 9) & (t.index <= tick)])):
            rows = rows[rows.row_label == "trade day"]
            got = {(m["action"], m["side"], m["where"], m["what_happened"]): (m["messages"], m["size"]) for m in mbo if m["trade"] == w["trade"] and m["span"] == name}
            where = rows.levels_from_best.map(lambda x: "no level" if x != x else "at the best" if x == 0 else "away from the best")
            want = collections.Counter(zip(rows.action, rows.side, where, rows.what_happened))
            assert {key: v[0] for key, v in got.items()} == dict(want), (k, name)
            assert sum(v[1] for v in got.values()) == int(rows["size"].clip(lower=0).sum())
            assert w[f"span {name} | ticks"] == len(rows)


def test_a_span_is_cut_at_the_trade_days_first_row_and_says_so(built):
    day, wide, book, mbo, aside, ctx, cols = built
    first = ctx.first_eligible
    for w in wide:
        tick = int(np.searchsorted(ctx.pos, w["tick_position_on_tape"]))
        for n in (50, 100, 200, 400, 800):
            assert w[f"span last_{n}_ticks | cut_at_trade_day_start"] == (tick - n + 1 < first)
            assert w[f"span last_{n}_ticks | ticks"] == min(n, tick + 1 - first)
    assert any(w["span last_800_ticks | cut_at_trade_day_start"] for w in wide) or day != "20231002"


def test_the_clock_and_calendar_equal_a_plain_datetime_read(built):
    day, wide, book, mbo, aside, ctx, cols = built
    d = dt.date(int(day[:4]), int(day[4:6]), int(day[6:]))
    utc_start = dt.datetime.combine(d - dt.timedelta(days=1), dt.time(22, 0), tzinfo=dt.timezone.utc)     # 18:00 EDT on 2023-10-01, -02 and -16
    for w in wide:
        secs = (w["tick_received_ns"] / 1e9) - utc_start.timestamp()
        assert abs(w["clock_seconds_since_18_00_eastern_start_received"] - secs) < 1e-3
        at = dt.datetime.fromtimestamp(w["tick_received_ns"] / 1e9, dt.timezone.utc) - dt.timedelta(hours=4)
        assert w["clock_hour_eastern"] == at.hour and w["calendar_day_of_week_eastern_at_the_tick"] == at.strftime("%A")
        assert w["calendar_day_of_week_of_the_trade_day"] == d.strftime("%A")
        assert w["calendar_seconds_to_the_settlement_window_start"] > 0 and w["calendar_seconds_since_the_settlement_window_end"] is None
        assert w["calendar_in_settlement_window_at_the_tick"] is False
    assert wide[0]["calendar_day_of_week_of_the_trade_day"] == {"20231002": "Monday", "20231003": "Tuesday", "20231017": "Tuesday"}[day]


def test_the_calculations_state_equals_a_plain_read_of_their_stored_files(built):
    day, wide, book, mbo, aside, ctx, cols = built
    f = rl.part_files(ROWS / day, "calc-book_totals", day)[0]
    bt = pq.read_table(f, columns=["position_on_tape", "bid_added", "ask_filled"]).to_pandas().set_index("position_on_tape")
    qr = pq.read_table(rl.part_files(ROWS / day, "calc-quote_runs", day)[0], columns=["position_on_tape", "bid_run_moves"]).to_pandas().set_index("position_on_tape")
    for w in wide[:20]:
        p = w["tick_position_on_tape"]
        for name, col in (("bid_added", "bid_added"), ("ask_filled", "ask_filled")):
            v = bt.loc[p, col]
            assert w[f"calc-book_totals.{col} | at the tick"] == (None if v != v else v)
            lo = p - 49
            if lo - 1 >= ctx.pos[ctx.first_eligible]:
                assert w[f"calc-book_totals.{col} | change over last_50_ticks"] == bt.loc[p, col] - bt.loc[lo - 1, col]
        v = qr.loc[p, "bid_run_moves"]
        assert w["calc-quote_runs.bid_run_moves | at the tick"] == (None if v != v else v)


def test_the_facts_counts_equal_a_plain_read_of_the_facts_files(built):
    day, wide, book, mbo, aside, ctx, cols = built
    for kind in rl.FACT_FILES:
        t = pq.read_table(rl.part_files(ROWS / day, f"calc-{kind}-facts", day)[0], columns=["known_position", "fact"]).to_pandas()
        for w in wide[:20]:
            hi = w["tick_position_on_tape"]
            lo = hi - w["span last_100_ticks | ticks"] + 1
            sel = t[(t.known_position >= lo) & (t.known_position <= hi)]
            for v, n in sel.fact.value_counts().items():
                assert w[f"calc-{kind}-facts | {v} | lines in last_100_ticks"] == n


def test_the_resting_facts_line_is_the_last_one_known_at_or_before_the_tick(built):
    day, wide, book, mbo, aside, ctx, cols = built
    t = pq.read_table(rl.part_files(ROWS / day, "calc-resting-facts", day)[0]).to_pandas()
    for w in wide:
        sel = t[t.known_position <= w["tick_position_on_tape"]]
        key = "calc-resting-facts | last line before the tick: any | known_position"
        if len(sel):
            assert w[key] == sel.known_position.iloc[-1]
        else:
            assert w[key] is None


def test_the_columns_dictionary_names_every_column_and_the_refusal_to_write_into_the_rows(built, tmp_path):
    day, wide, book, mbo, aside, ctx, cols = built
    d = rl.column_dictionary(list(wide[0]), cols["once"], cols["inside"])
    assert len(d) == len(wide[0]) and all(len(x) == 5 and all(x) for x in d)
    kinds = {x[3] for x in d if x[0].startswith("outside")}
    assert kinds == {"stands once for the trade day", "changes inside the trade day"}
    with pytest.raises(ValueError):
        rl.run(ROWS, ROWS / day / "afterwards", (day,), 1)


def test_run_writes_the_files_named_with_their_lines_for_the_first_three_trades(tmp_path):
    made = rl.run(ROWS, tmp_path / "o", ("20231002",), 3)
    assert made["research-layers-20231002.parquet"] == 3
    assert made["research-layers-20231002-book.parquet"] > 300 and made["research-layers-20231002-mbo.parquet"] > 10
    assert pq.read_table(tmp_path / "o" / "research-layers-20231002.parquet").num_rows == 3
    assert (tmp_path / "o" / "research-layers-columns.csv").exists() and (tmp_path / "o" / "research-layers-20231002-receipt.json").exists()


# ---------------------------------------------------------------------------------------------------------------- reviewer 912's points Q1 to Q5 (run 916)
def test_Q1_a_line_is_a_line_at_the_trades_start_tick_and_says_so_in_its_docs_and_dictionary(built):
    day, wide, book, mbo, aside, ctx, cols = built
    assert "A LINE AT THE TRADE'S START TICK" in rl.__doc__
    d = {c: (g, w, k, kn) for c, g, w, k, kn in rl.column_dictionary(list(wide[0]), cols["once"], cols["inside"])}
    assert "start tick" in d["onset_position_on_tape"][3] and "start tick" in d["trade_side"][3] and "start tick" in d["calc-quote_runs.bid_run_direction | at the tick, own or other"][3]
    assert "start tick" in d["trade"][3]
    for c, (g, w, k, kn) in d.items():
        if c not in ("trade", "onset_position_on_tape", "trade_side", "trade_day", "calc-quote_runs.bid_run_direction | at the tick, own or other", "calc-quote_runs.ask_run_direction | at the tick, own or other",
                     "calc-turn_peaks.run_side | at the tick, own or other"):
            assert "tick before the start" in kn or "trade day" in kn or "start tick" in kn, c


def test_Q2_the_settlement_window_is_the_schedules_own_times_of_root_calendar_not_a_later_rows_received_time(built):
    from root import calendar as cal
    day, wide, book, mbo, aside, ctx, cols = built
    d = rl.day_of(day)
    start, end = cal.to_ns(cal.eastern(d, cal.SETTLE_FROM_EASTERN)), cal.to_ns(cal.eastern(d, cal.SETTLE_TO_EASTERN))
    assert (rl.settlement_window_ns(d)) == (start, end)
    for w in wide:
        assert abs(w["calendar_seconds_to_the_settlement_window_start"] - (start - w["tick_exchange_ns"]) / 1e9) < 1e-6
        assert w["calendar_seconds_since_the_settlement_window_end"] is None
    # rows flagged in the window are exactly the rows whose exchange time lies inside the schedule's window
    t = pq.read_table(rl.part_files(ROWS / day, "rows", day)[0], columns=["exchange_time_ns", "in_settlement_window"]).to_pandas()
    assert (t.in_settlement_window == ((t.exchange_time_ns >= start) & (t.exchange_time_ns < end))).all()
    assert "root/calendar.py" in rl.__doc__


def test_Q3_a_message_with_no_size_keeps_no_size_with_its_own_count(built):
    day, wide, book, mbo, aside, ctx, cols = built
    assert all("messages_with_no_size" in m for m in mbo)
    t = pq.read_table(rl.part_files(ROWS / day, "rows", day)[0], columns=["position_on_tape", "size", "row_label"]).to_pandas()
    for w in wide[:10]:
        lo = w["tick_position_on_tape"] - 49
        win = t[(t.position_on_tape >= lo) & (t.position_on_tape <= w["tick_position_on_tape"]) & (t.row_label == "trade day")]
        got = sum(m["messages_with_no_size"] for m in mbo if m["trade"] == w["trade"] and m["span"] == "last_50_ticks")
        assert got == int(win["size"].isna().sum())


def test_Q4_a_negative_gap_is_written_as_it_is_with_a_word(built):
    day, wide, book, mbo, aside, ctx, cols = built
    for k, w in enumerate(wide):
        assert "gap_is_negative" in w
        if w["gap_seconds_since_trade_before_ended"] is not None:
            t = ctx.trades[k]
            assert w["gap_seconds_since_trade_before_ended"] == (w["tick_received_ns"] - ctx.trades[k - 1]["end_received_ns"]) / 1e9
            assert w["gap_is_negative"] == ("negative: the trade before's stored end moment is after the tick's received time" if w["gap_seconds_since_trade_before_ended"] < 0 else "not negative")


def test_Q5_the_column_dictionary_is_the_union_of_every_lines_keys(built):
    day, wide, book, mbo, aside, ctx, cols = built
    extra = dict(wide[1], a_key_only_the_second_line_holds=1)     # change: the second real line gets one more key, named
    assert rl.union_keys([wide[0], extra]) == list(wide[0]) + ["a_key_only_the_second_line_holds"]
