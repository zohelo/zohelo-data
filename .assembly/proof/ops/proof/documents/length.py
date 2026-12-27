"""Scenario check of DOCS-009: no program file is longer than 500 lines.

Written by the architect before the code. Settled here for the coder:

- ops/checks/length.py has `check_pull_request(root: Path) -> list[str]` (.assembly/agreed/ops/runs/find_rules.py) with
  one text per file that is too long: "<file>: 501, the limit is 500", in the order of the files.
- A program file ends in .py, .sql, .ts, .tsx, .js, .mjs, .css or .sh. Folders whose name begins with a dot, and
  node_modules, dist, target and __pycache__ are left out. A file named under "generated" in
  .spec-engine/changes/zohelo-data/design.json, or in a folder named there, is written by a tool and not counted;
  without that file nothing is left out for this reason.
- Every line counts, also an empty one and a last one without a line break. There is no list of exceptions.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
import tempfile

from ops.proof.cases import Cases

PROVES = ["ops/checks/length.py"]
ROOT = Path(__file__).resolve().parents[3]
DESIGN = ".spec-engine/changes/zohelo-data/design.json"


def faults(files: dict[str, int], generated: tuple[str, ...] | None = None, last: str = "\n") -> str:
    """What is refused in a folder with files of this many lines."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, lines in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("x = 'ż'\n" * (lines - 2) + "\nx = 1" + last, encoding="utf-8")
        if generated is not None:
            (root / DESIGN).parent.mkdir(parents=True)
            (root / DESIGN).write_text(json.dumps({"generated": list(generated)}))
        found = importlib.import_module("ops.checks.length").check_pull_request(root)
    return "refused: " + "; ".join(found) if found else "passes"


def longest() -> str:
    """The files of this repository that are too long."""
    found = importlib.import_module("ops.checks.length").check_pull_request(ROOT)
    return "500 or fewer" if not found else f"{len(found)} files: {found[:5]}"


def main() -> int:
    """All scenarios of DOCS-009."""
    cases = Cases()
    first, third = "S-DOCS-009-1", "S-DOCS-009-3"
    one = "refused: ops/a.py: 501, the limit is 500"
    cases.same(
        first,
        "501",
        found=lambda: faults({"ops/a.py": 501}).replace("ops/a.py: ", ""),
        expected="refused: 501, the limit is 500",
    )
    cases.same(first, "with its name", found=lambda: faults({"ops/a.py": 501, "ops/b.py": 9}), expected=one)
    cases.same(first, "500", found=lambda: faults({"ops/a.py": 500}), expected="passes")
    cases.same(first, "500, no line break at the end", found=lambda: faults({"a.py": 500}, last=""), expected="passes")
    cases.same(first, "501, no line break at the end", found=lambda: faults({"ops/a.py": 501}, last=""), expected=one)
    kinds = [f"a/{name}" for name in ("a.css", "b.js", "c.mjs", "d.py", "e.sh", "f.sql", "g.ts", "h.tsx")]
    cases.same(
        first,
        "every kind of program, in order",
        found=lambda: faults(dict.fromkeys(reversed(kinds), 600)),
        expected="refused: " + "; ".join(f"{name}: 600, the limit is 500" for name in kinds),
    )
    cases.same("S-DOCS-009-2", "longest", found=longest, expected="500 or fewer")
    lock = "portal/app/package-lock.json"
    cases.same(
        third,
        "package-lock.json",
        found=lambda: faults({lock: 900}).replace("passes", "not counted"),
        expected="not counted",
    )
    cases.same(
        third,
        "documents, lists and settings",
        found=lambda: faults({"docs/a.md": 900, "warehouse/seeds/a.csv": 900, "b.yaml": 900}),
        expected="passes",
    )
    cases.same(
        third,
        "a program named in the design, and a folder",
        found=lambda: faults({"a/made.ts": 900, "b/c/made.py": 900, "a/own.ts": 900}, ("a/made.ts", "b/c")),
        expected="refused: a/own.ts: 900, the limit is 500",
    )
    cases.same(
        third,
        "installed packages and what a build leaves",
        found=lambda: faults(
            {f"x/{name}/a.js": 900 for name in ("node_modules", "dist", "target", "__pycache__", ".venv")}
        ),
        expected="passes",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
