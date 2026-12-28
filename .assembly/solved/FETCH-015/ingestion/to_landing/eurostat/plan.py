"""What has to be fetched, and one fetch from the address to the stored file."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
import fnmatch
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import threading
import time
from urllib.parse import urlencode, urlsplit, urlunsplit
import zlib

from ingestion.to_landing.eurostat.inventory import (
    distributions_from_inventory,
)
from ingestion.to_landing.eurostat.read import (
    MAX_SMALL_BODY,
    MIN_FREE_DISK,
    Download,
    Failed,
    Pacer,
    Retryable,
    Throttled,
    classify_body,
    fetch,
    log,
    require_official,
    utc_now,
)
from ingestion.to_landing.eurostat.store import LANDING_PREFIX, R2, SOURCE_ID, landing_keys

MAX_ATTEMPTS = 4  # network / truncation / integrity failures per request

MAX_THROTTLES = 12  # 429/503 responses tolerated per request

RETRY_BASE = 10  # seconds, transfer/integrity retry backoff base

ASYNC_POLL_SECONDS = 30

ASYNC_MAX_WAIT = 45 * 60

ASYNC_MAX_SUBMISSIONS = 3


def version_token(version: str | None) -> str:
    """Filesystem/object-key safe, deterministic token for an inventory version."""
    value = (version or "").strip()
    if not value:
        return "noversion"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is not None and parsed.tzinfo is not None:
        return parsed.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe = re.sub(r"[^0-9A-Za-z.-]+", "-", value).strip("-")[:64] or "v"
    return f"{safe}-{hashlib.sha256(value.encode()).hexdigest()[:8]}"


def job_slot(code: str, parallel_jobs: int) -> int:
    """Fixed parallel-job slice for a dataset: hash of its code modulo the job count."""
    return int(hashlib.sha256(code.encode("utf-8")).hexdigest()[:16], 16) % parallel_jobs


def request_url(url: str, params: dict) -> str:
    if not params:
        return url
    parts = urlsplit(url)
    query = "&".join(p for p in (parts.query, urlencode(params, doseq=True)) if p)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def attempt(
    ctx: Context, session, url: str, dest: Path, max_bytes: int | None = None, allow_plain: bool = False
) -> Download:
    """Fetch with bounded retries; 429/503 pause every worker via the shared pacer."""
    failures = 0
    throttles = 0
    while True:
        if not ctx.pacer.wait(ctx.hard_deadline):
            raise Failed("aborted_time_budget", "provider pause extends past the time budget")
        try:
            result = fetch(session, url, dest, ctx.hard_deadline, max_bytes, allow_plain)
        except Throttled as exc:
            throttles += 1
            ctx.count("throttled_responses")
            if throttles > MAX_THROTTLES:
                raise Failed("throttled", f"{throttles} consecutive 429/503 responses") from exc
            ctx.pacer.throttle(exc.status, exc.retry_after)
            continue
        except (Retryable, zlib.error) as exc:
            failures += 1
            ctx.count("retried_transfers")
            log({"event": "retry", "url": url, "attempt": failures, "detail": str(exc)[:300]})
            if failures >= MAX_ATTEMPTS:
                raise Failed("transfer_failed", str(exc)) from exc
            time.sleep(min(120.0, RETRY_BASE * 2**failures + random.uniform(0, RETRY_BASE / 2)))
            continue
        if 500 <= result.status < 600:
            failures += 1
            if failures >= MAX_ATTEMPTS:
                raise Failed(f"http_{result.status}", result.small[:300].decode("utf-8", "replace"))
            time.sleep(min(120.0, RETRY_BASE * 2**failures))
            continue
        ctx.pacer.ok()
        return result


# --------------------------------------------------------------------------- runtime


class Context:
    def __init__(
        self,
        r2: R2 | None,
        workdir: Path,
        deadline: float,
        hard_deadline: float,
        run_id: str,
        code_sha: str,
        inventory_ref: dict,
    ) -> None:
        self.r2 = r2
        self.workdir = workdir
        self.deadline = deadline
        self.hard_deadline = hard_deadline
        self.run_id = run_id
        self.code_sha = code_sha
        self.inventory_ref = inventory_ref
        self.pacer = Pacer()
        self.async_lock = threading.Lock()
        self._lock = threading.Lock()
        self.counters: dict[str, int] = defaultdict(int)
        self.results: list[dict] = []

    def count(self, name: str, value: int = 1) -> None:
        with self._lock:
            self.counters[name] += value

    def record(self, result: dict) -> None:
        with self._lock:
            self.results.append(result)
        log({"event": "dataset", **result})


def follow_async(ctx: Context, session, item: dict, envelope: dict, dest: Path) -> tuple[Download, dict]:
    """Drive one asynchronous request to completion. Callers hold ctx.async_lock."""
    ctx.count("async_envelopes")
    started = time.monotonic()
    submissions = 1
    request_ids = []
    parsed = envelope
    while True:
        status = parsed.get("status")
        if parsed.get("request_id"):
            request_ids.append(parsed["request_id"])
        if status == "unsupported" and parsed.get("http_status") == 413:
            raise Failed("needs_partition", parsed.get("fault_message", "EXTRACTION_TOO_BIG"))
        if status == "no_results":
            raise Failed("no_results", parsed.get("fault_message", ""))
        if status == "available":
            result = attempt(ctx, session, parsed["ready"]["url"], dest)
        elif status == "async":
            if time.monotonic() - started > ASYNC_MAX_WAIT:
                raise Failed("async_timeout", f"not ready after {ASYNC_MAX_WAIT}s")
            if time.monotonic() + ASYNC_POLL_SECONDS > ctx.hard_deadline:
                raise Failed("aborted_time_budget", "async preparation crosses the hard deadline")
            time.sleep(ASYNC_POLL_SECONDS)
            poll = parsed.get("poll") or {}
            if not poll.get("url"):
                # DATA_NOT_YET_AVAILABLE faults carry no id: submit the request again.
                result = attempt(ctx, session, item["url"], dest)
            else:
                result = attempt(ctx, session, poll["url"], dest, max_bytes=MAX_SMALL_BODY)
        elif status in ("expired", "async_error"):
            submissions += 1
            if submissions > ASYNC_MAX_SUBMISSIONS:
                raise Failed("async_failed", f"{parsed.get('provider_status')} after {submissions - 1} submissions")
            result = attempt(ctx, session, item["url"], dest)
        else:
            raise Failed("async_unsupported", json.dumps(parsed, default=str)[:300])
        kind, info = classify_body(result)
        if kind == "data":
            return result, {"mode": "async", "request_ids": sorted(set(request_ids)), "submissions": submissions}
        if kind == "needs_partition":
            raise Failed("needs_partition", json.dumps(info)[:300])
        parsed = info


def finalize(ctx: Context, item: dict, result: Download, via: dict, retrieved_at: str) -> dict:
    r2 = ctx.r2
    data_key, receipt_key = landing_keys(item["code"], item["token"], retrieved_at)
    if r2.head(r2.landing, receipt_key) is not None:
        return {"outcome": "already_current"}
    existing = r2.head(r2.landing, data_key)
    if existing is not None:
        meta = existing.get("Metadata", {})
        if meta.get("sha256") != result.sha256 or int(existing["ContentLength"]) != result.size:
            raise Failed("orphan_conflict", "data object exists with different bytes and no receipt")
        reused = True
    else:
        r2.client.upload_file(
            str(result.path),
            r2.landing,
            data_key,
            Config=r2.transfer,
            ExtraArgs={
                "ContentType": "application/gzip",
                "Metadata": {
                    "sha256": result.sha256,
                    "size": str(result.size),
                    "retrieved-at": retrieved_at,
                    "eurostat-version": item["version"] or "",
                    "gzip-members": str(result.gzip.members),
                    "decompressed-bytes": str(result.gzip.decompressed_bytes),
                    "final-url": result.final_url[:512],
                    "transfer-mode": via["mode"],
                    "source-url": item["url"][:512],
                },
            },
        )
        reused = False
    stored = r2.head(r2.landing, data_key)
    if (
        stored is None
        or int(stored["ContentLength"]) != result.size
        or stored.get("Metadata", {}).get("sha256") != result.sha256
    ):
        raise RuntimeError(f"uploaded object r2://{r2.landing}/{data_key} failed verification")
    write_receipt(
        ctx,
        item,
        receipt_key,
        {
            "sha256": result.sha256,
            "size_bytes": result.size,
            "gzip": {
                "members": result.gzip.members,
                "decompressed_bytes": result.gzip.decompressed_bytes,
                "integrity": "verified",
            },
            "final_url": result.final_url,
            "ingested_at": retrieved_at,
            "http_headers": result.headers,
            "transfer": via,
            "object": {"bucket": r2.landing, "key": data_key, "reused_existing_object": reused},
        },
    )
    return {
        "outcome": "landed",
        "sha256": result.sha256,
        "size_bytes": result.size,
        "reused_existing_object": reused,
        "via": via["mode"],
    }


def write_receipt(ctx: Context, item: dict, receipt_key: str, observed: dict) -> None:
    receipt = {
        "schema_version": 2,
        "kind": "eurostat_landing",
        "source_id": SOURCE_ID,
        "dataset_code": item["code"],
        "part": None,
        "content": "snapshot",
        "area": "data",
        "source_kind": "eurostat_tsv_gzip",
        "eurostat_version": item["version"],
        "version_token": item["token"],
        "source_url": item["url"],
        **observed,
        "classification_at_start": item["status"],
        "inventory": ctx.inventory_ref,
        "run_id": ctx.run_id,
        "code_sha": ctx.code_sha,
    }
    ctx.r2.put_new(
        ctx.r2.landing, receipt_key, json.dumps(receipt, indent=2, sort_keys=True).encode(), "application/json"
    )


def held_objects(ctx: Context, item: dict) -> tuple[list[str], list[str]]:
    """Receipts and data objects already in Landing for this dataset version."""
    keys = list(ctx.r2.list_keys(ctx.r2.landing, item["prefix"]))
    receipts = [k for k in keys if k.endswith(".receipt.json")]
    data = [k for k in keys if k.endswith(".tsv.gz")]
    return receipts, data


def recover_orphan(ctx: Context, item: dict, data_key: str) -> dict | None:
    """Finish a data object that a previous run verified and uploaded but never receipted."""
    r2 = ctx.r2
    head = r2.head(r2.landing, data_key)
    if head is None:
        return None
    meta = head.get("Metadata", {})
    required = ("sha256", "size", "retrieved-at", "gzip-members", "decompressed-bytes")
    if any(not meta.get(k) for k in required) or meta.get("size") != str(head["ContentLength"]):
        raise Failed("orphan_conflict", "data object without receipt lacks upload verification metadata")
    write_receipt(
        ctx,
        item,
        data_key[: -len(".tsv.gz")] + ".receipt.json",
        {
            "sha256": meta["sha256"],
            "size_bytes": int(head["ContentLength"]),
            "gzip": {
                "members": int(meta["gzip-members"]),
                "decompressed_bytes": int(meta["decompressed-bytes"]),
                "integrity": "verified_before_upload",
            },
            "final_url": meta.get("final-url"),
            "ingested_at": meta["retrieved-at"],
            "http_headers": {},
            "transfer": {"mode": meta.get("transfer-mode", "unknown"), "receipt_recovered_from_object_metadata": True},
            "object": {"bucket": r2.landing, "key": data_key, "reused_existing_object": True},
        },
    )
    return {
        "outcome": "landed",
        "sha256": meta["sha256"],
        "size_bytes": int(head["ContentLength"]),
        "reused_existing_object": True,
        "via": "receipt_recovery",
    }


def land(ctx: Context, session, item: dict) -> dict:
    base = {"dataset_code": item["code"], "eurostat_version": item["version"], "classification": item["status"]}
    dest = ctx.workdir / f"{threading.get_ident()}.download"
    started = time.monotonic()
    try:
        receipts, data = held_objects(ctx, item)
        if receipts:
            return {**base, "outcome": "already_current"}
        if data:
            recovered = recover_orphan(ctx, item, sorted(data)[-1])
            if recovered is not None:
                return {**base, **recovered, "seconds": round(time.monotonic() - started, 1)}
        if shutil.disk_usage(ctx.workdir).free < MIN_FREE_DISK:
            raise Failed("runner_disk_low", "less than 2 GiB free before download")
        retrieved_at = utc_now()
        result = attempt(ctx, session, item["url"], dest)
        kind, info = classify_body(result)
        via = {"mode": "sync"}
        if kind == "needs_partition":
            raise Failed("needs_partition", json.dumps(info)[:300])
        if kind == "envelope" and info.get("http_status") == 413:
            raise Failed("needs_partition", info.get("fault_message", "EXTRACTION_TOO_BIG"))
        if kind == "envelope":
            log(
                {
                    "event": "async_envelope",
                    "dataset_code": item["code"],
                    "status": info.get("provider_status") or info.get("status"),
                }
            )
            with ctx.async_lock:  # Eurostat asks for one asynchronous request at a time.
                result, via = follow_async(ctx, session, item, info, dest)
            retrieved_at = utc_now()
        outcome = finalize(ctx, item, result, via, retrieved_at)
        return {**base, **outcome, "seconds": round(time.monotonic() - started, 1)}
    except Failed as exc:
        return {
            **base,
            "outcome": "failed",
            "reason": exc.reason,
            "detail": exc.detail,
            "seconds": round(time.monotonic() - started, 1),
        }
    finally:
        dest.unlink(missing_ok=True)


def plan_items(
    inventory_body: bytes, landing: dict, parallel_jobs: int, patterns: list[str]
) -> tuple[list[dict], dict]:
    distributions = distributions_from_inventory("data", inventory_body)
    stats = {
        "inventory_distributions": len(distributions),
        "excluded_comext": 0,
        "excluded_other_kinds": 0,
        "excluded_by_filter": 0,
    }
    items = []
    for spec in distributions:
        if spec["kind"] != "eurostat_tsv_gzip":
            stats["excluded_other_kinds"] += 1
            continue
        code = spec["dataset_id"]
        if code.upper().startswith("DS-"):
            stats["excluded_comext"] += 1
            continue
        if patterns and not any(fnmatch.fnmatch(code.lower(), p) for p in patterns):
            stats["excluded_by_filter"] += 1
            continue
        version = spec.get("version") or ""
        token = version_token(version)
        held = landing.get(code, {"receipts": set(), "data": set()})
        if token in held["receipts"]:
            status = "current"
        elif held["receipts"]:
            status = "stale"
        else:
            status = "missing"
        metadata = spec.get("catalogue_metadata") or {}
        items.append(
            {
                "code": code,
                "title": metadata.get("title") or "",
                "version": version,
                "token": token,
                "status": status,
                "job": job_slot(code, parallel_jobs),
                "url": require_official(request_url(spec["url"], spec.get("params") or {})),
                "landing_versions": sorted(held["receipts"]),
                "orphan_data_object": token in held["data"] and token not in held["receipts"],
                "prefix": f"{LANDING_PREFIX}{code}/{token}__",
            }
        )
    items.sort(key=lambda row: row["code"])
    return items, stats
