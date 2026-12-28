"""Scenario check of ACCESS-017: the plan for a leak.

Written by the architect. The text of docs/privacy.md is prepared and is not written here.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.page import Page, numbered, rows

PROVES = ["docs/privacy.md"]
ORDER = (
    "the hour",
    "Stop it",
    "new key",
    "about whom",
    "at risk",
    "72 hours",
    "Write down what happened",
    "Add a check",
)


def plan() -> str:
    """The part of the document."""
    return Page(PROVES[0]).part("Data or a key got out")


def order() -> str:
    """The steps that do not hold their words."""
    steps = numbered(plan())
    wrong = [words for words, step in zip(ORDER, steps, strict=False) if words not in step]
    return f"{len(steps)} steps, wrong {wrong}"


def main() -> int:
    """All scenarios of ACCESS-017."""
    cases = Cases()
    cases.same("S-ACCESS-017-1", "from stop to learn", found=order, expected="8 steps, wrong []")
    cases.same("S-ACCESS-017-2", "the message to the office", found=lambda: len(rows(plan())), expected=5)
    links = ("repair.md#a-key-has-to-be-changed", "repair.md#published-figures-are-wrong")
    cases.same(
        "S-ACCESS-017-3",
        "the links to the cases",
        found=lambda: [one for one in links if one not in plan()],
        expected=[],
    )
    cases.same("S-ACCESS-017-3", "names that lead nowhere", found=lambda: Page(PROVES[0]).lost(), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
