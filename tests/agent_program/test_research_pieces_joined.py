"""Checks of tools/decider/research_pieces_joined.py (run 470 P8) on the REAL stored data of the three research trade days: the P5 table of each trade day
(made here by tools.decider.research_rules_pieces from the stored rules-say table) and the stored combine pieces (dipole and exhaustion at the start)."""
import collections
import csv
import os
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from tools.decider import research_pieces_joined as pj
from tools.decider import research_rules_pieces as rp

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = ("20231002", "20231003", "20231017")
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "combine").exists() for d in DAYS),
                                reason="the stored rules-say tables and combine pieces of the three trade days are not on this machine")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    root = tmp_path_factory.mktemp("pieces")
    for d in DAYS:
        rp.run(ROWS / d, root / d)
    out = root / "joined"
    pj.run(root, ROWS, out)
    tr = {d: list(csv.DictReader(open(root / d / f"research-pieces-trades-{d}.csv"))) for d in DAYS}
    rd = lambda n: list(csv.DictReader(open(out / n)))
    return dict(tr=tr, joined=rd("research-pieces-joined.csv"), jt=rd("research-pieces-joined-trades.csv"), gaps=rd("research-pieces-gaps.csv"),
                first=rd("research-pieces-first-exit.csv"), root=root, out=out)


def _tokens(cells):
    return {x.strip() for c in cells for x in c.split(";") if x.strip()}


def _kinds(r):
    """A plain second read of one trade's pieces on its side: entry (at or before the start), hold (while open), exit (while open or at the end tick)."""
    e = _tokens([r["entry_pieces_on_its_side_at_or_before_the_start"]])
    h = _tokens([r[f"hold_pieces_on_its_side_open_{p}_part"] for p in ("first", "middle", "last")])
    x = _tokens([r[f"exit_pieces_on_its_side_open_{p}_part"] for p in ("first", "middle", "last")] + [r["exit_pieces_on_its_side_end_tick"]])
    return e, h, x


def test_a_pair_or_triple_lists_the_trades_it_speaks_together_on_and_equals_a_plain_read(made):
    for d in DAYS:
        mine = [r for r in made["jt"] if r["trade_day"] == d]
        plain = collections.defaultdict(set)
        for r in made["tr"][d]:
            e, h, x = _kinds(r)
            for a in e:
                for b in h:
                    plain[("entry " + a, "hold " + b)].add(r["trade"])
                for c in x:
                    plain[("entry " + a, "exit " + c)].add(r["trade"])
            for b in h:
                for c in x:
                    plain[("hold " + b, "exit " + c)].add(r["trade"])
                    for a in e:
                        plain[("entry " + a, "hold " + b, "exit " + c)].add(r["trade"])
        got = collections.defaultdict(set)
        for r in mine:
            got[tuple(r["combination"].split(" + "))].add(r["trade"])
        assert got == plain, d
        assert any(len(k) == 3 for k in got)                                       # a triple occurs on every trade day


def test_the_combination_table_has_the_thirds_by_all_three_lengths_the_endings_and_whether_the_larger_third_is_the_same_on_all_three_days(made):
    for r in made["joined"]:
        for d in DAYS:
            n = int(r[f"trades_{d}"])
            for m in ("ticks", "tape_trades", "seconds"):
                assert sum(int(x) for x in r[f"third_by_{m}_{d}"].split("|")) == n
            assert sum(int(x) for x in r[f"kind_of_ending_{d}"].split("|")) == n
        for m in ("ticks", "tape_trades", "seconds"):
            larger = [r[f"larger_third_by_{m}_{d}"] for d in DAYS]
            want = ("not on all three trade days" if any(int(r[f"trades_{d}"]) == 0 for d in DAYS) else
                    "too few to say" if any(int(r[f"trades_{d}"]) < 15 for d in DAYS) else
                    "yes" if len(set(larger)) == 1 and "tie" not in larger else "no")
            assert r[f"larger_third_the_same_by_{m}"] == want


def test_the_gaps_count_the_trades_with_no_piece_of_a_kind_on_their_side_and_say_what_stands_at_their_start(made):
    want = {"20231002": 1742, "20231003": 1820, "20231017": 1624}
    for d in DAYS:
        g = [r for r in made["gaps"] if r["trade_day"] == d and r["gap_kind"] == "entry" and r["what"] == "the dipole's side at the start"]
        assert sum(int(r["trades_in_the_gap"]) for r in g) == want[d]
        pieces = pq.read_table(ROWS / d / "afterwards" / "combine" / f"research-combine-pieces-{d}.parquet",
                               columns=["trade", "calc-research_columns.dipole_60s | relative to the trade"]).to_pydict()
        by = dict(zip(pieces["trade"], pieces["calc-research_columns.dipole_60s | relative to the trade"]))
        plain = collections.Counter(by[int(r["trade"])] for r in made["tr"][d] if not r["entry_pieces_on_its_side_at_or_before_the_start"])
        assert {r["key"]: int(r["trades_in_the_gap"]) for r in g} == dict(plain)
        for kind in ("entry", "hold", "exit"):
            tot = sum(int(r["trades_in_the_gap"]) for r in made["gaps"] if r["trade_day"] == d and r["gap_kind"] == kind and r["what"] == "direction, third by ticks, kind of ending")
            e, h, x = zip(*[_kinds(r) for r in made["tr"][d]])
            have = {"entry": e, "hold": h, "exit": x}[kind]
            assert tot == sum(not s for s in have)


def test_the_first_exit_on_its_side_is_counted_in_the_trades_own_thirds_and_every_trade_with_one_is_counted_once(made):
    for d in DAYS:
        mine = [r for r in made["first"] if r["trade_day"] == d]
        with_one = sum(1 for r in made["tr"][d] if r["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] != "")
        assert sum(int(r["trades"]) for r in mine if r["what"] == "where the first exit piece on its side spoke") == with_one
        assert sum(int(r["trades"]) for r in mine if r["what"] == "no exit piece on its side after the start tick") == len(made["tr"][d]) - with_one
        more = sum(1 for r in made["tr"][d] if r["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] != ""
                   and int(r["ticks_before_its_end_of_the_first_exit_piece_on_its_side"]) > int(r["open_ticks_between_start_and_end"]) // 3)
        assert sum(int(r["trades"]) for r in mine if r["what"] == pj.WENT_ON) == more


# ---------------------------------------------------------------- run 470, reviewer 471's R4 and R5
def test_a_larger_third_is_said_too_few_to_say_where_a_trade_day_holds_fewer_trades_than_the_three_thirds(made):
    r = [x for x in made["joined"] if all(int(x[f"trades_{d}"]) > 0 for d in DAYS) and any(int(x[f"trades_{d}"]) < 15 for d in DAYS)]
    assert r and all(x[f"larger_third_the_same_by_{m}"] == "too few to say" for x in r for m in ("ticks", "tape_trades", "seconds"))
    big = [x for x in made["joined"] if all(int(x[f"trades_{d}"]) >= 15 for d in DAYS)]
    assert big and all(x["larger_third_the_same_by_ticks"] in ("yes", "no") for x in big)


def test_the_first_exit_is_counted_by_the_ticks_that_came_after_it_in_thirds_of_that_count(made):
    for d in DAYS:
        mine = [r for r in made["first"] if r["trade_day"] == d and r["what"] == pj.TICKS_AFTER]
        with_one = sum(1 for r in made["tr"][d] if r["ticks_before_its_end_of_the_first_exit_piece_on_its_side"] != "")
        assert sum(int(r["trades"]) for r in mine) == with_one and {r["part_of_the_trade"] for r in mine} <= {"fewest ticks after", "middle", "most ticks after"}
        k = with_one // 3
        by = collections.Counter()
        for r in mine:
            by[r["part_of_the_trade"]] += int(r["trades"])
        assert by["fewest ticks after"] == k and by["most ticks after"] == k
    head = (made["out"] / "research-pieces-joined-READ-FIRST.txt").read_text()
    assert "the union of that rule's fires since its previous close" in head and "by construction" in head and "last part or at the end tick" in head
