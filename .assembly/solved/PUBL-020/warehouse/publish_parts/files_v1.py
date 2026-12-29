"""Writes the files of the first form.

Moved here from warehouse/publish.py by PUBL-001.
Holds, unchanged: SKIP, LATEST_LIMIT, STATUS_LIMIT, SERIES_LIMIT, GEO_LIMITS, GEO_TOLERANCE, _round, features, geo,
calendar, TABLES_NAME, manifest_json, tables_json, TOPICS_KEY, TOPICS_REVIEW_KEY, TOPICS_GZIP_LIMIT, TOPIC_PERIODS,
topics_json, topics_review, topics, published_v2, main.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa

from warehouse.build_parts import late_tables
from warehouse.publish_parts import late
from warehouse.publish_parts.rules import (
    calendar_ics,
    catalog_json,
    checked,
    compare_latest,
    get,
    iso,
    kpi_entry,
    kpi_latest,
    kpi_series,
    licence_blocked,
    licence_gated,
    licensed_sources,
    parquet,
    put,
    remove,
    schema_checked,
    seed,
    status_json,
)
from warehouse.publish_parts.tables_v1 import (
    CATALOG_TABLES,
    COVERAGE,
    GEO,
    GEO_NAMES,
    GEO_UNITS,
    PREFIX,
    RELEASES,
    TOPIC_TABLES,
    catalog_tables,
    deferred,
    preload,
    v1_rows,
)

PROJECT = Path(__file__).resolve().parents[1]

# fx_rate is licence-blocked today (NBP unresolved, O37); the skip stays for when its terms are established, since
# kpi_latest would otherwise pick one arbitrary currency per source and geography.
SKIP = {"fx_rate": "one value per currency; latest.json has no currency field"}

LATEST_LIMIT = 100_000  # bytes, docs/published.md size limits (D22)

TOPICS_KEY = "06_published/v2/topics.json"  # docs/published.md, "topics.json"

TOPICS_REVIEW_KEY = "06_published/v1/review/topics.json"  # internal review (docs/topics.md, "Internal review")

TABLES_NAME = "review/tables.json"  # internal table catalog under the run's prefix (docs/published.md, "review/")

TOPICS_GZIP_LIMIT = 150_000  # bytes gzipped, docs/published.md size limits

TOPIC_PERIODS = ("day", "week", "month", "quarter", "year")

STATUS_LIMIT = 50_000  # bytes, docs/published.md size limits

SERIES_LIMIT = 20_000_000  # bytes, docs/published.md size limits

GEO_TOLERANCE = 0.005

GEO_LIMITS = {  # bytes, docs/published.md size limits
    "country": 2_000_000,
    "voivodeship": 2_000_000,
    "powiat": 2_000_000,
    "gmina": 8_000_000,
}


def calendar(client, prefix: str, stamp: str) -> int:
    """Write feed/calendar.ics under prefix; returns the number of events written."""
    rows = seed("release_calendar")
    put(
        client,
        prefix + "feed/calendar.ics",
        calendar_ics(rows, stamp).encode("utf-8"),
        content_type="text/calendar; charset=utf-8",
    )
    return len(rows)


def _round(coordinates):
    if isinstance(coordinates, (int, float)):
        return round(coordinates, 4)
    return [_round(c) for c in coordinates]


def features(shapes: list[dict], names: dict[str, dict], level: str) -> dict[str, Any]:
    """FeatureCollection of one level from PRG shapes and Gold names; pure (no R2)."""
    collection = []
    for shape in sorted(shapes, key=lambda s: s["geography_key"]):
        key = shape["geography_key"]
        if key not in names:
            raise ValueError(f"geo: {key} has no name in gold.dim_geography")
        name = names[key]
        properties = {
            "geography_key": key,
            "name_pl": name["name_pl"],
            "name_en": name["name_en"] or name["name_pl"],
            "level": level,
        }
        if level == "voivodeship":
            properties["parent_key"] = "PL"
        elif level != "country":
            if not name.get("parent_key"):
                raise ValueError(f"geo: {key} has no parent_key in gold.dim_geography")
            properties["parent_key"] = name["parent_key"]
        geometry = {"type": shape["geometry"]["type"], "coordinates": _round(shape["geometry"]["coordinates"])}
        collection.append({"type": "Feature", "properties": properties, "geometry": geometry})
    return {"type": "FeatureCollection", "features": collection}


def geo(client, prefix: str, units: pa.Table, geography: pa.Table) -> dict[str, int]:
    """Write geo/<level>.geojson (country, voivodeship, powiat, gmina) from the rows of silver.prg_units and
    gold.dim_geography read before the first write (support_reads: GEO_UNITS, GEO_NAMES)."""
    names = {row["geography_key"]: row for row in geography.to_pylist()}
    con = duckdb.connect()
    con.sql("INSTALL spatial; LOAD spatial;")
    con.register("units", units)
    rows = con.sql(
        """
        select unit_level,
            case when unit_level = 'kraj' then 'PL' else 'TERC:' || teryt_code end as geography_key,
            ST_AsGeoJSON(ST_SimplifyPreserveTopology(ST_GeomFromWKB(geometry_wkb), ?)) as geometry
        from units
        """,
        params=[GEO_TOLERANCE],
    ).fetchall()
    shapes: dict[str, list[dict]] = {level: [] for level in GEO.values()}
    seen: set[str] = set()
    for unit_level, key, geometry in rows:
        if key in seen:
            raise ValueError(f"geo: {key} occurs twice in silver.prg_units")
        seen.add(key)
        shapes[GEO[unit_level]].append({"geography_key": key, "geometry": json.loads(geometry)})
    counts = {level: len(items) for level, items in shapes.items()}
    expected = {"country": 1, "voivodeship": 16, "powiat": 380, "gmina": 2479}
    if counts != expected:
        raise ValueError(f"geo: expected {expected}, found {counts}")
    for level, items in shapes.items():
        body = json.dumps(features(items, names, level), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(body) > GEO_LIMITS[level]:
            raise ValueError(f"geo/{level}.geojson is {len(body)} bytes, over {GEO_LIMITS[level]}")
        put(client, prefix + f"geo/{level}.geojson", body, "application/geo+json")
    return counts


def manifest_json(client, prefix: str) -> int:
    """Write manifest.json under prefix after a fresh dbt parse; returns its number of metrics."""
    from warehouse import catalog, changed

    changed.manifest("prod")
    obj = schema_checked(catalog.manifest(), "manifest")
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    put(client, prefix + "manifest.json", body)
    return len(obj["metrics"])


def tables_json(client, prefix: str) -> dict[str, int]:
    """Write the internal table catalog review/tables.json under prefix (not part of the contract): warehouse/catalog.py
    build() from the target/ of the dbt parse that manifest_json ran; returns its counts and bytes. It replaces
    _portal_catalog/v1/catalog.json, written by silver_gold.build until both readers have moved (#1130)."""
    from warehouse import catalog

    obj = catalog.build()
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    return {**obj["counts"], "bytes": put(client, prefix + TABLES_NAME, body)}


def topics_json(con: duckdb.DuckDBPyConnection, cfg: dict[str, Any], generated_at: str) -> dict[str, Any]:
    """topics.json (docs/published.md) from the tables topic_rank, topic, topic_kpi, topic_matches, news_outlet,
    releases, release_calendar and kpi_v2_map of a DuckDB connection (Gold tables and seeds)."""
    as_of = con.execute("select coalesce(max(window_to), current_date) from topic_rank").fetchone()[0]
    kpis: dict[str, list[str]] = {}
    for topic_key, kpi_key in con.execute(
        "select topic_key, kpi_key from topic_kpi order by topic_key, role = 'main' desc, kpi_key"
    ).fetchall():
        kpis.setdefault(topic_key, []).append(kpi_key)
    releases = con.execute(
        """
        with announced as (
            select
                release_date as day, publisher as source_key, title as title_pl, title as title_en, trim(k) as kpi_key
            from releases, unnest(string_split(kpi_keys, ';')) as u (k)
            where kpi_keys != ''
            union all
            select cast(cast(r.release_at as timestamptz) as date), r.source_key, r.title_pl, r.title_en, m.v2_key
            from release_calendar as r inner join kpi_v2_map as m on r.kpi_key = m.concept_key
        )
        select t.topic_key, a.day, a.source_key, a.title_pl, a.title_en
        from announced as a inner join topic_kpi as t on a.kpi_key = t.kpi_key and t.role = 'main'
        where a.day >= ?
        qualify row_number() over (partition by t.topic_key order by a.day, a.source_key, a.title_pl) = 1
        """,
        [as_of],
    ).fetchall()
    next_release = {
        r[0]: {"date": r[1].isoformat(), "source_key": r[2], "title_pl": r[3], "title_en": r[4]} for r in releases
    }
    periods: dict[str, Any] = {}
    for period in TOPIC_PERIODS:
        days = int(cfg["periods"][period])
        window = {
            "from": (as_of - timedelta(days=days - 1)).isoformat(),
            "to": as_of.isoformat(),
        }
        ranked = con.execute(
            """
            select r.topic_key, t.name_pl, t.name_en, r.rank, r.score, r.trend, r.z_news, r.z_volume, r.z_attention
            from topic_rank as r inner join topic as t on r.topic_key = t.topic_key
            where r.period = ? and r.rank <= ? order by r.rank
            """,
            [period, int(cfg["max_topics"])],
        ).fetchall()
        topics = []
        for key, name_pl, name_en, rank, score, trend, z_news, z_volume, z_attention in ranked:
            headlines = con.execute(
                """
                select m.title, m.url, coalesce(o.name, m.outlet_key), m.lang, m.published_at
                from topic_matches as m left join news_outlet as o on m.outlet_key = o.outlet_key
                where m.topic_key = ? and m.day between ? and ? and m.url like 'https://%'
                order by m.published_at desc, m.headline_id limit ?
                """,
                [key, window["from"], window["to"], int(cfg["max_headlines"])],
            ).fetchall()
            topics.append(
                {
                    "topic_key": key,
                    "name_pl": name_pl,
                    "name_en": name_en,
                    "rank": int(rank),
                    "heat": round(float(score), 2),
                    "trend": trend,
                    "kpi_keys": kpis.get(key, []),
                    "headlines": [
                        {"title": t, "url": u, "outlet": o, "lang": lang, "published_at": iso(p)}
                        for t, u, o, lang, p in headlines
                    ],
                    "next_release": next_release.get(key),
                    "signals": {
                        name: None if z is None else round(float(z), 2)
                        for name, z in (("news", z_news), ("volume", z_volume), ("attention", z_attention))
                    },
                }
            )
        periods[period] = {"window": window, "topics": topics}
    return schema_checked({"version": 2, "generated_at": generated_at, "periods": periods}, "v2/topics")


def topics_review(doc: dict[str, Any]) -> str:
    """The job-summary review of topics.json during the internal period: top topics per period with headlines."""
    lines = [f"## Topics (internal review, {doc['generated_at']})", ""]
    for period, block in doc["periods"].items():
        lines += [f"### {period} ({block['window']['from']} … {block['window']['to']})", ""]
        lines += ["| # | topic | heat | trend | z news/volume/attention | headline |", "|---|---|---|---|---|---|"]
        for t in block["topics"]:
            z = "/".join(
                "–" if t["signals"][k] is None else str(t["signals"][k]) for k in ("news", "volume", "attention")
            )
            first = t["headlines"][0] if t["headlines"] else None
            title = first["title"].replace("|", "\\|") if first else ""
            headline = f"[{title}]({first['url']}) ({first['outlet']})" if first else ""
            lines.append(f"| {t['rank']} | {t['name_pl']} | {t['heat']} | {t['trend']} | {z} | {headline} |")
        lines.append("")
    return "\n".join(lines)


def topics(client, generated_at: str, tables: dict[tuple[str, str], pa.Table]) -> dict[str, Any]:
    """Write topics.json (publish on) or its internal review copy (publish off); returns sizes and top topics.
    ``tables``: the tables read before the first write (support_reads: TOPIC_TABLES, RELEASES)."""
    import gzip

    import yaml

    from ingestion.common.report import step_summary

    cfg = yaml.safe_load((PROJECT / "warehouse.yaml").read_text())["topics"]
    con = duckdb.connect()
    for name in TOPIC_TABLES:
        con.register(name, tables[("gold", name)])
    con.register("releases", tables[RELEASES])
    doc = topics_json(con, cfg, generated_at)
    body = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
    zipped = len(gzip.compress(body))
    if zipped > TOPICS_GZIP_LIMIT:
        raise ValueError(f"topics.json is {zipped} bytes gzipped, over {TOPICS_GZIP_LIMIT}")
    key = TOPICS_KEY if cfg.get("publish") else TOPICS_REVIEW_KEY
    put(client, key, body)
    step_summary(topics_review(doc))
    top = {p: [t["topic_key"] for t in b["topics"][:3]] for p, b in doc["periods"].items()}
    return {"key": key, "published": bool(cfg.get("publish")), "bytes": len(body), "gzip_bytes": zipped, "top": top}


def held_by(kpi_key: str) -> str:
    """The late table that a KPI is made from; "" when none is late, and then its files are written."""
    return late.late_kpis({kpi_key}).get(kpi_key, "")


def put_kpi(client: Any, prefix: str, kpi_key: str, name: str, body: bytes) -> int:
    """Write one file of a KPI; it stays as it was, and the report says so, when a late table feeds the KPI."""
    key = prefix + f"kpi/{kpi_key}/{name}"
    table = held_by(kpi_key)
    if not table:
        return put(
            client, key, body, "application/vnd.apache.parquet" if name.endswith("parquet") else "application/json"
        )
    print(f"{key}: {late.said(table)}")
    return 0


def kept_entry(client: Any, prefix: str, kpi_key: str, fresh: dict[str, Any]) -> list[dict[str, Any]]:
    """The catalog entry of a KPI: the fresh one, or the published one when a late table feeds the KPI."""
    if not held_by(kpi_key):
        return [fresh]
    published = json.loads(get(client, prefix + "catalog/catalog.json"))["kpis"]
    return [row for row in published if row["kpi_key"] == kpi_key]


def compare_kept(client: Any, prefix: str, kpi_key: str, metrics: pa.Table) -> list[str]:
    """compare_latest of the file written for a KPI; none when a late table keeps the file as it was."""
    if held_by(kpi_key):
        return []
    return compare_latest(json.loads(get(client, prefix + f"kpi/{kpi_key}/latest.json")), metrics)


def geo_or_held(client: Any, prefix: str, units: pa.Table, geography: pa.Table) -> dict[str, int]:
    """geo() unless a late table feeds the files; those stay as they were and the report says so."""
    table = late.table_of(["silver.prg_units", "gold.dim_geography"])
    if not table:
        return geo(client, prefix, units, geography)
    for level in GEO_LIMITS:
        print(f"{prefix}geo/{level}.geojson: {late.said(table)}")
    return {}


def topics_or_held(client: Any, generated_at: str, tables: dict[tuple[str, str], pa.Table]) -> dict[str, Any]:
    """topics() unless a late table feeds topics.json; then it stays as it was and the report says so."""
    import yaml

    table = late.table_of([f"gold.{name}" for name in TOPIC_TABLES] + ["silver.releases"])
    if not table:
        return topics(client, generated_at, tables)
    cfg = yaml.safe_load((PROJECT / "warehouse.yaml").read_text())["topics"]
    key = TOPICS_KEY if cfg.get("publish") else TOPICS_REVIEW_KEY
    print(f"{key}: {late.said(table)}")
    return {"key": key, "held": table}


def held_tables(prefix: str, tables: dict[tuple[str, str], pa.Table]) -> dict[tuple[str, str], pa.Table]:
    """The tables that are not late; the catalog file of a late one keeps its last version, and the report says so."""
    late_now = late_tables.read()
    held = {key for key in tables if ".".join(key) in late_now}
    for file, table in CATALOG_TABLES.items():
        for key in held:
            if key[1] == table:
                print(f"{prefix}catalog/{file}.parquet: {late.said('.'.join(key))}")
    return {key: table for key, table in tables.items() if key not in held}


def main(prefix: str = PREFIX, namespace: str = "gold") -> dict[str, Any]:
    """Write kpi/<kpi_key>/latest.json for every published KPI under prefix.

    Every table the run reads is read before the first write (preload); a run that cannot read a table that feeds
    live files writes and removes nothing (deferred)."""
    from ingestion.common.r2 import catalog, s3
    from ingestion.common.report import annotate

    generated_at = iso(datetime.now(UTC))
    cat = catalog()
    client = s3()
    measures = seed("kpi_measure")
    written: dict[str, int] = {}
    missing: list[str] = []
    series: dict[str, int] = {}
    entries: list[dict[str, Any]] = []
    problems: list[str] = []
    domains = {d["domain_key"]: d for d in seed("domain")}
    tables: dict[str, pa.Table] = {}  # KPI rows read below (licence-gated), reused by contract v2
    licensed = licensed_sources(seed("source"), seed("licence"))
    licence_removed: dict[str, int] = {}  # KPI → rows left out by the licence gate
    blocked: list[str] = []  # published KPIs whose every source is unlicensed: no files (earlier ones removed)
    v2 = prefix == PREFIX and published_v2()  # contract v2: the production run only
    preloaded = preload(cat, client, prefix, namespace, measures, licensed, v2)
    if preloaded.get("lost"):
        return deferred(client, prefix, preloaded["lost"], datetime.now(UTC))
    read = preloaded["tables"]  # no catalog read after this line (v2 included): every table below comes from it
    checked_at = checked(read[COVERAGE])
    for kpi in seed("kpi"):
        kpi_key = kpi["kpi_key"]
        if kpi["status"] != "published":
            continue
        if licence_blocked(kpi_key, measures, licensed):
            blocked.append(kpi_key)  # files removed at the end, after every write and read-back succeeded
            continue
        metrics = read.get((namespace, f"metrics_{kpi_key}"))
        if metrics is None:  # never built and never published (a published table still missing ended the run above)
            missing.append(kpi_key)
            continue
        gated = licence_gated(metrics, licensed, kpi_key)
        if gated.num_rows < metrics.num_rows:
            licence_removed[kpi_key] = metrics.num_rows - gated.num_rows
        metrics = gated
        tables[kpi_key] = metrics
        metrics = v1_rows(metrics)
        table = kpi_series(metrics, measures, kpi_key, kpi["unit_key"])
        data = parquet(table)
        if len(data) > SERIES_LIMIT:
            raise ValueError(f"kpi/{kpi_key}/series.parquet is {len(data)} bytes, over {SERIES_LIMIT}")
        put_kpi(client, prefix, kpi_key, "series.parquet", data)
        series[kpi_key] = table.num_rows
        entries += kept_entry(client, prefix, kpi_key, kpi_entry(kpi, table, domains, checked_at, generated_at))
        if kpi_key in SKIP:
            continue
        latest = schema_checked(
            kpi_latest(metrics, measures, checked_at, kpi_key, kpi["unit_key"], generated_at), "kpi_latest"
        )
        body = json.dumps(latest, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(body) > LATEST_LIMIT:
            raise ValueError(f"kpi/{kpi_key}/latest.json is {len(body)} bytes, over {LATEST_LIMIT}")
        put_kpi(client, prefix, kpi_key, "latest.json", body)
        problems += compare_kept(client, prefix, kpi_key, metrics)
        written[kpi_key] = len(latest["values"])
    if problems:
        annotate(
            "error", "gold.publish: latest.json differs from Gold", {"count": len(problems), "first": problems[:20]}
        )
        raise ValueError(f"{len(problems)} latest.json values differ from Gold")
    result = {"written": written, "skipped": sorted(SKIP), "missing": missing, "differences": 0}
    result["kpi_inputs"] = preloaded["kpi"]  # attempts, orphans, snapshot ids of the KPI inputs
    result["licence_gate"] = {"blocked": blocked, "rows_removed": licence_removed}
    result["series"] = series
    result["catalog_tables"] = catalog_tables(client, prefix, namespace, held_tables(prefix, read))
    v1_catalog = catalog_json(entries, generated_at)
    body = json.dumps(v1_catalog, ensure_ascii=False, separators=(",", ":")).encode()
    result["catalog_json"] = {"kpis": len(entries), "bytes": put(client, prefix + "catalog/catalog.json", body)}
    from ingestion.common import scheduler
    import run

    config = run.load_config()
    next_at = scheduler.next_runs(config, datetime.now(UTC))
    due_at = scheduler.due_loads(
        config, run.plan, datetime.strptime(generated_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    )
    status = schema_checked(status_json(seed("source"), checked_at, next_at, generated_at, due_at), "status")
    body = json.dumps(status, ensure_ascii=False, separators=(",", ":")).encode()
    if len(body) > STATUS_LIMIT:
        raise ValueError(f"status.json is {len(body)} bytes, over {STATUS_LIMIT}")
    result["status"] = {"sources": len(status["sources"]), "bytes": put(client, prefix + "status.json", body)}
    result["manifest"] = manifest_json(client, prefix)
    result["tables"] = tables_json(client, prefix)  # after manifest_json: reads the target/ of its dbt parse
    result["calendar"] = calendar(client, prefix, generated_at)
    result["geo"] = geo_or_held(client, prefix, read[GEO_UNITS], read[GEO_NAMES])
    if prefix == PREFIX:  # topics: the production run only (a trial prefix writes v1 files alone)
        result["topics"] = topics_or_held(client, generated_at, read)
    for kpi_key in blocked:  # last v1 step, after every write and read-back; seed-decided, never by a failed read
        for name in ("series.parquet", "latest.json"):
            remove(client, prefix + f"kpi/{kpi_key}/{name}")
    annotate("notice", "gold.publish: latest", result)
    if v2:  # after every v1 file
        from warehouse import publish_v2

        # the v2-only concepts read before the first write, so v2 is built from the same read as v1
        concepts = {
            name[len("metrics_") :]: t for (ns, name), t in read.items() if ns == "gold" and name.startswith("metrics_")
        }
        tables = {**{c: concepts[c] for c in preloaded["v2_only"] if c in concepts}, **tables}
        try:
            result["v2"] = publish_v2.write(
                cat,
                client,
                tables,
                checked_at,
                v1_catalog,
                status,
                generated_at,
                silver_releases=read[RELEASES].to_pylist(),
            )
        except ValueError as error:
            annotate("error", "gold.publish: v2 not written in full", {"error": str(error)[:3000]})
            raise
        annotate("notice", "gold.publish: v2", result["v2"])
    return result


def published_v2() -> bool:
    """warehouse.yaml ``published_v2``: whether gold.publish writes contract v2 (docs/published.md)."""
    import yaml

    return bool(yaml.safe_load((PROJECT / "warehouse.yaml").read_text()).get("published_v2", False))
