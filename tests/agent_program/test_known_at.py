"""Ticket 38, part E1 (and ticket 44, 2026-12-25: the 394 layers of the trade day that had no entry, and the other two research trade days): every column of every stored layer of trade day 2023-10-02 is in exactly one of the three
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
    if p.endswith((".txt", ".sh", ".sha256", ".py")):   # a note, a script or a list of hashes: no columns
        return []
    raise AssertionError(f"{p}: a kind of file this check does not read")


# (in the packet, in the afterwards layer, out: made with the program's fill rule or its fees) columns of each of the 63 layers: each figure is the count of that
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
    'crypto-ng-tick-program-trades': (10, 6, 5),
    'crypto-ng-tick-tape-trades': (10, 1, 0),
    'crypto-ng-tick-turns': (9, 2, 0),
    'dipole-peaks': (1, 4, 0),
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
# THE LAYERS OF 2026-12-25 (builder run 1010, ticket 44): the 559 layers of trade day 2023-10-02 that had no entry, all under afterwards/. The figures are the
# header counts of the branch. First those the table puts in the packet in part or whole, (in the packet, afterwards, 0); then the layers kept
# afterwards whole, each with its count of columns (0: a text, script or hash file).
SPLIT.update({
    'calc-rules_say': (114, 0, 0),
    'research-cases-price.csv': (10, 133, 0),
    'research-cases-starts-hump-start': (11, 81, 0),
    'research-cases-starts-move-first-step': (12, 85, 0),
    'research-cases-starts-move-second-step': (12, 85, 0),
    'research-cases-starts-rule-opening': (12, 81, 0),
    'research-cases.csv': (11, 41, 0),
    'research-steps': (1270, 386, 0),
})
_AFTERWARDS_COLUMNS = {
    'READ-FIRST.txt': 0, 'RESEARCH-STEPS.json.gz': 25, 'RESEARCH_READ_DISPOSITIONS_20231002_WHOLE_TRADE_DAY.csv': 6, 'RESEARCH_READ_LAID_20231002_WHOLE_TRADE_DAY.csv.gz': 9,
    'RESEARCH_READ_LINES_20231002_WHOLE_TRADE_DAY.csv.gz': 318, 'after-ticks': 14, 'after-ticks-research': 5, 'after-ticks-research-own-choice': 29,
    'calc-research_together-found-on': 29, 'columns-by-when-known.csv': 4, 'e1-two-readings.csv': 11, 'ends-guard-READ-FIRST.txt': 0,
    'ends-guard-counts-ask-run-first-step.csv': 37, 'ends-guard-counts-ask-run-second-step.csv': 37, 'ends-guard-counts-bid-run-first-step.csv': 37,
    'ends-guard-counts-bid-run-second-step.csv': 37, 'ends-guard-counts-hump-no-trade.csv': 37, 'ends-guard-counts-hump-on-trade.csv': 37,
    'ends-guard-counts-leg-first-step.csv': 37, 'ends-guard-counts-leg-second-step.csv': 37, 'ends-guard-counts-program.csv': 37, 'ends-guard-counts-rule-CL01.csv': 37,
    'ends-guard-counts-rule-CL02.csv': 37, 'ends-guard-counts-rule-CL03.csv': 37, 'ends-guard-counts-rule-CL04.csv': 37, 'ends-guard-counts-rule-CL05.csv': 37,
    'ends-guard-counts-rule-CL06.csv': 37, 'ends-guard-counts-rule-CL07.csv': 37, 'ends-guard-counts-rule-CL08.csv': 37, 'ends-guard-counts-rule-CL09.csv': 37,
    'ends-guard-counts-rule-CL10.csv': 37, 'ends-guard-counts-rule-CL11.csv': 37, 'ends-guard-counts-rule-CL12.csv': 37, 'ends-guard-counts-rule-CL13.csv': 37,
    'ends-guard-counts-rule-CL14.csv': 37, 'ends-guard-counts-rule-CL15.csv': 37, 'ends-guard-counts-rule-CL16.csv': 37, 'ends-guard-counts-rule-CL17.csv': 37,
    'ends-guard-counts-rule-CX01.csv': 37, 'ends-guard-counts-rule-CX02.csv': 37, 'ends-guard-counts-rule-CX03.csv': 37, 'ends-guard-counts-rule-CX04.csv': 37,
    'ends-guard-counts-rule-CX05.csv': 37, 'ends-guard-counts-rule-CX06.csv': 37, 'ends-guard-counts-rule-CX07.csv': 37, 'ends-guard-counts-rule-CX08.csv': 37,
    'ends-guard-counts-rule-CX09.csv': 37, 'ends-guard-counts-rule-CX10.csv': 37, 'ends-guard-counts-rule-CX11.csv': 37, 'ends-guard-counts-rule-CX12.csv': 37,
    'ends-guard-counts-rule-CX13.csv': 37, 'ends-guard-counts-rule-CX14.csv': 37, 'ends-guard-counts-rule-CX15.csv': 37, 'ends-guard-how-long-ask-run-first-step.csv': 37,
    'ends-guard-how-long-ask-run-second-step.csv': 37, 'ends-guard-how-long-bid-run-first-step.csv': 37, 'ends-guard-how-long-bid-run-second-step.csv': 37,
    'ends-guard-how-long-hump-no-trade.csv': 37, 'ends-guard-how-long-hump-on-trade.csv': 37, 'ends-guard-how-long-leg-first-step.csv': 37,
    'ends-guard-how-long-leg-second-step.csv': 37, 'ends-guard-how-long-program.csv': 37, 'ends-guard-how-long-rule-CL01.csv': 37, 'ends-guard-how-long-rule-CL02.csv': 37,
    'ends-guard-how-long-rule-CL03.csv': 37, 'ends-guard-how-long-rule-CL04.csv': 37, 'ends-guard-how-long-rule-CL05.csv': 37, 'ends-guard-how-long-rule-CL06.csv': 37,
    'ends-guard-how-long-rule-CL07.csv': 37, 'ends-guard-how-long-rule-CL08.csv': 37, 'ends-guard-how-long-rule-CL09.csv': 37, 'ends-guard-how-long-rule-CL10.csv': 37,
    'ends-guard-how-long-rule-CL11.csv': 37, 'ends-guard-how-long-rule-CL12.csv': 37, 'ends-guard-how-long-rule-CL13.csv': 37, 'ends-guard-how-long-rule-CL14.csv': 37,
    'ends-guard-how-long-rule-CL15.csv': 37, 'ends-guard-how-long-rule-CL16.csv': 37, 'ends-guard-how-long-rule-CL17.csv': 37, 'ends-guard-how-long-rule-CX01.csv': 37,
    'ends-guard-how-long-rule-CX02.csv': 37, 'ends-guard-how-long-rule-CX03.csv': 37, 'ends-guard-how-long-rule-CX04.csv': 37, 'ends-guard-how-long-rule-CX05.csv': 37,
    'ends-guard-how-long-rule-CX06.csv': 37, 'ends-guard-how-long-rule-CX07.csv': 37, 'ends-guard-how-long-rule-CX08.csv': 37, 'ends-guard-how-long-rule-CX09.csv': 37,
    'ends-guard-how-long-rule-CX10.csv': 37, 'ends-guard-how-long-rule-CX11.csv': 37, 'ends-guard-how-long-rule-CX12.csv': 37, 'ends-guard-how-long-rule-CX13.csv': 37,
    'ends-guard-how-long-rule-CX14.csv': 37, 'ends-guard-how-long-rule-CX15.csv': 37, 'ends-starts-READ-FIRST.txt': 0, 'ends-starts-ask-run-first-step': 134,
    'ends-starts-ask-run-second-step': 134, 'ends-starts-bid-run-first-step': 134, 'ends-starts-bid-run-second-step': 134, 'ends-starts-columns-ask-run-first-step.csv': 4,
    'ends-starts-columns-ask-run-second-step.csv': 4, 'ends-starts-columns-bid-run-first-step.csv': 4, 'ends-starts-columns-bid-run-second-step.csv': 4,
    'ends-starts-columns-hump-no-trade.csv': 4, 'ends-starts-columns-hump-on-trade.csv': 4, 'ends-starts-columns-leg-first-step.csv': 4,
    'ends-starts-columns-leg-second-step.csv': 4, 'ends-starts-columns-program.csv': 4, 'ends-starts-columns-rule-CL01.csv': 4, 'ends-starts-columns-rule-CL02.csv': 4,
    'ends-starts-columns-rule-CL03.csv': 4, 'ends-starts-columns-rule-CL04.csv': 4, 'ends-starts-columns-rule-CL05.csv': 4, 'ends-starts-columns-rule-CL06.csv': 4,
    'ends-starts-columns-rule-CL07.csv': 4, 'ends-starts-columns-rule-CL08.csv': 4, 'ends-starts-columns-rule-CL09.csv': 4, 'ends-starts-columns-rule-CL10.csv': 4,
    'ends-starts-columns-rule-CL11.csv': 4, 'ends-starts-columns-rule-CL12.csv': 4, 'ends-starts-columns-rule-CL13.csv': 4, 'ends-starts-columns-rule-CL14.csv': 4,
    'ends-starts-columns-rule-CL15.csv': 4, 'ends-starts-columns-rule-CL16.csv': 4, 'ends-starts-columns-rule-CL17.csv': 4, 'ends-starts-columns-rule-CX01.csv': 4,
    'ends-starts-columns-rule-CX02.csv': 4, 'ends-starts-columns-rule-CX03.csv': 4, 'ends-starts-columns-rule-CX04.csv': 4, 'ends-starts-columns-rule-CX05.csv': 4,
    'ends-starts-columns-rule-CX06.csv': 4, 'ends-starts-columns-rule-CX07.csv': 4, 'ends-starts-columns-rule-CX08.csv': 4, 'ends-starts-columns-rule-CX09.csv': 4,
    'ends-starts-columns-rule-CX10.csv': 4, 'ends-starts-columns-rule-CX11.csv': 4, 'ends-starts-columns-rule-CX12.csv': 4, 'ends-starts-columns-rule-CX13.csv': 4,
    'ends-starts-columns-rule-CX14.csv': 4, 'ends-starts-columns-rule-CX15.csv': 4, 'ends-starts-hump-no-trade': 134, 'ends-starts-hump-on-trade': 133,
    'ends-starts-leg-first-step': 134, 'ends-starts-leg-second-step': 134, 'ends-starts-program': 148, 'ends-starts-rule-CL01': 134, 'ends-starts-rule-CL02': 134,
    'ends-starts-rule-CL03': 134, 'ends-starts-rule-CL04': 134, 'ends-starts-rule-CL05': 134, 'ends-starts-rule-CL06': 134, 'ends-starts-rule-CL07': 134,
    'ends-starts-rule-CL08': 134, 'ends-starts-rule-CL09': 134, 'ends-starts-rule-CL10': 134, 'ends-starts-rule-CL11': 134, 'ends-starts-rule-CL12': 134,
    'ends-starts-rule-CL13': 134, 'ends-starts-rule-CL14': 134, 'ends-starts-rule-CL15': 134, 'ends-starts-rule-CL16': 134, 'ends-starts-rule-CL17': 134,
    'ends-starts-rule-CX01': 134, 'ends-starts-rule-CX02': 134, 'ends-starts-rule-CX03': 134, 'ends-starts-rule-CX04': 134, 'ends-starts-rule-CX05': 134,
    'ends-starts-rule-CX06': 134, 'ends-starts-rule-CX07': 134, 'ends-starts-rule-CX08': 134, 'ends-starts-rule-CX09': 134, 'ends-starts-rule-CX10': 134,
    'ends-starts-rule-CX11': 134, 'ends-starts-rule-CX12': 134, 'ends-starts-rule-CX13': 134, 'ends-starts-rule-CX14': 134, 'ends-starts-rule-CX15': 134,
    'ends-tables-READ-FIRST.txt': 0, 'ends-tables-counts-ask-run-first-step.csv': 35, 'ends-tables-counts-ask-run-second-step.csv': 35,
    'ends-tables-counts-bid-run-first-step.csv': 35, 'ends-tables-counts-bid-run-second-step.csv': 35, 'ends-tables-counts-hump-no-trade.csv': 35,
    'ends-tables-counts-hump-on-trade.csv': 35, 'ends-tables-counts-leg-first-step.csv': 35, 'ends-tables-counts-leg-second-step.csv': 35, 'ends-tables-counts-program.csv': 35,
    'ends-tables-counts-rule-CL01.csv': 35, 'ends-tables-counts-rule-CL02.csv': 35, 'ends-tables-counts-rule-CL03.csv': 35, 'ends-tables-counts-rule-CL04.csv': 35,
    'ends-tables-counts-rule-CL05.csv': 35, 'ends-tables-counts-rule-CL06.csv': 35, 'ends-tables-counts-rule-CL07.csv': 35, 'ends-tables-counts-rule-CL08.csv': 35,
    'ends-tables-counts-rule-CL09.csv': 35, 'ends-tables-counts-rule-CL10.csv': 35, 'ends-tables-counts-rule-CL11.csv': 35, 'ends-tables-counts-rule-CL12.csv': 35,
    'ends-tables-counts-rule-CL13.csv': 35, 'ends-tables-counts-rule-CL14.csv': 35, 'ends-tables-counts-rule-CL15.csv': 35, 'ends-tables-counts-rule-CL16.csv': 35,
    'ends-tables-counts-rule-CL17.csv': 35, 'ends-tables-counts-rule-CX01.csv': 35, 'ends-tables-counts-rule-CX02.csv': 35, 'ends-tables-counts-rule-CX03.csv': 35,
    'ends-tables-counts-rule-CX04.csv': 35, 'ends-tables-counts-rule-CX05.csv': 35, 'ends-tables-counts-rule-CX06.csv': 35, 'ends-tables-counts-rule-CX07.csv': 35,
    'ends-tables-counts-rule-CX08.csv': 35, 'ends-tables-counts-rule-CX09.csv': 35, 'ends-tables-counts-rule-CX10.csv': 35, 'ends-tables-counts-rule-CX11.csv': 35,
    'ends-tables-counts-rule-CX12.csv': 35, 'ends-tables-counts-rule-CX13.csv': 35, 'ends-tables-counts-rule-CX14.csv': 35, 'ends-tables-counts-rule-CX15.csv': 35,
    'ends-tables-how-long-ask-run-first-step.csv': 36, 'ends-tables-how-long-ask-run-second-step.csv': 36, 'ends-tables-how-long-bid-run-first-step.csv': 36,
    'ends-tables-how-long-bid-run-second-step.csv': 36, 'ends-tables-how-long-hump-no-trade.csv': 36, 'ends-tables-how-long-hump-on-trade.csv': 36,
    'ends-tables-how-long-leg-first-step.csv': 36, 'ends-tables-how-long-leg-second-step.csv': 36, 'ends-tables-how-long-program.csv': 36,
    'ends-tables-how-long-rule-CL01.csv': 36, 'ends-tables-how-long-rule-CL02.csv': 36, 'ends-tables-how-long-rule-CL03.csv': 36, 'ends-tables-how-long-rule-CL04.csv': 36,
    'ends-tables-how-long-rule-CL05.csv': 36, 'ends-tables-how-long-rule-CL06.csv': 36, 'ends-tables-how-long-rule-CL07.csv': 36, 'ends-tables-how-long-rule-CL08.csv': 36,
    'ends-tables-how-long-rule-CL09.csv': 36, 'ends-tables-how-long-rule-CL10.csv': 36, 'ends-tables-how-long-rule-CL11.csv': 36, 'ends-tables-how-long-rule-CL12.csv': 36,
    'ends-tables-how-long-rule-CL13.csv': 36, 'ends-tables-how-long-rule-CL14.csv': 36, 'ends-tables-how-long-rule-CL15.csv': 36, 'ends-tables-how-long-rule-CL16.csv': 36,
    'ends-tables-how-long-rule-CL17.csv': 36, 'ends-tables-how-long-rule-CX01.csv': 36, 'ends-tables-how-long-rule-CX02.csv': 36, 'ends-tables-how-long-rule-CX03.csv': 36,
    'ends-tables-how-long-rule-CX04.csv': 36, 'ends-tables-how-long-rule-CX05.csv': 36, 'ends-tables-how-long-rule-CX06.csv': 36, 'ends-tables-how-long-rule-CX07.csv': 36,
    'ends-tables-how-long-rule-CX08.csv': 36, 'ends-tables-how-long-rule-CX09.csv': 36, 'ends-tables-how-long-rule-CX10.csv': 36, 'ends-tables-how-long-rule-CX11.csv': 36,
    'ends-tables-how-long-rule-CX12.csv': 36, 'ends-tables-how-long-rule-CX13.csv': 36, 'ends-tables-how-long-rule-CX14.csv': 36, 'ends-tables-how-long-rule-CX15.csv': 36,
    'outputs-after-the-mend.sha256': 0, 'pieces.csv': 10, 'research-combine-base-early10.csv': 15, 'research-combine-base-exhaustion_20s+dipole_60s+early10.csv': 15,
    'research-combine-base-exhaustion_20s+dipole_60s+tape_speed.csv': 15, 'research-combine-base-exhaustion_20s+dipole_60s.csv': 15,
    'research-combine-base-exhaustion_20s+early10+tape_speed.csv': 15, 'research-combine-base-exhaustion_20s+early10.csv': 15,
    'research-combine-base-exhaustion_20s+tape_speed.csv': 15, 'research-combine-base-exhaustion_20s.csv': 15, 'research-combine-base-tape_speed.csv': 15,
    'research-combine-dispositions.csv': 8, 'research-combine-exceptions-early10.csv.gz': 1083, 'research-combine-exceptions-exhaustion_20s+dipole_60s+early10.csv.gz': 1083,
    'research-combine-exceptions-exhaustion_20s+dipole_60s+tape_speed.csv.gz': 1083, 'research-combine-exceptions-exhaustion_20s+dipole_60s.csv.gz': 1083,
    'research-combine-exceptions-exhaustion_20s+early10+tape_speed.csv.gz': 1083, 'research-combine-exceptions-exhaustion_20s+early10.csv.gz': 1083,
    'research-combine-exceptions-exhaustion_20s+tape_speed.csv.gz': 1083, 'research-combine-exceptions-exhaustion_20s.csv.gz': 1083,
    'research-combine-exceptions-tape_speed.csv.gz': 1083, 'research-combine-laid-early10-from-on.csv': 13,
    'research-combine-laid-exhaustion_20s+dipole_60s+early10-from-on.csv': 13, 'research-combine-laid-exhaustion_20s+dipole_60s+tape_speed-from-on.csv': 13,
    'research-combine-laid-exhaustion_20s+dipole_60s-from-on.csv': 13, 'research-combine-laid-exhaustion_20s+early10+tape_speed-from-on.csv': 13,
    'research-combine-laid-exhaustion_20s+early10-from-on.csv': 13, 'research-combine-laid-exhaustion_20s+tape_speed-from-on.csv': 13,
    'research-combine-laid-exhaustion_20s-from-on.csv': 13, 'research-combine-laid-tape_speed-from-on.csv': 13, 'research-combine-marks': 1135,
    'research-combine-marks-dispositions.csv': 8, 'research-combine-order-early10.csv': 10, 'research-combine-order-exhaustion_20s+dipole_60s+early10.csv': 10,
    'research-combine-order-exhaustion_20s+dipole_60s+tape_speed.csv': 10, 'research-combine-order-exhaustion_20s+dipole_60s.csv': 10,
    'research-combine-order-exhaustion_20s+early10+tape_speed.csv': 10, 'research-combine-order-exhaustion_20s+early10.csv': 10,
    'research-combine-order-exhaustion_20s+tape_speed.csv': 10, 'research-combine-order-exhaustion_20s.csv': 10, 'research-combine-order-tape_speed.csv': 10,
    'research-combine-pieces': 1084, 'research-combine-second-early10.csv.gz': 13, 'research-combine-second-exhaustion_20s+dipole_60s+early10.csv.gz': 13,
    'research-combine-second-exhaustion_20s+dipole_60s+tape_speed.csv.gz': 13, 'research-combine-second-exhaustion_20s+dipole_60s.csv.gz': 13,
    'research-combine-second-exhaustion_20s+early10+tape_speed.csv.gz': 13, 'research-combine-second-exhaustion_20s+early10.csv.gz': 13,
    'research-combine-second-exhaustion_20s+tape_speed.csv.gz': 13, 'research-combine-second-exhaustion_20s.csv.gz': 13, 'research-combine-second-tape_speed.csv.gz': 13,
    'research-combine-set-aside.csv': 2, 'research-combine-take-laid-from-on.csv': 14, 'research-combine-take-not-taken.csv': 2,
    'research-combine-take-unexplained-from-on.csv.gz': 10, 'research-combine-take.csv': 13, 'research-daily-cell-dispositions.csv.gz': 4, 'research-daily-dispositions.csv': 8,
    'research-daily-laid-from-on.csv.gz': 21, 'research-daily-one-column.csv.gz': 11, 'research-daily-together.csv.gz': 34, 'research-exhaustion-READ-FIRST.txt': 0,
    'research-exhaustion-arcs': 43, 'research-exhaustion-exit.csv': 8, 'research-exhaustion-hold-marks.csv': 10, 'research-exhaustion-hold-parts.csv': 10,
    'research-exhaustion-lean.csv': 14, 'research-exhaustion-looking.csv': 6, 'research-exhaustion-pieces-table.csv': 6, 'research-exhaustion-quote-by-mark.csv': 9,
    'research-exhaustion-quote.csv': 9, 'research-exhaustion-states.csv': 8, 'research-humps-on-the-tape': 10, 'research-layers': 1658, 'research-layers-book': 35,
    'research-layers-columns.csv': 5, 'research-layers-mbo': 13, 'research-layers-moves': 1781, 'research-layers-moves-book': 37, 'research-layers-moves-mbo': 15,
    'research-layers-moves-set-aside.csv': 5, 'research-moves-hump-whole-life': 130, 'research-moves-open-at-the-end.csv': 4, 'research-moves-steps': 15,
    'research-moves-whole-life': 38, 'research-prebirth-combine-READ-FIRST.txt': 0, 'research-prebirth-combine-base.csv': 8,
    'research-prebirth-combine-cells-by-trade-day.csv': 11, 'research-prebirth-combine-exceptions.csv': 11, 'research-prebirth-combine-order.csv': 9,
    'research-prebirth-combine-quote-counts.csv': 6, 'research-prebirth-combine-quote-laid.csv': 13, 'research-prebirth-combine-quote-takes.csv': 9,
    'research-prebirth-combine-second-pieces.csv': 10, 'research-prebirth-combine-six-pairs.csv': 30, 'research-prebirth-combine-third-pieces.csv': 11,
    'research-prebirth-combine-unexplained.csv': 10, 'research-prebirth-laid.csv': 7, 'research-prebirth-lean.csv': 15, 'research-prebirth-trades.csv': 286,
    'research-rules-coverage-trades.csv': 5, 'research-rules-coverage.csv': 8, 'research-uncovered-fires-READ-FIRST.txt': 0, 'research-uncovered-fires-base.csv': 9,
    'research-uncovered-fires-counts.csv': 6, 'research-uncovered-fires-lean-against-base.csv': 23, 'research-uncovered-fires-lean.csv': 14, 'research-uncovered-fires.csv': 17,
    'run-printout.txt': 0, 'sided-readings.csv': 7, 'stack-base-run_of_the_best_ask-start-slice0of1.csv': 14, 'stack-base-run_of_the_best_bid-start-slice0of1.csv': 14,
    'stack-base-trade_leg-start-slice0of1.csv': 14, 'stack-exceptions-run_of_the_best_ask-start-slice0of1': 9, 'stack-exceptions-run_of_the_best_bid-start-slice0of1': 9,
    'stack-exceptions-trade_leg-start-slice0of1': 9, 'stack-left-out-run_of_the_best_ask-start-slice0of1.csv': 5, 'stack-left-out-run_of_the_best_bid-start-slice0of1.csv': 5,
    'stack-left-out-trade_leg-start-slice0of1.csv': 5, 'stack-second-run_of_the_best_ask-start-slice0of1': 14, 'stack-second-run_of_the_best_bid-start-slice0of1': 14,
    'stack-second-trade_leg-start-slice0of1': 14, 'stack-slid-run_of_the_best_ask-start-slice0of1.csv': 6, 'stack-slid-run_of_the_best_bid-start-slice0of1.csv': 6,
    'stack-slid-trade_leg-start-slice0of1.csv': 6, 'the-32-list-readings.csv': 8,
}
# the 165 files each branch gained on 2026-12-25 at 18:03 to 18:04 UTC (afterwards/ends-20261225/, points 4 and 5 of N-20)
_AFTERWARDS_COLUMNS.update({
    'READ-FIRST-ADDED-points-4-and-5.txt': 0, 'digest1007.py': 0, 'digest1007.txt': 0, 'ends-at-tick-READ-FIRST.txt': 0, 'ends-at-tick-columns-leg-second-step.csv': 4,
    'ends-at-tick-columns-rule-CL04.csv': 4, 'ends-at-tick-columns-rule-CL07.csv': 4, 'ends-at-tick-columns-rule-CL14.csv': 4, 'ends-at-tick-columns-rule-CL17.csv': 4,
    'ends-at-tick-leg-second-step': 55, 'ends-at-tick-rule-CL04': 55, 'ends-at-tick-rule-CL07': 55, 'ends-at-tick-rule-CL14': 55, 'ends-at-tick-rule-CL17': 55,
    'ends-at-tick-split-counts-rule-CL14.csv': 37, 'ends-at-tick-split-counts-rule-CL17.csv': 37, 'ends-at-tick-split-how-long-rule-CL14.csv': 38,
    'ends-at-tick-split-how-long-rule-CL17.csv': 38, 'ends-at-tick-together.csv': 15, 'ends-cells-READ-FIRST.txt': 0, 'ends-cells-counts-ask-run-first-step': 56,
    'ends-cells-counts-ask-run-second-step': 56, 'ends-cells-counts-bid-run-first-step': 56, 'ends-cells-counts-bid-run-second-step': 56,
    'ends-cells-counts-hump-no-trade': 56, 'ends-cells-counts-hump-on-trade': 56, 'ends-cells-counts-leg-first-step': 56, 'ends-cells-counts-leg-second-step': 56,
    'ends-cells-counts-leg-second-step.csv.gz': 56, 'ends-cells-counts-program': 56, 'ends-cells-counts-program.csv.gz': 56, 'ends-cells-counts-rule-CL01': 56,
    'ends-cells-counts-rule-CL02': 56, 'ends-cells-counts-rule-CL03': 56, 'ends-cells-counts-rule-CL04': 56, 'ends-cells-counts-rule-CL04.csv.gz': 56,
    'ends-cells-counts-rule-CL05': 56, 'ends-cells-counts-rule-CL06': 56, 'ends-cells-counts-rule-CL07': 56, 'ends-cells-counts-rule-CL07.csv.gz': 56,
    'ends-cells-counts-rule-CL08': 56, 'ends-cells-counts-rule-CL09': 56, 'ends-cells-counts-rule-CL10': 56, 'ends-cells-counts-rule-CL11': 56,
    'ends-cells-counts-rule-CL12': 56, 'ends-cells-counts-rule-CL13': 56, 'ends-cells-counts-rule-CL14': 56, 'ends-cells-counts-rule-CL14.csv.gz': 56,
    'ends-cells-counts-rule-CL15': 56, 'ends-cells-counts-rule-CL16': 56, 'ends-cells-counts-rule-CL17': 56, 'ends-cells-counts-rule-CL17.csv.gz': 56,
    'ends-cells-counts-rule-CX01': 56, 'ends-cells-counts-rule-CX02': 56, 'ends-cells-counts-rule-CX03': 56, 'ends-cells-counts-rule-CX04': 56,
    'ends-cells-counts-rule-CX05': 56, 'ends-cells-counts-rule-CX06': 56, 'ends-cells-counts-rule-CX07': 56, 'ends-cells-counts-rule-CX08': 56,
    'ends-cells-counts-rule-CX09': 56, 'ends-cells-counts-rule-CX10': 56, 'ends-cells-counts-rule-CX11': 56, 'ends-cells-counts-rule-CX12': 56,
    'ends-cells-counts-rule-CX13': 56, 'ends-cells-counts-rule-CX14': 56, 'ends-cells-counts-rule-CX15': 56, 'ends-cells-pairs-ask-run-first-step': 22,
    'ends-cells-pairs-ask-run-second-step': 22, 'ends-cells-pairs-bid-run-first-step': 22, 'ends-cells-pairs-bid-run-second-step': 22,
    'ends-cells-pairs-hump-no-trade': 22, 'ends-cells-pairs-hump-on-trade': 22, 'ends-cells-pairs-leg-first-step': 22, 'ends-cells-pairs-leg-second-step': 22,
    'ends-cells-pairs-leg-second-step.csv.gz': 22, 'ends-cells-pairs-program': 22, 'ends-cells-pairs-program.csv.gz': 22, 'ends-cells-pairs-rule-CL01': 22,
    'ends-cells-pairs-rule-CL02': 22, 'ends-cells-pairs-rule-CL03': 22, 'ends-cells-pairs-rule-CL04': 22, 'ends-cells-pairs-rule-CL04.csv.gz': 22,
    'ends-cells-pairs-rule-CL05': 22, 'ends-cells-pairs-rule-CL06': 22, 'ends-cells-pairs-rule-CL07': 22, 'ends-cells-pairs-rule-CL07.csv.gz': 22,
    'ends-cells-pairs-rule-CL08': 22, 'ends-cells-pairs-rule-CL09': 22, 'ends-cells-pairs-rule-CL10': 22, 'ends-cells-pairs-rule-CL11': 22,
    'ends-cells-pairs-rule-CL12': 22, 'ends-cells-pairs-rule-CL13': 22, 'ends-cells-pairs-rule-CL14': 22, 'ends-cells-pairs-rule-CL14.csv.gz': 22,
    'ends-cells-pairs-rule-CL15': 22, 'ends-cells-pairs-rule-CL16': 22, 'ends-cells-pairs-rule-CL17': 22, 'ends-cells-pairs-rule-CL17.csv.gz': 22,
    'ends-cells-pairs-rule-CX01': 22, 'ends-cells-pairs-rule-CX02': 22, 'ends-cells-pairs-rule-CX03': 22, 'ends-cells-pairs-rule-CX04': 22,
    'ends-cells-pairs-rule-CX05': 22, 'ends-cells-pairs-rule-CX06': 22, 'ends-cells-pairs-rule-CX07': 22, 'ends-cells-pairs-rule-CX08': 22,
    'ends-cells-pairs-rule-CX09': 22, 'ends-cells-pairs-rule-CX10': 22, 'ends-cells-pairs-rule-CX11': 22, 'ends-cells-pairs-rule-CX12': 22,
    'ends-cells-pairs-rule-CX13': 22, 'ends-cells-pairs-rule-CX14': 22, 'ends-cells-pairs-rule-CX15': 22, 'ends-cells-would-take-ask-run-first-step': 23,
    'ends-cells-would-take-ask-run-second-step': 23, 'ends-cells-would-take-bid-run-first-step': 23, 'ends-cells-would-take-bid-run-second-step': 23,
    'ends-cells-would-take-hump-no-trade': 23, 'ends-cells-would-take-hump-on-trade': 23, 'ends-cells-would-take-leg-first-step': 23,
    'ends-cells-would-take-leg-second-step': 23, 'ends-cells-would-take-leg-second-step.csv.gz': 23, 'ends-cells-would-take-program': 23,
    'ends-cells-would-take-program.csv.gz': 23, 'ends-cells-would-take-rule-CL01': 23, 'ends-cells-would-take-rule-CL02': 23, 'ends-cells-would-take-rule-CL03': 23,
    'ends-cells-would-take-rule-CL04': 23, 'ends-cells-would-take-rule-CL04.csv.gz': 23, 'ends-cells-would-take-rule-CL05': 23, 'ends-cells-would-take-rule-CL06': 23,
    'ends-cells-would-take-rule-CL07': 23, 'ends-cells-would-take-rule-CL07.csv.gz': 23, 'ends-cells-would-take-rule-CL08': 23, 'ends-cells-would-take-rule-CL09': 23,
    'ends-cells-would-take-rule-CL10': 23, 'ends-cells-would-take-rule-CL11': 23, 'ends-cells-would-take-rule-CL12': 23, 'ends-cells-would-take-rule-CL13': 23,
    'ends-cells-would-take-rule-CL14': 23, 'ends-cells-would-take-rule-CL14.csv.gz': 23, 'ends-cells-would-take-rule-CL15': 23, 'ends-cells-would-take-rule-CL16': 23,
    'ends-cells-would-take-rule-CL17': 23, 'ends-cells-would-take-rule-CL17.csv.gz': 23, 'ends-cells-would-take-rule-CX01': 23, 'ends-cells-would-take-rule-CX02': 23,
    'ends-cells-would-take-rule-CX03': 23, 'ends-cells-would-take-rule-CX04': 23, 'ends-cells-would-take-rule-CX05': 23, 'ends-cells-would-take-rule-CX06': 23,
    'ends-cells-would-take-rule-CX07': 23, 'ends-cells-would-take-rule-CX08': 23, 'ends-cells-would-take-rule-CX09': 23, 'ends-cells-would-take-rule-CX10': 23,
    'ends-cells-would-take-rule-CX11': 23, 'ends-cells-would-take-rule-CX12': 23, 'ends-cells-would-take-rule-CX13': 23, 'ends-cells-would-take-rule-CX14': 23,
    'ends-cells-would-take-rule-CX15': 23, 'n20_digest.csv': 24, 'n20_digest_1_load.py': 0, 'n20_digest_2_lean_and_guard.py': 0, 'outputs-points-4-and-5.sha256': 0,
})
SPLIT.update({k: (0, n, 0) for k, n in _AFTERWARDS_COLUMNS.items()})
# builder run 1069 (2026-12-27): the 25 research layers under afterwards/, every column afterwards; each count is the number of
# columns of the layer's own footers on the branch of trade day 2023-10-02, written here by the run's script
_AFTERWARDS_COLUMNS_20261227 = {
    'research-fitting-calls': 786,
    'research-fitting-counts-calls': 55,
    'research-fitting-counts-starts': 55,
    'research-fitting-groups-calls': 464,
    'research-fitting-groups-starts': 543,
    'research-fitting-sets-calls': 10,
    'research-fitting-sets-starts': 10,
    'research-fitting-starts': 1029,
    'research-fitting-walk-stacks-first-lays': 82,
    'research-fitting-walk-stacks-second-lay': 82,
    'research-fitting-walk-stacks-third-lay': 82,
    'research-fitting-walk-trades-first-lays': 13,
    'research-fitting-walk-trades-second-lay': 13,
    'research-fitting-walk-trades-third-lay': 13,
    'research-line-humps-and-price': 37,
    'research-look-ahead-moves': 108,
    'research-look-ahead-readings': 39,
    'research-price-swings': 37,
    'research-swing-bails': 112,
    'research-swing-candidates': 703,
    'research-swing-lows': 155,
    'research-swing-lows-candidates': 17,
    'research-swing-rides': 29,
    'research-swing-trades': 220,
    'research-swing-turns': 53,
}
SPLIT.update({k: (0, n, 0) for k, n in _AFTERWARDS_COLUMNS_20261227.items()})
# the three layers a stack reads at a start, placed beside the rows on 2026-12-27 (every column in the packet, by the layer's own time and place);
# the figures are the made files' own (their receipts' columns), the same on the three research trade days
SPLIT.update({'stack-lines': (338, 0, 0), 'stack-calls': (65, 0, 0), 'stack-closes': (5, 0, 0)})
TOTALS = (3054, 40500, 17)   # the sums over the 650 layers of trade day 2023-10-02 (one for each layer a name is in)
DAY_TOTALS = {'2023-10-02': TOTALS, '2023-10-03': (3034, 40427, 17), '2023-10-17': (3054, 44210, 17)}   # each trade day its own


DAYS = ("2023-10-02", "2023-10-03", "2023-10-17")     # the three research trade days; trade day 2023-10-18 is not opened
# The three layers a stack reads at a start (the plan of the first paper run with the stacks, B1 and B2, M2 of its note) had entries
# before they were on a branch; they were PLACED beside the rows on 2026-12-27 (root-rows-20231002 16990a8, root-rows-20231003 b0c7be8,
# root-rows-20231017 9a7fc2e), so this list is EMPTY and the counts below are the branches' new tips'. A layer with an entry and on no
# branch is named here only until its placing; an empty list makes every assertion that subtracts it the plain one.
NOT_PLACED_YET = ()
# layer: (the time column, the place column, the other columns the plan names for it)
STACK_LAYERS = {
    "stack-lines": ("origin_received_ns", "origin_position_on_tape",
                    ("table", "key", "kind", "side", "apart", "apart_free", "dipole_at_the_origin", "origin_own_quote_steps", "origin_other_quote_steps")),
    "stack-calls": ("tick_received_ns", "tick_position_on_tape", ("call_line", "line", "hump", "way", "is_a_flip", "began_by", "seen_at_its_tick")),
    "stack-closes": ("close_received_ns", "close_position_on_tape", ("table", "key", "way")),
}


@pytest.fixture(scope="module")
def three_days(footers):
    """{trade day: {layer: [columns of every part, in order met]}} of the three research trade days' record branches."""
    pq = pytest.importorskip("pyarrow.parquet")
    cands = [os.environ.get("MARKETS_PLANES_GIT"), str(Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data")) / ".git")]
    src = next(s for s in (sp.PlaneSource(c) for c in cands if c and Path(c).exists()) if all(s.commit(d) for d in DAYS))
    out = {}
    for day in DAYS:
        commit, groups, _ = sp.plane_catalog(src, day)
        out[day] = {}
        for key, paths in sorted(groups.items()):
            cols = dict.fromkeys(c for p in paths for c in _columns(src, commit, p, pq))
            out[day][key] = list(cols)
    return out


def test_every_layer_of_the_branch_has_entries_and_no_other_layer_does(footers, three_days):
    assert len(footers) == 650 and set(footers) == set(SPLIT) and set(footers) <= set(ka.layers())
    # and no entry names a layer that none of the three trade days holds, nor is a layer of any of them without one
    union = {layer for day in three_days.values() for layer in day}
    assert set(ka.layers()) - set(NOT_PLACED_YET) == union and len(union) == 766
    assert set(NOT_PLACED_YET) <= set(ka.layers()) and not set(NOT_PLACED_YET) & union      # not placed: on no branch


def test_every_column_of_every_layer_of_the_three_trade_days_is_placed_once(three_days):
    for day, layers in three_days.items():
        for layer, cols in layers.items():
            assert list(ka.resolve(layer, cols)) == cols, (day, layer)
            ka.placing_entry(layer)                     # raises when a layer has two entries that place rows in the packet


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


def test_the_totals_of_each_research_trade_day_are_its_own_figures(three_days):
    for day, layers in three_days.items():
        tot = [0, 0, 0]
        for layer, cols in layers.items():
            by = ka.split(layer, cols)
            tot = [tot[0] + sum(len(by[k]) for k in ka.IN_PACKET), tot[1] + len(by["afterwards"]), tot[2] + len(by["out"])]
        assert tuple(tot) == DAY_TOTALS[day], day


def _names_sha(names):
    import hashlib
    return hashlib.sha256("\n".join(names).encode()).hexdigest()


def test_the_columns_in_the_packet_that_are_stored_under_afterwards_are_exactly_these(footers):
    """A column known at its tick although its file is stored under afterwards/: each is here by name (the two long lists by the
    count and the sha256 of the names in the file's order), so none can be added or moved without this list changing."""
    cands = [os.environ.get("MARKETS_PLANES_GIT"), str(Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data")) / ".git")]
    src = next(s for s in (sp.PlaneSource(c) for c in cands if c and Path(c).exists()) if s.commit(DAY))
    _, groups, _ = sp.plane_catalog(src, DAY)
    got = {}
    for layer, paths in groups.items():
        if all(p.startswith("afterwards/") for p in paths):
            by = ka.split(layer, footers[layer])
            names = [c for k in ka.IN_PACKET for c in by[k]]
            if names:
                got[layer] = names
    start = ["direction", "start_position_on_tape", "best_bid_at_start", "best_ask_at_start", "cell_size"]
    cells = start + ["cell_ex", "cell_dp", "cell_n03"]
    named = {
        "research-cases-price.csv": ["trade_day", "trade", "side"] + start + ["cell_n03", "cell_st01"],
        "research-cases-starts-hump-start": ["trade_day", "start_kind", "hump"] + cells,
        "research-cases-starts-move-first-step": ["trade_day", "start_kind", "move_number", "move_kind"] + cells,
        "research-cases-starts-move-second-step": ["trade_day", "start_kind", "move_number", "move_kind"] + cells,
        "research-cases-starts-rule-opening": ["trade_day", "start_kind", "rule", "rule_said"] + cells,
        "research-cases.csv": ["trade_day", "trade", "side", "direction", "onset_position_on_tape", "n03_ticks_cell", "n03_trades_cell",
                               "n03_seconds_cell", "st03_ticks_cell", "st03_trades_cell", "st03_seconds_cell"]}
    long = {"calc-rules_say": (114, "9e38a0209f6f3c7de1ea9f6b3c25344f63ad783d904ac5ba44467cc4b6293814"),
            "research-steps": (1270, "9e3a125c15a8204e65a4a4d891408334675fd5b9f866d8196dacb65cbc4187ab")}
    assert set(got) == set(named) | set(long)
    assert {k: got[k] for k in named} == named
    assert {k: (len(got[k]), _names_sha(got[k])) for k in long} == long
    assert not [k for k, names in got.items() if "price_step" in names]      # read over the whole trade day's prices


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


def test_the_columns_out_are_those_made_with_the_fill_rule_or_the_fees(footers, three_days):
    price = ["program_open_px", "program_close_px", "program_close_maker", "program_gross_bps", "program_net_bps"]
    for day, layers in three_days.items():
        out = {l: ka.split(l, c)["out"] for l, c in layers.items() if ka.split(l, c)["out"]}
        assert set(out) == {"crypto-ng-tick-program-trades", "trade-renders-index"}, day
        assert out["crypto-ng-tick-program-trades"] == price
        assert out["trade-renders-index"] == layers["trade-renders-index"]
        turns = ka.split("crypto-ng-tick-turns", layers["crypto-ng-tick-turns"])
        assert turns["afterwards"] == ["what_became_of_it", "program_trade"]
        tape = ka.split("crypto-ng-tick-tape-trades", layers["crypto-ng-tick-tape-trades"])
        assert tape["afterwards"] == ["program_trade_under_way"]
        assert {"starts_program_trade", "ends_program_trade"} <= set(tape["tick"])


def test_the_table_is_the_one_of_the_markets_data_commit_it_names():
    """MARKETS_KNOWN_AT_SCRATCH names a copy of the source file with lines not yet committed in markets-data; it is read in the place
    of the file at SOURCE_COMMIT. Without it the file at SOURCE_COMMIT is read."""
    import subprocess
    root = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
    scratch = os.environ.get("MARKETS_KNOWN_AT_SCRATCH")
    if scratch:
        doc = json.loads(Path(scratch).read_text())
    else:
        r = subprocess.run(["git", "-C", str(root), "show", f"{ka.SOURCE_COMMIT}:{ka.SOURCE_FILE}"], capture_output=True)
        if r.returncode:
            pytest.skip(f"the commit {ka.SOURCE_COMMIT[:8]} is not in {root}")
        doc = json.loads(r.stdout)
    dated = [c for c in doc["changes"] if c["date"] >= "2026-12-25"]
    later = [c for c in dated if c["replaces"] == "nothing: the layer had no entry"]     # an added layer is told by this, not by its date
    # reviewer run 1070's must: ONE added line corrects a sentence of the 25 afterwards lines of builder run 1069 (the file is only added to); it
    # names those 25 layers and no other, changes no kind and no column, and its words are the note of each of their entries in the module
    corrected = [c for c in dated if c["replaces"].startswith("the words of the 25 lines of builder run 1069")]
    assert len(corrected) == 1 and corrected[0]["columns"] == "all" and corrected[0]["placed"].startswith("afterwards layer: ")
    assert {l.strip() for l in corrected[0]["layer"].split(",")} == set(_AFTERWARDS_COLUMNS_20261227)
    for layer in _AFTERWARDS_COLUMNS_20261227:
        (e,) = list(ka.entries_of(layer))
        assert e["kind"] == "afterwards" and e["columns"] == "ALL" and corrected[0]["placed"] == "afterwards layer: " + e["note"], layer
    replacing = [c for c in dated if c not in later and c not in corrected]     # the program's columns: each line replaces an entry of a layer that had one
    added = {c["layer"] for c in later}                  # each of these lines names one layer by its whole name
    program = {"crypto-ng-tick-program-trades": 3, "crypto-ng-tick-tape-trades": 2, "crypto-ng-tick-turns": 1}
    found = {"dipole-peaks-facts": 1, "dipole-peaks": 1, "peak-lives": 1, "research-steps": 1}        # reviewer run 1024's placings, each a dated line of its own
    assert len(replacing) == 6 + len(found) and {l: sum(c["layer"] == l for c in replacing) for l in {**program, **found}} == {**program, **found}
    head = {"packet:": ka.IN_PACKET, "afterwards layer:": ("afterwards",), "out:": ("out",)}
    for c in [c for c in replacing if c["layer"] in found]:        # each dated line says what the module does with its columns
        kinds = next(k for h, k in head.items() if c["placed"].startswith(h))
        assert c["shown_by"].startswith("found by reviewer run 1024"), c
        if c["columns"] != "all":
            names = c["columns"].split(" columns ", 1)[1].split(", ")
            got = ka.resolve(c["layer"], names)
            assert {got[n]["kind"] for n in names} <= set(kinds), (c["layer"], c["placed"])
        for e in [e for e in ka.entries_of(c["layer"]) if c["placed"].startswith("packet:") and e["kind"] in ka.IN_PACKET]:
            assert all(t in c["placed"] for t in ka.placing_columns(e)[0] + ka.placing_columns(e)[1] + ka.placing_columns(e)[2]), c
    for c in [c for c in replacing if c["layer"] in program]:
        kinds = next(k for h, k in head.items() if c["placed"].startswith(h))
        match = [e for e in ka.entries_of(c["layer"]) if e["kind"] in kinds and e["columns"] != "ALL" and "names" in e["columns"]
                 and c["columns"] == f"the {len(e['columns']['names'])} columns " + ", ".join(e["columns"]["names"])]
        assert len(match) == 1, c
        if match[0]["kind"] in ka.IN_PACKET:
            assert f"placed by {match[0]['time']}, {match[0]['pos']}" in c["placed"], c
    # those lines are the whole of the two layers' entries the program's columns have; no other layer keeps a column out
    assert [len(ka.entries_of(l)) for l in ("crypto-ng-tick-program-trades", "crypto-ng-tick-tape-trades")] == [3, 2]
    assert [e["layer"] for e in ka.ENTRIES if e["kind"] == "out"] == ["crypto-ng-tick-program-trades", "trade-renders-index"]
    # every layer the file names has an entry, and every one of this module's layers is a layer the file names
    named = {e["layer"] for e in doc["entries"]} | {l.strip() for c in doc["changes"] if c not in later for l in c["layer"].split(",")}
    first = set(ka.layers()) - added
    assert doc["layers_counted"] == 63 and len(first) == 63 and len(set(ka.layers()) - set(NOT_PLACED_YET)) == 63 + 703 and len(added - set(NOT_PLACED_YET)) == 703
    assert set(NOT_PLACED_YET) <= added                  # each of them is told as a layer that had no entry
    assert all(any(l in n or n.startswith("trade-legs-6pm-to-8pm") for n in named) for l in first)
    # the module's entries of an added layer are the file's lines: as many, in the packet or afterwards alike, the same columns by name
    for layer in added:
        lines = [c for c in later if c["layer"] == layer]
        es = list(ka.entries_of(layer))
        assert len(es) == len(lines), layer
        gone = [n for c in replacing if c["layer"] == layer and c["layer"] in found and c["placed"].startswith("afterwards layer:")
                for n in c["columns"].split(" columns ", 1)[1].split(", ")]     # moved afterwards by a later dated line of this layer
        assert not gone or layer == "research-steps"
        for c, e in zip(lines, es):
            assert c["placed"].startswith("packet:" if e["kind"] in ka.IN_PACKET else "afterwards layer:"), layer
            if e["columns"] == "ALL":
                assert c["columns"] == "all", layer
            elif "names" in e["columns"]:
                stood = [n for n in c["columns"].split(" columns ", 1)[1].split(", ") if n not in gone]
                assert c["columns"].startswith(f"the {len(stood) + len(gone)} columns ") and stood == list(e["columns"]["names"]), layer
            else:
                assert c["columns"] == f"every column except the {len(e['columns']['except_names']) + len(gone)} of the line above for this layer", layer
            if e["kind"] in ka.IN_PACKET:
                assert (f"placed by {e['time']}, {e['pos']}" if e["time"] else f"the tick at {e['pos']}") in c["placed"], layer
    # a layer's kinds of placement are the file's: a layer the file places "by ... STRICTLY" has a strict entry here
    for e in ka.ENTRIES:
        if e["strict"]:
            assert any("STRICTLY" in c["placed"] and c["layer"].split(",")[0].split(" ")[0].startswith(e["layer"][:12])
                       for c in doc["changes"]), e["layer"]


@pytest.mark.parametrize("layer", sorted(STACK_LAYERS))
def test_the_three_stack_layers_resolve_and_are_placed_by_their_own_time_and_place(layer):
    """The columns are those the plan names; where STACK_LAYERS_MADE names the folder root.stack_layers wrote into (one trade day),
    every column of that file's footer as well."""
    time_, place, named = STACK_LAYERS[layer]
    sets = [list(named) + [time_, place]]
    made = os.environ.get("STACK_LAYERS_MADE")
    if made:
        pq = pytest.importorskip("pyarrow.parquet")
        (path,) = Path(made).glob(f"{layer}-*.parquet")
        sets.append(pq.ParquetFile(path).schema_arrow.names)
        assert set(sets[0]) <= set(sets[1])
    for cols in sets:
        assert ka.split(layer, cols)["known"] == cols
    e = ka.placing_entry(layer)
    assert (e["kind"], e["time"], e["pos"], e["columns"]) == ("known", time_, place, "ALL") and len(ka.entries_of(layer)) == 1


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
