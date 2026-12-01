"""Ticket 28, H6, H7, H8 (reviewer 911; builder run 910): the thrown-out list keeps EVERY record, whole.

Real record: the 61 `*.thrown-out.json` files of markets-data graph/reads at 40467cc7 (231 records), read into a scratch folder. The cases the
real record does not hold are each a real file with exactly the named thing changed (the `# change:` lines)."""

import json
import subprocess
import tarfile

import pytest

from tools.kgraph import read_driver

from .realrecords import data_root

COMMIT = "40467cc7"


@pytest.fixture()
def reads(tmp_path):
    r = subprocess.run(["git", "-C", str(data_root()), "archive", COMMIT, "graph/reads"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT} is not in the markets-data checkout")
    (tmp_path / "t.tar").write_bytes(r.stdout)
    with tarfile.open(tmp_path / "t.tar") as t:
        t.extractall(tmp_path / "x", filter="data")
    return tmp_path / "x" / "graph" / "reads"


def entries(reads):
    return sum(len(json.loads(f.read_text())["thrown_out"]) for f in reads.glob("*.thrown-out*.json"))


def test_h6_the_real_files_give_one_record_for_each_entry(reads):
    assert entries(reads) == 231 == len(read_driver.thrown_out_records(reads))


def test_h6_the_same_claim_thrown_out_by_two_runs_and_twice_by_one_run_is_kept_as_each(reads):
    f = sorted(reads.glob("*.thrown-out.json"))[0]
    d = json.loads(f.read_text())
    n = entries(reads)
    # change: a copy of this real file written as another run's (its "run" number changed): the same piece, the same claims, another run
    other = dict(d, run=d["run"] + 1000)
    (reads / "run-9999-copy.thrown-out.json").write_text(json.dumps(other), encoding="utf-8")
    # change: a second copy of this file's first entry written under index 98 (the same claim twice in one file of one run)
    twice = json.loads(f.read_text())
    twice["thrown_out"] = [dict(twice["thrown_out"][0], index=98)]
    (reads / "run-9998-twice.thrown-out.json").write_text(json.dumps(twice), encoding="utf-8")
    recs = read_driver.thrown_out_records(reads)
    assert len(recs) == n + len(d["thrown_out"]) + 1 == entries(reads)


def test_h8_a_reason_outside_the_named_ones_is_given_whole(reads):
    long = "a reason that no category names and is longer than sixty characters, written out to its very last word"
    assert len(long) > 60 and read_driver._category(long) == "other: " + long


def test_h7_write_files_writes_each_claims_real_index_or_null(reads, tmp_path):
    f = sorted(reads.glob("*.thrown-out.json"))[0]
    d = json.loads(f.read_text())
    # change: the entries of the real file taken as records the graph alone holds (file None), the second one's index 5 kept as it was
    recs = [{"run": d["run"], "piece": d["piece"], "reason": x["reason"], "claim": x["claim"], "index": x["index"], "file": None} for x in d["thrown_out"]]
    out = tmp_path / "o.json"
    read_driver._write_thrown(out, d["run"], d["piece"], [{"index": r["index"], "reason": r["reason"], "claim": r["claim"]} for r in recs])
    got = json.loads(out.with_name("o.thrown-out.json").read_text())
    assert [x["index"] for x in got["thrown_out"]] == [x["index"] for x in d["thrown_out"]]


def test_h7_the_command_writes_a_graph_only_claims_index_as_null_not_its_place_in_a_list(tmp_path):
    r = subprocess.run(["git", "-C", str(data_root()), "archive", COMMIT, "graph"], capture_output=True)
    if r.returncode:
        pytest.skip(f"commit {COMMIT} is not in the markets-data checkout")
    (tmp_path / "t.tar").write_bytes(r.stdout)
    with tarfile.open(tmp_path / "t.tar") as t:
        t.extractall(tmp_path / "x", filter="data")
    g = tmp_path / "x" / "graph"
    for f in (g / "reads").glob("*.thrown-out*.json"):         # change: the thrown-out files taken away, so the records come from the graph's own Tasks only
        f.unlink()
    rc = read_driver.main(["--data", str(data_root()), "--graph-dir", str(g), "thrown-out", "--reads", str(g / "reads"), "--from-graph", "--write-files"])
    assert rc == 0
    written = list((g / "reads").glob("*.thrown-out*.json"))
    assert written                                                   # the graph holds Tasks of claims thrown out
    for f in written:
        d = json.loads(f.read_text())
        assert all(x["index"] is None for x in d["thrown_out"]), f.name
