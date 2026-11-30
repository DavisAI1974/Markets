"""The reading of a whole document into the graph as one kept driver: three commands, whatever the number of pieces.

  python3 -m tools.kgraph.read_driver plan-read --doc <repo>:<path>[#L<a>-L<b>] --max-bytes N --out <dir> --readers K --first-run NNNN [--only-unread]
      makes the pieces as `extract prompt --max-bytes` does (one brief and one pieces file each) and deals them, in order, to K readers
      (reader 1 gets piece 1, reader 2 piece 2, ... round and round, so each reader's list is in the document's order): one file a
      reader, `reader-run-NNNN.json`, the piece files it reads in order and the run number it is recorded under (first-run, first-run + 1 ...).
      --only-unread: the lines the graph already holds claims for AT THE DOCUMENT'S CURRENT COMMIT (the lines each claim cites, not a
      run's span from its first claim to its last) are not cut; an uncited stretch of at most 10 lines is left out too, and every range
      left out is printed with its reason (LEFT OUT L<a>-L<b>); without it every line of the range is dealt.
  python3 -m tools.kgraph.read_driver take-all --dir <dir> --transcripts <folder | NNNN=file ...> --out <graph/reads folder>
      `extract take` for every dealt piece, from its own reader's transcript; one line a piece, taken (with its claims) or refused (with
      the reason); never stops at a refusal; a refused piece is listed to be read again. A taken piece is written as
      `run-NNNN-<piece name>.json` in --out.
  python3 -m tools.kgraph.read_driver load-all --dir <dir> --reads <folder>
      `extract load` for every taken piece, in the document's order, one line a piece (claims written, thrown out), then the pieces of
      the deal that are still not loaded. Writes into the graph given (--graph-dir): a scratch copy unless it is the real run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import extract, schema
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


GAP_LINES = 10      # a stretch of uncited lines no longer than this (headings, blank lines, a line no claim stands on) is not offered again


def _unread_ranges(first: int, last: int, held: list[tuple[int, int]], gap_lines: int = GAP_LINES) -> tuple[list[tuple[int, int]], list[dict]]:
    """(the ranges to read, every range left out and why). The lines of first..last no claim cites are the gaps; a gap longer than
    `gap_lines` is read; a gap of `gap_lines` or fewer is left out, and said."""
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
        if b - a + 1 > gap_lines:
            out.append((a, b))
        else:
            left.append({"first": a, "last": b, "reason": f"{b - a + 1} uncited line(s) between lines the graph holds claims for (at most {gap_lines} are not offered again)"})
    return out, left


def plan_read(store: GraphStore, dirs: dict, doc: str, max_bytes: int, out: Path, readers: int, first_run: int, only_unread: bool = False, gap_lines: int = GAP_LINES) -> dict:
    if readers < 1:
        raise schema.Refused("--readers is at least 1")
    repo, rel = doc.split(":", 1)
    m = re.fullmatch(r"(.+)#L(\d+)-L(\d+)", rel)
    path, rng = (m.group(1), (int(m.group(2)), int(m.group(3)))) if m else (rel, None)
    nlines = len((Path(dirs[repo]) / path).read_text(encoding="utf-8").splitlines())
    first, last = rng or (1, nlines)
    docs = [f"{repo}:{path}#L{first}-L{last}"]
    left_out = []
    if only_unread:
        src = extract.source_node(repo, dirs[repo], path)
        held = _held_lines(store, src["id"], src["attrs"]["commit"])
        ranges, left_out = _unread_ranges(first, last, held, gap_lines)
        docs = [f"{repo}:{path}#L{a}-L{b}" for a, b in ranges]
    made, seen = [], set()
    for d in docs:
        for name, brief, l in extract.build_briefs(store, dirs, [d], max_bytes):
            if (l["first"], l["last"]) not in seen:               # a gap's widened ends may meet the next gap's: one piece, once
                seen.add((l["first"], l["last"]))
                made.append((name, brief, l))
    out = Path(out)
    files = [(out / (name + ".txt")) for name, _, _ in made]
    have = [str(f) for f in files + [_deal_file(out, first_run + i) for i in range(readers)] if f.exists()]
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
    deal = {first_run + i: [] for i in range(readers)}
    for i, p in enumerate(pieces):
        deal[first_run + i % readers].append(p)
    for run, ps in deal.items():
        if ps:
            _deal_file(out, run).write_text(json.dumps({"run": run, "pieces": ps}, indent=1) + "\n", encoding="utf-8")
    return {"left_out": left_out, "pieces": pieces, "deal": {f"run:{r:04d}": [p["name"] for p in ps] for r, ps in deal.items()}}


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


def take_all(d: Path, transcripts: list[str], reads: Path) -> list[dict]:
    dealt = _dealt(d)
    tr = _transcripts(transcripts, sorted({r for r, _ in dealt}))
    reads = Path(reads)
    reads.mkdir(parents=True, exist_ok=True)
    lines = []
    for run, p in dealt:
        out = reads / f"run-{run:04d}-{p['name']}.json"
        if run not in tr:
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": f"no transcript was given for the reader run {run:04d}"})
            continue
        if out.exists():
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": f"not overwriting {out}"})
            continue
        try:
            got = extract.take(tr[run], p["pieces_file"], out)
            lines.append({"piece": p["name"], "run": run, "state": "taken", "claims": sum(n for _, n in got), "file": str(out),
                          "stated": [got.stated.get(pid) for pid, _ in got], "passed_over": got.passed_over, "also_held": got.also_held})
        except schema.Refused as e:
            lines.append({"piece": p["name"], "run": run, "state": "refused", "reason": str(e)})
    return lines


def load_all(store: GraphStore, dirs: dict, d: Path, reads: Path) -> list[dict]:
    reads = Path(reads)
    lines = []
    for run, p in _dealt(d):
        f = reads / f"run-{run:04d}-{p['name']}.json"
        if not f.exists():
            lines.append({"piece": p["name"], "run": run, "state": "not loaded", "reason": "not taken (no file of its answer)"})
            continue
        try:
            listed = [{k: v for k, v in json.loads(Path(p["pieces_file"]).read_text(encoding="utf-8"))[0].items()}]
            rep = extract.load_result(store, dirs, json.loads(f.read_text(encoding="utf-8")), f"run:{run:04d}", listed)
            lines.append({"piece": p["name"], "run": run, "state": "loaded", "claims_written": rep["claims_written"], "thrown_out": rep["thrown_out"]})
        except Exception as e:           # a refusal or any other fault (a malformed reads file): this piece is not loaded, the next one is tried
            lines.append({"piece": p["name"], "run": run, "state": "not loaded", "reason": f"{type(e).__name__}: {e}"[:300]})
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("plan-read")
    p.add_argument("--doc", required=True, help="<repo>:<path>[#L<a>-L<b>]")
    p.add_argument("--max-bytes", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--readers", type=int, required=True)
    p.add_argument("--first-run", type=int, required=True)
    p.add_argument("--only-unread", action="store_true")
    p = sub.add_parser("take-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--transcripts", nargs="+", required=True, help="a folder of run-NNNN.jsonl[.gz], or NNNN=<file> for each reader")
    p.add_argument("--out", required=True, help="the graph/reads folder the taken answers are written to")
    p = sub.add_parser("load-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--reads", required=True)
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = extract.repo_dirs(store.data_root, a.markets, a.platform)
    try:
        if a.verb == "plan-read":
            r = plan_read(store, dirs, a.doc, a.max_bytes, Path(a.out), a.readers, a.first_run, a.only_unread)
            for x in r["left_out"]:
                print(f"LEFT OUT L{x['first']}-L{x['last']}: {x['reason']}")
            for p in r["pieces"]:
                print(f"L{p['first']}-L{p['last']}  {p['bytes']} bytes  {p['brief']}")
            print(f"{len(r['pieces'])} pieces, {sum(p['bytes'] for p in r['pieces'])} bytes; the deal:")
            for run, names in r["deal"].items():
                print(f"  {run}: " + (", ".join(names) or "no piece"))
        elif a.verb == "take-all":
            res = take_all(Path(a.dir), a.transcripts, Path(a.out))
            for x in res:
                if x["state"] == "taken":
                    print(f"TAKEN    run {x['run']:04d} {x['piece']}  claims {x['claims']}  hand-back states {x['stated']}"
                          + (f"  passed over {len(x['passed_over'])} newer JSON" if x["passed_over"] else "")
                          + (f"  the same message also held {', '.join(x['also_held'])}" if x["also_held"] else ""))
                else:
                    print(f"REFUSED  run {x['run']:04d} {x['piece']}  {x['reason']}")
            again = [x["piece"] for x in res if x["state"] != "taken"]
            print(f"{len(res) - len(again)} taken, {len(again)} refused" + (": to be read again: " + ", ".join(again) if again else ""))
        else:
            res = load_all(store, dirs, Path(a.dir), Path(a.reads))
            for x in res:
                print((f"LOADED   run {x['run']:04d} {x['piece']}  claims written {x['claims_written']}, thrown out {x['thrown_out']}"
                       if x["state"] == "loaded" else f"NOT LOADED run {x['run']:04d} {x['piece']}  {x['reason']}"))
            left = [x["piece"] for x in res if x["state"] != "loaded"]
            print("still not loaded: " + (", ".join(left) if left else "none"))
    except schema.Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
