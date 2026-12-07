"""Dev probe 3 (read-only, gold lane): do the grain_check duplicates of 26 Nov (gus_dbw 507_870_93_1, gus_bdl P2692
and P2721) sit in the production facts, and on which dates. Writes nothing. Deleted before merge.

python -m dev.gold_stage_probe3
"""

from __future__ import annotations

import duckdb
from pyiceberg.expressions import In

from dev.gold_stage_probe import note
from ingestion.common.r2 import catalog

BLOCKS = ["507_870_93_1", "P2692", "P2721"]


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    for fact in ("fact_monthly", "fact_quarterly", "fact_annual"):
        try:
            t = cat.load_table(("gold", fact))
            con.register(
                "f",
                t.scan(
                    row_filter=In("block_id", BLOCKS),
                    selected_fields=("series_key", "date_key", "value", "block_id", "period_label", "source_version"),
                ).to_arrow(),
            )
            note(
                f"stage3 {fact}",
                {
                    "rows": q("select block_id, count(*), min(date_key), max(date_key) from f group by 1"),
                    "dupes": q(
                        "select block_id, count(*), sum(n), (list(distinct date_key))[1:8], (list(distinct pl))[1:8] from ("
                        "select block_id, series_key, date_key, count(*) n, list(distinct period_label) pl from f "
                        "group by all having count(*) > 1) group by 1"
                    ),
                    "sample": q(
                        "select series_key, date_key, list(value order by value)[1:6], list(distinct period_label), "
                        "list(distinct source_version) from f group by 1, 2 having count(*) > 1 limit 3"
                    ),
                },
            )
            con.unregister("f")
        except Exception as exc:
            note(f"stage3 {fact} failed", repr(exc)[:500])


if __name__ == "__main__":
    main()
