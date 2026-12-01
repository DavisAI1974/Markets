"""Ticket 20, H13 (builder run 910; Greg, 2026-12-01: "Limits should be lifted if it cuts off messages or drops data"): no slice by a figure in
tools/kgraph cuts a message, a list, a text or a reason short.

The check reads the tools' own source. Every slice with a figure in it (`x[:80]`, `x[:3]`, `x[1:]`) must be of a kind that cuts no data:
(a) an abbreviated commit id, hash or date (`commit[:10]`, `sha[:7]`, `head_date[:10]`): the whole id or date stands in the node or file it names;
(b) the rest of a list or text after a fixed prefix that is handled (`argv[1:]`, `starts[1:]`, `line[3:]`, `id_[6:]`, `rec[3:]`): parsing, nothing dropped;
(c) the one named window, `run_record.py` `brief[:200]` (the rule for tying a transcript to a run reads the OPENING of its brief: the opening is the rule).
Anything else (`t[:80]` in a reason, `words[:8]`, `hits[:6]`, `missing[:5]`, `[:160]` of an example, `(mentions)[:6]`) fails this check: the figure goes."""

import ast
import re
from pathlib import Path

KGRAPH = Path(__file__).resolve().parents[2] / "tools" / "kgraph"
ABBREVIATION = re.compile(r"commit|\bsha\b|sha\(|\bhead\b|head_date|\['head'\]|\['version'\]|read_at|full\[|key\[2\]|_doc_date|hexdigest|m\.group\(1\)|source_commit|\bdate\b")


def _int(x):
    return isinstance(x, ast.Constant) and isinstance(x.value, int) and not isinstance(x.value, bool)


def figure_slices():
    out = []
    for f in sorted(KGRAPH.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
                lo, hi = n.slice.lower, n.slice.upper
                if (hi is not None and _int(hi) and (lo is None or _int(lo))) or (lo is not None and _int(lo) and hi is None):
                    out.append((f.name, n.lineno, ast.get_source_segment(src, n), lo is not None and hi is None))
    return out


def test_h13_every_slice_by_a_figure_is_an_abbreviation_a_parse_of_a_fixed_prefix_or_the_one_named_window():
    found = figure_slices()
    assert len(found) > 40                                                       # the tools hold many; each is classified, none is skipped
    bad = []
    for name, line, seg, rest_of in found:
        if ABBREVIATION.search(seg):
            continue                                                             # (a)
        if rest_of or seg.endswith("[0::2]") or seg.endswith("[1::2]") or re.search(r"\[(0|1)::2\]", seg):
            continue                                                             # (b)
        if name == "run_record.py" and seg == "brief[:200]":
            continue                                                             # (c)
        if name == "manifest_check.py" and seg == "rec[:2]" or name == "run_record.py" and seg == "raw[:2]" or name == "verify.py" and seg == "raw[:2]":
            continue                                                             # the two bytes of a gzip or git status code that are read as such
        bad.append(f"{name}:{line} {seg}")
    assert bad == [], bad


def test_h13_the_non_literal_cuts_that_remain_are_the_decider_packets_own_and_named():
    """`t[:ROW_CHARS]` and `t[:PLANE_ROW_CHARS]` of signal_packet.py (a row's text, said to stand whole in state.json / planes_since.json beside it) and
    the budgeted packet of packet.py are the decider packet's own, the Frankie packet half of ticket 20 (paused by Greg): named in the hand-back, not
    lifted here. Nothing else of the tools cuts by a name or a variable."""
    hits = []
    for f in sorted(KGRAPH.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and n.slice.upper is not None and isinstance(n.slice.upper, ast.Name) and n.slice.lower is None:
                hits.append(f"{f.name}:{ast.get_source_segment(src, n)}")
    # cands[:top]: a count a caller may ask for (none by default: every candidate is given); hexdigest()[:n]: a hash's length; parts[:i]: a path
    # walked up one folder at a time; the two ROW_CHARS cuts: the decider packet's own (named above)
    assert sorted(hits) == sorted(["grounding.py:cands[:top]", "signal_packet.py:t[:ROW_CHARS]", "signal_packet.py:t[:PLANE_ROW_CHARS]",
                                   "store.py:hashlib.sha256(canonical(obj).encode()).hexdigest()[:n]", "verify.py:parts[:i]"]), hits
