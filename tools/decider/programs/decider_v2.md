# decider_v2: what it skips and what it takes

PROPOSED, NOT YET READ BY THE REVIEWER. One rule (Greg, 2026-11-29: "If we don't have a good signal we should skip",
then "Do what is best"): the rule's own signal is the ground to take. It skips, and says what, when something in the
packet speaks against the signal (seven cases). It skips when the packet does not hold what it needs to read at the
signal's tick (no signal line, no state at the tick, a state whose own time is not the signal's tick, a signal with no buy or
sell side, a packet it cannot read), saying what was missing: it cannot read,
so it does not trade. With the state there and nothing against, the signal stands and the answer is take. It never
raises. It decides take or skip only; the hold and the exit are not its business. Nothing here has been tried on the tape, nothing is claimed about it being good,
and nothing compares it with decider_v1.

NO CRYPTO NUMBER IS A THRESHOLD. The research's figure for a strong divergence and its reversal share were measured on
crypto markets, and Markets CLAUDE.md line 227 says "The crypto work gives the FORMULAS and nothing else". Conditions 4,
5, 6 and 7 read a sign or a direction of move, and every number in the program's code is 0 or 1 (a check holds that). No
number is invented.

It reads, from the packet at the signal's own tick, the lines `state:exhaustion` (the 20-second line), `state:before`
(`exhaustion_before`) and `state:book:bid:1`, `state:book:ask:1` (when a level is cut from the text it reads the same
level from `packet["state"]`; the dipole and exhaustion values from `packet["flow_lines"]`). Each answer's `rests_on` names the ids of the
lines it read and only those that are in the packet; a value read from a field of the packet instead of a line is named in the answer's
`why` by its field (the door takes ids of lines only). It also reads `state:dipole` (the 60-second line), for condition 7.
A state counts only at the signal's tick: every `state:` line's `known_at_ns` and the packet state's `known_at_tape_ns` must be the
signal line's `known_at_ns`; one that is not, or that holds no time, is the cannot-read skip.

## The seven skips

Conditions 1 to 3 are decider_v1's three conditions that use no crypto figure, carried as v1 reads them (a program is
run with no Markets code on its path, so v1 cannot be imported; its grounds are its own page and claims). They are
not new claims here.

1. **Suspended additions** (`[suspended-additions]`), as v1's page, item 1 (CX13, CX14).
2. **Same run again** (`[same-run]`), as v1's page, item 2 (CL16).
3. **Crossed quote** (`[crossed-quote]`), as v1's page, item 3 (CL06).
4. **Divergence at the tick** (`[divergence-at-tick]`). For CL01, CL03, CL06, CL10, CL13, CL15 and CL16, skip when the
   20-second line AT THE SIGNAL'S OWN TICK (`state:exhaustion`, width 20, value not empty) is on the other side of
   zero from the trade (a buy with a value below zero, a sell with a value above zero). Rests on CLAUDE.md line 391:
   "DIVERGENCE -- `aligned_flow = imb_level x sign(price_drift)`", line 389-390: "markets are follow-the-leader (a
   trend = a flow) until the leader exhausts -> new leader, usually opposite", and the rules' SIDE lines (the same
   grounds as v1's condition 4, with CL10 added: its SIDE line reads "(With the price.)"). It replaces v1's reading of the flow carried on an older dipole event.
5. **The leader weakening** (`[leader-weakening]`). For the same rules, skip when the 20-second line is on the trade's
   own side of zero, has moved toward zero since its earlier read (`state:before`, `exhaustion_before`: the line just
   before this tick's trade), and has not crossed zero. The earlier read counts only if it is of the 20-second line (every
   width the packet gives for the exhaustion flow says 20 seconds) and its time is not later than the signal's tick; one that is
   not is treated as no earlier read. Rests on CLAUDE.md lines 392-394: "EXHAUSTION -- the dipole
   COLLAPSING toward 0.5 (leader weakening; the MOVE toward balance, NOT the discrete crossing, which is a coin flip)".
   A line that has crossed is condition 4's.
6. **The book leans against the trade** (`[book-against]`). For the same rules, skip a buy when the size resting at
   the first level of the offer is greater than at the first level of the bid, and a sell when the bid's is greater
   than the offer's (strictly; equal or a missing level is no ground). Rests on CLAUDE.md line 241: "book imbalance +
   flow + exhaustion = direction + magnitude". This is the weakest-grounded condition: the sentence names no level, no
   netting and no entry rule (inferences 6a and 6b).
7. **The 60-second dipole line stands against the trade** (`[dipole-against]`). For the same rules, skip a buy when
   the 60-second line at the tick (`state:dipole`, width 60, value not empty) is below zero and a sell when it is
   above zero (strictly; zero or empty is no ground). CL10 is not read here: its trigger is the dipole on the other side. Rests on CL11's text (platform rules, `CL11.json`, BEHIND IT):
   "runs with the dipole against them took a second step" (the rest of its sentence, "somewhat less often in twelve
   of sixteen cells", is not carried), and on CX01 and CX02, whose entries need the dipole line on the trade's
   own side: "Both stay positive, the print and the bid rise" (CX01, buy), "Both stay negative" (CX02, sell).
   `dipole_before` is not read: no quoted sentence speaks of it for an entry of these rules (CL07 and CL08 speak of
   it for the exhaustion hump's birth).

## Inferences (for Greg)

- 4a: that the 20-second exhaustion line at the tick is the flow the divergence formula means (CLAUDE.md does not
  say which of its lines `imb_level` is; the page of v1 carried the 20-second flow too, and its challenge raised it).
- 4b: that any aligned flow below zero stands for the research's "strong" (the number is not carried, so the skip
  fires on any negative value, which is a wider set than the research's).
- 4c: that the seven rules are the "with the move" rules for conditions 4, 5 and 6 (v1's list with CL10 added, whose own SIDE
  line says "(With the price.)"; CL05, CL07, CL08 read the lines themselves and are left out). Condition 7 reads six of them, not CL10,
  whose own trigger is "the dipole line stands on the OTHER side".
- 5a: that "toward 0.5" on the research's scale is "toward 0" on ours (both lines are bought minus sold over bought plus
  sold, between -1 and 1), and that the line's value just before this tick's trade is the earlier read of a "move".
- 5b: that a with-the-move entry on a weakening leader is a ground to skip (the research gives a reversal share for
  "with-trend+exhaust", in numbers that are crypto's and are not carried).
- 6a: that the imbalance the sentence names is the first level's size of one side against the other.
- 6b: that its direction is a ground to set aside a with-the-move trade the other way (the sentence says "direction").
- 7a: that the 60-second line at the tick (`state:dipole`) is the "dipole line" the rule texts name (CL10 reads it as
  `dipole_60s`; CLAUDE.md line 201 says the DIPOLE line is the figure over the last 60 seconds).
- 7b: that CL11's sentence, about a run at its first step, carries to the entry of the six rules, and CX01/CX02 to rules
  that are not theirs (their entries are their own rules).
- 7c: that a sign is enough (the sentence counts cells; no figure is carried), so the skip fires on any value against
  the trade.
- 8: that the rule's own signal is the ground to take; that a packet which does not hold what is needed to read at the
  signal's tick (no signal line, no state at the tick, a state whose time is not the tick, no buy or sell side) gives skip with what was missing; and that with the state there
  and nothing against, the answer is take (Greg's word of 2026-11-29 and the main session's choice on it).

## What it cannot know

It sees no future and only the packet's data at the tick. It was written with these trade days already studied, as the
rule texts were. A line value can rest on one trade (the 20-second window can be nearly empty). It cannot know whether
the 20-second line is the research's `imb_level`. Natural gas has no measured threshold here for any of the six.

## What I left out, and why

- **`dipole_before` and CL07/CL08's dipole-at-a-hump read.** Their texts are about an exhaustion hump's birth, not
  about an entry made by a quote's run.
- **CL10 in condition 7, and CL11 itself.** CL10 enters with the price while the dipole is on the other side by design.
- **A skip on a strong divergence by a number** (the research's figure) and **its reversal share**: crypto numbers.
- **`exhaustion_prior_read`** (the platform's `claude_rules.py` reads its sign): no quoted ground for it here.
- **Deeper levels, or the sum of the book.** The sentence names none; any choice would be an invented cut.
- **A mirror for entries against the move.** Nothing quoted gives its sign.
- **Lateness, hold time, trades closed earlier**: as v1's page leaves them out.
- **v1's condition 4 on a packet with no state.** It carries the crypto figure; v2 skips there (it cannot read the state at the tick),
  with what was missing said. This is the one place a no-state packet is not answered as v1 answers it: v1 takes.
