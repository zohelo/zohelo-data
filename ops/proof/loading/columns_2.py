"""Scenario check of LOAD-019: a file that only has more columns says so.

Written by the architect before the code. It gives small files to the programs that read who, faostat and wto_stats,
and runs the rule on small repositories with a branch. What it relies on:

    ingestion/common/columns.py   difference(declared: list[str], found: list[str]) -> str
                                      "" when both are the same, "only new columns: d", "missing: c; new: d" (or one of
                                      the two parts alone when only columns are missing) or "same columns, other order";
                                      names in the order of their list, joined by ", "
                                  check_pull_request(root: Path) -> list[str]   (OPER-037)
                                      prints "<n> programs compare columns by themselves" and below it their paths, one
                                      a line; refuses those that the pull request adds or changes
    decode() of the three programs raises ValueError with these words. Columns that a file may lack, such as the two
    Source columns of faostat, are no difference
    compares by itself   a Python file in ingestion/to_bronze with an "if" that compares a name with "header", "column"
                         or "field" in it (any case) and raises an error below it
    changed              what differs from the point where the branch left origin/main, or origin/<GITHUB_BASE_REF> when
                         that name is set
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path

from ops.proof.branch import Branch
from ops.proof.cases import Cases

PROVES = [
    "ingestion/to_bronze/faostat/load.py",
    "ingestion/to_bronze/who/load.py",
    "ingestion/to_bronze/wto_stats/load.py",
    "ingestion/common/columns.py",
]
ROOT = Path(__file__).resolve().parents[3]
OWN = 'HEADER = ["a"]\n\n\ndef decode(names):\n    if names != HEADER:\n        raise ValueError(f"{names}")\n'
SHARED = "from ingestion.common import columns\n\n\ndef decode(names):\n    return columns.difference(['a'], names)\n"
ROWS = 'def decode(rows, expected):\n    if rows != expected:\n        raise ValueError("rows are missing")\n'


def rule(changes: dict[str, str]) -> tuple[list[str], list[str]]:
    """The refusals and the printed lines for a branch with these changes."""
    before = {f"ingestion/to_bronze/{name}/load.py": OWN for name in ("one", "two")}
    before |= {"ingestion/to_bronze/three/load.py": SHARED, "ingestion/to_bronze/four/load.py": ROWS}
    check = importlib.import_module("ingestion.common.columns").check_pull_request
    printed = io.StringIO()
    with Branch(before) as branch:
        for name, text in changes.items():
            branch.write(name, text)
        with contextlib.redirect_stdout(printed):
            faults = check(branch.root)
    return faults, [line.strip() for line in printed.getvalue().splitlines() if line.strip()]


def listed() -> str:
    """The list and what a change does."""
    faults, lines = rule({"ingestion/to_bronze/one/load.py": OWN + "\nMORE = 1\n"})
    names = ["ingestion/to_bronze/one/load.py", "ingestion/to_bronze/two/load.py"]
    if lines != ["2 programs compare columns by themselves", *names]:
        return str(lines)
    return f"listed; changed one: {'refused' if len(faults) == 1 and names[0] in faults[0] else faults}"


def refusals(changes: dict[str, str]) -> int:
    """How many programs are refused."""
    return len(rule(changes)[0])


def main() -> int:
    """All scenarios of LOAD-019."""
    cases = Cases()
    cases.same("S-LOAD-019-4", "today about 60", found=listed, expected="listed; changed one: refused")
    one = "ingestion/to_bronze/one/load.py"
    cases.same("S-LOAD-019-4", "a changed one that no longer does", found=lambda: refusals({one: SHARED}), expected=0)
    cases.same(
        "S-LOAD-019-4",
        "a new one that does",
        found=lambda: refusals({"ingestion/to_bronze/five/load.py": OWN}),
        expected=1,
    )
    cases.same("S-LOAD-019-4", "another file is changed", found=lambda: refusals({"README.md": "x"}), expected=0)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
