"""GDOŚ Central Register of Nature Protection Forms (CRFOP): Landing activities (register PL-ENV-017, #3662).

GDOŚ publishes CRFOP exports on dane.gov.pl, dataset 471 "Centralny Rejestr Form Ochrony Przyrody" (CC0 1.0): one
workbook per form of nature protection, titled "Centralny Rejestr Form Ochrony Przyrody - <form>", uploaded as a new
resource per export ("stan na" 30 Sep 2019, 13 May 2022, 9 Feb 2024, 4 Feb 2026; the files named .xls are XLSX). The
GDOŚ hosts (sdi, bankdanych, crfop, geoserwis .gdos.gov.pl) refuse GitHub runners and are never requested; the
dataset's links to them (CRFOP website, WMS and WFS capabilities) are listed, not landed.

The resource list is read once per run from the portal's public API (``/1.4/datasets/471/resources``, no key).
Entity = form (FORMS); version = the file's Last-Modified. Only the newest export of each form (``data_date``) is
landed; an older export is never landed again. Restart unit: one file. Two newest resources for one form, or a newest
file that is not on dane.gov.pl's own media host, fail the run; a form title not in FORMS is a warning (a new layer
needs a FORMS row and a Bronze check).

landing.inspect  the dataset's newest workbooks vs Landing (to land / held); no writes
landing.extract  every newest workbook whose URL is not landed yet, one download at a time, PAUSE apart
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlparse

SOURCE = "gdos_crfop"
API = "https://api.dane.gov.pl/1.4/datasets/471/resources"
PAUSE = 3.0
PAGES = 5  # resources are read 100 a page; the dataset held 35 on 9 Dec 2026
PREFIX = "Centralny Rejestr Form Ochrony Przyrody - "
FORMS = {
    "obszary Natura 2000": "natura2000_sites",
    "parki narodowe": "national_parks",
    "parki krajobrazowe": "landscape_parks",
    "rezerwaty przyrody": "nature_reserves",
    "obszary chronionego krajobrazu": "protected_landscape_areas",
    "stanowiska dokumentacyjne": "documentation_sites",
    "zespoły przyrodniczo-krajobrazowe": "nature_landscape_complexes",
    "użytki ekologiczne": "ecological_sites",
}
MEDIA_HOST = "api.dane.gov.pl"
SERVICES = {"usługa WMS", "usługa WFS"}  # capabilities documents of the blocked GDOŚ services, not data


def resources() -> list[dict[str, Any]]:
    """Every resource of dataset 471 (id, title, file URL, data date), page by page; bounded retries with backoff."""
    import json

    import requests

    from ingestion.to_landing.patterns import bulk_file

    out: list[dict[str, Any]] = []
    url: str | None = f"{API}?per_page=100&page=1"
    for _ in range(PAGES):
        if not url:
            break
        for attempt in range(4):
            try:
                r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(30, 150))
                if r.status_code == 200:
                    break
                if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
                    raise bulk_file.PermanentError(f"{url}: HTTP {r.status_code}")
                error = f"HTTP {r.status_code}"
            except requests.RequestException as exc:
                error = type(exc).__name__
            print(json.dumps({"status": "retry", "url": url, "error": error}), flush=True)
            time.sleep(20 * (attempt + 1))
        else:
            raise RuntimeError(f"{url}: no answer after 4 attempts")
        body = r.json()
        for item in body.get("data", []):
            a = item.get("attributes") or {}
            out.append(
                {
                    "id": str(item.get("id")),
                    "title": " ".join((a.get("title") or "").split()),
                    "file_url": a.get("file_url") or "",
                    "data_date": a.get("data_date") or "",
                }
            )
        url = (body.get("links") or {}).get("next")
        if url:
            time.sleep(PAUSE)
    return out


def discover(listed: list[dict[str, Any]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The newest workbook of each form as bulk_file specs, and a summary for the annotation."""
    listed = resources() if listed is None else listed
    newest: dict[str, dict[str, Any]] = {}
    unknown, other = [], []
    for r in listed:
        if not r["title"].startswith(PREFIX) or not r["file_url"]:
            other.append(f"{r['id']}: {r['title'][:60]}")
            continue
        form = r["title"][len(PREFIX) :].strip()
        entity = FORMS.get(form)
        if form in SERVICES:
            other.append(f"{r['id']}: {form}")
            continue
        if entity is None:
            unknown.append(f"{r['id']}: {form}")
            continue
        held = newest.get(entity)
        if held and held["data_date"] == r["data_date"]:
            raise ValueError(f"{SOURCE}: two resources for {entity} dated {r['data_date']}: {held['id']} and {r['id']}")
        if not held or r["data_date"] > held["data_date"]:
            newest[entity] = r
    found = {}
    for entity, r in sorted(newest.items()):
        if urlparse(r["file_url"]).hostname != MEDIA_HOST:
            raise ValueError(f"{SOURCE}: newest {entity} file is not on {MEDIA_HOST}: {r['file_url']!r}")
        found[entity] = {
            "entity": entity,
            "url": r["file_url"],
            "format": "raw",
            "version": "last_modified",
            "resource": r["id"],
            "data_date": r["data_date"],
        }
    summary = {
        "resources_listed": len(listed),
        "newest": {e: f"{s['resource']} ({s['data_date']})" for e, s in found.items()},
        "forms_missing": sorted(set(FORMS.values()) - set(found)),
        "unknown_forms": unknown,
        "not_landed": other,
    }
    return found, summary


def held(landing_root: str = "01_landing") -> dict[str, set[str]]:
    """{entity: file URLs landed}."""
    from ingestion.common.r2 import req, s3
    from ingestion.to_landing.patterns import bulk_file

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    out: dict[str, set[str]] = {}
    for receipt in bulk_file.landed(client, bucket, f"{landing_root}/{SOURCE}/snapshot/data/"):
        out.setdefault(receipt["entity"], set()).add(receipt["source_url"])
    return out


def level_of(summary: dict[str, Any]) -> str:
    if summary["forms_missing"]:
        return "error"
    return "warning" if summary["unknown_forms"] else "notice"


def _inspect(p) -> int:
    from ingestion.common.report import annotate

    found, summary = discover()
    landed = held()
    todo = [e for e, s in found.items() if s["url"] not in landed.get(e, set())]
    level = level_of(summary)
    annotate(level, f"{SOURCE} landing inspect", {**summary, "to_land": todo})
    return 1 if level == "error" else 0


def extract(budget_minutes: float, landing_root: str = "01_landing") -> int:
    from ingestion.common.r2 import req, s3
    from ingestion.common.report import annotate
    from ingestion.to_landing.patterns import bulk_file

    deadline = time.monotonic() + budget_minutes * 60
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    found, summary = discover()
    landed = held(landing_root)
    todo = [s for e, s in found.items() if s["url"] not in landed.get(e, set())]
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
            "landed": [r["entity"] for r in results if r["outcome"] != "unchanged"],
            "unchanged": [r["entity"] for r in results if r["outcome"] == "unchanged"],
            "deferred_to_next_run": deferred,
            "refused": refused,
        }
    )
    level = "warning" if refused and level_of(summary) == "notice" else level_of(summary)
    annotate(level, f"{SOURCE} landing extract", summary)
    return 1 if level == "error" or (refused and not results) else 0


def _extract(p) -> int:
    return extract(p.budget_minutes)


def _verify(p) -> int:
    from ingestion.to_landing.patterns import bulk_file

    return bulk_file.main(SOURCE, "verify", specs=[{"entity": e} for e in sorted(held())])


ACTIVITIES = {"landing.inspect": _inspect, "landing.extract": _extract, "landing.verify": _verify}
