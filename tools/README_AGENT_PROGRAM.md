# The agent program: what is built and how to use it

Built in the twenty-first session (2026-11-24) from the plan
`research/kalshi/frankie_boss/CLAUDE_ARCH_PLAN_GRAPH_ENGINEERING_ADOPTION_20261123.md`. Code is here in
Markets `tools/`; every record it writes is in a `DavisAI1974/markets-data` checkout (`graph/`,
`experiments/`), found beside this checkout or through `MARKETS_DATA` or `--data`.

Nothing here changes Frankie, Granite or a calculation. Nothing here is switched on for Frankie.

## Start a session from the graph (stage 5a)

```
python3 -m tools.kgraph.context --budget 6000                      # what a new session needs first
python3 -m tools.kgraph.context --budget 4000 --task "<the task>"   # the claims about what the task names
```

Every line ends with its claim id, its file and line, who said it and when. The last section says what
is NOT in the text (what fell under the budget, what has something against it, documents not read yet).
Tokens are estimated at 4 characters a token.

## What needs Greg's go (nothing below is run by building it)

| What | Why | How it is held |
|---|---|---|
| A run of the swarm (stage 6) | model tokens at scale | `tools.swarm.run go` refuses without `--greg-go "<his words>"` |
| A run of the token test (stage 8) | model tokens at scale; needs Granite's receipts | `tools.token_test.replay go` refuses without `--greg-go` |
| Switching Frankie's input to `graph_v1` (stage 5b) | changes Frankie | nothing of Frankie calls `tools.kgraph.packet` |
| Dispatching a loop on a runner or a pod (stage 3) | HOLD | the harness runs only where it is called; there is no workflow file |
| Reading the 99 documents not read yet into claims | model tokens at scale | `tools.kgraph.extract coverage` lists them |
| Any paper run | his rule | not part of this code |

## The stages

| Stage | Code | Command |
|---|---|---|
| 2. The experiment record | `tools/exp_dag.py` | `python3 -m tools.exp_dag log | leaves | fetch <id> | children <id> | lineage <id> | diff <a> <b> | push ... | set-status ... | rebuild` |
| 3. The keep-if-better loop | `tools/ratchet/` | `python3 -m tools.ratchet.loop --program <program.md> --replay <commit> ... --scratch <dir>`; control files in `tools/ratchet/programs/`, the fields in `PROGRAM_TEMPLATE.md` |
| 4a. The graph's layout and store | `tools/kgraph/schema.py`, `store.py`, `sources.py` | `python3 -m tools.kgraph check | counts | manifest` |
| 4b. Filling it, no model | `ingest_agent_runs.py`, `ingest_det.py`, `ingest_paper.py`, `rule_versions.py` | `python3 -m tools.kgraph.ingest_det` (trade days, manifests, ROOT calc receipts, dipole events, peaks, renders) and the others the same way |
| 4b. Reading documents into claims | `extract.py` | `plan`, `prompt --doc <repo>:<path>[#L<a>-L<b>] --out brief.txt`, `load --result returned.json --run run:00NN`, `coverage` |
| 4b. Merging names | `resolve.py` | `rules`, `candidates --out brief.txt`, `apply --merges m.json --run run:00NN`, `undo --edge e:... --reason ... --run ...` |
| 4c. The grounding check | `grounding.py` | `claim <id>`, `text "<sentence>"`, `node <id>`, `all [--record]` |
| The platform rule (Greg, 2026-11-24) | `platform_scope.py` | `mark`, `list`, `brief --out brief.txt` (for an evaluator), `apply --result answer.json --run run:00NN`, `untie --node <id> --greg "<his words>" --by run:00NN` |
| A later claim set over an earlier one (nothing is replaced) | `resolve.py` | `supersede --new <id> --old <id> --why "..." --run run:00NN` |
| 5a. Session context | `context.py` | above |
| 5b. Frankie's packet from the graph | `packet.py` | `python3 -m tools.kgraph.packet --event dipole:<id> --budget 4000 [--json]` |
| 6. The swarm | `tools/swarm/` | `python3 -m tools.swarm.run plan ...` (no model call), `go ...` (needs his go) |
| 7d. The paper record in the graph | `ingest_paper.py` | `python3 -m tools.kgraph.ingest_paper --platform <paper-trading-platform checkout>` |
| 7f. Rule versions | `rule_versions.py` | `load` (each rule-file edit of the old runner, read from branch `origin/claude/tasty-runner`, and of the own platform's `paper_platform/rules`, is a trial; each own-platform graph rule version is tied to one or named in a Task), `check [--record]` |
| 8. The token test | `tools/token_test/` | `python3 -m tools.token_test.replay plan ...` (no message sent), `go ...` (needs his go) |

## The rules the code holds itself to

- NOTHING IS REPLACED (Greg, 2026-11-24). A trial that did not improve, a claim a later claim speaks against,
  a rule version, a merge taken back: each stays on record with what was found about it. What does not hold up
  is marked or scored and is called last or not called; it is never dropped because something later exists.
- No new claim is tied to a tastytrade platform issue (Greg, 2026-11-24): `tools/kgraph/platform_scope.py`.
- The record is lines, only ever added to. A changed line is its next revision; a link taken back is a
  new line marked withdrawn. `python3 -m tools.kgraph check` lists every breach of a write rule.
- A claim has a source or is marked as an inference. A claim read by a model is written only when its
  quote stands in the file word for word; one that does not is kept as a Task line, not believed.
- One file, one id (`src:<repo>:<path>`). A trade day is 6 pm Eastern the evening before to 5 pm Eastern
  on the named date; a file cut on a UTC clock day keeps `utc_day` and is never called a trade day.
- No mid price is ever stored (`schema.check_node` refuses it). No trade cost enters anything.
- Nothing is averaged, pooled, ranked or labelled. Each trial, claim, order and fill is its own line.
- A reverted or crashed trial, a claim under a cutoff and a merge under a cutoff are all kept.
- A line of `agent-runs.jsonl` that carries `corrects` is that run's next revision (same session, same run number);
  the earlier line stays on record.
- Checks read real records (`tests/agent_program/`, skipped with the reason when a checkout is missing):
  `python3 -m pytest tests/agent_program -q`.

## What a run would cost, from what was measured (nothing here is run without Greg's go)

- The swarm (stage 6): `python3 -m tools.swarm.run plan --trade-day <day>` builds every worker's brief and counts
  it. Counted 2026-11-24, input only, at 4 characters a token: 741 events and 3,308,656 tokens for 2023-10-02; 833
  and 3,749,461 for 2023-10-03; 741 and 3,171,041 for 2023-10-17; 863 and 3,306,466 for 2023-10-18. The run also
  reserves 8,000 output tokens a call, and the refute wave comes on top. It needs a model API credential; none
  is set in a cloud session.
- The token test (stage 8): Granite's own code records a call's prompt, output and token counts
  (`tools/token_test/GRANITE_RECEIPT_FIELDS.md`). One real per-call record is in git (Markets branch
  `ccr-d2f8f826-iefeah-frankie`, a critic call of 92,428 prompt tokens and 119 completion tokens). A whole trade
  day's calls are on the Linux box, which is AWS and off limits, so a whole-day replay cannot be made from git.
- A read of one document into claims: the harness reported 68,474 to 112,121 tokens for a read by the builder on
  Sonnet (171 to 379 lines) and 165,778 and 167,042 for a read by a general agent on Haiku (138 and 160 lines).

## A whole document in three commands (the reading driver, `tools/kgraph/read_driver.py`)

The steps below, for a document of many pieces, as three kept commands (the main session gives each reader its pieces between the first
and the second): `python3 -m tools.kgraph.read_driver plan-read --doc markets-data:<path>#L<a>-L<b> --max-bytes 15500 --out <dir> --readers K
--first-run NNNN [--only-unread]` makes the pieces and deals them in order to K readers (one `reader-run-NNNN.json` each; `--only-unread` leaves out only the lines the graph's claims cite: EVERY other line is offered again (a piece a reader lost, a heading, a single line), except a stretch of blank lines and pure rule lines alone, which is named and skipped, each range printed, `LEFT OUT <document> L<a>-L<b>`); `python3 -m tools.kgraph.read_driver take-all --dir <dir>
--transcripts <folder of run-NNNN.jsonl[.gz] | NNNN=<file> ...> --out graph/reads` takes every piece's answer, one line a piece, taken or refused with the
reason, never stopping at a refusal (a refused piece is read again); `python3 -m tools.kgraph.read_driver load-all --dir <dir> --reads graph/reads` loads every taken piece in the
document's order and says which pieces of the deal are still not loaded.

MANY DOCUMENTS AS ONE DEAL: `plan-read --docs-file <file with one "<repo>:<path>[#L<a>-L<b>]" a line> --max-bytes 15500 --out <dir> --pieces-per-reader 3 --first-run NNNN` (whole documents and ranges together; a reader's pieces may be of different documents; every line of every document in exactly one piece) and `plan-read --all-unread --max-bytes 15500 --out <dir> --pieces-per-reader 3 --first-run NNNN`, which writes that docs file itself (`<dir>/docs-unread.txt`) from the coverage rule (every document not read, whole; every document changed since it was read, the lines of today's text no claim cites, a claim read at an earlier commit citing the lines where its quote is found today by the named tests "exact" and "white space") and prints the counts of documents, lines, pieces and readers. `take-all` and `load-all` work on the result unchanged.

WHAT THE LOADER REFUSES IS KEPT: every claim `load-all` (or `extract load`) refuses (a quote not on its lines word for word, a quote of fewer than 6 words, lines outside the piece, ...) is written beside its read with its whole JSON, the piece, the run and the reason, as `run-NNNN-<piece name>.thrown-out.json` (never over a file), and `python3 -m tools.kgraph.read_driver thrown-out --reads graph/reads [--from-graph] [--write-files] [--retry-thrown-out]` lists them all (count by reason, by run, by piece, and how many the named exact test "relocated" would admit; `--from-graph` also reads the graph's own `task:thrown-out:` Tasks, `--write-files` writes those beside their reads). "relocated": the quote's words, whole and in a row, are on the piece's lines but not on the lines the reader gave; nothing looser. `--retry-thrown-out` (here and on `load-all`) loads the claims that test admits and writes which test admitted each (`retried.json`, and `admitted_by_test` on the claim); the rest stay listed for a second reading of their lines.

## The consolidation of many reads in three commands (`tools/kgraph/consolidate_driver.py`)

The consolidation step (below) for many reads, as three kept commands. `python3 -m tools.kgraph.consolidate_driver plan --reads run:0478,run:0479
--max-bytes 40000 --parts-per-reader 5 --out <dir> --first-run NNNN` writes each read's parts and stored cut with consolidate's own brief code
(`<read>.part-KKK-of-NNN.txt`, `<read>.cut.json`) and deals the parts in order to readers (a reader's parts are all of ONE read, at most N a reader):
one `reader-run-NNNN.json` each; it overwrites nothing and prints the deal and the count of readers. The main session hands each reader
`tools/kgraph/CONSOLIDATION_READER_BRIEF.md` with its list: every part answered as its own whole visible message `{"part": K, "pairs": [...]}` (an
empty list is a real answer). `python3 -m tools.kgraph.consolidate_driver take-all --dir <dir> --transcripts <folder of run-NNNN.jsonl[.gz] | NNNN=<file> ...>
--out graph/reads` reads each message object by object with a JSON decoder (a reader may write several whole objects one after another in one message) and ties each object to its part by the `part` key (by order only when the reader's pairs objects are as many as the parts dealt it and none is one of several in a message; an object with no key in a message of several, text between objects that is not white space or a code fence, and one part answered twice with different pairs are refused), takes a message cut off at the limit up to the object it was cut in,
refuses a part whose pairs are not all pairs of that part of the stored cut (wrong part) and a part whose message was cut off at the output limit, takes
the others, and prints one line a part; it writes `run-NNNN-consolidation-<read>-part-KKK.json` and never writes over a file. `python3 -m
tools.kgraph.consolidate_driver apply-all --dir <dir> --reads graph/reads` applies each taken part against the stored cut under the reader's run
(`--run run:NNNN`, which must be an AgentRun of the graph), goes on past any error with its words, prints the parts still unanswered, then each read's line
from `status`; a second apply-all adds nothing.

## A new reader's run, step by step (stage 4b)

1. Cut the document into pieces a reader can answer, one brief and one pieces file for each piece: `python3 -m tools.kgraph.extract
   prompt --doc markets-data:<path>[#L<first>-L<last>] --max-bytes 15500 --out <folder>` (whole entries only; the folder gets
   `<document>.<6 of its path's hash>-L<first>-<last>.txt` and `.txt.pieces.json` for each piece; it refuses to overwrite a file that is there, and the list is printed; a reader's answer to a piece of
   15,500 bytes was 130 to 180 claims). Without `--max-bytes`, `--out brief.txt` writes one brief cut by lines, as before.
2. Give each brief to a reader (the scout on Haiku in the plan). It returns JSON.
3. Take the answer from the reader's transcript: `python3 -m tools.kgraph.extract take --transcript <transcript>
   --pieces <brief>.txt.pieces.json --out graph/reads/<run>-<document>-L<first>-<last>.json`. It prints each piece with the claims
   it holds in the JSON, and beside them the count the reader's hand-back states, with the word "differs" where they differ (it does not
   refuse for that: the JSON is what is loaded; seven of nine hand-backs of one session stated a wrong count). It refuses, naming the
   reason, and writes nothing: when no message of the transcript is claims JSON at all (a reader that composed its JSON in its thinking
   and wrote nothing, its hand-back still stating a count); when the answer FOR THIS PIECE was cut off at the output limit (read the piece again
   as smaller pieces; an older answer for it is never taken in its place; a cut-off answer for another piece blocks nothing and is printed); when no JSON names exactly the pieces of the pieces file. A newer JSON
   for other pieces (a reader that answers several pieces, a message each) is passed over and printed, with its position. A whole message that holds one entry for each piece asked for beside entries for other pieces (a reader that answered two pieces in one JSON) gives only the asked pieces' entries and prints which others the message held; it is refused where the asked piece has no entry, has two, or the message was cut off.
4. Add the run to `paper-trading-20261123/agent-runs.jsonl`, commit the JSON kept under `graph/reads/`.
5. `python3 -m tools.kgraph.ingest_agent_runs`, then
   `python3 -m tools.kgraph.extract load --result graph/reads/<file> --run run:00NN --pieces <brief>.txt.pieces.json`
6. `python3 -m tools.kgraph.extract coverage` and `python3 -m tools.kgraph check` (the loader marks what belongs
   to the tastytrade platform as it loads; `check` lists anything left unmarked)
7. Consolidation (ticket 46), the last step of every read. A read's brief can be 100 KB to 365 KB (233 to 744 pairs), too large for one
   reader: `python3 -m tools.kgraph.consolidate brief --read run:00NN --out brief.txt --max-bytes 40000` writes it as numbered parts
   (`brief.part-001-of-005.txt` ... and the stored cut `brief.cut.json`: each part's pairs by id), each with the brief's own head and
   whole pairs only, every pair in exactly one part (the foot, with the counts of what the rule left out, is in every part). Without `--max-bytes` it writes the one brief. The pairs
   are the read's claims each against the earlier claims it shares something specific with: a named thing named by at most 19
   claims of the graph, or two uncommon words (the rule and its figures are in the module's docstring); the pairs the older rule
   would also have proposed are counted at the brief's foot by reason, and `brief --wide` lists them all; a claim with no
   candidate pair is marked "no candidate" on the read's Task. Give each part to a reader (it returns `{"pairs": [...]}`; an empty
   list is a real answer), keep the answers under `graph/reads/`, then apply them, one part at a time or several together:
   `python3 -m tools.kgraph.consolidate apply --read run:00NN --run run:00MM --cut brief.cut.json --part 1:<answer 1> [--part 2:<answer 2> ...]`
   (answered against the STORED cut, never a cut made again; a pair answered for a part it is not in is refused and counted; a part number
   given twice, a missing or altered cut, and a whole-brief `--pairs` while any part is answered are refused). Each part answered has its
   own Task; the read is counted "through the step" only when every part has its answer, and `status` says "n of K parts answered"
   until then. A read whose brief is one piece is applied as before: `apply --read run:00NN --pairs graph/reads/<file> --run run:00MM`.
   Each pair is its own later-over-earlier link and can be taken back with
   `python3 -m tools.kgraph.resolve undo --edge <id> --reason ... --run run:00MM` (nothing is deleted). A read is NOT
   finished until `python3 -m tools.kgraph.consolidate status` shows it "through the step" (its COUNTS line gives
   the claims through the step and the claims not yet).

## Connected to Greg's own paper platform (stages 7d and 7f, for the platform that makes the runs now)

Two things, both reading records only (git; no run of the platform, no model, no order). Nothing here is scored
(Greg, 2026-11-24: "Don't use score since we didn't use anything we wanted scored").

- **The loader** `tools/kgraph/ingest_platform.py`. A platform run is its own markets-data branch
  `paper-runs/<run id>`. `python3 -m tools.kgraph.ingest_platform --data <markets-data> --run <id> [--run <id> ...]
  [--platform <platform checkout>] [--graph-dir <scratch>] [--exp-dir <scratch>]` puts each `paper order` row
  (`porder:<order id>`) and each `fill` row (`pfill:<run id>:<journal sequence>`) into the graph, with the rule version
  of its (rule, rule commit) (`rulever:platform:<rule>@<commit10>`, DERIVED_FROM its Commit and pointing at the row's
  `finding` URL as a Source) and Fill -> Order -> rule version links; and each run with a `receipt.json` as one trial of
  the experiment record, key `platform-run:<run id>`, status `recorded`, carrying counts of what the run wrote and no
  result figure. A run with no receipt is refused. A second load writes nothing new. Prices are as stored; no mid,
  no cost; open_profit and highest_open_profit are not copied.
- **The decisions loader** `tools/kgraph/ingest_decisions.py` (ticket 09; built and checked without the engine, shown on a
  real trial only on his go). `python3 -m tools.kgraph.ingest_decisions --data <markets-data> --run <paper run id>
  --decisions <decisions.jsonl> [--afterwards <afterwards.jsonl>] [--graph-dir <scratch>]` puts each line of a decider's
  `decisions.jsonl` into the graph as one `Decision` node (`decision:<run>:<sequence>`), the line held whole with the file's
  sha256 and the line's number; a second line for the same sequence is its own revision, an unreadable line is loaded too
  (`action: invalid`, with its reason). A Decision is tied (DERIVED_FROM) to each registered claim of the program that
  answered whose text names the reason tag of its `why`; one that matches none says `bears_on: none registered` and what was
  looked for (`looked_for`). The after-the-fact lines (`tools/decider/afterwards.py`) become `Afterwards` nodes
  (`known_only_afterwards: true`, DERIVED_FROM their Decision) ONLY for a decision whose every claim has an outcome release
  of its current revision that names a record of the run (`outcome release`); every other line is held, printed with its
  reason, never dropped, and a later load adds it. Nothing a decider is handed reads either type. In a check after a trial
  (`defend check`), an observation whose `event` is the id of a Decision node carries that id in `decision`.
- **The loop's control file** `tools/ratchet/programs/platform_exit.md`: the loop on the platform checkout beside
  Markets; the one mutable file is `paper_platform/execution_plans/loop-trial.json`; the run command is the platform's
  `python3 -m paper_platform.trial ...`; its seven figures are read from the last stdout line. `metric.direction` is
  null (Greg has not chosen the figure the loop keeps or reverts by), so every trial is recorded and none kept or
  reverted. Not run: dispatching the loop needs Greg's go.

Checks: `tests/agent_program/test_stage7d_platform.py` (real run records only).

## The loop with an agent proposing each change

For the main session. Python cannot call an agent, so each trial is a handshake in a mailbox folder
(`tools/ratchet/proposer.py`). One change a trial: one value under `exit` or one rule's entry in `rules` of
`paper_platform/execution_plans/loop-trial.json`. Nothing here is run by reading it.

1. The ready check, which starts nothing and never runs the control file's command:
   `MARKETS_DATA=<markets-data> python3 -m tools.ratchet.ready --program tools/ratchet/programs/platform_exit.md --data <markets-data> [--mailbox DIR] [--scratch DIR]`.
   Every entry that is not ready is said with its reason; fix those before step 2.
2. The start command. NEEDS GREG'S GO: trial 0 (the baseline) and every trial after it is an engine run on the stored tape.
   `MARKETS_DATA=<markets-data> python3 -m tools.ratchet.loop --program tools/ratchet/programs/platform_exit.md --mailbox <mailbox dir> --scratch <scratch dir> [--proposal-timeout-s N] [--context-budget N]`.
   (`--data`, `--graph-dir` and `--exp-dir` point the graph and the experiment record elsewhere; use scratch copies for checks.)
3. For each trial `n`, the loop writes `<mailbox>/trial-<n>/brief.md` and waits. The main session:
   a. reads `brief.md` (the task, the one mutable file, the plan as it stands, every earlier trial as its own line, the
      graph context with claim ids, the answer contract);
   b. hands it to the builder agent, which writes `<mailbox>/trial-<n>/answer.json`: `hypothesis`, `change`
      (`path`, one `value`), `rests_on` (claim ids) and `inference` (null, or why no claim supports it), or
      `{"stop": true, "reason": "..."}` to end the loop;
   c. writes `<mailbox>/trial-<n>/usage.json` from the harness's own report of the agent's run, never from the agent:
      `agent_run` (like `run:0053`), `model_calls`, `tokens`, `tool_calls`, `sub_agents` (a number or null);
   d. adds that run to `paper-trading-20261123/agent-runs.jsonl` in markets-data.
   Without `usage.json` in time the trial is a recorded crash and the loop goes on.
4. A proposal with two values, a path outside `exit` and `rules.<rule id>`, an unknown rule or claim id, or no source
   and no stated inference is refused with the reason, and the trial is recorded as a crash. A grounding decision of
   "revise" on a claim is reported and never a reason to refuse.
5. Where things land: `<mailbox>/trial-<n>/applied.json` (path, old and new value, sources, the grounding decision of
   each claim); the same under `proposal` in the trial's `environment` in the experiment record; the loop's report
   (JSON on stdout: trials, statuses, `budget_used` with the usage reported so far, why it stopped); the logs in
   `<scratch>/<loop>/logs/`, the worktree in `<scratch>/<loop>/worktree`, each trial's commit at
   `refs/ratchet/<loop>/trial-<n>`.

Checks: `tests/agent_program/test_stage3_proposer.py` (real records; its run command only prints, no engine).

## A run started again after a stop (`run_record --later-start`)

A run the user stopped cannot be sent on by message, so it is started again under a new agent id; the recorder ties one run to one agent
id and refuses a second. `run_record keep` and `append` take `--later-start EARLIER_ID[,ID]`, said out loud and never guessed: it names every
agent id the run already has on record. `keep --later-start` keeps the transcript as `transcripts/run-NNNN.later-start-<agent id>.jsonl.gz`
beside the run's own (never over a kept file; a start that went on keeps its earlier bytes as `.part<n>`); `append --later-start` then adds one
line to `later-starts.jsonl` (refused until the transcript is kept, and for the same bytes twice) and leaves `agent-runs.jsonl` as it is, so
`missing` and `auditor_called` still see one run. Without the flag the refusal stands as before.

## The claims of the options register's pieces (ticket 50, run 489)

`python3 -m tools.decider.closing_pieces register-claims --data <markets-data checkout> [--graph-dir <a scratch graph>] --run run:0489 --platform <platform checkout> --out <folder>`
builds the 76 claims of the new entries (`claims()`) at the code commit of the checkout it runs from and registers each with `tools/kgraph/defend.py`'s own registration.
It refuses, and writes nothing, a checkout with uncommitted changes to `closing_pieces.py` or `closing_options.py` and a run that is not an AgentRun of the graph (it never writes a
run node: on the real graph load run 489 first with `python3 -m tools.kgraph.ingest_agent_runs`). It says the commit and the file's sha256 it stamps, writes the claims file, the claim
files and one line a claim of the tool's output into `--out`, prints registered / revised / unchanged / refused and exits non-zero if any is refused. A second run on the same graph and
commit prints unchanged 76. Left without `--graph-dir` it writes the real graph. Check: `tests/agent_program/test_closing_pieces_register_claims.py` (a scratch copy of the graph at a named markets-data commit).
