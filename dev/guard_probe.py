"""One-off: prove the catalog budget counts DuckDB and pyiceberg requests on live R2 (read-only). Not for merge."""

import json

from ingestion.common import catalog_budget, r2
from ops.gold_keys import connect

con = connect()
try:
    tables = con.execute("SELECT count(*) FROM (SHOW ALL TABLES) WHERE database = 'r2'").fetchone()[0]
finally:
    counts = catalog_budget.duckdb_requests(con)
    r2.add_catalog_calls(counts, duckdb=True)
    con.close()
namespaces = r2.catalog().list_namespaces()
state, etag = catalog_budget.R2Store().read()
print("::notice title=guard probe::" + json.dumps({"tables": tables, "namespaces": len(namespaces), "duckdb": counts,
                                                    "state_before": state, "etag": bool(etag)}))
