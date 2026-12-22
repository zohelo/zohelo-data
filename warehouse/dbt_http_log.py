"""dbt-duckdb plugin (warehouse/profiles.yml `plugins`): turns on DuckDB's HTTP log when dbt opens the database,
before the profile's ATTACH of the R2 Data Catalog, so every catalog request of a dbt command is in the log (#3695).

The log goes to files in the folder warehouse/build.py names (ZOHELO_DUCKDB_HTTP_LOG), not to memory: a big build
logs every data-file range read. After the command build.py reads the requests to the catalog host from that folder
(catalog_budget.logged_requests) and adds them to the activity's catalog count and budget. No dbt macro or hook is
involved, so the shared build digest (warehouse/changed.py) and every model's fingerprint stay as they are. Without
the folder (dbt parse, a local run) nothing is logged.
"""

from __future__ import annotations

import os

from dbt.adapters.duckdb.plugins import BasePlugin

from ingestion.common import catalog_budget


class Plugin(BasePlugin):
    def configure_connection(self, conn) -> None:
        folder = os.environ.get(catalog_budget.HTTP_LOG_ENV, "")
        if folder:
            conn.execute(catalog_budget.http_logging_sql(folder))
