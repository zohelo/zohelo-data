"""How many rows of today's clean tables have an empty column in their key. Reads only."""

from pyiceberg.expressions import IsNull

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

TABLES = {
    "eurostat_codes": "agency_id codelist_id",
    "eurostat_dimensions": "dimension_id",
    "nbp_bop_observations": "entity currency item_code",
    "nbp_bop_services": "flow year partner_name item_code",
    "treasury_debt": "header_row item_occurrence",
    **{
        f"unctad_{name}": "dimensions"
        for name in "fdi_flows_stock merchandise_trade services_trade digital_services_trade commodity_prices "
        "liner_shipping_connectivity merchant_fleet seaborne_trade port_calls".split()
    },
    "cepik_vehicle_registrations": "table_code group_code period_year period_month",
    "nfz_services_basic_data": "entity source_row_number",
    "oecd_cli": "series_key",
    "gus_psr2020_matrix": "entity sheet_name row_number column_number",
    "krus_benefits": "year",
    "pkw_results": "source_row column_number",
    "ilostat_observations": "series_key",
    "mf_jst_budget_summary": "unit_type period_date section item_label item_occurrence measure_code",
    "public_debt": "header_row item_occurrence",
    "dbw_observations": "entity_id indicator_id section_id period_id presentation_id year",
}
found = {}
for name, columns in TABLES.items():
    try:
        table = catalog().load_table(("silver", name))
        for column in columns.split():
            if count := table.scan(row_filter=IsNull(column)).count():
                found[f"{name}.{column}"] = count
    except Exception as error:
        found[name] = f"{type(error).__name__}: {error}"[:200]
annotate("notice", "empty keys", found or "none")
