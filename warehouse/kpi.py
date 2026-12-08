"""KPI rows exported from the Gold facts and dimensions (Gold redesign P1, #3609, O55).

Replaces the ``gold.metrics_<kpi>`` tables as the input of ``gold.publish``: the same rows and columns that
``poc_concept_metrics()`` (warehouse/macros/poc_metrics.sql) wrote, built in memory from the five facts,
``dim_series``, ``dim_measure``, ``dim_geography``, ``dim_calendar`` and ``gold.bridge_kpi_measure``. Nothing is
stored back in Gold. The value is normalised to the KPI's unit only here, by the one text of ``poc_rescale`` (D33);
the facts keep values as published.

``warehouse.yaml`` ``kpi_source`` selects the path in ``gold.publish``: ``metrics`` (the tables, until the switch)
or ``facts`` (this module). A KPI is exported only when it is defined in the semantic layer (``defined()``: it has a
file under semantic_models/kpi/), so the published set cannot change by the switch itself.

Two guards keep a concurrent build from going unnoticed (a build swaps blocks in the facts and ``dim_series``
separately, where one metrics table was one consistent snapshot): the snapshot ids of the tables read are taken
before and after the scans, and a fact row whose series has no ``dim_series`` row (an orphan) is never dropped by
the join. Either one means read again after the next wait, and when the waits are used up the inputs are lost
(``gold.publish`` then defers, as for a missing table).
"""

from __future__ import annotations

from pathlib import Path
import re
import time
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.compute as pc

PROJECT = Path(__file__).resolve().parent
FACTS = ("fact_annual", "fact_semiannual", "fact_quarterly", "fact_monthly", "fact_daily")
BRIDGE = "bridge_kpi_measure"
DIMS = ("dim_series", "dim_measure", "dim_geography", "dim_calendar")
TABLES = (BRIDGE, *FACTS, *DIMS)
FACT_FIELDS = (
    "series_key",
    "measure_key",
    "geography_key",
    "date_key",
    "frequency",
    "value",
    "observation_status_key",
    "source_system",
)
# The columns of the old metrics tables, in their order (poc_concept_metrics()).
COLUMNS = (
    "concept_key",
    "source_system",
    "measure_key",
    "measure_name",
    "definition",
    "series_key",
    "breakdown_json",
    "geography_key",
    "geography_name",
    "geography_level",
    "country_key",
    "wojewodztwo_key",
    "date_key",
    "year",
    "month_label",
    "frequency",
    "value",
    "unit",
    "value_published",
    "unit_published",
    "observation_status_key",
)


def defined() -> set[str]:
    """The KPIs defined in the semantic layer: the stems of semantic_models/kpi/*.yml."""
    from warehouse import semantic

    return semantic.defined()


def rescale_sql(value: str, ratio: str) -> str:
    """The poc_rescale macro of warehouse/macros/poc_metrics.sql rendered for these expressions: the one text of
    the KPI rescale, shared with the dbt models and tests."""
    import jinja2

    text = (PROJECT / "macros" / "poc_metrics.sql").read_text(encoding="utf-8")
    match = re.search(r"\{% macro poc_rescale\(value, ratio\) %\}.*?\{% endmacro %\}", text, re.S)
    if not match:
        raise ValueError("poc_rescale not found in warehouse/macros/poc_metrics.sql")
    return str(jinja2.Environment().from_string(match.group(0)).module.poc_rescale(value, ratio)).strip()


def measure_keys(bridge: pa.Table, concepts: set[str]) -> list[str]:
    """The measures of the wanted KPIs, from the bridge."""
    rows = bridge.select(["kpi_key", "measure_key"]).to_pylist()
    return sorted({r["measure_key"] for r in rows if r["kpi_key"] in concepts})


def input_scans(namespace: str, keys: list[str]) -> dict[tuple[str, str], dict[str, Any]]:
    """(namespace, table) → pyiceberg scan arguments of the facts and dimensions rows() reads, given the measures."""
    from pyiceberg.expressions import In

    scans: dict[tuple[str, str], dict[str, Any]] = {
        (namespace, fact): {"row_filter": In("measure_key", keys), "selected_fields": FACT_FIELDS} for fact in FACTS
    }
    scans[(namespace, "dim_series")] = {
        "row_filter": In("measure_key", keys),
        "selected_fields": ("series_key", "breakdown_json", "is_total"),
    }
    scans[(namespace, "dim_measure")] = {
        "row_filter": In("measure_key", keys),
        "selected_fields": ("measure_key", "measure_name", "unit_key"),
    }
    scans[(namespace, "dim_geography")] = {
        "selected_fields": ("geography_key", "name", "level_name", "country_key", "wojewodztwo_key"),
    }
    scans[(namespace, "dim_calendar")] = {"selected_fields": ("date_key", "year", "month_label")}
    return scans


def snapshots(cat, namespace: str) -> dict[str, int | None]:
    """The current snapshot id of each table read (None when it is missing)."""
    from pyiceberg.exceptions import NoSuchTableError

    ids: dict[str, int | None] = {}
    for name in TABLES:
        try:
            ids[name] = cat.load_table((namespace, name)).metadata.current_snapshot_id
        except NoSuchTableError:
            ids[name] = None
    return ids


def connect(inputs: dict[str, pa.Table]) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection with the inputs registered: facts (the five facts in one), bridge and the dimensions."""
    con = duckdb.connect()
    facts = [inputs[f].select(list(FACT_FIELDS)) for f in FACTS]
    con.register("facts", pa.concat_tables(facts, promote_options="permissive"))
    con.register("bridge", inputs[BRIDGE])
    for name in DIMS:
        con.register(name, inputs[name])
    return con


def orphans(inputs: dict[str, pa.Table]) -> int:
    """Fact rows of a wanted measure whose series has no dim_series row: a build swapped one table and not the
    other while they were read."""
    con = connect(inputs)
    return con.execute("select count(*) from facts as f anti join dim_series as s using (series_key)").fetchone()[0]


def read(cat, namespace: str, concepts: set[str], waits=None) -> dict[str, Any]:
    """The inputs of rows() for the wanted KPIs, read through publish.read_tables.

    Returns ``inputs`` (table name → Arrow; None when lost), ``lost`` (the tables still missing after the waits, or
    the reason the reads never agreed), ``orphans`` and ``snapshots`` (the ids the inputs were read at), and
    ``attempts``. Every table feeds live files, so every one is waited for."""
    from warehouse.publish import BUILD_WAIT_SECONDS, read_tables

    waits = BUILD_WAIT_SECONDS if waits is None else waits
    bridge_key = (namespace, BRIDGE)
    reason: list[str] = []
    found = 0
    for attempt, wait in enumerate((None, *waits), start=1):
        if wait is not None:
            time.sleep(wait)
        before = snapshots(cat, namespace)
        tables, missing, _ = read_tables(cat, [bridge_key], {bridge_key}, waits=waits, never_empty={bridge_key})
        if missing:
            return {"inputs": None, "lost": [f"{namespace}.{BRIDGE}"], "orphans": 0, "attempts": attempt}
        keys = measure_keys(tables[bridge_key], concepts)
        scans = input_scans(namespace, keys)
        read_in, missing, _ = read_tables(cat, list(scans), set(scans), waits=waits, scans=scans)
        if missing:
            return {"inputs": None, "lost": sorted(".".join(k) for k in missing), "orphans": 0, "attempts": attempt}
        inputs = {BRIDGE: tables[bridge_key], **{name: t for (_ns, name), t in read_in.items()}}
        after = snapshots(cat, namespace)
        found = orphans(inputs)
        if before == after and not found:
            return {"inputs": inputs, "lost": [], "orphans": 0, "snapshots": after, "attempts": attempt}
        reason = [n for n in TABLES if before[n] != after[n]]
    lost = [f"{namespace}.{n} changed during the read" for n in reason] or [f"{found} fact rows without a series"]
    return {"inputs": None, "lost": lost, "orphans": found, "attempts": len(waits) + 1}


def rows(inputs: dict[str, pa.Table], concepts: set[str]) -> dict[str, pa.Table]:
    """One table per wanted KPI, with the rows and columns of its old gold.metrics_<kpi> table: total series,
    unmatched areas (`_X`) left out, the value normalised to the KPI's unit (D33). A KPI with no rows gives an
    empty table, as an empty metrics table did. Pure."""
    con = connect(inputs)
    con.register("wanted", pa.table({"kpi_key": pa.array(sorted(concepts), pa.string())}))
    rescale = rescale_sql("f.value", "b.ratio")
    table = con.sql(
        f"""
        select
            b.kpi_key as concept_key,
            f.source_system,
            f.measure_key,
            m.measure_name,
            b.definition,
            f.series_key,
            s.breakdown_json,
            f.geography_key,
            g.name as geography_name,
            g.level_name as geography_level,
            g.country_key,
            g.wojewodztwo_key,
            f.date_key,
            c.year,
            c.month_label,
            f.frequency,
            case when b.ratio is null or b.ratio = 1 then f.value else {rescale} end as value,
            case when b.ratio is null then m.unit_key else b.target_unit_key end as unit,
            f.value as value_published,
            m.unit_key as unit_published,
            f.observation_status_key
        from facts as f
        inner join bridge as b on f.measure_key = b.measure_key
        inner join wanted as w on b.kpi_key = w.kpi_key
        inner join dim_series as s on f.series_key = s.series_key
        inner join dim_measure as m on f.measure_key = m.measure_key
        left join dim_geography as g on f.geography_key = g.geography_key
        left join dim_calendar as c on f.date_key = c.date_key
        where s.is_total and f.geography_key <> '_X'
        order by concept_key, f.series_key, f.date_key, f.frequency
        """
    ).to_arrow_table()
    keys = table.column("concept_key")
    return {concept: table.filter(pc.equal(keys, concept)) for concept in sorted(concepts)}
