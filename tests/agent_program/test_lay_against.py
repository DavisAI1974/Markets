"""Ticket 50, P4: tools/decider/lay_against.py lays two kept runs' sheets of every trade side by side.

Real records only: the sheets of run 9c738b138d67400ab24718466c34041f and of last time's run beside it, read from
markets-data at commit fe62a71f. Nothing is run; nothing is kept as a result (the output goes to pytest's scratch).
"""

import csv
import io
import os
import subprocess

import pytest

from tools.decider import lay_against as la

COMMIT = "fe62a71f"
FOLDER = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
          "30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f/")


def _sheet(name):
    data = os.environ.get("MARKETS_DATA", "/home/user/markets-data")
    try:
        text = subprocess.run(["git", "-C", data, "show", f"{COMMIT}:{FOLDER}{name}"], check=True,
                              capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        pytest.skip(f"the kept sheet {COMMIT}:{name} is not in {data} ({type(error).__name__})")
    return list(csv.DictReader(io.StringIO(text)))


@pytest.fixture(scope="module")
def laid():
    a, b = _sheet("TRADES_EACH_ITS_OWN_LINE.csv"), _sheet("lasttime/TRADES_EACH_ITS_OWN_LINE.csv")
    return a, b, la.lay(a, b)


def test_every_trade_of_each_run_is_on_exactly_one_line(laid):
    a, b, lines = laid
    assert sum(1 for x in lines if x["a_trade_id"]) == len(a) == 534
    assert sum(1 for x in lines if x["b_trade_id"]) == len(b) == 842
    assert sorted(x["a_trade_id"] for x in lines if x["a_trade_id"]) == sorted(r["trade_id"] for r in a)
    assert sorted(x["b_trade_id"] for x in lines if x["b_trade_id"]) == sorted(r["trade_id"] for r in b)


def test_a_trade_in_one_run_only_is_its_own_line_with_nothing_of_the_other(laid):
    _, _, lines = laid
    only = [x for x in lines if x["where"] != "both"]
    assert only and all(bool(x["a_trade_id"]) != bool(x["b_trade_id"]) for x in only)
    assert {x["where"] for x in only} <= {"only in a", "only in b"}
    for x in only:
        side = "b_" if x["where"] == "only in a" else "a_"
        assert all(v == "" for k, v in x.items() if k.startswith(side))


def test_a_matched_pair_is_one_line_with_both_runs_close_and_the_key_the_same(laid):
    a, b, lines = laid
    first = a[0]  # CX05 off signal CX01, buy, opened at 1696199400005347961
    line = next(x for x in lines if x["a_trade_id"] == first["trade_id"])
    assert line["where"] == "both" and line["rule"] == "CX05" and line["side"] == "buy"
    assert line["opened_ns"] == "1696199400005347961" and line["signal_rule"] == "CX01"
    assert line["a_closed_ns"] == "1696201195086056846" and line["a_pl_ticks"] == "-2"
    assert line["a_closed_by"].startswith("the run's own stop")
    assert line["b_closed_ns"] == "1696201200001839512" and line["b_pl_ticks"] == "-2" and line["b_closed_eastern"]
    twin = next(r for r in b if r["trade_id"] == line["b_trade_id"])
    assert (twin["rule"], twin["side"], twin["opened_ns"]) == (line["rule"], line["side"], line["opened_ns"])


def test_the_basis_of_every_pairing_is_said_on_its_line(laid):
    _, _, lines = laid
    both = [x for x in lines if x["where"] == "both"]
    assert both and {x["matched_on"] for x in both} <= {
        "signal rule, rule, side, opening ns", "rule, side, opening ns (last time's sheet has no signal rule)"}
    # last time's sheet carries no signal rule at all: a matched line is never on the first basis there
    assert all(x["matched_on"].startswith("rule, side") for x in both)


def test_the_lines_hold_no_total_no_rate_no_average(laid):
    _, _, lines = laid
    for name in lines[0]:
        assert not any(w in name for w in ("total", "rate", "average", "mean", "sum", "count", "share"))


def test_the_program_writes_one_csv_with_a_line_for_each_line(laid, tmp_path):
    a, b, lines = laid
    out = tmp_path / "laid.csv"
    la.write(lines, out)
    got = list(csv.DictReader(out.open()))
    assert len(got) == len(lines) and list(got[0]) == list(lines[0])


# ---- SEPARATED SECTION: a case the kept sheets do not hold (their a has a signal rule on every trade and their b
# on none, so no key mixes a labelled and an unlabelled trade of a). Real records, exactly the named thing changed.
# change: of the two real trades of a at key (CX05, buy, 1696199432654174580) (signal rules CL15 and CL06), the SECOND
# has its signal_rule emptied; and b is cut to its first real row of that key (a row with no signal rule, as all of
# b's are). Nothing else is changed.

def test_a_trade_with_a_signal_rule_does_not_take_the_row_of_as_own_unlabelled_trade(laid):
    a, b, _ = laid
    key = ("CX05", "buy", "1696199432654174580")
    ra = [dict(r) for r in a if (r["rule"], r["side"], r["opened_ns"]) == key]
    rb = [dict(r) for r in b if (r["rule"], r["side"], r["opened_ns"]) == key][:1]
    assert len(ra) == 2 and len(rb) == 1 and [r["signal_rule"] for r in ra] == ["CL15", "CL06"]
    ra[1]["signal_rule"] = ""  # the change
    lines = la.lay(ra, rb)
    assert len(lines) == 2
    pair = next(x for x in lines if x["where"] == "both")
    assert pair["a_trade_id"] == ra[1]["trade_id"] and pair["b_trade_id"] == rb[0]["trade_id"]
    alone = next(x for x in lines if x["where"] == "only in a")
    assert alone["a_trade_id"] == ra[0]["trade_id"] and alone["signal_rule"] == "CL15"
