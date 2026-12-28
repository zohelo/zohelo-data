"""Reads the tables of Gold that the published files are made from.

Moved here from warehouse/publish.py by PUBL-001.
Holds, unchanged: PREFIX, V2_ONLY_SOURCES, SWAP_RECHECK_SECONDS, gold, BUILD_WAIT_SECONDS, read_tables,
CATALOG_TABLES, CATALOG_COLUMNS, CATALOG_FLAGS, catalog_table, catalog_tables, COVERAGE, GEO, GEO_UNITS, GEO_NAMES,
RELEASES, TOPIC_TABLES, live_catalog_files, support_reads, v1_rows, preload, DEFER_HOURS, deferred,
published_age_hours.
"""

from __future__ import annotations

from datetime import datetime
import json
import time
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc

from warehouse import seed_rows
from warehouse.publish_parts.rules import DOMAIN_COLUMNS, get, licence_blocked, parquet, put, seed

PREFIX = "06_published/v1/"

# Sources that reach the published contract v2 only, never v1 (zohelo.com): v1 orders values by source_key, so a new
# source would change what zohelo.com shows first (review of #2758). BIS, ILOSTAT, UNDP HDR, UNdata and UNECE (#2861)
# feed published KPIs too (unemployment_rate, population, the GDP KPIs); Our World in Data (#2982) feeds gdp_per_capita.
V2_ONLY_SOURCES = {"ecb", "bis", "ilostat", "undp_hdr", "undata", "unece", "owid"}

CATALOG_TABLES = {
    "dim_kpi": "kpi",
    "kpi_measure": "kpi_measure",
    "kpi_dimension": "kpi_dimension",
    "dim_domain": "domain",
    "dim_unit": "unit",
    "dim_source": "dim_source",
    "dim_licence": "licence",
    "freshness": "freshness",
}

# Contract files whose Gold table has more than the file: catalog/<name>.parquet keeps exactly these columns and only
# the rows that are neither a special member nor inferred (gold.dim_source gained source_sk, is_special, is_inferred and
# the rows _U and inferred sources in the Gold redesign P2, #3643; the file stays as it was; gold.domain gained
# subject_area, #3668).
CATALOG_COLUMNS = {
    "dim_domain": DOMAIN_COLUMNS,
    "dim_source": (
        "source_system",
        "name_pl",
        "name_en",
        "publisher",
        "family",
        "block_kind",
        "register_id",
        "provider_type",
        "licence_key",
        "url",
    ),
}

CATALOG_FLAGS = ("is_special", "is_inferred")

# silver.prg_units unit_level → geo/<level>.geojson level; simplification tolerance in degrees (about 350–550 m).
GEO = {"kraj": "country", "wojewodztwo": "voivodeship", "powiat": "powiat", "gmina": "gmina"}

# The tables gold.publish reads besides the KPI inputs (warehouse/kpi.py). Like those, every one of them is read before
# the first write (preload, support_reads): seeds are dropped and loaded again by a concurrent silver_gold.build, and a
# read in the middle of the writes left v1 written and topics.json and v2 not (#2944).
COVERAGE = ("gold", "coverage")

GEO_UNITS = ("silver", "prg_units")

GEO_NAMES = ("gold", "dim_geography")

RELEASES = ("silver", "releases")

BRIDGE_RELEASE_KPI = ("gold", "bridge_release_kpi")

TOPIC_TABLES = (
    "topic_rank",
    "topic_matches",
    "topic",
    "topic_kpi",
    "news_outlet",
    "release_calendar",
    "kpi_v2_map",
    "release_kpi",
)


def support_reads(namespace: str, production: bool) -> dict[tuple[str, str], tuple[str, dict[str, Any]]]:
    """Every table a run reads besides the KPI inputs: (namespace, table) → (the files it feeds, the pyiceberg
    scan arguments). ``production`` adds what only the production run writes (topics.json, contract v2).
    ValueError when two uses of one table would need different scans."""
    from pyiceberg.expressions import In

    reads: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}

    def add(key: tuple[str, str], feeds: str, **scan) -> None:
        if key in reads and reads[key][1] != scan:
            raise ValueError(f"{'.'.join(key)} is read with two different scans")
        reads[key] = (f"{reads[key][0]}, {feeds}" if key in reads else feeds, scan)

    add(COVERAGE, "checked_at of every file")
    for name, table in CATALOG_TABLES.items():
        add((namespace, table), f"catalog/{name}.parquet")
    add(
        GEO_UNITS,
        "geo/<level>.geojson",
        row_filter=In("unit_level", list(GEO)),
        selected_fields=("unit_level", "teryt_code", "geometry_wkb"),
    )
    add(
        GEO_NAMES,
        "geo/<level>.geojson",
        row_filter=In("level_name", ["country", "wojewodztwo", "powiat", "gmina"]),
        selected_fields=("geography_key", "name_pl", "name_en", "parent_key"),
    )
    if production:
        for table in TOPIC_TABLES:
            add(("gold", table), "topics.json")
        add(RELEASES, "topics.json, v2 calendar.json")
        add(BRIDGE_RELEASE_KPI, "releases kpi_keys, topics.json, v2 calendar.json")
    return reads


def v1_rows(metrics: pa.Table) -> pa.Table:
    """The KPI rows (warehouse/kpi.py) that v1 publishes: every source except V2_ONLY_SOURCES; pure."""
    keep = pc.invert(pc.is_in(metrics.column("source_system"), value_set=pa.array(sorted(V2_ONLY_SOURCES))))
    return metrics.filter(keep)


# A concurrent silver_gold.build (another source's run; its concurrency group is not gold.publish's) swaps tables
# (dbt __dbt_tmp/__dbt_backup renames, seeds dropped and recreated), so a table can be missing for a few seconds:
# gold.news_outlet in prod run 43157796127 (#2793). A table not found is looked up again after these waits.
SWAP_RECHECK_SECONDS = (10, 20)


def gold(cat, namespace: str, name: str, waits: tuple[float, ...] = SWAP_RECHECK_SECONDS, **scan) -> pa.Table:
    """A catalog table as Arrow (``scan``: pyiceberg scan arguments, default the whole table); NoSuchTableError
    only when it is still missing after the swap re-checks."""
    from pyiceberg.exceptions import NoSuchTableError

    for wait in (*waits, None):
        try:
            return cat.load_table((namespace, name)).scan(**scan).to_arrow()
        except NoSuchTableError:
            if wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


# A table that feeds a live published file and is missing is waited for: another source's silver_gold.build can
# hold it away for seconds (a swap) or minutes (a retry after a catalog 429, a long model, a seed that is dropped
# and loaded again). Only the missing tables are read again, after these waits (9 minutes in all; the job's
# timeout is 30).
BUILD_WAIT_SECONDS = (10, 20, 30, 60, 120, 150, 150)

# Still missing after that: this run writes nothing and ends green with a warning while the live files are
# younger than this; older than this (or of unknown age) the run fails. A failed build raises its own alert.
DEFER_HOURS = 6


def read_tables(
    cat,
    wanted: list[tuple[str, str]],
    waited_for: set[tuple[str, str]],
    waits=BUILD_WAIT_SECONDS,
    scans=None,
    never_empty=frozenset(),
):
    """Read the (namespace, table) pairs in ``wanted``; returns ``(tables, missing, empty)``.

    Every table is read once (``scans``: pyiceberg scan arguments per pair, default the whole table). Those
    missing and in ``waited_for`` (they feed a file that is live) are read again after each wait, until none of
    them is missing or the waits are used up. A missing table that feeds no live file (not built yet) is not
    waited for. A table that was read is not read again. A table in ``never_empty`` that is read with no rows
    counts as missing (a seed between its create and its insert); ``empty`` names those among ``missing``."""
    from pyiceberg.exceptions import NoSuchTableError

    tables: dict[tuple[str, str], pa.Table] = {}
    pending = list(dict.fromkeys(wanted))
    not_waited: list[tuple[str, str]] = []
    empty: set[tuple[str, str]] = set()
    for round_number, wait in enumerate((None, *waits)):
        if wait is not None:
            time.sleep(wait)
        still = []
        for key in pending:
            try:
                table = gold(cat, *key, waits=(), **(scans or {}).get(key, {}))
            except NoSuchTableError:
                empty.discard(key)
                still.append(key)
                continue
            if key in never_empty and table.num_rows == 0:
                empty.add(key)
                still.append(key)
                continue
            empty.discard(key)
            tables[key] = table
        if round_number == 0:
            not_waited = [key for key in still if key not in waited_for]
        pending = [key for key in still if key in waited_for]
        if not pending:
            break
    missing = not_waited + pending
    return tables, missing, sorted(empty & set(missing))


def published_age_hours(client, prefix: str, now: datetime) -> float | None:
    """Hours since the live ``catalog/catalog.json`` under prefix was generated; None when it cannot be told."""
    try:
        stamp = json.loads(get(client, prefix + "catalog/catalog.json"))["generated_at"]
        return (now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds() / 3600
    except Exception:  # no file, unreadable, no stamp: the caller treats an unknown age as too old
        return None


def live_catalog_files(client, prefix: str) -> set[str]:
    """The CATALOG_TABLES names whose catalog/<name>.parquet is published under prefix."""
    from ingestion.common.r2 import req

    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Prefix=prefix + "catalog/"
    )
    keys = {str(item["Key"]) for page in pages for item in page.get("Contents", [])}
    return {name for name in CATALOG_TABLES if prefix + f"catalog/{name}.parquet" in keys}


def catalog_table(name: str, table: pa.Table) -> pa.Table:
    """The rows and columns of catalog/<name>.parquet from its Gold table; pure. For a CATALOG_COLUMNS file: the rows
    whose CATALOG_FLAGS are not true (a table built before the flags has none, so every row), then exactly its
    columns in that order (KeyError when the table lacks one). Every other file takes the table as it is."""
    columns = CATALOG_COLUMNS.get(name)
    if columns is None:
        return table
    for flag in CATALOG_FLAGS:
        if flag in table.column_names:
            table = table.filter(pc.invert(pc.fill_null(table.column(flag), False)))
    return table.select(list(columns))


def catalog_tables(client, prefix: str, namespace: str, tables: dict[tuple[str, str], pa.Table]) -> dict[str, Any]:
    """Write catalog/<name>.parquet for every CATALOG_TABLES entry whose Gold table exists. ``tables``: the tables
    read before the first write (preload); one that is not among them has no table and no live file yet."""
    written: dict[str, int] = {}
    missing: list[str] = []
    for name, table_name in CATALOG_TABLES.items():
        table = tables.get((namespace, table_name))
        if table is None:
            missing.append(name)
            continue
        table = catalog_table(name, table)
        put(client, prefix + f"catalog/{name}.parquet", parquet(table), "application/vnd.apache.parquet")
        written[name] = table.num_rows
    return {"written": written, "missing": missing}


def with_kpi_keys(releases: pa.Table, bridge: pa.Table) -> pa.Table:
    """The releases with kpi_keys made from the bridge: the KPI keys of a release in alphabetical order, joined by ";"
    and "" without one; pure."""
    keys: dict[str, set[str]] = {}
    pairs = zip(bridge.column("release_id").to_pylist(), bridge.column("kpi_key").to_pylist(), strict=True)
    for release_id, kpi_key in pairs:
        keys.setdefault(release_id, set()).add(kpi_key)
    joined = [";".join(sorted(keys.get(rid, set()))) for rid in releases.column("release_id").to_pylist()]
    column = pa.array(joined, type=pa.string())
    if "kpi_keys" in releases.column_names:
        return releases.set_column(releases.column_names.index("kpi_keys"), "kpi_keys", column)
    return releases.append_column("kpi_keys", column)


def releases_with_links(tables: dict[tuple[str, str], pa.Table]) -> dict[tuple[str, str], pa.Table]:
    """The tables with the kpi_keys of silver.releases taken from the bridge; a table not read is left out."""
    if RELEASES not in tables or BRIDGE_RELEASE_KPI not in tables:
        return tables
    return tables | {RELEASES: with_kpi_keys(tables[RELEASES], tables[BRIDGE_RELEASE_KPI])}


def preload(cat, client, prefix: str, namespace: str, measures, licensed: set[str], v2: bool) -> dict[str, Any]:
    """Read every table this run publishes from, before the first write (#2834, #2944).

    Returns ``tables`` ((namespace, table) → Arrow), ``v2_only`` (v2 concepts that are not v1 tables of this run)
    and ``lost``: the tables that feed live files but are still missing after the waits of read_tables, each with
    what it feeds. The rows of a KPI that has no live file (not built yet) are not waited for and
    are not lost; the same holds for a catalog table (support_reads) without a live catalog/<name>.parquet. Every
    other table of support_reads is always waited for. A support table that is a seed with rows in the repository
    and is read with no rows counts as missing (dbt creates a seed's table before it inserts the rows)."""
    from warehouse import publish_v2

    v1 = [
        k["kpi_key"]
        for k in seed("kpi")
        if k["status"] == "published" and not licence_blocked(k["kpi_key"], measures, licensed)
    ]
    wanted = [(namespace, f"metrics_{key}") for key in v1]
    live = {p.split("/")[1] for p in publish_v2.kpi_objects(client, prefix) if p.endswith("/series.parquet")}
    waited_for = {(namespace, f"metrics_{key}") for key in v1 if key in live}
    feeds: dict[tuple[str, str], set[str]] = {(namespace, f"metrics_{key}"): {f"v1 {key}"} for key in v1}
    support = support_reads(namespace, production=prefix == PREFIX)
    catalog_live = {(namespace, CATALOG_TABLES[name]) for name in live_catalog_files(client, prefix)}
    catalog_keys = {(namespace, table) for table in CATALOG_TABLES.values()}
    for table, (fed, _scan) in support.items():
        if table in feeds:
            raise ValueError(f"{'.'.join(table)} is read as KPI rows and as a support table")
        wanted.append(table)
        feeds[table] = {fed}
        if table not in catalog_keys or table in catalog_live:
            waited_for.add(table)
    v2_only: list[str] = []
    if v2:
        live_v2 = {
            p.split("/")[1] for p in publish_v2.kpi_objects(client, publish_v2.V2_PREFIX) if p.endswith("/series.json")
        }
        for entry in publish_v2.v2_kpis(seed("kpi"), seed("kpi_v2_map")):
            table = ("gold", f"metrics_{entry['concept']}")
            if table not in wanted:
                wanted.append(table)
                v2_only.append(entry["concept"])
            feeds.setdefault(table, set()).add(f"v2 {entry['kpi_key']}")
            if entry["kpi_key"] in live_v2:
                waited_for.add(table)
    seeds = {table for table in support if seed_rows.exists(table[1]) and seed(table[1])}
    kpi_tables = {t for t in wanted if t[1].startswith("metrics_")}
    tables, missing, empty = read_tables(
        cat,
        [t for t in wanted if t not in kpi_tables],
        waited_for,
        scans={t: scan for t, (_fed, scan) in support.items()},
        never_empty=seeds,
    )
    tables = releases_with_links(tables)
    # The KPI rows from the facts and dimensions (warehouse/kpi.py, #3609), each under the key (namespace,
    # metrics_<kpi>) that the writers below and publish_v2 take; no gold.metrics_* table is read.
    from warehouse import kpi

    exported = {name[len("metrics_") :] for _ns, name in kpi_tables} & kpi.defined()
    missing += sorted(t for t in kpi_tables if t[1][len("metrics_") :] not in exported)
    read_kpi = kpi.read(cat, namespace, exported) if exported else {"inputs": None, "lost": [], "orphans": 0}
    result: dict[str, Any] = {"v2_only": v2_only}
    result["kpi"] = {k: v for k, v in read_kpi.items() if k != "inputs"} | {"concepts": len(exported)}
    gaps = {k: read_kpi.get(k) for k in ("unassigned", "absent_facts", "unmodelled_facts") if read_kpi.get(k)}
    if gaps:  # measures or facts the KPI rows silently lack; not a defer (a writer adds facts block by block)
        from ingestion.common.report import annotate

        annotate("warning", "gold.publish: KPI measures without subject-fact rows, or facts without a model", gaps)
    if read_kpi["lost"]:
        return result | {"tables": tables, "lost": {name: ["KPI inputs"] for name in read_kpi["lost"]}}
    if exported:
        for concept, table in kpi.rows(read_kpi["inputs"], exported).items():
            key = (namespace, f"metrics_{concept}")
            if table.num_rows == 0 and key in waited_for:  # live files, no rows: never overwritten with empty ones
                missing.append(key)
                empty.append(key)
                continue
            tables[key] = table
    lost = {
        f"{ns}.{name}": sorted(feeds[(ns, name)]) + (["read with no rows"] if (ns, name) in empty else [])
        for ns, name in missing
        if (ns, name) in waited_for
    }
    return result | {"tables": tables, "lost": lost}


def deferred(client, prefix: str, lost: dict[str, list[str]], now: datetime) -> dict[str, Any]:
    """End a run that lost a table that feeds live files without writing or removing anything (#2834, #2944).

    The live files stay as the last complete publish wrote them. While they are at most DEFER_HOURS old the run
    ends green with a warning (the next publish, after the build that holds the table, catches up); older, or of
    unknown age, it fails."""
    from ingestion.common.report import annotate

    age = published_age_hours(client, prefix, now)
    detail = {
        "missing_tables": lost,
        "waited_seconds": sum(BUILD_WAIT_SECONDS),
        "published_age_hours": None if age is None else round(age, 2),
        "defer_hours": DEFER_HOURS,
        "written": 0,
        "removed": 0,
    }
    if age is None or age > DEFER_HOURS:
        annotate("error", "gold.publish: tables of live files are missing, nothing written", detail)
        raise ValueError(f"Tables of live files are missing and the published files are stale: {sorted(lost)}")
    annotate("warning", "gold.publish: deferred, tables of live files are missing (a build is running)", detail)
    return {"deferred": detail}
