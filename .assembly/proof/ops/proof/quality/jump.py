"""Scenario check of QUAL-005: a sudden jump gets a mark. The value itself is never changed.

Written by the architect before the code. The names of warehouse/quality/jump.py that others use are agreed in
.assembly/agreed/warehouse/quality/jump.py. What the coder also has to know:

    published()   reads 06_published/v2/kpi/<kpi>/series.json, described in docs/published.md,
    "kpi/<kpi_key>/series.json".
    judge(values: dict[str, float], period: str) -> str
                  Looks at the change from the period before to this one. "not judged" with fewer than 12 periods up
                  to and
                  with this one; "check" when the change, up or down, is larger than every earlier change of the series;
                  else "no mark". Round changes to 9 decimals before comparing: 5.6 - 5.0 is not more than 0.6.
    marks()       Judges the periods that are new or have another value than in old; of a series that old does not have,
                  only the newest period. An entry of kept stays, with its "confirmed", as long as the series still has
                  the same value in that period; it is not judged again. The order: series, then period.
    confirm(series: str, period: str, day: str) -> int
                  Writes the day into the entry of FILE and sets its mark to ""; 1 and a line when there is no such
                  entry.
    main()        old is the content of "_control/published_before/jump.json" ({} when there is none). Each new entry
                  also gets "link": warehouse.observations_parts.origin.origin(<kpi>, <area>, <period>)["address"], the
                  address of the original file. Writes FILE, then the published values to
                  published_before/jump.json, and prints "values to check: 2".
    Files are read and written with r2.storage_client() (from ingestion.common import r2).
    By hand: python -m warehouse.quality.jump "<series>" <period> confirms the value with the present day.

warehouse/quality/steps.yaml: quality.jump: {run: "warehouse.quality.jump:main", after: gold.publish}
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["warehouse/quality/jump.py", "warehouse/quality/steps.yaml"]
NAME = "unemployment_rate|eurostat|PL|"
KEPT = "_control/kpi_marks.json"
BEFORE = "_control/published_before/jump.json"
Values = dict[str, float]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.jump")


def year(*last: float, first: int = 1) -> Values:
    """The months of 2025, up and down by 0.6, 5.0 at the end; then the given values from 2026-01 on."""
    values = {f"2025-{month:02}": 5.0 if month % 2 == 0 else 5.6 for month in range(first, 13)}
    return values | {f"2026-{number:02}": value for number, value in enumerate(last, 1)}


def told(entries: list[dict[str, Any]]) -> str:
    """The marks in the words of the issue."""
    said = [
        f'"{e["mark"]}", {e["value"]}, before {e["before"]}, {"link" if e.get("link") else "no link"}' for e in entries
    ]
    return "; ".join(said) or "no mark"


def file(values: Values) -> dict[str, Any]:
    """The published file of a KPI with one monthly series, one with members and one of whole years."""
    periods = sorted(values)
    return {
        "kpi_key": "unemployment_rate",
        "frequency": "M",
        "unit_key": "pct",
        "periods": periods,
        "periods_by_frequency": {"A": ["2024", "2025"]},
        "series": [
            {"geography": "PL", "source_key": "eurostat", "members": {}, "values": [values[p] for p in periods]},
            {
                "geography": "PL",
                "source_key": "eurostat",
                "members": {"sex": "F", "age": "Y15"},
                "values": [None] * (len(periods) - 1) + [4.5],
            },
            {"geography": "DE", "source_key": "gus", "members": {}, "frequency": "A", "values": [3.0, 3.1]},
        ],
    }


def step(files: dict[str, Any], after: Any = None) -> tuple[str, Any]:
    """What the step prints and the file of marks, for a jump to 7.1.
    after: what else is done before the file is read."""
    out = io.StringIO()
    published = {
        "06_published/v2/kpi/unemployment_rate/series.json": file(year(7.1)),
        "06_published/v2/latest.json": {},
    }
    link = {"address": "05_archive/eurostat/une.tsv"}
    with (
        bucket(published | files) as held,
        stand_in("warehouse.observations_parts.origin", origin=lambda series, area, period: dict(link)),
        contextlib.redirect_stdout(out),
    ):
        module().main()
        if after:
            after()
        same = held.json(BEFORE) == module().published()
        return f"{out.getvalue().strip()}; the values are kept: {same}", held.json(KEPT)


def published() -> dict[str, Values]:
    """The published values of the file."""
    with bucket({"06_published/v2/kpi/unemployment_rate/series.json": file({"2026-01": 5.0, "2026-02": 5.5})}):
        return dict(module().published())


def main() -> int:
    """All scenarios of QUAL-005."""
    cases = Cases()
    entry = {"series": NAME, "period": "2026-01", "value": 7.1, "before": 5.0, "mark": "check", "confirmed": ""}
    agreed = entry | {"mark": "", "confirmed": "2026-12-28"}
    cases.same("S-QUAL-005-1", "5.0 then 5.5", found=lambda: module().judge(year(5.5), "2026-01"), expected="no mark")
    cases.same("S-QUAL-005-1", "just as much", found=lambda: module().judge(year(5.6), "2026-01"), expected="no mark")
    cases.same(
        "S-QUAL-005-1",
        "less than the change just before it",
        found=lambda: module().judge(year(7.1, 5.2), "2026-02"),
        expected="no mark",
    )
    cases.same(
        "S-QUAL-005-1",
        "it is not listed",
        found=lambda: module().marks({NAME: year()}, {NAME: year(5.5)}, []),
        expected=[],
    )
    cases.same("S-QUAL-005-2", "down by 0.7", found=lambda: module().judge(year(4.3), "2026-01"), expected="check")
    cases.same(
        "S-QUAL-005-2",
        "a later, larger change does not excuse it",
        found=lambda: module().judge(year(7.1, 1.0), "2026-01"),
        expected="check",
    )
    cases.same(
        "S-QUAL-005-2",
        "5.0 then 7.1",
        found=lambda: told([e for e in step({BEFORE: {NAME: year()}})[1] if e["series"] == NAME]),
        expected='"check", 7.1, before 5.0, link',
    )
    cases.same(
        "S-QUAL-005-2",
        "the entry",
        found=lambda: module().marks({NAME: year()}, {NAME: year(7.1)}, []),
        expected=[entry],
    )
    cases.same(
        "S-QUAL-005-2",
        "a corrected value of an older period, and nothing for the values that stayed",
        found=lambda: [e["period"] for e in module().marks({NAME: year(5.6, 9.0)}, {NAME: year(7.1, 9.0)}, [])],
        expected=["2026-01"],
    )
    cases.same(
        "S-QUAL-005-2",
        "a new series: only its newest value",
        found=lambda: [e["period"] for e in module().marks({}, {NAME: year(7.1, 9.9)}, [])],
        expected=["2026-02"],
    )
    cases.same(
        "S-QUAL-005-2",
        "the step",
        found=lambda: step({})[0],
        expected="values to check: 1; the values are kept: True",
    )
    cases.same(
        "S-QUAL-005-2",
        "the published values",
        found=published,
        expected={
            NAME: {"2026-01": 5.0, "2026-02": 5.5},
            "unemployment_rate|eurostat|PL|age=Y15,sex=F": {"2026-02": 4.5},
            "unemployment_rate|gus|DE|": {"2024": 3.0, "2025": 3.1},
        },
    )
    cases.same(
        "S-QUAL-005-2",
        "it runs after publishing",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.jump"),
        expected="warehouse.quality.jump:main, after: gold.publish",
    )
    cases.same(
        "S-QUAL-005-3", "11 periods", found=lambda: module().judge(year(9.9, first=3), "2026-01"), expected="not judged"
    )
    cases.same(
        "S-QUAL-005-3", "12 periods", found=lambda: module().judge(year(9.9, first=2), "2026-01"), expected="check"
    )
    cases.same(
        "S-QUAL-005-3",
        "it is not listed",
        found=lambda: module().marks({}, {NAME: year(9.9, first=3)}, []),
        expected=[],
    )
    cases.same(
        "S-QUAL-005-4",
        "confirmed on 2026-12-28",
        found=lambda: [e["mark"] or "no mark" for e in module().marks({}, {NAME: year(7.1)}, [agreed])],
        expected=["no mark"],
    )
    cases.same(
        "S-QUAL-005-4",
        "a mark stays until then",
        found=lambda: module().marks({NAME: year(7.1)}, {NAME: year(7.1)}, [entry]),
        expected=[entry],
    )
    cases.same(
        "S-QUAL-005-4",
        "the confirmed value changes again",
        found=lambda: module().marks({NAME: year(7.1)}, {NAME: year(8.8)}, [agreed]),
        expected=[entry | {"value": 8.8}],
    )
    cases.same(
        "S-QUAL-005-4",
        "the owner confirms it",
        found=lambda: step({}, lambda: module().confirm(NAME, "2026-01", "2026-12-28"))[1],
        expected=[agreed | {"link": "05_archive/eurostat/une.tsv"}],
    )
    cases.same(
        "S-QUAL-005-4",
        "a value that is not in the list",
        found=lambda: step({}, lambda: print(module().confirm(NAME, "2020-01", "2026-12-28")))[0].splitlines()[-1],
        expected="1; the values are kept: True",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
