"""Centrum e-Zdrowia MZ-06 and MZ-11 statements on dane.gov.pl: Landing activities (register PLS-040).

Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes one dataset a year, "Zestawienia z realizacji opieki
zdrowotnej nad uczniami w szkołach oraz z działalności ambulatoryjnej opieki zdrowotnej w <year> roku" (licence
"CC0 1.0" on every dataset record): thirteen tables from the Ministry of Health statistical reports MZ-06 (health care
of school pupils, by voivodeship) and MZ-11 (outpatient care, by powiat; one table by voivodeship). Datasets 2108
(2019), 3399 (2020), 3400 (2021), 4610 (2022) and 20654 (titled 2025; its files say MZ-11 2023 and school year
2023/2024) on 1 Dec 2026; the files are CSV (2019, 2022, 2025) or XLSX (2020, 2021), one per table.

The run lists institution 51's datasets (``/1.4/institutions/51/datasets``) and keeps those whose title starts with
DATASET_TITLE, then lists each one's resources (``/1.4/datasets/<id>/resources``, sort=id, the count checked), one
request at a time, PAUSE apart. A resource is assigned to a table by its title (TABLES, matched after replacing '_'
by ' ', collapsing white space, lower-casing and dropping a final '.'). Entity = ``<table>_d<dataset id>`` (one
dataset = one report year; the year is read from the files in Silver, because the title of dataset 20654 names the
publication year); version = the file's Last-Modified. A dataset with two resources of one table, a resource whose
title matches no table, or a file that is neither CSV nor XLSX is an error: a choice between files is never made.
A file is downloaded only when its URL is not landed yet (each upload is a new dated path). Restart unit: one file.
Probe: Dev run 46620761972 (1 Dec 2026: 5 datasets, 65 files, layouts).

landing.inspect  every table file vs Landing (to land / held); no writes
landing.extract  every file whose URL is not landed yet, one download at a time, PAUSE apart
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

SOURCE = "cez_care_reports"
INSTITUTION_API = "https://api.dane.gov.pl/1.4/institutions/51/datasets?per_page=100&page=1&sort=id"
RESOURCES_API = "https://api.dane.gov.pl/1.4/datasets/{dataset}/resources?per_page=100&page=1&sort=id"
PAUSE = 3.0
PAGES = 3  # 100 items a page: institution 51 had 42 datasets, each MZ dataset 13 resources (1 Dec 2026)
DATASET_TITLE = "zestawienia z realizacji opieki zdrowotnej nad uczniami"
# table → title pattern (normalised title); titles as published in datasets 2108 to 20654 (probe 46620761972)
TABLES: dict[str, re.Pattern[str]] = {
    "school_nurses_primary": re.compile(r"^działalność pielęgniarek i higienistek w szkołach\.? szkoły podstawowe"),
    "school_nurses_all": re.compile(r"^działalność pielęgniarek i higienistek w szkołach\.? szkoły wszystkie$"),
    "outpatient_forms": re.compile(r"^działalność różnych form opieki pozaszpitalnej$"),
    "active_care_children": re.compile(r"^dzieci i młodzież w wieku 0-18 lat objęte opieką czynną$"),
    "conditions_children": re.compile(
        r"^liczba schorzeń (stwierdzonych|rozpoznanych) u dzieci i młodzieży objętych opieką czynną$"
    ),
    "conditions_adults": re.compile(
        r"^liczba schorzeń (stwierdzonych|rozpoznanych) u osób w wieku 19 lat i więcej objętych opieką czyn?ną$"
    ),
    "active_care_adults": re.compile(r"^osoby w wieku 19 lat i więcej objęte opieką czynną$"),
    "infant_checkups": re.compile(r"^porady patronażowe oraz lekarskie badania bilansowe w tym przesiewowe$"),
    "infant_advice": re.compile(r"^porady profilaktyczne udzielone dzieciom do lat 3$"),
    "preventive_exams": re.compile(r"^profilaktyczne badania lekarskie dzieci i młodzieży$"),
    "nurse_infant_visits": re.compile(
        r"^wizyty patronażowe oraz testy przesiewowe u niemowląt wykonane przez pielęgniarki$"
    ),
    "midwife_infant_visits": re.compile(r"^wizyty profilaktyczne położnych i pielęgniarek u niemowląt$"),
    "phc_declarations": re.compile(r"^zadeklarowani do lekarzy podstawowej opieki zdrowotnej$"),
}
FORMATS = ("csv", "xlsx")


def normalise(title: str) -> str:
    """'Działalność_pielęgniarek_i_higienistek_w_szkołach_szkoły_podstawowe' → 'działalność pielęgniarek ...'."""
    return " ".join(title.replace("_", " ").split()).lower().rstrip(".").strip()


def table_of(title: str) -> str | None:
    t = normalise(title)
    found = [name for name, pattern in TABLES.items() if pattern.search(t)]
    if len(found) > 1:
        raise ValueError(f"{SOURCE}: title {title!r} matches several tables {found}")
    return found[0] if found else None


def extension_of(url: str) -> str:
    """The file extension of a resource URL, allowing the API's encoded "; size=<n>" suffix; '' when none."""
    m = re.search(r"\.([A-Za-z0-9]+)(?:%3B[^/]*|;[^/]*)?$", url)
    return m.group(1).lower() if m else ""


def _fetch(url: str) -> dict[str, Any]:
    """One API page; bounded retries with backoff; a 4xx other than 408/429 is permanent."""
    import requests

    from ingestion.to_landing.patterns import bulk_file

    error = ""
    for attempt in range(4):
        try:
            r = requests.get(
                url, headers={"User-Agent": bulk_file.USER_AGENT, "Accept": "application/json"}, timeout=(30, 150)
            )
            if r.status_code == 200:
                return r.json()
            if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
                raise bulk_file.PermanentError(f"{url}: HTTP {r.status_code}")
            error = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as exc:
            error = f"{type(exc).__name__}: {str(exc)[:120]}"
        print(json.dumps({"status": "retry", "url": url, "error": error}), flush=True)
        time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"{url}: no answer after 4 attempts ({error})")


def _pages(url: str, get) -> list[dict[str, Any]]:
    """Every item of a paged listing; fewer distinct ids than the listing's count is an error."""
    items: list[dict[str, Any]] = []
    count = None
    next_url: str | None = url
    for _ in range(PAGES):
        if not next_url:
            break
        body = get(next_url)
        if count is None:
            count = (body.get("meta") or {}).get("count")
        items += body.get("data", [])
        next_url = (body.get("links") or {}).get("next")
        if next_url:
            time.sleep(PAUSE)
    if next_url:
        raise RuntimeError(f"{SOURCE}: {url} has more than {PAGES} pages")
    ids = {str(i.get("id")) for i in items}
    if count is not None and len(ids) != int(count):
        raise RuntimeError(f"{SOURCE}: {url} listed {len(ids)} distinct items of {count}")
    return items


def datasets(get=None) -> list[dict[str, Any]]:
    """The MZ-06/MZ-11 datasets of institution 51: id and title."""
    out = []
    for item in _pages(INSTITUTION_API, get or _fetch):
        title = " ".join(((item.get("attributes") or {}).get("title") or "").split())
        if normalise(title).startswith(DATASET_TITLE):
            out.append({"dataset": str(item.get("id")), "title": title})
    return out


def resources(dataset: str, get=None) -> list[dict[str, Any]]:
    """Every resource of one dataset: id, title, file URL."""
    out = []
    for item in _pages(RESOURCES_API.format(dataset=dataset), get or _fetch):
        a = item.get("attributes") or {}
        out.append(
            {
                "dataset": dataset,
                "id": str(item.get("id")),
                "title": " ".join((a.get("title") or "").split()),
                "data_date": str(a.get("data_date") or "")[:10],
                "file_url": a.get("file_url"),
            }
        )
    return out


def discover(listed: dict[str, list[dict[str, Any]]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Every table file as a bulk_file spec ({entity: spec}), and a summary for the annotation. ``listed`` maps a
    dataset id to its resources (tests); by default both listings are read from the API."""
    if listed is None:
        listed = {}
        found_sets = datasets()
        for d in found_sets:
            time.sleep(PAUSE)
            listed[d["dataset"]] = resources(d["dataset"])
    specs: dict[str, dict[str, Any]] = {}
    no_file = []
    for dataset, rows in sorted(listed.items(), key=lambda kv: int(kv[0])):
        for r in rows:
            table = table_of(r["title"])
            if table is None:
                raise ValueError(
                    f"{SOURCE}: dataset {dataset} resource {r['id']} matches no table: {r['title'][:90]!r}"
                )
            if not r.get("file_url"):
                no_file.append(f"{dataset}/{r['id']}")
                continue
            ext = extension_of(str(r["file_url"]))
            if ext not in FORMATS:
                raise ValueError(f"{SOURCE}: resource {r['id']} is neither CSV nor XLSX: {r['file_url']!r}")
            entity = f"{table}_d{dataset}"
            if entity in specs:
                raise ValueError(
                    f"{SOURCE}: dataset {dataset} has two resources of {table}: {specs[entity]['resource']}, {r['id']}"
                )
            specs[entity] = {
                "entity": entity,
                "url": r["file_url"],
                "format": "raw",
                "version": "last_modified",
                "read_timeout": 300,
                "resource": r["id"],
            }
    per_dataset = {d: sum(1 for e in specs if e.endswith(f"_d{d}")) for d in listed}
    summary = {
        "datasets": sorted(listed, key=int),
        "files": len(specs),
        "files_per_dataset": per_dataset,
        "datasets_without_13_tables": sorted(d for d, n in per_dataset.items() if n != len(TABLES)),
        "without_file": no_file,
    }
    return specs, summary


def held(landing_root: str = "01_landing") -> dict[str, set[str]]:
    """{entity: file URLs landed}."""
    from ingestion.common.r2 import req, s3
    from ingestion.to_landing.patterns import bulk_file

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    out: dict[str, set[str]] = {}
    for receipt in bulk_file.landed(client, bucket, f"{landing_root}/{SOURCE}/snapshot/data/"):
        out.setdefault(receipt["entity"], set()).add(receipt["source_url"])
    return out


def plan(found: dict[str, dict[str, Any]], landed: dict[str, set[str]]) -> list[dict[str, Any]]:
    """Files whose URL is not landed yet."""
    return [spec for entity, spec in sorted(found.items()) if spec["url"] not in landed.get(entity, set())]


def level_of(summary: dict[str, Any]) -> str:
    """'error' when no dataset was found or a dataset lacks a table file, else 'notice'."""
    return "error" if not summary["datasets"] or summary["datasets_without_13_tables"] else "notice"


def _inspect(p) -> int:
    from ingestion.common.report import annotate

    found, summary = discover()
    todo = plan(found, held())
    level = level_of(summary)
    annotate(level, f"{SOURCE} landing inspect", {**summary, "to_land": [s["entity"] for s in todo]})
    return 1 if level == "error" else 0


def extract(budget_minutes: float, landing_root: str = "01_landing") -> int:
    from ingestion.common.r2 import req, s3
    from ingestion.common.report import annotate
    from ingestion.to_landing.patterns import bulk_file

    deadline = time.monotonic() + budget_minutes * 60
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    found, summary = discover()
    todo = plan(found, held(landing_root))
    results, refused, deferred = [], [], 0
    for n, spec in enumerate(todo):
        if time.monotonic() > deadline:
            deferred = len(todo) - n
            break
        time.sleep(PAUSE)
        try:
            results.append(bulk_file.load_file(client, bucket, SOURCE, spec, landing_root))
        except bulk_file.PermanentError as exc:
            refused.append({"entity": spec["entity"], "error": str(exc)[:120]})
    summary.update(
        {
            "planned": len(todo),
            "landed": len([r for r in results if r["outcome"] != "unchanged"]),
            "unchanged": len([r for r in results if r["outcome"] == "unchanged"]),
            "deferred_to_next_run": deferred,
            "refused": refused,
        }
    )
    level = level_of(summary)
    if refused and level == "notice":
        level = "warning"
    annotate(level, f"{SOURCE} landing extract", summary)
    return 1 if level == "error" or (refused and not results) else 0


def _extract(p) -> int:
    return extract(p.budget_minutes)


def _verify(p) -> int:
    from ingestion.to_landing.patterns import bulk_file

    return bulk_file.main(SOURCE, "verify", specs=[{"entity": e} for e in sorted(held())])


ACTIVITIES = {"landing.inspect": _inspect, "landing.extract": _extract, "landing.verify": _verify}
