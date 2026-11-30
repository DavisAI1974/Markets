"""THE SEAT AGAINST THE TRADE DAY'S OWN PICTURES (tickets 48, 50, run 469, P5): for a SEATED trade day alone, the feed's book carried
through the trade day's own rows and laid, at the place of every stored book picture, against that picture order by order.

Each trade day's `book-pictures-<day>-partNNN.parquet` holds the whole book at the first written row, at every trade message
(`why = 'trade'`) and at the last written row. root/store.py writes each picture AFTER the row's own message is applied, so the platform's
book after the row at the picture's place is the thing compared. A picture is the same when its orders, in book order (bids from the best
down, asks from the best up, each line front first), are the same orders with the same side, price and size: that equality holds the
place in line of every order. A picture that differs is compared order by order (side, price, size, place in line).

It notices a seat wrong in line order or in a deeper size, which the receipt's best bid and best ask count cannot (rules_say.py).
Reported: pictures compared, same, different, every differing picture's place with its counts, and the first differing picture with
its differing orders listed. Nothing is averaged, pooled, skipped or adjusted. For a trade day that begins at place 0 the program
refuses (the seat is the exchange's own clear there). The output goes to --out (a markets-data checkout), never rewritten in place.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from tools.decider import row_feed as rf
from tools.decider import seat_proof as sp

PICTURE_COLUMNS = ("picture_position", "why", "side", "price", "place_in_line", "order_number", "size",
                   "first_entered_exchange_time_ns")


def picture_groups(rows_folder, trade_day: dt.date, to_place=None):
    """Every stored picture in file order, as (place, why, {column: list}); one picture is read whole across part files.
    Stops at the first picture whose place is `to_place` or later."""
    import pyarrow.parquet as pq
    files = sorted(Path(rows_folder).glob(f"book-pictures-{trade_day:%Y%m%d}-part*.parquet"))
    if not files:
        raise FileNotFoundError(f"no stored book pictures of trade day {trade_day} in {rows_folder}")
    key, held = None, None
    for path in files:
        for batch in pq.ParquetFile(path).iter_batches(batch_size=rf.BATCH, columns=list(PICTURE_COLUMNS)):
            data = batch.to_pydict()
            for i in range(batch.num_rows):
                k = (data["picture_position"][i], data["why"][i])
                if k != key:
                    if held is not None:
                        yield key[0], key[1], held
                    if to_place is not None and k[0] >= to_place:
                        return
                    key, held = k, {c: [] for c in PICTURE_COLUMNS}
                for c in PICTURE_COLUMNS:
                    held[c].append(data[c][i])
    if held is not None:
        yield key[0], key[1], held


def book_sequence(book) -> list:
    """The platform's book in the picture's own order: (side, price, order id, size)."""
    out = []
    for side, prices in ((b"B", reversed(book.sides[b"B"].prices)), (b"A", book.sides[b"A"].prices)):
        for price in prices:
            out.extend((side.decode(), price, o.id, o.size) for o in book.sides[side].lines[price].orders.values())
    return out


def prove(rows_folder, trade_day: dt.date, platform_dir, instrument_id: int, to_place=None) -> dict:
    first = rf.first_place(rows_folder, trade_day)
    if first == 0:
        raise ValueError(f"trade day {trade_day} begins at place 0: its book is the exchange's own clear, not a seat; nothing to prove here")
    feed = rf.RowFeed(rows_folder, trade_day, platform_dir, instrument_id, to_place=to_place)
    groups = picture_groups(rows_folder, trade_day, to_place)
    pending = next(groups, None)
    compared, same, different_pictures, first_different, last_place = 0, 0, [], None, None
    for row, message in feed.pairs():
        last_place = row[rf.POSITION]
        while pending is not None and pending[0] < last_place:
            raise ValueError(f"picture at place {pending[0]} ({pending[1]}) has no row of that place in the walk")
        while pending is not None and pending[0] == last_place:
            place, why, cols = pending
            compared += 1
            theirs = list(zip(cols["side"], cols["price"], cols["order_number"], cols["size"]))
            if book_sequence(feed.stream.book) == theirs:
                same += 1
            else:
                picture = [{c: cols[c][i] for c in PICTURE_COLUMNS} for i in range(len(theirs))]
                detail = sp.compare_book_to_picture(feed.stream.book, picture)
                different_pictures.append(dict(place=place, why=why, same=detail["same"], different=detail["different"],
                                               only_carried=detail["only_carried"], only_picture=detail["only_picture"]))
                if first_different is None:
                    first_different = dict(place=place, why=why, **detail)
            pending = next(groups, None)
    if to_place is None and pending is not None:
        raise ValueError(f"pictures remain from place {pending[0]} after the last row")
    return dict(what="the seated book carried through the trade day's own rows, laid against every stored book picture at its place",
                trade_day=trade_day.isoformat(), first_stored_place=first, seated_orders=feed.seat_orders, last_place_walked=last_place,
                rows_walked=feed.rows_fed, stopped_before_place=to_place, pictures_compared=compared, pictures_the_same=same,
                pictures_different=len(different_pictures), differing_pictures=different_pictures, first_differing_picture=first_different)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trade_day", help="YYYY-MM-DD")
    ap.add_argument("--rows", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--out", required=True, help="a folder of a markets-data checkout")
    ap.add_argument("--plan", default="ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json")
    ap.add_argument("--to-place", type=int, default=None)
    a = ap.parse_args(argv)
    day = dt.date.fromisoformat(a.trade_day)
    iid = rf.instrument_id_of(Path(a.platform) / "paper_platform" / "execution_plans" / a.plan)
    result = prove(a.rows, day, a.platform, iid, a.to_place)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"CALC-seat_pictures-{day:%Y%m%d}.json"
    if path.exists():
        raise FileExistsError(f"{path} exists: a kept output is never rewritten in place")
    path.write_text(json.dumps(result, indent=1))
    raw = path.read_bytes()
    print(json.dumps({k: result[k] for k in ("trade_day", "rows_walked", "pictures_compared", "pictures_the_same", "pictures_different")}, indent=1))
    print(json.dumps(dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), source="tools/decider/seat_pictures.py (run 469)")))


if __name__ == "__main__":
    main()
