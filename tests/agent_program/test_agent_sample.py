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
from .test_agent_question import OUT, QUESTIONS, STACKS, WALL, said, why_sentences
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
        whys = why_sentences(st.load_stacks(STACKS))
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
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    began = time.monotonic()
    done = run_program(*arguments(tmp_path / "no-key", 1), env=env)
    assert done.returncode != 0 and "nothing is sent" in done.stderr and "count proved" not in done.stdout
    assert not (tmp_path / "no-key").exists()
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
