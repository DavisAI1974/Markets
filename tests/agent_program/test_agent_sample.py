"""THE SAMPLE'S DRY RUN (Q-8), on the REAL rows of a build day. The check itself makes the one run of the program,
`--dry --layout both --every 72`, with `anthropic.Anthropic` made to raise and every socket made to raise, and then reads what
it wrote. NOTHING IS SENT TO A MODEL: no run of this check is without `--dry` except the two that stop before anything is walked.

    RESEARCH_DAY=20231003 AQ_OUT=<folder> python3 -m pytest tests/agent_program/test_agent_sample.py -s
"""
import gzip
import hashlib
import inspect
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import anthropic
import pytest

from tools.decider import agent_question as aq
from tools.decider import agent_sample as sample
from tools.decider import stack_trader as st
from .test_agent_question import Held, OUT, QUESTIONS, STACKS, WALL, said, why_sentences
from .test_real_time_cut_tape import DAY, FROM_NS, ROWS, TO_NS, TRADE_DAY

REPO = Path(__file__).resolve().parents[2]
MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6")


def expect_rows() -> int:
    from root import tape
    return sum(1 for _, (r,) in tape.rows_for_calculations(ROWS, TRADE_DAY, ["received_time_ns"]) if FROM_NS <= r < TO_NS)


def arguments(out: Path, count: int, *more) -> list:
    return ["--rows", str(WALL), "--trade-day", TRADE_DAY.isoformat(), "--from-ns", str(FROM_NS), "--to-ns", str(TO_NS),
            "--expect-rows", str(count), "--stacks", str(STACKS), "--out", str(out), "--every", "72", *more]


@pytest.fixture(scope="module")
def dry():
    out = OUT / f"dry-{DAY}"
    assert not out.exists(), f"{out} holds an earlier run: a record is never written over"
    count = expect_rows()
    made = []

    def refused(*a, **k):
        made.append(1)
        raise AssertionError("a client or a socket was made in a dry run")

    patch = pytest.MonkeyPatch()
    patch.setattr(anthropic, "Anthropic", refused)
    patch.setattr(socket, "socket", refused)
    patch.setattr(socket, "create_connection", refused)
    began = time.monotonic()
    try:
        status = sample.main(arguments(out, count, "--dry", "--layout", "both"))
    finally:
        patch.undo()
    assert status == 0 and not made
    said(f"(Q-8) the dry run: {time.monotonic() - began:.1f} s; no client and no socket was made")
    with gzip.open(OUT / f"q-{DAY}.jsonl.gz", "rt", encoding="utf8") as f:
        whole = [json.loads(x) for x in f]
    return out, json.loads((out / "header.json").read_text()), whole, count


def test_q8_the_questions_of_the_sample(dry):
    out, header, whole, count = dry
    sizes = [json.loads(x) for x in (out / "sizes.jsonl").read_text().splitlines()]
    assert len(sizes) == QUESTIONS[DAY] == len(whole) == header["questions"]
    assert [s["position_on_tape"] for s in sizes] == [w[0] for w in whole]
    for i, layout in enumerate(aq.LAYOUTS):
        assert [s["sha256"][layout] for s in sizes] == [w[1 + i] for w in whole]
    taken = whole[::72]
    assert header["sample"]["questions"] == len(taken) == (203 if DAY == "20231003" else 186)
    for i, layout in enumerate(aq.LAYOUTS):
        texts = (out / f"sample-{layout}.jsonl").read_text().splitlines()
        assert [aq.sha(t) for t in texts] == [w[1 + i] for w in taken]
        assert [aq.read(t, layout)["tick"]["position_on_tape"] for t in texts] == [w[0] for w in taken]
        fixed = (out / f"fixed-part-{layout}.txt").read_text()
        assert fixed == aq.fixed_part(st.load_stacks(STACKS), layout)
        whys = why_sentences(Held(st.load_stacks(STACKS)))
        assert not [1 for w in whys if w in fixed or any(w in t for t in texts)]
        assert header["fixed_part"][layout]["bytes"] == len(fixed.encode())
        total = sorted(sum(v[0] for v in s["parts"][layout].values()) for s in sizes)
        assert header["sizes"][layout]["all_parts"]["sum"] == sum(total)
    assert header["go"] == "no go: a build day's dry run" and header["sent"] == "nothing is sent"
    assert header["program_sha256"] == hashlib.sha256(Path(sample.__file__).read_bytes()).hexdigest()
    assert header["stacks_file_sha256"] == hashlib.sha256(STACKS.read_bytes()).hexdigest()
    said(f"(Q-8) {len(sizes)} questions sized; {len(taken)} of them written, each the same bytes as the question program's at its tick; "
         f"output {out}")


def run_program(*args, env):
    return subprocess.run([sys.executable, "-m", "tools.decider.agent_sample", *args], cwd=REPO, env=env, capture_output=True, text=True,
                          timeout=120)


def test_q8_without_dry_it_stops_before_the_walk(tmp_path):
    env = {k: v for k, v in os.environ.items()
           if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    began = time.monotonic()
    done = run_program(*arguments(tmp_path / "no-key", 1), env=env)
    assert done.returncode != 0 and "nothing is sent" in done.stderr and "count proved" not in done.stdout
    assert not (tmp_path / "no-key").exists()
    for extra, said_ in (({"ANTHROPIC_API_KEY": ""}, "nothing is sent"),
                         ({"ANTHROPIC_API_KEY": "a-word-by-the-check", "ANTHROPIC_AUTH_TOKEN": "a-word-by-the-check"},
                          "ANTHROPIC_AUTH_TOKEN"),
                         ({"ANTHROPIC_API_KEY": "a-word-by-the-check", "ANTHROPIC_CUSTOM_HEADERS": "a-word-by-the-check"},
                          "ANTHROPIC_CUSTOM_HEADERS")):
        done = run_program(*arguments(tmp_path / "refused", 1), env=dict(env, **extra))
        assert done.returncode != 0 and said_ in done.stderr and "count proved" not in done.stdout, extra
        assert not (tmp_path / "refused").exists()
    env.update(ANTHROPIC_API_KEY="set-by-the-check-and-not-a-key", ANTHROPIC_BASE_URL="http://127.0.0.1:9")
    done = run_program(*arguments(tmp_path / "base-url", 1), env=env)
    assert done.returncode != 0 and "ANTHROPIC_BASE_URL" in done.stderr and "count proved" not in done.stdout
    assert not (tmp_path / "base-url").exists()
    for day in ("2023-10-02", "2023-10-18", "2023-10-16", "2023-10-04"):
        args = arguments(tmp_path / "day", 1, "--dry")
        args[3] = day
        done = run_program(*args, env=env)
        assert done.returncode != 0 and "count proved" not in done.stdout and not (tmp_path / "day").exists(), day
    done = run_program(*arguments(REPO / "never-written", 1, "--dry"), env=env)
    assert done.returncode != 0 and "git" in done.stderr
    said(f"(Q-8) no key, a set base url, four other trade days and an --out inside git: all stopped before the walk; "
         f"{time.monotonic() - began:.1f} s")


def test_q8_the_request_the_client_and_the_prices(monkeypatch):
    for model in MODELS:
        got = sample.request_args(model, "FIXED", "QUESTION", "low", 64000)
        assert got == dict(model=model, max_tokens=64000, system=[dict(type="text", text="FIXED", cache_control=dict(type="ephemeral"))],
                           messages=[dict(role="user", content="QUESTION")], output_config=dict(effort="low"))
        assert set(got) <= set(inspect.signature(anthropic.resources.messages.Messages.stream).parameters)
    made = []
    monkeypatch.setattr(anthropic, "Anthropic", lambda **k: made.append(k) or "a stand-in, never used")
    sample.make_client()
    assert made == [dict(max_retries=0)]
    assert sample.DEFAULT_MODELS == MODELS
    for model, (inp, outp, read) in dict(zip(MODELS, ((0.10, 0.50, 0.1), (2.0, 10.0, 0.05), (4.0, 20.0, 0.05)))).items():
        p = sample.PRICES[model]
        assert (p["input"], p["output"], p["cache_read_of_input"], p["cache_write_5m_of_input"]) == (inp, outp, read, 1.25)
        assert p["read_at"]
        one = dict(input_tokens=10 ** 6, output_tokens=10 ** 6, cache_read_input_tokens=10 ** 6, cache_creation_input_tokens=10 ** 6)
        assert abs(sample.charge(model, one) - (inp + outp + inp * read + inp * 1.25)) < 1e-12
    assert sample.PRICES["claude-haiku-5-5"]["prompts_up_to_tokens"] == 100_000
    trader = REPO / "tools" / "decider" / "stack_trader.py"
    assert hashlib.sha256(trader.read_bytes()).hexdigest() == "59adbf49deac0315be65722293f76c47141aab7d3488f19c1d6e8f114f500062"
    said("(Q-8) the request's arguments for the three models, the client's arguments, the price table and the trader's sha256")


# ====================================================================================================================
# B-2 to B-5, B-7 and B-11 held by a stand-in that sends nothing: no client of the SDK is made and no socket is opened. What
# the stand-in gives back are FORMS written by this check (a word, a token count of one), never market data.
# ====================================================================================================================
SENTINEL = "A-MESSAGE-TEXT-THAT-IS-NEVER-WRITTEN"


class Usage:
    def __init__(self, **held):
        self.held = held

    def to_dict(self):
        return dict(self.held)


class Refused(Exception):
    status_code, type, request_id = 404, "not_found_error", "a-request-id-by-the-check"


class Broke(Exception):
    status_code, type = 200, "overloaded_error"


class Stream:
    def __init__(self, mode):
        self.mode, self.request_id = mode, f"a-request-id-by-the-check-{mode}"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        yield "["
        if self.mode == "broke":
            raise Broke(SENTINEL)

    @property
    def current_message_snapshot(self):
        return type("Snapshot", (), {"usage": Usage(input_tokens=1, output_tokens=1)})()

    def get_final_message(self):
        refusal = self.mode == "refusal"
        return type("Message", (), dict(stop_reason="refusal" if refusal else "end_turn", model="a-model-the-message-names",
                                        stop_details={"category": "a-word-by-the-check"} if refusal else None,
                                        content=[type("Block", (), {"type": "text", "text": "not json"})()],
                                        usage=Usage(input_tokens=1, output_tokens=1)))()


class Client:
    """The stand-in: each model's requests answer in the order its script says; None is a failure before the stream."""

    def __init__(self, scripts):
        self.scripts, self.messages = {m: list(v) for m, v in scripts.items()}, self

    def stream(self, **kw):
        mode = self.scripts[kw["model"]].pop(0)
        if mode is None:
            raise Refused(SENTINEL)
        return Stream(mode)


def test_b2_b3_b4_b7_with_a_stand_in(dry, tmp_path):
    out = dry[0]
    texts = (out / "sample-tables.jsonl").read_text().splitlines()[:3]
    three = [(aq.read(t, "tables")["tick"]["position_on_tape"], t) for t in texts]
    loaded = Held(st.load_stacks(STACKS))
    client = Client({MODELS[0]: [None, "fine", "fine"], MODELS[1]: ["fine", "broke", "fine"], MODELS[2]: ["refusal", None, "fine"]})
    with (tmp_path / "records.jsonl").open("x") as sink:
        records, stopped = sample.send(client, list(MODELS), three, "FIXED", "tables", loaded, "low", 64000, 25.0, sink)
    by = {m: [r for r in records if r["model"] == m] for m in MODELS}
    assert [len(by[m]) for m in MODELS] == [1, 3, 3], "a model stops at its first failed request and no later one"
    assert len(stopped) == 1 and MODELS[0] in stopped[0] and by[MODELS[0]][0]["stopped_this_model"] == stopped[0]
    first = by[MODELS[0]][0]
    assert (first["kind"], first["status"], first["type"], first["request_id"]) == ("Refused", 404, "not_found_error",
                                                                                   "a-request-id-by-the-check")
    assert first["usage_seen"] is None and "charge_dollars" not in first
    broke = by[MODELS[1]][1]
    assert broke["failed"] and broke["usage_seen"] == dict(input_tokens=1, output_tokens=1) and broke["charge_dollars"] > 0
    refusal = by[MODELS[2]][0]
    assert refusal["stop_reason"] == "refusal" and refusal["stop_details"] == {"category": "a-word-by-the-check"}
    assert refusal["answering_model"] == "a-model-the-message-names" and refusal["request_id"] and not refusal["readable"]
    assert SENTINEL not in (tmp_path / "records.jsonl").read_text()
    summary = sample.model_summary(MODELS[1], by[MODELS[1]], 100, 1000, 10, 500)
    assert abs(summary["charge_dollars"] - sum(r["charge_dollars"] for r in by[MODELS[1]])) < 1e-15
    assert summary["failed_with_usage_seen"] == 1 and "not in the sum" in summary["note"]
    day = summary["the_whole_trade_day"]
    for name in ("tokens_per_byte_by_request", "output_tokens_by_answer"):
        assert sorted(day[name]) == ["least", "middle", "most"]
    assert summary["largest_question_of_the_trade_day_bytes"] == 500 and summary["largest_prompt_of_the_sample_tokens"] == 1
    assert "one request after another" in day["how"] or "nothing was read" in day["how"]
    said("(B-2, B-3, B-4, B-7) with a stand-in that sends nothing: a first failure stops its model alone; class, status and type "
         "recorded and no message text; usage seen on a broken stream counted; answering model, request id and stop details kept")


class Interrupted(BaseException):
    pass


def test_b5_the_header_is_written_before_the_first_request(dry, monkeypatch):
    count = dry[3]
    out, order = OUT / f"interrupted-{DAY}", []
    assert not out.exists(), f"{out} holds an earlier run: a record is never written over"

    class Stops:
        messages = property(lambda self: self)

        def stream(self, **kw):
            order.append("send")
            raise Interrupted

    class Walk(sample.Walker):
        def __init__(self, *a):
            order.append("walk")
            super().__init__(*a)

    def refused(*a, **k):
        raise AssertionError("a client of the SDK or a socket was made")

    monkeypatch.setattr(anthropic, "Anthropic", refused)
    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(sample, "make_client", lambda: order.append("client") or Stops())
    monkeypatch.setattr(sample, "Walker", Walk)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-word-set-by-the-check")
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(Interrupted):
        sample.main(arguments(out, count, "--layout", "tables"))
    assert order == ["client", "walk", "send"], order
    header = json.loads((out / "header.json").read_text())
    assert header["state"].startswith("written before the first request") and header["questions"] == QUESTIONS[DAY]
    assert (out / "records.jsonl").read_text() == ""
    said("(B-5) the client is made before the walk and the header stands before the first request (a stand-in raised there)")


def test_b5_of_review_1126_the_words_on_a_broken_stream():
    assert "a broken stream's output is counted only as far as the stream reported it" in sample.NOT_IN_THE_SUM
    assert "can be higher than the sum by that request's output" in sample.NOT_IN_THE_SUM


def test_b6_main_runs_to_its_end_with_a_stand_in(dry, monkeypatch):
    """`main()` through `send` to the header written at the end: a stand-in client, no network, the names set to a dummy word."""
    count = dry[3]
    out, sent = OUT / f"finished-{DAY}", []
    assert not out.exists(), f"{out} holds an earlier run: a record is never written over"

    class Answers:
        messages = property(lambda self: self)

        def stream(self, **kw):
            sent.append(kw["model"])
            return Stream("fine")

    def refused(*a, **k):
        raise AssertionError("a client of the SDK or a socket was made")

    monkeypatch.setattr(anthropic, "Anthropic", refused)
    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(sample, "make_client", lambda: Answers())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-word-set-by-the-check")
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
        monkeypatch.delenv(name, raising=False)
    assert sample.main(arguments(out, count, "--layout", "tables")) == 0
    header = json.loads((out / "header.json").read_text())
    taken = header["sample"]["questions"]
    assert taken > 0 and header["questions"] == QUESTIONS[DAY]
    assert sent == [m for m in MODELS for _ in range(taken)]
    assert header["state"] == "written again at the end of the run; this header is the one file that is written again"
    assert header["stopped"] == [] and header["note_on_the_charges"] == sample.NOT_IN_THE_SUM
    assert header["sent"] == "the sample" and header["go"] == "no go: a build day's sample" and header["layout"] == "tables"
    assert header["seconds"] > 0 and header["memory_at_most_mb"] > 0 and header["anthropic_version"] == anthropic.__version__
    assert list(header["models"]) == list(MODELS)
    for m, got in header["models"].items():
        assert (got["requests_sent"], got["failed"], got["readable"]) == (taken, 0, 0), m
        assert got["charge_dollars"] > 0 and got["failed_with_usage_seen"] == 0, m
        assert got["the_whole_trade_day"]["questions"] == QUESTIONS[DAY], m
        assert got["the_whole_trade_day"]["charge_dollars"] > 0, m
    assert len((out / "records.jsonl").read_text().splitlines()) == taken * len(MODELS)
    said(f"(B-6) main() ran to its end with a stand-in: {taken} questions to each of {len(MODELS)} models, the end header with every "
         "model's summary")


def test_b11_the_walk_is_held_to_the_count_it_proved(dry):
    out, header, whole, count = dry
    ticks, outside = header["ticks"], header["rows_outside"]
    sample.proved(ticks, outside, ticks + outside, count)
    for wrong in ((ticks - 1, outside, ticks + outside, count), (ticks, outside, ticks + outside + 1, count),
                  (ticks, outside, ticks + outside, count + 1)):
        with pytest.raises(sample.Stop):
            sample.proved(*wrong)
    said(f"(B-11) {ticks} ticks and {outside} rows outside, the count proved; one more or less stops")
