"""Scenario check of QUAL-008: every correction of a published value is recorded.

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
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["warehouse/quality/corrections.py", "warehouse/quality/steps.yaml", "docs/quality.md"]
NAME = "unemployment_rate|gus_dbw|PL|"
DAY = "_control/corrections/2026-12-27.json"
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


def told(found: list[dict[str, Any]]) -> str:
    """The records in the words of the issue."""
    return "; ".join(f"{r['old']}, {r['new']}, {r['date']}, {r['by']}" for r in found) or "0 changes"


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
    """All scenarios of QUAL-008."""
    cases = Cases()
    old, new = {NAME: {"2026-10": 5.0}}, {NAME: {"2026-10": 5.1, "2026-11": 5.2}}
    cases.same(
        "S-QUAL-008-1",
        "unemployment_rate, PL, 2026-10",
        found=lambda: told(runs(old, new)[DAY]),
        expected="5.0, 5.1, 2026-12-27, publisher",
    )
    cases.same(
        "S-QUAL-008-1",
        "the record",
        found=lambda: module().changes(old, new, {"gus_dbw"}, "2026-12-27"),
        expected=[record()],
    )
    cases.same(
        "S-QUAL-008-1",
        "a value that is gone, of a series with members",
        found=lambda: module().changes(
            {"a|x|PL|sex=F": {"1": 0.0, "2": 0.0}}, {"a|x|PL|sex=F": {"2": 0.0}}, {"x"}, "d"
        ),
        expected=[record(kpi="a", source="x", members="sex=F", period="1", old=0.0, new=None, date="d")],
    )
    cases.same(
        "S-QUAL-008-1",
        "a second run on the same day adds to the first",
        found=lambda: told(runs(old, new, {NAME: {"2026-10": 5.3, "2026-11": 5.2}})[DAY]),
        expected="5.0, 5.1, 2026-12-27, publisher; 5.1, 5.3, 2026-12-27, publisher",
    )

    def since() -> str:
        days = {f"_control/corrections/2026-12-{day}.json": [record(date=f"2026-12-{day}")] for day in (28, 26, 27)}
        with bucket(days):
            two = [module().records("2026-12-27"), module().records()]
        return " | ".join(", ".join(r["date"][-2:] for r in found) for found in two)

    cases.same("S-QUAL-008-1", "the records from a day on", found=since, expected="27, 28 | 26, 27, 28")
    cases.same(
        "S-QUAL-008-1",
        "it runs after publishing",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.corrections"),
        expected="warehouse.quality.corrections:main, after: gold.publish",
    )

    def written() -> bool:
        text = (Path(__file__).resolve().parents[3] / "docs/quality.md").read_text(encoding="utf-8")
        return "## 8. Corrections of published values" in text and "_control/corrections/" in text

    cases.same("S-QUAL-008-1", "the written procedure", found=written, expected=True)
    cases.same(
        "S-QUAL-008-2",
        "same SHA-256",
        found=lambda: '"' + runs(old, new, new_file=False)[DAY][0]["by"] + '"',
        expected='"we"',
    )
    cases.same(
        "S-QUAL-008-2",
        "only another source sent a file",
        found=lambda: module().changes(old, new, {"eurostat"}, "2026-12-27"),
        expected=[record(by="we")],
    )

    def newest() -> list[str]:
        names = [
            f"{LANDING}__20261201T000000Z.receipt.json",
            "01_landing/gus_dbw/snapshot/b/1__20260101T000000Z.receipt.json",
        ]
        with bucket({name: b"" for name in (*names, f"{LANDING}__20261230T000000Z.csv")}):
            return [module().newest("gus_dbw").rpartition("__")[2], module().newest("gus")]

    cases.same("S-QUAL-008-2", "the newest file", found=newest, expected=["20261201T000000Z.receipt.json", ""])
    cases.same(
        "S-QUAL-008-3",
        "21 percent",
        found=lambda: f"{len(runs(hundred(0), hundred(21))[STATE])} alert",
        expected="1 alert",
    )
    cases.same(
        "S-QUAL-008-3",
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
        "S-QUAL-008-3",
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
        "S-QUAL-008-3",
        "who changed them",
        found=by,
        expected=["1 of 1 values changed, by us", "2 of 2 values changed, by the publisher and by us"],
    )
    cases.same(
        "S-QUAL-008-4",
        "new KPI",
        found=lambda: told(module().changes(old, old | {"births|gus_dbw|PL|": {"2025": 1.0}}, {"gus_dbw"}, "d")),
        expected="0 changes",
    )
    cases.same(
        "S-QUAL-008-4",
        "the first run, and a series that is no longer published",
        found=lambda: [sorted(runs(new)), module().changes(old, {}, set(), "d")],
        expected=[["_control/published_before/corrections.json", STATE], []],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
