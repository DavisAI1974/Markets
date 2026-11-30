"""Tickets 48, 50 (run 469): the row feed SEATED at a trade day that is not the week's first.

Real records only: trade day 2023-10-03's stored rows (part 000) and its book pictures (part 000) are read from the record git dir
(MARKETS_PLANES_GIT, branch root-rows-20231003) at commit d25f871f4d59 into this check's own scratch folder, outside git. The
platform is the working copy given by PLATFORM_DIR (default /home/user/paper-trading-platform). Every check uses at most the first 50
rows of the trade day; nothing is kept as a result and no trade day is run.
"""

import datetime as dt
import os
import subprocess
from pathlib import Path

import pytest

DAY = dt.date(2023, 10, 3)
BRANCH, COMMIT = "root-rows-20231003", "d25f871f4d597793b21d1ab7440c611bd423740d"
FIRST_PLACE, FIRST = 820252, 50
PLATFORM = Path(os.environ.get("PLATFORM_DIR", "/home/user/paper-trading-platform"))
PLAN = "ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json"


def _git(*args, binary=False):
    git_dir = os.environ.get("MARKETS_PLANES_GIT")
    if not git_dir or not Path(git_dir).exists():
        pytest.skip("MARKETS_PLANES_GIT is not set to a git dir that holds the record branch root-rows-20231003")
    r = subprocess.run(["git", "--git-dir", git_dir, *args], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT[:8]} of {BRANCH} is not in {git_dir}: {r.stderr.decode()[:200]}")
    return r.stdout if binary else r.stdout.decode()


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    dest = tmp_path_factory.mktemp("rows3")
    for name in (f"rows-{DAY:%Y%m%d}-part000.parquet", f"book-pictures-{DAY:%Y%m%d}-part000.parquet"):
        (dest / name).write_bytes(_git("show", f"{COMMIT}:{name}", binary=True))
    return dest


@pytest.fixture(scope="module")
def platform():
    if not (PLATFORM / "paper_platform" / "session.py").exists():
        pytest.skip(f"no platform working copy at {PLATFORM}")
    return PLATFORM


@pytest.fixture(scope="module")
def instrument_id(platform):
    from tools.decider import row_feed as rf
    return rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN)


def _feed(folder, platform, instrument_id):
    from tools.decider import row_feed as rf
    return rf.RowFeed(folder, DAY, platform, instrument_id, to_place=FIRST_PLACE + FIRST)


def _picture(folder):
    from tools.decider import row_feed as rf
    return rf.first_picture(folder, DAY, FIRST_PLACE)


# ------------------------------------------------------------------------------------------------------------ P2 (a)
OLD_TIP = "36d7675"        # the Markets commit the feed stood at before this change


def _old_row_feed(tmp_path):
    """tools/decider/row_feed.py as it stood at OLD_TIP, read from git and loaded as its own module (the feed as it was)."""
    import importlib.util
    repo = Path(__file__).resolve().parents[2]
    r = subprocess.run(["git", "-C", str(repo), "show", f"{OLD_TIP}:tools/decider/row_feed.py"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {OLD_TIP} is not in {repo}: {r.stderr.decode()[:200]}")
    path = tmp_path / "row_feed_as_it_was.py"
    path.write_bytes(r.stdout)
    spec = importlib.util.spec_from_file_location("row_feed_as_it_was", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_feed_as_it_stood_before_the_change_raised_PlaceGap_on_this_trade_day_and_the_feed_now_runs(folder, platform, instrument_id, tmp_path):
    from tools.decider import row_feed as rf
    old = _old_row_feed(tmp_path)
    assert not hasattr(old, "first_place") and not hasattr(old, "seat")
    with pytest.raises(old.PlaceGap, match="place 820252 where place 0 was due"):
        list(old.stored_rows(folder, DAY, to_ns=None))
    with pytest.raises(old.PlaceGap, match="place 820252 where place 0 was due"):
        next(old.RowFeed(folder, DAY, platform, instrument_id, to_ns=None).pairs())
    assert rf.first_place(folder, DAY) == FIRST_PLACE
    assert len(list(rf.stored_rows(folder, DAY, to_place=FIRST_PLACE + FIRST))) == FIRST


def _raw_rows(folder, n):
    """The first n stored rows as stored, with no proof of places (what the feed read before this change was proved from place 0)."""
    import pyarrow.parquet as pq
    from tools.decider import row_feed as rf
    data = next(pq.ParquetFile(folder / f"rows-{DAY:%Y%m%d}-part000.parquet").iter_batches(batch_size=n, columns=list(rf.BOOK_COLUMNS))).to_pydict()
    return [{c: data[c][i] for c in data} for i in range(n)]


def test_the_feed_runs_the_first_50_rows_of_the_trade_day_with_places_proved_from_the_first_stored_place(folder, platform, instrument_id):
    feed = _feed(folder, platform, instrument_id)
    places = [row["position_on_tape"] for row, _ in feed.pairs()]
    assert places == list(range(FIRST_PLACE, FIRST_PLACE + FIRST))
    assert feed.seat_place == FIRST_PLACE and feed.seat_orders == len(_picture(folder))


def test_a_gap_after_the_first_stored_place_still_refuses(folder):
    from tools.decider import row_feed as rf
    rows = _raw_rows(folder, 10)
    with pytest.raises(rf.PlaceGap):
        list(rf.proved_without_gap((r for i, r in enumerate(rows) if i != 5), first=FIRST_PLACE))


# ------------------------------------------------------------------------------------------------------------ P1 which side
def test_the_first_picture_stands_AFTER_the_first_rows_own_message(folder, platform, instrument_id):
    """The first stored row is a cancel of an order that is not in the picture: the picture is the book after the row's message."""
    first = _raw_rows(folder, 1)[0]
    assert first["action"] == "C" and first["position_on_tape"] == FIRST_PLACE
    assert first["order_number"] not in {r["order_number"] for r in _picture(folder)}
    feed = _feed(folder, platform, instrument_id)
    row, message = next(feed.pairs())
    assert row["position_on_tape"] == FIRST_PLACE and message["raw"]["action"] == "C"
    assert message["book_change_inside_the_seat"] is True and message["order_change"]["notes"] == []
    assert first["order_number"] not in feed.stream.book.orders


# ------------------------------------------------------------------------------------------------------------ P2 (b)
def test_the_seated_book_holds_every_order_of_the_picture_with_side_price_size_and_place_in_line_and_no_other(folder, platform, instrument_id):
    from root.book import ASK, BID
    feed = _feed(folder, platform, instrument_id)
    next(feed.pairs())
    book = feed.stream.book
    seated = {}
    for side in (BID, ASK):
        for price, line in book.sides[side].lines.items():
            for place, order in enumerate(line.orders.values()):
                seated[order.id] = (side.decode(), price, order.size, place)
    picture = {r["order_number"]: (r["side"], r["price"], r["size"], r["place_in_line"]) for r in _picture(folder)}
    assert len(picture) == len(_picture(folder)) == len(book.orders) == len(seated)
    assert seated == picture
    assert len(_picture(folder)) > 100


# ------------------------------------------------------------------------------------------------------------ P2 (c)
def test_over_the_first_50_rows_the_platform_best_bid_and_best_ask_equal_every_stored_row(folder, platform, instrument_id):
    from tools.decider import row_feed as rf
    result = rf.book_check(_feed(folder, platform, instrument_id))
    assert result["rows"] == FIRST and result["last_place"] == FIRST_PLACE + FIRST - 1
    assert result["differences_count"] == 0 and result["differences"] == []


# ------------------------------------------------------------------------------------------------------------ P2 (d)
def test_the_check_goes_red_when_the_seat_is_skipped(folder, platform, instrument_id, monkeypatch):
    from tools.decider import row_feed as rf
    monkeypatch.setattr(rf, "seat", lambda stream, picture, place: len(picture))     # change: the seat does nothing
    result = rf.book_check(_feed(folder, platform, instrument_id))
    assert result["rows"] == FIRST
    assert result["differences_count"] > 0
    assert result["first_ten_places"][0] == FIRST_PLACE


def test_a_trade_day_with_no_stored_picture_is_refused_not_started_empty(folder, platform, instrument_id, tmp_path):
    from tools.decider import row_feed as rf
    (tmp_path / f"rows-{DAY:%Y%m%d}-part000.parquet").write_bytes((folder / f"rows-{DAY:%Y%m%d}-part000.parquet").read_bytes())
    with pytest.raises(FileNotFoundError, match="cannot be seated"):
        list(rf.RowFeed(tmp_path, DAY, platform, instrument_id, to_place=FIRST_PLACE + 3).pairs())


# ------------------------------------------------------------------------------------------------------------ P3: the proof's compare
def _seated_book(folder, platform, instrument_id):
    feed = _feed(folder, platform, instrument_id)
    next(feed.pairs())
    return feed.stream.book


def test_the_compare_of_the_seated_book_with_its_own_picture_is_every_order_the_same(folder, platform, instrument_id):
    from tools.decider import seat_proof as sp
    picture = _picture(folder)
    r = sp.compare_book_to_picture(_seated_book(folder, platform, instrument_id), picture)
    assert (r["same"], r["different"], r["only_carried"], r["only_picture"]) == (len(picture), 0, 0, 0)
    assert r["of_the_same_the_first_entered_exchange_time_differs"] == 0 and r["orders_carried"] == r["orders_in_picture"] == len(picture)


def test_the_compare_keeps_every_different_and_one_sided_order_individually(folder, platform, instrument_id):
    # change: of the real picture, the size of its first order is made one larger, its second order is left out, and one order that
    # the book does not hold (order number 1, a real order's field values copied from the third) is added. Nothing else is changed.
    from tools.decider import seat_proof as sp
    picture = [dict(r) for r in _picture(folder)]
    first, second, third = picture[0], picture[1], picture[2]
    book = _seated_book(folder, platform, instrument_id)
    changed = [dict(first, size=first["size"] + 1)] + picture[2:] + [dict(third, order_number=1)]
    r = sp.compare_book_to_picture(book, changed)
    assert (r["different"], r["only_carried"], r["only_picture"]) == (1, 1, 1)
    assert r["different_orders"][0]["order_number"] == first["order_number"]
    assert r["different_orders"][0]["carried"]["size"] + 1 == r["different_orders"][0]["picture"]["size"]
    assert r["only_carried_orders"][0]["order_number"] == second["order_number"]
    assert r["only_picture_orders"][0]["order_number"] == 1
    assert r["same"] == len(picture) - 2


def test_the_proof_of_a_trade_day_carried_to_its_own_first_place_is_its_picture_and_nothing_else(folder, platform, instrument_id):
    """Trade day 2023-10-03 seated from its picture and carried to its own first place (one row): the picture comes back unchanged."""
    from tools.decider import seat_proof as sp
    r = sp.prove(folder, DAY, folder, DAY, platform, instrument_id)
    assert r["carried_through_place"] == FIRST_PLACE and r["rows_carried"] == 1
    assert (r["same"], r["different"], r["only_carried"], r["only_picture"]) == (len(_picture(folder)), 0, 0, 0)


def test_rules_say_writes_into_its_receipt_for_a_seated_trade_day_the_count_of_ticks_where_the_book_differs(folder, platform, instrument_id, tmp_path):
    import json
    import pyarrow.parquet as pq
    from tools.decider import rules_say as rs
    received = pq.read_table(folder / f"rows-{DAY:%Y%m%d}-part000.parquet", columns=["received_time_ns"]).column(0)[FIRST].as_py()
    receipt = rs.write_table(folder, DAY, platform, instrument_id, tmp_path, to_ns=received)
    seated = receipt["seated_from_the_first_book_picture"]
    assert seated["first_stored_place"] == FIRST_PLACE and seated["orders_seated"] == len(_picture(folder))
    assert 0 < seated["of_every_row_fed"]["rows"] <= FIRST and seated["of_every_row_fed"]["rows_where_it_differs"] == 0
    assert seated["ticks_where_the_platform_best_bid_or_best_ask_differs_from_the_stored_row"] == 0 == len(seated["places_of_those_ticks"])
    assert seated["ticks_checked"] == receipt["ticks"] and len(seated["seat_cannot_hold"]) >= 8
    # the first rows of the trade day lie in the 17:00 to 18:00 ET halt: the rows gate passes none of them, so the table has 0 ticks here
    # and the count of rows where the book differs (of_every_row_fed) is what these rows can show
    assert receipt["ticks"] == 0
    print("rows fed:", seated["of_every_row_fed"]["rows"], "ticks checked:", receipt["ticks"])
    assert json.loads((tmp_path / f"CALC-rules_say-{DAY:%Y%m%d}.json").read_text())["seated_from_the_first_book_picture"] == seated


# ------------------------------------------------------------------------------------------------------------ P5: the pictures
# The first trade picture of 2023-10-03 is at place 820670, 418 rows after the first place, so no picture of a trade lies inside the first 50
# rows. The smallest real stretch that reaches it is the rows 820252 to 820670 (419 rows): the pictures compared are the first written row's
# and that trade's (820704, the next, lies beyond).
FIRST_TRADE_PICTURE = 820670


def _reversed_in_every_line(picture):
    """The same orders, each line's order reversed (a seat wrong in line order only)."""
    lines = {}
    for r in picture:
        lines.setdefault((r["side"], r["price"]), []).append(r)
    return [r for k in lines for r in reversed(lines[k])]


def test_the_seated_book_is_the_stored_pictures_book_at_the_first_row_and_at_the_first_trade(folder, platform, instrument_id):
    from tools.decider import seat_pictures as sp
    r = sp.prove(folder, DAY, platform, instrument_id, to_place=FIRST_TRADE_PICTURE + 1)
    assert r["rows_walked"] == FIRST_TRADE_PICTURE - FIRST_PLACE + 1 == 419
    assert (r["pictures_compared"], r["pictures_the_same"], r["pictures_different"]) == (2, 2, 0)
    assert r["differing_pictures"] == [] and r["first_differing_picture"] is None


def test_a_seat_wrong_in_line_order_only_is_noticed_by_the_pictures_and_not_by_best_bid_and_ask(folder, platform, instrument_id, monkeypatch):
    from tools.decider import row_feed as rf
    from tools.decider import seat_pictures as sp
    real = rf.seat
    monkeypatch.setattr(rf, "seat", lambda stream, picture, place: real(stream, _reversed_in_every_line(picture), place))   # change: line order reversed
    assert len(_picture(folder)) > len({(r["side"], r["price"]) for r in _picture(folder)})           # some line holds 2 or more orders
    assert rf.book_check(_feed(folder, platform, instrument_id))["differences_count"] == 0            # best bid and ask: the count stays 0
    r = sp.prove(folder, DAY, platform, instrument_id, to_place=FIRST_TRADE_PICTURE + 1)
    assert r["pictures_compared"] == 2 and r["pictures_different"] >= 1
    first = r["first_differing_picture"]
    assert first["place"] == FIRST_PLACE and first["why"] == "first written row"
    assert first["different"] > 0 and first["only_carried"] == first["only_picture"] == 0
    assert {d["order_number"] for d in first["different_orders"]} <= {x["order_number"] for x in _picture(folder)}
    assert all(d["carried"]["place_in_line"] != d["picture"]["place_in_line"] for d in first["different_orders"])


def test_a_seat_wrong_in_a_deep_size_only_is_noticed_by_the_pictures_and_not_by_best_bid_and_ask(folder, platform, instrument_id, monkeypatch):
    from tools.decider import row_feed as rf
    from tools.decider import seat_pictures as sp
    real = rf.seat
    deepest = _picture(folder)[-1]          # the last order of the picture: the deepest ask

    def wrong(stream, picture, place):
        # change: the size of the deepest order of the picture is made one larger when seated; every other value is the picture's
        return real(stream, [dict(r, size=r["size"] + 1) if r["order_number"] == deepest["order_number"] else r for r in picture], place)

    monkeypatch.setattr(rf, "seat", wrong)
    assert rf.book_check(_feed(folder, platform, instrument_id))["differences_count"] == 0
    r = sp.prove(folder, DAY, platform, instrument_id, to_place=FIRST_TRADE_PICTURE + 1)
    assert r["pictures_different"] >= 1 and r["first_differing_picture"]["place"] == FIRST_PLACE
    assert [d["order_number"] for d in r["first_differing_picture"]["different_orders"]] == [deepest["order_number"]]


def test_the_pictures_proof_refuses_a_trade_day_that_begins_at_place_0(folder, platform, instrument_id, monkeypatch):
    from tools.decider import row_feed as rf
    from tools.decider import seat_pictures as sp
    monkeypatch.setattr(rf, "first_place", lambda *a: 0)       # change: the first stored place is read as 0
    with pytest.raises(ValueError, match="begins at place 0"):
        sp.prove(folder, DAY, platform, instrument_id, to_place=FIRST_PLACE + 3)


def test_rules_say_refuses_the_seats_own_row_if_a_trade_day_ever_puts_it_in_session(folder, platform, instrument_id):
    from tools.decider import rules_say as rs
    row, message = next(_feed(folder, platform, instrument_id).pairs())
    assert message["in_session"] is False                      # on this trade day the first row lies in the 17:00 to 18:00 ET halt
    say = rs.RulesSay(DAY, platform)
    assert say.tick(message) is None
    # change: the real first message is marked in_session (every other field is the real message's)
    with pytest.raises(ValueError, match="order change is not known to the rules"):
        say.tick(dict(message, in_session=True))
