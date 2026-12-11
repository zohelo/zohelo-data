"""dbt-duckdb plugin (warehouse/profiles.yml `plugins`): turns on DuckDB's HTTP log when dbt opens the database,
before the profile's ATTACH of the R2 Data Catalog, so every catalog request of a dbt command is in the log (#3695).

The on-run-end hook `catalog_requests_log` (warehouse/macros/catalog_requests_log.sql) writes the requests to the
catalog host to the file warehouse/build.py names, which adds them to the activity's catalog count and budget
(ingestion/common/catalog_budget.py). DuckDB keeps the log in memory for the dbt command (one row per request).
"""

from __future__ import annotations

from dbt.adapters.duckdb.plugins import BasePlugin


class Plugin(BasePlugin):
    def configure_connection(self, conn) -> None:
        conn.execute("CALL enable_logging('HTTP')")
