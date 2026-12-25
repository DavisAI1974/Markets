"""Ticket 50, run 464, P5: the 17 CL rules' logic pulled out of the code into their rule files, and what each of the 32 rules says
at every tick.

Real records only: the daily files of trade day 2023-10-02 at Markets-record commit 360fdaa2ba69 (MARKETS_PLANES_GIT), fed in the
feed's own order from place 0 (the rows before 18:30 seat the book and warm the rules) up to AT MOST THE FIRST 50 ROWS OF THE
STRETCH. The platform is the working copy given by PLATFORM_DIR. Nothing is run on the stretch, no order, fill or trade is made
(the platform's Engine is driven by messages alone: no session, no paper execution) and nothing is kept as a result.
"""

import copy
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from tests.agent_program import test_row_feed_run as base

SCRATCH = Path("/home/user/tmp-pytest/464")
PLAN = base.PLAN
REFERENCE_COMMIT = "a9a3587"          # the platform the rules were pulled out of


def _platform():
    p = base.PLATFORM
    if not (p / "paper_platform" / "engine.py").exists():
        pytest.skip(f"no platform working copy at {p}")
    return p


def _cl_files():
    return sorted((_platform() / "paper_platform" / "rules").glob("CL*.json"))


# ======================================================================================================= P5a: the facts
def test_p5a_every_fact_has_a_name_what_it_reads_and_one_function():
    _platform()
    from tools.decider import feed_rows as fr
    fr.load_engine(base.PLATFORM)
    from paper_platform import cl_facts as cf
    for table in (cf.FACTS, cf.STANDING, cf.CLOSING):
        assert table and all(isinstance(k, str) and k and isinstance(v, str) and len(v) > 10 for k, v in table.items())
    for name in cf.STANDING:
        assert callable(getattr(cf.ClFacts, name)), name
    for name in cf.CLOSING:
        assert name == "hump_ended_as_prints_left_its_span" or callable(
            getattr(cf.ClFacts, "close_" + name, None) or getattr(cf.UnsidedFacts, "close_" + name, None)), name
    assert callable(cf.expire_hump)


# ============================================================================================ P5b: each file holds its rule
def test_p5b_every_cl_rule_file_holds_its_rule_and_its_specification_is_word_for_word():
    platform = _platform()
    files = _cl_files()
    assert [f.stem for f in files] == [f"CL{n:02d}" for n in range(1, 18)]
    from tools.decider import feed_rows as fr
    fr.load_engine(platform)
    from paper_platform.cl_rules_from_files import FILE_KEYS, check_file
    for f in files:
        now = json.loads(f.read_text())
        then = subprocess.run(["git", "-C", str(platform), "show", f"{REFERENCE_COMMIT}:paper_platform/rules/{f.name}"],
                              capture_output=True, text=True)
        if then.returncode:
            pytest.skip(f"{REFERENCE_COMMIT} is not in {platform}")
        was = json.loads(then.stdout)
        expected = was["specification"]
        if f.stem == "CL16":
            # Greg's word of 2026-12-25, "Take sandbox counts out": the one clause holding the two counts of the
            # recordings is taken out of CL16's specification, and nothing else.
            expected, taken = re.subn(r" \(\d+ of \d+ and \d+ of \d+ steps of the quote on the\s+two recordings of 2026-11-23\)",
                                      "", expected)
            assert taken == 1, f.name
        assert now["specification"] == expected, f.name                       # word for word
        assert all(now[k] == was[k] for k in was if k != "specification"), f.name   # nothing else it held is changed
        assert set(now) - set(was) == set(FILE_KEYS), f.name                 # only the machine-read keys are added
        assert check_file(f.stem, now) is None
        assert "file" in now["logic_version"] and was["specification"].split("(")[1].split(")")[0].split(",")[0] in now["logic_version"]


def test_p5b_no_rule_file_holds_a_count_of_the_recordings():
    # Greg's word of 2026-12-25: "Take sandbox counts out"
    files = sorted((_platform() / "paper_platform" / "rules").glob("C[LX]*.json"))
    assert len(files) == 32, [f.name for f in files]
    found = [(f.name, pat) for f in files for pat in (r"\d+ of \d+ steps of the quote", r"recordings of 2026-11-23")
             if re.search(pat, f.read_text())]
    assert not found, found


# ======================================================================================= P5c: the code reads the files
def test_p5c_the_reference_stays_in_place_unchanged():
    platform = _platform()
    r = subprocess.run(["git", "-C", str(platform), "diff", "--stat", REFERENCE_COMMIT, "--",
                        "paper_platform/claude_rules.py", "paper_platform/unsided_print_rules.py", "paper_platform/engine.py",
                        "paper_platform/rulebook.py"], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"{REFERENCE_COMMIT} is not in {platform}")
    assert r.stdout.strip() == ""


# ===================================================================================== P5d: the same signals, proved
@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    names = base._git("ls-tree", "-r", "--name-only", base.COMMIT).splitlines()
    dest = tmp_path_factory.mktemp("rows")
    for name in names:
        if any(f"-part{n:03d}" in name for n in range(1, 40)):
            continue
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base._git("show", f"{base.COMMIT}:{name}", binary=True))
    return dest


class LockCl:
    """Stands where engine.cl stands: the reference answers (the engine goes on with them) and the file-driven reader is asked
    the same thing at the same message; both are logged."""

    def __init__(self, ref, file, log):
        self.ref, self.file, self.log = ref, file, log

    @property
    def hump(self):
        return self.ref.hump

    @hump.setter
    def hump(self, value):
        self.ref.hump = value
        self.file.hump = value

    def at(self, m, t):
        r = self.ref.at(m, t)
        f = self.file.at(m, t)
        # (copied now: the engine's idea shares the signal's `conditions`, and CL04's close writes its run into them later)
        self.log["at"].append(dict(position=t["position"], ref=copy.deepcopy(r), file=copy.deepcopy(f), hump_same=self.ref.hump == self.file.hump,
                                   facts=[dict(fact=x["fact"], identity=x["identity"], values=x["values"]) for x in self.file.last_facts],
                                   gated=not (t["trade"] and t["aggressor"] is None)))
        return r

    def close(self, idea, m, t):
        mine = copy.deepcopy(idea)
        r = self.ref.close(idea, m, t)
        f = self.file.close(mine, m, t)
        keys = ("third_step_reference", "stepped_further", "conditions")
        self.log["close"].append(dict(position=t["position"], rule=idea["rule"], ref=r, file=f,
                                      idea_same={k: idea.get(k) == mine.get(k) for k in keys}))
        return r

    def __getattr__(self, name):
        return getattr(self.ref, name)


class LockUnsided:
    def __init__(self, ref, file, log):
        self.ref, self.file, self.log = ref, file, log

    def at(self, t):
        r = self.ref.at(t)
        f = self.file.unsided_at(t)
        self.log["unsided"].append(dict(position=t["position"], ref=copy.deepcopy(r), file=copy.deepcopy(f)))
        return r

    def close(self, idea):
        mine = copy.deepcopy(idea)
        r = self.ref.close(idea)
        f = self.file.close(mine, None, None)
        self.log["unsided_close"].append(dict(rule=idea["rule"], ref=r, file=f, idea_same=idea.get("stepped_further") == mine.get("stepped_further")))
        return r

    def __getattr__(self, name):
        return getattr(self.ref, name)


def _run(folder, first):
    """The platform's own Engine driven by the stored rows from place 0, the reference and the file-driven reader in lockstep."""
    from tools.decider import feed_rows as fr, row_feed as rf
    platform = _platform()
    fr.load_engine(platform)
    from paper_platform.cl_rules_from_files import FileRules
    from paper_platform.engine import Engine
    from paper_platform.rulebook import catalogue
    log = dict(at=[], close=[], unsided=[], unsided_close=[], events=[])
    eng = Engine(base.DAY, "r464", catalogue())
    file_rules = FileRules(catalogue())
    eng.cl = LockCl(eng.cl, file_rules, log)
    eng.unsided_print_rules = LockUnsided(eng.unsided_print_rules, file_rules, log)
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, first)
    feed = rf.RowFeed(folder, base.DAY, platform, rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN), to_ns=to_ns)
    n = 0
    for row, message in feed.pairs():
        log["events"] += eng.tick(message)
        n += 1
    log["messages"] = n
    return log


@pytest.fixture(scope="module")
def lock(folder):
    return _run(folder, base.FIRST)


def test_p5d_the_file_driven_reader_gives_the_references_signals_tick_by_tick(lock):
    assert lock["messages"] > 7000 and lock["at"]
    bad = [e for e in lock["at"] if e["ref"] != e["file"] or not e["hump_same"]]
    assert not bad, bad[:3]
    bad = [e for e in lock["unsided"] if e["ref"] != e["file"]]
    assert not bad, bad[:3]
    signals = {}
    for e in lock["at"] + lock["unsided"]:
        for s in e["ref"]:
            signals[s["rule"]] = signals.get(s["rule"], 0) + 1
    assert signals, "no CL rule signalled on these rows: the lockstep would prove nothing"
    print("SIGNALS OF THE REFERENCE, EQUAL IN THE FILE-DRIVEN READER, BY RULE (warm-up included):", dict(sorted(signals.items())))


def test_p5d_the_closes_and_what_they_write_on_the_idea_are_the_same(lock):
    assert lock["close"] or lock["unsided_close"]
    bad = [c for c in lock["close"] if c["ref"] != c["file"] or not all(c["idea_same"].values())]
    assert not bad, bad[:3]
    bad = [c for c in lock["unsided_close"] if c["ref"] != c["file"] or not c["idea_same"]]
    assert not bad, bad[:3]
    reasons = sorted({(c["rule"], c["ref"]) for c in lock["close"] if c["ref"]})
    print("CLOSE CALLS:", len(lock["close"]) + len(lock["unsided_close"]), "REASONS SEEN:", reasons)


def test_p5a_a_fact_is_worked_out_from_nothing_later_than_its_tick(folder, lock):
    # the same rows fed only up to the 25th row of the stretch: every fact of every tick it reaches is the one the longer run found
    short = _run(folder, 25)
    full = {e["position"]: e["facts"] for e in lock["at"]}
    assert short["at"] and len(short["at"]) < len(lock["at"])
    assert all(full[e["position"]] == e["facts"] for e in short["at"])
    assert any(e["facts"] for e in short["at"]), "no fact was seen on the shorter run: nothing proved"


# =================================================================================== P5e: what each of the 32 rules says
@pytest.fixture(scope="module")
def table(folder, lock):
    from tools.decider import feed_rows as fr, row_feed as rf, rules_say
    platform = _platform()
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, base.FIRST)
    feed = rf.RowFeed(folder, base.DAY, platform, rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN), to_ns=to_ns)
    say = rules_say.RulesSay(base.DAY, platform)
    lines = [l for _, m in feed.pairs() if (l := say.tick(m)) is not None]
    return say, lines


def test_p5e_a_line_for_every_tick_the_gate_passes_with_a_column_for_each_of_the_32_rules(table, folder):
    from tools.decider import rules_say
    say, lines = table
    assert len(say.names) == 32 and lines
    cols = rules_say.RulesSay.columns(say.rules, say.fact_names)
    assert all(list(l) == cols for l in lines)
    assert not [c for c in cols if c.startswith("after.")] and len(cols) == 2 + 96 + len(say.fact_names)
    from tools.decider import row_feed as rf
    to_ns = lines[-1]["received_time_ns"] + 1
    assert [l["position_on_tape"] for l in lines] == rf.gate_places(folder, base.DAY, to_ns)


def test_p5e_its_fires_equal_the_engines_own_signals_and_closes_there(table, lock):
    say, lines = table
    by_pos = {l["position_on_tape"]: l for l in lines}
    # CL: the reference's confirmed signals of the tick (CL01 to CL15 only where the print has a side; CL16 and CL17 at the print)
    want = {}
    for e in lock["at"]:
        if e["gated"]:
            for s in e["ref"]:
                want.setdefault((e["position"], s["rule"]), set()).add(s["side"])
    for e in lock["unsided"]:
        for s in e["ref"]:
            want.setdefault((e["position"], s["rule"]), set()).add(s["side"])
    got = {}
    for pos, l in by_pos.items():
        for r in say.names:
            if l[f"{r}__fires"] != "none" and r.startswith("CL"):
                got[(pos, r)] = set(l[f"{r}__fires"].split("+"))
    in_gate = {k: v for k, v in want.items() if k[0] in by_pos}
    assert got == in_gate and got
    # CX entry rules: the engine's own open events
    opened = {}
    for ev in lock["events"]:
        if ev["action"] == "open" and say.rules[ev["rule"]]["family"] == "CX" and ev.get("position") in by_pos:
            opened.setdefault((ev["position"], ev["rule"]), set()).add(ev["side"])
    got_cx = {(p, r): set(l[f"{r}__fires"].split("+")) for p, l in by_pos.items() for r in say.names
              if r.startswith("CX") and say.rules[r]["role"] != "manager" and l[f"{r}__fires"] != "none"}
    assert got_cx == opened
    print("CL FIRES LAID:", len(got), "CX ENTRY FIRES LAID:", len(got_cx))


def test_p5e_the_written_table_is_lined_up_with_the_rows_by_position_and_holds_no_afterwards_column(table, folder, tmp_path):
    import pyarrow.parquet as pq
    from tools.decider import feed_rows as fr, row_feed as rf, rules_say
    platform = _platform()
    to_ns = fr.end_of_first(folder, base.DAY, base.FROM_NS, base.TO_NS, base.FIRST)
    r = rules_say.write_table(folder, base.DAY, platform, rf.instrument_id_of(platform / "paper_platform" / "execution_plans" / PLAN),
                              tmp_path, to_ns=to_ns)
    assert r["ticks"] == len(table[1]) and r["files"] and r["files"][0]["name"] == "calc-rules_say-20231002-part000.parquet"
    t = pq.read_table(tmp_path / r["files"][0]["name"])
    assert not [c for c in t.column_names if c.startswith("after.")]
    assert t.column("position_on_tape").to_pylist() == [l["position_on_tape"] for l in table[1]]
    assert (tmp_path / "CALC-rules_say-20231002.json").exists() and r["made_by"] and r["closes_note"]


def test_p5e_its_cl_closes_are_the_engines_own_closes(table, lock):
    say, lines = table
    by_pos = {l["position_on_tape"]: l for l in lines}
    engine = [ev for ev in lock["events"] if ev["action"] == "close" and say.rules[ev["rule"]]["family"] == "CL"
              and ev["reason"] not in ("trade day ended",)]
    at_a_tick = {(ev["position"], ev["rule"]) for ev in engine if ev.get("position") is not None and "during settlement" not in ev["reason"]}
    got = {(p, r) for p, l in by_pos.items() for r in say.names if r.startswith("CL") and l[f"{r}__closes"]}
    assert at_a_tick and at_a_tick <= got
    # a close the table has and the engine has not at a tick is one the engine made between two messages (the hump's span ran out)
    extra = got - at_a_tick
    between = [ev for ev in engine if ev.get("position") is None]
    assert len(extra) == len(between) and all(r in ("CL07", "CL08") for _, r in extra), (sorted(extra)[:5], len(between))
    print("CL CLOSES AT A TICK, ENGINE AND TABLE:", len(at_a_tick), "; BETWEEN MESSAGES (HUMP SPAN):", len(between))


JOURNAL = Path("/home/user/markets-data/tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
               "30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f/events.jsonl.gz")


def test_p5d_the_file_driven_signals_laid_beside_the_kept_journal_of_run_9c738b13_on_the_first_50_rows(folder, tmp_path):
    from tools.decider import lay_cl_signals as lay
    if not JOURNAL.exists():
        pytest.skip(f"the kept journal {JOURNAL} is not on this machine")
    r = lay.lay(folder, _platform(), base.DAY, base.FROM_NS, base.TO_NS, JOURNAL, tmp_path, first=base.FIRST)
    lines = [json.loads(l) for l in (tmp_path / "cl-signals-laid-20231002.jsonl").read_text().splitlines()]
    assert r["lines"] == len(lines) and lines
    assert r["file_driven_signals"] and r["journal_signals"]
    odd = [l for l in lines if l["match"] != "both"]
    assert not odd, odd[:3]          # every signal of the first 50 rows is in both, field for field; none is dropped
    print("LAID BESIDE THE KEPT JOURNAL (first 50 rows):", r["counts"])
