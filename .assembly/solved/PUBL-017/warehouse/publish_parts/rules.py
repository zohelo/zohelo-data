"""Makes and checks the content of the files; nothing here names a group of tables.

Moved here from warehouse/publish.py by PUBL-001.
Holds, unchanged: UNRESOLVED_LICENCE, licensed_sources, licence_gated, licence_blocked, remove, iso, put, get,
checked, schema_checked, LEVELS, FREQ_RANK, period_label, compare_latest, kpi_latest, parquet, SERIES_LEVELS,
kpi_series, DOMAIN_COLUMNS, kpi_entry, catalog_json, status_json, CALENDAR_LINES, ics_text, ics_time, calendar_ics,
seed.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
import io
import json
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa

from ops.checks.published import _schema_problems
from warehouse import seed_rows

SCHEMAS = Path(__file__).resolve().parents[1] / "published" / "schemas"

LEVELS = {"country": "country", "wojewodztwo": "voivodeship"}  # Gold geography_level → contract level

FREQ_RANK = {"D": 1, "B": 2, "W": 3, "M": 4, "Q": 5, "S": 6, "A": 7}

UNRESOLVED_LICENCE = "unresolved"  # licence.csv: terms not established (licence gate, O37)

# Contract file catalog/<name>.parquet → Gold table (seeds kpi, kpi_measure, domain, unit, licence; models
# kpi_dimension, dim_source; freshness is not built yet).
CALENDAR_LINES = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//zohelo//gold.publish//EN",
    "CALSCALE:GREGORIAN",
    "X-WR-CALNAME:zohelo release calendar",
    "END:VCALENDAR",
]

# The published columns of domain.csv (catalog/dim_domain.parquet and catalog.json `domains`, contract v1 and v2):
# the seed gained subject_area (Gold redesign P4, #3668), which is internal and stays out of the published files.
DOMAIN_COLUMNS = ("domain_key", "level", "parent_key", "name_en", "name_pl", "csa_code", "sort")

# Gold geography_level → contract level of series.parquet (Polish NUTS 1 = makroregion, NUTS 2 = region).
SERIES_LEVELS = {
    "country": "country",
    "wojewodztwo": "voivodeship",
    "powiat": "powiat",
    "gmina": "gmina",
    "makroregion": "nuts1",
    "region": "nuts2",
    "nuts1": "nuts1",
    "nuts2": "nuts2",
}


def seed(name: str) -> list[dict[str, str]]:
    """The rows of a code list in the repository: a dbt seed or a list kept per source (warehouse/seed_rows.py)."""
    return seed_rows.rows(name)


def licensed_sources(sources: list[dict[str, str]], licences: list[dict[str, str]]) -> set[str]:
    """The source_keys whose rows may be published (licence gate, O37): the source's licence_key is a row of
    licence.csv and is not ``unresolved``; pure. A source missing from source.csv is never licensed."""
    known = {lic["licence_key"] for lic in licences} - {UNRESOLVED_LICENCE}
    return {s["source_key"] for s in sources if s.get("licence_key") in known}


def licence_gated(metrics: pa.Table, licensed: set[str], kpi_key: str = "") -> pa.Table:
    """The KPI rows (warehouse/kpi.py) whose source_system is licensed; pure. ValueError when a row has
    no source_system (a Gold defect, never counted as a licence removal)."""
    import pyarrow.compute as pc

    column = metrics.column("source_system")
    if column.null_count:
        raise ValueError(f"KPI {kpi_key}: {column.null_count} rows without source_system")
    return metrics.filter(pc.is_in(column, value_set=pa.array(sorted(licensed), pa.string())))


def licence_blocked(kpi_key: str, measures: list[dict[str, str]], licensed: set[str]) -> bool:
    """True when every source kpi_measure.csv maps for the KPI is unlicensed (decided by the seeds alone, never by a
    read): the KPI is out of the published layer and its files are removed; pure."""
    sources = {m["source_system"] for m in measures if m["kpi_key"] == kpi_key}
    return bool(sources) and not sources & licensed


def remove(client, key: str) -> None:
    """Delete one published object (a no-op when it does not exist)."""
    from ingestion.common.r2 import req

    client.delete_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=key)


def iso(ts: datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def period_label(date_key: date, frequency: str) -> str:
    if frequency == "A":
        return f"{date_key.year}"
    if frequency == "S":
        return f"{date_key.year}-H{1 if date_key.month <= 6 else 2}"
    if frequency == "Q":
        return f"{date_key.year}-Q{(date_key.month - 1) // 3 + 1}"
    if frequency == "M":
        return f"{date_key.year}-{date_key.month:02d}"
    return date_key.strftime("%Y-%m-%d")


def put(client, key: str, body: bytes, content_type: str = "application/json") -> int:
    from ingestion.common.r2 import req

    client.put_object(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"),
        Key=key,
        Body=body,
        ContentType=content_type,
        CacheControl="no-cache",
    )
    return len(body)


def compare_latest(latest: dict[str, Any], metrics: pa.Table) -> list[str]:
    """Values and previous values of latest that are not in the KPI rows for their source,
    geography and period; pure (no R2)."""
    gold_values: dict[tuple[str, str, str], set[float]] = {}
    for row in metrics.to_pylist():
        if row["geography_level"] not in LEVELS or row["value"] is None:
            continue
        key = (row["source_system"], row["geography_key"], period_label(row["date_key"], row["frequency"]))
        gold_values.setdefault(key, set()).add(float(row["value"]))
    problems = []
    for v in latest["values"]:
        pairs = [(v["period"], v["value"])]
        if "previous_period" in v:
            pairs.append((v["previous_period"], v.get("previous_value")))
        for period, value in pairs:
            if value not in gold_values.get((v["source_key"], v["geography_key"], period), set()):
                problems.append(
                    f"{latest['kpi_key']} {v['source_key']} {v['geography_key']} {period}: {value} not in Gold"
                )
    return problems


def get(client, key: str) -> bytes:
    from ingestion.common.r2 import req

    return client.get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=key)["Body"].read()


def kpi_latest(
    metrics: pa.Table,
    measures: list[dict],
    checked_at: dict[str, str],
    kpi_key: str,
    unit_key: str,
    generated_at: str,
) -> dict[str, Any]:
    """latest.json of one KPI from its rows (warehouse/kpi.py); pure (no R2)."""
    measure_rows = pa.table(
        {
            "kpi_key": pa.array([m["kpi_key"] for m in measures], pa.string()),
            "source_system": pa.array([m["source_system"] for m in measures], pa.string()),
            "measure_key_pattern": pa.array([m["measure_key_pattern"] for m in measures], pa.string()),
            "priority": pa.array([int(m["priority"]) for m in measures], pa.int64()),
            "unit_key": pa.array([m.get("unit_key") or unit_key for m in measures], pa.string()),
        }
    )
    ranks = pa.table({"frequency": list(FREQ_RANK), "freq_rank": list(FREQ_RANK.values())})
    con = duckdb.connect()
    con.register("metrics", metrics)
    con.register("measures", measure_rows)
    con.register("ranks", ranks)
    rows = con.execute(
        """
        with kept as (
            select * from metrics
            where geography_level in (select unnest(?)) and value is not null and geography_key <> '_X'
        ),
        prioritised as (
            select k.*, coalesce((
                select min(m.priority) from measures m
                where m.kpi_key = ? and m.source_system = k.source_system
                    and k.measure_key like m.measure_key_pattern
            ), 999) as priority, coalesce((
                select arg_min(m.unit_key, m.priority) from measures m
                where m.kpi_key = ? and m.source_system = k.source_system
                    and k.measure_key like m.measure_key_pattern
            ), ?) as value_unit_key
            from kept k
        ),
        series as (
            select source_system, geography_key, measure_key, frequency,
                min(r.freq_rank) as freq_rank, min(priority) as priority
            from prioritised p join ranks r using (frequency)
            group by all
        ),
        chosen as (
            select * from series
            qualify row_number() over (
                partition by source_system, geography_key order by freq_rank, priority, measure_key
            ) = 1
        ),
        ranked as (
            select p.source_system, p.geography_key, p.geography_level, p.date_key, p.frequency,
                p.value, p.observation_status_key, p.value_unit_key,
                row_number() over (
                    partition by p.source_system, p.geography_key
                    order by p.date_key desc, p.frequency, p.series_key
                ) as n
            from prioritised p join chosen c using (source_system, geography_key, measure_key, frequency)
        )
        select * from ranked where n <= 2
        order by source_system, geography_key, n
        """,
        [list(LEVELS), kpi_key, kpi_key, unit_key],
    ).fetchall()
    columns = [
        "source_system",
        "geography_key",
        "geography_level",
        "date_key",
        "frequency",
        "value",
        "status",
        "unit",
        "n",
    ]
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for row in (dict(zip(columns, r, strict=True)) for r in rows):
        key = (row["source_system"], row["geography_key"])
        if row["n"] == 1:
            latest[key] = {
                "source_key": row["source_system"],
                "geography_key": row["geography_key"],
                "geography_level": LEVELS[row["geography_level"]],
                "period": period_label(row["date_key"], row["frequency"]),
                "value": float(row["value"]),
                "unit_key": row["unit"],
                "flags": [] if row["status"] in (None, "ok") else [row["status"]],
                "checked_at": checked_at.get(row["source_system"], generated_at),
            }
        else:
            latest[key]["previous_period"] = period_label(row["date_key"], row["frequency"])
            latest[key]["previous_value"] = float(row["value"])
    level_order = {level: i for i, level in enumerate(LEVELS.values())}
    values = sorted(
        latest.values(), key=lambda v: (v["source_key"], level_order[v["geography_level"]], v["geography_key"])
    )
    return {"kpi_key": kpi_key, "unit_key": unit_key, "generated_at": generated_at, "values": values}


def parquet(table: pa.Table) -> bytes:
    import pyarrow.parquet as pq

    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="zstd")
    return buffer.getvalue()


def kpi_series(metrics: pa.Table, measures: list[dict], kpi_key: str, unit_key: str) -> pa.Table:
    """series.parquet of one KPI from its rows (warehouse/kpi.py); pure (no R2).

    Each row's unit_key is its measure's unit from kpi_measure (as in kpi_latest), else the KPI's unit.
    """
    levels = pa.table({"gold_level": list(SERIES_LEVELS), "contract_level": list(SERIES_LEVELS.values())})
    own = [m for m in measures if m["kpi_key"] == kpi_key]
    measure_rows = pa.table(
        {
            "source_system": pa.array([m["source_system"] for m in own], pa.string()),
            "measure_key_pattern": pa.array([m["measure_key_pattern"] for m in own], pa.string()),
            "priority": pa.array([int(m["priority"]) for m in own], pa.int64()),
            "unit_key": pa.array([m.get("unit_key") or unit_key for m in own], pa.string()),
        }
    )
    con = duckdb.connect()
    con.register("metrics", metrics)
    con.register("levels", levels)
    con.register("measures", measure_rows)
    con.sql(
        """
        create temp table kept as
        select m.*, coalesce(l.contract_level, m.geography_level, '_Z') as series_level
        from metrics m left join levels l on m.geography_level = l.gold_level
        where m.value is not null and m.geography_key <> '_X'
            and (m.geography_key = '_Z' or l.contract_level is not null)
        """
    )
    keys = sorted(
        row[0]
        for row in con.sql(
            "select distinct unnest(json_keys(breakdown_json)) from kept where breakdown_json is not null"
        ).fetchall()
    )
    dims = []
    for key in keys:
        path = "$." + json.dumps(key)
        distinct = con.sql(
            "select count(distinct coalesce(json_extract_string(breakdown_json, ?), '_T')) from kept", params=[path]
        ).fetchall()[0][0]
        if distinct > 1:
            column = "dim_" + "".join(c if c in "abcdefghijklmnopqrstuvwxyz0123456789_" else "_" for c in key.lower())
            dims.append((path, column))
    dim_sql = "".join(
        f", coalesce(json_extract_string(breakdown_json, ${i + 3}), '_T') as {column}"
        for i, (_, column) in enumerate(dims)
    )
    return con.sql(
        f"""
        select $1 as kpi_key, source_system as source_key, measure_key, geography_key,
            series_level as geography_level,
            case frequency
                when 'A' then strftime(date_key, '%Y')
                when 'S' then strftime(date_key, '%Y') || '-H' || (case when month(date_key) <= 6 then 1 else 2 end)
                when 'Q' then strftime(date_key, '%Y') || '-Q' || quarter(date_key)
                when 'M' then strftime(date_key, '%Y-%m')
                else strftime(date_key, '%Y-%m-%d')
            end as period,
            cast(date_key as date) as period_start, frequency, cast(value as double) as value,
            coalesce((
                select arg_min(u.unit_key, u.priority) from measures u
                where u.source_system = kept.source_system and kept.measure_key like u.measure_key_pattern
            ), $2) as unit_key,
            case when observation_status_key is null or observation_status_key = 'ok' then ''
                else observation_status_key end as flags
            {dim_sql}
        from kept
        order by source_key, measure_key, geography_key, period_start, frequency, series_key
        """,
        params=[kpi_key, unit_key, *[path for path, _ in dims]],
    ).to_arrow_table()


def kpi_entry(
    kpi: dict[str, str], series: pa.Table, domains: dict[str, dict], checked_at: dict[str, str], generated_at: str
) -> dict[str, Any]:
    """One catalog.json kpis[] entry from the KPI's seed row and its series.parquet table; pure (no R2)."""
    rows = series.select(["source_key", "geography_level", "period", "period_start", "frequency"]).to_pylist()
    default = [r for r in rows if r["frequency"] == kpi["frequency_default"]] or rows
    ordered = sorted(default, key=lambda r: r["period_start"])
    path: list[str] = []
    key: str | None = kpi["subgroup_key"]
    while key:
        path.insert(0, key)
        key = (domains.get(key) or {}).get("parent_key") or None
    sources = sorted({r["source_key"] for r in rows})
    dimensions = []
    for column in series.column_names:
        if column.startswith("dim_"):
            members = {v for v in series.column(column).to_pylist() if v not in (None, "_T")}
            dimensions.append({"dimension_key": column[4:], "member_count": len(members), "levels": []})
    stamps = [checked_at[s] for s in sources if s in checked_at]
    return {
        "kpi_key": kpi["kpi_key"],
        "name_pl": kpi["name_pl"],
        "name_en": kpi["name_en"],
        "unit_key": kpi["unit_key"],
        "frequency_default": kpi["frequency_default"],
        "subgroup_key": kpi["subgroup_key"],
        "domain_path": path,
        "source_keys": sources,
        "geo_levels": sorted({r["geography_level"] for r in rows if r["geography_level"] != "_Z"} or {"country"}),
        "first_period": ordered[0]["period"] if ordered else "",
        "last_period": ordered[-1]["period"] if ordered else "",
        "dimensions": dimensions,
        "loaded_at": max(stamps) if stamps else generated_at,
        "status": kpi["status"],
    }


def catalog_json(entries: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    """catalog/catalog.json from the KPI entries and the seeds domain, unit, source, licence; pure (no R2)."""
    domains = [
        {**{k: d[k] for k in DOMAIN_COLUMNS}, "parent_key": d["parent_key"] or None, "sort": int(d["sort"])}
        for d in seed("domain")
    ]
    # symbol_en (#2556, optional): only where `symbol` is a Polish word; left out when empty or not in the row's file.
    units = [
        {**{k: v for k, v in u.items() if k != "symbol_en" or v}, "is_rate": u["is_rate"] == "true"}
        for u in seed("unit")
    ]
    licences = [
        {**lic, "commercial_ok": lic["commercial_ok"] == "true", "share_alike": lic.get("share_alike") == "true"}
        for lic in seed("licence")
    ]
    return {
        "version": 1,
        "generated_at": generated_at,
        "kpis": entries,
        "domains": domains,
        "units": units,
        "sources": seed("source"),
        "licences": licences,
    }


def status_json(
    sources: list[dict[str, str]],
    checked_at: dict[str, str],
    next_at: dict[str, str],
    generated_at: str,
    due_at: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """status.json: per source its last load, next expected run, lag in whole days and whether it is late
    (docs/published.md). ``due_at``: scheduler.due_loads; a source not in it has ``late`` null (not judged)."""
    generated = datetime.strptime(generated_at, "%Y-%m-%dT%H:%M:%SZ")
    due_at = due_at or {}
    entries = []
    for row in sources:
        key = row["source_key"]
        loaded_at = checked_at.get(key)
        lag = None
        if loaded_at is not None:
            lag = (generated - datetime.strptime(loaded_at, "%Y-%m-%dT%H:%M:%SZ")).days
        late = None
        if key in due_at:
            due = due_at[key]
            late = due is not None and (
                loaded_at is None
                or datetime.strptime(loaded_at, "%Y-%m-%dT%H:%M:%SZ") < datetime.strptime(due, "%Y-%m-%dT%H:%MZ")
            )
        entries.append(
            {
                "source_key": key,
                "name_pl": row["name_pl"],
                "name_en": row["name_en"],
                "last_loaded_at": loaded_at,
                "next_expected_at": next_at.get(key),
                "lag_days": lag,
                "late": late,
            }
        )
    return {"version": 1, "generated_at": generated_at, "sources": entries}


def ics_text(value: str) -> str:
    """RFC 5545 TEXT: a backslash before every backslash, semicolon and comma (backslashes first)."""
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def ics_time(stamp: str) -> str:
    """'2026-11-09T11:15:00Z' → '20261109T111500Z'."""
    return stamp.replace("-", "").replace(":", "")


def calendar_ics(rows: list[dict[str, str]] | None = None, stamp: str = "") -> str:
    """feed/calendar.ics: one VEVENT per release_calendar row (docs/published.md)."""
    events = []
    for row in sorted(rows or [], key=lambda r: (r["release_at"], r["source_key"], r["kpi_key"])):
        start = ics_time(row["release_at"])
        events += [
            "BEGIN:VEVENT",
            f"UID:{start}-{row['source_key']}-{row['kpi_key']}@zohelo.com",
            f"DTSTAMP:{ics_time(stamp)}",
            f"DTSTART:{start}",
            f"SUMMARY:{ics_text(row['title_pl'])}",
            f"URL:{row['url']}",
            "END:VEVENT",
        ]
    lines = CALENDAR_LINES[:-1] + events + CALENDAR_LINES[-1:]
    for line in lines:
        if len(line.encode("utf-8")) > 75:
            raise ValueError(f"calendar.ics line over 75 bytes: {line}")
    return "\r\n".join(lines) + "\r\n"


def checked(coverage: pa.Table) -> dict[str, str]:
    """Per source of gold.coverage, when it was last checked."""
    result: dict[str, str] = {}
    for row in coverage.select(["source", "checked_at"]).to_pylist():
        if row["checked_at"] is None:
            continue
        stamp = iso(row["checked_at"])
        result[row["source"]] = max(result.get(row["source"], stamp), stamp)
    return result


def schema_checked(obj: dict, schema: str) -> dict:
    """obj unchanged when it has every required key and JSON type of published/schemas/<schema>.schema.json;
    ValueError otherwise (docs/published.md, D27)."""

    spec = json.loads((SCHEMAS / f"{schema}.schema.json").read_text(encoding="utf-8"))
    problems = _schema_problems(obj, spec, "$")
    if problems:
        raise ValueError(f"{schema}: {problems[:5]}")
    return obj
