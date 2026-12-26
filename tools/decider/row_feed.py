"""THE ROW FEED (tickets 40, 41, 05): the trade day's stored rows as the platform's own source of messages.

A session (paper_platform/session.py, `source=`) takes one message at a time from this feed in the place of the tape's feed.
The feed reads the stored row files IN PLACE ORDER FROM PLACE 0 and not through the rows gate: the rows before the trade day
(the exchange's Sunday start-up, the 5 pm to 6 pm stretch) seat the order book, which is the one use the standing rule allows for
rows outside the trade day (the main session's word, 2026-11-29). The rules and the deciders are given only the places the rows
gate passes; `gate_places` and `RowFeed.rules_saw_gate_places` prove it.

From each row it makes the plain fields `paper_platform.feed.MboTape.apply` takes from a tape record (the action and the side as
bytes, the price in the exchange's own units, the instrument id from the execution plan: no stored column holds it) and hands
them to `MboTape.apply` as it stands, so the message, the platform's order book, `entered_levels` and everything after are the
platform's own code. Places must run without a gap (a gap raises PlaceGap); nothing is skipped, cut or adjusted.

A TRADE DAY THAT IS NOT THE WEEK'S FIRST (tickets 48, 50, run 469): its daily files begin where the week has got to, not at place 0.
The book is then seated from the trade day's own first book picture (`book-pictures-<day>-part000.parquet`, the picture
`why = 'first written row'`, which root/store.py writes AFTER the first stored row's own message is applied: proved by the first row
of 2023-10-03, a cancel of an order the picture does not hold). Every order of the picture is added to the platform's own book with
`Book.apply`, in book order, with its first-entered times; the places are proved to run without a gap from the first stored place; and
the first stored row is handed on as a message whose book change is already inside the seat (the platform's own `apply` with the
action `N`, which changes nothing, and the row's true action put back on the message). What a picture cannot seat: see `SEAT_CANNOT_HOLD`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import time
from pathlib import Path

from root import tape
from tools.decider.feed_rows import load_engine

POSITION, RECEIVED, EXCHANGE = "position_on_tape", "received_time_ns", "exchange_time_ns"
BOOK_COLUMNS = (POSITION, RECEIVED, EXCHANGE, "action", "side", "price", "size", "order_number", "flags", "sequence_number",
                "best_bid", "best_ask", "raw_file_fingerprint", "row_label")
BATCH = 8192
AT_FIRST_ROW = "first written row"       # root/store.py AT_FIRST_ROW: the picture each trade day's pictures open with
SEAT_CANNOT_HOLD = ("the place of an order's first entry and last placing before the first stored place (the seat gives them the "
                    "first stored place), how many steps an order had had, the part of an exchange event already done "
                    "(`filled_in_event`), and every running state of the rules, deciders and calculations that reads from before the "
                    "trade day's first row (see the receipt's `seat_cannot_hold`)")


class PlaceGap(ValueError):
    """The stored places do not run 0, 1, 2, ... without a gap."""


def instrument_id_of(plan_path) -> int:
    """The instrument id of the execution plan (`databento_instrument_id`): the source last time's run used."""
    return int(json.loads(Path(plan_path).read_text())["databento_instrument_id"])


def first_place(rows_folder, trade_day: dt.date) -> int:
    """The place of the first stored row of the trade day (0 on the week's first trade day)."""
    import pyarrow.parquet as pq
    path = tape.stored_row_files(rows_folder, trade_day)[0]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=1, columns=[POSITION]):
        return int(batch.to_pydict()[POSITION][0])
    raise ValueError(f"{path} holds no rows")


def stored_rows(rows_folder, trade_day: dt.date, to_ns=None, columns=BOOK_COLUMNS, to_place=None):
    """Every stored row in place order from the first stored place (0 on the week's first trade day), as a dict of `columns`, while
    its received nanosecond is before `to_ns` and its place is before `to_place`. The files are read in place (not through the
    gate); the places are proved to run without a gap from the first stored place."""
    import pyarrow.parquet as pq
    def rows():
        for path in tape.stored_row_files(rows_folder, trade_day):
            for batch in pq.ParquetFile(path).iter_batches(batch_size=BATCH, columns=list(columns)):
                data = batch.to_pydict()
                for i in range(batch.num_rows):
                    row = {c: data[c][i] for c in columns}
                    if (to_ns is not None and row[RECEIVED] >= to_ns) or (to_place is not None and row[POSITION] >= to_place):
                        return
                    yield row
    yield from proved_without_gap(rows(), first_place(rows_folder, trade_day))


def proved_without_gap(rows, first=0):
    expected = first
    for row in rows:
        if row[POSITION] != expected:
            raise PlaceGap(f"place {row[POSITION]} where place {expected} was due")
        expected += 1
        yield row


def first_picture(rows_folder, trade_day: dt.date, place: int) -> list:
    """Every order of the trade day's first book picture, in book order (bids from the best down, asks from the best up, each line
    front first), as the dicts of root/store.py PICTURE_COLUMNS. Refuses when the picture is not there or is not at `place`."""
    import pyarrow.parquet as pq
    path = Path(rows_folder) / f"book-pictures-{trade_day:%Y%m%d}-part000.parquet"
    if not path.exists():
        raise FileNotFoundError(f"no stored book picture {path.name} in {rows_folder}: a trade day that begins at place {place} cannot be seated")
    out = []
    for batch in pq.ParquetFile(path).iter_batches(batch_size=BATCH):
        data = batch.to_pydict()
        for i in range(batch.num_rows):
            if data["why"][i] != AT_FIRST_ROW:
                return _checked_picture(out, place, path)
            out.append({c: data[c][i] for c in data})
    return _checked_picture(out, place, path)


def _checked_picture(out, place, path):
    if not out or {r["picture_position"] for r in out} != {place}:
        raise ValueError(f"{path.name} does not open with the 'first written row' picture at place {place}")
    return out


def seat(stream, picture: list, place: int) -> int:
    """Seat the platform's own book (`stream.book`, a MboTape's) with every order of the picture, by the platform's own `Book.apply`
    (an add), in book order, with the order's first-entered times, then its took-place times. Returns the orders seated."""
    book = stream.book
    for r in picture:
        book.apply(b"A", r["side"].encode("ascii"), r["price"], r["size"], r["order_number"], 0, r["first_entered_exchange_time_ns"],
                   r["first_entered_received_time_ns"], 0, place, carried=bool(r["carried_over_weekend"]),
                   written=not r["entered_before_written_record"])
        order = book.orders[r["order_number"]]
        order.placed_event, order.placed_recv = r["took_place_exchange_time_ns"], r["took_place_received_time_ns"]
    if len(book.orders) != len(picture):
        raise ValueError(f"the picture holds {len(picture)} orders and the seated book {len(book.orders)}")
    book.last_sequence = None
    stream.position = stream.event_start = place
    return len(picture)


def gate_places(rows_folder, trade_day: dt.date, to_ns) -> list:
    """The places the rows gate passes with a received nanosecond before `to_ns` (what the rules and deciders may be handed)."""
    out = []
    for position, (received,) in tape.rows_for_calculations(rows_folder, trade_day, [RECEIVED]):
        if received >= to_ns:
            break
        out.append(position)
    return out


def fields_of(row: dict, instrument_id: int) -> dict:
    """The plain fields MboTape.apply takes: bytes for action and side, the exchange's units for price, the id from the plan."""
    return dict(ts_event=row[EXCHANGE], ts_recv=row[RECEIVED], action=row["action"].encode("ascii"),
                side=row["side"].encode("ascii"), price=row["price"], size=row["size"], order_id=row["order_number"],
                flags=row["flags"], sequence=row["sequence_number"], instrument_id=instrument_id)


class RowFeed:
    """The platform's `source`: `.sources` (what the journal's start row names as its inputs) and `.messages()`."""

    def __init__(self, rows_folder, trade_day: dt.date, platform_dir, instrument_id: int, *, to_ns=None, to_place=None):
        self.rows_folder, self.trade_day, self.instrument_id, self.to_ns = Path(rows_folder), trade_day, instrument_id, to_ns
        self.to_place = to_place
        self.seat_place = None             # the first stored place when the book was seated from the first picture, else None
        self.seat_orders = 0
        self.stream = None                 # the platform's MboTape of this walk
        load_engine(platform_dir)
        from paper_platform.feed import MboTape
        self._tape_class = MboTape
        files = tape.stored_row_files(rows_folder, trade_day)
        self.sources = [dict(rows_file=f.name, sha256=hashlib.sha256(f.read_bytes()).hexdigest(), reference="stored rows",
                             read="in place order from place 0, not through the rows gate (it seats the order book)")
                        for f in files]
        self.rows_fed = 0
        self.last_row = None
        self.last_apply_ns = 0
        self.rules_saw_gate_places = []     # the places whose message the platform marked in_session: what its rules read

    @property
    def book(self):
        """The platform's own book of this walk (`self.stream.book`, every level and order), None before the first row: the session's
        `_state_at` reads it as `feed.book`, behind its own guard (`_book_is_not_at`). Read only."""
        return None if self.stream is None else self.stream.book

    def pairs(self):
        """(row, message) for every stored row in place order from the first stored place (the book seated first where that is not 0)."""
        stream = self.stream = self._tape_class(self.trade_day, self.instrument_id)
        first = first_place(self.rows_folder, self.trade_day)
        if first != 0:
            self.seat_orders = seat(stream, first_picture(self.rows_folder, self.trade_day, first), first)
            self.seat_place = first
        for row in stored_rows(self.rows_folder, self.trade_day, self.to_ns, to_place=self.to_place):
            began = time.perf_counter_ns()
            fields = fields_of(row, self.instrument_id)
            seat_row = self.seat_place is not None and row[POSITION] == self.seat_place
            if seat_row:                   # its change is already inside the seat: the platform's own no-change action
                fields["action"] = b"N"
            message = stream.apply(fields, source_sha256=row["raw_file_fingerprint"], index=None, local_ns=time.time_ns())
            if seat_row:
                message["raw"]["action"] = row["action"]
                message["book_change_inside_the_seat"] = True
            self.last_apply_ns = time.perf_counter_ns() - began
            self.rows_fed += 1
            self.last_row = row
            if message["in_session"]:
                self.rules_saw_gate_places.append(row[POSITION])
            yield row, message

    def messages(self):
        for _, message in self.pairs():
            yield message


def book_check(feed: RowFeed) -> dict:
    """BOOK ONLY: after every row the platform's best bid and best offer against the row's stored best_bid and best_ask.
    EVERY difference is kept with its place; nothing is adjusted to make them agree."""
    differences, rows, last = [], 0, None
    for row, message in feed.pairs():
        rows += 1
        last = row[POSITION]
        for column, made in (("best_bid", message["best_bid"]), ("best_ask", message["best_ask"])):
            if row[column] != made:
                differences.append(dict(position=row[POSITION], column=column, stored=row[column], platform=made))
    return dict(rows=rows, last_place=last, differences_count=len(differences), differences=differences,
                first_ten_places=[d["position"] for d in differences][:10])
