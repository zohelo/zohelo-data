"""Read-only probe (reliability): Bronze and Silver tables that exist with 0 rows or no snapshot in production.

Metadata only (snapshot summaries), no data scan, no writes. Deleted with the test/ branch.
"""

from __future__ import annotations

import json

from ingestion.common.bronze_files import retry
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate


def main() -> int:
    cat = catalog()
    empty, total = {}, 0
    for ns in ("bronze", "silver"):
        for ident in retry(lambda ns=ns: cat.list_tables(ns), f"list {ns}"):
            total += 1
            table = retry(lambda ident=ident: cat.load_table(ident), f"load {ident}")
            snap = table.current_snapshot()
            rows = int((snap.summary or {}).get("total-records") or 0) if snap is not None else None
            if not rows:
                empty[".".join(ident)] = "no snapshot" if snap is None else 0
    text = json.dumps(empty, ensure_ascii=False)
    print(f"### tables checked {total}, empty {len(empty)}: {text}", flush=True)
    names = sorted(empty)
    for i in range(0, len(names), 60):
        annotate("notice", f"empty bronze/silver tables {i // 60 + 1}", {n: empty[n] for n in names[i : i + 60]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
