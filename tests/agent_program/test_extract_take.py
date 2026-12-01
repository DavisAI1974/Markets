"""Ticket 28, point 1: `python3 -m tools.kgraph.extract take --transcript T --pieces P --out O` takes a reader's claims JSON from
its transcript, for exactly the pieces of the pieces file, and refuses where it is not that.

Real records only, read at a named markets-data commit (never from the working copy): the kept transcripts of reading scouts 478 to 482
(paper-trading-20261123/transcripts/run-04NN.jsonl.gz), the pieces files `prompt` wrote for them and the claims the main session took
from them by hand (graph/reads/run-04NN-DECISIONS-L*.json). The one case the real records do not hold (a transcript with no JSON in it
at all) sits apart at the foot of the file."""

import gzip
import json
import re
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import extract, schema

from .realrecords import PAPER, data_root

COMMIT = "e987663f"     # markets-data: the transcripts of runs 478 to 482 and every read file the main session took from them by hand
READS = "graph/reads"
RUNS = ("0478", "0479", "0480", "0481", "0482")


def show(root, rel):
    r = subprocess.run(["git", "-C", str(root), "show", f"{COMMIT}:{rel}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"{rel} is not at markets-data commit {COMMIT} in {root}")
    return r.stdout


def ls(root, rel):
    r = subprocess.run(["git", "-C", str(root), "ls-tree", "--name-only", f"{COMMIT}:{rel}"], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"{rel} is not at markets-data commit {COMMIT} in {root}")
    return r.stdout.split()


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    root = data_root()
    d = tmp_path_factory.mktemp("take")
    for run in RUNS:
        (d / f"run-{run}.jsonl.gz").write_bytes(show(root, f"{PAPER}/transcripts/run-{run}.jsonl.gz"))
    reads = {}
    for name in ls(root, READS):
        m = re.fullmatch(r"run-(04\d\d)-(DECISIONS-L\d+-\d+)\.pieces\.json", name)
        if m and m.group(1) in RUNS:
            (d / name).write_bytes(show(root, f"{READS}/{name}"))
            stored = name.replace(".pieces.json", ".json")
            reads[(m.group(1), m.group(2))] = (d / name, json.loads(show(root, f"{READS}/{stored}")))
    return d, reads


def test_the_reader_answer_of_every_real_piece_is_taken_as_the_main_session_took_it_and_each_pieces_count_is_printed(kept, tmp_path):
    d, reads = kept
    assert len(reads) == 9                                      # the nine pieces read by hand in this session
    for (run, piece), (pieces_file, stored) in sorted(reads.items()):
        out = tmp_path / f"{run}-{piece}.json"
        counts = extract.take(d / f"run-{run}.jsonl.gz", pieces_file, out)
        assert json.loads(out.read_text(encoding="utf-8")) == stored
        assert counts == [(p["piece"], len(p["claims"])) for p in stored["pieces"]]
        assert all(n > 0 for _, n in counts)


def test_the_command_line_prints_each_piece_with_the_claims_it_holds(kept, tmp_path, capsys):
    d, reads = kept
    pieces_file, stored = reads[("0481", "DECISIONS-L10944-11027")]
    rc = extract.main(["take", "--transcript", str(d / "run-0481.jsonl.gz"), "--pieces", str(pieces_file), "--out", str(tmp_path / "o.json")])
    out = capsys.readouterr().out
    assert rc == 0
    assert f"{stored['pieces'][0]['piece']}  claims {len(stored['pieces'][0]['claims'])}" in out


def test_run_482_first_piece_is_refused_its_transcript_holds_no_json_for_it(kept, tmp_path, capsys):
    d, reads = kept
    pieces_file, _ = reads[("0478", "DECISIONS-L11028-11110")]         # the piece 482 was given first: its pieces file is the one `prompt` wrote
    out = tmp_path / "o.json"
    with pytest.raises(schema.Refused) as e:
        extract.take(d / "run-0482.jsonl.gz", pieces_file, out)
    assert "L11028-L11110" in str(e.value) and "no message" in str(e.value) and "missing from it" in str(e.value)
    assert not out.exists()
    rc = extract.main(["take", "--transcript", str(d / "run-0482.jsonl.gz"), "--pieces", str(pieces_file), "--out", str(out)])
    assert rc == 2 and "REFUSED" in capsys.readouterr().err and not out.exists()


def test_json_for_a_piece_the_pieces_file_does_not_name_is_refused(kept, tmp_path):
    d, reads = kept
    pieces_file, _ = reads[("0478", "DECISIONS-L10627-10740")]
    out = tmp_path / "o.json"
    with pytest.raises(schema.Refused) as e:                              # run 480's transcript holds JSON for two other pieces
        extract.take(d / "run-0480.jsonl.gz", pieces_file, out)
    assert "not in the pieces file" in str(e.value) and ("L10844-L10943" in str(e.value) or "L11254-L11299" in str(e.value))
    assert not out.exists()


def test_a_piece_of_the_pieces_file_missing_from_the_json_is_refused(kept, tmp_path):
    d, reads = kept
    a, _ = reads[("0478", "DECISIONS-L10627-10740")]
    b, _ = reads[("0478", "DECISIONS-L11028-11110")]
    both = tmp_path / "both.pieces.json"
    both.write_text(json.dumps(json.loads(a.read_text()) + json.loads(b.read_text())), encoding="utf-8")
    out = tmp_path / "o.json"
    with pytest.raises(schema.Refused) as e:                              # run 478 answered each piece in its own message
        extract.take(d / "run-0478.jsonl.gz", both, out)
    assert "missing" in str(e.value)
    assert not out.exists()


# ---- the one case the real records do not hold -------------------------------------------------------------------------------------
def test_a_transcript_with_no_json_in_any_message_is_refused_for_that_reason(kept, tmp_path):
    d, reads = kept
    # change: run 480's real transcript with every assistant `text` block taken out (what is left is its thinking and its tool calls,
    # as in a reader that composed its answer in its thinking and wrote nothing); nothing else changed
    rows = []
    for ln in gzip.open(d / "run-0480.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(ln)
        c = (r.get("message") or {}).get("content")
        if r.get("type") == "assistant" and isinstance(c, list):
            r["message"]["content"] = [x for x in c if x.get("type") != "text"]
        rows.append(json.dumps(r))
    t = tmp_path / "bare.jsonl"
    t.write_text("\n".join(rows) + "\n", encoding="utf-8")
    pieces_file, _ = reads[("0480", "DECISIONS-L10844-10943")]
    with pytest.raises(schema.Refused) as e:
        extract.take(t, pieces_file, tmp_path / "o.json")
    assert "no message of the transcript is claims JSON at all" in str(e.value)


# ---- reviewer 485's points R1 to R3: real transcripts of runs 478 to 482 ---------------------------------------------------------------
STATED = {("0478", "L10627-L10740"): 149, ("0478", "L11028-L11110"): 124, ("0479", "L10741-L10843"): 157, ("0479", "L11186-L11253"): 146,
          ("0480", "L10844-L10943"): 180, ("0481", "L10944-L11027"): 143, ("0481", "L11111-L11185"): 130, ("0482", "L11300-L11345"): 138}


def test_r1_a_newer_json_for_other_pieces_is_passed_over_and_named_never_silently(kept, tmp_path, capsys):
    d, reads = kept
    first, _ = reads[("0478", "DECISIONS-L10627-10740")]
    got = extract.take(d / "run-0478.jsonl.gz", first, tmp_path / "o.json")           # run 478 answered L11028 in a LATER message
    assert len(got.passed_over) == 1 and got.passed_over[0][1][0].endswith("L11028-L11110") and got.passed_over[0][0] > 0
    capsys.readouterr()
    assert extract.main(["take", "--transcript", str(d / "run-0478.jsonl.gz"), "--pieces", str(first), "--out", str(tmp_path / "p.json")]) == 0
    said = capsys.readouterr().out
    assert "passed over a newer claims JSON (plain message" in said and "L11028-L11110" in said.split("passed over", 1)[1]
    later, _ = reads[("0478", "DECISIONS-L11028-11110")]
    assert extract.take(d / "run-0478.jsonl.gz", later, tmp_path / "q.json").passed_over == []      # the newest needs nothing passed over


def test_r3_the_count_the_hand_back_states_is_printed_beside_the_jsons_with_differs_where_they_differ(kept, tmp_path, capsys):
    d, reads = kept
    seen_differ = 0
    for (run, piece), (pieces_file, stored) in sorted(reads.items()):
        key = (run, piece.replace("DECISIONS-", "").replace("-", "-L", 1))
        out = tmp_path / f"{run}-{piece}.json"
        got = extract.take(d / f"run-{run}.jsonl.gz", pieces_file, out)
        pid, n = got[0]
        capsys.readouterr()
        extract.main(["take", "--transcript", str(d / f"run-{run}.jsonl.gz"), "--pieces", str(pieces_file), "--out", str(out)])
        line = capsys.readouterr().out.splitlines()[0]
        stated = got.stated[pid]
        assert stated is not None                                       # every one of the nine pieces had a count stated
        if key in STATED:
            assert stated == STATED[key], key
        assert (f"hand-back states {stated}  differs" in line) == (stated != n) and f"claims {n}  hand-back states {stated}" in line
        seen_differ += stated != n
    assert seen_differ >= 3                                              # the hand-backs of this session did state wrong counts


def cut_transcript(src, dest, keep_last_json_whole):
    """change: run 480's real transcript with the LAST plain message (its answer to L11254-L11299) cut in half and its stop_reason set to
    max_tokens (what a message cut off at the output limit is); nothing else changed"""
    rows = [json.loads(ln) for ln in gzip.open(src, "rt", encoding="utf-8")]
    last = max(i for i, r in enumerate(rows) if r.get("type") == "assistant" and any(x.get("type") == "text" for x in r["message"]["content"]))
    for x in rows[last]["message"]["content"]:
        if x.get("type") == "text":
            x["text"] = x["text"][:len(x["text"]) // 2]
    rows[last]["message"]["stop_reason"] = "max_tokens"
    dest.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_r2_a_message_cut_off_at_the_output_limit_is_its_own_refusal_for_the_piece_it_was_the_answer_for(kept, tmp_path):
    d, reads = kept
    t = tmp_path / "cut.jsonl"
    cut_transcript(d / "run-0480.jsonl.gz", t, False)
    pieces_file, _ = reads[("0480", "DECISIONS-L11254-11299")]          # the piece whose answer was cut
    with pytest.raises(schema.Refused) as e:
        extract.take(t, pieces_file, tmp_path / "o.json")
    assert "cut off at the output limit" in str(e.value) and "smaller pieces" in str(e.value) and "thinking" not in str(e.value)
    assert not (tmp_path / "o.json").exists()


def test_t1_a_whole_answer_for_one_piece_is_taken_whatever_became_of_the_readers_cut_off_answer_for_another_and_the_cut_one_is_named(kept, tmp_path, capsys):
    d, reads = kept
    t = tmp_path / "cut.jsonl"
    cut_transcript(d / "run-0480.jsonl.gz", t, False)                   # run 480: whole answer L10844-L10943, then L11254-L11299 cut off
    pieces_file, stored = reads[("0480", "DECISIONS-L10844-10943")]
    got = extract.take(t, pieces_file, tmp_path / "o.json")
    assert json.loads((tmp_path / "o.json").read_text(encoding="utf-8")) == stored
    assert len(got.cut_off) == 1 and got.cut_off[0][1] == ["L11254-L11299"] and got.cut_off[0][0] > 0
    capsys.readouterr()
    assert extract.main(["take", "--transcript", str(t), "--pieces", str(pieces_file), "--out", str(tmp_path / "p.json")]) == 0
    said = capsys.readouterr().out
    assert "cut off at the output limit" in said and "L11254-L11299" in said


# ---- T6: the count stated against EACH line range of a hand-back (the real figures of run 479's hand-back, written the other way round) ----
def handback_of(path):
    out = []
    for ln in gzip.open(path, "rt", encoding="utf-8"):
        r = json.loads(ln)
        c = (r.get("message") or {}).get("content")
        if r.get("type") == "assistant" and isinstance(c, list):
            out += [str((x.get("input") or {}).get("message", "")) for x in c if x.get("type") == "tool_use" and x.get("name") == "SubagentHandback"]
    return out


def test_t6_a_hand_back_that_states_two_ranges_and_two_counts_gives_each_piece_its_own_count_and_where_it_cannot_tell_nothing_is_stated(kept):
    d, reads = kept
    real = handback_of(d / "run-0479.jsonl.gz")
    assert real and "L10741-L10843" in real[-1] and "L11186-L11253" in real[-1]               # the real hand-back names both pieces
    wanted = [p["piece"] for k in (("0479", "DECISIONS-L10741-10843"), ("0479", "DECISIONS-L11186-11253")) for p in json.loads(reads[k][0].read_text())]
    assert extract._stated_counts(real, wanted) == {wanted[0]: 157, wanted[1]: 146}              # as it stands: the figures of STATED
    # change: the same two figures written as one statement over both ranges ("... and ...: 157 and 146 claims"), and with one count only
    together = ["Pieces L10741-L10843 and L11186-L11253: 157 and 146 claims. Tool calls: 12."]
    assert extract._stated_counts(together, wanted) == {wanted[0]: 157, wanted[1]: 146}
    assert extract._stated_counts(["L10741-L10843 and L11186-L11253: 157 claims"], wanted) == {wanted[0]: None, wanted[1]: None}
    assert extract._stated_counts(["L10741-L10843: no figure here; L11186-L11253: 146 claims"], wanted) == {wanted[0]: None, wanted[1]: 146}


def test_t7_run_482_answered_its_piece_twice_a_cut_off_newer_answer_never_lets_the_older_one_be_taken_in_its_place(kept, tmp_path):
    d, reads = kept
    pieces_file, stored = reads[("0482", "DECISIONS-L11300-11345")]
    rows = [json.loads(ln) for ln in gzip.open(d / "run-0482.jsonl.gz", "rt", encoding="utf-8")]
    texts = [i for i, r in enumerate(rows) if r.get("type") == "assistant" and any(x.get("type") == "text" and '"pieces"' in x["text"] for x in r["message"]["content"])]
    assert len(texts) == 2                                            # the real transcript holds an older and a newer answer for the same piece
    got = extract.take(d / "run-0482.jsonl.gz", pieces_file, tmp_path / "whole.json")
    assert json.loads((tmp_path / "whole.json").read_text(encoding="utf-8")) == stored and len(got.passed_over) == 0
    t = tmp_path / "cut.jsonl"
    cut_transcript(d / "run-0482.jsonl.gz", t, False)                  # change: the NEWER of the two answers cut in half and stopped at the output limit
    assert json.loads(t.read_text().splitlines()[texts[1]])["message"]["stop_reason"] == "max_tokens"
    with pytest.raises(schema.Refused) as e:
        extract.take(t, pieces_file, tmp_path / "o.json")
    assert "cut off at the output limit" in str(e.value) and not (tmp_path / "o.json").exists()      # the older, whole answer is not taken in its place


# ---- T9: scout 503 answered its two pieces in ONE JSON message (run 503's real transcript, markets-data c4162ae1) ----
C503 = "c4162ae1"


def test_t9_one_whole_message_holding_entries_for_two_pieces_gives_each_piece_its_own_entry_and_names_the_other(tmp_path, capsys):
    root = data_root()
    r = subprocess.run(["git", "-C", str(root), "show", f"{C503}:{PAPER}/transcripts/run-0503.jsonl.gz"], capture_output=True)
    if r.returncode:
        pytest.skip(f"run 503's transcript is not at markets-data commit {C503}")
    t = tmp_path / "run-0503.jsonl.gz"
    t.write_bytes(r.stdout)
    whole = None
    for ln in gzip.open(t, "rt", encoding="utf-8"):
        row = json.loads(ln)
        c = (row.get("message") or {}).get("content")
        if row.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                d = extract._claims_json_of(x["text"]) if x.get("type") == "text" else None
                if d and len(d["pieces"]) == 2:
                    whole = d
    assert whole is not None                                            # the real message: two pieces in ONE JSON
    ids = [p["piece"] for p in whole["pieces"]]
    for i, p in enumerate(whole["pieces"]):
        # change: the pieces file holds only the piece id (all `take` reads of it); the real pieces files were written by `prompt` outside git
        pf = tmp_path / f"p{i}.pieces.json"
        pf.write_text(json.dumps([{"piece": p["piece"]}]), encoding="utf-8")
        out = tmp_path / f"o{i}.json"
        got = extract.take(t, pf, out)
        taken = json.loads(out.read_text(encoding="utf-8"))
        assert [q["piece"] for q in taken["pieces"]] == [p["piece"]] and taken["pieces"][0]["claims"] == p["claims"]     # its own claims, none of the other's
        assert list(got) == [(p["piece"], len(p["claims"]))] and len(p["claims"]) > 0
        assert got.also_held == [ids[1 - i].rsplit("#", 1)[-1]]
        capsys.readouterr()
        assert extract.main(["take", "--transcript", str(t), "--pieces", str(pf), "--out", str(tmp_path / f"c{i}.json")]) == 0
        said = capsys.readouterr().out
        assert "the same message also held" in said and ids[1 - i].rsplit("#", 1)[-1] in said
    # the refusals that stay: the asked piece has no entry; the message is cut off; the same piece twice in the message
    other = tmp_path / "none.pieces.json"
    other.write_text(json.dumps([{"piece": ids[0].replace("#L", "#L9") }]), encoding="utf-8")         # change: a piece id the message holds no entry for
    with pytest.raises(schema.Refused):
        extract.take(t, other, tmp_path / "x.json")
    rows = [json.loads(ln) for ln in gzip.open(t, "rt", encoding="utf-8")]
    last = max(i for i, row in enumerate(rows) if row.get("type") == "assistant" and any(x.get("type") == "text" and '"pieces"' in x["text"] for x in row["message"]["content"]))
    dup = tmp_path / "dup.jsonl"
    cutt = tmp_path / "cut.jsonl"
    twice = json.loads(json.dumps(rows))
    for x in twice[last]["message"]["content"]:
        if x.get("type") == "text" and '"pieces"' in x["text"]:
            d = extract._claims_json_of(x["text"])
            d["pieces"].append(d["pieces"][0])                             # change: the first piece's entry written twice in the message
            x["text"] = json.dumps(d)
    dup.write_text("\n".join(json.dumps(r_) for r_ in twice) + "\n", encoding="utf-8")
    pf0 = tmp_path / "p0.pieces.json"
    with pytest.raises(schema.Refused):
        extract.take(dup, pf0, tmp_path / "y.json")
    for x in rows[last]["message"]["content"]:
        if x.get("type") == "text" and '"pieces"' in x["text"]:
            x["text"] = x["text"][:len(x["text"]) // 2]
    rows[last]["message"]["stop_reason"] = "max_tokens"                    # change: the message cut in half and stopped at the output limit
    cutt.write_text("\n".join(json.dumps(r_) for r_ in rows) + "\n", encoding="utf-8")
    with pytest.raises(schema.Refused) as e:
        extract.take(cutt, pf0, tmp_path / "z.json")
    assert "cut off" in str(e.value)


def test_h3_two_asked_pieces_of_two_documents_with_one_line_range_are_not_given_one_figure(kept):
    d, reads = kept
    real = handback_of(d / "run-0479.jsonl.gz")
    a = [p["piece"] for p in json.loads(reads[("0479", "DECISIONS-L10741-10843")][0].read_text())][0]
    # change: a second asked piece with the same line range in ANOTHER document (the path of the first piece's id changed to another file)
    b = a.replace("ROOT_GAMEPLAN_DECISIONS.md", "ANOTHER_DOCUMENT.md")
    assert a != b
    assert extract._stated_counts(real, [a]) == {a: 157}                                      # alone, the hand-back's figure is the piece's
    assert extract._stated_counts(real, [a, b]) == {a: None, b: None}                          # the range is in two documents: no one figure for both
