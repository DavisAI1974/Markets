"""THE CHECKS OF `tools.decider.real_time_feed` on the REAL stored rows of a build day (no made-up number): the wall and the
refusals (check 18) and the hand-over (check 20). NO TRADER IS BUILT: the mode with the trader is never run here. The go
files are written by the check into its own scratch. The placed layers are opened by the check only.

    RESEARCH_DAY=20231003 python3 -m pytest tests/agent_program/test_real_time_feed.py -s
"""
import collections
import datetime as dt
import json
import os
import resource
import time
from pathlib import Path

import pytest

pq = pytest.importorskip("pyarrow.parquet")

from root import tape
from root.calendar import parse_trade_day, trade_day_bounds
from tools.decider import feed_rows as fr
from tools.decider import real_time_compare as compare
from tools.decider import real_time_feed as feed

DAY = os.environ.get("RESEARCH_DAY", "20231003").replace("-", "")
TRADE_DAY = parse_trade_day(DAY)
BUILD_DAYS = (dt.date(2023, 10, 3), dt.date(2023, 10, 17))
if TRADE_DAY not in BUILD_DAYS:                        # before any path of that trade day is built or a file is read
    raise SystemExit(f"refused: trade day {TRADE_DAY.isoformat()} is no build day of the real-time ROOT: nothing is read")
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / DAY
PLATFORM = os.environ.get("PAPER_PLATFORM", "/home/user/paper-trading-platform")
pytestmark = pytest.mark.skipif(not (ROWS / f"stack-lines-{DAY}.parquet").exists(),
                                reason=f"the daily files of {DAY} are not at {ROWS}")
FROM_NS, TO_NS = trade_day_bounds(TRADE_DAY)
LAYERS = ("stack-lines", "stack-calls", "stack-closes")


def said(what: str) -> None:
    print(f"\n[{DAY}] {what}; memory at most so far {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB")


def make_wall(folder: Path) -> Path:
    folder.mkdir()
    for pattern in (f"rows-{DAY}-part*.parquet", f"book-pictures-{DAY}-part*.parquet"):
        for p in sorted(ROWS.glob(pattern)):
            (folder / p.name).symlink_to(p.resolve())
    return folder


@pytest.fixture(scope="module")
def wall(tmp_path_factory):
    return make_wall(tmp_path_factory.mktemp("real-time") / "wall")


@pytest.fixture(scope="module")
def rows_of_the_day(wall):
    return sum(1 for _, (r,) in tape.rows_for_calculations(wall, TRADE_DAY, ["received_time_ns"]) if FROM_NS <= r < TO_NS)


def args(rows, out, mode, expect, day=None, **more) -> list:
    given = ["--rows", str(rows), "--trade-day", day or TRADE_DAY.isoformat(), "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS),
             "--expect-rows", str(expect), "--mode", mode, "--out", str(out)]
    for name, value in more.items():
        given += [f"--{name}", str(value)]
    return given


def refused(capsys, given: list, *words) -> None:
    with pytest.raises(SystemExit) as stop:
        feed.main(given)
    text = capsys.readouterr().err + str(stop.value.code)
    for w in words:
        assert w in text, f"the refusal does not say {w!r}: {text[-600:]}"
    said(f"refused as it must: {text.strip().splitlines()[-1][-300:]}")


def test_18_the_wall_stops_on_one_more_file(tmp_path, capsys, rows_of_the_day):
    more = make_wall(tmp_path / "one-more")
    (more / f"stack-lines-{DAY}.parquet").symlink_to((ROWS / f"stack-lines-{DAY}.parquet").resolve())
    refused(capsys, args(more, tmp_path / "out", "facts-only", rows_of_the_day), "holds more than", f"stack-lines-{DAY}.parquet")
    (more / f"stack-lines-{DAY}.parquet").unlink()
    (more / "afolder").mkdir()
    refused(capsys, args(more, tmp_path / "out", "facts-only", rows_of_the_day), "holds more than", "afolder")
    assert not (tmp_path / "out").exists()


def test_18_a_tick_with_a_layer_on_it_stops(tmp_path):
    first = tape.stored_row_files(ROWS, TRADE_DAY)[0]
    received = pq.read_table(first, columns=["received_time_ns"]).column(0)
    walk = fr.Walk(ROWS, TRADE_DAY, FROM_NS, max(FROM_NS, received[len(received) // 4].as_py()) + 1, warm_ns=None,
                   scratch=str(tmp_path), only_layers=("stack-calls",))
    try:
        for tick in walk:
            if tick.facts:
                with pytest.raises(feed.Stop, match="layer on it"):
                    feed.bare(tick)
                said(f"a tick with a layer on it (place {tick.position}) is refused")
                return
            feed.bare(tick)
    finally:
        walk.close()
    pytest.fail("no tick with a layer was met")


def test_18_the_days_and_the_modes_that_need_a_go(tmp_path, capsys):
    nowhere = tmp_path / "no-such-folder"              # a refusal by the day or the mode comes before any path is read
    for day in ("2023-10-18", "2023-10-16"):
        refused(capsys, args(nowhere, tmp_path / "out", "facts-only", 1, day=day), "refused")
        refused(capsys, args(nowhere, tmp_path / "out", "facts-only", 1, day=day, go=tmp_path / "none", platform=PLATFORM),
                "refused")
    refused(capsys, args(nowhere, tmp_path / "out", "facts-only", 1, day="2023-10-02"), "without a go file")
    refused(capsys, args(nowhere, tmp_path / "out", "the-book-alone", 1, day="2023-10-02"), "without a go file")
    refused(capsys, args(nowhere, tmp_path / "out", "with-the-trader", 1), "always needs a go")
    assert not (tmp_path / "out").exists()


def test_18_the_paths(tmp_path, capsys, wall, rows_of_the_day):
    refused(capsys, args(tmp_path / "afterwards", tmp_path / "out", "facts-only", 1), "afterwards")
    inside = Path(__file__).resolve().parents[2] / "a-run-of-the-check"
    refused(capsys, args(wall, inside, "facts-only", rows_of_the_day), "inside a git work tree")
    refused(capsys, args(wall, wall / "out", "facts-only", rows_of_the_day), "inside the daily files")
    refused(capsys, args(wall, ROWS.resolve() / "out", "facts-only", rows_of_the_day), "inside the daily files")
    held = tmp_path / "held"
    held.mkdir()
    (held / feed.HEADER).write_text("{}")
    refused(capsys, args(wall, held, "facts-only", rows_of_the_day), "already holds a run")
    refused(capsys, args(wall, tmp_path / "out", "facts-only", rows_of_the_day + 1), "nothing is started")
    assert not inside.exists() and not (tmp_path / "out").exists()


def write_go(path: Path, runs: dict) -> Path:
    path.write_text(json.dumps(dict(
        go_id=f"a-check-of-the-real-time-feed-{DAY}", given_by="a check of the build", his_words="none: a check's go",
        given_at="2026-12-27", runs_allowed_by_mode=runs,
        allows=dict(program=feed.PROGRAM, trade_day=TRADE_DAY.isoformat(), stretch=dict(from_ns=FROM_NS, to_ns=TO_NS),
                    answers=False))))
    return path


def test_18_a_go_whose_runs_are_used_up(tmp_path, capsys, wall, rows_of_the_day):
    go = write_go(tmp_path / "go.json", {"the-book-alone": 1, "facts-only": 1})
    runs = tmp_path / "go.json.runs.jsonl"
    refused(capsys, args(wall, tmp_path / "out0", "facts-only", rows_of_the_day, go=go, platform=PLATFORM), "a check's")
    refused(capsys, args(wall, tmp_path / "out0", "with-the-trader", rows_of_the_day, go=go, platform=PLATFORM,
                         stacks=tmp_path / "no-stacks"), "does not name the mode")
    assert not runs.exists()
    began = time.monotonic()
    assert feed.main(args(wall, tmp_path / "out1", "the-book-alone", rows_of_the_day, go=go, platform=PLATFORM)) == 0
    header = json.loads((tmp_path / "out1" / feed.HEADER).read_text())
    assert header["first_row_that_differs"] is None and header["go"]["go_id"].startswith("a-check")
    assert header["rows_walked_of_the_trade_day"] == rows_of_the_day
    capsys.readouterr()
    lines = runs.read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["mode"] == "the-book-alone"
    said(f"the first run of the go ran in {time.monotonic() - began:.1f} s and is recorded")
    refused(capsys, args(wall, tmp_path / "out2", "the-book-alone", rows_of_the_day, go=go, platform=PLATFORM), "allows 1 run")
    assert runs.read_text().splitlines() == lines and not (tmp_path / "out2").exists()


def test_20_the_hand_over_equals_what_the_walk_lays_from_the_placed_layers(tmp_path, wall):
    ours_walk = fr.Walk(wall, TRADE_DAY, FROM_NS, TO_NS, warm_ns=None, scratch=str(tmp_path), only_layers=())
    stored_walk = fr.Walk(ROWS, TRADE_DAY, FROM_NS, TO_NS, warm_ns=None, scratch=str(tmp_path), only_layers=LAYERS)
    columns = {"stack-lines": feed.LINE_COLUMNS, "stack-calls": feed.CALL_COLUMNS, "stack-closes": feed.CLOSE_COLUMNS}
    keys, made_lines = {}, set()                       # stored call number -> real-time key; (table, real-time key)
    other_rows, other_columns = collections.Counter(), collections.defaultdict(set)
    laid_rows, ticks, differences = collections.Counter(), 0, []
    none = lambda v: None if isinstance(v, float) and v != v else v
    try:
        through = iter(feed.Feed(wall, TRADE_DAY, ours_walk))
        for theirs in stored_walk:
            tick, given = next(through)
            assert (tick.position, tick.received_ns) == (theirs.position, theirs.received_ns)
            ticks += 1
            ours, stored = collections.defaultdict(list), collections.defaultdict(list)
            for layer, row in feed.laid(given):
                ours[layer].append(row)
            for layer, row in theirs.facts:
                other_columns[layer].update(c for c in row if c not in columns[layer])
                stored[layer].append({c: none(v) for c, v in row.items()})
            pairs, extra, missing = compare.match_calls(ours["stack-calls"], stored["stack-calls"])
            assert not extra and not missing, f"(20) calls at place {tick.position}: extra {extra}, missing {missing}"
            keys.update({s["call_line"]: m["call_line"] for m, s in pairs})
            wanted = defaultdict_rows()
            for s in stored["stack-calls"]:
                wanted["stack-calls"].append(dict(s, call_line=keys[s["call_line"]]))
            for s in stored["stack-lines"]:
                if s["table"] == 1 and s["kind"] != compare.FLIPS60:
                    other_rows[("stack-lines", s["kind"])] += 1
                    continue
                key = s["key"] if s["table"] == 0 else keys[s["key"]]
                made_lines.add((s["table"], key))
                wanted["stack-lines"].append(dict(s, key=key))
            for s in stored["stack-closes"]:
                key = s["key"] if s["table"] == 0 else keys[s["key"]]
                if s["way"] in compare.FIVE and (s["table"], key) in made_lines:
                    wanted["stack-closes"].append(dict(s, key=key))
                else:
                    other_rows[("stack-closes", s["way"])] += 1
            for layer in LAYERS:
                a, b = ours[layer], wanted[layer]
                laid_rows[layer] += len(a)
                if len(a) != len(b):
                    differences.append((tick.position, layer, "rows", len(a), len(b)))
                    continue
                for m, s in zip(a, b):
                    names = [c for c in columns[layer] if not (layer == "stack-calls" and m["line"] == "line20"
                                                               and c.startswith("flips_"))]
                    differences += [(tick.position, layer, c, m[c], s[c]) for c in names if m[c] != s[c]]
        assert next(through, None) is None
    finally:
        ours_walk.close()
        stored_walk.close()
    for d in differences:
        print(f"[{DAY}] (20) DIFFERENCE at tick {d[0]}: {d[1:]}")
    assert not differences, f"(20) {len(differences)} differences"
    said(f"(20) the hand-over at {ticks} ticks: rows laid {dict(laid_rows)}, 0 differences; rows the walk hands that are not "
         f"made {sorted(other_rows.items())}")
    for layer, names in sorted(other_columns.items()):
        said(f"(20) {layer}: {len(names)} columns the walk hands that are not made: {sorted(names)}")


def defaultdict_rows():
    return collections.defaultdict(list)
