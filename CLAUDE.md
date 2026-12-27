# CLAUDE.md — DavisAI Markets / Kalshi (Updated 2026-07-14, Session 93)

## Agent roles (Greg, 2026-11-23)

Four subagents in `.claude/agents/`. The main session routes work to them:

- **scout (Haiku)** - every locate/search/read-the-docs job: where code lives, what calls what,
  which handoff or runbook covers a topic, what a MANIFEST.json entry says. Returns exact pointers,
  every hit; in extraction mode, source-tagged claim JSON for the graph. Does not interpret results.
- **builder (Sonnet)** - implements a settled plan and runs tests. Shows the diff before writing.
  Stops after the second failure of the same test and hands back.
- **reviewer (Opus)** - called on: a plan touching root/calcs, the tape, causal prefixes,
  leakage, the teacher, Granite or BOSS contracts; any step that failed twice; the final diff
  before it goes to Greg or Codex. Read-only.
- **frankie-performance-auditor (Sonnet)** (Codex, b0e5546; Sonnet and no-AWS edit 2026-11-23) -
  read-only runtime/cost audit of a named Frankie workflow: RunPod Pod, GitHub runner and model
  API token spend. AWS is not available.

Every run of the scout, the builder and the reviewer is audited by the performance auditor, each
run its own row, against the limits written for it before it started. `python3 -m tools.kgraph.auditor_called`
lists the runs no auditor's report has a row for and fails while any is listed; it is run before a
ticket's box is marked and at the close of every session (Greg, 2026-11-24, ticket 03b).
A ticket's box is not marked while a run that worked on that ticket is unaudited (`--ticket NN`). The auditor's
report for each of its runs is kept in git word for word.
The report's first line begins `# Performance auditor run N` and each audited run has its own heading `## Run NNN` at the
start of a line; an auditor's run whose report cannot be read from git at the commit its line names, or is another
run's, fails the command.

The main session does not grep or bulk-read files itself when the scout can. Interpretation of
results stays in the main session and with Greg. Codex review and Greg's merge authority are
unchanged.

## Standing rules of the research (Greg, 2026-11-30, thirty-sixth session; the record: markets-data `ROOT_GAMEPLAN_DECISIONS.md`, "## Thirty-sixth session")

- **THE FOUR JOBS: THE FRAME THAT DIRECTS ALL OF THE RESEARCH (Greg, 2026-12-01, thirty-eighth session: "That looks great as a frame and let's make sure that frame directs
  all of the rest of our research. Let's keep it simple and focused").** A trade has four jobs, and every piece of research is for one of them: **START** (when a trade
  starts: what stands before a move that goes on, against a move that is over at its first step, against no move), **DIRECTION** (which way), **HOLD** (how long to stay,
  read tick by tick while the trade is open), **EXIT** (when to get out). The four joined are one strategy from a trade's start to its end; the pieces of the 32 and every
  finding are sorted under the same four. BEFORE ANY RESEARCH IS PLANNED: (1) say which job it is for; (2) READ WHAT IS ALREADY FOUND FOR THAT JOB and stand on it (Greg: "We
  need to read prior research before we plan new research"; "Are we trying to discover things we already found?"): a new thing is laid only on what the found pieces leave
  unexplained; (3) take up the open questions ALREADY WRITTEN DOWN for that job before a new one is made up (the research paper `RESEARCH_PAPER_20261123.md`,
  `FURTHER_RESEARCH_LIST.md`, the UNRESOLVED and "not counted yet" lines of the 32 rules' own pages, `ROOT_GAMEPLAN_DECISIONS.md` from "## Thirty-fifth session" on; the
  research documents older than the rebuilt data are not used); (4) count it against THE QUOTE'S OWN RESULT beside the stored program's; (5) then the why, in the full book and
  the MBO messages. A READING IS SAID FOR EVERYTHING IT TELLS (Greg: "Even if it's not what we expected to find it's valuable info"): a piece found while looking at one job is
  kept under the job it serves. WHERE EACH JOB STANDS on 2026-12-01 (the counts: `ROOT_GAMEPLAN_DECISIONS.md`, "## Thirty-eighth session"): START: nothing found yet
  ("Nothing yet warns BEFORE a move's first step"); a start today is only the stored program's own rule. THE EXHAUSTION LINE'S SHAPE IS READ FOR START AND DIRECTION TOO, not only for length
  (Greg, 2026-12-01: "i think we looked at the exhaustion graph to see the direction and beginning of trades also so let's not forget to look at that also"): the shape of
  the 20-second line before a start (the hump before, the hump the move begins in, how far and how long it has run) is a pre-birth reading of its own. DIRECTION: the larger size at the best quote against the quote's
  next change (about two to one, on all six pairs of trade days); the dipole's side does NOT say direction (at a start it is with the trade about as often as against).
  HOLD: the dipole's side at the start (against the trade, longer, by ticks), the tape's speed, and the 20-second line with the dipole tick by tick. EXIT: the line back
  against the trade once the dipole is with it: strong against the program's own ending (which acts on that same line), a modest lean against the quote.
- **ALL RESEARCH IS KEPT IN ONE PLACE (Greg, 2026-12-01, thirty-eighth session: "we need to make sure all of our research is kept in one spot so things don't get
  overlooked. Like the stuff we found with the 7 of 10 trades, the things since then and what we will be doing in the future along with our original findings.
  Everything should be in one place to draw from for strategies and new research topics or directions").** THE PLACE: markets-data
  `tasks/family-research-20261022/research-union-current/ALL_RESEARCH_IN_ONE_PLACE.md`, arranged by the four jobs, then what tells one trade day from another, the
  32 rules, the data and its cautions, and what is next. IT IS READ BEFORE ANY RESEARCH IS PLANNED AND BEFORE ANY STRATEGY IS DRAWN. EVERY FINDING IS ENTERED THERE
  WHEN IT IS RECORDED (the same commit as its entry in the decisions file): a finding that is not there is not yet kept. Every open question and every planned piece
  of research is entered there under the job it serves, and when it is answered its line says which finding answers it. Nothing is deleted from it (a corrected or
  withdrawn entry stays, with what corrected it); nothing in it is ranked; each trade day its own; the fourth figure of the counts of 2026-11-23 (trade day
  2023-10-18, the test) is not copied into it. The data itself stays in THE DAILY FILES; that file says where.
  **IT IS THE ONLY FILE USED FOR RESEARCH RESULTS (Greg, the same day: "whatever file they go into should be the only file that we use for the research results so we
  don't waste time and effort relitigating things").** A result is written ONCE, there: the decisions file keeps his words and what was decided and names the entry by
  its id, it does not carry the result a second time; the documents the results used to lie in (the research paper, the strategy evidence and its counts, the open
  questions, the further-research list) say at their head that they are no longer drawn from; an agent's brief for research names that file and no other for results;
  a run's report is the record of the run, and what it found is entered there by the main session before it is used. **NOT RELITIGATED:** an entry is not counted
  again and not argued again; it is opened again only for NEW DATA (another trade day, a new layer), A NAMED FAULT in how it was counted, or HIS WORD, written into the
  entry itself. Laying a new piece on an entry to explain its exceptions is not relitigating it: the entry stands and the piece is joined to it.
- **TWO NAMES, NEVER ONE FOR THE OTHER.** THE DAILY FILES are the stored files of a trade day on its `root-rows-<trade day>` branch of markets-data (one row a
  tick, every MBO message, the full book, every calculation's columns beside the rows). THE DAILY EXCEL SHEETS are real Excel files. Never write "the sheet" for
  the daily files. The daily files are the one record; research is added to them; Excel only at a slow time and only for a reason.
- **A COLUMN LIVES BY WHEN ITS VALUE IS KNOWN.** Beside the rows: what is known at its tick. In the subfolder `afterwards/` of a trade day's daily files: only
  what needs something later than its tick. The test's feed never reads `afterwards/`.
- **IN RESEARCH NOTHING IS OFF LIMITS FOR BEING KNOWN LATER** (work back from results, look at everything made). The guard against knowing ahead holds only
  where a real trading environment is simulated or run (a test, a paper run, what a decider is handed). Trade day 2023-10-18 stays unseen until he says.
- **REFINE, DO NOT TUNE: what is found on one trade day is counted on the others, TO SEE WHETHER IT CARRIES, NEVER TO DISQUALIFY IT** (Greg, 2026-11-30: "keep those findings
  for when it does make the trades better. We aren't trying them on other days to disqualify, we just doing it to see if they do and we should figure out why they don't when
  they don't"): a finding is kept for where it makes the trades better; where it does not carry, what differs between those trade days is looked for and joined to it. FINDINGS ARE COMBINED (a finding's exceptions are taken out and what explains
  them is joined to it as one fuller strategy). THE PROCESS, STEP BY STEP, SAVED ON HIS WORD OF 2026-11-30: markets-data
  `tasks/family-research-20261022/research-union-current/THE_RESEARCH_PROCESS_COMBINING_20261130.md` (read it before any research; it is also how two claims that differ are
  handled: neither is set aside, the other pieces are laid on them to find what explains each). The aim is none left unexplained; a piece is kept only where it leans the same way on other trade days. NO ONE
  MEASUREMENT FOR EVERYTHING (seconds, tape trades and ticks side by side; a side, an amount, a change). THE REASONS, NOT ONLY THE PATTERNS (Greg, 2026-11-30: "we start finding the reasons why these are
  happening and not just seeing the patterns. There has to be markers that are making the difference. Weather? Storage? Options?"): for each pattern the marker that makes the
  difference is looked for, first among the outside columns the daily files already hold (section G: weather, storage, positioning, wind, gas burn, the curve); options data is
  not held and nothing is pulled for it without his word. THOSE THREE ARE EXAMPLES, NOT THE LIST ("there are more things for us to inspect I was only naming a few"): every column of the
  daily files, everything the research has made, the calendar, the time of the trade day and the other contract months are candidates; what is not held is listed and put to him. TWO JOBS ("Weather and storage and the like can't prove anything but they might tell us why market
  conditions changed ... We'll have to look at full book and mbo data and other layers to see how they differ which is what we should do regardless"): the outside figures say WHY
  conditions changed; the difference itself is looked for in the full book, the MBO messages and the other layers, so it is known how trades will behave on a trade day and which
  strategies will work better on it.
- **RESEARCH FIRST. NOTHING IS CODED FROM A FINDING UNTIL HE SAYS.** The 32 starting rules are things to build from; a half answer is not coded beside the full
  answer that uses it. NO RUN (of the rules, the stretch, with deciders, on paper) until the strategies and the engine have been updated. The order of the work:
  the research on what we already have, taken as far as it goes; then what it leaves uncovered decides the paused tickets.
- **ALL RESEARCH PIECES ARE VALID, AND ALL OF THEM GET TESTED (Greg, 2026-11-30, thirty-seventh session: "We are going to consider all research pieces valid. That's what
  paper trading is for so we can test all of these pieces so put everything that is labeled research or experiment as valid. It all gets tested").** Every piece the research
  has found or laid, whatever it was labelled (research, experiment, a lead, provisional, "not one of the 32"), is a VALID PIECE: it is entered as an option the deciders can be
  offered (an entry piece, a hold piece or an exit piece), and PAPER TRADING IS WHERE IT IS TESTED. No piece is held back because it leaned one way on one trade day and another
  on the next: the counts of where it held stay beside it as its record, not as a gate. This AMENDS the two rules above where they kept a piece out: "a piece is kept only where
  it leans the same way on other trade days" and "nothing is coded from a finding until he says" (he has said: the pieces become entries). What does NOT change: valid is not
  proven (provisional until live); a piece's claim is registered with its mechanism before its outcome is seen; nothing known only afterwards is handed to a decider; gross
  only; trade day 2023-10-18 stays unseen until he says; NO RUN until the strategies and the engine are updated and he gives his go. SAID BY HIM THE SAME DAY: strategies and
  rules come ONLY from three sources: the agent building, the list of 32, and what was found on 2026-11-30 (the thirty-fifth to thirty-seventh sessions); the 32 stay where they apply
  and are built from and combined; NOTHING OF THE TASTYTRADE SANDBOX IS DATA ("We were only testing the mechanics of our rules. There should be no data derived from that": its
  results were taken out of the graph, the files, the documents and the checks); THE MANY-COLUMNS RUNS OF THE THREE TRADE DAYS WAIT FOR THE END OF THE RESEARCH.
- **THERE IS NO RANKING, AND NOTHING IS LEFT OUT (Greg, 2026-11-30, thirty-seventh session: "Later date claims are fine ... Later date claims work for earlier
  days and earlier claims work for later dates"; "date should not matter"; "the newer statement shouldn't necessarily be over the other. That's why we made the agents
  so they pick from their options. Take any ranking that depends on time written out"; "There's no ranking"; "Don't leave anything out!! I have stated many times that
  token budget doesn't apply to the build. Go through limits to continue building or to make sure things aren't dropped").** No claim, finding, piece, statement or
  option is set over another, called first, called last, weighed, scored or cut: not by its date, not by its line, not by how well it matches, not by anything. The
  graph keeps every claim with its source; where two differ BOTH STAND, each with its date shown as a fact, and THE AGENT READING THEM PICKS (the plan: "open
  conflicts" are included as they are; what a link points at "stays addressable"; no caps, no eviction, no silent drops; no verdict words). A finding written later
  holds for the earlier trade days too and one written earlier for the later ones. **NO TOKEN BUDGET APPLIES TO THE BUILD:** the text built from the graph for a
  session or an agent holds EVERYTHING reached for its task, whole; when that is more than one agent can hold it is CUT INTO PARTS AND EVERY PART IS READ, never
  trimmed. **A LIMIT IS GONE THROUGH, NOT STOPPED AT:** a run's figures (tokens, calls, words, wall clock) are reported against and the work goes on to its end; no
  document is left unread, no piece left out of an inventory, no answer shortened, no reading held back, because of a figure. Anything a check refuses (a claim whose
  quote does not match, a piece that cannot be read at its tick) is kept with its disposition and its reason, and is gone back to. For a trade: "if they work at all
  better then that's the decision for that trade" (how the decider picks is still his). This holds over the adoption plan's "token-budgeted" context and "prioritize
  recent verified claims". NOT TOUCHED: what is known at a tick of the tape and the guard against knowing ahead where a trading environment is simulated or run;
  one heavy thing at a time on the machine (a machine's memory is not a token budget).
  **A LIMIT THAT CUTS OFF A MESSAGE OR DROPS DATA IS LIFTED (Greg, 2026-12-01, thirty-eighth session: "Limits should be lifted if it cuts off messages or drops
  data").** Wherever a figure in our own code, a brief or a plan cuts a message, a list, a text or a reason short, or lets a record fall away (a "first N", a
  "top N" with only a count for the rest, a text cut at N characters, a list folded so two records become one, a document passed over because part of it was
  read), the figure goes: everything is given, and what is too large for one message is written in parts and every part is taken. Where the limit is not ours
  to lift (a model's longest answer, a tool that returns only part of a long file), the work is shaped so nothing is lost to it: one piece an answer, a long
  file read to its end by its parts, and an answer that was cut off is never taken as whole and never lets an older one stand in its place: the piece is read
  again.
- **THE TRADING PLAN FIRST, ON THE TRADES WE CAN ALREADY CALL (Greg, 2026-12-25, thirty-ninth session: "just focus on the trades that we can already predict and get a functioning
  trading plan going with the hundreds of trades that we are good with. That and finish any tickets to get the new agent plan finish so we can start trading ASAP").** THE ORDER OF
  THE WORK FROM NOW: (1) a functioning trading plan built on the trades the found pieces already call (the stacks' cells with a lean, read in a form KNOWN AT THE TICK, a lean found on
  one trade day and tried on the others); the trades they do not call are SKIPPED, not researched first; (2) the tickets that finish the agent plan, so trading can start. The research
  on what the stacks leave unexplained (N-17, N-16, the stacking made again) is SET DOWN WHERE IT STANDS and is taken up after, from the ledger. This comes before "RESEARCH FIRST" and
  "the order of the work" of the rules above where they differ. NOT TOUCHED: no run of any kind without his go; the guard against knowing ahead wherever trading is simulated or run;
  gross only; valid is not proven (provisional until live); trade day 2023-10-18 unseen until he says; his pauses; how the decider picks is his.
- **NO HARDCODED TICK TIMES, AND NOTHING IS OBSERVATION (Greg, 2026-12-25, thirty-ninth session, on the price tables: "We don't want hardcoded tick times. The rule has always
  been letting the data decide that. And nothing is observation. We test everything in papertrades and let that be the decider").** (1) NO FIXED COUNT OF TICKS, TAPE TRADES OR
  SECONDS IS A START, A HOLD OR AN EXIT, in a plan, a piece or a table made for one (the 50th, 100th, 200th, 400th and 800th tick of the price tables of S-18 are not carried
  into anything; a piece that reads "at the 200th tick" is read again where the data says): a trade starts, is held and is ended WHERE THE DATA SAYS (a state of the lines, the
  end of a hump, the end of a move, a reading that changes), and a result is counted to such an end. (2) NOTHING IS "OBSERVATION ONLY": every piece, the stored program's own
  starts and its own endings among them, whichever way a count leans, is a VALID PIECE offered to the deciders and TESTED IN PAPER TRADES; the paper trades decide, a count does
  not gate. This AMENDS the rule of 2026-11-23 and its amendment of 2026-12-25 below where they say "observation" or make the program's starts wait on a count. NOT TOUCHED: no
  fee, fill, slippage or other cost enters any figure (the program's fee marks and its cost settings stay out); nothing measured on a crypto market enters an analysis; no run
  of any kind without his go; the guard against knowing ahead wherever trading is simulated or run; valid is not proven (provisional until live); trade day 2023-10-18 unseen.
- **NOTHING IS DONE TWICE (Greg, 2026-12-25, thirty-ninth session: "Make a note of what we have done and make sure next sessions don't repeat the tests or readings unless
  something changes. We have to be efficient going forward").** THE LEDGER: markets-data `tasks/family-research-20261022/research-union-current/WHAT_IS_DONE_AND_IS_NOT_DONE_AGAIN.md`.
  IT IS READ FIRST BY A SESSION, before anything else. A check (a test), a reading (of a document, by the session or by a reader) and a run on stored files is done ONCE; its line
  in the ledger says what it was done on (the program's commit, the commit or branch tip of what it read) and what it gave. It is done again ONLY when something it stands on has
  changed (the program, the check file, the document, the daily files), and then for the changed part only; whether it changed is read from git in one command, never by doing the
  thing again to see. A session reads at its start the ledger, the drop-in, what changed in the standing documents since the ledger's commits, and the entries of the job at hand:
  not the whole documents again. A reader is started only on a piece of the driver's own plan (it plans only what no claim cites). AN OUTPUT A LATER SESSION WILL NEED IS PLACED IN
  THE DAILY FILES (or, a record, in git) IN THE SESSION THAT MAKES IT, so a lost machine never makes a run be made again. The ledger is brought up to date in the same commit as
  the thing it records. NOT TOUCHED: nothing is left out and no limit cuts a reading short (a thing not yet done is done whole); a finding is still counted on the other trade
  days to see whether it carries (that is new data, not a repeat).
- **EVERY PIECE IS ON OFFER, THE AGENTS CHOOSE, AND THE LINE IS USE (Greg, 2026-12-27, fiftieth session; the record: markets-data `ROOT_GAMEPLAN_DECISIONS.md`, the entries
  from "NO POSSIBLE LAYER OR STRATEGY GETS DROPPED" on).** (1) "no possible layer or strategy gets dropped. Everything should be available and the agents decide which to
  chose": what a run offers is EVERY piece, never a file of stacks the main session happened to name (the 86 stacks of the first paper run were such a narrowing, and so was
  the real-time list cut to what they read). (2) "keep the pieces we're using in the stacks also as individual pieces too so a builder can create new different stacks if
  needed or just to use as individual pieces": a stack is a combination of pieces on offer, never a sealed unit. (3) "we don't need all of our depth if nothing uses it ...
  Now we only want to calc or consume what we need": made at the tick and given to a decider is what a piece reads; the depth NO piece reads is not made live and not handed
  over (it stays in the daily files for research); a new piece that reads something not yet made at the tick has that calculation added then. This amends "get all of data
  depth back in" of 2026-11-24 (ticket 38: its measure is every column a piece reads, not all 458). (4) THE REAL-TIME ROOT (`root_real_time/`, beside ROOT, never in its
  place) makes the calculations at the tick; its list is widened to everything any piece reads AFTER its test on trade day 2023-10-02. (5) THE INTRADAY PIECE (entry N-29):
  before going live, the agents fill the gaps met DURING a trade day ("Only doing it after the day ends loses a day potentially"); a stack made at a tick is used only on
  ticks after it and, made from that trade day's own trades, is said to be fitted. (6) THE CLAIM MACHINERY ONLY WHERE NEEDED ("Only use if it's needed or it adds something
  without taking too much time"): a trade's trace to the pieces that made it is kept; a claim is said in one line before its result is seen; the challenge by a second agent,
  the adverse-evidence links and the refute wave are not built and not run unless a need shows. "keep the reviewer and auditor as they are".
- **THE LOOP** (keep-if-better) is how a strategy is improved once the platform is in use, not the research: it works on a negative trade (a wrong decision),
  an undecided trade, and a trade skipped for want of a confident strategy for its type; one trade first, then whether the fix carries to other trades of its
  type and other trade days; judged on the type of trade it was made for. The skip criteria are worked out after the research.

## The agent program (built 2026-11-24, twenty-first session; on the session's branch, not on the trunk)

Stages 2 to 8 of the graph adoption plan are built in `tools/` (`exp_dag.py`, `kgraph/`, `ratchet/`,
`swarm/`, `token_test/`); their records are in markets-data `graph/` and `experiments/`. The manual is
`tools/README_AGENT_PROGRAM.md`. A session starts from the graph, not from the handoff pile:
`python3 -m tools.kgraph.context --task "<the task>"` (the text for what the task names; no token budget applies to the build and
nothing is cut from it: Greg, 2026-11-30; the builder of that text is being changed to hold it). Still on Greg's go, each with its budget: a run of the swarm, a run of the token
test, switching Frankie's input, dispatching a loop, reading the documents not read yet, any paper run.

## FRANKIE / BOSS standing rules (Greg, 2026-09-16) -- MEMORY, read before touching Granite or the native context

- **The Granite 4,096-token context is RETIRED. Remove `4096` from ALL Granite-related code**: the `service_context` /
  `CONTEXT` / `max_model_len` defaults, every `(4096, 131072)` allowlist, the 1,200-output ceiling tied to it, and the
  retained-lifecycle resume gate. The only Granite context is 131,072 with output = remaining context and the
  incomplete-output alert (`IncompleteModelOutput`, `output-incomplete.json`). **DONE 2026-09-17, all 13 files** (record +
  behaviour changes in `research/kalshi/frankie_boss/CLAUDE_RECONCILIATION_20260916.md`). Retired with it, on Greg's
  'no relitigation, no artifacts lying around': the finite-timeout direct Runpod critic (RunpodConfig admits only
  open-ended), the bounded cloud smoke launch controller, and the pinned 4096 smoke admission receipt (deleted).
  Final sweep 2026-09-17: no Granite module or Granite/Sunday test carries the literal any more (byte bounds re-sized,
  refusal tests use other wrong values). The smoke workflow is deleted. Only the NATIVE row context still holds it.
- **The first run's reducer stack and prefixes are the GOLD STANDARD for ingestion (Greg, 2026-09-17)**: 57,027 records
  = 114,054 INPUT/APPLIED entries -> 7,129 gzip blocks of 16 entries (20.9x), verified in 715 s wall on GitHub run
  34962256086 (parent + 3 affinity-bound workers); 19 prefixes (`sunday_20260915_package/FB/actual-prefixes/`), each
  seed = the top T_CTX rows by receive time and cursor, `derivable: true`. Verified 2026-09-17: the prefix builder,
  snapshot, conformance reader, journal reader, stack execution and both Sunday operations scripts on the integrated
  tree are byte-identical to the first run's runtime pin `9a8f3f46`. Never rebuild these; change dates only.
- **The native row context `T_CTX = 4096` is a provisional value** (its own comment says so). Greg has retired the
  4,096-row cycle in prose at least three times; it was never changed in code, so every token projection re-derives it.
  Do NOT quote projections at 4,096 rows. The replacement row count is Greg's modelling call and is still pending.
- **Token figures**: the proven packet is 92,427 input tokens at 3,262 rows (stacked_v1), leaving 38,645 output tokens.
  Shrinking/optimizing the packet is one of the most important jobs. **114,054 is the journal ENTRY count (2 x 57,027
  records, INPUT + APPLIED), not a token count** -- do not let it surface as "114k tokens".
- **Native step thread count is a declared numeric identity**: 8, fixed for the whole run, recorded in the numeric policy.
- Launch is HOLD. No Frankie, Granite, Pod, EC2 or result-bearing action without Greg's explicit go.



**One-line state:** the futures→Kalshi LAG is the live edge — **NYMEX is the CANARY, Kalshi the delayed
follower.** **git = CODE, S3 = ALL DATA. NEVER pool/average as the final word — each event individually; an
extreme rate is a LEAD, individual numbers pinpoint the WHEN (Greg S92).** **S92 = the NG intraday FORECASTER
program + DIRECTION cracked.** **S93 = the coach agent moved INTO AWS: box `i-08cee...` driveable via SSM,
Bedrock LIVE (us-east-1; opus-4-1/haiku-4-5 via boto3), Claude Code installed — one Claude-Code model-preflight
snag left before the LLM invokes; OpenAI written in as an alternative agent backend. Brain unchanged (s92.1); loop
not yet run on the box. See `SESSION_HANDOFF_2026-07-14_S93.md` + `deploy/aws/COACH_AGENT_SETUP_S93.md`.** Built the full-toolbox per-leg characterizer (`month_characterize` now carries
the exhaustion suite + dipole + turning-point fingerprint + surprise/curve) and ran per-event learn/blind/hunt
passes on 12 warm-season NG days: (1) **NG DIRECTION is callable** — `dip_imb_level` (order-flow imbalance)
sorts a leg's side 7%/93%, monotone, **OOS-validated 100% on strong flow (34/34, 3 unseen days)**; a NOWCAST,
ideal for the Kalshi lag. (2) **Magnitude staircase** ($350 crossing = 92% ride, $500 = 100%) + grind-vs-spike;
book/dipole/exhaustion = noise for SHAPE (magnitude confounds). (3) **Turning point = far-side liquidity
RECRUITMENT, not consumption** (held legs grow the far ladder; reversed tops eat it). (4) Built the **coach
"brain"** `research/kalshi/knowledge/ng_brain.json` (versioned plays) + the self-growing loop (load brain ->
forecast blind -> merge -> refine -> converge -> the agent becomes the COACH calling plays). (5) Year-box:
**every Monday was corrupt** (Tue->Tue weeks -> Monday=last-day + `_flush` 'wb' clobber) — root-caused, FIXED
(`_flush` 'ab' append) + DOW-naming + NG Mondays re-downloaded clean; box at ~Oct. (6) NYMEX-forward workflow
rerouted git->S3, NWS-hourly RT collector built (need Greg's 3 GH secrets).
The loop MACHINERY is BUILT + tested (`coach_replay.py` executable playbook, `forecast_harness.py` helpers,
`FORECASTER_RUNBOOK_S93.md` the operating manual). **NEXT (S93) = RUN THE LOOP (brain -> forecast new group blind
-> overlay -> merge -> refine, walk the year); prove the plays (coach replay; gross, no trade cost); the NYMEX-OPTIONS survey
(Greg: the real trading vehicle for our NG-move edge, very soon); characterize NG Mondays; verify box year +
reconcile + final Monday sweep; add GH secrets; rotate keys.**
Detail: `SESSION_HANDOFF_2026-07-14_S92.md`, `KICKOFF_2026-07-15_S93.md`, `research/kalshi/FORECASTER_RUNBOOK_S93.md`.

**READ THIS FIRST, in order — do NOT read this whole file for detail, it points you at the detail:**
1. The latest `SESSION_HANDOFF_*.md` (highest S-number) — the actual current state.
2. The latest `KICKOFF_*.md` — the priorities for this session.
3. `KALSHI_TRADING.md` — the file index: every Kalshi file, what it does, current vs old.
4. Then `git log --oneline -1` — confirm you are NOT on the stale tip (see Branch discipline).

---

## What this project is

DavisAI Markets. The live product is **Kalshi prediction-market trading** (weather / macro / energy /
electricity event contracts). Crypto (the OD "info-dipole" / order-flow toolkit) was the proving ground
and is now history — the session-by-session record + the earlier OD/physics research lives in
`CLAUDE_ARCHIVE_OD.md` on branch `archive/crypto` (see Archive pointer). The operator toolkit that came out of it
is LIVE and documented below (see "OD toolkit") — it is the engine the Kalshi lag / signal work runs on,
and we regularly reach back into it for pieces.

Team: **Greg Davis** (founder, sets direction, owns the weather forecaster spec) + Claude (engineer).

---

## The trading rules (load-bearing — Greg, S80-S82)

- **TRADE DAY ONLY, NEVER A CLOCK DAY (Greg, 2026-11-16).** A TRADE DAY runs from 18:00 ET the evening before to
  17:00 ET on the named date, so trade day Wednesday is 18:00 ET Tuesday to 17:00 ET Wednesday. The hour from
  17:00 to 18:00 ET (the daily halt) is its own marked stretch and belongs to neither trade day: no trades happen
  in it, but its messages are kept and the order book processes them. The order book is the WEEK, not the day: it
  is seated at the exchange's Sunday start-up and carried straight through to Friday, and the only restart is the
  exchange's own on Sunday. Everything we build, label and analyze is cut on the trade day. Never write a bare "day" or a
  bare date: say "trade day" or "UTC clock day". The UTC clock day (00:00-24:00 UTC) exists only because the
  vendor cuts raw tape files that way; midnight UTC is 20:00 ET (EDT), two hours INTO the trade day. Download
  whichever UTC clock-day files are needed to cover a trade day completely, then shelve (keep, do not use) the
  hours that belong to a different trade day. Carry the order book straight through 00:00 UTC: applying the
  snapshot that opens each raw file restarts every resting order's age at 20:00 ET (found and fixed 2026-11-16;
  carried by `root/book.py`, which never applies a vendor snapshot after the week's start; record in `markets-data`
  `tasks/family-research-20261022/research-union-current/resting-order-age-20261116/`). Any
  exception needs a specific reason, written down next to the thing that differs.

- **ONLY THE FOUR TRADE DAYS ENTER A CALCULATION (Greg, 2026-11-16, said several times).** Scope: the ROOT rebuild,
  trade days Oct 2, 3, 17 and 18, 2023. Only ticks inside those four trade days (18:00 ET to 17:00 ET) are used in
  any calculation that feeds research, analysis or trade strategies. Data from outside them (the Sunday start-ups,
  trade day Mon Oct 16, the 17:00 to 18:00 ET stretches, the evening hours after a built trade day) may be used for
  ONE thing: seating the order book so the book on the four trade days is complete. The stretches and the Sunday
  start-up before Oct 2 keep their marked rows; nothing is calculated on them. **Any other use of data from outside
  the four trade days is put to Greg FIRST, before it is built.** Nothing is commingled; anything ever made from the
  warm-up data goes in its own output, apart. Enforced in code: a calculation receives ticks only through the two
  gates of `root/tape.py`, which use the same `calculation_eligible` and pass exactly the same ticks:
  `for_calculations()` hands it the raw tape record, `rows_for_calculations()` hands it the stored row (what a tick
  did to the book is on the row). Calculation modules live in `root/calcs/` and may not read the tape or open a
  stored file themselves (`tests/root/test_tape.py`); the runner proves on every run that the rows gate passed the
  tape gate's positions. The 13 outside data points are the published figures Greg approved in
  `SPEC-outside.md`; no new outside input is added without asking him. Greg, same day: a trade may continue into the
  days beyond the four; nothing is built for that now ("we'll cross that bridge if we come to it"), and when it comes
  up it is put to him first.

- **EVERY CALCULATION IS MADE AT THE TICK, TIMED TO THE NANOSECOND (Greg, 2026-11-18: "Definitely run it on nano
  ticks"; "We've gone over numerous times").** Rows are ticks; nothing is put on a time grid of any size before it
  is calculated on. A span of time a calculation is allowed (the 20 seconds of the exhaustion calculation) is read
  at each tick's own nanosecond. This holds for anything brought over from older work, crypto included: where an
  old step would collapse ticks, say so to Greg and do it at the tick. Code and data made on a time grid are
  deleted, and so is every mention of such a grid as a time ("We don't keep wrong data"). No made-up numbers are
  used in a session, not even to check code: a new calculation is checked on real tape. Before a run, say how
  many trades it will make a line for.

- **BAD OR INCOMPLETE DATA THAT WILL NOT BE USED IS NOT SAVED (Greg, 2026-11-16).** Data that is wrong, or
  incomplete, and will not be used is not kept: not in git, not on a branch, not beside the good data "just in
  case". An output that fails its check is not pushed. When a rebuild replaces something, the old one goes in the
  same change. A session's scratch work stays out of git. This is about which outputs are kept; it does not change
  "we don't drop any data", which is about ticks and rows inside a build. Deleting something already saved still
  goes to Greg first, with what it is and why it exists.

- **TRADE COST IS NOT A MARKET CONDITION (Greg, 2026-11-08).** No fee, slippage, maker or taker offset, fill
  model or any other execution assumption enters ANY research calculation, forecast or output. Research numbers
  are GROSS.

- **NO BITCOIN-ERA RULES. KALSHI RULES START FRESH, FOR KALSHI ONLY (Greg, 2026-11-16).** Every trade rule that
  came over from the crypto work is removed, together with the code that factored it in: fee floors, net-of-cost
  gates, maker and taker fill assumptions, slippage, bps cost thresholds and crypto-venue strategy rules. Do not
  reintroduce any of them, and do not copy one out of old code, an old handoff or the archive. The dead and
  old Kalshi rules went the same way (2026-11-16): net-of-fee at maker and taker, the size-vs-fee wall, the
  spread toll and pooled hit-rate evaluation. Whatever execution or cost rules Kalshi needs will be worked
  out new, from Kalshi itself, and will apply to Kalshi only. None is written yet, so none is assumed. The only things kept from the crypto era are measurement tools: the dipole
  read (imbalance, divergence, exhaustion), the pre-entry look-ahead window and the leakage gate.
  **ONE EXCEPTION, on Greg's explicit word (2026-11-18): the `crypto_ng/` package, named "crypto and ng".** It holds
  the rules and numbers of the crypto exhaustion calculation of 2026-07-07 (the original files stay on Markets
  `75b15fa`), written at the nanosecond, to make the natural gas exhaustion calculation exactly the way the crypto
  one was made ("Bring back the program and just designate it crypto and ng so we know what it is at a later
  date"). Its outputs are for OBSERVATION AND VERIFICATION ONLY and go into the Excel sheet under that name. Its
  fill rule, wait and fee settings apply inside that package and nowhere else; nothing in it may be imported by a
  calculation, a strategy or the Kalshi work, and no winner or loser label is made from it. Do not delete it as a
  violation and do not copy from it.
  AMENDED 2026-11-23 (the next rule but one): the two LINES it makes on the natural gas tape, the dipole and the
  exhaustion, are strategy inputs. "Observation and verification only" still holds for the program's own trades,
  its price and result figures and its fee marks.
  AMENDED AGAIN 2026-11-23 (Greg: "Yes to all four", the second of four points put to him on the paper runner):
  the paper runner (`tasty/paper/` in `DavisAI1974/paper-trading-platform`) may CALL the two line functions `crypto_ng.tick.reads` and
  `crypto_ng.tick.line` exactly as they are, so the live lines are the same formula and not a reinvention. Nothing
  else of the package is imported, and nothing of it is copied. Record: markets-data
  `paper-trading-20261123/RUNNER_PLAN_20261123.md`, point G2.
  AMENDED 2026-12-27 (Greg, fiftieth session: "We can import from the crypto ng files as long as we aren't importing crypto data"): code of ours may import
  the FORMULAS and functions of `crypto_ng/` (the real-time ROOT, `root_real_time/`, calls `crypto_ng.tick.reads` and `crypto_ng.tick.line` exactly as they are).
  Read narrowly until he says more: nothing measured on a crypto market, and no setting tuned on crypto results, enters an analysis, a strategy or a sheet.

- **DIPOLE AND EXHAUSTION MEAN THE CRYPTO FORMULAS. DO NOT REINVENT THEM (Greg, 2026-11-23: "We should not be
  reinventing the wheel! The instructions should have been explicit to follow the crypto formulas. That's why we
  brought that part back").** Scope: the ROOT rebuild's renders and outputs. Both are ONE figure, bought minus sold
  over bought plus sold, over the trades received in a span of time, read at the nanosecond:
  the EXHAUSTION line is that figure over the last 20 seconds (crypto: `research/shape_s71/regroup2.py`, Markets
  `75b15fa`; ours: `crypto_ng/tick.py`, stored as `crypto-ng-tick/crypto-ng-tick-line-20s-<trade day>.parquet`);
  the DIPOLE line is that figure over the last 60 seconds (crypto: `_dipole_price_overlay.py` on the same commit,
  `W = 60`; ours: the same line the turn finder reads, stored as `crypto-ng-tick-lean-60s-<trade day>.parquet`).
  The 20 and the 60 seconds are READ FROM THOSE SCRIPTS by Claude, not numbers Greg gave: his word is "exactly like
  they were in crypto", and which crypto picture is "the dipole" is his to confirm.
  "Ticked by nano" means the TIME each read is made at, never a new formula. Any other line called dipole or
  exhaustion is named as what it is, is never drawn in their place, and is put to Greg before it is built.
  Claude's own versions of the twelfth session (the run of trades under way against the run before it; "the
  dipole at the tick", "the exhaustion at the tick") were never approved as a calculation: their programs
  (`root/tick_renders.py`, `root/continuing.py`, `root/four_graphs.py`) and everything stored from them were
  deleted on his word ("Delete anything that you ran your way") and are not to be made again. NO HARD CODED START
  OR STOP for a graph: the crypto pictures' 45 and 60 seconds are not carried; the dipole and the exhaustion start
  and stop where the data says (a hump: the time a line stays on one side of zero).
  THE EXCEL SHEETS take dipole and exhaustion from the crypto calculation only (Greg, 2026-11-23: "make sure your
  new calcs don't end up on the excel sheet. We only want the crypto calc styles as the source of output for
  exhaustion and dipole to put on excel sheets"). No figure of Claude's goes into a sheet under those names or
  beside them. What was left out of the crypto work on his word stays out: winner and loser, the
  average line, the short or long split.
  AMENDED 2026-11-30 (Greg: "I would group trades in one if 4 categories up-short (duration), up-long, down-short and
  down-long ... I would take the extreme of each and look at the shape"; "No win/lose distinction. That was mislabeled"):
  for the RESEARCH on the run of a historic trade the short and the long are looked at again, taken from the extremes and
  as three equal groups by place, no line drawn between them by a figure. Winner and loser and the average line stay out.

- **THE NATURAL GAS DIPOLE AND EXHAUSTION ARE USED FOR STRATEGY. CRYPTO DATA IS NOT IN OUR ANALYSIS OR ON THE EXCEL
  SHEETS (Greg, 2026-11-23: "The crypto data is not to be in our analysis or on excel sheets. The ng version of
  these absolutely should be used for strategy").** Scope: the ROOT rebuild. The dipole line (60 seconds) and the
  exhaustion line (20 seconds) made on the NATURAL GAS tape with the crypto formulas (stored as
  `crypto-ng-tick-lean-60s-<trade day>.parquet` and `crypto-ng-tick-line-20s-<trade day>.parquet`, and the humps
  of the 20-second line) ARE inputs to the strategy analysis and go into the Excel sheets. They are natural gas
  data: every value in them is made from natural gas trades. CRYPTO DATA is anything measured on a crypto market
  (prices, trades, results, the saved crypto arcs, the values and averages of the crypto pictures): none of it
  enters an analysis, a strategy or a sheet. The crypto work gives the FORMULAS and nothing else. Claude's
  reading, stated to him, his to correct: the crypto and ng PROGRAM'S OWN TRADES (where it gets in and out) are
  made with settings that were tuned coin by coin on crypto results (the turn amount, the 30-second wait, the
  fees), so they, its price and result figures and its fee marks stay observation and verification only and are
  not a strategy input unless he says. The leakage gate still comes before any backtest; both lines read only
  trades already received at each nanosecond.
  AMENDED 2026-12-25 (Greg, thirty-ninth session, to the question "May the plan use the stored program's exhaustion starts as
  its starts, if the price table shows they carry?": "Yes, use the exhaustion starts if the price table shows they carry"):
  THE PROGRAM'S OWN STARTS (the tick it gets in at, on a turn of the 20-second line) MAY BE THE TRADING PLAN'S STARTS, ON ONE
  CONDITION: that the count of each start's result in price at the quote (gross, each trade day its own, a lean found on one
  trade day tried on the others, slid results beside it) shows they carry; where it does not, they stay observation. STILL
  OBSERVATION ONLY: the program's own endings as a plan's exit, its price and result figures, its fee marks.
  AMENDED AGAIN THE SAME DAY (Greg: "nothing is observation. We test everything in papertrades and let that be the decider"): the condition is lifted. The program's starts AND
  its endings are valid pieces tested in paper trades whatever the price count says (S-18 is kept beside them as their record); only its fee marks and cost settings stay out.

- **EACH TRADE INDIVIDUALLY, never average.** No pooled hit-rate, no mean signed-bps, no averaged
  coefficient — every aggregate blurs away the per-trade fingerprint that IS the predictive content.
  Characterize the DISTRIBUTION + the per-trade fingerprint; never lead with the mean.
- **Per-cell always, never pool.** Cells = moneyness × side × velocity/lag-class × release (for
  level-hits); regime × city × season × bucket × swing-dir (for weather). A signal that survives on a
  SUBSET of cells is KEPT and used on those cells — partial coverage is not failure. Report "works on
  {X}, not {Y}", never "X failed."
- **The merged signal architecture:** catalyst (release/news) = trigger + coarse size; book imbalance +
  flow + exhaustion = direction + magnitude; herd breadth = continuation, whale = scalp-only.
- **NYMEX is the CANARY; Kalshi is the delayed follower (Greg, S84).** The move happens on NYMEX/ICE
  first and reprices onto Kalshi seconds-to-a-minute later (futures lead, Kalshi never leads). Gather
  NYMEX as the leading signal, measure the lag, fire on Kalshi. Resolution: 1-min is USELESS (NYMEX
  moves fast); 1-sec is the historical floor and STILL undersamples — every 1-sec NYMEX readout is a
  LOWER BOUND, never the full tape. Data reality: Pyth has WTI (historical works) but NO natural gas
  and Brent-historical 404s; NG/Brent need Yahoo/other. See `research/kalshi/NYMEX_CANARY_NOTES_S84.md`.
- **Exclude the settle window** (the daily-settle exclusion / `SETTLE_UTC` guard) from every backtest.
- **Leakage gate before ANY backtest** (`odcore/leakage.py`) — pre-entry context must be invariant to
  future trades. This is mandatory and non-negotiable.
- **Zero synthetic trading data.** Ever.
- **Provisional until live.** A backtest edge is a hypothesis; nothing is "real" until it clears live.
- **Weather = Greg's spec, HANDS OFF.** The forecaster itself is Greg's own work; we only build the
  scoreboard/bridge (`kalshi_score.py`, the `(value,sigma)` bridge) and score PER REGIME vs the baseline.
- **`--events` on `news_coupling_research.py` is a BASENAME** joined onto `--data-dir`, not a path.
- **Keep `KALSHI_TRADING.md` current** — add new files to the top section, move superseded ones down.

---

## Operating discipline (cross-cutting)

- **Falsification-first / Result Discipline.** Every claim needs a falsifiable test. Every result is ONE
  data point — map alternatives (incl. the deflationary reading) before promoting to a claim. Catalog
  MISSES with the same care as hits; a negative that sharpens the program (like the S82 level-hit result)
  is a real deliverable.
- **No tent-widening on outliers.** When something lands outside the pattern, find the specific reason —
  don't loosen the test or wave it off as transient.
- **Incremental validation.** Canary run (short) before any long/compute-heavy run; break long runs into
  chunks with stop gates.
- **git is the source of truth.** Commit + push working code/docs regularly. Large data stays LOCAL /
  gitignored (see Branch & data). Better, stronger, faster, cheaper.
- **No emojis / special symbols** in docs, commits, or anything pushed.

---

## Agent skills (addyosmani/agent-skills, pinned 0.6.8 — Greg, S94)

Installed as a PLUGIN via `.claude/settings.json` (`extraKnownMarketplaces` + `enabledPlugins`),
never vendored: 25 skills, 9 phase commands (`/spec` `/plan` `/build` `/test` `/constraints`
`/review` `/code-simplify` `/ship` `/webperf`), 4 review personas, 7 reference checklists, a
SessionStart hook. `using-agent-skills` is the router. Proven on Codex; Greg: "a world of difference."

- **PRECEDENCE: when a skill is invoked, the SKILL WINS any overlap with this file.** That is
  engineering process — commit sizing and trunk habits (`git-workflow-and-versioning`), TDD,
  review gates, ADRs, spec/plan artifacts. Follow the skill; do not argue it back down to the
  house habit.
- **The research rules are NOT overlaps and are untouched by that**, because no skill speaks to
  them: the leakage gate, per-cell/never-pool, per-trade-never-mean, the settle-window exclusion,
  provisional-until-live, weather = Greg's spec. And a skill asking for a quality bar, a fixture
  or a test is NEVER licence to synthesize market data — zero synthetic trading data still governs.
- Markets is **BROWNFIELD** on the adoption guide's own test (years old, uneven coverage,
  entrenched conventions, high blast radius) so Path B applies: read-and-protect skills first
  (`context-engineering`, `code-review-and-quality`, `debugging-and-error-recovery`,
  `doubt-driven-development`), characterization tests before touching untested code, and the
  full `/spec -> /ship` lifecycle on NEW work only.
- **One router only.** Do not stack a second skill framework (Superpowers, Pocock) as an active
  router — they collide on command names and routing. Borrow individual skills a la carte.

## Branch & data discipline (READ — recurring trap)

- **MARKETS IS CODE ONLY. DATA AND RESULTS GO TO `DavisAI1974/markets-data` (Greg, repeated 2026-11-16).**
  Every data file, table, workbook, CSV/parquet/gz/tar part, render, export, receipt bundle, research result,
  handoff evidence and task output is committed to `markets-data` (index: its `MARKET_DATA_INDEX.md`), never to
  this repo. Raw tick tape goes to S3. Markets holds code, workflows, skills and the short state docs only. It
  reached ~5.9 GB because `artifacts/` and `tasks/` were pushed here (Oct 22 - Nov 7) after Greg said to stop;
  GitHub now warns the repo is near its size quota. `artifacts/` and `tasks/` are gitignored: never `git add -f`
  them. If a script writes output under this repo, point it at a markets-data checkout or S3 instead.

- **The stale-tip trap:** the harness often cuts a fresh session branch from a stale old tip (the known
  bad one is **S70 `3c70ff5`**). ALWAYS run `git log --oneline -1` first. If the tip is old, you are NOT
  on the real work.
- **Canonical trunk = `claude/kalshi-s79-kickoff-ij8t9o`.** The GitHub Actions collectors auto-push data
  commits here, so it is the live rolling branch — develop and push here (pull/rebase first, the
  collectors commit too). Do not strand work on a fresh harness-assigned branch.
- **Durable data accrues on branches, code does not:** `data/kalshi-bins` (live bins + consensus),
  `data/pyth-ticks` (Pyth futures ticks), `data/*-book` / `data/*-bins` (crypto history). Fetch + gunzip
  the relevant branch at session start; VERIFY it actually accrued before trusting it.
- **Local/gitignored data stores:** `data/kalshi_hist_trades/`, `data/pyth_ticks/`, `data/kalshi/`,
  `data/level_hits_*.json`. Too big for git; re-pullable.
- **Workflows (kept, on the trunk):** `.github/workflows/kalshi_collectors_durable.yml` (6h),
  `pyth_collector_durable.yml` (6h). If a run sits `queued` and never executes, it is an account-level
  Actions issue (billing/minutes/runner cap), not the workflow. My token cannot click "Run workflow" —
  Greg dispatches manually.

---

## Where things live (see `KALSHI_TRADING.md` for the full index)

- **`research/kalshi/`** — all Kalshi code: collectors (`kalshi_collector.py`, `kalshi_history.py`,
  `pyth_collector.py`, `consensus_poll.py`), the lag thread (`futures_kalshi_lag.py`,
  `lag_exploit_backtest.py`), the level-hit thread (`level_hit_dataset.py`), release/scoring/weather
  (`release_book_signal.py`, `kalshi_score.py`, `kalshi_weather_forecast.py`), findings `*.md`.
- **`KALSHI_BUILD_SCOPE.md`** — the build scope / thesis.
- **`odcore/`** — the OD toolkit (below).
- **`.claude/agents/`** — the four role agents (scout, builder, reviewer, frankie-performance-auditor; see "Agent roles"
  at the top of the file). The three AWS agents (`aws-skills-guide`, `aws-infra-reviewer`, `aws-operator`) were retired on
  Greg's word of 2026-11-29 ("16 retire the 3"; AWS is not available) and stay in git's history.
- **`.claude/skills/`** — session rituals: `kalshi-session-start` (branch/data/accrual checks),
  `kalshi-backtest` (the mandatory evaluation discipline), `kalshi-roll` (Pyth front-month roll).
  GitHub house rules: `repo-conventions` (branches, commits, `[skip ci]`), `actions-operations` (workflow
  map + HOLD on dispatch), `pr-and-review` (PR body + review checklist), and `/actions-health`
  (`.claude/commands/`). These are copies of the skills in `plugins/davisai-github/` (the customized
  GitHub plugin, which only loads locally): edit both together.
- Shared: `news_ingest_rss.py`, `news_coupling_research.py`, `regime_classifier.py`.

---

## OD toolkit (live — we reach back into this; provenance in `CLAUDE_ARCHIVE_OD.md` on branch `archive/crypto`)

The operator tools built in the crypto era (S20–S37) that the Kalshi pipeline runs on, plus the pieces
we periodically pull back out. All portable numpy; validated per-cell.

- **`odcore/leakage.py`** — the MANDATORY pre-backtest leakage gate (catches look-ahead 40/40). Nothing
  gets backtested without passing it.
- **`odcore/leadlag.py`** — raw cross-covariance-over-lag lead-lag + time-slide null (the S19 "right
  tool"; what `futures_kalshi_lag.py` is built on).
- **`odcore/info_dipole.py`** — signed order-flow features + `divergence()`: the 2-factor
  DIVERGENCE (flow opposes price → ~65% reversal) + EXHAUSTION (imbalance collapsing toward 0.5 =
  leader weakening) read. The FILTER in the filter/timing split. Also provisional `cell_signal`/`DEPLOY`
  — **`DEPLOY_VALIDATED=False`, never trade the directional map** (S36 robustness: trend artifacts).
- **`odcore/incremental.py`** — `RollingFlow`, O(1)/tick bit-faithful incremental operator (1.7µs/tick)
  for hot-path use.
- **`odcore/fingerprint.py`** — per-cell fingerprint encoder (verbatim ports of the live micro-feature
  math + chunker recipe; flow features stacked per cell).
- **`odcore/dipole_predictor.py`** — the 128-dim centroid-projection algebraic dipole
  (`build_centroids`/`project`; H_a/H_b = projections on win/lose centroids — centroid-based, NOT bins).
- **`odcore/null_extract.py` / `coupling_scanner.py` / `symbolic.py` (PySR) / `validation.py` /
  `sizing.py` / `stacking.py` / `generators.py`** — coupling discriminator, tautology-killing
  circular-shift null, symbolic regression, walk-forward splits (the cost-charging promotion gate was
  removed 2026-11-16), OD-native sizing, stacking.
- **Crypto data history** (for reaching back): `data/*-bins`, `data/*-book`, `data/*-kraken-book`,
  `data/perp-history` branches — 5 coins × 3 venues 1s bins + L2 books. Collector workflows were
  deleted from the trunk end-S82 (runner hog); the code is recoverable via git history if collection
  ever needs to restart.

The research findings behind these tools are the next section — the dipole research stays LIVE here,
not just in the archive.

---

## Dipole research (standing — the findings, kept live)

The information dipole (davisai.ai/dipole) is our directional/flow tool; Greg: the trend-following /
flow read may be one of our biggest edges, usable across the WHOLE platform — which is why this stays
in the live doc. Full detail: `S36_NETCOST_BACKTEST_FINDINGS.md`, `SESSION_HANDOFF_2026-06-22_S36.md` /
`_S36b` / `_S37`, and `CLAUDE_ARCHIVE_OD.md`, all on branch `archive/crypto`.

- **The core read (S36, 2 factors, stack monotonically):** markets are follow-the-leader (a trend = a
  flow) until the leader exhausts → new leader, usually opposite; the edge is detecting the changeover.
  (1) **DIVERGENCE** — `aligned_flow = imb_level × sign(price_drift)`; strong divergence →
  ~65% reversal, temporally stable, consistent 6/7 cells. (2) **EXHAUSTION** — the dipole COLLAPSING
  toward 0.5 (leader weakening; the MOVE toward balance, NOT the discrete crossing, which is a coin
  flip). Combined: oppose+exhaust 64% reversal > oppose+strengthen 58% > with-trend+exhaust 52% >
  with-trend+strengthen 49% (healthiest trend).
- **The cut-off figure the crypto divergence read once carried is DELETED, every mention (Greg, 2026-11-29: "It should have never been in this"; "It's bad data").** It is not to be written again: not from the archive branch, an old handoff, a claim or memory. No cut-off on the flow line is used or sought for natural gas; how long a run lasts is read from all the data depth at the tick.
- **Discipline (load-bearing):** the signed flow is NOT a direct direction predictor — apparent
  directional lifts were trend/base-rate artifacts (Simpson's on a trending window) and died under
  window/forward sweep + temporal OOS + detrended targets. `DEPLOY_VALIDATED=False`; never trade the
  directional `cell_signal` map. The DIVERGENCE/FLIP read is the robust edge; static `imb_level` is
  the detector (differential flows are not).
- **The architecture split:** DIPOLE = the FILTER (which turns are real) + fine-resolution
  PRICE-REVERSAL = the TIMING (1-sec enters ~5–6bps off the true turn vs ~9–11 at 1-min).
- **The centroid-dipole lineage (S33–S35):** the real markets dipole is CENTROID-based, not bins —
  H_a/H_b = projections of a trade's 128-dim OD `operator_coefficients` on win/lose centroids; per-cell
  exact coeffs + the distinctive-fingerprint program (`bucket-distinctiveness-is-the-goal`: predict
  winners by their per-cell fingerprint, never by class-separation statistics).
- **Standing meta-rules:** tools are COMPLEMENTARY, not competing — evaluate by STACKING, never
  head-to-head ("even a 5% net edge is huge"). Per-cell always. On Kalshi today the dipole exhaustion
  read is live inside `release_book_signal.py` (direction = book-imbalance sign, magnitude/fade =
  imbalance + dipole exhaustion) and the level-hit context features.

---

## Current state & priorities

Detail is in the latest handoff + kickoff — this is the pointer, not the record.

Recent arc (compressed; full detail in each `SESSION_HANDOFF_*.md`):
- **S93** — the coach agent moved INTO AWS (Greg: the agent must live in his AWS, on the box, not a Claude
  Routine). Cleared the whole access chain (the `Claude` IAM user now has S3+EC2+SSM-full+Bedrock-full + inline
  PassRole; no permissions boundary) and stood the box up as the agent host: instance profile `Ssm` attached ->
  **box `i-08cee...` Online in SSM** (drive via `scratchpad/ssm_run.py`); **Bedrock LIVE in `us-east-1`** (model
  access is per-region — us-east-2 404s; boto3 converse OK for opus-4-1/4-5/4-6 + haiku-4-5); **Node 20 + Claude
  Code 2.1.197 installed on the box**, `/etc/markets/coach.env` wired (Bedrock=us-east-1, S3=us-east-2). ONE SNAG:
  Claude Code 2.1.197's model preflight rejects the Bedrock Opus IDs (boto3 invokes them fine) -> LLM not yet
  invoking. Per Greg, **OpenAI is now an accepted alternative agent backend** (loop is provider-agnostic). Brain
  did NOT advance (s92.1); no group scored/merged. Detail: `SESSION_HANDOFF_2026-07-14_S93.md`,
  `deploy/aws/COACH_AGENT_SETUP_S93.md`, `KICKOFF_2026-07-15_S94.md`.
- **S92** — NG intraday FORECASTER + DIRECTION cracked + the coach BRAIN. Built the full-toolbox per-leg
  characterizer (`month_characterize`: exhaustion suite + dipole + turning-point fingerprint + surprise/curve)
  and ran per-event (NO-pooling) learn/blind/hunt passes on 12 warm-season NG days. (1) **NG DIRECTION callable**
  — `dip_imb_level` order-flow imbalance sorts a leg's side 7%/93%, OOS-validated 100% strong-flow (34/34, 3
  unseen days); a nowcast for the Kalshi lag. (2) **Magnitude staircase** ($350->0.92, $500->1.00) + grind-vs-
  spike; book/dipole/exhaustion NOISE for SHAPE (magnitude confounds). (3) **Turning point = far-side liquidity
  RECRUITMENT, not consumption.** (4) **Coach BRAIN** `knowledge/ng_brain.json` + the self-growing loop (load ->
  forecast blind -> merge -> refine -> converge -> the agent becomes the COACH calling plays). (5) Year-box
  every-Monday-corrupt bug (Tue->Tue weeks + `_flush` 'wb' clobber) root-caused + FIXED ('ab') + DOW-naming + NG
  Mondays re-downloaded clean; box at ~Oct. (6) NYMEX-forward workflow git->S3 + NWS-hourly RT collector (need
  Greg's 3 GH secrets). Detail: `SESSION_HANDOFF_2026-07-14_S92.md`, `KICKOFF_2026-07-15_S93.md`.
- **S91** — YEAR-PULL REBUILT on a durable observable box + GOLD/SILVER depth-add VALIDATED. (1) The S90 box had
  failed (S3 year = corrupt July stubs, blind box); rebuilt: `pull_year --weekly` (per-week Databento jobs +
  marker-resume) + stub-aware resume-skip, on box `i-08cee7171c0a76a04` (200GB) streaming its log to S3 (v1 died
  on an awscli dependency; v2 boto3-only booted clean). (2) Gold/silver LAG confirmed on free Pyth XAU/XAG
  (gold 37/60, silver 26/54 sig, futures-lead, same as WTI/NG; cross-strike is NG-only) — collectors + XAU/XAG
  Pyth feeds wired, HH NGDQ6 feed confirmed correct. (3) Agents: NYMEX-products + Kalshi-ranking (KXGOLDD #1).
  Execution deferred to last (paper-trade Kalshi demo first). Open S92: verify the year landed clean, rotate
  keys, migrate data git→S3, validate the lag at size (gross). Detail: `SESSION_HANDOFF_2026-07-14_S91.md`.
- **S90** — EVERYTHING TO AWS + a critical data-integrity fix. (1) Verifying the first S3 month exposed an
  80% loss: `batch_pull`'s flush gzipped each day BEFORE it was complete, so a later file's boundary rows
  overwrote it (only Fridays/last-day survived) — FIXED (hold latest-2 days unflushed; validated 32.8M/32.8M
  CL-July rows recovered). (2) `pull_year --reuse-done-jobs` + `redecode_job` rebuild corrupt months from
  already-paid Databento jobs FREE. (3) Durable **EC2 box** `i-0017dc36072eaa6c8` (needed EC2FullAccess on
  the `Claude` IAM user; no managed Lightsail-full policy exists) self-configures from S3 + runs the
  recovery+resume. (4) ALL bento data moved git→S3 (`nymex_tape/`+`nymex_mbp10/`); git holds NO bento now.
  (5) S3 tape reader `event_move_baseline.load_cont_day(source="s3")` + raw normalizer (JOB 2 core, wired
  into `month_characterize --source s3`). (6) RAW HOURLY weather ingestion `nws_temp_feed --ingest-hourly`
  → `weather/nws_hourly/` (every field/ob, no roll-up; the daily degree-day store was the same reduction
  mistake). (7) Weather interface spec + trade-distribution math + AWS deploy kit + the daily-cadence trigger
  note. NG dipole quick canary = static-divergence NULL (test exhaustion next). Secrets to ROTATE (Q5).
  Detail: `SESSION_HANDOFF_2026-07-13_S90.md`.
- **S89** — BUILT the durable RAW ingestion + moved the tick corpus to AWS S3. Zero-filter MBP-10 writer
  (removed the last silent row-drop; verified 76 fields/row, all 10 levels). `pull_year_mbp10.py`:
  month-at-a-time batch, gzip-each-day-as-it-lands (`batch_pull(flush_dir=)` bounds local to 1 day),
  `--worktree`/`--scratch`, and **`--dest s3://…` or git**. One-day proof (CL 2026-05-14 = 975k msgs,
  1.3 GB→61 MB gz). Now pulling the full-raw year (CL+NG, 2025-07..2026-07) to bucket
  `bento-568968024170-us-east-2-an` (us-east-2, prefix `nymex/`); split container Jan-Jun 2026 / Greg's
  box Jul-Dec 2025, resumable via bucket list. AWS+Databento keys are session-pasted SECRETS; corpus is
  on S3 now, not git. NEXT = finish/verify + rework scoring to read the raw S3 tape. Detail:
  `SESSION_HANDOFF_2026-07-13_S89.md`, `research/kalshi/AWS_INGEST_SETUP_S89.md`.
- **S83** — meta session: CLAUDE.md audit/split (this lean doc + `CLAUDE_ARCHIVE_OD.md`, dipole
  research + OD toolkit kept live); the three ritual skills (`kalshi-session-start`, `kalshi-backtest`,
  `kalshi-roll`). No research ran; `data/pyth-ticks` still absent at close.
- **S84** — Data reckoning + weather. NYMEX-canary principle set. Found Pyth has NO natgas (bogus `NGDQ6`
  id) → Databento = primary historical (true-tick CL+NG, `databento_backfill.py`). KXNATGASD = daily
  NG-futures market; KXPOWERKWH = monthly macro stat. Weather per-day fingerprint. Killed respawning
  crypto collectors. Detail: `SESSION_HANDOFF_2026-07-15_S84.md`.
- **S86** — Produced the **event-state MODEL** (`EVENT_STATE_DESIGN_S86.md`, Greg's driver model — see
  one-line state) + three leakage-gated builds on the 24 MBP-10 windows (~$0.42), all provisional/n=12/
  Apr-Jul/logged-without-mechanism: (1) MBP-10 depth run-length (push-book one-sidedness vs run length NG
  −0.17 / CL +0.52); (2) EIA seasonal-proxy surprise split (`eia_surprise.py`, 12/12; opposite-signed
  surprise/move NG vs CL); (3) pre-release VOLUME primed/coiled detector (`pre_release_volume`; NG quieter
  pre-release → bigger move, consistent across cells — first build off the model, no external feeds).
  Eyeball-validated (06-17 CL big move = the 2026 Hormuz crisis). NEXT = P3 lag join (needs a Kalshi
  historical pull; gates the $130 full-year MBP-10). Detail: `SESSION_HANDOFF_2026-07-13_S86.md`,
  `DEPTH_RUNLENGTH_FINDINGS_S86.md`, `EVENT_SURPRISE_FINDINGS_S86.md`, `PREVOL_FINDINGS_S86.md`.
- **S85** — Databento LIVE (key set, `pip install databento` 0.81). `event_move_baseline.py` BUILT + run
  on 12 NG + 12 CL real release windows (leakage PASS, `definition`-schema $10/tick): per-contract
  HOLD-TIME map (NG 60s=66% of move front-loaded; CL slower, 60s=27%, longer hold gets the rest — both
  kept). Futures move = the ceiling; lag join next. `databento_backfill.py`
  hardened (defs mode + point-in-time tick store, volume roll `.v.0`, retry/backoff). Schema decision =
  MBP-10 (depth, ~$130/yr both, ~$5 over credit; MBO off). Tape persisted on `data/nymex-ticks`
  (session-start restores it). Detail: `SESSION_HANDOFF_2026-07-12_S85.md`, `EVENT_MOVE_FINDINGS_S85.md`.
- **S88** — RAW-INGESTION correction (Greg, load-bearing): historical data is RAW, keep ALL the info; gates
  ONLY on the trade side. Rewrote the MBP-10 writer to keep everything (every message + all 10 levels, zero
  reduction). Built the data feeds `nws_temp_feed.py` (NWS gas-weighted HDD/CDD+precip) + `forward_curve.py`
  (backwardation/contango). Forecaster scoring scaffolding built (`month_characterize`, `bucket_continuation`,
  coin-style `forecaster_month_pass.workflow.js` — ran end-to-end, fixed a date-format leakage bug) but it
  pre-processes on the ingest side → must be reworked to read the RAW tape. NEXT = the durable raw-ingestion
  workflow. Detail: `SESSION_HANDOFF_2026-07-13_S88.md`, `KICKOFF_2026-07-14_S89.md`.
- **S87** — BUILT P3: `lag_join.py` lag-join engine (release + `--intraday`), NYMEX-driven entry/hold/exit,
  trend-hold dollar trailing stop (its fee, slippage and maker/taker terms were removed 2026-11-16; it now
  reports gross moves only). PROVISIONAL, tiny-n. Designed the intraday
  PATH FORECASTER as a stacked hold-length signal (`FORECAST_AGENT_DESIGN_S87.md` Greg's spec +
  `PATH_FORECAST_RESEARCH_S87.md` cited methods). Databento pull infra (`batch_pull`, `pull_year_mbp10.py`);
  1-yr continuous MBP-10 pull = pay-once to `data/nymex-ticks:nymex_cont/` = the forecaster's analog library
  (2-yr to S3 at go-live). Detail: `SESSION_HANDOFF_2026-07-13_S87.md`.

---

## Archive pointer

The full OD / info-dipole crypto research (S20–S37) and the earlier Information-Layer / four-forces /
gravity-time physics research (S3–S25, the INFO-0xx ledger, capability demos) live VERBATIM in
`CLAUDE_ARCHIVE_OD.md`, which is on branch **`archive/crypto`**. Consult it only if a question reaches back
into the OD toolkit's provenance.

**Crypto files live on branch `archive/crypto` (Greg, 2026-11-16).** That branch is a full snapshot of the
trunk at `676322d`. The crypto-only files were then removed from the trunk and the research branch: the
exchange collectors, the crypto research scripts and their result files, `backend/`, `frontend/`,
`discord_bot/`, `fingerprint_dataset/`, `vendored_build_kit/`, the crypto-era documents and the S20 to S38
kickoffs and handoffs. Kept on the trunk because live code uses them or Greg said so: `odcore/` whole (with
`tests/` and `scripts/`), `research/shape_s71/early_signal.py`, and the news pipeline with
`regime_classifier.py`, `phase1_5_evaluator.py` and `markets_adapter.py`. New crypto work, if any, goes on
that branch, not the trunk.

---

## Keeping this file lean (session-note workflow)

This file stays SHORT and CURRENT. Per session: write full detail to a `SESSION_HANDOFF_*.md`, update the
one-line state + header date/session at the top, fold only the new headline into the "Recent arc" list
(drop the oldest if it grows past ~6 entries), keep `KALSHI_TRADING.md` current, commit + push. Do NOT
paste session detail into this file — that is what the handoffs are for. The failure mode this structure
prevents: a bloated master a cheaper model silently half-ignores.
