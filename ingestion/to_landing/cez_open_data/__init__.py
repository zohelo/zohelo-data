"""Centrum e-Zdrowia open data on dane.gov.pl: Landing activities (registers PLS-036, PLS-037, PLS-038).

Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes its statistics as CSV resources of dane.gov.pl datasets
(licence "CC0 1.0" on every dataset record). Nine entities, each the newest resource of one series (CSV, or ZIP for the
two archives):

- ``covid_powiat_daily`` (dataset 2592): persons vaccinated against COVID-19 in pharmacies by powiat and day; a new
  resource about monthly, each a cumulative snapshot from 1 July 2021 ("Stan na dzień ...");
- ``flu_voivodeship_daily`` (dataset 3010): persons vaccinated against influenza in pharmacies by voivodeship and day,
  season 2022/23 (cumulative weekly resources, the last of 4 June 2023);
- ``vaccination_staff_annual`` (dataset 3021): COVID-19 and influenza vaccinations by staff type and provider type per
  year (one resource, 26 March 2023);
- ``rx_voivodeship_monthly`` (dataset 3248): pharmaceutical prescriptions by voivodeship, month and fulfilment status,
  cumulative from April 2020 (a new resource about monthly, "Stan danych na ...");
- ``rx_atc_monthly`` (dataset 3248): pharmaceutical prescriptions by ATC code and month, January 2022 to May 2023
  (one resource);
- ``covid_powiat_archive`` and ``covid_voivodeship_archive`` (dataset 2477, register PLS-038): ZIP archives of the
  daily COVID-19 reports by powiat and by voivodeship (cases, deaths, tests, quarantine), one CSV per report day from
  24 November 2020 to 16 September 2021 (frozen, both resources of 16 Sep 2021);
- ``covid_national_history`` (dataset 2477): the daily national COVID-19 figures from 3 March to 23 November 2020
  (one CSV, frozen);
- ``vaccination_gmina_coverage`` (dataset 2476, PLS-038): residents vaccinated with a first dose and fully, per gmina
  and age band, on one day; one resource a day from August 2021 to 29 March 2022 (frozen), each a snapshot, so the
  newest is the latest state.

The resource lists are read from the portal's public API (``/1.4/datasets/<id>/resources``, no key), one request at a
time, PAUSE apart. A resource is assigned to an entity by its title (TITLES); a resource without a file (the API lists
some uploads with format None and no file URL) is listed, not landed. The entity's file is the resource with the
newest ``data_date``; two files with the same newest date are an error (a choice between files is never made by
position). Version = the file's Last-Modified; a file is downloaded only when its URL is not landed yet (every upload
is a new dated path ``/media/resources/<yyyymmdd>/...``). Restart unit: one file. Each newest file holds the whole
history of its series (Dev probe 46511551188: the COVID-19 file of 9 Nov 2026 runs from 2021-07-01 to 2026-10-31,
the prescriptions file of 2 Oct 2026 from 2020-04 to 2026-09), so older resources are not landed.

landing.inspect  newest file per entity vs Landing (to land / held); no writes
landing.extract  every entity whose newest file URL is not landed yet, one download at a time, PAUSE apart
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

SOURCE = "cez_open_data"
API = "https://api.dane.gov.pl/1.4/datasets/{dataset}/resources"
PAUSE = 3.0
PAGES = 5  # 100 resources a page; dataset 2592 held 78 on 30 Nov 2026, dataset 2476 235 on 1 Dec 2026
# entity → (dataset, title pattern); a title is matched after collapsing white space.
TITLES: dict[str, tuple[int, re.Pattern[str]]] = {
    "covid_powiat_daily": (
        2592,
        re.compile(r"^Liczba osób zaszczepionych przeciw COVID-19 w aptekach w podziale na powiaty i dzień szczepień"),
    ),
    "flu_voivodeship_daily": (
        3010,
        re.compile(
            r"^Liczba osób zaszczepionych przeciw grypie w aptekach w podziale na województwa i dzień szczepienia"
        ),
    ),
    "vaccination_staff_annual": (
        3021,
        re.compile(
            r"^Liczba szczepień przeciw grypie oraz przeciw COVID-19 w podziale na typ placówki oraz typ personelu"
        ),
    ),
    "rx_voivodeship_monthly": (
        3248,
        re.compile(r"^Liczba wystawionych recept farmaceutycznych w aptekach w podziale na województwa"),
    ),
    "rx_atc_monthly": (
        3248,
        re.compile(r"^Liczba wystawionych recept farmaceutycznych w aptekach w podziale na kod ATC"),
    ),
    "covid_powiat_archive": (2477, re.compile(r"^Archiwalne dane dla powiatów$")),
    "covid_voivodeship_archive": (2477, re.compile(r"^Archiwalne dane dla województw$")),
    "covid_national_history": (2477, re.compile(r"^Dane historyczne od początku trwania pandemii$")),
    "vaccination_gmina_coverage": (
        2476,
        re.compile(r"^Raport o liczbie mieszkańców zaszczepionych pierwszą dawką oraz w pełni zaszczepionych"),
    ),
}
# entity → file extension; the API's file_url can end with an encoded "; size=<n>" (dataset 2477, Dev probe 46566716265)
EXTENSION = {e: "zip" if e.endswith("_archive") else "csv" for e in TITLES}
DATASETS = sorted({d for d, _ in TITLES.values()})


def resources(dataset: int, get=None) -> list[dict[str, Any]]:
    """Every resource of one dataset (id, title, data_date, file URL), page by page in id order; bounded retries with
    backoff; fewer distinct resources than the listing's count is an error (a page skipped some)."""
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

    out: list[dict[str, Any]] = []
    # sort=id: without a sort the API pages in no stable order, and the pages of a dataset of more than 100 resources
    # repeat some and skip others (dataset 2476: 174 or 222 distinct ids of 235 in two plain listings, 235 with
    # sort=id; Dev probe 46574431613, 1 Dec 2026)
    url: str | None = f"{API.format(dataset=dataset)}?per_page=100&page=1&sort=id"
    count = None
    for _ in range(PAGES):
        if not url:
            break
        body = (get or fetch)(url)
        if count is None:
            count = (body.get("meta") or {}).get("count")
        for item in body.get("data", []):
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
        url = (body.get("links") or {}).get("next")
        if url:
            time.sleep(PAUSE)
    ids = {r["id"] for r in out}
    if count is not None and len(ids) != int(count):
        raise RuntimeError(f"{SOURCE}: dataset {dataset} listed {len(ids)} distinct resources of {count}")
    return out


def extension_of(url: str) -> str:
    """The file extension of a resource URL, allowing the API's encoded "; size=<n>" suffix; '' when none."""
    m = re.search(r"\.([A-Za-z0-9]+)(?:%3B[^/]*|;[^/]*)?$", url)
    return m.group(1).lower() if m else ""


def distinct(listed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One record per (dataset, resource id): the API repeats a resource across pages (dataset 2476, 1 Dec 2026);
    the same id with other attributes is an error, never a choice."""
    seen: dict[tuple[int, str], dict[str, Any]] = {}
    for r in listed:
        key = (r["dataset"], r["id"])
        if key in seen and seen[key] != r:
            raise ValueError(f"{SOURCE}: resource {r['id']} listed twice with different attributes")
        seen.setdefault(key, r)
    return list(seen.values())


def entity_of(resource: dict[str, Any]) -> str | None:
    """The entity a resource belongs to (its dataset and title), else None."""
    for entity, (dataset, pattern) in TITLES.items():
        if resource["dataset"] == dataset and pattern.search(resource["title"]):
            return entity
    return None


def discover(listed: list[dict[str, Any]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The newest file of each entity as a bulk_file spec, and a summary for the annotation."""
    if listed is None:
        listed = []
        for n, dataset in enumerate(DATASETS):
            if n:
                time.sleep(PAUSE)
            listed += resources(dataset)
    by_entity: dict[str, list[dict[str, Any]]] = {}
    other, no_file = [], []
    for r in distinct(listed):
        entity = entity_of(r)
        if entity is None:
            other.append(f"{r['dataset']}/{r['id']}: {r['title'][:70]}")
        elif not r.get("file_url"):
            no_file.append(f"{entity}/{r['id']}")
        elif extension_of(str(r["file_url"])) != EXTENSION[entity]:
            raise ValueError(
                f"{SOURCE}: resource {r['id']} ({r['title'][:70]}) is not {EXTENSION[entity]}: {r['file_url']!r}"
            )
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["data_date"]):
            raise ValueError(f"{SOURCE}: resource {r['id']} has no data_date: {r['data_date']!r}")
        else:
            by_entity.setdefault(entity, []).append(r)
    found: dict[str, dict[str, Any]] = {}
    for entity, rows in sorted(by_entity.items()):
        newest = max(r["data_date"] for r in rows)
        top = [r for r in rows if r["data_date"] == newest]
        if len(top) > 1:
            raise ValueError(
                f"{SOURCE}: {entity}: resources {[r['id'] for r in top]} share the newest data_date {newest}"
            )
        r = top[0]
        found[entity] = {
            "entity": entity,
            "url": r["file_url"],
            "format": "zip" if EXTENSION[entity] == "zip" else "raw",  # zip: every member's CRC tested
            "version": "last_modified",
            "read_timeout": 300,
            "resource": r["id"],
            "data_date": newest,
        }
    summary = {
        "resources_listed": len(listed),
        "newest": {e: f"{s['resource']} ({s['data_date']})" for e, s in found.items()},
        "entities_missing": sorted(set(TITLES) - set(found)),
        "resources_per_entity": {e: len(v) for e, v in sorted(by_entity.items())},
        "without_file": no_file,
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
    summary.pop("other_resources", None)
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
