import json
from pathlib import Path

from dbt.cli.main import dbtRunner

from ingestion.common.report import annotate
from warehouse import build

project = str(Path(build.__file__).parent)
res = dbtRunner().invoke(
    ["show", "--select", "kpi_value_range", "--limit", "1000", "--target", "prod",
     "--project-dir", project, "--profiles-dir", project, "--vars", json.dumps({"topics": build.TOPICS, "waiting_blocks": ["poc_build_senat"]})]
)
if not res.success:
    raise SystemExit(f"dbt show failed: {res.exception or res.result}")
table = res.result.results[0].agate_table
groups: dict[tuple, list] = {}
for row in table.rows:
    r = {k.lower(): row[k] for k in table.column_names}
    key = (r["concept_key"], r["source_system"], r["measure_key"], str(r["value_min"]), str(r["value_max"]))
    groups.setdefault(key, []).append((float(r["value"]), r["geography_key"], str(r["date_key"])))
lines = [
    f"{'|'.join(k)} n={len(v)} low={min(v)} high={max(v)} geos={len({x[1] for x in v})}"
    for k, v in sorted(groups.items())
]
annotate("notice", "rows", str(len(table.rows)))
for i in range(0, len(lines), 8):
    annotate("notice", f"kv{i:03d}", "\n".join(lines[i : i + 8]))
