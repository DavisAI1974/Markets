"""R32 (reviewer 911; builder run 910): where a record fell away with no line written, the line is written.

`signal_packet.reads_unmatched` and `planes_named` read the rule files of the platform for their READS names. A rule file that could not be read was
passed over with `continue` and no line: its names were not listed. Real record: the rule files of the platform at d7a4ea1 (git show), in a scratch
folder; the case the real record does not hold is one real rule file CUT IN HALF (`# change:`)."""

import json
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import signal_packet
from tools.kgraph.store import GraphStore

PLATFORM = Path("/home/user/paper-trading-platform")
AT = "d7a4ea1"


def rules(tmp_path, names):
    d = tmp_path / "plat" / "paper_platform" / "rules"
    d.mkdir(parents=True)
    for n in names:
        r = subprocess.run(["git", "-C", str(PLATFORM), "show", f"{AT}:paper_platform/rules/{n}.json"], capture_output=True)
        if r.returncode:
            pytest.skip(f"the platform commit {AT} is not in {PLATFORM}")
        (d / f"{n}.json").write_bytes(r.stdout)
    return d


def test_r32_a_rule_file_that_cannot_be_read_is_named_with_its_reason_and_the_others_are_still_listed(tmp_path):
    d = rules(tmp_path, ["CL01", "CL02"])
    ps = {"layers": {}, "not_placed": []}
    whole = signal_packet.reads_unmatched(tmp_path / "plat", ps)
    assert whole and not [w for w in whole if w[0].startswith("rule file ")]
    raw = (d / "CL02.json").read_bytes()
    (d / "CL02.json").write_bytes(raw[:len(raw) // 2])                       # change: one real rule file cut in half
    cut = signal_packet.reads_unmatched(tmp_path / "plat", ps)
    named = [c for c in cut if c[0] == "rule file CL02.json"]
    assert len(named) == 1 and "could not be read" in named[0][2] and ("JSONDecodeError" in named[0][2] or "ValueError" in named[0][2])
    assert {w for w in whole if not w[0].startswith("rule file ")} <= set(cut)       # every name the readable file gave is still listed
    store = GraphStore(tmp_path, graph_dir=tmp_path / "g")
    got = signal_packet.planes_named(store, "2023-10-02", tmp_path / "plat")
    assert any(g[0] == "rule file CL02.json" and "could not be read" in g[2] for g in got)
