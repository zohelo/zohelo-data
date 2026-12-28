"""Scenario check of ACCESS-007: the credit line names the publisher, the day and what we changed.

Written by the architect before the code. The terms come from ops/access/terms_for.py (ACCESS-006); stand-ins give them
here in its agreed form: "credit_en" and "credit_pl" are the beginning of the line, as "Source: GUS".
"""

from __future__ import annotations

import importlib
from typing import Any

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["ops/access/credit.py"]
NAMES = {"gus": "GUS", "eurostat": "Eurostat"}
DAY = "2026-12-23"
EUROSTAT = "Source: Eurostat, downloaded 23 Dec 2026, averaged by zohelo-data."


def terms_for(source: str, dataset: str = "", area: str = "", root: object = None) -> dict[str, Any] | None:
    """The terms of the two publishers in this check; None for one whose terms are not settled."""
    if source not in NAMES:
        return None
    return {
        "key": f"terms_{source}",
        "credit_en": f"Source: {NAMES[source]}",
        "credit_pl": f"Źródło: {NAMES[source]}",
        "changes_must_be_stated": True,
        "commercial": True,
        "owner": "",
    }


def line(language: str, source: str, taken: str = DAY, **more: str) -> str:
    """The credit line in one language."""
    with stand_in("ops.access.terms_for", terms_for=terms_for):
        return str(importlib.import_module("ops.access.credit").credit(source, taken, **more)[language])


def polish_change() -> str:
    """The Polish line of a converted value has more than the unchanged one, names us and holds no English word."""
    plain, changed = line("pl", "gus"), line("pl", "gus", changed="converted")
    good = changed.startswith(f"{plain}, ") and "zohelo-data" in changed and "converted" not in changed
    return "complete in Polish" if good else changed


def main() -> int:
    """All scenarios of ACCESS-007."""
    cases = Cases()
    unchanged = "Source: GUS, downloaded 23 Dec 2026"
    cases.same("S-ACCESS-007-1", "GUS, 2026-12-23", found=lambda: line("en", "gus"), expected=unchanged)
    cases.same(
        "S-ACCESS-007-1",
        "a day with one digit",
        found=lambda: line("en", "gus", "2027-01-05"),
        expected="Source: GUS, downloaded 5 Jan 2027",
    )
    cases.same(
        "S-ACCESS-007-2",
        "thousand to persons",
        found=lambda: line("en", "gus", changed="converted").replace(unchanged, "..."),
        expected="..., converted by zohelo-data",
    )
    cases.same(
        "S-ACCESS-007-3",
        "Eurostat, averaged",
        found=lambda: line("en", "eurostat", changed="averaged").replace(EUROSTAT, "..."),
        expected="... Eurostat is not responsible for the changed data",
    )
    cases.same(
        "S-ACCESS-007-3",
        "Eurostat, not changed",
        found=lambda: line("en", "eurostat"),
        expected="Source: Eurostat, downloaded 23 Dec 2026",
    )
    cases.same("S-ACCESS-007-4", "GUS", found=lambda: line("pl", "gus"), expected="Źródło: GUS, pobrano 23.12.2026")
    cases.same("S-ACCESS-007-4", "GUS, converted", found=polish_change, expected="complete in Polish")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
