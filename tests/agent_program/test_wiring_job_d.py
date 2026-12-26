"""Job D of the wiring build plan (ticket 50; builder run 1019): the book in the packet (D4), which starts send an order and the program that
does not skip (D2), the size among the kind's own starts so far in this run (D3).

Real records only: the stored rows of trade day 2023-10-02 read from the record git dir as test_closing_options.py reads them. Every
platform-session check here puts AT MOST 50 STORED ROWS of the stretch through the session, through a check's own go file
(rows_at_most). Nothing of the whole stretch is run and nothing is kept as a result. The platform is read, never written."""

import gzip
import json
import time
import subprocess
import sys
import types
from pathlib import Path

import pytest

from tests.agent_program import test_closing_options as base_co
from tests.agent_program import test_row_feed_run as base

CALL_PLAN = base_co.CALL_PLAN
SCRATCH = Path("/home/user/tmp-pytest/b1019-jobd")


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return base_co._folder(tmp_path_factory)


def _argv(folder, data, go, *more):
    return ["--rows", str(folder), "--platform", str(base.PLATFORM), "--data", str(data), "--trade-day", base.DAY.isoformat(),
            "--from-ns", str(base.FROM_NS), "--to-ns", str(base.TO_NS), "--expect-rows", "2271", "--first", str(base.FIRST),
            "--plan", CALL_PLAN, "--go", str(go), *more]


def _in_process(folder, work, *more):
    """The run program in this process (at most 50 rows, a check's go), with every question its decider was asked kept."""
    from tools.decider import paper_from_rows as pf
    from tools.decider import row_deciders as rd
    data = base._scratch_data(work / "data")
    go = base._check_go(work, given_by="a check of test_wiring_job_d.py")
    asked, was = [], rd.Decider.ask

    def ask(self, question):
        asked.append(json.loads(json.dumps(question)))       # what the decider was handed, as the platform handed it
        return was(self, question)

    rd.Decider.ask = ask
    try:
        assert pf.main(_argv(folder, data, go, *more)) == 0
    finally:
        rd.Decider.ask = was
    (run,) = list((data / "paper-trading").iterdir())
    rows = rd.read_events(run)
    return dict(folder=run, rows=rows, asked=asked, header=json.loads((run / "program-header.json").read_text()))


@pytest.fixture(scope="module")
def default_run(folder, tmp_path_factory):
    return _in_process(folder, tmp_path_factory.mktemp("default"))


# ================================================================================================================= D4 the book
def test_d4_every_question_holds_every_level_of_the_book_at_its_tick_and_the_guard_passes(default_run):
    from tools.kgraph import signal_packet as sp
    journal = {r["signal_sequence"]: r for r in default_run["rows"] if r["kind"] == "question"}
    assert default_run["asked"] and len(journal) == len(default_run["asked"])
    for q in default_run["asked"]:
        row = journal[q["sequence"]]
        state = q.get("state")
        assert state is not None and "state_left_out" not in row, row.get("state_left_out")
        left = [x for x in state["left_out"] if x["name"] == "book"]
        assert state["book"] is not None and not left, left
        assert row["book_levels_bid"] == len(state["book"]["bid"]) > 1 and row["book_levels_ask"] == len(state["book"]["ask"]) > 1
        # every order at every level, and the level's size is its queue's
        assert all(sum(s for _, s in lv["queue"]) == lv["size"] and lv["orders"] == len(lv["queue"]) for side in ("bid", "ask") for lv in state["book"][side])
        assert state["book"]["bid"][0]["price"] == state["inputs"]["tick"]["bid"] and state["book"]["ask"][0]["price"] == state["inputs"]["tick"]["ask"]
        assert sp.state_sha256(state) == row["state_sha256"], "job C's hash is the platform's with the book in the state"
    print("D4: questions", len(journal), "all with the book; levels bid", sorted({r["book_levels_bid"] for r in journal.values()}))


# ================================================================================================= D2 which starts send an order
PROGRAM = "decider_take_where_readable"


def _refused(folder, tmp_path, *more):
    """The run program set up with `more` on a rows folder that does not exist: a refusal at set-up comes before any row is read."""
    data = base._scratch_data(tmp_path / f"data{len(list(tmp_path.iterdir()))}")
    go = base._check_go(tmp_path, given_by="a check of test_wiring_job_d.py")
    cmd = [sys.executable, "-m", base.RUN_PROGRAM, *_argv(tmp_path / "no-rows-here", data, go, *more)]
    r = base._run(cmd)
    assert r.returncode != 0 and not (data / "paper-trading").exists(), (more, r.returncode)
    return r.stderr


def test_d2_a_name_that_is_not_an_option_is_refused_at_set_up_before_a_row_is_read(folder, tmp_path):
    for more, word in ((("--order-rules", "CL14,CL99"), "no rule is named 'CL99'"), (("--order-rules", " , "), "names no rule"),
                       (("--program", "decider_v3"), "no decider program is named 'decider_v3'"),
                       (("--picking", "picking_best"), "no picking is named 'picking_best'"),
                       (("--picking", "picking_one_named_exit"), "is not among the exit options"),
                       (("--picking", "picking_one_named_exit", "--picked-exit", "o9"), "'o9' is not among the exit options"),
                       (("--picked-exit", "o4_step_against"), "takes no exit's name")):
        said = _refused(folder, tmp_path, *more)
        assert word in said, (more, said[-600:])


def _packets(work, folder, *more):
    """A platform run of at most 50 rows with every packet the program was asked kept (real packets of real stored rows)."""
    from tools.decider import row_deciders as rd
    packets, was = [], rd.build_packet
    slimmed, slim_was = [], rd.Texts.slim
    held_ns, hold_was = [], None

    def slim(self, entry):
        whole = json.dumps(entry, default=str)          # the entry as made, before the call's record is written
        out = slim_was(self, entry)
        slimmed.append((whole, json.dumps(out, default=str)))
        return out

    from tools.decider import feed_rows as fr
    fr.load_engine(base.PLATFORM)
    from paper_platform.paper_execution import PaperExecution
    hold_was = PaperExecution.ask_hold_calls

    def ask_hold_calls(self, *a):                       # THE WHOLE HOLD CALL: readings, pick, record, the platform's journal row
        t = time.perf_counter_ns()
        calls = sum(1 for v in self.venues.values() for k in v.holding if v.inventory[k])
        out = hold_was(self, *a)
        held_ns.append((time.perf_counter_ns() - t, calls))
        return out

    def build(sig, prior, run, tick, before, marked=None, shared=None):
        out = was(sig, prior, run, tick, before, marked, shared)
        packets.append((sig["sequence"], out))
        return out

    rd.build_packet, rd.Texts.slim, PaperExecution.ask_hold_calls = build, slim, ask_hold_calls
    try:
        return dict(_in_process(folder, work, *more), packets=packets, slimmed=slimmed, held_ns=held_ns)
    finally:
        rd.build_packet, rd.Texts.slim, PaperExecution.ask_hold_calls = was, slim_was, hold_was


@pytest.fixture(scope="module")
def noskip_run(folder, tmp_path_factory):
    return _packets(tmp_path_factory.mktemp("noskip"), folder, "--program", PROGRAM, "--picking", "picking_exit_state_alone")


def test_d2_the_default_is_every_rule_and_decider_v2(default_run):
    header = default_run["header"]
    assert header["order_rules"].startswith("every rule") and header["answers_off"] is None
    assert header["decider_program"] == "decider_v2" and header["picking"] == "picking_as_run_9c738b13" and header["picked_exit"] is None
    assert header["go"]["rows_at_most"] == base.FIRST
    assert {r["by"] for r in default_run["rows"] if r["kind"] == "decider reading"} == {"decider_v2 from the stored rows"}
    assert not any("conditions" in r for r in default_run["rows"] if r["kind"] == "decider reading")


def test_d2_the_program_that_does_not_skip_takes_every_readable_start_and_journals_the_seven_conditions(noskip_run):
    from tools.decider import closing_options as co
    from tools.decider.programs import decider_v2
    header, rows = noskip_run["header"], noskip_run["rows"]
    assert header["decider_program"] == PROGRAM and header["picking"] == "picking_exit_state_alone"
    readings = [r for r in rows if r["kind"] == "decider reading"]
    assert readings and {r["by"] for r in readings} == {f"{PROGRAM} from the stored rows"}
    # the first packet built for a signal is the one the decider was asked with (a later hold call builds its own, at its own tick)
    packets = dict(reversed(noskip_run["packets"]))
    for r in readings:
        assert not r["guard_problems"] and r["answer"] == "take"
        assert [c["name"] for c in r["conditions"]] == list(co.PROGRAM_ORDER)
        assert all(c["says"] in co.SAYS and c["reason"] for c in r["conditions"])
        # the seven sayings are decide()'s own conditions: the first that says close is the tag decider_v2 answers the same packet with
        whole = decider_v2.decide(packets[r["signal_sequence"]])
        first = next((c["name"] for c in r["conditions"] if c["says"] == "close"), None)
        tag = whole["why"].split("]")[0] + "]" if whole["action"] == "skip" and whole["why"].startswith("[") else None
        assert co.TAG_OF.get(first) == tag, (r["signal_sequence"], first, whole["why"])
    assert all(a["action"] == "take" for a in rows if a["kind"] == "answer")


def test_d2_the_program_skips_only_what_it_cannot_read(noskip_run):
    from tools.decider.programs import decider_take_where_readable as take, decider_v2
    _, packet = noskip_run["packets"][0]
    sig = next(l for l in packet["lines"] if l.get("section") == "signal")
    # change: the signal line's quote is made crossed (bid above ask): decider_v2 skips it, this program takes it
    fields = decider_v2._fields(sig["text"])
    crossed = dict(packet, lines=[dict(l, text=l["text"].replace(f"bid={fields['bid']}", f"bid={int(fields['ask']) + 1000000}")) if l is sig else l
                                  for l in packet["lines"]])
    assert decider_v2.decide(crossed)["why"].startswith("[crossed-quote]") and take.decide(crossed)["action"] == "take"
    # change: the state lines are taken away, then the signal line's side: each is what cannot be read
    for bad in (dict(packet, lines=[l for l in packet["lines"] if l.get("row_kind") != "state"]),
                dict(packet, lines=[dict(l, text=l["text"].replace(f"side={fields['side']}", "side=none")) if l is sig else l for l in packet["lines"]]),
                dict(packet, lines=[l for l in packet["lines"] if l is not sig])):
        got = take.decide(bad)
        assert got["action"] == "skip" and got["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ), got


@pytest.fixture(scope="module")
def listed_run(folder, tmp_path_factory, default_run):
    opened = [r["rule"] for r in default_run["rows"] if r["kind"] == "paper order" and r["action"] == "open"]
    assert len(set(opened)) > 1, "the default run's 50 rows order more than one rule"
    return opened, _in_process(folder, tmp_path_factory.mktemp("listed"), "--order-rules", sorted(set(opened))[0])


def test_d2_a_list_given_sends_orders_for_its_rules_alone_managers_named_off_and_every_signal_is_still_journaled(listed_run, default_run):
    from tools.decider import row_deciders as rd
    opened, got = listed_run
    one = sorted(set(opened))[0]
    header, rows = got["header"], got["rows"]
    assert header["order_rules"] == [one] and one not in header["answers_off"]
    assert {"CX05", "CX11", "CX13"} <= set(header["answers_off"]), "the managers' names are among the names switched off"
    orders = [r for r in rows if r["kind"] == "paper order" and r["action"] == "open"]
    assert orders and {r["rule"] for r in orders} == {one}
    signals = [(r["rule"], r["action"], r.get("position")) for r in rows if r["kind"] == "signal" and r["action"] == "open"]
    assert signals == [(r["rule"], r["action"], r.get("position")) for r in default_run["rows"] if r["kind"] == "signal" and r["action"] == "open"]
    assert {r["rule"] for r in rows if r["kind"] == "question"} == {one}
    starts = rd.read_record(got["folder"], "starts.jsonl")
    assert [s["rule"] for s in starts] == [s[0] for s in signals] and all(s["entry_readings"] for s in starts)


# ====================================================================================== D3 the size among the kind's own starts so far
def test_d3_the_words_are_the_thirds_of_research_combine_and_fewer_than_three_says_no_reading():
    from tools.decider import research_combine as rcm
    from tools.decider import row_deciders as rd
    for held_n in range(0, 40):
        held = list(range(0, held_n))
        for value in (-1, held_n // 3, held_n // 2, held_n, held_n + 1):
            got = rd.size_word(held, value)
            if held_n + 1 < 3:
                assert got is None
            else:
                place = sum(1 for v in held if v <= value) + 1
                assert got == rcm.SPEED_WORDS[rcm.THIRDS.index(rcm.third_of(place, held_n + 1))], (held_n, value)


def test_d3_every_start_is_placed_among_its_kinds_starts_so_far_from_the_stored_size_at_its_tick(default_run, folder):
    import pyarrow.parquet as pq
    from tools.decider import row_deciders as rd
    starts = rd.read_record(default_run["folder"], "starts.jsonl")
    stored = {}
    for p in sorted(folder.glob("calc-flow_peak-2023*-part*.parquet")):
        t = pq.read_table(p, columns=["position_on_tape", "flow_bought_20s", "flow_sold_20s"]).to_pylist()
        stored.update({r["position_on_tape"]: None if r["flow_bought_20s"] is None or r["flow_sold_20s"] is None else r["flow_bought_20s"] + r["flow_sold_20s"] for r in t})
    so_far, seen = {}, set()
    for s in starts:
        r = s["size_so_far"]
        assert r["kind"] == f"rule-{s['rule']}" and r["direction"] == {"buy": "up", "sell": "down"}[s["side"]]
        assert r["size_traded_20s"] == stored[s["position"]], "the size is calc-flow_peak's at the start's own tick"
        held = so_far.setdefault((r["kind"], r["direction"]), [])
        assert r["starts_so_far"] == len(held) + 1 and r["word"] == (rd.size_word(sorted(held), r["size_traded_20s"]) or "no reading")
        assert "so far in this run" in r["text"]
        held.append(r["size_traded_20s"])
        seen.add(r["word"])
    assert "no reading" in seen
    readings = [r for r in default_run["rows"] if r["kind"] == "decider reading"]
    by = {s["sequence"]: s["size_so_far"] for s in starts}
    assert readings and all(r["size_so_far"] == by[r["signal_sequence"]] for r in readings)
    print("D3:", len(starts), "starts;", {w: sum(1 for s in starts if s["size_so_far"]["word"] == w) for w in seen})


# ================================================================================ D1 the laid lines through the run program (50 rows)
def test_d1_the_run_writes_the_laid_lines_and_says_what_it_did_not_lay(noskip_run):
    from tools.decider import row_deciders as rd
    folder_run, header, rows = noskip_run["folder"], noskip_run["header"], noskip_run["rows"]
    lines = rd.read_record(folder_run, "laid.jsonl")
    starts = [x for x in lines if x["line"] == "laid start"]
    results = [x for x in lines if x["line"] == "paper result"]
    opens = [r for r in rows if r["kind"] == "signal" and r["action"] == "open"]
    assert opens and {(f"rule-{r['rule']}", r["trade_id"]) for r in opens} <= {(s["start_kind"], s["trade_id"]) for s in starts if s["laid"]}
    assert header["program_starts_not_laid"] == rd.PROGRAM_NOT_LAID and header["deciders"]["laid"]["not_laid"] == rd.PROGRAM_NOT_LAID
    assert header["deciders"]["laid"]["result_lines"] == len(results) > len(starts)
    assert all(r["status"] for r in results)
    ticks = rd.read_record(folder_run, "ticks.jsonl")
    stretch = [t for t in ticks if t["in_stretch"]]
    calls = [r for r in rd.iter_events(folder_run) if r["kind"] == "hold call"]      # as journaled, not joined
    held = list(map(json.loads, rd.open_record(folder_run, "holds.jsonl")))
    sizes = {}
    for p in sorted(folder_run.iterdir()):
        if p.name.startswith(("events", "ticks", "signals", "holds", "starts", "laid", "option-texts", "open-at-end")):
            b = p.read_bytes()
            raw = gzip.decompress(b) if p.suffix == ".gz" else b
            sizes[p.name] = (len(raw), len(b) if p.suffix == ".gz" else len(gzip.compress(b, 6)))
    print("MEASURED files (raw, gzip) bytes:", sizes)
    print("MEASURED a hold call, file bytes over", len(calls), "calls (raw, gzip): journal", tuple(v // len(calls) for v in sizes["events.jsonl.gz" if "events.jsonl.gz" in sizes else "events.jsonl"]),
          "holds", tuple(v // len(calls) for v in sizes["holds.jsonl.gz"]))
    spent, asked_of = sum(n for n, _ in noskip_run["held_ns"]), sum(c for _, c in noskip_run["held_ns"])
    print("MEASURED the whole hold call: mean ms", round(spent / max(asked_of, 1) / 1e6, 3), "over", asked_of, "trade-ticks; mean ms a tick of the stretch",
          round(sum(t["wall_ns"] for t in stretch) / len(stretch) / 1e6, 3), "; peak RSS MB", header["max_rss_kb"] // 1024)
    print("MEASURED", len(stretch), "ticks of the stretch: laid ns a tick mean", sum(t["laid_ns"] for t in stretch) // len(stretch), "most",
          max(t["laid_ns"] for t in stretch), "; whole tick ns mean", sum(t["wall_ns"] for t in stretch) // len(stretch), "; decider ns a hold call",
          sum(t["decider_ns"] for t in stretch) // max(len(calls), 1), "; max rss kb", header["max_rss_kb"])


# ============================================================================== D-c the records' size; D-d open at the end; item 4
def test_dc_each_options_fixed_text_once_a_run_and_a_reader_has_every_word(noskip_run):
    from tools.decider import row_deciders as rd
    folder_run = noskip_run["folder"]
    for name in ("ticks", "signals", "holds", "starts", "laid"):
        assert (folder_run / f"{name}.jsonl.gz").exists() and not (folder_run / f"{name}.jsonl").exists(), name
    lines = list(map(json.loads, rd.open_record(folder_run, "option-texts.jsonl")))
    assert lines and len({(x["name"], x["sha256"]) for x in lines}) == len(lines), "each text once a run"
    assert [x["id"] for x in lines] == list(range(len(lines))), "a small whole number in order of first use"
    texts = rd.read_texts(folder_run)
    calls = [r for r in rd.iter_events(folder_run) if r["kind"] == "hold call"]
    assert calls
    for c in calls:
        for e in c["options"] + c["question"]["offered"]:
            assert e["read"] == [] and type(e["text"]) is int and texts[e["text"]][0] == e["name"] and not {"label", "kind", "picking", "said_as"} & set(e)
            assert {"name", "says", "reason", "reading"} <= set(e)
    whole = [r for r in rd.read_events(folder_run) if r["kind"] == "hold call"]
    held = rd.read_record(folder_run, "holds.jsonl")
    assert [c["options"] for c in whole] == [h["entries"] for h in held]
    for h in held:
        for e in h["entries"] + h["entry_readings"]:
            assert e["label"] and e["read"] and "text" not in e


def test_dc_the_entry_read_back_equals_the_entry_as_it_was_made_on_every_real_hold_call(noskip_run):
    from tools.decider import row_deciders as rd
    texts, made = rd.read_texts(noskip_run["folder"]), noskip_run["slimmed"]
    assert made
    for whole, slim in made:
        assert rd.join_entry(json.loads(slim), texts) == json.loads(whole), json.loads(whole)["name"]
    # the record lines are compact
    with rd.open_record(noskip_run["folder"], "holds.jsonl") as f:
        line = f.readline().rstrip("\n")
    assert line == json.dumps(json.loads(line), separators=(",", ":"))


def test_dd_each_orders_trade_still_open_at_the_end_has_a_line_of_its_own(noskip_run):
    from tools.decider import row_deciders as rd
    folder_run, header, rows = noskip_run["folder"], noskip_run["header"], noskip_run["rows"]
    lines = rd.read_record(folder_run, "open-at-end.jsonl")
    last = max(r["position"] for r in rows if r["kind"] == "flow line")
    open_then = {(r["rule"], r["trade_id"]) for r in rows if r["kind"] == "open trade" and r["position"] == last}
    assert open_then and open_then == {(x["rule"], x["trade_id"]) for x in lines if x["held"]}
    assert all(x["status"] == rd.OPEN_AT_END and x["last_position_on_tape"] == last and not {"bid_change", "ask_change", "result"} & set(x)
               for x in lines)
    assert header["deciders"]["open_at_the_end"] == len(lines)
    assert "rows_at_most counts the rows of the stretch" in header["notes"]["go_rows_at_most"] and "one_named_exit" not in header["notes"]


def test_item4_what_came_after_names_the_program_that_ran(noskip_run):
    from tools.decider import row_deciders as rd
    lines = rd.read_record(noskip_run["folder"], "afterwards.jsonl")
    by = {x["decision"]["by"] for x in lines if x.get("decision") and x["decision"]["source"] == "decisions.jsonl"}
    assert by == {f"{PROGRAM} from the stored rows"}


# ============================================================================== E-a every difference written; E-b a row with no tick
def test_ea_every_row_for_row_difference_is_written_whole_none_dropped(folder, tmp_path_factory, monkeypatch):
    from tools.decider import feed_rows as fr
    from tools.decider import row_deciders as rd
    fr.load_engine(base.PLATFORM)
    # change: the comparison of the two lines is made to say "differs" at every value of real rows (nothing differs on them)
    monkeypatch.setattr(fr, "differs", lambda stored, made: True)
    got = _in_process(folder, tmp_path_factory.mktemp("differs"))
    lines = rd.read_record(got["folder"], "differences.jsonl")
    d = got["header"]["deciders"]
    assert len(lines) > 10 and len(lines) == d["row_for_row_differences"] == d["lines_differ"]
    assert all(set(x) == {"position", "column", "stored", "platform"} for x in lines)
    head = json.loads((got["folder"] / "header.json").read_text())
    assert head["row_for_row"] == dict(differences=len(lines), every_one_in="differences.jsonl.gz", lines_compared=d["lines_compared"],
                                       lines_differ=len(lines))


def test_eb_a_signal_row_with_no_tick_of_its_own_takes_the_last_tick_the_gate_handed(folder):
    import types
    from tools.decider import feed_rows as fr
    from tools.decider import row_deciders as rd
    fr.load_engine(base.PLATFORM)
    d = rd.Driver(folder, base.DAY, base.FROM_NS, base.TO_NS, None, types.SimpleNamespace(pace=None, on_message=None))
    handed = []
    for tick in d.walk:
        d.advance(tick)
        handed.append(tick)
        if len(handed) == 50:
            break
    # change: two messages the rows gate does not pass come after the real rows (no tick), then a signal row written here, with the
    # received time of no tick: the walk has no row of the gate's at or just before it
    d.advance(None)
    d.advance(None)
    row = dict(kind="signal", sequence=1, run="check", rule="CL11", side="buy", trade_id="t-eb", action="open",
               received=handed[-1].received_ns + 1, reason="check")
    d.on_event(row)
    assert d.signal_log[-1] == (row, (handed[-1].received_ns, handed[-1].position))
    assert d.trades[("CL11", "t-eb")]["opening"]["tick"] is handed[-1] and d.trades[("CL11", "t-eb")]["opening"]["before"] is handed[-2]


def test_fc_the_header_says_where_the_sessions_ideas_begin_and_counts_the_rule_starts_laid_by_kind(noskip_run):
    import collections
    from tools.decider import row_deciders as rd
    notes = noskip_run["header"]["notes"]
    lines = rd.read_record(noskip_run["folder"], "laid.jsonl")
    laid = collections.Counter(x["start_kind"] for x in lines if x["line"] == "laid start" and x["laid"] and x["start_kind"].startswith("rule-"))
    assert laid and notes["rule_starts_laid_in_this_run_by_kind"] == dict(laid)
    said = notes["ideas_begin_at_the_stretch"]
    assert "ideas begin at the stretch" in said and "CL01 and CL02 are armed by the platform session and send orders in a paper run" in said


def test_fd_the_header_says_how_many_opening_records_are_kept_and_their_bytes(noskip_run):
    held = noskip_run["header"]["deciders"]["opening_records"]
    opened = {(r["rule"], r["trade_id"]) for r in noskip_run["rows"] if r["kind"] == "signal" and r["action"] == "open"}
    # one record for every journaled opening, and one for each manager's trade asked about, sharing its parent's opening
    managers = held["of_them_managers_sharing_their_parents_opening"]
    asked = {(c["rule"], c["trade_id"]) for c in noskip_run["rows"] if c["kind"] == "hold call" and "/" in c["trade_id"]}
    assert opened and held["kept"] - managers == len(opened) and managers == len(asked) > 0
    assert 0 < held["ticks_they_keep"] <= 2 * len(opened) and held["bytes"] > 0


def test_g4_the_bytes_of_a_hold_call_on_the_platforms_gzip_journal_as_the_run_writes_it(noskip_run):
    import zlib
    path = noskip_run["folder"] / "events.jsonl.gz"
    if not path.exists():
        pytest.skip("this platform writes the journal plain: the gzip journal is the platform's opt-in (name it in PLATFORM_DIR)")
    packed = path.read_bytes()
    # the platform flushes after every row: each row's compressed bytes are the file's own bytes between two flush marks
    stream, rows, held, at, pieces = zlib.decompressobj(31), [], b"", 0, packed.split(b"\x00\x00\xff\xff")
    size = 0
    for i, piece in enumerate(pieces):
        chunk = piece + (b"\x00\x00\xff\xff" if i < len(pieces) - 1 else b"")
        held += stream.decompress(chunk)
        size += len(chunk)
        if held.endswith(b"\n"):
            rows.append((held, size))
            held, size = b"", 0
    assert not held and stream.eof and len(noskip_run["rows"]) == len(rows), "one flushed piece a row"
    assert all(line.count(b"\n") == 1 for line, _ in rows) and sum(n for _, n in rows) + size == len(packed)
    calls = [(len(line), n) for line, n in rows if json.loads(line)["kind"] == "hold call"]
    holds = noskip_run["folder"] / "holds.jsonl.gz"
    raw_holds = len(gzip.decompress(holds.read_bytes()))
    print("MEASURED G-4 on the gzip journal as written, bytes a hold call over", len(calls), "calls (raw, gzip):",
          "hold call rows alone", (sum(a for a, _ in calls) // len(calls), sum(b for _, b in calls) // len(calls)),
          "| the whole journal", (sum(len(line) for line, _ in rows) // len(calls), len(packed) // len(calls)),
          "| holds.jsonl.gz", (raw_holds // len(calls), holds.stat().st_size // len(calls)))
    assert calls
