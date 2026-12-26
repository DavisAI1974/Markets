"""Tickets 44 and 50, the ten points of reviewer run 1024. Real stored files of the three research trade days only (the record
branches, and the same files unpacked for the feeder and the research table); nothing is written beside them."""

import glob
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.kgraph import known_at as ka
from tools.kgraph import signal_packet as sp

DAYS = ("2023-10-02", "2023-10-03", "2023-10-17")           # trade day 2023-10-18 is not opened
ROWS = Path(os.environ.get("MARKETS_ROWS", "/home/user/out/rows"))


@pytest.fixture(scope="module")
def planes():
    cands = [os.environ.get("MARKETS_PLANES_GIT"), str(Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data")) / ".git")]
    for c in cands:
        if c and Path(c).exists():
            src = sp.PlaneSource(c)
            if all(src.commit(d) for d in DAYS):
                return src
    pytest.skip("no git dir holds the three record branches (set MARKETS_PLANES_GIT)")


def _lay(planes, day, key):
    commit, groups, _ = sp.plane_catalog(planes, day)
    return sp.plane_layer(planes, commit, key, groups[key]), groups[key], commit


def _last(planes, day):
    """(received time, position) of the trade day's last stored tick, and the rows plane."""
    import numpy as np
    commit = planes.commit(day)
    rp = sp.rows_plane(planes, commit)
    i = int(np.flatnonzero(rp.in_day)[-1])
    return int(rp.recv[i]), int(rp.pos[i]), rp


def _stored(lay, i):
    """The stored file's row number of a layer's row number (the same where the layer is stored in the order it became known)."""
    return int(i) if getattr(lay, "stored", None) is None else int(lay.stored[i])


def _disk(day, name):
    paths = sorted(glob.glob(str(ROWS / day.replace("-", "") / "**" / f"{name}*.parquet"), recursive=True))
    paths = [Path(p) for p in paths if re.fullmatch(rf"{re.escape(name)}-{day.replace('-', '')}(-part\d+)?\.parquet", Path(p).name)]
    if not paths:
        pytest.skip(f"the unpacked files of {day} are not under {ROWS}")
    return paths


@pytest.fixture(scope="module")
def ticks():
    """{trade day: (positions, received times)} of the unpacked stored rows labelled trade day."""
    import numpy as np
    import pyarrow.parquet as pq

    def get(day):
        pos, rec = [], []
        for p in _disk(day, "rows"):
            t = pq.read_table(p, columns=["position_on_tape", "received_time_ns", "row_label"]).to_pydict()
            keep = np.array([x == "trade day" for x in t["row_label"]])
            pos.append(np.array(t["position_on_tape"], np.int64)[keep])
            rec.append(np.array(t["received_time_ns"], np.int64)[keep])
        return np.concatenate(pos), np.concatenate(rec)

    done = {}
    return lambda day: done.setdefault(day, get(day))


def _feeder_rows(day, layer):
    """The feeder's own placing of one fact layer's stored files: [(key, row, handed)], and what it names as not placed."""
    from tools.decider import feed_rows as fr
    entry = ka.placing_entry(layer)
    me = SimpleNamespace(not_handed={})
    spec = dict(layer=layer, paths=_disk(day, layer), entry=entry, columns=[])
    return fr.Walk._fact_rows(me, spec), me.not_handed


def _research(day, layer, tpos, trec):
    import numpy as np
    from root import research_steps as rs
    return rs.Layer(layer, _disk(day, layer), np.arange(len(tpos)), tpos, trec)


def _laid(layer_obj, tpos):
    """{(file, row in file): the tick it is laid at}."""
    out, k = {}, 0
    for path, hit in layer_obj.matched:
        for i in hit.tolist():
            out[(str(path), i)] = layer_obj.tick_of[k]
            k += 1
    return out


# ---- 1: dipole-peaks-facts: a row's moment is the later of its known time and native_recognized_ns where it is filled --------------
FACTS = "dipole-peaks-facts"
LATER_ROWS = dict(zip(DAYS, (0, 2, 2)))
PLACED_AT_LAST = dict(zip(DAYS, (11007, 12241, 10099)))


@pytest.mark.parametrize("day", DAYS)
def test_a_dipole_fact_holding_a_later_recognition_is_placed_by_it_by_all_three_readers(planes, ticks, day):
    import numpy as np
    lay, paths, commit = _lay(planes, day, FACTS)
    recv, pos, _ = _last(planes, day)
    stored = lay.rows_at(range(lay.n), columns=["known_received_time_ns", "native_recognized_ns"])
    moved = sum(int(lay.known[i]) != r["known_received_time_ns"] for i, r in enumerate(stored))
    assert moved == LATER_ROWS[day]
    mask = lay.placed_mask(recv, pos)
    assert int(mask.sum()) == PLACED_AT_LAST[day]
    assert not [i for i in np.flatnonzero(mask) if (stored[i]["native_recognized_ns"] or 0) > recv]
    # the feeder: the same rows are not handed by the last tick
    from tools.decider import feed_rows as fr
    items, _ = _feeder_rows(day, FACTS)
    entry = ka.placing_entry(FACTS)
    assert sum(fr.Walk._known(None, entry, key, recv, pos) for key, _, _ in items) == PLACED_AT_LAST[day]
    # the research table: the same
    tpos, trec = ticks(day)
    got = _research(day, FACTS, tpos, trec)
    assert got.unplaced == LATER_ROWS[day] and len(got.tick_of) == PLACED_AT_LAST[day]


# ---- 2: dipole-peaks: the count of facts known at a tick takes in facts made at the end of the tape ------------------------------
def test_the_count_of_dipole_facts_known_at_a_tick_is_kept_afterwards(planes):
    for day in DAYS:
        lay, _, _ = _lay(planes, day, "dipole-peaks")
        assert "dipole_peak_facts_known" in lay.columns_afterwards and "dipole_peak_facts_known" not in lay.columns
        assert lay.columns == ["position_on_tape"]


# ---- 3: peak-lives is placed by its own places on the tape: its stored end times are rounded --------------------------------------
@pytest.mark.parametrize("day", DAYS)
def test_a_peak_life_is_never_placed_before_its_end_place_on_the_tape(planes, ticks, day):
    import numpy as np
    lay, _, _ = _lay(planes, day, "peak-lives")
    recv, pos, rp = _last(planes, day)
    rows = lay.rows_at(range(lay.n), columns=["known_position", "end_position"])
    place = [max(int(r["known_position"]), int(r["end_position"])) if r["known_position"] is not None
             and r["end_position"] is not None else None for r in rows]
    assert [None if p < 0 else int(p) for p in lay.pos] == place
    # at any tick before the later place, the row is not placed, a tick of the same nanosecond among them
    day_pos, day_recv = rp.pos[rp.in_day], rp.recv[rp.in_day]
    early = []
    for i, p in enumerate(place):
        k = int(np.searchsorted(day_pos, p)) if p is not None else 0
        if p is not None and k > 0 and k < len(day_pos) and lay.placed_mask(int(day_recv[k - 1]), int(day_pos[k - 1]))[i]:
            early.append(i)
    assert not early, (len(early), early[:3])
    from tools.decider import feed_rows as fr
    entry = ka.placing_entry("peak-lives")
    items, _ = _feeder_rows(day, "peak-lives")
    for key, row, _ in items:
        p = max(int(row["known_position"]), int(row["end_position"]))
        assert fr.Walk._known(None, entry, key, recv, p) and not fr.Walk._known(None, entry, key, recv, p - 1)
    tpos, trec = ticks(day)
    got = _research(day, "peak-lives", tpos, trec)
    for (path, i), tick in _laid(got, tpos).items():
        assert int(tpos[tick]) >= place[i], (i, place[i])
