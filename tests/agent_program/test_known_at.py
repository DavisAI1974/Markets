"""Ticket 38, part E1: every column of every one of the 63 stored layers of trade day 2023-10-02 is in exactly one of the three
places (the packet at the moment, the afterwards layer, the program's own trades), read from the STORED FOOTERS of the record
branch root-rows-20231002 and the table in tools/kgraph/known_at.py. A column added to a stored layer fails the check until an
entry names it. Real records only: the footers are the branch's own; markets-data is only read.

Where the check needs a case the real record does not hold (a column no entry names, one that two entries name) it is the real
footer of a real layer with exactly one named thing changed, in the separated section at the foot, each with a `# change:`
comment."""

import csv
import gzip
import io
import json
import os
from pathlib import Path

import pytest

from tools.kgraph import known_at as ka
from tools.kgraph import signal_packet as sp

DAY = "2023-10-02"


@pytest.fixture(scope="module")
def footers():
    """{layer: [column names]} from each stored file of each layer, read by its kind (`_columns`)."""
    pq = pytest.importorskip("pyarrow.parquet")
    cands = [os.environ.get("MARKETS_PLANES_GIT"), str(Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data")) / ".git")]
    for c in cands:
        if c and Path(c).exists():
            src = sp.PlaneSource(c)
            commit = src.commit(DAY)
            if commit:
                break
    else:
        pytest.skip("no git dir holds the record branch root-rows-20231002 (set MARKETS_PLANES_GIT)")
    _, groups, _ = sp.plane_catalog(src, DAY)
    out = {}
    for key, paths in sorted(groups.items()):
        for p in paths:
            cols = _columns(src, commit, p, pq)
            if key in out:
                assert out[key] == cols, f"{key}: parts of one layer hold different columns"
            out[key] = cols
    return out


def _columns(src, commit, p, pq):
    """Every column of one stored file, read by the file's own kind (the daily files hold, beside the rows, the research's
    files under afterwards/: tables as CSV, a receipt as one JSON document, notes as text). A kind not named here is an error:
    no file is passed over. A text file (a READ-FIRST, a printout) has no columns: its layer is kept in the result with none,
    so it is still counted as a layer (`tools.kgraph.signal_packet.plane_layer` names such a file and does not read it)."""
    if p.endswith(".parquet"):
        return pq.ParquetFile(io.BytesIO(src.blob(commit, p))).schema_arrow.names
    if p.endswith(".jsonl.gz"):
        return sorted({k for l in gzip.decompress(src.blob(commit, p)).decode().splitlines() for k in json.loads(l)})
    if p.endswith((".csv", ".csv.gz")):
        raw = io.BytesIO(src.blob(commit, p))
        text = io.TextIOWrapper(gzip.GzipFile(fileobj=raw) if p.endswith(".gz") else raw, encoding="utf-8", newline="")
        head = next(csv.reader(text), [])                    # the header line only: some of these tables are very large
        assert head and len(head) == len(set(head)), f"{p}: no header line, or one that names a column twice"
        return head
    if p.endswith(".json.gz"):
        doc = json.loads(gzip.decompress(src.blob(commit, p)))
        assert isinstance(doc, dict), f"{p}: a JSON document that is not one object"
        return sorted(doc)
    if p.endswith(".txt"):
        return []
    raise AssertionError(f"{p}: a kind of file this check does not read")


# (in the packet, in the afterwards layer, the program's own) columns of each of the 63 layers: each figure is the count of that
# layer's footer columns the table puts in that place. Command (from the repository root, with MARKETS_PLANES_GIT set):
#   python3 -c "import io,gzip,json;from tools.kgraph import known_at as k,signal_packet as sp;import pyarrow.parquet as pq;
#   src=sp.PlaneSource(PLANES_GIT);c,g,o=sp.plane_catalog(src,'2023-10-02');
#   print({key:len(pq.ParquetFile(io.BytesIO(src.blob(c,p[0]))).schema_arrow.names) for key,p in g.items() if p[0].endswith('.parquet')})"
# for the footers, and known_at.split(layer, columns) for the split of each.
SPLIT = {
    'book-pictures': (13, 0, 0),
    'calc-book_totals': (25, 0, 0),
    'calc-chain_peaks': (3, 0, 0),
    'calc-chain_peaks-before': (7, 0, 0),
    'calc-chain_peaks-facts': (23, 0, 0),
    'calc-chain_peaks-open-at-the-end': (0, 2, 0),
    'calc-flow_peak': (12, 0, 0),
    'calc-leg_peaks': (8, 0, 0),
    'calc-leg_peaks-facts': (23, 0, 0),
    'calc-leg_peaks-open-at-the-end': (0, 6, 0),
    'calc-move_steps': (2, 0, 0),
    'calc-move_steps-facts': (32, 0, 0),
    'calc-open_stories': (11, 0, 0),
    'calc-outside_changes': (2, 0, 0),
    'calc-outside_changes-facts': (28, 0, 0),
    'calc-peak_links': (2, 0, 0),
    'calc-peak_links-facts': (20, 0, 0),
    'calc-peak_links-open-at-the-end': (0, 3, 0),
    'calc-peak_story': (2, 0, 0),
    'calc-peak_story-facts': (19, 0, 0),
    'calc-peak_story-open-at-the-end': (0, 3, 0),
    'calc-quote_peaks': (2, 0, 0),
    'calc-quote_peaks-facts': (14, 0, 0),
    'calc-quote_runs': (14, 0, 0),
    'calc-quote_runs-facts': (17, 0, 0),
    'calc-quote_runs-open-at-the-end': (0, 6, 0),
    'calc-refills': (2, 0, 0),
    'calc-refills-facts': (18, 0, 0),
    'calc-research_columns': (12, 316, 0),
    'calc-resting': (3, 0, 0),
    'calc-resting-ahead': (12, 0, 0),
    'calc-resting-facts': (61, 0, 0),
    'calc-sweeps': (2, 0, 0),
    'calc-sweeps-facts': (34, 0, 0),
    'calc-sweeps-open-at-the-end': (0, 3, 0),
    'calc-together': (2, 0, 0),
    'calc-together-facts': (16, 0, 0),
    'calc-together-open-at-the-end': (0, 4, 0),
    'calc-turn_peaks': (7, 0, 0),
    'calc-turn_peaks-facts': (22, 0, 0),
    'calc-turn_peaks-open-at-the-end': (0, 6, 0),
    'crypto-ng-tick-humps': (19, 0, 0),
    'crypto-ng-tick-lean-60s': (9, 0, 0),
    'crypto-ng-tick-line-20s': (9, 0, 0),
    'crypto-ng-tick-program-trades': (0, 0, 21),
    'crypto-ng-tick-tape-trades': (8, 0, 3),
    'crypto-ng-tick-turns': (9, 1, 1),
    'dipole-peaks': (2, 3, 0),
    'dipole-peaks-facts': (23, 7, 0),
    'dipoles-pinned': (0, 24, 0),
    'info-measure': (56, 0, 0),
    'leg-renders-index': (14, 3, 0),
    'native-episodes': (19, 0, 0),
    'peak-lives': (22, 0, 0),
    'research-humps': (43, 16, 0),
    'research-moves': (37, 0, 0),
    'research-trace-first-steps': (13, 0, 0),
    'rows': (408, 0, 0),
    'trade-legs-6pm-to-8pm-legs': (0, 25, 0),
    'trade-legs-6pm-to-8pm-stretches': (0, 9, 0),
    'trade-legs-6pm-to-8pm-trades': (10, 2, 0),
    'trade-renders-index': (0, 0, 12),
    'vendor-restatements': (12, 0, 0),
}
TOTALS = (1183, 439, 37)         # the sums of the three columns above: 1,659 layer-columns of the 63 layers (one for each layer a name is in)


def test_every_layer_of_the_branch_has_entries_and_no_other_layer_does(footers):
    assert len(footers) == 63 and set(footers) == set(ka.layers()) == set(SPLIT)


def test_every_column_of_every_layer_is_in_exactly_one_place_and_none_is_in_no_place(footers):
    in_no_place = []
    for layer, cols in footers.items():
        got = ka.resolve(layer, cols)               # raises, naming the layer and the column, for none or for two
        in_no_place += [f"{layer}.{c}" for c in cols if c not in got]
        by = ka.split(layer, cols)
        assert sum(len(v) for v in by.values()) == len(cols) == len(set(cols)), layer
    assert len(in_no_place) == 0, in_no_place


def test_the_split_of_each_layer_and_the_three_totals_are_the_figures(footers):
    got = {}
    for layer, cols in footers.items():
        by = ka.split(layer, cols)
        got[layer] = (sum(len(by[k]) for k in ka.IN_PACKET), len(by["afterwards"]), len(by["out"]))
    assert got == SPLIT
    assert tuple(sum(v[i] for v in got.values()) for i in range(3)) == TOTALS
    # the stored rows: all 408 columns in the packet, by the row's own tick
    assert got["rows"] == (408, 0, 0) and {e["kind"] for e in ka.entries_of("rows")} == {"tick"}


def test_the_vendor_restatements_book_column_and_the_trade_legs_trades_are_placed_by_what_the_writers_say(footers):
    """Reviewer run 286, F2: our_book_has_this_order_the_same is written at the restating record's own receive time (strict, with the
    other columns of vendor-restatements); a trade of trade-legs-6pm-to-8pm-trades is known at the end of its exchange event
    (root/trade_legs.py:101-103): by available_ns and event_end_position. Only its two whole-day columns, run over the whole trade
    day (root/trade_legs.py:119-120), stay afterwards."""
    v = ka.entries_of("vendor-restatements")
    assert [(e["kind"], e["time"], e["strict"]) for e in v] == [("end", "received_time_ns", True)]
    assert "our_book_has_this_order_the_same" in ka.split("vendor-restatements", footers["vendor-restatements"])["end"]
    t = ka.entries_of("trade-legs-6pm-to-8pm-trades")
    packet = [e for e in t if e["kind"] in ka.IN_PACKET]
    assert [(e["kind"], e["time"], e["pos"]) for e in packet] == [("known", "available_ns", "event_end_position")]
    by = ka.split("trade-legs-6pm-to-8pm-trades", footers["trade-legs-6pm-to-8pm-trades"])
    assert by["afterwards"] == ["stretch_ordinal_from_6pm", "overlapping_leg_ordinals_from_6pm"]
    assert {"available_ns", "event_end_position", "position", "receive_ns"} <= set(by["known"])


def test_the_program_columns_out_are_the_program_trades_only(footers):
    out = {l: ka.split(l, c)["out"] for l, c in footers.items() if ka.split(l, c)["out"]}
    assert set(out) == {"crypto-ng-tick-program-trades", "crypto-ng-tick-tape-trades", "crypto-ng-tick-turns",
                        "trade-renders-index"}
    assert out["crypto-ng-tick-turns"] == ["program_trade"]
    assert out["crypto-ng-tick-tape-trades"] == ["program_trade_under_way", "starts_program_trade", "ends_program_trade"]


def test_the_table_is_the_one_of_the_markets_data_commit_it_names():
    import subprocess
    root = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
    r = subprocess.run(["git", "-C", str(root), "show", f"{ka.SOURCE_COMMIT}:{ka.SOURCE_FILE}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"the commit {ka.SOURCE_COMMIT[:8]} is not in {root}")
    doc = json.loads(r.stdout)
    # every layer the file names has an entry, and every one of this module's layers is a layer the file names
    named = {e["layer"] for e in doc["entries"]} | {l.strip() for c in doc["changes"] for l in c["layer"].split(",")}
    assert doc["layers_counted"] == 63 and len(set(ka.layers())) == 63
    assert all(any(l in n or n.startswith("trade-legs-6pm-to-8pm") for n in named) for l in ka.layers())
    # a layer's kinds of placement are the file's: a layer the file places "by ... STRICTLY" has a strict entry here
    for e in ka.ENTRIES:
        if e["strict"]:
            assert any("STRICTLY" in c["placed"] and c["layer"].split(",")[0].split(" ")[0].startswith(e["layer"][:12])
                       for c in doc["changes"]), e["layer"]


# ---- cases the real record does not hold: a real footer with exactly one named thing changed -------------------------------

def test_a_column_no_entry_names_is_an_error_naming_the_layer_and_the_column(footers):
    cols = footers["dipole-peaks"] + ["a_column_added_later"]          # change: the real footer of dipole-peaks (entries by name), one column added
    with pytest.raises(ka.KnownAtError, match=r"dipole-peaks\.a_column_added_later"):
        ka.resolve("dipole-peaks", cols)


def test_a_column_two_entries_name_is_an_error_naming_the_layer_and_the_column(footers):
    one = ka.ENTRIES
    try:
        # change: the real table with one extra entry that names research-humps.hump again (a second entry for that column)
        ka.ENTRIES = one + (dict(layer="research-humps", columns={"names": ("hump",)}, kind="afterwards", time=None, pos=None,
                                 strict=False, via_rows=False, note="", shown_by="a check's own"),)
        with pytest.raises(ka.KnownAtError, match=r"research-humps\.hump: named by 2 entries"):
            ka.resolve("research-humps", footers["research-humps"])
    finally:
        ka.ENTRIES = one


def test_a_layer_with_no_entry_is_an_error(footers):
    with pytest.raises(ka.KnownAtError, match="a-layer-added-later"):
        ka.resolve("a-layer-added-later", footers["rows"])            # change: a layer name no entry has, over the real rows footer
