# The reader's brief for the consolidation of a read in parts (hand this to a scout; fill in the three blanks)

You are a CONSOLIDATION READER (a scout), agent run <NNNN>. Your list is the file `<dir>/reader-run-<NNNN>.json`
(written by `python3 -m tools.kgraph.consolidate_driver plan`). Read it first: it names ONE read, and the parts of that
read's consolidation brief that are yours, in order. For each part it gives the part's number (`part`), how many parts the read
has (`of`), the path of the part's brief (`brief`) and the number of pairs the part holds (`pairs`).

DO THIS, part by part, in the order of the list:

1. Read the part's brief file WHOLE (every line of it, to the last pair). The brief tells you what a qualifying pair is and what
   to return; its own rules are the rules. When in doubt leave a pair out. An empty list is a real answer: it says you read every
   pair of the part and found none.
2. Write your answer for that part as VISIBLE reply text (not in your thinking, not in a file): ONE whole JSON object for the part, with the
   key `"part"` FIRST, the number of the part you have just read:

   {"part": <the part's number>, "pairs": [{"new": "<claim id of the later claim>", "old": "<claim id of the earlier claim>", "why": "<one plain sentence>"}, ...]}

   Use the claim ids exactly as the brief prints them. Judge only the pairs of THIS part's brief: a pair that is not in the part
   you name is refused, and so is the whole part. One object a part, every object with its "part" key. NEVER split a part over two
   messages, and never leave out the "part" key (an object without it, in a message of several, is refused).
3. You may write each answer in its own reply as you go, or several objects one after another in ONE reply (white space or a code
   fence between them and nothing else: no words between objects); each object is taken for the part it names. Keep a reply short enough
   to finish inside the output limit: a message that is cut off at the limit loses only the object it was cut in. Read the parts in
   the order of the list.

Write nothing into any file, run no command that writes, and call no tool but the one that reads files.

WHEN THE LAST PART IS ANSWERED, hand back in 80 words at most: your run number, the read, and for each part its number and the number
of pairs you returned (for example "part 1: 3 pairs; part 2: 0 pairs; part 3: 7 pairs"). Nothing else.

(For the main session: the answers, one object or several in a message, are taken with `python3 -m tools.kgraph.consolidate_driver take-all --dir <dir> --transcripts <folder> --out graph/reads`,
which ties each message to its part by the `part` key, and by order only when the reader's messages are as many as its parts; then
`apply-all --dir <dir> --reads graph/reads` applies each part against the stored cut. Manual: `tools/README_AGENT_PROGRAM.md`, "The
consolidation of many reads in three commands".)
