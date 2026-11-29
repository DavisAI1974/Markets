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


class PlaceGap(ValueError):
    """The stored places do not run 0, 1, 2, ... without a gap."""


def instrument_id_of(plan_path) -> int:
    """The instrument id of the execution plan (`databento_instrument_id`): the source last time's run used."""
    return int(json.loads(Path(plan_path).read_text())["databento_instrument_id"])


def stored_rows(rows_folder, trade_day: dt.date, to_ns=None, columns=BOOK_COLUMNS):
    """Every stored row in place order from place 0, as a dict of `columns`, while its received nanosecond is before `to_ns`.
    The files are read in place (not through the gate); the places are proved to run without a gap."""
    import pyarrow.parquet as pq
    def rows():
        for path in tape.stored_row_files(rows_folder, trade_day):
            for batch in pq.ParquetFile(path).iter_batches(batch_size=BATCH, columns=list(columns)):
                data = batch.to_pydict()
                for i in range(batch.num_rows):
                    row = {c: data[c][i] for c in columns}
                    if to_ns is not None and row[RECEIVED] >= to_ns:
                        return
                    yield row
    yield from proved_without_gap(rows())


def proved_without_gap(rows):
    expected = 0
    for row in rows:
        if row[POSITION] != expected:
            raise PlaceGap(f"place {row[POSITION]} where place {expected} was due")
        expected += 1
        yield row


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

    def __init__(self, rows_folder, trade_day: dt.date, platform_dir, instrument_id: int, *, to_ns=None):
        self.rows_folder, self.trade_day, self.instrument_id, self.to_ns = Path(rows_folder), trade_day, instrument_id, to_ns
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

    def pairs(self):
        """(row, message) for every stored row in place order from place 0."""
        stream = self._tape_class(self.trade_day, self.instrument_id)
        for row in stored_rows(self.rows_folder, self.trade_day, self.to_ns):
            began = time.perf_counter_ns()
            message = stream.apply(fields_of(row, self.instrument_id), source_sha256=row["raw_file_fingerprint"], index=None,
                                   local_ns=time.time_ns())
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
