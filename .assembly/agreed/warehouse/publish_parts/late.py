"""What waits for a late table (PUBL-015). The list of late tables comes from warehouse/build_parts/late_tables.py."""


def table_of(tables: list[str]) -> str:
    """The first of these tables ("gold.topic_rank") that stands in the list of late tables; "" when none does."""


def late_kpis(kpis: set[str]) -> dict[str, str]:
    """The KPIs (keys of the list kpi) with a late table of facts among those they are made from: KPI to that table,
    {"inflation": "gold.fact_prices_monthly"}. With an empty list of late tables it asks the catalog for nothing."""


def said(table: str) -> str:
    """The words of the report: "unchanged: gold.fact_prices_monthly is late"."""
