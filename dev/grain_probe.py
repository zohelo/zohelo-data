"""One-off: time the loaders' grain check on the largest file of each big table. Not for merge."""
import json
import time

from ingestion.common import r2
from warehouse.entity import _connect, _remote

KEYS = {
    "dbw_observations": ["entity_id", "indicator_id", "section_id", "period_id", "presentation_id", "year"]
    + [f"dimension_{i}_id" for i in range(1, 10)] + [f"position_{i}_id" for i in range(1, 10)],
    "eurostat_observations": ["dataset_id", "freq_code", "unit_code", "geo_code", "time_period", "breakdown_codes"],
}

catalog = r2.catalog()
for name, key in KEYS.items():
    tasks = catalog.load_table(("silver", name)).scan().plan_files()
    largest = max((t.file for t in tasks), key=lambda f: f.record_count)
    con = _connect("10GB", "/tmp/spill")
    _remote(con)
    start = time.time()
    try:
        keys = con.execute(f"SELECT count(*) FROM (SELECT DISTINCT {', '.join(key)} "
                           f"FROM read_parquet('{largest.file_path}'))").fetchone()[0]
        out = {"rows": largest.record_count, "repeated": largest.record_count - keys}
    except Exception as error:  # the answer wanted is whether it runs at all
        out = {"rows": largest.record_count, "error": str(error)[:300]}
    out["seconds"] = round(time.time() - start)
    print(f"::notice title=grain largest {name}::" + json.dumps(out), flush=True)
    con.close()
