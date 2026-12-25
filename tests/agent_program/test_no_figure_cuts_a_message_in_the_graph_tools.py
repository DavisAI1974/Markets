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
_UNUSED_ABBREVIATION = re.compile(r"commit|\bsha\b|sha\(|\bhead\b|head_date|\['head'\]|\['version'\]|read_at|full\[|key\[2\]|_doc_date|hexdigest|m\.group\(1\)|source_commit|\bdate\b")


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


CLASSES = {
    "abbrev": "an abbreviated commit id, hash or date: the whole stands in the node or file it names",
    "date": "the parts of a date written YYYYMMDD, read one by one",
    "bytes": "the first two bytes of a gzip or the status code of a git line, read as such",
    "window": "the one named window: the rule that ties a transcript to a run reads the OPENING of its brief",
    "parse": "the rest of a list or text after a fixed prefix that is handled (argv[1:], a pair's tail, a line after its marker): parsing, nothing dropped",
}
# EVERY slice with a figure in it, by file and exact text (R30, reviewer 911: a rule by pattern let `lines[5:]` and `m.group(1)[:200]` through): a new one fails
# here until it is named with its class; a name no slice carries any more fails too.
ALLOWED = {
    ('context.py', '(clock.commit_date(src) if src else "")[:10]'): "abbrev",
    ('context.py', '_doc_date(src)[:10]'): "abbrev",
    ('context.py', 'm.group(1)[6:]'): "date",
    ('context.py', 'm.group(1)[4:6]'): "date",
    ('context.py', 'm.group(1)[:4]'): "date",
    ('defend.py', 'commit[:10]'): "abbrev",
    ('defend.py', "g['commit'][:7]"): "abbrev",
    ('extract.py', 'starts[1:]'): "parse",
    ('extract.py', 'entries[1:]'): "parse",
    ('extract.py', 'sha([l["repo"], l["path"]])[:6]'): "abbrev",
    ('extract.py', 'read_at[:10]'): "abbrev",
    ('extract.py', "src['attrs']['commit'][:10]"): "abbrev",
    ('extract.py', "at['source_commit'][:10]"): "abbrev",
    ('extract.py', 'key[2][:10]'): "abbrev",
    ('extract.py', 'same[1:]'): "parse",
    ('ingest_artifacts.py', 'sha[:7]'): "abbrev",
    ('ingest_artifacts.py', 'sha[:10]'): "abbrev",
    ('ingest_artifacts.py', "t['head'][:7]"): "abbrev",
    ('ingest_artifacts.py', "str(t.get('head_date'))[:10]"): "abbrev",
    ('ingest_artifacts.py', "t['version'][:7]"): "abbrev",
    ('ingest_det.py', 'wanted[1:]'): "parse",
    ('ingest_platform.py', 'commit[:10]'): "abbrev",
    ('live.py', 'commit[:10]'): "abbrev",
    ('manifest_check.py', 'raw[2:]'): "parse",
    ('manifest_check.py', 'argv[1:]'): "parse",
    ('manifest_check.py', 'rec[:2]'): "bytes",
    ('manifest_check.py', 'rec[3:]'): "parse",
    ('manifest_check.py', 'sys.argv[1:]'): "parse",
    ('manifest_check.py', 'spell[1:]'): "parse",
    ('research_home.py', 'dec_commit[:7]'): "abbrev",
    ('research_home.py', "home['attrs']['commit'][:10]"): "abbrev",
    ('resolve.py', 'links[1:]'): "parse",
    ('rule_ties.py', "doc['commit'][:8]"): "abbrev",
    ('rule_ties.py', "p['document']['commit'][:8]"): "abbrev",
    ('rule_ties.py', 'found[1:]'): "parse",
    ('rule_ties.py', "str(x['read_at'])[:10]"): "abbrev",
    ('run_plan.py', 'x.split()[1:]'): "parse",
    ('run_record.py', 'raw[:2]'): "bytes",
    ('run_record.py', 'brief[:200]'): "window",
    ('run_record.py', 'users[1:]'): "parse",       # start_and_end: the user lines after the first, which is the relayed request already in hand; the computed task is looked for among them
    ('short_page.py', 'l[3:]'): "parse",
    ('short_page.py', 'head[:7]'): "abbrev",
    ('short_page.py', 'lines[start][3:]'): "parse",
    ('short_page.py', 'lines[n][2:]'): "parse",
    ('short_page.py', 'line[3:]'): "parse",
    ('short_page.py', 'line[4:]'): "parse",
    ('signal_packet.py', 'commit[:10]'): "abbrev",
    ('signal_packet.py', 'id_[6:]'): "parse",
    ('signal_packet.py', 'm[1:]'): "parse",
    ('signal_packet.py', 'd[0::2]'): "parse",
    ('signal_packet.py', 'd[1::2]'): "parse",
    ('signal_packet.py', 'name[5:]'): "parse",
    ('sources.py', 'full[:10]'): "abbrev",
    ('verify.py', 'raw[:2]'): "bytes",
}


def test_h13_every_slice_by_a_figure_is_named_here_with_its_class_and_none_that_is_not_named_stands():
    found = {(name, seg.replace("\n", " ")) for name, line, seg, rest_of in figure_slices()}
    assert len(found) > 40
    assert sorted(found - set(ALLOWED)) == [], "a slice by a figure that is not named (lift it, or name it with its class)"
    assert sorted(set(ALLOWED) - found) == [], "a name no slice carries any more"
    assert set(ALLOWED.values()) <= set(CLASSES)


BREAKS = {          # a loop that stops early, by file and function: why it cuts no data
    ("extract.py", "load_result"): "the ladder of ids for one claim: the first free id is taken, or the same return twice is counted once",
    ("research_home.py", "dec_pointers"): "the first line of the one file that names the commit its DEC line numbers are of: found once, nothing after it is dropped",
    ("research_home.py", "_place_of"): "the two ways a quote is looked for: the exact search's places are taken where there are any, all of them counted; nothing is dropped",
    ("ingest_artifacts.py", "authorship"): "the first field of a run's line that names the commit; the run is listed once",
    ("packet.py", "build_packet"): "THE DECIDER PACKET'S OWN fill to a budget (named in the hand-back, not lifted)",
    ("signal_packet.py", "fill"): "THE DECIDER PACKET'S OWN fill to a budget: signal_packet.py `fill` shares and the foot's 'the oldest first' (named, not lifted)",
    ("signal_packet.py", "fill_state_layers"): "THE DECIDER PACKET'S OWN fill of the state layers to a share (named, not lifted)",
}


def test_r30_every_loop_that_stops_early_is_named_with_why_it_cuts_no_data():
    found = set()
    for f in sorted(KGRAPH.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))

        class V(ast.NodeVisitor):
            def __init__(s):
                s.fn = []

            def visit_FunctionDef(s, n):
                s.fn.append(n.name)
                s.generic_visit(n)
                s.fn.pop()

            def visit_Break(s, n):
                found.add((f.name, s.fn[-1] if s.fn else "-"))
        V().visit(tree)
    assert sorted(found - set(BREAKS)) == [], "a loop that stops early and is not named: does it cut data? (verify.open_conflicts_lines' budget break was lifted: R29)"
    assert sorted(set(BREAKS) - found) == []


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
    # walked up one folder at a time; text.splitlines()[:HEAD_LINES]: the head of a document, where the line `> RESEARCH RESULTS ARE KEPT IN ONE FILE` must stand
    # (a window of the rule, not a cut of data); the two ROW_CHARS cuts: the decider packet's own (named above)
    assert sorted(hits) == sorted(["grounding.py:cands[:top]", "research_home.py:text.splitlines()[:HEAD_LINES]", "signal_packet.py:t[:ROW_CHARS]", "signal_packet.py:t[:PLANE_ROW_CHARS]",
                                   "store.py:hashlib.sha256(canonical(obj).encode()).hexdigest()[:n]", "verify.py:parts[:i]"]), hits
