"""The reading of a whole document into the graph as one kept driver: three commands, whatever the number of pieces.

  python3 -m tools.kgraph.read_driver plan-read --doc <repo>:<path>[#L<a>-L<b>] --max-bytes N --out <dir> --readers K | --pieces-per-reader N --first-run NNNN [--only-unread]
      makes the pieces as `extract prompt --max-bytes` does (one brief and one pieces file each) and deals them, in order, to K readers
      (reader 1 gets piece 1, reader 2 piece 2, ... round and round, so each reader's list is in the document's order): one file a
      reader, `reader-run-NNNN.json`, the piece files it reads in order and the run number it is recorded under (first-run, first-run + 1 ...).
      --only-unread: the lines the graph already holds claims for AT THE DOCUMENT'S CURRENT COMMIT (the lines each claim cites) are not cut;
      EVERY other line is offered again: only a stretch of blank lines and pure rule lines (`---`) alone is named and skipped, each range
      printed (LEFT OUT <document> L<a>-L<b>: reason). Without it every line of the range is dealt.
      Many documents as one deal: --docs-file F (one `<repo>:<path>[#L<a>-L<b>]` a line, whole documents and ranges together) in place of
      --doc, and --pieces-per-reader N (each reader gets N pieces in a row, of whatever documents) in place of --readers K;
      --all-unread writes that docs file itself from the coverage rule (every document not read, whole; every document changed since it was
      read, the lines of today's text no claim cites: a claim read at an earlier commit cites the lines where its quote is found today, by the
      named tests "exact" and "white space") into <out>/docs-unread.txt and prints the counts of documents, lines, pieces and readers.
  python3 -m tools.kgraph.read_driver left-out --all-unread | --doc <repo>:<path>[#L<a>-L<b>] | --docs-file F
      lists what the plan does not offer: each line of an uncited stretch that holds fewer than six words in all (no quote of six words can stand
      on it: a reader writes no claim on a [shown] line) as `KEPT ON RECORD <document> L<n>: "<the words>" (...): <reason>`, and each stretch of
      blank or rule lines as `LEFT OUT`. Nothing is dropped in silence and none is called read: the stretch is set aside by the document's own
      text and the claims' lines, worked out at every plan, so when a neighbouring line stops being cited (or the document changes) the stretch
      holds more words and is offered again.
  python3 -m tools.kgraph.read_driver take-all --dir <dir> --transcripts <folder | NNNN=file ...> --out <graph/reads folder>
      `extract take` for every dealt piece, from its own reader's transcript; one line a piece, taken (with its claims) or refused (with
      the reason); never stops at a refusal; a refused piece is listed to be read again. A taken piece is written as
      `run-NNNN-<piece name>.json` in --out.
  python3 -m tools.kgraph.read_driver load-all --dir <dir> --reads <folder>
      `extract load` for every taken piece, in the document's order, one line a piece (claims written, thrown out), then the pieces of
      the deal that are still not loaded. Writes into the graph given (--graph-dir): a scratch copy unless it is the real run.
      EVERY claim the loader refuses is written beside its read, with its whole JSON, the piece, the run and the reason, as
      `run-NNNN-<piece name>.thrown-out.json` (never written over). --retry-thrown-out admits again, under the named exact test
      "relocated" (the quote's words, whole and in a row, are on the piece's lines but not on the lines the reader gave), the claims that
      test admits, and says which test admitted each.
  python3 -m tools.kgraph.read_driver thrown-out --reads <graph/reads> [--from-graph] [--write-files] [--retry-thrown-out]
      lists every claim ever thrown out (the `.thrown-out.json` files and, with --from-graph, the graph's own `task:thrown-out:` Tasks):
      count by reason, by run, by piece, and how many each named test would admit; --write-files writes the graph's ones beside their reads;
      --retry-thrown-out loads those a named test admits and writes which test admitted each (`retried.json`). The rest stay listed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import extract, research_home, schema
from .store import GraphStore


def _deal_file(d: Path, run: int) -> Path:
    return d / f"reader-run-{run:04d}.json"


def _held_lines(store: GraphStore, source_id: str, commit: str) -> list[tuple[int, int]]:
    """The lines the graph holds claims for at `commit`: the union of the lines each claim cites (its own line_start to line_end), as
    ranges. Not a span from a run's first claim to its last: a piece a run was given and lost leaves its lines uncited."""
    cited = set()
    for n in store.nodes("Claim"):
        a = n["attrs"]
        if a.get("source") == source_id and str(a.get("source_commit", "")) == commit:
            cited.update(range(a["line_start"], a["line_end"] + 1))
    out = []
    for i in sorted(cited):
        if out and i == out[-1][1] + 1:
            out[-1] = (out[-1][0], i)
        else:
            out.append((i, i))
    return out


_RULE = re.compile(r"\s*(-{3,}|\*{3,}|_{3,}|={3,})\s*")


def _unread_ranges(first: int, last: int, held: list[tuple[int, int]], text_lines: list[str]) -> tuple[list[tuple[int, int]], list[dict]]:
    """(the ranges to read, every range left out and why). The lines of first..last no claim cites are the gaps; EVERY gap is read,
    except one made only of blank lines and pure rule lines (`---`), which has nothing to read and is named and skipped."""
    gaps, cur = [], first
    for a, b in sorted(held):
        if b < cur or a > last:
            continue
        if a > cur:
            gaps.append((cur, a - 1))
        cur = max(cur, b + 1)
    if cur <= last:
        gaps.append((cur, last))
    out, left = [], []
    for a, b in gaps:
        body = text_lines[a - 1:b]
        if all(not x.strip() or _RULE.fullmatch(x) for x in body):
            kinds = "blank lines" if all(not x.strip() for x in body) else "blank lines and rule lines"
            left.append({"first": a, "last": b, "kind": "blank", "reason": f"{b - a + 1} uncited line(s), only {kinds}: nothing to read"})
            continue
        words = sum(len(x.split()) for x in body if x.strip() and not _RULE.fullmatch(x))
        if words < extract.MIN_QUOTE_WORDS:
            # A quote is copied from the lines a claim cites and a reader writes no claim on a line marked [shown], so a quote stands on
            # uncited lines only: a stretch of fewer than six words in all cannot carry one. Kept on record, with its words, not offered.
            left.append({"first": a, "last": b, "kind": "short", "words": words,
                         "lines": [{"line": n, "words": text_lines[n - 1].strip(), "count": len(text_lines[n - 1].split())}
                                   for n in range(a, b + 1) if text_lines[n - 1].strip()],
                         "reason": f"{b - a + 1} uncited line(s) holding {words} word(s) in all, fewer than six: no quote of six words can stand "
                                   "on them; kept on record, offered again when a neighbouring line stops being cited (the stretch then holds more)"})
        else:
            out.append((a, b))
    return out, left


def _spec(dirs: dict, doc: str) -> tuple[str, str, int, int, list[str]]:
    repo, rel = doc.split(":", 1)
    m = re.fullmatch(r"(.+)#L(\d+)-L(\d+)", rel)
    path, rng = (m.group(1), (int(m.group(2)), int(m.group(3)))) if m else (rel, None)
    lines = (Path(dirs[repo]) / path).read_text(encoding="utf-8").splitlines()
    first, last = rng or (1, len(lines))
    return repo, path, first, last, lines


def _located_lines(store: GraphStore, source_id: str, commit: str, text_lines: list[str]) -> tuple[set, dict]:
    """The lines of the document AS IT STANDS cited by its claims: a claim read at this commit cites its own lines; a claim read at an
    EARLIER commit cites the lines where its quote is found in today's text, by the first of two named tests that finds it: "exact"
    (the quote is a substring of the text) and "white space" (the same after every run of white space, line breaks included, is one
    space). A quote found by neither cites nothing (its lines stay to be read). A quote found in MORE THAN ONE place cites none of them (no
    one place is the claim's: its lines stay to be read) and is listed with every place (`_located_detail`). Never a looser match.
    Returns (the lines, counts)."""
    cited, n, _ = _located_detail(store, source_id, commit, text_lines)
    return cited, n


def _located_detail(store: GraphStore, source_id: str, commit: str, text_lines: list[str]) -> tuple[set, dict, list]:
    """`_located_lines` and, third, one record for each claim whose quote is in more than one place of today's text: the claim, its quote, the
    test, and every place as (first line, last line)."""
    import bisect
    text = "\n".join(text_lines)
    starts = [0]
    for ln in text_lines:
        starts.append(starts[-1] + len(ln) + 1)
    flat, idx = [], []                                   # the text with white space collapsed, and each char's offset in `text`
    prev_space = False
    for i, ch in enumerate(text):
        sp = ch.isspace()
        if sp and prev_space:
            continue
        flat.append(" " if sp else ch)
        idx.append(i)
        prev_space = sp
    flat = "".join(flat)

    def every(hay: str, needle: str) -> list[int]:
        out, k = [], hay.find(needle)
        while k >= 0:
            out.append(k)
            k = hay.find(needle, k + 1)
        return out

    cited, n, several = set(), {"this commit": 0, "exact": 0, "white space": 0, "not found": 0, "in more than one place": 0}, []
    for c in store.nodes("Claim"):
        a = c["attrs"]
        if a.get("source") != source_id:
            continue
        if str(a.get("source_commit", "")) == commit:
            cited.update(range(a["line_start"], a["line_end"] + 1))
            n["this commit"] += 1
            continue
        q = a.get("quote") or ""
        spans, how = [], None
        if q and (ks := every(text, q)):
            spans, how = [(k, k + len(q) - 1) for k in ks], "exact"
        elif q.strip() and (ks := every(flat, " ".join(q.split()))):
            ln = len(" ".join(q.split()))
            spans, how = [(idx[k], idx[min(k + ln - 1, len(idx) - 1)]) for k in ks], "white space"
        if not spans:
            n["not found"] += 1
            continue
        places = [(bisect.bisect_right(starts, lo), bisect.bisect_right(starts, hi)) for lo, hi in spans]
        if len(places) > 1:
            n["in more than one place"] += 1
            several.append({"claim": c["id"], "quote": research_home.KEPT_OUT if c["id"] in research_home.kept(store) else q,   # printed and logged
                            "test": how, "places": places})
            continue
        n[how] += 1
        cited.update(range(places[0][0], places[0][1] + 1))
    return cited, n, several


def _disposition_rows(documents: list[dict], not_committed: list[dict], left_out: list[dict]) -> list[dict]:
    """One record for each line a plan prints about a line of a document: LEFT OUT (blank or rule lines), KEPT ON RECORD (each line of an uncited stretch
    of fewer than six words, with its words and reason), QUOTE IN SEVERAL PLACES (the claim, its quote, every place) and NOT A COMMITTED FILE."""
    rows = [{"kind": "not a committed file", "document": f"{x['repo']}:{x['path']}", "reason": x["why"]} for x in not_committed]

    def stretch(doc, l):
        if l.get("kind") == "short":
            for x in l["lines"]:
                rows.append({"kind": "kept on record", "document": doc, "line": x["line"], "words": x["words"], "word_count": x["count"],
                             "stretch": [l["first"], l["last"]], "stretch_words": l["words"], "reason": l["reason"]})
        else:
            rows.append({"kind": "left out", "document": doc, "first": l["first"], "last": l["last"], "reason": l["reason"]})
    for x in documents:
        doc = f"{x['repo']}:{x['path']}"
        for l in x["left_out"]:
            stretch(doc, l)
        for q in x["several_places"]:
            rows.append({"kind": "quote in several places", "document": doc, "claim": q["claim"], "test": q["test"], "places": q["places"], "quote": q["quote"],
                         "reason": "none of the places is cited: the lines of every place stay to be read"})
    for l in left_out:
        stretch(l.get("document", ""), l)
    return rows


def _several_line(doc: str, q: dict) -> str:
    return (f"QUOTE IN SEVERAL PLACES {doc} claim {q['claim']} found by the test \"{q['test']}\" at " + ", ".join(f"L{a}-L{b}" for a, b in q["places"])
            + f" (none is cited: the lines of every place stay to be read): \"{q['quote']}\"")


def _to_ranges(lines: set) -> list[tuple[int, int]]:
    out = []
    for i in sorted(lines):
        if out and i == out[-1][1] + 1:
            out[-1] = (out[-1][0], i)
        else:
            out.append((i, i))
    return out


def unread_documents(store: GraphStore, dirs: dict) -> dict:
    """What `extract coverage` calls not read or changed since read, as `<repo>:<path>#L<a>-L<b>` lines: a document not read at all, whole;
    a document changed since it was read, the lines of today's text no claim cites (located as `_located_lines` says); a document read at its
    current commit, the lines of it no claim cites (a document none are left of is read). Nothing is written. A document that is not a committed file is listed with its reason, not dropped."""
    specs, docs, bad = [], [], []
    for d in extract.documents(dirs):
        try:
            src = extract.source_node(d["repo"], dirs[d["repo"]], d["path"])
        except RuntimeError as e:
            bad.append({**d, "why": str(e)})
            continue
        cl = [c for c in store.nodes("Claim") if c["attrs"].get("source") == src["id"]]
        now = src["attrs"]["commit"]
        text_lines = (Path(dirs[d["repo"]]) / d["path"]).read_text(encoding="utf-8").splitlines()
        if not cl:
            state, ranges, left, n, several = "not read", [(1, len(text_lines))] if text_lines else [], [], {}, []
        elif any(str(c["attrs"].get("source_commit", "")) == now for c in cl):
            # read at its current commit: the lines no claim cites are still checked (as --only-unread does), each range offered or listed
            # with its reason; a document with none is read
            cited, n, several = _located_detail(store, src["id"], now, text_lines)
            ranges, left = _unread_ranges(1, len(text_lines), _to_ranges(cited), text_lines)
            if not ranges and not left:
                continue
            state = "read, lines no claim cites"
        else:
            cited, n, several = _located_detail(store, src["id"], now, text_lines)
            ranges, left = _unread_ranges(1, len(text_lines), _to_ranges(cited), text_lines)
            state = "changed since read"
        lines = sum(b - a + 1 for a, b in ranges)
        docs.append({"repo": d["repo"], "path": d["path"], "state": state, "lines": lines, "of": len(text_lines), "left_out": left, "located": n, "several_places": several})
        specs += [f"{d['repo']}:{d['path']}#L{a}-L{b}" for a, b in ranges]
    return {"specs": specs, "documents": docs, "not_committed": bad}


def deal_pieces(pieces: list, readers: int | None, pieces_per_reader: int | None, first_run: int) -> dict:
    """run -> its pieces, in order: round and round to `readers`, or `pieces_per_reader` in a row (a reader's pieces may be of
    several documents)."""
    if (readers is None) == (pieces_per_reader is None):
        raise schema.Refused("exactly one of --readers and --pieces-per-reader is given")
    if (readers or pieces_per_reader) < 1:
        raise schema.Refused("--readers and --pieces-per-reader are at least 1")
    if readers:
        deal = {first_run + i: [] for i in range(readers)}
        for i, p in enumerate(pieces):
            deal[first_run + i % readers].append(p)
        return deal
    return {first_run + j: pieces[j * pieces_per_reader:(j + 1) * pieces_per_reader] for j in range(-(-len(pieces) // pieces_per_reader))}


def plan_read(store: GraphStore, dirs: dict, doc, max_bytes: int, out: Path, readers: int | None, first_run: int, only_unread: bool = False,
              pieces_per_reader: int | None = None) -> dict:
    """`doc`: one `<repo>:<path>[#L<a>-L<b>]` or a list of them (whole documents and ranges together). See the module's docstring."""
    specs, left_out = [doc] if isinstance(doc, str) else list(doc), []
    if (readers is None) == (pieces_per_reader is None):
        raise schema.Refused("exactly one of --readers and --pieces-per-reader is given")
    asked: dict = {}                                          # (repo, path) -> [(a, b)] the ranges to read, over all the specs
    texts: dict = {}
    for spec in specs:
        repo, path, first, last, text_lines = _spec(dirs, spec)
        texts[(repo, path)] = text_lines
        if only_unread:
            src = extract.source_node(repo, dirs[repo], path)
            ranges, left = _unread_ranges(first, last, _held_lines(store, src["id"], src["attrs"]["commit"]), text_lines)
            left_out += [{**x, "document": f"{repo}:{path}"} for x in left]
        else:
            ranges = [(first, last)]
        asked.setdefault((repo, path), []).extend(ranges)
    # NO LINE OF A DOCUMENT IS OFFERED TWICE: the ranges of one document are joined where they meet or overlap, each widened to the
    # whole entries it falls in (as the cut does), and the widened runs that meet or overlap are one run before the cut.
    docs, shown, lines_unread = [], {}, 0
    for (repo, path), rs in asked.items():
        want = set()
        for a, b in rs:
            want.update(range(a, b + 1))
        lines_unread += len(want)
        runs = []
        for a, b in sorted(extract._widened(texts[(repo, path)], r) if r != (1, len(texts[(repo, path)])) else r for r in _to_ranges(want)):
            if runs and a <= runs[-1][1] + 1:
                runs[-1] = (runs[-1][0], max(runs[-1][1], b))
            else:
                runs.append((a, b))
        docs += [f"{repo}:{path}#L{a}-L{b}" for a, b in runs]
        shown[(repo, path)] = {n for a, b in runs for n in range(a, b + 1)} - want          # in a run only so its entry is whole
    made, seen = [], set()
    for name, brief, l in (extract.build_briefs(store, dirs, docs, max_bytes, shown) if docs else []):
        if (l["piece"]) not in seen:
            seen.add(l["piece"])
            made.append((name, brief, l))
    offered = {}
    for name, brief, l in made:
        for n in range(l["first"], l["last"] + 1):
            if n not in shown[(l["repo"], l["path"])]:
                offered[(l["repo"], l["path"], n)] = offered.get((l["repo"], l["path"], n), 0) + 1
    twice = [k for k, v in offered.items() if v > 1]
    missing = [(k, n) for k, rs in asked.items() for a, b in rs for n in range(a, b + 1) if (k[0], k[1], n) not in offered]
    if twice or missing:
        raise schema.Refused(f"the plan offers {len(twice)} line(s) twice and leaves {len(missing)} unread line(s) out: nothing was written")
    out = Path(out)
    files = [(out / (name + ".txt")) for name, _, _ in made]
    n_readers = readers if readers else -(-len(made) // pieces_per_reader)
    have = [str(f) for f in files + [_deal_file(out, first_run + i) for i in range(n_readers)] if f.exists()]
    if have:
        raise schema.Refused("not overwriting " + ", ".join(have) + ": nothing was written")
    out.mkdir(parents=True, exist_ok=True)
    pieces = []
    for (name, brief, l), f in zip(made, files):
        f.write_text(brief, encoding="utf-8")
        Path(str(f) + ".pieces.json").write_text(json.dumps(
            [{**{k: v for k, v in l.items() if k != "source"}, "source_id": l["source"]["id"]}], indent=1) + "\n", encoding="utf-8")
        pieces.append({"piece": l["piece"], "name": name, "brief": str(f), "pieces_file": str(f) + ".pieces.json",
                       "first": l["first"], "last": l["last"], "bytes": len(brief.encode())})
    deal = deal_pieces(pieces, readers, pieces_per_reader, first_run)
    for run, ps in deal.items():
        if ps:
            _deal_file(out, run).write_text(json.dumps({"run": run, "pieces": ps}, indent=1) + "\n", encoding="utf-8")
    return {"lines_unread": lines_unread, "lines_offered": len(offered), "lines_shown": sum(len(v) for v in shown.values()),
            "left_out": left_out, "pieces": pieces, "deal": {f"run:{r:04d}": [p["name"] for p in ps] for r, ps in deal.items()}}


def _dealt(d: Path) -> list[tuple[int, dict]]:
    """(run, piece) for every dealt piece, in the document's order."""
    out = []
    for f in sorted(Path(d).glob("reader-run-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        out += [(r["run"], p) for p in r["pieces"]]
    return sorted(out, key=lambda x: (x[1]["piece"].split("#")[0], x[1]["first"]))


def _transcripts(args: list[str], runs: list[int]) -> dict:
    """run -> transcript: `NNNN=file`, or a folder holding run-NNNN.jsonl[.gz] for each reader's run."""
    out = {}
    for a in args:
        m = re.fullmatch(r"(\d+)=(.+)", a)
        if m:
            out[int(m.group(1))] = Path(m.group(2))
        elif Path(a).is_dir():
            for r in runs:
                for suffix in (".jsonl.gz", ".jsonl"):
                    if (Path(a) / f"run-{r:04d}{suffix}").exists():
                        out.setdefault(r, Path(a) / f"run-{r:04d}{suffix}")
        elif len(runs) == 1:
            out[runs[0]] = Path(a)
        else:
            raise schema.Refused(f"{a} is a file for no reader: give it as NNNN=<file> (the reader's run number)")
    return out


def _write_log(d: Path, kind: str, rows: list[dict]) -> Path:
    """Every line a run prints about a piece or a line of a document is ALSO written to a file in the deal folder (one JSON line each):
    `<kind>-<n>.jsonl`, the first number not taken, never written over. Nothing lives only on the screen."""
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    n = 1
    while (d / f"{kind}-{n}.jsonl").exists():
        n += 1
    f = d / f"{kind}-{n}.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    return f


def take_all(d: Path, transcripts: list[str], reads: Path, log_to: list | None = None) -> list[dict]:
    dealt = _dealt(d)
    tr = _transcripts(transcripts, sorted({r for r, _ in dealt}))
    reads = Path(reads)
    reads.mkdir(parents=True, exist_ok=True)
    lines = []
    deal_of: dict = {}
    for run, p in dealt:
        deal_of.setdefault(run, []).append(p["piece"])
    for run, p in dealt:
        out = reads / f"run-{run:04d}-{p['name']}.json"
        if run not in tr:
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": f"no transcript was given for the reader run {run:04d}"})
            continue
        if out.exists():
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": f"not overwriting {out}"})
            continue
        try:
            got = extract.take(tr[run], p["pieces_file"], out, deal_of[run])
            lines.append({"piece": p["name"], "run": run, "state": "taken", "claims": sum(n for _, n in got), "file": str(out),
                          "stated": [got.stated.get(pid) for pid, _ in got], "passed_over": got.passed_over, "also_held": got.also_held,
                          "blocks_in_message": got.blocks_in_message, "cut_off_for_other_pieces": got.cut_off, "unparsed_for_other_pieces": got.unparsed})
        except schema.Refused as e:
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": str(e)})
        except Exception as e:           # any other fault (a transcript that cannot be read, an entry of a shape not met): this piece is refused with the words, the next is tried
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": f"{type(e).__name__}: {e}"})
    f = _write_log(d, "take-all", lines)
    if log_to is not None:
        log_to.append(f)
    return lines


def _thrown_file(f: Path) -> Path:
    return f.with_name(f.stem + ".thrown-out.json")


def _write_thrown(f: Path, run: int, piece_id: str, details: list) -> bool:
    """Every claim the loader refused, beside the read file, with its whole JSON, the piece, the run and the reason. Never written over:
    a file that already holds the same list is left; a different one is not touched (the new list goes to a numbered file)."""
    if not details:
        return False
    body = {"run": run, "piece": piece_id, "read_file": f.name, "thrown_out": [
        {"index": x["index"], "reason": x["reason"], "claim": x["claim"]} for x in details]}
    target, n = _thrown_file(f), 1
    while target.exists():
        if json.loads(target.read_text(encoding="utf-8")) == body:
            return False
        n += 1
        target = f.with_name(f"{f.stem}.thrown-out.{n}.json")
    target.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def load_all(store: GraphStore, dirs: dict, d: Path, reads: Path, retry_thrown_out: bool = False, log_to: list | None = None) -> list[dict]:
    reads = Path(reads)
    lines = []
    for run, p in _dealt(d):
        f = reads / f"run-{run:04d}-{p['name']}.json"
        if not f.exists():
            lines.append({"piece": p["name"], "run": run, "state": "not loaded", "reason": "not taken (no file of its answer)"})
            continue
        try:
            listed = [{k: v for k, v in json.loads(Path(p["pieces_file"]).read_text(encoding="utf-8"))[0].items()}]
            rep = extract.load_result(store, dirs, json.loads(f.read_text(encoding="utf-8")), f"run:{run:04d}", listed, retry_thrown_out=retry_thrown_out)
            _write_thrown(f, run, p["piece"], rep["thrown_details"])
            lines.append({"piece": p["name"], "run": run, "state": "loaded", "claims_written": rep["claims_written"], "thrown_out": rep["thrown_out"],
                          "admitted": rep["admitted"]})
        except Exception as e:           # a refusal or any other fault (a malformed reads file): this piece is not loaded, the next one is tried
            lines.append({"piece": p["name"], "run": run, "state": "not loaded", "reason": f"{type(e).__name__}: {e}"})
    f = _write_log(d, "load-all", lines)
    if log_to is not None:
        log_to.append(f)
    return lines


CATEGORIES = (("no line numbers", "no line numbers"), ("are outside the piece", "lines outside the piece"),
              ("fewer than", "no quote, or fewer than 6 words"), ("not on those lines", "the quote is not on its lines word for word"),
              ("no text", "no text"), ("statement_kind", "statement_kind not one of the kinds"), ("inference", "inference not true or false"))


def _category(reason: str) -> str:
    return next((name for key, name in CATEGORIES if key in reason), "other: " + reason)


def thrown_out_records(reads: Path, store: GraphStore | None = None) -> list[dict]:
    """Every claim the loader refused, from the `*.thrown-out*.json` files beside the reads and, with a store, from the graph's own
    `task:thrown-out:` Tasks (the loader has always kept those, whole): {run, piece, reason, claim, index, source}. A claim in both is listed once."""
    out, filed = [], {}
    for f in sorted(Path(reads).glob("*.thrown-out*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for x in d["thrown_out"]:
            # one record each: the same claim thrown out by two runs, or twice by one run (two indexes), is not one record
            out.append({"run": d["run"], "piece": d["piece"], "reason": x["reason"], "claim": x["claim"], "index": x["index"], "file": f.name})
            k = json.dumps([d["run"], d["piece"], x["claim"]], sort_keys=True)
            filed[k] = filed.get(k, 0) + 1
    if store is not None:
        runs = {e["dst"]: e["src"] for e in store.edges("PRODUCED") if e["dst"].startswith("task:thrown-out:")}
        left = dict(filed)
        for t in store.nodes("Task"):
            a = t["attrs"]
            if not t["id"].startswith("task:thrown-out:"):
                continue
            run = runs.get(t["id"], "")
            rn = int(run.split(":")[1]) if run.startswith("run:") else None
            k = json.dumps([rn, a.get("piece"), a.get("returned")], sort_keys=True)
            if left.get(k, 0) > 0:                       # a claim the files hold as well: that file's record is this Task's
                left[k] -= 1
                continue
            out.append({"run": rn, "piece": a.get("piece"), "reason": a.get("reason"),
                        "claim": a.get("returned"), "index": None, "file": None, "task": t["id"]})
    return out


def thrown_out_report(store: GraphStore, dirs: dict, recs: list[dict]) -> dict:
    """Counts by reason, by run and by piece, and how many each named test would admit (nothing is loaded here)."""
    from collections import Counter
    would = Counter()
    for r in recs:
        r["test"] = None
        try:
            pp = extract._prepare_piece(dirs, {"piece": r["piece"]})
            got = extract.retry_claim(r["claim"], pp["lines"], pp["first"], pp["last"])
        except (schema.Refused, KeyError, TypeError, RuntimeError, ValueError):
            got = None
        if got:
            r["test"] = got[1]
            would[got[1]] += 1
    return {"total": len(recs), "by_reason": Counter(_category(r["reason"]) for r in recs), "by_run": Counter(r["run"] for r in recs),
            "by_piece": Counter(r["piece"].rsplit("#", 1)[-1] + " " + str(r["piece"].split(":", 2)[2].split("@")[0].rsplit("/", 1)[-1]) for r in recs),
            "would_load": would, "tests": extract.RETRY_TESTS}


def retry_thrown_out(store: GraphStore, dirs: dict, recs: list[dict], reads: Path) -> list[dict]:
    """Load the thrown-out claims a named test admits (extract.retry_claim), piece by piece, each under the run that returned it;
    write beside the reads which test admitted each (`retried.json`). The rest stay listed. Returns one line a piece."""
    by: dict = {}
    for r in recs:
        if r["run"] is not None:
            by.setdefault((r["run"], r["piece"]), []).append(r)
    lines, admitted_all = [], []
    for (run, piece), rs in sorted(by.items(), key=lambda x: (x[0][0], x[0][1])):
        try:
            pp = extract._prepare_piece(dirs, {"piece": piece})
        except Exception as e:
            lines.append({"run": run, "piece": piece, "state": "not retried", "reason": f"{type(e).__name__}: {e}"})
            continue
        mine = [(r, extract.retry_claim(r["claim"], pp["lines"], pp["first"], pp["last"])) for r in rs]
        mine = [(r, g) for r, g in mine if g]
        if not mine:
            continue
        try:
            rep = extract.load_result(store, dirs, {"pieces": [{"piece": piece, "claims": [{**g[0], "admitted_by_test": g[1]} for _, g in mine]}]}, f"run:{run:04d}")
        except Exception as e:
            lines.append({"run": run, "piece": piece, "state": "not retried", "reason": f"{type(e).__name__}: {e}"})
            continue
        admitted_all += [{"run": run, "piece": piece, "test": g[1], "claim_before": r["claim"], "claim_after": g[0]} for r, g in mine]
        lines.append({"run": run, "piece": piece, "state": "loaded", "admitted": len(mine), "claims_written": rep["claims_written"], "thrown_out": rep["thrown_out"]})
    if admitted_all:
        target, n = Path(reads) / "retried.json", 1
        while target.exists():
            n += 1
            target = Path(reads) / f"retried.{n}.json"
        target.write_text(json.dumps({"tests": extract.RETRY_TESTS, "admitted": admitted_all}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("plan-read")
    p.add_argument("--doc", help="<repo>:<path>[#L<a>-L<b>]")
    p.add_argument("--docs-file", help="a file with one `<repo>:<path>[#L<a>-L<b>]` a line (whole documents and ranges together)")
    p.add_argument("--all-unread", action="store_true", help="every document not read whole, every changed document's unread lines (from coverage); writes <out>/docs-unread.txt")
    p.add_argument("--max-bytes", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--readers", type=int)
    p.add_argument("--pieces-per-reader", type=int)
    p.add_argument("--first-run", type=int, required=True)
    p.add_argument("--only-unread", action="store_true")
    p = sub.add_parser("left-out")
    p.add_argument("--doc", help="<repo>:<path>[#L<a>-L<b>] (the unread lines of it)")
    p.add_argument("--docs-file")
    p.add_argument("--all-unread", action="store_true", help="every document not read whole, every changed document's unread lines")
    p.add_argument("--out", help="a folder: the lines are also written there as left-out-<n>.jsonl (never written over)")
    p = sub.add_parser("take-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--transcripts", nargs="+", required=True, help="a folder of run-NNNN.jsonl[.gz], or NNNN=<file> for each reader")
    p.add_argument("--out", required=True, help="the graph/reads folder the taken answers are written to")
    p = sub.add_parser("load-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--reads", required=True)
    p.add_argument("--retry-thrown-out", action="store_true", help="a claim thrown out is admitted again when the named exact test (relocated) admits it")
    p = sub.add_parser("thrown-out")
    p.add_argument("--reads", required=True, help="the graph/reads folder (the `*.thrown-out.json` files beside the reads)")
    p.add_argument("--from-graph", action="store_true", help="also the graph's own `task:thrown-out:` Tasks (every refusal the loader ever kept)")
    p.add_argument("--write-files", action="store_true", help="write each graph Task's claim beside its read as `<read>.thrown-out.json`")
    p.add_argument("--retry-thrown-out", action="store_true", help="load the claims a named test admits and write which test admitted each")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = extract.repo_dirs(store.data_root, a.markets, a.platform)
    try:
        if a.verb == "plan-read":
            if sum(bool(x) for x in (a.doc, a.docs_file, a.all_unread)) != 1:
                raise schema.Refused("exactly one of --doc, --docs-file and --all-unread is given")
            out = Path(a.out)
            un = None
            if a.all_unread:
                un = unread_documents(store, dirs)
                docs_file = out / "docs-unread.txt"
                if docs_file.exists():
                    raise schema.Refused(f"not overwriting {docs_file}")
                out.mkdir(parents=True, exist_ok=True)
                docs_file.write_text("\n".join(un["specs"]) + "\n", encoding="utf-8")
                for x in un["not_committed"]:
                    print(f"NOT A COMMITTED FILE (listed, not read): {x['repo']}:{x['path']}  {x['why']}")
                for x in un["documents"]:
                    for l in x["left_out"]:
                        print(f"LEFT OUT {x['repo']}:{x['path']} L{l['first']}-L{l['last']}: {l['reason']}")
                    for q in x["several_places"]:
                        print(_several_line(f"{x['repo']}:{x['path']}", q))
                print(f"{len(un['documents'])} documents ({sum(x['state'] == 'not read' for x in un['documents'])} not read, "
                      f"{sum(x['state'] == 'changed since read' for x in un['documents'])} changed since read, "
                      f"{sum(x['state'].startswith('read, ') for x in un['documents'])} read at the current commit with lines no claim cites), {sum(x['lines'] for x in un['documents'])} lines to read; "
                      f"the docs file: {docs_file}")
                docs = un["specs"]
            elif a.docs_file:
                docs = [x.strip() for x in Path(a.docs_file).read_text(encoding="utf-8").splitlines() if x.strip()]
            else:
                docs = a.doc
            r = plan_read(store, dirs, docs, a.max_bytes, out, a.readers, a.first_run, a.only_unread, a.pieces_per_reader)
            log = _write_log(out, "plan-read-dispositions", _disposition_rows(un["documents"] if un else [], un["not_committed"] if un else [], r["left_out"]))
            print(f"every LEFT OUT, KEPT ON RECORD and QUOTE IN SEVERAL PLACES line is also written to {log}")
            for x in r["left_out"]:
                print(f"LEFT OUT {x.get('document', '')} L{x['first']}-L{x['last']}: {x['reason']}")
            for p in r["pieces"]:
                print(f"L{p['first']}-L{p['last']}  {p['bytes']} bytes  {p['brief']}")
            print(f"{len(r['pieces'])} pieces, {sum(p['bytes'] for p in r['pieces'])} bytes, {len(r['deal'])} readers; lines offered {r['lines_offered']} "
                  f"beside lines unread {r['lines_unread']} (lines shown only so an entry is whole, marked [shown]: {r['lines_shown']}); the deal:")
            for run, names in r["deal"].items():
                print(f"  {run}: " + (", ".join(names) or "no piece"))
        elif a.verb == "left-out":
            if sum(bool(x) for x in (a.doc, a.docs_file, a.all_unread)) != 1:
                raise schema.Refused("exactly one of --doc, --docs-file and --all-unread is given")
            n_short = n_blank = 0
            severals = []
            if a.all_unread:
                found = unread_documents(store, dirs)["documents"]
                lefts = [(f"{x['repo']}:{x['path']}", x["left_out"]) for x in found]
                severals = [(f"{x['repo']}:{x['path']}", q) for x in found for q in x["several_places"]]
            else:
                specs = [a.doc] if a.doc else [x.strip() for x in Path(a.docs_file).read_text(encoding="utf-8").splitlines() if x.strip()]
                lefts = []
                for spec in specs:
                    repo, path, first, last, text_lines = _spec(dirs, spec)
                    src = extract.source_node(repo, dirs[repo], path)
                    lefts.append((f"{repo}:{path}", _unread_ranges(first, last, _held_lines(store, src["id"], src["attrs"]["commit"]), text_lines)[1]))
            for doc, left in lefts:
                for l in left:
                    if l.get("kind") == "short":
                        for x in l["lines"]:
                            n_short += 1
                            print(f"KEPT ON RECORD {doc} L{x['line']}: \"{x['words']}\"  ({x['count']} word(s); the stretch L{l['first']}-L{l['last']} holds {l['words']}): {l['reason']}")
                    else:
                        n_blank += 1
                        print(f"LEFT OUT {doc} L{l['first']}-L{l['last']}: {l['reason']}")
            for doc, q in severals:
                print(_several_line(doc, q))
            print(f"{len(severals)} quote(s) found in more than one place, listed with every place")
            print(f"{n_short} line(s) kept on record for holding fewer than six words in an uncited stretch; {n_blank} stretch(es) of blank or rule lines left out")
            if a.out:
                docs_ = [{"repo": doc.split(":", 1)[0], "path": doc.split(":", 1)[1], "left_out": left, "several_places": []} for doc, left in lefts]
                docs_ += [{"repo": doc.split(":", 1)[0], "path": doc.split(":", 1)[1], "left_out": [], "several_places": [q]} for doc, q in severals]
                print(f"also written to {_write_log(Path(a.out), 'left-out', _disposition_rows(docs_, [], []))}")
        elif a.verb == "take-all":
            logged: list = []
            res = take_all(Path(a.dir), a.transcripts, Path(a.out), logged)
            for x in res:
                if x["state"] == "taken":
                    print(f"TAKEN    run {x['run']:04d} {x['piece']}  claims {x['claims']}  hand-back states {x['stated']}"
                          + (f"  passed over {len(x['passed_over'])} newer JSON" if x["passed_over"] else "")
                          + (f"  the same message also held {', '.join(x['also_held'])}" if x["also_held"] else ""))
                else:
                    print(f"REFUSED  run {x['run']:04d} {x['piece']}  {x['reason']}")
            for x in res:
                if x["state"] == "taken" and x.get("unparsed_for_other_pieces"):
                    print(f"NOTE     run {x['run']:04d} {x['piece']}  a message of this reader holds JSON that does not parse, for {x['unparsed_for_other_pieces']}")
            print(f"every line above is also written to {logged[-1]}")
            again = [x["piece"] for x in res if x["state"] != "taken"]
            print(f"{len(res) - len(again)} taken, {len(again)} refused" + (": to be read again: " + ", ".join(again) if again else ""))
        elif a.verb == "thrown-out":
            reads = Path(a.reads)
            recs = thrown_out_records(reads, store if a.from_graph else None)
            if a.write_files:
                placed, unplaced = {}, []
                stems = {}
                for pf in reads.glob("run-*.pieces.json"):
                    stems[(int(pf.name.split("-")[1]), json.loads(pf.read_text(encoding="utf-8"))[0]["piece"])] = reads / pf.name.replace(".pieces.json", ".json")
                for r in recs:
                    f = stems.get((r["run"], r["piece"])) if r["file"] is None else None
                    if r["file"] is None:
                        (placed.setdefault(f, []) if f else unplaced).append(r)
                for f, rs in placed.items():
                    _write_thrown(f, rs[0]["run"], rs[0]["piece"], [{"index": r["index"], "reason": r["reason"], "claim": r["claim"]} for r in rs])
                if unplaced:
                    (reads / "thrown-out-unplaced.json").write_text(json.dumps(unplaced, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"wrote {len(placed)} .thrown-out.json files beside their reads; {sum(len(v) for v in placed.values())} claims placed, {len(unplaced)} with no read file here (thrown-out-unplaced.json)")
            rep = thrown_out_report(store, dirs, recs)
            print(f"{rep['total']} claims thrown out")
            print("by reason:")
            for k, v in sorted(rep["by_reason"].items(), key=lambda x: (-x[1], x[0])):
                print(f"  {v:5d}  {k}")
            print("by run:")
            for k, v in sorted(rep["by_run"].items(), key=lambda x: (str(x[0]))):
                print(f"  {v:5d}  run {k}")
            print("by piece:")
            for k, v in sorted(rep["by_piece"].items()):
                print(f"  {v:5d}  {k}")
            for t, n in rep["would_load"].items():
                print(f"WOULD LOAD under the named test \"{t}\": {n}   ({rep['tests'][t]})")
            print(f"stay listed for a second reading of their lines: {rep['total'] - sum(rep['would_load'].values())}")
            if a.retry_thrown_out:
                for x in retry_thrown_out(store, dirs, recs, reads):
                    print(f"RETRIED  run {x['run']} {x['piece'].rsplit('#', 1)[-1]}  " + (f"admitted {x['admitted']}, written {x['claims_written']}" if x["state"] == "loaded" else x["reason"]))
        else:
            logged = []
            res = load_all(store, dirs, Path(a.dir), Path(a.reads), a.retry_thrown_out, logged)
            for x in res:
                print((f"LOADED   run {x['run']:04d} {x['piece']}  claims written {x['claims_written']}, thrown out {x['thrown_out']}"
                       + (f", admitted again by a named test {len(x['admitted'])}" if x["admitted"] else "")
                       if x["state"] == "loaded" else f"NOT LOADED run {x['run']:04d} {x['piece']}  {x['reason']}"))
            left = [x["piece"] for x in res if x["state"] != "loaded"]
            print(f"every line above is also written to {logged[-1]}")
            print("still not loaded: " + (", ".join(left) if left else "none"))
    except schema.Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
