"""Dev probe (read-only): the heading rows of the two ICD-10 condition tables of cez_care_reports (PLS-040).

Reads production bronze.cez_care_reports_cells for conditions_children_d* and conditions_adults_d*: every cell in the
rows above and including the heading row (first cell "Kod powiatu"/"Powiat"), and the POLSKA row of the newest
dataset, and production silver.cez_care_values row counts. Writes nothing. At most 10 annotations. Deleted before merge.

python -m dev.cez_conditions_probe
"""

from __future__ import annotations

import collections
import re

from pyiceberg.expressions import In

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

DATASETS = ["2108", "3399", "3400", "4610", "20654"]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("_", " ")).strip()


def main() -> None:
    cat = catalog()
    ents = [f"{t}_d{d}" for t in ("conditions_children", "conditions_adults") for d in DATASETS]
    data = (
        cat.load_table(("bronze", "cez_care_reports_cells"))
        .scan(
            row_filter=In("entity", ents),
            selected_fields=("entity", "row_number", "column_number", "value_text", "source_version"),
        )
        .to_arrow()
        .to_pylist()
    )
    by = collections.defaultdict(list)
    for r in data:
        by[r["entity"]].append(r)
    heads = {}
    above = {}
    pl = {}
    for e, rows in by.items():
        newest = max(r["source_version"] for r in rows)
        rows = [r for r in rows if r["source_version"] == newest]
        hr = min(
            r["row_number"]
            for r in rows
            if r["column_number"] == 1 and norm(r["value_text"]).lower() in ("kod powiatu", "powiat")
        )
        cells = {(r["row_number"], r["column_number"]): r["value_text"] for r in rows}
        heads[e] = {c: norm(v) for (rr, c), v in cells.items() if rr == hr}
        above[e] = {
            rr: {c: norm(v)[:70] for (r2, c), v in cells.items() if r2 == rr}
            for rr in sorted({k[0] for k in cells if k[0] < hr})
        }
        plrow = next((rr for (rr, c), v in cells.items() if c == 1 and norm(v).lower() == "polska"), None)
        pl[e] = {c: v for (rr, c), v in cells.items() if rr == plrow}
    out = []
    alld = {}
    for t in ("conditions_children", "conditions_adults"):
        e = f"{t}_d20654"
        h = heads[e]
        short = {c: (v if len(v) <= 62 else v[:24] + "~" + v[-37:]) for c, v in h.items()}
        out.append((f"{t} 2023 headings", "|".join(f"{c}:{short[c]}" for c in sorted(short))))
        out.append(
            (
                f"{t} 2023 rows above + PL",
                {
                    "above": {r: " | ".join(f"{c}:{v}" for c, v in sorted(cs.items())) for r, cs in above[e].items()},
                    "PL": " ".join(f"{c}={pl[e][c]}" for c in sorted(pl[e]))[:1500],
                },
            )
        )
        diffs = {}
        for d in DATASETS[:-1]:
            o = heads[f"{t}_d{d}"]
            diffs[d] = {
                "cols": len(o),
                "differ": [
                    f"{c}:{o.get(c, '')[:60]}"
                    for c in sorted(set(o) | set(h))
                    if o.get(c, "").lower() != h.get(c, "").lower()
                ][:12],
                "above_rows": {r: len(cs) for r, cs in above[f"{t}_d{d}"].items()},
            }
        alld[t] = diffs
    try:
        snap = cat.load_table(("silver", "cez_care_values")).current_snapshot()
    except Exception as exc:
        snap = None
        alld["silver_error"] = type(exc).__name__
    out.append(
        ("other years vs 2023, silver", {"diffs": alld, "silver_rows": snap.summary["total-records"] if snap else None})
    )
    for title, payload in out:
        if isinstance(payload, str):
            for i in range(0, len(payload), 3700):
                annotate("notice", f"{title} [{i // 3700}]", payload[i : i + 3700])
        else:
            annotate("notice", title, payload)


if __name__ == "__main__":
    import traceback

    try:
        main()
    except Exception:
        annotate("error", "probe failed", traceback.format_exc()[-3500:])
        raise
