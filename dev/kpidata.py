import json

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse import seed_rows

licensed = {r["source_key"] for r in seed_rows.rows("source") if r["licence_key"] not in ("", "unresolved")}
rows = catalog().load_table(("gold", "kpi_dimension")).scan(
    selected_fields=("kpi_key", "source_system", "first_date", "last_date")
).to_arrow().to_pylist()
out: dict[str, list] = {}
for row in rows:
    if row["source_system"] not in licensed:
        continue
    first, last = str(row["first_date"])[:4], str(row["last_date"])[:4]
    seen = out.setdefault(row["kpi_key"], [first, last])
    seen[0], seen[1] = min(seen[0], first), max(seen[1], last)
items = [f"{k}:{a}:{b}" for k, (a, b) in sorted(out.items())]
for start in range(0, len(items), 60):
    annotate("notice", f"kpidata{start:03d}", " ".join(items[start : start + 60]))
