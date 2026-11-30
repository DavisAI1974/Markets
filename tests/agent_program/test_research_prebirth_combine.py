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


def test_found_on_one_trade_day_and_counted_on_each_other_each_pair_has_its_own_columns_and_the_word_is_the_plain_count(made):
    rows = made["rd"]("research-prebirth-combine-six-pairs.csv")
    assert rows and {"found_20231002_here_20231003", "found_20231017_here_20231002"} <= set(rows[0])
    pieces = made["got"]["pieces"]
    lean = lambda s, l: "longest" if l > s else "shortest" if s > l else None
    third_key = dict(rc.MEASURES)
    checked = 0
    for r in rows:
        for a, b in ((x, y) for x in DAYS for y in DAYS if x != y):
            w, c = r[f"found_{a}_here_{b}"], r[f"found_{a}_here_{b}_counts"]
            if not w or not c:
                continue
            f, h = (json.loads(x.strip()) for x in c.replace("found ", "").split(" here "))
            if r["reading"] in pieces[b] and sum(h):
                p = pieces[b]
                here = [0, 0, 0]
                for t in range(len(p["trade"])):
                    if p["direction"][t] == r["direction"] and p[pc.BASE][t] == r["base_value"] and p[r["reading"]][t] == r["reading_value"]:
                        here[rc.THIRDS.index(p[third_key[r["length_measure"]]][t])] += 1
                assert here == h, (r["reading"], a, b)
                fl, hl = lean(f[0], f[2]), lean(h[0], h[2])
                assert w == ("no lean on one or both days" if fl is None or hl is None else "the same way" if fl == hl else "the other way")
                checked += 1
    assert checked > 100
    for r in rows:
        ok = all(r[f"found_{a}_here_{b}"] == "the same way" for a in DAYS for b in DAYS if a != b)
        assert (r["leans_the_same_way_on_all_six_pairs"] == "yes") == ok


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
