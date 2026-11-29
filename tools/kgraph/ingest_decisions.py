"""Ticket 09: a decider's decisions as nodes of the graph.

  python3 -m tools.kgraph.ingest_decisions --data <markets-data checkout> --run <paper run id>
        --decisions <decisions.jsonl> [--afterwards <afterwards.jsonl>] [--graph-dir <scratch>]

One `Decision` node for each line of `decisions.jsonl` (`tools/decider/serve.py` `Server.log`), the line held WHOLE under
`line` (every field as written), with the file's sha256 and the line's number. The id is `decision:<run>:<sequence>`; a second
line for the same sequence is its own revision of that node (the first stays in the history), never dropped. Every line is
loaded: a line that is not JSON, or that carries no whole-number sequence or no action, is loaded too, with `action: invalid`
and its reason (`invalid_reason`), the text as it stands in the file (`raw`) when it could not be read.
Only added to: a second load of the same file writes nothing new. No model, no run of the platform, no tape.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .sources import code_stamp
from .store import GraphStore

WRITER = "tools.kgraph.ingest_decisions"


def _decision(run: str, n: int, text: str, file_sha: str, fname: str) -> dict:
    base = {"run": run, "line_number": n, "file_sha256": file_sha, "decisions_file": fname}
    try:
        line = json.loads(text)
    except ValueError as e:
        return {"id": f"decision:{run}:line-{n}", "type": "Decision",
                "attrs": {**base, "sequence": f"line-{n}", "action": "invalid", "raw": text,
                          "invalid_reason": f"the line is not JSON ({e})"}}
    seq = line.get("sequence") if isinstance(line, dict) else None
    why = []
    if not isinstance(line, dict):
        why.append("the line is not an object")
    else:
        if type(seq) is not int:
            why.append("it carries no whole-number sequence")
        if not (isinstance(line.get("action"), str) and line["action"]):
            why.append("it carries no action")
    if why:
        key = seq if (isinstance(line, dict) and type(seq) is int) else f"line-{n}"
        return {"id": f"decision:{run}:{key}", "type": "Decision",
                "attrs": {**base, "sequence": key, "action": "invalid", "line": line, "invalid_reason": "; ".join(why)}}
    return {"id": f"decision:{run}:{seq}", "type": "Decision",
            "attrs": {**base, "sequence": seq, "action": line["action"], "line": line}}


def load(store: GraphStore, run: str, decisions, afterwards=None) -> dict:
    raw = Path(decisions).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    by = code_stamp(WRITER)
    written = {"new": 0, "revised": 0, "unchanged": 0}
    ids, invalid = [], 0
    for n, text in enumerate(raw.decode("utf8").splitlines(), 1):
        if not text.strip():
            continue
        node = _decision(run, n, text, sha, Path(decisions).name)
        invalid += node["attrs"]["action"] == "invalid"
        for k, v in store.write([node], [], written_by=by).items():
            written[k] += v
        ids.append(node["id"])
    return {"decisions": len(ids), "invalid": invalid, "written": written, "ids": ids}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--run", required=True, help="the paper run id the decisions were made on")
    ap.add_argument("--decisions", required=True, help="a decisions.jsonl")
    ap.add_argument("--afterwards", help="the after-the-fact file (tools/decider/afterwards.py)")
    ap.add_argument("--graph-dir", help="a scratch folder to write the graph to (checks)")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    res = load(store, a.run, a.decisions, a.afterwards)
    print(json.dumps({k: v for k, v in res.items() if k != "ids"}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
