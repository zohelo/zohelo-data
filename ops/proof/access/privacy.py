"""Scenario check of ACCESS-016: what is kept about persons, and what to do when one asks.

Written by the architect. The text of docs/privacy.md is prepared and is not written here.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.page import Page, numbered, rows

PROVES = ["docs/privacy.md"]


def table() -> str:
    """The four places, each with a time and a reason."""
    found = rows(Page(PROVES[0]).part("What is kept about persons"))
    empty = sum(not cell for row in found for cell in row) + sum(len(row) != 4 for row in found)
    return f"{len(found)} rows, {empty} empty cells"


def steps() -> str:
    """The steps for a request."""
    found = numbered(Page(PROVES[0]).part("A person asks about their data"))
    lacks = [words for words in ("a copy", "one month") if not any(words in step for step in found)]
    return f"{'at least 6' if len(found) >= 6 else len(found)} steps, lacks {lacks}"


def main() -> int:
    """All scenarios of ACCESS-016."""
    cases = Cases()
    cases.same("S-ACCESS-016-1", "the first table", found=table, expected="4 rows, 0 empty cells")
    cases.same("S-ACCESS-016-2", "the steps for a request", found=steps, expected="at least 6 steps, lacks []")
    cases.same("S-ACCESS-016-3", "names that lead nowhere", found=lambda: Page(PROVES[0]).lost(), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
