"""THE CHECKS AFTER A TRIAL for the second decider's registered falsifiers (tickets 05 and 11).

Sits beside after_stretch.py, not inside tools/kgraph/verify.py: it knows one trial's kept files and the second decider's
claims; verify.py stays the generic writer (`verify.check`) and is only called.

It reads the kept files of a trial (signals.jsonl.gz: what the decider was handed and answered at each opening signal;
events.jsonl.gz: the run's journal, the question lines with the 20-second and 60-second values; afterwards.jsonl.gz: what came
after) from markets-data AT A NAMED COMMIT, into its own scratch folder, and writes through `verify.check` ONE CHECK LINE FOR
EACH REGISTERED FALSIFIER of each claim of the second decider (key `decider_v2/...`, latest revision), in the three plain fields.
Nothing here runs the stretch, the engine or the tape. Counts are by instant (each opening signal its own line) and per cell;
there is no rate, no mean and no verdict word. A falsifier the kept files cannot speak to gets its line too, saying what is missing.

An instant where a falsifier's observation IS seen needs a quoted line of a plain-text input; the kept files that carry the
numbers are gzipped, so the program stops there and says so instead of writing a seen line it cannot quote.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from tools.kgraph import defend, outcome, research_home, schema, verify
from tools.kgraph.store import GraphStore

PAPER = "tasks/family-research-20261022/research-union-current/paper-trading-20261123"
TRIAL = f"{PAPER}/trials-20261129/30-minute-test-from-the-sheet-9c738b138d67400ab24718466c34041f"
FILES = ("signals.jsonl.gz", "events.jsonl.gz", "afterwards.jsonl.gz")
STRETCH = "trade day 2023-10-02, 18:30:00 to 19:00:00 Eastern (received ns 1696199400000000000 to 1696201200000000000)"
SEVEN = {"CL01", "CL03", "CL06", "CL10", "CL13", "CL15", "CL16"}
SIX = SEVEN - {"CL10"}
METHOD = "read of the trial's kept files by a program, no engine and no tape"
VERSION = "tools/decider/falsifier_checks.py 1"


def _git(root, *a) -> bytes:
    r = subprocess.run(["git", "-C", str(root), *a], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode()[:300])
    return r.stdout


def read_kept(root, commit: str, scratch: Path) -> dict:
    """The kept files at `commit`, copied into scratch/kept; {name: (path in git, sha256, bytes, local file)}."""
    out = {}
    (Path(scratch) / "kept").mkdir(parents=True, exist_ok=True)
    full = _git(root, "rev-parse", "--verify", commit + "^{commit}").decode().strip()
    for n in FILES:
        raw = _git(root, "show", f"{full}:{TRIAL}/{n}")
        p = Path(scratch) / "kept" / n
        p.write_bytes(raw)
        out[n] = {"path": f"{TRIAL}/{n}", "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "file": p, "commit": full}
    return out


def _jl(p):
    return [json.loads(l) for l in gzip.open(p, "rt", encoding="utf-8")]


def instants(kept: dict) -> tuple[str, list[dict]]:
    """One record for each opening signal, each its own: what was handed, answered and what came after."""
    sig_lines = gzip.open(kept["signals.jsonl.gz"]["file"], "rt", encoding="utf-8").read().splitlines()
    sig = [json.loads(l) for l in sig_lines]
    ev = _jl(kept["events.jsonl.gz"]["file"])
    aft = _jl(kept["afterwards.jsonl.gz"]["file"])
    run = aft[0]["run"]
    q = {d["signal_sequence"]: d for d in ev if d["kind"] == "question"}
    flow = {}
    for d in ev:
        if d["kind"] == "flow line":
            flow.setdefault(d["received"], []).append(d["dipole"])
    after = {a["sequence"]: a for a in aft[1:]}
    out = []
    for k, s in enumerate(sig):
        n, qq, a = s["sequence"], q[s["sequence"]], after.get(s["sequence"])
        tag = re.match(r"\[([^\]]+)\]", s["why"])
        sg = {"buy": 1, "sell": -1}.get(s["side"])
        ex, dp = qq["lines"].get("exhaustion", {}), qq["lines"].get("dipole", {})
        book = re.search(r"holds ([\d.]+) at the bid and ([\d.]+) at the offer", s["why"])
        fl = flow.get(qq["received"])
        out.append(dict(
            line_no=k + 1, line_text=sig_lines[k], n=n, rule=s["rule"], side=s["side"], tick=s["tape_received_ns"], answer=s["answer"], tag=tag.group(1) if tag else None,
            ex=ex.get("value"), ex_w=ex.get("width_s"), dp=dp.get("value"), dp_w=dp.get("width_s"),
            aligned=(ex["value"] * sg) if sg and isinstance(ex.get("value"), (int, float)) else None,
            book=(float(book[1]), float(book[2])) if book else None,
            reading=(a or {}).get("with_or_against", {}).get("reading", "no afterwards line"),
            sources=[x["source"] for x in s["lines"]], known=[(x["source"], x["known_at_ns"], x["row_kind"]) for x in s["lines"]],
            flow_dipole=fl, has_flow=fl is not None))
    return run, out


def _sgn(x):
    return "empty" if x is None else "zero" if x == 0 else "below zero" if x < 0 else "above zero"


def _ev(i, extra=""):
    return (f"signals.jsonl.gz sequence {i['n']} {i['rule']} {i['side']} at {i['tick']}: answer {i['answer']}"
            f" tag {i['tag']}; 20s line {i['ex']}; 60s line {i['dp']}; afterwards {i['reading']}" + extra)


# each event reader: (instant) -> (seen: bool, note). Seen means the falsifier's own observation is present at that instant.
def _div(i):
    if i["tag"] != "divergence-at-tick":
        return False
    sg = 1 if i["side"] == "buy" else -1
    return i["ex"] in (None, 0) or i["ex"] * sg > 0 or i["rule"] not in SEVEN or i["ex_w"] != 20


def _dip(i):
    if i["tag"] != "dipole-against":
        return False
    sg = 1 if i["side"] == "buy" else -1
    return i["dp"] in (None, 0) or i["dp"] * sg > 0 or i["rule"] not in SIX or i["dp_w"] != 60


def _book(i):
    if i["tag"] != "book-against":
        return False
    b, a = i["book"] or (None, None)
    return b is None or b == a or ((a > b) != (i["side"] == "buy"))


def _leader(i):
    return False if i["tag"] != "leader-weakening" else None     # none carry the tag; a tagged line could not be read (state:before values are not kept)


def _no_signal_or_state(i):
    if i["answer"] != "take":
        return False
    sig_line = any(s == f"journal#{i['n']}" and k == "signal" for s, _, k in i["known"])
    return (not sig_line) or not any(k == "state" and t == i["tick"] for _, t, k in i["known"])


def _state_time_or_side(i):
    if i["answer"] != "take":
        return False
    return i["side"] not in ("buy", "sell") or any(k == "state" and t != i["tick"] for _, t, k in i["known"])


def _dipole_col(i):
    return i["has_flow"] and i["dp"] not in i["flow_dipole"]


READ = {"div": _div, "dip": _dip, "book": _book, "leader": _leader, "nosig": _no_signal_or_state, "statetime": _state_time_or_side,
        "dipcol": _dipole_col, "cells": lambda i: False}

# (claim_key, falsifier index) -> ("event", reader, what it reads) | ("cells", cell kind) | ("missing", what is missing)
SPEC = {
    ("condition-4", 0): ("event", "div", "each skip tagged [divergence-at-tick]: the cited 20-second line empty, zero, on the trade's own side, not 20 seconds wide, or the rule not one of the seven"),
    ("condition-4", 1): ("missing", "the rule files' SIDE lines of CL01, CL03, CL06, CL10, CL13, CL15, CL16 at the platform commit 28d4dbb080ff462e1318bd825f0fd858838b91ef; the kept files hold each signal's side, not the rule text"),
    ("condition-4", 2): ("missing", "decider_v2.py at Markets 4522869446261e2a35c4468670d992c22f718212 and its syntax tree; the kept files hold the answers, not the program"),
    ("condition-5", 0): ("event", "leader", "each skip tagged [leader-weakening] (the cited state:before value is not in the kept files: a signal's lines name state:before and its time, not its value)"),
    ("condition-5", 1): ("missing", "the bullet of CLAUDE.md on the crypto formulas at Markets 23444fd4d709850ba00942579e1e796f23f6d5a3; not a kept file of the trial"),
    ("condition-6", 0): ("event", "book", "each skip tagged [book-against]: the two level-1 sizes in its why, equal or leaning the trade's own way (the question lines' book_levels are null in the kept file)"),
    ("condition-6", 1): ("missing", "CLAUDE.md and the platform's rule files, to read how the book imbalance is defined; not kept files of the trial"),
    ("condition-7", 0): ("event", "dip", "each skip tagged [dipole-against]: the cited 60-second line empty, zero, on the trade's own side, not 60 seconds wide, or the rule not one of the six"),
    ("condition-7", 1): ("missing", "the platform rule files CL10 (READS), CL11, CX01, CX02 at the platform commit; not kept files of the trial"),
    ("inference-4a", 0): ("missing", "the lines of CLAUDE.md on the dipole research and research/shape_s71 at Markets 75b15fa, to read what imb_level is; not kept files of the trial"),
    ("inference-4b", 0): ("cells", "aligned", "the 20-second line at each opening instant as aligned flow (line times +1 for a buy, -1 for a sell), in cells of rule, side of zero, answer and the first move after"),
    ("inference-4c", 0): ("missing", "the rule files' SIDE lines of the seven rules at the platform commit; the kept files hold each signal's side, not the rule text"),
    ("inference-5a", 0): ("missing", "CLAUDE.md and research/shape_s71 at Markets 75b15fa, to read the scale of the imbalance and the span of a collapse; not kept files of the trial"),
    ("inference-5b", 0): ("cells", "leader", "the skips tagged [leader-weakening] and the takes of the same rules, in cells of rule, answer and the first move after"),
    ("inference-6a", 0): ("missing", "research/kalshi/release_book_signal.py and CLAUDE.md, to read how the book imbalance is defined; not kept files of the trial"),
    ("inference-6b", 0): ("cells", "book", "the skips tagged [book-against] and the takes, in cells of rule, answer and the first move after"),
    ("inference-7a", 0): ("event", "dipcol", "each opening instant with a flow line of the journal at the same received time: whether the question's 60-second value is among the dipole values of the flow lines at that received time (several lines can share one received time, one for each stored position; both are the sheet's column as the known-at table hands it, so this is not the sheet's own column read apart)"),
    ("inference-7b", 0): ("missing", "the paper's finding behind CL11 (its cells of runs with the dipole against them and a second step); not a kept file of the trial"),
    ("inference-7c", 0): ("cells", "dipole", "the 60-second line at each opening instant as aligned to the trade (line times +1 for a buy, -1 for a sell), in cells of rule, side of zero, answer and the first move after"),
    ("inference-8", 0): ("missing", "his sheet of open questions (a statement by Greg); not a kept file of the trial"),
    ("inference-9", 0): ("missing", "his sheet of open questions (a statement by Greg); not a kept file of the trial"),
    ("inference-9", 1): ("event", "nosig", "each take: whether the signal's own line and a state line at the signal's tick are among the lines handed"),
    ("inference-9", 2): ("event", "statetime", "each take: whether a state line's time is not the signal's tick, or the side is neither buy nor sell"),
}


def _cell_lines(kind, I):
    c = collections.Counter()
    for i in I:
        if kind == "aligned":
            c[(i["rule"], "aligned " + _sgn(i["aligned"]), i["answer"], i["reading"])] += 1
        elif kind == "dipole":
            v = None if i["dp"] is None else i["dp"] * (1 if i["side"] == "buy" else -1)
            c[(i["rule"], "60s " + _sgn(v), i["answer"], i["reading"])] += 1
        elif kind == "leader":
            g = "skip tagged leader-weakening" if i["tag"] == "leader-weakening" else ("take" if i["answer"] == "take" else "skip other tag")
            c[(i["rule"], g, i["reading"])] += 1
        else:
            g = "skip tagged book-against" if i["tag"] == "book-against" else ("take" if i["answer"] == "take" else "skip other tag")
            c[(i["rule"], g, i["reading"])] += 1
    return [f"cell {' | '.join(k)}: {n} instants" for k, n in sorted(c.items(), key=lambda kv: [str(x) for x in kv[0]])]


def _obs(i, seen, strict, sg):
    """One line for the instant. A seen instant is first written as the structured seen line (the quoted words read back from the
    input by verify.check); the input is a gzip, so verify.check reads the quote against the packed bytes and refuses, and the
    refusal is kept by verify.check. `write_claim` then writes the same file with strict False: the instant is named in the
    plain fields, and the flag stays false with the event line saying why."""
    if not seen:
        return {"event": _ev(i), "seen": False}
    if strict:
        return {"event": _ev(i), "seen": True, "observed_at": {"input": f"signals.jsonl.gz of run {RUN_NAME[0]}", "lines": f"{i['line_no']}-{i['line_no']}",
                                                                   "quote": i["line_text"]}}
    return {"event": "OBSERVATION PRESENT HERE, the flag stays false because the quote cannot be read back from a gzip: " + _ev(i), "seen": False}


RUN_NAME = [None]


def entry(falsifier: str, key: str, idx: int, run: str, I: list[dict], kept: dict, strict: bool = False, made_by: str = "") -> dict:
    sp = SPEC[(key, idx)]
    kind, a, b = (sp[0], sp[1], sp[2] if len(sp) > 2 else None)
    files = "; ".join(f"{n} sha256 {k['sha256']} ({k['bytes']} bytes)" for n, k in kept.items())
    looked = [f"trial run {run}, {STRETCH}, from markets-data {kept['signals.jsonl.gz']['commit']}: {files}",
              f"the falsifier: {falsifier}"]
    e = {"falsifier": falsifier, "check_type": "deterministic", "method": METHOD + (f"; made by {made_by}" if made_by else ""), "method_version": VERSION,
         "location": f"{TRIAL}/ at markets-data {kept['signals.jsonl.gz']['commit']}", "scope": f"the {len(I)} opening signals of run {run}; nothing else",
         "reproducibility": f"python3 -m tools.decider.falsifier_checks reads the three files at the commit named in inputs, and writes the same lines",
         "exceptions": []}
    if kind == "missing":
        looked.append(f"what it needs and the kept files do not hold: {a}")
        e.update(what_was_checked=looked, what_was_observed=[f"nothing: the kept files do not speak to this falsifier ({a})"],
                 what_remains_open=[f"the falsifier is unread; it needs {a}"],
                 observations=[{"event": f"no event of the kept files bears on this falsifier; missing: {a}", "seen": False}])
        return e
    if kind == "event":
        fn = READ[a]
        res = [(i, fn(i)) for i in I]
        hit = [i for i, r in res if r]
        hit = [i for i, r in res if r or r is None]      # seen, or tagged and not readable from the kept files
        scope_n = sum(1 for i in I if i["tag"] == {"div": "divergence-at-tick", "dip": "dipole-against", "book": "book-against", "leader": "leader-weakening"}.get(a, i["tag"]) and (a in ("div", "dip", "book", "leader")))
        looked.append(f"read: {b}")
        obs = [f"instants read: {len(I)}, each its own line below; instants where the falsifier's observation is present: {len(hit)}"]
        sg = kept["signals.jsonl.gz"]
        for i in hit:      # the instant named, the kept file's own line as it reads unpacked, the file's sha256 beside it
            obs.append(f"PRESENT at sequence {i['n']} ({i['rule']} {i['side']}, answer {i['answer']}), line {i['line_no']} of signals.jsonl.gz "
                       f"(sha256 {sg['sha256']}), as it reads unpacked: {i['line_text']}")
        if a in ("div", "dip", "book", "leader"):
            obs.append(f"instants whose answer carries the tag the falsifier names: {scope_n}")
        if a == "dipcol":
            obs.append(f"instants with a flow line of the journal at the same received time: {sum(1 for i in I if i['has_flow'])}; of them where the question's value is none of the flow lines' values: {len(hit)}; with more than one flow line at that time: {sum(1 for i in I if i['has_flow'] and len(i['flow_dipole']) > 1)}")
        if a in ("nosig", "statetime"):
            obs.append(f"takes: {sum(1 for i in I if i['answer'] == 'take')}; skips (not read by this falsifier): {sum(1 for i in I if i['answer'] != 'take')}")
        e.update(what_was_checked=looked, what_was_observed=obs,
                 what_remains_open=["the program's reading of the packet beyond what the kept files hold (the full packet is kept as a hash only)",
                                    "no other trade day and no other stretch was read"],
                 observations=[_obs(i, i in hit, strict, sg) for i in I])
        return e
    looked.append(f"read: {b}")
    cells = _cell_lines(a, I)
    e.update(what_was_checked=looked,
             what_was_observed=[f"instants read: {len(I)}, each its own line below", *cells],
             what_remains_open=["the falsifier asks for a difference between cells; no difference is read here and the first move after the signal is not a trade result",
                                "an instant's line reads seen false when this program read no result at that instant that shows the falsifier's observation; it is not a reading of the falsifier as a whole",
                                "how many steps were left in a move is not read (never handed to a decider, laid against a call by the reviewer)"],
             observations=[{"event": _ev(i), "seen": False} for i in I])
    return e


# What each kept file is, for the check's own `outcome_record` flag (a file the check must see released to the run):
#  afterwards.jsonl.gz  AFTER THE FACT: it holds what came after each signal (its header says known_only_afterwards).
#  events.jsonl.gz      AFTER THE FACT: the run's journal, which holds the fills, orders and closes that came after each signal.
#  signals.jsonl.gz     NOT after the fact: what the decider was handed at the tick and what it answered (the same reading P4 gives it).
OUTCOME = {"signals.jsonl.gz": False, "events.jsonl.gz": True, "afterwards.jsonl.gz": True}


def build(store: GraphStore, claim_id: str, run: str, I: list[dict], kept: dict, strict: bool = False, made_by: str = "",
          marks: GraphStore | None = None) -> dict:
    """A claim the mark keeps out of a session's text (asked of `marks`, the graph written to) gets no check lines, because a line carries the
    falsifier's words: it is named by its id and nothing of it is written."""
    if claim_id in research_home.kept(marks or store):
        return {"inputs": [], "checks": [], "kept_out": research_home.KEPT_OUT}
    c = store.node(claim_id)
    key = c["attrs"]["claim_key"].split("/", 1)[1]
    RUN_NAME[0] = run
    entries = [entry(f["observation"], key, i, run, I, kept, strict, made_by) for i, f in enumerate(c["attrs"]["falsifiers"])]
    inputs = [{"what": f"{n} of run {run}", "repo": "markets-data", "path": k["path"], "commit": k["commit"],
               "outcome_record": OUTCOME[n]} for n, k in kept.items()]
    return {"inputs": inputs, "checks": entries}


def claims_of(store: GraphStore) -> list[str]:
    return sorted(c["id"] for c in store.nodes("Claim") if str(c["attrs"].get("claim_key", "")).startswith("decider_v2/")
                  and c["attrs"].get("registration") == defend.REGISTRATION)


def graph_at(data, commit, scratch) -> Path:
    """The graph folder of markets-data as it stood at `commit`, read into scratch (read only: nothing is written to it)."""
    d = Path(scratch) / "graph-at-commit"
    if not d.exists():
        d.mkdir(parents=True)
        tar = d / "g.tar"
        tar.write_bytes(_git(data, "archive", commit, "graph"))
        import tarfile
        with tarfile.open(tar) as t:
            t.extractall(d, filter="data")
        tar.unlink()
    return d / "graph"


def write_claim(store: GraphStore, cid: str, strict_file: Path, plain_file: Path, run: str) -> dict:
    """The structured line first. When a falsifier is seen at an instant the quote cannot be read back from the gzip: verify.check
    refuses and KEEPS the refusal (defend._retain), then the same lines are written with the instant named in the plain fields."""
    if strict_file != plain_file:
        try:
            return verify.check(store, cid, strict_file, run)
        except schema.Refused:
            pass
    return verify.check(store, cid, plain_file, run)


def run_all(data, graph_dir, commit, reviewer, made_by, scratch, handover, write: bool, change=None) -> list[dict]:
    """`change` (a check file's separated section only): a function of the list of instants, returning it with one named thing changed."""
    store = GraphStore(data, graph_dir=graph_dir)
    cstore = GraphStore(data, graph_dir=graph_at(data, commit, scratch))        # the claims as they stood at the commit of the kept files
    kept = read_kept(data, commit, scratch)
    run, I = instants(kept)
    if change:
        I = change(I)
    specs = [f"markets-data:{k['path']}@{k['commit']}" for n, k in kept.items() if OUTCOME[n]]
    res, marked = [], research_home.kept(store)
    (Path(scratch) / "check-files").mkdir(parents=True, exist_ok=True)
    for cid in claims_of(cstore):
        if store.node(cid)["rev"] != cstore.node(cid)["rev"]:
            raise schema.Refused(f"{cid}: revision {store.node(cid)['rev']} in the graph written to, {cstore.node(cid)['rev']} at {commit}")
        if cid in marked:
            res.append({"claim": cid, "kept_out": research_home.KEPT_OUT})
            continue
        base = Path(scratch) / "check-files" / cid.split(":", 1)[1]
        files = []
        for strict in (True, False):
            d = build(cstore, cid, run, I, kept, strict, made_by, marks=store)
            p = base.with_suffix(".strict.json" if strict else ".json")
            p.write_text(json.dumps(d, indent=1), encoding="utf-8")
            files.append(p)
        row = {"claim": cid, "check_file": str(files[1]), "falsifiers": len(d["checks"])}
        if write:
            if not any(r["attrs"].get("run") == reviewer and r["attrs"]["claim_revision"] == store.node(cid)["rev"] for r in outcome.releases_of(store, cid)):
                outcome.release(store, cid, reviewer, specs, Path(handover) / cid.split(":", 1)[1])
            row["evaluations"] = write_claim(store, cid, files[0], files[1], reviewer)["evaluations"]
        res.append(row)
    return res


def _run(x: str) -> str:
    return x if x.startswith("run:") else "run:" + x.zfill(4)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--graph-dir")
    ap.add_argument("--commit", default="532abd56")
    ap.add_argument("--reviewer-run", required=True, help="the run that read the lines: the check's reviewer, the one the releases are handed to (verify.check has this one field; the run needs an AgentRun in the graph)")
    ap.add_argument("--made-by", required=True, help="who ran this program: written into each line's method text (verify.check has no field for the maker)")
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--handover", required=True)
    ap.add_argument("--write", action="store_true", help="release the records and write the checks into the graph (default: the check files only)")
    a = ap.parse_args(argv)
    try:
        print(json.dumps(run_all(a.data, a.graph_dir, a.commit, _run(a.reviewer_run), a.made_by, a.scratch, a.handover, a.write), indent=1))
    except (schema.Refused, RuntimeError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
