"""P4 PR 6 probe (#3683, deliverable #3665): read-only listing of the production subject facts gold.fact_* (names,
schema, snapshot, rows and files per feed from the file lists only). Writes nothing. Deleted before merge.

python -m dev.p6_probe
"""

from __future__ import annotations

import json
import sys

from ingestion.common.r2 import catalog


def note(title: str, data, level: str = "notice") -> None:
    text = json.dumps(data, separators=(",", ":"), default=str)
    print(text, flush=True)
    for i in range(0, max(len(text), 1), 3800):
        print(f"::{level} title={title}{'' if i == 0 else f' ({i // 3800 + 1})'}::{text[i : i + 3800]}", flush=True)


def main() -> int:
    from pyiceberg.expressions import StartsWith

    from warehouse import observations as ob

    cat = catalog()
    names = set(ob.fact_names())
    listed = sorted(n for _, n in cat.list_tables("gold") if n.startswith("fact_"))
    facts = [n for n in listed if n in names]
    expected = [(c, t.lower()) for c, t in ob.FACT_COLUMNS]
    out, schemas = {}, {}
    for name in facts:
        table = cat.load_table(("gold", name))
        snap = table.current_snapshot()
        cols = [(f.name, str(f.field_type)) for f in table.schema().fields]
        schemas.setdefault(json.dumps(cols), []).append(name)
        planned = list(table.scan(row_filter=StartsWith("gold_block", "curated:")).plan_files())
        curated = sum(t.file.record_count for t in planned)
        files_curated = len(planned)
        out[name] = {
            "rows": int(snap.summary.additional_properties.get("total-records", 0)) if snap else 0,
            "files": int(snap.summary.additional_properties.get("total-data-files", 0)) if snap else 0,
            "curated_rows": curated,
            "curated_files": files_curated,
        }
    note("p6 facts listed", {"gold fact_* tables": listed, "not subject facts": sorted(set(listed) - set(facts))})
    note("p6 subject facts", out)
    note("p6 schemas", {"expected": expected, "schemas": [[json.loads(k), v] for k, v in schemas.items()]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
