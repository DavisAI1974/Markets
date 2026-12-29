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
import shutil
import subprocess
import time
from pathlib import Path

import pytest

pq = pytest.importorskip("pyarrow.parquet")
import pyarrow as pa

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


def go_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "paper-trading" / "go"         # the check's own scratch: a go lies in a folder of this name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_go(path: Path, runs: dict, day: dt.date = TRADE_DAY, given_by: str = "a check of the build", **more) -> Path:
    from_ns, to_ns = trade_day_bounds(day)
    path.write_text(json.dumps(dict(
        go_id=f"a-check-of-the-real-time-feed-{DAY}", given_by=given_by, his_words="none: a check's go",
        given_at="2026-12-27", runs_allowed_by_mode=runs, **more,
        allows=dict(program=feed.PROGRAM, trade_day=day.isoformat(), stretch=dict(from_ns=from_ns, to_ns=to_ns),
                    answers=False))))
    return path


def test_18_a_go_whose_runs_are_used_up(tmp_path, capsys, wall, rows_of_the_day):
    go = write_go(go_folder(tmp_path) / "go.json", {"the-book-alone": 1, "facts-only": 1})
    runs = go.parent / "go.json.runs.jsonl"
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
    copy = go.parent / "go-under-another-name.json"    # B-1 (i): the used go copied under another name in its folder
    shutil.copy(go, copy)
    refused(capsys, args(wall, tmp_path / "out3", "the-book-alone", rows_of_the_day, go=copy, platform=PLATFORM), "allows 1 run")
    assert not (go.parent / (copy.name + ".runs.jsonl")).exists() and not (tmp_path / "out3").exists()
    assert runs.read_text().splitlines() == lines
    said("(B-1) the used go copied under another name is refused and writes no record")


def git(tree: Path, *words) -> None:
    subprocess.run(["git", "-C", str(tree), "-c", "user.name=a check", "-c", "user.email=check@localhost",
                    "-c", "commit.gpgsign=false", *words], check=True, capture_output=True,
                   env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def test_b1_b2_a_go_that_is_no_checks_is_held_to_git(tmp_path):
    """Only the go file is read (`read_run_go`): no row is read and no trader is built."""
    tree = tmp_path / "tree"                           # the check's own scratch work tree
    folder = tree / "paper-trading" / "go"
    folder.mkdir(parents=True)
    by = "the build's check of the pin, not a go"
    stacks = tmp_path / "stacks.json"
    stacks.write_text("[]")

    def read(path: Path, mode: str = "the-book-alone") -> dict:
        return feed.read_run_go(PLATFORM, path, TRADE_DAY, FROM_NS, TO_NS, mode)

    plain = write_go(folder / "plain.json", {"the-book-alone": 1}, given_by=by)
    with pytest.raises(feed.Stop, match="tracked there and equal"):          # no git work tree
        read(plain)
    git(tree, "init", "-q")
    git(tree, "commit", "-q", "--allow-empty", "-m", "empty")
    with pytest.raises(feed.Stop, match="tracked there and equal"):          # untracked
        read(plain)
    unnamed = write_go(folder / "trader.json", {"with-the-trader": 1}, given_by=by)
    named = write_go(folder / "trader-named.json", {"with-the-trader": 1}, given_by=by,
                     stacks_file_sha256=feed.sha256(stacks))
    lower = tree / "lower" / "paper-trading" / "go"
    lower.mkdir(parents=True)
    below = write_go(lower / "plain.json", {"the-book-alone": 1}, given_by=by)
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "the goes")
    held = read(plain)
    assert held["allowed"] == 1 and held["committed"]["path"] == "paper-trading/go/plain.json"
    with pytest.raises(feed.Stop, match="tracked there and equal"):          # a folder of the name, not the tree's own
        read(below)
    with pytest.raises(feed.Stop, match="names no file of stacks"):          # B-2
        read(unnamed, "with-the-trader")
    assert read(named, "with-the-trader")["stacks_file_sha256"] == feed.sha256(stacks)
    plain.write_text(plain.read_text() + "\n")
    with pytest.raises(feed.Stop, match="tracked there and equal"):          # changed after its commit
        read(plain)
    said("(B-1, B-2) a go that is no check's is read only as HEAD holds it; a trader's go names its file of stacks")


def test_20_the_hand_over_equals_what_the_walk_lays_from_the_placed_layers(tmp_path, wall):
    ours_walk = fr.Walk(wall, TRADE_DAY, FROM_NS, TO_NS, warm_ns=None, scratch=str(tmp_path), only_layers=())
    stored_walk = fr.Walk(ROWS, TRADE_DAY, FROM_NS, TO_NS, warm_ns=None, scratch=str(tmp_path), only_layers=LAYERS)
    columns = {"stack-lines": feed.LINE_COLUMNS, "stack-calls": feed.CALL_COLUMNS, "stack-closes": feed.CLOSE_COLUMNS}
    keys = {}                                          # stored call number -> real-time key
    other_columns = collections.defaultdict(set)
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
            for layer in ("stack-lines", "stack-closes"):
                for s in stored[layer]:
                    wanted[layer].append(dict(s, key=s["key"] if s["table"] == 0 else keys[s["key"]]))
            for layer in LAYERS:
                a, b = ours[layer], wanted[layer]
                laid_rows[layer] += len(a)
                if len(a) != len(b):
                    differences.append((tick.position, layer, "rows", len(a), len(b)))
                    continue
                for m, s in zip(a, b):
                    differences += [(tick.position, layer, c, m[c], s[c]) for c in columns[layer] if m[c] != s[c]]
        assert next(through, None) is None
    finally:
        ours_walk.close()
        stored_walk.close()
    for d in differences:
        print(f"[{DAY}] (20) DIFFERENCE at tick {d[0]}: {d[1:]}")
    assert not differences, f"(20) {len(differences)} differences"
    said(f"(20) the hand-over at {ticks} ticks: every row of the three layers, rows laid {dict(laid_rows)}, 0 differences")
    for layer, names in sorted(other_columns.items()):
        said(f"(20) {layer}: {len(names)} columns the walk hands that are not made: {sorted(names)}")


def defaultdict_rows():
    return collections.defaultdict(list)


def test_b9_b10_a_go_off_the_build_days_or_outside_its_folder_is_refused(tmp_path):
    off = dt.date(2023, 10, 4)                         # no build day; only the go file is read
    from_ns, to_ns = trade_day_bounds(off)
    go = write_go(go_folder(tmp_path) / "off.json", {"the-book-alone": 1}, day=off)
    with pytest.raises(feed.Stop, match="only the build days"):
        feed.read_run_go(PLATFORM, go, off, from_ns, to_ns, "the-book-alone")
    outside = write_go(tmp_path / "go.json", {"the-book-alone": 1})
    with pytest.raises(feed.Stop, match="not in a folder named `go` under `paper-trading`"):
        feed.read_run_go(PLATFORM, outside, TRADE_DAY, FROM_NS, TO_NS, "the-book-alone")
    inside = write_go(go_folder(tmp_path) / "go.json", {"the-book-alone": 1})
    assert feed.read_run_go(PLATFORM, inside, TRADE_DAY, FROM_NS, TO_NS, "the-book-alone")["allowed"] == 1
    said("(B9, B10) a check's go off the build days and a go outside its folder are refused; a build day's in its folder is read")


def test_b4_b8_nothing_uses_the_run_before_the_cheap_checks(tmp_path, capsys, wall, rows_of_the_day):
    stacks, other, unreadable = tmp_path / "no-stacks.json", tmp_path / "other.json", tmp_path / "unreadable.json"
    stacks.write_text("[]"), other.write_text("[ ]"), unreadable.write_text("not a file of stacks")
    go = write_go(go_folder(tmp_path) / "go.json", {"the-book-alone": 1}, stacks_file_sha256=feed.sha256(stacks))
    plain_go = write_go(go_folder(tmp_path) / "plain.json", {"the-book-alone": 1})
    runs = [go.parent / "go.json.runs.jsonl", go.parent / "plain.json.runs.jsonl"]
    base = dict(go=go, platform=PLATFORM)
    refused(capsys, args(wall, tmp_path / "o", "the-book-alone", rows_of_the_day, stacks=other, **base), "names another file of stacks")
    refused(capsys, args(wall, tmp_path / "o", "the-book-alone", rows_of_the_day + 1, stacks=stacks, **base), "nothing is started")
    refused(capsys, args(wall, tmp_path / "o", "the-book-alone", rows_of_the_day, stacks=unreadable, go=plain_go,
                         platform=PLATFORM), "cannot be loaded")
    assert not any(p.exists() for p in runs) and not (tmp_path / "o").exists()
    assert feed.main(args(wall, tmp_path / "o", "the-book-alone", rows_of_the_day, stacks=stacks, **base)) == 0
    assert len(runs[0].read_text().splitlines()) == 1
    said("(B4, B8) three refusals used no run; the go's own file of stacks runs and is recorded once")


def cut_wall(folder: Path, leave_out) -> Path:
    """A wall of the real row files with chosen real rows left out (positions), the book pictures linked."""
    folder.mkdir(parents=True)
    out = set(leave_out)
    for path in tape.stored_row_files(ROWS, TRADE_DAY):
        t = pq.read_table(path)
        keep = [p not in out for p in t.column("position_on_tape").to_pylist()]
        if all(keep):
            (folder / path.name).symlink_to(path.resolve())
        else:
            pq.write_table(t.filter(pa.array(keep)), folder / path.name)
    for p in sorted(ROWS.glob(f"book-pictures-{DAY}-part*.parquet")):
        (folder / p.name).symlink_to(p.resolve())
    return folder


def facts_on(rows: Path, out: Path) -> tuple:
    expect = sum(1 for _, (r,) in tape.rows_for_calculations(rows, TRADE_DAY, ["received_time_ns"]) if FROM_NS <= r < TO_NS)
    code = feed.main(args(rows, out, "facts-only", expect))
    return code, json.loads((out / feed.HEADER).read_text())


def gated(columns) -> list:
    return list(tape.rows_for_calculations(ROWS, TRADE_DAY, list(columns)))


def test_b3_a_stop_in_the_middle_keeps_what_was_made(tmp_path):
    rows = gated(["action", "touched_price"])
    half = [p for p, (action, touched) in rows[len(rows) // 2:] if action == "A" and touched is not None and touched == touched]
    code, header = facts_on(cut_wall(tmp_path / "wall", half[:1]), tmp_path / "out")
    assert code == 1 and header["whole_run"] is False and header["stop"]["kind"] == "RealTimeRootError"
    assert header["stop"]["after"]["ticks"] > 0 and header["given"]["stack-lines"] > 0
    for layer in LAYERS:
        assert pq.read_table(tmp_path / "out" / f"real-time-{layer}-{DAY}.parquet").num_rows == header["given"][layer]
    said(f"(B3) one real added order left out at place {half[0]}: the run stopped, said {header['stop']['said']!r}, exit 1, "
         f"whole_run false; written: {header['given']}")


def compared(run: Path, out: Path) -> tuple:
    assert compare.main(["--run", str(run), "--stored", str(ROWS), "--out", str(out)]) == 0
    doc = json.loads((out / "compare.json").read_text())
    with open(out / "differences.jsonl", encoding="utf8") as f:
        return doc, [json.loads(line) for line in f]


def test_b1_b2_b5_b6_the_compares_difference_paths_on_real_differences(tmp_path):
    """A run on the real rows less the sided trades of one stretch late in the trade day (the trades between the beginnings
    of two humps of line60; a print changes no book), held to the whole stored tables."""
    humps = pq.read_table(ROWS / "afterwards" / "swing-turns" / f"research-line-humps-and-price-{DAY}.parquet",
                          columns=["line", "began_received_ns"])
    began = sorted(t for n, t in zip(humps.column(0).to_pylist(), humps.column(1).to_pylist()) if n == "line60")
    a, b = began[int(len(began) * 0.9)], began[int(len(began) * 0.9) + 2]
    out = [p for p, (r, action, side, ends) in gated(["received_time_ns", "action", "side", "ends_exchange_event"])
           if a <= r < b and action == "T" and side in ("B", "A") and not ends]
    assert out
    code, header = facts_on(cut_wall(tmp_path / "wall", out), tmp_path / "run")
    assert code == 0, header.get("stop")
    doc, found = compared(tmp_path / "run", tmp_path / "compare")
    assert found
    for group, first in doc["first_difference_of_each_line"].items():                     # B1
        ticks = [d["tick"] for d in found if d["line"] == group and d["tick"] is not None]
        assert first["tick"] == min(ticks), group
        assert sum(not d["after_the_first_of_its_line"] for d in found if d["line"] == group) == 1, group
    moved = [d for d in found if d["column"] == "number"]                               # B2
    reads = [d for d in found if d["section"].startswith("reads ")]
    assert any(d["section"].startswith("reads ") for d in moved) and len(reads) < 20 * len(out) + 100
    table = pq.read_table(ROWS / "afterwards" / "swing-fitting" / f"research-fitting-calls-{DAY}.parquet",
                          columns=["call_line", "line"])
    line_of = dict(zip(table.column(0).to_pylist(), table.column(1).to_pylist()))
    unmatched = [d for d in found if d["section"] == "fitting calls" and d["column"] == "row" and d["stored"] == "stored"]
    for d in unmatched:                                                                 # B6
        assert d["line"] == line_of[int(d["row"].split()[-1])], d
    by = collections.Counter((d["section"], d["column"] == "number") for d in found)
    said(f"(B1, B2, B6) {len(out)} sided trades left out: {len(found)} differences; by section and whether a moved number "
         f"{sorted(by.items())}; stored fitting calls with no made call by line "
         f"{dict(collections.Counter(d['line'] for d in unmatched))}")
    # B5: one real row of the run's own stack-lines written twice, in a copy of the run
    twice = tmp_path / "twice"
    twice.mkdir()
    for path in (tmp_path / "run").iterdir():
        if path.name == f"real-time-stack-lines-{DAY}.parquet":
            t = pq.read_table(path)
            pq.write_table(pa.concat_tables([t, t.slice(0, 1)]), twice / path.name)
        else:
            (twice / path.name).symlink_to(path)
    doc2, found2 = compared(twice, tmp_path / "compare-twice")
    doubled = [d for d in found2 if d["column"] == "row made twice"]
    assert len(doubled) == 1 and doubled[0]["section"] == "stack-lines" and len(found2) == len(found) + 1
    said(f"(B5) a row written twice is one difference more: {len(found2)} against {len(found)}")
    held_to_the_new_sections(tmp_path, header, doc, found, doc2, out)


KEY_OF_A_LINE = "counted_case_of_the_lists_second_thing_on_this_line_at_or_before_it"
KEY_OF_ANY = "counted_case_of_the_lists_second_thing_of_any_line_at_or_before_it"


def attached_as_the_rule_says(differences: list, counted: dict) -> None:
    cases = [(p, name) for case in counted.values() for name, p, _ in case]
    for d in differences:
        named = d["line"] in ("line20", "line60", "flow300")
        before = [] if d["tick"] is None else [p for p, n in cases if d["tick"] >= p and (not named or n == d["line"])]
        got = d.get(KEY_OF_A_LINE if named else KEY_OF_ANY)
        assert (got if named or got is None else got["position"]) == (min(before) if before else None), d
        assert (KEY_OF_ANY if named else KEY_OF_A_LINE) not in d, d


def held_to_the_new_sections(tmp_path, header: dict, doc: dict, found: list, doc2: dict, out: list) -> None:
    """B-3, B-4, B-5, B-7 on the run of the test above and on scratch copies of it."""
    run = tmp_path / "run"
    ticked = [d["tick"] for d in found if d["tick"] is not None]
    assert doc["first_difference"]["tick"] == min(ticked)                                           # B-4
    counted = header["counts"]["the_second_thing"]
    attached_as_the_rule_says(found, counted)
    first = min(found, key=lambda d: (d["tick"] is None, d["tick"] or 0))
    # the compare's own rule on the run's real differences, handed one case at the place of the first of them
    report = compare.Report({"c": [("line20", first["tick"], first["tick"])]})
    report.differences = [{k: v for k, v in d.items() if not k.startswith("counted_case")} for d in found]
    report.finish()
    attached_as_the_rule_says(report.differences, report.counted)
    unnamed = sum(KEY_OF_ANY in d for d in report.differences)
    assert unnamed
    rows = sum(header["given"].values())
    assert doc["sections"]["when handed"] == dict(doc["sections"]["when handed"], rows_held=rows, differences=0)  # B-5
    assert doc2["sections"]["when handed"]["rows_held"] == rows + 1
    assert (run / f"real-time-inside-reads-flow300-{DAY}.parquet").exists()                          # B-3
    assert any(f"reads-flow300-{DAY}" in said_ for said_ in doc["not_compared"])
    assert doc["sections"]["stack-closes"]["not_made_columns"] == []                                 # B-7
    # the sided trades left out of this run are stored ticks with no made value, and only they are
    assert all(sorted(doc["sections"][f"values {n}"]["stored_ticks_with_no_made_value"]) == sorted(out) for n in ("line20", "line60"))
    assert doc["sections"]["fitting calls"]["columns_absent_from_a_row"] == {}

    copy, held = tmp_path / "short", tmp_path / "stored"
    copy.mkdir(), held.mkdir()
    keys = json.loads((tmp_path / "compare" / "key-map.json").read_text())
    values = f"real-time-inside-values-{DAY}.parquet"
    calls = f"real-time-inside-calls-{DAY}.parquet"
    origins = f"real-time-inside-calls-at-the-origin-{DAY}.parquet"
    left_out = {}
    for path in run.iterdir():
        if path.name == values:                        # one real row of the made values left out
            t = pq.read_table(path)
            left_out["tick"] = t.column("position_on_tape")[0].as_py()
            pq.write_table(t.slice(1), copy / path.name)
        elif path.name == calls:                       # one made column left out
            t = pq.read_table(path)
            pq.write_table(t.drop_columns(["count__the_mean_of_the_four_at_0_9"]), copy / path.name)
        elif path.name == origins:                     # one real origin of a matched call left out
            t = pq.read_table(path)
            k = next(i for i, key in enumerate(t.column("key").to_pylist()) if str(key) in keys)
            left_out["call"] = keys[str(t.column("key")[k].as_py())]
            pq.write_table(pa.concat_tables([t.slice(0, k), t.slice(k + 1)]), copy / path.name)
        else:
            (copy / path.name).symlink_to(path)
    closes = f"stack-closes-{DAY}.parquet"
    for path in ROWS.iterdir():
        if path.name == closes:                        # one stored column of its own again, under another name
            t = pq.read_table(path)
            pq.write_table(t.append_column("way_again", t.column("way")), held / path.name)
        else:
            (held / path.name).symlink_to(path.resolve())
    assert compare.main(["--run", str(copy), "--stored", str(held), "--out", str(tmp_path / "compare-short")]) == 0
    doc3 = json.loads((tmp_path / "compare-short" / "compare.json").read_text())
    sections = doc3["sections"]
    assert sections["stack-closes"]["not_made_columns"] == ["way_again"]
    assert all(sorted(sections[f"values {n}"]["stored_ticks_with_no_made_value"]) == sorted([*out, left_out["tick"]])
               for n in ("line20", "line60"))
    assert left_out["call"] in sections["fitting calls"]["calls_whose_origin_was_not_made"]
    absent = sections["fitting calls"]["columns_absent_from_a_row"]
    assert list(absent) == ["flips_buying_less_selling_the_mean_of_the_four_at_0_9"] and absent[list(absent)[0]]["made"] > 0
    said(f"(B-3, B-4, B-5, B-7) first difference at tick {doc['first_difference']['tick']}; counted (c) {len(counted['c'])}, "
         f"(d) {len(counted['d'])} on this run; with one case handed to the compare's rule, {unnamed} differences of no named "
         f"line carry it; rows held to when they were handed {rows}; a stored column, a stored tick, an origin and an absent "
         "column are each named")
