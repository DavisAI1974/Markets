"""For the checks alone: every stored row of a trade day's files in tape order, each said to pass the rows gate or not,
and the book picture of the first stored row. The package opens nothing; the check reads and hands in."""
import numpy as np
import pyarrow.parquet as pq

from root import tape


def all_rows(folder, trade_day, columns):
    """(passed by the rows gate, row) for every stored row, in tape order."""
    columns = list(columns)
    gate = (p for p, _ in tape.rows_for_calculations(folder, trade_day, []))
    wanted = next(gate, None)
    for path in tape.stored_row_files(folder, trade_day):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=20000, columns=columns):
            for values in zip(*(batch.column(c).to_pylist() for c in columns)):
                row = dict(zip(columns, values))
                gated = row["position_on_tape"] == wanted
                if gated:
                    wanted = next(gate, None)
                yield gated, row
    assert wanted is None, "the rows gate passed a row the stored rows did not give"


def first_row(folder, trade_day) -> dict:
    stream = all_rows(folder, trade_day, ["position_on_tape", "action"])
    _, row = next(stream)
    stream.close()
    return row


def seated(folder, day: str, trade_day):
    """The orders (side, price, size) of the picture of the first stored row; None where that row clears the book."""
    row = first_row(folder, trade_day)
    if row["action"] == "R":
        return None
    out = []
    for path in sorted(folder.glob(f"book-pictures-{day}-part*.parquet")):
        t = pq.read_table(path, columns=["picture_position", "why", "side", "price", "size"])
        at = t.column("picture_position").to_numpy()
        pick = np.flatnonzero((at == row["position_on_tape"])
                              & (np.array(t.column("why").to_pylist(), object) == "first written row"))
        if len(pick):
            side, price, size = (t.column(c).to_pylist() for c in ("side", "price", "size"))
            out += [(side[k], price[k], size[k]) for k in pick.tolist()]
    assert out, "no picture of the first written row"
    return out
