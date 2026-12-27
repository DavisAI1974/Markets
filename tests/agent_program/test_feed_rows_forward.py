"""The feed that reads forward in pieces (`tools/decider/feed_rows.Walk`) against the walk as it was (`whole=True`), on the
stored daily files of trade day 2023-10-02 (ROOT_ROWS, default /home/user/out/rows).

Each walk is its own process under `peak` (PEAK, default /home/user/out/bin/peak), so its peak memory is its own; the process
writes one digest for every field of every tick (the digest of the field's whole `repr`: values, order, names) and the walk's
receipt. No decider, no order, no trade. Run with `-s` to see each walk's peak line.
"""

import bisect
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DAY = dt.date(2023, 10, 2)
FROM_NS, TO_NS = 1696199400000000000, 1696201200000000000     # the kept half hour: 18:30 up to but not including 19:00 Eastern
ROWS = Path(os.environ.get("ROOT_ROWS", "/home/user/out/rows")) / DAY.isoformat()
STACKS = Path(os.environ.get("STACK_LAYERS_DIR", "/home/user/out/stack-layers")) / DAY.isoformat()
PEAK = Path(os.environ.get("PEAK", "/home/user/out/bin/peak"))
TAG = f"{DAY:%Y%m%d}"
STACK_FILES = (f"stack-lines-{TAG}.parquet", f"stack-calls-{TAG}.parquet", f"stack-closes-{TAG}.parquet",
               f"STACK-LAYERS-{TAG}.json")
# the kept run fed 9,699 rows (places 0 to 9,698); the gate passes 9,230 of them (places 469 on: the rows before the trade
# day opens are no tick of the walk), 2,271 of those in the stretch
FED, TICKS, IN_STRETCH, FIRST_PLACE = 9699, 9230, 2271, 469
SMALL = dict(part_rows=400, window_ticks=300, batch_rows=700)        # many borders inside the kept span
BORDER = dict(part_rows=150, window_ticks=64, batch_rows=500)
RECEIPT = ("handed", "not_handed", "kept_back", "not_handed_columns", "row_kinds", "columns", "documents", "rows_in_stretch",
           "warm_ticks", "carried_in", "left_unread")


def _h(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def _child(spec):
    """One walk, in its own process: a line a tick into spec['out'], then the receipt."""
    from tools.decider import feed_rows as fr
    walk = fr.Walk(spec["rows"], DAY, spec["from_ns"], spec["to_ns"], scratch=spec["scratch"], **spec["options"])
    n = 0
    try:
        parts = len(list(Path(walk._tmp).glob("rows-*.parquet")))
        with open(spec["out"], "w") as sink:
            for t in walk:
                n += 1
                sink.write(json.dumps([t.position, t.received_ns, t.exchange_ns, t.in_stretch, _h(t.row),
                                       {k: [len(v), _h(v)] for k, v in t.per_tick.items()},
                                       [[k, _h(v)] for k, v in t.facts], repr(t.carried_in)]) + "\n")
        receipt = {k: repr(getattr(walk, k)) if k in ("carried_in", "row_kinds") else getattr(walk, k) for k in RECEIPT}
        head = dict(receipt=json.loads(json.dumps(receipt)), read_whole=walk.read_whole, ticks=n, parts=parts,
                    windows=None if walk.whole else math.ceil(n / walk.window_ticks))
        Path(spec["out"] + ".head").write_text(json.dumps(head))
    finally:
        walk.close()


def _run(args, label):
    env = dict(os.environ, PYTHONPATH=str(REPO))
    command = [str(PEAK), *args] if PEAK.exists() else list(args)
    r = subprocess.run(command, capture_output=True, text=True, env=env, cwd=REPO)
    peak = [x for x in r.stderr.splitlines() if x.startswith("PEAK ")]
    print(f"{label}: {peak[-1] if peak else 'no peak line (no PEAK program)'}", flush=True)
    return r


@pytest.fixture(scope="module")
def walked(tmp_path_factory):
    if not ROWS.is_dir():
        pytest.skip(f"the daily files of trade day {DAY} are not at {ROWS}")
    base = tmp_path_factory.mktemp("walks")
    done = {}

    def walk(label, from_ns, to_ns, rows=ROWS, **options):
        key = (from_ns, to_ns, str(rows), json.dumps(options, sort_keys=True))
        if key not in done:
            out = base / f"{len(done)}.jsonl"
            spec = dict(rows=str(rows), from_ns=from_ns, to_ns=to_ns, scratch=str(base), out=str(out), options=options)
            r = _run([sys.executable, __file__, json.dumps(spec)], label)
            assert r.returncode == 0, f"{label}: {r.stderr[-3000:]}"
            ticks = [json.loads(x) for x in out.read_text().splitlines()]
            done[key] = json.loads(Path(f"{out}.head").read_text()), ticks
            out.unlink()
        return done[key]

    return walk


FIELDS = ("position", "received", "exchange", "in_stretch", "row", "per_tick", "facts", "carried_in")


def _same(old, new):
    (ho, to), (hn, tn) = old, new
    assert len(to) == len(tn) and to
    for i, (a, b) in enumerate(zip(to, tn)):
        if a != b:
            field = next(f for f, x, y in zip(FIELDS, a, b) if x != y)
            pytest.fail(f"tick {i} (position {a[0]}) differs in {field}")
        assert list(a[5]) == list(b[5]), f"tick {i}: the per-tick layers are in another order"
    for name in RECEIPT:
        assert ho["receipt"][name] == hn["receipt"][name], name


def _handed_counts(ticks):
    per, facts = {}, {}
    for t in ticks:
        for layer, (n, _) in t[5].items():
            per[layer] = per.get(layer, 0) + n
        for layer, _ in t[6]:
            facts[layer] = facts.get(layer, 0) + 1
    return per, facts


# ------------------------------------------------------------------------------------------------ (i) the kept span
@pytest.mark.parametrize("sizes", [SMALL, {}], ids=["many-borders", "a-runs-sizes"])
def test_the_new_walk_over_the_kept_span_equals_the_old(walked, sizes):
    old = walked("old, kept span", FROM_NS, TO_NS, warm_ns=None, whole=True)
    new = walked(f"new, kept span, {sizes or 'default sizes'}", FROM_NS, TO_NS, warm_ns=None, **sizes)
    assert old[0]["ticks"] == TICKS and old[0]["receipt"]["rows_in_stretch"] == IN_STRETCH
    assert [t[0] for t in old[1]] == list(range(FIRST_PLACE, FED))
    _same(old, new)
    per, facts = _handed_counts(new[1])
    assert per and facts
    print("parts of the rows:", new[0]["parts"], "windows:", new[0]["windows"], "read whole:", new[0]["read_whole"])
    print("rows handed, per tick:", per)
    print("rows handed, facts:", facts)
    if sizes:
        assert new[0]["parts"] >= 20 and new[0]["windows"] >= 20


# ------------------------------------------------------------------------------- (ii) the stored borders and the last rows
def _window(which):
    """(from, to, the stored part the border opens or None) of a few hundred rows, from the stored rows files."""
    import pyarrow.parquet as pq
    from root import tape
    files = tape.stored_row_files(ROWS, DAY)
    assert len(files) == 4

    def read(k):
        return pq.read_table(files[k], columns=["position_on_tape", "received_time_ns", "exchange_time_ns"]).to_pylist()

    if which < 3:
        before, after = read(which), read(which + 1)
        return before[-200]["received_time_ns"], after[200]["received_time_ns"], after[0]["position_on_tape"]
    last = [r for r in read(3) if tape.calculation_eligible(r["exchange_time_ns"]) and tape.label(r["exchange_time_ns"])[1] == DAY]
    return last[-200]["received_time_ns"], last[-1]["received_time_ns"] + 1, None


@pytest.mark.parametrize("which", [0, 1, 2, 3], ids=["border-0-1", "border-1-2", "border-2-3", "last-rows"])
def test_the_new_walk_equals_the_old_across_each_stored_border_and_over_the_last_rows(walked, which):
    if not ROWS.is_dir():
        pytest.skip(f"the daily files of trade day {DAY} are not at {ROWS}")
    lo, hi, border = _window(which)
    old = walked(f"old, window {which}", lo, hi, warm_ns=0, whole=True)
    new = walked(f"new, window {which}", lo, hi, warm_ns=0, **BORDER)
    _same(old, new)
    ticks = new[1]
    print(f"window {which}: from {lo} to {hi}, {len(ticks)} rows, positions {ticks[0][0]} to {ticks[-1][0]}, "
          f"parts {new[0]['parts']}, windows {new[0]['windows']}, border {border}")
    assert len(ticks) >= 200
    if border is not None:
        assert ticks[0][0] < border <= ticks[-1][0]


# ---------------------------------------------------------------------------------------------------- (iii) feed_counts
def test_feed_counts_over_the_kept_span_gives_equal_counts_for_every_layer(tmp_path):
    if not ROWS.is_dir():
        pytest.skip(f"the daily files of trade day {DAY} are not at {ROWS}")
    out = tmp_path / "counts.json"
    r = _run([sys.executable, "-m", "tools.decider.feed_counts", "--rows", str(ROWS), "--trade-day", DAY.isoformat(),
              "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS), "--out", str(out)], "feed_counts, kept span")
    print(r.stdout)
    assert r.returncode == 0, r.stdout + r.stderr[-3000:]
    doc = json.loads(out.read_text())
    assert (doc["ticks"], doc["rows_in_stretch"], doc["last_tick"]["position"]) == (TICKS, IN_STRETCH, FED - 1)
    assert doc["layers_that_differ"] == []
    for layer, v in doc["layers"].items():
        print(layer, v)
        assert v["rows_handed"] == v["rows_in_the_files"] and v["rows_with_no_time_named"] == v["rows_with_no_time_in_the_files"]


def test_feed_counts_refuses_the_test_day_and_2023_10_16_before_anything_is_read(tmp_path):
    from tools.decider import feed_counts as fc
    for day in ("2023-10-18", "2023-10-16"):
        with pytest.raises(SystemExit, match="refused"):
            fc.main(["--rows", str(tmp_path / "nothing-here"), "--trade-day", day, "--from-ns", "0", "--to-ns", "1",
                     "--out", str(tmp_path / "out.json")])
    assert not list(tmp_path.iterdir())


# --------------------------------------------------------------------------- (iv) only_layers, and the three stack layers
def _short_to():
    import pyarrow.parquet as pq
    rec = pq.read_table(ROWS / f"rows-{TAG}-part000.parquet", columns=["received_time_ns"]).column(0).to_pylist()
    return sorted(v for v in rec if v >= FROM_NS)[300]


ONLY = ["calc-book_totals", "calc-move_steps", "calc-move_steps-facts", "crypto-ng-tick-line-20s"]


def test_only_layers_hands_exactly_the_named_layers_and_names_the_others(walked):
    from tools.decider import feed_rows as fr
    if not ROWS.is_dir():
        pytest.skip(f"the daily files of trade day {DAY} are not at {ROWS}")
    to = _short_to()
    head_all, all_ticks = walked("new, 300 rows, every layer", FROM_NS, to, warm_ns=0)
    head, ticks = walked("new, 300 rows, only_layers", FROM_NS, to, warm_ns=0, only_layers=ONLY)
    assert head["receipt"]["handed"] == ["rows", *sorted(ONLY)]
    every = set(fr.layer_files(ROWS, DAY)) - {"rows"}
    for layer in every - set(ONLY):
        assert head["receipt"]["not_handed"][layer] == fr.NOT_ASKED, layer
    assert not set(ONLY) & set(head["receipt"]["not_handed"])
    assert len(ticks) == len(all_ticks) == 300
    for a, b in zip(all_ticks, ticks):
        assert a[:5] == b[:5]
        assert {k: v for k, v in a[5].items() if k in ONLY} == b[5]
        assert [f for f in a[6] if f[0] in ONLY] == b[6]
    per, facts = _handed_counts(ticks)
    assert per and facts


def test_a_name_that_is_not_stored_is_refused_and_leaves_no_folder(tmp_path):
    from tools.decider import feed_rows as fr
    if not ROWS.is_dir():
        pytest.skip(f"the daily files of trade day {DAY} are not at {ROWS}")
    to = _short_to()
    for options in (dict(only_layers=["no-such-layer"]), dict(asked_layers=["calc-move_steps"])):
        with pytest.raises(ValueError):
            fr.Walk(ROWS, DAY, FROM_NS, to, scratch=tmp_path, **options)
    assert not list(tmp_path.iterdir())


def _linked_folder(tmp_path_factory, stacks=True):
    """The daily files as links (folders made, files linked; `afterwards` one link), with the four stack files beside them; with
    `stacks=False` WITHOUT them: the daily files as they were before the three layers were placed at their top (2026-12-27,
    root-rows-20231002 16990a8), so that what the layers' presence changes can still be held against a folder that lacks them."""
    given = os.environ.get("LINKED_ROWS_DIR") if stacks else None
    dest = Path(given) if given else tmp_path_factory.mktemp("linked" if stacks else "plain") / DAY.isoformat()
    dest.mkdir(parents=True, exist_ok=True)

    def link(src, at):
        if not at.is_symlink():
            at.symlink_to(src)

    for src in ROWS.resolve().iterdir():
        if src.name in STACK_FILES:
            continue
        if src.is_dir() and src.name != "afterwards":
            for f in src.rglob("*"):
                at = dest / src.name / f.relative_to(src)
                if f.is_dir():
                    at.mkdir(parents=True, exist_ok=True)
                else:
                    at.parent.mkdir(parents=True, exist_ok=True)
                    link(f, at)
        else:
            link(src, dest / src.name)
    if stacks:
        for name in STACK_FILES:
            link(_stack_file(name), dest / name)
    return dest


def _stack_file(name):
    """A stack file where it lies: placed at the top of the daily files, or else where root.stack_layers wrote it."""
    return ROWS / name if (ROWS / name).is_file() else STACKS / name


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    missing = [n for n in STACK_FILES if not _stack_file(n).is_file()]
    if missing or not ROWS.is_dir():
        pytest.skip(f"NOT RUN: not there: {missing or ROWS} (under {ROWS} or {STACKS})")
    return _linked_folder(tmp_path_factory)


@pytest.fixture(scope="module")
def plain(tmp_path_factory):
    if not ROWS.is_dir():
        pytest.skip(f"NOT RUN: not there: {ROWS}")
    return _linked_folder(tmp_path_factory, stacks=False)


def test_without_being_asked_the_three_stack_layers_change_nothing_but_their_names(walked, linked, plain):
    from tools.decider import feed_rows as fr
    real = walked("new, kept span, the daily files without the stack files", FROM_NS, TO_NS, rows=plain, warm_ns=None)
    with_files = walked("new, kept span, the stack files beside, not asked", FROM_NS, TO_NS, rows=linked, warm_ns=None)
    assert real[1] == with_files[1]
    a, b = real[0]["receipt"], with_files[0]["receipt"]
    assert {k: v for k, v in b["not_handed"].items() if k not in a["not_handed"]} == dict.fromkeys(fr.ONLY_WHEN_ASKED, fr.NOT_ASKED)
    assert {k: b["not_handed"][k] for k in a["not_handed"]} == a["not_handed"]
    assert sorted(b["documents"]) == sorted([*a["documents"], STACK_FILES[3]])
    for name in RECEIPT:
        if name not in ("not_handed", "documents"):
            assert a[name] == b[name], name
    if all((ROWS / n).is_file() for n in STACK_FILES):       # the layers are placed: the daily files themselves are a folder with them
        placed = walked("new, kept span, default sizes", FROM_NS, TO_NS, warm_ns=None)
        assert placed[1] == with_files[1]
        for name in RECEIPT:
            assert placed[0]["receipt"][name] == b[name], name


def test_asked_for_the_stack_rows_are_each_handed_at_the_first_tick_at_or_after_its_key(walked, linked, plain):
    import pyarrow.parquet as pq
    from tools.decider import feed_rows as fr
    from tools.kgraph import known_at as ka
    if any(not ka.entries_of(layer) for layer in fr.ONLY_WHEN_ASKED):
        pytest.skip("NOT RUN: tools/kgraph/known_at.py holds no entry for the three stack layers")
    real = walked("new, kept span, the daily files without the stack files", FROM_NS, TO_NS, rows=plain, warm_ns=None)
    head, ticks = walked("new, kept span, the stack layers asked", FROM_NS, TO_NS, rows=linked, warm_ns=None,
                         asked_layers=list(fr.ONLY_WHEN_ASKED))
    assert set(head["receipt"]["handed"]) == set(real[0]["receipt"]["handed"]) | set(fr.ONLY_WHEN_ASKED)
    at = [(t[1], t[0]) for t in ticks]                   # (received, position) of every tick
    assert at == sorted(at)
    for layer in fr.ONLY_WHEN_ASKED:
        entry = ka.placing_entry(layer)
        rows = pq.read_table(linked / f"{layer}-{TAG}.parquet").to_pylist()
        keys = [(r[entry["time"]], r[entry["pos"]]) for r in rows]
        assert keys == sorted(keys), layer
        expect = [[] for _ in at]
        for key, row in zip(keys, rows):
            i = bisect.bisect_left(at, key)              # the first tick at or after the key
            if i < len(at):
                expect[i].append(_h(row))
        got = [[h for name, h in t[6] if name == layer] for t in ticks]
        assert got == expect, layer
        n = sum(map(len, got))
        assert n, layer
        print(layer, "rows handed", n, "of", len(rows), "stored")


if __name__ == "__main__":
    _child(json.loads(sys.argv[1]))
