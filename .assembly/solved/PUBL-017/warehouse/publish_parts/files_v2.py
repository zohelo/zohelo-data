"""Reads the tables of Gold and writes the files of the second form.

Moved here from warehouse/publish_v2.py by PUBL-002.
Holds, unchanged: V2_PREFIX, GZIP_LIMITS, RAW_LIMITS, dumps, _sized, build, read_back, write, kpi_objects,
stale_plan, series_sources, licence_gated_out, _published.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
import gzip
import json
from typing import Any

import pyarrow as pa

from ops.checks.published import published_v2_problems
from warehouse.publish import get, licensed_sources, put, remove, schema_checked, seed
from warehouse.publish_parts.lists_v2 import (
    briefs_config,
    briefs_json,
    catalog_entry,
    catalog_json,
    dimensions_json,
    geography_map,
    past_releases,
    releases,
    usable_previous,
)
from warehouse.publish_parts.series_v2 import (
    DAILY,
    compare_latest,
    compare_series,
    gold_index,
    gold_rows,
    kpi_cells,
    latest_values,
    series_json,
    source_order,
    v2_kpis,
)

V2_PREFIX = "06_published/v2/"

GZIP_LIMITS = {  # docs/published.md
    "catalog.json": 1_000_000,
    "latest.json": 300_000,
    "series.json": 1_000_000,
    "briefs.json": 100_000,
}

RAW_LIMITS = {"calendar.json": 50_000, "status.json": 50_000}


def dumps(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sized(name: str, body: bytes) -> dict[str, int]:
    limit_key = "series.json" if name.endswith("/series.json") else name
    if limit_key in GZIP_LIMITS:
        zipped = len(gzip.compress(body))
        if zipped > GZIP_LIMITS[limit_key]:
            raise ValueError(f"v2/{name} is {zipped} bytes gzipped, over {GZIP_LIMITS[limit_key]}")
        return {"bytes": len(body), "gzip_bytes": zipped}
    if len(body) > RAW_LIMITS[limit_key]:
        raise ValueError(f"v2/{name} is {len(body)} bytes, over {RAW_LIMITS[limit_key]}")
    return {"bytes": len(body)}


def build(
    metrics: dict[str, pa.Table],
    checked_at: dict[str, str],
    silver_releases: list[dict[str, Any]],
    v1_catalog: dict[str, Any],
    status: dict[str, Any],
    generated_at: str,
    previous: dict[str, dict[str, Any] | None] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Every v2 file (path under the v2 prefix → document) from the KPI rows of the v2 KPIs
    (``metrics``, by concept; a concept missing there is reported as missing) and the seeds, plus the read-back
    context; no R2. ``previous`` holds the previously published ``latest.json`` and ``briefs.json`` (None when
    absent), from which briefs.json tells which periods are new. ValueError when a series has a period with two
    different values or a file breaks its schema, the cross-file rules or its size limit."""

    measures = seed("kpi_measure")
    geo_rows = seed("geography_v2")
    geo = geography_map(geo_rows)
    geo_order = {g["geography_key"]: int(g["sort"]) for g in geo_rows}
    aliases = {(a["source_system"], a["source_dimension"]): a["dimension_key"] for a in seed("dimension_alias")}
    member_rows = seed("kpi_member")
    domains = {d["domain_key"]: d for d in seed("domain")}
    entries = v2_kpis(seed("kpi"), seed("kpi_v2_map"))
    v2_of_concept = {e["concept"]: e["kpi_key"] for e in entries}
    files: dict[str, dict[str, Any]] = {}
    missing, empty, problems = [], [], []
    built = []
    used: dict[str, dict[str, set[str]]] = defaultdict(dict)
    context: dict[str, Any] = {
        "indexes": {},
        "curated": {},
        "frequency": {},
        "daily": {},
        "missing": missing,
        "empty": empty,
    }
    for entry in entries:
        if entry["concept"] not in metrics:
            missing.append(entry["kpi_key"])
            continue
        curated: dict[str, set[str]] = defaultdict(set)
        for m in member_rows:
            if m["v2_key"] == entry["kpi_key"]:
                curated[m["dimension_key"]].add(m["member_key"])
        rows = gold_rows(metrics[entry["concept"]], entry, geo)
        cells, dims = kpi_cells(rows, curated, aliases)
        doc, found = series_json(entry, cells, measures, geo_order)
        problems += found
        if not doc["periods"]:
            empty.append(entry["kpi_key"])
            continue
        files[f"kpi/{entry['kpi_key']}/series.json"] = schema_checked(doc, "v2/series")
        dims = [d for d in dims if any(d in s["members"] for s in doc["series"])]
        for dim in dims:
            used[dim][entry["kpi_key"]] = {s["members"][dim] for s in doc["series"] if dim in s["members"]}
        context["indexes"][entry["kpi_key"]] = gold_index(rows, aliases)
        context["curated"][entry["kpi_key"]] = dict(curated)
        context["frequency"][entry["kpi_key"]] = entry["frequency"]
        context["daily"][entry["kpi_key"]] = frozenset(
            (r["source"], r["geography"]) for r in rows if r["frequency"] in DAILY
        )
        built.append((entry, doc, dims))
    if problems:
        raise ValueError(f"{len(problems)} series cells have several values in Gold: {problems[:10]}")
    keys = {e["kpi_key"] for e, _, _ in built}
    today = date.fromisoformat(generated_at[:10])
    calendar_rows = seed("release_calendar")
    calendar = releases(calendar_rows, silver_releases, v2_of_concept, keys, today)
    next_release = {}
    for release in calendar:
        for key in release["kpi_keys"]:
            next_release.setdefault(key, release["date"])
    kpis = []
    values = []
    for entry, doc, dims in built:
        sources = source_order(entry, measures)
        kpis.append(
            catalog_entry(
                entry,
                doc,
                dims,
                sources,
                domains,
                geo_order,
                checked_at,
                next_release.get(entry["kpi_key"]),
                generated_at,
            )
        )
        values += latest_values(doc, sources, checked_at, generated_at, context["daily"][entry["kpi_key"]])
    decimals = {u["unit_key"]: int(u["decimals"]) for u in seed("unit_decimals")}
    dimensions = dimensions_json(used, seed("dimension"), member_rows, seed("sex"))
    files["catalog.json"] = schema_checked(
        catalog_json(kpis, dimensions, geo_rows, v1_catalog, decimals, generated_at), "v2/catalog"
    )
    files["latest.json"] = schema_checked({"version": 2, "generated_at": generated_at, "values": values}, "v2/latest")
    files["calendar.json"] = schema_checked(
        {"version": 2, "generated_at": generated_at, "releases": calendar}, "v2/calendar"
    )
    files["status.json"] = schema_checked(status, "v2/status")
    files["briefs.json"] = schema_checked(
        briefs_json(
            values,
            {e["kpi_key"]: doc for e, doc, _ in built},
            {k["kpi_key"]: k for k in kpis},
            usable_previous(previous or {}),
            past_releases(calendar_rows, silver_releases, v2_of_concept),
            calendar,
            briefs_config(),
            generated_at,
        ),
        "v2/briefs",
    )
    cross = published_v2_problems(files)
    if cross:
        raise ValueError(f"v2 cross-file problems: {cross[:10]}")
    for name, doc in files.items():
        _sized(name, dumps(doc))
    return files, context


def read_back(files: dict[str, dict[str, Any]], context: dict[str, Any]) -> list[str]:
    """Every number of the written series.json and latest.json files that is not in Gold; pure."""
    problems = []
    for name, doc in files.items():
        if name.endswith("/series.json"):
            problems += compare_series(doc, context["indexes"][doc["kpi_key"]], context["curated"][doc["kpi_key"]])
    problems += compare_latest(files["latest.json"], context["indexes"], context["curated"], context["frequency"])
    if "briefs.json" in files:  # value, previous and year-ago value of every brief
        briefs = {"values": files["briefs.json"]["briefs"]}
        found = compare_latest(briefs, context["indexes"], context["curated"], context["frequency"])
        problems += [f"briefs.json: {p}" for p in found]
    return problems


def write(
    cat,
    client,
    metrics: dict[str, pa.Table],
    checked_at: dict[str, str],
    v1_catalog: dict[str, Any],
    status: dict[str, Any],
    generated_at: str,
    prefix: str = V2_PREFIX,
    silver_releases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write every v2 file under prefix, read each back and compare its numbers with Gold; returns sizes and counts.

    ``metrics`` holds the KPI rows gold.publish has already read (warehouse/kpi.py, by concept).
    ``silver_releases``: the rows of silver.releases gold.publish read before its first write; with them the
    caller has read every table it could, and nothing is read from the catalog here (a concept that was missing
    then is not built in this run). A caller that passes none (a trial) has the other concepts and the releases
    read here, where silver.releases is optional (calendar.json then has the release_calendar.csv rows only)."""
    from pyiceberg.exceptions import NoSuchTableError

    from warehouse.publish import gold

    tables = dict(metrics)
    candidates = v2_kpis(seed("kpi"), seed("kpi_v2_map"))
    if silver_releases is None:
        from warehouse import kpi  # the KPI rows from the facts and dimensions

        wanted = {entry["concept"] for entry in candidates} - set(tables)
        exported = wanted & kpi.defined()
        read = kpi.read(cat, "gold", exported, waits=()) if exported else {"inputs": None, "lost": []}
        if read["inputs"] is not None:
            tables.update(kpi.rows(read["inputs"], exported))
        elif read["lost"]:
            from ingestion.common.report import annotate

            annotate("warning", "gold.publish v2 trial: KPI inputs not read, those KPIs are missing", read["lost"])
        try:
            silver_releases = gold(cat, "silver", "releases").to_pylist()
        except NoSuchTableError:
            silver_releases = []
    previous = {name: _published(client, prefix + name) for name in ("latest.json", "briefs.json")}
    unusable = sorted(n for n, doc in previous.items() if doc is not None and n not in usable_previous(previous))
    if unusable:
        from ingestion.common.report import annotate

        annotate("warning", "gold.publish: previous v2 file without the expected keys, treated as absent", unusable)
    files, context = build(tables, checked_at, silver_releases, v1_catalog, status, generated_at, previous)
    existing = kpi_objects(client, prefix)
    stale, lost = stale_plan(existing, {e["kpi_key"] for e in candidates}, files)
    gated: dict[str, dict[str, list[str]]] = {}
    if lost:  # which of them the licence gate explains: the sources of the live series.json decide
        live = {key: series_sources(_published(client, f"{prefix}kpi/{key}/series.json")) for key in lost}
        licensed = licensed_sources(seed("source"), seed("licence"))
        gated, lost = licence_gated_out(lost, live, candidates, licensed, set(context["empty"]))
        stale = sorted({*stale, *(p for p in existing if p.split("/")[1] in gated)})
    if lost:  # a KPI still in scope lost its series in this run (missing table, read failure): keep what is live
        raise ValueError(
            f"v2 KPIs in scope but not built this run, while published: {lost}; nothing written "
            "(fix the Gold table, or take the KPI out of scope in kpi_v2_map.csv)"
        )
    sizes = {}
    # series first, catalog after them; briefs.json before latest.json, whose previous copy tells what is new
    for name in sorted(files, key=lambda n: (not n.startswith("kpi/"), n)):
        sizes[name] = _sized(name, dumps(files[name]))
        put(client, prefix + name, dumps(files[name]))
    written = {name: json.loads(get(client, prefix + name)) for name in files}
    problems = read_back(written, context)
    if problems:
        raise ValueError(f"{len(problems)} v2 numbers differ from Gold: {problems[:20]}")
    for name in stale:  # after a clean read-back: files of KPIs out of scope (seeds, licence gate) only
        remove(client, prefix + name)
    return {
        "prefix": prefix,
        "kpis": sorted(n.split("/")[1] for n in files if n.startswith("kpi/")),
        "removed": stale,
        "licence_gated": gated,  # KPIs out of scope for this run: every live series was of a gated source
        "missing": context["missing"],
        "empty": context["empty"],
        "latest_values": len(files["latest.json"]["values"]),
        "releases": len(files["calendar.json"]["releases"]),
        "briefs": [f"{b['kpi_key']} {b['geography']} {b['period']}" for b in files["briefs.json"]["briefs"]][:40],
        "bytes": {n: s.get("gzip_bytes", s["bytes"]) for n, s in sizes.items()},
        "differences": 0,
    }


def kpi_objects(client, prefix: str) -> set[str]:
    """Paths (relative to prefix) of the ``kpi/<kpi_key>/…`` objects published under prefix."""
    from ingestion.common.r2 import req

    found = set()
    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Prefix=prefix + "kpi/"
    )
    for page in pages:
        found |= {str(item["Key"])[len(prefix) :] for item in page.get("Contents", [])}
    return found


def stale_plan(existing: set[str], candidates: set[str], files: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Which published ``kpi/<kpi_key>/…`` paths this run removes, and which KPIs it lost; pure.

    A KPI that is no longer a v2 candidate (``candidates``: the v2_kpis keys, decided by the seeds and the licence
    gate alone) is out of scope: its files are removed. A candidate whose ``series.json`` is published but was not
    built this run (missing table, read failure, no row at the shown frequency) is lost: the run must fail before
    writing, so a transient failure never takes a live KPI down, unless ``licence_gated_out`` shows that every
    live series of it came from a source the licence gate now removes. Other leftover files of a built KPI are
    removed."""
    stale, lost = [], set()
    for path in sorted(existing):
        if path in files:
            continue
        key = path.split("/")[1]
        if key in candidates and f"kpi/{key}/series.json" not in files:
            lost.add(key)
        else:
            stale.append(path)
    return stale, sorted(lost)


def series_sources(doc: dict[str, Any] | None) -> set[str] | None:
    """The source_keys of a published ``series.json``; None when there is no readable document or it does not
    have the expected shape (then nothing can be said about what is live); pure."""
    if not isinstance(doc, dict) or not isinstance(doc.get("series"), list):
        return None
    sources = {s.get("source_key") for s in doc["series"] if isinstance(s, dict)}
    if not sources or not all(isinstance(s, str) and s for s in sources):
        return None
    return sources


def licence_gated_out(
    lost: list[str],
    live: dict[str, set[str] | None],
    candidates: list[dict[str, Any]],
    licensed: set[str],
    empty: set[str],
) -> tuple[dict[str, dict[str, list[str]]], list[str]]:
    """Splits the lost KPIs of ``stale_plan`` into those the licence gate explains and those still lost; pure.

    ``live``: the source_keys of each lost KPI's published ``series.json`` (``series_sources``); ``candidates``:
    the v2_kpis entries (their sources are the ready, licensed ones); ``empty``: the KPIs whose KPI rows were
    read in this run and gave no v2 row.

    A lost KPI is out of scope for this run (returned first: KPI → ``gated_sources``, ``ready_without_rows``)
    only when all three hold:

    - its KPI rows were read and gave no row of a ready, licensed source (``empty``); a missing or unreadable
      table is never explained by the gate;
    - its live ``series.json`` was read and names its sources;
    - none of those live sources is licensed any more: everything that is live came from sources the licence gate
      now removes (O37), so nothing that may stay published is taken down by removing the files.

    The KPI is still a candidate because the map has another ready, licensed source that has no Gold rows (for
    ``eurpln``: NBP gated, ECB ready but its block not built yet). Such a source was never published for this KPI,
    so its missing rows are not a loss of live data; it is reported as ``ready_without_rows`` and the KPI comes
    back by itself once that source has rows. If any live source is still licensed, its series vanished for a
    reason the gate does not explain (table emptied, block dropped, pattern or frequency no longer matching):
    the KPI stays lost and the run fails before writing, as before."""
    ready = {e["kpi_key"]: sorted(e["sources"]) for e in candidates}
    gated: dict[str, dict[str, list[str]]] = {}
    still = []
    for key in lost:
        sources = live.get(key)
        if key in empty and sources and not sources & licensed:
            gated[key] = {"gated_sources": sorted(sources), "ready_without_rows": ready.get(key, [])}
        else:
            still.append(key)
    return gated, still


def _published(client, key: str) -> dict[str, Any] | None:
    """The JSON document published at key, None when there is none yet or it is not readable JSON (with a warning
    annotation); other storage errors (access denied, …) fail."""
    from botocore.exceptions import ClientError

    from ingestion.common.report import annotate

    try:
        body = get(client, key)
    except ClientError as exc:
        if str(exc.response.get("Error", {}).get("Code")) in ("404", "NoSuchKey", "NotFound"):
            return None
        raise
    try:
        return json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        annotate(
            "warning", "gold.publish: previous v2 file not readable, treated as absent", {"key": key, "error": str(exc)}
        )
        return None
