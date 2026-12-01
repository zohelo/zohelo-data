"""Centrum e-Zdrowia registers on dane.gov.pl: Landing activities (registers PLS-041, PLS-042, PLS-043).

Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes the daily exports of three registers of its Platform of
Medical Registers as resources of dane.gov.pl datasets (licence "CC BY 4.0" on each dataset record). Three entities,
each one resource of one format, regenerated daily under a new dated URL:

- ``pharmacies`` (dataset 1925, PLS-041, Rejestr Aptek): the XLS export. The dataset's CSV and XML resources stopped
  on 9 February 2026 (data_date 25 and 10 Feb 2026; Dev probe 46592612964, 1 Dec 2026), the XLS is current
  (data_date 30 Nov 2026, 32.7 MB);
- ``medicinal_products`` (dataset 397, PLS-042, Rejestr Produktów Leczniczych): the XML export (74 MB, products with
  their ATC codes and packages nested; the CSV packs several packages into one field);
- ``wholesalers`` (dataset 2134, PLS-043, Rejestr Hurtowni Farmaceutycznych): the CSV export (2.6 MB).

The resource lists are read from the portal's public API (``/1.4/datasets/<id>/resources``, no key, sort=id), one
request at a time, PAUSE apart. An entity's file is the dataset's resource of its format with the newest
``data_date``; two such resources with the same newest date are an error (a choice is never made by position). A file
is downloaded only when its URL is not landed yet; version = the file's Last-Modified. Restart unit: one file. Each
file is the whole register on its date (a snapshot), so older resources are never landed.

landing.inspect  newest file per entity vs Landing (to land / held); no writes
landing.extract  every entity whose newest file URL is not landed yet, one download at a time, PAUSE apart
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

import time
from typing import Any

from ingestion.to_landing import cez_open_data as dane_gov

SOURCE = "cez_registers"
PAUSE = 3.0
# entity → (dataset, resource format, landed extension)
ENTITIES: dict[str, tuple[int, str, str]] = {
    "pharmacies": (1925, "xls", "xls"),
    "medicinal_products": (397, "xml", "xml"),
    "wholesalers": (2134, "csv", "csv"),
}


def resources(dataset: int, get=None) -> list[dict[str, Any]]:
    """Every resource of one dataset with its format (the cez_open_data reader, which pages in id order and checks
    the count, plus the format the API states)."""
    listed: list[dict[str, Any]] = []

    def keep_format(url: str) -> dict[str, Any]:
        body = (get or _fetch)(url)
        formats = {str(i.get("id")): str((i.get("attributes") or {}).get("format") or "").lower() for i in body["data"]}
        listed.append(formats)
        return body

    out = dane_gov.resources(dataset, get=keep_format)
    formats = {k: v for page in listed for k, v in page.items()}
    for r in out:
        r["format"] = formats.get(r["id"], "")
    return out


def _fetch(url: str) -> dict[str, Any]:
    """One API page with the bounded retries of cez_open_data (its inner fetch, reached through a one-page call)."""
    import json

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


def discover(listed: dict[str, list[dict[str, Any]]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The newest file of each entity as a bulk_file spec, and a summary for the annotation."""
    if listed is None:
        listed = {}
        for n, entity in enumerate(ENTITIES):
            if n:
                time.sleep(PAUSE)
            listed[entity] = resources(ENTITIES[entity][0])
    found: dict[str, dict[str, Any]] = {}
    per_entity: dict[str, int] = {}
    for entity, (dataset, fmt, ext) in ENTITIES.items():
        rows = [r for r in dane_gov.distinct(listed.get(entity, [])) if r.get("format") == fmt and r.get("file_url")]
        per_entity[entity] = len(rows)
        if not rows:
            continue
        for r in rows:
            if dane_gov.extension_of(str(r["file_url"])) != ext:
                raise ValueError(f"{SOURCE}: resource {r['id']} of dataset {dataset} is not {ext}: {r['file_url']!r}")
            if len(r["data_date"]) != 10:
                raise ValueError(f"{SOURCE}: resource {r['id']} has no data_date: {r['data_date']!r}")
        newest = max(r["data_date"] for r in rows)
        top = [r for r in rows if r["data_date"] == newest]
        if len(top) > 1:
            raise ValueError(f"{SOURCE}: {entity}: resources {[r['id'] for r in top]} share the newest data_date")
        r = top[0]
        found[entity] = {
            "entity": entity,
            "url": r["file_url"],
            "format": "raw",
            "version": "last_modified",
            "read_timeout": 600,
            "resource": r["id"],
            "data_date": newest,
        }
    summary = {
        "newest": {e: f"{s['resource']} ({s['data_date']})" for e, s in found.items()},
        "entities_missing": sorted(set(ENTITIES) - set(found)),
        "resources_of_format": per_entity,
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
    """Entities whose newest file URL is not landed yet."""
    return [spec for entity, spec in sorted(found.items()) if spec["url"] not in landed.get(entity, set())]


def level_of(summary: dict[str, Any]) -> str:
    """'error' when an entity has no file in the listing, else 'notice'."""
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
