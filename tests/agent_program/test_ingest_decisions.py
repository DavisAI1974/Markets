"""Ticket 09: a decider's decisions and their after-the-fact records as nodes of the graph (`ingest_decisions`).

No engine, no tape, no model, no paper run. The decisions are REAL: `tools.decider.replay_questions` puts the real opening
signals of the finished run 0f33fec4... through the door with the real program decider_v1.py and writes a real
`decisions.jsonl` (NOT A TRIAL); `tools.decider.afterwards` makes the after-the-fact lines from the same journal, as
test_decider_afterwards.py does. The graph is a scratch copy of the real graph READ FROM GIT at a NAMED markets-data commit
(GRAPH_COMMIT): 5cf761e2 is the commit that holds the ten registered claims of decider_v1 and their challenges, and a commit
that is named does not move as the record is added to. Writes go to the scratch folder only.
A case the real record does not hold is in the one separated section at the end, each with a `# change:` comment.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from tools.kgraph import schema

from .realrecords import data_root, graph_at_commit

GRAPH_COMMIT = "5cf761e2"          # markets-data: the ten claims of decider_v1 (registered cc4c9a36) and their challenges are on it
R0 = "0f33fec49f8c4905b6c212912077d439"


def test_decision_and_afterwards_are_node_types_with_the_required_attrs_and_nothing_was_removed():
    assert schema.NODE_TYPES["Decision"][0] == ("run", "sequence", "action")
    assert schema.NODE_TYPES["Afterwards"][0] == ("run", "sequence", "known_only_afterwards")
    assert {"Order", "Fill", "Claim", "Task", "Source"} <= set(schema.NODE_TYPES)
    ok = {"run": R0, "sequence": 1, "action": "take"}
    schema.check_node({"id": "decision:x", "type": "Decision", "attrs": ok})
    for k in ok:
        with pytest.raises(schema.Refused):
            schema.check_node({"id": "decision:x", "type": "Decision", "attrs": {a: v for a, v in ok.items() if a != k}})
    aok = {"run": R0, "sequence": 1, "known_only_afterwards": True}
    schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": aok})
    with pytest.raises(schema.Refused):
        schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": {**aok, "known_only_afterwards": False}})
    with pytest.raises(schema.Refused):
        schema.check_node({"id": "afterwards:x", "type": "Afterwards", "attrs": {"run": R0, "sequence": 1}})
