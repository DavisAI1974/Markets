"""Tickets 40, 41, 05, the next build point: the ROW FEED, the run program and the deciders at the tick.

Real records only: the stored rows and column files of trade day 2023-10-02 are read from the record git dir
(MARKETS_PLANES_GIT, branch root-rows-20231002) at commit 360fdaa2ba69 into this check's own scratch folder, outside git
(part 000 of each layer: the half hour 18:30 to 19:00 Eastern and everything before it lies in part 000). The platform is
the working copy given by PLATFORM_DIR (default /home/user/wt/b423-platform). Nothing is run on the whole stretch, no tape
file is opened, no order, fill or trade is kept as a result, and the whole chain runs on at most the first 50 rows of the stretch.
"""

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

DAY = dt.date(2023, 10, 2)
BRANCH, COMMIT = "root-rows-20231002", "360fdaa2ba692e22d4c68c5a583ca89496533289"
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000     # 18:30 up to but not including 19:00 Eastern
FIRST = 50
PLATFORM = Path(os.environ.get("PLATFORM_DIR", "/home/user/wt/b423-platform"))
PLAN = "ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json"
KEPT = Path("/home/user/out/paper-run-ea4c1d2e")


def _git(*args, binary=False):
    git_dir = os.environ.get("MARKETS_PLANES_GIT")
    if not git_dir or not Path(git_dir).exists():
        pytest.skip("MARKETS_PLANES_GIT is not set to a git dir that holds the record branch root-rows-20231002")
    r = subprocess.run(["git", "--git-dir", git_dir, *args], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT[:8]} of {BRANCH} is not in {git_dir}: {r.stderr.decode()[:200]}")
    return r.stdout if binary else r.stdout.decode()


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    names = _git("ls-tree", "-r", "--name-only", COMMIT).splitlines()
    dest = tmp_path_factory.mktemp("rows")
    for name in names:
        if any(f"-part{n:03d}" in name for n in range(1, 40)):
            continue
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
    return dest


@pytest.fixture(scope="module")
def platform():
    if not (PLATFORM / "paper_platform" / "session.py").exists():
        pytest.skip(f"no platform working copy at {PLATFORM}")
    return PLATFORM


@pytest.fixture(scope="module")
def instrument_id(platform):
    from tools.decider import row_feed as rf
    return rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN)


# ===================================================================================================== P2: the row feed
def test_the_instrument_id_is_the_execution_plans_and_the_plan_is_the_one_last_time_ran_on(platform, instrument_id):
    assert instrument_id == 150611
    if not KEPT.exists():
        pytest.skip(f"last time's kept record {KEPT} is not on this machine")
    start = json.loads((KEPT / "start.json").read_text())
    assert json.loads((platform / "paper_platform" / "execution_plans" / PLAN).read_text()) == start["execution_plan"]
    assert start["execution_plan"]["databento_instrument_id"] == instrument_id


def test_the_places_run_without_a_gap_from_place_0_or_the_feed_refuses(folder):
    from tools.decider import row_feed as rf
    rows = list(rf.stored_rows(folder, DAY, FROM_NS))
    assert rows[0]["position_on_tape"] == 0
    assert [r["position_on_tape"] for r in rows] == list(range(len(rows)))
    assert all(r["received_time_ns"] < FROM_NS for r in rows)
    with pytest.raises(rf.PlaceGap):
        list(rf.proved_without_gap(r for i, r in enumerate(rows[:10]) if i != 5))


def test_the_book_seated_from_the_rows_is_laid_against_every_rows_best_bid_and_offer(folder, platform, instrument_id):
    """BOOK ONLY: no rule, no order, no decider. Every difference is kept with its place; none is adjusted."""
    from tools.decider import row_feed as rf
    feed = rf.RowFeed(folder, DAY, platform, instrument_id, to_ns=FROM_NS)
    result = rf.book_check(feed)
    assert result["rows"] == len(list(rf.stored_rows(folder, DAY, FROM_NS))) and result["rows"] > 1000
    assert result["last_place"] == result["rows"] - 1
    assert set(result) >= {"rows", "last_place", "differences", "differences_count", "first_ten_places"}
    assert result["differences_count"] == len(result["differences"])
    assert result["first_ten_places"] == [d["position"] for d in result["differences"]][:10]
    assert all(set(d) == {"position", "column", "stored", "platform"} for d in result["differences"])
    Path(os.environ.get("ROW_FEED_BOOK_CHECK_OUT", os.devnull)).write_text(json.dumps(result, indent=1))
    print("BOOK ONLY:", {k: result[k] for k in ("rows", "differences_count", "first_ten_places")})


def test_the_places_the_platform_marks_in_session_are_the_places_the_rows_gate_passes(folder, platform, instrument_id):
    from tools.decider import row_feed as rf
    feed = rf.RowFeed(folder, DAY, platform, instrument_id, to_ns=FROM_NS)
    for _ in feed.pairs():
        pass
    gate = rf.gate_places(folder, DAY, FROM_NS)
    assert gate and feed.rules_saw_gate_places == gate
    assert feed.rows_fed > len(gate)       # the start-up rows and the 5 pm to 6 pm rows seat the book and are not the gate's


# ------------------------------------------------------------------------------------------ SEPARATED: a real row changed
def test_a_difference_is_kept_with_its_place_when_a_stored_best_bid_differs(folder, platform, instrument_id, monkeypatch):
    # change: the stored best_bid of place 5000 is made one price step (1,000,000 units) larger than the row holds; every other
    # field of every row is the stored one. The check must keep exactly that difference, with its place.
    from tools.decider import row_feed as rf
    real = rf.stored_rows

    def changed(*a, **k):
        for row in real(*a, **k):
            if row["position_on_tape"] == 5000:
                row = dict(row, best_bid=row["best_bid"] + 1_000_000)
            yield row

    monkeypatch.setattr(rf, "stored_rows", changed)
    result = rf.book_check(rf.RowFeed(folder, DAY, platform, instrument_id, to_ns=FROM_NS))
    assert [(d["position"], d["column"]) for d in result["differences"]] == [(5000, "best_bid")]
    assert result["first_ten_places"] == [5000]


# ================================================================================================ P3: the run program
RUN_PROGRAM = "tools.decider.paper_from_rows"


def _scratch_data(root: Path) -> Path:
    """A scratch markets-data stand-in OUTSIDE the work trees: the session writes its journal under it and checks only that
    the origin is the markets-data repository (the address is a name here: nothing is pushed, no network is used)."""
    root.mkdir(parents=True)
    for args in (("init", "-q"), ("remote", "add", "origin", "https://github.com/DavisAI1974/markets-data"),
                 ("-c", "user.name=check", "-c", "user.email=check@example.invalid", "commit", "-q", "--allow-empty", "-m", "scratch")):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root


def _command(folder, data, platform, *more, expect=2271):
    return [sys.executable, "-m", RUN_PROGRAM, "--rows", str(folder), "--platform", str(platform), "--data", str(data),
            "--trade-day", DAY.isoformat(), "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--expect-rows", str(expect), *more]


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=Path(__file__).resolve().parents[2])


def _check_go(where, rows_at_most=FIRST, given_by="a check of test_row_feed_run.py", trade_day=DAY.isoformat()):
    """A check's own go file, in the form the platform's read_go takes; it holds no word of Greg's (WIRING_BUILD_PLAN C1).
    rows_at_most=None leaves the key out."""
    go = dict(go_id="go-check-rows", given_by=given_by, his_words="this is a check's go file; it holds no word of his",
              given_at="2026-12-25T00:00:00Z",
              allows=dict(program=RUN_PROGRAM, trade_day=trade_day, stretch=dict(from_ns=FROM_NS, to_ns=TO_NS), answers=True))
    if rows_at_most is not None:
        go["rows_at_most"] = rows_at_most
    where = Path(where)
    path = where / f"go-{len(list(where.glob('go-*')))}.json"
    path.write_text(json.dumps(go))
    return path


def test_the_stretch_holds_the_rows_it_is_told_to_hold(folder):
    from tools.decider import feed_rows as fr
    assert fr.count_rows(folder, DAY, FROM_NS, TO_NS) == 2271


def test_without_a_go_file_it_refuses_every_row_and_starts_nothing(folder, platform, tmp_path):
    data = _scratch_data(tmp_path / "data")
    for more in ((), ("--first", "1"), ("--first", "5"), ("--first", "50"), ("--first", "51"), ("--first", "0")):
        r = _run(_command(folder, data, platform, *more))
        assert r.returncode != 0 and "go file" in r.stderr, (more, r.stderr[-400:])
        assert "of the main session" in r.stderr and "Greg's word" in r.stderr, (more, r.stderr[-400:])
    assert not (data / "paper-trading").exists()


def test_a_checks_go_is_refused_without_rows_at_most_or_with_more_than_50(folder, platform, tmp_path):
    data = _scratch_data(tmp_path / "data")
    for bad in (None, 51, 2271, 0, -5, "50", True, 5.0):
        r = _run(_command(folder, data, platform, "--go", str(_check_go(tmp_path, rows_at_most=bad))))
        assert r.returncode != 0 and "rows_at_most" in r.stderr, (bad, r.stderr[-400:])
    for first in ("0", "-5"):               # a --first below 1 never widens a go's rows
        r = _run(_command(folder, data, platform, "--first", first, "--go", str(_check_go(tmp_path))))
        assert r.returncode != 0 and "--first" in r.stderr, (first, r.stderr[-400:])
    assert not (data / "paper-trading").exists()


def test_a_checks_go_stops_the_run_at_its_rows(folder, platform, tmp_path):
    from tools.decider import feed_rows as fr
    for more in ((), ("--first", "50")):    # --first above the go's rows does not pass them
        data = _scratch_data(tmp_path / f"data{len(more)}")
        r = _run(_command(folder, data, platform, "--go", str(_check_go(tmp_path, rows_at_most=5)), *more))
        assert r.returncode == 0, r.stderr[-1500:]
        header = json.loads(next(l for l in r.stdout.splitlines() if l.startswith("{")))
        assert header["run_to_ns"] == fr.end_of_first(folder, DAY, FROM_NS, TO_NS, 5)
        assert 0 < header["rows_in_stretch_run"] <= 5 and header["go"]["rows_at_most"] == 5


def test_a_count_that_is_not_the_one_told_refuses_before_the_first_tick(folder, platform, tmp_path):
    data = _scratch_data(tmp_path / "data")
    r = _run(_command(folder, data, platform, "--first", "5", "--go", str(_check_go(tmp_path)), expect=2270))
    assert r.returncode != 0 and "2271" in r.stderr and "2270" in r.stderr
    assert not (data / "paper-trading").exists()


def test_the_give_back_plan_the_program_runs_on_is_the_one_last_time_ran_on(platform):
    from tools.decider import paper_from_rows as pr
    plan, source, digest = pr.read_plan(platform, pr.PLAN)
    assert plan["exit"] == {"give_back_fraction": "0.2"} and plan["databento_instrument_id"] == 150611
    if KEPT.exists():
        assert plan == json.loads((KEPT / "start.json").read_text())["execution_plan"]
        assert digest == json.loads((KEPT / "start.json").read_text())["execution_plan_sha256"]


@pytest.fixture(scope="module")
def first_50(folder, platform, tmp_path_factory):
    data = _scratch_data(tmp_path_factory.mktemp("d") / "data")
    r = _run(_command(folder, data, platform, "--first", str(FIRST), "--go", str(_check_go(data.parent))))
    assert r.returncode == 0, r.stderr[-1500:]
    runs = list((data / "paper-trading").iterdir())
    assert len(runs) == 1
    rows = [json.loads(l) for l in (runs[0] / "events.jsonl").read_text().splitlines()]
    return runs[0], rows, r.stdout


def test_before_18_30_the_rows_seat_the_book_and_warm_the_rules_and_nothing_is_journaled_as_a_trade(first_50):
    run, rows, _ = first_50
    start = json.loads((run / "start.json").read_text())
    assert start["constants"]["paced_from_tape_ns"] == FROM_NS and start["constants"]["clock_stop_lifted"] is True
    assert start["execution_plan"]["exit"] == {"give_back_fraction": "0.2"}
    for row in rows:
        if row["kind"] != "status":
            assert (row.get("received") or row.get("tape_received_ns") or row.get("fill_received_ns") or FROM_NS) >= FROM_NS, row
    assert not [r for r in rows if r["kind"] in ("paper order", "fill", "question", "answer") and
                (r.get("received") or FROM_NS) < FROM_NS]


def test_the_rules_saw_only_the_places_the_rows_gate_passes_and_the_stretch_stops_at_50_rows(first_50):
    run, _, out = first_50
    header = json.loads(next(l for l in out.splitlines() if l.startswith("{")))
    assert header == json.loads((run / "program-header.json").read_text())
    assert header["rules_saw_only_gate_places"] is True
    assert header["rows_in_stretch_run"] <= FIRST and header["count_proved_before_the_first_tick"] == 2271
    assert header["rows_fed_from_place_0"] > 7000
    go_file = run.parents[2] / "go-0.json"
    assert header["go"] == dict(go_id="go-check-rows", sha256=hashlib.sha256(go_file.read_bytes()).hexdigest(), rows_at_most=FIRST)


# ================================================================================================= P4: the deciders
@pytest.fixture(scope="module")
def decided(first_50):
    run, rows, out = first_50
    ticks = [json.loads(l) for l in (run / "ticks.jsonl").read_text().splitlines()]
    signals = [json.loads(l) for l in (run / "signals.jsonl").read_text().splitlines()]
    return run, rows, ticks, signals, json.loads(next(l for l in out.splitlines() if l.startswith("{")))


def test_one_record_line_for_every_tick_the_rows_gate_passes_with_the_whole_tick_timed(decided, folder):
    from tools.decider import row_feed as rf
    run, rows, ticks, signals, header = decided
    gate = rf.gate_places(folder, DAY, header["run_to_ns"])
    assert [t["position"] for t in ticks] == gate and header["deciders"]["ticks"] == len(gate)
    assert sum(t["in_stretch"] for t in ticks) == header["rows_in_stretch_run"] == 50
    for t in ticks:
        assert set(t) >= {"n", "position", "received", "exchange", "in_stretch", "warm_up", "handed", "said", "answer", "journal_rows",
                          "position_now", "best_bid", "best_ask", "book_ns", "rows_ns", "venue_ns", "rules_ns", "decider_ns",
                          "wall_ns", "gap_ns", "kept_up"}
        assert t["wall_ns"] >= t["book_ns"] + t["venue_ns"] + t["rules_ns"] + t["decider_ns"] - 1_000
        assert t["handed"]["question_bytes"] > 0 and t["handed"]["row_columns"] == 408
    assert ticks[-1]["kept_up"] == "no next tick" and all(t["kept_up"] in ("yes", "no") for t in ticks[:-1])


def test_the_answer_of_a_tick_is_read_from_the_journal_rows_written_since_the_tick_before(decided):
    run, rows, ticks, signals, header = decided
    by_seq = {r["sequence"]: r for r in rows}
    seen = []
    rows = [r for r in rows if r["kind"] not in ("flow line", "open trade")]       # the page's own rows (P6) are not a tick's answer
    for t in ticks:
        seen += [j["sequence"] for j in t["journal_rows"]]
        assert t["said"] == ("+".join(dict.fromkeys(a["kind"] for a in t["answer"])) or "nothing")
        if t["answer"] and t["answer"][0]["kind"] == "open":
            assert by_seq[t["answer"][0]["sequence"]]["action"] == "open" and t["answer"][0]["rule"]
    after = header["deciders"]["journal_rows_written_at_the_stop_after_the_last_tick"]
    expected = [r["sequence"] for r in rows if r["sequence"] > 0 and r["kind"] not in ("flow line", "open trade")]   # every row after the start row ...
    assert seen == expected[:len(expected) - after] and after > 0         # ... but the stop's own rows (flattening), after the last tick
    assert {r["kind"] for r in rows[len(rows) - after:]} <= {"status", "signal", "paper order", "order status", "fill"}
    assert any(t["said"] != "nothing" for t in ticks)
    assert not [t for t in ticks if t["warm_up"] and t["journal_rows"]]       # nothing journaled while warming


def test_the_second_decider_answers_every_opening_signal_it_is_asked_and_a_skip_places_no_order(decided):
    run, rows, ticks, signals, header = decided
    questions = [r for r in rows if r["kind"] == "question"]
    answers = {r["asked_at_sequence"]: r for r in rows if r["kind"] == "answer"}
    assert len(questions) == len(signals) == len(answers) and signals
    assert header["deciders"]["questions"] == len(signals) and header["deciders"]["timer_signals"] == 0
    for s in signals:
        a = answers[s["sequence"]]
        assert a["action"] == s["answer"] == "take" or s["answer"] in ("skip", "none")
        assert s["guard_problems"] == [] and s["answer"] in ("take", "skip")
        base = s["trade_id"]
        orders = [r for r in rows if r["kind"] == "paper order" and str(r.get("trade_id", "")).split("/")[0] == base]
        assert bool(orders) == (s["answer"] == "take"), (s["rule"], s["answer"], len(orders))


def test_the_three_counts_stand_beside_every_signals_answer(decided):
    run, rows, ticks, signals, header = decided
    for s in signals:
        c = s["counts"]
        assert set(c) == {"earlier_read", "book_fallback", "width_as_text"}
        assert c["earlier_read"]["time_is_its_own"] is False and c["earlier_read"]["time_a_whole_number"] is True
        assert c["book_fallback"]["bid"]["fell_back"] is False and c["book_fallback"]["ask"]["fell_back"] is False
        assert c["width_as_text"] == dict(widths_handed_as_line_text=2, widths_handed_as_anything_else=0)
        assert s["question_bytes"] > 0


def test_nothing_known_afterwards_reaches_a_question_and_the_guard_names_the_stored_row(decided, folder):
    """Each line's known time is not after the signal's moment; each `state:` line carries the stored row's own received
    nanosecond; each column used is one the known-at table hands; the fingerprint is the stored row's, read again here."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    from tools.decider import row_feed as rf, row_deciders as rd
    from tools.kgraph import known_at as ka
    run, rows, ticks, signals, header = decided
    table = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=list(rf.BOOK_COLUMNS))
    by_seq = {r["sequence"]: r for r in rows}
    for s in signals:
        moment = by_seq[s["sequence"]]["received"]
        stored = table.filter(pc.equal(table.column("position_on_tape"), s["row_named"])).to_pylist()[0]
        assert rd.fingerprint(stored) == s["row_fingerprint"] and stored["received_time_ns"] == moment
        for l in s["lines"]:
            assert l["known_at_ns"] <= moment
            if l["row_kind"] == "state":
                assert l["known_at_ns"] == stored["received_time_ns"]
    for layer, cols in (("rows", rd.ROWS_USED), (rd.RESEARCH, ("exhaustion_20s", "dipole_60s"))):
        assert all(k in ka.IN_PACKET for k in rd.columns_in_packet_kind(layer, cols).values())
    with pytest.raises(rd.AlignmentError):         # a column the table keeps afterwards is refused, never handed
        rd.columns_in_packet_kind(rd.RESEARCH, ("leg__exhaustion_20s_at_end",))


def test_the_header_names_the_run_and_the_row_for_row_differences(decided):
    run, rows, ticks, signals, header = decided
    d = header["deciders"]
    assert d["row_for_row_differences"] == 0 and d["lines_compared"] > 0 and "tick_timing_ns" in d and d["largest_question_bytes"] > 0
    assert header["max_rss_kb"] > 0 and header["wall_s"] > 0 and header["rules_saw_only_gate_places"] is True


# ------------------------------------------------------------------------------------------ SEPARATED: a real row changed
def test_a_timer_signal_is_handed_the_last_row_before_it_marked_and_the_program_cannot_read_it(decided, folder):
    # change: the real signal of the first question is asked as if a timer had fired it: its state lines are those of the row
    # BEFORE its tick (the last row before a timer, with a received nanosecond of its own, earlier than the tick's), marked; nothing else of the packet is changed. The signal's own moment
    # (the tick's) is then later than the state's time, which decider_v2 as it stands answers as "cannot read".
    from tools.decider import row_deciders as rd, feed_rows as fr
    run, rows, ticks, signals, header = decided
    sig = next(r for r in rows if r["kind"] == "signal" and r["sequence"] == signals[0]["sequence"])
    w = fr.walk(folder, DAY, FROM_NS, sig["received"] + 1, warm_ns=None)
    try:
        seen = list(w)
    finally:
        w.close()
    tick = seen[-1]
    assert tick.received_ns == sig["received"]
    i = max(k for k, t in enumerate(seen[:-1]) if t.received_ns < tick.received_ns)   # the last row with an earlier received time
    prev, before_prev = seen[i], seen[i - 1]
    packet = rd.build_packet(sig, [r for r in rows if r["sequence"] < sig["sequence"]], sig["run"], prev, before_prev,
                             marked="timer signal: the last row before it")
    assert all(l.get("marked") for l in packet["lines"] if l.get("row_kind") == "state") and packet["marked"]
    from tools.decider.programs import decider_v2
    answer = decider_v2.decide(packet)
    assert answer["action"] == "skip" and "is not the signal's tick" in answer["why"]
    assert rd.check_packet(packet, sig, prev.received_ns, True) == []      # nothing known afterwards: only earlier


# ============================================================================================ P5: after the stretch
def test_afterwards_lays_every_take_and_skip_against_what_came_after_and_names_steps_left_empty(decided, folder):
    import pyarrow.parquet as pq
    run, rows, ticks, signals, header = decided
    lines = [json.loads(l) for l in (run / "afterwards.jsonl").read_text().splitlines()]
    head, lines = lines[0], lines[1:]
    assert head["known_only_afterwards"] is True and head["opening_signals"] == len(lines) == sum(
        1 for r in rows if r["kind"] == "signal" and r.get("action") == "open")
    asked = {s["sequence"]: s for s in signals}
    table = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=["received_time_ns", "best_bid", "best_ask"]).to_pylist()
    for l in lines:
        assert l["known_only_afterwards"] is True and "steps_left" in l and l["steps_left"] is None
        if l["sequence"] in asked:
            w = l["with_or_against"]
            assert l["answer_was"] in ("take", "skip") and w["reading"] in ("WITH", "AGAINST", "no change in the series", "no quote on this side at the signal")
            if w["reading"] in ("WITH", "AGAINST"):          # read again from the stored rows, one side by itself
                key = w["price_read"]
                later = [r[f"best_{key}"] for r in table if r["received_time_ns"] >= l["tape_received_ns"] and r[f"best_{key}"] is not None
                         and r[f"best_{key}"] != w["signal_quote"]]
                assert later and later[0] == w["first_changed_to"]
                assert (w["first_changed_to"] > w["signal_quote"]) == ((w["reading"] == "WITH") == (l["side"] == "buy"))
        else:
            assert l["with_or_against"]["reading"] == "not asked or not answered take or skip"
    src = Path(__file__).resolve().parents[2] / "tools" / "decider"
    import re
    for name in ("row_deciders.py", "row_feed.py", "paper_from_rows.py"):          # only the after-the-stretch module imports afterwards
        imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)(?:\s+import\s+([\w, ]+))?", (src / name).read_text(), re.M)
        names = [a + "." + b for a, b in imports]
        assert not [n for n in names if "afterwards" in n and "after_stretch" not in n], (name, names)


def test_the_run_header_names_what_it_took_the_differences_the_timer_signals_and_the_three_counts(decided):
    run, rows, ticks, signals, header = decided
    h = json.loads((run / "header.json").read_text())
    assert set(h) == {"took", "row_for_row", "timer_signals", "the_three_counts"}
    assert h["took"]["memory_high_water_kb"] > 0 and h["took"]["time_in_all_s"] > 0
    assert [q["sequence"] for q in h["took"]["question_bytes_for_each_in_signals_jsonl"]] == [s["sequence"] for s in signals]
    assert h["the_three_counts"]["of_signals"] == len(signals) and h["timer_signals"] == 0
    assert h["row_for_row"]["differences"] == 0


# ================================================================================ P6: the two lines written for the page
def test_the_run_writes_one_flow_line_row_for_every_tick_of_the_stretch_with_the_stored_values(decided, folder):
    run, rows, ticks, signals, header = decided
    flow = [r for r in rows if r["kind"] == "flow line"]
    stretch = [t for t in ticks if t["in_stretch"]]
    assert len(flow) == len(stretch) == 50
    assert [r["position"] for r in flow] == [t["position"] for t in stretch]
    assert [r["received"] for r in flow] == [t["received"] for t in stretch]
    for r in flow:
        assert set(r) >= {"received", "position", "dipole", "exhaustion", "dipole_width_s", "exhaustion_width_s"}
        assert r["dipole_width_s"] == 60 and r["exhaustion_width_s"] == 20
    import pyarrow.parquet as pq
    table = pq.read_table(folder / f"calc-research_columns-{DAY:%Y%m%d}-part000.parquet",
                          columns=["position_on_tape", "exhaustion_20s", "dipole_60s"]).to_pylist()
    stored = {r["position_on_tape"]: r for r in table}
    for r in flow:
        assert r["dipole"] == stored[r["position"]]["dipole_60s"] and r["exhaustion"] == stored[r["position"]]["exhaustion_20s"]


# ========================================================================= P7: what the page reads of the second decider
def test_a_companion_row_between_the_question_and_the_answer_holds_the_lines_the_answer_rested_on(decided):
    run, rows, ticks, signals, header = decided
    readings = [r for r in rows if r["kind"] == "decider reading"]
    assert [r["signal_sequence"] for r in readings] == [s["sequence"] for s in signals] and readings
    by_seq = {s["sequence"]: s for s in signals}
    position = {r["sequence"]: i for i, r in enumerate(rows)}
    for r in readings:
        s = by_seq[r["signal_sequence"]]
        assert r["rests_on"] == s["rests_on"] and r["timer_signal"] is False and r["answer"] == s["answer"]
        q = next(x for x in rows if x["kind"] == "question" and x["signal_sequence"] == r["signal_sequence"])
        a = next(x for x in rows if x["kind"] == "answer" and x["asked_at_sequence"] == r["signal_sequence"])
        assert position[q["sequence"]] < position[r["sequence"]] < position[a["sequence"]]


# ============================================================================== P8: the price line (the page's traded prices)
class _StandIn:
    """An in-process stand-in of the page: the platform's own relay app through its test client. Not a network."""

    def __init__(self, platform, tmp, monkeypatch):
        import secrets
        sys.path.insert(0, str(platform))
        self.view, self.ingest = secrets.token_urlsafe(), secrets.token_urlsafe()
        monkeypatch.setenv("PAPER_VIEW_PASSWORD", self.view)
        monkeypatch.setenv("PAPER_RELAY_TOKEN", self.ingest)
        monkeypatch.setenv("PAPER_RELAY_DB", str(tmp / "relay.sqlite"))
        from fastapi.testclient import TestClient
        from paper_platform import relay
        self.client, self.calls = TestClient(relay.relay()), []

    def post(self, url, json=None, timeout=None, allow_redirects=None):
        path = url.removeprefix("http://stand-in")
        self.calls.append(path)
        return self.client.post(path, json=json, headers={"Authorization": "Bearer " + self.ingest})


def _main_with(page, folder, platform, data, *more):
    from tools.decider import paper_from_rows as pr
    return pr.main(["--rows", str(folder), "--platform", str(platform), "--data", str(data), "--trade-day", DAY.isoformat(),
                    "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--expect-rows", "2271", "--first", str(FIRST),
                    "--go", str(_check_go(Path(data).parent)), *more],
                   _page=page)


def test_with_a_publish_url_the_traded_prices_and_the_journal_reach_the_page_in_last_times_form(folder, platform, tmp_path, monkeypatch):
    from tools.decider import row_feed as rf
    stand = _StandIn(platform, tmp_path, monkeypatch)
    data = _scratch_data(tmp_path / "data")
    assert _main_with(dict(http=stand, url="http://stand-in", git=False), folder, platform, data,
                      "--publish-url", "git@github.com:DavisAI1974/markets-data") == 0
    run = next((data / "paper-trading").iterdir())
    rows = [json.loads(l) for l in (run / "events.jsonl").read_text().splitlines()]
    assert set(stand.calls) <= {"/ingest", "/ingest/batch", "/prints"} and "/prints" in stand.calls
    auth = ("greg", stand.view)
    chart = stand.client.get("/api/chart", params=dict(run=rows[0]["run"]), auth=auth).json()
    # every trade of the tape inside the trade day, at its own price and its own receive time: from the stored rows, read again
    import pyarrow.parquet as pq
    table = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=["position_on_tape", "received_time_ns", "action", "price"])
    gate = set(rf.gate_places(folder, DAY, json.loads((run / "program-header.json").read_text())["run_to_ns"]))
    expected = [[r["received_time_ns"] // 1_000_000, r["price"]] for r in table.to_pylist() if r["position_on_tape"] in gate and r["action"] == "T"]
    assert chart["prints"] == expected and expected
    assert len(chart["lines"]) == 50 and len(chart["fills"]) == sum(1 for r in rows if r["kind"] == "fill")
    page = stand.client.get("/", params=dict(run=rows[0]["run"]), auth=auth).text
    assert "second decider: take" in page


def test_without_a_publish_url_nothing_is_posted(folder, platform, tmp_path, monkeypatch):
    stand = _StandIn(platform, tmp_path, monkeypatch)
    data = _scratch_data(tmp_path / "data")
    assert _main_with(dict(http=stand, url="http://stand-in", git=False), folder, platform, data) == 0
    assert stand.calls == []


# ================================================================================ F1: the prints go on while the journal never empties
def test_the_prints_reach_the_page_while_the_journal_never_empties(platform, tmp_path, monkeypatch):
    """The run of 9c738b13: `Publication.deliver_pending` does not return while rows keep arriving, and `send_prints` ran only after
    it. The stand-in page here (the platform's relay through its test client) makes a new journal row arrive with every post it
    takes, so the journal never empties; the traded prices must reach its chart all the same, before the journal is caught up."""
    import threading
    import time
    from types import SimpleNamespace
    from tools.decider import paper_from_rows as pr
    stand = _StandIn(platform, tmp_path, monkeypatch)
    run = "ab" * 16
    (tmp_path / "j").mkdir()
    (tmp_path / "j" / "events.jsonl").write_text("")
    session = SimpleNamespace(lock=threading.RLock(), state="active", run=run, folder=tmp_path / "j",
                              status=lambda: dict(run=run, market="nymex-ng", events=0, status="active"))
    from paper_platform.run import Publication
    pub = Publication(session, "http://stand-in", "")
    page = pr.PagePosts(pub, session)
    counter = [0]

    def row():
        n = counter[0]
        counter[0] += 1
        return dict(run=run, market="nymex-ng", sequence=n, kind="flow line", recorded_ns=time.time_ns(),
                    received=FROM_NS + n, position=n, dipole=0.5, exhaustion=0.5)

    class Growing:
        on = True

        def post(self, url, json=None, timeout=None, allow_redirects=None):
            response = stand.post(url, json=json)
            if url.endswith(("/ingest", "/ingest/batch")) and self.on:
                for _ in range(130):                      # more rows arrive than a post takes: the journal never empties
                    page.on_event(row())
            return response

    grower = Growing()
    pub.http = grower
    for _ in range(300):
        page.on_event(row())
    for k in range(5):                                      # five trades of the tape, as the run's steps hand them over
        page.sample(dict(cursor=k, in_session=True, raw=dict(action="T", ts_recv=FROM_NS + 1000 * k, price=2_900_000_000 + k)))
    page.thread.start()
    try:
        deadline, got = time.monotonic() + 5, []
        while time.monotonic() < deadline and len(got) < 5:
            time.sleep(0.1)
            got = stand.client.get("/api/chart", params=dict(run=run), auth=("greg", stand.view)).json()["prints"]
        assert len(got) == 5, f"{len(got)} prints reached the page in 5 s while {len(page.pending)} journal rows were waiting"
        assert len(page.pending) > 0                        # and the journal was still not caught up
    finally:
        grower.on = False
        page.done.set()
        page.thread.join(timeout=20)


# ================================================================================ F2: the writer gives the newest state only at the tape's pace
def test_at_the_tapes_pace_the_journal_writer_is_given_newest_only(folder, platform, tmp_path, monkeypatch):
    sys.path.insert(0, str(platform))
    import paper_platform.journal_publication as jp
    made = []

    class Recorder:
        def __init__(self, session, publication, **kw):
            made.append(kw)

        def start(self):
            pass

        def on_event(self, event):
            pass

        def finish(self):
            pass
    monkeypatch.setattr(jp, "GitJournal", Recorder)
    stand = _StandIn(platform, tmp_path, monkeypatch)
    for more in (("--pace", "tape"), ()):
        data = _scratch_data(tmp_path / f"data{len(made)}")
        assert _main_with(dict(http=stand, url="http://stand-in"), folder, platform, data,
                          "--publish-url", "git@github.com:DavisAI1974/markets-data", *more) == 0
    assert made == [dict(newest_only=True), dict(newest_only=False)]


# ================================================================================ F4 (run side): a row for each open trade, each tick
def test_an_open_trade_has_a_row_each_tick_with_its_open_profit_against_the_price_its_exit_reads(decided):
    run, rows, ticks, signals, header = decided
    open_rows = [r for r in rows if r["kind"] == "open trade"]
    assert open_rows
    for r in open_rows:
        fills = [f for f in rows if f["kind"] == "fill" and f["trade_id"] == r["trade_id"] and f["rule"] == r["rule"]
                 and f["sequence"] < r["sequence"]]
        held = sum(f["quantity"] if f["side"] == "buy" else -f["quantity"] for f in fills)
        cash = sum(-f["fill_price"] * f["quantity"] if f["side"] == "buy" else f["fill_price"] * f["quantity"] for f in fills)
        tick = next(t for t in ticks if t["position"] == r["position"])
        quote = tick["best_bid"] if held > 0 else tick["best_ask"]
        assert held == r["held"] != 0 and r["quote_side"] == ("bid" if held > 0 else "ask") and r["quote"] == quote
        assert r["open_profit"] == cash + held * quote and r["highest_open_profit"] >= r["open_profit"]
        assert r["received"] == tick["received"] and tick["in_stretch"]
    # one a tick, only while the trade holds a contract: no row at a tick where the trade is flat
    seen = {}
    for r in open_rows:
        assert (r["trade_id"], r["position"]) not in seen
        seen[(r["trade_id"], r["position"])] = r


# ================================================================================ C2: the test trade day is refused by its date
@pytest.mark.parametrize("day", ["2023-10-18", "20231018"])
@pytest.mark.parametrize("with_go", [False, True])
def test_c2_the_run_program_refuses_the_test_trade_day_before_anything_is_loaded_or_made(day, with_go, tmp_path, monkeypatch):
    """No file of that trade day is needed: every path named here does not exist, and nothing that would read or make one is
    reached (each is replaced by one that fails the check if it is called)."""
    from tools.decider import feed_rows as fr, paper_from_rows as pr, row_feed as rf

    def reached(*a, **k):
        raise AssertionError("reached past the refusal of the trade day")
    for where, name in ((fr, "load_engine"), (fr, "count_rows"), (fr, "end_of_first"), (rf, "RowFeed"), (rf, "gate_places"),
                        (pr, "read_go"), (pr, "read_plan")):
        monkeypatch.setattr(where, name, reached)
    argv = ["--rows", str(tmp_path / "rows"), "--platform", str(tmp_path / "platform"), "--data", str(tmp_path / "data"),
            "--trade-day", day, "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--expect-rows", "1", "--first", "1"]
    if with_go:
        argv += ["--go", str(_check_go(tmp_path, trade_day="2023-10-18"))]
    before = sorted(tmp_path.iterdir())
    with pytest.raises(SystemExit) as e:
        pr.main(argv)
    assert "2023-10-18" in str(e.value) and "refused" in str(e.value)
    assert sorted(tmp_path.iterdir()) == before
