This decider is a record and is not run in any trial or loop (Greg, 2026-11-29); its checks still run it on kept packets. The one condition that rested on a crypto cut-off figure is deleted with that figure, on his word.

# decider_v1: what it skips and what it takes

It takes every opening signal, except in three cases where it skips and says why. If the packet gives no ground,
the answer is take, "no ground in the packet to skip; the rule's own signal stands", which is how the platform
runs today. It never raises: a packet it cannot read gets the same take with the reason said. It decides take or
skip only; the hold and the exit (give back 20% of the highest open profit) are not its business. Nothing here
has been tried on the tape, and nothing is claimed about it being good.

## The three skips

1. **Suspended additions** (`[suspended-additions]`). Skip when an earlier row of this run is a CX13 or CX14
   "suspend additions" on the same side as the signal and that warning is still standing (the newest row of that
   trade is still the suspension; a release, an "unresolved" end or a close ends it). Rests on CX13: "Suspend
   additions to the upward position", released "if the bid first rises above q's bid or exhaustion becomes
   nonnegative"; CX14 the same downward.
2. **Same run again** (`[same-run]`). Skip when the same rule already opened a trade on the same run of the same
   quote (the signal's own journaled `run` and `quote`). Rests on CL16: "The same run of the quote never opens a
   second trade", and the "OPENS AGAIN: at the next run's start" lines of CL03 and CL09.
3. **Crossed quote** (`[crossed-quote]`). Skip when the best offer is at or below the best bid at the signal.
   Rests on CL06: "Not while the best offer is at or below the best bid".

## Inferences (for Greg)

- 1: applying a CX13/CX14 warning to an opening signal of any rule on that side. The texts name the position
  they warn on, not other rules.
- 3: applying CL06's sentence to every rule. Only CL06's text says it.

## What it cannot know

It sees no future and not the book: only what the packet carries. It was written with these trade days already
studied, as the rule texts were. The newest dipole event may be old. It cannot see the signal's lateness:
see below.

## What I left out, and why

- **Lateness** ("we're always late"). The packet's signal row carries `received` but not the exchange time of
  the message, so lateness cannot be read from it (finding for the packet's builder: `exchange` is in the
  journal row but not in ROW_FIELDS).
- **Spread / hit when retreating, lift when rising** (Greg). Reading it would skip every rule built to enter
  against a step (CL02, CL09, CL11, CL12, CL14), which are the rule texts as written; no number or text says
  how far back to look.
- **Hold time.** Not the decider's.
- **Skipping on what other rules did at the same instant** (many rules fire together on the same quote). No
  source says a crowd is a ground.
- **Exhaustion collapse** (flow moving toward balance). The packet does carry two readings per dipole event
  (20 seconds before and after its birth second), so a comparison without a number is possible; I did not write
  it because the research states the collapse on a line over time, and these two readings are a second apart
  while the newest event can be minutes old. It is a candidate for the next version.
- **Any use of trades closed earlier** (their fill prices are in the packet). Using them would be reading
  outcomes, with no rule text or claim behind a threshold.
