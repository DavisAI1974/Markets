"""The one research file in the graph (Greg, 2026-12-01: "whatever file they go into should be the only file that we use for the research results so we
don't waste time and effort relitigating things"; "Do your graph plan.").

`ALL_RESEARCH_IN_ONE_PLACE.md` is the only file used for research results. Nothing is deleted from the graph and no claim is set over another: a result has
ONE home, and the older copies of it say where it went. A claim that is an older copy is MARKED: one MEMBER_OF link from the claim to the one file's
document node (the Source node), with the reason in words and the entry id of the one file where its origin pointer names one. A marked claim stays in the
graph, addressable by its id, and `grounding` still follows it to its file and line; the text built from the graph does not write it as a line and says at
its foot how many it left out of each document.

WHICH CLAIMS, decided from the files themselves (no list is typed here):
  (a) every claim of a document that carries, at its head (its first 20 lines), the line `> RESEARCH RESULTS ARE KEPT IN ONE FILE`, the document as it
      stands at its current commit (a claim read before the line was written is still a copy of what the line is about);
  (b) every claim of the decisions file whose source lines fall inside one line range the one file names as an entry's origin (`Record: DEC L10396-10491,
      L10500-10553` and the like: every `DEC L<a>-<b>` and `DEC L<a>`, and the `L<c>-<d>` after it in the same list), the lines read as they stood at the
      commit the one file names for them (`line numbers as of markets-data <commit>`): a claim read at that commit uses its own lines; a claim read at
      another is found there by its quote, whole and once: by the exact search, and only where the quote is nowhere by it, with every run of white space
      on both sides one space (a quote that runs over a line end; "once" is said of the exact string where that is found, else of the collapsed one);
      a claim not found once is listed, not marked.
  NEVER MARKED (left, listed with the reason, and in every text as it is): a claim whose `said_by` names Greg in any form, or whose text or quote names him, or
  whose kind is a decision; and every claim whose kind is not a RESULT: only `measurement` is taken as one (but see the test trade day below).

  MARKED ONLY WHERE THE ONE FILE HOLDS ITS FIGURES: every figure of two digits or more in the claim's text and quote (dates and rule names taken out, a
  thousands comma not counted) stands in the one file at its current commit; a claim with one that does not is left, with those figures (the list of such
  claims is the list of what is owed to the one file); a claim with no such figure cannot be compared and is left. This is a match of DIGITS, not of meaning.

  TRADE DAY 2023-10-18, THE TEST: a claim the rules reach that names it, and is not his and not a decision, is marked whatever its kind and figures, with
  its own reason (`kept_for`: test_day) so it is counted apart from the results read in the one file; with a figure not in the one file it is on the owed
  list too, with no figure written (code cannot tell which figure is that trade day's).

  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] mark [--list FOLDER]
      refuses until the one file has been read into the graph at its current commit (so no result is ever without a home in the text); makes the marks;
      prints how many it marked for each document; writes the list (one JSON line each) to FOLDER/research-home-marks-<n>.jsonl. Run again it writes no
      link again; a new list only where a line of it differs (a mark, a reason, or a document passed over). A document it cannot read, or whose path is gone,
      is printed and listed with its count of claims, and so are the sources of a repository not checked out, the claims with no source and the claims of the
      decisions file that lie outside every range.
  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] list     what would be marked, and what is left and why; writes nothing
  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] test-day     the claims that name the test trade day and stay in a text, one line each
      with no word or figure of theirs, then the counts; writes nothing
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from collections import Counter
from pathlib import Path

from . import schema
from .extract import _norm, git_text, repo_dirs, source_node
from .sources import code_stamp, link
from .store import GraphStore

WORK = "tasks/family-research-20261022/research-union-current"
HOME = f"{WORK}/ALL_RESEARCH_IN_ONE_PLACE.md"
DEC = f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
HEAD_LINE = "> RESEARCH RESULTS ARE KEPT IN ONE FILE"
HEAD_LINES = 20
RULE = "research result, kept in ALL_RESEARCH_IN_ONE_PLACE.md since 2026-12-01, Greg's word"
KEPT_IN = "ALL_RESEARCH_IN_ONE_PLACE.md"

_DEC_LIST = re.compile(r"DEC\s+((?:L\d+(?:-\d+)?)(?:\s*,\s*L\d+(?:-\d+)?)*)")
_RANGE = re.compile(r"L(\d+)(?:-(\d+))?")
_ENTRY = re.compile(r"^- ([A-Z]+-\d+)\b")
_AS_OF = re.compile(r"line numbers as of markets-data `([0-9a-f]{7,40})`")


def dec_pointers(home_lines: list[str]) -> tuple[str | None, list[tuple[int, int, str | None, int]]]:
    """(the commit the one file says its DEC line numbers are of, [(first, last, the entry id the pointer stands in, the line of the pointer)])."""
    commit = None
    for l in home_lines:
        m = _AS_OF.search(l)
        if m:
            commit = m.group(1)
            break
    out = []
    entry = None
    for n, l in enumerate(home_lines, 1):
        m = _ENTRY.match(l)
        if m:
            entry = m.group(1)
        for lst in _DEC_LIST.finditer(l):
            for r in _RANGE.finditer(lst.group(1)):
                a = int(r.group(1))
                b = int(r.group(2)) if r.group(2) else a
                out.append((a, b, entry, n))
    return commit, out


def _head_of(repo_dir, commit: str, path: str) -> str:
    """The first lines of a file as it stood at a commit (bytes read with replacement: a source that is not text has no head line)."""
    import subprocess
    r = subprocess.run(["git", "-C", str(repo_dir), "show", f"{commit}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else ""


def _head_carries(text: str) -> bool:
    return any(l.startswith(HEAD_LINE) for l in text.splitlines()[:HEAD_LINES])


def _flat(text_lines: list[str]):
    text = "\n".join(text_lines)
    starts = [0]
    for ln in text_lines:
        starts.append(starts[-1] + len(ln) + 1)
    return text, starts


def _spaced(text_lines: list[str]):
    """The same file with every run of white space, line ends and indents among them, one space (extract._norm, as `grounding` reads a quote):
    (the text, where each line that holds anything starts in it, those lines' numbers)."""
    nums = [n for n, l in enumerate(text_lines, 1) if _norm(l)]
    text, starts = _flat([_norm(text_lines[n - 1]) for n in nums])
    return text.replace("\n", " "), starts, nums


def _places(quote: str, text: str) -> list[int]:
    """Every point of a text the quote begins at."""
    out, k = [], text.find(quote) if quote else -1
    while k >= 0:
        out.append(k)
        k = text.find(quote, k + 1)
    return out


def _place_of(quote: str, exact, spaced) -> tuple[tuple[int, int] | None, int]:
    """(the lines a quote stands on, how many times it is found). The exact search comes first; only a quote that is NOWHERE by it is
    looked for with white space collapsed on both sides (a quote that runs over a line end). The lines are told only when it is found ONCE."""
    for (text, starts, nums), q in ((exact, quote), (spaced, _norm(quote))):
        at = _places(q, text)
        if at:
            break
    if len(at) != 1:
        return None, len(at)
    first, last = (bisect.bisect_right(starts, k) - 1 for k in (at[0], at[0] + len(q) - 1))
    return (nums[first], nums[last]), 1


# trade day 2023-10-18, the test, in the forms it is written in (with its list forms: "Oct 2, 3, 17 and 18", "2023-10-02, -03, -17, -18")
TEST_DAY = re.compile(r"2023-10-18|20231018|\bOct(?:ober)?\.?[ -]*18\b|\b18[ -]+Oct(?:ober)?\b|(?<![\d-])10-18(?![\d-])|(?<![\d/])10/18(?![\d/])"
                      r"|(?:\bOct(?:ober)?\.? +|\b2023-10-)\d\d?(?:\s*(?:,|/|and|&)\s*(?:and )?(?:-|10-)?\d\d?)*\s*(?:,|/|and|&)\s*(?:and )?(?:-|10-)?18\b", re.I)
TEST_DAY_WHY = ("it carries a figure of trade day 2023-10-18, the test, which is not copied into the one file and stays unseen until Greg says; "
                "reachable by its id")
TEST_DAY_OWED_WHY = ("one or more of its figures is not in the one file; which of them is that trade day's cannot be told by code, so none is written: "
                     "owed to the one file, or a figure about the build")
LEFT_CODES = ("said_by_greg", "names_greg", "decision", "kind", "figures_owed", "no_figure")
RESULT_KINDS = ("measurement",)     # a counted or measured figure, with its units and what it was measured on: a RESULT. Every other kind is left (below).
_GREG = re.compile(r"\bGreg\b", re.I)     # in any case: the graph holds "GREG" and "greg" too


_MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)"
_NOT_A_FIGURE = re.compile(rf"\d{{4}}-\d{{2}}-\d{{2}}(?:\s*(?:,|/|and)\s*-\d{{2}}(?!\d))*|\b20\d{{6}}\b|\b{_MONTHS}\b\.? +\d{{1,2}}\b|(?<![\d-])10-(?:02|03|17|18)(?![\d-])"   # dates
                           r"|\b[A-Z]{1,5}-?\d{1,3}\b"                          # rule and entry names: CL07, CX15, D-01
                           r"|\bL\d+(?:-\d+)?\b"                                 # line numbers
                           r"|\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")              # commit ids
_FIGURE = re.compile(r"(?<![A-Za-z_\d])(?<!\d[.,])(?:\d{1,2}(?::\d{2})+|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")     # a time of day is one figure


def figures(text: str) -> list[str]:
    """The figures of two digits or more a text holds, each once, in the order they stand, its dates and rule names taken out; a thousands comma is dropped,
    so a figure written with it and without it is the same figure."""
    found = (m.group(0).replace(",", "") for m in _FIGURE.finditer(_NOT_A_FIGURE.sub(" ", text)))
    return list(dict.fromkeys(f for f in found if len(f.replace(".", "")) >= 2))


_DAY_HEAD = r"(?:\b2023-10-|\bOct(?:ober)?\.? +|(?<![\d-])10-)"
_DAY_SEP = r"\s*(?:, and|,|/|\||and|&)\s*(?:and )?(?:2023-10-|Oct(?:ober)?\.? +|10-|-)?"
# trade days written together, the first with its month: all dates, none a figure
_DAY_LIST = re.compile(_DAY_HEAD + r"\d\d?(?!\d)(?:" + _DAY_SEP + r"(?:0?2|0?3|17|18)(?![\d,.]\d|\d))+", re.I)
# a research trade day (the 2nd, 3rd or 17th) in a list that ends in the 18th, or a run of exactly four slash-separated figures (the counts of 2026-11-23)
_BESIDE = re.compile(_DAY_HEAD + r"(?:0?2|0?3|17)(?!\d)(?:" + _DAY_SEP + r"\d\d?(?!\d))*?" + _DAY_SEP + r"18(?!\d)"
                     r"|(?<![\d,./])(?<!/ )\d[\d,]*(?:\.\d+)?(?: */ *\d[\d,]*(?:\.\d+)?){3}(?![\d,.]*\d| */ *\d)", re.I)
_RUN_OR_LINE = re.compile(r"\b(?:runs?|lines?)[ :-]+\d[\d,]*(?:\s*(?:,|and|to|-)\s*\d+(?![\d,.]\d|\d))*", re.I)


def test_day_facts(words: str) -> tuple[bool, bool]:
    """Two facts of a claim that names the test trade day, neither of them a figure of it: (does it hold a figure other than a date, a time of day, a run
    number, a line number or a commit id; does it name a research trade day beside it). The first is the figure rule of `figures` (two digits or more; dates,
    rule names, line references and commit ids out) with lists of trade days, "run N" and "line N" numbers and times of day taken out as well."""
    rest = _RUN_OR_LINE.sub(" ", TEST_DAY.sub(" ", _DAY_LIST.sub(" ", words)))
    return any(":" not in f for f in figures(rest)), bool(_BESIDE.search(words))


test_day_facts.__test__ = False     # its name begins with test_: it is no check


def test_day_left(store: GraphStore, d: dict) -> list[dict]:
    """The claims that name the test trade day and are not marked (they stay in a text): counted, not changed. No word or figure of theirs is in a row."""
    marked = {m["claim"] for m in d["marks"]}
    group = {x["claim"]: f"left: {x['left_for']}" for x in d["left"]}
    group.update({x["claim"]: "not located" for x in d["not_located"]})
    rows = []
    for c in store.nodes("Claim"):
        a = c["attrs"]
        words = (a.get("text") or "") + " \n " + (a.get("quote") or "")
        if c["id"] in marked or not TEST_DAY.search(words):
            continue
        other, beside = test_day_facts(words)
        rows.append({"claim": c["id"], "kind": a.get("statement_kind"), "source": a.get("source"),
                     "at": f"{a['source']}:{a.get('line_start')}" if a.get("source") else "no source",
                     "group": group.get(c["id"], "not reached by the rules"), "other figure": "yes" if other else "no",
                     "research trade day beside it": "yes" if beside else "no"})
    return sorted(rows, key=lambda r: (r["at"], r["claim"]))


test_day_left.__test__ = False


def _print_test_day_left(rows: list[dict]) -> None:
    for r in rows:
        print(f"{r['claim']} | {r['kind']} | {r['at']} | {r['group']} | other figure: {r['other figure']} | research trade day beside it: "
              f"{r['research trade day beside it']}")
    print(f"{len(rows)} claims name trade day 2023-10-18 and stay in a text")
    for name, key in (("group", "group"), ("kind", "kind"), ("other figure", "other figure"), ("research trade day beside it", "research trade day beside it"),
                      ("source document", "source")):
        for v, n in sorted(Counter(r[key] or "no source" for r in rows).items()):
            print(f"by {name}  {v}: {n}")


def held_reason(a: dict, held: set[str]) -> tuple[str, str, list[str]] | None:
    """None when every figure of a claim (text and quote) is among the one file's; else (why code, the reason in words, the figures not found)."""
    mine = figures((a.get("text") or "") + " \n " + (a.get("quote") or ""))
    if not mine:
        return "no_figure", "it holds no figure that can be compared with the one file", []
    missing = [f for f in mine if f not in held]
    if missing:
        return "figures_owed", f"these figures of it are not in the one file: {', '.join(missing)}: owed to the one file, or a figure about the build", missing
    return None


def left_reason(a: dict) -> tuple[str, str] | None:
    """None when a claim may be marked; else (why code, the reason in words). A claim is LEFT, never marked, where (1) its `said_by` names Greg in any form
    ("Greg", "Greg Davis, 2026-11-29, as recorded ...", "Markets CLAUDE.md ... quotes Greg ..."), or (2) its text or quote names him, or (3) its kind is a
    decision, or (4) its kind is not a kind of result: only `measurement` is taken as a result; a rule, a statement of state, a plan, a question, a slip
    and a definition are left, and so is any kind this code does not know. A claim left stays in every text as it is."""
    if _GREG.search(a.get("said_by") or ""):
        return "said_by_greg", "said_by names Greg: his words are never marked"
    if _GREG.search((a.get("text") or "") + " " + (a.get("quote") or "")):
        return "names_greg", "its text or quote names Greg (it may restate his words): left"
    kind = a.get("statement_kind")
    if kind == "decision":
        return "decision", "a decision (it may be his, and it stands beside the result): left"
    if kind not in RESULT_KINDS:
        return "kind", f"its kind is {kind!r}, not a result (only a measurement is taken as a result): left"
    return None


def due(store: GraphStore, dirs: dict) -> dict:
    """What would be marked and what is left: {"marks": [...], "greg": [...], "not_located": [...], "documents": {...}, "home": {...}}. Nothing is written."""
    root = Path(dirs["markets-data"])
    home = source_node("markets-data", root, HOME)
    home_lines = (root / HOME).read_text(encoding="utf-8").splitlines()
    dec_commit, pointers = dec_pointers(home_lines)
    held = set(figures("\n".join(home_lines)))     # the figures the one file holds, as it stands at its current commit
    claims = store.nodes("Claim")
    marks, left, not_located = [], [], []
    # (a) the documents that carry the head line
    heads, skipped, gone = {}, [], []
    unchecked: dict[str, list[int]] = {}     # repository not checked out -> [its sources, their claims]
    stands = Counter(c["attrs"].get("source") for c in claims)     # how many claims stand on each document: said for every document passed over
    for src in store.nodes("Source"):
        a = src["attrs"]
        parts = src["id"].split(":", 2)
        repo, path = (parts[1], a.get("path")) if len(parts) == 3 else (None, None)
        if src["id"] == home["id"]:
            continue
        if not repo or not path or repo not in dirs:
            name = "markets-data@..." if str(repo).startswith("markets-data@") else repo if repo and path else "no repository or path in its record"
            n = unchecked.setdefault(name, [0, 0])
            n[0], n[1] = n[0] + 1, n[1] + stands[src["id"]]
            continue
        if not (Path(dirs[repo]) / path).exists():
            gone.append({"passed_over": "path not there", "document": path, "source": src["id"], "claims": stands[src["id"]],
                         "why": "its path is not there, so its head is not read for the head line"})
            continue
        try:
            cur = source_node(repo, dirs[repo], path)
        except (RuntimeError, OSError) as e:
            skipped.append({"passed_over": "skipped", "document": path, "source": src["id"], "claims": stands[src["id"]], "why": str(e)})
            continue
        if _head_carries(_head_of(dirs[repo], cur["attrs"]["commit"], path)):
            heads[src["id"]] = path
    # (b) the decisions file's claims inside a pointer's range
    dec_src = source_node("markets-data", root, DEC)["id"]
    exact = spaced = None
    if dec_commit and pointers:
        dec_lines = git_text(root, dec_commit, DEC).splitlines()
        exact = (*_flat(dec_lines), range(1, len(dec_lines) + 1))
        spaced = _spaced(dec_lines)
    per_doc: dict[str, int] = {}
    owed_test_day = []     # marked for the test trade day AND with a figure not in the one file: on the owed list too, with no figure
    outside = 0     # claims of the decisions file that are located and lie in no range the one file names: not reached, and counted
    for c in claims:
        a = c["attrs"]
        sid = a.get("source")
        if sid in heads:
            row = {"claim": c["id"], "document": heads[sid], "why": "its document carries the head line " + HEAD_LINE, "entries": []}
        elif sid == dec_src and exact is not None:
            if str(a.get("source_commit", "")).startswith(dec_commit[:7]):
                place = (a["line_start"], a["line_end"])
            else:
                place, times = _place_of(a.get("quote") or "", exact, spaced)
            if place is None:
                not_located.append({"claim": c["id"], "document": DEC,
                                    "why": (f"its quote stands in {times} places of the decisions file as it stood at {dec_commit}, so its place there is not told" if times
                                            else f"its quote is not in the decisions file as it stood at {dec_commit}, by the exact search or with white space collapsed")})
                continue
            inside = [p for p in pointers if p[0] <= place[0] and place[1] <= p[1]]
            if not inside:
                outside += 1
                continue
            row = {"claim": c["id"], "document": DEC, "why": f"its lines {place[0]}-{place[1]} (of {dec_commit}) fall inside a range the one file names as an entry's origin",
                   "entries": sorted({p[2] for p in inside if p[2]})}
        else:
            continue
        why = left_reason(a)
        # a claim that names the test trade day is kept out of a text whatever its kind and whether the one file holds its figures; his words and a decision are not
        if (why is None or why[0] == "kind") and TEST_DAY.search((a.get("text") or "") + " \n " + (a.get("quote") or "")):
            marks.append({**row, "kept_for": "test_day", "kept_why": TEST_DAY_WHY})
            per_doc[row["document"]] = per_doc.get(row["document"], 0) + 1
            not_held = held_reason(a, held)
            if not_held and not_held[2]:
                owed_test_day.append({"claim": c["id"], "document": row["document"], "kept_for": "test_day", "owed": True, "why": TEST_DAY_OWED_WHY})
            continue
        if why:
            left.append({**row, "left_for": why[0], "left_why": why[1], "statement_kind": a.get("statement_kind")})   # `why` stays why it was reached
            continue
        not_held = held_reason(a, held)
        if not_held:
            left.append({**row, "left_for": not_held[0], "left_why": not_held[1], "statement_kind": a.get("statement_kind"),
                         **({"figures_not_found": not_held[2], "owed": True} if not_held[2] else {})})
            continue
        marks.append(row)
        per_doc[row["document"]] = per_doc.get(row["document"], 0) + 1
    greg = [x for x in left if x["left_for"] in ("said_by_greg", "names_greg")]
    return {"marks": marks, "left": left, "greg": greg, "not_located": not_located, "documents": per_doc, "skipped_documents": skipped, "gone_documents": gone,
            "owed_test_day": owed_test_day, "outside_ranges": outside, "no_source": sum(1 for c in claims if not c["attrs"].get("source")),
            "unchecked_repositories": [{"passed_over": "repository not checked out", "repository": k, "sources": v[0], "claims": v[1],
                                        "why": "its documents are not read for the head line: the repository is not checked out here"}
                                       for k, v in sorted(unchecked.items())],
            "home": {"source": home["id"], "commit": home["attrs"]["commit"], "dec_commit": dec_commit, "pointers": len(pointers)}}


def _home_read(store: GraphStore, home: dict) -> int:
    return sum(1 for c in store.nodes("Claim")
               if c["attrs"].get("source") == home["id"] and str(c["attrs"].get("source_commit", "")) == home["attrs"]["commit"])


def mark(store: GraphStore, dirs: dict, list_to: Path | None = None) -> dict:
    """Mark every claim `due` names. Refused, with nothing written, until the one file is read into the graph at its current commit."""
    root = Path(dirs["markets-data"])
    home = source_node("markets-data", root, HOME)
    n = _home_read(store, home)
    if n == 0:
        raise schema.Refused(f"{HOME} has not been read into the graph at its current commit ({home['attrs']['commit'][:10]}): no claim of the graph stands on it, "
                             "so a result marked as kept there would have no home in the text. Read it first (read_driver plan-read, take-all, load-all).")
    d = due(store, dirs)
    edges = [link("MEMBER_OF", m["claim"], home["id"], rule=RULE, why=m["why"], kept_in=KEPT_IN, entries=m["entries"], document=m["document"],
                  **{k: m[k] for k in ("kept_for", "kept_why") if k in m})
             for m in d["marks"]]
    res = store.write([], edges, written_by=code_stamp("tools.kgraph.research_home"))
    listed = None
    if list_to is not None:
        body = "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in d["marks"] + d["owed_test_day"] + [{**g, "left": True} for g in d["left"]]
                       + [{**x, "left": True} for x in d["not_located"]] + d["skipped_documents"] + d["gone_documents"]
                       + [{"passed_over": "outside every range", "document": DEC, "claims": d["outside_ranges"], "why": _outside_why(d["home"]["dec_commit"])}]
                       + d["unchecked_repositories"] + [{"passed_over": "no source", "claims": d["no_source"], "why": NO_SOURCE_WHY}])
        folder = Path(list_to)
        folder.mkdir(parents=True, exist_ok=True)
        files = sorted(folder.glob("research-home-marks-*.jsonl"), key=lambda p: int(re.search(r"-(\d+)\.jsonl$", p.name).group(1)))
        if files and files[-1].read_text(encoding="utf-8") == body:
            listed = files[-1]
        else:
            listed = folder / f"research-home-marks-{(int(re.search(r'-(\d+)[.]jsonl$', files[-1].name).group(1)) + 1) if files else 1}.jsonl"
            listed.write_text(body, encoding="utf-8")
    return {"marked": len(edges), "by_document": d["documents"], "greg_left": len(d["greg"]), "left_by_reason": {k: sum(1 for x in d["left"] if x["left_for"] == k) for k in LEFT_CODES},
            "left_by_document": {doc: sum(1 for x in d["left"] if x["document"] == doc) for doc in {x["document"] for x in d["left"]}}, "not_located": len(d["not_located"]),
            "written": res, "list": str(listed) if listed else None, "home_claims": n,
            "skipped_documents": d["skipped_documents"], "gone_documents": d["gone_documents"],
            "outside_ranges": d["outside_ranges"], "home": d["home"], "unchecked_repositories": d["unchecked_repositories"], "no_source": d["no_source"],
            "test_day": _test_day_count(d["marks"]), "owed_test_day": d["owed_test_day"]}


NO_SOURCE_WHY = "a claim that names no document: neither rule can reach it"


def _outside_why(dec_commit: str | None) -> str:
    return f"located in the decisions file as it stood at {dec_commit}, outside every range the one file names: the rule does not reach them"


def _test_day_count(marks: list[dict]) -> int:
    return sum(1 for m in marks if m.get("kept_for") == "test_day")


def _print_test_day(n: int, owed: list[dict]) -> None:
    print(f"trade day 2023-10-18  {n} of the marked claims name it and are kept out of a text under that reason; {len(owed)} of them have a figure that is not in "
          "the one file (on the owed list, no figure written)")


def _print_passed_over(d: dict) -> None:
    """One line for each thing passed over: a document whose head was not read, and the claims no rule reaches."""
    for x in d["skipped_documents"]:
        print(f"skipped, not read for the head line  {x['source']} ({x['claims']} claims): {x['why']}")     # the source's id names its repository
    for x in d["gone_documents"]:
        print(f"path not there  {x['source']} ({x['claims']} claims): {x['why']}")
    for x in d["unchecked_repositories"]:
        print(f"repository not checked out  {x['repository']} ({x['sources']} sources, {x['claims']} claims): {x['why']}")
    print(f"no source  ({d['no_source']} claims): {NO_SOURCE_WHY}")
    print(f"outside every range  {DEC} ({d['outside_ranges']} claims): {_outside_why(d['home']['dec_commit'])}")
    print(f"{len(d['skipped_documents'])} documents skipped, {len(d['gone_documents'])} whose path is not there")


def kept(store: GraphStore) -> dict[str, dict]:
    """claim id -> the mark (its link's attrs) for every claim marked as an older copy of a result kept in the one file."""
    def make():
        return {e["src"]: dict(e["attrs"], home=e["dst"]) for e in store.edges("MEMBER_OF") if e["attrs"].get("kept_in")}
    return store.memo("research_home: kept", make)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("mark")
    p.add_argument("--list", help="a folder: the list of marks is written there as research-home-marks-<n>.jsonl")
    sub.add_parser("list")
    sub.add_parser("test-day")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    try:
        if a.verb == "mark":
            r = mark(store, dirs, Path(a.list) if a.list else None)
            _print_passed_over(r)
            _print_test_day(r["test_day"], r["owed_test_day"])
            for doc, n in sorted(r["by_document"].items()):
                print(f"{n:6d} claims marked  {doc}")
            for doc, n in sorted(r["left_by_document"].items()):
                print(f"{n:6d} claims left  {doc}")
            print(f"{r['marked']} claims marked in all; left: {r['left_by_reason']['said_by_greg']} whose said_by names Greg, {r['left_by_reason']['names_greg']} whose text or quote names him, "
                  f"{r['left_by_reason']['decision']} decisions, {r['left_by_reason']['kind']} of a kind that is not a result, {r['left_by_reason']['figures_owed']} with a figure "
                  f"that is not in the one file, {r['left_by_reason']['no_figure']} with no figure to compare; {r['not_located']} not located and left; links written {r['written']}")
            if r["list"]:
                print(f"the list is in {r['list']}")
        elif a.verb == "test-day":
            _print_test_day_left(test_day_left(store, due(store, dirs)))
        else:
            d = due(store, dirs)
            _print_passed_over(d)
            _print_test_day(_test_day_count(d["marks"]), d["owed_test_day"])
            for doc, n in sorted(d["documents"].items()):
                print(f"{n:6d} claims would be marked  {doc}")
            by = {k: sum(1 for x in d["left"] if x["left_for"] == k) for k in LEFT_CODES}
            print(f"{len(d['marks'])} in all; left: {by['said_by_greg']} whose said_by names Greg, {by['names_greg']} whose text or quote names him, {by['decision']} decisions, "
                  f"{by['kind']} of a kind that is not a result, {by['figures_owed']} with a figure that is not in the one file, {by['no_figure']} with no figure to compare; {len(d['not_located'])} not located and left; the one file's origin pointers: {d['home']['pointers']} "
                  f"(DEC lines of {d['home']['dec_commit']})")
    except schema.Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
