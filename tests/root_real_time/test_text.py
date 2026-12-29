"""THE TEXT RULE of `root_real_time/` (the plan's C1 and M4), read with `ast`: its own text opens nothing, takes from
`root/` only constants and word lists by name in `names.py`, and from `crypto_ng` only `reads` and `line`. It is a rule
on the text; the wall is the folder the feed is given. It holds beside it what `tests/root/test_tape.py` (120 to 131)
holds for a calculation module: none of its words stands anywhere in the text, and no built-in `open(`."""
import ast
import importlib
import inspect
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "root_real_time"
NEVER = ("pyarrow", "pandas", "pathlib", "os", "io", "glob", "shutil", "gzip", "json", "root.tape", "root.store")
# the words of tests/root/test_tape.py 123 to 126: the raw readers, and opening a stored file
WORDS = ("DBNStore", "read_week", "TapeFolder", ".ticks(", "tape.ticks", ".records", "dbn.zst", "parquet", "pyarrow",
         "read_table", "stored_row_files", "glob", "Path", "read_text", "read_bytes")
OPENS = re.compile(r"(?<![\w.])open\(")
TAKEN = {"root.calendar": {"NS_PER_SECOND", "OPEN_EASTERN", "HALT_EASTERN"},
         "root.crypto_ng_tick": {"BUY", "SELL", "TRADE"},
         "root.fitting_counts": {"EMPTY", "SIGN_WORDS", "BACK_OF_NOT_CLOSED"},
         "root.fitting_walk": {"A_TRADE", "AT_ORIGIN", "FLIPS", "LEAVING", "NO_LIFE", "NONE_YET", "NOT_FLIPS", "NOT_HERE"},
         "root.leg_renders": {"LINES"},
         "root.look_ahead": {"CLEAR", "LEVELS", "FLOW_SECONDS"},
         "root.stack_layers": {"AT_THE_ORIGIN_WORDS", "WAYS_AT_THE_ORIGIN"},
         "root.swing_bails": {"STANDS"},
         "root.swing_fitting": {"FIGURES", "FORMS", "MEAN", "NO_LOW", "NOT_SEEN", "WITH", "BACK_OF", "EXTREME", "HOLD_STATES",
                               "LOW_IS", "TO"},
         "root.swing_lows": {"STEP_UNIT", "LEVEL_WORDS", "NO_LOW", "NO_LOW_OPENING"},
         "root.swing_trades": {"KINDS", "NO_START", "ORDER", "OUT_NAMES"},
         "root.swing_turns": {"LINES"}}
OURS = {p.name if p.is_dir() else p.stem for p in REPO.iterdir()
        if (p.is_dir() and any(p.glob("*.py"))) or p.suffix == ".py"}


def under(module: str, name: str) -> bool:
    return module == name or module.startswith(name + ".")


def faults(text: str, file: str) -> list:
    found = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Name) and f.id in ("open", "__import__", "eval", "exec")) or (isinstance(f, ast.Attribute) and f.attr == "open"):
                found.append(f"line {node.lineno}: a call named open (or one that reaches an import)")
        if isinstance(node, ast.Import):
            modules = [(a.name, None) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [(node.module, [a.name for a in node.names])]
        else:
            continue
        for module, names in modules:
            full = [module] + [f"{module}.{n}" for n in names or []]
            if any(under(m, bad) for m in full for bad in NEVER):
                found.append(f"line {node.lineno}: {module} {names or ''} may not be imported")
            top = module.split(".")[0]
            if top == "importlib":
                found.append(f"line {node.lineno}: importlib")
            elif top == "root":
                if file != "names.py" or names is None or module not in TAKEN or not set(names) <= TAKEN[module]:
                    found.append(f"line {node.lineno}: from root only the listed names, in names.py: {module} {names}")
            elif top == "crypto_ng":
                if module != "crypto_ng.tick" or names is None or not set(names) <= {"reads", "line"}:
                    found.append(f"line {node.lineno}: from crypto_ng only reads and line: {module} {names}")
            elif top in OURS:
                found.append(f"line {node.lineno}: another package of this repository: {module}")
    return found


def test_the_package_keeps_the_text_rule():
    files = sorted(PACKAGE.rglob("*.py"))
    assert PACKAGE / "names.py" in files
    for path in files:
        assert faults(path.read_text(), path.relative_to(PACKAGE).as_posix()) == [], path.name


def words_in(text: str) -> list:
    return [w for w in WORDS if w in text] + OPENS.findall(text)


def test_no_word_of_a_reader_stands_in_the_package():
    files = sorted(PACKAGE.rglob("*.py"))
    assert len(files) >= 5
    for path in files:
        assert words_in(path.read_text()) == [], path.name
    for text in [f"x = '{w}'" for w in WORDS] + ["open('x')", "f = open(name)"]:
        assert words_in(text), text


def test_every_name_taken_from_root_is_a_constant_or_a_word_list_written_there():
    assert "root" in OURS and "crypto_ng" in OURS
    for module, names in TAKEN.items():
        loaded = importlib.import_module(module)
        written = set()
        for node in ast.parse(Path(loaded.__file__).read_text()).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    written |= {t.id for t in ast.walk(target) if isinstance(t, ast.Name)}
        for name in names:
            assert name.isupper() and name in written, f"{module}.{name} is not written there in capitals"
            value = getattr(loaded, name)
            assert not (inspect.isclass(value) or inspect.isroutine(value) or inspect.ismodule(value)), f"{module}.{name}"


def test_the_rule_refuses_what_it_names():
    for text, file in (("import pyarrow.parquet", "door.py"), ("from pathlib import Path", "door.py"), ("open('x')", "door.py"),
                       ("from root import tape", "names.py"), ("from root.swing_lows import the_starts", "names.py"),
                       ("from root.swing_lows import STEP_UNIT", "door.py"), ("import root.swing_lows", "names.py"),
                       ("from crypto_ng.tick import turns", "lines.py"), ("from odcore import leakage", "door.py")):
        assert faults(text, file), text
