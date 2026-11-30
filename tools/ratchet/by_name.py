"""Find a loop's control file by the loop's name (the `loop:` field), in one folder of control files.

  python3 -m tools.ratchet.by_name --loop packet-graph-v1 [--folder tools/ratchet/programs]

Prints the path. The name must match a control file's `loop` exactly (no folding of case, no stripping, no path
parts); anything else is refused with the names that exist. It starts nothing and writes nothing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from tools.ratchet.program import load

FOLDER = Path(__file__).resolve().parent / "programs"


class NoSuchLoop(ValueError):
    pass


def control_file(name: str, folder=FOLDER) -> Path:
    folder = Path(folder)
    held = {}
    for p in sorted(folder.glob("*.md")):
        held[load(p).loop] = p
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or name not in held:
        raise NoSuchLoop(f"no control file in {folder} has the loop name {name!r}; the loops are: " + ", ".join(sorted(held)))
    return held[name]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--loop", required=True)
    ap.add_argument("--folder", default=str(FOLDER))
    a = ap.parse_args(argv)
    try:
        print(control_file(a.loop, a.folder))
    except NoSuchLoop as e:
        print(e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
