"""Scenario check of ACCESS-029: what is kept about persons, and what to do when one asks.

Written by the architect. The text of docs/privacy.md is prepared and is not written here.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.page import Page

PROVES = ["docs/privacy.md"]


def main() -> int:
    """All scenarios of ACCESS-029."""
    cases = Cases()
    cases.same("S-ACCESS-029-4", 'places with "@"', found=lambda: Page(PROVES[0]).text.count("@"), expected=0)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
