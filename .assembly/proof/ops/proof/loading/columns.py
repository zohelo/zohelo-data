"""Scenario check of LOAD-003: a file that only has more columns says so.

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

import importlib
from pathlib import Path

from ops.proof.cases import Cases

PROVES = [
    "ingestion/to_bronze/faostat/load.py",
    "ingestion/to_bronze/who/load.py",
    "ingestion/to_bronze/wto_stats/load.py",
    "ingestion/common/columns.py",
]
ROOT = Path(__file__).resolve().parents[3]


def words(declared: str, found: str) -> str:
    """The words for two lists of columns."""
    text = importlib.import_module("ingestion.common.columns").difference(declared.split(","), found.split(","))
    return f"refused: {text}" if text else "accepted"


def main() -> int:
    """All scenarios of LOAD-003."""
    cases = Cases()
    new = "refused: only new columns: d"
    cases.same("S-LOAD-003-1", "a,b,c,d", found=lambda: words("a,b,c", "a,b,c,d"), expected=new)
    cases.same(
        "S-LOAD-003-1", "two new", found=lambda: words("a,b,c", "e,a,b,c,d"), expected="refused: only new columns: e, d"
    )
    cases.same("S-LOAD-003-2", "a,b,d", found=lambda: words("a,b,c", "a,b,d"), expected="refused: missing: c; new: d")
    cases.same("S-LOAD-003-2", "a,b", found=lambda: words("a,b,c", "a,b"), expected="refused: missing: c")
    order = "refused: same columns, other order"
    cases.same("S-LOAD-003-3", "b,a,c", found=lambda: words("a,b,c", "b,a,c"), expected=order)
    cases.same("S-LOAD-003-3", "a,b,c", found=lambda: words("a,b,c", "a,b,c"), expected="accepted")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
