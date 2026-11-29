"""Tickets 07 and 08: the ties between a rule version and the claims read from the document it points at.

  python3 -m tools.kgraph.rule_ties tie (--run run:NNNN | --session <session id>) [--data] [--platform] [--graph-dir]
  python3 -m tools.kgraph.rule_ties cited-claims --claim-file <file> [--graph-dir]

tie    For each rule version of the own platform, by code only: the document it points at (the url of its own
       DERIVED_FROM link to a Source `src:link:<url>`, read beside the rule file's `evidence` field at the version's
       own commit; where they differ it is said and the rule file's field is used); the claims of the graph read from
       that document; the sections of the document, AT THE COMMIT THE RULE NAMES, whose heading names the rule as a
       whole word; and one DERIVED_FROM link from the rule version to every claim whose quote stands inside one of
       those sections. Every claim of the sections is tied: nothing ranked, capped, sampled or averaged. The second
       run writes nothing new. Nothing existing is changed or removed. One fixed rule more (Greg, 2026-11-29, D1):
       where the document a rule points at names no rule in a heading, the VERSIONS.md beside it at the same commit
       is used; the tie says in its own fields the document the rule points at and the page it was tied through.
cited-claims   For each `cited` ground of a claim file: the claims of the graph read from the cited document whose
       quote stands inside the cited lines at the cited commit, or holds the cited quote.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from .extract import _words, locate_quote
from .store import edge_id

_URL = re.compile(r"^https://github\.com/[^/]+/(?P<repo>[^/]+)/blob/(?P<commit>[0-9a-f]{40})/(?P<path>.+)$")


def parse_url(url: str) -> dict:
    """The repository, the commit and the path of a github blob url; refused, naming it, when it is not one."""
    m = _URL.match(url or "")
    if not m:
        raise ValueError(f"not a github blob url with a full commit: {url!r}")
    return m.groupdict()


def compare_document(link_url: str, field_url: str | None) -> dict:
    """The document a rule version points at: the url of its graph link beside the rule file's `evidence` field.
    Where they differ, that is said, and the rule file's field is the one used."""
    field = field_url or None
    differs = field is not None and field != link_url
    used = field if differs else link_url
    out = dict(parse_url(used), link_url=link_url, field_url=field, differs=differs, said=None)
    if differs:
        out["said"] = f"the graph's link and the rule file's evidence field differ; the rule file's is used ({field})"
    return out


def document_of(store, rv_id: str, platform_dir) -> dict:
    """The document one rule version of the own platform points at (ticket 07 point 1)."""
    from .sources import git
    rv = store.node(rv_id)
    links = sorted(e["dst"][len("src:link:"):] for e in store.edges("DERIVED_FROM")
                   if e["src"] == rv_id and e["dst"].startswith("src:link:"))
    if len(links) != 1:
        raise ValueError(f"{rv_id}: {len(links)} links to a document (src:link:), not one: {links}")
    try:
        import json
        text = git(platform_dir, "show", f"{rv['attrs']['commit']}:paper_platform/rules/{rv['attrs']['rule']}.json")
        field = json.loads(text).get("evidence")
    except (RuntimeError, ValueError):
        field = None
    out = compare_document(links[0], field)
    out["rule_file_read"] = field is not None
    return out


NOT_READ = "the document it points at is not read into claims"


def source_id(repo: str, path: str) -> str:
    """The id of a document as a claim's `source` names it (extract.py: `src:<repo>:<path>`)."""
    return f"src:{repo}:{path}"


NO_HEADING = "no heading of the document names the rule"
_HEADING = re.compile(r"^(#{1,6})\s")


def document_lines(dirs, repo: str, commit: str, path: str) -> list[str]:
    """The lines of a document AT a commit (git show, nothing stripped, so the line numbers are the file's)."""
    r = subprocess.run(["git", "-C", str(dirs[repo]), "show", f"{commit}:{path}"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git show {commit}:{path} in {dirs[repo]}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout.decode("utf-8").splitlines()


def headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """(line, level, text) of every heading: a line beginning with # (one to six, then a space); lines inside a
    fenced block (``` ) are not headings."""
    out, fenced = [], False
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        m = _HEADING.match(line)
        if m and not fenced:
            out.append((n, len(m.group(1)), line))
    return out


def sections(lines: list[str], rule: str) -> list[dict]:
    """Every section whose heading names the rule id as a whole word: from its heading to the line before the next
    heading of the same or a higher level (the end of the file when there is none). None is chosen over another."""
    hs, name, out = headings(lines), re.compile(rf"(?<![A-Za-z0-9_]){re.escape(rule)}(?![A-Za-z0-9_])"), []
    for i, (n, level, text) in enumerate(hs):
        if name.search(text):
            nxt = next((m for m, lv, _ in hs[i + 1:] if lv <= level), len(lines) + 1)
            out.append({"line": n, "end": nxt - 1, "level": level, "heading": text})
    return out


def place_claims(claims: list[dict], lines: list[str], secs: list[dict]) -> tuple[list, list, list]:
    """Each claim of the document, by the reader's own locate_quote on the text AT THE RULE'S COMMIT (the claim's own
    line numbers are of the commit it was read at and are not trusted): (tied, outside every section, not found in the
    text at all). Every claim is in exactly one of the three; none is dropped."""
    tied, outside, not_found = [], [], []
    for c in claims:
        a = c["attrs"]
        found = [(s, locate_quote(a["quote"], lines, s["line"], s["end"])) for s in secs]
        found = [(s, at) for s, at in found if at]
        if found:
            s, at = found[0]
            tied.append({"claim": c["id"], "section_line": s["line"], "heading": s["heading"],
                         "quote_lines": list(at), "read_at": a.get("source_commit"),
                         "also_in_sections": [{"line": t["line"], "heading": t["heading"]} for t, _ in found[1:]]})
        elif locate_quote(a["quote"], lines, 1, len(lines)):
            outside.append(c["id"])
        else:
            not_found.append(c["id"])
    return tied, outside, not_found


PAGE_BESIDE = "VERSIONS.md"


def page_beside(dirs, doc: dict):
    """The VERSIONS.md in the same folder of the same repository at the commit the rule names (Greg, 2026-11-29, D1):
    (its path, its lines), or None when no such page stands there."""
    path = str(Path(doc["path"]).parent / PAGE_BESIDE)
    try:
        return path, document_lines(dirs, doc["repo"], doc["commit"], path)
    except RuntimeError:
        return None


def plan_version(store, dirs, rv_id: str) -> dict:
    """What one rule version of the own platform is tied to, and why not when it is tied to nothing."""
    rv = store.node(rv_id)
    doc = document_of(store, rv_id, dirs["paper-trading-platform"])
    sid = source_id(doc["repo"], doc["path"])
    claims = sorted((c for c in store.nodes("Claim") if c["attrs"].get("source") == sid), key=lambda c: c["id"])
    out = {"rv": rv_id, "rule": rv["attrs"]["rule"], "document": doc, "source": sid, "points_at": sid,
           "through": None, "document_claims": len(claims), "sections": [], "tied": [], "outside_every_section": [],
           "not_found": [], "closed_scope": [], "reason": None}
    if not claims:
        out["reason"] = NOT_READ
        return out
    lines = document_lines(dirs, doc["repo"], doc["commit"], doc["path"])
    out["sections"] = sections(lines, out["rule"])
    if not out["sections"]:
        # the one added rule: the page it points at names no rule in a heading, so the VERSIONS.md beside it at the
        # same commit is used; if there is none, or no heading of it names the rule, no tie, and the reason says so
        page = page_beside(dirs, doc)
        if page is None:
            out["reason"] = f"{NO_HEADING}, and no {PAGE_BESIDE} stands beside it at that commit"
            return out
        psecs = sections(page[1], out["rule"])
        if not psecs:
            out["reason"] = f"{NO_HEADING}, and no heading of the {PAGE_BESIDE} beside it names the rule"
            return out
        psid = source_id(doc["repo"], page[0])
        claims = sorted((c for c in store.nodes("Claim") if c["attrs"].get("source") == psid), key=lambda c: c["id"])
        if not claims:
            out["reason"] = f"{NO_HEADING}, and the {PAGE_BESIDE} beside it is not read into claims"
            return out
        name = doc["path"].rsplit("/", 1)[-1]
        out["through"] = {"path": page[0], "source": psid, "commit": doc["commit"],
                          "words": f"the rule points at {name}, which names no rule in a heading; tied through the "
                                   f"{PAGE_BESIDE} beside it at the same commit {doc['commit'][:8]}"}
        out["source"], out["document_claims"], lines, out["sections"] = psid, len(claims), page[1], psecs
    standing, out["outside_every_section"], out["not_found"] = place_claims(claims, lines, out["sections"])
    # Nothing new may rest on a claim in a closed scope (the store refuses it): such a claim is set aside, with its id,
    # its section and the scope's name, and counted; it is not tied and it is not dropped.
    closed = store.closed_scope_members()
    out["tied"] = [t for t in standing if t["claim"] not in closed]
    out["closed_scope"] = [dict(t, scope=closed[t["claim"]]) for t in standing if t["claim"] in closed]
    return out


def tie(store, dirs, run: str | None, written_by: str, only: list[str] | None = None, session: str | None = None) -> dict:
    """Tie each rule version of the own platform (ticket 07): one DERIVED_FROM link from the rule version to each claim
    whose quote stands in a section of its document that names it. Nothing existing is changed or removed.
    Made by an agent run (`run`), the link carries `run`; made by the main session (`session`), it carries `made_by`
    = "the main session, <session id>" and no run. Exactly one of the two."""
    from .sources import link
    if (run is None) == (session is None):
        raise ValueError("exactly one of run and session names who made the ties")
    who = {"run": run} if run is not None else {"made_by": f"the main session, {session}"}
    rvs = sorted(e["id"] for e in store.nodes("Entity") if e["id"].startswith("rulever:platform:"))
    plans = [plan_version(store, dirs, rv) for rv in rvs if only is None or rv in only]
    standing = {e["id"] for e in store.edges("DERIVED_FROM")}
    edges = []
    for p in plans:
        for t in p["tied"]:
            e = link("DERIVED_FROM", p["rv"], t["claim"], key="rule section",
                     what="the claim's quote stands inside a section of the rule's document whose heading names the rule, "
                          "found again in the text at the commit the rule names",
                     document=p["source"], rule_commit=p["document"]["commit"], heading_line=t["section_line"],
                     heading_text=t["heading"], quote_lines=t["quote_lines"], also_in_sections=t["also_in_sections"],
                     claim_read_at=t["read_at"], **who)
            edges.append(_through(e, dict(p["through"], points_at=p["points_at"])) if p["through"] else e)
    for p in plans:
        p["new_ties"] = sum(edge_id("DERIVED_FROM", p["rv"], t["claim"], "rule section") not in standing for t in p["tied"])
    return {"plans": plans, "written": store.write(edges=edges, written_by=written_by)}


def _through(edge: dict, through: dict) -> dict:
    """The tie made through the page beside the document: its own fields say the document the rule points at AND the page."""
    edge["attrs"].update(points_at=through["points_at"], tied_through=through["source"],
                         tied_through_words=through["words"])
    return edge


def version_line(p: dict) -> str:
    """The one line a rule version has in the output: its ties written, or the reason for none."""
    name = f"{p['rv']}: "
    if not p["tied"] and p["reason"]:
        return name + "no tie: " + p["reason"] + (f" ({p['document']['path']} at {p['document']['commit'][:8]})"
                                                  if p["reason"] != NOT_READ else "") 
    n = len(p["tied"])
    via = f"; {p['through']['words']}" if p["through"] else ""
    said = f"; {p['document']['said']}" if p["document"]["differs"] else ""
    return (name + f"{n} ties ({p['new_ties']} new) to claims of {(p['through'] or p['document'])['path'].rsplit('/', 1)[-1]} at "
            f"{p['document']['commit'][:8]}, sections at lines {[s['line'] for s in p['sections']]}; of the document's "
            f"{p['document_claims']} claims: in the sections {n}, outside every section {len(p['outside_every_section'])}, "
            f"not found at the rule's commit {len(p['not_found'])}, set aside (closed scope) {len(p['closed_scope'])}" + via + said)


def summary(res: dict) -> dict:
    plans = res["plans"]
    reasons: dict[str, int] = {}
    for p in plans:
        if not p["tied"]:
            reasons[p["reason"] or "every claim of its sections is set aside"] = reasons.get(p["reason"] or "every claim of its sections is set aside", 0) + 1
    return {"rule_versions": len(plans), "with_ties": sum(bool(p["tied"]) for p in plans),
            "without_ties": sum(not p["tied"] for p in plans), "without_ties_by_reason": reasons,
            "ties": sum(len(p["tied"]) for p in plans), "written": res["written"],
            "outside_every_section_total": sum(len(p["outside_every_section"]) for p in plans),
            "not_found": sum(len(p["not_found"]) for p in plans),
            "not_found_ids": sorted({(p["rv"], c) for p in plans for c in p["not_found"]}),
            "set_aside_closed_scope": sum(len(p["closed_scope"]) for p in plans),
            "set_aside_closed_scope_ids": [[p["rv"], t["claim"]] for p in plans for t in p["closed_scope"]],
            "document_and_rule_file_differ": [p["rv"] for p in plans if p["document"]["differs"]]}


def cited_claims(store, dirs, claim_file) -> list[dict]:
    """Ticket 08 point 1: for each `cited` ground of a claim file, the claims of the graph read from the cited document
    whose quote stands inside the cited lines of the document at the cited commit, or holds the cited quote, each with
    its id and its lines at that commit. A registered claim (it has a claim_key: not a read of the document) is not
    returned as a read claim; it is listed apart with its id and the reason, and the claim file's own claim is named as
    such (a claim does not rest on its own earlier revision). No choice by hand."""
    import json
    from .sources import git
    d = json.loads(Path(claim_file).read_text(encoding="utf-8"))
    out = []
    for i, g in enumerate(d.get("rests_on", [])):
        if g.get("kind") != "cited":
            continue
        commit = g.get("commit") or git(dirs[g["repo"]], "log", "-1", "--format=%H", "--", g["path"])
        lines = document_lines(dirs, g["repo"], commit, g["path"])
        a, b = int(g["line_start"]), int(g["line_end"])
        cited = _words.findall(g["quote"])
        sid = source_id(g["repo"], g["path"])
        row = {"ground": i, "repo": g["repo"], "path": g["path"], "commit": commit, "line_start": a, "line_end": b,
               "claims": [], "set_aside": []}
        for c in sorted((c for c in store.nodes("Claim") if c["attrs"].get("source") == sid), key=lambda c: c["id"]):
            q = c["attrs"].get("quote") or ""
            at = locate_quote(q, lines, a, b)
            toks = _words.findall(q)
            holds = any(toks[k:k + len(cited)] == cited for k in range(len(toks) - len(cited) + 1)) if cited else False
            if not at and not holds:
                continue
            how = ("its quote stands inside the cited lines" if at else "its quote holds the cited quote")
            if "claim_key" in c["attrs"]:
                own = c["attrs"]["claim_key"] == d.get("claim_key")
                row["set_aside"].append({"claim": c["id"], "claim_key": c["attrs"]["claim_key"], "reason": (
                    "this claim file's own claim: a claim does not rest on its own earlier revision" if own else
                    f"a registered claim (claim_key {c['attrs']['claim_key']}), not a read of the document")})
                continue
            row["claims"].append({"claim": c["id"], "how": how, "lines": list(at or locate_quote(q, lines, 1, len(lines)) or []),
                                  "own_lines": [c["attrs"].get("line_start"), c["attrs"].get("line_end")],
                                  "read_at": c["attrs"].get("source_commit")})
        out.append(row)
    return out


def revised_text(claim_file: dict, ids: list[str]) -> str:
    """The claim file as the claim's next revision: the same file with one {"kind": "claim", "id": ...} ground added
    to the end of rests_on for each id; every other key and ground as it stood (the layout of the file as the first was
    written: indent 1, the characters as they are, a newline at the end)."""
    import json
    d = json.loads(json.dumps(claim_file))
    d["rests_on"] = list(d.get("rests_on", [])) + [{"kind": "claim", "id": i} if isinstance(i, str) else i for i in ids]
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    import argparse
    import json
    import sys
    from .extract import repo_dirs
    from .sources import code_stamp
    from .store import GraphStore
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data")
    common.add_argument("--markets")
    common.add_argument("--platform")
    common.add_argument("--graph-dir")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    t = sub.add_parser("tie", parents=[common])
    who = t.add_mutually_exclusive_group(required=True)
    who.add_argument("--run", help="the agent run that executes the command, as run:NNNN")
    who.add_argument("--session", help="the main session's id: the ties then carry made_by = 'the main session, <id>' and no run")
    c = sub.add_parser("cited-claims", parents=[common])
    c.add_argument("--claim-file", required=True)
    c.add_argument("--write-revised", help="write the claim file as its next revision (the claim grounds added) here")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    if a.verb == "cited-claims":
        rows = cited_claims(store, dirs, a.claim_file)
        if a.write_revised:
            import json
            target = Path(a.write_revised)
            if target.exists():
                print(f"refused: {target} exists; the first file and any file already written are kept as they are", file=sys.stderr)
                return 2
            ids = list(dict.fromkeys(x["claim"] for row in rows for x in row["claims"]))
            first = json.loads(Path(a.claim_file).read_text(encoding="utf-8"))
            have = {g.get("id") for g in first.get("rests_on", []) if g.get("kind") == "claim"}
            target.write_text(revised_text(first, [i for i in ids if i not in have]), encoding="utf-8")
        for row in rows:
            print(f"cited ground rests_on[{row['ground']}]: {row['repo']}:{row['path']} at {row['commit']} lines "
                  f"{row['line_start']}-{row['line_end']}")
            for x in row["claims"]:
                print(f"  {x['claim']}: lines {x['lines'][0]}-{x['lines'][1]} at the cited commit "
                      f"(read at {str(x['read_at'])[:10]} as lines {x['own_lines'][0]}-{x['own_lines'][1]}); {x['how']}")
            for x in row["set_aside"]:
                print(f"  set aside {x['claim']}: {x['reason']}")
            print(f"  counts: claims {len(row['claims'])}, set aside {len(row['set_aside'])}")
        return 0
    if "paper-trading-platform" not in dirs:
        print("no paper-trading-platform checkout: pass --platform", file=sys.stderr)
        return 2
    if a.run is not None and not a.run.startswith("run:"):
        print("--run names the run as run:NNNN", file=sys.stderr)
        return 2
    if a.session is not None and not a.session.strip():
        print("--session names the session by its id", file=sys.stderr)
        return 2
    res = tie(store, dirs, a.run, code_stamp("tools.kgraph.rule_ties"), session=a.session)
    for p in res["plans"]:
        print(version_line(p))
    print(json.dumps(summary(res), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
