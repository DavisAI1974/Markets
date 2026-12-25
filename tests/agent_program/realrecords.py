"""Where the checks of the agent program find real records.

No made-up data: every check reads records saved in a markets-data checkout (set MARKETS_DATA or keep
the checkout beside Markets). Without one the checks are skipped with the reason, never faked.
Writes made by a check go to a scratch folder, never into markets-data.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
import tarfile

import pytest

from tools.kgraph.store import markets_data_root

WORK = "tasks/family-research-20261022/research-union-current"
PAPER = f"{WORK}/paper-trading-20261123"


def data_root():
    try:
        root = markets_data_root()
    except FileNotFoundError as e:
        pytest.skip(f"no markets-data checkout: {e}")
    if not (root / PAPER / "agent-runs.jsonl").exists():
        pytest.skip("this markets-data checkout has no paper-trading-20261123/agent-runs.jsonl (wrong branch)")
    return root


# markets-data: the commit the graph of the checks that register real claim files is read at. The last commit before the main
# session registered the ten real claim files of decider_v1 on the real graph (cc4c9a36, under run:0119, and their challenges
# at 5cf761e2): read as it stands, the graph holds those claims under another run and a check that registers them is refused.
GRAPH_COMMIT = "a0609d36"


def graph_at_commit(root, dest, commit=GRAPH_COMMIT):
    """Extract the graph folder of markets-data as it stood at `commit` into `dest` (an empty folder); returns dest/'graph'.
    A commit that is not in the checkout is a skip that says so, never a pass."""
    r = subprocess.run(["git", "-C", str(root), "archive", commit, "graph"], capture_output=True)
    if r.returncode:
        pytest.skip(f"markets-data commit {commit} is not in {root}")
    tar = dest / "g.tar"
    tar.write_bytes(r.stdout)
    with tarfile.open(tar) as t:
        t.extractall(dest, filter="data")
    tar.unlink()
    return dest / "graph"


def scratch_markets_data(dest, commit, paths):
    """A scratch clone (shares the objects, checks nothing out) of the markets-data checkout, detached at `commit`, with only `paths`
    (git pathspecs) checked out of it: a check reads the record as it stood at that commit, whatever is added to the live working
    copy since. A commit that is not in the checkout is a skip that says so, never a pass."""
    root = data_root()
    dest = Path(dest) / "markets-data"
    for args in (["clone", "-q", "-n", "--shared", str(root), str(dest)],):
        r = subprocess.run(["git", *args], capture_output=True, text=True)
        if r.returncode:
            pytest.skip(f"cannot clone the markets-data checkout {root}: {r.stderr.strip()[:200]}")
    if subprocess.run(["git", "-C", str(dest), "cat-file", "-e", commit + "^{commit}"], capture_output=True).returncode:
        pytest.skip(f"commit {commit} is not in the markets-data checkout {root}")
    subprocess.run(["git", "-C", str(dest), "update-ref", "--no-deref", "HEAD", commit], check=True)
    r = subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit, "--", "MANIFEST.json", *paths], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"commit {commit} lacks the records this check reads: {r.stderr.strip()[:200]}")
    return dest


def piece_commit_held(dirs, piece: str) -> bool:
    """True when the checkout given for the piece's repository holds the commit the piece's id names (`...@<10 hex>#L..`)."""
    m = re.fullmatch(r"src:([^:@]+):.+@([0-9a-f]{10})#L\d+-L\d+", piece)
    assert m, piece
    return subprocess.run(["git", "-C", str(dirs[m.group(1)]), "cat-file", "-e", m.group(2) + "^{commit}"],
                          capture_output=True).returncode == 0
