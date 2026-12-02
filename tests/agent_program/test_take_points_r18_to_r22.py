"""Ticket 28, R18 to R22 and R-A (builder run 910; reviewer 911's points 18 to 22, auditor 914's point on the readers' brief).

Real records, markets-data 40467cc7: reader 621's real transcript (its first message holds three whole blocks; its last answers L9349-L9375), reader
566's real transcript, and run 479 of e987663f (a hand-back stating a count for each line range). Each case the real record does not hold is a real
transcript with exactly the named thing changed (the `# change:` lines)."""

import gzip
import json
import subprocess

import pytest

from tools.kgraph import extract, read_driver, schema

from .realrecords import PAPER, data_root

COMMIT = "40467cc7"


def kept(run, commit=COMMIT):
    r = subprocess.run(["git", "-C", str(data_root()), "show", f"{commit}:{PAPER}/transcripts/run-{run}.jsonl.gz"], capture_output=True)
    if r.returncode:
        pytest.skip(f"run {run}'s transcript is not at markets-data {commit}")
    return r.stdout


@pytest.fixture(scope="module")
def r621(tmp_path_factory):
    d = tmp_path_factory.mktemp("r621")
    raw = kept("0621")
    (d / "run-0621.jsonl.gz").write_bytes(raw)
    rows = [json.loads(x) for x in gzip.decompress(raw).decode().splitlines()]
    texts = [(i, j) for i, r in enumerate(rows) if r.get("type") == "assistant" and isinstance(r["message"].get("content"), list)
             for j, x in enumerate(r["message"]["content"]) if x.get("type") == "text" and '"pieces"' in x["text"]]
    ids = []
    for b in extract._claims_blocks_of(rows[texts[0][0]]["message"]["content"][texts[0][1]]["text"])[0]:
        ids.append(b["pieces"][0]["piece"])
    assert len(ids) == 3
    return d, rows, texts, ids


def pf(tmp, ids, name):
    f = tmp / f"{name}.pieces.json"
    f.write_text(json.dumps([{"piece": i} for i in ids]), encoding="utf-8")        # change: only the piece ids (all `take` reads of it)
    return f


def write(tmp, rows, name):
    f = tmp / name
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return f


def clone(rows):
    return json.loads(json.dumps(rows))


def appended(rows, text, stop):
    """change: the real transcript with one assistant message added at its end: this text, this stop_reason"""
    last = max(i for i, r in enumerate(rows) if r.get("type") == "assistant")
    extra = json.loads(json.dumps(rows[last]))
    extra["message"]["content"] = [{"type": "text", "text": text}]
    extra["message"]["stop_reason"] = stop
    return clone(rows) + [extra]


# ---- R18: an entry that is not an object ----
def test_r18_an_entry_that_is_not_an_object_is_named_and_the_asked_piece_is_taken(r621, tmp_path):
    d, rows, texts, ids = r621
    rr = clone(rows)
    i, j = texts[0]
    blocks = extract._claims_blocks_of(rr[i]["message"]["content"][j]["text"])[0]
    blocks[0]["pieces"].append("a note")                                    # change: a string written in the first block's list of entries
    rr[i]["message"]["content"][j]["text"] = json.dumps(blocks[0])
    for k in texts[1:]:
        rr[k[0]]["message"]["content"][k[1]]["text"] = "no claims here"
    got = extract.take(write(tmp_path, rr, "note.jsonl"), pf(tmp_path, ids[:1], "a"), tmp_path / "o.json")
    assert list(got)[0][0] == ids[0] and any("not an object" in x for x in got.also_held)


def test_r18_take_all_goes_on_after_a_piece_that_raises_and_writes_a_refused_line_for_it(r621, tmp_path):
    d, rows, texts, ids = r621
    deal = tmp_path / "deal"
    deal.mkdir()
    (deal / "t").mkdir()
    (deal / "t" / "run-0621.jsonl.gz").write_bytes(gzip.compress("\n".join(json.dumps(r) for r in rows).encode()))
    (deal / "t" / "run-0622.jsonl.gz").write_bytes(gzip.compress(b"x" * 10)[:15])      # change: a second reader's transcript cut in half (a gzip that cannot be read)
    pieces = []
    for n, (run, pid) in enumerate([(621, ids[0]), (622, ids[1]), (621, ids[2])]):
        f = pf(tmp_path, [pid], f"piece{n}")
        pieces.append((run, {"piece": pid, "name": f"p{n}", "pieces_file": str(f), "first": n, "last": n}))
    for run in (621, 622):
        (deal / f"reader-run-{run:04d}.json").write_text(json.dumps({"run": run, "pieces": [p for r, p in pieces if r == run]}), encoding="utf-8")
    res = read_driver.take_all(deal, [str(deal / "t")], tmp_path / "reads")
    states = {x["piece"]: x["state"] for x in res}
    assert states == {"p0": "taken", "p1": "refused", "p2": "taken"}                  # the piece after the broken one is still taken
    assert [x["reason"] for x in res if x["piece"] == "p1"][0].startswith(("EOFError", "OSError", "BadGzipFile", "zlib"))
    log = sorted(deal.glob("take-all-*.jsonl"))                                       # R19: every line is also in a file of the deal folder
    assert len(log) == 1 and [json.loads(x)["piece"] for x in log[0].read_text().splitlines()] == [x["piece"] for x in res]


# ---- R19: the plan's dispositions are written to a file ----
def test_r19_the_dispositions_rows_hold_every_printed_line():
    docs = [{"repo": "markets-data", "path": "x.md", "left_out": [
        {"first": 1, "last": 1, "kind": "blank", "reason": "blank"},
        {"first": 5, "last": 6, "kind": "short", "words": 3, "reason": "short", "lines": [{"line": 5, "words": "a b", "count": 2}, {"line": 6, "words": "c", "count": 1}]}],
        "several_places": [{"claim": "claim:c1", "quote": "q", "test": "exact", "places": [(2, 2), (9, 9)]}]}]
    # change: documents as `unread_documents` returns them (the real shape), one of each kind, to count the rows
    rows = read_driver._disposition_rows(docs, [{"repo": "markets-data", "path": "y.md", "why": "uncommitted"}], [])
    assert [r["kind"] for r in rows] == ["not a committed file", "left out", "kept on record", "kept on record", "quote in several places"]
    assert rows[2]["line"] == 5 and rows[2]["words"] == "a b" and rows[4]["places"] == [(2, 2), (9, 9)]


# ---- R20: every message that ended at max_tokens is cut ----
def test_r20_a_newest_message_that_ended_at_the_limit_with_no_piece_text_is_refused_naming_the_older_whole_answer(r621, tmp_path):
    d, rows, texts, ids = r621
    t = write(tmp_path, appended(rows, "Now I will write the answer for the next piece, which begins with the", "max_tokens"), "cutprose.jsonl")
    for k, pid in enumerate(ids):
        with pytest.raises(schema.Refused) as e:
            extract.take(t, pf(tmp_path, [pid], f"p{k}"), tmp_path / f"o{k}.json")
        assert "cut off at the output limit" in str(e.value) and "names no piece" in str(e.value) and "a whole answer stands at message" in str(e.value)
        assert not (tmp_path / f"o{k}.json").exists()


def test_r20_a_cut_older_than_the_answer_blocks_nothing(r621, tmp_path):
    d, rows, texts, ids = r621
    rr = clone(rows)
    rr[texts[0][0]]["message"]["stop_reason"] = "max_tokens"                         # change: the real FIRST message (its blocks are older than the later answers) marked as ended at the limit
    got = extract.take(write(tmp_path, rr, "old.jsonl"), pf(tmp_path, ids[2:], "p"), tmp_path / "o.json")      # the newest answer for L9349-L9375 is a later, whole message
    assert list(got)[0][0] == ids[2]


# ---- R21: a message that does not parse ----
def test_r21_a_message_with_pieces_json_that_does_not_parse_is_named_and_blocks_the_older_answer(r621, tmp_path):
    d, rows, texts, ids = r621
    other = ids[0].rsplit("#", 1)[0] + "#L1-L2"
    bad_asked = '{"pieces": [{"piece": "%s", "claims": [{"line_start": 1,},]}]}' % ids[1]
    t = write(tmp_path, appended(rows, bad_asked, "end_turn"), "bad.jsonl")          # change: a last message that names the asked piece in JSON with a trailing comma
    with pytest.raises(schema.Refused) as e:
        extract.take(t, pf(tmp_path, [ids[1]], "pa"), tmp_path / "oa.json")
    assert "does not parse" in str(e.value) and not (tmp_path / "oa.json").exists()
    bad_other = '{"pieces": [{"piece": "%s", "claims": [{"line_start": 1,},]}]}' % other
    t2 = write(tmp_path, appended(rows, bad_other, "end_turn"), "bad2.jsonl")        # change: the same, naming ANOTHER piece
    got = extract.take(t2, pf(tmp_path, [ids[1]], "pb"), tmp_path / "ob.json")
    assert got.unparsed and got.unparsed[0][1] == [other.rsplit("#", 1)[-1]]            # named, and it blocks nothing for this piece
    t3 = write(tmp_path, appended(rows, '{"pieces": [ , ]}', "end_turn"), "bad3.jsonl")   # change: JSON that names no piece at all
    with pytest.raises(schema.Refused):
        extract.take(t3, pf(tmp_path, [ids[1]], "pc"), tmp_path / "oc.json")


# ---- R22: the counts, through take, against every piece of the deal ----
def test_r22_a_count_is_not_given_to_two_pieces_of_a_deal_that_share_a_line_range_through_take(tmp_path):
    root = data_root()
    raw = subprocess.run(["git", "-C", str(root), "show", f"e987663f:{PAPER}/transcripts/run-0479.jsonl.gz"], capture_output=True)
    if raw.returncode:
        pytest.skip("run 479's transcript is not at markets-data e987663f")
    t = tmp_path / "run-0479.jsonl.gz"
    t.write_bytes(raw.stdout)
    rows = [json.loads(x) for x in gzip.decompress(raw.stdout).decode().splitlines()]
    a = None
    for r in rows:
        c = (r.get("message") or {}).get("content")
        if r.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                for b in (extract._claims_blocks_of(x["text"])[0] if x.get("type") == "text" else []):
                    for p in b["pieces"]:
                        if p["piece"].endswith("#L10741-L10843"):
                            a = p["piece"]
    assert a
    b = a.replace("ROOT_GAMEPLAN_DECISIONS.md", "ANOTHER_DOCUMENT.md")                 # change: another piece of the SAME reader's deal with the same line range in another document
    alone = extract.take(t, pf(tmp_path, [a], "a1"), tmp_path / "o1.json", [a])
    assert alone.stated[a] == 157
    both = extract.take(t, pf(tmp_path, [a], "a2"), tmp_path / "o2.json", [a, b])
    assert both.stated[a] is None


# ---- R-A: the readers' brief on a line's number ----
def test_ra_the_brief_says_a_line_number_is_the_number_printed_at_the_start_of_the_line_never_counted():
    head = " ".join(extract.BRIEF_HEAD.split())
    assert "the number printed at the start of that line" in head and "(the `<n>|` prefix)" in head and "never count lines yourself" in head


# ---- X1: a malformed block BEFORE or BETWEEN whole blocks of one message ----
def test_x1_a_malformed_block_before_a_whole_block_in_the_same_message_is_named_and_blocks_the_asked_piece(r621, tmp_path):
    d, rows, texts, ids = r621
    rr = clone(rows)
    for k in texts[1:]:                                                                    # change: only the first real message (three whole blocks) is kept as an answer
        rr[k[0]]["message"]["content"][k[1]]["text"] = "no claims here"
    i, j = texts[0]
    whole = rr[i]["message"]["content"][j]["text"]
    bad = '{"pieces": [{"piece": "%s", "claims": [{"line_start": 1,},]}]}' % ids[1]
    rr[i]["message"]["content"][j]["text"] = bad + "\n" + whole                            # change: a malformed block for the second piece written BEFORE the three whole blocks
    f = write(tmp_path, rr, "before.jsonl")
    with pytest.raises(schema.Refused) as e:
        extract.take(f, pf(tmp_path, [ids[1]], "pb"), tmp_path / "ob.json")
    assert "does not parse" in str(e.value) and "before the first whole block" in str(e.value)
    got = extract.take(f, pf(tmp_path, [ids[0]], "pa"), tmp_path / "oa.json")           # the first piece's whole block is taken: the malformed block names another piece
    assert got.unparsed and got.unparsed[0][1] == [ids[1].rsplit("#", 1)[-1]]
    nameless = '{"pieces": [ ,]}'
    rr[i]["message"]["content"][j]["text"] = whole.replace("}\n{", "}\n" + nameless + "\n{", 1) if "}\n{" in whole else nameless + whole    # change: a nameless malformed block between whole blocks
    f2 = write(tmp_path, rr, "between.jsonl")
    with pytest.raises(schema.Refused):
        extract.take(f2, pf(tmp_path, [ids[0]], "pc"), tmp_path / "oc.json")
