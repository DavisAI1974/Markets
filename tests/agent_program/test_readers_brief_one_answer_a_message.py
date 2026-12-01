"""Ticket 28, G1 (builder run 910): the readers' brief says that a tool call stands between two answers.

The record: of the readers 561 to 632 of the first half of the graph build (their kept transcripts at markets-data 40467cc7,
paper-trading-20261123/transcripts/run-NNNN.jsonl.gz, each answering three pieces), thirteen wrote a message that holds MORE THAN ONE
whole claims JSON block (the performance auditors 711 to 713 counted about a third of the readers not keeping one piece a message).
The brief they were given (`extract.BRIEF_HEAD`, the head of every brief `plan-read` and `extract prompt` write) said "Return JSON
only" and nothing about a message or a tool call. The check reads that real record, then the brief's own words."""

import gzip
import json
import subprocess

import pytest

from tools.kgraph import extract

from .realrecords import PAPER, data_root

COMMIT = "40467cc7"
READERS = [f"{n:04d}" for n in range(561, 633)]


def transcript(root, run):
    r = subprocess.run(["git", "-C", str(root), "show", f"{COMMIT}:{PAPER}/transcripts/run-{run}.jsonl.gz"], capture_output=True)
    return gzip.decompress(r.stdout).decode("utf-8") if r.returncode == 0 else None


def test_the_real_readers_wrote_messages_of_several_answers_the_brief_they_had_does_not_forbid_it_the_brief_now_does():
    root = data_root()
    several, read = [], 0
    for run in READERS:
        text = transcript(root, run)
        if text is None:
            continue
        read += 1
        for ln in text.splitlines():
            row = json.loads(ln)
            c = (row.get("message") or {}).get("content")
            if row.get("type") == "assistant" and isinstance(c, list):
                for x in c:
                    if x.get("type") == "text" and len(extract._claims_blocks_of(x["text"])[0]) > 1:
                        several.append(run)
    if read < 40:
        pytest.skip(f"only {read} of the reader transcripts are at markets-data {COMMIT}")
    assert len(set(several)) == 13 and "0621" in several                  # the record: thirteen readers wrote a message of several answers
    head = " ".join(extract.BRIEF_HEAD.split())
    for words in ("ONE message", "the whole JSON for that piece and nothing else", "make a tool call", "Read the brief file of the next piece",
                  "BEFORE you write the next answer", "two answers never share a message", "never put the JSON of two pieces in one message"):
        assert words in head, words
