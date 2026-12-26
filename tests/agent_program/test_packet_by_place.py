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


@pytest.fixture(autouse=True)
def _layers_let_go():
    """The layers read by one check are let go before the next: three trade days of them together pass the machine's share."""
    yield
    import gc
    sp._PLANES.clear()
    sp._ROWS.clear()
    gc.collect()
    import pyarrow as pa
    pa.default_memory_pool().release_unused()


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
    in_file = {_stored(lay, i): p for i, p in enumerate(place)}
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
    assert len(got.paths) == 1
    for (path, i), tick in _laid(got, tpos).items():
        assert int(tpos[tick]) >= in_file[i], (i, in_file[i])


# ---- 6: a plane id is the place of the row in the order the rows became known, never its place in the stored file -----------------
def _state(planes, day, moment, position):
    return sp.plane_state(planes, day, moment, position)


def _expand(runs):
    return {a + k: b + k for a, b, n in runs for k in range(n)}


@pytest.mark.parametrize("day", DAYS)
def test_every_id_handed_at_a_tick_is_below_the_count_placed_at_that_tick(planes, day):
    import numpy as np
    recv, pos, rp = _last(planes, day)
    ds = np.flatnonzero(rp.in_day)
    ticks_ = [(int(rp.recv[i]), int(rp.pos[i])) for i in (ds[0], ds[len(ds) // 3], ds[len(ds) // 2], ds[-1])]
    commit, groups, _ = sp.plane_catalog(planes, day)
    wrong = []
    for key, paths in groups.items():
        lay = sp.plane_layer(planes, commit, key, paths)
        if lay is None or lay.entry is None:
            continue
        for m, p in ticks_ + [(ticks_[2][0], None)]:
            mask = lay.placed_mask(m, p)
            n = int(mask.sum())
            if n and not bool(mask[:n].all()):
                wrong.append((key, m, p, n, int(np.flatnonzero(mask)[-1])))
                break
    assert not wrong, (len(wrong), wrong[:4])


def test_every_id_still_names_its_stored_row_in_the_afterwards_file_and_nowhere_in_the_packets_part(planes):
    day = DAYS[0]
    recv, pos, rp = _last(planes, day)
    ps = _state(planes, day, recv, pos)
    assert "stored_rows" not in json.dumps(ps)
    few = ("rows", "peak-lives", "research-cases-starts-rule-opening", "dipole-peaks-facts")     # the copy of every layer's cells is heavy
    after = sp.plane_afterwards(planes, day, recv, dict(ps, layers={k: ps["layers"][k] for k in few}, not_placed=[], receipt_paths=[]), pos)
    commit, groups, _ = sp.plane_catalog(planes, day)
    moved = []
    for key in few:
        lay = sp.plane_layer(planes, commit, key, groups[key])
        got = _expand(after[f"{key}"]["stored_rows"])
        assert sorted(got) == list(range(lay.n)) == sorted(got.values()), key
        assert all(got[i] == _stored(lay, i) for i in got), key
        if any(a != b for a, b in got.items()):
            moved.append(key)
    assert {"research-cases-starts-rule-opening", "peak-lives"} <= set(moved), moved
    # the row an id names is the stored file's row the mapping gives
    import pyarrow.parquet as pq
    for key in ("research-cases-starts-rule-opening", "peak-lives"):
        lay = sp.plane_layer(planes, commit, key, groups[key])
        got = _expand(after[key]["stored_rows"])
        assert len(lay.paths) == 1
        import io
        table = pq.ParquetFile(io.BytesIO(planes.blob(commit, lay.paths[0]))).read(columns=lay.columns)
        for i in (0, lay.n // 2, ps["layers"][key]["count"] - 1):
            want = {c: sp._plain(v) for c, v in table.slice(got[i], 1).to_pylist()[0].items()}
            assert lay.row(i) == want, (key, i)


def test_the_packets_own_leak_check_names_a_layer_not_numbered_in_the_order_known(planes):
    import numpy as np
    day = DAYS[0]
    recv, pos, rp = _last(planes, day)
    k = int(np.flatnonzero(rp.in_day)[len(np.flatnonzero(rp.in_day)) // 2])
    m, p = int(rp.recv[k]), int(rp.pos[k])
    commit, groups, _ = sp.plane_catalog(planes, day)
    key = "peak-lives"
    lay = sp.plane_layer(planes, commit, key, groups[key])
    mask = lay.placed_mask(m, p)
    n = int(mask.sum())
    pk = {"moment_ns": m, "moment_position": p, "lines": [{"section": "planes", "source": f"plane:{key}:{n - 1}", "plane": key, "plane_row": None}],
          "plane_ids": {key: {"count": n, "ranges": sp._ranges(mask)}},
          "plane_source": {"commit": commit, "layers": {key: {"paths": groups[key], "sha256": lay.sha256}}}}
    assert sp.plane_leak(pk, planes) == []
    # the same rows numbered otherwise (the mask turned end for end): the check says so
    stored_pos, stored_ok = lay.pos, lay.eligible
    try:
        lay.pos, lay.eligible, lay._tvia = lay.pos[::-1].copy(), lay.eligible[::-1].copy(), None
        mask = lay.placed_mask(m, p)
        pk["plane_ids"][key]["ranges"] = sp._ranges(mask)
        got = sp.plane_leak(pk, planes)
        assert any("not numbered in the order" in x for x in got), got
    finally:
        lay.pos, lay.eligible, lay._tvia = stored_pos, stored_ok, None


# ---- 7: no receipt or picture the packet may name carries a number that counts the trade day's events ----------------------------
@pytest.mark.parametrize("day", DAYS)
def test_no_name_the_packet_may_hand_holds_three_digits_in_a_row_beyond_the_trade_day(planes, day):
    """Not the module's own pattern: any run of three digits left in a name once the trade day is taken out of it."""
    commit, groups, other = sp.plane_catalog(planes, day)
    names = [p.rsplit("/", 1)[-1] for p in other if not sp.not_for_the_packet(p)]
    assert names
    left = [n for n in names if re.search(r"[0-9]{3}", n.replace(day.replace("-", ""), "").replace(day, ""))]
    assert not left, (len(left), left[:5])


# ---- 8: the leak checks read lists and places on the tape, not only single instants ----------------------------------------------
def _since(planes, day, key, rows, moment, position):
    return sp.plane_since_rows_check(key, rows, {"moment_position": position}, moment)


def test_the_since_check_names_a_place_on_the_tape_after_the_signals_tick_and_an_instant_inside_a_list(planes):
    lay, _, _ = _lay(planes, "2023-10-02", "peak-lives")
    row = lay.row(0)
    later = max(("known_position", "end_position"), key=lambda c: row[c])
    end = int(row[later])
    who = {"id": "plane:peak-lives:0", "known_at_ns": int(lay.known[0]), "row": row}
    at = int(lay.known[0])
    assert _since(planes, "2023-10-02", "peak-lives", [who], at, end) == []
    got = _since(planes, "2023-10-02", "peak-lives", [who], at, end - 1)
    assert any("place on the tape after" in x and later in x for x in got), got
    lay, _, _ = _lay(planes, "2023-10-02", "native-episodes")
    for i in range(int(lay.placed_mask(*_last(planes, "2023-10-02")[:2]).sum())):
        nested = [(c, v) for c, v in _instants_inside(lay.row(i))]
        if nested:
            break
    column, latest = max(nested, key=lambda x: x[1])
    who = {"id": f"plane:native-episodes:{i}", "known_at_ns": 0, "row": {column.split(".")[0]: lay.row(i)[column.split(".")[0]]}}
    assert _since(planes, "2023-10-02", "native-episodes", [who], latest, None) == []
    got = _since(planes, "2023-10-02", "native-episodes", [who], latest - 1, None)
    assert any("instant after the moment" in x for x in got), got


def _instants_inside(row):
    """(column, instant) for every instant held inside a list or a struct of the row."""
    def walk(v, inside):
        if isinstance(v, dict):
            for x in v.values():
                yield from walk(x, True)
        elif isinstance(v, list):
            for x in v:
                yield from walk(x, True)
        elif inside and isinstance(v, int) and sp.EPOCH_LO <= v < sp.EPOCH_HI:
            yield v
    for c, v in row.items():
        for t in walk(v, False):
            yield c, t


@pytest.mark.parametrize("day", DAYS)
def test_the_newest_row_of_every_layer_passes_the_check_at_real_ticks(planes, day):
    """No false alarm and no breach: at the first, a third, the middle and the last tick of the trade day."""
    import numpy as np
    recv, pos, rp = _last(planes, day)
    ds = np.flatnonzero(rp.in_day)
    commit, groups, _ = sp.plane_catalog(planes, day)
    wrong = []
    for k in (ds[0], ds[len(ds) // 3], ds[len(ds) // 2], ds[-1]):
        m, p = int(rp.recv[k]), int(rp.pos[k])
        ps = sp.plane_state(planes, day, m, p)
        for key, info in ps["layers"].items():
            if info["count"]:
                lay = sp.plane_layer(planes, commit, key, groups[key])
                late = sp.late_cells(lay.row(info["newest"]), m, p)
                if late[0] or late[1]:
                    wrong.append((key, m, p, late))
    assert not wrong, (len(wrong), wrong[:4])


# ---- 9: nothing is cut: a state row, a program's error ---------------------------------------------------------------------------
def test_a_long_state_row_and_a_long_program_error_are_given_whole(planes, tmp_path):
    lay, _, _ = _lay(planes, "2023-10-02", "rows")
    value = {"row": lay.row(0)}                                     # a real stored row, well past four hundred characters
    text = json.dumps(value, sort_keys=True, ensure_ascii=False)
    assert len(text) > 400
    assert sp.state_row_text("layer", "path", value) == f"{sp.state_row_id('layer', 'path')} | {text}"
    from tools.decider import serve
    program = tmp_path / "raises.py"
    program.write_text(f"raise ValueError({text!r})\n")            # the same real row, as the words of an error
    got, reason = serve.run_program(program, {}, 60)
    assert got is None and reason.startswith("the program raised: ValueError: ") and reason.endswith(text), reason[-200:]


def test_the_number_of_runs_the_foot_no_longer_gives_is_in_the_afterwards_file(planes):
    from tools.kgraph.store import GraphStore
    root = Path(os.environ.get("MARKETS_DATA", "/home/user/markets-data"))
    if not (root / "graph").is_dir():
        pytest.skip("no markets-data checkout with a graph")
    figures = sp.afterwards_layers(GraphStore(root), "2023-10-02", _last(planes, "2023-10-02")[0])["figures_left_out_of_the_packet"]
    assert figures["number_of_runs_of_this_tape"] == len(figures["runs_of_this_tape"])


# ---- K-a: the end times of peak-lives are stored rounded: that alone is no breach, a truly later value still is -------------------
ASKED = 1696199446623270290          # the nanosecond of a real question of trade day 2023-10-02 (reviewer run 1024)


def test_a_rounded_end_time_of_a_peak_life_is_no_breach_and_a_truly_later_value_still_is(planes):
    import numpy as np
    day = DAYS[0]
    _, _, rp = _last(planes, day)
    position = int(rp.pos[np.flatnonzero(rp.in_day & (rp.recv <= ASKED))[-1]])
    ps = sp.plane_state(planes, day, ASKED, position)
    rows = [r for chunk in sp.plane_since_layer(planes, ps, "peak-lives", None, ASKED, position) for r in chunk]
    rounded = [r for r in rows if r["row"]["end_received_time_ns"] is not None and r["row"]["end_received_time_ns"] > ASKED]
    assert rounded and all(r["row"]["end_received_time_ns"] - ASKED <= 128 and r["row"]["end_position"] <= position for r in rounded)
    doc = {"moment_position": position}
    assert sp.plane_since_rows_check("peak-lives", rows, doc, ASKED) == []
    commit, groups, _ = sp.plane_catalog(planes, day)
    lay = sp.plane_layer(planes, commit, "peak-lives", groups["peak-lives"])
    n = int(rounded[0]["id"].rsplit(":", 1)[1])
    pk = {"moment_ns": ASKED, "moment_position": position, "plane_ids": {"peak-lives": ps["layers"]["peak-lives"]},
          "plane_source": {"commit": commit, "layers": {"peak-lives": ps["layers"]["peak-lives"]}},
          "lines": [{"section": "planes", "source": sp.plane_id("peak-lives", n), "plane": "peak-lives", "plane_row": n,
                     "known_at_ns": int(lay.known[n]), "text": sp.plane_row_text(lay, "peak-lives", n)}]}
    assert sp.plane_leak(pk, planes) == []
    # truly later: the same real row against a tick before its end by more than the rounding, and another time by one nanosecond
    row = rounded[0]
    end, known = row["row"]["end_received_time_ns"], row["row"]["known_received_time_ns"]
    got = sp.plane_since_rows_check("peak-lives", [row], doc, end - 1000)
    assert any("instant after the moment" in x and "end_received_time_ns" in x for x in got), got
    got = sp.plane_since_rows_check("peak-lives", [row], doc, known - 1)
    assert any("instant after the moment" in x and "known_received_time_ns" in x for x in got), got
    # the comparison as doubles is for this layer's two columns only
    other = {"id": "plane:rows:0", "known_at_ns": 0, "row": {"end_received_time_ns": end}}
    got = sp.plane_since_rows_check("rows", [other], {"moment_position": position}, ASKED)
    assert any("instant after the moment in end_received_time_ns" in x for x in got), got
