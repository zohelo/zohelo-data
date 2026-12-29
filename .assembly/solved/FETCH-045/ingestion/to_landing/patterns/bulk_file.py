"""bulk_file pattern: sources whose entities are complete files at fixed URLs.

Declared in ``ingestion/sources/<source>.yaml`` (docs/landing.md, "Common ingestion
framework")::

    extraction:
      kind: bulk_file
      bulk_file:
        files:
          - entity: WDI_CSV
            url: https://databank.worldbank.org/data/download/WDI_CSV.zip
            format: zip              # zip | gzip | 7z | json (must parse) | pdf (must start %PDF-) | raw
            version: last_modified   # last_modified (fallback: download time) | ingested
            url_date: Europe/Warsaw  # optional: {date} in url = today (YYYYMMDD) in this zone
            reduce: news_feed        # optional: land only the allowed part of the file (news: headline items;
                                     # another kind: ingestion/to_landing/<kind>/ reduce_landing)
          - entity: treasury_debt_series   # a file whose URL changes per release
            url_from:                # instead of url: find the link on a stable page
              page: https://www.gov.pl/web/finanse/szeregiczasowe
              pattern: /attachment/  # re.search on each <a href>, made absolute against the page
              pick: first            # first (default) | last matching link, in page order
          - entity: budget_execution       # one file per year, each on its own page
            years: {from: 2018, open: 2}  # entities budget_execution_2018 … _<current year, Warsaw>; {year} in
            url_from:                # url / url_from.page is that year; the current year's file is optional
              page: https://www.gov.pl/web/finanse/sprawozdania-miesieczne-{year}
              pattern: /attachment/

          - entity: policy_rates           # a file the owner uploads (host refuses runners; D43,
            manual: "stopy_*.xlsx"       # patterns/manual_drop.py): drop folder 01_landing/<source>/manual/<date>/
            format: raw              # an xlsx lands as published (raw), like any URL xlsx

Each file lands as ``01_landing/<source>/snapshot/data/<entity>/<version>__<ingested>.<ext>``
with a receipt, only when its SHA-256 differs from the newest landed copy. The download
streams to disk, is checked by format, uploaded and verified by size and SHA-256; network
errors and 5xx/408/429 are retried, other 4xx fail at once. Modes: inspect (Landing vs the
server's Last-Modified; an unreachable URL is an error), load, verify (every receipt has
its file in Landing or the Archive).
"""

from __future__ import annotations

from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import time
from typing import Any
import zipfile

import requests
import yaml

from ingestion.common.r2 import archive_key, archived, req, s3
from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.patterns import changed_since, lines, manual_drop, persons, seen
from ingestion.to_landing.patterns.file_check import PermanentError, check_format, reduce_file
from ingestion.to_landing.patterns.file_list import CONTENT_TYPES as CONTENT_TYPES
from ingestion.to_landing.patterns.file_list import (
    EXTENSIONS,
    landed,
    links_matching,
    prefix,
    put_landed,
    reduce_held,
    server_version,
    stamp,
    url_of,
)
from ingestion.to_landing.patterns.file_list import newest as newest

ROOT = Path(__file__).resolve().parents[3]

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"

RETRIES = 4

RETRY_STATUSES = {408, 429}  # client errors worth retrying; other 4xx fail at once


def declaration(source: str, today: datetime | None = None) -> list[dict[str, Any]]:
    """The declared files of a bulk_file source; a file with ``years`` is one entity per year (expand_years)."""
    config = yaml.safe_load((ROOT / "ingestion" / "sources" / f"{source}.yaml").read_text())
    extraction = config.get("extraction") or {}
    if extraction.get("kind") != "bulk_file":
        raise ValueError(f"{source}: extraction.kind is not bulk_file")
    return [s for spec in extraction["bulk_file"]["files"] for s in expand_years(spec, today)]


def expand_years(spec: dict[str, Any], today: datetime | None = None) -> list[dict[str, Any]]:
    """A file declared with ``years: {from: <year>}`` as one spec per year up to the current year (Warsaw):
    entity ``<entity>_<year>``, ``{year}`` replaced in url and url_from.page. The current year's spec is
    ``optional`` (in January its page may not exist or list a file yet): load and inspect skip it with a
    notice instead of failing. With ``years: {from: <year>, open: <n>}`` only the newest n years are downloaded
    again once landed; an older year is ``closed`` and load skips it while Landing holds a copy (its file no
    longer changes; a missing copy is still downloaded). Other specs are returned unchanged."""
    if "years" not in spec:
        return [spec]
    from zoneinfo import ZoneInfo

    current = (today or datetime.now(UTC)).astimezone(ZoneInfo("Europe/Warsaw")).year
    base = {k: v for k, v in spec.items() if k != "years"}
    out = []
    open_years = int(spec["years"].get("open", 0))
    for year in range(int(spec["years"]["from"]), current + 1):
        one = {**base, "entity": f"{spec['entity']}_{year}", "year": year, "optional": year == current}
        if open_years and year <= current - open_years:
            one["closed"] = True
        if "url" in base:
            one["url"] = base["url"].replace("{year}", str(year))
        if "url_from" in base:
            one["url_from"] = {**base["url_from"], "page": base["url_from"]["page"].replace("{year}", str(year))}
        out.append(one)
    return out


def single_entity(source: str) -> str:
    """The entity of a bulk_file source that declares exactly one file (its Bronze loader reads that one)."""
    entities = [spec["entity"] for spec in declaration(source)]
    if len(entities) != 1:
        raise ValueError(f"{source}: expected exactly one declared file, found {entities}")
    return entities[0]


def no_file_message(page: str, response: requests.Response, first: bool) -> str:
    """The line a failed run prints; a run that holds no copy of the file yet says so first."""
    message = seen.failure(page, response.status_code, response.text)
    return message.replace("failed: ", "failed: first run, nothing found: ", 1) if first else message


def page_links(spec: dict[str, Any], first: bool = False) -> list[str]:
    """Every link on ``url_from.page`` matching ``url_from.pattern``, with retries like download(); ``first``
    marks a run that holds no copy of the file yet."""
    page, pattern = spec["url_from"]["page"], spec["url_from"]["pattern"]
    for attempt in range(RETRIES):
        try:
            response = requests.get(page, headers={"User-Agent": USER_AGENT}, timeout=30, allow_redirects=True)
            if 400 <= response.status_code < 500 and response.status_code not in RETRY_STATUSES:
                raise PermanentError(f"page {response.status_code}: {page}")
            if response.status_code != 200:
                raise RuntimeError(f"page {response.status_code}")
            links = links_matching(response.text, response.url, pattern)
            if not links:
                message = no_file_message(page, response, first)
                print(message, flush=True)
                raise PermanentError(message)
            return links
        except PermanentError:
            raise
        except (requests.RequestException, RuntimeError) as exc:
            if attempt == RETRIES - 1:
                raise
            print(json.dumps({"status": "retry", "url": page, "error": str(exc)[:200]}), flush=True)
            time.sleep(60 * (attempt + 1))
    raise RuntimeError("unreachable")


def resolve_url(spec: dict[str, Any], links: list[str] | None = None, first: bool = False) -> str:
    """The file's URL: from ``url_from`` (the first or last matching link on a stable page), else url_of(spec)."""
    if not spec.get("url_from"):
        return url_of(spec)
    links = page_links(spec, first) if links is None else links
    if not links:
        raise PermanentError(f"no link matches {spec['url_from']['pattern']!r} on {spec['url_from']['page']}")
    return links[-1] if spec["url_from"].get("pick", "first") == "last" else links[0]


def download(
    url: str,
    path: Path,
    fmt: str,
    retries: int = RETRIES,
    read_timeout: int = 300,
    wait: int = 60,
    user_agent: str = USER_AGENT,
) -> tuple[str, int, dict[str, str], str, dict[str, Any]]:
    """Stream to disk and check the format, with retries; returns (sha256, size, headers, URL, detail).

    A spec may shorten ``retries``, ``read_timeout`` and ``wait`` (seconds, times the attempt number) for an API
    that answers small files fast or refuses for long stretches (GDELT), and set ``user_agent`` where a provider's
    policy asks for a specific contact (Wikidata: the project website)."""
    for attempt in range(retries):
        digest, size = sha256(), 0
        try:
            with requests.get(
                url,
                headers={"User-Agent": user_agent, "Accept-Encoding": "identity"},  # exact bytes, true length
                stream=True,
                timeout=(30, read_timeout),
                allow_redirects=True,
            ) as response:
                if 400 <= response.status_code < 500 and response.status_code not in RETRY_STATUSES:
                    raise PermanentError(f"download {response.status_code}: {url}")
                if response.status_code != 200:
                    raise RuntimeError(f"download {response.status_code}")
                with path.open("wb") as handle:
                    for block in response.iter_content(8 << 20):
                        handle.write(block)
                        digest.update(block)
                        size += len(block)
                expected = int(response.headers.get("Content-Length") or 0)
                if expected and size != expected:
                    raise RuntimeError(f"download truncated: {size} of {expected} bytes")
                detail = check_format(path, fmt)  # a corrupt file is downloaded again
                return digest.hexdigest(), size, dict(response.headers), response.url, detail
        except PermanentError:
            raise
        except (
            requests.RequestException,  # includes mid-stream drops (ChunkedEncodingError)
            RuntimeError,
            zipfile.BadZipFile,
            gzip.BadGzipFile,
            EOFError,
        ) as exc:
            if attempt == retries - 1:
                raise
            print(json.dumps({"status": "retry", "url": url, "error": str(exc)[:200]}), flush=True)
            time.sleep(wait * (attempt + 1))
    raise RuntimeError("unreachable")


PROBES = {"head", "get"}  # a file's `probe:` (default head); the configuration check rejects other values


def probe(url: str, method: str = "head") -> tuple[requests.Response | None, str]:
    """HEAD the URL (GET headers only when HEAD is refused), with retries; returns (response, status or error).
    ``method="get"`` (a file's ``probe: get``) skips HEAD for servers that answer it wrongly (UNdata and the UIS
    Data API 404, zus.pl drops the connection; #2546): a streamed GET whose body is never read."""
    response, http = None, ""
    for attempt in range(3):
        try:
            if method == "get":
                response = requests.get(
                    url, headers={"User-Agent": USER_AGENT}, allow_redirects=True, timeout=60, stream=True
                )
                response.close()  # headers only; the body is not read
            else:
                response = requests.head(
                    url,
                    headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
                    allow_redirects=True,
                    timeout=60,
                )
            if method != "get" and response.status_code in (403, 405, 501):  # some servers refuse HEAD but serve GET
                response = requests.get(
                    url, headers={"User-Agent": USER_AGENT}, allow_redirects=True, timeout=60, stream=True
                )
                response.close()  # headers only; the body is not read
            http = str(response.status_code)
        except requests.RequestException as exc:
            response, http = None, type(exc).__name__
        permanent = response is not None and 400 <= response.status_code < 500
        if http == "200" or (permanent and response.status_code not in RETRY_STATUSES):
            break
        if attempt < 2:
            time.sleep(10 * (attempt + 1))
    return response, http


def without_persons(source: str, spec: dict[str, Any], path: Path, url: str) -> tuple[str, int]:
    """Rewrite the downloaded file without its fields about persons (persons.ready); returns its (sha256, size)."""
    fmt = spec.get("format", "raw")
    extension = Path(url.split("?", 1)[0]).suffix if fmt == "raw" else f".{EXTENSIONS[fmt]}"
    body = persons.ready(source, path.read_bytes(), extension, spec["entity"])
    path.write_bytes(body)
    return sha256(body).hexdigest(), len(body)


def load_file(client: Any, bucket: str, source: str, spec: dict[str, Any], landing_root: str) -> dict[str, Any]:
    """Download one declared file and land it with a receipt unless its bytes are unchanged."""
    fmt = spec.get("format", "raw")
    folder = prefix(source, spec["entity"], landing_root)
    held = landed(client, bucket, folder)
    url = resolve_url(spec, first=not held)
    if changed_since.unchanged(url, held):
        return {"entity": spec["entity"], "outcome": "checked, nothing new"}
    with tempfile.TemporaryDirectory(prefix=f"zohelo-{source}-") as temporary:
        path = Path(temporary) / f"file.{EXTENSIONS[fmt]}"
        started = time.monotonic()
        limits = {k: spec[k] for k in ("retries", "read_timeout", "wait", "user_agent") if k in spec}
        digest, size, headers, final_url, detail = download(url, path, fmt, **limits)
        digest, size = without_persons(source, spec, path, url)
        if spec.get("reduce"):
            lines.start()
            digest, size = reduce_file(path, spec["reduce"])
            detail = {**detail, "reduced": spec["reduce"], **lines.receipt()}
        seconds = round(time.monotonic() - started)
        if held and held[-1]["sha256"] == digest:
            return {"entity": spec["entity"], "outcome": "unchanged", "sha256": digest, "download_seconds": seconds}
        ingested = stamp(datetime.now(UTC))
        basis = spec.get("version", "last_modified")
        version = (server_version(headers) if basis == "last_modified" else None) or ingested
        detail = {
            **detail,
            "http": {
                "last_modified": headers.get("Last-Modified"),
                "etag": headers.get("ETag"),
                "content_type": headers.get("Content-Type"),
            },
        }
        put_landed(
            client,
            bucket,
            source,
            spec,
            path,
            held,
            {"sha256": digest, "size_bytes": size, "version_token": version, "ingested_at": ingested},
            {
                "version_basis": "Last-Modified" if version != ingested else "download time",
                "source_url": url,
                "final_url": final_url,
            },
            {"pattern": "bulk_file", **detail},
            landing_root,
        )
    return {
        "entity": spec["entity"],
        "outcome": "landed_new" if not held else "landed_changed",
        "sha256": digest,
        "size_mb": round(size / 1e6, 1),
        "version": version,
        "download_seconds": seconds,
    }


def announce_stored(mode: str, results: list[dict[str, Any]]) -> None:
    """Print how many files of a load were stored with a receipt, on one line."""
    if mode != "load":
        return
    stored = sum(1 for r in results if r.get("outcome") in ("landed_new", "landed_changed"))
    print(f"{stored} {'file' if stored == 1 else 'files'} stored with receipt", flush=True)


def main(
    source: str,
    mode: str,
    landing_root: str = "01_landing",
    specs: list[dict[str, Any]] | None = None,
    pause_seconds: float = 0.0,
    missing_ok: bool = False,
) -> int:
    """Run one mode for every declared file of a bulk_file source; exit 1 on missing data.

    ``specs`` replaces the declared files (sources whose files are built from a seed, to_landing/<source>/);
    ``pause_seconds`` waits between downloads (a source's published rate limit); with ``missing_ok`` a file
    the server refuses with a 4xx (e.g. a renamed Wikipedia article) is reported as a warning, not a failure.
    """
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    results, status, missing = [], 0, []
    specs = declaration(source) if specs is None else specs
    manual = any(spec.get("manual") for spec in specs)
    stored = archived(client, bucket, source) if mode == "verify" or (manual and mode == "load") else {}
    drops = manual_drop.listing(client, bucket, source, landing_root) if manual else {"drops": [], "stray": []}
    for n, spec in enumerate(specs):
        folder = prefix(source, spec["entity"], landing_root)
        if mode == "load":
            if spec.get("reduce"):
                rewritten = reduce_held(client, bucket, source, spec, landing_root)
                if rewritten:
                    print(json.dumps({"entity": spec["entity"], "reduced_held_copies": rewritten}), flush=True)
            if spec.get("manual"):  # the owner's upload (D43): no request to the host
                results += manual_drop.load(client, bucket, source, spec, drops["drops"], stored, landing_root)
                continue
            if spec.get("closed") and landed(client, bucket, folder):
                results.append({"entity": spec["entity"], "outcome": "closed year, held"})
                continue
            if n and pause_seconds:
                time.sleep(pause_seconds)
            try:
                results.append(load_file(client, bucket, source, spec, landing_root))
            except PermanentError as exc:
                if spec.get("optional"):
                    results.append({"entity": spec["entity"], "outcome": "not published yet", "error": str(exc)[:200]})
                    continue
                if not missing_ok:
                    raise
                missing.append({"entity": spec["entity"], "error": str(exc)[:200]})
            continue
        held = landed(client, bucket, folder)
        row: dict[str, Any] = {
            "entity": spec["entity"],
            "landed_versions": len(held),
            "newest": held[-1]["version_token"] if held else None,
        }
        if mode == "inspect" and spec.get("manual"):
            row.update(manual_drop.inspect(client, bucket, source, spec, drops["drops"], landing_root))
            results.append(row)
            continue
        if mode == "inspect":
            try:
                links = page_links(spec) if spec.get("url_from") else None
                url = resolve_url(spec, links)
            except (PermanentError, requests.RequestException, RuntimeError) as exc:
                row.update({"state": "unreachable", "http": str(exc)[:200]})
                if spec.get("optional") and isinstance(exc, PermanentError):
                    row["state"] = "not published yet"  # the current year of a per-year file (expand_years)
                else:
                    status = 1
                results.append(row)
                continue
            if links is not None:
                row["page_links"] = links[:10]  # every match (first 10), to choose url_from.pick
            row["url"] = url
            head, http = probe(url, spec.get("probe", "head"))
            row["server_version"] = (server_version(dict(head.headers)) if head is not None else None) or "unknown"
            if http != "200":  # a moved or blocked URL is an error, not a missing validator
                row.update({"state": "unreachable", "http": http})
                status = 1
            elif not held:
                row["state"] = "missing"
            elif row["server_version"] == "unknown":  # no validator: load compares the SHA-256
                row["state"] = "unknown"
            else:
                row["state"] = "stale" if row["server_version"] > held[-1]["version_token"] else "current"
        else:
            present = set()
            for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=folder):
                present |= {o["Key"] for o in page.get("Contents", []) if not o["Key"].endswith(".receipt.json")}
            missing = [
                r["object"]["key"]
                for r in held
                if r["object"]["key"] not in present
                and stored.get(r["sha256"], {}).get("key") != archive_key(source, r["sha256"], r["object"]["key"])
            ]
            row.update({"missing_data": len(missing), "missing_sample": missing[:5]})
            status = max(status, 1 if missing else 0)
        results.append(row)
    announce_stored(mode, results)
    if missing:
        annotate("warning", f"{source} landing {mode}: files refused", {"missing": missing})
    left = manual_drop.unmatched(drops["drops"], specs) + drops["stray"]
    if left:  # never deleted or guessed: the owner moves or renames them
        annotate("warning", f"{source} landing {mode}: drop files no declared file takes", {"keys": left[:20]})
    summary = {"source": source, "mode": mode, "files": results}
    print(json.dumps(summary, sort_keys=True))
    annotate("notice" if status == 0 else "error", f"{source} landing {mode}", summary)
    step_summary(f"## {source} · landing {mode}\n\n```json\n{json.dumps(summary, indent=2)}\n```\n")
    return status
