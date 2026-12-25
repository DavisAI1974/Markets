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
    """A scratch repository on BRANCH with its tip at `commit` that shares `src`'s objects; only `paths` checked out. Reads src
    only. Made with `init` and an alternates file (what `clone --shared` writes) and not with `clone`: BRANCH is the name the
    scratch repository is given, not a branch `src` must hold, and a clone of a shallow checkout copies every object."""
    src = Path(src)
    if not src.exists() or subprocess.run(["git", "-C", str(src), "cat-file", "-e", commit + "^{commit}"],
                                          capture_output=True).returncode:
        pytest.skip(f"{src} has no commit {commit}")
    common = Path(_git(src, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    subprocess.run(["git", "init", "-q", str(dest)], check=True, capture_output=True)
    (dest / ".git" / "objects" / "info" / "alternates").write_text(f"{common / 'objects'}\n")
    if (common / "shallow").exists():               # where the source's history ends, the scratch repository's ends too
        (dest / ".git" / "shallow").write_bytes((common / "shallow").read_bytes())
    _git(dest, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    _git(dest, "update-ref", "HEAD", _git(src, "rev-parse", commit + "^{commit}").strip())
    # sparse: the files not wanted are skip-worktree, so `git status` of the clone is clean (the page reports changes)
    _git(dest, "sparse-checkout", "set", "--no-cone", *(["/" + p for p in paths] or ["/.nothing-is-called-this"]))
    _git(dest, "checkout", "HEAD", "--")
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


# ---- section 2: the standing rules ----------------------------------------------------------------------------

RULE_SECTIONS = ("Agent roles", "FRANKIE / BOSS standing rules", "The trading rules", "Operating discipline",
                 "Branch & data discipline")


def claude_leads(text):
    """Independent of the command: every top-level bullet of the five sections with its line number and its lead
    (the text inside the first ** pair, wrapped lines joined by one space; no bold lead: the whole bullet)."""
    import re
    lines, got, inside = text.splitlines(), [], False
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            inside = any(line[3:].startswith(x) for x in RULE_SECTIONS)
        elif inside and line.startswith("- "):
            k, whole = n, line[2:]
            while k < len(lines) and lines[k].startswith(" ") and lines[k].strip():
                whole += " " + lines[k].strip()
                k += 1
            m = re.match(r"\*\*(.+?)\*\*", whole)
            got.append((n, m.group(1) if m else whole))
    return got


def test_section2_every_rule_bullet_lead_word_for_word_with_its_line_number(page, checkouts):
    s = section(page, 2)
    leads = claude_leads((checkouts[0] / "CLAUDE.md").read_text())
    assert len(leads) == 40                  # 4 + 6 + 19 + 5 + 6 at Markets 64b07f5 (the 6 holds the HOLD bullet that has no bold lead)
    for n, lead in leads:
        assert f"- line {n}: {lead}\n" in s
    assert len([l for l in s.splitlines() if l.startswith("- line ")]) == 40


def test_section2_holds_the_trade_day_rule_and_the_five_headings(page):
    s = section(page, 2)
    assert ("- line 66: Launch is HOLD. No Frankie, Granite, Pod, EC2 or result-bearing action without Greg's explicit "
            "go.\n") in s
    assert "- line 118: TRADE DAY ONLY, NEVER A CLOCK DAY (Greg, 2026-11-16).\n" in s
    for h in ("### Agent roles (Greg, 2026-11-23)", "### FRANKIE / BOSS standing rules (Greg, 2026-09-16) -- MEMORY",
              "### The trading rules (load-bearing", "### Operating discipline (cross-cutting)",
              "### Branch & data discipline (READ"):
        assert h in s


def test_the_same_state_gives_the_same_bytes(checkouts, page):
    m, d, p = checkouts
    assert sp.build(data=d, markets=m, platform=p) == page


# ---- SEPARATED SECTION: real records with exactly one named thing changed -------------------------------------

def test_a_named_section_the_claude_md_no_longer_has_is_an_error(checkouts, tmp_path):
    # change: the real CLAUDE.md of Markets 64b07f5 with the one heading line "## The trading rules (load-bearing ..."
    # changed to "## The trading rulez (load-bearing ..."; nothing else changed.
    text = (checkouts[0] / "CLAUDE.md").read_text()
    assert text.count("## The trading rules (") == 1
    (tmp_path / "CLAUDE.md").write_text(text.replace("## The trading rules (", "## The trading rulez ("))
    with pytest.raises(sp.ShortPageError, match="no section named: The trading rules"):
        sp.standing_rules(tmp_path)


# ---- section 3: what needs his go -----------------------------------------------------------------------------

GO_SENTENCE = ("Still on Greg's go, each with its budget: a run of the swarm, a run of the token test, switching "
               "Frankie's input, dispatching a loop, reading the documents not read yet, any paper run.")


def sheet_headings(text):
    """Independent of the command: every '### ' heading under a '## STILL HIS' or '## ADDED' part, with its line."""
    got, inside = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            inside = line.startswith("## STILL HIS") or line.startswith("## ADDED")
        elif inside and line.startswith("### "):
            got.append((n, line[4:]))
    return got


def test_section3_the_go_sentence_word_for_word(page):
    assert f"- CLAUDE.md line 39: {GO_SENTENCE}\n" in section(page, 3)


def test_section3_every_sheet_heading_under_still_his_and_added(page, checkouts):
    s = section(page, 3)
    heads = sheet_headings((checkouts[1] / PAPER / "to-questionnaire-what-only-greg-can-say.md").read_text())
    assert len(heads) == 21 and heads[0][0] == 42                   # 9 + 3 + 3 + 2 + 4 at markets-data 1e8eab0d
    for n, h in heads:
        assert f"- sheet line {n}: {h}\n" in s
    assert len([l for l in s.splitlines() if l.startswith("- sheet line ")]) == 21
    assert "- sheet line 62: Ticket 29: who makes the gold set the readers are measured against?\n" in s


def test_a_claude_md_without_the_go_sentence_is_an_error(checkouts, tmp_path):
    # change: the real CLAUDE.md of Markets 64b07f5 with the two words "Still on" changed to "Not on" (the sentence's start);
    # nothing else changed.
    text = (checkouts[0] / "CLAUDE.md").read_text()
    assert text.count("Still on Greg's go") == 1
    (tmp_path / "CLAUDE.md").write_text(text.replace("Still on Greg's go", "Not on Greg's go"))
    with pytest.raises(sp.ShortPageError, match="Still on Greg's go"):
        sp.needs_his_go(checkouts[1], tmp_path)


# ---- the foot: the page's size ----------------------------------------------------------------------------------

def test_the_foot_gives_the_size_of_the_page_above_it_in_characters_and_estimated_tokens(page):
    from tools.kgraph.packet import estimate_tokens
    above, foot = page.rsplit("\n## SIZE\n", 1)
    assert page.endswith("\n")
    assert foot == (f"\nThe page above this line: {len(above)} characters, {estimate_tokens(above)} estimated tokens "
                    "(the graph's own estimate: characters divided by 4, rounded up).\n")


def test_the_foot_is_the_last_thing_on_the_page(page):
    assert page.count("\n## SIZE\n") == 1 and section(page, 3) and page.index("## SIZE") > page.index("## 3. ")


# ---- section 2, the sentence after each lead ---------------------------------------------------------------------

def test_section2_gives_the_first_sentence_after_the_lead_word_for_word(page):
    s = section(page, 2)
    assert ("- line 118: TRADE DAY ONLY, NEVER A CLOCK DAY (Greg, 2026-11-16).\n"
            "  after the lead: A TRADE DAY runs from 18:00 ET the evening before to 17:00 ET on the named date, "
            "so trade day Wednesday is 18:00 ET Tuesday to 17:00 ET Wednesday.\n") in s
    assert "  after the lead: Every claim needs a falsifiable test.\n" in s


def test_section2_a_bullet_whose_lead_is_its_whole_text_has_no_second_line(page):
    s = section(page, 2)
    i = s.index("- line 66: ")
    assert s[i:].split("\n")[1].startswith("- line ") or s[i:].split("\n")[1] == ""     # nothing follows the HOLD bullet's line


def test_section2_every_sentence_is_the_start_of_what_follows_its_lead(page, checkouts):
    import re
    text = (checkouts[0] / "CLAUDE.md").read_text()
    lines = text.splitlines()
    s = section(page, 2)
    n_after = 0
    for n, _ in claude_leads(text):
        whole, k = lines[n - 1][2:], n
        while k < len(lines) and lines[k].startswith(" ") and lines[k].strip():
            whole += " " + lines[k].strip()
            k += 1
        m = re.match(r"\*\*(.+?)\*\*(.*)$", whole)
        rest = m.group(2).strip() if m else ""
        i = s.index(f"- line {n}: ")
        nxt = s[i:].split("\n")[1]
        if rest:
            assert nxt.startswith("  after the lead: ") and rest.startswith(nxt[len("  after the lead: "):]), n
            n_after += 1
        else:
            assert not nxt.startswith("  after the lead: "), n
    assert n_after >= 38


def test_section2_the_longest_sentences_are_whole_not_capped(page):
    # written out from CLAUDE.md at Markets 64b07f5 (lines 53, 170, 302), apart from the command's own cut
    s = section(page, 2)
    assert ("  after the lead: : 57,027 records = 114,054 INPUT/APPLIED entries -> 7,129 gzip blocks of 16 entries (20.9x), "
            "verified in 715 s wall on GitHub run 34962256086 (parent + 3 affinity-bound workers); 19 prefixes "
            "(`sunday_20260915_package/FB/actual-prefixes/`), each seed = the top T_CTX rows by receive time and cursor, "
            "`derivable: true`.\n") in s
    assert ("  after the lead: Every trade rule that came over from the crypto work is removed, together with the code "
            "that factored it in: fee floors, net-of-cost gates, maker and taker fill assumptions, slippage, bps cost "
            "thresholds and crypto-venue strategy rules.\n") in s
    assert ("  after the lead: Every data file, table, workbook, CSV/parquet/gz/tar part, render, export, receipt bundle, "
            "research result, handoff evidence and task output is committed to `markets-data` (index: its "
            "`MARKET_DATA_INDEX.md`), never to this repo.\n") in s


def test_section2_opening_words_say_what_it_gives(page):
    s = section(page, 2)
    assert ("The bold lead of every rule bullet of Markets CLAUDE.md under five sections, each with its line number in "
            "that file, and under it the first sentence that follows the lead, both word for word. The rest of each "
            "bullet is in the file at the line named.\n") in s


# ---- uncommitted changes on the page ------------------------------------------------------------------------------

def test_section1_each_checkout_says_it_has_no_uncommitted_changes_when_clean(page):
    s = section(page, 1)
    for label in ("paper-trading-platform", "Markets", "markets-data"):
        i = s.index(f"- {label}: branch ")
        assert s[i:].split("\n")[1] == "  (no uncommitted changes)", label


# ---- SEPARATED SECTION (more): a real clone with one tracked file changed ------------------------------------------

def test_a_checkout_with_a_changed_tracked_file_names_the_file(tmp_path):
    # change: a fresh clone of Markets at 64b07f5 (the same one the checks make) with ONE tracked file, CLAUDE.md,
    # changed by one appended line "an uncommitted line"; nothing committed, nothing else changed.
    m = clone_at(MARKETS_SRC, MARKETS_COMMIT, tmp_path / "Markets", ["CLAUDE.md"])
    with open(m / "CLAUDE.md", "a") as f:
        f.write("an uncommitted line\n")
    lines = sp.repo_line("Markets", m).split("\n")
    assert lines[0].startswith(f"- Markets: branch {BRANCH}, head 64b07f5 (")
    assert lines[1:] == ["  uncommitted changes: CLAUDE.md"]
