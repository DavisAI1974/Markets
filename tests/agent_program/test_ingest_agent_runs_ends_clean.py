"""Ticket 20, G6 (builder run 910): `python3 -m tools.kgraph.ingest_agent_runs` ends clean after the runs are entered.

It stopped at the deleted `live-runs` folder of the tastytrade sandbox (builder 560's ground: a FileNotFoundError after the agent runs were
written). Builder 560 took `paper_runs` and its call out of `main`. Real record: markets-data at 40467cc7, `agent-runs.jsonl` and the graph
beside it, into a scratch copy; the command is run as a command (its own process, its exit code and its own two lines)."""

import json
import subprocess
import sys
from pathlib import Path

from .realrecords import PAPER, data_root, scratch_markets_data

COMMIT = "40467cc7"
REPO = Path(__file__).resolve().parents[2]


def test_g6_the_command_enters_the_runs_and_ends_with_exit_code_zero_and_no_error(tmp_path):
    root = data_root()
    scratch = scratch_markets_data(tmp_path, COMMIT, (f"{PAPER}/agent-runs.jsonl", "graph"))
    lines = [json.loads(x) for x in (scratch / PAPER / "agent-runs.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    r = subprocess.run([sys.executable, "-m", "tools.kgraph.ingest_agent_runs", "--data", str(scratch)], cwd=REPO, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin:/usr/local/bin", "PYTHONPATH": str(REPO)})
    assert r.returncode == 0, r.stderr[-600:]
    assert "Traceback" not in r.stderr and "FileNotFoundError" not in r.stderr and "live-runs" not in r.stdout + r.stderr
    assert r.stdout.splitlines()[0].startswith("agent runs:") and r.stdout.splitlines()[-1].startswith("graph:")
    from tools.kgraph.store import GraphStore
    runs = GraphStore(scratch).nodes("AgentRun")
    assert {n["attrs"]["run"] for n in runs} >= {d["run"] for d in lines}                  # every run of the file is a node
