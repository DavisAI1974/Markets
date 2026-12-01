"""Ticket 20, G7 (builder run 910): the recorder and a run started again after a stop.

`run_record._tie` refuses a second agent id for one run. Builder 484's T8 (commit 69d3a5d, in `keep`/`append --later-start`) mended it for run
484. This check puts the whole real record, markets-data 40467cc7, in a scratch copy: the three runs the main session kept by hand in
`later-starts.jsonl` (470, 475, 484: twelve lines), their kept transcripts, their run files, the plans and agent-runs.jsonl. For each run:
the recorder's own `keep --later-start` of the kept later start's own bytes finds them kept (nothing written), and `append --later-start` of
them is refused because the hand-kept line is on record (nothing written): the hand-kept lines load through the recorder, and a later start
of any of the three is recorded by its own commands."""

import gzip
import json
import subprocess

import pytest

from tools.kgraph.run_record import main

from .realrecords import PAPER, data_root, scratch_markets_data

COMMIT = "40467cc7"
ARGS = ["--role", "builder", "--stage", "g7", "--task", "g7", "--outcome", "kept for the check"]


@pytest.fixture(scope="module")
def paper(tmp_path_factory):
    base = tmp_path_factory.mktemp("g7")
    paths = [f"{PAPER}/agent-runs.jsonl", f"{PAPER}/later-starts.jsonl", f"{PAPER}/run-plans/run-0470.json", f"{PAPER}/run-plans/run-0475.json",
             f"{PAPER}/run-plans/run-0484.json"] + [f"{PAPER}/transcripts/run-{n:04d}*" for n in (470, 475, 484)]
    root = scratch_markets_data(base, COMMIT, paths)
    return root, root / PAPER


@pytest.mark.parametrize("run", [470, 475, 484])
def test_g7_a_later_start_kept_by_hand_is_known_to_the_recorders_own_commands(paper, run, tmp_path, capsys):
    root, d = paper
    lines = [json.loads(x) for x in (d / "later-starts.jsonl").read_text().splitlines() if x.strip()]
    mine = [x for x in lines if x["run"] == run]
    assert mine                                                       # the real hand-kept lines of the run
    later_id = mine[0]["agent_id"]
    earlier = sorted({json.loads(x)["agent_id"] for x in (d / "agent-runs.jsonl").read_text().splitlines() if x.strip() and json.loads(x)["run"] == run and json.loads(x).get("agent_id")})
    assert earlier and later_id not in earlier
    kept = d / "transcripts" / f"run-{run:04d}.later-start-{later_id}.jsonl.gz"
    raw = tmp_path / "later.jsonl"
    raw.write_bytes(gzip.decompress(kept.read_bytes()))
    before = {p.name: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    assert main(["keep", "--data", str(root), "--run", str(run), "--transcript", str(raw), "--agent-id", later_id, "--later-start", ",".join(earlier)]) == 0, capsys.readouterr().err
    assert main(["append", "--data", str(root), "--run", str(run), "--transcript", str(raw), "--agent-id", later_id, "--later-start", ",".join(earlier), *ARGS]) == 2
    assert "already holds this start's line" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before          # nothing written


@pytest.mark.parametrize("run, n_parts", [(470, 2), (475, 1)])
def test_h9_a_later_start_that_went_on_names_its_part_files_in_its_later_starts_line(paper, run, n_parts, tmp_path, capsys):
    import shutil
    root, d = paper
    copy = tmp_path / "data"
    shutil.copytree(root, copy, symlinks=True)
    cd = copy / PAPER
    lines = [json.loads(x) for x in (cd / "later-starts.jsonl").read_text().splitlines() if x.strip()]
    later_id = next(x["agent_id"] for x in lines if x["run"] == run)
    # change: the hand-kept lines of this run taken out of later-starts.jsonl, so the recorder's own `append --later-start` writes the line
    (cd / "later-starts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines if x["run"] != run), encoding="utf-8")
    earlier = sorted({json.loads(x)["agent_id"] for x in (cd / "agent-runs.jsonl").read_text().splitlines() if x.strip() and json.loads(x)["run"] == run and json.loads(x).get("agent_id")})
    raw = tmp_path / "later.jsonl"
    raw.write_bytes(gzip.decompress((cd / "transcripts" / f"run-{run:04d}.later-start-{later_id}.jsonl.gz").read_bytes()))
    assert main(["append", "--data", str(copy), "--run", str(run), "--transcript", str(raw), "--agent-id", later_id, "--later-start", ",".join(earlier), *ARGS]) == 0, capsys.readouterr().err
    new = json.loads((cd / "later-starts.jsonl").read_text().splitlines()[-1])
    parts = sorted((cd / "transcripts").glob(f"run-{run:04d}.later-start-{later_id}.part*.jsonl.gz"))
    assert len(parts) == n_parts and [p["file"] for p in new["earlier_parts"]] == [f"transcripts/{p.name}" for p in parts]
    import hashlib
    assert all(e["sha256"] == hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() for e, p in zip(new["earlier_parts"], parts))
