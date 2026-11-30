"""Ticket 28, point 4: the manual's "A new reader's run, step by step" names the kept commands, in the order the main session runs them, and
every flag it gives a command is one that command's own parser has (read from the parser's --help, not from this file's own list)."""

import importlib
import re
from pathlib import Path

import pytest

TEXT = (Path(__file__).resolve().parents[2] / "tools" / "README_AGENT_PROGRAM.md").read_text(encoding="utf-8")
SECTION = TEXT.split("## A new reader's run, step by step", 1)[1].split("\n## ", 1)[0]
FLAT = re.sub(r"\s+", " ", SECTION)
SPANS = re.findall(r"`(python3 -m tools\.kgraph\.(\w+)(?: (\w+))?([^`]*))`", SECTION, re.S)


def help_of(mod, verb, capsys):
    m = importlib.import_module(f"tools.kgraph.{mod}")
    with pytest.raises(SystemExit):
        m.main([verb, "--help"])
    return capsys.readouterr().out


def test_the_steps_name_the_kept_commands_in_the_order_they_are_run():
    names = ("extract prompt", "extract take", "ingest_agent_runs", "extract load", "extract coverage", "consolidate brief", "consolidate apply", "consolidate status")
    at = [FLAT.find(x) for x in names]
    assert -1 not in at and at == sorted(at) and "--max-bytes" in FLAT


def test_every_flag_the_manual_gives_a_command_is_one_of_its_parser(capsys):
    seen = 0
    for _, mod, verb, rest in SPANS:
        if verb not in ("prompt", "take", "load", "brief", "apply", "status", "coverage"):
            continue
        flags = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", rest))
        helped = help_of(mod, verb, capsys)
        for f in flags:
            assert f in helped, f"{mod} {verb}: the manual gives {f}, its parser does not have it"
            seen += 1
    assert seen >= 12


def test_the_two_faults_and_what_catches_them_are_said_in_the_manual():
    assert "composed its JSON in its thinking" in FLAT and "no message of the transcript is claims JSON" in FLAT
    assert "wrong count" in FLAT and "extract take" in FLAT


def test_the_manual_says_what_take_does_with_a_wrong_count_a_cut_off_answer_and_the_stored_cut():
    assert 'the word "differs"' in FLAT and "does not refuse for that" in FLAT and "by refusing" not in FLAT.split("Two faults")[0]
    assert "cut off at the output limit" in FLAT and "stored cut" in FLAT and "--cut" in FLAT and "refuses to overwrite" in FLAT


def test_the_manual_names_the_three_driver_commands_and_their_flags(capsys):
    text = TEXT.split("## A whole document in three commands", 1)[1].split("\n## ", 1)[0]
    flat = re.sub(r"\s+", " ", text)
    for verb in ("plan-read", "take-all", "load-all"):
        assert f"read_driver {verb}" in flat
    for verb, flags in (("plan-read", ("--doc", "--max-bytes", "--out", "--readers", "--first-run", "--only-unread")),
                        ("take-all", ("--dir", "--transcripts", "--out")), ("load-all", ("--dir", "--reads"))):
        helped = help_of("read_driver", verb, capsys)
        assert all(f in flat and f in helped for f in flags), verb


def test_the_manual_names_the_three_consolidation_driver_commands_their_flags_and_the_reader_brief(capsys):
    text = TEXT.split("## The consolidation of many reads in three commands", 1)[1].split("\n## ", 1)[0]
    flat = re.sub(r"\s+", " ", text)
    for verb, flags in (("plan", ("--reads", "--max-bytes", "--parts-per-reader", "--out", "--first-run")),
                        ("take-all", ("--dir", "--transcripts", "--out")), ("apply-all", ("--dir", "--reads"))):
        assert f"consolidate_driver {verb}" in flat
        helped = help_of("consolidate_driver", verb, capsys)
        assert all(f in flat and f in helped for f in flags), verb
    assert "CONSOLIDATION_READER_BRIEF.md" in flat and '"part": K' in flat
    brief = (Path(__file__).resolve().parents[2] / "tools/kgraph/CONSOLIDATION_READER_BRIEF.md").read_text(encoding="utf-8")
    assert '"part"' in brief and "80 words" in brief and "reader-run-" in brief and "ONE reply" in brief


def test_the_reader_brief_says_one_object_a_part_each_with_its_key_and_never_a_part_split_over_two_messages():
    brief = re.sub(r"\s+", " ", (Path(__file__).resolve().parents[2] / "tools/kgraph/CONSOLIDATION_READER_BRIEF.md").read_text(encoding="utf-8"))
    assert "One object a part, every object with its \"part\" key" in brief and "NEVER split a part over two messages" in brief
    assert "several objects one after another in ONE reply" in brief and "loses only the object it was cut in" in brief
    flat = re.sub(r"\s+", " ", TEXT)
    assert "object by object with a JSON decoder" in flat
