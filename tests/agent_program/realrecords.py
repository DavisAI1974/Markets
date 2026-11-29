"""Where the checks of the agent program find real records.

No made-up data: every check reads records saved in a markets-data checkout (set MARKETS_DATA or keep
the checkout beside Markets). Without one the checks are skipped with the reason, never faked.
Writes made by a check go to a scratch folder, never into markets-data.
"""

from __future__ import annotations

import subprocess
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
