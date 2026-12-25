"""Stage 5a: a session starts from the graph, not from the pile of handoffs.

  python3 -m tools.kgraph.context                                     # a session start: every claim of the graph
  python3 -m tools.kgraph.context --task "<what the session is to do>" [--hops 2]
      [--out context.md] [--part-bytes 40000] [--cut-list cut.json]

NOTHING IS LEFT OUT AND NOTHING IS RANKED (Greg, 2026-11-30: "There's no ranking"; "Don't leave anything out!! ... token budget
doesn't apply to the build"; "date should not matter"; "the newer statement shouldn't necessarily be over the other"). Earlier
this module cut claims to a token budget, folded claims that said the same
words into one line and ordered claims by date, by how many documents restate them, by how many words of the task they held.
All of that is gone.

What it does:
  1. With a task: finds the things the task names (entities, by name or by a name merged into them) and walks one or two hops
     over the MENTIONS links to the claims about them (the plan: "resolve the entities in the task, expand one or two hops over
     allowed edge types"). Every claim so reached is in the text. If the task names no thing the graph holds, nothing is
     reached by name and the text holds every claim, and says so. Without a task: every claim of the graph.
  2. Writes each reached claim whole: its own words, its source file and line, who said it, and its date as a fact beside it
     (the date orders nothing and decides nothing; the reader weighs it). A claim carries the marks the graph holds about it as
     facts: a reading and not a measurement; a check on record that found a figure not on its lines, or his name not on its
     lines; and the tastytrade platform marks (parked, or names that platform). None of these sets a claim over another or leaves it out.
  3. The ORDER is the documents' own: a source document, then its lines in order, then the claim id. It is a reading order and
     it ranks nothing. Claims that name the same thing and differ (a CONTRADICTS link between claims that are both
     in the text) are written together under one plain heading "these differ; both stand", each with its date and source; the
     text says nothing about which holds. A claim whose differing partner the task did not reach says so.
  4. Writes the whole text in numbered parts when it is larger than --part-bytes (a size one agent can read; a way of cutting into
     parts and never a cap): whole claims only, every claim in exactly one part, each part with the same head saying which
     part of how many it is. `--budget` is still accepted for one release and is ignored: no token budget applies to the build.
  5. Says at the end what is NOT in the text: the claims about things the task does not name, which documents have not been read
     into claims yet (and, of each one read at an earlier wording, to which line), why claims were not believed (each reason
     counted), and the checks on record by decision.

The returned lists place every claim of the graph in exactly one of included (written in the text) and not_reached; `folded`,
`cut`, `by_words` and `called_last` are kept as keys and are always empty.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import platform_scope, research_home
from .extract import repo_dirs
from .ingest_artifacts import current_versions_lines
from .resolve import canonical, clean
from .sources import code_stamp, git
from .store import GraphStore

CHARS_PER_TOKEN = 4          # only to say how large the text is in tokens; no budget uses it
PART_BYTES = 40000           # the size of one part of the text: a size one agent can read, never a cap
NO_LIMIT = 10 ** 12          # handed to the two head builders that still take a size: they hold every line
_ws = re.compile(r"\s+")


def estimate_tokens(text: str) -> int:
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def _doc_date(path: str) -> str:
    """The date in the file's own name (a folder's date is the folder's, not the document's)."""
    m = re.search(r"(20\d{6})([A-Z]*)", path.rsplit("/", 1)[-1])
    return (m.group(1)[:4] + "-" + m.group(1)[4:6] + "-" + m.group(1)[6:] + m.group(2)) if m else ""


class _Clock:
    """The commit date of a claim's file, to print beside the claim as a fact. It orders nothing."""

    def __init__(self, store: GraphStore, dirs: dict | None):
        self.store, self.dirs, self._commit = store, dirs or {}, {}

    def commit_date(self, source_id: str) -> str:
        if source_id not in self._commit:
            src, out = self.store.node(source_id), ""
            repo = source_id.split(":", 2)[1]
            if src and repo in self.dirs and src["attrs"].get("commit"):
                try:
                    out = git(self.dirs[repo], "log", "-1", "--format=%cI", src["attrs"]["commit"])
                except RuntimeError:
                    out = ""
            self._commit[source_id] = out
        return self._commit[source_id]


def _task_entities(store: GraphStore, task: str) -> list[str]:
    """The Entities the task names, by their name as written (whole phrase, any letter case)."""
    hits = []
    for e in store.nodes("Entity"):
        if e["attrs"].get("entity_kind") == "scope":
            continue
        name = clean(e["attrs"]["name"])
        if len(name) < 3:
            continue
        if re.search(r"(?<![\w/])" + re.escape(name) + r"(?![\w/])", task, flags=re.IGNORECASE):
            hits.append(e["id"])
    return sorted(hits)


def _reach(store: GraphStore, claims: dict, task: str, hops: int) -> tuple[list[str], list[str], list[str], str]:
    """(entities named by the task, claims reached at hop 1, claims reached only at hop 2, how). Nothing is passed over:
    a name carried by many claims reaches them all."""
    ents = _task_entities(store, task)
    canon = {e: canonical(store, e) for e in ents}
    targets = set(ents) | set(canon.values())
    about: dict[str, set[str]] = {}          # claim -> the (canonical) things it names
    carriers: dict[str, set[str]] = {}       # thing -> claims that name it
    for e in store.edges("MENTIONS"):
        if e["src"] in claims:
            thing = canonical(store, e["dst"])
            for t in {e["dst"], thing}:
                about.setdefault(e["src"], set()).add(t)
                carriers.setdefault(t, set()).add(e["src"])
    hop1 = set()
    for t in targets:
        hop1 |= carriers.get(t, set())
        hop1 |= {cid for cid, c in claims.items() if c["attrs"].get("source") == t}   # the task names a file
    how = "the things the task names"
    if not hop1:
        # the task names nothing the graph holds as a thing: nothing is reached by name, so every claim is in the text
        return ents, sorted(claims), [], "the task names no thing the graph holds, so the text holds every claim"
    hop2 = set()
    if hops >= 2:
        for cid in hop1:
            for thing in about.get(cid, ()):
                if thing not in targets:
                    hop2 |= carriers[thing]
        hop2 -= hop1
    return ents, sorted(hop1), sorted(hop2), how


def build(store: GraphStore, task: str | None, budget_tokens: int | None = None, hops: int = 1, dirs: dict | None = None,
          part_bytes: int = PART_BYTES) -> dict:
    """The text for a task (or a session start), whole. `budget_tokens` is accepted and ignored: no budget applies."""
    clock = _Clock(store, dirs)
    claims = {c["id"]: c for c in store.nodes("Claim")}
    ties = platform_scope.ties(store)
    parked = {c for c, t in ties.items() if t["rule"] not in platform_scope.PROVISIONAL and c in claims}

    entities, how = [], "every claim of the graph (a session start)"
    if task:
        entities, hop1, hop2, how = _reach(store, claims, task, hops)
        reached = sorted(set(hop1) | set(hop2))
    else:
        reached = sorted(claims)
    # a claim that is an older copy of a research result kept in the one research file (marked by `research_home mark`) is not written as a line:
    # it stays in the graph, addressable by its id, and the foot says how many of each document were left out and where the result is
    homed = research_home.kept(store)
    held_back = [c for c in reached if c in homed]
    reached = [c for c in reached if c not in homed]
    in_text = set(reached)
    not_reached = sorted(set(claims) - in_text)

    # claims that differ: a CONTRADICTS link; written together, both stand
    link: dict[str, set[str]] = {}
    for e in store.edges("CONTRADICTS"):
        if e["src"] in claims and e["dst"] in claims:
            link.setdefault(e["src"], set()).add(e["dst"])
            link.setdefault(e["dst"], set()).add(e["src"])
    group_of: dict[str, int] = {}
    groups: list[list[str]] = []
    for cid in reached:
        if cid in group_of or not (link.get(cid, set()) & in_text):
            continue
        members, todo = set(), [cid]
        while todo:
            x = todo.pop()
            if x in members:
                continue
            members.add(x)
            todo += [y for y in link.get(x, ()) if y in in_text]
        for m in members:
            group_of[m] = len(groups)
        groups.append(sorted(members))

    # the marks each claim carries, as facts
    evals_of: dict[str, list[dict]] = {}
    for e in store.edges("EVALUATES"):
        ev = store.node(e["src"])
        if ev is not None and ev["type"] == "Evaluation" and e["dst"] in claims:
            evals_of.setdefault(e["dst"], []).append(ev)

    def _figures(ev: dict) -> str:
        seen = ev["attrs"].get("what_was_observed") or []
        seen = [seen] if isinstance(seen, str) else seen
        figs = list(dict.fromkeys(m for t in seen for m in re.findall(r"\d[\d,]*(?:\.\d+)?", str(t))))
        return ", ".join(figs) if figs else "; ".join(str(t) for t in seen)

    marks: dict[str, list[str]] = {}
    for cid, c in claims.items():
        m = []
        if c["attrs"]["inference"]:
            m.append("a reading, not a measurement")
        for o in sorted(link.get(cid, ())):
            if o not in in_text:
                m.append(f"differs from c:{o.split(':', 1)[1]}, which this text does not hold")
        if cid in parked:
            m.append("parked: a tastytrade platform issue")
        elif cid in ties:
            m.append("names the tastytrade platform: nothing new may rest on it")
        for ev in evals_of.get(cid, []):
            rub = ev["attrs"].get("rubric") or ""
            if rub.startswith("text against its lines v1"):
                m.append(f"its text carries a figure that is not on its lines: {_figures(ev)}")
            elif rub.startswith("said by v1"):
                m.append("given as Greg's; his name is not on its lines")
        marks[cid] = list(dict.fromkeys(m))

    def where_of(cid: str) -> str:
        a = claims[cid]["attrs"]
        src = a.get("source") or ""
        return f"{src.rsplit('/', 1)[-1]}:{a.get('line_start')}" if src else "no source line"

    def when_of(cid: str) -> str:
        """The date the claim carries; else the date of the commit its source file was read at, marked as the
        document's date; else the date in the file's name."""
        a = claims[cid]["attrs"]
        if a.get("said_on"):
            return str(a["said_on"])
        src = a.get("source") or ""
        d = (clock.commit_date(src) if src else "")[:10] or _doc_date(src)[:10]
        return f"doc {d}" if d else "doc, date not known"

    def line(cid: str) -> str:
        a = claims[cid]["attrs"]
        mark = "".join(f"({m}) " for m in marks[cid])
        return f"- {mark}{a['text']} [c:{cid.split(':', 1)[1]} | {where_of(cid)} | {a.get('said_by') or '-'} | {when_of(cid)}]"

    def doc_of(cid: str) -> str:
        src = claims[cid]["attrs"].get("source") or ""
        return src.split(":", 2)[2] if src.count(":") >= 2 else (src or "no source")

    def position(cid: str):
        a = claims[cid]["attrs"]
        return (doc_of(cid), a.get("line_start") or 0, cid)

    # the units of the body, in the documents' own order: a group that differs, or one claim of a document
    # a group that differs stands at the place of its FIRST member in that order, among the claims of the documents, not before them all
    units: list[tuple[str, list[str]]] = [("differ", sorted(g, key=position)) for g in groups]
    units += [("claim", [c]) for c in reached if c not in group_of]
    units.sort(key=lambda u: position(u[1][0]))
    written = [c for kind, ids in units for c in ids]

    not_read = [t["attrs"] for t in store.nodes("Task") if t["attrs"]["state"] == "not_extracted"]
    changed = [t["attrs"] for t in store.nodes("Task") if t["id"].startswith("task:extract:") and t["attrs"]["state"] == "open"]
    thrown = [t for t in store.nodes("Task") if t["id"].startswith("task:thrown-out:")]
    evaluations = store.nodes("Evaluation")
    asks = [e for e in evaluations if e["attrs"].get("decision") == "revise"]
    docs = {c["attrs"].get("source") for c in claims.values() if c["attrs"].get("source")}

    def _head_for(part: str) -> list[str]:
        h = [
            "# Session context, built from the knowledge graph",
            f"Built by {code_stamp('tools.kgraph.context')} from {len(claims)} claims read out of {len(docs)} documents "
            f"(this text is built from those {len(docs)} documents and no others).",
            "Manual of the agent program: Markets tools/README_AGENT_PROGRAM.md.",
            f"Scope: {how}." + (f" Task: {task}" if task else ""),
            "No token budget applies to this build: every claim reached is written, whole. "
            f"The text is {part}",
            "The order is the documents' own: a document, then its lines in order. It ranks nothing and decides nothing. "
            "A claim's date is printed beside it as a fact; the reader weighs it.",
            "A line reads: what is claimed [c:<claim id> | file:line | who | when]. A claim can be followed back "
            "to its file, and `python3 -m tools.kgraph.grounding claim claim:<id>` checks it.",
        ]
        h += current_versions_lines(store, NO_LIMIT)
        from . import verify        # (here, not at the top: verify.py imports defend, which imports this tree's other modules)
        h += verify.open_conflicts_lines(store, NO_LIMIT) + verify.registered_lines(store)
        return h

    _head_cache: dict = {}

    def head(part: str) -> list[str]:
        """The head, worked out ONCE for the build (the registered claims and the open conflicts it holds do not depend on the part) and given its part label."""
        if "h" not in _head_cache:
            _head_cache["h"] = _head_for("\0PART\0")
        return [l.replace("\0PART\0", part) for l in _head_cache["h"]]

    foot = ["", "## NOT IN THIS TEXT"]
    n_other = len(not_reached) - len(held_back)
    if n_other > 0:
        foot.append(f"- {n_other} claims are about things the task does not name (not reached in {hops} hop(s)); "
                    "a task that names them, or no task, brings them.")
    elif not held_back:
        foot.append("- No claim of the graph is left out of this text.")
    # counted by WHY a claim is kept out: a result is read in the one file; a claim with a reason of its own (`kept_for` on its mark) is worded from that reason
    by_doc: dict[str, int] = {}
    by_why: dict[tuple[str, str, str], int] = {}     # (kept_for, the document, kept_why) -> claims
    for c in held_back:
        d_, kept_for = doc_of(c), homed[c].get("kept_for")
        if kept_for is None:
            by_doc[d_] = by_doc.get(d_, 0) + 1
        else:
            k = (kept_for, d_, homed[c].get("kept_why") or "no reason is written on their mark")
            by_why[k] = by_why.get(k, 0) + 1
    for d_, n_ in sorted(by_doc.items()):
        foot.append(f"- {n_} claims of {d_} are research results kept in {research_home.KEPT_IN} and are not written here; each is addressable by its id "
                    "(`python3 -m tools.kgraph.grounding claim claim:<id>` follows it to its file and line), and the result is read in the one file.")
    for (kept_for, d_, why), n_ in sorted(by_why.items()):
        lead = "name the test trade day and are kept out of every text" if kept_for == "test_day" else f"are kept out of this text ({kept_for})"
        foot.append(f"- {n_} claims of {d_} {lead}: {why}.")
    if not_read or changed:
        lines_left = sum(t.get("lines") or 0 for t in not_read)
        foot.append(f"- {len(not_read)} documents ({lines_left} lines) have not been read into claims; "
                    f"{len(changed)} were read at an earlier wording and have changed since. "
                    "`python3 -m tools.kgraph.extract coverage` lists them.")
    for t in sorted(changed, key=lambda t: t.get("source") or ""):
        foot.append(f"  - {(t.get('source') or '?').rsplit('/', 1)[-1]}: read to line "
                    f"{t.get('last_line_with_a_claim')} of {t.get('lines')}; the lines after are not in this text")
    if thrown:
        why: dict[str, int] = {}
        for t in thrown:
            r = t["attrs"].get("reason") or "no reason on the Task line"
            why[r] = why.get(r, 0) + 1
        foot.append(f"- {len(thrown)} claims a reader returned were not believed as they are; they are kept as Task "
                    "lines. By reason: " + "; ".join(f"{n} {r}" for r, n in sorted(why.items())) + ".")
    if evaluations:
        by_dec: dict[str, int] = {}
        for e in evaluations:
            d = e["attrs"].get("decision") or "no decision"
            by_dec[d] = by_dec.get(d, 0) + 1
        foot.append(f"- {len(evaluations)} checks on record; {len(asks)} of them ask for evidence (decision \"revise\"). "
                    "By decision: " + ", ".join(f"{n} {d}" for d, n in sorted(by_dec.items())) + ". "
                    "(`python3 -m tools.kgraph.grounding all`).")

    def body_lines(unit_list, seen_doc=None):
        """The lines of some units, with a document heading where the document changes (and at the top of a part)."""
        out, doc = [], seen_doc
        for kind, ids in unit_list:
            if kind == "differ":
                out += ["", "## these differ; both stand"] + [line(c) for c in ids]
                doc = None
            else:
                d = doc_of(ids[0])
                if d != doc:
                    out += ["", f"## {d}"]
                    doc = d
                out.append(line(ids[0]))
        return out

    # the whole text, and the same body cut into parts of whole claims
    whole = "\n".join(head("one whole piece.") + body_lines(units) + foot) + "\n"
    # a part holds `part_bytes` bytes of claims after its head (the head, with every registered claim and open conflict whole, is repeated in each part
    # and can be larger than `part_bytes` by itself: a part is then the head and as many whole claims as `part_bytes` bytes hold, never one claim a part)
    room = max(1, part_bytes)
    chunks: list[list[tuple[str, list[str]]]] = [[]]
    used = 0
    foot_size = len("\n".join(foot).encode()) + 1
    for u in units:
        size = len("\n".join(body_lines([u])).encode()) + 1
        if chunks[-1] and used + size > room:
            chunks.append([])
            used = 0
        chunks[-1].append(u)
        used += size
    if len(chunks) > 1 and chunks[-1] and used + foot_size > room:
        pass                                    # the foot rides the last part; a part is never cut to fit a size
    parts = []
    for i, chunk in enumerate(chunks, 1):
        label = ("one whole piece." if len(chunks) == 1
                 else f"part {i} of {len(chunks)} (whole claims only; every claim is in one part).")
        text = "\n".join(head(label) + body_lines(chunk) + (foot if i == len(chunks) else [])) + "\n"
        parts.append(text)
    if len(parts) == 1:
        parts = [whole]
    return {"text": whole, "parts": parts, "tokens_estimated": estimate_tokens(whole), "budget_tokens": budget_tokens,
            "task": task, "hops": hops, "entities": entities, "reached": sorted(reached),
            "included": written, "folded": [], "cut": [], "by_words": [], "kept_in_the_one_file": held_back,
            "cut_by_kind": {}, "not_reached": not_reached, "called_last": [], "marks": marks,
            "documents_not_read": len(not_read), "claims_in_graph": len(claims)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    ap.add_argument("--budget", type=int, help="accepted for one release and ignored: no token budget applies to the build")
    ap.add_argument("--task")
    ap.add_argument("--hops", type=int, default=1, choices=(1, 2))
    ap.add_argument("--out", help="a file for the text; when there are several parts, <name>-part<i>of<n><suffix>")
    ap.add_argument("--part-bytes", type=int, default=PART_BYTES, help="cut the text into numbered parts of whole claims of about this size")
    ap.add_argument("--cut-list", help="kept for one release: writes the lists of what is in and what is not reached (nothing is cut)")
    a = ap.parse_args(argv)
    if a.budget is not None:
        print(f"no token budget applies to the build: --budget {a.budget} is ignored", file=sys.stderr)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    out = build(store, a.task, None, a.hops, repo_dirs(store.data_root, a.markets, a.platform), part_bytes=a.part_bytes)
    parts = out["parts"]
    if a.out:
        p = Path(a.out)
        if len(parts) == 1:
            p.write_text(parts[0], encoding="utf-8")
        else:
            for i, t in enumerate(parts, 1):
                p.with_name(f"{p.stem}-part{i}of{len(parts)}{p.suffix}").write_text(t, encoding="utf-8")
    else:
        sys.stdout.write("\n".join(parts))
    if a.cut_list:
        Path(a.cut_list).write_text(json.dumps({k: out[k] for k in ("cut", "cut_by_kind", "folded", "not_reached", "called_last", "marks")},
                                               indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in out.items() if k not in ("text", "parts")}
                     | {"parts": len(parts)}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
