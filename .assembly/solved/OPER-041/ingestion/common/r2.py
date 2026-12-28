"""Shared R2 access for ingestion: S3 client, R2 SQL queries and Landing listings."""

from __future__ import annotations

import re
import threading
from typing import Any
from urllib.parse import urlsplit

import requests

from ingestion.common.r2_parts.files import KEPT_OLD_FOLDERS as KEPT_OLD_FOLDERS
from ingestion.common.r2_parts.files import MANUAL as MANUAL
from ingestion.common.r2_parts.files import RECEIPT_READS as RECEIPT_READS
from ingestion.common.r2_parts.files import SNAPSHOT as SNAPSHOT
from ingestion.common.r2_parts.files import THROTTLE as THROTTLE
from ingestion.common.r2_parts.files import _receipts as _receipts
from ingestion.common.r2_parts.files import archive_key as archive_key
from ingestion.common.r2_parts.files import archived as archived
from ingestion.common.r2_parts.files import get_with_backoff as get_with_backoff
from ingestion.common.r2_parts.files import landing_objects as landing_objects
from ingestion.common.r2_parts.files import latest_snapshot as latest_snapshot
from ingestion.common.r2_parts.files import raw_chunks as raw_chunks
from ingestion.common.r2_parts.files import read_receipt as read_receipt
from ingestion.common.r2_parts.files import remember_receipt as remember_receipt
from ingestion.common.r2_parts.files import req
from ingestion.common.r2_parts.files import s3 as s3
from ingestion.common.r2_parts.files import storage_client as storage_client
from ingestion.common.r2_parts.tables import (
    CATALOG_CALLS,
    CATALOG_OPEN_DELAYS,
    CATALOG_RETRY,
    DUCKDB_CATALOG_CALLS,
    _catalog_call,
    catalog_call_kind,
)
from ingestion.common.r2_parts.tables import add_catalog_calls as add_catalog_calls
from ingestion.common.r2_parts.tables import catalog_calls_since as catalog_calls_since

# The activity's hard stop (catalog_budget.start): the first catalog read past it raises; a commit never does.
CATALOG_HARD_LIMIT: int | None = None

# Table ("namespace.table") to how often this program asked the catalogue for its description (OPER-041).
TABLE_READS: dict[str, int] = {}

_TABLE_PATH = re.compile(r"/namespaces/([^/]+)/tables/([^/]+)$")


class CatalogCeilingExceeded(RuntimeError):
    """The activity sent more catalog requests than its hard stop (ingestion/common/catalog_budget.yaml)."""


def _over_hard_limit() -> int | None:
    if CATALOG_HARD_LIMIT is None:
        return None
    total = sum(CATALOG_CALLS.values()) + sum(DUCKDB_CATALOG_CALLS.values())
    return total if total > CATALOG_HARD_LIMIT else None


def _count_table_read(method: str, path: str) -> None:
    """Counts one GET of a table's description under its name, as "namespace.table"."""
    found = _TABLE_PATH.search(path)
    if method == "GET" and found:
        name = f"{found.group(1)}.{found.group(2)}"
        TABLE_READS[name] = TABLE_READS.get(name, 0) + 1


def _count_catalog_response(response, *args, **kwargs):
    method = response.request.method or ""
    path = urlsplit(response.request.url or "").path
    _catalog_call(catalog_call_kind(method, path))
    _count_table_read(method, path)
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
