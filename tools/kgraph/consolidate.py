"""Consolidation as a standing step of every read (ticket 46): find where a later claim stands over an earlier one.

Three verbs; none calls a model.
  brief   --read run:00NN --out FILE [--wide]
                                       the candidate pairs for the claims that read added, and ONLY those (not the
                                       whole graph again): each of its claims against every EARLIER claim it shares
                                       something specific with (THE RULE, below), not already under a later-over-
                                       earlier link with it. None is ranked or cut for size. The pairs the present
                                       rule (--wide: any shared named thing) proposes and this rule leaves out are
                                       COUNTED at the brief's foot by the reason each was left out; --wide writes
                                       the present rule's whole list.
  apply   --read run:00NN --pairs FILE --run run:00MM
                                       each pair of the reader's answer through resolve.supersede as it stands (its
                                       own link, its reason, its run: the pair's own `"run"` when it carries one (it must be an AgentRun
                                       of the graph, or the whole file is refused), else --run; the Task names every run with its
                                       returned/applied/refused/already-standing counts); a pair supersede refuses is printed with the
                                       refusal and kept in the count; then ONE Task node says this read has been
                                       through the step. An empty answer is a real answer: the reader found none.
  status                               from the graph itself, for each read (each run some claim names in
                                       `extracted_by`): has it its Task, and how many claims it added.

THE RULE (narrowed 2026-11-29, ticket 46, Greg: "Narrow the rule first, then run it"). A pair of a claim and an
earlier claim is proposed when EITHER (a) they share a named thing (an Entity, merges followed) that at most
SPECIFIC_MAX = 19 claims of the graph name, OR (b) their texts share at least WORD_MIN = 2 uncommon words (words of 4
letters or more, not in STOP, each used by at most WORD_MAX = 10 claims of the graph). Why: measured on a scratch copy of
the real graph, over the 15 reads (2694 claims), with the 32 links of the hand pass of 2026-11-24 (SUPERSEDES.jsonl) set
aside as the known real pairs. The present rule (any shared named thing) proposes 16679 pairs and reaches 22 of the 32.
Reaching those same 22 takes a shared named thing named by at most 19 claims (the 22 share things named by 2 to 19
claims): 9712 pairs; named by at most 5, 10 claims: 1463, 4150 pairs reaching 5, 9; at most 20: 9865 pairs, 22. Two
shared named things alone: 1062 pairs, 4; not the same document alone: 11204 pairs, 11. 19 is the smallest figure that
keeps all 22; it is fitted to those 32 links and is a figure to move when more real links exist. Adding (b) reaches one
more of the other 10 (23 of 32) for 499 more pairs: 10211 pairs in all; a looser word rule floods (two words used by at most 40
claims: 14805 pairs for 25 of 32). Nine of the 32 are NOT reached: each pair shares no named thing and fewer than
two uncommon words (the ids and why are in the check file). A claim left with no candidate pair under the rule goes through
the step all the same: `apply` says "no candidate" on its Task for each such claim.

Nothing is deleted; a link is taken back with `python3 -m tools.kgraph.resolve undo`. The date of a claim is
resolve._when's: `said_on`, else the 8-digit date in the source FILE's name (never its folder's). A pair on the same
date, and a pair with a claim that has no date, cannot be put in order by the date: each is listed in its own section, not cut
(supersede itself refuses only a later date set under an earlier one)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from . import resolve, schema
from .extract import repo_dirs
from .sources import code_stamp, link
from .store import GraphStore, sha

TASK_PREFIX = "task:consolidated:"
SPECIFIC_MAX = 19      # a shared named thing counts when at most this many claims of the graph name it
WORD_MIN, WORD_MAX = 2, 10   # or: this many shared words, each used by at most WORD_MAX claims of the graph
STOP = frozenset("""the a an of to in and or is are was were be been it its that this for on with as by at from not no has have had
will would can could than then so but if which who what when where there their his her they he she we you do does did also into out up
over under more most such only any all each other said says say one two now still must may might should shall about after before
because between both down during few how just like made make many much new own same some these those through very""".split())
LEFT_OUT = "every named thing they share is named by more than %d claims, and they share fewer than %d uncommon words" % (SPECIFIC_MAX, WORD_MIN)

BRIEF = """You are the CONSOLIDATOR of DavisAI Markets (agent run {run}). {n_claims} claims were added to the graph by one read ({read}).
Below, each of those claims (the LATER side) is set against the EARLIER claims that mention the same thing. A new session
starting from the graph is misled when an old claim stands beside a later one with nothing to say which stands.

YOUR ONE JOB: find pairs where the LATER claim says something about the SAME subject that makes the EARLIER claim no longer
the state of things. Return them so the earlier one can be marked "a later claim says otherwise". Nothing is deleted: the
earlier claim stays on record, and every link can be taken back.

A pair qualifies ONLY when all of these hold:
1. Both claims are about the same subject (the same thing AND the same question about it: where it is, whether it is built,
   who decides it, what its value is, whether it needs a go).
2. They cannot both be the present state: the later one changes, settles, overturns or completes what the earlier one says.
   Examples: "X is not built" then later "X is built"; "the figure is not decided" then later "Greg decided the figure is Y";
   "the work is on branch A" then later "the work is on branch B"; "waits for Greg's go" then later "Greg gave his go"; an open
   question then later its answer.
3. The later claim's date is the same day or later. On the same day, the later one is the one from the later handoff (letters
   run U, V, W, X, Y, Z, AA) or, in ROOT_GAMEPLAN_DECISIONS.md, the higher line number. Where a claim shows "undated" no date
   says which is later: judge from the words and the file, and leave the pair out if you cannot tell.
NOT a pair: two claims that say the same thing (a restatement); two claims that are both true at once; a rule and a later use of
the rule; anything you are not sure about. When in doubt, leave it out: a wrong pair hides a true claim. An empty list is a real
answer: it says you read every pair and found none.

Return JSON only, no words around it: {{"pairs": [{{"new": "<claim id of the later claim>", "old": "<claim id of the earlier claim>", "why": "<one plain sentence: what the later claim says that the earlier one no longer holds>"}}, ...]}}
Use the claim ids exactly as printed (they start with claim:). Work through every pair to the last one.

Each claim line is: claim id | date | file:line | kind | said by | the claim.
A pair marked "order not settled by date: the reader says which is later, from the words" has two claims of this same read; it is listed ONCE. Say which of the two is later and return that one direction only: never both.
{n_pairs} pairs ({n_earlier} where the earlier claim has an earlier date, {n_same} where both have the same date, {n_lower} of one file and one date where the read's claim stands at the LOWER line (in one file the higher line is the later: such a pair is listed under its own heading, never as "later"/"earlier" by the read's side), {n_undated} where a claim has no date, {n_order} listed once with the order not settled by date), {n_with} of the {n_claims} claims have at least one.
"""


def _mentions(store: GraphStore) -> dict:
    """claim -> the entries it mentions, each followed through the merges that stand (resolve's own rule)."""
    by, seen_to = resolve._standing_merges(store), {}

    def canon(x):
        if x not in seen_to:
            cur, seen = x, set()
            while cur in by and cur not in seen:
                seen.add(cur)
                cur = by[cur][0]["dst"]
            seen_to[x] = cur
        return seen_to[x]
    out: dict[str, set] = {}
    for e in store.edges("MENTIONS"):
        out.setdefault(e["src"], set()).add(canon(e["dst"]))
    return out


def reads_of(store: GraphStore) -> dict:
    """read run -> the ids of the claims whose `extracted_by` names it."""
    out: dict = {}
    for n in store.nodes("Claim"):
        out.setdefault(n["attrs"].get("extracted_by"), []).append(n["id"])
    return out


def _words(store: GraphStore) -> tuple[dict, dict]:
    """claim -> its words (4 letters or more, not in STOP); word -> the claims using it (kept for the uncommon words only)."""
    w, df = {}, Counter()
    for n in store.nodes("Claim"):
        ws = {x for x in re.findall(r"[a-z0-9_]{4,}", (n["attrs"].get("text") or "").lower()) if x not in STOP}
        w[n["id"]] = ws
        df.update(ws)
    by_word: dict[str, list] = {}
    for c, ws in w.items():
        for x in ws:
            if df[x] <= WORD_MAX:
                by_word.setdefault(x, []).append(c)
    return w, by_word


def candidates(store: GraphStore, read: str, wide: bool = False, ignore_edges=frozenset()) -> tuple[list[str], list[tuple]]:
    """(the claims the read added, [(later id, earlier id, shared entity ids, "earlier" | "same" | "undated" | "order", shared words)]).
    `wide` is the present rule: any shared named thing, nothing else (the old list, whole). Otherwise THE RULE of the docstring.
    `ignore_edges`: SUPERSEDES links (by id) not counted as standing: the links the earlier parts of this read's answer made, so
    the list stays the one the brief was cut from."""
    added = sorted(reads_of(store).get(read, []))
    ment = _mentions(store)
    linked = set()
    for e in store.edges("SUPERSEDES"):
        if e["id"] not in ignore_edges:
            linked |= {(e["src"], e["dst"]), (e["dst"], e["src"])}
    day = {n["id"]: resolve._when(store, n, None)[0] for n in store.nodes("Claim")}
    place = {n["id"]: (n["attrs"].get("source"), n["attrs"].get("line_start")) for n in store.nodes("Claim")}
    by_entity: dict[str, list[str]] = {}
    for cid, ents in ment.items():
        for en in ents:
            by_entity.setdefault(en, []).append(cid)
    words, by_word = ({}, {}) if wide else _words(store)
    pairs = []
    for cid in added:
        shared: dict[str, set] = {}
        for en in ment.get(cid, ()):
            if not wide and len(by_entity[en]) > SPECIFIC_MAX:
                continue                                      # named by too many claims to say two claims are of one subject
            for other in by_entity.get(en, ()):
                if other != cid and other in day:
                    shared.setdefault(other, set()).add(en)
        shared_words: dict[str, set] = {}
        if not wide:
            for w in words.get(cid, ()):
                for other in by_word.get(w, ()):
                    if other != cid and other in day:
                        shared_words.setdefault(other, set()).add(w)
        keep = set(shared) | {o for o, ws in shared_words.items() if len(ws) >= WORD_MIN}
        for other in sorted(keep, key=lambda o: (day[o] or "~", o)):
            if (cid, other) in linked:
                continue
            if day[cid] and day[other]:
                if day[other] > day[cid]:
                    continue                                  # a claim dated later is not an earlier claim
                kind = "earlier" if day[other] < day[cid] else "same"
                if kind == "same" and place[cid][0] and place[cid][0] == place[other][0] and isinstance(place[cid][1], int) \
                        and isinstance(place[other][1], int) and place[other][1] > place[cid][1]:
                    kind = "lower"                            # one file, one date: the higher line is the later, and it is not this read's claim
            else:
                kind = "undated"                              # no date says which is later: listed, not cut
            ws = shared_words.get(other, set())
            pairs.append((cid, other, sorted(shared.get(other, ())), kind, sorted(ws) if len(ws) >= WORD_MIN else []))
    # Two claims of the SAME read that are candidates for each other are one pair, listed once (the lower id first): no date
    # says which is later, the reader does, from the words. A pair and its reverse are never both applied (resolve.supersede).
    have = {(p[0], p[1]) for p in pairs}
    once = []
    for p in pairs:
        if (p[1], p[0]) in have:
            if p[0] > p[1]:
                continue
            p = (p[0], p[1], p[2], "order", p[4])
        once.append(p)
    return added, once


def left_out(store: GraphStore, read: str, ignore_edges=frozenset()) -> dict:
    """What the narrowed rule does with the present rule's list: kept, left out (by the reason, and by kind), and the pairs only the
    word rule adds. wide = kept + left out, always."""
    _, wide = candidates(store, read, wide=True, ignore_edges=ignore_edges)
    _, narrow = candidates(store, read, ignore_edges=ignore_edges)
    key = lambda p: frozenset((p[0], p[1]))
    wk, nk = {key(p): p for p in wide}, {key(p) for p in narrow}
    out = [p for p in wide if key(p) not in nk]
    return {"wide": len(wide), "kept": len(wide) - len(out), "left_out": len(out),
            "reasons": {LEFT_OUT: dict(Counter(p[3] for p in out))},
            "only_the_word_rule": sum(1 for p in narrow if key(p) not in wk)}


def _line(store: GraphStore, cid: str) -> str:
    n = store.node(cid)
    a = n["attrs"]
    day = resolve._when(store, n, None)[0] or "undated"
    src = (a.get("source") or "").rsplit("/", 1)[-1]
    return (f"{cid} | {day} | {src}:{a.get('line_start', '?')} | {a.get('statement_kind', '-')} | "
            f"said by {a.get('said_by') or '-'} | {a.get('text', '')}")


SECTIONS = (("earlier", "PAIRS WHERE THE EARLIER CLAIM HAS AN EARLIER DATE"),
            ("same", "PAIRS WHERE BOTH CLAIMS HAVE THE SAME DATE (the later handoff letter, or the higher line of the decisions file, is the later)"),
            ("lower", "PAIRS OF ONE FILE AND ONE DATE WHERE THE READ'S CLAIM STANDS AT THE LOWER LINE (the higher line is the later one: the read's claim is not later by line; the reader says from the words)"),
            ("undated", "PAIRS WHERE A CLAIM HAS NO DATE"),
            ("order", "PAIRS OF TWO CLAIMS OF THIS READ, ORDER NOT SETTLED BY DATE (listed once: the reader says which is later, from the words)"))


def _blocks(store: GraphStore, pairs: list) -> list[tuple[str, tuple, str]]:
    """(section kind, the pair, its text) for every pair, in the order of the brief; a pair's number counts within its section."""
    out = []
    for kind, _ in SECTIONS:
        for i, p in enumerate(p for p in pairs if p[3] == kind):
            new, old, ents, _, ws = p
            names = "; ".join(f"{store.node(e)['attrs'].get('name', e)} [{e}]" for e in ents)
            if ws:
                names += ("; " if names else "") + "shared uncommon words: " + ", ".join(ws)
            if kind == "order":
                t = (f"### pair {i + 1}\norder not settled by date: the reader says which is later, from the words\n"
                     f"one: {_line(store, new)}\nother: {_line(store, old)}\nshared: {names}\n")
            elif kind == "lower":
                t = (f"### pair {i + 1}\none file, one date: the other claim stands at the HIGHER line (the later by line); the reader says from the words; \"one\" is this read's claim\n"
                     f"one: {_line(store, new)}\nother: {_line(store, old)}\nshared: {names}\n")
            else:
                t = f"### pair {i + 1}\nlater: {_line(store, new)}\nearlier: {_line(store, old)}\nshared: {names}\n"
            out.append((kind, p, t))
    return out


def _head(read: str, run_hint: str, added: list, pairs: list) -> tuple[str, dict]:
    n = {k: sum(1 for p in pairs if p[3] == k) for k in ("earlier", "same", "lower", "undated", "order")}
    stats = {"claims_added": len(added), "claims_with_a_candidate": len({p[0] for p in pairs}), "pairs": len(pairs), **n}
    text = BRIEF.format(run=run_hint or "run:????", read=read, n_claims=len(added), n_pairs=len(pairs), n_earlier=n["earlier"],
                        n_same=n["same"], n_lower=n["lower"], n_undated=n["undated"], n_order=n["order"], n_with=stats["claims_with_a_candidate"])
    return text, stats


def _foot(store: GraphStore, read: str, stats: dict, ignore_edges=frozenset()) -> str:
    lo = left_out(store, read, ignore_edges)
    stats["left_out"] = lo
    by = "; ".join(f"{k} {v}" for k, v in sorted(next(iter(lo["reasons"].values())).items())) or "none"
    return (f"\n\n## LEFT OUT BY THE NARROWED RULE (not shown above; `brief --wide` lists them)\n"
            f"The present rule (any shared named thing) proposes {lo['wide']} pairs for this read: {lo['kept']} are in this brief, "
            f"{lo['left_out']} are left out.\n"
            f"left out because {next(iter(lo['reasons']))}: {lo['left_out']} ({by}).\n"
            f"{lo['only_the_word_rule']} pairs above are here only because of the uncommon-words rule.\n")


def brief(store: GraphStore, read: str, run_hint: str = "", wide: bool = False) -> tuple[str, dict]:
    added, pairs = candidates(store, read, wide=wide)
    if not added:
        raise schema.Refused(f"no claim of the graph names {read} in extracted_by")
    text, stats = _head(read, run_hint, added, pairs)
    blocks = _blocks(store, pairs)
    body = []
    for kind, title in SECTIONS:
        body.append(f"\n## {title}\n")
        body.extend(t for k, _, t in blocks if k == kind)
    foot = "" if wide else _foot(store, read, stats)
    return text + "\n".join(body) + foot, stats


PART_LINE = ("\nTHIS IS PART {i:03d} OF {k:03d} of the brief of {read}: it holds {m} of the brief's {n} pairs below, and every pair of the "
             "whole brief is in exactly one part. Judge the pairs below, and return the JSON for these pairs only.\n")
PART_SLACK = 64        # bytes kept for the digits of the part line


def brief_parts(store: GraphStore, read: str, max_bytes: int, run_hint: str = "", ignore_edges=frozenset()) -> tuple[list[str], list[list[tuple]], dict]:
    """The brief of `read` (the rule in force) as numbered parts of at most `max_bytes` bytes: each with the brief's own head, then
    whole pairs only, every pair in exactly one part, in the brief's order (a pair that does not fit in a part by itself is a part alone).
    Returns (the text of each part, the pairs of each part, the brief's stats)."""
    added, pairs = candidates(store, read, ignore_edges=ignore_edges)
    if not added:
        raise schema.Refused(f"no claim of the graph names {read} in extracted_by")
    head, stats = _head(read, run_hint, added, pairs)
    foot = _foot(store, read, stats, ignore_edges)
    base = len((head + PART_LINE.format(i=0, k=0, read=read, m=len(pairs), n=len(pairs)) + foot).encode()) + PART_SLACK
    if max_bytes <= base:
        raise schema.Refused(f"--max-bytes {max_bytes} is not more than the brief's own head ({base} bytes): no pair would fit in a part")
    titles = dict(SECTIONS)
    groups, cur, size, seen = [], [], base, set()
    for kind, p, t in _blocks(store, pairs):
        add = len(t.encode()) + 1 + (0 if kind in seen else len(titles[kind].encode()) + 5)
        if cur and size + add > max_bytes:
            groups.append(cur)
            cur, size, seen = [], base, set()
            add = len(t.encode()) + 1 + len(titles[kind].encode()) + 5
        cur.append((kind, p, t))
        seen.add(kind)
        size += add
    if cur:
        groups.append(cur)
    k, texts = len(groups), []
    for i, g in enumerate(groups, 1):
        body = []
        for kind, title in SECTIONS:
            mine = [t for kk, _, t in g if kk == kind]
            if mine:
                body.append(f"\n## {title}\n")
                body.extend(mine)
        text = head + PART_LINE.format(i=i, k=k, read=read, m=len(g), n=len(pairs)) + "\n".join(body) + foot
        texts.append(text)
    return texts, [[p for _, p, _ in g] for g in groups], stats


def task_id(read: str) -> str:
    return TASK_PREFIX + sha([read])


def _apply_pairs(store: GraphStore, own: set, read: str, pairs: list, run: str, dirs, allowed=None, part=None):
    """Each pair of an answer through resolve.supersede. (applied, refused, per_run). `allowed`: the pairs (either way round)
    this answer may carry; another pair is refused, printed and counted, never applied."""
    # A pair may carry the run that judged it ("run"): the link is made by THAT run. It must be an AgentRun of the graph, as `run`
    # must; one that is not refuses the whole file before any pair is applied.
    for p in pairs:
        r = p.get("run") if isinstance(p, dict) else None
        if r is not None:
            m = store.node(r) if isinstance(r, str) else None
            if not (isinstance(r, str) and (r.startswith("code:") or (m and m["type"] == "AgentRun"))):
                raise schema.Refused(f"the pair {p.get('new')} over {p.get('old')} names the run {r!r}, which is not an AgentRun of the graph: "
                                     "record the run first; nothing of the file was applied")
    applied, refused = [], []
    standing = {(e["src"], e["dst"]) for e in store.edges("SUPERSEDES")}
    per_run: dict[str, dict] = {}
    for p in pairs:
        who = p["run"] if isinstance(p, dict) and p.get("run") is not None else run
        t = per_run.setdefault(who, {"returned": 0, "applied": 0, "refused": 0, "already_standing": 0})
        t["returned"] += 1
        try:
            if not isinstance(p, dict) or p.get("new") not in own:
                made_by = (store.node(p.get("new")) or {}).get("attrs", {}).get("extracted_by") if isinstance(p, dict) else None
                raise schema.Refused(f"the later claim {p.get('new') if isinstance(p, dict) else p!r} is not one of the claims of {read} "
                                     f"(its extracted_by is {made_by}): apply takes only the pairs whose later claim the read added")
            if allowed is not None and frozenset((p["new"], p.get("old"))) not in allowed:
                raise schema.Refused(f"the pair {p['new']} over {p.get('old')} is not a pair of part {part} of the brief of {read}")
            if (p["new"], p.get("old")) in standing:
                t["already_standing"] += 1
                continue                                      # counted, not written again
            applied.append({"new": p["new"], "old": p["old"], "run": who,
                            "edge": resolve.supersede(store, p["new"], p["old"], p.get("why", ""), who, dirs, kind=p.get("kind"))})
            standing.add((p["new"], p["old"]))
            t["applied"] += 1
        except (schema.Refused, KeyError, TypeError) as e:
            t["refused"] += 1
            refused.append({"new": p.get("new") if isinstance(p, dict) else None, "old": p.get("old") if isinstance(p, dict) else None,
                            "run": who, "refusal": str(e)})
    return applied, refused, per_run


def _through_the_step(store: GraphStore, read: str, run: str, added: list, no_candidate: list, n_cands: int,
                      applied: list, refused: list, per_run: dict, extra: dict | None = None) -> dict:
    """The ONE Task that says a read has been through the step, and the result printed."""
    tid = task_id(read)
    runs_text = "; ".join(f"{r}: {t['returned']} returned, {t['applied']} applied, {t['refused']} refused, {t['already_standing']} already standing"
                          for r, t in sorted(per_run.items())) or "no pairs returned"
    task = {"id": tid, "type": "Task", "attrs": {
        "text": (f"The claims of {read} have been through the consolidation step: {n_cands} candidate pairs in its brief, "
                 f"{len(applied)} pairs applied, {len(refused)} refused, applied by {run}; the runs that judged pairs of it: {runs_text}. "
                 f"{len(no_candidate)} of its claims had no candidate "
                 "pair under the rule (no candidate): they went through the step with nothing to read."),
        "state": "done", "read": read, "applied_by": run, "claims": len(added), "claim_ids": sorted(added), "candidate_pairs": n_cands,
        "pairs_applied": len(applied), "pairs_refused": len(refused), "refused": refused, "runs": per_run,
        "no_candidate": no_candidate, **(extra or {})}}
    edges = [link("PRODUCED", r, tid) for r in sorted({run, *per_run}) if r.startswith("run:")]
    store.write([task], edges, written_by=run if run.startswith("run:") else code_stamp("tools.kgraph.consolidate"))
    return {"read": read, "run": run, "candidate_pairs": n_cands, "applied": [a["edge"] for a in applied],
            "applied_pairs": applied, "refused": refused, "task": tid, "no_candidate": len(no_candidate)}


def _check_run(store: GraphStore, run: str) -> None:
    maker = store.node(run)
    if not (run.startswith("code:") or (maker and maker["type"] == "AgentRun")):
        raise schema.Refused(f"{run} is not an AgentRun of the graph: record the run first")


def apply(store: GraphStore, read: str, pairs: list, run: str, dirs: dict | None = None) -> dict:
    added, cands = candidates(store, read)       # counted BEFORE anything is applied
    with_pair = {p[0] for p in cands} | {p[1] for p in cands if p[3] == "order"}
    no_candidate = sorted(c for c in added if c not in with_pair)
    if not added:
        raise schema.Refused(f"no claim of the graph names {read} in extracted_by")
    _check_run(store, run)
    tid = task_id(read)
    if store.node(tid):
        raise schema.Refused(f"{read} has already been through the step ({tid}); take a link back with "
                             "`resolve undo` rather than applying a second answer")
    if part_tasks(store, read):
        raise schema.Refused(f"parts of the brief of {read} have been answered: answer the rest with --cut and --part, "
                             "not with a whole-brief --pairs")
    applied, refused, per_run = _apply_pairs(store, set(added), read, pairs, run, dirs)
    return _through_the_step(store, read, run, added, no_candidate, len(cands), applied, refused, per_run)


PART_TASK_PREFIX = "task:consolidated-part:"


def part_tasks(store: GraphStore, read: str) -> dict:
    """part number -> the Task that holds that part's answer."""
    return {n["attrs"]["part"]: n for n in store.nodes("Task")
            if n["id"].startswith(PART_TASK_PREFIX) and n["attrs"].get("read") == read}


def make_cut(read: str, max_bytes: int, added: list, groups: list[list[tuple]]) -> dict:
    """The cut of a brief into parts, kept beside the parts when they are written: each part's pairs by id (later claim, earlier
    claim, section) and the claims of the read the brief covered. `apply` answers against THIS, never against a cut made again."""
    parts = [[{"new": p[0], "old": p[1], "kind": p[3]} for p in g] for g in groups]
    return {"read": read, "max_bytes": max_bytes, "claims": sorted(added), "parts": parts, "cut_sha": sha([read, max_bytes, sorted(added), parts])}


def apply_parts(store: GraphStore, read: str, answers: dict, run: str, cut: dict | None, dirs: dict | None = None) -> dict:
    """The answers of one or several parts (`answers`: part number -> its pairs) of the brief whose stored cut is `cut`, each part's pairs
    through resolve.supersede (a pair that is not in that part of the stored cut is refused and counted). Each part answered gets its
    own Task; when every part of the stored cut has one, the ONE Task that says the read has been through the step is written, its
    counts the cut's and the parts' added. Refused when there is no stored cut, or it is another read's, or it was altered, or the
    parts answered so far were of another cut."""
    if not isinstance(cut, dict) or not cut.get("parts"):
        raise schema.Refused(f"the stored cut of the brief of {read} is missing: write the brief with --max-bytes (it writes the cut beside the parts) and give it as --cut")
    if cut.get("read") != read or cut.get("cut_sha") != sha([cut["read"], cut["max_bytes"], cut.get("claims"), cut["parts"]]):
        raise schema.Refused(f"the stored cut is not the cut of the brief of {read} as it was written (another read's, or altered)")
    if store.node(task_id(read)):
        raise schema.Refused(f"{read} has already been through the step ({task_id(read)}); take a link back with "
                             "`resolve undo` rather than applying a second answer")
    _check_run(store, run)
    have = part_tasks(store, read)
    for t in have.values():
        if t["attrs"].get("cut_sha") != cut["cut_sha"]:
            raise schema.Refused(f"the parts of {read} answered so far were of another cut than this stored cut: the parts of another cut are other pairs")
    k, added = len(cut["parts"]), cut["claims"]
    for i in answers:
        if not (isinstance(i, int) and 1 <= i <= k):
            raise schema.Refused(f"part {i} is not a part of the stored cut of the brief of {read}: there are {k} parts")
        if i in have:
            raise schema.Refused(f"part {i} of {read} already has its answer ({have[i]['id']}); take a link back with "
                                 "`resolve undo` rather than applying a second answer")
    for i, pairs in sorted(answers.items()):
        mine = cut["parts"][i - 1]
        allowed = {frozenset((p["new"], p["old"])) for p in mine}
        applied, refused, per_run = _apply_pairs(store, set(added), read, pairs, run, dirs, allowed, i)
        tid = PART_TASK_PREFIX + sha([read, i])
        task = {"id": tid, "type": "Task", "attrs": {
            "text": (f"Part {i} of {k} of the consolidation brief of {read} (cut at {cut['max_bytes']} bytes) has its answer: "
                     f"{len(mine)} pairs in the part, {len(applied)} applied, {len(refused)} refused, applied by {run}."),
            "state": "done", "read": read, "part": i, "parts": k, "max_bytes": cut["max_bytes"], "cut_sha": cut["cut_sha"], "applied_by": run,
            "pairs_in_part": len(mine), "pairs_applied": len(applied), "pairs_refused": len(refused),
            "applied_pairs": applied, "refused": refused, "runs": per_run}}
        store.write([task], [link("PRODUCED", run, tid)] if run.startswith("run:") else [],
                    written_by=run if run.startswith("run:") else code_stamp("tools.kgraph.consolidate"))
        have[i] = store.node(tid)
    out = {"read": read, "parts": k, "parts_answered": len(have), "max_bytes": cut["max_bytes"]}
    if len(have) < k:
        return {**out, "task": None, "applied": [a["edge"] for i in sorted(answers) for a in have[i]["attrs"]["applied_pairs"]],
                "refused": [r for i in sorted(answers) for r in have[i]["attrs"]["refused"]]}
    pairs_all = [x for part in cut["parts"] for x in part]
    with_pair = {x["new"] for x in pairs_all} | {x["old"] for x in pairs_all if x["kind"] == "order"}
    no_candidate = sorted(c for c in added if c not in with_pair)
    applied = [a for i in sorted(have) for a in have[i]["attrs"]["applied_pairs"]]
    refused = [r for i in sorted(have) for r in have[i]["attrs"]["refused"]]
    per_run: dict[str, dict] = {}
    for t in have.values():
        for r, c in t["attrs"]["runs"].items():
            tot = per_run.setdefault(r, {"returned": 0, "applied": 0, "refused": 0, "already_standing": 0})
            for key in tot:
                tot[key] += c[key]
    res = _through_the_step(store, read, run, added, no_candidate, len(pairs_all), applied, refused, per_run,
                            {"parts": k, "max_bytes": cut["max_bytes"], "cut_sha": cut["cut_sha"], "part_tasks": [have[i]["id"] for i in sorted(have)]})
    return {**out, **res}


def status(store: GraphStore) -> tuple[list[str], dict]:
    """Claim by claim: the Task of a read names the claims it covered (`claim_ids`); a claim of the read that the Task does not
    name is "not yet", whatever else the read holds."""
    done = {n["attrs"].get("read"): n for n in store.nodes("Task") if n["id"].startswith(TASK_PREFIX)}
    by = reads_of(store)
    lines, through, nread = [], 0, 0
    for read in sorted(by, key=lambda r: (r is None, r or "")):
        task = done.get(read)
        named = set(task["attrs"].get("claim_ids") or by[read]) if task else set()   # a Task from before `claim_ids` covered the claims it counted
        n_through = sum(1 for c in by[read] if c in named)
        n_not = len(by[read]) - n_through
        through += n_through
        nread += 1 if n_not else 0
        state = "through the step" if not n_not else ("not yet" if not n_through else f"{n_through} through the step, {n_not} not yet")
        pt = part_tasks(store, read) if n_not else {}
        if pt:
            state += f" ({len(pt)} of {next(iter(pt.values()))['attrs']['parts']} parts answered)"
        lines.append(f"{read} | claims={len(by[read])} | {state} | task={task['id'] if task else 'none'}")
    total = sum(len(v) for v in by.values())
    lines.append(f"COUNTS claims={total} through_the_step={through} not_yet={total - through} reads={len(by)} reads_not_yet={nread}")
    return lines, {"claims": total, "through_the_step": through}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("brief")
    p.add_argument("--read", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--wide", action="store_true", help="the present rule's whole list: any shared named thing")
    p.add_argument("--max-bytes", type=int, help="write the same brief as numbered parts of at most this many bytes (FILE.part-001-of-005.ext), whole pairs only")
    p = sub.add_parser("apply")
    p.add_argument("--read", required=True)
    p.add_argument("--pairs", help="the answer to the whole brief")
    p.add_argument("--run", required=True)
    p.add_argument("--cut", help="with --part: the stored cut (FILE.cut.json) that `brief --max-bytes` wrote beside the parts")
    p.add_argument("--part", action="append", default=[], metavar="N:FILE", help="the answer to part N (repeat for several parts at once)")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    if a.verb == "brief" and a.max_bytes:
        if a.wide:
            raise SystemExit("--max-bytes cuts the brief of the rule in force; --wide is the whole old list")
        texts, groups, st = brief_parts(store, a.read, a.max_bytes)
        out = Path(a.out)
        cutf = out.with_name(f"{out.stem}.cut.json")
        if cutf.exists():
            raise SystemExit(f"{cutf} exists: not overwriting the stored cut of another brief")
        cutf.write_text(json.dumps(make_cut(a.read, a.max_bytes, candidates(store, a.read)[0], groups), indent=1) + "\n", encoding="utf-8")
        print(f"{cutf}: the stored cut (apply is given it as --cut)")
        for i, (t, g) in enumerate(zip(texts, groups), 1):
            f = out.with_name(f"{out.stem}.part-{i:03d}-of-{len(texts):03d}{out.suffix}")
            f.write_text(t, encoding="utf-8")
            print(f"{f}: {len(t.encode())} bytes, {len(g)} pairs")
        print(f"{a.read}: claims_added={st['claims_added']} claims_with_a_candidate={st['claims_with_a_candidate']} "
              f"pairs={st['pairs']} (earlier_date={st['earlier']} same_date={st['same']} same_file_lower_line={st['lower']} undated={st['undated']} order_not_settled={st['order']}) "
              f"parts={len(texts)}")
    elif a.verb == "brief":
        text, st = brief(store, a.read, wide=a.wide)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"{a.out}: {len(text.splitlines())} lines")
        print(f"{a.read}: claims_added={st['claims_added']} claims_with_a_candidate={st['claims_with_a_candidate']} "
              f"pairs={st['pairs']} (earlier_date={st['earlier']} same_date={st['same']} same_file_lower_line={st['lower']} undated={st['undated']} order_not_settled={st['order']})")
        if "left_out" in st:
            lo = st["left_out"]
            print(f"{a.read}: present_rule_pairs={lo['wide']} kept={lo['kept']} left_out={lo['left_out']} only_the_word_rule={lo['only_the_word_rule']}")
    elif a.verb == "apply" and a.part:
        if not a.cut or a.pairs:
            raise SystemExit("--part N:FILE needs --cut (the stored cut `brief --max-bytes` wrote), and is not given with --pairs")
        cut = json.loads(Path(a.cut).read_text(encoding="utf-8")) if Path(a.cut).exists() else None
        nums = []
        for x in a.part:
            n = x.partition(":")[0].strip()
            if not n.isdigit():
                raise SystemExit(f"--part {x[:40]}: the part number {n!r} is not a number")
            nums.append(int(n))
        if len(set(nums)) != len(nums):
            raise SystemExit("a part number is given twice: " + ", ".join(str(n) for n in sorted(set(nums)) if nums.count(n) > 1) + " (one answer a part)")
        answers = {}
        for x in a.part:
            n, _, f = x.partition(":")
            raw = Path(f).read_text(encoding="utf-8")
            answers[int(n)] = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])["pairs"]
        dirs = repo_dirs(store.data_root, a.markets, a.platform)
        print(json.dumps(apply_parts(store, a.read, answers, a.run, cut, dirs), indent=1, ensure_ascii=False))
    elif a.verb == "apply":
        if not a.pairs:
            raise SystemExit("apply needs --pairs FILE (the whole brief's answer) or --max-bytes N with --part N:FILE")
        raw = Path(a.pairs).read_text(encoding="utf-8")
        pairs = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])["pairs"]
        dirs = repo_dirs(store.data_root, a.markets, a.platform)
        print(json.dumps(apply(store, a.read, pairs, a.run, dirs), indent=1, ensure_ascii=False))
    else:
        print("\n".join(status(store)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
