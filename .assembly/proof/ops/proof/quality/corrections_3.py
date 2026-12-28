"""Scenario check of QUAL-023: every correction of a published value is recorded.

Written by the architect before the code. FOLDER and records() of warehouse/quality/corrections.py are agreed in
.assembly/agreed/warehouse/quality/corrections.py. The text of docs/quality.md comes with this check. The rest:

    BEFORE = "_control/published_before/corrections.json"
        {"values": <all published values>, "files": {<source>: <newest file>}} of the last run
    changes(old, new, publisher: set[str], today: str) -> list[dict]
        old, new: as warehouse.quality.jump.published() answers (.assembly/agreed/warehouse/quality/jump.py).
        publisher: the sources that sent a new file since the last run. One record, as agreed, for every period of old
        whose value is another one in new or is missing there. No record for a new period, for a series that old
        does not have, or for one that new does not have. In the order of the series and periods.
    alerts(found: list[dict], old) -> dict[str, str]
        For every KPI of which more than 20 percent of the values of old changed (all its series together) its text:
        "21 of 100 values changed, by the publisher", "by us" or "by the publisher and by us".
    newest(source: str) -> str
        The last name, by its end "__<time>.receipt.json", under 01_landing/<source>/snapshot/ in the bucket
        STORAGE_LANDING_BUCKET_NAME; "" when there is none. Only list the names.
    main(today: str = "")
        Compares the published values with BEFORE and adds the records to FOLDER/<today>.json (a second run on one day
        adds to the first; no file on a day without a change). Writes "_control/state/corrections.json", which becomes
        the alert to the owner: a list with {"source": "published", "table": "kpi:<kpi>", "state": "failed", "reason":
        <text>} for each of alerts(), empty when there is none. Writes BEFORE last. Without BEFORE nothing is a change.
        Files are read and written with r2.storage_client() (from ingestion.common import r2).

warehouse/quality/steps.yaml: quality.corrections: {run: "warehouse.quality.corrections:main", after: gold.publish}
"""

from __future__ import annotations

import importlib
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/quality/corrections.py", "warehouse/quality/steps.yaml", "docs/quality.md"]
STATE = "_control/state/corrections.json"
LANDING = "01_landing/gus_dbw/snapshot/a/20"
Series = dict[str, dict[str, float]]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.corrections")


def record(**other: Any) -> dict[str, Any]:
    """The record of the unemployment rate."""
    first = {"kpi": "unemployment_rate", "source": "gus_dbw", "area": "PL", "members": "", "period": "2026-10"}
    return first | {"old": 5.0, "new": 5.1, "date": "2026-12-27", "by": "publisher"} | other


def runs(*published: Series, new_file: bool = True, files: dict[str, Any] | None = None) -> Any:
    """The files after one run for each set of published values, a new file of GUS before each if so said."""
    with bucket(files) as held:
        for number, values in enumerate(published):
            if new_file or not number:
                held[f"{LANDING}__2026122{number}T000000Z.receipt.json"] = b"{}"
            with stand_in("warehouse.quality.jump", published=lambda values=values: values):
                module().main("2026-12-27")
        return {name: held.json(name) for name in held if name.startswith("_control/")}


def hundred(changed: int) -> Series:
    """100 values of a KPI in two series; so many of them are another number."""
    values = [2.0 if n < changed else 1.0 for n in range(100)]
    return {
        f"a|gus_dbw|{area}|": {str(1900 + n): values[n + start] for n in range(50)}
        for area, start in (("PL", 0), ("DE", 50))
    }


def main() -> int:
    """All scenarios of QUAL-023."""
    cases = Cases()

    cases.same(
        "S-QUAL-023-3",
        "21 percent",
        found=lambda: f"{len(runs(hundred(0), hundred(21))[STATE])} alert",
        expected="1 alert",
    )
    cases.same(
        "S-QUAL-023-3",
        "its text",
        found=lambda: runs(hundred(0), hundred(21))[STATE],
        expected=[
            {
                "source": "published",
                "table": "kpi:a",
                "state": "failed",
                "reason": "21 of 100 values changed, by the publisher",
            }
        ],
    )
    cases.same(
        "S-QUAL-023-3",
        "20 percent; the next run without a change closes the alert",
        found=lambda: [runs(hundred(0), hundred(20))[STATE], runs(hundred(0), hundred(21), hundred(21))[STATE]],
        expected=[[], []],
    )

    def by() -> list[str]:
        values = {"a|x|PL|": {"1": 1.0}, "a|y|PL|": {"1": 1.0}, "b|y|PL|": {"1": 1.0}}
        found = [
            record(kpi=kpi, source=source, by=who)
            for kpi, source, who in (("a", "x", "publisher"), ("a", "y", "we"), ("b", "y", "we"))
        ]
        return sorted(module().alerts(found, values).values())

    cases.same(
        "S-QUAL-023-3",
        "who changed them",
        found=by,
        expected=["1 of 1 values changed, by us", "2 of 2 values changed, by the publisher and by us"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
