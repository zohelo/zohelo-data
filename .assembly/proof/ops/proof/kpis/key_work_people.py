"""Scenario check of KPI-011: the key figures of work are complete.

Written by the architect before the code. The rows of the lists are finished: they wait beside this check and are put in
place by the assembly line (warehouse/seed_rows/kpi and kpi_measure, subject_labour.csv). What the coder writes:

    warehouse/kpi_rules/first_publisher.yaml: under "order" registered_unemployment_rate is gus_dbw, then
        mrpips_unemployment; real_wage_growth is calculated, then gus_dbw.
    warehouse/kpi_rules/key_figures.yaml: nothing, when the entries "Registered unemployment rate" and "Real wage
        growth" have their KPIs and no "lacks".

The values of S-KPI-011-2 were read on 2026-12-27 from the Local Data Bank of
GUS (variable 461690). real_wage_growth is our own calculation and has none; KPI-007 proves how it is calculated.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.key_kpis import equal, figure, first_series, lacks, not_loaded, says, twins, way

PROVES = [
    "warehouse/seed_rows/kpi/subject_labour.csv",
    "warehouse/seed_rows/kpi_measure/subject_labour.csv",
    "warehouse/kpi_rules/key_figures.yaml",
    "warehouse/kpi_rules/first_publisher.yaml",
]
VALUES = {"registered_unemployment_rate": {"2024-11": 5.0, "2025-11": 5.6, "2026-11": 5.8}}


def main() -> int:
    """All scenarios of KPI-011."""
    cases = Cases()
    cases.same(
        "S-KPI-011-1",
        "registered_unemployment_rate",
        found=lambda: says("registered_unemployment_rate", "unit", "frequency", "publisher"),
        expected="percent, monthly, GUS",
    )
    cases.same(
        "S-KPI-011-1",
        "real_wage_growth",
        found=lambda: says("real_wage_growth", "unit", "made"),
        expected="percent, calculated from wages and consumer prices",
    )
    cases.same(
        "S-KPI-011-1",
        "real_wage_growth, how often and by whom",
        found=lambda: says("real_wage_growth", "frequency", "publisher"),
        expected="monthly, calculated",
    )
    cases.same(
        "S-KPI-011-1",
        "both definitions, unit, frequency, series and question",
        found=lambda: {kpi: lacks(kpi) for kpi in ["registered_unemployment_rate", "real_wage_growth"]},
        expected={"registered_unemployment_rate": [], "real_wage_growth": []},
    )
    cases.same(
        "S-KPI-011-1",
        "the first series",
        found=lambda: {kpi: first_series(kpi) for kpi in ["registered_unemployment_rate", "real_wage_growth"]},
        expected={
            "registered_unemployment_rate": "gus_dbw:875_143_95_1:95",
            "real_wage_growth": "calculated:real_wage_growth",
        },
    )
    cases.same("S-KPI-011-1", "no second KPI with the same meaning", found=twins, expected=[])
    for kpi, held in VALUES.items():
        cases.same(
            "S-KPI-011-2",
            f"newest and two older values, {kpi}",
            found=lambda kpi=kpi, held=held: equal(kpi, held),
            expected="equal, 3 of 3",
        )
    cases.same(
        "S-KPI-011-2",
        "where the values of the publisher are read",
        found=lambda: {kpi: way(kpi) for kpi in ["registered_unemployment_rate", "real_wage_growth"]},
        expected={"registered_unemployment_rate": "by hand", "real_wage_growth": "by hand"},
    )
    cases.same(
        "S-KPI-011-3",
        "series not loaded, registered_unemployment_rate",
        found=lambda: not_loaded("registered_unemployment_rate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-011-3",
        "series not loaded, real_wage_growth",
        found=lambda: not_loaded("real_wage_growth"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-011-3",
        "the list of key figures as it is",
        found=lambda: {kpi: figure(kpi) for kpi in ["registered_unemployment_rate", "real_wage_growth"]},
        expected={
            "registered_unemployment_rate": "there: registered_unemployment_rate",
            "real_wage_growth": "there: real_wage_growth",
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
