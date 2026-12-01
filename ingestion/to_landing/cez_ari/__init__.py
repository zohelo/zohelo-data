"""Centrum e-Zdrowia acute respiratory infections report on dane.gov.pl: Landing activities (register PLS-039).

Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes dataset 3413 (licence "CC0 1.0" on the dataset record),
"Raport o poradach ambulatoryjnych udzielonych z powodu ostrych infekcji układu oddechowego": outpatient medical events
for acute respiratory infections (ARI) and all medical events, by ISO week, age group and powiat. Four resources share
that title (Dev probe 46566716265, 1 Dec 2026): an XLSX and an HTML copy, and two CSV files, the 2023 file (weeks
2022-35 to 2023-52) and the file of 16 Sep 2024 (weeks 2022-35 to 2024-37, a superset). One entity,
``ari_powiat_weekly``: the CSV resource with the newest ``data_date``.

The resource list is read from the portal's public API (``/1.4/datasets/3413/resources``, no key), one request at a
time, PAUSE apart, bounded retries with backoff. A resource belongs to the entity by its title and a CSV file URL (the
extension is checked with a regex that allows an encoded suffix such as ``%3B%20size%3D1565``). The listing can
repeat one resource id across pages: identical repeats collapse, the same id with different attributes is an error.
Two CSV resources with the same newest ``data_date`` are an error (no choice by position). Version = the file's
Last-Modified; the file is downloaded only when its URL is not landed yet (every upload is a new dated path
``/media/resources/<yyyymmdd>/...``). Restart unit: the one file. The producer declares weekly updates but published
nothing after 16 Sep 2024, so a run normally makes one API request and downloads nothing.

landing.inspect  newest CSV file vs Landing (to land / held); no writes
landing.extract  the newest CSV file when its URL is not landed yet
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

SOURCE = "cez_ari"
DATASET = 3413
ENTITY = "ari_powiat_weekly"
API = "https://api.dane.gov.pl/1.4/datasets/{dataset}/resources"
PAUSE = 3.0
PAGES = 5  # 100 resources a page; the dataset held 4 on 1 Dec 2026
TITLE = re.compile(r"^Raport o poradach ambulatoryjnych udzielonych z powodu ostrych infekcji układu oddechowego")
# .csv at the end of the URL path, optionally followed by an encoded parameter suffix (";%20size=...") or a query.
CSV_URL = re.compile(r"\.csv(?:%3B[^/?#]*)?(?:[?#].*)?$", re.IGNORECASE)


def resources(dataset: int = DATASET, get=None) -> list[dict[str, Any]]:
    """Every resource of the dataset (id, title, format, data_date, file URL), page by page; identical repeats of an
    id collapse, an id repeated with other attributes is a ValueError."""
    import requests

    from ingestion.to_landing.patterns import bulk_file

    def fetch(url: str) -> dict[str, Any]:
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

    seen: dict[str, dict[str, Any]] = {}
    url: str | None = f"{API.format(dataset=dataset)}?per_page=100&page=1"
    for _ in range(PAGES):
        if not url:
            break
        body = (get or fetch)(url)
        for item in body.get("data", []):
            a = item.get("attributes") or {}
            r = {
                "dataset": dataset,
                "id": str(item.get("id")),
                "title": " ".join((a.get("title") or "").split()),
                "format": str(a.get("format") or "").lower(),
                "data_date": str(a.get("data_date") or "")[:10],
                "file_url": a.get("file_url"),
            }
            if r["id"] in seen and seen[r["id"]] != r:
                raise ValueError(f"{SOURCE}: resource {r['id']} listed twice with different attributes")
            seen[r["id"]] = r
        url = (body.get("links") or {}).get("next")
        if url:
            time.sleep(PAUSE)
    return list(seen.values())


def is_csv(resource: dict[str, Any]) -> bool:
    return bool(resource.get("file_url")) and bool(CSV_URL.search(str(resource["file_url"])))


def discover(listed: list[dict[str, Any]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The newest CSV file of the report as a bulk_file spec ({} when there is none), and a summary."""
    if listed is None:
        listed = resources()
    csvs, other = [], []
    for r in listed:
        if not TITLE.search(r["title"]):
            other.append(f"{r['id']}: {r['title'][:70]}")
        elif is_csv(r):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["data_date"]):
                raise ValueError(f"{SOURCE}: CSV resource {r['id']} has no data_date: {r['data_date']!r}")
            csvs.append(r)
        else:
            other.append(f"{r['id']}: {r['format'] or 'no file'}")
    found: dict[str, dict[str, Any]] = {}
    if csvs:
        newest = max(r["data_date"] for r in csvs)
        top = [r for r in csvs if r["data_date"] == newest]
        if len(top) > 1:
            raise ValueError(f"{SOURCE}: CSV resources {[r['id'] for r in top]} share the newest data_date {newest}")
        r = top[0]
        found[ENTITY] = {
            "entity": ENTITY,
            "url": r["file_url"],
            "format": "raw",
            "version": "last_modified",
            "read_timeout": 300,
            "resource": r["id"],
            "data_date": newest,
        }
    summary = {
        "resources_listed": len(listed),
        "csv_resources": sorted(f"{r['id']} ({r['data_date']})" for r in csvs),
        "newest": {e: f"{s['resource']} ({s['data_date']})" for e, s in found.items()},
        "entities_missing": [] if found else [ENTITY],
        "other_resources": other,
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


def plan(found: dict[str, dict[str, Any]], landed: dict[str, set[str]]) -> list[dict[str, Any]]:
    """The newest file when its URL is not landed yet."""
    return [spec for entity, spec in sorted(found.items()) if spec["url"] not in landed.get(entity, set())]


def level_of(summary: dict[str, Any]) -> str:
    """'error' when the listing has no CSV file of the report, else 'notice'."""
    return "error" if summary["entities_missing"] else "notice"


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
            "landed": [r["entity"] for r in results if r["outcome"] != "unchanged"],
            "unchanged": [r["entity"] for r in results if r["outcome"] == "unchanged"],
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
