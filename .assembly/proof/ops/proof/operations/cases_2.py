"""Scenario check of OPER-078: one case, one heading.

Written by the architect. The text of docs/repair.md is prepared and is not written here.
"""

from __future__ import annotations

import re

from ops.proof.cases import Cases
from ops.proof.page import Page

PROVES = ["docs/repair.md"]


def values() -> str:
    """Accounts, and long words that look like the value of a key."""
    text = Page(PROVES[0]).text
    keys = re.findall(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{24,}\b", text)
    return f"{text.count('@')} accounts, keys {keys}"


def main() -> int:
    """All scenarios of OPER-078."""
    cases = Cases()
    cases.same("S-OPER-078-4", "values of keys, accounts", found=values, expected="0 accounts, keys []")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
