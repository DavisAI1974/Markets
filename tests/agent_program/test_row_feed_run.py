"""Tickets 40, 41, 05, the next build point: the ROW FEED, the run program and the deciders at the tick.

Real records only: the stored rows and column files of trade day 2023-10-02 are read from the record git dir
(MARKETS_PLANES_GIT, branch root-rows-20231002) at commit 360fdaa2ba69 into this check's own scratch folder, outside git
(part 000 of each layer: the half hour 18:30 to 19:00 Eastern and everything before it lies in part 000). The platform is
the working copy given by PLATFORM_DIR (default /home/user/wt/b423-platform). Nothing is run on the whole stretch, no tape
file is opened, no order, fill or trade is kept as a result, and the whole chain runs on at most the first 50 rows of the stretch.
"""

import datetime as dt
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


def test_the_stretch_holds_the_rows_it_is_told_to_hold(folder):
    from tools.decider import feed_rows as fr
    assert fr.count_rows(folder, DAY, FROM_NS, TO_NS) == 2271


def test_without_a_go_file_it_refuses_to_pass_the_first_50_rows_and_starts_nothing(folder, platform, tmp_path):
    data = _scratch_data(tmp_path / "data")
    for more in ((), ("--first", "51"), ("--first", "0")):
        r = _run(_command(folder, data, platform, *more))
        assert r.returncode != 0 and "go file" in r.stderr, (more, r.stderr[-400:])
    assert not (data / "paper-trading").exists()


def test_a_count_that_is_not_the_one_told_refuses_before_the_first_tick(folder, platform, tmp_path):
    data = _scratch_data(tmp_path / "data")
    r = _run(_command(folder, data, platform, "--first", "5", expect=2270))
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
    r = _run(_command(folder, data, platform, "--first", str(FIRST)))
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
    assert header["rows_fed_from_place_0"] > 7000 and header["go"] is None
