"""What waits for a late table (PUBL-015). The list of late tables comes from warehouse/build_parts/late_tables.py."""

from __future__ import annotations

from typing import Any

import pyarrow as pa

from ingestion.common import r2
from warehouse.build_parts import late_tables
from warehouse.kpi import fact_names, measure_keys, subject_areas


def table_of(tables: list[str]) -> str:
    """The first of these tables that stands in the list of late tables; "" when none does."""
    late = late_tables.read()
    return next((table for table in tables if table in late), "")


def late_kpis(kpis: set[str]) -> dict[str, str]:
    """The KPIs with a late table of facts among those they are made from: KPI to that table."""
    late = late_tables.read()
    if not late:
        return {}
    bridge, indicator, listed = _catalog_tables(r2.catalog())
    found: dict[str, str] = {}
    for kpi in sorted(kpis):
        hits = [table for table in _facts_of(bridge, indicator, listed, kpi) if table in late]
        if hits:
            found[kpi] = hits[0]
    return found


def said(table: str) -> str:
    """The words of the report for a file that was left as it was because of a late table."""
    return f"unchanged: {table} is late"


def _catalog_tables(cat: Any) -> tuple[pa.Table, pa.Table, set[str]]:
    """The KPI bridge and the indicator table, and the names of the Gold tables."""
    bridge = cat.load_table("gold.bridge_kpi_measure").scan(selected_fields=("kpi_key", "measure_key")).to_arrow()
    indicator = (
        cat.load_table("gold.dim_indicator")
        .scan(selected_fields=("measure_key", "subject_area", "frequencies"))
        .to_arrow()
    )
    listed = {name for _namespace, name in cat.list_tables("gold")}
    return bridge, indicator, listed


def _facts_of(bridge: pa.Table, indicator: pa.Table, listed: set[str], kpi: str) -> list[str]:
    """The fact tables, as gold.<name>, that the measures of one KPI are read from."""
    keys = measure_keys(bridge, {kpi})
    subjects = subject_areas(indicator, keys)
    return [f"gold.{name}" for name in fact_names(list(subjects.values()), listed)]
