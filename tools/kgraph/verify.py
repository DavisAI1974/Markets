"""Tickets 05 and 06 of the 44: a check is written after a trial (`defend check`), evidence against a claim is a CONTRADICTS
link (`defend withdraw-link`, `defend conflicts`), and a person's reading of the record is written as a disposition
(`defend disposition`). The verbs are reached through `python3 -m tools.kgraph.defend <verb>`; the code is here so that
defend.py (which outcome.py imports) does not grow a second job.

Nothing here adds up, averages, ranks, caps or calls anything passed or failed. No agent states a confidence.
"""

from __future__ import annotations

import gzip
import io
import hashlib
import json
from pathlib import Path

from . import defend, outcome, research_home, schema
from .extract import repo_dirs
from .sources import code_stamp, git, link
from .store import GraphStore, sha

FALSIFIER_RUBRIC = ("falsifier check v1: a reviewer with an independent challenge of the revision on record says, for ONE "
                    "registered falsifier, what was looked at, what was observed in each event and what stays open; "
                    "the inputs are hashed by code and no yes or no is given for the falsifier as a whole")
CHECK_TYPES = ("deterministic", "model-assisted")
FILE_KEYS = {"claim_revision", "inputs", "checks"}
INPUT_KEYS = {"what", "repo", "path", "commit", "outcome_record"}
OBS_KEYS = {"event", "seen", "observed_at"}
AT_KEYS = {"input", "lines", "quote", "statement"}
ENTRY_KEYS = {"observations", "falsifier", "check_type", "method", "method_version", "location", "scope", "what_was_checked",
              "what_was_observed", "what_remains_open", "reproducibility", "exceptions"}


def _rev_line(store: GraphStore, claim_id: str, rev: int) -> dict:
    for l in store.history(claim_id):
        if l["rev"] == rev:
            return l
    raise schema.Refused(f"claim_revision: {claim_id} has no revision {rev}")


def checks_of(store: GraphStore, claim_id: str) -> list[dict]:
    return [e for e in defend.evaluations_on(store, claim_id) if e["attrs"].get("rubric") == FALSIFIER_RUBRIC]


def _holds_afterwards_header(raw: bytes) -> bool:
    """What the file HOLDS: its first line is the header the afterwards writer puts first (tools/decider/afterwards.py
    `write_lines`, after_stretch.py `write`): a JSON object with `header` true and `known_only_afterwards` true. A gzipped
    file is read through its gzip. Anything else (not gzip, not JSON, no such keys) is not taken for one; no guess."""
    try:
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(65536)
        first = json.loads(raw.split(b"\n", 1)[0].decode("utf-8"))
    except (OSError, EOFError, ValueError):
        return False
    return isinstance(first, dict) and first.get("header") is True and first.get("known_only_afterwards") is True


def _is_outcome_record(store: GraphStore, dirs: dict, repo: str, path: str, commit: str) -> bool:
    """What the input IS, whatever the check file says of it (plan 05 [9]: each input that is an outcome record is named in
    a release). It is one when (a) its repo and path are one of the records of ANY outcome release of the graph (any claim,
    any revision, any run), or (b) it lies under a root of after-the-fact files as the door names them (a folder
    `<mailbox>-afterwards`, a box folder `afterwards-<box>`, the file `afterwards_layers.json`: tools/decider/serve.py
    `afterwards_root_of`, line 416), or (c) it lies in a folder a trial kept, which holds the `trial-id` file the loop wrote
    (tools/ratchet/loop.py `TRIAL_ID_FILE`; in git at the input's commit). Nothing else is taken for one."""
    if any((x["repo"], x["path"]) == (repo, path) for t in store.nodes("Task") if t["attrs"].get("outcome_release")
           for x in t["attrs"]["records"]):
        return True
    try:
        if _holds_afterwards_header(defend._blob(dirs[repo], commit, path)):       # by what it holds, whatever its path is called
            return True
    except RuntimeError:
        pass
    parts = path.split("/")
    if parts[-1] == "afterwards_layers.json" or any(p.endswith("-afterwards") or p.startswith("afterwards-") for p in parts[:-1]):
        return True
    from tools.ratchet.loop import TRIAL_ID_FILE
    for i in range(len(parts) - 1, 0, -1):
        try:
            defend._blob(dirs[repo], commit, "/".join(parts[:i] + [TRIAL_ID_FILE]))
            return True
        except RuntimeError:
            continue
    return False


def _inputs(store: GraphStore, d: dict, dirs: dict, released: list[dict]) -> list[dict]:
    v = d.get("inputs")
    if not isinstance(v, list) or not v:
        raise schema.Refused("check file: inputs needs at least one entry")
    out = []
    for i, x in enumerate(v):
        w = f"inputs[{i}]"
        if not isinstance(x, dict):
            raise schema.Refused(f"{w}: not an object")
        defend._unknown(x, INPUT_KEYS, w)
        what, repo, path, ref = (defend._text(x, k, w) for k in ("what", "repo", "path", "commit"))
        if repo not in dirs:
            raise schema.Refused(f"{w}: repo {repo!r} has no local checkout")
        try:
            full = git(dirs[repo], "rev-parse", "--verify", ref + "^{commit}")
            raw = defend._blob(dirs[repo], full, path)
        except RuntimeError:
            raise schema.Refused(f"{w}: {repo}:{path} at {ref} is not in the checkout") from None
        rec = {"what": what, "repo": repo, "path": path, "commit": full, "sha256": hashlib.sha256(raw).hexdigest(),
               "bytes": len(raw)}
        if "outcome_record" in x:
            if not isinstance(x["outcome_record"], bool):
                raise schema.Refused(f"{w}: outcome_record must be true or false")
            rec["outcome_record"] = x["outcome_record"]
        if (rec.get("outcome_record") or _is_outcome_record(store, dirs, repo, path, full)) and not any((r["repo"], r["path"], r["commit"], r["sha256"]) ==
                                                 (rec["repo"], rec["path"], rec["commit"], rec["sha256"]) for r in released):
            raise schema.Refused(f"{w}: {repo}:{path} at {full} is an outcome record that is not named in a release of "
                                 "records to this run for this revision")
        out.append(rec)
    return out


def _observations(store: GraphStore, e: dict, wh: str, inputs: list[dict], dirs: dict, released: list[dict]) -> list[dict]:
    """One entry for each event or cell looked at, each its own. `seen` is true or false for THAT event; when seen, where
    (the input, the lines, the quoted words, read back from the file at its commit). Nothing is counted or summed here."""
    v = e.get("observations")
    if not isinstance(v, list) or not v:
        raise schema.Refused(f"{wh}: observations needs one entry for each event or cell looked at (at least one)")
    by_what = {i["what"]: i for i in inputs}
    out = []
    for k, o in enumerate(v):
        w = f"{wh}.observations[{k}]"
        if not isinstance(o, dict):
            raise schema.Refused(f"{w}: not an object")
        defend._unknown(o, OBS_KEYS, w)
        row = {"event": defend._text(o, "event", w)}
        d = store.node(row["event"])
        if d and d["type"] == "Decision" and any(str(d["attrs"].get("run")) in str(x.get("path")) for x in released):
            # the event IS a decision, as a node, of the run whose records were released to this check (ticket 09 [6]): its id is added
            row["decision"] = d["id"]
        if not isinstance(o.get("seen"), bool):
            raise schema.Refused(f"{w}: seen must be true or false (was the falsifier's observation seen in this event)")
        row["seen"] = o["seen"]
        if not o["seen"]:
            if "observed_at" in o:
                raise schema.Refused(f"{w}: observed_at is given only for an event where the observation was seen")
        else:
            at = o.get("observed_at")
            if not isinstance(at, dict):
                raise schema.Refused(f"{w}: observed_at (the input, the lines, the quoted words) is needed when seen is true")
            defend._unknown(at, AT_KEYS, f"{w}.observed_at")
            inp = by_what.get(defend._text(at, "input", f"{w}.observed_at"))
            if inp is None:
                raise schema.Refused(f"{w}.observed_at: input {at['input']!r} names no input of the check file")
            try:
                a, b = (int(x) for x in str(at.get("lines", "")).split("-"))
            except ValueError:
                raise schema.Refused(f"{w}.observed_at: lines is 'a-b' (the first and the last line of the quoted words)") from None
            quote = defend._text(at, "quote", f"{w}.observed_at")
            raw = defend._blob(dirs[inp["repo"]], inp["commit"], inp["path"])
            defend._check_quote(quote, defend._lines(raw), a, b, f"{w}.observed_at quote")
            row["observed_at"] = {"input": inp["what"], "repo": inp["repo"], "path": inp["path"], "commit": inp["commit"],
                                  "sha256": inp["sha256"], "line_start": a, "line_end": b, "quote": quote}
            if "statement" in at:
                row["observed_at"]["statement"] = defend._text(at, "statement", f"{w}.observed_at")
        out.append(row)
    return out


def check(store: GraphStore, claim_id: str, check_file, run: str, dirs: dict | None = None) -> dict:
    try:
        return _check(store, claim_id, check_file, run, dirs)
    except defend.NotRetained:
        raise
    except schema.Refused as e:
        defend._retain(store, "check", run, str(e), {"claim": claim_id, "check_file": defend._content_of(check_file)})
        raise


def _check(store: GraphStore, claim_id: str, check_file, run: str, dirs: dict | None) -> dict:
    c = defend._registered(store, claim_id)
    d = defend._load_json(check_file)
    defend._independent(store, claim_id, run)              # a reviewer, and not the run that registered or grounded the claim
    w = "check file"
    defend._unknown(d, FILE_KEYS, w)
    if not defend.challenges_of(store, claim_id):
        raise schema.Refused(f"claim: no independent challenge of {claim_id} is on record; a check is written after the challenge")
    mine = [r for r in outcome.releases_of(store, claim_id) if r["attrs"].get("run") == run]
    if not mine:
        raise schema.Refused(f"release: no release of outcome records to {run} for {claim_id} is on record; the check answers "
                             "the revision named in a release (`outcome release`)")
    revs = sorted({r["attrs"]["claim_revision"] for r in mine})
    if "claim_revision" in d:
        if d["claim_revision"] not in revs:
            raise schema.Refused(f"claim_revision: {d['claim_revision']!r} is not a revision released to {run} (released: {revs})")
        rev = d["claim_revision"]
    elif len(revs) > 1:
        raise schema.Refused(f"claim_revision: records of revisions {revs} were released to {run}; say which one the check answers")
    else:
        rev = revs[0]
    released = [x for r in mine if r["attrs"]["claim_revision"] == rev for x in r["attrs"]["records"]]
    if not any(e["attrs"].get("claim_revision") == rev for e in defend.challenges_of(store, claim_id)):
        raise schema.Refused(f"claim: no independent challenge of {claim_id} revision {rev} is on record; a check is "
                             "written after the challenge")
    falsifiers = _rev_line(store, claim_id, rev)["attrs"]["falsifiers"]
    marked = claim_id in research_home.kept(store)
    say = lambda words: research_home.KEPT_OUT if marked else words      # a marked claim's refusal quotes no falsifier words
    dirs = dirs or repo_dirs(store.data_root, None, None)
    inputs = _inputs(store, d, dirs, released)
    entries = d.get("checks")
    if not isinstance(entries, list) or not entries:
        raise schema.Refused(f"{w}: checks needs one entry for each falsifier")
    by_text = {}
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            raise schema.Refused(f"checks[{i}]: not an object")
        defend._unknown(e, ENTRY_KEYS, f"checks[{i}]")
        t = defend._text(e, "falsifier", f"checks[{i}]")
        if t in by_text:
            raise schema.Refused(f"checks[{i}]: the falsifier is entered twice: {say(t)}")
        by_text[t] = e
    want = [f["observation"] for f in falsifiers]
    if set(by_text) - set(want):
        raise schema.Refused(f"{w}: an entry names a falsifier that is not one of revision {rev}: "
                             f"{say(sorted(set(by_text) - set(want))[0])}")
    if set(want) - set(by_text):
        raise schema.Refused(f"{w}: no entry for the falsifier {say(repr(sorted(set(want) - set(by_text))[0]))}; one entry for "
                             "EACH falsifier of the revision")
    parsed = []
    for i, f in enumerate(falsifiers):
        e, wh = by_text[f["observation"]], f"checks[{want.index(f['observation'])}]"
        ct = defend._text(e, "check_type", wh)
        if ct not in CHECK_TYPES:
            raise schema.Refused(f"{wh}: check_type {ct!r} is not one of {CHECK_TYPES}")
        parsed.append({
            "falsifier": f["observation"], "falsifier_record": f["record"], "falsifier_index": i, "check_type": ct,
            "method": defend._text(e, "method", wh), "method_version": defend._text(e, "method_version", wh),
            "location": defend._text(e, "location", wh), "scope": defend._text(e, "scope", wh),
            "what_was_checked": defend._list_of_text(e, "what_was_checked", wh),
            "what_was_observed": defend._list_of_text(e, "what_was_observed", wh),
            "what_remains_open": defend._list_of_text(e, "what_remains_open", wh),
            "reproducibility": defend._text(e, "reproducibility", wh),
            "exceptions": defend._list_of_text(e, "exceptions", wh, at_least_one=False),
            "observations": _observations(store, e, wh, inputs, dirs, released)})
    defend._labels(d, w)
    raw = Path(check_file).read_bytes()
    fh = hashlib.sha256(raw).hexdigest()
    ih = sha([i["sha256"] for i in inputs], 16)
    nodes, edges, ids = [], [], []
    for p in parsed:
        eid = "eval:" + sha([claim_id, rev, FALSIFIER_RUBRIC, run, p["falsifier"], fh])
        attrs = {"rubric": FALSIFIER_RUBRIC, **{k: p[k] for k in (
                    "what_was_checked", "what_was_observed", "what_remains_open", "check_type", "method", "method_version",
                    "location", "scope", "reproducibility", "exceptions", "observations")},
                 "claim_revision": rev, "input_hash": ih, "inputs": inputs, "expected_observation": p["falsifier"],
                 "falsifier": p["falsifier"], "falsifier_record": p["falsifier_record"],
                 "falsifier_index": p["falsifier_index"], "reviewer": run, "check_file_sha256": fh}
        nodes.append({"id": eid, "type": "Evaluation", "attrs": attrs})
        edges += [link("EVALUATES", eid, claim_id), link("PRODUCED", run, eid)]
        ids.append(eid)
    res_links = []
    for eid, p in zip(ids, parsed):
        if p["check_type"] != "deterministic":      # a model-assisted check writes no link: its seen observations wait for a human reading
            continue
        for o in p["observations"]:
            if not o["seen"]:
                continue
            at = o["observed_at"]
            cid_ = "claim:counter-" + sha([claim_id, rev, eid, o["event"]])
            raw_ = defend._blob(dirs[at["repo"]], at["commit"], at["path"])
            sid, snode = defend._source_at(store, dirs, at["repo"], at["path"], at["commit"], raw_)
            if snode is not None and not any(n_["id"] == snode["id"] for n_ in nodes):
                nodes.append(snode)
            nodes.append({"id": cid_, "type": "Claim", "attrs": {
                "text": at.get("statement") or at["quote"], "statement_kind": "measurement", "inference": False,
                "source": sid, "line_start": at["line_start"], "line_end": at["line_end"], "quote": at["quote"],
                "source_commit": at["commit"], "source_sha256": at["sha256"], "counter_to": claim_id,
                "counter_to_revision": rev, "found_by": run, "found_in_event": o["event"], "check": eid}})
            lk = link("CONTRADICTS", cid_, claim_id, claim_revision=rev, check=eid, falsifier=p["falsifier"])
            edges += [link("SUPPORTS", sid, cid_, commit=at["commit"], sha256=at["sha256"]), link("PRODUCED", run, cid_), lk]
            res_links.append(lk["id"])
    res = store.write(nodes, edges, written_by=run)
    res["claim"], res["evaluations"], res["contradicts"] = claim_id, ids, res_links
    return res


def waiting(store: GraphStore) -> list[dict]:
    """The seen observations of MODEL-ASSISTED checks: each its own row, waiting for a human reading (no link is written)."""
    out = []
    for e in sorted((x for x in store.nodes("Evaluation") if x["attrs"].get("rubric") == FALSIFIER_RUBRIC), key=lambda n: n["id"]):
        a = e["attrs"]
        if a["check_type"] != "model-assisted":
            continue
        for o in a["observations"]:
            if o["seen"]:
                claim = next((x["dst"] for x in store.edges("EVALUATES") if x["src"] == e["id"]), None)
                out.append({"check": e["id"], "claim": claim, "claim_revision": a["claim_revision"],
                            "falsifier": a["falsifier"], "observation": o})
    return out


def unchecked(store: GraphStore) -> list[str]:
    out = []
    kept_out = research_home.kept(store)                                          # a marked claim is named by its id and its words are not given
    for c in sorted(store.nodes("Claim"), key=lambda n: n["id"]):
        if c["attrs"].get("registration") != defend.REGISTRATION:
            continue
        done = {(e["attrs"]["claim_revision"], e["attrs"]["falsifier"]) for e in checks_of(store, c["id"])}
        for i, f in enumerate(c["attrs"]["falsifiers"]):
            if (c["rev"], f["observation"]) not in done:
                words = research_home.KEPT_OUT if c["id"] in kept_out else f['observation']
                out.append(f"{c['id']}  revision {c['rev']}  falsifier {i}: {words}")
    return out


def withdraw_link(store: GraphStore, edge_id: str, reason: str | None, run: str | None) -> dict:
    """Take one link back (the store's withdraw_edge): the reason and the run are kept on the new line, the link's earlier
    line stays. A refusal is kept as a Task."""
    try:
        why = (reason or "").strip()
        if not why:
            raise schema.Refused("reason: a link is taken back with a reason (--reason), which is kept")
        defend._agent_run(store, run)
        lines = store.history(edge_id) if edge_id else []
        if not lines:
            raise schema.Refused(f"edge: {edge_id!r} is not a link of the graph")
        if lines[-1]["attrs"].get("withdrawn"):
            raise schema.Refused(f"edge: {edge_id} is already withdrawn (reason kept: {lines[-1]['attrs'].get('withdrawn_reason')})")
        res = store.withdraw_edge(edge_id, reason=why, written_by=run)
        res["edge"] = edge_id
        return res
    except defend.NotRetained:
        raise
    except schema.Refused as e:
        defend._retain(store, "withdraw-link", run, str(e), {"edge": edge_id, "reason_given": reason})
        raise


# ---- ticket 06: open conflicts and where each registered claim stands ----------------------------------------------
CONFLICTS_CMD = "python3 -m tools.kgraph.defend conflicts"


def _short(t, n=None) -> str:
    """The text on one line, whole (white space made one space). `n` is accepted and ignored: no text is cut to a length."""
    return " ".join(str(t).split())


def conflicts_lines(store: GraphStore) -> list[str]:
    """Every open conflict, each its own line: first each live CONTRADICTS link, then each seen observation of a
    model-assisted check that waits for a human reading. Nothing is counted into one figure."""
    out = []
    kept_out = research_home.kept(store)                                          # a marked claim is named by its id and its words are not given
    for e in sorted(store.edges("CONTRADICTS"), key=lambda x: x["id"]):
        src = store.node(e["src"])
        a = e["attrs"]
        said = f'"{_short(src["attrs"].get("text"))}"' if src and src["type"] == "Claim" else "(not a claim of this graph)"
        if e["src"] in kept_out:
            said = f"({research_home.KEPT_OUT})"
        falsifier = research_home.KEPT_OUT if e["dst"] in kept_out else f"'{_short(a.get('falsifier'), 80)}'"
        extra = f" at revision {a['claim_revision']}, check {a['check']}, falsifier {falsifier}" if "check" in a else ""
        out.append(f"- {e['src']} contradicts {e['dst']}{extra}: {said} (link {e['id']})")
    for x in waiting(store):
        o = x["observation"]
        seen = (research_home.KEPT_OUT if x["claim"] in kept_out
                else f"event {_short(o['event'], 80)}: '{_short(o['observed_at']['quote'])}'")
        out.append(f"- waiting for a human reading: check {x['check']} on {x['claim']} revision {x['claim_revision']}, "
                   f"{seen} (a model-assisted check writes no link)")
    return out


def open_conflicts_lines(store: GraphStore, budget_tokens: int | None = None) -> list[str]:
    """Every open conflict, each its own line. No budget cuts it (`budget_tokens` is accepted and ignored: Greg, 2026-12-01, "Limits should be
    lifted if it cuts off messages or drops data")."""
    lines = conflicts_lines(store)
    out = ["", "OPEN CONFLICTS:"]
    if not lines:
        return out + ["- No open conflict is on record."]
    return out + lines


def place(store: GraphStore, c: dict) -> str:
    """Where one registered claim (at its current revision) stands, in plain words."""
    rev = c["rev"]
    if not any(e["attrs"].get("claim_revision") == rev for e in defend.challenges_of(store, c["id"])):
        return "registered and not yet challenged"
    mine = [e for e in checks_of(store, c["id"]) if e["attrs"]["claim_revision"] == rev]
    if not mine:
        return "challenged and not yet checked after a trial"
    left = len(c["attrs"]["falsifiers"]) - len({e["attrs"]["falsifier"] for e in mine})
    return (f"checked, with {len(mine)} check{'s' if len(mine) != 1 else ''} on record"
            + (f" ({left} falsifier{'s' if left != 1 else ''} with no check yet)" if left > 0 else ""))


def registered_lines(store: GraphStore) -> list[str]:
    out = ["", "REGISTERED CLAIMS (where each stands in the process, a plain statement, no grade):"]
    cs = [c for c in sorted(store.nodes("Claim"), key=lambda n: n["id"]) if c["attrs"].get("registration") == defend.REGISTRATION]
    kept_out = research_home.kept(store)
    for c in cs:
        d = newest_disposition(store, c["id"])
        hidden = c["id"] in kept_out
        out.append(f"- {c['id']} revision {c['rev']}: {research_home.KEPT_OUT if hidden else _short(c['attrs']['exact_claim'])}: {place(store, c)}"
                   + (f"; newest disposition: {'confidence ' + repr(d['attrs']['confidence']) if d['attrs']['confidence'] else 'no confidence given'}, "
                      + ("" if hidden else f"his words '{_short(d['attrs']['quote'], 80)}' ")
                      + f"({d['attrs']['path'].rsplit('/', 1)[-1]} lines "
                      f"{d['attrs']['line_start']}-{d['attrs']['line_end']}, recorded by {d['attrs']['reviewer']})" if d else ""))
    return out + ([] if cs else ["- No claim is registered."])


# ---- [19] [20] [21]: a human-reviewed disposition ------------------------------------------------------------------
DISPOSITION_RUBRIC = ("human-reviewed disposition v1: a person's own words on one claim, quoted by code from the file in git "
                      "where they are recorded, with the confidence he gave if he gave one; it names the challenges and the "
                      "checks on record at that moment; it writes no new revision and moves nothing")


def dispositions_of(store: GraphStore, claim_id: str) -> list[dict]:
    """The dispositions on record for a claim, in the links' own order (the links are read once: `defend.evaluations_on`)."""
    return [e for e in defend.evaluations_on(store, claim_id) if e["attrs"].get("rubric") == DISPOSITION_RUBRIC]


def newest_disposition(store: GraphStore, claim_id: str) -> dict | None:
    ds = dispositions_of(store, claim_id)
    return max(ds, key=lambda e: (store.history(e["id"])[-1]["written_at"], e["id"])) if ds else None


def disposition(store: GraphStore, claim_id: str, source: str | None, lines: str | None, confidence: str | None,
                run: str | None, dirs: dict | None = None) -> dict:
    try:
        return _disposition(store, claim_id, source, lines, confidence, run, dirs)
    except defend.NotRetained:
        raise
    except schema.Refused as e:
        defend._retain(store, "disposition", run, str(e), {"claim": claim_id, "source_spec": source, "lines": lines,
                                                           "confidence": confidence})
        raise


def _disposition(store, claim_id, source, lines, confidence, run, dirs) -> dict:
    c = defend._registered(store, claim_id)
    defend._agent_run(store, run)
    rev = c["rev"]
    chs = [e for e in defend.challenges_of(store, claim_id) if e["attrs"]["claim_revision"] == rev]
    if not chs:
        raise schema.Refused(f"claim: {claim_id} revision {rev} has not been contested; a disposition is recorded after "
                             "an independent challenge and the checks")
    done = {e["attrs"]["falsifier"] for e in checks_of(store, claim_id) if e["attrs"]["claim_revision"] == rev}
    open_ = [f["observation"] for f in c["attrs"]["falsifiers"] if f["observation"] not in done]
    if open_:
        first = research_home.KEPT_OUT if claim_id in research_home.kept(store) else repr(open_[0])
        raise schema.Refused(f"claim: {len(open_)} falsifier(s) of {claim_id} revision {rev} have no check yet (first: "
                             f"{first}); `defend unchecked` lists them")
    repo, path, ref = outcome._parse(source or "")
    dirs = dirs or repo_dirs(store.data_root, None, None)
    if repo not in dirs:
        raise schema.Refused(f"source: repo {repo!r} has no local checkout")
    try:
        a, b = (int(x) for x in str(lines).split("-"))
    except ValueError:
        raise schema.Refused("lines: --lines is 'a-b' (the first and the last line of his words)") from None
    try:
        full = git(dirs[repo], "rev-parse", "--verify", ref + "^{commit}")
        raw = defend._blob(dirs[repo], full, path)
    except RuntimeError:
        raise schema.Refused(f"source: {repo}:{path} at {ref} is not in the checkout") from None
    ls = defend._lines(raw)
    if not (1 <= a <= b <= len(ls)):
        raise schema.Refused(f"lines: {a}-{b} is not within the {len(ls)} lines of {path}")
    quote = "\n".join(ls[a - 1:b])
    conf = None
    if confidence is not None:
        conf = confidence.strip()
        if not conf or conf not in quote:
            raise schema.Refused("confidence: the confidence recorded is the one he gave, and it must stand in the quoted "
                                 f"lines {a}-{b}; {confidence!r} does not")
    defend._labels({"confidence": conf}, "disposition")
    eid = "eval:" + sha([claim_id, rev, DISPOSITION_RUBRIC, repo, path, full, a, b, conf, run])
    opens = [x for e in chs + checks_of(store, claim_id) for x in e["attrs"]["what_remains_open"]]
    attrs = {"rubric": DISPOSITION_RUBRIC, "check_type": "human-reviewed disposition", "claim_revision": rev,
             "what_was_checked": [f"his words at {repo}:{path} lines {a}-{b} (commit {full}), read by code from git"],
             "what_was_observed": ["the words are in the `quote` field, as the file holds them"],
             "what_remains_open": opens, "quote": quote, "confidence": conf, "repo": repo, "path": path, "commit": full,
             "sha256": hashlib.sha256(raw).hexdigest(), "line_start": a, "line_end": b, "reviewer": run,
             "challenges": sorted(e["id"] for e in chs),
             "checks": sorted(e["id"] for e in checks_of(store, claim_id) if e["attrs"]["claim_revision"] == rev),
             "method": "tools.kgraph.verify disposition", "method_version": code_stamp("tools.kgraph.verify"),
             "location": f"{repo}:{path}", "scope": c["attrs"]["scope"], "input_hash": c["content_sha"],
             "expected_observation": "none: a disposition records a person's words and is no check",
             "reproducibility": f"git show {full}:{path}, lines {a}-{b}", "exceptions": []}
    res = store.write([{"id": eid, "type": "Evaluation", "attrs": attrs}],
                      [link("EVALUATES", eid, claim_id), link("PRODUCED", run, eid)], written_by=run)
    res["claim"], res["evaluation"] = claim_id, eid
    return res
