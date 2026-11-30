"""Ticket 28, point 2: `extract prompt --max-bytes N` writes one brief file and one pieces file for EACH piece of at most N bytes of the
document (or of the line range given), whole entries only, named by the document and its lines, and prints the list.

Real records only: the real ROOT_GAMEPLAN_DECISIONS.md of markets-data at commit dec328955c (a scratch clone with that file and the
checkout's MANIFEST.json checked out at it: the wording the nine hand cuts were made from, which their pieces name as `@dec328955c`; the
file has been added to since, so its line numbers at any later commit are not theirs), and the nine pieces the main session cut by hand
at 15,500 bytes over lines 10627 to 11345 (their pieces files under graph/reads/, read at e987663f).

What failed before: the scratch clone held the one file but no MANIFEST.json, so `markets_data_root` passed over it and the command read
the LIVE markets-data checkout, whose decisions file has been added to (its pieces ran to 11352 and began at 10616)."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract
from tools.kgraph.store import GraphStore

from .realrecords import WORK, data_root

COMMIT = "e987663f"          # the pieces files of the hand cuts are read here
DOC_AT = "dec328955c"        # the decisions file as the hand cuts were made from it
DOC = f"{WORK}/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
FIRST, LAST, N = 10627, 11345, 15500


def git(*a, cwd=None):
    r = subprocess.run(["git", *a], capture_output=True, text=True, cwd=cwd)
    if r.returncode:
        pytest.skip(f"git {' '.join(a[:3])} failed: {r.stderr.strip()[:200]}")
    return r.stdout


@pytest.fixture(scope="module")
def clone(tmp_path_factory):
    root = data_root()
    c = tmp_path_factory.mktemp("md") / "markets-data"
    git("clone", "-q", "-n", "--shared", str(root), str(c))
    git("update-ref", "--no-deref", "HEAD", DOC_AT, cwd=c)
    git("checkout", "-q", DOC_AT, "--", "MANIFEST.json", DOC, cwd=c)
    return root, c


def hand_cuts(root):
    cuts = []
    for name in git("ls-tree", "--name-only", f"{COMMIT}:graph/reads", cwd=root).split():
        if re.fullmatch(r"run-04(7[89]|8[0-2])-DECISIONS-L\d+-\d+\.pieces\.json", name):
            for p in json.loads(git("show", f"{COMMIT}:graph/reads/{name}", cwd=root)):
                cuts.append((p["first"], p["last"]))
    return sorted(cuts)


def run(clone_dir, root, tmp_path, n, only=""):
    out = tmp_path / "briefs"
    rc = extract.main(["--data", str(clone_dir), "--graph-dir", str(tmp_path / "g"), "prompt",
                       "--doc", f"markets-data:{DOC}{only}", "--max-bytes", str(n), "--out", str(out)])
    assert rc == 0
    return out


def test_one_brief_and_pieces_file_for_each_piece_of_at_most_n_bytes_and_they_are_the_nine_cuts_made_by_hand(clone, tmp_path, capsys):
    root, c = clone
    out = run(c, root, tmp_path, N, f"#L{FIRST}-L{LAST}")
    said = capsys.readouterr().out
    lines = (c / DOC).read_text(encoding="utf-8").splitlines()
    listing = sorted((json.loads(f.read_text())[0]["first"], json.loads(f.read_text())[0]["last"], f)
                     for f in out.glob("*.pieces.json"))
    assert [(a, b) for a, b, _ in listing] == hand_cuts(root) and len(listing) == 9
    for a, b, f in listing:
        assert re.fullmatch(rf"ROOT_GAMEPLAN_DECISIONS\.[0-9a-f]{{6}}-L{a}-{b}\.txt\.pieces\.json", f.name)    # the document, its path's hash, its lines
        brief = f.with_name(f.name[:-len(".pieces.json")])
        assert brief.exists() and str(brief) in said
        text = brief.read_text(encoding="utf-8")
        assert sum(len(lines[i - 1].encode()) + 1 for i in range(a, b + 1)) <= N
        assert text.count("===== PIECE ") == 1 and f"{a}| {lines[a - 1]}" in text and f"{b}| {lines[b - 1]}" in text
        assert f"{b + 1}| " not in text and (a == 1 or f"{a - 1}| " not in text)
        assert text.startswith(extract.BRIEF_HEAD)                                    # each brief has the reader's own head


def test_a_cut_is_only_at_an_entry_start_and_an_entry_longer_than_n_stays_whole(clone, tmp_path):
    root, c = clone
    lines = (c / DOC).read_text(encoding="utf-8").splitlines()
    starts = {i for i, l in enumerate(lines, 1) if i == 1 or l.startswith("#") or l.startswith("- ")}
    out = run(c, root, tmp_path, 1500, "#L10627-L10740")       # 1,500 bytes: the longer entries of these lines do not fit in it
    got = sorted((json.loads(f.read_text())[0]["first"], json.loads(f.read_text())[0]["last"]) for f in out.glob("*.pieces.json"))
    assert len(got) > 9
    assert got[0][0] == 10627 and all(a in starts and b + 1 in starts for a, b in got)
    assert all(got[i][1] + 1 == got[i + 1][0] for i in range(len(got) - 1))            # no line lost, none twice
    big = [(a, b) for a, b in got if sum(len(lines[i - 1].encode()) + 1 for i in range(a, b + 1)) > 1500]
    assert big and all(len([s for s in starts if a <= s <= b]) == 1 for a, b in big)  # over N only where it is one whole entry


def test_two_documents_with_one_stem_are_named_apart_and_nothing_existing_is_overwritten(clone, tmp_path, capsys):
    root, c = clone
    other = "tasks/family-research-20261022/research-union-current/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
    from tools.kgraph import sources
    # the same stem under another path: the name carries a hash of repo and path, so the two cannot collide
    a = extract.sha(["markets-data", other])[:6]
    b = extract.sha(["markets-data", "elsewhere/" + other])[:6]
    assert a != b
    out = run(c, root, tmp_path, N, f"#L{FIRST}-L{FIRST + 100}")
    first = sorted(f.name for f in out.iterdir())
    assert first and all(f".{a}-L" in n for n in first)
    before = {f.name: f.read_bytes() for f in out.iterdir()}
    rc = extract.main(["--data", str(c), "--graph-dir", str(tmp_path / "g"), "prompt", "--doc", f"markets-data:{DOC}#L{FIRST}-L{FIRST + 100}",
                       "--max-bytes", str(N), "--out", str(out)])
    err = capsys.readouterr().err
    assert rc == 2 and "REFUSED: not overwriting" in err and {f.name: f.read_bytes() for f in out.iterdir()} == before
