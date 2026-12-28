"""One small file per run (OPER-004)."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
import json
import os
import sys
import time
from typing import Any

import botocore.exceptions

from ingestion.common.r2 import s3
from ingestion.common.report import annotate

FOLDER = "_control/runs"


def _map_status(status: str) -> str:
    """Map GitHub job status to run result."""
    if not isinstance(status, str):
        return "failed"
    low = status.lower()
    if low in ("success", "good"):
        return "good"
    if low in ("failure", "failed"):
        return "failed"
    if low in ("cancelled", "stopped", "cancelled by system"):
        return "stopped by the system"
    return low


def _clean_reason(error: str) -> str:
    """Clean the error string to get the reason."""
    if not isinstance(error, str) or not error:
        return ""
    line = error.splitlines()[0].strip()
    if ":" in line:
        parts = line.split(":", 1)
        if len(parts[0].split()) == 1 or parts[0].strip().isidentifier():
            line = parts[1].strip()
    return line[:300]


def record(
    *,
    run: str,
    source: str,
    step: str,
    start: str,
    end: str,
    status: str,
    error: str = "",
    files: int = 0,
    rows: int = 0,
    requests: int = 0,
    version: str = "",
    job: int | None = None,
) -> dict[str, Any]:
    """The record of a pipeline run."""
    res = {
        "run": run,
        "source": source,
        "step": step,
        "start": start,
        "end": end,
        "result": _map_status(status),
        "reason": _clean_reason(error) if _map_status(status) == "failed" else "",
        "files": files,
        "rows": rows,
        "requests": requests,
        "version": version,
    }
    if job is not None:
        res["job"] = job
    return res


def address(record: dict[str, Any]) -> str:
    """The address of the record in storage."""
    start = str(record.get("start", ""))
    day = start[:10] if len(start) >= 10 else "2026-12-27"
    run_id = str(record.get("run", "0"))
    step = str(record.get("step", "step"))
    job = record.get("job")
    suffix = f"-{job}" if job is not None else ""
    return f"{FOLDER}/{day}/{run_id}-{step}{suffix}.json"


def write(record: dict[str, Any]) -> bool:
    """Write the record to storage with retries."""
    client = s3()
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    key = address(record)
    body = json.dumps(record, separators=(",", ":")).encode("utf-8")
    for attempt in range(4):
        try:
            client.put_object(Bucket=bucket, Key=key, Body=body)
            return True
        except (botocore.exceptions.ClientError, OSError, ValueError) as fault:
            if attempt == 3:
                annotate("warning", "record not written", {"error": str(fault)})
                return False
            time.sleep(1)
    return False


def records(since: str) -> list[dict[str, Any]]:
    """Return all records from the given date on."""
    client = s3()
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    prefix = f"{FOLDER}/"
    items: list[dict[str, Any]] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for content in page.get("Contents", []):
            key = str(content.get("Key", ""))
            if not key.endswith(".json"):
                continue
            try:
                body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
                data = json.loads(body)
                if isinstance(data, dict):
                    start = str(data.get("start", ""))
                    if start[:10] >= since:
                        items.append(data)
            except (botocore.exceptions.ClientError, OSError, ValueError):
                pass
    return sorted(items, key=lambda r: str(r.get("start", "")))


def _load_env_config() -> dict[str, Any]:
    """Read run configuration from environment variables."""
    parallel_jobs = int(os.environ.get("PARALLEL_JOBS", "1"))
    job_index = int(os.environ.get("JOB_INDEX", "0"))
    job = job_index if parallel_jobs > 1 else None
    return {
        "source": os.environ.get("SOURCE", ""),
        "step": os.environ.get("ACTIVITY", ""),
        "run": os.environ.get("GITHUB_RUN_ID", "77"),
        "status": os.environ.get("JOB_STATUS", "success"),
        "start": os.environ.get("RUN_START", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
        "end": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": os.environ.get("GITHUB_SHA", ""),
        "job": job,
        "run_facts": os.environ.get("RUN_FACTS", ""),
    }


def _extract_entry_data(entry: list[Any], counts: dict[str, Any]) -> None:
    """Extract metrics and errors from one run fact entry."""
    if not isinstance(entry, list) or len(entry) < 3:
        return
    level, title, data = entry[0], entry[1], entry[2]
    if not isinstance(data, dict):
        return
    counts["files"] += int(data.get("appended_files", 0))
    counts["rows"] += int(data.get("rows_added", 0))
    total = data.get("total")
    if isinstance(title, str) and "catalog calls" in title.lower() and isinstance(total, int):
        counts["requests"] += total
    if level == "error" or (isinstance(title, str) and "crashed" in title.lower()):
        err_kind = str(data.get("error", ""))
        msg = str(data.get("message", ""))
        counts["error"] = f"{err_kind}: {msg}" if err_kind and msg else (msg or err_kind)


def _parse_run_facts(path: str) -> tuple[int, int, int, str]:
    """Parse run facts file and return files, rows, requests, and error message."""
    counts: dict[str, Any] = {"files": 0, "rows": 0, "requests": 0, "error": ""}
    if not path or not os.path.exists(path):
        return counts["files"], counts["rows"], counts["requests"], counts["error"]
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                with contextlib.suppress(ValueError, TypeError):
                    _extract_entry_data(json.loads(line), counts)
    except (OSError, ValueError):
        pass
    return counts["files"], counts["rows"], counts["requests"], counts["error"]


def _main() -> None:
    """Run the record creation and writing from environment variables."""
    cfg = _load_env_config()
    files, rows, requests, error_msg = _parse_run_facts(cfg["run_facts"])
    rec = record(
        run=cfg["run"],
        source=cfg["source"],
        step=cfg["step"],
        start=cfg["start"],
        end=cfg["end"],
        status=cfg["status"],
        error=error_msg,
        files=files,
        rows=rows,
        requests=requests,
        version=cfg["version"],
        job=cfg["job"],
    )
    if not write(rec):
        sys.exit(1)


if __name__ == "__main__":
    _main()
