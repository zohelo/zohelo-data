"""Scenario check of KPI-022: the key figures of fertility and life expectancy are complete.

Written by the architect before the code. Every file of this issue is finished: the lists wait beside this check and are
put in place by the assembly line, so no model writes any of them. The file of warehouse/semantic_models/kpi was made
from these lists by "python -m warehouse.semantic".

The values of S-KPI-022-2 were read on 2026-12-27 from Eurostat.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.key_kpis import equal, figure, first_series, lacks, not_loaded, says, twins, way

PROVES = [
    "warehouse/seed_rows/kpi/subject_other.csv",
    "warehouse/seed_rows/kpi_measure/subject_other.csv",
    "warehouse/semantic_models/kpi/life_expectancy.yml",
]
VALUES = {
    "total_fertility_rate": {"1990": 2.06, "2023": 1.2, "2024": 1.14},
    "life_expectancy": {"1990": 70.7, "2023": 78.2, "2024": 78.5},
}


def main() -> int:
    """All scenarios of KPI-022."""
    cases = Cases()
    cases.same(
        "S-KPI-022-1",
        "total_fertility_rate",
        found=lambda: says("total_fertility_rate", "unit", "frequency"),
        expected="children per woman, yearly",
    )
    cases.same(
        "S-KPI-022-1",
        "life_expectancy",
        found=lambda: says("life_expectancy", "unit", "sex", "frequency"),
        expected="years, by sex, yearly",
    )
    cases.same(
        "S-KPI-022-1",
        "both definitions, unit, frequency, series and question",
        found=lambda: {kpi: lacks(kpi) for kpi in ["total_fertility_rate", "life_expectancy"]},
        expected={"total_fertility_rate": [], "life_expectancy": []},
    )
    cases.same(
        "S-KPI-022-1",
        "the first series",
        found=lambda: {kpi: first_series(kpi) for kpi in ["total_fertility_rate", "life_expectancy"]},
        expected={
            "total_fertility_rate": "eurostat:DEMO_FIND:_Z:TOTFERRT",
            "life_expectancy": "eurostat:DEMO_MLEXPEC:YR",
        },
    )
    cases.same("S-KPI-022-1", "no second KPI with the same meaning", found=twins, expected=[])
    for kpi, held in VALUES.items():
        cases.same(
            "S-KPI-022-2",
            f"newest and two older values, {kpi}",
            found=lambda kpi=kpi, held=held: equal(kpi, held),
            expected="equal, 3 of 3",
        )
    cases.same(
        "S-KPI-022-2",
        "where the values of the publisher are read",
        found=lambda: {kpi: way(kpi) for kpi in ["total_fertility_rate", "life_expectancy"]},
        expected={"total_fertility_rate": "demo_find", "life_expectancy": "demo_mlexpec"},
    )
    cases.same(
        "S-KPI-022-3",
        "series not loaded, total_fertility_rate",
        found=lambda: not_loaded("total_fertility_rate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-022-3",
        "series not loaded, life_expectancy",
        found=lambda: not_loaded("life_expectancy"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-022-3",
        "the list of key figures as it is",
        found=lambda: {kpi: figure(kpi) for kpi in ["total_fertility_rate", "life_expectancy"]},
        expected={"total_fertility_rate": "there: total_fertility_rate", "life_expectancy": "there: life_expectancy"},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
