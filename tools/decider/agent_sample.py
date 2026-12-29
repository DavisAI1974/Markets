"""THE SENDER OF THE TIMED SAMPLE (the plan of the question, section 5 as sections 7 and 8 correct it). It makes a line for NO
trade: nothing is laid and no answer is held to how any line ended.

  env -u ANTHROPIC_BASE_URL python3 -m tools.decider.agent_sample --rows <wall> --trade-day YYYY-MM-DD --from-ns N --to-ns N --expect-rows N --stacks <file>
      --out <folder outside git> [--every 72] [--layout named|tables|both] [--models m1,m2,...] [--effort low] [--max-tokens N]
      [--stop-at-dollars 25] [--dry]

BUILD DAYS ONLY (2023-10-03, 2023-10-17), with no go file, as the feed's `facts-only`. The whole trade day is walked once through
the real-time feed and `agent_question.Questions`; the size of EVERY question is written, in both ways, and the sample is every
`--every`-th tick at which a line begins, by place, from the first, all of them. `--dry` writes the sample's questions and sends
nothing, makes no client and needs no key. WITHOUT `--dry` the key must be in the environment (looked at by its name only; the SDK
reads it its own way; this program never reads, prints or writes it; an empty one is refused as no key), and
`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_CUSTOM_HEADERS` must not be set (looked at by name): all are looked at,
and the package imported and the client made, before anything is walked. `--layout both` is for `--dry` alone.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import resource
import time
from pathlib import Path

import pyarrow.parquet as pq

from root import tape
from root.calendar import trade_day_bounds
from tools.decider import agent_question as aq
from tools.decider import feed_rows as fr
from tools.decider import real_time_feed as rtf
from tools.decider import stack_trader as st

PROGRAM = "tools.decider.agent_sample"
DEFAULT_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6")
# List prices in dollars per million tokens, as constants, each with where it was read (the bundled `claude-api` reference).
_README, _CACHING = "claude-api/python/claude-api/README.md lines 499-514", "claude-api/shared/prompt-caching.md line 144"
PRICES = {
    "claude-haiku-5-5": dict(input=0.10, output=0.50, cache_read_of_input=0.1, cache_write_5m_of_input=1.25,
                             prompts_up_to_tokens=100_000, read_at=f"{_README} (input, output); {_CACHING} (cache); the band of 100,000 "
                             "tokens is the builder's brief's"),
    "claude-sonnet-5-6": dict(input=2.0, output=10.0, cache_read_of_input=0.05, cache_write_5m_of_input=1.25,
                              prompts_up_to_tokens=None, read_at=f"{_README} (input, output); {_CACHING} (cache)"),
    "claude-opus-5-6": dict(input=4.0, output=20.0, cache_read_of_input=0.05, cache_write_5m_of_input=1.25,
                            prompts_up_to_tokens=None, read_at=f"{_README} (input, output); {_CACHING} (cache)"),
}
FILES = ("header.json", "sizes.jsonl", "records.jsonl")
NOT_IN_THE_SUM = ("a failed request with no usage seen is not in the sum of the charges; one whose stream broke after usage was "
                  "seen is in it by that usage; a broken stream's output is counted only as far as the stream reported it, which can "
                  "be the count at the message's start (the SDK brings the output count up to date near the end of a message), so the "
                  "true charge of a broken request can be higher than the sum by that request's output")
NO_GO = "no go: a build day's dry run"


class Stop(RuntimeError):
    """What stops a run."""


# ====================================================================================================================
# the walk
# ====================================================================================================================
class Walker:
    """The trade day through the real-time feed and the question program: yields (tick, out, content or None)."""

    def __init__(self, rows: Path, day: dt.date, stacks: list, scratch: Path):
        self.rows, self.day, self.stacks, self.scratch = Path(rows), day, stacks, Path(scratch)
        self.ticks = self.outside = self.closes_after_the_last_question = 0

    def __iter__(self):
        from_ns, to_ns = trade_day_bounds(self.day)
        walk = fr.Walk(self.rows, self.day, from_ns, to_ns, warm_ns=None, scratch=str(self.scratch), only_layers=())
        try:
            feed = rtf.Feed(self.rows, self.day, walk)
            questions = aq.Questions(self.stacks, self.day.isoformat())
            for tick, out in feed:
                content = questions.tick(tick, out)
                for held in (feed.given, feed.values):          # the feed keeps every row to write them: nothing is written here
                    for rows in held.values():
                        rows.clear()
                yield tick, out, content
            self.ticks, self.outside = feed.ticks, feed.outside
            self.closes_after_the_last_question = len(questions.pending)
        finally:
            walk.close()


# ====================================================================================================================
# the request and the charge
# ====================================================================================================================
def request_args(model: str, fixed: str, question: str, effort: str, max_tokens: int) -> dict:
    """The arguments of one request. NO FALLBACK MODEL is sent, on purpose (the reference's default is to add one): an answer by
    another model would spoil the measure. No `thinking`, sampling setting, tool or beta."""
    return dict(model=model, max_tokens=max_tokens,
                system=[dict(type="text", text=fixed, cache_control=dict(type="ephemeral"))],
                messages=[dict(role="user", content=question)],
                output_config=dict(effort=effort))


def make_client():
    import anthropic
    return anthropic.Anthropic(max_retries=0)


def charge(model: str, usage: dict) -> float:
    """The charge of one request at list price, from its `usage`."""
    p = PRICES[model]
    read, written = usage.get("cache_read_input_tokens") or 0, usage.get("cache_creation_input_tokens") or 0
    fresh, out = usage.get("input_tokens") or 0, usage.get("output_tokens") or 0
    return (p["input"] * (fresh + p["cache_write_5m_of_input"] * written + p["cache_read_of_input"] * read) + p["output"] * out) / 1e6


def _said(x):
    return x.to_dict() if hasattr(x, "to_dict") else x


def one_request(client, model: str, fixed: str, question: str, effort: str, max_tokens: int) -> dict:
    """One request, streamed: what came back and the seconds. A failure is said by its class, status and `type` (a fixed word of
    the SDK), never by its message text; where the stream broke after usage was seen, that usage is kept."""
    began, first, stream = time.monotonic(), None, None
    try:
        with client.messages.stream(**request_args(model, fixed, question, effort, max_tokens)) as stream:
            for _ in stream.text_stream:
                if first is None:
                    first = time.monotonic() - began
            message = stream.get_final_message()
        return dict(failed=False, stop_reason=message.stop_reason, stop_details=_said(getattr(message, "stop_details", None)),
                    answering_model=message.model, request_id=getattr(stream, "request_id", None),
                    seconds_to_the_first_word=first, seconds_to_the_end=time.monotonic() - began,
                    usage=message.usage.to_dict(), answer="".join(b.text for b in message.content if b.type == "text"))
    except Exception as e:                                      # recorded and not sent again
        try:
            seen = stream.current_message_snapshot.usage.to_dict()
        except Exception:                                       # nothing of the answer came: no usage was seen
            seen = None
        return dict(failed=True, kind=type(e).__name__, status=getattr(e, "status_code", None), type=getattr(e, "type", None),
                    request_id=getattr(stream, "request_id", None) or getattr(e, "request_id", None), usage_seen=seen,
                    seconds_to_the_first_word=first, seconds_to_the_end=time.monotonic() - began)


def spread(values: list) -> dict:
    """The least, the middle one and the most (never a mean)."""
    v = sorted(values)
    return dict(least=v[0], middle=v[len(v) // 2], most=v[-1]) if v else dict(least=None, middle=None, most=None)


def model_summary(model: str, records: list, fixed_bytes: int, day_question_bytes: int, day_questions: int,
                  day_largest_question_bytes: int) -> dict:
    """What one model's requests give, and the whole trade day's charge as a projection with how it was made."""
    ok = [r for r in records if not r["failed"]]
    tokens = {k: sum(r["usage"].get(k) or 0 for r in ok) for k in
              ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
    got = dict(requests_sent=len(records), failed=len(records) - len(ok), readable=sum(1 for r in ok if r["readable"]),
               not_end_turn=[r["stop_reason"] for r in ok if r["stop_reason"] != "end_turn"],
               seconds_to_the_first_word=spread([r["seconds_to_the_first_word"] for r in ok if r["seconds_to_the_first_word"] is not None]),
               seconds_to_the_end=spread([r["seconds_to_the_end"] for r in ok]), tokens=tokens,
               charge_dollars=sum(r.get("charge_dollars", 0.0) for r in records),
               failed_with_usage_seen=sum(1 for r in records if r["failed"] and r["usage_seen"]), note=NOT_IN_THE_SUM,
               largest_question_of_the_trade_day_bytes=day_largest_question_bytes,
               largest_question_of_the_sample_bytes=max((r["question_bytes"] for r in records), default=None))
    if not ok:
        return dict(got, the_whole_trade_day="no request came back: nothing to project from")
    cached = max(max(r["usage"].get("cache_read_input_tokens") or 0, r["usage"].get("cache_creation_input_tokens") or 0) for r in ok)
    sent_bytes = sum(r["question_bytes"] for r in ok)
    each = [(r["usage"].get("input_tokens") or 0) / (r["question_bytes"] + (0 if cached else fixed_bytes)) for r in ok]
    if cached:
        per_byte = tokens["input_tokens"] / sent_bytes
        how = ("the fixed part's tokens are the cached prefix measured; a question's tokens are the uncached input per byte of the "
               "questions sent; an answer's output is the output tokens per request; one cache write, then a read for every question "
               "(one request after another, each started less than five minutes after the one before); ratios of totals: a "
               "projection, not a measurement; beside each mean, the least, the middle one and the most over the requests")
    else:
        per_byte = tokens["input_tokens"] / (sent_bytes + fixed_bytes * len(ok))
        how = ("nothing was read from or written to the cache: the input per byte of fixed part and question sent, every question "
               "paying both fresh; output per request; ratios of totals: a projection, not a measurement; beside each mean, the "
               "least, the middle one and the most over the requests")
    question_tokens = per_byte * (day_question_bytes if cached else day_question_bytes + fixed_bytes * day_questions)
    out_tokens = tokens["output_tokens"] / len(ok) * day_questions
    usage = dict(input_tokens=question_tokens, output_tokens=out_tokens,
                 cache_creation_input_tokens=cached, cache_read_input_tokens=cached * (day_questions - 1) if cached else 0)
    over = PRICES[model]["prompts_up_to_tokens"]
    biggest = max(sum(r["usage"].get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")) for r in ok)
    return dict(got, the_whole_trade_day=dict(charge_dollars=charge(model, usage), questions=day_questions, how=how,
                                              tokens_per_byte=per_byte, tokens_per_byte_by_request=spread(each),
                                              output_tokens_per_answer=tokens["output_tokens"] / len(ok),
                                              output_tokens_by_answer=spread([r["usage"].get("output_tokens") or 0 for r in ok])),
                largest_prompt_of_the_sample_tokens=biggest, a_prompt_above_the_stated_price=bool(over and biggest > over))


def send(client, models: list, sample: list, fixed: str, layout: str, stacks: list, effort: str, max_tokens: int, stop_at: float,
         sink) -> tuple:
    """One request at a time, cheapest model first; each record flushed before the next is sent. A model whose FIRST request fails
    (whatever the kind) is stopped and the next one is taken. (records, the list of why anything stopped)."""
    records, spent, stopped = [], 0.0, []
    for model in models:
        for number, (place, text) in enumerate(sample):
            if spent > stop_at:
                return records, stopped + [f"the sum of the charges passed {stop_at} dollars"]
            got = one_request(client, model, fixed, text, effort, max_tokens)
            record = dict(model=model, position_on_tape=place, question_bytes=len(text.encode()), **got)
            if not got["failed"]:
                said = aq.read_answer(aq.read(text, layout), got["answer"], stacks)
                record["reader"] = said
                record["readable"] = (got["stop_reason"] == "end_turn" and said["why_not"] is None and not said["not_asked"]
                                      and all(x["why_not"] is None for x in said["lines"]))
                record["charge_dollars"] = charge(model, got["usage"])
            elif got["usage_seen"]:
                record["charge_dollars"] = charge(model, got["usage_seen"])
            spent += record.get("charge_dollars", 0.0)
            first_failed = number == 0 and got["failed"]
            if first_failed:
                record["stopped_this_model"] = (f"the first request of {model} failed: {got['kind']} (status {got['status']}, type "
                                                f"{got['type']}): nothing of this model can be measured")
                stopped.append(record["stopped_this_model"])
            sink.write(json.dumps(record) + "\n")
            sink.flush()
            os.fsync(sink.fileno())
            records.append(record)
            if first_failed:
                break
    return records, stopped


def proved(ticks: int, outside: int, total: int, received: int) -> None:
    """The walk held to the count it proved, as the feed holds its own."""
    if ticks != received or ticks + outside != total:
        raise Stop(f"{ticks} ticks and {outside} other rows were handed; the files hold {total}, the trade day {received}")


# ====================================================================================================================
# the run
# ====================================================================================================================
def _refuse(args, day: dt.date, rows: Path, out: Path) -> tuple:
    """Every refusal that stands before anything of the trade day is walked; (the wall's files, the trade day's rows, the rows in
    the files)."""
    if day not in rtf.BUILD_DAYS:
        raise Stop(f"refused: only trade days {[d.isoformat() for d in rtf.BUILD_DAYS]} run")
    if not args.dry:
        if not os.environ.get("ANTHROPIC_API_KEY"):               # its presence alone: the value is never kept or written
            raise Stop("ANTHROPIC_API_KEY is not in the environment or is empty: nothing is sent and nothing is walked")
        if "ANTHROPIC_BASE_URL" in os.environ:
            raise Stop("ANTHROPIC_BASE_URL is set: the session's base url is not ours to use: nothing is sent")
        for name in ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
            if name in os.environ:
                raise Stop(f"{name} is set: the sample is sent by the key alone: nothing is sent and nothing is walked")
        if args.layout == "both":
            raise Stop("--layout both is for --dry: a send names one way")
    for path in (args.rows, args.out, args.stacks):
        st.refuse_afterwards(path)
    if fr.inside_git(out):
        raise Stop(f"--out {out} is inside a git work tree: results go outside git")
    if any((out / name).exists() for name in FILES) or any(out.glob("sample-*")):
        raise Stop(f"--out {out} already holds a run: a record is never written over")
    files = rtf.wall(rows, day)
    for daily in {rows.resolve(), *(p.resolve().parent for p in files)}:
        if out.resolve() == daily or daily in out.resolve().parents:
            raise Stop(f"--out {out} is inside the daily files: give a folder outside them")
    received = [r for _, (r,) in tape.rows_for_calculations(rows, day, ["received_time_ns"])]
    counted = sum(1 for r in received if args.from_ns <= r < args.to_ns)
    if counted != args.expect_rows:
        raise Stop(f"the stretch holds {counted} rows, not the {args.expect_rows} it was told to hold: nothing is started")
    if (args.from_ns, args.to_ns) != trade_day_bounds(day):
        raise Stop("--from-ns and --to-ns are not the trade day's own bounds: the sample is of the whole trade day")
    if any(r >= args.to_ns for r in received):
        raise Stop("rows of the trade day are received at or after --to-ns: the stretch does not hold the trade day's rows")
    total = sum(pq.ParquetFile(p).metadata.num_rows for p in tape.stored_row_files(rows, day))
    return files, len(received), total


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog=f"python3 -m {PROGRAM}", description="The sender of the timed sample of questions.")
    a.add_argument("--rows", required=True, help="the wall: the trade day's row files and book picture files alone")
    a.add_argument("--trade-day", required=True, help="YYYY-MM-DD")
    a.add_argument("--from-ns", required=True, type=int)
    a.add_argument("--to-ns", required=True, type=int)
    a.add_argument("--expect-rows", required=True, type=int)
    a.add_argument("--stacks", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--every", type=int, default=72)
    a.add_argument("--layout", choices=(*aq.LAYOUTS, "both"), default="tables")
    a.add_argument("--models", default=",".join(DEFAULT_MODELS))
    a.add_argument("--effort", default="low")
    a.add_argument("--max-tokens", type=int, default=64000, help="64000 is the streaming reference's figure")
    a.add_argument("--stop-at-dollars", type=float, default=25.0)
    a.add_argument("--dry", action="store_true")
    args = a.parse_args(argv)
    began = time.time()
    try:
        day = dt.date.fromisoformat(args.trade_day)
        rtf.refuse_day(day)
        models = [m for m in args.models.split(",") if m]
        if not models or any(m not in PRICES for m in models):
            raise Stop(f"--models names a model with no list price here: {models}")
        if args.every < 1:
            raise Stop("--every takes a whole number from 1")
        rows, out = Path(args.rows), Path(args.out)
        files, received, total = _refuse(args, day, rows, out)
        stacks = st.load_stacks(args.stacks)
    except (Stop, rtf.Stop, st.StackStop, fr.GoRefused, FileNotFoundError) as e:
        a.error(str(e))
    client = None
    if not args.dry:                                            # the package and the client before the walk
        import anthropic
        client = make_client()
    print(f"count proved before the start: {args.expect_rows} rows in the stretch", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    layouts = list(aq.LAYOUTS) if args.layout == "both" else [args.layout]
    fixed = {layout: aq.fixed_part(stacks, layout) for layout in aq.LAYOUTS}
    for layout in layouts:
        (out / f"fixed-part-{layout}.txt").write_text(fixed[layout])
    sample, taken, lines_total, closes, per_part = [], 0, 0, [], {layout: {} for layout in aq.LAYOUTS}
    walk = Walker(rows, day, stacks, out)
    sinks = {layout: (out / f"sample-{layout}.jsonl").open("x", encoding="utf8") for layout in layouts}
    number = 0
    with (out / "sizes.jsonl").open("x", encoding="utf8") as sizes:
        for tick, _, content in walk:
            if content is None:
                continue
            record = dict(position_on_tape=tick.position, received_time_ns=tick.received_ns, lines=len(content["lines"]),
                          closes=len(content["closes"]), parts={}, sha256={})
            take = number % args.every == 0
            for layout in aq.LAYOUTS:
                text, parts = aq.write(content, layout)
                record["parts"][layout] = {name: [len(t.encode()), len(t)] for name, t in parts.items()}
                record["sha256"][layout] = aq.sha(text)
                for name, (b, c) in record["parts"][layout].items():
                    per_part[layout].setdefault(name, []).append((b, c))
                per_part[layout].setdefault("all_parts", []).append(tuple(map(sum, zip(*record["parts"][layout].values()))))
                per_part[layout].setdefault("whole_question", []).append((len(text.encode()), len(text)))
                if take and layout in sinks:
                    sinks[layout].write(text + "\n")
            if take:
                taken += 1
                if not args.dry:
                    sample.append((tick.position, aq.write(content, args.layout)[0]))
            sizes.write(json.dumps(record) + "\n")
            number += 1
            lines_total += record["lines"]
            closes.append(record["closes"])
    for s in sinks.values():
        s.close()
    try:
        proved(walk.ticks, walk.outside, total, received)
    except Stop as e:
        a.error(str(e))

    def summed(values):
        out_ = {}
        for i, unit in enumerate(("bytes", "characters")):
            v = [x[i] for x in values]
            out_[unit] = dict(sum=sum(v), **spread(v))
        return out_

    sizes_said = {layout: {name: dict(summed(v)["bytes"], characters=summed(v)["characters"]) for name, v in per_part[layout].items()}
                  for layout in aq.LAYOUTS}
    header = dict(
        program=PROGRAM, program_sha256=rtf.sha256(__file__), question_program_sha256=rtf.sha256(aq.__file__),
        package={p.name: rtf.sha256(p) for p in sorted(rtf.PACKAGE.glob("*.py"))}, feed_sha256=rtf.sha256(rtf.__file__),
        stacks_file_sha256=rtf.sha256(args.stacks), trade_day=day.isoformat(), rows_folder=str(rows.resolve()),
        folder_files={p.name: rtf.sha256(p) for p in files}, from_ns=args.from_ns, to_ns=args.to_ns,
        go=NO_GO if args.dry else "no go: a build day's sample",
        sent="nothing is sent" if args.dry else "the sample", layout=args.layout, every=args.every, ticks=walk.ticks,
        rows_outside=walk.outside, questions=number, lines=lines_total,
        closes_in_the_questions=dict(sum=sum(closes), **spread(closes)),
        closes_after_the_last_question=walk.closes_after_the_last_question,
        sample=dict(questions=taken),
        fixed_part={layout: dict(bytes=len(fixed[layout].encode()), characters=len(fixed[layout])) for layout in aq.LAYOUTS},
        sizes=sizes_said,
        note="bytes and characters only: tokens are not known without the key and none are guessed")
    if not args.dry:
        header.update(anthropic_version=anthropic.__version__, effort=args.effort, max_tokens=args.max_tokens,
                      stop_at_dollars=args.stop_at_dollars, prices=PRICES,
                      state="written before the first request; this header is the one file that is written again, at the end")
        (out / "header.json").write_text(json.dumps(header, indent=1) + "\n")
        with (out / "records.jsonl").open("x", encoding="utf8") as sink:
            records, stopped = send(client, models, sample, fixed[args.layout], args.layout, stacks, args.effort,
                                    args.max_tokens, args.stop_at_dollars, sink)
        whole = sizes_said[args.layout]["whole_question"]
        header.update(state="written again at the end of the run; this header is the one file that is written again",
                      stopped=stopped, note_on_the_charges=NOT_IN_THE_SUM,
                      models={m: model_summary(m, [r for r in records if r["model"] == m], header["fixed_part"][args.layout]["bytes"],
                                               whole["sum"], number, whole["most"]) for m in models})
    header.update(seconds=round(time.time() - began, 3),
                  memory_at_most_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / "header.json").write_text(json.dumps(header, indent=1) + "\n")
    print(json.dumps({k: header[k] for k in ("questions", "lines", "seconds", "memory_at_most_mb", "sent")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
