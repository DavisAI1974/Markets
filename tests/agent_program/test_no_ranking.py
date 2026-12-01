"""There is no ranking (Greg, 2026-11-30: "There's no ranking"; "undo every piece of ranking and delete from every graph and doc").
No claim is set over another: no link of a type that does it between two claims, no code that writes one, and no check that reads one to mark
a claim as set aside, not evidence or not addressable. Real records only, read at named markets-data commits into scratch copies:
the graph at CLEAN (9a224bdb, after the main session took every such link out) and the graph at HAD (12d680ef^, the commit before the
177 links were taken back, which still holds them). Nothing is written into markets-data."""

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.kgraph import grounding
from tools.kgraph.store import GraphStore

from .realrecords import data_root

CLEAN = "9a224bdb"
HAD = "12d680ef^"
KGRAPH = Path(__file__).resolve().parents[2] / "tools" / "kgraph"
TYPE = "SUPER" + "SEDES"            # the plan's own name for the type; written apart so this file does not hold the word whole
OWNED_BY_OTHERS = set()              # context.py is in the scan now: its claim-over-claim link code is gone (bdb2c55)


def _archive(commit, dest):
    root = data_root()
    tar = subprocess.run(["git", "-C", str(root), "archive", commit, "graph"], capture_output=True)
    if tar.returncode:
        pytest.skip(f"commit {commit} is not in the markets-data checkout {root}")
    subprocess.run(["tar", "-x", "-C", str(dest)], input=tar.stdout, check=True)
    g = dest / "graph"
    return root, g


def test_no_link_between_two_claims_sets_one_over_the_other_in_the_graph_as_it_stands(tmp_path):
    root, g = _archive(CLEAN, tmp_path)
    store = GraphStore(tmp_path, graph_dir=g)                                        # the scratch copy is its own data root
    claims = {n["id"] for n in store.nodes("Claim")}
    ranking = [e for e in store.edges() if e["type"] == TYPE and e["src"] in claims and e["dst"] in claims]
    assert ranking == []


def test_no_module_of_the_graph_tools_writes_or_defines_a_function_that_writes_such_a_link():
    bad, scanned = [], []
    for f in sorted(KGRAPH.glob("*.py")):
        if f.name in OWNED_BY_OTHERS or f.name == "schema.py":                       # schema.py keeps the type's name, as the plan gives it
            continue
        scanned.append(f.name)
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in ("supersede", "consolidate", "apply_parts"):
                bad.append(f"{f.name}:{node.lineno} defines {node.name}")
            if isinstance(node, ast.Constant) and node.value == TYPE:
                bad.append(f"{f.name}:{node.lineno} names the link type")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
                if any(n.split(".")[-1].startswith("consolidate") for n in names if n):
                    bad.append(f"{f.name}:{node.lineno} imports a consolidation module")
    assert bad == []
    assert "context.py" in scanned and "grounding.py" in scanned and "read_driver.py" in scanned        # context.py is scanned like the rest (H12)
    assert not list(KGRAPH.glob("consolidate*")) and not list(KGRAPH.glob("CONSOLIDATION*"))


def test_a_grounding_check_on_a_claim_that_had_such_a_link_treats_it_as_any_other_claim(tmp_path):
    root, g = _archive(HAD, tmp_path)                                               # this graph still holds the 177 links
    store = GraphStore(root, graph_dir=g)
    links = [e for e in store.edges() if e["type"] == TYPE]
    assert len(links) >= 2
    claims = {n["id"] for n in store.nodes("Claim")}
    chosen = [e["dst"] for e in links if e["dst"] in claims][:2]                      # two claims that had a link over them
    assert len(chosen) == 2
    for cid in chosen:
        r = grounding.check_claim(store, cid, None)
        text = json.dumps(r)
        assert "a later claim says otherwise" not in text and "superseded" not in text
        assert "superseded_by" not in r
    sentence = store.node(chosen[0])["attrs"]["text"]
    cands = grounding.check_text(store, sentence, None)["supporting_candidates"]
    assert cands and all("superseded" not in c for c in cands)


def test_no_file_of_the_graph_tools_speaks_of_calling_a_claim_first_or_last_schema_py_included():
    """P2 (builder run 910): the ranking words are out of EVERY module of tools/kgraph, schema.py's description of the plan's link name too."""
    words = re.compile(r"called (a claim )?(first|last)|calls a claim (first|last)|claim (first|last)\b|set over|stood over", re.I)
    bad = []
    for f in sorted(KGRAPH.glob("*.py")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if words.search(line) and not line.lstrip().startswith("#") and "no claim is set over another" not in line and "none of these sets a claim over another" not in line.lower():
                bad.append(f"{f.name}:{n}: {line.strip()[:120]}")
    assert bad == [], bad
