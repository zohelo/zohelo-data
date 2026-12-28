"""Scenario check of OPER-045: one case, one heading.

Written by the architect. The text of docs/repair.md is prepared and is not written here.
"""

from __future__ import annotations

import re

from ops.proof.cases import Cases
from ops.proof.page import Page, numbered

PROVES = ["docs/repair.md"]
HEADINGS = [
    "A publisher does not answer",
    "A source fails",
    "A file was refused",
    "A table does not build",
    "Nothing runs any more",
    "The limit of requests is reached",
    "Leftovers would remove too much",
    "The portal does not answer",
    "An address is open without sign-in",
    "Many refused sign-ins",
    "An account is added or taken off",
    "A key has to be changed",
    "A part has a known weakness",
    "Published figures are wrong",
    "Everything is lost",
    "A rule about the data fails",
    "A table cannot be made again from its files",
    "The private way to report is closed",
    "The lock on original files is missing",
    "The second copy stops",
]


def parts() -> list[str]:
    """The cases that lack one of the three parts, or whose steps are not numbered."""
    page, wrong = Page(PROVES[0]), []
    for heading in page.headings():
        text = page.part(heading)
        found = re.fullmatch(
            r"\s*\*\*Look:\*\* \S.*?\n\n\*\*Do:\*\*\n(.*?)\n\n\*\*Done when:\*\* \S.*", text, re.DOTALL
        )
        if not found or not numbered(found[1]):
            wrong.append(heading)
    return wrong


def main() -> int:
    """All scenarios of OPER-045."""
    cases = Cases()
    cases.same("S-OPER-045-1", "the 20 cases", found=lambda: Page(PROVES[0]).headings(), expected=HEADINGS)
    cases.same("S-OPER-045-2", "cases without the three parts", found=parts, expected=[])
    cases.same("S-OPER-045-3", "names that lead nowhere", found=lambda: Page(PROVES[0]).lost(), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
