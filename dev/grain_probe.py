"""One-off: row and file counts of the tables without a grain check (metadata only). Not for merge."""
import json

from ingestion.common import r2

NAMES = ["dbw_observations", "eurostat_codes", "eurostat_dimensions", "eurostat_observations",
         "opendata_locations", "opendata_organizations", "opendata_people", "prg_units", "wdi_observations"]
catalog = r2.catalog()
out = {}
for name in NAMES:
    summary = catalog.load_table(("silver", name)).current_snapshot().summary
    out[name] = {k: summary[k] for k in ("total-records", "total-data-files", "total-files-size") if summary[k]}
print("::notice title=grain sizes::" + json.dumps(out))
