"""Scenario check of KPI-010: the key figures of rates and public money are complete.

Written by the architect before the code. The rows of the lists are finished: they wait beside this check and are put in
place by the assembly line (warehouse/seed_rows/kpi and kpi_measure, subject_finance.csv). What the coder writes:

    warehouse/kpi_rules/key_figures.yaml: the entry "Real interest rate" gets kpi real_interest_rate in place of
        "missing"; one more entry after "General government deficit and debt (EDP)": domain finance, figure "General
        government balance", kpi gg_balance_gdp.
    warehouse/kpi_rules/first_publisher.yaml: under "names" "Narodowy Bank Polski: NBP", unless it is there.

The values of S-KPI-010-2 were read on 2026-12-27 from NBP and Eurostat. Nobody
publishes the real interest rate, so it has none; KPI-007 proves how it is calculated.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.key_kpis import equal, figure, first_series, lacks, not_loaded, says, twins, way
from ops.proof.store import sample

PROVES = [
    "warehouse/seed_rows/kpi/subject_finance.csv",
    "warehouse/seed_rows/kpi_measure/subject_finance.csv",
    "warehouse/kpi_rules/key_figures.yaml",
    "warehouse/kpi_rules/first_publisher.yaml",
]
VALUES = {
    "nbp_reference_rate": {"2023-10": 5.75, "2025-12": 4.0, "2026-03": 3.75},
    "gg_debt_gdp": {"1995": 47.3, "2024": 54.8, "2025": 59.6},
    "gg_balance_gdp": {"1995": -4.2, "2024": -6.4, "2025": -7.2},
}


def reference_rate(day: str) -> str:
    """The rate from this day in the stored file of NBP, in the unit and with the publisher of the KPI."""
    text = sample("nbp_interest_rates", "rates_archive.xml").decode("utf-8")
    entry = text.partition(f'obowiazuje_od="{day}"')[2].partition("</pozycje>")[0]
    rate = entry.partition('id="ref" oprocentowanie="')[2].partition('"')[0].replace(",", ".")
    return f"{rate} {says('nbp_reference_rate', 'unit', 'publisher')}"


def main() -> int:
    """All scenarios of KPI-010."""
    cases = Cases()
    cases.same(
        "S-KPI-010-1",
        "nbp_reference_rate, from 2023-10-05",
        found=lambda: reference_rate("2023-10-05"),
        expected="5.75 percent, NBP",
    )
    cases.same(
        "S-KPI-010-1",
        "real_interest_rate",
        found=lambda: f"new, {says('real_interest_rate', 'made')}",
        expected="new, calculated from the reference rate and consumer prices",
    )
    cases.same("S-KPI-010-1", "gg_debt_gdp", found=lambda: says("gg_debt_gdp", "unit"), expected="percent of GDP")
    cases.same(
        "S-KPI-010-1",
        "the others",
        found=lambda: (
            says("nbp_reference_rate", "frequency"),
            says("real_interest_rate", "unit", "frequency"),
            says("gg_balance_gdp", "unit", "frequency"),
        ),
        expected=("monthly", "percent, monthly", "percent of GDP, yearly"),
    )
    cases.same(
        "S-KPI-010-1",
        "both definitions, unit, frequency, series and question",
        found=lambda: {
            kpi: lacks(kpi) for kpi in ["nbp_reference_rate", "real_interest_rate", "gg_debt_gdp", "gg_balance_gdp"]
        },
        expected={"nbp_reference_rate": [], "real_interest_rate": [], "gg_debt_gdp": [], "gg_balance_gdp": []},
    )
    cases.same(
        "S-KPI-010-1",
        "the first series",
        found=lambda: {
            kpi: first_series(kpi)
            for kpi in ["nbp_reference_rate", "real_interest_rate", "gg_debt_gdp", "gg_balance_gdp"]
        },
        expected={
            "nbp_reference_rate": "nbp_interest_rates:ref",
            "real_interest_rate": "calculated:real_interest_rate",
            "gg_debt_gdp": "eurostat:GOV_10DD_EDPT1:PC_GDP:GD",
            "gg_balance_gdp": "eurostat:GOV_10DD_EDPT1:PC_GDP:B9",
        },
    )
    cases.same("S-KPI-010-1", "no second KPI with the same meaning", found=twins, expected=[])
    for kpi, held in VALUES.items():
        cases.same(
            "S-KPI-010-2",
            f"newest and two older values, {kpi}",
            found=lambda kpi=kpi, held=held: equal(kpi, held),
            expected="equal, 3 of 3",
        )
    cases.same(
        "S-KPI-010-2",
        "where the values of the publisher are read",
        found=lambda: {
            kpi: way(kpi) for kpi in ["nbp_reference_rate", "real_interest_rate", "gg_debt_gdp", "gg_balance_gdp"]
        },
        expected={
            "nbp_reference_rate": "by hand",
            "real_interest_rate": "by hand",
            "gg_debt_gdp": "gov_10dd_edpt1",
            "gg_balance_gdp": "gov_10dd_edpt1",
        },
    )
    cases.same(
        "S-KPI-010-3",
        "series not loaded, nbp_reference_rate",
        found=lambda: not_loaded("nbp_reference_rate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-010-3",
        "series not loaded, real_interest_rate",
        found=lambda: not_loaded("real_interest_rate"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-010-3",
        "series not loaded, gg_debt_gdp",
        found=lambda: not_loaded("gg_debt_gdp"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-010-3",
        "series not loaded, gg_balance_gdp",
        found=lambda: not_loaded("gg_balance_gdp"),
        expected="draft, reason named: series",
    )
    cases.same(
        "S-KPI-010-3",
        "the list of key figures as it is",
        found=lambda: {
            kpi: figure(kpi) for kpi in ["nbp_reference_rate", "real_interest_rate", "gg_debt_gdp", "gg_balance_gdp"]
        },
        expected={
            "nbp_reference_rate": "there: nbp_reference_rate",
            "real_interest_rate": "there: real_interest_rate",
            "gg_debt_gdp": "there: gg_debt_gdp",
            "gg_balance_gdp": "there: gg_balance_gdp",
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
