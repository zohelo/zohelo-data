"""The lists of the second form: catalogue, dimensions, releases and briefs.

Moved here from warehouse/publish_v2.py by PUBL-002.
Holds, unchanged: RELEASE_LOOKBACK_DAYS, releases, past_releases, publisher, released_on, briefs_json,
usable_previous, briefs_config, _path, catalog_entry, dimensions_json, catalog_json, geography_map.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
import re
from typing import Any

from warehouse.publish_parts.series_v2 import period_frequency, year_ago

RELEASE_LOOKBACK_DAYS = 14  # briefs.json released_at: a release at most this many days before the detection


def geography_map(rows: list[dict[str, str]]) -> dict[str, str]:
    """Gold geography_key → v2 geography key, from seeds/geography_v2.csv; pure."""
    result = {}
    for row in rows:
        for gold_key in row["gold_keys"].split(";"):
            result[gold_key] = row["geography_key"]
    return result


def releases(
    calendar_rows: list[dict[str, str]],
    silver_rows: list[dict[str, Any]],
    v2_of_concept: dict[str, str],
    v2_keys: set[str],
    today: date,
) -> list[dict[str, Any]]:
    """calendar.json releases[]: every release_calendar.csv row dated today or later (kpi_keys = the v2 key of
    its concept when that KPI is in v2) and every silver.releases row dated today or later that publishes a v2
    KPI; rows of one date, source, title and URL are merged; pure."""
    merged: dict[tuple, set[str]] = {}
    for row in calendar_rows:
        day = row["release_at"][:10]
        key = v2_of_concept.get(row["kpi_key"])
        merged.setdefault((day, row["source_key"], row["title_pl"], row["title_en"], row["url"] or None), set())
        if key in v2_keys:
            merged[(day, row["source_key"], row["title_pl"], row["title_en"], row["url"] or None)].add(key)
    for row in silver_rows:
        keys = {k.strip() for k in (row["kpi_keys"] or "").split(";")} & v2_keys
        if not keys:
            continue
        day = row["release_date"].isoformat() if isinstance(row["release_date"], date) else str(row["release_date"])
        merged.setdefault((day, row["publisher"], row["title"], row["title"], row["url"] or None), set()).update(keys)
    return [
        {"date": d, "source_key": s, "kpi_keys": sorted(k), "title_pl": tp, "title_en": te, "url": u}
        for (d, s, tp, te, u), k in sorted(merged.items(), key=lambda i: (i[0][0], i[0][1], i[0][2]))
        if d >= today.isoformat()
    ]


def past_releases(
    calendar_rows: list[dict[str, str]], silver_rows: list[dict[str, Any]], v2_of_concept: dict[str, str]
) -> list[tuple[str, str, str]]:
    """(date, publisher, v2 key) of every known release of a v2 KPI, past and future: the release_calendar.csv rows
    (concept → v2 key) and the silver.releases rows that are not tentative (their kpi_keys are v2 keys); the
    publisher is the source or publisher key before its first '_' (`gus` for `gus_bdl`); pure."""
    result = []
    for row in calendar_rows:
        if row["kpi_key"] in v2_of_concept:
            result.append((row["release_at"][:10], publisher(row["source_key"]), v2_of_concept[row["kpi_key"]]))
    for row in silver_rows:
        if row.get("tentative"):
            continue
        day = row["release_date"].isoformat() if isinstance(row["release_date"], date) else str(row["release_date"])
        for key in {k.strip() for k in (row["kpi_keys"] or "").split(";") if k.strip()}:
            result.append((day[:10], publisher(row["publisher"]), key))
    return sorted(set(result))


def publisher(key: str) -> str:
    """The publisher of a source or release key: its part before the first '_' (`gus_dbw` → `gus`)."""
    return key.split("_")[0]


def released_on(known: list[tuple[str, str, str]], kpi_key: str, source_key: str, detected: date) -> str | None:
    """The newest known release of the KPI by the series' publisher dated on the detection day or up to
    RELEASE_LOOKBACK_DAYS before it; None when none."""
    first = (detected - timedelta(days=RELEASE_LOOKBACK_DAYS)).isoformat()
    days = [
        d
        for d, by, key in known
        if key == kpi_key and by == publisher(source_key) and first <= d <= detected.isoformat()
    ]
    return max(days) if days else None


def briefs_json(
    values: list[dict[str, Any]],
    series_docs: dict[str, dict[str, Any]],
    kpis: dict[str, dict[str, Any]],
    previous: dict[str, dict[str, Any] | None],
    known_releases: list[tuple[str, str, str]],
    calendar: list[dict[str, Any]],
    config: dict[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    """briefs.json: the facts of a rule-written release brief for every latest.json value of the configured
    geographies whose period is new; pure (docs/published.md, "briefs.json").

    New: the period is later than the one of the previously published latest.json (``previous["latest.json"]``)
    for the same KPI and geography, of the same frequency and from the same source. ``detections`` (kept in
    briefs.json) remembers every period detected in the last window_days: a period with a detection keeps its
    detected_at, and a new period at or below a detected one (a transient step back, P → P-1 → P) reuses that
    detection's detected_at. A KPI or geography that was not in the previous latest.json gets no brief (first
    publication is not a release). A brief stays while detected_at is at most window_days old; its numbers are
    recomputed from the current files every run (revisions included). next_release is the KPI's first calendar.json
    date after released_at."""
    from ops.repo_check import brief_change, brief_change_unit, brief_extreme, period_ordinal

    def utc(stamp: str) -> datetime:
        return datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)

    newest = utc(generated_at)
    oldest = newest - timedelta(days=int(config["window_days"]))
    geographies = list(config["geographies"])
    before = {(v["kpi_key"], v["geography"]): v for v in (previous.get("latest.json") or {}).get("values", [])}
    detections = {
        (d["kpi_key"], d["geography"], d["period"]): d
        for d in (previous.get("briefs.json") or {}).get("detections", [])
        # A detection dated after generated_at (an overlapping or manual run) is dropped, not kept: the checker
        # rejects it and would block the whole v2 publish (#2728).
        if oldest <= utc(d["detected_at"]) <= newest
    }
    dates: dict[str, list[str]] = defaultdict(list)
    for release in calendar:
        for key in release["kpi_keys"]:
            dates[key].append(release["date"])
    briefs = []
    for v in values:
        if v["geography"] not in geographies or v["kpi_key"] not in kpis:
            continue
        kpi = kpis[v["kpi_key"]]
        frequency = period_frequency(v["period"])

        def same_source(d: dict[str, Any], source: str = v["source_key"]) -> bool:
            """A detection is reused only for the source it was made for (#2728); one written before
            detections carried source_key matches any source."""
            return d.get("source_key", source) == source

        at_or_above = sorted(
            (period_ordinal(p), d)
            for (k, g, p), d in detections.items()
            if (k, g) == (v["kpi_key"], v["geography"])
            and same_source(d)
            and period_frequency(p) == frequency
            and period_ordinal(p) >= period_ordinal(v["period"])
        )
        old = detections.get((v["kpi_key"], v["geography"], v["period"]))
        if old is not None and not same_source(old):
            old = None
        last = before.get((v["kpi_key"], v["geography"]))
        if old is None:
            if (
                last is None
                or last["source_key"] != v["source_key"]
                or period_frequency(last["period"]) != frequency
                or period_ordinal(v["period"]) <= period_ordinal(last["period"])
            ):
                continue
            old = at_or_above[0][1] if at_or_above else None
        detected_at = old["detected_at"] if old is not None else generated_at
        doc = series_docs[v["kpi_key"]]
        shown = next(
            s
            for s in doc["series"]
            if s["geography"] == v["geography"]
            and s["source_key"] == v["source_key"]
            and not s["members"]
            and "frequency" not in s
        )
        unit = brief_change_unit(kpi["aggregation"], v["unit_key"], shown["values"])
        ago = year_ago(v["period"], kpi["frequency"]) if v["year_ago_value"] is not None else None
        released = released_on(known_releases, v["kpi_key"], v["source_key"], date.fromisoformat(detected_at[:10]))
        source = "calendar" if released else "detected"
        if released is None and old is not None and old.get("released_at_source") == "calendar":
            released, source = old["released_at"], "calendar"  # the calendar row has left silver.releases since
        released = released or detected_at[:10]
        later = sorted(d for d in dates.get(v["kpi_key"], []) if d > released)
        detections[(v["kpi_key"], v["geography"], v["period"])] = {
            "kpi_key": v["kpi_key"],
            "geography": v["geography"],
            "period": v["period"],
            "source_key": v["source_key"],
            "detected_at": detected_at,
            "released_at": released,
            "released_at_source": source,
        }
        briefs.append(
            {
                "kpi_key": v["kpi_key"],
                "geography": v["geography"],
                "source_key": v["source_key"],
                "unit_key": v["unit_key"],
                "period": v["period"],
                "value": v["value"],
                "previous_period": v["previous_period"],
                "previous_value": v["previous_value"],
                "change": brief_change(v["value"], v["previous_value"], unit),
                "change_unit": unit,
                "year_ago_period": ago,
                "year_ago_value": v["year_ago_value"],
                "year_ago_change": brief_change(v["value"], v["year_ago_value"], unit),
                "extreme": brief_extreme(
                    doc["periods"],
                    shown["values"],
                    doc["periods"].index(v["period"]),
                    int(config["extreme_min_periods"]),
                ),
                "flags": v["flags"],
                "released_at": released,
                "released_at_source": source,
                "detected_at": detected_at,
                "next_release": later[0] if later else None,
            }
        )
    briefs.sort(key=lambda b: (b["kpi_key"], geographies.index(b["geography"])))
    briefs.sort(key=lambda b: (b["detected_at"], b["released_at"]), reverse=True)
    return {
        "version": 2,
        "generated_at": generated_at,
        "window_days": int(config["window_days"]),
        "extreme_min_periods": int(config["extreme_min_periods"]),
        "geographies": geographies,
        "briefs": briefs,
        "detections": [detections[k] for k in sorted(detections)],
    }


def usable_previous(previous: dict[str, dict[str, Any] | None]) -> dict[str, dict[str, Any]]:
    """The previously published latest.json and briefs.json that have the shape briefs_json reads (a document
    that does not is treated as absent); pure."""
    stamp = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")
    needs = {
        "latest.json": ("values", ("kpi_key", "geography", "source_key", "period")),
        "briefs.json": ("detections", ("kpi_key", "geography", "period", "detected_at", "released_at")),
    }
    result = {}
    for name, (field, keys) in needs.items():
        doc = previous.get(name)
        rows = doc.get(field) if isinstance(doc, dict) else None
        if not isinstance(rows, list):
            continue
        if all(isinstance(r, dict) and all(isinstance(r.get(k), str) for k in keys) for r in rows) and all(
            stamp.match(r["detected_at"]) for r in rows if "detected_at" in r
        ):
            result[name] = doc
    return result


def briefs_config() -> dict[str, Any]:
    """warehouse.yaml ``briefs`` (window_days, extreme_min_periods, geographies)."""
    import yaml

    from warehouse.publish import PROJECT

    return yaml.safe_load((PROJECT / "warehouse.yaml").read_text())["briefs"]


def _path(domains: dict[str, dict[str, str]], key: str) -> dict[str, str]:
    levels: dict[str, str] = {}
    current: str | None = key
    while current:
        row = domains.get(current) or {}
        levels.setdefault(row.get("level", ""), current)
        current = row.get("parent_key") or None
    return levels


def catalog_entry(
    entry: dict[str, Any],
    series_doc: dict[str, Any],
    dims: list[str],
    sources: list[str],
    domains: dict[str, dict[str, str]],
    geo_order: dict[str, int],
    checked_at: dict[str, str],
    next_release: str | None,
    generated_at: str,
) -> dict[str, Any]:
    """One catalog.json kpis[] entry; pure."""
    kpi = entry["kpi"]
    levels = _path(domains, kpi["subgroup_key"])
    with_data = {s["source_key"] for s in series_doc["series"]}
    source_keys = [s for s in sources if s in with_data]
    stamps = [checked_at[s] for s in source_keys if s in checked_at]
    return {
        "kpi_key": entry["kpi_key"],
        "name_pl": kpi["name_pl"],
        "name_en": kpi["name_en"],
        "definition_pl": kpi.get("definition_pl") or "",
        "definition_en": kpi.get("definition_en") or "",
        "unit_key": kpi["unit_key"],
        "frequency": entry["frequency"],
        "domain_key": levels.get("domain", ""),
        "group_key": levels.get("group") or levels.get("domain", ""),
        "source_keys": source_keys,
        "geographies": sorted({s["geography"] for s in series_doc["series"]}, key=geo_order.__getitem__),
        "dimension_keys": dims,
        "first_period": series_doc["periods"][0],
        "last_period": series_doc["periods"][-1],
        "aggregation": entry["aggregation"],
        "polarity": entry["polarity"],
        "loaded_at": max(stamps) if stamps else generated_at,
        "next_release": next_release,
        "status": kpi["status"],
    }


def dimensions_json(
    used: dict[str, dict[str, set[str]]],
    dimension_rows: list[dict[str, str]],
    member_rows: list[dict[str, str]],
    sex_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """catalog.json dimensions[] from the members used per dimension and KPI ({dimension: {kpi_key: members}}):
    names from dimension.csv, member names, order and parent from kpi_member.csv, else sex.csv for sex, else the
    member key itself; pure."""
    names = {d["dimension_key"]: d for d in dimension_rows}
    curated = {(m["v2_key"], m["dimension_key"], m["member_key"]): m for m in member_rows}
    sexes = {s["sex_key"]: s for s in sex_rows}
    result = []
    for dim in sorted(used):
        members: dict[str, dict[str, Any]] = {}
        for kpi_key in sorted(used[dim]):
            for key in sorted(used[dim][kpi_key]):
                if key in members:
                    continue
                row = curated.get((kpi_key, dim, key)) or (sexes.get(key) if dim == "sex" else None)
                member: dict[str, Any] = {
                    "key": key,
                    "name_pl": (row or {}).get("name_pl") or key,
                    "name_en": (row or {}).get("name_en") or key,
                    "sort": int((row or {}).get("sort") or 0),
                }
                if (row or {}).get("parent_key"):
                    member["parent_key"] = row["parent_key"]
                members[key] = member
        listed = sorted(members.values(), key=lambda m: (m["sort"] == 0, m["sort"], m["key"]))
        for i, member in enumerate(listed, start=1):
            member["sort"] = member["sort"] or i
        name = names.get(dim) or {}
        result.append(
            {
                "dimension_key": dim,
                "name_pl": name.get("name_pl") or dim,
                "name_en": name.get("name_en") or dim,
                "members": listed,
            }
        )
    return result


def catalog_json(
    kpis: list[dict[str, Any]],
    dimensions: list[dict[str, Any]],
    geography_rows: list[dict[str, str]],
    v1_catalog: dict[str, Any],
    decimals: dict[str, int],
    generated_at: str,
) -> dict[str, Any]:
    """catalog.json; domains, sources and licences as v1 (``v1_catalog`` = publish.catalog_json), units as v1 plus
    decimals (ValueError for a unit without decimals), geographies for every key a KPI uses; pure."""
    used = {g for k in kpis for g in k["geographies"]}
    geographies = [
        {
            "key": g["geography_key"],
            "name_pl": g["name_pl"],
            "name_en": g["name_en"],
            "level": g["level"],
            "eu": g["eu"] == "true",
        }
        for g in sorted(geography_rows, key=lambda g: int(g["sort"]))
        if g["geography_key"] in used
    ]
    missing = [u["unit_key"] for u in v1_catalog["units"] if u["unit_key"] not in decimals]
    if missing:
        raise ValueError(f"unit_decimals.csv: no decimals for {missing}")
    return {
        "version": 2,
        "generated_at": generated_at,
        "kpis": kpis,
        "dimensions": dimensions,
        "geographies": geographies,
        "units": [{**u, "decimals": decimals[u["unit_key"]]} for u in v1_catalog["units"]],
        "domains": v1_catalog["domains"],
        "sources": v1_catalog["sources"],
        "licences": v1_catalog["licences"],
    }
