"""The short page: where things are, the standing rules, what needs his go (ticket 32, step 2).

    python3 -m tools.kgraph.short_page --data <markets-data> --markets <Markets> --platform <platform> [--out FILE]

No model, no network. It reads git and files only, and the same state of git gives the same bytes. It writes
nothing but the page: to --out (a scratch file outside every git repository) or to the screen.
A thing the page must hold that is not there is an error, never a silence. Nothing is reworded, cut or ranked.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

WORK = "tasks/family-research-20261022/research-union-current"
PAPER = f"{WORK}/paper-trading-20261123"


class ShortPageError(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode:
        raise ShortPageError(f"git {' '.join(args)} in {repo} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def _git_raw(repo: Path, *args: str) -> str:
    """Like _git but the output is not stripped (a porcelain line starts with a space)."""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode:
        raise ShortPageError(f"git {' '.join(args)} in {repo} failed: {r.stderr.strip()}")
    return r.stdout


def repo_line(label: str, repo: Path) -> str:
    branch = _git(repo, "branch", "--show-current") or "detached"
    head = _git(repo, "rev-parse", "HEAD")
    date = _git(repo, "log", "-1", "--format=%cs", "HEAD")
    changed = [l[3:] for l in _git_raw(repo, "status", "--porcelain").splitlines()]
    note = "  uncommitted changes: " + ", ".join(changed) if changed else "  (no uncommitted changes)"
    return f"- {label}: branch {branch}, head {head[:7]} ({date})\n{note}"


def newest_start_page(data: Path) -> str | None:
    """NEXT_SESSION_START_<date><letters>.md: the newest by date, then by the letters (AB < AC < AD < AE)."""
    pages = []
    for p in (data / WORK).glob("NEXT_SESSION_START_*.md"):
        m = re.fullmatch(r"NEXT_SESSION_START_(\d{8})([A-Z]+)\.md", p.name)
        if m:
            pages.append((m.group(1), len(m.group(2)), m.group(2), p.name))
    return f"{WORK}/{max(pages)[3]}" if pages else None


def next_run_number(data: Path) -> tuple[int, int]:
    f = data / PAPER / "agent-runs.jsonl"
    if not f.exists():
        raise ShortPageError(f"{PAPER}/agent-runs.jsonl does not exist: the next run number cannot be told")
    runs = []
    for line in f.read_text().splitlines():
        if line.strip():
            r = json.loads(line).get("run")
            if isinstance(r, int):
                runs.append(r)
    if not runs:
        raise ShortPageError("agent-runs.jsonl holds no run number")
    return max(runs) + 1, max(runs)


def ticket_lines(data: Path) -> list[str]:
    folder = data / PAPER / "tickets-44-20261124"
    files = sorted(folder.glob("[0-9]*.md"), key=lambda p: p.stem)
    if not files:
        raise ShortPageError(f"no ticket files in {folder}")
    out = []
    for f in files:
        lines = f.read_text().splitlines()
        boxes = [l for l in lines if re.match(r"- \[( |x)\] Shown done by", l)]
        if boxes and all(l.startswith("- [x]") for l in boxes):
            out.append(f"- ticket {f.stem}: marked")
            continue
        blocked = [l for l in lines if l.startswith("**Blocked by:**")]
        status = [l for l in lines if l.startswith("**Status:**")]
        if len(blocked) != 1 or len(status) != 1:
            raise ShortPageError(f"{f.name}: expected one Blocked by line and one Status line, found "
                                 f"{len(blocked)} and {len(status)}")
        out.append(f"- ticket {f.stem}: not marked; {blocked[0]}; {status[0]}")
    return out


def where_things_are(data: Path, markets: Path, platform: Path) -> str:
    out = ["## 1. WHERE THINGS ARE", "",
           "The three repositories, branch and head as each checkout stands:",
           repo_line("paper-trading-platform", platform), repo_line("Markets", markets),
           repo_line("markets-data", data), "",
           "Paths in markets-data (each checked to exist):"]
    start = newest_start_page(data)
    for label, rel in (("newest start page", start),
                       ("decisions file", f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"),
                       ("standing brief", f"{PAPER}/BRIEF_STANDING_20261124.md"),
                       ("tickets folder", f"{PAPER}/tickets-44-20261124"),
                       ("keys page", f"{PAPER}/KEYS_WHERE_THEY_ARE.md"),
                       ("sheet", f"{PAPER}/to-questionnaire-what-only-greg-can-say.md")):
        if rel is None or not (data / rel).exists():
            out.append(f"- {label}: {rel or 'none found'} -- DOES NOT EXIST in this checkout")
        else:
            out.append(f"- {label}: {rel}")
    nxt, top = next_run_number(data)
    out += ["", f"- next agent run number: {nxt} (the highest run in agent-runs.jsonl is {top})", "",
            "The tickets, each number once (marked = its \"Shown done by\" box is [x]; otherwise its own "
            "\"Blocked by\" and \"Status\" lines word for word):"]
    out += ticket_lines(data)
    return "\n".join(out) + "\n"


RULE_SECTIONS = ("Agent roles", "FRANKIE / BOSS standing rules", "The trading rules", "Operating discipline",
                 "Branch & data discipline")


def first_sentence(rest: str) -> str:
    """The first sentence of `rest` (the text after a bullet's bold lead, wrapped lines already joined by one space):
    up to and including the first '.' that is followed by a space or the end and is not inside backticks, double
    quotes or parentheses. With no such full stop, all of `rest` (the end of the bullet). Nothing is reworded."""
    rest = rest.strip()
    tick = quote = False
    depth = 0
    for i, c in enumerate(rest):
        if c == "`":
            tick = not tick
        elif tick:
            continue
        elif c == '"':
            quote = not quote
        elif quote:
            continue
        elif c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        elif c == "." and depth == 0 and (i + 1 == len(rest) or rest[i + 1] == " "):
            return rest[:i + 1]
    return rest


def standing_rules(markets: Path) -> str:
    """The bold lead of every top-level rule bullet of CLAUDE.md under the five named sections, word for word, with
    its line number; a bullet with no bold lead is given whole. A named section the file no longer has is an error."""
    f = markets / "CLAUDE.md"
    if not f.exists():
        raise ShortPageError(f"{f} does not exist")
    lines = f.read_text().splitlines()
    heads = {}
    for n, line in enumerate(lines):
        if line.startswith("## "):
            for name in RULE_SECTIONS:
                if line[3:].startswith(name):
                    heads[name] = n
    missing = [x for x in RULE_SECTIONS if x not in heads]
    if missing:
        raise ShortPageError(f"CLAUDE.md has no section named: {', '.join(missing)}")
    out = ["## 2. THE STANDING RULES", "",
           "The bold lead of every rule bullet of Markets CLAUDE.md under five sections, each with its line number in "
           "that file, and under it the first sentence that follows the lead, both word for word. The rest of each "
           "bullet is in the file at the line named."]
    for name in RULE_SECTIONS:
        start = heads[name]
        end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
        out += ["", "### " + lines[start][3:]]
        for n in range(start + 1, end):
            if not lines[n].startswith("- "):
                continue
            # the bullet's text: its line and the indented lines under it, joined by one space (a lead may wrap)
            text, k = lines[n][2:], n + 1
            while k < end and lines[k].startswith(" ") and lines[k].strip():
                text += " " + lines[k].strip()
                k += 1
            if text.startswith("**"):
                close = text.find("**", 2)
                if close < 0:
                    raise ShortPageError(f"CLAUDE.md line {n + 1}: a bullet whose bold lead never closes")
                rest = first_sentence(text[close + 2:])
                text = text[2:close]
                out.append(f"- line {n + 1}: {text}")
                if rest:
                    out.append(f"  after the lead: {rest}")
                continue
            out.append(f"- line {n + 1}: {text}")      # no bold lead (the HOLD bullet): the whole bullet, nothing cut
    return "\n".join(out) + "\n"


def needs_his_go(data: Path, markets: Path) -> str:
    """The CLAUDE.md sentence that begins "Still on Greg's go", then every heading of the sheet under its STILL HIS and
    ADDED parts, each word for word with its line number."""
    f = markets / "CLAUDE.md"
    if not f.exists():
        raise ShortPageError(f"{f} does not exist")
    lines = f.read_text().splitlines()
    at = next((n for n, l in enumerate(lines) if "Still on Greg's go" in l), None)
    if at is None:
        raise ShortPageError("CLAUDE.md has no sentence beginning \"Still on Greg's go\"")
    text, k = lines[at][lines[at].index("Still on Greg's go"):], at + 1
    while "." not in text and k < len(lines) and lines[k].strip():
        text += " " + lines[k].strip()
        k += 1
    sentence = text[:text.index(".") + 1]
    sheet = data / PAPER / "to-questionnaire-what-only-greg-can-say.md"
    if not sheet.exists():
        raise ShortPageError(f"{sheet} does not exist")
    out = ["## 3. WHAT NEEDS HIS GO", "",
           "The sentence of CLAUDE.md that names what is still on Greg's go (line wraps joined by one space):",
           f"- CLAUDE.md line {at + 1}: {sentence}", "",
           "Every heading of the sheet (to-questionnaire-what-only-greg-can-say.md) under its STILL HIS and ADDED parts, "
           "word for word, each with its line number in the sheet:"]
    inside, found = False, 0
    for n, line in enumerate(sheet.read_text().splitlines(), 1):
        if line.startswith("## "):
            inside = line.startswith("## STILL HIS") or line.startswith("## ADDED")
        elif inside and line.startswith("### "):
            out.append(f"- sheet line {n}: {line[4:]}")
            found += 1
    if not found:
        raise ShortPageError("the sheet has no heading under STILL HIS or ADDED")
    return "\n".join(out) + "\n"


def build(data: Path, markets: Path, platform: Path) -> str:
    data, markets, platform = Path(data), Path(markets), Path(platform)
    head = ("# SHORT PAGE: where things are, the standing rules, what needs his go\n\n"
            "Made by `python3 -m tools.kgraph.short_page`: no model, git and files only; the same state of git gives "
            "the same bytes. Nothing on it is reworded.\n")
    above = (head + "\n" + where_things_are(data, markets, platform) + "\n" + standing_rules(markets) + "\n"
             + needs_his_go(data, markets))
    return above + "\n## SIZE\n\n" + size_foot(above)


def size_foot(above: str) -> str:
    """The size of everything above the foot, in characters and in the estimated tokens the graph's text uses."""
    from .packet import estimate_tokens
    return (f"The page above this line: {len(above)} characters, {estimate_tokens(above)} estimated tokens "
            "(the graph's own estimate: characters divided by 4, rounded up).\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--markets", required=True, type=Path)
    ap.add_argument("--platform", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    try:
        page = build(a.data, a.markets, a.platform)
    except ShortPageError as e:
        print(f"short_page: {e}", file=sys.stderr)
        return 2
    if a.out:
        a.out.write_text(page)
    else:
        sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
