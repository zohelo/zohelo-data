"""Scenario check of DOCS-013: the step lists of ops/README.md have moved to docs/repair.md.

Written by the architect. The text of ops/README.md is prepared and is not written here.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.page import Page

PROVES = ["ops/README.md"]
OLD = ("Scheduler clock runbook", "Key rotation runbook")
COMMANDS = ("args=deploy", "args=status", "args=pause", "args=resume", "scheduler_trigger")


def left() -> str:
    """What the old file still holds."""
    text = Page(PROVES[0]).text
    return f"{sum(text.count(words) for words in OLD)} places, {text.count('](../docs/repair.md')} link"


def lost() -> list[str]:
    """The commands of the old lists that the new one does not name."""
    text = Page("docs/repair.md").text
    return [word for word in COMMANDS if word not in text]


def main() -> int:
    """Both scenarios of DOCS-013."""
    cases = Cases()
    cases.same("S-DOCS-013-1", "the two lists", found=left, expected="0 places, 1 link")
    cases.same("S-DOCS-013-2", "commands that are lost", found=lost, expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
