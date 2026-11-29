"""Ticket 09: a decider's decisions as nodes of the graph.

  python3 -m tools.kgraph.ingest_decisions --data <markets-data checkout> --run <paper run id>
        --decisions <decisions.jsonl> [--afterwards <afterwards.jsonl>] [--graph-dir <scratch>]

One `Decision` node for each line of `decisions.jsonl` (`tools/decider/serve.py` `Server.log`), the line held WHOLE under
`line` (every field as written), with the file's sha256 and the line's number. The id is `decision:<run>:<sequence>`; a second
line for the same sequence is its own revision of that node (the first stays in the history), never dropped. Every line is
loaded: a line that is not JSON, or that carries no whole-number sequence or no action, is loaded too, with `action: invalid`
and its reason (`invalid_reason`), the text as it stands in the file (`raw`) when it could not be read.
THE TIE TO THE CLAIM: `Decision -DERIVED_FROM-> Claim` for each REGISTERED claim whose artifact is the decider program that
answered (the program's whole path, found from the name, the commit and the sha256 on the line, as the claim's `artifact_path` holds it) and whose text names the reason tag the line's `why` carries (a take
carries the program's no-ground words). A decision that matches none is loaded all the same and says
`bears_on: none registered`, with `looked_for` (the program and the tag). No tie is guessed from any other words.
THE AFTER-THE-FACT NODE (`--afterwards`): `Afterwards -DERIVED_FROM-> Decision`, the line held whole, `known_only_afterwards:
true`. It is loaded ONLY for a decision whose every claim has an outcome release on record for its CURRENT revision that
names a record of this run (`outcome.releases_of`); a decision that bears on no registered claim has its Afterwards held
too. A held line is printed with its reason and nothing is dropped: a later load, after the release, adds it.
Only added to: a second load of the same file writes nothing new. No model, no run of the platform, no tape.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from . import defend, outcome
from .sources import code_stamp, link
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


TAG = re.compile(r"\[[A-Za-z0-9_-]+\]")
NO_GROUND = "no ground in the packet to skip"       # the program's own words for a take (decider_v1.py TAKE_WHY)


def _looked_for(attrs: dict) -> dict:
    """What a tie is looked for by, and nothing else: the program that answered (`by` is `program:<file>@<commit>`) and the
    reason tag the `why` carries (a take carries the program's no-ground words instead)."""
    by, why = attrs["line"].get("by"), attrs["line"].get("why")
    prog = by[len("program:"):].split("@")[0] if isinstance(by, str) and by.startswith("program:") else None
    m = TAG.search(why) if isinstance(why, str) else None
    tag = m.group(0) if m else (NO_GROUND if isinstance(why, str) and why.startswith(NO_GROUND) else None)
    return {"program": prog, "tag": tag}


REPO = Path(__file__).resolve().parents[2]       # the Markets checkout this code is in: where a decider program lives
COMMIT = re.compile(r"[0-9a-f]{40}")


def _git(repo: Path, *a: str) -> bytes | None:
    r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def _program_path(attrs: dict, looked: dict, repo: Path, cache: dict) -> tuple[str | None, str | None, str | None]:
    """(whole repository-relative path of the program that answered, the commit it names, why no path). A decision line holds
    the program's file NAME, the commit of that file and the sha256 of its bytes (`serve.program_identity`), not its folder. The
    path is the one file of that commit's tree with that name whose bytes at that commit have that sha256. The commit is used
    to find the file; it is not compared with any claim's commit."""
    by, sha = attrs["line"].get("by"), attrs["line"].get("program_sha256")
    commit = by.split("@", 1)[1] if isinstance(by, str) and "@" in by else None
    name = looked["program"]
    if not name or not commit or not COMMIT.fullmatch(commit):
        return None, commit, f"the line names no commit of the program ({commit!r}), so its folder cannot be read"
    key = (name, commit, sha)
    if key not in cache:
        tree = _git(repo, "ls-tree", "-r", "--name-only", commit)
        names = [] if tree is None else [x for x in tree.decode("utf8").splitlines() if x.rsplit("/", 1)[-1] == name]
        same = [x for x in names if hashlib.sha256(_git(repo, "show", f"{commit}:{x}") or b"").hexdigest() == sha]
        cache[key] = (same[0], None) if len(same) == 1 else (None, (
            f"commit {commit} is not in {repo}" if tree is None else
            f"no file named {name} at commit {commit} has the program_sha256 of the line" if not same else
            f"{len(same)} files named {name} at commit {commit} have the program_sha256 of the line: {same}"))
    path, why = cache[key]
    return path, commit, why


def _claims_for(store: GraphStore, looked: dict, path: str | None) -> list[str]:
    """The registered claims whose artifact is the program that answered: the program's WHOLE path as the claim holds it
    (`artifact_path`, in the Markets repository) is the whole path the line names, and whose text holds the tag."""
    if not path or not looked["tag"]:
        return []
    return sorted(c["id"] for c in store.nodes("Claim")
                  if c["attrs"].get("registration") == defend.REGISTRATION
                  and c["attrs"].get("artifact_repo") == "Markets"
                  and c["attrs"].get("artifact_path") == path
                  and looked["tag"] in str(c["attrs"].get("text", "")))


def _unreleased(store: GraphStore, run: str, claims: list[str]) -> list[str]:
    """For each claim, why no release of its CURRENT revision names a record of this paper run (a released record whose path
    holds the run id); empty when every claim has one. A claim's outcome is released by `outcome release`, one rule."""
    out = []
    for cid in claims:
        rev = store.node(cid)["rev"]
        rel = [r for r in outcome.releases_of(store, cid) if r["attrs"].get("claim_revision") == rev]
        if not rel:
            out.append(f"{cid} revision {rev} has no outcome release on record")
        elif not any(run in x["path"] for r in rel for x in r["attrs"]["records"]):
            out.append(f"{cid} revision {rev}: its outcome release names no record of the run {run}")
    return out


def _afterwards_node(run: str, line: dict, n: int, sha: str, fname: str) -> dict:
    return {"id": f"afterwards:{run}:{line['sequence']}", "type": "Afterwards",
            "attrs": {"run": run, "sequence": line["sequence"], "known_only_afterwards": True, "line": line,
                      "line_number": n, "file_sha256": sha, "afterwards_file": fname}}


def _load_afterwards(store: GraphStore, run: str, path, written: dict, by: str) -> tuple[int, list[dict]]:
    """Each line of the after-the-fact file is loaded ONLY for a decision of this run that is loaded, that bears on at least
    one registered claim, and whose every claim has its outcome released (`_unreleased`). Every other line is HELD, with
    its reason; none is dropped. The header line (`header: true`) is no decision's and is not a line to hold."""
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    loaded, held = 0, []
    for n, text in enumerate(raw.decode("utf8").splitlines(), 1):
        if not text.strip():
            continue
        try:
            line = json.loads(text)
        except ValueError as e:
            held.append({"line_number": n, "sequence": None, "reason": f"the line is not JSON ({e})"})
            continue
        if not isinstance(line, dict):
            held.append({"line_number": n, "sequence": None, "reason": "the line is not an object"})
            continue
        if line.get("header") is True:
            continue
        seq = line.get("sequence")
        d = store.node(f"decision:{run}:{seq}") if type(seq) is int else None
        if d is None:
            held.append({"line_number": n, "sequence": seq, "reason": "no decision of this sequence is loaded for the run"})
            continue
        bears = d["attrs"].get("bears_on")
        if not isinstance(bears, list):
            held.append({"line_number": n, "sequence": seq, "reason": f"{d['id']} bears on no registered claim, so no outcome release can name it"})
            continue
        why = _unreleased(store, run, bears)
        if why:
            held.append({"line_number": n, "sequence": seq, "reason": "no outcome release for: " + "; ".join(why)})
            continue
        node = _afterwards_node(run, line, n, sha, Path(path).name)
        for k, v in store.write([node], [link("DERIVED_FROM", node["id"], d["id"])], written_by=by).items():
            written[k] += v
        loaded += 1
    return loaded, held


def load(store: GraphStore, run: str, decisions, afterwards=None) -> dict:
    raw = Path(decisions).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    by = code_stamp(WRITER)
    written = {"new": 0, "revised": 0, "unchanged": 0}
    ids, invalid, paths = [], 0, {}
    for n, text in enumerate(raw.decode("utf8").splitlines(), 1):
        if not text.strip():
            continue
        node = _decision(run, n, text, sha, Path(decisions).name)
        invalid += node["attrs"]["action"] == "invalid"
        edges = []
        if node["attrs"]["action"] == "invalid":        # nothing can be looked for in a line that cannot be read as a decision
            node["attrs"]["looked_for"] = {"nothing_could_be_looked_for": node["attrs"]["invalid_reason"]}
            node["attrs"]["bears_on"] = "none registered"
        elif isinstance(node["attrs"].get("line"), dict):
            looked = _looked_for(node["attrs"])
            path, commit, why = _program_path(node["attrs"], looked, REPO, paths)
            claims = _claims_for(store, looked, path)
            node["attrs"]["looked_for"] = looked
            node["attrs"]["program_path"], node["attrs"]["program_commit"] = path, commit
            if why:
                node["attrs"]["program_path_not_found"] = why
            node["attrs"]["bears_on"] = claims or "none registered"
            edges = [link("DERIVED_FROM", node["id"], c, tag=looked["tag"], program=looked["program"], program_path=path,
                          program_commit=commit) for c in claims]
        for k, v in store.write([node], edges, written_by=by).items():
            written[k] += v
        ids.append(node["id"])
    res = {"decisions": len(ids), "invalid": invalid, "written": written, "ids": ids}
    if afterwards is not None:
        res["afterwards_loaded"], res["afterwards_held"] = _load_afterwards(store, run, afterwards, written, by)
    return res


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
    for h in res.get("afterwards_held", []):
        print(f"HELD afterwards line {h['line_number']} (sequence {h['sequence']}): {h['reason']}")
    print(json.dumps({k: v for k, v in res.items() if k not in ("ids", "afterwards_held")} |
                     {"afterwards_held": len(res.get("afterwards_held", []))}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
