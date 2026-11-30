---
# The control file of the extraction-prompt loop (ticket 23; plan stage 3, candidate loop "extraction prompt").
# NOT RUN: dispatching a loop needs Greg's go. The figure it goes by is his to choose and the gold set
# (the claims a reader should find in a document) is not made: ticket 29 is paused by him.
loop: extraction-prompt-v1
repo: ../../..                    # the Markets checkout this file is in
mutable:                          # the reader's brief text is BRIEF_HEAD (tools/kgraph/extract.py); the guard works by
  - "tools/kgraph/extract.py"     # file, so it covers the whole file: the checks below are protected to hold the rest
protected:
  - "tests/agent_program/test_stage4b_extract.py"
  - "tests/agent_program/test_stage4b_det.py"
  - "tests/agent_program/test_stage4c_grounding.py"
  - "tools/kgraph/store.py"
  - "tools/kgraph/schema.py"
  - "tools/kgraph/grounding.py"
  - "root/**"
  - "research/kalshi/frankie_boss/**"
metric:
  name: brief_bytes
  direction: null                 # Greg has not chosen the figure this loop goes by: every trial is recorded and
                                  # none is kept or reverted until he does
  unit: bytes of the reader's brief
figures:
  - name: brief_bytes
    unit: bytes
    parse: {kind: json, key: brief_bytes}
  - name: pieces
    unit: pieces of the document
    parse: {kind: json, key: pieces}
run:
  # Builds the reader's brief for the first 60 lines of one document and prints its size. It calls no model,
  # writes no file and nothing into the graph. It does NOT measure what a reader returns from the brief: that
  # needs the gold set and the figure, neither of which exists.
  command: 'python3 -c "import json; from tools.kgraph.extract import build_brief, repo_dirs; from tools.kgraph.store import GraphStore; s = GraphStore(); b, l = build_brief(s, repo_dirs(s.data_root, None, None), [\"Markets:CLAUDE.md#L1-L60\"]); print(json.dumps({\"brief_bytes\": len(b.encode()), \"pieces\": len(l)}))"'
  cwd: "."
  timeout_s: 120
  env: {}
budget:
  max_trials: 5
  max_wall_clock_s: 900
  max_model_calls: null
  max_sub_agents: null
  max_concurrent_workers: 1
  max_tool_calls: null
  max_tokens: null
  max_retries: 0
  max_graph_writes: 0
crash:
  max_consecutive_crashes: 2
keep: strictly_better
stop:
  after_trials: null
  after_trials_without_a_keep: 3
escalate:
  - "the budget is exhausted"
  - "a trial changes anything of extract.py outside BRIEF_HEAD"
---

Why this loop exists: the reader's brief (`BRIEF_HEAD`, tools/kgraph/extract.py) decides which claims the
reader finds in a document. This loop would try changes to that text one at a time and record each.

What is missing, and what the ready check (tools/ratchet/ready.py) says of each:
- The figure to go by: not chosen. `direction` is null and the ready check says of it (ready.py:31) "no figure
  is chosen for keeping or reverting: every trial is recorded, none is kept or reverted". It does not refuse it.
- The gold set: the ready check asks nothing of a gold set (it has no entry for one). The loop's own figures
  here are the size of the brief and its pieces, which say nothing of how well a reader reads. A figure of
  reading needs the gold set (ticket 29, paused by Greg) and a command that scores a reader's returned claims
  against it, and a reader call, which is a model call: not made here.
- Data root: `GraphStore()` finds markets-data from MARKETS_DATA; the run command writes nothing there.
- Its figure is computed by code inside its own mutable file: `build_brief` is in tools/kgraph/extract.py, so a trial
  could change the code that measures `brief_bytes` (reviewer run 476).
- The escalate line "a trial changes anything of extract.py outside BRIEF_HEAD" is recorded and does not stop a trial:
  only a protected file does (tools/ratchet/loop.py:453, :481) (reviewer run 476).
