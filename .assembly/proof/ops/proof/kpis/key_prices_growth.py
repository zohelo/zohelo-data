"""Scenario check of KPI-009: the key figures of prices and growth are complete.

Written by the architect before the code. The rows of the lists are finished: they wait beside this check and are put in
place by the assembly line (warehouse/seed_rows/kpi and kpi_measure, subject_economy.csv). What the coder writes:

    warehouse/kpi_rules/key_figures.yaml: one more entry after "Core inflation": domain economy, figure "GDP growth,
        quarter on quarter", kpi gdp_qoq_sa.
    warehouse/kpi_rules/first_publisher.yaml: under "order" core_inflation is nbp_prices, then eurostat; under "names"
        "Narodowy Bank Polski: NBP".

The values of S-KPI-009-2 were read on 2026-12-27 from Eurostat and, for both
measures of inflation, from the file core.xlsx of NBP.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.key_kpis import equal, figure, first_series, lacks, not_loaded, says, twins, way

PROVES = [
    "warehouse/seed_rows/kpi/subject_economy.csv",
    "warehouse/seed_rows/kpi_measure/subject_economy.csv",
    "warehouse/kpi_rules/key_figures.yaml",
    "warehouse/kpi_rules/first_publisher.yaml",
]
VALUES = {
    "cpi_annual_rate": {"2001-01": 7.4, "2026-10": 2.8, "2026-11": 2.5},
    "core_inflation": {"2001-01": 6.9, "2026-10": 3.3, "2026-11": 2.8},
    "gdp_qoq_sa": {"1995-Q2": 1.8, "2026-Q2": 1.1, "2026-Q3": 0.8},
}


def main() -> int:
    """All scenarios of KPI-009."""
    cases = Cases()
    cases.same(
        "S-KPI-009-1",
        "cpi_annual_rate, 2026-11",
        found=lambda: says("cpi_annual_rate", "unit", "frequency", "publisher"),
        expected="percent, monthly, GUS",
    )
    cases.same(
        "S-KPI-009-1",
        "core_inflation",
        found=lambda: says("core_inflation", "unit", "frequency", "publisher"),
        expected="percent, monthly, NBP",
    )
    cases.same(
        "S-KPI-009-1",
        "gdp_qoq_sa",
        found=lambda: says("gdp_qoq_sa", "unit", "frequency"),
        expected="percent, quarterly",
    )
    cases.same(
        "S-KPI-009-1",
        "both definitions, unit, frequency, series and question",
        found=lambda: {kpi: lacks(kpi) for kpi in ["cpi_annual_rate", "core_inflation", "gdp_qoq_sa"]},
        expected={"cpi_annual_rate": [], "core_inflation": [], "gdp_qoq_sa": []},
    )
    cases.same(
        "S-KPI-009-1",
        "the first series",
        found=lambda: {kpi: first_series(kpi) for kpi in ["cpi_annual_rate", "core_inflation", "gdp_qoq_sa"]},
        expected={
            "cpi_annual_rate": "gus_dbw:305_739_5_1:5",
            "core_inflation": "nbp_prices:core_inflation:index_py_100:excl_food_energy_py_m",
            "gdp_qoq_sa": "eurostat:NAMQ_10_GDP:CLV_PCH_PRE:B1GQ",
        },
    )
    cases.same("S-KPI-009-1", "no second KPI with the same meaning", found=twins, expected=[])
    for kpi, held in VALUES.items():
        cases.same(
            "S-KPI-009-2",
            f"newest and two older values, {kpi}",
            found=lambda kpi=kpi, held=held: equal(kpi, held),
            expected="equal, 3 of 3",
        )
    cases.same(
        "S-KPI-009-2",
        "where the values of the publisher are read",
        found=lambda: {kpi: way(kpi) for kpi in ["cpi_annual_rate", "core_inflation", "gdp_qoq_sa"]},
        expected={"cpi_annual_rate": "by hand", "core_inflation": "by hand", "gdp_qoq_sa": "namq_10_gdp"},
    )
    cases.same(
        "S-KPI-009-3",
        "series not loaded, cpi_annual_rate",
        found=lambda: not_loaded("cpi_annual_rate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-009-3",
        "series not loaded, core_inflation",
        found=lambda: not_loaded("core_inflation"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-009-3",
        "series not loaded, gdp_qoq_sa",
        found=lambda: not_loaded("gdp_qoq_sa"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-009-3",
        "the list of key figures as it is",
        found=lambda: {kpi: figure(kpi) for kpi in ["cpi_annual_rate", "core_inflation", "gdp_qoq_sa"]},
        expected={
            "cpi_annual_rate": "there: cpi_annual_rate",
            "core_inflation": "there: core_inflation",
            "gdp_qoq_sa": "there: gdp_qoq_sa",
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
