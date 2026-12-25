"""Stage 4b, the model part: handoffs, kickoffs and notes become claims tied to their source.

The scout (Haiku) reads; this code does everything that needs no model:
  1. `plan`      lists the documents in scope, newest first, with their lines (what there is to read)
  2. `prompt`    cuts a document into pieces and writes the scout's brief, with every line numbered.
                 The text is put IN the brief: the scout has no need to open a file, and the path,
                 the commit and the line numbers are attached here, by code, not by the model.
  3. `load`      takes what the scout returned and checks every claim against the file itself: its
                 lines must be inside the piece it was given and its quote must stand, word for word,
                 on those lines. A claim that passes is written with a SUPPORTS link from its source.
                 A claim that does not is NOT written as a claim: it is kept as a Task line with the
                 reason, so nothing the scout returned is lost and nothing unverified is believed.
  4. `coverage`  writes one Task line for each document: read (with its counts) or not read yet.

  python3 -m tools.kgraph.extract plan
  python3 -m tools.kgraph.extract prompt --doc markets-data:<path> [--doc ...] --out brief.txt
  python3 -m tools.kgraph.extract prompt --doc markets-data:<path>[#L<a>-L<b>] --max-bytes 15500 --out <folder>   (a brief and pieces file for each piece)
  python3 -m tools.kgraph.extract take --transcript T.jsonl[.gz] --pieces brief.txt.pieces.json --out returned.json
  python3 -m tools.kgraph.extract load --result returned.json --run run:0017 [--pieces brief.txt.pieces.json]
  python3 -m tools.kgraph.extract recheck
  python3 -m tools.kgraph.extract coverage
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from . import schema
from .sources import CUT_AT_NOT_HELD, code_stamp, git, link, source_node, source_node_at
from .store import GraphStore, sha

WORK = "tasks/family-research-20261022/research-union-current"
MAX_PIECE_LINES = 260

# The documents in scope (plan 4b: "the 30-plus SESSION_HANDOFF, KICKOFF and HANDOFF files, the
# research notes"). Each entry: repository name, a glob under it. Order within the list is the order
# of reading; within a glob the newest name is read first.
SCOPE = (
    ("markets-data", f"{WORK}/NEXT_SESSION_HANDOFF_*.md"),
    ("markets-data", f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"),
    ("markets-data", f"{WORK}/*.md"),
    ("markets-data", f"{WORK}/paper-trading-20261123/*.md"),
    ("markets-data", f"{WORK}/strategy-20261123-claude/*.md"),
    ("markets-data", f"{WORK}/root-redesign-20261116/*.md"),
    ("Markets", "research/kalshi/frankie_boss/*20261123.md"),
    ("Markets", "SESSION_HANDOFF_*.md"),
    ("Markets", "KICKOFF_*.md"),
    ("Markets", "NEW_SESSION_HANDOFF_*.md"),
    ("Markets", "research/kalshi/*.md"),
)


def repo_dirs(data_root: Path, markets: str | None, platform: str | None) -> dict[str, Path]:
    here = Path(__file__).resolve().parents[2]
    out = {"markets-data": Path(data_root), "Markets": Path(markets) if markets else here}
    cand = Path(platform) if platform else here.parent / "paper-trading-platform"
    if cand.exists():
        out["paper-trading-platform"] = cand
    return out


def documents(dirs: dict[str, Path]) -> list[dict]:
    seen, out = set(), []
    for repo, pattern in SCOPE:
        if repo not in dirs:
            continue
        for p in sorted(dirs[repo].glob(pattern), key=lambda p: p.name, reverse=True):
            rel = str(p.relative_to(dirs[repo]))
            if (repo, rel) in seen or not p.is_file():
                continue
            seen.add((repo, rel))
            raw = p.read_bytes()
            out.append({"repo": repo, "path": rel, "lines": raw.count(b"\n") + (not raw.endswith(b"\n")),
                        "bytes": len(raw)})
    return out


def pieces(lines: list[str], max_lines: int = MAX_PIECE_LINES) -> list[tuple[int, int]]:
    """Cut a document into runs of whole lines, (first, last), 1-based. A cut is made only at a
    heading or at the start of a top-level bullet, so no entry is split between two pieces; an entry
    longer than `max_lines` stays whole."""
    n = len(lines)
    if n <= max_lines:
        return [(1, n)] if n else []
    starts = [i for i, l in enumerate(lines, 1) if i == 1 or l.startswith("#") or l.startswith("- ")]
    out, first = [], 1
    for a, b in zip(starts, starts[1:] + [n + 1]):
        if b - first > max_lines and a > first:
            out.append((first, a - 1))
            first = a
    out.append((first, n))
    return out


BRIEF_HEAD = """You are the READER of DavisAI Markets in EXTRACTION MODE (the scout's extraction mode of the plan).
You turn a document into claims for the knowledge graph. You locate and copy; you do not judge, sum up,
rank or interpret. The text is below, every line numbered as `<line number>| <text>`; you need no other
file. Return JSON only, no words around it.

For each document piece return every claim it makes. A CLAIM is one statement that stands on its own:
one decision, one measured figure, one state of a thing, one rule, one open question, one slip, one plan,
one definition. A bullet that holds three facts gives three claims. Do not merge two facts; do not skip a
section; do not add anything that is not in the lines. Headings, link lists and pure pointers ("see file
X") give no claim unless they state a fact.

Each claim is an object with exactly these fields:
- "line_start", "line_end": the numbered lines the claim stands on (as numbered below). A line's number is the number printed at the start of
  that line, before the `|` (the `<n>|` prefix): copy it from the line the quote was copied from, and never count lines yourself.
- "quote": 6 to 30 consecutive words copied EXACTLY, character for character, from those lines (not from
  the heading above them). It is checked against the file by code; a quote that is not found word for
  word makes the claim be thrown out. Do not fix spelling, do not shorten with "...".
- "text": the claim in one plain sentence that can be read alone: name the thing, the number with its
  unit, the date if the lines give one. Use the document's own words and figures. No new numbers.
- "statement_kind": one of "decision", "measurement", "state", "rule", "open_question", "slip", "plan",
  "definition".
- "inference": true ONLY when the document itself marks the statement as a reading, a guess or a likely
  cause (words like "Claude's reading", "most likely", "his to strike", "not proven"); otherwise false.
- "said_by": "Greg", "Claude", "Codex", "builder agent", "reviewer agent", "scout agent" or null: who the
  lines say decided, said or measured it. "Greg" only for words given in quotation marks as his, or a
  decision the lines say he made; a rule restated in someone else's prose is said_by null.
- "said_on": a date as YYYY-MM-DD if the lines give one for this statement, else null.
- "mentions": the names of things the claim is about, copied as written (file names, folders, branches,
  commit ids, rule ids like CL14, stage numbers like "stage 4b", run folders, components). All of them.

Return: {"pieces": [{"piece": "<the piece id given below>", "claims": [ ... ]}, ...]}
One entry in "pieces" for each piece below, in order, even when it has no claim.

ONE PIECE, ONE MESSAGE. When you are given several pieces (each in its own brief file) take them one at a time: read one piece, then
write its answer as ONE message that holds the whole JSON for that piece and nothing else. Then make a tool call (Read the brief file
of the next piece) BEFORE you write the next answer, so that a tool call always stands between two answers and two answers never share
a message: never put the JSON of two pieces in one message, and never write an answer again after it is written. After the last piece's
answer, hand back.
"""


_RULE_ROW = re.compile(r"\|[\s:\-|]+")


def _is_row(line: str) -> bool:
    """A table row that can begin a piece: a line that begins `|` and is not the rule under the column heads (`|---|---:|`), which stays with its heads."""
    return line.startswith("|") and not _RULE_ROW.fullmatch(line)


def _entry_starts(lines: list[str]) -> list[int]:
    return [i for i, l in enumerate(lines, 1) if i == 1 or l.startswith("#") or l.startswith("- ")]


def cuts_by_bytes(lines: list[str], first: int, last: int, max_bytes: int) -> list[tuple[int, int]]:
    """Runs of whole entries (first, last), 1-based, each of at most `max_bytes` bytes of the document's own text (every line
    with its newline); an entry that is longer than that stays whole, alone in its piece. Lines first..last must already begin
    and end at entry boundaries."""
    entries = [x for x in _entry_starts(lines) if first <= x <= last]
    starts = []
    for a, b in zip(entries, entries[1:] + [last + 1]):
        starts.append(a)
        if sum(len(lines[i - 1].encode("utf-8")) + 1 for i in range(a, b)) > max_bytes:
            # an entry over the size by itself (a table of hundreds of rows): it is cut between its TABLE ROWS (a line that begins `|`), so that no
            # piece is too large to be answered whole and every row is in exactly one piece
            starts += [i for i in range(a + 1, b) if _is_row(lines[i - 1])]
    out, cur, size = [], first, 0
    for a, b in zip(starts, starts[1:] + [last + 1]):
        sz = sum(len(lines[i - 1].encode("utf-8")) + 1 for i in range(a, b))
        if size and size + sz > max_bytes:
            out.append((cur, a - 1))
            cur, size = a, 0
        size += sz
    out.append((cur, last))
    return out


def _widened(lines: list[str], only: tuple[int, int]) -> tuple[int, int]:
    """whole entries only: the range is widened to the entry boundaries it falls in"""
    starts = _entry_starts(lines)
    if (lines[only[0] - 1].startswith("|") or lines[only[1] - 1].startswith("|")
            or (only[1] < len(lines) and lines[only[1]].startswith("|"))):
        # a range that begins or ends at a table row, or ends just before one: a piece cut between table rows (see `cuts_by_bytes`) is whole entries as
        # it stands
        starts = sorted(set(starts) | {i for i, l in enumerate(lines, 1) if _is_row(l)})
    return max(x for x in starts if x <= only[0]), min([x - 1 for x in starts if x > only[1]] + [len(lines)])


SHOWN_NOTE = ("(lines marked [shown] are here only so the entry is whole: they are already read, or were not asked for. "
              "Write NO claim from a line marked [shown].)")


TABLE_NOTE = ("(this piece begins inside a table: the lines above its own, marked [shown], are the table's caption and column heads, here only so a row can be "
              "read. Write NO claim from a line marked [shown]; the claims of this piece stand on its own lines.)")


def _table_context(lines: list[str], a: int) -> list[int]:
    """The lines (not of the piece) that a piece beginning inside a table needs to be read: the table's first two lines (the column heads and the rule
    under them) and the caption lines above the table (up to two non-blank lines). [] when the piece does not begin inside a table."""
    if a < 2 or not lines[a - 1].startswith("|") or not lines[a - 2].startswith("|"):
        return []
    t = a - 1
    while t > 1 and lines[t - 2].startswith("|"):
        t -= 1
    out = [n for n in range(t, min(t + 2, a))]
    cap = [n for n in range(max(1, t - 2), t) if lines[n - 1].strip()]
    return cap + out


def build_brief(store: GraphStore, dirs: dict[str, Path], docs: list[str],
                max_bytes: int | None = None, shown: dict | None = None) -> tuple[str, list[dict]]:
    """The scout's brief for the named documents ("<repo>:<path>") and the list of pieces in it. With `max_bytes` the
    pieces are cut by bytes instead of by lines (see `cuts_by_bytes`)."""
    body, listing = [BRIEF_HEAD], []
    for spec in docs:
        repo, rel = spec.split(":", 1)
        only = None
        m = re.fullmatch(r"(.+)#L(\d+)-L(\d+)", rel)          # "<path>#L<first>-L<last>": only those lines
        if m:
            rel, only = m.group(1), (int(m.group(2)), int(m.group(3)))
        src = source_node(repo, dirs[repo], rel)
        lines = (dirs[repo] / rel).read_text(encoding="utf-8").splitlines()
        if max_bytes:
            f, l = _widened(lines, only) if only else (1, len(lines))
            cuts = cuts_by_bytes(lines, f, l, max_bytes) if lines else []
        else:
            cuts = pieces(lines)
            if only:
                first, last = _widened(lines, only)
                sub = pieces(lines[first - 1:last])
                cuts = [(a + first - 1, b + first - 1) for a, b in sub]
        for a, b in cuts:
            pid = f"{src['id']}@{src['attrs']['commit'][:10]}#L{a}-L{b}"   # the wording it was cut from
            listing.append({"piece": pid, "source": src, "repo": repo, "path": rel, "first": a, "last": b})
            sh = (shown or {}).get((repo, rel), ())
            has = any(n in sh for n in range(a, b + 1))
            ctx = _table_context(lines, a)
            body.append(f"\n===== PIECE {pid} =====\n(document {rel}, lines {a} to {b})\n" + (SHOWN_NOTE + "\n" if has else "")
                        + (TABLE_NOTE + "\n" if ctx else ""))
            body.extend(f"{n}| [shown] {lines[n - 1]}" for n in ctx)
            body.extend(f"{n}| {'[shown] ' if n in sh else ''}{lines[n - 1]}" for n in range(a, b + 1))
    body.append("\n===== END =====\nReturn the JSON now.")
    return "\n".join(body), listing


def build_briefs(store: GraphStore, dirs: dict[str, Path], docs: list[str], max_bytes: int, shown: dict | None = None) -> list[tuple[str, str, dict]]:
    """One brief for EACH piece of at most `max_bytes` bytes: (name, brief, the piece's listing entry), the name made from the
    document and its lines (`<document stem>.<6 of the path's hash>-L<first>-<last>`)."""
    _, listing = build_brief(store, dirs, docs, max_bytes, shown)
    out = []
    for l in listing:
        one = f"{l['repo']}:{l['path']}#L{l['first']}-L{l['last']}"
        brief, got = build_brief(store, dirs, [one], max_bytes, shown)
        assert [(g["first"], g["last"]) for g in got] == [(l["first"], l["last"])], "a piece must be cut the same alone"
        stem = Path(l["path"]).stem + "." + sha([l["repo"], l["path"]])[:6]       # two documents with one stem are told apart by their path
        out.append((f"{stem}-L{l['first']}-{l['last']}", brief, got[0]))
    return out


_ws = re.compile(r"\s+")


def git_text(repo_dir, commit: str, rel: str) -> str:
    """A file as it stood at one commit (not stripped: every line as written)."""
    import subprocess
    r = subprocess.run(["git", "-C", str(repo_dir), "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip())
    return r.stdout.decode("utf-8")


def _norm(s: str) -> str:
    return _ws.sub(" ", s).strip()


def claim_id(source_id: str, quote: str, text: str | None = None) -> str:
    """One statement of one document, one id: the document and the quoted words. Line numbers are
    left out so the id holds when lines are added above it. Two different claims resting on the same
    quoted words are told apart by their text (the second and later ones only)."""
    return "claim:" + sha([source_id, _norm(quote)] + ([_norm(text)] if text else []))


def claim_id_beside(source_id: str, quote: str, text: str, statement_kind: str, said_by,
                    inference: bool | None = None, lines: tuple | None = None) -> str:
    """The id of a claim that stands BESIDE an earlier one on the same quote: made from the source, the
    quote, the text, the kind and who said it (then also `inference`, then also the lines, only when
    the id before it is already taken by a claim that differs in that)."""
    key = [source_id, _norm(quote), _norm(text), statement_kind, said_by]
    if inference is not None:
        key.append(inference)
    if lines is not None:
        key.append(list(lines))
    return "claim:" + sha(key)


def entity_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9._/#@-]+", "-", name.strip().lower()).strip("-")
    return "entity:" + (slug or sha(name))


def _same_claim(attrs: dict, text: str, kind: str, said_by, inference: bool) -> bool:
    return (_norm(attrs.get("text") or "") == _norm(text) and attrs.get("statement_kind") == kind
            and attrs.get("said_by") == said_by and attrs.get("inference") == inference)


MIN_QUOTE_WORDS = 6


_words = re.compile(r"\w+")


def locate_quote(quote: str, lines: list[str], a: int, b: int) -> tuple[int, int] | None:
    """The smallest run of lines inside a..b that holds the quote, its words as whole tokens (runs of letters and digits;
    words, markup and punctuation between them ignored) in a row: never a piece that starts or ends inside a word. None when the quote is not
    on those lines. Found by code, not taken from the reader."""
    q = _words.findall(quote)
    if not q:
        return None
    flat = [(t, n) for n in range(a, b + 1) for t in _words.findall(lines[n - 1])]
    toks = [t for t, _ in flat]
    best = None
    for i in range(0, len(toks) - len(q) + 1):
        if toks[i:i + len(q)] == q:
            span = (flat[i][1], flat[i + len(q) - 1][1])
            if best is None or span[1] - span[0] < best[1] - best[0]:
                best = span
    return best


def check_claim(c: dict, lines: list[str], first: int, last: int) -> str | None:
    """None when the claim stands; otherwise the reason it is thrown out."""
    try:
        a, b = int(c["line_start"]), int(c["line_end"])
    except (KeyError, TypeError, ValueError):
        return "no line numbers"
    if not (first <= a <= b <= last):
        return f"lines {a}-{b} are outside the piece ({first}-{last})"
    quote = c.get("quote")
    if not isinstance(quote, str) or len(quote.split()) < MIN_QUOTE_WORDS:
        return f"no quote, or a quote of fewer than {MIN_QUOTE_WORDS} words"
    if locate_quote(quote, lines, a, b) is None:
        return "the quote is not on those lines word for word (whole words, in a row)"
    if not c.get("text"):
        return "no text"
    if c.get("statement_kind") not in schema.STATEMENT_KINDS:
        return f"statement_kind {c.get('statement_kind')!r} is not one of the kinds"
    if not isinstance(c.get("inference"), bool):
        return "inference is not true or false"
    return None


RETRY_TESTS = {"relocated": "the quote's words, whole and in a row, are on the lines of the piece, but not on the lines the reader gave "
                             "(or the reader gave no usable line numbers, or lines outside the piece): the claim's lines are the lines code finds"}


def retry_claim(c: dict, lines: list[str], first: int, last: int) -> tuple[dict, str] | None:
    """A claim the loader threw out, admitted again under a NAMED, EXACT test, or None. The one test, "relocated" (see RETRY_TESTS): the
    claim passes every other check (a quote of enough words, a text, a statement kind, an inference flag) and `locate_quote` (whole words
    in a row, the rule of the loader itself, nothing looser) finds its quote on the lines of the piece; its lines become the lines found.
    A claim thrown out for anything else (no quote, a short quote, no text, a kind not in the list) is not admitted: it stays listed."""
    quote = c.get("quote")
    if not isinstance(quote, str) or len(quote.split()) < MIN_QUOTE_WORDS or not c.get("text"):
        return None
    if c.get("statement_kind") not in schema.STATEMENT_KINDS or not isinstance(c.get("inference"), bool):
        return None
    found = locate_quote(quote, lines, first, last)
    if found is None:
        return None
    return {**c, "line_start": found[0], "line_end": found[1], "lines_as_returned": [c.get("line_start"), c.get("line_end")]}, "relocated"


# ---- the two marks (kept as Evaluations; the claim itself is never changed or dropped) -------------
RUBRIC_TEXT = "text against its lines v1: every figure in a claim's text stands on the lines of its own entry"
RUBRIC_SAID_BY = "said by v1: a claim given as Greg's has his name on its lines or the two lines above"
_figure = re.compile(r"[A-Za-z]*\d[\w]*(?:[.,]\d+)*")
_greg = re.compile(r"\b(?:Greg|his|he)\b", re.I)
_entry_start = re.compile(r"(#|- |\d+[.)] |\s*\|)")


def _figures(s: str) -> set[str]:
    return {m.group(0).replace(",", "").rstrip(".").lower() for m in _figure.finditer(s)}


def entry_range(lines: list[str], line_start: int) -> tuple[int, int]:
    """The entry a line belongs to: from the last line at or before it that is line 1, a heading, a
    top-level bullet, a numbered item or a table row, to the line before the next such line."""
    def starts(i):
        return i == 1 or bool(_entry_start.match(lines[i - 1]))
    first = line_start
    while first > 1 and not starts(first):
        first -= 1
    end = first
    while end < len(lines) and not starts(end + 1):
        end += 1
    return first, end


def marks_for(claim: dict, lines: list[str]) -> list[tuple[str, str, list[str], list[str], list[str]]]:
    """(rubric, what_was_checked, what_was_observed ...) for each mark the claim earns; empty when the
    checks observe nothing. Two checks by code."""
    at = claim["attrs"]
    a, b = at["line_start"], at["line_end"]
    out = []
    ef, el = entry_range(lines, a)
    on_entry = _figures("\n".join(lines[ef - 1:el]))
    missing = sorted(f for f in _figures(at["text"]) if f not in on_entry)
    if missing:
        out.append((RUBRIC_TEXT,
                    [f"the figures in the claim's text, against lines {ef}-{el} (its entry) of {at['source']} at {at['source_commit'][:10]}"],
                    ["figures in the text that are not on those lines: " + ", ".join(missing)],
                    ["whether the figure comes from another place in the document, or from the reader's own words"]))
    if at.get("said_by") == "Greg":
        lo = max(1, a - 2)
        if not _greg.search("\n".join(lines[lo - 1:b])):
            out.append((RUBRIC_SAID_BY,
                        [f"the claim's lines {a}-{b} and the two lines above ({lo}-{a - 1 if a > lo else a}) of {at['source']} at {at['source_commit'][:10]} for his name"],
                        ["the lines do not name him: no \"Greg\", \"his\" or \"he\" as a whole word on them"],
                        ["whether the substance is his rule restated in another voice"]))
    return out


METHOD = "tools.kgraph.extract"


def evaluation_nodes(claim: dict, lines: list[str], by: str, run: str | None = None) -> tuple[list[dict], list[dict]]:
    """The Evaluation nodes and EVALUATES links for what the two checks observe on one claim. The id
    carries the claim's revision, the rubric, the method, the reviewer and what was observed: the same
    check of the same revision is one node, and another reviewer's check of it is another."""
    nodes, edges = [], []
    for rubric, checked, observed, open_ in marks_for(claim, lines):
        eid = "eval:" + sha([claim["id"], claim["rev"], rubric, METHOD, "code:" + METHOD, observed])
        nodes.append({"id": eid, "type": "Evaluation", "attrs": {
            "rubric": rubric, "what_was_checked": checked, "what_was_observed": observed,
            "what_remains_open": open_,
            "check_type": "deterministic", "method": METHOD, "method_version": by,
            "claim_revision": claim["rev"], "input_hash": claim["content_sha"],
            "location": "tools/kgraph/extract.py",
            "scope": "the claim's own lines at its source_commit",
            "expected_observation": "nothing observed",
            "reviewer": by}})
        edges.append(link("EVALUATES", eid, claim["id"]))
        if run:
            edges.append(link("PRODUCED", run, eid))
    return nodes, edges


def _mark(store: GraphStore, claim_ids, lines: list[str], by: str, run: str | None) -> int:
    nodes, edges = [], []
    for cid in claim_ids:
        n, e = evaluation_nodes(store.node(cid), lines, by, run)
        new = {nd["id"] for nd in n if store.node(nd["id"]) is None}
        nodes += [nd for nd in n if nd["id"] in new]
        edges += [x for x in e if x["src"] in new or x["dst"] in new]
    if nodes:
        store.write(nodes, edges, written_by=by)
    return len(nodes)


def recheck(store: GraphStore, dirs: dict[str, Path]) -> dict:
    """The two marks for every claim already in the graph, each read at its own `source_commit`. An
    Evaluation is written only where something is observed, and one already there is not written again."""
    by = code_stamp(METHOD)
    cache: dict = {}
    rep = {"claims": 0, "no_lines_to_read": 0, "unreadable": [], "marks_written": 0, "already_marked": 0}
    nodes, edges = [], []
    for c in store.nodes("Claim"):
        at = c["attrs"]
        m = re.fullmatch(r"src:([^:@]+)(?:@[^:]+)?:(.+)", at.get("source") or "")
        if not (m and at.get("source_commit") and isinstance(at.get("line_start"), int) and m.group(1) in dirs):
            rep["no_lines_to_read"] += 1
            continue
        key = (m.group(1), m.group(2), at["source_commit"])
        if key not in cache:
            try:
                cache[key] = git_text(dirs[key[0]], key[2], key[1]).splitlines()
            except RuntimeError as e:
                cache[key] = None
                rep["unreadable"].append(f"{key[1]} at {key[2][:10]}: {e}")
        if cache[key] is None:
            continue
        rep["claims"] += 1
        n, e = evaluation_nodes(c, cache[key], by)
        for nd in n:
            if store.node(nd["id"]) is None:
                nodes.append(nd)
            else:
                rep["already_marked"] += 1
        edges += e
    have = {nd["id"] for nd in nodes}
    edges = [e for e in edges if e["src"] in have]       # an Evaluation already there is not linked again
    if nodes:
        store.write(nodes, edges, written_by=by)
    rep["marks_written"] = len(nodes)
    return rep


def _claims_blocks_spans(text: str) -> tuple[list[dict], list[tuple[int, int]], str]:
    """The whole claims JSON blocks of a message, where each stands (start, end in the stripped text), and the stripped text."""
    t = text.strip()
    blocks, spans, i = [], [], 0
    dec = json.JSONDecoder()
    while (i := t.find("{", i)) >= 0:
        try:
            d, e = dec.raw_decode(t[i:])
        except ValueError:
            i += 1
            continue
        if isinstance(d, dict) and isinstance(d.get("pieces"), list):
            blocks.append(d)
            spans.append((i, i + e))
            i += e
        else:
            i += 1
    return blocks, spans, t


def _claims_blocks_of(text: str) -> tuple[list[dict], str]:
    """EVERY whole claims JSON ({"pieces": [...]}, bare or in a code fence, with or without words around it) a reader's plain message
    holds, in the order written, and the text after the last whole one (what a message cut off at the output limit leaves of a block)."""
    blocks, spans, t = _claims_blocks_spans(text)
    return blocks, t[spans[-1][1]:] if spans else t


def _stretches(text: str) -> list[tuple[str, str]]:
    """The stretches of a message outside its whole blocks that hold `"piece` text (a block no parse takes, or one cut): [(where it stands, its text)].
    Before the first whole block, between two, and after the last."""
    blocks, spans, t = _claims_blocks_spans(text)
    cuts = [0] + [x for sp in spans for x in sp] + [len(t)]
    out = []
    for k in range(0, len(cuts), 2):
        seg = t[cuts[k]:cuts[k + 1]]
        if '"piece' in seg:
            n = k // 2
            where = ("before the first whole block" if n == 0 else f"after whole block {n}" if n == len(spans) else f"between whole blocks {n} and {n + 1}") if spans \
                else "in a message with no whole block"
            out.append((where, seg))
    return out


def _claims_json_of(text: str) -> dict | None:
    """The first whole claims JSON a reader's plain message holds, or None (see `_claims_blocks_of` for all of them)."""
    blocks, _ = _claims_blocks_of(text)
    return blocks[0] if blocks else None


class Taken(list):
    """What `take` returns: [(piece id, claims in the JSON)], with `.stated` (piece id -> the count the reader's hand-back states, or
    None) and `.passed_over` (the newer claims-JSON messages that were not this answer: (position, [their piece ids]))."""
    stated: dict
    passed_over: list
    also_held: list        # the other pieces the same (whole) message held entries for: named, never taken
    blocks_in_message: int  # how many whole claims JSON blocks the message taken from held (1 when it held one)
    unparsed: list         # the messages with JSON that does not parse, for other pieces: (position, [piece ids])
    cut_off: list          # the messages cut off at the output limit that were the answer for other pieces: (position, [piece ids they name])


_RANGES = r"L\d+-L\d+(?:\s*(?:,|and|&)\s*L\d+-L\d+)*"
_COUNTS = r"(\d+(?:\s*(?:,|and|&)\s*\d+)*)\s+claims"


def _stated_counts(handbacks: list[str], wanted: list[str], deal: list[str] | None = None) -> dict:
    """The count of claims the reader's hand-backs state for each piece (the newest statement wins: a hand-back that corrects
    an earlier count is later). A statement is a line range, or several joined by `and`, `,` or `&`, and the count or counts that
    follow it up to the next range: "L11028-L11110 and L11300-L11345: 80 and 70 claims" states 80 for the first and 70 for the
    second (counts and ranges in the same order). Where the counts cannot be told apart (two ranges, one count; one range, two
    counts) nothing is stated: None, never another piece's figure."""
    stated = {}
    for text in handbacks:
        for line in text.splitlines():
            ms = list(re.finditer(_RANGES, line))
            for i, m in enumerate(ms):
                tail = line[m.end():ms[i + 1].start() if i + 1 < len(ms) else len(line)]
                hit = re.search(_COUNTS, tail)
                if not hit or "Tool calls" in tail[:hit.end()]:
                    continue
                rs = re.findall(r"L\d+-L\d+", m.group(0))
                cs = [int(x) for x in re.findall(r"\d+", hit.group(1))]
                for j, r in enumerate(rs):
                    if len(rs) == len(cs):
                        stated[r] = cs[j]
                    else:
                        stated.setdefault(r, None)           # cannot be told: never another piece's figure; an earlier clear statement stays
    out = {}
    every = list(dict.fromkeys(list(wanted) + list(deal or [])))          # the asked pieces and every piece of the reader's deal
    rng = {w: (re.search(r"#?(L\d+-L\d+)$", w) or [None, None])[1] for w in every}
    for w in wanted:
        m = rng[w]
        # a hand-back names a line range and no document: two pieces of the deal with one range (two documents) cannot be told apart
        out[w] = stated.get(m) if m and sum(1 for v in rng.values() if v == m) == 1 else None
    return out


def take(transcript, pieces_file, out, deal: list[str] | None = None) -> Taken:
    """A reader's answer, taken from its transcript: the newest plain (assistant text) message that is the claims JSON for exactly
    the pieces of `pieces_file` (the <brief>.pieces.json `prompt` wrote), written to `out`. Returns (piece id, number of claims) for
    each piece. A whole message that holds an entry for each piece asked for (each once) beside entries for other pieces
    (a reader that answered two pieces in ONE JSON) gives only the asked pieces' entries, and the others are named in `.also_held`.
    A newer claims JSON for other pieces (a reader answers several pieces, one message each) is passed over and named in
    `.passed_over`, with its position; a message cut off at the output limit that was the answer for OTHER pieces is named in
    `.cut_off` and blocks nothing. Refused, and nothing written, when: the message cut off at the output limit is the answer for
    a piece asked for (it names it) and is newer than the answer (an older, smaller answer is never taken in its place); no message is claims JSON at all (a
    reader that composed its answer in its thinking writes nothing); or no JSON names exactly the pieces (it names a piece the
    pieces file does not, or leaves one out). `.stated` holds the count each hand-back states for each piece; a count that
    differs from the JSON's is printed, not refused: the JSON is what is loaded. `deal`: the ids of every piece dealt to this reader (the
    stated counts are told apart against all of them, not only the asked piece's).
    EVERY message that ended at the output limit is treated as cut, whatever its text holds; a message that did not end there and holds
    `"piece` text no JSON parse takes is named as one that does not parse. Either one that names no piece, or an asked one, is refused for the
    asked piece and no older answer is taken in its place (the refusal names the older whole answer, so that it is seen, not lost)."""
    import gzip
    wanted = [p["piece"] for p in json.loads(Path(pieces_file).read_text(encoding="utf-8"))]
    opener = gzip.open if str(transcript).endswith(".gz") else open
    found, handbacks, pos = [], [], 0          # found: (position, whole blocks, the piece ids a cut-off tail names or None)
    with opener(transcript, "rt", encoding="utf-8") as fh:
        for ln in fh:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            msg = r.get("message") or {}
            c = msg.get("content")
            if r.get("type") != "assistant" or not isinstance(c, list):
                continue
            for it in c:
                if it.get("type") == "tool_use" and it.get("name") == "SubagentHandback":
                    handbacks.append(str((it.get("input") or {}).get("message", "")))
                if it.get("type") != "text" or not isinstance(it.get("text"), str):
                    continue
                pos += 1
                blocks, rest = _claims_blocks_of(it["text"])
                cut, stretches = None, _stretches(it["text"])
                names = [x for _, seg in stretches for x in re.findall(r'"piece"\s*:\s*"([^"]+)"', seg)]
                tail = f"after whole block {len(blocks)}" if blocks else "in a message with no whole block"
                inner = [w for w, _ in stretches if w != tail]           # before or between whole blocks: a malformed block that is not the cut one
                if msg.get("stop_reason") == "max_tokens":              # EVERY message that ended at the output limit is cut, whatever it holds
                    cut = {"names": names, "why": "was cut off at the output limit" + (f" and holds claims JSON that does not parse ({'; '.join(inner)})" if inner else ""),
                           "where": [w for w, _ in stretches] or ["at its end"]}
                elif stretches:                                         # not cut, and JSON that no parse takes, wherever it stands in the message
                    cut = {"names": names, "why": "holds claims JSON that does not parse (" + "; ".join(w for w, _ in stretches) + "; it may hold an answer)",
                           "where": [w for w, _ in stretches]}
                if blocks or cut is not None:
                    found.append((pos, blocks, cut))
    if not found:
        raise schema.Refused("no message of the transcript is claims JSON at all (a reader that composed its answer in its "
                             "thinking writes nothing): the pieces " + ", ".join(w.rsplit("#", 1)[-1] for w in wanted) + " have no answer")
    passed, why, cut_off, unparsed = [], None, [], []
    def _earlier_whole(position):
        """the older messages that hold a whole block for an asked piece (named in a refusal: never taken in the place of the newer one)"""
        return [pos for pos, bl, _ in found if pos < position and any(isinstance(p, dict) and p.get("piece") in wanted for b in bl for p in b["pieces"])]
    for position, blocks, cut in reversed(found):                   # newest message first
        if cut is not None:
            named = [str(i).rsplit("#", 1)[-1] for i in cut["names"]]
            if not cut["names"] or any(i in wanted for i in cut["names"]):
                older = _earlier_whole(position)
                raise schema.Refused(
                    f"the reader's message {position} of its plain messages {cut['why']} and "
                    + ("names no piece" if not cut["names"] else "names a piece asked for")
                    + ": it may be the answer for a piece asked for, so no older answer is taken in its place"
                    + (f" (a whole answer stands at message {', '.join(str(x) for x in older)}: its message ended with a tool call and its JSON parsed whole, "
                       "but it cannot be shown that this newer message is not the same piece answered again)" if older else "")
                    + ": read the piece again as smaller pieces")
            (cut_off if "output limit" in cut["why"] else unparsed).append((position, named))      # for other pieces only: named, and it blocks nothing
        entries = [p for b in blocks for p in b["pieces"]]
        ids = [p.get("piece") if isinstance(p, dict) else None for p in entries]
        if not blocks:
            continue
        gone = [w.rsplit("#", 1)[-1] for w in wanted if w not in ids]
        dup = any(sum(1 for p in b["pieces"] if isinstance(p, dict) and p.get("piece") == w) > 1 for b in blocks for w in wanted)   # an asked piece twice in a block
        extra = list(dict.fromkeys(str(i).rsplit("#", 1)[-1] if i is not None else "an entry that is not an object or names no piece"
                                   for i in ids if i not in wanted))
        if not gone and not dup:
            for w in wanted:                                        # one piece written in two blocks of ONE message: the same words once, never a pick
                same = [p for p in entries if isinstance(p, dict) and p.get("piece") == w]
                if len(same) > 1 and any(json.dumps(x, sort_keys=True) != json.dumps(same[0], sort_keys=True) for x in same[1:]):
                    raise schema.Refused(f"the message {position} of the reader's plain messages names {w.rsplit('#', 1)[-1]} twice with different "
                                         "claims: read the piece again, one answer for it")
            kept, seen = [], set()
            for p in entries:
                if isinstance(p, dict) and p.get("piece") in wanted and p["piece"] not in seen:
                    seen.add(p["piece"])
                    kept.append(p)
            used = [b for b in blocks if any(isinstance(p, dict) and p.get("piece") in wanted for p in b["pieces"])]
            if len(blocks) == 1 and not extra:
                d = blocks[0]
            else:
                d = {**used[0], "pieces": kept}
            Path(out).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            res = Taken((p["piece"], len(p.get("claims") or [])) for p in d["pieces"])
            res.stated = _stated_counts(handbacks, [p["piece"] for p in d["pieces"]], deal)
            res.passed_over = passed
            res.unparsed = unparsed
            res.cut_off = cut_off
            res.also_held = extra
            res.blocks_in_message = len(blocks)
            return res
        passed.append((position, [str(i).rsplit("#", 1)[-1] for i in ids]))
        if why is None:
            why = (f"the newest claims JSON names {', '.join(extra) or 'no piece'} (not in the pieces file) and leaves out "
                   f"{', '.join(gone) or 'no piece'} (missing from it)" + ("; it names a piece twice" if dup else ""))
    if why is None:
        why = "the only messages that name pieces were cut off at the output limit, for " + ", ".join(i for _, ids in cut_off for i in ids)
    raise schema.Refused("no message of the transcript is the claims JSON for exactly the pieces of the pieces file: " + why)


def _prepare_piece(dirs, piece) -> dict:
    """Everything a piece needs, checked: raises Refused before anything is written."""
    m = re.fullmatch(r"(src:([^:@]+):(.+))@([0-9a-f]{10})#L(\d+)-L(\d+)", str(piece.get("piece", "")))
    if not m:
        raise schema.Refused(f"a returned piece has no usable id: {str(piece.get('piece'))}")
    sid, repo, rel, cut_at = m.group(1), m.group(2), m.group(3), m.group(4)
    if repo not in dirs:
        raise schema.Refused(f"a returned piece names {repo}, which is not a checkout given here")
    first, last = int(m.group(5)), int(m.group(6))
    if (Path(dirs[repo]) / rel).exists():
        src = source_node(repo, dirs[repo], rel)
    else:
        # The file is not in the working copy (the checkout's head sits elsewhere): the Source is the
        # file AT THE COMMIT THE PIECE NAMES, from `git show <commit>:<path>`.
        try:
            src = source_node_at(repo, dirs[repo], rel, cut_at)
        except RuntimeError as e:
            raise schema.Refused(f"the piece names {rel} of {repo} at commit {cut_at}: {e}")
    read_at = src["attrs"]["commit"]
    if read_at[:10] == cut_at and (Path(dirs[repo]) / rel).exists():
        lines = (dirs[repo] / rel).read_text(encoding="utf-8").splitlines()
    else:
        # The file has changed since the brief was cut (the decisions file is added to all the
        # time). The read is checked against the file AS IT STOOD when it was cut, and each claim
        # says which wording it was read from. The grounding check reads the words again later.
        # each failure gets its own reason: a commit the checkout lacks (git says nothing and returns 1), a commit git
        # cannot read, and a file that cannot be read at a commit it does hold
        r = subprocess.run(["git", "-C", str(dirs[repo]), "rev-parse", "--verify", "-q", cut_at + "^{commit}"],
                           capture_output=True, text=True)
        if r.returncode == 1 and not r.stderr.strip():
            raise schema.Refused(f"the brief of {rel} was cut at commit {cut_at}, which this checkout of {repo} "
                                 f"{CUT_AT_NOT_HELD}")
        if r.returncode != 0:
            raise schema.Refused(f"the brief of {rel} was cut at commit {cut_at}, which git could not read in this "
                                 f"checkout of {repo}: {r.stderr.strip()}")
        read_at = r.stdout.strip()
        try:
            lines = git_text(dirs[repo], read_at, rel).splitlines()
        except RuntimeError as e:
            raise schema.Refused(f"the brief of {rel} was cut at commit {cut_at}, which this checkout of {repo} holds, "
                                 f"but the file cannot be read at it: {e}")
    return {"piece": piece, "sid": sid, "repo": repo, "rel": rel, "first": first, "last": last,
            "src": src, "read_at": read_at, "lines": lines}


def load_result(store: GraphStore, dirs: dict[str, Path], result: dict, run: str,
                expected_pieces: list[dict] | None = None, retry_thrown_out: bool = False) -> dict:
    """Write what the scout returned. `run` is its AgentRun id (it must already be in the graph).
    Every piece of the answer is checked (its id, its commit) before anything is written: an answer that
    is refused writes nothing. `expected_pieces` (the list `prompt` wrote beside the brief) makes a Task
    line, state open, for each piece of the brief that the answer left out."""
    if store.node(run) is None or store.node(run)["type"] != "AgentRun":
        raise schema.Refused(f"{run} is not an AgentRun of the graph: record the run first")
    by = code_stamp("tools.kgraph.extract")
    prepared = [_prepare_piece(dirs, piece) for piece in result.get("pieces", [])]
    report = {"pieces": 0, "claims_written": 0, "thrown_out": 0, "entities": 0, "marks": 0, "per_piece": [], "thrown_details": [], "admitted": []}
    for pp in prepared:
        piece, sid, rel, first, last = pp["piece"], pp["sid"], pp["rel"], pp["first"], pp["last"]
        src, read_at, lines = pp["src"], pp["read_at"], pp["lines"]
        nodes, edges, thrown, beside, identical = [src], [], 0, 0, 0
        seen_ent, taken, new_claims = set(), {}, []
        for n, c in enumerate(piece.get("claims", [])):
            why = check_claim(c, lines, first, last)
            if why and retry_thrown_out:
                again = retry_claim(c, lines, first, last)
                if again:
                    report["admitted"].append({"piece": piece["piece"], "index": n, "test": again[1], "reason_before": why})
                    c, why = {**again[0], "admitted_by_test": again[1]}, None
            if why:
                report["thrown_details"].append({"piece": piece["piece"], "index": n, "reason": why, "claim": c})
                thrown += 1
                tid = "task:thrown-out:" + sha([sid, first, last, n, c])
                nodes.append({"id": tid, "type": "Task", "attrs": {
                    "text": f"A claim the scout returned for {rel} lines {first}-{last} was not written: {why}.",
                    "state": "blocked", "reason": why, "returned": c, "source": sid, "piece": piece["piece"]}})
                edges.append(link("PRODUCED", run, tid))
                continue
            ra, rb = int(c["line_start"]), int(c["line_end"])
            a, b = locate_quote(c["quote"], lines, ra, rb)       # the smallest run of lines holding the quote
            kind, said_by, inf, text = c["statement_kind"], c.get("said_by"), c["inference"], c["text"]
            # A different wording never revises a claim: the plain id stands when no claim has it or the
            # claim that has it says the same; otherwise this one is a second claim beside the first.
            ladder = [claim_id(sid, c["quote"]), claim_id_beside(sid, c["quote"], text, kind, said_by),
                      claim_id_beside(sid, c["quote"], text, kind, said_by, inf),
                      claim_id_beside(sid, c["quote"], text, kind, said_by, inf, (a, b))]
            cid, skip = None, False
            for cand in ladder:
                held = taken.get(cand)
                if held is not None:                              # an earlier return of this piece
                    if _same_claim(held["attrs"], text, kind, said_by, inf):
                        if (held["attrs"]["line_start"], held["attrs"]["line_end"]) == (a, b):
                            skip = True                           # the same return twice: one claim
                            break
                        continue
                    continue
                ex = store.node(cand)
                if ex is None or _same_claim(ex["attrs"], text, kind, said_by, inf):
                    cid = cand
                    break
            if skip:
                identical += 1
                continue
            if cid is None:                                       # cannot happen: the last id holds the lines
                raise schema.Refused(f"no id is free for a claim of {rel} lines {a}-{b}")
            if cid != ladder[0]:
                beside += 1
            attrs = {"text": text, "statement_kind": kind, "inference": inf,
                     "said_by": said_by, "said_on": c.get("said_on"),
                     "source": sid, "source_commit": read_at,
                     "line_start": a, "line_end": b, "lines_as_returned": [ra, rb], "quote": c["quote"],
                     "proposer": said_by, "knowledge_time": c.get("said_on"),
                     "extracted_by": run, **({"admitted_by_test": c["admitted_by_test"]} if c.get("admitted_by_test") else {})}
            taken[cid] = {"attrs": attrs}
            nodes.append({"id": cid, "type": "Claim", "attrs": attrs})
            new_claims.append(cid)
            edges.append(link("SUPPORTS", sid, cid, line_start=a, line_end=b))
            edges.append(link("PRODUCED", run, cid))
            for name in (c.get("mentions") or []):
                if not isinstance(name, str) or not name.strip():
                    continue
                eid = entity_id(name)
                if eid not in seen_ent and store.node(eid) is None:
                    nodes.append({"id": eid, "type": "Entity", "attrs": {
                        "name": name.strip(), "entity_kind": "named in a document", "aliases": []}})
                    report["entities"] += 1
                seen_ent.add(eid)
                edges.append(link("MENTIONS", cid, eid))
        uniq = {}
        for nd in nodes:
            uniq[nd["id"]] = nd
        euniq = {}
        for e in edges:
            euniq[e["id"]] = e
        store.write(list(uniq.values()), list(euniq.values()), written_by=by)
        report["marks"] += _mark(store, new_claims, lines, by, run)
        # Greg, 2026-11-24: no new claim is tied to a tastytrade platform issue. What belongs to the
        # platform is marked here, piece by piece as it is loaded, so that nothing made later can rest on it.
        from . import platform_scope
        report["marked_as_tastytrade_platform"] = report.get("marked_as_tastytrade_platform", 0) + platform_scope.mark(store, dirs)["new"]
        written = len(new_claims)
        report["pieces"] += 1
        report["claims_written"] += written
        report["thrown_out"] += thrown
        report["per_piece"].append({"piece": piece["piece"], "claims_written": written, "thrown_out": thrown,
                                    "second_claims_on_the_same_quote": beside,
                                    "identical_returns_in_one_piece": identical})
    if expected_pieces is not None:
        got = {pp["piece"]["piece"] for pp in prepared}
        nodes, edges = [], []
        for ex in expected_pieces:
            if ex["piece"] in got:
                continue
            tid = "task:piece-not-returned:" + sha([ex["piece"], run])
            attrs = {"text": f"The brief held {ex['path']} lines {ex['first']}-{ex['last']}; the answer of {run} has nothing for "
                             "that piece (no claim and no empty entry), so it is not read.",
                     "state": "open", "reason": "the piece is not in the answer", "piece": ex["piece"]}
            try:
                s0 = source_node(ex["repo"], dirs[ex["repo"]], ex["path"])
                nodes.append(s0)
                attrs["source"] = s0["id"]
            except (RuntimeError, KeyError):
                pass
            nodes.append({"id": tid, "type": "Task", "attrs": attrs})
            edges.append(link("PRODUCED", run, tid))
            if "source" in attrs:
                edges.append(link("DEPENDS_ON", tid, attrs["source"]))
        if nodes:
            store.write(nodes, edges, written_by=by)
        report["pieces_left_out_by_the_answer"] = sum(1 for n in nodes if n["type"] == "Task")
    return report


def coverage(store: GraphStore, dirs: dict[str, Path]) -> dict:
    """One Task line for each document in scope: which lines have been read into claims, and what is
    left. A document not read yet is written down as not read, never passed over in silence."""
    by = code_stamp("tools.kgraph.extract")
    claims_by_source: dict[str, list[dict]] = {}
    for c in store.nodes("Claim"):
        if c["attrs"].get("source"):
            claims_by_source.setdefault(c["attrs"]["source"], []).append(c)
    nodes, edges = [], []
    out = {"read": 0, "changed_since_read": 0, "not_read": 0, "lines_read": 0, "lines_not_read": 0, "documents": []}
    for d in documents(dirs):
        try:
            src = source_node(d["repo"], dirs[d["repo"]], d["path"])
        except RuntimeError as e:
            out["documents"].append({**d, "state": "not a committed file", "why": str(e)})
            continue
        cl = claims_by_source.get(src["id"], [])
        read_at = sorted({c["attrs"].get("source_commit") for c in cl if c["attrs"].get("source_commit")})
        now_at = src["attrs"]["commit"]
        last_line = max((c["attrs"]["line_end"] for c in cl), default=0)
        if not cl:
            state, bucket = "not_extracted", "not_read"
            text = f"{d['path']} ({d['repo']}, {d['lines']} lines) has not been read into claims yet."
        elif now_at in read_at:
            state, bucket = "done", "read"
            text = f"{d['path']} ({d['repo']}, {d['lines']} lines): {len(cl)} claims read from it as it stands now."
        else:
            state, bucket = "open", "changed_since_read"
            text = (f"{d['path']} ({d['repo']}, {d['lines']} lines): {len(cl)} claims were read from an earlier "
                    f"wording (up to line {last_line}); the file has changed since and the new lines are not read.")
        tid = f"task:extract:{d['repo']}:{d['path']}"
        nodes += [src, {"id": tid, "type": "Task", "attrs": {
            "text": text, "state": state, "source": src["id"], "lines": d["lines"], "claims": len(cl),
            "read_at_commits": read_at, "file_now_at_commit": now_at, "last_line_with_a_claim": last_line}}]
        edges.append(link("DEPENDS_ON", tid, src["id"]))
        out[bucket] += 1
        out["lines_read" if state == "done" else "lines_not_read"] += d["lines"]
        out["documents"].append({**d, "state": state, "claims": len(cl)})
    store.write(nodes, edges, written_by=by)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    sub.add_parser("plan")
    p = sub.add_parser("prompt")
    p.add_argument("--doc", action="append", required=True, help="<repo>:<path>")
    p.add_argument("--out", required=True, help="the brief file; with --max-bytes a FOLDER, one brief and one pieces file in it for each piece")
    p.add_argument("--max-bytes", type=int, help="cut the document (or the #L<first>-L<last> range) into pieces of at most this many bytes, whole entries only")
    p = sub.add_parser("load")
    p.add_argument("--result", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--pieces", help="the <brief>.pieces.json that `prompt` wrote")
    p = sub.add_parser("take")
    p.add_argument("--transcript", required=True, help="the reader's transcript (.jsonl or .jsonl.gz)")
    p.add_argument("--pieces", required=True, help="the <brief>.pieces.json that `prompt` wrote")
    p.add_argument("--out", required=True)
    sub.add_parser("coverage")
    sub.add_parser("recheck")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    if a.verb == "take":
        try:
            got = take(a.transcript, a.pieces, a.out)
            for pid, n in got:
                m = got.stated.get(pid)
                print(f"{pid}  claims {n}  hand-back states " + ("not stated" if m is None else f"{m}" + ("  differs: the JSON is what is loaded" if m != n else "")))
            for position, ids in got.passed_over:
                print(f"passed over a newer claims JSON (plain message {position}) for {', '.join(ids)}")
            if got.blocks_in_message > 1:
                print(f"taken from one of {got.blocks_in_message} whole claims JSON blocks in one message")
            if got.also_held:
                print("the same message also held entries for " + ", ".join(got.also_held) + " (not taken here: take them from their own pieces file)")
            for position, ids in got.cut_off:
                print(f"a message was cut off at the output limit (plain message {position}), the answer for "
                      + (", ".join(ids) or "a piece it did not get to name") + ": not this piece's answer, read it again as smaller pieces")
        except schema.Refused as e:
            print(f"REFUSED: {e}", file=sys.stderr)
            return 2
        return 0
    if a.verb == "plan":
        docs = documents(dirs)
        for d in docs:
            print(f"{d['lines']:>6} lines {d['bytes']:>8} bytes  {d['repo']}:{d['path']}")
        print(f"{sum(d['lines'] for d in docs)} lines, {sum(d['bytes'] for d in docs)} bytes in {len(docs)} documents")
    elif a.verb == "prompt" and a.max_bytes:
        d = Path(a.out)
        made = build_briefs(store, dirs, a.doc, a.max_bytes)
        names = [d / (name + ".txt") for name, _, _ in made]
        have = [str(f) for f in names if f.exists() or Path(str(f) + ".pieces.json").exists()]
        if have or len(set(names)) != len(names):
            print("REFUSED: not overwriting " + (", ".join(have) or "two pieces with one name") + ": nothing was written", file=sys.stderr)
            return 2
        d.mkdir(parents=True, exist_ok=True)
        done = []
        for name, brief, l in made:
            f = d / (name + ".txt")
            f.write_text(brief, encoding="utf-8")
            Path(str(f) + ".pieces.json").write_text(json.dumps(
                [{**{k: v for k, v in l.items() if k != "source"}, "source_id": l["source"]["id"]}], indent=1) + "\n", encoding="utf-8")
            done.append({"out": str(f), "bytes": len(brief.encode()), "piece": l["piece"], "first": l["first"], "last": l["last"]})
        print(json.dumps({"pieces": done}, indent=1))
    elif a.verb == "prompt":
        brief, listing = build_brief(store, dirs, a.doc)
        Path(a.out).write_text(brief, encoding="utf-8")
        Path(str(a.out) + ".pieces.json").write_text(json.dumps(
            [{**{k: v for k, v in l.items() if k != "source"}, "source_id": l["source"]["id"]} for l in listing],
            indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"out": a.out, "bytes": len(brief.encode()), "pieces": [
            {k: v for k, v in l.items() if k != "source"} for l in listing]}, indent=1))
    elif a.verb == "load":
        text = Path(a.result).read_text(encoding="utf-8")
        start, end = text.find("{"), text.rfind("}")
        exp = json.loads(Path(a.pieces).read_text(encoding="utf-8")) if a.pieces else None
        print(json.dumps(load_result(store, dirs, json.loads(text[start:end + 1]), a.run, exp), indent=1))
    elif a.verb == "recheck":
        print(json.dumps(recheck(store, dirs), indent=1))
    elif a.verb == "coverage":
        out = coverage(store, dirs)
        print(json.dumps({k: v for k, v in out.items() if k != "documents"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
