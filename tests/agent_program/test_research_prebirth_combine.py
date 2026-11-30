"""Checks of tools/decider/research_prebirth_combine.py (run 470 P10) on the REAL stored files of the three research trade days: the pre-birth lines of P9, the stored
afterwards quote columns, and plain second reads of them made in the checks. One run over the three trade days is made once for the file."""
import collections
import csv
import json
import os
from pathlib import Path

import pytest

from root import checks
from tools.decider import research_combine as rc
from tools.decider import research_prebirth as pb
from tools.decider import research_prebirth_combine as pc

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "research-after").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("pbc")
    got = pc.run(ROWS, out)
    rd = lambda n: list(csv.DictReader(open(out / n)))
    return dict(out=out, got=got, lines=got["lines"], rd=rd)


def test_the_base_exceptions_each_trade_on_its_own_line_equal_a_plain_read_by_ticks_tape_trades_and_seconds(made):
    rows = made["rd"]("research-prebirth-combine-exceptions.csv")
    for d in DAYS:
        for m, f in (("ticks", "third_by_ticks"), ("trades", "third_by_tape_trades"), ("seconds", "third_by_seconds")):
            plain = {l["trade"] for l in made["lines"][d] if (l[pc.BASE] == "other" and l[f] == "shortest") or (l[pc.BASE] == "own" and l[f] == "longest")}
            mine = {int(r["trade"]) for r in rows if r["trade_day"] == d and r["length_measure"] == m}
            assert mine == plain and plain, (d, m)
    assert pc.CAUTIONS[0].startswith("the stored program's own start rule reads the 60-second lean") and "own ending" in pc.CAUTIONS[1]
    assert all(c in (made["out"] / "research-prebirth-combine-READ-FIRST.txt").read_text() for c in pc.CAUTIONS)


def test_the_exceptions_a_second_piece_moves_equal_a_plain_read_of_the_trades_that_share_its_joint_value(made):
    day = "20231002"
    pieces = made["got"]["pieces"][day]
    value = pieces[pc.BASE]
    order = made["got"]["analysis"][day]["order"]
    for m, key in rc.MEASURES:
        third = pieces[key]
        for d in ("up", "down"):
            ex = set(made["got"]["analysis"][day]["exceptions"][m][d])
            for r in order[m][d]["ordered"][:12]:
                name = r["reading"]
                plain = 0
                for t in ex:
                    same = [u for u in range(len(value)) if u != t and pieces["direction"][u] == d and value[u] == value[t] and pieces[name][u] == pieces[name][t]]
                    s, l = sum(third[u] == "shortest" for u in same), sum(third[u] == "longest" for u in same)
                    plain += (third[t] == "shortest" and s > l) or (third[t] == "longest" and l > s)
                assert plain == r["moved"], (m, d, name)


def _plain_counts(p, measure, direction, base_value, reading=None, reading_value=None, laid_on=None):
    key = dict(rc.MEASURES)[measure]
    c = [0, 0, 0]
    for t in range(len(p["trade"])):
        if laid_on is not None and p[laid_on][t] in (pc.CANNOT, pc.NOT_LAID):
            continue                                        # the base alone for the SAME trades the reading is laid on
        if p["direction"][t] == direction and p[pc.BASE][t] == base_value and (reading is None or p[reading][t] == reading_value):
            c[rc.THIRDS.index(p[key][t])] += 1
    return c


def _plain_move(cell, base):
    if sum(cell) < 15:
        return "too few to say"
    a, b = cell[0] * base[2], cell[2] * base[0]
    return "toward the shortest" if a > b else "toward the longest" if a < b else "no move"


def test_found_on_one_trade_day_and_counted_on_each_other_the_found_here_and_base_alone_counts_are_recounted_and_the_word_is_the_movement_from_the_base(made):
    rows = made["rd"]("research-prebirth-combine-six-pairs.csv")
    assert rows and {"found_20231002_here_20231003", "found_20231017_here_20231002"} <= set(rows[0])
    pieces = made["got"]["pieces"]
    checked = 0
    for r in rows:
        for a, b in ((x, y) for x in DAYS for y in DAYS if x != y):
            w, c, ba = r[f"found_{a}_here_{b}"], r[f"found_{a}_here_{b}_counts"], r[f"found_{a}_here_{b}_base_alone"]
            if not w or not c:
                continue
            f, h = (json.loads(x.strip()) for x in c.replace("found ", "").split(" here "))
            bf, bh = (json.loads(x.strip()) for x in ba.replace("found ", "").split(" here "))
            m, d, base, rd, rv = r["length_measure"], r["direction"], r["base_value"], r["reading"], r["reading_value"]
            assert rv not in (pc.CANNOT, pc.NOT_LAID)
            assert bf == _plain_counts(pieces[a], m, d, base, laid_on=rd) and (rd not in pieces[b] or bh == _plain_counts(pieces[b], m, d, base, laid_on=rd)), (rd, a, b)
            assert f == _plain_counts(pieces[a], m, d, base, rd, rv), (rd, a, b, "found")
            if rd in pieces[b]:
                assert h == _plain_counts(pieces[b], m, d, base, rd, rv), (rd, a, b, "here")
            mf, mh = _plain_move(f, bf), _plain_move(h, bh)
            if sum(h) and rd in pieces[b]:
                if "too few to say" in (mf, mh):
                    assert w == "too few to say"
                elif "no move" in (mf, mh):
                    assert w == pc.NO_MOVE
                else:
                    assert w == (pc.SAME if mf == mh else pc.OTHER)
                checked += 1
    assert checked > 100
    for r in rows:
        ok = all(r[f"found_{a}_here_{b}"] == pc.SAME for a in DAYS for b in DAYS if a != b)
        assert (r["leans_the_same_way_on_all_six_pairs"] == "yes") == ok


def test_the_reading_level_word_qualifies_equals_the_six_pairs_file(made):
    rows = made["rd"]("research-prebirth-combine-six-pairs.csv")
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        for a in DAYS:
            for b in DAYS:
                if a != b and r[f"found_{a}_here_{b}"]:
                    by[(r["length_measure"], r["direction"], r["reading"])][(a, b)].append(r[f"found_{a}_here_{b}"])
    sec = made["rd"]("research-prebirth-combine-second-pieces.csv")
    assert sec
    for r in sec:
        pairs = by[(r["length_measure"], r["direction"], r["reading"])]
        want = all(pc.SAME in pairs.get((a, b), []) and pc.OTHER not in pairs.get((a, b), []) for a in DAYS for b in DAYS if a != b)
        assert (r["leans_the_same_way_on_all_six_pairs"] == "yes") == want, r["reading"]


def test_a_reading_that_is_the_bases_own_fact_again_cannot_be_a_second_piece_and_a_stretch_is_laid_only_inside_the_gap_trades(made):
    for d in DAYS:
        lines, p = made["lines"][d], made["got"]["pieces"][d]
        own = 0
        for i, l in enumerate(lines):
            base = (l["dipole 60s | tick before the start | read moment ns"], l["dipole 60s | tick before the start | read position"])
            for mi, mom in enumerate(pb.MOMENTS):
                for tail in ("side", "change", pb.AM_BEFORE):
                    key = f"dipole 60s | {mom} | {tail}"
                    if key == pc.BASE:
                        continue
                    same = (mi == 0 and tail != "side") or (mi > 0 and (l[f"dipole 60s | {mom} | read moment ns"], l[f"dipole 60s | {mom} | read position"]) == base and base[0] != "")
                    assert (p[key][i] == pc.CANNOT) == same, (d, l["trade"], key)
                    own += same
        assert own > 100
        for i, l in enumerate(lines):
            nogap = l["trade_before"] != "" and l["gap_ticks"] == 0
            assert p["trade before | began at the tick after the trade before ended, or after a gap"][i] == ("none" if l["trade_before"] == "" else "no gap" if nogap else "a gap")
            for k, v in p.items():
                if k.startswith("stretch | "):
                    assert (v[i] == pc.NOT_LAID) == nogap, (d, l["trade"], k)
        assert not any(pb.AM_DAY in k for k in p)


def test_a_piece_carried_to_a_third_piece_leans_the_same_way_on_all_six_pairs_and_every_exception_is_listed_row_by_row(made):
    sec = made["rd"]("research-prebirth-combine-second-pieces.csv")
    qualified = {(r["length_measure"], r["direction"], r["reading"]) for r in sec if r["leans_the_same_way_on_all_six_pairs"] == "yes"}
    third = made["rd"]("research-prebirth-combine-third-pieces.csv")
    assert {(r["length_measure"], r["direction"], r["second_piece"]) for r in third} <= qualified
    un = made["rd"]("research-prebirth-combine-unexplained.csv")
    for d in DAYS:
        for m, _k in rc.MEASURES:
            for dr in ("up", "down"):
                n = len(made["got"]["analysis"][d]["exceptions"][m][dr])
                assert sum(1 for r in un if (r["trade_day"], r["length_measure"], r["direction"]) == (d, m, dr)) == n
    for r in un:
        for name in filter(None, r["moved_by_pieces_that_lean_the_same_way_on_all_six_pairs"].split(" ; ")):
            assert (r["length_measure"], r["direction"], name) in qualified
        assert (r["still_unexplained"] == "yes") == (r["moved_by_pieces_that_lean_the_same_way_on_all_six_pairs"] == "")


def test_the_quote_result_is_said_relative_to_the_trades_side_and_the_counts_equal_a_plain_read(made):
    import pyarrow.parquet as pq
    d = "20231002"
    rows = made["rd"]("research-prebirth-combine-quote-counts.csv")
    after = {}
    for f in sorted((ROWS / d / "afterwards" / "research-after").glob(f"after-ticks-{d}-part*.parquet")):
        t = pq.read_table(f, columns=["after.position_on_tape", "after.best_bid.next_change_direction"]).to_pydict()
        after.update(zip(t["after.position_on_tape"], t["after.best_bid.next_change_direction"]))
    plain = collections.Counter()
    for l in made["lines"][d]:
        w = after.get(l["onset_position_on_tape"])
        word = "none" if w not in ("up", "down") else "with" if (w == "up") == (l["side"] == "buy") else "against"
        plain[(l["direction"], l[pc.BASE], word)] += 1
    mine = {(r["direction"], r["base_value"], r["result_word"]): int(r["trades"]) for r in rows
            if r["trade_day"] == d and r["result"] == pc.RESULTS[0][0]}
    assert mine == dict(plain) and plain
    assert made["rd"]("research-prebirth-combine-quote-laid.csv")


def test_the_output_is_refused_inside_the_daily_files(tmp_path):
    with pytest.raises(checks.CheckFailed):
        pc.run(ROWS, ROWS / "20231002" / "afterwards" / "x")
