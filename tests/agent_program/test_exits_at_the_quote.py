"""tools/decider/exits_at_the_quote.py on the REAL kept short run, the REAL tables of exits_from_holds and the REAL stored
rows of its trade day.

The quote is taken again here by a second method, written apart from the program's: ONE plain walk over the stored rows
through the rows gate, holding the last bid and the last ask that were not empty. The changes, the moments and the
receipt's counts are counted again from the tables."""

import csv
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from root import tape  # noqa: E402

KEPT = (Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
        / "paper-trading" / "13dd4a06e157480988cb1aa6a07a76b2")
TABLES = Path(os.environ.get("EXITS_TABLES", "/home/user/out/b1041/pt02"))
ROWS = Path(os.environ.get("RESEARCH_ROWS", "/home/user/out/rows")) / "20231002"
DAY = dt.date(2023, 10, 2)

csv.field_size_limit(sys.maxsize)


def run_program(tables, run, rows, out):
    return subprocess.run([sys.executable, "-m", "tools.decider.exits_at_the_quote", "--tables", str(tables),
                           "--run", str(run), "--rows", str(rows), "--out", str(out)],
                          cwd=ROOT, capture_output=True, text=True)


def listing(folder):
    return sorted((str(p.relative_to(folder)), p.stat().st_size) for p in folder.rglob("*"))


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def dicts(path):
    head, *lines = read(path)
    return [dict(zip(head, line, strict=True)) for line in lines]


def need_the_real_things():
    for what, path in (("the kept run", KEPT), ("the tables of exits_from_holds", TABLES), ("the stored rows", ROWS)):
        if not path.is_dir():
            pytest.skip(f"{what} is not on this machine: {path}")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    need_the_real_things()
    out = tmp_path_factory.mktemp("quote") / "out"
    before = listing(KEPT), listing(ROWS), listing(TABLES)
    done = run_program(TABLES, KEPT, ROWS, out)
    assert done.returncode == 0, done.stderr
    return {"out": out, "before": before, "after": (listing(KEPT), listing(ROWS), listing(TABLES)),
            "one": dicts(out / "exits-at-the-quote-by-trade.csv"),
            "two": dicts(out / "exits-at-the-quote-by-trade-and-piece.csv"),
            "three": dicts(out / "exits-at-the-quote-moments.csv"),
            "receipt": json.loads((out / "EXITS-AT-THE-QUOTE.json").read_text(encoding="utf-8"))}


@pytest.fixture(scope="module")
def walked(made):
    """The second method: {position: (received ns, bid steps, ask steps)} for every tick any of the three tables names."""
    wanted = set()
    for line in made["one"]:
        wanted |= {line[s + "_position"] for s in ("first_hold_call", "last_hold_call", "first_close")}
    wanted |= {line["first_close_position"] for line in made["two"] + made["three"]}
    wanted = {int(p) for p in wanted if p != ""}
    found, bid, ask = {}, None, None
    for position, (ns, b, a) in tape.rows_for_calculations(ROWS, DAY, ["received_time_ns", "best_bid", "best_ask"]):
        if b is not None and b == b:
            bid = b
        if a is not None and a == a:
            ask = a
        if position in wanted:
            found[position] = (ns, str(round(bid / 10**9 * 1000)), str(round(ask / 10**9 * 1000)))
    assert set(found) == wanted
    return found


def test_the_quote_at_every_tick_named(made, walked):
    for line in made["one"]:
        for stem, at in (("first_hold_call", "first_hold_call"), ("last_hold_call", "last_hold_call"),
                         ("first_close", "first_close")):
            got = line["bid_steps_at_the_" + at], line["ask_steps_at_the_" + at]
            position = line[stem + "_position"]
            if position == "":
                assert got == ("", "")
            else:
                ns, bid, ask = walked[int(position)]
                assert line[stem + "_received_ns"] == str(ns) and got == (bid, ask), (line["trade_id"], stem)
    for line in made["two"]:
        got = line["bid_steps_at_the_first_close"], line["ask_steps_at_the_first_close"]
        if line["first_close_position"] == "":
            assert got == ("", "")
        else:
            ns, bid, ask = walked[int(line["first_close_position"])]
            assert line["first_close_received_ns"] == str(ns) and got == (bid, ask), (line["trade_id"], line["piece"])
    for line in made["three"]:
        ns, bid, ask = walked[int(line["first_close_position"])]
        assert (line["first_close_received_ns"], line["bid_steps"], line["ask_steps"]) == (str(ns), bid, ask)


def moved(side, earlier, later):
    if earlier == "" or later == "":
        return ""
    return str(int(later) - int(earlier) if side == "buy" else int(earlier) - int(later))


def test_every_change_and_every_flag_counted_again(made):
    trade = {line["trade_id"]: line for line in made["one"]}
    for line in made["one"]:
        for way in ("bid", "ask"):
            first = line[way + "_steps_at_the_first_hold_call"]
            assert line[way + "_change_first_hold_call_to_first_close"] == moved(
                line["side"], first, line[way + "_steps_at_the_first_close"])
            assert line[way + "_change_first_hold_call_to_last_hold_call"] == moved(
                line["side"], first, line[way + "_steps_at_the_last_hold_call"])
    for line in made["two"]:
        t = trade[line["trade_id"]]
        assert (line["side"], line["closed_by"], line["parent_start"]) == (t["side"], t["closed_by"], t["parent_start"])
        for way in ("bid", "ask"):
            close = line[way + "_steps_at_the_first_close"]
            assert line[way + "_change_first_hold_call_to_first_close"] == moved(
                line["side"], t[way + "_steps_at_the_first_hold_call"], close)
            assert line[way + "_change_first_close_to_last_hold_call"] == moved(
                line["side"], close, t[way + "_steps_at_the_last_hold_call"])
        flags = line["said_close_on_every_call_from_its_first"], line["first_close_is_the_trades_last_hold_call"]
        if line["first_close_position"] == "":
            assert flags == ("", "")
        else:
            left = int(line["hold_calls"]) - int(line["first_close_hold_calls_before"]) - int(line["said_close"])
            assert flags == ("true" if left == 0 else "false",
                             "true" if line["first_close_position"] == t["last_hold_call_position"] else "false")


def test_the_first_runs_columns_stand_unchanged_and_every_line(made):
    for name, mine, lines in (("exits-first-close-by-trade.csv", "exits-at-the-quote-by-trade.csv", 845),
                              ("exits-first-close-by-trade-and-piece.csv",
                               "exits-at-the-quote-by-trade-and-piece.csv", 49010)):
        theirs, ours = read(TABLES / name), read(made["out"] / mine)
        assert len(theirs) == len(ours) == lines + 1
        width = len(theirs[0])
        assert [line[:width] for line in ours] == theirs
    kept = {r["trade_id"]: r for r in dicts(KEPT / "readings-s41" / "order-trades-each-its-own.csv")}
    for line in made["one"]:
        r = kept[line["trade_id"]]
        assert (line["side"], line["closed_by"], line["opening_fill_received_ns"]) == (
            r["side"], r["closed_by"], r["opening_fill_received"])
        assert line["parent_start"] == line["trade_id"].partition("/")[0]
        d = int(line["first_hold_call_received_ns"]) - int(r["opening_fill_received"])
        sign, d = ("-", -d) if d < 0 else ("", d)
        assert line["seconds_from_the_opening_fill_to_the_first_hold_call"] == "%s%d.%09d" % (sign, *divmod(d, 10**9))


def test_every_moment_once_beside_its_trades(made):
    again = {}
    for line in made["two"]:
        if line["first_close_position"] != "":
            again.setdefault((line["piece"], line["side"], line["first_close_position"]), []).append(line)
    assert len(made["three"]) == len(again)
    seen, summed = set(), {}
    for m in made["three"]:
        key = m["piece"], m["side"], m["first_close_position"]
        assert key not in seen
        seen.add(key)
        ids = [line["trade_id"] for line in again[key]]
        assert m["trade_ids"].split(";") == ids
        assert int(m["trades"]) == len(ids)
        assert int(m["distinct_parent_starts"]) == len({i.partition("/")[0] for i in ids})
        summed[m["piece"]] = summed.get(m["piece"], 0) + int(m["trades"])
    for piece in {line["piece"] for line in made["two"]}:
        assert summed.get(piece, 0) == sum(1 for line in made["two"]
                                           if line["piece"] == piece and line["first_close_position"] != "")


def test_the_receipts_counts_counted_again(made):
    receipt, counts, ticks = made["receipt"], {}, {}

    def one_more(table, key):
        table[key] = table.get(key, 0) + 1

    last_call = {line["trade_id"]: line["last_hold_call_position"] for line in made["one"]}
    for line in made["two"]:
        name = line["piece"]
        c = counts.setdefault(name, {"said": 0, "alone": 0, "others": 0, "on": 0, "silent": 0, "last": 0, "unread": {},
                                     "bid": {"buy": {}, "sell": {}}, "ask": {"buy": {}, "sell": {}},
                                     "moments": {"buy": set(), "sell": set()}})
        ticks.setdefault(name, set())
        if line["said_no_reading"] == line["hold_calls"]:
            one_more(c["unread"], line["first_no_reading_reason"])
        if line["first_close_position"] == "":
            continue
        ticks[name].add((line["trade_id"], line["first_close_position"]))
        c["said"] += 1
        c["moments"][line["side"]].add(line["first_close_position"])
        if line["first_close_position"] == last_call[line["trade_id"]]:
            c["last"] += 1
        else:
            c["on" if line["said_close_on_every_call_from_its_first"] == "true" else "silent"] += 1
        for way in ("bid", "ask"):
            one_more(c[way][line["side"]], line[way + "_change_first_hold_call_to_first_close"])
    for line in made["one"]:
        if line["first_close_pieces"]:
            closers = json.loads(line["first_close_pieces"])
            for name in closers:
                counts[name]["alone" if closers == [name] else "others"] += 1

    assert list(receipt["by_piece_name"]) == list(counts)
    for name, c in counts.items():
        told = receipt["by_piece_name"][name]
        assert list(told.items()) == [
            ("trades_it_ever_said_close_on", c["said"]),
            ("distinct_moments", {s: len(c["moments"][s]) for s in ("buy", "sell")}),
            ("trades_it_was_the_earliest_to_say_close_on_alone", c["alone"]),
            ("trades_it_was_the_earliest_to_say_close_on_with_others", c["others"]),
            ("trades_on_which_every_call_was_no_reading_by_the_words_of_the_first_reason", c["unread"]),
            ("trades_it_went_on_saying_close_from_its_first_close", c["on"]),
            ("trades_it_fell_silent_again", c["silent"]),
            ("trades_its_first_close_was_the_trades_last_hold_call", c["last"]),
            ("trades_by_the_bids_change_from_first_hold_call_to_first_close", c["bid"]),
            ("trades_by_the_asks_change_from_first_hold_call_to_first_close", c["ask"])], name
        assert (told["trades_it_went_on_saying_close_from_its_first_close"] + told["trades_it_fell_silent_again"]
                + told["trades_its_first_close_was_the_trades_last_hold_call"]
                == told["trades_it_ever_said_close_on"]), name
    assert receipt["pieces_that_never_said_close"]["names"] == [n for n in counts if not ticks[n]]
    names = list(counts)
    pairs = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            either = ticks[a] | ticks[b]
            if either and ticks[a] & ticks[b] == either:
                pairs.append({"names": [a, b], "trades": len(either)})
    assert receipt["one_reading_under_two_names"] == pairs
    assert receipt["trades"] == len(made["one"]) and receipt["run"] == KEPT.name
    for name, told in receipt["tables_written"].items():
        data = (made["out"] / name).read_bytes()
        assert told == {"sha256": hashlib.sha256(data).hexdigest(), "lines": data.count(b"\n")}
    for name, told in receipt["tables_read"].items():
        data = (KEPT / "readings-s41" / name if name.startswith("order-") else TABLES / name).read_bytes()
        assert told == {"sha256": hashlib.sha256(data).hexdigest(), "lines": data.count(b"\n")}


def test_rule_close_and_the_trades_own_rule_close_counted_again(made):
    """From the first run's own two tables, trade by trade (the program counts from the table it writes)."""
    close = {(line["trade_id"], line["piece"]): line["first_close_position"]
             for line in dicts(TABLES / "exits-first-close-by-trade-and-piece.csv")}
    either = same = differ = 0
    without = {}
    for t in dicts(TABLES / "exits-first-close-by-trade.csv"):
        own = (t["trade_id"], "rule_" + t["rule"] + "_close (exit)")
        if own not in close:
            without[t["rule"]] = without.get(t["rule"], 0) + 1
        a, b = close[(t["trade_id"], "rule_close")], close.get(own, "")
        if a or b:
            either += 1
            same += a == b
            differ += a != b
    assert made["receipt"]["rule_close_and_the_trades_own_rule_close"] == {
        "trades_where_either_has_a_first_close": either,
        "trades_where_both_have_one_at_the_same_tick": same,
        "trades_where_the_ticks_differ_or_only_one_has_one": differ,
        "rules_with_no_such_piece_of_their_own_and_their_trades": without}


def header_only(folder, trade_day):
    folder.mkdir()
    (folder / "start.json").write_text(json.dumps({"trade_day": trade_day}), encoding="utf-8")
    return folder


def test_the_test_day_is_refused_before_anything_else_is_opened(tmp_path):
    run = header_only(tmp_path / "run", "2023-10-18")
    done = run_program(tmp_path / "no-tables", run, tmp_path / "no-rows", tmp_path / "out")
    assert done.returncode != 0
    assert "trade day 2023-10-18 is the test" in done.stderr
    assert "FileNotFoundError" not in done.stderr
    assert not (tmp_path / "out").exists()


def test_nothing_is_written_into_the_run_folder_or_the_daily_files(made):
    assert made["before"] == made["after"]


def test_an_out_folder_inside_the_run_folder_or_the_daily_files_is_refused(tmp_path):
    run = header_only(tmp_path / "run", "2023-10-02")
    rows = tmp_path / "rows"
    rows.mkdir()
    for out, words in ((run, "inside the run's folder"), (run / "out", "inside the run's folder"),
                       (rows, "inside the daily files"), (rows / "out", "inside the daily files")):
        done = run_program(tmp_path / "no-tables", run, rows, out)
        assert done.returncode != 0
        assert words in done.stderr
    assert [p.name for p in run.iterdir()] == ["start.json"]
    assert list(rows.iterdir()) == []
