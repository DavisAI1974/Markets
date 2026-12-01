"""The tastytrade sandbox's results are out of the code and the checks (Greg, 2026-11-30: "Take all tasty sandbox results
out. We were only testing the mechanics of our rules. There should be no data derived from that"; "The data was thin and
not much of it.").

Two things are held here, on real records only.

1. No file of the repository (every tracked text file; Greg's own handoff files are listed by name in LEFT_ON_HIS_WORD, printed and not changed) names a path of the sandbox's recordings or runs (the folders `7e/`, `live-runs/`,
   `step0-20261124/`), the sandbox account, a sandbox run's name (orders-2026..., closeout-2026...,
   feed-only-2026...) or a figure of the recordings. The words that would be named are held in the lists below; this file
   is the one file that may hold them.
2. The graph of markets-data as it stood at 1151a50b (the commit that took the sandbox out of it), read into a scratch
   folder, holds no Order or Fill whose run is not a 32-hex id, and no link from an Order or a Fill to the tastytrade scope.
   markets-data is only read.
"""

import json
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

from .realrecords import data_root

MARKETS = Path(__file__).resolve().parents[2]
GRAPH_WITHOUT_THE_SANDBOX = "1151a50b"
TEXT = {".py", ".md", ".json", ".yml", ".yaml", ".txt", ".jsonl", ".toml", ".cfg", ".sh"}

# (what it names, the pattern). Each pattern is built from pieces so that this file does not hold a word it forbids.
FORBIDDEN = [
    ("a path under the recordings", r"paper-trading-20261123/7e\b|PAPER\}?/7e\b|[\"'/ ]7e/sandbox"),
    ("a path under the run folders", "live" + r"-runs"),
    ("a path under the step-0 trace", "step0" + r"-2026"),
    ("the sandbox account", "5WY" + r"79188"),
    ("a sandbox run's name", r"\b(?:orders|closeout|feed-only)-2026\d{4}T\d{6}Z"),
    ("the sandbox's results by name", r"sandbox run|sandbox recording|sandbox stream|sandbox fills|sandbox account|sandbox feed"),
    ("the sandbox's contract", "/" + r"NGF[0-9]"),
    ("the sandbox feed's lag", "900" + r" seconds"),
    ("a figure of the recordings", r"141 of 440|9 of 107|\b440 (?:trade )?prints|\b107 trade prints|short 13 lots|"
                                   r"third of the prints have no side"),
]


# Greg's own handoff files (the zip he sent, committed as he sent them): they are NOT changed here. Left on his word, by name: a hit in one of
# them is printed (pytest -s shows it) and is not a failure; a hit in any other file of the repository is.
LEFT_ON_HIS_WORD = (
    "research/kalshi/frankie_boss/CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md",
    "research/kalshi/frankie_boss/CODEX_PROMPT_AMENDMENTS_20261123.md",
    "research/kalshi/frankie_boss/README_HANDOFF_20261123.md",
)


def _files():
    """EVERY tracked text file of the repository (git ls-files), this file apart."""
    names = subprocess.run(["git", "-C", str(MARKETS), "ls-files"], capture_output=True, text=True, check=True).stdout.splitlines()
    for name in names:
        p = MARKETS / name
        if p.suffix in TEXT and p.is_file() and p != Path(__file__).resolve():
            yield p


def _hits(p):
    out = []
    for n, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
        for what, pat in FORBIDDEN:
            if re.search(pat, line, re.I if what in ("the sandbox's results by name", "a figure of the recordings") else 0):
                out.append(f"{p.relative_to(MARKETS)}:{n}: {what}: {line.strip()[:110]}")
    return out


def test_no_file_of_the_repository_names_the_sandboxs_results_but_the_ones_left_on_gregs_word():
    found, left = [], []
    for p in _files():
        (left if str(p.relative_to(MARKETS)) in LEFT_ON_HIS_WORD else found).extend(_hits(p))
    for line in left:
        print("LEFT ON GREG'S WORD, not changed:", line)
    assert not found, f"{len(found)} lines name the sandbox's results:\n" + "\n".join(found)


def test_the_scan_reaches_gregs_files_and_prints_what_it_finds_there():
    names = {str(p.relative_to(MARKETS)) for p in _files()}
    assert set(LEFT_ON_HIS_WORD) <= names, set(LEFT_ON_HIS_WORD) - names
    hits = [h for n in LEFT_ON_HIS_WORD for h in _hits(MARKETS / n)]
    assert any("CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md:179: the sandbox's results by name" in h for h in hits), hits
    assert any(str(p.relative_to(MARKETS)).startswith("research/") for p in _files()), "the scan does not reach research/"


def _graph_at(commit, dest):
    root = data_root()
    r = subprocess.run(["git", "-C", str(root), "archive", commit, "graph"], capture_output=True)
    if r.returncode:
        pytest.skip(f"markets-data commit {commit} is not in {root}")
    tar = dest / "g.tar"
    tar.write_bytes(r.stdout)
    with tarfile.open(tar) as t:
        t.extractall(dest, filter="data")
    tar.unlink()
    return dest / "graph"


def _lines(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def test_the_graph_without_the_sandbox_holds_no_order_or_fill_of_a_sandbox_run(tmp_path):
    g = _graph_at(GRAPH_WITHOUT_THE_SANDBOX, tmp_path)
    ids, bad = set(), []
    for kind in ("Order", "Fill"):
        for n in _lines(g / "nodes" / f"{kind}.jsonl"):
            ids.add(n["id"])
            run = str(n["attrs"].get("run"))
            if not re.fullmatch(r"[0-9a-f]{32}", run):
                bad.append((n["id"], run))
    assert ids, "no Order or Fill read: the check would hold nothing"
    assert not bad, f"{len(bad)} Orders or Fills of a run that is not a 32-hex id, e.g. {bad[:3]}"
    tied = [e["id"] for e in _lines(g / "edges" / "MEMBER_OF.jsonl")
            if e["dst"] == "scope:tastytrade-platform-issue" and e["src"] in ids]
    assert not tied, f"{len(tied)} links from an Order or a Fill to the tastytrade scope, e.g. {tied[:3]}"
