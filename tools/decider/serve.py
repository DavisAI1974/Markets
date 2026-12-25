"""Watch a platform mailbox, hand each question to an agent as a brief, turn the agent's decision into the answer.

  python3 -m tools.decider.serve --mailbox <folder> --data <markets-data> --platform <checkout> [--budget <tokens>]
        --by <agent run> [--graph-dir D] [--poll-s N] [--max-wall-clock-s N] [--once]

A question folder `q-<sequence>/` moves through these files, each written whole (temp name, then rename):
  question.json (platform) -> brief.md + packet.json (here) -> decision.json (the agent) -> answer.json (here).
  A packet that fails its own leak check, or cannot be built, gets refused.json and a skip answer.
  A decision that is not valid is kept as decision.rejected.json and answered skip.
One line a question goes to <mailbox>/decisions.jsonl. Nothing is added up across lines.
No model is called here; no network; nothing is read from the tape.
"""

from __future__ import annotations

import argparse
import json
import os
import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

from tools.kgraph import signal_packet as sp
from tools.kgraph.store import GraphStore

RUNNER = Path(__file__).with_name("_run_program.py")


def program_identity(path):
    """(by, sha256) of a decider program file: its name, the commit of that file or "uncommitted", and its bytes' hash."""
    path = Path(path).resolve()
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    commit = "uncommitted"
    try:
        run = lambda *a: subprocess.run(["git", "-C", str(path.parent), *a], capture_output=True, text=True, timeout=20)
        tracked = run("ls-files", "--error-unmatch", path.name)
        dirty = run("status", "--porcelain", "--", path.name)
        last = run("log", "-1", "--format=%H", "--", path.name)
        if tracked.returncode == 0 and not dirty.stdout.strip() and last.stdout.strip():
            commit = last.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return f"program:{path.name}@{commit}", sha


def run_program(path, packet, timeout_s, raw=None):
    """(decision, None) or (None, reason). The program gets the packet as JSON on stdin and nothing else: a fresh
    interpreter in isolated mode (no script folder, no current folder, no user site, no PYTHON* variables) that
    runs in an empty scratch folder with an empty environment. NOT a sandbox: a program that opens a file by its
    absolute path can still read it, so a program is read before it is committed. `raw`, a dict given by the caller, is
    filled with the program's stdout and stderr as they were, so that a rejected answer can be kept whole."""
    import tempfile
    with tempfile.TemporaryDirectory() as empty:
        try:
            r = subprocess.run([sys.executable, "-I", str(RUNNER), str(Path(path).resolve())],
                               input=json.dumps(packet), capture_output=True, text=True, timeout=timeout_s,
                               cwd=empty, env={})
        except subprocess.TimeoutExpired:
            return None, f"the program took longer than {timeout_s} seconds"
    if raw is not None:
        raw.update(stdout=r.stdout, stderr=r.stderr, returncode=r.returncode)
    if r.returncode != 0:
        last = (r.stderr.strip().splitlines() or ["no message"])[-1]
        return None, f"the program raised: {last[:300]}"
    try:
        return json.loads(r.stdout), None
    except ValueError:
        return None, "the program returned something that is not JSON"


def build_packet(rows, sequence, budget, store, platform_dir, question=None, planes=None):
    """The one place a packet is built. A check swaps this to hand over a packet made to breach. The whole question
    (its `state`, `lines` and `exchange_ns` too) goes to the build; `planes` is the PlaneSource of ROOT's stored planes
    (None: no plane is read and each is named in the foot)."""
    if planes is None:
        return sp.build(rows, sequence, budget, store=store, platform_dir=platform_dir, question=question)
    return sp.build(rows, sequence, budget, store=store, platform_dir=platform_dir, question=question, planes=planes)


def question_facts(q, rows):
    """What a decisions.jsonl line says of the data a question carried: whether it had a state, its sha256 (the
    platform's own canonical digest), whether the journal's question row says the same, the book levels, the two lines.
    Per question; nothing is added across questions."""
    state = q.get("state")
    given = isinstance(state, dict)
    sha = sp.state_sha256(state) if given else None
    row = next((r for r in rows or [] if r.get("kind") == "question" and r.get("signal_sequence") == q.get("sequence")),
               None)
    book = state.get("book") if given else None
    lines = q.get("lines") if isinstance(q.get("lines"), dict) else {}
    val = lambda n: (lines.get(n) or {}).get("value") if isinstance(lines.get(n), dict) else None
    return {"state_given": given, "state_sha256": sha,
            "state_matches_journal": None if not (given and row and row.get("state_sha256")) else row["state_sha256"] == sha,
            "book_levels_bid": len(book["bid"]) if isinstance(book, dict) and isinstance(book.get("bid"), list) else None,
            "book_levels_ask": len(book["ask"]) if isinstance(book, dict) and isinstance(book.get("ask"), list) else None,
            "dipole": val("dipole"), "exhaustion": val("exhaustion")}


def write_whole(path: Path, text: str):
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf8")
    os.replace(tmp, path)


def write_json(path: Path, obj):
    write_whole(path, json.dumps(obj, sort_keys=True, indent=2) + "\n")


def read_planes_head(path: Path):
    """The header of a planes_since.json: the whole file when it is small, else the text before its `"layers"` (the door writes the
    header first), closed."""
    try:
        if path.stat().st_size < 2_000_000:
            return read_json(path)
        with open(path, encoding="utf8") as fh:
            text = fh.read(200_000)
        i = text.index('}}, "layers": {')          # the header's last key is `source`, a dict of one dict
        return json.loads(text[:i + 2] + "}"), None
    except (OSError, ValueError) as e:
        return None, f"not readable: {type(e).__name__}"


def planes_since_rows(path: Path):
    """Yields (layer, row) for every row of a planes_since.json written by the door, one row in memory at a time (the file of a
    first question is hundreds of megabytes). Reads only that file's own layout: `"layers": {"<key>": [row, row], ...}`."""
    dec = json.JSONDecoder()
    text = Path(path).read_text(encoding="utf8")
    i = text.index('}}, "layers": {') + len('}}, "layers": {')
    n = len(text)
    while i < n and text[i] != "}":
        while text[i] in ", ":
            i += 1
        key, i = dec.raw_decode(text, i)
        i = text.index("[", i) + 1
        while text[i] != "]":
            if text[i] in ", ":
                i += 1
                continue
            row, i = dec.raw_decode(text, i)
            yield key, row
        i += 1


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf8")), None
    except (OSError, ValueError) as e:
        return None, f"not readable: {type(e).__name__}"


def question_folders(mailbox: Path):
    found = []
    for p in mailbox.glob("q-*"):
        m = re.fullmatch(r"q-(\d+)", p.name)
        if m and p.is_dir() and (p / "question.json").exists():
            found.append((int(m.group(1)), p))
    return [p for _, p in sorted(found)]


BRIEF = """You are the decider for one paper trade on Greg's own paper-trading platform. A rule has fired on the stored
tape and wants to open a trade. Say take or skip.

THE RULES YOU DECIDE UNDER
- Decide from the packet below alone. Nothing else is given and nothing else counts.
- Every reason names the lines of the packet it rests on, by their ids (the text before the first " | " of a line).
  Any id of any layer may be named, shown in the text below or not: the whole of every layer is beside this brief, in
  state.json (the engine's state at the signal), layers.json (every other layer) and planes_since.json (the rows of
  ROOT's stored planes made known since the previous question; its earlier files are named in it), each row with its id.
  A stored-plane row is named plane:<layer>:<row number>, any number below the layer's count in the text.
- The rule's own signal is the ground to take.
- Say skip when something in the packet speaks against the signal, and say what.
- Say skip when the packet does not hold what you need to read at the signal's tick.
- The hold rule in force is "hold until the trade gives back 20% of its highest open profit". It is not yours to change.
- There is no trade cost and no mid price in this decision; the packet shows bid and ask side by side as stored.

THE QUESTION
signal journal sequence {sequence}; rule {rule}; side {side}; trade_id {trade_id}.

THE PACKET ({tokens} tokens estimated at 4 characters a token; sha256 {sha})
----- packet begins -----
{packet}----- packet ends -----

HOW TO REPLY
Write q-{sequence}/decision.json in the mailbox ({box}) as one JSON object:
  {{"action": "take" | "skip", "why": "<one sentence>", "rests_on": ["<id of a packet line>", ...]}}
at least one id, every id one that stands in the packet.
(Or: python3 -m tools.decider.answer --mailbox {mailbox} --sequence {sequence} --action take|skip --why "<one sentence>" --rests-on <id> ...)
"""


def ids_of(pk):
    """Every explicit id of the packet, shown in the text or not (the state's own rows are addressed, see PacketIds)."""
    return sorted(sp.layer_of_map(pk))


def layer_counts(pk):
    """{layer name: how many lines or rows it held}: the layers of a packet built with a question; else the sections."""
    if pk.get("layers"):
        return {n: l["count"] for n, l in pk["layers"].items()}
    return {s: sum(1 for l in pk["lines"] if l["section"] == s) for s in sp.SECTIONS}


def packet_ids(pk):
    return sp.PacketIds(sp.layer_of_map(pk), pk.get("state"), pk.get("plane_ids"))


def make_brief(q, pk, box: Path):
    return BRIEF.format(sequence=q["sequence"], rule=q.get("rule"), side=q.get("side"), trade_id=q.get("trade_id"),
                        tokens=pk["tokens_estimated"], sha=pk["sha256"], packet=pk["text"], box=box,
                        mailbox=box.parent)


def validate_decision(d, ids):
    """The reason a decision is not valid, or None."""
    if not isinstance(d, dict):
        return "the decision is not one JSON object"
    if d.keys() - {"action", "why", "rests_on"}:
        return "unknown field: " + ", ".join(sorted(d.keys() - {"action", "why", "rests_on"}))
    if d.get("action") not in ("take", "skip"):
        return "action is not take or skip"
    why = d.get("why")
    if not isinstance(why, str) or not why.strip():
        return "why is missing or empty"
    if "\n" in why.strip():
        return "why is more than one line"
    rests = d.get("rests_on")
    if not isinstance(rests, list) or not rests:
        return "rests_on names no line of the packet"
    if not all(isinstance(r, str) for r in rests):
        return "rests_on holds something that is not an id"
    unknown = [r for r in rests if r not in ids]       # `ids` holds the WHOLE packet (see PacketIds), not the text
    if unknown:
        return "rests_on names ids that are not in the packet: " + ", ".join(unknown)
    return None


def afterwards_root_of(mailbox, root=None) -> Path:
    """The root of the after-the-fact files: the one given, else a folder beside the mailbox (`<mailbox name>-afterwards`).
    It is never inside the mailbox a decider is handed and the mailbox never inside it; no file of the mailbox names it."""
    mailbox = Path(mailbox).resolve()
    root = (mailbox.parent / f"{mailbox.name}-afterwards") if root is None else Path(root).resolve()
    if root == mailbox or mailbox in root.parents or root in mailbox.parents:
        raise ValueError(f"the after-the-fact root {root} and the mailbox {mailbox} must be separate folders, neither in the other")
    return root


class Server:
    def __init__(self, mailbox, data, platform, budget, by, graph_dir=None, clock_ns=time.time_ns,
                 program=None, program_timeout_s=5.0, planes=None, afterwards_root=None, journal=None):
        self.mailbox, self.budget, self.by, self.platform = Path(mailbox), budget, by, platform
        self.afterwards_root = afterwards_root_of(self.mailbox, afterwards_root)
        self.program, self.program_timeout_s, self.program_sha = program, program_timeout_s, None
        if program:
            self.by, self.program_sha = program_identity(program)
        self.store = GraphStore(data, graph_dir=graph_dir)
        self.planes = None if planes is None else (planes if isinstance(planes, sp.PlaneSource) else sp.PlaneSource(planes))
        self.clock_ns = clock_ns
        self.journals = {}                       # path -> (size, rows)
        self.journal = None if journal is None else Path(journal)   # off unless given: the carried copy of the runner's journal
        self.unreadable_seen = set()             # (folder, file, size, mtime_ns) already recorded as not readable

    def unreadable(self, box, name, why):
        """A file of a question's folder that cannot be read (or is not a question): one line in unreadable.jsonl of the
        mailbox for each state of the file (its size and time of change). No answer is made for it: it may be half written."""
        try:
            st = (box / name).stat()
        except OSError:
            return
        key = (box.name, name, st.st_size, st.st_mtime_ns)
        if key in self.unreadable_seen:
            return
        self.unreadable_seen.add(key)
        with open(self.mailbox / "unreadable.jsonl", "a", encoding="utf8") as f:
            f.write(json.dumps({"box": box.name, "file": name, "reason": why, "size": st.st_size, "mtime_ns": st.st_mtime_ns,
                                "seen_ns": self.clock_ns()}, sort_keys=True) + "\n")

    def rows(self, path):
        if self.journal is not None:
            path = str(self.journal)            # the question names the runner's path; the carried copy is read instead
        size = os.stat(path).st_size
        c = self.journals.get(path)
        if c is None or c[0] != size:
            c = (size, sp.journal_from_file(path))
            self.journals[path] = c
        return c[1]

    # -- one log line a question
    def log(self, box, q, pk, answer, source, reason, rests_on=None, ids=None):
        qmtime = (box / "question.json").stat().st_mtime_ns
        line = {"sequence": q["sequence"], "rule": q.get("rule"), "side": q.get("side"), "trade_id": q.get("trade_id"),
                "tape_received_ns": q.get("tape_received_ns"),
                "packet_sha256": pk["sha256"] if pk else None,
                "packet_tokens_estimated_chars_div_4": pk["tokens_estimated"] if pk else None,
                "lines_in": pk["lines_in"] if pk else None,
                "lines_cut": pk["lines_cut"] if pk else None,
                "action": answer["action"], "why": answer["why"], "rests_on": rests_on, "by": answer["by"],
                "wall_ms_question_to_decision": round((self.clock_ns() - qmtime) / 1e6, 3),
                "answered_by": source, "skip_reason": reason, "program_sha256": self.program_sha}
        try:
            jrows = self.rows(q["journal"]) if isinstance(q.get("journal"), str) else None
        except OSError:
            jrows = None
        line.update(question_facts(q, jrows))
        # per decision line only: which layers the packet held and which layer each id the decision rests on is in.
        # Recorded so that a later choice to drop a layer can be made from the runs' own record; no total, no ranking.
        line["layers_in_packet"] = pk.get("layers_in_packet") if pk else None
        line["rests_on_layers"] = {i: ids.layer(i) for i in rests_on} if (rests_on and ids is not None) else None
        with open(self.mailbox / "decisions.jsonl", "a", encoding="utf8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")

    def answer(self, box, q, action, why, pk):
        a = {"id": f"decision-{q['sequence']}", "action": action, "asked_at_sequence": q["sequence"], "by": self.by,
             "why": why, "packet": {"sha256": pk["sha256"], "tokens": pk["tokens_estimated"]} if pk else None}
        write_json(box / "answer.json", a)
        return a

    def refuse(self, box, q, pk, what):
        if pk:
            pk = {"sha256": pk["sha256"], "tokens_estimated": pk["tokens_estimated"], "lines_in": len(pk["lines"]),
                  "lines_cut": sum(pk["cut"].values()), "layers_in_packet": layer_counts(pk)}
        write_json(box / "refused.json", {"sequence": q["sequence"], "breach": what})
        why = f"the packet failed its own leak check: {'; '.join(what)}"
        self.log(box, q, pk, self.answer(box, q, "skip", why, pk), "this code", why)

    def brief(self, box):
        q, bad = read_json(box / "question.json")
        if bad or not isinstance(q, dict) or type(q.get("sequence")) is not int or not isinstance(q.get("journal"), str):
            # not whole yet, or not a question: no answer is made for it, and each state of the file is recorded
            return self.unreadable(box, "question.json", bad or "not a question: it needs a whole-number sequence and a journal path")
        pk = None
        try:
            rows = self.rows(q["journal"])
            extra = {} if self.planes is None else {"planes": self.planes}      # the seam a check swaps takes no planes
            pk = build_packet(rows, q["sequence"], self.budget, self.store, self.platform, question=q, **extra)
            breach = sp.leakage_check(pk, store=self.store, journal_rows=rows, planes=self.planes)
            if question_facts(q, rows)["state_matches_journal"] is False:
                breach.append("the question's state is not the state its journal row's state_sha256 names")
        except (OSError, ValueError, KeyError) as e:
            return self.refuse(box, q, None, [f"the packet could not be built: {type(e).__name__}: {e}"])
        if breach:
            return self.refuse(box, q, pk, breach)
        if self.program:
            return self.by_program(box, q, pk, rows)
        breach = self.write_layers(box, pk, rows)
        if breach:
            return self.refuse(box, q, pk, breach)
        write_json(box / "packet.json", {"sha256": pk["sha256"], "tokens_estimated": pk["tokens_estimated"],
                                         "ids": ids_of(pk), "layer_of": sp.layer_of_map(pk),
                                         "plane_ids": pk.get("plane_ids"),
                                         "layers_in_packet": layer_counts(pk), "lines_in": len(pk["lines"]),
                                         "lines_cut": sum(pk["cut"].values())})
        write_whole(box / "brief.md", make_brief(q, pk, box))

    def earlier_planes_file(self, box, moment, day, commit):
        """(path, its header) of the planes_since.json of the latest earlier question of this mailbox of the same trade day
        and the same source commit, or (None, None). Only the header is read (the rows of a large file are not)."""
        best = (None, None, -1)
        for p in question_folders(self.mailbox):
            f = p / "planes_since.json"
            if p == box or not f.exists():
                continue
            doc, bad = read_planes_head(f)
            if not bad and isinstance(doc, dict) and isinstance(doc.get("moment_ns"), int) and best[2] < doc["moment_ns"] < moment \
                    and doc.get("trade_day") == day and (doc.get("source") or {}).get("commit") == commit:
                best = (f, doc, doc["moment_ns"])
        return best[0], best[1]

    def write_planes_since(self, box, pk, ps, prev, prev_file):
        """planes_since.json, written a chunk of rows at a time (memory holds one chunk), every column of every row made known
        since the previous question; each chunk is checked as it is written. Returns the breaches."""
        earlier = [] if prev is None else list(prev.get("earlier_files") or []) + [os.path.relpath(prev_file, box)]
        head = {"moment_ns": pk["moment_ns"], "moment_position": pk.get("moment_position"), "trade_day": pk["trade_day"],
                "since_moment_ns": None if prev is None else prev["moment_ns"],
                "since_position": None if prev is None else prev.get("moment_position"), "earlier_files": earlier,
                "source": {"commit": ps["commit"], "layers": {k: i["sha256"] for k, i in ps["layers"].items()}}}
        breach = [f"planes_since.json: {b}" for b in sp.plane_since_header_check(head, pk["moment_ns"])]
        path = box / "planes_since.json"
        tmp = path.with_name(path.name + ".part")
        with open(tmp, "w", encoding="utf8") as fh:
            fh.write("{" + ", ".join(f"{json.dumps(k)}: {json.dumps(v, sort_keys=True)}" for k, v in head.items()) + ', "layers": {')
            for n, key in enumerate(ps["layers"]):
                fh.write(("" if n == 0 else ", ") + json.dumps(key) + ": [")
                first = True
                masks = sp.plane_since_masks(key, head, pk["moment_ns"], self.planes, pk["plane_source"])
                for chunk in sp.plane_since_layer(self.planes, ps, key, head["since_moment_ns"], pk["moment_ns"],
                                                  pk.get("moment_position"), head["since_position"]):
                    breach += [f"planes_since.json: {b}" for b in sp.plane_since_rows_check(
                        key, chunk, head, pk["moment_ns"], self.planes, pk["plane_source"], masks)]
                    fh.write(("" if first else ", ") + ", ".join(json.dumps(r, sort_keys=True) for r in chunk))
                    first = False
                fh.write("]")
            fh.write("}}\n")
        os.replace(tmp, path)
        return breach

    def write_layers(self, box, pk, rows=None):
        """The whole of every layer beside the brief: state.json (the question's state, whole), layers.json (every
        other layer, whole, each row with its id; a stored plane by its count) and planes_since.json (the plane rows made
        known since the previous question, its earlier files named). Nothing is dropped; the text is the head of each.
        The after-the-fact file is written under a root of its own (`afterwards_root_of`), outside the mailbox a decider
        is handed, in a folder afterwards-<question's folder name>, for learning only; no file of the mailbox names the root. Returns the breaches of the two files' own checks
        (planes_since.json, the afterwards file); empty when none."""
        breach = []
        if pk.get("state") is not None:
            write_json(box / "state.json", pk["state"])
        if pk.get("layers"):
            plane_after = None
            if pk.get("plane_source") and self.planes is not None:
                ps = sp.plane_state(self.planes, pk["trade_day"], pk["moment_ns"], pk.get("moment_position"))
                prev_file, prev = self.earlier_planes_file(box, pk["moment_ns"], pk["trade_day"], ps["commit"])
                breach += self.write_planes_since(box, pk, ps, prev, prev_file)
                plane_after = sp.plane_afterwards(self.planes, pk["trade_day"], pk["moment_ns"], ps, pk.get("moment_position"))
            # the after-the-fact layers, for learning only: never in the brief, never in `pk`, never an id of a decision
            after_doc = sp.afterwards_layers(self.store, pk["trade_day"], pk["moment_ns"],
                                             sp.planes_named(self.store, pk["trade_day"], self.platform),
                                             plane_after=plane_after, journal_rows=rows, sequence=pk["sequence"])
            after_doc["decision_id"] = f"decision-{int(box.name.removeprefix('q-'))}"   # the decision it belongs to
            after_dir = self.afterwards_root / f"afterwards-{box.name}"      # outside the mailbox, never in it
            after_dir.mkdir(parents=True, exist_ok=True)
            write_whole(after_dir / "afterwards_layers.json", json.dumps(after_doc, sort_keys=True) + "\n")
            breach += [f"the after-the-fact file: {b}" for b in sp.afterwards_check(after_doc, pk["moment_ns"])]
            write_json(box / "layers.json", {n: {k: v for k, v in l.items() if k != "in_text"}
                                             for n, l in pk["layers"].items()
                                             if "rows" in l or l.get("where") == "planes_since.json"})
        return breach

    def by_program(self, box, q, pk, rows=None):
        meta = {"sha256": pk["sha256"], "tokens_estimated": pk["tokens_estimated"], "lines_in": len(pk["lines"]),
                "lines_cut": sum(pk["cut"].values()), "layers_in_packet": layer_counts(pk)}
        breach = self.write_layers(box, pk, rows)
        if breach:
            return self.refuse(box, q, pk, breach)
        ids = packet_ids(pk)
        handed = {k: v for k, v in pk.items() if k not in ("plane_ids", "plane_source")}   # counts and heads only
        raw = {}
        d, reason = run_program(self.program, handed, self.program_timeout_s, raw)
        if reason is None:
            reason = validate_decision(d, ids)
        if reason:
            write_json(box / "decision.rejected.json", {"reason": reason, "decision": d, **raw})     # what the program said, kept
            why = f"the decider's answer was not valid: {reason}"
            self.log(box, q, meta, self.answer(box, q, "skip", why, meta), "this code", why)
            return
        a = self.answer(box, q, d["action"], d["why"].strip(), meta)
        self.log(box, q, meta, a, "the program", None, rests_on=d["rests_on"], ids=ids)

    def settle(self, box):
        q, _ = read_json(box / "question.json")
        meta, _ = read_json(box / "packet.json")
        d, bad = read_json(box / "decision.json")
        if bad:
            return self.unreadable(box, "decision.json", bad)    # maybe half written: the next pass reads it again; each state is recorded
        pk = meta
        state, _ = read_json(box / "state.json")
        ids = sp.PacketIds(meta.get("layer_of") or {i: None for i in meta["ids"]}, state, meta.get("plane_ids"))
        reason = validate_decision(d, ids)
        if reason:
            write_json(box / "decision.rejected.json", {"reason": reason, "decision": d})
            why = f"the decider's answer was not valid: {reason}"
            self.log(box, q, pk, self.answer(box, q, "skip", why, pk), "this code", why)
            return
        a = self.answer(box, q, d["action"], d["why"].strip(), pk)
        self.log(box, q, pk, a, "the decider", None, rests_on=d["rests_on"], ids=ids)

    def once(self):
        """One pass: briefs for new questions, answers for new decisions. Returns the number of files it settled."""
        n = 0
        for box in question_folders(self.mailbox):
            if (box / "answer.json").exists():
                continue
            if not (box / "brief.md").exists() and not (box / "refused.json").exists():
                self.brief(box)
                n += 1
            if (box / "brief.md").exists() and (box / "decision.json").exists() and not (box / "answer.json").exists():
                self.settle(box)
                n += 1
        return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mailbox", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--budget", type=int, default=None, help="packet tokens")
    ap.add_argument("--by", required=True)
    ap.add_argument("--graph-dir")
    ap.add_argument("--poll-s", type=float, default=1.0)
    ap.add_argument("--max-wall-clock-s", type=float)
    ap.add_argument("--program", help="a decider program file: answers each question by its decide(), no model, no wait")
    ap.add_argument("--program-timeout-s", type=float, default=5.0)
    ap.add_argument("--planes-git", help="a git dir holding the record branch root-rows-<yyyymmdd> of markets-data "
                                         "(ROOT's stored planes); without it each plane is named in the foot")
    ap.add_argument("--afterwards-root", help="where the after-the-fact files are written: outside the mailbox "
                                              "(default: <mailbox>-afterwards, beside it)")
    ap.add_argument("--journal", help="off unless given: the carried copy of the run's journal (tools.decider.mailbox_git), read in place of "
                                      "the path each question names")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args(argv)
    srv = Server(a.mailbox, a.data, a.platform, a.budget, a.by, a.graph_dir, program=a.program,
                 program_timeout_s=a.program_timeout_s, planes=a.planes_git, afterwards_root=a.afterwards_root, journal=a.journal)
    srv.mailbox.mkdir(parents=True, exist_ok=True)
    stop = None if a.max_wall_clock_s is None else time.monotonic() + a.max_wall_clock_s
    while True:
        srv.once()
        if a.once or (stop is not None and time.monotonic() >= stop):
            return 0
        time.sleep(a.poll_s)


if __name__ == "__main__":
    sys.exit(main())
