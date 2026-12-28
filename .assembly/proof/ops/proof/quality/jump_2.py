"""Scenario check of QUAL-016: a sudden jump gets a mark. The value itself is never changed.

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

from ops.proof.cases import Cases
from ops.proof.worlds.quality_jump import NAME, module, year

PROVES = ["warehouse/quality/jump.py", "warehouse/quality/steps.yaml"]


def main() -> int:
    """All scenarios of QUAL-016."""
    cases = Cases()
    entry = {"series": NAME, "period": "2026-01", "value": 7.1, "before": 5.0, "mark": "check", "confirmed": ""}
    cases.same(
        "S-QUAL-016-1",
        "it is not listed",
        found=lambda: module().marks({NAME: year()}, {NAME: year(5.5)}, []),
        expected=[],
    )
    cases.same(
        "S-QUAL-016-2",
        "the entry",
        found=lambda: module().marks({NAME: year()}, {NAME: year(7.1)}, []),
        expected=[entry],
    )
    cases.same(
        "S-QUAL-016-2",
        "a corrected value of an older period, and nothing for the values that stayed",
        found=lambda: [e["period"] for e in module().marks({NAME: year(5.6, 9.0)}, {NAME: year(7.1, 9.0)}, [])],
        expected=["2026-01"],
    )
    cases.same(
        "S-QUAL-016-2",
        "a new series: only its newest value",
        found=lambda: [e["period"] for e in module().marks({}, {NAME: year(7.1, 9.9)}, [])],
        expected=["2026-02"],
    )
    cases.same(
        "S-QUAL-016-3",
        "it is not listed",
        found=lambda: module().marks({}, {NAME: year(9.9, first=3)}, []),
        expected=[],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
