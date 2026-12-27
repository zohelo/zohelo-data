"""Counts the requests that DuckDB sends.

Moved here from ingestion/common/catalog_budget.py by OPER-023.
Holds, unchanged: HTTP_LOG_ENV, http_logging_sql, enable_http_logging, catalog_host, REQUESTS_SQL, classify,
duckdb_requests, logged_requests.
"""

from __future__ import annotations

from pathlib import Path
import tempfile
from urllib.parse import urlsplit

HTTP_LOG_ENV = "ZOHELO_DUCKDB_HTTP_LOG"  # the folder dbt's DuckDB writes its HTTP log to (warehouse/dbt_http_log.py)

# ----------------------------------------------------------------------------- DuckDB's catalog requests


def http_logging_sql(path: str | Path) -> str:
    """DuckDB's HTTP log to files in the folder ``path`` (DuckDB 2.0 ``storage='file'``), not in memory: a big build
    logs every data-file range read with its headers. One entry per write (buffer 1), so an abrupt exit loses none."""
    folder = str(path).replace("'", "''")
    return f"CALL enable_logging('HTTP', storage='file', storage_path='{folder}', storage_buffer_size=1)"


def enable_http_logging(con, path: str | Path | None = None) -> Path:
    """Log every HTTP request of this DuckDB database to files (``http_logging_sql``; a new temporary folder unless
    ``path``), read with ``duckdb_requests(con)``. Call it before the ATTACH, so the ATTACH's own requests count."""
    folder = Path(path or tempfile.mkdtemp(prefix="duckdb_http_log_"))
    con.execute(http_logging_sql(folder))
    return folder


def catalog_host(url: str | None = None) -> str:
    from ingestion.common import r2

    return urlsplit(url or r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")).netloc


# One row per method and URL (query cut off) of the requests to the catalog host; the dbt hook writes the same rows.
REQUESTS_SQL = """
select request.type as method, regexp_extract(request.url, '^[^?]*') as url, count(*) as requests
from duckdb_logs_parsed('HTTP')
where regexp_extract(request.url, '^[a-z]+://([^/?]+)', 1) = ?
group by all
"""


def classify(rows) -> dict[str, int]:
    """{kind: requests} from (method, url, requests) rows, kinds as r2.catalog_call_kind."""
    from ingestion.common import r2

    out: dict[str, int] = {}
    for method, url, n in rows:
        kind = r2.catalog_call_kind(str(method or ""), urlsplit(str(url)).path)
        out[kind] = out.get(kind, 0) + int(n)
    return out


def duckdb_requests(con, url: str | None = None) -> dict[str, int]:
    """DuckDB's requests to the catalog host so far, by kind; added to r2.DUCKDB_CATALOG_CALLS by the caller."""
    return classify(con.execute(REQUESTS_SQL, [catalog_host(url)]).fetchall())


def logged_requests(path: Path, url: str | None = None) -> dict[str, int]:
    """DuckDB's requests to the catalog host in the HTTP log another process wrote to the folder ``path`` (dbt,
    warehouse/dbt_http_log.py), by kind; {} without the log. Opening the same folder reads the entries written. The
    folder must hold one process's log (build.py empties it before each dbt command): a second process's context ids
    start again and would count its rows twice."""
    if not (path / "duckdb_log_entries.csv").exists():
        return {}
    import duckdb

    con = duckdb.connect(":memory:")
    try:
        con.execute(http_logging_sql(path))
        return duckdb_requests(con, url)
    finally:
        con.close()
