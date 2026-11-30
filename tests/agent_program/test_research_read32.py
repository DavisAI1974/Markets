"""Checks of tools/decider/research_read32.py on the REAL stored combine outputs of trade days 2023-10-02, 2023-10-03 and 2023-10-17
(/home/user/out/rows/<day>/afterwards/combine/) against the main session's scratch read (/home/user/out/briefs/scratch-read32b.out).
A check is skipped, with its reason, where they are not on the machine."""
import csv
import os
import re
from pathlib import Path

import pytest

from root import checks
from tools.decider import research_read32 as r32d

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
SCRATCH = Path(os.environ.get("RESEARCH_SCRATCH_OUT", "/home/user/out/briefs/scratch-read32b.out"))
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "combine").exists() for d in r32d.DAYS) or not SCRATCH.exists(),
                                reason="the stored combine outputs of the three trade days or the scratch output are not on this machine")

LINE = re.compile(r"^ {6}(.{60}) moved\s+(\d+),\s+(\d+),\s+(\d+)\s+overall place\s+(\d+),\s*(\d+),\s*(\d+)\s+laid over (\d+) pairs: "
                  r"joint values same (\d+), other (\d+), no lean/absent (\d+)$")


def short(n):
    return (n.replace("its condition holds at this tick (the platform's function, this tick and the tick before)", "holds")
            .replace("calc-research_columns.", "").replace("calc-quote_runs.", "").replace("change since the tick before: ", "chg "))[:60]


def scratch_figures():
    out, base, dr, meas = {}, None, None, None
    for ln in SCRATCH.read_text().splitlines():
        m = re.match(r"^== base (\S+) \| (\w+)$", ln)
        if m:
            base, dr = m.groups()
            continue
        m = re.match(r"^  by (\w+):", ln)
        if m:
            meas = m.group(1)
            continue
        m = LINE.match(ln)
        if m:
            g = m.groups()
            out[(base, dr, meas, g[0].rstrip())] = tuple(int(x) for x in g[1:])
    return out


@pytest.fixture(scope="module")
def rows():
    return r32d.read(ROWS)


def pair_sums(r):
    keys = [(a, b) for a, b in r32d.pairs_of()]
    got = [[r[f"found_{a}_laid_{b}_{w}"] for w in ("same_way", "other_way", "no_lean_or_absent")] for a, b in keys]
    return keys, got


def test_the_kept_read_reproduces_the_scratch_figures_on_the_stored_outputs(rows):
    want = scratch_figures()
    assert len(want) == sum(1 for ln in SCRATCH.read_text().splitlines() if LINE.match(ln)) > 50     # every scratch line parsed
    mine = {}
    for r in rows:
        if r["moves_on_all_three_days"] != "yes":
            continue
        keys, got = pair_sums(r)
        have = [g for g in got if g[0] != ""]
        d = r32d.DAYS
        mine[(r["base"], r["direction"], r["length_measure"], short(r["reading"]).rstrip())] = (
            *[int(r[f"moved_{x}"]) for x in d], *[int(r[f"place_overall_{x}"]) for x in d], len(have),
            sum(g[0] for g in have), sum(g[1] for g in have), sum(g[2] for g in have))
    assert mine == want


def test_each_pair_of_trade_days_is_on_its_own_row_and_equals_a_plain_count_of_the_laid_file(rows):
    assert all(len(pair_sums(r)[0]) == 6 for r in rows)
    r = next(x for x in rows if x["moves_on_all_three_days"] == "yes" and all(g[0] != "" for g in pair_sums(x)[1]))
    for a, b in r32d.pairs_of():
        f = ROWS / b / "afterwards" / "combine" / f"research-combine-laid-{r['base']}-from-{a}-on-{b}.csv"
        lines = [x for x in csv.DictReader(open(f)) if x["block"] == "the 32 list" and x["length_measure"] == r["length_measure"]
                 and x["direction"] == r["direction"] and x["reading"] == r["reading"]]
        assert int(r[f"found_{a}_laid_{b}_same_way"]) == sum(x["word"] == r32d.SAME for x in lines)
        assert int(r[f"found_{a}_laid_{b}_other_way"]) == sum(x["word"] == r32d.OTHER for x in lines)
        assert int(r[f"found_{a}_laid_{b}_no_lean_or_absent"]) == sum(x["word"] not in (r32d.SAME, r32d.OTHER) for x in lines)
        assert sum(int(r[f"found_{a}_laid_{b}_{w}"]) for w in ("same_way", "other_way", "no_lean_or_absent")) == len(lines)


def test_a_reading_that_moves_on_only_some_days_is_kept_and_says_so(rows):
    some = [r for r in rows if r["moves_on_all_three_days"] == "no"]
    assert some and all(any(int(r[f"moved_{d}"] or 0) > 0 for d in r32d.DAYS) for r in some)


def test_the_p2_read_lists_the_rules_that_hold_at_no_trades_start_with_their_stored_places():
    never = r32d.rules_that_never_hold(ROWS)
    for d in r32d.DAYS:
        names = {n.split(":")[0] for n in never[d]}
        assert {"rule CX13", "rule CX14"} <= names                              # the main session's finding
        for what in never[d].values():
            assert set(what["words"]) <= {"not", "cannot"} and sum(what["words"].values()) == what["trades"]
    lines = r32d.p2_moves(ROWS)
    assert lines and all(x["reading"].startswith("rule CX") for x in lines)
    x = next(x for x in lines if x["reading"].startswith("rule CX13") and x["place_overall"])
    f = ROWS / x["trade_day"] / "afterwards" / "combine" / f"research-combine-order-{x['base']}-{x['trade_day']}.csv"
    plain = [y for y in csv.DictReader(open(f)) if y["reading"] == x["reading"] and y["direction"] == x["direction"]
             and y["length_measure"] == x["length_measure"]]
    assert len(plain) == 1 and plain[0]["place_overall"] == x["place_overall"]


def test_the_output_goes_to_a_folder_and_one_inside_the_daily_files_is_refused(tmp_path):
    made = r32d.run(ROWS, tmp_path / "o", p2=True)
    assert set(made) == {"research-read32-across-days.csv", "research-read32-bases-not-read.csv", "research-read32-p2-moves.csv"}
    assert made["research-read32-across-days.csv"] > 0 and made["research-read32-p2-moves.csv"] > 0 and made["research-read32-bases-not-read.csv"] == 0   # the nine bases are stored on all three days
    with pytest.raises(checks.CheckFailed):
        r32d.run(ROWS, ROWS / "20231002" / "afterwards" / "x")


def test_a_base_not_stored_on_every_trade_day_is_named_with_the_days_it_is_missing_on(tmp_path):
    root = tmp_path / "rows"
    for d in r32d.DAYS:                                  # change: every stored combine file of the real days is linked, except that one base's order csv is left out on 20231003
        dst = root / d / "afterwards" / "combine"
        dst.mkdir(parents=True)
        for f in (ROWS / d / "afterwards" / "combine").iterdir():
            if not (d == "20231003" and f.name == "research-combine-order-early10-20231003.csv"):
                (dst / f.name).symlink_to(f)
    assert r32d.bases_missing(root) == {"early10": ["20231003"]}
    assert "early10" not in r32d.bases_of(root)
    made = r32d.run(root, tmp_path / "o")
    assert made["research-read32-bases-not-read.csv"] == 1
    assert list(csv.DictReader(open(tmp_path / "o" / "research-read32-bases-not-read.csv"))) == [{"base": "early10", "missing_on_trade_days": "20231003"}]
