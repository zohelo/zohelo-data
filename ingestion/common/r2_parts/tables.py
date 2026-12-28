"""The table catalogue: questions in SQL and the counting of requests.

Moved here from ingestion/common/r2.py by OPER-025.
Holds, unchanged: CATALOG_RETRY, CATALOG_OPEN_DELAYS, CATALOG_CALLS, DUCKDB_CATALOG_CALLS, _catalog_calls_lock,
_TABLE_PATH, _catalog_call, add_catalog_calls, catalog_calls_since, catalog_call_kind, sql, sha_column.
"""

from __future__ import annotations

import json
import re
import threading
from typing import Any

import requests

from ingestion.common.r2_parts.files import SHA_RE, req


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

_catalog_calls_lock = threading.Lock()

_TABLE_PATH = re.compile(r"/namespaces/[^/]+/tables/[^/]+$")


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
