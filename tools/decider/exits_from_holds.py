"""THE EXITS FROM THE KEPT JOURNAL (job EXIT, PT-02): from a kept run's hold calls, for every order's trade and every exit
piece, the first tick at which the piece said close; each trade its own, each exit its own.

    python3 -m tools.decider.exits_from_holds --run <a kept run's folder> --out <a folder outside it>

The run's trade day is read from the key `trade_day` of its `start.json` and the test's trade day is refused before anything
else of the run is opened. The hold calls (`holds.jsonl.gz`, whole or in its parts) are read in ONE streamed pass, never
unpacked onto the disk, and the sha256 of the packed bytes is held against FILES.json: where they differ nothing is written.
Plain counts only; nothing here is a price. PROVISIONAL AND GROSS.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import time
from pathlib import Path

from tools.decider.feed_rows import refuse_the_test_day

HOLDS = "holds.jsonl.gz"
BY_TRADE = "exits-first-close-by-trade.csv"
BY_TRADE_AND_PIECE = "exits-first-close-by-trade-and-piece.csv"
RECEIPT = "EXITS-FROM-HOLDS.json"
SAYS = ("close", "stay", "no reading")

TRADE_COLUMNS = ("trade_id", "rule", "first_hold_call_position", "first_hold_call_received_ns", "last_hold_call_position",
                 "last_hold_call_received_ns", "hold_calls", "first_close_position", "first_close_received_ns",
                 "first_close_hold_calls_before", "first_close_seconds_from_first_hold_call", "first_close_pieces")
PIECE_COLUMNS = ("trade_id", "rule", "piece", "hold_calls", "said_close", "said_stay", "said_no_reading", "no_item",
                 "first_close_position", "first_close_received_ns", "first_close_hold_calls_before",
                 "first_close_seconds_from_first_hold_call", "first_close_reason", "first_close_reading",
                 "first_no_reading_reason")


class Packed(io.RawIOBase):
    """The packed bytes of one file or of its parts in order, with the sha256 of every byte that is read."""

    def __init__(self, paths):
        self.left = list(paths)
        self.open = None
        self.sha = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        while True:
            if self.open is None:
                if not self.left:
                    return 0
                self.open = open(self.left.pop(0), "rb")
            n = self.open.readinto(buffer)
            if n:
                self.sha.update(memoryview(buffer)[:n])
                return n
            self.open.close()
            self.open = None


def seconds_after(ns: int, first_ns: int) -> str:
    """The whole nanoseconds between two ticks written as seconds, exactly."""
    d = ns - first_ns
    return f"{'-' if d < 0 else ''}{abs(d) // 10**9}.{abs(d) % 10**9:09d}"


def as_text(value):
    """A stored text stays word for word; anything else is written as its JSON."""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def hold_call_paths(run: Path):
    if (run / HOLDS).is_file():
        return [run / HOLDS]
    paths = sorted(run.glob(HOLDS + ".part*"))
    if not paths:
        raise SystemExit(f"refused: no {HOLDS} and no parts of it in {run}")
    return paths


def read_hold_calls(run: Path):
    """One pass: (the trades in the order first seen, the piece names in the order first seen, rows, sha256)."""
    packed = Packed(hold_call_paths(run))
    trades, names, rows = {}, {}, 0
    with gzip.GzipFile(fileobj=io.BufferedReader(packed, 1 << 20)) as unpacked:
        for line in io.BufferedReader(unpacked, 1 << 20):
            row = json.loads(line)
            rows += 1
            tid, position, received = row["trade_id"], row["position"], row["received"]
            trade = trades.get(tid)
            if trade is None:
                trade = trades[tid] = {"rule": row["rule"], "first": (position, received), "last": None, "calls": 0,
                                       "close": None, "pieces": {}}
            elif row["rule"] != trade["rule"] or position <= trade["last"][0] or received < trade["last"][1]:
                raise SystemExit(f"failed: row {rows}: trade {tid} changes its rule or its rows are not in tick order")
            before = trade["calls"]
            seen, closed = set(), []
            for item in row["entries"]:
                name, says = item["name"], item["says"]
                if says not in SAYS or name in seen:
                    raise SystemExit(f"failed: row {rows}: piece {name!r} stands twice or says {says!r}")
                seen.add(name)
                names.setdefault(name, None)
                piece = trade["pieces"].get(name)
                if piece is None:
                    piece = trade["pieces"][name] = {"close": 0, "stay": 0, "no reading": 0, "first_close": None,
                                                     "first_no_reading_reason": None}
                piece[says] += 1
                if says == "close":
                    closed.append(name)
                    if piece["first_close"] is None:
                        piece["first_close"] = (position, received, before, as_text(item["reason"]),
                                                as_text(item["reading"]))
                elif says == "no reading" and piece["first_no_reading_reason"] is None:
                    piece["first_no_reading_reason"] = as_text(item["reason"])
            if closed and trade["close"] is None:
                trade["close"] = (position, received, before, closed)
            trade["last"] = (position, received)
            trade["calls"] += 1
    return trades, list(names), rows, packed.sha.hexdigest()


def tables(trades, names):
    """The two tables and, for each piece name, its own counts."""
    by_trade, by_piece = [], []
    counts = {n: {"trades_it_ever_said_close_on": 0, "trades_it_was_never_read_on": 0,
                  "trades_it_was_the_earliest_to_say_close_on": 0} for n in names}
    for tid, t in trades.items():
        first_ns = t["first"][1]
        line = [tid, t["rule"], *t["first"], *t["last"], t["calls"]]
        if t["close"] is None:
            line += ["", "", "", "", ""]
        else:
            position, received, before, closed = t["close"]
            line += [position, received, before, seconds_after(received, first_ns), json.dumps(closed, ensure_ascii=False)]
            for name in closed:
                counts[name]["trades_it_was_the_earliest_to_say_close_on"] += 1
        by_trade.append(line)
        for name in names:
            p = t["pieces"].get(name, {"close": 0, "stay": 0, "no reading": 0, "first_close": None,
                                       "first_no_reading_reason": None})
            line = [tid, t["rule"], name, t["calls"], p["close"], p["stay"], p["no reading"],
                    t["calls"] - p["close"] - p["stay"] - p["no reading"]]
            if p["first_close"] is None:
                line += ["", "", "", "", "", ""]
            else:
                position, received, before, reason, reading = p["first_close"]
                line += [position, received, before, seconds_after(received, first_ns), reason, reading]
                counts[name]["trades_it_ever_said_close_on"] += 1
            line.append(p["first_no_reading_reason"] or "")
            if p["close"] + p["stay"] == 0:
                counts[name]["trades_it_was_never_read_on"] += 1
            by_piece.append(line)
    return by_trade, by_piece, counts


def write_csv(path: Path, columns, lines):
    with open(path, "x", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(columns)
        w.writerows(lines)
    data = path.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "lines": data.count(b"\n")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    run, out = args.run.resolve(), args.out.resolve()
    if out == run or run in out.parents:
        raise SystemExit(f"refused: --out {out} is inside the run's folder: a kept run is never written into")
    trade_day = json.loads((run / "start.json").read_text(encoding="utf-8")).get("trade_day")
    refuse_the_test_day(trade_day)
    for name in (BY_TRADE, BY_TRADE_AND_PIECE, RECEIPT):
        if (out / name).exists():
            raise SystemExit(f"refused: {out / name} is already there: an output is never rewritten")

    kept = {f["file"]: f["sha256"] for f in json.loads((run / "FILES.json").read_text(encoding="utf-8"))["files"]}
    started = time.monotonic()
    trades, names, rows, sha = read_hold_calls(run)
    seconds = time.monotonic() - started
    if sha != kept[HOLDS]:
        raise SystemExit(f"failed: the sha256 of {HOLDS} as read is {sha}, FILES.json says {kept[HOLDS]}: nothing written")

    by_trade, by_piece, counts = tables(trades, names)
    out.mkdir(parents=True, exist_ok=True)
    outputs = {BY_TRADE: write_csv(out / BY_TRADE, TRADE_COLUMNS, by_trade),
               BY_TRADE_AND_PIECE: write_csv(out / BY_TRADE_AND_PIECE, PIECE_COLUMNS, by_piece)}
    receipt = {"run": run.name, "trade_day": trade_day, "standing": "PROVISIONAL AND GROSS", "note": "nothing here is a price",
               "hold_calls_sha256": sha, "rows": rows, "trades": len(trades), "piece_names": names,
               "by_piece_name": counts, "seconds_of_the_pass": round(seconds, 1), "outputs": outputs}
    with open(out / RECEIPT, "x", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"rows {rows}, trades {len(trades)}, piece names {len(names)}, sha256 {sha}; written to {out}")


if __name__ == "__main__":
    main()
