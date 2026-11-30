"""THE SEAT PROOF (tickets 48, 50, run 469, P3b): trade day A's rows carried through the platform's own book to trade day B's first
stored place, then laid against B's first book picture, order by order.

The row feed walks A's stored rows from A's first place (0 for the week's first trade day) through `paper_platform.feed.MboTape` to
B's first stored place INCLUSIVE (B's first picture stands after that row's own message, proved in
tests/agent_program/test_row_feed_seat.py). The carried book is then compared with B's picture, one order at a time:
  same            : in both, with the same side, price, size and place in line
  different       : in both, and at least one of those four differs (each is listed with both values)
  only_carried    : in the carried book and not in the picture (listed)
  only_picture    : in the picture and not in the carried book (listed)
and, of the orders that are the same, how many have a different first-entered exchange time (a count; none is adjusted).
Every order is recorded individually where it is not the same. Nothing is averaged, pooled or dropped. The output goes to the folder
given by --out (a markets-data checkout); the program prints the file's bytes and sha256 for the MANIFEST.json entry.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from tools.decider import row_feed as rf


def carried_orders(book) -> dict:
    """order id -> (side, price, size, place in line, first-entered exchange time) of every resting order of the platform's book."""
    out = {}
    for side in (b"B", b"A"):
        for price, line in book.sides[side].lines.items():
            for place, order in enumerate(line.orders.values()):
                out[order.id] = (side.decode(), price, order.size, place, order.entered_event)
    return out


def compare_book_to_picture(book, picture: list) -> dict:
    ours = carried_orders(book)
    theirs = {r["order_number"]: (r["side"], r["price"], r["size"], r["place_in_line"], r["first_entered_exchange_time_ns"]) for r in picture}
    if len(theirs) != len(picture):
        raise ValueError("the picture names an order twice")
    fields = ("side", "price", "size", "place_in_line")
    same, different, entered_differs = 0, [], 0
    for oid in sorted(ours.keys() & theirs.keys()):
        if ours[oid][:4] == theirs[oid][:4]:
            same += 1
            entered_differs += ours[oid][4] != theirs[oid][4]
        else:
            different.append(dict(order_number=oid, carried=dict(zip(fields, ours[oid][:4])), picture=dict(zip(fields, theirs[oid][:4]))))
    only_carried = [dict(order_number=o, **dict(zip(fields, ours[o][:4]))) for o in sorted(ours.keys() - theirs.keys())]
    only_picture = [dict(order_number=o, **dict(zip(fields, theirs[o][:4]))) for o in sorted(theirs.keys() - ours.keys())]
    return dict(orders_carried=len(ours), orders_in_picture=len(theirs), same=same, different=len(different),
                only_carried=len(only_carried), only_picture=len(only_picture),
                of_the_same_the_first_entered_exchange_time_differs=entered_differs,
                different_orders=different, only_carried_orders=only_carried, only_picture_orders=only_picture)


def prove(rows_a, day_a: dt.date, rows_b, day_b: dt.date, platform_dir, instrument_id: int) -> dict:
    place = rf.first_place(rows_b, day_b)
    picture = rf.first_picture(rows_b, day_b, place)
    feed = rf.RowFeed(rows_a, day_a, platform_dir, instrument_id, to_place=place + 1)
    for _ in feed.pairs():
        pass
    last = feed.last_row["position_on_tape"] if feed.last_row else None
    if last != place:
        raise ValueError(f"trade day {day_a}'s rows end at place {last}, not at trade day {day_b}'s first place {place}")
    result = compare_book_to_picture(feed.stream.book, picture)
    return dict(what="trade day A's rows carried through the platform's book to trade day B's first stored place (inclusive), against B's first book picture",
                trade_day_a=day_a.isoformat(), trade_day_b=day_b.isoformat(), carried_through_place=place, rows_carried=feed.rows_fed,
                first_stored_place_of_a=rf.first_place(rows_a, day_a), **result)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("day_a")
    ap.add_argument("day_b")
    ap.add_argument("--rows-a", required=True)
    ap.add_argument("--rows-b", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--out", required=True, help="a folder of a markets-data checkout")
    ap.add_argument("--plan", default="ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json")
    a = ap.parse_args(argv)
    day_a, day_b = dt.date.fromisoformat(a.day_a), dt.date.fromisoformat(a.day_b)
    iid = rf.instrument_id_of(Path(a.platform) / "paper_platform" / "execution_plans" / a.plan)
    result = prove(a.rows_a, day_a, a.rows_b, day_b, a.platform, iid)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"CALC-seat_proof-{day_a:%Y%m%d}-into-{day_b:%Y%m%d}.json"
    if path.exists():
        raise FileExistsError(f"{path} exists: a kept output is never rewritten in place")
    path.write_text(json.dumps(result, indent=1))
    raw = path.read_bytes()
    print(json.dumps({k: result[k] for k in ("carried_through_place", "rows_carried", "orders_carried", "orders_in_picture", "same", "different",
                                              "only_carried", "only_picture", "of_the_same_the_first_entered_exchange_time_differs")}, indent=1))
    print(json.dumps(dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                          source="tools/decider/seat_proof.py (run 469)")))


if __name__ == "__main__":
    main()
