"""Issuer report lists (KNF OAM: ESPI reports, CD-006; GPW report list: EBI reports, CD-007), shared code.

Both sources are public HTML lists of issuer reports, read politely (decision D40): list pages only, one request
at a time, PAUSE_SECONDS apart, the platform's identified User-Agent, bounded retries, never a report document or
an attachment. A refusal (4xx, robots.txt, bot protection) stops the day; it is never tried another way.

What is kept (O32, O33, personal data): per report the issuer name, the report type code (KNF: the form code that
starts the listed title, e.g. ``RB``, ``QSr``) or category and number (GPW), the date or time as listed, the
source's own report id, the link to the report's page and the ISIN where the list gives it. Titles are NOT kept:
they can name natural persons (board changes, MAR art. 19 notices). A page is reduced to these fields in memory;
the page HTML is never stored (the GPW page also carries prices).

Landing: one JSON document per source and day of the list (entity ``day_<YYYYMMDD>``), the day's reports sorted by
report id, written only when its SHA-256 differs from the newest landed copy of that day; a day without reports is
not landed. Layout, receipts and verification are those of the bulk_file pattern, so the shared Bronze loader, the
lineage check and the Archive read them unchanged.

Two ways to read, by what the list offers (Dev probes 43321077523 and 43326025983, 12 Nov 2026):
- KNF has a view by day of receipt with its own pager (20 reports a page, about 90 reports a day): ``extract_by_day``
  reads chosen days (``days_to_read``), one day at a time.
- GPW lists reports newest first behind the page's own "Show more" request (15 a page) and holds few EBI reports
  (15 rows covered 11 weeks): ``extract_newest_first`` reads from the top down to the first day it needs.
History: from 1 January of the previous year (``backfill_days``); the first runs fill it newest first.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import json
import os
import re
import time
from typing import Any
from zoneinfo import ZoneInfo

import pyarrow as pa

from ingestion.common import bulk_bronze
from ingestion.common.report import annotate, step_summary
from ingestion.common.report_files import FIELDS, Layout, Reader, Refused, document
from ingestion.common.report_files import GPW_PAGE as GPW_PAGE
from ingestion.common.report_files import read_gpw_since as read_gpw_since
from ingestion.common.report_files import read_knf_day as read_knf_day
from ingestion.to_landing.patterns import bulk_file

WARSAW = ZoneInfo("Europe/Warsaw")

REREAD_DAYS = 8  # days before today every run reads again: a weekly run (O46) plus one day of margin

STOP_AFTER_FAILED_DAYS = 3  # gap or backfill days in a row that fail after their retries: the host is in trouble


def backfill_days(today: date) -> int:
    """Days back to 1 January of the previous year: the history the first runs read (current and previous year)."""
    return (today - date(today.year - 1, 1, 1)).days


# --- days, Landing, Bronze ---------------------------------------------------------------------------------------


def entity(day: date) -> str:
    return f"day_{day:%Y%m%d}"


def landed_days(client: Any, bucket: str, source: str, landing_root: str = "01_landing") -> list[date]:
    """Days with a landed copy, from the entity folders of the source (one listing, no receipt is read)."""
    found = set()
    base = f"{landing_root}/{source}/snapshot/data/"
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=base, Delimiter="/"):
        for item in page.get("CommonPrefixes", []):
            name = item["Prefix"].rstrip("/").rsplit("/", 1)[-1]
            if re.fullmatch(r"day_\d{8}", name):
                found.add(datetime.strptime(name[4:], "%Y%m%d").date())
    return sorted(found)


def landed_specs(source: str, landing_root: str = "01_landing") -> list[dict[str, str]]:
    """Every day entity with a landed copy, for verify and the Bronze load."""
    from ingestion.common.r2 import req, s3

    days = landed_days(s3(), req("STORAGE_LANDING_BUCKET_NAME"), source, landing_root)
    return [{"entity": entity(day)} for day in days]


def days_to_read(today: date, held: list[date], reread: int, backfill: int) -> list[tuple[date, str]]:
    """The days of one run, in reading order, each with why it is read:
    ``window``    today and the ``reread`` days before it, oldest first: read on every run;
    ``gap``       every day between the oldest landed day and the window without a copy, oldest first: a day
                  a past run failed on, weekends included (a weekly run's window day that failed falls out of the
                  next window); a day without reports is asked again on every run, one request each (about one
                  day in eleven in the Dev trial, so about 60 requests, 6 minutes, a run for two years held);
    ``backfill``  every day from ``backfill`` days before today up to the oldest landed day (or the window),
                  newest first, so an interrupted backfill continues where it stopped."""
    window_start, floor = today - timedelta(days=reread), today - timedelta(days=backfill)
    have = set(held)
    oldest = min([d for d in held if d >= floor], default=window_start)
    oldest = min(oldest, window_start)
    plan = [(today - timedelta(days=n), "window") for n in range(reread, -1, -1)]
    day = oldest + timedelta(days=1)
    while day < window_start:
        if day not in have:
            plan.append((day, "gap"))
        day += timedelta(days=1)
    day = oldest - timedelta(days=1) if oldest in have else oldest
    while day >= floor:
        if day < window_start and day not in have:
            plan.append((day, "backfill"))
        day -= timedelta(days=1)
    return plan


def land_day(
    client: Any, bucket: str, source: str, day: date, body: bytes, url: str, landing_root: str, detail: dict[str, Any]
) -> dict[str, Any]:
    """Write the day's document and its receipt unless the newest landed copy of the day has the same SHA-256."""
    folder = bulk_file.prefix(source, entity(day), landing_root)
    held = bulk_file.landed(client, bucket, folder)
    digest = sha256(body).hexdigest()
    if held and held[-1]["sha256"] == digest:
        return {"day": day.isoformat(), "outcome": "unchanged", "rows": detail["rows"]}
    ingested = bulk_file.stamp(datetime.now(UTC))
    key = f"{folder}{ingested}__{ingested}.json"
    client.put_object(
        Bucket=bucket, Key=key, Body=body, ContentType=bulk_file.CONTENT_TYPES["json"], Metadata={"sha256": digest}
    )
    head = client.head_object(Bucket=bucket, Key=key)
    if head["ContentLength"] != len(body) or (head.get("Metadata") or {}).get("sha256") != digest:
        raise RuntimeError(f"Landing write could not be verified: {key}")
    receipt = {
        "schema_version": 3,
        "kind": f"{source}_landing",
        "source_id": source,
        "entity": entity(day),
        "content": "snapshot",
        "area": "data",
        "version_token": ingested,
        "version_basis": "download time",
        "ingested_at": ingested,
        "source_url": url,
        "final_url": url,
        "sha256": digest,
        "size_bytes": len(body),
        "object": {"bucket": bucket, "key": key},
        "replaces_sha256": held[-1]["sha256"] if held else None,
        "code_sha": os.environ.get("GITHUB_SHA", ""),
        "detail": {"pattern": "report_list", "format": "json", "reduced": "report_list", **detail},
    }
    client.put_object(
        Bucket=bucket,
        Key=key.rsplit(".", 1)[0] + ".receipt.json",
        ContentType="application/json",
        Body=json.dumps(receipt, indent=2, sort_keys=True).encode(),
    )
    return {"day": day.isoformat(), "outcome": "landed_new" if not held else "landed_changed", "rows": detail["rows"]}


def finish(
    source: str,
    started: float,
    reader: Reader,
    done: list[dict],
    failed: list[dict],
    extra: dict,
    skipped: list[dict] | None = None,
) -> int:
    """The run's summary (annotation, job summary, log line with every day) and exit code: 1 when ``failed`` holds
    a day, else 0; ``skipped`` days (read again by the next run) make the annotation a warning, not a failure."""
    skipped = skipped or []
    outcomes: dict[str, int] = {}
    for item in done:
        outcomes[item["outcome"]] = outcomes.get(item["outcome"], 0) + 1
    read = [item["day"] for item in done]
    summary = {
        "source": source,
        **extra,
        "days_read": len(done),
        "first_day": min(read, default=None),
        "last_day": max(read, default=None),
        "outcomes": outcomes,
        "rows_landed": sum(item["rows"] for item in done if item["outcome"].startswith("landed")),
        "requests": reader.requests,
        "seconds": round(time.monotonic() - started),
        "failed": failed[:10],
    }
    if skipped:
        summary["skipped_for_next_run"] = skipped[:10]
    print(json.dumps({**summary, "days": done}, sort_keys=True), flush=True)
    annotate("error" if failed else "warning" if skipped else "notice", f"{source} landing load", summary)
    step_summary(f"## {source} · landing extract\n\n```json\n{json.dumps(summary, indent=2)}\n```\n")
    return 1 if failed else 0


def extract_by_day(
    source: str,
    read_day: Any,
    budget_minutes: float = 30.0,
    landing_root: str = "01_landing",
    today: date | None = None,
    reread: int = REREAD_DAYS,
    backfill: int | None = None,
) -> int:
    """landing.extract of a list with a view by day: read the days of ``days_to_read`` with
    ``read_day(reader, day)`` → (listed, rows, url) and land each day that has reports. A window day that fails
    is reported and the run ends with 1 after the other window days were read. A refusal (4xx) or a page the
    parser does not know stops the run there with 1. A gap or backfill day that still fails after its retries
    (5xx, timeout, rows that do not add up) is skipped with a warning and the run goes on: nothing was written
    for it, so the next run reads it again as a gap day (#3600). A failed or unverified Landing write is never
    skipped: it stops the run with 1 as before. ``STOP_AFTER_FAILED_DAYS`` skippable days in a row
    stop the run with 1 (the host is in trouble; the next run continues). The time budget stops the backfill
    early, never the window."""
    from ingestion.common.r2 import req, s3

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    today = today or datetime.now(WARSAW).date()
    backfill = backfill_days(today) if backfill is None else backfill
    reader, started = Reader(), time.monotonic()
    plan = days_to_read(today, landed_days(client, bucket, source, landing_root), reread, backfill)
    done, failed, skipped, left, in_a_row = [], [], [], 0, 0
    for n, (day, why) in enumerate(plan):
        if why != "window" and time.monotonic() - started > budget_minutes * 60:
            left = len(plan) - n
            break
        stage = "read"  # only a failed read may be skipped; a failed or unverified Landing write always stops
        try:
            listed, rows, url = read_day(reader, day)
            stage, in_a_row = "land", 0
            if not rows:
                done.append({"day": day.isoformat(), "outcome": "no reports", "rows": 0, "why": why})
                continue
            body = document(source, day, listed, rows)
            detail = {"rows": len(rows), "listed": listed}
            done.append({**land_day(client, bucket, source, day, body, url, landing_root, detail), "why": why})
        except (Refused, Layout, RuntimeError) as exc:
            item = {"day": day.isoformat(), "why": why, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            if why == "window" or stage != "read" or isinstance(exc, (Refused, Layout)):
                failed.append(item)
                if why != "window" or isinstance(exc, Refused):
                    left = len(plan) - n - 1
                    break
                continue
            in_a_row += 1
            if in_a_row < STOP_AFTER_FAILED_DAYS:
                skipped.append(item)
                continue
            failed.append({**item, "stop": f"{in_a_row} gap or backfill days in a row failed"})
            left = len(plan) - n - 1
            break
    extra = {"today": today.isoformat(), "days_planned": len(plan), "days_left_for_next_run": left}
    return finish(source, started, reader, done, failed, extra, skipped)


def extract_newest_first(
    source: str,
    read_since: Any,
    url: str,
    landing_root: str = "01_landing",
    today: date | None = None,
    reread: int = REREAD_DAYS,
    backfill: int | None = None,
) -> int:
    """landing.extract of a list that is only newest first: one pass from the top with
    ``read_since(reader, floor)`` → (rows by day, first day read in full, rows dropped), then each day with
    reports is landed. The pass goes back to the newest landed day or ``reread`` days, whichever is older (so a
    missed run leaves no hole), and ``backfill`` days when nothing is landed yet. Nothing is landed when the
    pass fails."""
    from ingestion.common.r2 import req, s3

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    today = today or datetime.now(WARSAW).date()
    backfill = backfill_days(today) if backfill is None else backfill
    held = landed_days(client, bucket, source, landing_root)
    floor = min(today - timedelta(days=reread), max(held)) if held else today - timedelta(days=backfill)
    reader, started = Reader(), time.monotonic()
    done, failed, extra = [], [], {"today": today.isoformat(), "read_from": floor.isoformat()}
    try:
        by_day, covered, other = read_since(reader, floor)
        extra.update({"complete_from": covered.isoformat(), "rows_of_other_systems_dropped": other})
        for day in sorted(by_day):
            detail = {"rows": len(by_day[day]), "listed": None}
            body = document(source, day, None, by_day[day])
            done.append(land_day(client, bucket, source, day, body, url, landing_root, detail))
    except (Refused, Layout, RuntimeError) as exc:
        failed.append({"day": None, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
    return finish(source, started, reader, done, failed, extra)


def inspect(source: str, read_today: Any, landing_root: str = "01_landing", today: date | None = None) -> int:
    """landing.inspect: today's list against Landing, without writing. ``read_today(reader, today)`` → (listed,
    rows) is the only reading (KNF: today's pages; GPW: the first page); the other days are counted from the
    Landing folders."""
    from ingestion.common.r2 import req, s3

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    today = today or datetime.now(WARSAW).date()
    held = landed_days(client, bucket, source, landing_root)
    status = 0
    try:
        listed, rows = read_today(Reader(), today)
        copies = bulk_file.landed(client, bucket, bulk_file.prefix(source, entity(today), landing_root))
        if not rows:
            state = "no reports listed today"
        elif not copies:
            state = "missing"
        else:
            same = copies[-1]["sha256"] == sha256(document(source, today, listed, rows)).hexdigest()
            state = "current" if same else "stale"
    except (Refused, Layout, RuntimeError) as exc:
        status, state = 1, f"unreachable: {type(exc).__name__}: {str(exc)[:200]}"
    window = [today - timedelta(days=n) for n in range(REREAD_DAYS, -1, -1)]
    summary = {
        "source": source,
        "today": today.isoformat(),
        "today_state": state,
        "landed_days": len(held),
        "oldest_landed": min(held).isoformat() if held else None,
        "newest_landed": max(held).isoformat() if held else None,
        "window_days_without_copy": [d.isoformat() for d in window if d not in held],
    }
    print(json.dumps(summary, sort_keys=True))
    annotate("notice" if status == 0 else "error", f"{source} landing inspect", summary)
    return status


def verify(source: str, landing_root: str = "01_landing") -> int:
    """landing.verify: every receipt has its file in Landing or the Archive (bulk_file pattern)."""
    return bulk_file.main(source, "verify", landing_root=landing_root, specs=landed_specs(source, landing_root))


def columns(source: str) -> list[tuple[str, str]]:
    """Bronze columns: the entity (day), the listed fields as text, the number the list stated, provenance."""
    return [
        ("entity", "VARCHAR"),
        *[(field, "VARCHAR") for field in FIELDS[source]],
        ("listed", "BIGINT"),
        *bulk_bronze.PROVENANCE,
        ("source_row_number", "BIGINT"),
    ]


def decode(source: str, body: bytes, receipt: dict[str, Any]) -> pa.Table:
    """One Bronze row per report of a landed day document; a document of another shape is rejected."""
    doc = json.loads(body)
    fields = FIELDS[source]
    day = entity(date.fromisoformat(doc["day"]))
    if doc.get("source") != source or doc.get("fields") != fields or day != receipt["entity"]:
        raise ValueError(f"not a {source} day document of {receipt['entity']}")
    if not doc.get("rows"):
        raise ValueError("day document without reports")
    base = bulk_bronze.provenance(receipt)
    rows = []
    for n, row in enumerate(doc["rows"], start=1):
        if sorted(row) != sorted(fields) or not row["report_id"]:
            raise ValueError(f"row {n}: fields {sorted(row)} or an empty report id")
        rows.append({**base, **row, "listed": doc.get("listed"), "source_row_number": n})
    return pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(columns(source)))


def bronze_load(source: str, table: str, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """bronze.load: the newest landed copy of every day → ``bronze.<table>`` (shared loader, one file per copy)."""
    return bulk_bronze.load(
        source,
        (namespace, table),
        (namespace, f"{source}_rejected_files"),
        columns(source),
        lambda body, receipt: decode(source, body, receipt),
        "reports",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        specs=landed_specs(source, landing_root),
    )
