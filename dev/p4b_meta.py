"""Read-only Dev probe (#3670): what Eurostat dataset PRESERVE holds (withdrawn from dissemination, so not in the
API or the table of contents): its structure items in bronze.eurostat_structure_items and its Gold series. Nothing
is written. Deleted before the merge."""

from __future__ import annotations

import json
import sys

from ingestion.common.report import annotate
from ops import gold_keys


def main() -> int:
    notes: dict = {}
    con = gold_keys.connect()
    try:
        for name, sql in (
            (
                "structure items",
                "select artefact, artefact_id, item_id, json_extract_string(names_json, '$.en') "
                "from r2.bronze.eurostat_structure_items where upper(dataset_id) = 'PRESERVE' "
                "and artefact <> 'code' order by 1, 2, 3 limit 100",
            ),
            (
                "codes used",
                "select artefact_id, item_id, json_extract_string(names_json, '$.en') "
                "from r2.bronze.eurostat_structure_items where upper(dataset_id) = 'PRESERVE' and artefact = 'code' "
                "order by 1, 2 limit 200",
            ),
            (
                "bronze dimensions",
                "select series_dimensions, count(*), min(series_key), max(series_key), "
                "list(distinct split_part(series_key, ',', 1))[1:20], "
                "list(distinct split_part(series_key, ',', 2))[1:20], "
                "list(distinct split_part(series_key, ',', 3))[1:20] "
                "from r2.bronze.eurostat_observations where dataset_id in ('PRESERVE', 'preserve') group by 1",
            ),
            (
                "acs code list",
                "select codelist_id, code, name_en, dataset_count from r2.silver.eurostat_codes "
                "where upper(codelist_id) = 'ACS' order by 2",
            ),
            (
                "datasets with dimension acs",
                "select d.dataset_id, f.name_en from r2.silver.eurostat_dimensions as d "
                "left join r2.silver.eurostat_dataflows as f using (dataset_id) "
                "where lower(d.dimension_id) = 'acs' order by 1 limit 50",
            ),
            (
                "bronze acs codes",
                "select split_part(series_key, ',', 4), count(*) from r2.bronze.eurostat_observations "
                "where dataset_id in ('PRESERVE', 'preserve') group by 1 order by 1",
            ),
            (
                "gold measures",
                "select * from r2.gold.eurostat_measures where block_id ilike 'preserve'",
            ),
        ):
            try:
                notes[name] = [list(r) for r in con.execute(sql).fetchall()]
            except Exception as exc:
                notes[name] = f"error {type(exc).__name__}: {str(exc)[:300]}"
    finally:
        con.close()
    print(json.dumps(notes, default=str, indent=1))
    annotate("notice", "p4b meta", notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
