"""Scenario check of QUAL-004: a failed check speaks plainly.

Written by the architect before the code. warehouse/quality/sentences.py holds the two lists below, word for word, and

    problem(check: str, root: Path = ROOT) -> str
        The words for a check, with <table> and <n> still in them: from SENTENCES, else from the line
        "-- sentence: <words>" in warehouse/tests/<check>.sql, else of the first of GROUPS that fits the name, else "".
    sentence(check: str, rows: int, table: str, last_good: str) -> str
        problem() filled in, then "Prices stay as of 20 Dec." and "The maintainer has to act.", one space between. table
        comes as "gold.fact_prices_monthly" and is said without "gold.". The second sentence names the subject of a
        table fact_<subject>_<frequency>, by the column name_en of warehouse/seeds/subject_area.csv ("Labour market
        stays", a name with an s at its end "stay"); of any other table it says "The table stays as of 20 Dec."
        last_good is "2026-12-20"; "" gives "The last content stays." With 1 row
        the word after the number loses its s: "1 value twice" ("series" keeps it).
        A check without words says "<table> did not pass the check <check>."
    check_pull_request(root: Path) -> list[str]
        The names of the files in warehouse/tests (without .sql, not those of the folder generic) for which problem()
        is empty, in the order of the alphabet. ops/runs/find_rules.py starts it.
    failed(table: str, error: str) -> None
        The function for the place table_failed (.assembly/agreed/warehouse/build_parts/places.py). dbt writes about a
        failed check
            Failure in test fact_grain (tests/fact_grain.sql)
              Got 3 results, configured to fail if != 0
        It prints "::error::" and the sentence of every failed check in the text, one per line. When there is none, it
        prints "::error::fact_prices_monthly could not be built." and the two last sentences. last_good is the one of
        the table in _control/state/build.json, a list of {"table", "last_good", ...}; "" when the file or the table is
        missing. Read it with r2.storage_client() (from ingestion.common import r2).

warehouse/quality/steps.yaml: quality.sentences: {run: "warehouse.quality.sentences:failed", at: table_failed}
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.step_line import step_line

PROVES = ["warehouse/quality/sentences.py", "warehouse/quality/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
GROUPS: dict[str, str] = {
    "*_complete": "<table> has fewer rows than its original file.",
    "*_complete_newest": "<table> has fewer rows than its original file.",
    "*_in_silver": "<table> lacks <n> parts of its original files.",
    "*_value_range": "<table> has <n> values outside the possible range.",
    "*_not_empty": "<table> has <n> series without values.",
    "*_pattern_ties": "<table> has <n> series with two rows of a list that fit equally well.",
    "*_unmapped": "<table> has <n> units outside the list of units.",
    "unique_*": "<table> has <n> values twice.",
    "gold_grain_*": "<table> has <n> values twice.",
    "not_null_*": "<table> has <n> rows with an empty key.",
    "accepted_values_*": "<table> has <n> values outside the list of allowed ones.",
    "relationships_*": "<table> has <n> keys outside their list.",
    "gtfs_*": "<table> has <n> faults in its timetables.",
}
SENTENCES: dict[str, str] = {
    "age_bounds_unique": "<table> has <n> pairs of age classes with the same bounds.",
    "age_key_bounds": "<table> has <n> age classes with a key against their bounds.",
    "bis_gold_units": "<table> has <n> series with another unit than the publisher states.",
    "bis_series_attributes": "<table> has <n> series without the notes of the publisher.",
    "breakdown_text_repeated_dimension": "<table> has <n> series with one breakdown named twice.",
    "cepik_outside_table_cells": "<table> has <n> numbers beside the months of the original file.",
    "dim_breakdown_dataset_key": "<table> has <n> breakdowns under a wrong dataset.",
    "dim_breakdown_orphans": "<table> has <n> breakdowns without a series.",
    "dim_breakdown_slot_orphans": "<table> has <n> breakdown codes without a name for their place.",
    "dim_breakdown_slots": "<table> has <n> datasets with more than eight breakdowns.",
    "dim_indicator_kpi_subgroup_subject": "<table> has <n> KPIs with values in another subject than their own.",
    "dim_indicator_kpi_subject": "<table> has <n> KPIs with values in two subjects.",
    "dim_indicator_published_kpi_subject": "<table> has <n> series of published KPIs without a subject.",
    "dim_indicator_rows": "<table> lacks indicators or has them twice.",
    "dim_indicator_subject_unassigned": "<table> has indicators without a subject from <n> sources.",
    "dim_indicator_sum_kpi_additivity": "<table> has <n> KPIs with a sum over values that cannot be added.",
    "dim_indicator_unknown_share": "<table> has indicators without a rule for adding from <n> sources.",
    "dim_measure_hand_key_feed": "<table> has <n> series with a key of the wrong form.",
    "dim_series_breakdown_grain": "<table> has <n> series twice.",
    "dim_series_measure_frequencies": "<table> has <n> series with two frequencies.",
    "domain_subject_area": "<table> has <n> groups without a fitting subject.",
    "entsog_gas_day_final": "<table> has <n> gas days before their end.",
    "entsog_gas_days": "<table> has <n> records of more or less than one gas day.",
    "entsog_point_groups": "<table> has <n> points without a group.",
    "esef_issuer_period_values_differ": "<table> has <n> values of companies with two different numbers for one "
    "period.",
    "eurostat_nuts_pl_current": "<table> has <n> present regions with a wrong key.",
    "eurostat_nuts_pl_former": "<table> has <n> former regions with the key of a present one.",
    "eurostat_nuts_pl_keys": "<table> has <n> regions with a key outside the list of areas.",
    "eurostat_nuts_pl_listed": "<table> has <n> new regions of Eurostat outside our list.",
    "fact_grain_semiannual": "<table> has <n> values twice.",
    "fact_grain": "<table> has <n> values twice.",
    "fact_keys": "<table> has <n> rows with an empty key or a key outside its list.",
    "geo_neighbour_symmetry": "<table> has <n> neighbours in one direction only.",
    "gunb_rwdz_areas": "<table> has <n> months without all areas.",
    "gus_dbw_area_current": "<table> has <n> areas with a changed code or name.",
    "ids_series_observed_only": "<table> has <n> series without a description of the publisher.",
    "indicator_subject_domain": "<table> has <n> rows with an unknown subject.",
    "kgpsp_interventions_city_districts": "<table> has <n> years without the districts of a city.",
    "knf_banking_selected_items": "<table> lacks <n> items of the publisher.",
    "kpi_geography_unmatched": "<table> has <n> values of KPIs without a known area.",
    "kpi_keys_match_bridge": "<table> has <n> KPIs with another list of series than the list of KPIs.",
    "kpi_measure_activated": "<table> has <n> series of KPIs outside the build.",
    "kpi_unit_base": "<table> has <n> series with a unit of another kind than their KPI.",
    "kpi_v2_map_keys": "<table> has <n> KPIs twice.",
    "map_exact_synonyms": "<table> has <n> codes with the same meaning.",
    "map_promotion_keys": "<table> has <n> codes with a key outside its list.",
    "nbp_bop_items": "<table> has <n> items more or less than the original file.",
    "nbp_bop_unplaced": "<table> has <n> numbers without a period.",
    "nbp_monetary_selected_items": "<table> lacks <n> items of the publisher.",
    "nfz_pharmacy_refunds_entities": "<table> has <n> parts more or less than the original files.",
    "nfz_pharmacy_refunds_partition": "<table> has <n> months with regions that do not add up to Poland.",
    "nfz_services_gold_benefits": "<table> lacks <n> services of the original files.",
    "nfz_services_repeated_areas": "<table> has <n> tables with an area twice.",
    "owid_charts_declared": "<table> has <n> charts with another unit than we state.",
    "owid_observations_charts": "<table> has <n> charts without values or with values of the future.",
    "topic_quality": "<table> has <n> topics against the rules of topics.",
    "topic_quality_warn": "<table> has <n> topics to look at.",
    "topic_seeds": "<table> has <n> rows with an unknown key.",
    "unctad_areas_present": "<table> lacks <n> areas of the publisher.",
    "unece_measures_match": "<table> lacks <n> series of the publisher.",
    "unhcr_selection": "<table> has <n> rows outside the chosen selection.",
    "wikidata_terc_several_items": "<table> has <n> municipalities with two entries in Wikidata.",
    "world_bank_gem_series": "<table> lacks <n> series of the publisher.",
    "xbrl_filings_fact_conflicts": "<table> has <n> facts with two different values.",
    "xbrl_filings_lei": "<table> has <n> filings without a valid company number.",
    "zus_psz_health_months": "<table> has <n> rows outside the months of their file.",
    "zus_psz_voivodeships": "<table> has <n> periods without all voivodeships.",
}
FAILED = """Failure in test fact_grain (tests/fact_grain.sql)
  Got 3 results, configured to fail if != 0
  compiled code at target/compiled/x/tests/fact_grain.sql
Failure in test not_null_fact_prices_monthly_value (models/gold/facts/_facts.yml)
  Got 1 result, configured to fail if != 0"""


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.sentences")


def refused(files: dict[str, str]) -> str:
    """What the check of a pull request with these files in warehouse/tests refuses."""
    root = Path(tempfile.mkdtemp())
    for name, text in files.items():
        path = root / "warehouse" / "tests" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return f"refused: {', '.join(module().check_pull_request(root)) or 'nothing'}"


def said(table: str, error: str, files: dict[str, Any]) -> list[str]:
    """What the build prints about a failed table."""
    out = io.StringIO()
    with bucket(files), contextlib.redirect_stdout(out):
        module().failed(table, error)
    return out.getvalue().strip().splitlines()


def main() -> int:
    """All scenarios of QUAL-004."""
    cases = Cases()
    prices = "gold.fact_prices_monthly"
    kept = {"_control/state/build.json": [{"table": "gold.x"}, {"table": prices, "last_good": "2026-12-20"}]}
    cases.same(
        "S-QUAL-004-1",
        "fact_grain, 3 rows",
        found=lambda: '"' + module().sentence("fact_grain", 3, prices, "2026-12-20") + '"',
        expected='"fact_prices_monthly has 3 values twice. Prices stay as of 20 Dec. The maintainer has to act."',
    )
    cases.same(
        "S-QUAL-004-1",
        "1 row of a table that is no fact, and no day",
        found=lambda: module().sentence("fact_grain", 1, "silver.nbp_rates", ""),
        expected="nbp_rates has 1 value twice. The last content stays. The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-004-1",
        "a table that is no fact, first days of a month",
        found=lambda: module().sentence("bis_series_not_empty", 1, "silver.bis_observations", "2026-12-03"),
        expected="bis_observations has 1 series without values. The table stays as of 3 Dec. "
        "The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-004-1",
        "the labour market",
        found=lambda: module().sentence("fact_keys", 2, "gold.fact_labour_market_monthly", "2026-12-20"),
        expected="fact_labour_market_monthly has 2 rows with an empty key or a key outside its list. "
        "Labour market stays as of 20 Dec. The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-004-1",
        "the build tells it about a failed table",
        found=lambda: said(prices, FAILED, kept),
        expected=[
            f"::error::fact_prices_monthly has {what} Prices stay as of 20 Dec. The maintainer has to act."
            for what in ("3 values twice.", "1 row with an empty key.")
        ],
    )
    cases.same(
        "S-QUAL-004-1",
        "a failure that is no check, without a kept state",
        found=lambda: said(prices, "Runtime Error in model fact_prices_monthly\n  out of memory", {}),
        expected=[
            "::error::fact_prices_monthly could not be built. The last content stays. The maintainer has to act."
        ],
    )
    cases.same(
        "S-QUAL-004-1",
        "it is told by the build",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.sentences"),
        expected="warehouse.quality.sentences:failed, at: table_failed",
    )
    cases.same(
        "S-QUAL-004-2",
        "new_check.sql without a sentence",
        found=lambda: refused(
            {
                "new_check.sql": "select 1",
                "with_words.sql": "-- sentence: <table> has <n> odd rows.\nselect 1",
                "nbp_rates_complete.sql": "select 1",
                "generic/any.sql": "select 1",
            }
        ),
        expected="refused: new_check",
    )
    cases.same(
        "S-QUAL-004-2",
        "a check without words is still named",
        found=lambda: module().sentence("new_check", 2, "silver.a", ""),
        expected="a did not pass the check new_check. The last content stays. The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-004-3",
        "*_complete",
        found=lambda: '"' + module().problem("nbp_rates_complete") + '"',
        expected='"<table> has fewer rows than its original file."',
    )
    cases.same(
        "S-QUAL-004-3",
        "every check of warehouse/tests",
        found=lambda: (
            module().check_pull_request(ROOT),
            [path.stem for path in (ROOT / "warehouse" / "tests").glob("*.sql") if not module().problem(path.stem)],
        ),
        expected=([], []),
    )
    cases.same(
        "S-QUAL-004-3",
        "the words of the groups",
        found=lambda: {name: module().GROUPS.get(name) for name in GROUPS},
        expected=GROUPS,
    )
    cases.same(
        "S-QUAL-004-3",
        "the words of the others",
        found=lambda: {name: module().SENTENCES.get(name) for name in SENTENCES},
        expected=SENTENCES,
    )
    cases.same(
        "S-QUAL-004-3",
        "a sentence of its own counts before the group",
        found=lambda: module().problem("dim_indicator_rows"),
        expected=SENTENCES["dim_indicator_rows"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
