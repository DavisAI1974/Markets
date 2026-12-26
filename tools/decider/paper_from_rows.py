"""THE RUN PROGRAM of the 30 minute test (tickets 40, 41, 05): the platform's own paper session fed from the trade day's sheet.

  python3 -m tools.decider.paper_from_rows --rows <folder of the stored rows> --platform <paper-trading-platform checkout>
        --data <markets-data checkout the journal is written under> --trade-day 2023-10-02
        --from-ns 1696199400000000000 --to-ns 1696201200000000000 --expect-rows 2271 --go <go file>
        [--pace tape] [--publish-url <push url of markets-data>] [--first N] [--plan <execution plan file name>]

What it builds: the platform's session (paper_platform/session.py) with the ROW FEED (`tools.decider.row_feed`) as its source of
messages, the plain give-back execution plan, the journal under `<data>/paper-trading/<run>/`, the clock stop and the budgets
lifted. The rows from place 0 to the stretch seat the order book and warm the rules' lines: the session's `paced_from_ns` is the
stretch's first nanosecond, and a row before it only warms (paper_platform/session.py `step`: the `warming` branch calls
`engine.tick` and throws its events away, never `_apply`/`record`/`write`; its timers go through `engine.advance_clock`, not the
session's; `_take_answers` is not called; the engine's open ideas, managers and pending responses are cleared after every
warming row), so no question, no order and no journal row of a trade is made before the stretch.

WITHOUT A GO FILE every row is refused: a go file of the main session, on Greg's word, is needed. The go file is read by the
platform's own `read_go` (paper_platform/answers.py), for this program, this trade day and this stretch. It may carry
`rows_at_most` (a whole number): the run stops at that many rows of the stretch (and `--first N` never passes it). A go whose
`given_by` begins "a check" is honoured only with `rows_at_most` of 50 or fewer (`feed_rows.go_limits`); a go without
`rows_at_most` is a go for the whole stretch.
`rows_at_most` counts THE ROWS OF THE STRETCH; the rows before it seat the book and warm the lines (no question, order or journaled trade).
The count of the stretch's rows is proved against `--expect-rows` before the first tick of the stretch (before the session exists).
Nothing is published unless `--publish-url` is given; the tape's own pace only with `--pace tape`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import inspect
import json
import os
import resource
import sys
import time
from decimal import Decimal
from pathlib import Path

from tools.decider import feed_rows as fr
from tools.decider import row_feed as rf
from tools.decider import row_deciders as rd
from tools.decider import closing_options as co
from tools.decider import closing_pieces as cp
from tools.decider import after_stretch

PROGRAM = "tools.decider.paper_from_rows"
PLAN = "ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json"
LIFTED = 10 ** 15          # the message and event budgets (the session's own settings): lifted for this run


def read_plan(platform_dir, name=PLAN):
    """(the execution plan, its source as the platform names it, its sha256 as the platform's start row writes it)."""
    path = Path(platform_dir) / "paper_platform" / "execution_plans" / name
    plan = json.loads(path.read_text(encoding="utf8"))
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return plan, f"paper_platform/execution_plans/{name}", digest


def read_go(platform_dir, path, trade_day, from_ns, to_ns):
    fr.load_engine(platform_dir)
    from paper_platform.answers import GoRefused, read_go as platform_read_go
    try:
        go = platform_read_go(path, PROGRAM, dict(trade_day=trade_day.isoformat(),
                                                  stretch=dict(from_ns=from_ns, to_ns=to_ns), answers=True))
        return dict(go, **fr.go_limits(path, go))
    except (GoRefused, fr.GoRefused) as e:
        raise SystemExit(f"refused: {e}") from None


class Paced:
    """The tape's own pace (off unless asked): each row of the stretch is released at its own received time measured from the
    first row of the stretch's. The wait is kept so a tick's time can leave it out."""

    def __init__(self, messages, from_ns, sleep=time.sleep, clock=time.monotonic_ns):
        self.messages, self.from_ns, self.sleep, self.clock = messages, from_ns, sleep, clock
        self.origin = self.started = None
        self.waited_ns = 0

    def __iter__(self):
        for message in self.messages:
            received = message["raw"]["ts_recv"]
            if received >= self.from_ns:
                if self.origin is None:
                    self.origin, self.started = received, self.clock()
                due = (received - self.origin) - (self.clock() - self.started)
                if due > 0:
                    self.sleep(due / 1e9)
                    self.waited_ns += due
            yield message


class Source:
    """What the session takes as its `source`: `.sources`, `.messages()`; counts the rows of the stretch as they pass."""

    def __init__(self, feed: rf.RowFeed, from_ns, to_ns, pace=None, on_message=None):
        self.feed, self.from_ns, self.to_ns, self.on_message = feed, from_ns, to_ns, on_message
        self.sources = feed.sources
        self.pace = Paced(None, from_ns) if pace == "tape" else None
        self.rows_in_stretch_run = 0

    @property
    def book(self):
        """The feed's own book at the message under way: what the session puts into a question's state (`feed.book`)."""
        return self.feed.book

    def messages(self):
        stream = self.feed.messages()
        if self.pace is not None:
            self.pace.messages = stream
            stream = iter(self.pace)
        for message in stream:
            if self.from_ns <= message["raw"]["ts_recv"] < self.to_ns:
                self.rows_in_stretch_run += 1
            if self.on_message is not None:
                self.on_message(message)
            yield message


def build_session(args, day, plan, plan_source, source, go, decider=None, on_event=None, hold_call=None, hold_readings=None,
                  gzip_journal=False):
    if go is None:
        raise SystemExit(f"refused: {fr.NEEDS_GO}")
    fr.load_engine(args.platform)
    from paper_platform.session import Session
    # the journal gzip as it is made where the platform can write it so (an older one writes it plain; every reader takes both forms)
    more = dict(gzip_journal=True) if gzip_journal and "gzip_journal" in inspect.signature(Session).parameters else {}
    return Session(args.data, day, message_budget=LIFTED, output_budget=LIFTED, execution_plan=plan, plan_source=plan_source,
                   paced_from_ns=args.from_ns, source=source, no_clock_stop=True, decider=decider, on_event=on_event,
                   go=go, hold_call=hold_call, hold_readings=hold_readings, **more)


def run_session(session, to_ns, step=None):
    """Step the session until its source ends; the timers due before the end fire as they would with no message between."""
    while session.state == "active":
        (step or session.step)(session.cursor)
    return session


class PagePosts:
    """The page side of last time's runner (paper_platform/run.py `feed_page`, `sample_print`, `send_prints`): the journal's rows
    to the page's /ingest by the platform's own `Publication.deliver_pending`, and the market's traded price to /prints in the
    same form, `{run, samples: [[cursor, ts_recv, price], ...]}`, a print being a trade (`action` T) the platform marks in
    session, at its own price and nanosecond receive time (never a mid, never an average). Posted by a thread as the tape goes
    by, as last time's was. Made ONLY when the run is given --publish-url."""

    def __init__(self, pub, session):
        from collections import deque
        import threading
        self.pub, self.session = pub, session
        self.pending = deque()
        with (session.folder / "events.jsonl").open(encoding="utf8") as f:
            self.pending.extend(json.loads(row) for row in f)
        self.prints, self.sent, self.done = [], 0, threading.Event()
        self.thread = threading.Thread(target=self.feed, daemon=True, name="phone-page")
        self.failures = 0

    def on_event(self, event):
        self.pending.append(event)

    def sample(self, message):
        raw = message["raw"]
        if message.get("in_session") and raw["action"] == "T":
            self.prints.append((message["cursor"], raw["ts_recv"], raw["price"]))

    def send_prints(self):
        if self.pub.page_lost_rows:
            self.pub.page_lost_rows = False
            self.sent = 0
        while self.sent < len(self.prints):
            batch = [list(row) for row in self.prints[self.sent:self.sent + 1000]]
            response = self.pub.http.post(self.pub.url + "/prints", json=dict(run=self.session.run, samples=batch), timeout=8,
                                          allow_redirects=False)
            if response.status_code != 200:
                raise RuntimeError("the page did not take the traded prices")
            self.sent += len(batch)

    CHUNK = 128      # the rows one `deliver_pending` call is given: it returns only when its rows are all sent

    def deliver(self, final=False):
        """The platform's own `deliver_pending`, given at most CHUNK of the waiting rows at a time. Given the whole of `pending` it
        does not return while rows keep arriving (a row for every tick of the run), and the traded prices after it were never sent
        (run 9c738b13: none from tape 18:35:05 to the close). Each call sends and takes off its rows, in order."""
        from collections import deque
        from itertools import islice
        chunk = deque(islice(self.pending, self.CHUNK))
        n = len(chunk)
        try:
            self.pub.deliver_pending(chunk, final=final)
        finally:
            for _ in range(n - len(chunk)):
                self.pending.popleft()

    def feed(self):
        while not self.done.is_set():
            try:
                self.deliver()
                self.send_prints()
            except Exception as error:
                self.failures += 1
                print("phone page post failed, trying again: " + type(error).__name__, flush=True)
                self.done.wait(2)
            else:
                self.done.wait(0.05)

    def close(self):
        self.done.set()
        self.thread.join()
        while self.pending:
            self.deliver(final=True)
        self.send_prints()


NOTES = dict(
    go_rows_at_most="the go file's rows_at_most counts the rows of the stretch; the rows before the stretch seat the book and warm the lines, "
                    "with no question, no order and no journaled trade",
    at_the_end_of_the_stretch="stop_end_of_the_stretch can never say close here (it needs a tick at or after the end and the feed stops before "
                              "it). A trade still open at the end has its own line: open-at-end.jsonl.gz for an order's trade (no result figure; "
                              "the platform's stop flattens it as an administrative close, trade_data false, which is not a result); "
                              "laid.jsonl.gz for a laid trade whose exit never said close",
    starts_and_laid_readings="starts.jsonl.gz holds a start's readings up to its own journal row; the laid lines read all of the tick's "
                             "signals, so the two differ where two rules start on one tick",
    no_carried_opening="a trade with no carried opening (a manager whose parent is unknown) has no origin to count from: its exit-state "
                       "close is taken as it is said",
    record_files="each entry of a hold call names its option and, by a small whole number, its fixed text (label, columns read, kind, picking "
                 "words), which is once a run in option-texts.jsonl.gz with its sha256; `read` in the entry is empty for that reason",
    ideas_begin_at_the_stretch="the session's ideas begin at the stretch (the warming rows open none), so a run of a stretch can lay CX "
                               "starts that the stored table of the whole trade day does not hold and miss ones that it holds; "
                               "rule_starts_laid_in_this_run_by_kind counts what this run laid. CL01 and CL02 are armed by the platform "
                               "session and send orders in a paper run")
NAMED_EXIT_NOTE = ("with one named exit: `rule_X_close (exit)` closes only rule X's own trades; `hump_of_the_line_has_ended (exit)` never "
                   "closes a trade with no hump at its origin")


def header_notes(args):
    return dict(NOTES) if args.picking != "picking_one_named_exit" else dict(NOTES, one_named_exit=NAMED_EXIT_NOTE)


def main(argv=None, _page=None) -> int:
    import argparse
    a = argparse.ArgumentParser(prog=f"python3 -m {PROGRAM}", description=__doc__.split("\n\n")[0])
    a.add_argument("--rows", required=True)
    a.add_argument("--platform", required=True, help="the paper-trading-platform checkout (used as it stands, never written)")
    a.add_argument("--data", required=True, help="a markets-data checkout: the journal goes under paper-trading/<run>/")
    a.add_argument("--trade-day", required=True)
    a.add_argument("--from-ns", required=True, type=int)
    a.add_argument("--to-ns", required=True, type=int)
    a.add_argument("--expect-rows", required=True, type=int, help="the count of rows the stretch is told to hold (2271)")
    a.add_argument("--plan", default=PLAN, help="the execution plan file name in paper_platform/execution_plans/")
    a.add_argument("--go", help="the go file of the main session; without it every row is refused")
    a.add_argument("--first", type=int, help="only the first N rows of the stretch (never past the go file's rows_at_most)")
    a.add_argument("--pace", choices=["tape"], help="off unless given: release each row at its own received time")
    a.add_argument("--publish-url", help="off unless given: publish the journal to the branch paper-runs/<run> of this push url")
    a.add_argument("--order-rules", help="rules whose starts send an order, comma separated (CL14,CL17); without it EVERY RULE's starts send "
                                         "one and answers_off is not touched; with it every other name, managers among them, sends none")
    a.add_argument("--program", default=rd.DEFAULT_PROGRAM, help=f"the decider program asked at a start: {', '.join(rd.PROGRAMS)}")
    a.add_argument("--picking", default=co.DEFAULT_PICKING, help=f"how the hold call picks: {', '.join(co.PICKINGS)}")
    a.add_argument("--picked-exit", help="the one exit option's name, for --picking picking_one_named_exit")
    args = a.parse_args(argv)
    return run(args, a, _page=_page)


def set_up(parser, args):
    """The three options checked BEFORE A ROW IS READ: a name that is not an option is refused. Returns the order list, or None for every rule."""
    order = None
    if args.order_rules is not None:
        order = [n.strip() for n in args.order_rules.split(",") if n.strip()]
        if not order:
            parser.error("--order-rules was given and names no rule (leave it out for every rule)")
        from paper_platform.rulebook import catalogue
        known = catalogue()
        unknown = [n for n in order if n not in known]
        if unknown:
            parser.error(f"--order-rules: no rule is named {', '.join(map(repr, unknown))}: the rules are {', '.join(sorted(known))}")
    try:
        rd.program_named(args.program)
        co.picking(args.picking, args.picked_exit, lambda: cp.exit_option_names(args.platform))
    except ValueError as e:
        parser.error(str(e))
    return order


def rules_switched_off(session, order):
    """Every name whose starts send no order when a list is given: every rule of the session and every manager that follows one, but
    the listed ones. The platform's own `answers_off` is what it reads (session.py `record`)."""
    followers = getattr(session.execution, "followers", {}) or {}
    names = set(session.rules) | {m for managers in followers.values() for m in managers}
    missing = [n for n in order if n not in session.rules]
    if missing:
        raise SystemExit(f"refused: the session holds no rule named {', '.join(missing)}: nothing is started")
    return names - set(order)


def run(args, parser, finish=None, _page=None) -> int:
    day = dt.date.fromisoformat(args.trade_day)
    fr.refuse_the_test_day(day)
    if not args.go:
        parser.error(fr.NEEDS_GO)
    go = read_go(args.platform, args.go, day, args.from_ns, args.to_ns)
    order = set_up(parser, args)
    if args.first is not None and args.first < 1:
        parser.error("--first N takes a whole number from 1")
    first = fr.rows_to_run(args.first, go)
    counted = fr.count_rows(args.rows, day, args.from_ns, args.to_ns)
    if counted != args.expect_rows:
        parser.error(f"the stretch holds {counted} rows, not the {args.expect_rows} it was told to hold: nothing is started")
    to_bound = args.to_ns if first is None else fr.end_of_first(args.rows, day, args.from_ns, args.to_ns, first)
    gate = rf.gate_places(args.rows, day, to_bound)
    plan, plan_source, plan_sha = read_plan(args.platform, args.plan)
    feed = rf.RowFeed(args.rows, day, args.platform, rf.instrument_id_of(Path(args.platform) / "paper_platform" /
                                                                       "execution_plans" / args.plan), to_ns=to_bound)
    source = Source(feed, args.from_ns, to_bound, pace=args.pace)
    began = time.monotonic_ns()
    driver = rd.Driver(args.rows, day, args.from_ns, to_bound, feed, source, picking=args.picking, picked_exit=args.picked_exit,
                       program=args.program)
    session = build_session(args, day, plan, plan_source, source, go, decider=driver.decider, on_event=driver.on_event,
                           hold_call=driver.hold if (plan.get("exit") or {}).get("decider_call") else None,
                           hold_readings=driver.hold_readings if (plan.get("exit") or {}).get("decider_call") else None,
                            gzip_journal=not args.publish_url)       # publication of a gzip journal is not built
    driver.attach(session)
    driver.laid.price_step = int(Decimal(plan["instrument"]["price_increment"]) * session.market["price_scale"])
    if order is not None:
        session.answers_off = rules_switched_off(session, order)
    writer = page = None
    if args.publish_url:
        from paper_platform.run import Publication
        page_url = (_page or {}).get("url", os.environ.get("PAPER_RELAY_URL", "").rstrip("/"))
        pub = Publication(session, page_url, args.publish_url)
        if _page and "http" in _page:         # a check's in-process stand-in of the page (no network)
            pub.http = _page["http"]
        if (_page or {}).get("git", True):
            from paper_platform.journal_publication import GitJournal
            # At the tape's pace the writer gives the newest state only, as last time's runner did with --keep-tape-pace
            # (run.py): at most one push every 10 s, the last at once; each boundary holds every row of the ones left out.
            writer = GitJournal(session, pub, newest_only=args.pace == "tape")
        if page_url:
            page = PagePosts(pub, session)
        mark = driver.on_event

        def record_event(event):
            mark(event)
            if page is not None:
                page.on_event(event)
            if writer is not None:
                writer.on_event(event)
        session.on_event = record_event
        if page is not None:
            was = source.on_message
            source.on_message = lambda m: (was(m), page.sample(m))[0]
            page.thread.start()
        if writer is not None:
            writer.start()
    try:
        run_session(session, to_bound, step=driver.step)
        while session.state == "active" and (expiry := session.engine.next_expiry_ns) is not None and expiry < to_bound:
            session.advance_clock(expiry)
    finally:
        if page is not None:
            page.close()
        if writer is not None:
            writer.finish()
    kinds = {}
    for r in rd.iter_events(session.folder):
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    header = dict(
        program=PROGRAM, run=session.run, notes=header_notes(args),
        order_rules="every rule (no list given: answers_off is not touched, the managers as they are)" if order is None else order,
        program_starts_not_laid=rd.PROGRAM_NOT_LAID, answers_off=None if order is None else sorted(session.answers_off), decider_program=args.program,
        picking=args.picking, picked_exit=args.picked_exit,
        size_among_starts="placed among the starts of the same kind and direction so far in this run (its warm-up rows' signals included where the "
                          "driver sees them); for a run of a stretch this is not the count of the whole trade day", trade_day=day.isoformat(), stretch=dict(from_ns=args.from_ns, to_ns=args.to_ns),
        run_to_ns=to_bound, journal_folder=str(session.folder), execution_plan=args.plan, execution_plan_sha256=plan_sha,
        databento_instrument_id=feed.instrument_id, go=dict(go_id=go["go_id"], sha256=go["sha256"], rows_at_most=go["rows_at_most"]),
        count_proved_before_the_first_tick=counted, rows_fed_from_place_0=feed.rows_fed, rows_in_stretch_run=source.rows_in_stretch_run,
        rules_saw_only_gate_places=feed.rules_saw_gate_places == gate, gate_places_before_the_end=len(gate),
        stopped=session.state, journal_rows_by_kind=kinds, pace=args.pace, published=bool(args.publish_url), page_posts=None if page is None else dict(events_sent_from_pending=True, prints_sent=page.sent, failures=page.failures),
        wall_s=round((time.monotonic_ns() - began) / 1e9, 3), max_rss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    header["deciders"] = driver.finish()
    header["notes"]["rule_starts_laid_in_this_run_by_kind"] = {k: n for k, n in header["deciders"]["laid"]["starts_by_kind"].items()
                                                                if k.startswith("rule-")}
    header.update(after_stretch.finish(session, driver, header, args.rows, day, args.from_ns, to_bound))
    if finish is not None:
        header.update(finish(session, driver))
    (session.folder / "program-header.json").write_text(json.dumps(header, indent=1, default=str) + "\n")
    print(json.dumps(header, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
