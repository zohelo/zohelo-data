"""Shared R2 access for ingestion: S3 client, R2 SQL queries and Landing listings."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import PurePosixPath
import random
import re
import threading
import time
from typing import Any

import boto3
from botocore.config import Config
import requests

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
CONTENT_ADDRESSED_RE = re.compile(r"^(raw|response)-([0-9a-f]{64})\.bin$")
SNAPSHOT = "snapshot/"
MANUAL = "manual/"  # owner drops waiting to be landed (D43, patterns/manual_drop.py): not Landing copies
RESUMES = 20  # ranged re-reads of one broken object stream
# Landing folders of retired pipelines kept by the owner (21 Oct 2026): not this layout, never moved.
KEPT_OLD_FOLDERS = {
    "gus_dbw": ("native/", "_control/"),
    "opendata_org": ("ODO_SENZING_20260305.zip", "landing-snapshot.json"),  # Drive-era copy (Sept 2026)
}


def req(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"missing environment variable: {name}")
    return value


# ----------------------------------------------------------------------------- throttling
# R2 refuses requests while many jobs use one bucket: HTTP 429 "Too Many Requests", and 503 with
# ServiceUnavailable or SlowDown ("Reduce your rate of simultaneous reads on the same object").
# botocore's standard mode does not retry 429 at all, and stops retrying 503 once its retry quota
# is spent (about 100 retries per client, whatever max_attempts says), so one busy evening failed
# production jobs (#2985). Every storage client is made by storage_client() and shares THROTTLE.
THROTTLE_STATUSES = (429, 503)
THROTTLE_CODES = frozenset({"SlowDown", "ServiceUnavailable", "TooManyRequests", "RequestLimitExceeded"})
THROTTLE_ATTEMPTS = 10  # requests sent for one call at most: waits of 2, 4, ... 60 s, about 5 minutes
THROTTLE_BASE_SECONDS = 2.0
THROTTLE_CAP_SECONDS = 60.0
THROTTLE_BUDGET_SECONDS = 900.0  # time one process spends waiting; the shortest job timeout is 60 minutes


def throttle_code(response) -> str | None:
    """The error code of a throttle answer in botocore's (http response, parsed) pair, else None."""
    if not response:
        return None
    http, parsed = response
    error = (parsed or {}).get("Error") or {}
    code, status = str(error.get("Code") or ""), getattr(http, "status_code", None)
    if status in THROTTLE_STATUSES or code in THROTTLE_CODES or "Reduce your" in str(error.get("Message") or ""):
        return code or str(status)
    return None


class Throttle:
    """Bounded retries with exponential backoff and jitter for throttled storage requests.

    A handler of botocore's ``needs-retry`` event: it sees every attempt of every operation of a
    client (object reads and writes, listings, deletes, each part of a multipart transfer) and
    answers with the seconds to wait before the same request is sent again, or None to let the
    error through. A throttled request was refused, not applied, so sending it again writes the
    same bytes to the same key once. One call is sent at most ``attempts`` times; one process
    waits at most ``budget`` seconds in total (time during which at least one thread waits), after
    which a throttled call fails at once. Counts are kept for the activity annotation.
    """

    def __init__(
        self,
        attempts: int = THROTTLE_ATTEMPTS,
        base: float = THROTTLE_BASE_SECONDS,
        cap: float = THROTTLE_CAP_SECONDS,
        budget: float = THROTTLE_BUDGET_SECONDS,
        clock=time.monotonic,
        jitter=random.random,
    ) -> None:
        self.attempts, self.base, self.cap, self.budget = attempts, base, cap, budget
        self._clock, self._jitter, self._lock = clock, jitter, threading.Lock()
        self._waiting_until = 0.0
        self.waited = 0.0
        self.retries: dict[str, int] = {}
        self.gave_up: dict[str, int] = {}

    def __call__(self, response=None, attempts: int = 0, operation=None, **_) -> float | None:
        code = throttle_code(response)
        if code is None:
            return None  # not a throttle answer: botocore's own handler decides
        label = f"{getattr(operation, 'name', 'request')} {code}"
        delay = min(self.cap, self.base * 2 ** max(0, attempts - 1)) * (0.5 + self._jitter() / 2)
        asked = str(getattr(response[0], "headers", {}).get("Retry-After") or "")
        if asked.isdigit():
            delay = max(delay, min(self.cap, float(asked)))
        with self._lock:
            now = self._clock()
            added = max(0.0, now + delay - max(now, self._waiting_until))
            reason = "attempts" if attempts >= self.attempts else "budget" if self.waited + added > self.budget else ""
            if reason:
                self.gave_up[f"{label} ({reason})"] = self.gave_up.get(f"{label} ({reason})", 0) + 1
                return None
            self.waited += added
            self._waiting_until = max(self._waiting_until, now + delay)
            self.retries[label] = self.retries.get(label, 0) + 1
        return delay

    def report(self) -> dict[str, Any]:
        """Retries so far by operation and code; empty when nothing was throttled."""
        with self._lock:
            if not self.retries and not self.gave_up:
                return {}
            return {
                "retries": sum(self.retries.values()),
                "waited_seconds": round(self.waited, 1),
                "by_operation": dict(sorted(self.retries.items())),
                "gave_up": dict(sorted(self.gave_up.items())),
                "limits": {"attempts_per_call": self.attempts, "wait_budget_seconds": self.budget},
            }


THROTTLE = Throttle()


def create_only_landing(params: dict[str, Any], **_: Any) -> None:
    """Landing is never overwritten (#3717): a write under ``01_landing/`` succeeds only if the key is free.
    A deliberate rewrite passes ``IfMatch`` with the ETag it read, so it replaces that version and no other."""
    if params.get("Key", "").startswith("01_landing/") and "IfMatch" not in params:
        params["IfNoneMatch"] = "*"


def storage_client(max_pool_connections: int = 10, throttle: Throttle = THROTTLE):
    """The S3 client of every activity: R2 endpoint, writer key, and THROTTLE on every operation,
    and create-only writes to Landing.

    botocore's standard mode still retries broken connections, timeouts and 5xx answers."""
    client = boto3.client(
        "s3",
        endpoint_url=req("STORAGE_ENDPOINT_URL").rstrip("/"),
        region_name="auto",
        aws_access_key_id=req("STORAGE_WRITE_ACCESS_KEY"),
        aws_secret_access_key=req("STORAGE_WRITE_SECRET_KEY"),
        config=Config(
            signature_version="s3v4",
            retries={"max_attempts": 8, "mode": "standard"},
            max_pool_connections=max_pool_connections,
        ),
    )
    client.meta.events.register_first("needs-retry.s3", throttle)
    for operation in ("PutObject", "CompleteMultipartUpload"):  # the two ways an object is committed
        client.meta.events.register(f"before-parameter-build.s3.{operation}", create_only_landing)
    return client


def s3():
    return storage_client()


def sql(query: str) -> list[dict[str, Any]]:
    """Run one R2 SQL query and return its rows as dicts."""
    url = (
        f"https://api.sql.cloudflarestorage.com/api/v1/accounts/"
        f"{req('PLATFORM_ACCOUNT_ID')}/r2-sql/query/{req('STORAGE_LAKEHOUSE_BUCKET_NAME')}"
    )
    response = requests.post(
        url,
        json={"query": query},
        timeout=180,
        headers={
            "Authorization": f"Bearer {req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}",
            "Content-Type": "application/json",
        },
    )
    if response.status_code != 200:
        raise RuntimeError(f"R2 SQL {response.status_code}: {response.text[:500]}")
    payload = response.json()
    if payload.get("success") is False:
        raise RuntimeError(f"R2 SQL failed: {json.dumps(payload)[:800]}")
    candidates = []
    if isinstance(payload.get("result"), list):
        candidates.extend(payload["result"])
    elif isinstance(payload.get("result"), dict):
        candidates.append(payload["result"])
    candidates.append(payload)
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        value = candidate.get("results")
        if isinstance(value, list) and (not value or isinstance(value[0], dict)):
            return value
        if isinstance(value, dict):
            columns, rows = value.get("columns"), value.get("rows")
            if isinstance(columns, list) and isinstance(rows, list):
                return [dict(zip(columns, row, strict=False)) for row in rows]
        rows = candidate.get("rows")
        if isinstance(rows, list) and (not rows or isinstance(rows[0], dict)):
            return rows
    raise RuntimeError(f"unsupported R2 SQL response: {json.dumps(payload)[:1000]}")


def sha_column(query: str, column: str) -> set[str]:
    values = set()
    for row in sql(query):
        value = row.get(column)
        if value is None:
            continue
        if not isinstance(value, str) or not SHA_RE.fullmatch(value):
            raise RuntimeError(f"invalid {column} value from R2 SQL: {value!r}")
        values.add(value)
    return values


def head_sha256(client, bucket: str, keys: list[str]) -> dict[str, str]:
    """SHA-256 recorded in each object's metadata at write time."""

    def head(key: str) -> tuple[str, str]:
        digest = str((client.head_object(Bucket=bucket, Key=key).get("Metadata") or {}).get("sha256", ""))
        if not SHA_RE.fullmatch(digest):
            raise RuntimeError(f"Landing object has no SHA-256 metadata: {key}")
        return key, digest

    with ThreadPoolExecutor(max_workers=16) as pool:
        return dict(pool.map(head, keys))


# ----------------------------------------------------------------------------- Landing receipts
# A Landing receipt is written once and changed in place only by the one-off reduction of a held copy
# (bulk_file.reduce_held, which then calls remember_receipt), and every reader GETs all of a source's receipts
# (#3133: GUS BDL about 40,000, read 8 to 11 times per run, most of the R2 Class B bill). Within one process each
# receipt is read from R2 once; later readers get the same bytes. A writer that replaces a receipt under its key
# must call remember_receipt with the new bytes, or the process keeps serving the old ones.
RECEIPT_SUFFIX = ".receipt.json"
_receipts: dict[tuple[str, str], bytes] = {}
_receipts_lock = threading.Lock()
RECEIPT_READS = {"from_storage": 0, "from_memory": 0}


def read_receipt(client, bucket: str, key: str, fetch=None) -> bytes:
    """The bytes of a Landing receipt, from R2 at most once per process. ``fetch`` reads it when it is not held
    (default: get_with_backoff's own GET); any other key is read every time."""
    if not key.endswith(RECEIPT_SUFFIX):
        return fetch() if fetch else _get_with_backoff(client, bucket, key)
    with _receipts_lock:
        body = _receipts.get((bucket, key))
        if body is not None:
            RECEIPT_READS["from_memory"] += 1
            return body
    body = fetch() if fetch else _get_with_backoff(client, bucket, key)
    with _receipts_lock:
        _receipts[(bucket, key)] = body
        RECEIPT_READS["from_storage"] += 1
    return body


def remember_receipt(bucket: str, key: str, body: bytes) -> None:
    """Records the bytes just written under a receipt key, so this process never serves the replaced ones."""
    if key.endswith(RECEIPT_SUFFIX):
        with _receipts_lock:
            _receipts[(bucket, key)] = body


def get_with_backoff(client, bucket: str, key: str, attempts: int = 6) -> bytes:
    """GET an object, waiting out R2 throttling (ServiceUnavailable / SlowDown) with backoff. A Landing receipt
    is read from R2 once per process (read_receipt)."""
    if key.endswith(RECEIPT_SUFFIX):
        return read_receipt(client, bucket, key, lambda: _get_with_backoff(client, bucket, key, attempts))
    return _get_with_backoff(client, bucket, key, attempts)


def _get_with_backoff(client, bucket: str, key: str, attempts: int = 6) -> bytes:
    import time

    from botocore.exceptions import ClientError

    for attempt in range(attempts):
        try:
            return client.get_object(Bucket=bucket, Key=key)["Body"].read()
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in {"ServiceUnavailable", "SlowDown", "InternalError", "503"} or attempt == attempts - 1:
                raise
            time.sleep(2**attempt * 2)


def landing_objects(client, bucket: str, source: str) -> dict[str, dict[str, Any]]:
    """Landing files of one source by SHA-256, including files already moved to Archive.

    Agreed layout (docs/landing.md): 01_landing/<source>/snapshot/<area>/<entity>/<version>__<ingested>.<ext>.
    Every receipt counts, whether its data file is still in Landing (``present``) or was moved
    to Archive (the receipt stays as the pointer); a data file without a receipt is identified
    by its SHA-256 object metadata. Content-addressed raw-/response-<sha>.bin names of earlier
    layouts are included as they are. Owner drops under ``manual/`` (D43) are not Landing copies yet and are
    left out; ``manual_drop`` lands them into ``snapshot/`` and deletes them once the Archive holds the copy.
    An object directly under ``snapshot/`` or ``snapshot/<area>/`` (no entity folder) was not written by a
    Landing step: it is left out and reported as a warning, never read, moved or deleted.
    """
    prefix = f"01_landing/{source}/"
    objects, receipt_keys, result, outside = {}, [], {}, []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key, size = str(item["Key"]), int(item.get("Size", 0))
            if size <= 0 or key.endswith("/"):
                continue
            rest = key[len(prefix) :]
            if rest.startswith(KEPT_OLD_FOLDERS.get(source, ())) or rest.startswith(MANUAL):
                continue
            if rest.startswith(SNAPSHOT):
                if rest[len(SNAPSHOT) :].count("/") < 2:  # not <area>/<entity>/<file>: no Landing step wrote it
                    outside.append((key, size))
                elif key.endswith(".receipt.json"):
                    receipt_keys.append(key)
                else:
                    objects[key] = size
                continue
            match = CONTENT_ADDRESSED_RE.fullmatch(PurePosixPath(key).name)
            if not match:
                raise RuntimeError(f"unexpected Landing object: {key}")
            kind, digest = match.groups()
            result.setdefault(
                digest,
                {
                    "key": key,
                    "size": size,
                    "kind": kind,
                    "present": True,
                    "layout": "content_addressed",
                    "sha256": digest,
                },
            )

    if outside:  # e.g. a copy put there by hand (#3545); left in place, never read, moved or deleted
        from ingestion.common.report import annotate

        annotate(
            "warning",
            f"{source} Landing objects outside the snapshot layout skipped",
            {"objects": len(outside), "bytes": sum(n for _, n in outside), "keys": [k for k, _ in outside[:5]]},
        )

    def read(key: str) -> tuple[str, str, int, str | None] | None:
        receipt = json.loads(get_with_backoff(client, bucket, key))
        digest, size = receipt.get("sha256"), receipt.get("size_bytes")
        data_key = (receipt.get("object") or {}).get("key")
        if not (isinstance(digest, str) and SHA_RE.fullmatch(digest) and type(size) is int and data_key):
            return None
        return data_key, digest, size, key

    with ThreadPoolExecutor(max_workers=8) as pool:  # R2 throttles bursts of reads
        receipted = {r[0]: r for r in pool.map(read, receipt_keys) if r}
    unreceipted = [k for k in objects if k not in receipted]
    for key, digest in head_sha256(client, bucket, unreceipted).items():
        receipted[key] = (key, digest, objects[key], None)
    for data_key, digest, size, receipt_key in receipted.values():
        if not data_key.startswith(prefix + SNAPSHOT):
            continue
        present = data_key in objects
        if present and objects[data_key] != size:
            raise RuntimeError(f"Landing object size differs from its receipt: {data_key}")
        area, entity, name = data_key[len(prefix) + len(SNAPSHOT) :].split("/", 2)
        token, _, rest = name.partition("__")
        ingested = rest.split(".", 1)[0].split("__", 1)[0]
        held = result.get(digest)
        if held is not None and int(held["size"]) != size:
            raise RuntimeError(f"same SHA-256 with different sizes in Landing: {digest}")
        # Identical bytes can sit under several entities or versions; keep every snapshot path.
        paths = [
            *(held or {}).get("snapshot_paths", []),
            {
                "key": data_key,
                "area": area,
                "entity": entity,
                "version": token,
                "ingested": ingested,
                "present": present,
                "receipt": receipt_key,
            },
        ]
        result[digest] = {
            "key": data_key if present or held is None else held["key"],
            "size": size,
            "kind": "raw" if area == "data" else "metadata",
            "layout": "snapshot",
            "area": area,
            "entity": entity,
            "version": token,
            "ingested": ingested,
            "sha256": digest,
            "snapshot_paths": paths,
            "present": present or bool(held and held.get("present")),
        }
    return result


def latest_snapshot(meta: dict[str, dict[str, Any]], area: str = "data") -> set[str]:
    """Digests of the latest version (then latest ingest) of every snapshot entity."""
    latest: dict[str, tuple[tuple[str, str], str]] = {}
    for digest, item in meta.items():
        for path in item.get("snapshot_paths", []):
            if path["area"] != area:
                continue
            order = (path["version"], path["ingested"])
            if path["entity"] not in latest or order > latest[path["entity"]][0]:
                latest[path["entity"]] = (order, digest)
    return {digest for _, digest in latest.values()}


# Catalog GETs/HEADs retried by urllib3 on dropped or refused connections and 429/5xx.
# A long scan leaves the pooled keep-alive connection idle; the catalog closes it and the
# next request fails with RemoteDisconnected (#851 bronze.verify, build properties 20 Oct).
# POST/DELETE (commits, drops) are retried only when the connection failed before the
# request was sent (other=0: TLS errors are not retried), so a commit is never sent twice.
CATALOG_RETRY = {"total": 5, "other": 0, "backoff_factor": 2, "status_forcelist": (429, 500, 502, 503, 504)}
CATALOG_OPEN_DELAYS = (5, 20)


# R2 Data Catalog operations are billed per request beyond 1 million a billing cycle (#3133, #3695). Every request
# this process sends through catalog() is counted by kind; a request urllib3 repeats after a 429 or 5xx counts once.
# DuckDB's own catalog requests (dbt builds, ATTACH ... TYPE iceberg) come from DuckDB's HTTP log and are added to
# DUCKDB_CATALOG_CALLS (ingestion/common/catalog_budget.py); per-block worker processes return their counts to the
# parent (add_catalog_calls). run.py annotates both per activity and adds them to the cycle's budget.
CATALOG_CALLS: dict[str, int] = {}
DUCKDB_CATALOG_CALLS: dict[str, int] = {}
# The activity's hard stop (catalog_budget.start): the first catalog read past it raises; a commit never does.
CATALOG_HARD_LIMIT: int | None = None
_catalog_calls_lock = threading.Lock()
_TABLE_PATH = re.compile(r"/namespaces/[^/]+/tables/[^/]+$")


class CatalogCeilingExceeded(RuntimeError):
    """The activity sent more catalog requests than its hard stop (ingestion/common/catalog_budget.yaml)."""


def _catalog_call(kind: str) -> None:
    with _catalog_calls_lock:
        CATALOG_CALLS[kind] = CATALOG_CALLS.get(kind, 0) + 1


def add_catalog_calls(calls: dict[str, int], duckdb: bool = False) -> None:
    """Add counts sent elsewhere: a worker process's pyiceberg requests, or DuckDB's (duckdb=True)."""
    target = DUCKDB_CATALOG_CALLS if duckdb else CATALOG_CALLS
    with _catalog_calls_lock:
        for kind, n in calls.items():
            target[kind] = target.get(kind, 0) + int(n)


def catalog_calls_since(before: dict[str, int]) -> dict[str, int]:
    """This process's pyiceberg requests by kind since ``before`` (a copy of CATALOG_CALLS)."""
    with _catalog_calls_lock:
        return {k: n - before.get(k, 0) for k, n in CATALOG_CALLS.items() if n - before.get(k, 0) > 0}


def _over_hard_limit() -> int | None:
    if CATALOG_HARD_LIMIT is None:
        return None
    total = sum(CATALOG_CALLS.values()) + sum(DUCKDB_CATALOG_CALLS.values())
    return total if total > CATALOG_HARD_LIMIT else None


def catalog_call_kind(method: str, path: str) -> str:
    """A catalog request's kind, from its method and URL path (Iceberg REST spec)."""
    path = path.split("?", 1)[0].rstrip("/")
    if _TABLE_PATH.search(path):
        return {"GET": "load_table", "HEAD": "table_exists", "POST": "commit", "DELETE": "drop_table"}.get(
            method, f"{method} table"
        )
    if path.endswith("/tables"):
        return {"GET": "list_tables", "POST": "create_table"}.get(method, f"{method} tables")
    if path.endswith("/namespaces"):
        return {"GET": "list_namespaces", "POST": "create_namespace"}.get(method, f"{method} namespaces")
    if path.endswith("/transactions/commit"):
        return "commit_transaction"
    if path.endswith("/tables/rename"):
        return "rename_table"
    if path.endswith("/config"):
        return "config"
    if path.endswith("/oauth/tokens"):
        return "token"
    return f"{method} other"


def _count_catalog_response(response, *args, **kwargs):
    from urllib.parse import urlsplit

    method = response.request.method or ""
    _catalog_call(catalog_call_kind(method, urlsplit(response.request.url or "").path))
    total = _over_hard_limit() if method in ("GET", "HEAD") else None
    if total is not None:
        raise CatalogCeilingExceeded(
            f"{total} R2 Data Catalog requests in this activity, over its hard stop of {CATALOG_HARD_LIMIT} "
            "(ingestion/common/catalog_budget.yaml ceilings x hard_stop_factor); stopped before more"
        )


_CATALOGS = threading.local()


def catalog():
    """The R2 Data Catalog (Apache Iceberg REST) holding bronze, silver and gold.

    One client per thread and settings: opening one sends a billed request (GET /v1/config), and a step that opened
    a client for each of its parts sent one with every part. Tables are still read fresh on every load."""
    settings = tuple(
        req(name)
        for name in (
            "STORAGE_LAKEHOUSE_CATALOG_NAME",
            "STORAGE_LAKEHOUSE_CATALOG_URL",
            "STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN",
        )
    )
    opened = getattr(_CATALOGS, "opened", None)
    if opened is None or opened[0] != settings:
        _CATALOGS.opened = (settings, _open_catalog())
    return _CATALOGS.opened[1]


def _open_catalog():
    import time

    from pyiceberg.catalog.rest import RestCatalog
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    for attempt in range(len(CATALOG_OPEN_DELAYS) + 1):
        try:
            cat = RestCatalog(
                name="zohelo",
                warehouse=req("STORAGE_LAKEHOUSE_CATALOG_NAME"),
                uri=req("STORAGE_LAKEHOUSE_CATALOG_URL"),
                token=req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN"),
                **{
                    "s3.access-key-id": req("STORAGE_WRITE_ACCESS_KEY"),
                    "s3.secret-access-key": req("STORAGE_WRITE_SECRET_KEY"),
                    "s3.endpoint": req("STORAGE_ENDPOINT_URL"),
                    "s3.region": "auto",
                    # PyArrow's file reads and writes wait out R2 throttling like the boto3 client (#2989).
                    "s3.retry-strategy-impl": "ingestion.common.s3_retry.R2S3RetryStrategy",
                },
            )
            _catalog_call("config")  # the constructor's GET /v1/config, sent before the hook below exists
            break
        except (requests.ConnectionError, requests.Timeout):
            _catalog_call("config")
            if attempt == len(CATALOG_OPEN_DELAYS):
                raise
            time.sleep(CATALOG_OPEN_DELAYS[attempt])
    retry = Retry(allowed_methods=frozenset({"GET", "HEAD"}), raise_on_status=False, **CATALOG_RETRY)
    cat._session.mount("https://", HTTPAdapter(max_retries=retry))
    cat._session.hooks.setdefault("response", []).append(_count_catalog_response)
    return cat


def sources() -> dict[str, dict[str, Any]]:
    """The source registry: ingestion/sources/<source>.yaml by source id."""
    from pathlib import Path

    import yaml

    folder = Path(__file__).resolve().parents[1] / "sources"
    return {path.stem: yaml.safe_load(path.read_text()) for path in sorted(folder.glob("*.yaml"))}


# ----------------------------------------------------------------------------- Archive
# Content-addressed raw history: 05_archive/<source>/raw/<sha256>.bin holds the exact
# source bytes of an already-compressed format; <sha256>.zst holds a zstd-compressed copy
# of an uncompressed format (XML, CSV, JSON …). Both restore to the original SHA-256.
COMPRESSED_FORMATS = (".gz", ".tgz", ".zip", ".7z", ".zst", ".bz2", ".xz", ".parquet")


def archive_key(source: str, digest: str, landing_key: str) -> str:
    native = landing_key.lower().endswith(COMPRESSED_FORMATS)
    return f"05_archive/{source}/raw/{digest}{'.bin' if native else '.zst'}"


def archived(client, bucket: str, source: str) -> dict[str, dict[str, Any]]:
    """Archive objects of a source by SHA-256: key, size, last modified."""
    result = {}
    prefix = f"05_archive/{source}/raw/"
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            name = item["Key"][len(prefix) :]
            digest = name.split(".", 1)[0]
            if SHA_RE.fullmatch(digest) and "/" not in name:
                result[digest] = {"key": item["Key"], "size": int(item["Size"]), "modified": item["LastModified"]}
    return result


def raw_chunks(client, bucket: str, key: str, chunk: int = 8 << 20):
    """Yield the original bytes of a Landing or Archive object (zstd archive copies decompressed).

    A plain object read that breaks (read timeout, dropped connection) resumes from the byte it
    reached with a ranged GET, up to RESUMES times: a single 21 GB stream (OpenData) cannot be
    expected to survive in one piece."""
    if key.endswith(".zst"):
        body = client.get_object(Bucket=bucket, Key=key)["Body"]
        try:
            import zstandard

            reader = zstandard.ZstdDecompressor().stream_reader(body)
            while block := reader.read(chunk):
                yield block
        finally:
            body.close()
        return
    import botocore.exceptions

    broken = (
        botocore.exceptions.IncompleteReadError,  # the server closed early, cleanly
        botocore.exceptions.ReadTimeoutError,
        botocore.exceptions.ConnectionError,
        botocore.exceptions.ResponseStreamingError,
        ConnectionError,
        TimeoutError,
    )
    offset, resumes, etag, size = 0, 0, None, None
    while True:
        extra = {"Range": f"bytes={offset}-", "IfMatch": etag} if offset else {}
        if size is not None and offset >= size:  # the break came after the last byte
            return
        response = client.get_object(Bucket=bucket, Key=key, **extra)
        if not offset:
            etag, size = response.get("ETag"), response.get("ContentLength")
        body = response["Body"]
        failed = False
        try:
            while block := body.read(chunk):
                offset += len(block)
                yield block
            return
        except broken:
            resumes += 1
            if resumes > RESUMES:
                raise
            failed = True
        finally:
            body.close()
        if failed:
            time.sleep(min(60, 5 * resumes))
