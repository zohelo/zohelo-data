"""Scenario check of KPI-012: the monthly figures of industry, construction, shops and business climate are complete.

Written by the architect before the code. The rows of the lists are finished: they wait beside this check and are put in
place by the assembly line (warehouse/seed_rows/kpi and kpi_measure, subject_economy.csv). What the coder writes:

    warehouse/kpi_rules/key_figures.yaml and first_publisher.yaml: nothing, when the four entries of the domain business
        have their KPIs and no "lacks", and Eurostat stands first for each of them.

The values of S-KPI-012-2 were read on 2026-12-27 from Eurostat.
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
    "industrial_production": {"2001-01": 5.5, "2026-09": 4.0, "2026-10": 1.0},
    "construction_output": {"2001-01": -12.4, "2026-09": -8.9, "2026-10": -7.4},
    "retail_sales": {"2001-01": 7.2, "2026-10": 3.3, "2026-11": 3.8},
    "business_climate": {"1998-01": -15.9, "2026-10": -15.3, "2026-11": -14.9},
}


def main() -> int:
    """All scenarios of KPI-012."""
    cases = Cases()
    cases.same(
        "S-KPI-012-1",
        "industrial_production",
        found=lambda: says("industrial_production", "unit", "change", "frequency"),
        expected="percent, annual change, monthly",
    )
    cases.same(
        "S-KPI-012-1",
        "retail_sales",
        found=lambda: says("retail_sales", "unit", "volume", "frequency"),
        expected="percent, annual change in volume, monthly",
    )
    cases.same(
        "S-KPI-012-1",
        "business_climate",
        found=lambda: says("business_climate", "unit", "frequency"),
        expected="balance, monthly",
    )
    cases.same(
        "S-KPI-012-1",
        "construction_output",
        found=lambda: says("construction_output", "unit", "change", "frequency", "publisher"),
        expected="percent, annual change, monthly, Eurostat",
    )
    cases.same(
        "S-KPI-012-1",
        "both definitions, unit, frequency, series and question",
        found=lambda: {
            kpi: lacks(kpi)
            for kpi in ["industrial_production", "construction_output", "retail_sales", "business_climate"]
        },
        expected={"industrial_production": [], "construction_output": [], "retail_sales": [], "business_climate": []},
    )
    cases.same(
        "S-KPI-012-1",
        "the first series",
        found=lambda: {
            kpi: first_series(kpi)
            for kpi in ["industrial_production", "construction_output", "retail_sales", "business_climate"]
        },
        expected={
            "industrial_production": "eurostat:STS_INPR_M:PCH_SM:PRD",
            "construction_output": "eurostat:STS_COPR_M:PCH_SM:PRD",
            "retail_sales": "eurostat:STS_TRTU_M:PCH_SM:VOL_SLS",
            "business_climate": "eurostat:EI_BSIN_M_R2:BAL:BS-ICI",
        },
    )
    cases.same("S-KPI-012-1", "no second KPI with the same meaning", found=twins, expected=[])
    for kpi, held in VALUES.items():
        cases.same(
            "S-KPI-012-2",
            f"newest and two older values, {kpi}",
            found=lambda kpi=kpi, held=held: equal(kpi, held),
            expected="equal, 3 of 3",
        )
    cases.same(
        "S-KPI-012-2",
        "where the values of the publisher are read",
        found=lambda: {
            kpi: way(kpi)
            for kpi in ["industrial_production", "construction_output", "retail_sales", "business_climate"]
        },
        expected={
            "industrial_production": "sts_inpr_m",
            "construction_output": "sts_copr_m",
            "retail_sales": "sts_trtu_m",
            "business_climate": "ei_bsin_m_r2",
        },
    )
    cases.same(
        "S-KPI-012-3",
        "series not loaded, industrial_production",
        found=lambda: not_loaded("industrial_production"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-012-3",
        "series not loaded, construction_output",
        found=lambda: not_loaded("construction_output"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-012-3",
        "series not loaded, retail_sales",
        found=lambda: not_loaded("retail_sales"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-012-3",
        "series not loaded, business_climate",
        found=lambda: not_loaded("business_climate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-012-3",
        "the list of key figures as it is",
        found=lambda: {
            kpi: figure(kpi)
            for kpi in ["industrial_production", "construction_output", "retail_sales", "business_climate"]
        },
        expected={
            "industrial_production": "there: industrial_production",
            "construction_output": "there: construction_output",
            "retail_sales": "there: retail_sales",
            "business_climate": "there: business_climate",
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
