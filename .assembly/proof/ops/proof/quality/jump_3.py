"""Scenario check of QUAL-017: a sudden jump gets a mark. The value itself is never changed.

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
from ops.proof.step_line import step_line
from ops.proof.worlds.quality_jump import BEFORE, NAME, module, published, step, told, year

PROVES = ["warehouse/quality/jump.py", "warehouse/quality/steps.yaml"]


def main() -> int:
    """All scenarios of QUAL-017."""
    cases = Cases()
    entry = {"series": NAME, "period": "2026-01", "value": 7.1, "before": 5.0, "mark": "check", "confirmed": ""}
    agreed = entry | {"mark": "", "confirmed": "2026-12-28"}
    cases.same(
        "S-QUAL-017-2",
        "5.0 then 7.1",
        found=lambda: told([e for e in step({BEFORE: {NAME: year()}})[1] if e["series"] == NAME]),
        expected='"check", 7.1, before 5.0, link',
    )
    cases.same(
        "S-QUAL-017-2",
        "the step",
        found=lambda: step({})[0],
        expected="values to check: 1; the values are kept: True",
    )
    cases.same(
        "S-QUAL-017-2",
        "the published values",
        found=published,
        expected={
            NAME: {"2026-01": 5.0, "2026-02": 5.5},
            "unemployment_rate|eurostat|PL|age=Y15,sex=F": {"2026-02": 4.5},
            "unemployment_rate|gus|DE|": {"2024": 3.0, "2025": 3.1},
        },
    )
    cases.same(
        "S-QUAL-017-2",
        "it runs after publishing",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.jump"),
        expected="warehouse.quality.jump:main, after: gold.publish",
    )
    cases.same(
        "S-QUAL-017-4",
        "confirmed on 2026-12-28",
        found=lambda: [e["mark"] or "no mark" for e in module().marks({}, {NAME: year(7.1)}, [agreed])],
        expected=["no mark"],
    )
    cases.same(
        "S-QUAL-017-4",
        "a mark stays until then",
        found=lambda: module().marks({NAME: year(7.1)}, {NAME: year(7.1)}, [entry]),
        expected=[entry],
    )
    cases.same(
        "S-QUAL-017-4",
        "the confirmed value changes again",
        found=lambda: module().marks({NAME: year(7.1)}, {NAME: year(8.8)}, [agreed]),
        expected=[entry | {"value": 8.8}],
    )
    cases.same(
        "S-QUAL-017-4",
        "the owner confirms it",
        found=lambda: step({}, lambda: module().confirm(NAME, "2026-01", "2026-12-28"))[1],
        expected=[agreed | {"link": "05_archive/eurostat/une.tsv"}],
    )
    cases.same(
        "S-QUAL-017-4",
        "a value that is not in the list",
        found=lambda: step({}, lambda: print(module().confirm(NAME, "2020-01", "2026-12-28")))[0].splitlines()[-1],
        expected="1; the values are kept: True",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
