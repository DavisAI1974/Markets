"""The consolidation of many reads as kept commands: plan, take-all, apply-all (ticket 28, piece C1).

  python3 -m tools.kgraph.consolidate_driver plan --reads run:0478,run:0479 --max-bytes 40000 --parts-per-reader 5 --out <dir> --first-run NNNN
      for each read, consolidate's own `brief_parts` and `make_cut` (the brief in numbered parts and the stored cut), written as
      `<read>.part-KKK-of-NNN.txt` and `<read>.cut.json`; the parts are dealt in order to readers, each reader's parts all of ONE read
      and at most --parts-per-reader of them: one `reader-run-NNNN.json` a reader (the read, its cut file, each part's number and brief),
      the run numbers first-run, first-run + 1, ... Overwrites nothing (refuses before writing anything). Prints the deal.
  python3 -m tools.kgraph.consolidate_driver take-all --dir <dir> --transcripts <folder | NNNN=file ...> --out <graph/reads folder>
      each reader answers its parts, each as its own whole visible message {"part": K, "pairs": [...]} (an empty list is a real answer).
      A message is tied to its part by its "part" key; with no key, by order, and only when the reader's pairs-JSON messages are as many
      as the parts dealt it. Every pair's two claim ids must be a pair of THAT part of the stored cut, else that part is refused (wrong
      part). A cut-off message is refused for its part only. One line a part: taken (pairs n) or refused with the reason; the others are
      still taken. Writes `run-NNNN-consolidation-<read>-part-KKK.json` ({"pairs": [...]}), never over a file.
  python3 -m tools.kgraph.consolidate_driver apply-all --dir <dir> --reads <folder>
      each taken part through consolidate's own `apply_parts`, against the stored cut, under the reader's run (`run:NNNN`, an AgentRun of
      the graph); goes on past any error and prints its words; prints the parts still unanswered, then each read's line from `status`.
      A second apply-all adds nothing (a part with its answer is "already applied"). Writes into the graph given (--graph-dir).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import consolidate, schema
from .extract import repo_dirs
from .read_driver import _transcripts
from .store import GraphStore


def _tag(read: str) -> str:
    return read.replace(":", "-")


def _reader_file(d: Path, run: int) -> Path:
    return Path(d) / f"reader-run-{run:04d}.json"


def _reads_file(reads: Path, run: int, read: str, part: int) -> Path:
    return Path(reads) / f"run-{run:04d}-consolidation-{_tag(read)}-part-{part:03d}.json"


def plan(store: GraphStore, reads: list[str], max_bytes: int, parts_per_reader: int, out: Path, first_run: int) -> dict:
    if parts_per_reader < 1:
        raise schema.Refused("--parts-per-reader is at least 1")
    if len(set(reads)) != len(reads):
        raise schema.Refused("a read is named twice in --reads")
    out = Path(out)
    made, files = [], []
    for read in reads:
        texts, groups, st = consolidate.brief_parts(store, read, max_bytes)                    # consolidate's own brief, never a copy of it
        cut = consolidate.make_cut(read, max_bytes, consolidate.candidates(store, read)[0], groups)
        k = len(texts)
        cutf = out / f"{_tag(read)}.cut.json"
        parts = [out / f"{_tag(read)}.part-{i:03d}-of-{k:03d}.txt" for i in range(1, k + 1)]
        made.append((read, texts, groups, cut, cutf, parts))
        files += [cutf, *parts]
    deal, run = [], first_run
    for read, texts, groups, cut, cutf, parts in made:
        for i in range(0, len(parts), parts_per_reader):
            deal.append((run, read, cutf, [(j + 1, parts[j], len(groups[j])) for j in range(i, min(i + parts_per_reader, len(parts)))]))
            run += 1
    files += [_reader_file(out, r[0]) for r in deal]
    have = [str(f) for f in files if f.exists()]
    if have:
        raise schema.Refused("not overwriting " + ", ".join(have) + ": nothing was written")
    out.mkdir(parents=True, exist_ok=True)
    for read, texts, groups, cut, cutf, parts in made:
        cutf.write_text(json.dumps(cut, indent=1) + "\n", encoding="utf-8")
        for t, f in zip(texts, parts):
            f.write_text(t, encoding="utf-8")
    readers = []
    for run, read, cutf, ps in deal:
        r = {"run": run, "read": read, "cut": str(cutf),
             "parts": [{"part": n, "of": len(next(m for m in made if m[0] == read)[1]), "brief": str(f), "pairs": c} for n, f, c in ps]}
        _reader_file(out, run).write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
        readers.append(r)
    return {"readers": readers, "reads": {m[0]: {"parts": len(m[1]), "pairs": sum(len(g) for g in m[2])} for m in made}}


def _dealt(d: Path) -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(d).glob("reader-run-*.json"))]


_FENCE = re.compile(r"```[A-Za-z]*")


def _objects_of(text: str, cut_off: bool) -> tuple[list[dict], str | None]:
    """The pairs objects ({"pairs": [...]}, with or without a "part" key) of one message, read object by object with a JSON decoder walking
    the text (never a split on blank lines), in order: [{"part", "pairs", "cut"}]. A message that was cut off at the limit loses only the
    object it was cut in: the whole objects before it are returned, and the cut one as {"cut": True, "part": <the key it got to write>}.
    The second value is the first stretch of text between two objects that is not white space or a code fence (None when there is none)."""
    dec, i, out, end, bad = json.JSONDecoder(), 0, [], None, None
    while True:
        i = text.find("{", i)
        if i < 0:
            return out, bad
        try:
            d, j = dec.raw_decode(text, i)
        except ValueError:
            if cut_off and '"pairs"' in text[i:]:
                m = re.search(r'"part"\s*:\s*(\d+)', text[i:])
                out.append({"cut": True, "part": int(m.group(1)) if m else None, "pairs": None})
                return out, bad
            i += 1
            continue
        if isinstance(d, dict) and isinstance(d.get("pairs"), list):
            k = d.get("part")
            if out and bad is None and (_FENCE.sub("", text[end:i]).strip()):
                bad = text[end:i].strip()[:60]
            out.append({"cut": False, "part": k if isinstance(k, int) and not isinstance(k, bool) else None, "pairs": d["pairs"]})
            end = j
        i = j


def _messages(transcript) -> list[dict]:
    """The reader's visible pairs messages in order: {"pos", "objects": [...], "bad_between"}."""
    import gzip
    opener = gzip.open if str(transcript).endswith(".gz") else open
    out, pos = [], 0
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
                if it.get("type") != "text" or not isinstance(it.get("text"), str):
                    continue
                pos += 1
                objs, bad = _objects_of(it["text"], msg.get("stop_reason") == "max_tokens")
                if objs:
                    out.append({"pos": pos, "objects": objs, "bad_between": bad})
    return out


def _check_pairs(pairs: list, cut: dict, k: int) -> str | None:
    """None when every pair is a pair of part k of the stored cut; else the reason (wrong part)."""
    held = [{frozenset((x["new"], x["old"])) for x in part} for part in cut["parts"]]
    bad, elsewhere = 0, {}
    for p in pairs:
        ok = isinstance(p, dict) and isinstance(p.get("new"), str) and isinstance(p.get("old"), str)
        if ok and frozenset((p["new"], p["old"])) in held[k - 1]:
            continue
        bad += 1
        if ok:
            for j, h in enumerate(held, 1):
                if frozenset((p["new"], p["old"])) in h:
                    elsewhere[j] = elsewhere.get(j, 0) + 1
    if not bad:
        return None
    where = ("; the pairs that are in a part are in " + ", ".join(f"part {j} ({n})" for j, n in sorted(elsewhere.items()))) if elsewhere else ""
    return f"wrong part: {bad} of the {len(pairs)} pairs are not pairs of part {k} of the stored cut{where}"


def take_all(d: Path, transcripts: list[str], reads: Path) -> list[dict]:
    dealt = _dealt(d)
    tr = _transcripts(transcripts, sorted({r["run"] for r in dealt}))
    reads = Path(reads)
    reads.mkdir(parents=True, exist_ok=True)
    lines = []
    for r in dealt:
        run, read = r["run"], r["read"]
        base = {"run": run, "read": read}
        nums = [p["part"] for p in r["parts"]]
        if run not in tr:
            lines += [{**base, "part": k, "state": "refused", "reason": f"no transcript was given for the reader run {run:04d}"} for k in nums]
            continue
        cut = json.loads(Path(r["cut"]).read_text(encoding="utf-8"))
        msgs = _messages(tr[run])
        objs = [dict(o, pos=m["pos"], j=j, of=len(m["objects"]), bad=m["bad_between"]) for m in msgs for j, o in enumerate(m["objects"], 1)]
        by_order = len(objs) == len(nums)
        bound: dict[int, list] = {k: [] for k in nums}
        for i, o in enumerate(objs):
            where = f"message {o['pos']}" + (f" object {o['j']} of {o['of']}" if o["of"] > 1 else "")
            if o["of"] > 1 and o["bad"]:
                why = f"text between the objects of the message is not white space or a code fence ({o['bad']!r}): the message is refused ({where})"
                k = o["part"]
                if k in bound:
                    lines.append({**base, "part": k, "state": "refused", "reason": why})
                    bound[k] = None
                else:
                    lines.append({**base, "part": None, "state": "refused", "reason": why})
                continue
            if o["part"] is not None:
                k = o["part"]
            elif o["of"] > 1:
                lines.append({**base, "part": None, "state": "refused", "reason": f"an object with no part key in a message of several ({where}): it cannot be tied to a part"})
                continue
            else:
                k = nums[i] if by_order else None
            if k is None:
                continue
            if k not in bound:
                lines.append({**base, "part": k, "state": "refused", "reason": f"an object names part {k}, which is not dealt to the reader run {run:04d} (its parts: {nums}; {where})"})
            elif bound[k] is not None:
                bound[k].append(dict(o, where=where))
        for k in nums:
            out = _reads_file(reads, run, read, k)
            ms = bound[k]
            if ms is None:
                continue                                                                   # refused above (text between objects)
            if not ms:
                why = (f"cannot tell which part: the reader wrote {len(objs)} pairs objects for the {len(nums)} parts dealt it and some carry no part key"
                       if objs and not by_order and any(o["part"] is None for o in objs) else
                       f"no answer: no message of the transcript is the pairs JSON for part {k}")
                lines.append({**base, "part": k, "state": "refused", "reason": why})
                continue
            m = ms[-1]                                                                     # the newest object for the part
            if m["cut"]:
                lines.append({**base, "part": k, "state": "refused",
                              "reason": f"the reader's answer for part {k} ({m['where']}) was cut off at the output limit: read the part again as a smaller part"})
                continue
            whole = [o for o in ms if not o["cut"]]
            differing = [o for o in whole[1:] if o["pairs"] != whole[0]["pairs"]]
            if differing:
                lines.append({**base, "part": k, "state": "refused",
                              "reason": f"part {k} is answered twice with different pairs: {whole[0]['where']} and {differing[0]['where']}"})
                continue
            why = _check_pairs(m["pairs"], cut, k)
            if why:
                lines.append({**base, "part": k, "state": "refused", "reason": why})
                continue
            if out.exists():
                lines.append({**base, "part": k, "state": "refused", "reason": f"not overwriting {out}"})
                continue
            out.write_text(json.dumps({"pairs": m["pairs"]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            lines.append({**base, "part": k, "state": "taken", "pairs": len(m["pairs"]), "file": str(out), "older_messages": len(ms) - 1,
                          "objects_in_message": m["of"]})
    return lines


def apply_all(store: GraphStore, dirs: dict, d: Path, reads: Path) -> dict:
    dealt = _dealt(d)
    parts, cuts = [], {}
    for r in dealt:
        run, read = r["run"], r["read"]
        cut = cuts.setdefault(r["cut"], json.loads(Path(r["cut"]).read_text(encoding="utf-8")))
        for p in r["parts"]:
            k = p["part"]
            x = {"run": run, "read": read, "part": k}
            f = _reads_file(reads, run, read, k)
            if k in consolidate.part_tasks(store, read):
                parts.append({**x, "state": "already applied"})
            elif not f.exists():
                parts.append({**x, "state": "unanswered", "reason": "not taken (no file of its answer)"})
            else:
                try:
                    pairs = json.loads(f.read_text(encoding="utf-8"))["pairs"]
                    consolidate.apply_parts(store, read, {k: pairs}, f"run:{run:04d}", cut, dirs)
                    t = consolidate.part_tasks(store, read)[k]["attrs"]
                    parts.append({**x, "state": "applied", "pairs": t["pairs_in_part"], "pairs_applied": t["pairs_applied"], "pairs_refused": t["pairs_refused"]})
                except Exception as e:                       # a refusal or any other fault: this part is not applied, the next is tried
                    parts.append({**x, "state": "error", "reason": f"{type(e).__name__}: {e}"[:400]})
    unanswered = []
    for r in dealt:
        have = consolidate.part_tasks(store, r["read"])
        through = store.node(consolidate.task_id(r["read"])) is not None
        unanswered += [{"run": r["run"], "read": r["read"], "part": p["part"]} for p in r["parts"] if p["part"] not in have and not through]
    reads_in = sorted({r["read"] for r in dealt})
    status = [l for l in consolidate.status(store)[0] if any(l.startswith(f"{x} |") for x in reads_in)]
    return {"parts": parts, "unanswered": unanswered, "status": status}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--reads", required=True, help="run:0478,run:0479,...")
    p.add_argument("--max-bytes", type=int, required=True)
    p.add_argument("--parts-per-reader", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--first-run", type=int, required=True)
    p = sub.add_parser("take-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--transcripts", nargs="+", required=True, help="a folder of run-NNNN.jsonl[.gz], or NNNN=<file> for each reader")
    p.add_argument("--out", required=True, help="the graph/reads folder the taken answers are written to")
    p = sub.add_parser("apply-all")
    p.add_argument("--dir", required=True)
    p.add_argument("--reads", required=True)
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    try:
        if a.verb == "plan":
            r = plan(store, [x.strip() for x in a.reads.split(",") if x.strip()], a.max_bytes, a.parts_per_reader, Path(a.out), a.first_run)
            for read, c in r["reads"].items():
                print(f"{read}: {c['parts']} parts, {c['pairs']} pairs")
            for x in r["readers"]:
                nums = [p["part"] for p in x["parts"]]
                print(f"  reader run {x['run']:04d}: {x['read']} parts {nums[0]}-{nums[-1]} of {x['parts'][0]['of']}  {_reader_file(Path(a.out), x['run'])}")
            print(f"{len(r['readers'])} readers, {sum(c['parts'] for c in r['reads'].values())} parts")
        elif a.verb == "take-all":
            res = take_all(Path(a.dir), a.transcripts, Path(a.out))
            for x in res:
                head = f"run {x['run']:04d} {x['read']} part {x['part']}"
                head = head.replace("part None", "part ?")
                print(f"TAKEN    {head}  pairs {x['pairs']}" + (f"  (one of {x['objects_in_message']} objects in one message)" if x["objects_in_message"] > 1 else "")
                      + (f"  ({x['older_messages']} repeat(s) of the same answer)" if x["older_messages"] else "")
                      if x["state"] == "taken" else f"REFUSED  {head}  {x['reason']}")
            again = [f"{x['read']} part {x['part'] if x['part'] is not None else '?'}" for x in res if x["state"] != "taken"]
            print(f"{len(res) - len(again)} taken, {len(again)} refused" + (": to be read again: " + ", ".join(again) if again else ""))
        else:
            dirs = repo_dirs(store.data_root, a.markets, a.platform)
            res = apply_all(store, dirs, Path(a.dir), Path(a.reads))
            for x in res["parts"]:
                head = f"run {x['run']:04d} {x['read']} part {x['part']}"
                if x["state"] == "applied":
                    print(f"APPLIED  {head}  pairs {x['pairs']}, applied {x['pairs_applied']}, refused {x['pairs_refused']}")
                elif x["state"] == "already applied":
                    print(f"ALREADY APPLIED  {head}")
                else:
                    print(f"{x['state'].upper():8} {head}  {x['reason']}")
            print("STILL UNANSWERED: " + (", ".join(f"{u['read']} part {u['part']}" for u in res["unanswered"]) or "none"))
            for l in res["status"]:
                print(l)
    except schema.Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
