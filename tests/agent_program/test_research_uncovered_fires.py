"""Checks of tools/decider/research_uncovered_fires.py (run 470 P11) on the REAL stored files of the three research trade days, with plain second reads made here."""
import collections
import csv
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from root import checks
from tools.decider import research_uncovered_fires as uf

ROWS = Path(os.environ.get("RESEARCH_OUT", "/home/user/out")) / "rows"
DAYS = uf.DAYS
pytestmark = pytest.mark.skipif(not all((ROWS / d / "afterwards" / "rules-say").exists() and (ROWS / d / "afterwards" / "research-after").exists() for d in DAYS),
                                reason="the stored files of the three trade days are not on this machine")
FIRES = {"20231002": 8605, "20231003": 8083, "20231017": 9424}   # the main session's counts of the fires with no historic trade open


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("uf")
    got = uf.run(ROWS, out)
    return dict(out=out, got=got, rd=lambda n: list(csv.DictReader(open(out / n))))


def test_the_fires_with_no_trade_open_are_the_number_the_main_session_counted(made):
    for d in DAYS:
        assert made["got"]["summary"][d]["fires"] == FIRES[d], d


def test_a_line_is_what_a_plain_read_of_the_stored_files_says(made):
    d = "20231002"
    lines = made["rd"](f"research-uncovered-fires-{d}.csv")
    trades = pq.read_table(ROWS / d / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{d}.parquet", columns=["trade", "side", "onset_position_on_tape", "end_position_on_tape"]).to_pylist()
    for l in lines[:: max(len(lines) // 60, 1)]:
        p = int(l["position_on_tape"])
        later = [t for t in trades if t["onset_position_on_tape"] > p]
        if later:
            assert l["next_trade_is"] == ("on its side" if later[0]["side"] == l["side"] else "on the other side")
        else:
            assert l["next_trade_is"] == "no trade after"
        assert l["followed_by_a_historic_trade_on_its_side"] == ("yes" if l["next_trade_is"] == "on its side" else "no")
    rc = pq.read_table(ROWS / d / "afterwards" / "research-after" / f"after-ticks-{d}-part000.parquet").to_pydict()
    where = {p: i for i, p in enumerate(rc["after.position_on_tape"])}
    checked = 0
    for l in lines:
        i = where.get(int(l["position_on_tape"]))
        if i is None:
            continue
        v = rc["after.best_bid.next_change_direction" if l["side"] == "buy" else "after.best_ask.next_change_direction"][i]
        want = "none" if v not in ("up", "down") else "with" if (v == "up") == (l["side"] == "buy") else "against"
        assert l["quote_next_change"] == want
        checked += 1
    assert checked > 100


def test_the_counts_add_up_to_the_lines_and_the_lean_says_too_few_where_a_cell_is_too_small(made):
    for d in DAYS:
        lines = made["rd"](f"research-uncovered-fires-{d}.csv")
        counts = [r for r in made["rd"]("research-uncovered-fires-counts.csv") if r["trade_day"] == d and r["split"] == "all fires" and r["what"] == "quote_next_change"]
        assert sum(int(r["fires"]) for r in counts) == len(lines)
    for r in made["rd"]("research-uncovered-fires-lean.csv"):
        small = any(int(r[f"fires_{d}"]) < 10 for d in DAYS)
        if small and "" not in [r[f"larger_{d}"] for d in DAYS]:
            assert r["larger_the_same_on_all_three_days"] == "too few to say"
        assert all(f"counts_{d}" in r for d in DAYS)
    assert "buy+sell" in (made["out"] / "research-uncovered-fires-READ-FIRST.txt").read_text()


def test_the_output_is_refused_inside_the_daily_files():
    with pytest.raises(checks.CheckFailed):
        uf.run(ROWS, ROWS / "20231002" / "afterwards" / "x")


def _plain_base(day):
    """A plain count from the stored columns: the quote's next change at every tick of the rules-say table with no historic trade open, for a buy reading (best bid) and a sell reading (best ask)."""
    import glob
    d = ROWS / day
    pos = np.concatenate([pq.read_table(f, columns=["position_on_tape"]).column(0).to_numpy()
                          for f in sorted(glob.glob(str(d / "afterwards" / "rules-say" / "**" / f"calc-rules_say-{day}-part*.parquet"), recursive=True))])
    rec = np.concatenate([pq.read_table(f, columns=["received_time_ns"]).column(0).to_numpy()
                          for f in sorted(glob.glob(str(d / "afterwards" / "rules-say" / "**" / f"calc-rules_say-{day}-part*.parquet"), recursive=True))])
    openn = np.zeros(len(pos), bool)
    for t in pq.read_table(d / "crypto-ng-tick" / f"crypto-ng-tick-program-trades-{day}.parquet", columns=["onset_position_on_tape", "end_position_on_tape", "end_received_ns"]).to_pylist():
        a = int(np.searchsorted(pos, t["onset_position_on_tape"]))
        b = int(np.searchsorted(pos, t["end_position_on_tape"])) if t["end_position_on_tape"] is not None else int(np.searchsorted(rec, t["end_received_ns"], "right")) - 1
        openn[a:b + 1] = True
    out = {}
    for f in sorted(glob.glob(str(d / "afterwards" / "research-after" / f"after-ticks-{day}-part*.parquet"))):
        t = pq.read_table(f, columns=["after.position_on_tape", "after.best_bid.next_change_direction", "after.best_ask.next_change_direction"]).to_pydict()
        out.update({p: (b, a) for p, b, a in zip(t["after.position_on_tape"], t["after.best_bid.next_change_direction"], t["after.best_ask.next_change_direction"])})
    cnt = {"buy": collections.Counter(), "sell": collections.Counter()}
    for p in pos[~openn]:
        b, a = out.get(int(p), (None, None))
        cnt["buy"][b if b in ("up", "down") else "none"] += 1
        cnt["sell"][a if a in ("up", "down") else "none"] += 1
    return cnt


def test_the_base_of_every_tick_with_no_trade_open_equals_a_count_made_directly_from_the_stored_columns(made):
    rows = made["rd"]("research-uncovered-fires-base.csv")
    for day in DAYS:
        plain = _plain_base(day)
        for side in ("buy", "sell"):
            r = [x for x in rows if x["trade_day"] == day and x["base"] == uf.BASE_A and x["side"] == side]
            assert len(r) == 1, (day, side)
            assert (int(r[0]["next_up"]), int(r[0]["next_down"]), int(r[0]["next_none"])) == (plain[side]["up"], plain[side]["down"], plain[side]["none"]), (day, side)
            assert int(r[0]["with"]) == plain[side]["up" if side == "buy" else "down"]
            assert int(r[0]["against"]) == plain[side]["down" if side == "buy" else "up"]


def test_the_lean_against_the_base_writes_the_four_counts_and_the_word_follows_from_them(made):
    rows = made["rd"]("research-uncovered-fires-lean-against-base.csv")
    assert rows
    for r in rows:
        for d in DAYS:
            rw, ra, bw, ba = (int(x) for x in r[f"four_counts_{d}"].split(" / "))
            w = r[f"against_base_a_{d}"]
            if w != "too few to say":
                l, rr = rw * (bw + ba), bw * (rw + ra)
                assert w == ("above the base" if l > rr else "below the base" if l < rr else "the same share as the base"), (r["rule"], d)
            else:
                assert min(rw + ra, bw + ba) < 10
        words = [r[f"against_base_a_{d}"] for d in DAYS]
        if "too few to say" in words:
            assert r["the_same_side_of_the_base_on_all_three_days"] == "too few to say"
        elif len(set(words)) == 1 and words[0] != "the same share as the base":
            assert r["the_same_side_of_the_base_on_all_three_days"] == "yes"
    assert "most rules lean with" in (made["out"] / "research-uncovered-fires-READ-FIRST.txt").read_text()


def test_a_buy_sell_fire_has_one_line_its_own_column_and_is_in_no_with_against_cell_or_base(made):
    d = "20231003"
    lines = made["rd"](f"research-uncovered-fires-{d}.csv")
    both = [l for l in lines if l["fire_word"] == "buy+sell"]
    assert both and all(l["side"] == "buy+sell" and l["quote_next_change"] == uf.BOTH_WORD for l in both)
    assert not any(l["side"] != "buy+sell" and l["fire_word"] == "buy+sell" for l in lines)
    counts = [r for r in made["rd"]("research-uncovered-fires-counts.csv") if r["trade_day"] == d and r["split"] == "all fires" and r["what"] == "quote_next_change"]
    assert sum(int(r["fires"]) for r in counts if r["word"] in ("with", "against", "none")) == len(lines) - len(both)
    lean = made["rd"]("research-uncovered-fires-lean-against-base.csv")
    assert sum(int(r[f"fires_on_both_sides_{d}"]) for r in lean if r["side"] == "buy") == len(both)
    for r in lean:
        w, a, *_ = (int(x) for x in r[f"four_counts_{d}"].split(" / "))
        mine = sum(1 for l in lines if l["rule"] == r["rule"] and l["side"] == r["side"] and l["quote_next_change"] in ("with", "against"))
        assert w + a == mine
