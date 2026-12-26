"""tools/decider/exits_from_holds.py on the REAL kept short run of the first paper test.

The tables are counted again here by a second method, written apart from the program's code: the hold calls are unpacked by
`cat | gzip -dc`, every row is kept only as its trade, its tick and one letter for each piece, and the first close is looked
for afterwards. Both passes are streamed (about 12 GB unpacked, each)."""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.decider.exits_from_holds import PIECE_COLUMNS, TRADE_COLUMNS  # noqa: E402

KEPT = (Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
        / "paper-trading" / "13dd4a06e157480988cb1aa6a07a76b2")
LINE_PIECE = "line_against_the_trade_once_the_dipole_is_with (exit)"
LETTER = {"close": ord("c"), "stay": ord("s"), "no reading": ord("n")}
ABSENT = ord("-")

csv.field_size_limit(sys.maxsize)


def run_program(run, out):
    return subprocess.run([sys.executable, "-m", "tools.decider.exits_from_holds", "--run", str(run), "--out", str(out)],
                          cwd=ROOT, capture_output=True, text=True)


def listing(folder):
    return sorted((str(p.relative_to(folder)), p.stat().st_size) for p in folder.rglob("*"))


def read_table(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))[1:]


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    if not KEPT.is_dir():
        pytest.skip(f"the kept run is not on this machine: {KEPT}")
    out = tmp_path_factory.mktemp("exits") / "out"
    before = listing(KEPT)
    done = run_program(KEPT, out)
    assert done.returncode == 0, done.stderr
    return out, before, listing(KEPT)


@pytest.fixture(scope="module")
def again():
    """The second method."""
    if not KEPT.is_dir():
        pytest.skip(f"the kept run is not on this machine: {KEPT}")
    parts = sorted(str(p) for p in KEPT.glob("holds.jsonl.gz.part*")) or [str(KEPT / "holds.jsonl.gz")]
    cat = subprocess.Popen(["cat", *parts], stdout=subprocess.PIPE)
    unzip = subprocess.Popen(["gzip", "-dc"], stdin=cat.stdout, stdout=subprocess.PIPE, bufsize=1 << 20)
    cat.stdout.close()
    column, rows, rules, texts, orders = {}, {}, {}, {}, {}
    total = 0
    for line in unzip.stdout:
        r = json.loads(line)
        total += 1
        tid = r["trade_id"]
        rules[tid] = r["rule"]
        word = bytearray([ABSENT]) * len(column)
        for e in r["entries"]:
            at = column.setdefault(e["name"], len(column))
            if at >= len(word):
                word.extend([ABSENT] * (at + 1 - len(word)))
            assert word[at] == ABSENT
            word[at] = LETTER[e["says"]]
            if e["says"] != "stay" and (tid, at, word[at]) not in texts:
                texts[tid, at, word[at]] = tuple(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
                                                 for x in (e["reason"], e["reading"]))
        closing = [e["name"] for e in r["entries"] if e["says"] == "close"]
        if closing:
            orders.setdefault((tid, r["position"]), closing)    # the names in the order the row holds them
        rows.setdefault(tid, []).append((r["position"], r["received"], bytes(word)))
    assert unzip.wait() == 0 and cat.wait() == 0
    width = len(column)
    for kept in rows.values():
        kept[:] = [(p, ns, w.ljust(width, b"-")) for p, ns, w in kept]
    return {"names": list(column), "rows": rows, "rules": rules, "texts": texts, "orders": orders,
            "total": total}


def secs(ns, first):
    whole, part = divmod(ns - first, 1_000_000_000)
    return "%d.%09d" % (whole, part)


def test_the_line_of_every_trade(made, again):
    names, expected = again["names"], []
    for tid, kept in again["rows"].items():
        line = [tid, again["rules"][tid], *kept[0][:2], *kept[-1][:2], len(kept)]
        hits = [i for i, row in enumerate(kept) if LETTER["close"] in row[2]]
        if hits:
            position, ns, word = kept[hits[0]]
            said = again["orders"][tid, position]
            assert sorted(said) == sorted(names[i] for i, c in enumerate(word) if c == LETTER["close"])
            line += [position, ns, hits[0], secs(ns, kept[0][1])]
        else:
            said = None
            line += [""] * 4
        expected.append(([str(x) for x in line], said))
    found = read_table(made[0] / "exits-first-close-by-trade.csv")
    assert len(found) == len(expected)
    for got, (want, said) in zip(found, expected):
        assert got[:-1] == want
        # every name at that tick, in the order the row holds them
        assert (got[-1] == "") if said is None else (json.loads(got[-1]) == said)


def test_the_line_of_every_trade_and_piece(made, again):
    found = read_table(made[0] / "exits-first-close-by-trade-and-piece.csv")
    names = again["names"]
    assert len(found) == len(again["rows"]) * len(names)
    lines = iter(found)
    counts = {n: [0, 0, 0] for n in names}
    for tid, kept in again["rows"].items():
        first = [next((i for i, row in enumerate(kept) if LETTER["close"] in row[2]), None)]
        for at, name in enumerate(names):
            column = bytes(row[2][at] for row in kept)
            want = [tid, again["rules"][tid], name, len(kept), column.count(b"c"), column.count(b"s"), column.count(b"n"),
                    column.count(b"-")]
            i = column.find(b"c")
            if i < 0:
                want += [""] * 6
            else:
                position, ns, _ = kept[i]
                want += [position, ns, i, secs(ns, kept[0][1]), *again["texts"][tid, at, LETTER["close"]]]
                counts[name][0] += 1
                counts[name][2] += i == first[0]
            want.append(again["texts"][tid, at, LETTER["no reading"]][0] if b"n" in column else "")
            counts[name][1] += b"c" not in column and b"s" not in column
            assert next(lines) == [str(x) for x in want]

    receipt = json.loads((made[0] / "EXITS-FROM-HOLDS.json").read_text(encoding="utf-8"))
    assert receipt["rows"] == again["total"] and receipt["trades"] == len(again["rows"])
    assert sorted(receipt["piece_names"]) == sorted(names)
    assert {n: list(c.values()) for n, c in receipt["by_piece_name"].items()} == counts


def test_the_header_row_of_each_table(made):
    for name, columns in (("exits-first-close-by-trade.csv", TRADE_COLUMNS),
                          ("exits-first-close-by-trade-and-piece.csv", PIECE_COLUMNS)):
        with open(made[0] / name, newline="", encoding="utf-8") as f:
            assert next(csv.reader(f)) == list(columns)


def test_a_sha256_that_differs_fails_and_nothing_is_written(tmp_path):
    if not KEPT.is_dir():
        pytest.skip(f"the kept run is not on this machine: {KEPT}")
    run = tmp_path / "run"
    run.mkdir()
    for path in [KEPT / "start.json", *KEPT.glob("holds.jsonl.gz*")]:
        (run / path.name).symlink_to(path)
    text = (KEPT / "FILES.json").read_text(encoding="utf-8")
    sha = next(f["sha256"] for f in json.loads(text)["files"] if f["file"] == "holds.jsonl.gz")
    changed = ("0" if sha[0] != "0" else "1") + sha[1:]
    assert text.count(sha) == 1
    (run / "FILES.json").write_text(text.replace(sha, changed), encoding="utf-8")
    done = run_program(run, tmp_path / "out")
    assert done.returncode != 0
    assert f"FILES.json says {changed}" in done.stderr
    assert not (tmp_path / "out").exists()


def test_the_counts_add_up(made, again):
    calls = {}
    for line in read_table(made[0] / "exits-first-close-by-trade-and-piece.csv"):
        assert sum(int(x) for x in line[4:8]) == int(line[3])
        calls[line[0]] = int(line[3])
    by_trade = {line[0]: int(line[6]) for line in read_table(made[0] / "exits-first-close-by-trade.csv")}
    assert calls == by_trade
    assert sum(by_trade.values()) == again["total"]


def test_the_line_piece_at_the_last_hold_call_is_the_exit_state_close(again):
    at = again["names"].index(LINE_PIECE)
    said = {tid for tid, kept in again["rows"].items() if kept[-1][2][at] == LETTER["close"]}
    with open(KEPT / "readings-s41" / "order-trades-each-its-own.csv", newline="", encoding="utf-8") as f:
        closed = {r["trade_id"] for r in csv.DictReader(f) if r["closed_by"] == "exit state"}
    only_said, only_closed = sorted(said - closed), sorted(closed - said)
    assert said == closed, (f"said close at the last hold call: {len(said)}, closed by exit state: {len(closed)}; "
                            f"only the first: {only_said[:5]}; only the second: {only_closed[:5]}")


def test_nothing_is_written_into_the_run_folder(made):
    _, before, after = made
    assert before == after


def header_only(folder, trade_day):
    folder.mkdir()
    (folder / "start.json").write_text(json.dumps({"trade_day": trade_day}), encoding="utf-8")
    return folder


def test_the_test_day_is_refused_before_the_hold_calls_are_opened(tmp_path):
    run = header_only(tmp_path / "run", "2023-10-18")
    done = run_program(run, tmp_path / "out")
    assert done.returncode != 0
    assert "trade day 2023-10-18 is the test" in done.stderr
    assert "holds.jsonl.gz" not in done.stderr
    assert not (tmp_path / "out").exists()


def test_an_out_folder_inside_the_run_folder_is_refused(tmp_path):
    run = header_only(tmp_path / "run", "2023-10-02")
    for out in (run, run / "out"):
        done = run_program(run, out)
        assert done.returncode != 0
        assert "inside the run's folder" in done.stderr
    assert [p.name for p in run.iterdir()] == ["start.json"]
