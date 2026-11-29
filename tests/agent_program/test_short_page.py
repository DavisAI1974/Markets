"""The short page's command (ticket 32, step 2): tools/kgraph/short_page.py.

Real records only, each read at a NAMED commit into a scratch folder (a shared clone, detached at the commit, with
only the files the command reads checked out). Nothing is written into Markets, markets-data or the platform.
No model, no network, no engine, no tape. A case the real record does not hold goes in the one separated
section at the end of this file, as a real record with exactly the named thing changed.
"""

import subprocess
from pathlib import Path

import pytest

from tools.kgraph import short_page as sp

from .realrecords import PAPER, WORK, data_root

REPO = Path(__file__).resolve().parents[2]
MARKETS_SRC = Path("/home/user/Markets")
PLATFORM_SRC = Path("/home/user/paper-trading-platform")
BRANCH = "ccr-c5bddb47-56g29o"
MARKETS_COMMIT = "64b07f5"              # Markets: the CLAUDE.md the page is made from (the tip the plan names)
DATA_COMMIT = "1e8eab0d"                # markets-data: the sheet, the tickets, agent-runs.jsonl, the start pages (ticket 32's plan was written here)
PLATFORM_COMMIT = "de2d342"             # the platform: the head the page must report
DATA_PATHS = [f"{PAPER}/agent-runs.jsonl", f"{PAPER}/KEYS_WHERE_THEY_ARE.md", f"{PAPER}/BRIEF_STANDING_20261124.md",
              f"{PAPER}/to-questionnaire-what-only-greg-can-say.md", f"{PAPER}/tickets-44-20261124",
              f"{WORK}/NEXT_SESSION_START_*.md", f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"]


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def clone_at(src, commit, dest, paths=()):
    """A shared clone of `src` on BRANCH with its tip set to `commit`; only `paths` checked out. Reads src only."""
    src = Path(src)
    if not src.exists() or subprocess.run(["git", "-C", str(src), "cat-file", "-e", commit + "^{commit}"],
                                          capture_output=True).returncode:
        pytest.skip(f"{src} has no commit {commit}")
    subprocess.run(["git", "clone", "-q", "--no-checkout", "--shared", "--branch", BRANCH, str(src), str(dest)],
                   check=True, capture_output=True)
    _git(dest, "update-ref", "HEAD", _git(dest, "rev-parse", commit).strip())
    if paths:
        _git(dest, "checkout", "HEAD", "--", *paths)
    return dest


@pytest.fixture(scope="module")
def checkouts(tmp_path_factory):
    data_root()
    t = tmp_path_factory.mktemp("short_page_checkouts")
    return (clone_at(MARKETS_SRC, MARKETS_COMMIT, t / "Markets", ["CLAUDE.md"]),
            clone_at(data_root(), DATA_COMMIT, t / "data", DATA_PATHS),
            clone_at(PLATFORM_SRC, PLATFORM_COMMIT, t / "platform"))


@pytest.fixture(scope="module")
def page(checkouts):
    m, d, p = checkouts
    return sp.build(data=d, markets=m, platform=p)


def section(page, n):
    parts = page.split("\n## ")
    return next(p for p in parts if p.startswith(f"{n}. "))


# ---- section 1: where things are ------------------------------------------------------------------------------

def test_section1_each_repository_with_its_branch_and_head_as_the_checkout_stands(page):
    s = section(page, 1)
    assert f"- paper-trading-platform: branch {BRANCH}, head de2d342 (" in s
    assert f"- Markets: branch {BRANCH}, head 64b07f5 (" in s
    assert f"- markets-data: branch {BRANCH}, head 1e8eab0 (" in s


def test_section1_paths_checked_to_exist(page):
    s = section(page, 1)
    assert f"- newest start page: {WORK}/NEXT_SESSION_START_20261129AE.md\n" in s
    assert f"- decisions file: {WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md\n" in s
    assert f"- standing brief: {PAPER}/BRIEF_STANDING_20261124.md\n" in s
    assert f"- tickets folder: {PAPER}/tickets-44-20261124\n" in s
    assert f"- keys page: {PAPER}/KEYS_WHERE_THEY_ARE.md\n" in s
    assert f"- sheet: {PAPER}/to-questionnaire-what-only-greg-can-say.md\n" in s


def test_section1_next_run_number_is_one_more_than_the_highest_run(page, checkouts):
    import json
    rows = (checkouts[1] / PAPER / "agent-runs.jsonl").read_text().splitlines()
    top = max(json.loads(l)["run"] for l in rows if isinstance(json.loads(l).get("run"), int))
    assert f"next agent run number: {top + 1} (the highest run in agent-runs.jsonl is {top})" in section(page, 1)


def test_section1_tickets_each_number_once_with_their_own_lines(page, checkouts):
    s = section(page, 1)
    files = sorted((checkouts[1] / PAPER / "tickets-44-20261124").glob("[0-9]*.md"))
    assert len(files) == 48
    lines = [l for l in s.splitlines() if l.startswith("- ticket ")]
    assert [l.split()[2].rstrip(":") for l in lines] == [f.stem for f in files]
    assert "- ticket 32: not marked; **Blocked by:** 25; **Status:** blocked" in lines
    assert "- ticket 25: marked" in lines                    # its "Shown done by" box is [x] at this commit
    assert "- ticket 01: not marked; **Blocked by:** 2, 3; **Status:** blocked" in lines
    assert "- ticket 03b: marked" in lines
    t47 = (checkouts[1] / PAPER / "tickets-44-20261124" / "47.md").read_text().splitlines()
    b47 = next(l for l in t47 if l.startswith("**Blocked by:**"))
    s47 = next(l for l in t47 if l.startswith("**Status:**"))
    assert f"- ticket 47: not marked; {b47}; {s47}" in lines     # the line is long and holds a colon and a full stop: kept whole
