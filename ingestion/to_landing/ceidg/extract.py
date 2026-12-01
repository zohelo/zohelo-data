#!/usr/bin/env python3
"""CEIDG Landing: counts of entries in the Central Register and Information on Economic Activity (CEIDG) by
voivodeship and status, read from the CEIDG and Biznes.gov.pl data warehouse API v3.

Route (docs/sources/ceidg.md; register PLG-014). CEIDG offers no bulk file; the data warehouse
(https://dane.biznes.gov.pl/) serves its API to registered users with a token (repository secret
``SOURCE_CEIDG_API_TOKEN``, owner, 30 Nov 2026). The v2 paths of the integrator guide answer 404 since November
2026; v3 is ``https://dane.biznes.gov.pl/api/ceidg/v3/firmy`` with ``Authorization: Bearer <token>``, filters
``status`` (AKTYWNY, WYKRESLONY, ZAWIESZONY, OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI, WYLACZNIE_W_FORMIE_SPOLKI; no
``status`` = all five) and ``wojewodztwo`` (the voivodeship's Polish name with its diacritics, any case), ``limit``
1-25, and a top-level ``count`` of the matching entries (Dev probe 46423647984: 6,365,454 entries = the sum of the
five statuses). A filter value it does not know, and a filter nothing matches, both get HTTP 204 with no body; an
unknown ``status`` gets an HTML page with HTTP 200.

Selection: one request per area x status, areas Poland (no ``wojewodztwo``) and the 16 voivodeships, statuses all
(no ``status``) and the five: 17 x 6 = 102 requests with ``limit=1``. Only ``count`` is kept. **Reduced before
Landing:** every answer also carries one entry (a sole trader's name, NIP, REGON and business address); CEIDG covers
natural persons and the build keeps counts only, so the body is never written anywhere. The Landing file is one JSON
document of the 102 answers (area, status, HTTP status, count, query), not the exact bodies.

Guards (a read that fails any of them lands nothing; the next run reads again): an answer that is still not JSON after
the retries (#3504), or a JSON answer with no integer ``count``; HTTP 204 for an area's all-status query (the
voivodeship name was not recognised: a count of 0 is never assumed); any other HTTP status after the retries. HTTP 204
for one status of a recognised area is kept as ``"http": 204, "count": null`` (no entry matches; Silver reads it as
no_match).

Entity ``counts``; version = the time the read started (the API gives no data date); one copy per UTC day: a run on a
day that already has a copy sends no request. Polite access (published limits 50 requests per 180 s, 1,000 per hour;
optimal interval 3.6 s): one request at a time, PAUSE_SECONDS apart, an identifying User-Agent, a 120 s read timeout
(one probe answer took 37 s), bounded retries with backoff on timeouts, 5xx and 429 (Retry-After honoured, else the
documented 180 s pause). About 15 to 20 minutes a read.

Layout (docs/landing.md): ``<root>/ceidg/snapshot/data/counts/<version>__<ingested>.json`` + receipt.
Modes: inspect (copies held, no requests), load (read and land unless today's copy exists), verify (every receipt has
its data file, in Landing or the Archive).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import time
from typing import Any
from urllib.parse import urlencode

import requests

from ingestion.common.r2 import archive_key, archived, req, s3
from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.patterns import bulk_file
from ingestion.to_landing.world_bank_icp.extract import USER_AGENT, put_new

SOURCE = "ceidg"
ENTITY = "counts"
API = "https://dane.biznes.gov.pl/api/ceidg/v3/"
TOKEN_ENV = "SOURCE_CEIDG_API_TOKEN"
STATUSES = ("AKTYWNY", "WYKRESLONY", "ZAWIESZONY", "OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI", "WYLACZNIE_W_FORMIE_SPOLKI")
# TERC voivodeship code -> the name the API filters by (wojewodztwo, lower case with diacritics)
VOIVODESHIPS = {
    "02": "dolnośląskie",
    "04": "kujawsko-pomorskie",
    "06": "lubelskie",
    "08": "lubuskie",
    "10": "łódzkie",
    "12": "małopolskie",
    "14": "mazowieckie",
    "16": "opolskie",
    "18": "podkarpackie",
    "20": "podlaskie",
    "22": "pomorskie",
    "24": "śląskie",
    "26": "świętokrzyskie",
    "28": "warmińsko-mazurskie",
    "30": "wielkopolskie",
    "32": "zachodniopomorskie",
}
AREAS = {"PL": None, **VOIVODESHIPS}  # area code -> wojewodztwo filter (None: all of Poland)
ALL = "_T"  # no status filter
PAUSE_SECONDS = 4.0  # documented optimal interval 3.6 s
TIMEOUT = (30, 120)
RETRY_DELAYS = (30, 60, 120, 300)
QUOTA_PAUSE = 180  # documented: more than 50 requests in 180 s → 180 s pause (HTTP 429)
MARGIN_MINUTES = 5


def queries() -> list[dict[str, Any]]:
    """The 102 area x status queries, Poland first, then the voivodeships by TERC code; all statuses first."""
    out = []
    for area, name in AREAS.items():
        for status in (ALL, *STATUSES):
            params: list[tuple[str, Any]] = []
            if name:
                params.append(("wojewodztwo", name))
            if status != ALL:
                params.append(("status", status))
            params += [("page", 0), ("limit", 1)]
            out.append({"area": area, "status": status, "query": "firmy?" + urlencode(params)})
    return out


def fetch(session: requests.Session, query: dict[str, Any], deadline: float) -> dict[str, Any]:
    """One answer reduced to {area, status, http, count, query}; the body is dropped here."""
    last = ""
    for attempt, delay in enumerate((0, *RETRY_DELAYS)):
        if time.monotonic() + delay + PAUSE_SECONDS > deadline:
            break
        time.sleep(delay + PAUSE_SECONDS)
        try:
            response = session.get(API + query["query"], timeout=TIMEOUT)
        except requests.RequestException as exc:  # read timeouts happen (one answer took 37 s, Dev probe 46423647984)
            last = type(exc).__name__
            continue
        status = response.status_code
        if status == 200:
            try:
                count = response.json().get("count")
            except (ValueError, AttributeError):
                # a known filter answered 200 with a body that is not a JSON object: transient (run 46585639679,
                # kujawsko-pomorskie; the retry of the slot read all 102 answers), so retried with the same backoff
                last = "HTTP 200 without a JSON object"
                continue
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise RuntimeError(f"CEIDG answer without an integer count for {query['query']}")
            return {**query, "http": 200, "count": count}
        if status == 204:
            if query["status"] == ALL:
                raise RuntimeError(f"CEIDG HTTP 204 for an area total (filter not recognised): {query['query']}")
            return {**query, "http": 204, "count": None}
        last = f"HTTP {status}"
        if status not in (429, 500, 502, 503, 504):
            raise RuntimeError(f"CEIDG {last} for {query['query']}")
        retry_after = response.headers.get("Retry-After", "")
        wait = int(retry_after) if retry_after.isdigit() else (QUOTA_PAUSE if status == 429 else 0)
        if wait and attempt < len(RETRY_DELAYS):
            if time.monotonic() + min(900, wait) > deadline:
                break
            time.sleep(min(900, wait))
    raise RuntimeError(f"CEIDG kept failing ({last or 'time budget'}) for {query['query']}")


def read(token: str, deadline: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json", "Authorization": f"Bearer {token}"})
    answers = [fetch(session, q, deadline) for q in queries()]
    by = {(a["area"], a["status"]): a for a in answers}
    # statuses that do not add up to the area total: entries change while the read runs; reported, not corrected
    mismatch = {
        area: by[(area, ALL)]["count"] - sum(by[(area, s)]["count"] or 0 for s in STATUSES)
        for area in AREAS
        if by[(area, ALL)]["count"] != sum(by[(area, s)]["count"] or 0 for s in STATUSES)
    }
    counts = {
        "answers": len(answers),
        "no_match": [f"{a['area']} {a['status']}" for a in answers if a["http"] == 204],
        "poland_total": by[("PL", ALL)]["count"],
        "poland_active": by[("PL", "AKTYWNY")]["count"],
        "total_minus_statuses": mismatch,
    }
    return answers, counts


def document(answers: list[dict[str, Any]], version: str) -> bytes:
    """The Landing file: the reduced answers as one JSON document (sorted keys, so equal answers give equal bytes)."""
    doc = {
        "api": API + "firmy",
        "read_started": version,
        "reduced": "count only; each answer's sample entry (personal data of a sole trader) is not kept",
        "answers": answers,
    }
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1).encode()


def landed(client, bucket: str, root: str) -> list[dict[str, Any]]:
    """Receipts of the entity, oldest landed first."""
    return bulk_file.landed(client, bucket, bulk_file.prefix(SOURCE, ENTITY, root))


def land(client, bucket: str, root: str, held: list[dict[str, Any]], deadline: float) -> dict[str, Any]:
    now = datetime.now(UTC)
    version = now.strftime("%Y%m%dT%H%M%SZ")
    today = version[:8]
    if any(r["version_token"][:8] == today for r in held):
        return {"outcome": "unchanged", "reason": f"a copy of {today} is held; no request sent"}
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        raise RuntimeError(f"{TOKEN_ENV} is not set")
    answers, counts = read(token, deadline)
    body = document(answers, version)
    digest = sha256(body).hexdigest()
    ingested = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    key = f"{bulk_file.prefix(SOURCE, ENTITY, root)}{version}__{ingested}.json"
    put_new(client, bucket, key, body, "application/json")
    receipt = {
        "schema_version": 2,
        "kind": "ceidg_landing",
        "source_id": SOURCE,
        "entity": ENTITY,
        "content": "snapshot",
        "area": "data",
        "source_kind": "ceidg_api_v3_counts_reduced_json",
        "version_token": version,
        "version_basis": "read started (the API gives no data date)",
        "ingested_at": ingested,
        "source_url": API + "firmy",
        "sha256": digest,
        "size_bytes": len(body),
        "object": {"bucket": bucket, "key": key},
        "replaces_sha256": held[-1]["sha256"] if held else None,
        "detail": counts,
        "code_sha": os.environ.get("GITHUB_SHA", ""),
    }
    put_new(
        client,
        bucket,
        key[: -len(".json")] + ".receipt.json",
        json.dumps(receipt, indent=2, sort_keys=True).encode(),
        "application/json",
    )
    return {**counts, "outcome": "landed", "key": key, "size_bytes": len(body)}


def run_verify(client, bucket: str, root: str, held: list[dict[str, Any]]) -> dict[str, Any]:
    present = set()
    for page in client.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix=bulk_file.prefix(SOURCE, ENTITY, root)
    ):
        present |= {o["Key"] for o in page.get("Contents", []) if not o["Key"].endswith(".receipt.json")}
    stored = archived(client, bucket, SOURCE) if any(r["object"]["key"] not in present for r in held) else {}
    problems = [
        r["object"]["key"]
        for r in held
        if r["object"]["key"] not in present
        and stored.get(r["sha256"], {}).get("key") != archive_key(SOURCE, r["sha256"], r["object"]["key"])
    ]
    return {"receipts": len(held), "missing_data": len(problems), "missing_sample": problems[:5]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("inspect", "load", "verify"), required=True)
    parser.add_argument("--budget-minutes", type=float, default=120)
    parser.add_argument("--landing-root", default="01_landing", help="Landing root (a zz_dev_ prefix in Dev trials)")
    args = parser.parse_args(argv)
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    held = landed(client, bucket, args.landing_root)
    summary: dict[str, Any] = {
        "mode": args.mode,
        "entity": ENTITY,
        "copies_held": len(held),
        "newest": held[-1]["version_token"] if held else None,
    }
    status = 0
    if args.mode == "verify":
        summary.update(run_verify(client, bucket, args.landing_root, held))
        status = 1 if summary["missing_data"] else 0
    elif args.mode == "load":
        deadline = time.monotonic() + (args.budget_minutes - MARGIN_MINUTES) * 60
        try:
            summary.update(land(client, bucket, args.landing_root, held, deadline))
        except (RuntimeError, requests.RequestException, KeyError, ValueError, TypeError) as exc:
            summary.update({"outcome": "failed", "error": str(exc)[:300]})
            status = 1
    print(json.dumps(summary, sort_keys=True, default=str, ensure_ascii=False))
    annotate("error" if status else "notice", f"{SOURCE} landing {args.mode}", summary)
    step_summary(f"## {SOURCE} · landing {args.mode}\n\n```json\n{json.dumps(summary, indent=2, default=str)}\n```\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
