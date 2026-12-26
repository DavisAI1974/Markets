"""A run's line, its report and its transcript, taken from the agent's own transcript (ticket 19).

The token plan (item 3) asks that every agent run is recorded with its model, input tokens, output
tokens, wall clock and outcome, so token use is measured per run and not estimated. Nothing here uses
a model; every figure is read from the transcript file, never typed in or estimated.

  python3 -m tools.kgraph.run_record figures --transcript <file.jsonl|.jsonl.gz>
  python3 -m tools.kgraph.run_record append  --data <markets-data> --run N --transcript <file> --agent-id ID --role R
        --stage "..." --task "..." --outcome "..." [--tokens-reported K] [--tickets a,b]
        [--code-commit C] [--corrects "..."] [--agent-type T | --outside-roster "what it was"] [--later-start EARLIER_ID[,ID]]
  python3 -m tools.kgraph.run_record report  --transcript <file> --out <path> --title "..."
  python3 -m tools.kgraph.run_record keep    --data <markets-data> --run N --transcript <file> --agent-id ID [--later-start EARLIER_ID[,ID]]
  python3 -m tools.kgraph.run_record missing --data <markets-data> [--live <folder of transcripts>]
  python3 -m tools.kgraph.run_record correct-start --data <markets-data> [--dry-run]

A RUN STARTED AGAIN after a stop (a run the user stopped cannot be sent on by message) has a second agent id. `append` and `keep` take
`--later-start EARLIER_ID[,EARLIER_ID]`, said out loud and never guessed: it names the agent id or ids the run already has on record, all
of them. `keep --later-start` keeps the transcript as `transcripts/run-NNNN.later-start-<agent id>.jsonl.gz` beside the run's own (never
over a kept file; a start that went on keeps its earlier bytes as `.part<n>`); `append --later-start` adds one line to
`later-starts.jsonl` (the transcript must be kept first and be the same bytes) and leaves `agent-runs.jsonl` as it is, so the run stays
one run for `missing` and `auditor_called`. Without the flag the refusal of a second agent id stands exactly as before.

`correct-start` appends one correcting line for each run whose latest line holds the start or wall clock the earlier rule
gave (the earliest stamp of any line) and differs from the kept transcript's by more than 1,000 ms; a run that differs for
another reason, and one with no usable transcript, is listed and not written. No earlier line is changed.

`--data` names exactly the folder given; if it holds no agent-runs.jsonl the verb refuses (it never
falls through to another checkout). Only `append`, `keep` and `correct-start` write, and only new files or a new line.

THE TIE OF A TRANSCRIPT TO A RUN: `append` and `keep` need `--agent-id`, the id the main session was given when it
started the agent. Every line of the transcript that carries `agentId` must hold it, else both refuse. When the
brief names a run it must be the `--run`; when it names none (runs 107 and 108 were general agents) the agent id
alone ties it and the line and sidecar say so. A run whose line, plan or kept sidecar already holds another
agent id refuses this one. THE LIMIT: where nothing on record names the run's agent id, the tie rests on the main
session passing the id it was given at launch; code cannot check that.

WHICH RUN A BRIEF NAMES: the number in the brief's opening, "agent run N" (any letter case) within its first
200 characters, where a brief that begins "You are the <agent>, agent run N" is run N's own even if it names
another run after that; so is one that begins "You are <words> run N", the words up to 60 characters with no comma, full stop
or line end. Otherwise two different numbers there, or none, mean it names no run and `append` and `keep` refuse it;
a run named later in the brief does not count. `report` keeps every hand-back and drops nothing. `keep` never
writes over a kept file. A correcting line keeps the earlier line's `tokens_reported` unless it is given again.

THE BRIEF AND THE START: the brief is the content of the first line whose message role is user, and the run starts at
that line's stamp. Lines before it (messages of the main session carried into the run) are not in the wall clock.
Where that first user message is a workflow's relayed request ("Workflow harness, user request"), the brief and the
start are those of the first later user message that is its computed task. The
run ends at the latest stamp of any line. A transcript with no such line takes the earliest stamp, and `start_taken_from`
says which.

TWO WALL CLOCKS EXIST: lines of the earlier session took the harness's own duration; `append` writes the time from that
start to that end. `missing` does not name a difference within 1,000 ms, and names more.

WHAT CODE CANNOT HOLD: the runs of earlier sessions (1 to 106) cannot be filled from this machine;
their transcripts were never kept. That is why `keep` exists: from now on a run's transcript is saved
in git, and `missing` names every run that still lacks a figure and says whether a kept transcript
could fill it. Nothing is estimated for a run with no transcript; it stays as it is.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

WORK = "tasks/family-research-20261022/research-union-current"
PAPER = f"{WORK}/paper-trading-20261123"
ROLES = ("scout", "builder", "reviewer", "frankie-performance-auditor")
HAND_BACK = "SubagentHandback"
SUB_AGENT = ("Agent", "Task")


class Refused(Exception):
    pass


def _read_bytes(path: Path) -> bytes:
    raw = Path(path).read_bytes()
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def _lines(raw: bytes) -> list:
    return _split(raw)[0]


def _split(raw: bytes) -> tuple[list, list]:
    """(the lines that parse as JSON, the lines that do not as (line number, the line as it is)). A line that does not parse is kept as it is (the
    transcript's bytes are kept whole by `keep`), counted and said so, and the rest is read: it stops nothing."""
    ok, bad = [], []
    for n, x in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
        if not x.strip():
            continue
        try:
            ok.append(json.loads(x))
        except ValueError:
            bad.append((n, x))
    return ok, bad


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# the two heads the workflow harness writes on a user line: the relayed request, stamped with that request's earlier
# time, and then the run's own task
RELAYED_REQUEST = "[Workflow harness \u2014 user request]"
COMPUTED_TASK = "[Workflow harness \u2014 computed task]"


def start_and_end(lines: list) -> tuple:
    """(the line that holds the run's brief or None, start, start_taken_from, end) of a transcript's parsed lines.
    THE ONE PLACE this is decided: `figures_of` and `run_plan check` both use it. The brief's line is the first whose
    message role is user (lines before it are messages carried into the run, each stamped earlier); where that is a
    workflow's relayed request, it is the first later user line that is the workflow's computed task. The start is that
    line's stamp; the end is the latest stamp of any line."""
    stamps = [_ts(d["timestamp"]) for d in lines if d.get("timestamp")]
    users = [d for d in lines if (d.get("message") or {}).get("role") == "user"]
    asked, taken = (users[0], "the first user message") if users else (None, None)
    head = lambda d, h: isinstance(d["message"].get("content"), str) and d["message"]["content"].startswith(h)
    if asked and head(asked, RELAYED_REQUEST):
        task = next((d for d in users[1:] if head(d, COMPUTED_TASK)), None)
        if task:
            asked, taken = task, "the workflow's computed task: the first user message is the relayed request"
        else:
            taken = "the first user message: a relayed request with no computed task after it"
    if asked and asked.get("timestamp"):
        start = _ts(asked["timestamp"])
    else:
        start, taken = min(stamps, default=None), "the earliest stamp: no user message with a stamp found"
    return asked, start, taken, max(stamps, default=None)


def figures_of(raw: bytes) -> dict:
    lines, bad = _split(raw)
    asked, first, start_taken_from, last = start_and_end(lines)
    brief = ""
    if asked or lines:
        c = ((asked or lines[0]).get("message") or {}).get("content")
        brief = c if isinstance(c, str) else json.dumps(c)
    # the run is the number in the brief's OPENING: "agent run N" (any letter case) in its first 200
    # characters; two different numbers there, or none, mean the transcript names no run
    opening = {int(x) for x in re.findall(r"agent run (\d+)", brief[:200], re.I)}
    # a brief that begins "You are the <agent>, agent run N" is that run's own, even when its first 200
    # characters name another run after that (run 135's brief names runs 131 and 123 there)
    own = re.match(r"\s*You are the [^,.\n]{1,60}, agent run (\d+)", brief, re.I)
    # and a brief that begins "You are <words> run N" (no comma, full stop or line end in the words) is run N's own
    own = own or re.match(r"\s*You are [^,.\n]{1,60}? run (\d+)", brief, re.I)
    if own:
        opening = {int(own.group(1))}
    usage, models, texts, hand_backs, others, subs = {}, [], [], [], set(), set()
    seen_use, agent_ids, text_before_hb, earlier_texts = set(), set(), "", []
    for d in lines:
        if d.get("agentId"):
            agent_ids.add(d["agentId"])
        msg = d.get("message") or {}
        if msg.get("role") != "assistant":
            continue
        mid = msg.get("id")
        if mid is not None:
            usage[mid] = msg.get("usage") or {}
            if msg.get("model") and msg["model"] not in models:
                models.append(msg["model"])
        for it in msg.get("content") or []:
            if not isinstance(it, dict):
                continue
            if it.get("type") == "text":
                texts.append(it.get("text", ""))
                earlier_texts.append((mid, it.get("text", "")))
            elif it.get("type") == "tool_use":
                uid = it.get("id") or json.dumps(it, sort_keys=True)
                if uid in seen_use:
                    continue
                seen_use.add(uid)
                if it.get("name") == HAND_BACK:
                    inp = it.get("input") or {}
                    hand_backs.append(inp.get("message") if isinstance(inp.get("message"), str)
                                      else max((v for v in inp.values() if isinstance(v, str)), key=len, default=""))
                    # the message a short hand-back points at: the LAST text before it that is longer than the
                    # hand-back (not the longest). A short text in the hand-back's own reply is not longer than it,
                    # so it displaces nothing; in run 124 the real message is in the hand-back's own reply.
                    text_before_hb = next((t for _m, t in reversed(earlier_texts) if len(t) > len(hand_backs[-1])), "")
                else:
                    others.add(uid)
                    if it.get("name") in SUB_AGENT:
                        subs.add(uid)
    fresh = sum(u.get("input_tokens", 0) for u in usage.values())
    written = sum(u.get("cache_creation_input_tokens", 0) for u in usage.values())
    read = sum(u.get("cache_read_input_tokens", 0) for u in usage.values())
    out = sum(u.get("output_tokens", 0) for u in usage.values())
    wall = round((last - first).total_seconds() * 1000) if first else None
    iso = lambda t: t.isoformat().replace("+00:00", "Z") if t else None
    return {
        "run_named_in_brief": next(iter(opening)) if len(opening) == 1 else None,
        "brief_run_numbers": sorted(opening),
        "agent_id": next(iter(agent_ids)) if len(agent_ids) == 1 else None, "agent_ids": sorted(agent_ids), "models": models,
        "input_tokens_fresh": fresh, "input_tokens_cache_written": written,
        "input_tokens_cache_read": read, "output_tokens": out,
        "input_tokens": fresh + written + read, "model_replies": len(usage),
        "tool_calls": len(others), "hand_backs": len(hand_backs), "sub_agent_calls": len(subs),
        "first": iso(first), "last": iso(last), "wall_clock_ms": wall, "start_taken_from": start_taken_from,
        **({"unparsed_lines": len(bad), "unparsed_line_numbers": [n for n, _ in bad]} if bad else {}), "_unparsed": bad,
        "_sha256": hashlib.sha256(raw).hexdigest(), "_hand_backs": hand_backs, "_text_before_last_hand_back": text_before_hb, "_texts": texts, "_lines": lines, "_brief": brief,
    }


def _say_unparsed(f: dict) -> None:
    if f.get("_unparsed"):
        print(f"NOTE: {len(f['_unparsed'])} line(s) of the transcript do not parse as JSON (line {', '.join(str(n) for n, _ in f['_unparsed'])}): "
              "kept as they are in the kept bytes, counted, not read for figures; the rest was read")


def _public(f: dict) -> dict:
    return {k: v for k, v in f.items() if not k.startswith("_")}


def _paper(data: str) -> Path:
    base = Path(data) / PAPER
    if not (base / "agent-runs.jsonl").is_file():
        raise Refused(f"{base}/agent-runs.jsonl does not exist; --data is used exactly as given")
    return base


NO_RUN_NOTE = "the brief names no run: tied by the agent id given at launch"


def _tie(f: dict, run: int, agent_id: str, base: Path, later_start: list | None = None) -> str | None:
    """The transcript is run N's if its lines' agentId is the id given at launch and its brief does not name
    another run. Returns the tie note when the brief names no run (the agent id alone ties it)."""
    if f["agent_ids"] != [agent_id]:
        raise Refused(f"the transcript's lines carry agentId {f['agent_ids'] or 'none'}, not the --agent-id given ({agent_id})")
    nums = f["brief_run_numbers"]
    if len(nums) > 1:
        raise Refused(f"the transcript's brief names two different runs in its opening ({nums}); it cannot be tied to run {run}")
    if nums and nums[0] != run:
        raise Refused(f"the transcript's brief names agent run {nums[0]}, not run {run}")
    known = set()
    for r in _records(base):
        if r["run"] == run and r.get("agent_id"):
            known.add(r["agent_id"])
    for p in (base / "run-plans" / f"run-{run:04d}.json", base / "transcripts" / f"run-{run:04d}.json"):
        if p.exists():
            v = json.loads(p.read_text(encoding="utf-8")).get("agent_id")
            if v:
                known.add(v)
    if later_start is not None:
        known |= {x["agent_id"] for x in _later_starts(base)
                   if x.get("run") == run and x.get("agent_id") and x["agent_id"] != agent_id}      # this start's own earlier lines are not an earlier start
        if not later_start:
            raise Refused("--later-start names no earlier agent id")
        if not known:
            raise Refused(f"run {run} has no agent id on record: there is no earlier start to be a later start of")
        if agent_id in later_start or agent_id in known:
            raise Refused(f"agent id {agent_id} is already one of run {run}'s starts: it is not a later start")
        if set(later_start) != known:
            raise Refused(f"--later-start names {', '.join(sorted(later_start))}; run {run} has on record {', '.join(sorted(known))} "
                          "(every earlier agent id of the run is named, and only those)")
    elif known and known != {agent_id}:
        raise Refused(f"run {run} is recorded with another agent id ({', '.join(sorted(known))}), not {agent_id}")
    # one transcript is one run's: the id or the bytes may not already be on record for ANOTHER run
    newest = {}
    for r in _records(base):
        newest[r["run"]] = r
    for r, line in newest.items():
        if r != run and line.get("agent_id") == agent_id:
            raise Refused(f"agent id {agent_id} is already on record for run {r} (its line), not run {run}")
    for x in _later_starts(base):
        if x.get("run") != run and x.get("agent_id") == agent_id:
            raise Refused(f"agent id {agent_id} is already on record for run {x.get('run')} (its later-starts line), not run {run}")
    for folder, pat, what in ((base / "run-plans", r"run-(\d+)\.json", "plan"), (base / "transcripts", r"run-(\d+)\.json", "kept sidecar")):
        if folder.is_dir():
            for q in sorted(folder.glob("run-*.json")):
                m = re.fullmatch(pat, q.name)
                if not m or int(m.group(1)) == run:
                    continue
                d = json.loads(q.read_text(encoding="utf-8"))
                if d.get("agent_id") == agent_id:
                    raise Refused(f"agent id {agent_id} is already on record for run {int(m.group(1))} (its {what}), not run {run}")
                if what == "kept sidecar" and d.get("sha256") == f["_sha256"]:
                    raise Refused(f"these bytes (sha256 {f['_sha256']}) are already kept as run {int(m.group(1))}, not run {run}")
    return None if nums else NO_RUN_NOTE


def _compare_with_line(f: dict, run: int, base: Path):
    """A run that already has a line: the transcript must hold that line's exact model, and its input and output
    tokens must each be no lower (a run that was sent back has grown; it never shrinks)."""
    line = None
    for r in _records(base):
        if r["run"] == run:
            line = r
    if not line:
        return
    m = line.get("model")
    # a transcript with no model reply holds no model to contradict the line's
    if f["models"] and isinstance(m, str) and m.startswith("claude-") and not set(m.split("+")) <= set(f["models"]):
        raise Refused(f"run {run}'s line holds model {m}, the transcript's models are {'+'.join(f['models'])}")
    for k in ("input_tokens", "output_tokens"):
        if line.get(k) is not None and f[k] < line[k]:
            raise Refused(f"run {run}'s line holds {k} {line[k]}, the transcript holds {f[k]}, which is lower; a run never shrinks")


def _later_starts(base: Path) -> list:
    p = base / "later-starts.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def _earlier_ids(a) -> list | None:
    """--later-start's earlier agent ids (None when the flag is not given)."""
    v = getattr(a, "later_start", None)
    return None if v is None else [x.strip() for x in v.split(",") if x.strip()]


def _records(base: Path) -> list:
    return [json.loads(x) for x in (base / "agent-runs.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def cmd_figures(a):
    f = figures_of(_read_bytes(a.transcript))
    _say_unparsed(f)
    print(json.dumps(_public(f), indent=1))


def cmd_append(a):
    base = _paper(a.data)
    raw = _read_bytes(a.transcript)
    f = figures_of(raw)
    _say_unparsed(f)
    later = _earlier_ids(a)
    tie_note = _tie(f, a.run, a.agent_id, base, later)
    if later is None:
        _compare_with_line(f, a.run, base)
    if not (a.outcome or "").strip():
        raise Refused("the outcome is empty")
    if a.outside_roster is not None and a.agent_type is not None:
        raise Refused("exactly one of --agent-type and --outside-roster is taken; both were given")
    if a.outside_roster is not None and not a.outside_roster.strip():
        raise Refused("--outside-roster needs the words for what the agent was; it was given empty")
    if a.role not in ROLES:
        raise Refused(f"role {a.role!r} is not one of {', '.join(ROLES)}")
    if a.outside_roster:
        agent_type = a.outside_roster  # what the agent was, as given
    else:
        agent_type = a.agent_type or a.role
        if agent_type not in ROLES:
            raise Refused(f"agent type {agent_type!r} is not one of {', '.join(ROLES)}")
    if later is not None:
        return _append_later_start(a, base, raw, f, later, agent_type, tie_note)
    if any(r["run"] == a.run for r in _records(base)) and not a.corrects:
        raise Refused(f"run {a.run} already has a line; give --corrects to write its next revision")
    plan_path = base / "run-plans" / f"run-{a.run:04d}.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else None
    # the recorder never writes an empty model: a transcript with no model reply (a run stopped before its first
    # reply) takes the model its plan names, with a note saying so; with no plan for the run it refuses
    model_note = None
    if f["models"]:
        model = f["models"][0] if len(f["models"]) == 1 else "+".join(f["models"])
    else:
        model = (plan or {}).get("model")
        if not (isinstance(model, str) and model.strip()):
            raise Refused(f"run {a.run}'s transcript holds no model reply and the run has no plan naming a model, "
                          "so the line would have an empty model")
        model_note = ("the transcript holds no model reply (the run stopped before its first reply), so this is the "
                      f"model run-plans/run-{a.run:04d}.json names, the plan's and not one read from a reply")
    earlier = next((r for r in reversed(_records(base)) if r["run"] == a.run), None) if a.corrects else None
    if a.tokens_reported is None and earlier and earlier.get("tokens_reported") is not None:
        tokens_reported, tokens_note = earlier["tokens_reported"], earlier.get("tokens_note")
    else:
        tokens_reported = a.tokens_reported
        tokens_note = ("the harness's total for the run when it ended (input and output together)" if a.tokens_reported is not None
                       else "the harness's total was not given")
    # a correcting line is of the session of the line it corrects; only a first line takes its plan's or the harness's
    session = (earlier or {}).get("session") or (plan or {}).get("session") or (f["_lines"][0].get("sessionId") if f["_lines"] else None)
    line = {"run": a.run, "agent_id": a.agent_id, "session": session,
            "stage": a.stage, "role": a.role,
            "model": model,
            "task": a.task}
    if model_note:
        line["model_note"] = model_note
    if plan:
        line["plan"] = f"run-plans/run-{a.run:04d}.json"
    line.update({
        "tokens_reported": tokens_reported, "tokens_note": tokens_note,
        "input_tokens": f["input_tokens"], "input_tokens_fresh": f["input_tokens_fresh"],
        "input_tokens_cache_written": f["input_tokens_cache_written"],
        "input_tokens_cache_read": f["input_tokens_cache_read"], "output_tokens": f["output_tokens"],
        "token_split_note": "read from the run's own transcript: the sum of every model reply's usage record, each reply counted once",
        "model_replies": f["model_replies"], "tool_calls": f["tool_calls"], "wall_clock_ms": f["wall_clock_ms"],
        "started_at": f["first"], "ended_at": f["last"], "start_taken_from": f["start_taken_from"],
        "hand_backs": f["hand_backs"], "sub_agent_calls": f["sub_agent_calls"]})
    if plan:
        line["budget_tokens"] = plan.get("max_tokens")
        line["budget_note"] = f"limits written before it started in run-plans/run-{a.run:04d}.json"
    if tie_note:
        line["tie_note"] = tie_note
    line["outcome"] = a.outcome
    line["agent_type"] = agent_type
    if a.code_commit:
        line["code_commit"] = a.code_commit
    if a.tickets:
        line["tickets"] = [t for t in a.tickets.split(",") if t]
    if a.corrects:
        line["corrects"] = a.corrects
        # every key an earlier line of the run holds and this line does not is copied from the newest earlier line
        # that holds it, and named in one field
        carried = []
        for r in reversed([r for r in _records(base) if r["run"] == a.run]):
            for k, v in r.items():
                # a note that the brief names no run is not carried where the brief now names it: it is no longer true
                if k == "tie_note" and v == NO_RUN_NOTE and f["brief_run_numbers"]:
                    continue
                if k not in line and k != "carried_from_earlier_lines":
                    line[k] = v
                    carried.append(k)
        if carried:
            line["carried_from_earlier_lines"] = carried
    with (base / "agent-runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"appended run {a.run} to {base / 'agent-runs.jsonl'}")


def _later_stem(run: int, agent_id: str) -> str:
    return f"run-{run:04d}.later-start-{agent_id}"


def _append_later_start(a, base: Path, raw: bytes, f: dict, later: list, agent_type: str, tie_note) -> None:
    sha = hashlib.sha256(raw).hexdigest()
    gz = base / "transcripts" / (_later_stem(a.run, a.agent_id) + ".jsonl.gz")
    if not gz.exists():
        raise Refused(f"the transcript of this later start is not kept yet: keep it first with `keep --later-start` ({gz.name})")
    if hashlib.sha256(gzip.decompress(gz.read_bytes())).hexdigest() != sha:
        raise Refused(f"the kept {gz.name} holds other bytes than the transcript offered: keep it again (the start went on) before the line")
    for x in _later_starts(base):
        if x.get("agent_id") == a.agent_id and x.get("transcript_sha256") == sha:
            raise Refused(f"later-starts.jsonl already holds this start's line for these bytes (run {x.get('run')}, {a.agent_id}); nothing written")
    plan_path = base / "run-plans" / f"run-{a.run:04d}.json"
    line = {"run": a.run, "later_start_of_the_same_run": True, "earlier_agent_ids": sorted(later), "role": a.role, "agent_id": a.agent_id,
            "stage": a.stage, "task": a.task, "model": "+".join(f["models"]) if f["models"] else None}
    if plan_path.exists():
        line["plan"] = f"run-plans/run-{a.run:04d}.json"
    line.update({"why_kept": "said out loud with --later-start: the recorder ties one run to one agent id, and the run was started again",
                 "transcript": f"transcripts/{gz.name}", "transcript_sha256": sha, "transcript_bytes": len(raw), "transcript_lines": len(f["_lines"]) + len(f["_unparsed"]),
                 "tokens_reported": a.tokens_reported, "input_tokens": f["input_tokens"], "output_tokens": f["output_tokens"],
                 "model_replies": f["model_replies"], "tool_calls": f["tool_calls"], "wall_clock_ms": f["wall_clock_ms"],
                 "started_at": f["first"], "ended_at": f["last"], "start_taken_from": f["start_taken_from"],
                 "hand_backs": f["hand_backs"], "agent_type": agent_type,
                 "outcome": a.outcome})
    # a later start that went on keeps its earlier bytes as `.part<n>` files beside it: each is named in the line (file, bytes, lines, sha256)
    stem = _later_stem(a.run, a.agent_id)
    parts = []
    for x in sorted((base / "transcripts").glob(f"{stem}.part*.jsonl.gz"),
                    key=lambda q: int(re.fullmatch(rf"{re.escape(stem)}\.part(\d+)\.jsonl\.gz", q.name).group(1)) if re.fullmatch(rf"{re.escape(stem)}\.part(\d+)\.jsonl\.gz", q.name) else 0):
        if re.fullmatch(rf"{re.escape(stem)}\.part\d+\.jsonl\.gz", x.name):
            kept = gzip.decompress(x.read_bytes())
            parts.append({"file": f"transcripts/{x.name}", "bytes": len(kept), "lines": len(kept.splitlines()),
                          "sha256": hashlib.sha256(kept).hexdigest(), "is_a_byte_prefix_of_the_whole": raw.startswith(kept)})
    if parts:
        line["earlier_parts"] = parts
    if tie_note:
        line["tie_note"] = tie_note
    if a.tickets:
        line["tickets"] = [t for t in a.tickets.split(",") if t]
    with (base / "later-starts.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"appended a later start of run {a.run} ({a.agent_id}) to {base / 'later-starts.jsonl'}; agent-runs.jsonl is as it was")


def cmd_report(a):
    f = figures_of(_read_bytes(a.transcript))
    hb, texts = f["_hand_backs"], f["_texts"]
    parts = [f"# {a.title}", "",
             "Everything below this line is the agent's own report, word for word; nothing below it is the main session's.", ""]
    longest = max(texts, key=len, default="")
    for k, h in enumerate(hb, 1):
        parts += [f"## Hand-back {k} of {len(hb)}", "", h, ""]
    above = f["_text_before_last_hand_back"]
    if hb and len(hb[-1]) < 600 and len(above) > len(hb[-1]):
        parts += ["## The message its last hand-back points at", "",
                  "The last hand-back is under 600 characters; the agent's last text message before it follows, nothing above is dropped.", "", above, ""]
    elif not hb and longest:
        parts += ["## No hand-back: its longest message", "", longest, ""]
    elif not hb:
        parts += ["## No hand-back", "",
                  f"This run made no hand-back and wrote no text; it made {f['model_replies']} model replies and {f['tool_calls']} tool calls.", ""]
    Path(a.out).write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {a.out}")


def cmd_keep(a):
    base = _paper(a.data)
    raw = _read_bytes(a.transcript)
    f = figures_of(raw)
    _say_unparsed(f)
    later = _earlier_ids(a)
    tie_note = _tie(f, a.run, a.agent_id, base, later)
    if later is None:
        _compare_with_line(f, a.run, base)
    d = base / "transcripts"
    stem = f"run-{a.run:04d}" if later is None else _later_stem(a.run, a.agent_id)
    gz, js = d / f"{stem}.jsonl.gz", (d / f"{stem}.json" if later is None else None)
    sha = hashlib.sha256(raw).hexdigest()
    js_parts = None
    if gz.exists():
        # nothing kept is ever written over
        kept = hashlib.sha256(gzip.decompress(gz.read_bytes())).hexdigest()
        kept_raw = gzip.decompress(gz.read_bytes())
        if kept != sha and not (len(raw) > len(kept_raw) and raw.startswith(kept_raw)):
            raise Refused(f"run {a.run} already has a kept transcript with another sha256 ({kept}); nothing rewritten")
        if kept != sha:
            # the run went on: the kept bytes are a prefix of the transcript offered. The earlier part is retained
            # beside it with a part number; the whole becomes the run's transcript.
            old = json.loads(js.read_text(encoding="utf-8")) if js and js.exists() else {}
            # the next part after the highest one kept or listed, never into a gap and never over a kept part
            nums = [int(m.group(1)) for x in d.glob(f"{stem}.part*.jsonl.gz")
                    if (m := re.fullmatch(rf"{re.escape(stem)}\.part(\d+)\.jsonl\.gz", x.name))]
            nums += [int(m.group(1)) for x in old.get("earlier_parts", [])
                     if (m := re.fullmatch(rf"{re.escape(stem)}\.part(\d+)\.jsonl\.gz", x.get("file", "")))]
            n = max(nums, default=0) + 1
            part = d / f"{stem}.part{n}.jsonl.gz"
            parts = list(old.get("earlier_parts", []))
            parts.append({"file": part.name, "bytes": len(kept_raw), "lines": len(kept_raw.splitlines()), "sha256": kept,
                          "is_a_byte_prefix_of_the_whole": True})
            gz.rename(part)
            gz.write_bytes(gzip.compress(raw, mtime=0))
            said = f"run {a.run} went on: the earlier {len(kept_raw)} bytes kept as {part.name}; the whole ({len(raw)} bytes) kept as {gz.name}"
            js_parts = parts
        elif js is None or js.exists():
            print(f"run {a.run}: the same bytes are already kept; nothing new")
            return
        if kept == sha:
            said = "the same bytes were already kept without a sidecar; sidecar written"
    else:
        if js is not None and js.exists():
            old = json.loads(js.read_text(encoding="utf-8"))
            if old.get("sha256") != sha:
                raise Refused(f"run {a.run} already has a kept record with another sha256 ({old.get('sha256')}); nothing rewritten")
            raise Refused(f"run {a.run} has a sidecar and no gz; nothing rewritten, look at it by hand")
        d.mkdir(parents=True, exist_ok=True)
        gz.write_bytes(gzip.compress(raw, mtime=0))
        said = f"kept {gz} and {js}" if js else f"kept {gz} (a later start of run {a.run}, {a.agent_id})"
    if js is None:
        print(said)
        return
    first = f["_lines"][0] if f["_lines"] else {}
    plan_path = base / "run-plans" / f"run-{a.run:04d}.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    meta = {"run": a.run, "agent_id": a.agent_id, "session": plan.get("session") or first.get("sessionId"),
            "bytes": len(raw), "lines": len(f["_lines"]) + len(f["_unparsed"]), "sha256": sha,**({"unparsed_lines": len(f["_unparsed"])} if f["_unparsed"] else {}),
            "kept_from": "the session's own sub-agent transcript folder; the gzip holds the file byte for byte"}
    if tie_note:
        meta["tie_note"] = tie_note
    if js_parts:
        meta["earlier_parts"] = js_parts
    js.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print(said)


WALL_CLOCK_TOLERANCE_MS = 1000
COMPARED = ("input_tokens", "input_tokens_fresh", "input_tokens_cache_written", "input_tokens_cache_read",
            "output_tokens", "tool_calls", "model_replies", "wall_clock_ms")


def _kept_runs(base: Path) -> set:
    """The runs that have a kept transcript of their own (not a part, not a later start)."""
    return _numbered(base / "transcripts", "run-*.jsonl.gz", r"run-(\d+)\.jsonl\.gz")


def _kept_path(base: Path, run: int) -> Path:
    return base / "transcripts" / f"run-{run:04d}.jsonl.gz"


def _differences(r: dict, f: dict) -> list:
    """Each figure of the line that differs from the transcript's, both values shown."""
    out = []
    for k in COMPARED:
        mine, theirs = r.get(k), f[k]
        if k == "model_replies":
            if mine is None:
                out.append(f"model_replies: the line holds none, transcript {theirs}")
            elif mine != theirs:
                out.append(f"model_replies: line {mine}, transcript {theirs}")
        elif mine is None or theirs is None:
            continue
        elif k == "wall_clock_ms":
            if abs(mine - theirs) > WALL_CLOCK_TOLERANCE_MS:
                out.append(f"wall_clock_ms: line {mine}, transcript {theirs}")
        elif mine != theirs:
            out.append(f"{k}: line {mine}, transcript {theirs}")
    if isinstance(r.get("model"), str) and f["models"] and r["model"] not in f["models"]:
        out.append(f"model: line {r['model']}, transcript {'+'.join(f['models'])}")
    return out


def _numbered(folder: Path, pattern: str, regex: str) -> set:
    if not folder.is_dir():
        return set()
    return {int(m.group(1)) for p in folder.glob(pattern) if (m := re.fullmatch(regex, p.name))}


def cmd_missing(a):
    base = _paper(a.data)
    newest = {}
    for r in _records(base):
        newest[r["run"]] = r
    kept_runs = _kept_runs(base)
    plan_runs = _numbered(base / "run-plans", "run-*.json", r"run-(\d+)\.json")
    live = {}  # run -> [(path, figures)]
    unnamed = []
    if a.live:
        folder = Path(a.live)
        if not folder.is_dir():
            raise Refused(f"--live {folder} is not a folder")
        for p in sorted(folder.glob("*.jsonl*"), key=lambda q: q.stat().st_mtime):
            f = figures_of(_read_bytes(p))
            if f["run_named_in_brief"] is None:
                unnamed.append((p, f))
            else:
                live.setdefault(f["run_named_in_brief"], []).append((p, f))
    for p, f in unnamed:
        print(f"UNNAMED live {p.name} | agentId {f['agent_id'] or f['agent_ids'] or 'none'} | its brief names no single run")
    for run, got in sorted(live.items()):
        if len(got) > 1:
            print(f"DUPLICATE live run {run} | {len(got)} files name it: {', '.join(p.name for p, _ in got)}; none is taken")

    def transcript_of(run):
        if run in kept_runs:
            return figures_of(_read_bytes(_kept_path(base, run)))
        if run in live and len(live[run]) == 1:
            return live[run][0][1]
        return None

    lacks_n = {"model": 0, "input_tokens": 0, "output_tokens": 0, "wall_clock": 0, "outcome": 0}
    with_t = lacking_any = fillable = no_t_lacking = 0
    agreeing = differing_complete = complete_no_t = 0
    diffs = {}
    for run in sorted(newest):
        r = newest[run]
        lack = []
        if not (isinstance(r.get("model"), str) and r["model"].startswith("claude-")):
            lack.append("model")
        if r.get("input_tokens") is None:
            lack.append("input_tokens")
        if r.get("output_tokens") is None:
            lack.append("output_tokens")
        if r.get("wall_clock_ms") is None:
            lack.append("wall_clock")
        if not (isinstance(r.get("outcome"), str) and r["outcome"].strip()):
            lack.append("outcome")
        kept = run in kept_runs
        tf = transcript_of(run)
        diffs[run] = _differences(r, tf) if tf else []
        for k in lack:
            lacks_n[k] += 1
        with_t += kept
        if lack:
            lacking_any += 1
            if kept:
                fillable += 1
            else:
                no_t_lacking += 1
        else:
            if tf is None:
                complete_no_t += 1
            elif diffs[run]:
                differing_complete += 1
            else:
                agreeing += 1
        t = "a kept transcript exists that could fill it" if kept and lack else ("kept transcript exists" if kept else "no transcript kept; stays as it is")
        dif = f" | differs: {', '.join(x.split(':')[0] for x in diffs[run])}" if diffs[run] and not lack else ""
        print(f"run {run} | lacks: {', '.join(lack) if lack else 'nothing'}{dif} | {t}")
    no_line = sorted((plan_runs | kept_runs) - set(newest))
    for run in no_line:
        what = " and ".join(x for x, ok in (("plan", run in plan_runs), ("kept transcript", run in kept_runs)) if ok)
        print(f"NO LINE run {run} | has a {what} and no line in agent-runs.jsonl")
    live_no_line = sorted(set(live) - set(newest))
    for run in live_no_line:
        print(f"NO LINE run {run} | live transcript {', '.join(p.name for p, _ in live[run])} names it and the record has no line")
    live_not_kept = sorted(set(live) - kept_runs)
    for run in live_not_kept:
        print(f"NOT KEPT run {run} | live transcript {', '.join(p.name for p, _ in live[run])} is not kept yet")
    differing = 0
    for run in sorted(newest):
        for d in diffs[run]:
            print(f"DIFFERS run {run} | {d}")
            differing += 1
    print(f"COUNTS: runs {len(newest)}; lacking exact model {lacks_n['model']}; lacking input tokens {lacks_n['input_tokens']}; "
          f"lacking output tokens {lacks_n['output_tokens']}; lacking wall clock {lacks_n['wall_clock']}; lacking outcome {lacks_n['outcome']}; "
          f"with a kept transcript {with_t}; lacking something {lacking_any}, of which a kept transcript could fill {fillable} and none kept {no_t_lacking}; "
          f"complete and agreeing with a kept or live transcript: {agreeing}; complete, a figure differs: {differing_complete}; "
          f"complete, no transcript to compare: {complete_no_t}; "
          f"plan or kept transcript with no line {len(no_line)}; live transcripts {sum(len(v) for v in live.values()) + len(unnamed)}, "
          f"of which {sum(len(v) for v in live.values())} name one run and {len(unnamed)} name none, live transcripts with no line {len(live_no_line)}, "
          f"live transcripts not kept {len(live_not_kept)}; figures that differ {differing}")


def _apart_ms(a: str, b: str) -> float:
    return abs((_ts(a) - _ts(b)).total_seconds()) * 1000


def _old_rule(lines: list) -> tuple:
    """(start, wall clock in ms) as they were taken before: the earliest stamp of any line to the latest. Used only to
    know whether a stored figure came from that rule."""
    stamps = [_ts(d["timestamp"]) for d in lines if d.get("timestamp")]
    if not stamps:
        return None, None
    return min(stamps).isoformat().replace("+00:00", "Z"), round((max(stamps) - min(stamps)).total_seconds() * 1000)


def _correcting_line(line: dict, f: dict) -> dict:
    """The latest line with every field as it is, the start and the wall clock mended (the end only if it differs),
    `start_taken_from` beside them and `corrects` saying what it replaces."""
    what = ("the workflow's computed task, the run's own brief" if f["start_taken_from"].startswith("the workflow")
            else "the run's own first message")
    said = (f"the line before it for run {line['run']}: the same record, with the start and the wall clock taken from {what}; "
            "the line before took them from the earliest stamp of any line of the transcript, which is before the run began "
            f"(started_at {line.get('started_at')}, wall_clock_ms {line.get('wall_clock_ms')})")
    mended = {"started_at": f["first"], "wall_clock_ms": f["wall_clock_ms"]}
    if line.get("ended_at") and _apart_ms(line["ended_at"], f["last"]) > WALL_CLOCK_TOLERANCE_MS:
        mended["ended_at"] = f["last"]
    new = {}
    for k, v in line.items():
        if k == "carried_from_earlier_lines" and "corrects" not in new:
            new["corrects"] = said
        new[k] = said if k == "corrects" else mended.get(k, v)
    for k, v in mended.items():
        new.setdefault(k, v)
    new.setdefault("corrects", said)
    # start_taken_from stands after the last of the time fields, as the program's lines read
    keys = [k for k in new if k != "start_taken_from"]
    at = max(keys.index(k) for k in ("wall_clock_ms", "started_at", "ended_at") if k in keys) + 1
    keys.insert(at, "start_taken_from")
    new["start_taken_from"] = f["start_taken_from"]
    return {k: new[k] for k in keys}


def cmd_correct_start(a):
    base = _paper(a.data)
    newest = {}
    for r in _records(base):
        newest[r["run"]] = r
    kept_runs = _kept_runs(base)          # the transcripts `missing` reads; neither reads a later start's
    add, other, unusable, agrees = [], [], [], []
    for run in sorted(set(newest) | kept_runs):
        line = newest.get(run)
        if line is None:
            unusable.append((run, "has a kept transcript and no line in agent-runs.jsonl"))
            continue
        if run not in kept_runs:
            unusable.append((run, "no kept transcript"))
            continue
        try:
            f = figures_of(_read_bytes(_kept_path(base, run)))
        except Exception as e:  # said on the run's own line, whatever it is
            unusable.append((run, f"the kept transcript cannot be read ({type(e).__name__}: {e})"))
            continue
        if line.get("agent_id") and line["agent_id"] not in f["agent_ids"]:
            unusable.append((run, f"not tied to its line: the line's agent id {line['agent_id']}, the transcript's {f['agent_ids'] or 'none'}"))
            continue
        if f["brief_run_numbers"] and f["brief_run_numbers"] != [run]:
            unusable.append((run, f"not tied to its line: the transcript's brief names run {f['brief_run_numbers']}"))
            continue
        start, wall = line.get("started_at"), line.get("wall_clock_ms")
        if f["first"] is None or (start is None and wall is None):
            unusable.append((run, "no start or wall clock to set side by side (the line's or the transcript's)"))
            continue
        old_start, old_wall = _old_rule(f["_lines"])
        try:
            start_differs = start is not None and _apart_ms(start, f["first"]) > WALL_CLOCK_TOLERANCE_MS
            start_is_old = start is not None and _apart_ms(start, old_start) <= WALL_CLOCK_TOLERANCE_MS
        except (TypeError, ValueError, AttributeError):
            unusable.append((run, f"the line's started_at cannot be read ({start})"))
            continue
        wall_differs = wall is not None and abs(wall - f["wall_clock_ms"]) > WALL_CLOCK_TOLERANCE_MS
        wall_is_old = wall is not None and abs(wall - old_wall) <= WALL_CLOCK_TOLERANCE_MS
        figures = (f"stored started_at {start} wall_clock_ms {wall} | mended started_at {f['first']} wall_clock_ms {f['wall_clock_ms']} "
                   f"| start_taken_from {f['start_taken_from']}")
        if not (start_differs or wall_differs):
            agrees.append((run, figures))
        elif (start_differs and not start_is_old) or (wall_differs and not wall_is_old):
            other.append((run, figures))
        else:
            add.append((run, figures, _correcting_line(line, f)))
    verb = "would append" if a.dry_run else "appended"
    if add and not a.dry_run:
        path = base / "agent-runs.jsonl"
        ends = path.read_bytes().endswith(b"\n")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(("" if ends else "\n") + "".join(json.dumps(x, ensure_ascii=False) + "\n" for _r, _f, x in add))
    for run, figures, _x in add:
        print(f"{verb} run {run} | {figures}")
    for run, figures in other:
        print(f"differs for another reason, not corrected run {run} | {figures}")
    for run, why in unusable:
        print(f"no usable transcript run {run} | {why}")
    for run, figures in agrees:
        print(f"agrees, nothing to write run {run} | {figures}")
    print(f"COUNTS: correcting lines {len(add)}; differs for another reason, not corrected {len(other)}; "
          f"no usable transcript {len(unusable)}; agrees, nothing to write {len(agrees)}; runs said {len(add) + len(other) + len(unusable) + len(agrees)}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="run_record")
    sub = p.add_subparsers(dest="verb", required=True)
    s = sub.add_parser("figures"); s.add_argument("--transcript", required=True); s.set_defaults(fn=cmd_figures)
    s = sub.add_parser("append")
    s.add_argument("--data", required=True); s.add_argument("--run", type=int, required=True)
    s.add_argument("--transcript", required=True); s.add_argument("--role", required=True)
    s.add_argument("--agent-id", required=True); s.add_argument("--stage", required=True); s.add_argument("--task", required=True)
    s.add_argument("--outcome", required=True); s.add_argument("--tokens-reported", type=int)
    s.add_argument("--tickets"); s.add_argument("--code-commit"); s.add_argument("--corrects")
    s.add_argument("--agent-type"); s.add_argument("--outside-roster")
    s.add_argument("--later-start", metavar="EARLIER_ID[,ID]", help="this transcript is a later start of the run; names every earlier agent id of the run")
    s.set_defaults(fn=cmd_append)
    s = sub.add_parser("report")
    s.add_argument("--transcript", required=True); s.add_argument("--out", required=True)
    s.add_argument("--title", required=True); s.set_defaults(fn=cmd_report)
    s = sub.add_parser("keep")
    s.add_argument("--data", required=True); s.add_argument("--run", type=int, required=True)
    s.add_argument("--transcript", required=True); s.add_argument("--agent-id", required=True)
    s.add_argument("--later-start", metavar="EARLIER_ID[,ID]", help="this transcript is a later start of the run; names every earlier agent id of the run")
    s.set_defaults(fn=cmd_keep)
    s = sub.add_parser("missing"); s.add_argument("--data", required=True); s.add_argument("--live")
    s.set_defaults(fn=cmd_missing)
    s = sub.add_parser("correct-start"); s.add_argument("--data", required=True); s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_correct_start)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
