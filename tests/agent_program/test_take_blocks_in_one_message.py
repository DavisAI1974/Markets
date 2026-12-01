"""Ticket 28, G2 (builder run 910): `extract take` reads a message that holds SEVERAL whole claims-JSON blocks.

What commit 31c0b72 (T9) already did: one whole claims JSON holding an entry for each piece asked for BESIDE entries for other
pieces is taken for the asked pieces only and the others are named (`.also_held`). It read ONE block of a message (the first
claims JSON `_claims_json_of` finds), so a message that holds a block for piece A and then a block for piece B gave B no answer
from that message (the reader answered each piece in its own block, several blocks in one message).

Real records only: reader scout 621's real transcript at markets-data 40467cc7 (paper-trading-20261123/transcripts/run-0621.jsonl.gz):
its first plain message holds THREE whole claims JSON blocks (pieces L9316-L9324, L9329-L9345, L9349-L9375), the next two messages hold
the last two again and the last one. The cases the real record does not hold are in the one separated section at the foot, each a real
message with exactly the named thing changed and a `# change:` line."""

import gzip
import json
import subprocess

import pytest

from tools.kgraph import extract, schema

from .realrecords import PAPER, data_root

COMMIT = "40467cc7"
RUN = "0621"
SHORT = ("L9316-L9324", "L9329-L9345", "L9349-L9375")


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    root = data_root()
    r = subprocess.run(["git", "-C", str(root), "show", f"{COMMIT}:{PAPER}/transcripts/run-{RUN}.jsonl.gz"], capture_output=True)
    if r.returncode:
        pytest.skip(f"run {RUN}'s transcript is not at markets-data commit {COMMIT} in {root}")
    d = tmp_path_factory.mktemp("blocks")
    t = d / f"run-{RUN}.jsonl.gz"
    t.write_bytes(r.stdout)
    rows = [json.loads(ln) for ln in gzip.open(t, "rt", encoding="utf-8")]
    msgs = [(i, j) for i, row in enumerate(rows) if row.get("type") == "assistant" and isinstance(row["message"].get("content"), list)
            for j, x in enumerate(row["message"]["content"]) if x.get("type") == "text" and '"pieces"' in x["text"]]
    first = rows[msgs[0][0]]["message"]["content"][msgs[0][1]]["text"]
    blocks = []
    dec, i = json.JSONDecoder(), 0
    while (i := first.find("{", i)) >= 0:
        o, e = dec.raw_decode(first[i:])
        blocks.append(o)
        i += e
    assert len(blocks) == 3 and [b["pieces"][0]["piece"].rsplit("#", 1)[-1] for b in blocks] == list(SHORT)   # the real message
    ids = [b["pieces"][0]["piece"] for b in blocks]
    return d, t, rows, msgs, blocks, ids


def pieces_file(tmp_path, pid, name="p"):
    pf = tmp_path / f"{name}.pieces.json"
    pf.write_text(json.dumps([{"piece": pid}]), encoding="utf-8")        # change: only the piece id (all `take` reads of it); the real pieces files were written outside git
    return pf


def write(tmp_path, rows, name):
    f = tmp_path / name
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return f


def only_first_message(rows, msgs):
    """change: the real transcript with every plain message that holds claims JSON taken out but the first (the one that holds three whole
    blocks); nothing else changed"""
    keep = msgs[0][0]
    out = []
    for i, row in enumerate(rows):
        if i != keep and any(i == a for a, _ in msgs):
            continue
        out.append(json.loads(json.dumps(row)))
    return out


def test_the_real_transcript_as_it_stands_gives_each_piece_its_own_newest_whole_block(real, tmp_path):
    d, t, rows, msgs, blocks, ids = real
    for i, pid in enumerate(ids):
        out = tmp_path / f"o{i}.json"
        got = extract.take(t, pieces_file(tmp_path, pid, f"p{i}"), out)
        taken = json.loads(out.read_text(encoding="utf-8"))
        assert [p["piece"] for p in taken["pieces"]] == [pid] and taken["pieces"][0]["claims"] == blocks[i]["pieces"][0]["claims"]
        assert list(got) == [(pid, len(blocks[i]["pieces"][0]["claims"]))]


def test_g2_a_message_of_three_whole_blocks_gives_each_piece_the_block_that_names_it_none_is_refused_for_sharing_a_message(real, tmp_path, capsys):
    d, t, rows, msgs, blocks, ids = real
    one = write(tmp_path, only_first_message(rows, msgs), "one.jsonl")
    for i, pid in enumerate(ids):
        out = tmp_path / f"o{i}.json"
        got = extract.take(one, pieces_file(tmp_path, pid, f"p{i}"), out)
        taken = json.loads(out.read_text(encoding="utf-8"))
        assert [p["piece"] for p in taken["pieces"]] == [pid] and taken["pieces"][0]["claims"] == blocks[i]["pieces"][0]["claims"]
        assert got.also_held == [SHORT[k] for k in range(3) if k != i]               # the other two pieces of the message are named, never taken here
        capsys.readouterr()
        assert extract.main(["take", "--transcript", str(one), "--pieces", str(pieces_file(tmp_path, pid, f"q{i}")), "--out", str(tmp_path / f"c{i}.json")]) == 0
        said = capsys.readouterr().out
        assert "whole claims JSON blocks in one message" in said and all(SHORT[k] in said for k in range(3) if k != i)


def cut_first_message_inside_block(rows, msgs, blocks, which):
    """change: the first message (three whole blocks) cut off in the middle of block `which` (0-based) and its stop_reason set to max_tokens
    (what a message cut off at the output limit is); the other plain messages with claims JSON taken out; nothing else changed"""
    out = only_first_message(rows, msgs)
    i, j = msgs[0]
    row = out[[k for k, r in enumerate(rows) if k == i][0] - sum(1 for a, _ in msgs if a < i and a != i)]
    x = row["message"]["content"][j]
    # the offset of block `which`'s own opening: the text before it is whole blocks
    dec, pos, n = json.JSONDecoder(), 0, 0
    while True:
        pos = x["text"].find("{", pos)
        o, e = dec.raw_decode(x["text"][pos:])
        if n == which:
            break
        pos += e
        n += 1
    x["text"] = x["text"][:pos + e // 2]
    row["message"]["stop_reason"] = "max_tokens"
    return out


def test_g2_a_block_cut_off_is_still_refused_with_its_reason_and_the_whole_blocks_before_it_are_taken(real, tmp_path, capsys):
    d, t, rows, msgs, blocks, ids = real
    cut = write(tmp_path, cut_first_message_inside_block(rows, msgs, blocks, 2), "cut.jsonl")
    for i in (0, 1):
        got = extract.take(cut, pieces_file(tmp_path, ids[i], f"p{i}"), tmp_path / f"o{i}.json")
        assert json.loads((tmp_path / f"o{i}.json").read_text())["pieces"][0]["claims"] == blocks[i]["pieces"][0]["claims"]
        assert got.cut_off and got.cut_off[0][1] == [SHORT[2]]                       # the cut block is named
    with pytest.raises(schema.Refused) as e:
        extract.take(cut, pieces_file(tmp_path, ids[2], "p2"), tmp_path / "o2.json")
    assert "cut off at the output limit" in str(e.value) and "smaller pieces" in str(e.value) and not (tmp_path / "o2.json").exists()


def test_g2_the_same_piece_twice_in_one_message_with_different_claims_is_refused_and_with_the_same_claims_taken_once(real, tmp_path):
    d, t, rows, msgs, blocks, ids = real
    one = only_first_message(rows, msgs)
    i, j = msgs[0]
    row = one[i - sum(1 for a, _ in msgs if a < i)]
    x = row["message"]["content"][j]
    same = json.loads(json.dumps(blocks[1]))
    x["text"] += "\n" + json.dumps(same)                                              # change: the second block written again, word for word
    got = extract.take(write(tmp_path, one, "same.jsonl"), pieces_file(tmp_path, ids[1], "ps"), tmp_path / "os.json")
    assert list(got) == [(ids[1], len(blocks[1]["pieces"][0]["claims"]))]
    diff = json.loads(json.dumps(blocks[1]))
    diff["pieces"][0]["claims"] = diff["pieces"][0]["claims"][:-1]
    x["text"] = x["text"].rsplit("\n", 1)[0] + "\n" + json.dumps(diff)                # change: the second block written again with its last claim left out
    with pytest.raises(schema.Refused) as e:
        extract.take(write(tmp_path, one, "diff.jsonl"), pieces_file(tmp_path, ids[1], "pd"), tmp_path / "od.json")
    assert "twice" in str(e.value) and SHORT[1] in str(e.value) and not (tmp_path / "od.json").exists()


def test_g2_two_pieces_in_the_pieces_file_answered_in_two_blocks_of_one_message_are_both_taken(real, tmp_path):
    d, t, rows, msgs, blocks, ids = real
    one = write(tmp_path, only_first_message(rows, msgs), "one.jsonl")
    pf = tmp_path / "two.pieces.json"
    pf.write_text(json.dumps([{"piece": ids[0]}, {"piece": ids[2]}]), encoding="utf-8")        # change: a pieces file naming two of the three pieces
    got = extract.take(one, pf, tmp_path / "two.json")
    taken = json.loads((tmp_path / "two.json").read_text(encoding="utf-8"))
    assert [p["piece"] for p in taken["pieces"]] == [ids[0], ids[2]] and got.also_held == [SHORT[1]]


# ---- H1, H2 (reviewer 911's points 1 and 2 on the lines 32c94f2 wrote) ----
def test_h1_a_newest_message_cut_off_before_it_names_any_piece_is_refused_and_no_older_answer_stands_in_its_place(real, tmp_path):
    d, t, rows, msgs, blocks, ids = real
    # change: the real transcript with one assistant message added at the end: its text is `{"pieces": [{"claims": [` (the cut falls before any
    # piece id), its stop_reason max_tokens; the real older whole answers stay as they are
    last = max(i for i, r in enumerate(rows) if r.get("type") == "assistant")
    extra = json.loads(json.dumps(rows[last]))
    extra["message"]["content"] = [{"type": "text", "text": '{"pieces": [{"claims": [{"line_start": 9'}]
    extra["message"]["stop_reason"] = "max_tokens"
    cut = write(tmp_path, [json.loads(json.dumps(r)) for r in rows] + [extra], "cut-nameless.jsonl")
    for i, pid in enumerate(ids):
        with pytest.raises(schema.Refused) as e:
            extract.take(cut, pieces_file(tmp_path, pid, f"p{i}"), tmp_path / f"o{i}.json")
        assert "cut off at the output limit" in str(e.value) and "names no piece" in str(e.value) and not (tmp_path / f"o{i}.json").exists()


def test_h2_a_doubled_entry_for_another_piece_does_not_refuse_the_asked_piece_and_a_doubled_asked_piece_is_refused(real, tmp_path):
    d, t, rows, msgs, blocks, ids = real
    one = only_first_message(rows, msgs)
    i, j = msgs[0]
    row = one[i - sum(1 for a, _ in msgs if a < i)]
    a, b = blocks[0]["pieces"][0], blocks[1]["pieces"][0]
    # change: the first message's text is ONE claims JSON holding the entries [A, B, B]: B (another piece) written twice
    row["message"]["content"][j]["text"] = json.dumps({"pieces": [a, b, b]})
    f = write(tmp_path, one, "abb.jsonl")
    got = extract.take(f, pieces_file(tmp_path, ids[0], "pa"), tmp_path / "oa.json")
    assert list(got) == [(ids[0], len(a["claims"]))] and got.also_held == [SHORT[1]]
    with pytest.raises(schema.Refused):
        extract.take(f, pieces_file(tmp_path, ids[1], "pb"), tmp_path / "ob.json")           # the asked piece itself written twice
