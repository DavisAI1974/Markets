"""The claims of the test trade day, kept out of a session's text (Greg, 2026-12-25).

EVERY CLAIM THAT CARRIES A FIGURE OF TRADE DAY 2023-10-18, THE TEST, IS KEPT OUT of the text built from the graph; it stays in the graph, addressable by its
id. It is MARKED: one MEMBER_OF link from the claim to the one research file's document node (`ALL_RESEARCH_IN_ONE_PLACE.md`, the Source node), with the
reason in words. `grounding` still follows a marked claim to its file and line; the text does not write it as a line and says at its foot how many it left out
of each document. The other places
that print a claim's words to a session or an agent ask the mark too and name a marked claim by its id: the synthesis of events, the lists of registered claims, of
open conflicts and of falsifiers not checked, the evaluator's brief and the tie list, the name candidates, the quotes found in several places, the refuter,
`defend`'s briefs, `show` and `undefended`, and the refusals of a check and of a disposition; `decider/falsifier_checks` writes no check lines for a marked claim
(they would carry its words) and names it. `grounding text` does not search a marked claim at all; `grounding claim` and `node` give a claim asked for by its id.
The check file's list holds every place in the tools that reads a claim's words or hands on a node whole, with why one that does not ask need not. Nothing else reads the mark: no piece, rule, option or finding is taken away from what a decider is offered. NO RESULT MARK IS WRITTEN: no
rule on digits decides that a claim's result is held in the one file; a research result stays in a text as well as in the one file.

WHICH CLAIMS, asked of EVERY claim of the graph, whoever said it (his words too) and whatever its kind:
  A ROW OF A MARKDOWN TABLE UNDER A HEAD LINE THAT NAMES THE DAY IS KEPT OUT WITH OR WITHOUT A FIGURE (a row can state a reading in words). Else:
  (1) IT NAMES THE DAY: in its text or quote, in any written form ("2023-10-18", "Oct 18", "10-18", "the 18th", a list of trade days that holds the 18th), or
      it is a row of a markdown table whose head line names it (the head read in its source at its `source_commit`; a claim whose source cannot be read here is
      asked by its own words only, and how many, is said);
  (2) AND IT HOLDS A FIGURE. A figure is a run of digits left in its text and quote (one digit too; a number with commas or decimals, or a time of day, counted
      once) after these are taken out: the day's own written forms and lists of trade days (days in the calendar's order; a number that steps back, or says what it
      counts, is a figure); dates and timestamps' dates; the years 2023 and 2026; the day
      ordinals 2nd, 3rd, 16th, 17th, 18th, and "on the <n>th"; the trade day's boundaries (5 pm, 6 pm, 17:00, 18:00); the number of a run of an agent or a run
      record ("run 995", "builder 1008", "auditor 998"), of a ticket or a session, of a line, table or item ("lines 240 to 421", "L123", "file.md:12": one number or one range
      after the word; what follows a colon or a comma is a figure); the standing stretch and count of days ("30 minutes", "the 30", "all 4 days"); commit
      and claim ids (7 or more hex digits with a letter and a digit); names that hold digits (CL07, D-01, names that mix letters and digits). A number written
      in words is not a figure.
  AND A LIST BY ID (`LISTED`), each with its reason: claims that state a reading or a count of the day in words, and claims that give four figures in the order of the
  four trade days, whether or not they name the day; and claims that give a total, a range or a bound over the four trade days, which holds the day's.
  A claim that names the day, holds no figure and is no row under such a head stays in a text; so does every claim that does not name it.

  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] mark [--list FOLDER]
      refuses until the one file has been read into the graph at its current commit (a mark is a link to that file's node); makes the marks; prints how many it
      marked for each document; writes the list (one JSON line each: every claim kept out and every claim that names the day and stays, each with why) to
      FOLDER/research-home-marks-<n>.jsonl. Run again it writes no link again; a new list only where a line of it differs.
  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] list     what would be marked and what stays; writes nothing
  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] test-day     the claims that name the test trade day and stay in a text, one line each
      with no word or figure of theirs, then the counts; writes nothing
  python3 -m tools.kgraph.research_home [--data D] [--graph-dir G] withdraw     takes back every standing mark that is no longer due (its line is kept, marked
      withdrawn); `mark` and `list` print how many there are
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from . import schema
from .extract import git_text, repo_dirs, source_node
from .sources import code_stamp, link
from .store import GraphStore

WORK = "tasks/family-research-20261022/research-union-current"
HOME = f"{WORK}/ALL_RESEARCH_IN_ONE_PLACE.md"
RULE = "trade day 2023-10-18, the test: kept out of a session's text (Greg, 2026-12-25: only these claims are marked, no result mark is written)"
KEPT_IN = "ALL_RESEARCH_IN_ONE_PLACE.md"
KEPT_OUT = "kept out of a session's text; reachable by its id"      # what every other printer of claim words says in their place

# trade day 2023-10-18, the test, in the forms it is written in (with its list forms: "Oct 2, 3, 17 and 18", "2023-10-02, -03, -17, -18")
TEST_DAY = re.compile(r"2023-10-18|20231018|\bOct(?:ober)?\.?[ -]*18(?:th)?\b|\b18[ -]+Oct(?:ober)?\b|(?<![\d-])10-18(?![\d-])|(?<![\d/])10/18(?![\d/])|\bthe 18th\b"
                      r"|(?:\bOct(?:ober)?\.? +|\b2023-10-)\d\d?(?:\s*(?:,|/|and|&)\s*(?:and )?(?:-|10-)?\d\d?)*\s*(?:,|/|and|&)\s*(?:and )?(?:-|10-)?18(?:th)?\b(?!:\d)", re.I)      # the list form only: "2023-10-02, 18:30" is a day and a clock time
TEST_DAY_WHY = ("it names trade day 2023-10-18, the test, and may carry a figure of it; such a figure is not copied into the one file and stays unseen until Greg "
                "says; reachable by its id")
_MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)"
_DAY_HEAD = r"(?:\b2023-10-|\bOct(?:ober)?\.? +|(?<![\d-])10-)"
_DAY_SEP = r"\s*(?:, and|,|/|and|&)\s*(?:and )?"
_DAY_MONTH = r"(?:2023-10-|Oct(?:ober)?\.? +|10-|-)"
_COUNTED_THING = r"(?! *(?:trades?|ticks?|lines?|times|of|steps?|claims?)\b)"


def _day_after(rest: tuple[str, ...]) -> str:
    """The pattern for what may follow one trade day in a list of them: any later one, once, in the calendar's order. A day written with its month may also follow a
    table's "|"; a bare number may not (a table's next cell is its own figure), nor may one that says what it counts."""
    out = ""
    for i, day in reversed(list(enumerate(rest))):
        written = rf"(?:\s*\|\s*{_DAY_MONTH}{day}|{_DAY_SEP}(?:{_DAY_MONTH}{day}|{day}{_COUNTED_THING}))(?![\d,.]\d|\d)"
        out = rf"(?:{written}{_day_after(rest[i + 1:])}|{out})" if out else rf"(?:{written}{_day_after(rest[i + 1:])})?"
    return out


_DAYS = ("0?2", "0?3", "16", "17", "18")
# trade days written together, the first with its month: all dates, none a figure; then the test day's own single forms
_DAY_LIST = re.compile(_DAY_HEAD + "(?:" + "|".join(rf"{day}(?!\d){_day_after(_DAYS[i + 1:])}" for i, day in enumerate(_DAYS)) + ")", re.I)
_TEST_DAY_ONE = re.compile(r"2023-10-18|20231018|\bOct(?:ober)?\.?[ -]*18(?:th)?\b|\b18[ -]+Oct(?:ober)?\b|(?<![\d-])10-18(?![\d-])|(?<![\d/])10/18(?![\d/])|\bthe 18th\b", re.I)
# what is taken out of a claim's words before its figures are looked for (each of these is no figure of a trade day)
_NOT_A_FIGURE = (
    ("date", re.compile(rf"\b\d{{4}}-\d{{2}}-\d{{2}}(?:T[\d:.]+Z?)?(?:\s*(?:,|/|and)\s*-\d{{2}}(?!\d))*|\b20\d{{6}}\b|\b{_MONTHS}\b\.? +\d{{1,2}}\b(?!:)"
                        rf"|\b\d{{1,2}} +{_MONTHS}\b|(?<![\d-])10-(?:02|03|16|17|18)(?![\d-])")),
    ("year", re.compile(r"(?<![\d,.$])20(?:23|26)(?![\d,.]\d|\d)")),
    ("day ordinal", re.compile(r"\b(?:2nd|3rd|16th|17th|18th)\b|\bon the \d{1,2}(?:st|nd|rd|th)\b", re.I)),
    ("trade day boundary", re.compile(r"\b[56] ?pm\b|(?<![\d:])1[78]:00(?::00(?:\.0+)?)?(?![\d:])", re.I)),
    ("run of an agent or of the run record", re.compile(r"\b(?:(?:builder|reviewer|auditor|scout|reader)s?(?: runs?)?[ #]+|run(?:[ #]+|:(?=\d{4})))"
                                                        r"\d{1,4}(?:\s*(?:,|and|to|-)\s*\d{1,4}(?![\d,.]\d|\d))*(?![\d,.]\d|\d)", re.I)),
    ("ticket or session number", re.compile(r"\b(?:tickets?|sessions?)[ #]+\d+[a-z]?(?:\s*(?:,|and|to|-)\s*\d+(?![\d,.]\d|\d))*", re.I)),
    ("line, table or item number", re.compile(r"\b(?:lines?|tables?|items?)[ #]+\d{1,5}(?![\d,.]\d|\d)(?:\s*(?:to|-)\s*\d+(?![\d,.]\d|\d))?"
                                              r"|\bL\d+(?:-L?\d+)?\b|\.(?:py|md|json|jsonl|txt|csv|parquet):\d+(?:-\d+)?", re.I)),
    ("commit or claim id", re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,64}\b")),
    ("the standing stretch and count of days", re.compile(r"(?<![\d,.:])30[- ]minutes?\b|\bthe 30\b(?! +(?:trades?|ticks?|lines?|times|steps?|claims?|of)\b)"
                                                          r"|\ball (?:the )?4 (?:trade )?days\b", re.I)),
    ("name that holds digits", re.compile(r"\b[A-Z]{1,5}-?\d{1,3}\b|\b\d+[A-Za-z_]+\d[A-Za-z0-9_]*\b")),
)
_FIGURE = re.compile(r"(?<![A-Za-z_\d])(?<!\d[.,])(?:\d{1,2}(?::\d{2})+|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")     # a time of day is one figure


def holds_figure(words: str) -> bool:
    """True when a run of digits is left in a claim's words once the day's written forms, the lists of trade days and the kinds of `_NOT_A_FIGURE` are out."""
    rest = _TEST_DAY_ONE.sub(" ", _DAY_LIST.sub(" ", words))
    for _, pattern in _NOT_A_FIGURE:
        rest = pattern.sub(" ", rest)
    return bool(_FIGURE.search(rest))


_NUMBER_WORD = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty"
                          r"|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\b", re.I)     # a fact shown of a claim that stays: it writes a number in words
NAMED_BY = {"own words": "its own words name trade day 2023-10-18", "table head": "it is a row of a table whose head line names trade day 2023-10-18"}
UNDER_WHY = NAMED_BY["table head"] + ": kept out with or without a figure"


# CLAIMS KEPT OUT BY ID, whatever their words: what no rule of the words can tell. An id is taken off the list, with its reason, by a later commit (`withdraw` then
# takes its mark). Reviewer runs 1016 and 1026 named them; the totals and ranges over the four trade days are builder 1008's scan.
IN_WORDS_WHY = "it states a reading or a count of the test day in words, with no figure; named by reviewer run 1016"
FOUR_WHY = ("four figures in the order of the four trade days, the fourth the test day's; named by reviewer run 1016 from the wording, not yet held against its "
            "source")
_IN_WORDS = "e1f9d339ff83 f5d0936a1792 279bf1bed1f4 e739ef470ad3"
_FOUR = (
    "44aad13a97d2 3513b86afc5c c6efe0586860 4be0da9c49ae 915c43a68de4 f0612a6ef676 f6930bd396cd 4b35fb19535b 41ca49ab14bb "
    "55dfe5588f79 d17bbff66e15 d0159e92b777 1edd3a40c123 c18899910879 0f28add11703 8893a9c85eb6 9fff566025de e6e23177a221 "
    "49b3464b6f7d b2498dfefdbe 330f058c1f7d 150a57a4bb90 27f202ee41be a0774784ca81 a7c3d9253f7f f3ac79b94e3b 39c9bc3cf2fa "
    "e25a95410697 1efd04a7610a 6947038b1790 4d38ba46ca4a 99b2f08c3865 e3822b75f085 5636465f9b6c 81cd77b1eebf fe859cd08f27 "
    "2807ea64d758 cabe8d19f11a acb740bce926 4dd63d774431 6eff1494fdf8 075d477e295f ce7b9ea25767 27a290642587 01e04320ee73 "
    "dbbbf90dbfce f03dcd5d503e f434979ed96c 8d3cf2ff9f4d 90979c8aef56 2a276a3f4779 16e69c68959e 77f186e23a97 f9e7e0cfe00c "
    "e372609fb555 ae0a5b325723 78ba3b937733 d1a82aec592a 2e7eac7a7be8 8bd5c3e34bc0 1298b0f5de09 efb900c26845 d4be44eeca2b "
    "9642a5210be7 27988dcb316b f41c00c2e39d 7ef3e4cd641f 40fd1a8ba1fb 40bfe8fa07c6 59c2dc1d2cf2 22f45a87fd66 082266239bc1 "
    "eea159ca69ae 8e51455696a1 1b0e035dfc56 edee0b8590c2 b3eddd7a6754 360169d488c9 bbe45f3faa3c 2839822d6a4e d33ef521e4e2 "
    "6d00bd68146d 2e6c231a0445 c6ced09941bd b2f8ee23f1bc 5026c9305c85 9894ab5e9726 e3f663cef828 dfb977242cfa 7d65e11e2018 "
    "5b268fb635f7 dac294f7b094 a3ccdc9fb18f 0a37f840248e ed3de4093606 671d8dacba69 11d0fe864984 777bd5ada689 12d931567076 "
    "6ca5d269defd 38ec94de5d1f "
    "535d1d33a9b6 3003f245cbd9 fd53627c5ed0 911a56444536 f0750e1b110d 0c8804c760be 33cd38488e78 eba6b9236b5a 01e24071fd2b "
    "49763ed48a38 11b62e40575f 7fd7f70640f5 9a78993493ad 07930e45b77f 8382ebc8c8ff 4a85e7f5f305 09b98f7bf4ed 661d0598ff12 "
    "203cd22c4336 dba3cbd8f16d a5b0777137be a691286249f5 28d03cdc2069 040754068615 f72a31822f4a 22a8e65e3785 3a735d5ab71e "
    "69fa24b0f007 76ef34e9752a d39f27cddc55 e38788825202 509faf8efb6e a8abb05e9094 ec168f257f70 e165a4a58bf6 c88d5f11ce5b "
    "0e7cb8848dfc 57dceb38cffd 5acc52c3f297 336de5b3763c 7c3ed837ef6e 56da2c141282 2766936dbc20 7732c4c118a6 466c776755ac "
    "e597948b4df5 e74f2941f5f3 e362bb3f2335 11afec360e87 5fed1dce2df0 ae4c5b300f3e 9695c1f9625e "
)
R1026 = "named by reviewer 1026 from the wording, not yet held against its source; found as "
TOTAL_WHY = "a total over the four trade days: the test day's figure is in it"
SPAN_WHY = "a figure taken across the four trade days: the test day's is in it"
_FOUR_1026 = (
    "c770d1485cbb fd231b4b4874 f0e75c0f302e 3d72c66cb6d2 67b2c258c3e6 b37ea43dd96c e2af1e94dad4 7abb2e9f335d 4c7251d08d33 "
    "1f1243fb50ab eed6e2d04a4a f7e92c04df5c d1e681e03218 e6b7541cb427 ef3e7c89aa5e 097f360cd632 1f5fe97c5fdd 6c7ebbaf2085 "
    "0ba3af7d24a6 8574b7bcf948 b8b79fd2673d 101b173d7fbd fe2badb9b871 4a64b411b50b 88c1216b1aaf c179332984e6 25cbbfc0b216 "
    "ecee4d6c6ac8 1efba45e9bcc f077453dd8ed 8929540ab409 f56559d26b9b 6a082ec8f3af 49f91c7a8e4d 88782c97028f a114345a495d "
    "f7dec0221d95 026a335bddc7 d2577527e531 877656d85f44 e52493cbe535 "
)
_ALONE_1026 = (
    "b75641277182 b61926bd7c20 b33707223fdb b4982b5078e8 3533f3ceb9a3 cdbd72708050 "
)
_QUOTE_1026 = (
    "ebcfc18b5e34 ddc28ea31f77 fdcbf1e7cc42 71a26b7c1dfc "
)
# totals: the wordings each was found by (builder 1008's scan; the last two groups it was unsure of)
_TOTAL = (
    # found by: a count said to be over the four trade days
    "524daf83bed9 6ca06e33202e c2bc2e399831 208db3ccfd34 c24f523480ba 877247cf5d10 8fa41197da4e f17d3514a941 7e3668cc6a72 "
    "65695537aaef 03efa64bd1eb 8e1ed98d4eb7 ce4eec173341 9d2bf41e2017 "
    # found by: 'in all', a total
    "1b367c52e685 34af92fd66fc 17c973a8214a c35dc26e8eba a2f10cc4ac03 c27efe771ecd "
    # found by: 'all' or 'every one of' a count made over the four trade days
    "94ee8432fa8c 5392bb1742cb c253af73d1f1 579c332fd9ec 56bcd91e0cc3 48d47c78eab6 3d91311642db 9b9f5ecff055 4131dae10a2d "
    "94f46e1d7d83 "
    # found by: a count with no span said, from work on the four trade days
    "7e7547c7f5ca cb4fbb4ef718 f68b506307af 36effb27cf01 a9d4b4c43945 2e0ccfc6cde1 77da7e21e788 e1134eddd2a2 600a01c7b1a8 "
    "59ea96811ece "
    # found by: a size or storage total over the four trade days
    # found by: a count over selected ticks of the four trade days, or one whose dates cannot be told
    "eaef2c66280b "
)
# ranges, bounds and estimates over every trade day: not said to be totals, unsure, listed for the main session to decide
_SPAN = (
    # found by: a range or an extreme across the four trade days
    "4828a49d1c12 a90d03f915e7 5cf7ee057122 a4a5fb6ee69d bd7c26ec3ffc c480dd05acdf 793c9b68b911 77a8c04f0905 "
    "5819c6a67673 c885355459e9 "
    # found by: a bound or an estimate for every trade day
    "885a46d774eb b466da464420 0a60f48cfb13 b5cc458a08af 7dc83a48b9aa "
)
# reviewer run 1026's second part, the main session's decisions
OWN_COUNT_WHY = "the test day's own count"
TOTAL_QUOTE_WHY = TOTAL_WHY + "; in its quote only"
WORDS_ACROSS_WHY = "a reading taken across the four trade days, in words: the test day's is in it"
_OWN_COUNT = (
    "db9ad99cef11 0fc136c1e76e "
)
_TOTAL_2 = (
    "992ebc8ea0fb b3a4bb0a2c6a a4e445bd9e41 8b7ce57f8f4f bdd4839df6c9 31e2db85397c 95e83ea14fff 51926287125d "
)
_TOTAL_QUOTE = "7935f6acd4d7"
_SPAN_2 = (
    "c87f673bcef7 dae1468fa5a5 413af63f12c8 74793dcf1299 bee0a6ed6ee5 ce1cfcc1a69e d908f955a561 af61cec6969d 75bf2992828c "
    "8d327c172059 8d91ff7157ba 337409d75d78 29e9e6e7d967 ef8a15feef69 4908785e0ff9 6ab1a4fedc93 1b2efd0d0547 aefab9de02b6 "
    "0b96ea39c580 8ea572692767 41fd2e807cd8 9a81050432a0 246a7ecce3fc c311973b60dc 9513193015c2 4a20fa14a0ff "
)
_WORDS_ACROSS = (
    "4339bac58ec9 b08b5b8bbb06 9e85b5b54902 207b794c8ca0 8ae38fe872c1 5afb7f37059f 7f8f39e9a6d4 19a58c2c17c0 55ae46093f72 "
)
_QUOTE_1026_2 = (                  # the dipole total in the quote only
    "2eaa20b8fae8 c8b8b5ff9b6b d92a5ed28095 9f4a8bc25fb2 d4266095e7c4 "
)
# TAKEN OFF by that read, so that a later scan does not put them back unseen: none is a figure of the test day's market (storage sizes and estimates, our own
# pick of how many ticks go into a workbook, Greg's own round figure, the old 88-week program, estimates whose source names the three research trade days):
# b03866ea66bd b7e91d5593f0 3bb0bf311f3b 8ad7b83e8995 a6513142889c 9043c4138656 2457d7a20da4 275a47263876 ec78bd67de82 23d00e882e82
# 6950ed0edf37 a4c690a05262 a050e6661a34 1ba405d42dee c7e3c46ca49b f168f973ad3c 78ae91a53bf5 8511216411ba dac25e580bcd 26a8731e4cae
LISTED = {"claim:" + i: why for why, ids in ((IN_WORDS_WHY, _IN_WORDS), (FOUR_WHY, _FOUR),
                                              (R1026 + "four figures in the order of the four trade days", _FOUR_1026),
                                              (R1026 + "the test day's figure alone or in a shorter run", _ALONE_1026),
                                              (R1026 + "the test day's figure in the quote only", _QUOTE_1026),
                                              (TOTAL_WHY, _TOTAL), (SPAN_WHY, _SPAN), (TOTAL_WHY, _TOTAL_2), (SPAN_WHY, _SPAN_2),
                                              (OWN_COUNT_WHY, _OWN_COUNT), (TOTAL_QUOTE_WHY, _TOTAL_QUOTE), (WORDS_ACROSS_WHY, _WORDS_ACROSS),
                                              (R1026 + "the test day's figure in the quote only", _QUOTE_1026_2)) for i in ids.split()}


def _table_head(a: dict, dirs: dict, seen: dict) -> str | None:
    """A claim whose first line, in its source as it stood at its `source_commit`, is a row of a markdown table (the line begins with "|") stands under that
    table's head: the first line of the unbroken run of such lines. The head line; "" where the claim is no table row under one (the head line itself is none);
    None where its source cannot be read."""
    parts = (a.get("source") or "").split(":", 2)
    if len(parts) != 3 or parts[1] not in dirs or not a.get("source_commit"):
        return None
    key = (parts[1], parts[2], a["source_commit"])
    if key not in seen:
        try:
            seen[key] = git_text(dirs[key[0]], key[2], key[1]).splitlines()
        except (RuntimeError, ValueError, OSError):
            seen[key] = None
    lines, k = seen[key], (a.get("line_start") or 0) - 1
    if lines is None or not 0 <= k < len(lines):
        return None
    if not lines[k].lstrip().startswith("|"):
        return ""
    while k > 0 and lines[k - 1].lstrip().startswith("|"):
        k -= 1
    return lines[k] if max(a.get("line_end") or 0, a.get("line_start") or 0) - 1 > k else ""


def due(store: GraphStore, dirs: dict) -> dict:
    """What would be marked and what stays: {"marks": [...], "stays": [...], "unread": n, "documents": {...}, "home": {...}}. Nothing is written. No row holds a
    word or a figure of its claim."""
    home = source_node("markets-data", Path(dirs["markets-data"]), HOME)
    marks, stays, seen, per_doc = [], [], {}, {}
    unread = 0
    for c in store.nodes("Claim"):
        a = c["attrs"]
        words = (a.get("text") or "") + " \n " + (a.get("quote") or "")
        own = bool(TEST_DAY.search(words))
        head = _table_head(a, dirs, seen) if a.get("source") else ""
        under = bool(TEST_DAY.search(head or ""))          # a row under a head line that names the day
        listed = LISTED.get(c["id"])
        if not own and not under and not listed:
            unread += head is None
            continue
        by = "own words" if own else "table head"
        parts = (a.get("source") or "").split(":", 2)
        row = {"claim": c["id"], "document": parts[2] if len(parts) == 3 else "no source", "by": by, "statement_kind": a.get("statement_kind")}
        figure = under or (own and holds_figure(words))
        if figure:
            marks.append({**row, "why": UNDER_WHY if under else NAMED_BY[by] + " and it holds a figure", "kept_for": "test_day", "kept_why": TEST_DAY_WHY})
        elif listed:
            marks.append({**row, "by": "list by id", "why": listed, "kept_for": "test_day_listed", "kept_why": listed + "; reachable by its id"})
        if figure or listed:
            per_doc[row["document"]] = per_doc.get(row["document"], 0) + 1
        else:
            unread += head is None
            stays.append({**row, "why": NAMED_BY[by] + " and it holds no figure: it stays in a text", "number_words": bool(_NUMBER_WORD.search(words)),
                          "at": f"{a['source']}:{a.get('line_start')}" if a.get("source") else "no source"})
    return {"marks": marks, "stays": stays, "unread": unread, "documents": per_doc,
            "listed_not_in_graph": sorted(set(LISTED) - {c["id"] for c in store.nodes("Claim")}),
            "home": {"source": home["id"], "commit": home["attrs"]["commit"]}}


def _home_read(store: GraphStore, home: dict) -> int:
    return sum(1 for c in store.nodes("Claim")
               if c["attrs"].get("source") == home["id"] and str(c["attrs"].get("source_commit", "")) == home["attrs"]["commit"])


def mark(store: GraphStore, dirs: dict, list_to: Path | None = None) -> dict:
    """Mark every claim `due` names (claims of the test trade day only). Refused, with nothing written, until the one file is read into the graph at its current
    commit: a mark is a link to that file's node."""
    root = Path(dirs["markets-data"])
    home = source_node("markets-data", root, HOME)
    n = _home_read(store, home)
    if n == 0:
        raise schema.Refused(f"{HOME} has not been read into the graph at its current commit ({home['attrs']['commit'][:10]}): no claim of the graph stands on it, "
                             "and a mark is a link to that file's node. Read it first (read_driver plan-read, take-all, load-all).")
    d = due(store, dirs)
    edges = [link("MEMBER_OF", m["claim"], home["id"], rule=RULE, why=m["why"], kept_in=KEPT_IN, document=m["document"], kept_for=m["kept_for"],
                  kept_why=m["kept_why"]) for m in d["marks"]]
    res = store.write([], edges, written_by=code_stamp("tools.kgraph.research_home"))
    listed = None
    if list_to is not None:
        body = "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in d["marks"] + [{**x, "left": True} for x in d["stays"]]
                       + [{"passed_over": "table head not readable", "claims": d["unread"], "why": UNREAD_WHY}])
        folder = Path(list_to)
        folder.mkdir(parents=True, exist_ok=True)
        files = sorted(folder.glob("research-home-marks-*.jsonl"), key=lambda p: int(re.search(r"-(\d+)\.jsonl$", p.name).group(1)))
        if files and files[-1].read_text(encoding="utf-8") == body:
            listed = files[-1]
        else:
            listed = folder / f"research-home-marks-{(int(re.search(r'-(\d+)[.]jsonl$', files[-1].name).group(1)) + 1) if files else 1}.jsonl"
            listed.write_text(body, encoding="utf-8")
    return {"marked": len(edges), "no_longer_due": no_longer_due(store, d), "by_document": d["documents"], "stays": len(d["stays"]), "written": res, "list": str(listed) if listed else None,
            "home_claims": n, "unread": d["unread"], "home": d["home"], "test_day": len(d["marks"]), "by_list": _by_list(d["marks"]), "listed_not_in_graph": d["listed_not_in_graph"]}


UNREAD_WHY = "their source cannot be read at its commit here: asked by their own words only, not about a table head"


def _by_list(marks: list[dict]) -> int:
    return sum(1 for m in marks if m["kept_for"] == "test_day_listed")


def _print_counts(marked: int, by_list: int, stays: int, unread: int, missing: list[str]) -> None:
    print(f"trade day 2023-10-18  {marked} claims are kept out of a session's text ({by_list} of them by the list by id); {stays} name it and hold no figure: they stay")
    print(f"listed ids not in this graph  {len(missing)}{': ' + ' '.join(missing) if missing else ''}")
    print(f"table head not readable here  {unread} claims: {UNREAD_WHY}")


def test_day_left(store: GraphStore, d: dict) -> list[dict]:
    """The claims that name the test trade day and stay in a text (they hold no figure): a line each, with no word or figure of theirs."""
    return sorted(d["stays"], key=lambda r: (r["at"], r["claim"]))


test_day_left.__test__ = False     # its name begins with test_: it is no check


def _print_test_day_left(rows: list[dict], unread: int) -> None:
    for r in rows:
        print(f"{r['claim']} | {r['statement_kind']} | {r['at']} | named by: {r['by']} | number words: {'yes' if r['number_words'] else 'no'}")
    print(f"{len(rows)} claims name trade day 2023-10-18 and hold no figure: they stay in a text")
    print(f"table head not readable here  {unread} claims: {UNREAD_WHY}")
    for name, value in (("named by", lambda r: r["by"]), ("kind", lambda r: r["statement_kind"]),
                        ("number words", lambda r: "yes" if r["number_words"] else "no"), ("source document", lambda r: r["document"])):
        for v, n in sorted(Counter(value(r) for r in rows).items(), key=str):
            print(f"by {name}  {v}: {n}")


def no_longer_due(store: GraphStore, d: dict) -> list[str]:
    """The claims that carry a standing mark which `due` (d) does not name."""
    return sorted(set(kept(store)) - {m["claim"] for m in d["marks"]})


def withdraw(store: GraphStore, dirs: dict) -> list[str]:
    """Take back every standing mark that is no longer due: a new line marked withdrawn, the old one kept. The claims, returned."""
    stale = set(no_longer_due(store, due(store, dirs)))
    for e in [e for e in store.edges("MEMBER_OF") if e["attrs"].get("kept_in") and e["src"] in stale]:
        store.withdraw_edge(e["id"], reason="`research_home due` no longer names this claim", written_by=code_stamp("tools.kgraph.research_home"))
    return sorted(stale)


def _print_no_longer_due(stale: list[str]) -> None:
    print(f"standing marks no longer due  {len(stale)}: they keep their claims out of a text until withdrawn (`python3 -m tools.kgraph.research_home withdraw`)")


def kept(store: GraphStore) -> dict[str, dict]:
    """claim id -> the mark (its link's attrs) for every claim that carries a standing mark of this program."""
    def make():
        return {e["src"]: dict(e["attrs"], home=e["dst"]) for e in store.edges("MEMBER_OF") if e["attrs"].get("kept_in")}
    return store.memo("research_home: kept", make)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--markets")
    ap.add_argument("--platform")
    ap.add_argument("--graph-dir")
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("mark")
    p.add_argument("--list", help="a folder: the list of marks is written there as research-home-marks-<n>.jsonl")
    sub.add_parser("list")
    sub.add_parser("test-day")
    sub.add_parser("withdraw")
    a = ap.parse_args(argv)
    store = GraphStore(a.data, graph_dir=a.graph_dir)
    dirs = repo_dirs(store.data_root, a.markets, a.platform)
    try:
        if a.verb == "mark":
            r = mark(store, dirs, Path(a.list) if a.list else None)
            _print_counts(r["test_day"], r["by_list"], r["stays"], r["unread"], r["listed_not_in_graph"])
            for doc, n in sorted(r["by_document"].items()):
                print(f"{n:6d} claims marked  {doc}")
            print(f"{r['marked']} claims marked in all; links written {r['written']}")
            _print_no_longer_due(r["no_longer_due"])
            if r["list"]:
                print(f"the list is in {r['list']}")
        elif a.verb == "withdraw":
            gone = withdraw(store, dirs)
            for c in gone:
                print(f"withdrawn {c}")
            print(f"{len(gone)} marks withdrawn")
        elif a.verb == "test-day":
            d = due(store, dirs)
            _print_test_day_left(test_day_left(store, d), d["unread"])
        else:
            d = due(store, dirs)
            _print_counts(len(d["marks"]), _by_list(d["marks"]), len(d["stays"]), d["unread"], d["listed_not_in_graph"])
            for doc, n in sorted(d["documents"].items()):
                print(f"{n:6d} claims would be marked  {doc}")
            print(f"{len(d['marks'])} claims would be marked in all")
            _print_no_longer_due(no_longer_due(store, d))
    except schema.Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
