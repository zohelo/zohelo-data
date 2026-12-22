"""One-off: count rows that repeat the grain of the tables without a duplicate check (read-only). Not for merge."""
import json
import random

from ingestion.common import r2
from warehouse.entity import _connect, _remote

SMALL = {
    "eurostat_codes": "agency_id, codelist_id, codelist_version, code",
    "eurostat_dimensions": "dataset_id, dimension_id",
    "prg_units": "layer, teryt_code",
    "wdi_observations": "economy_code, indicator_code, year",
}
DBW = ", ".join(["entity_id", "indicator_id", "section_id", "period_id", "presentation_id", "year"]
                + [f"dimension_{i}_id, position_{i}_id" for i in range(1, 10)])
EUROSTAT = "dataset_id, freq_code, unit_code, geo_code, time_period, breakdown_codes"
PER_FILE = {"dbw_observations": DBW, "eurostat_observations": EUROSTAT}
OPENDATA = ["opendata_locations", "opendata_organizations", "opendata_people"]

catalog = r2.catalog()
con = _connect("12GB", "/tmp/spill")
_remote(con)
con.execute("SET preserve_insertion_order = false")


def files(name):
    return sorted((t.file.file_path, t.file.record_count) for t in catalog.load_table(("silver", name)).scan().plan_files())


def repeated(paths, key):
    listed = ", ".join(f"'{p}'" for p in paths)
    return con.execute(f"SELECT coalesce(sum(n), 0), coalesce(sum(n - 1), 0) FROM (SELECT count(*) n FROM "
                       f"read_parquet([{listed}]) GROUP BY {key})").fetchone()


def report(name, value):
    print(f"::notice title=grain {name}::" + json.dumps(value, default=int), flush=True)


for name, key in SMALL.items():
    rows, extra = repeated([p for p, _ in files(name)], key)
    report(name, {"rows": rows, "repeated": extra})
random.seed(1)
for name, key in PER_FILE.items():
    every = [f for f in files(name) if f[1] <= 30_000_000]
    picked = random.sample(every, min(150, len(every))) + sorted(every, key=lambda f: -f[1])[:5]
    rows = extra = 0
    bad = []
    for path, _ in picked:
        n, e = repeated([path], key)
        rows, extra = rows + n, extra + e
        if e:
            bad.append([path.rsplit("/", 2)[-2:], int(e)])
    report(name, {"files_checked": len(picked), "files_all": len(every), "rows": rows, "repeated": extra, "bad": bad[:5]})
for name in OPENDATA:
    listed = ", ".join(f"'{p}'" for p, _ in files(name))
    rows, distinct = con.execute(f"SELECT count(*), count(DISTINCT hash(entity, record_id)) FROM read_parquet([{listed}])").fetchone()
    report(name, {"rows": rows, "repeated": rows - distinct})
