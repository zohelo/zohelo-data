"""Scenario check of EXPL-019: what exists for a measure.

Written by the architect before the code. For every line of measures() (.assembly/agreed/warehouse/explorer/
measures_file.py) the step writes one file, BLOCKS + line["block"] + ".json", as plain JSON (ensure_ascii=False, no
blanks between the parts, ContentType "application/json"). Its names are those of Block in
.assembly/agreed/portal/app/src/explorer/measure/load.ts. warehouse/explorer/blocks_file.py:

    main() -> int
        Asks for the tables with r2.catalog() and for the files with r2.storage_client() (from ingestion.common import
        r2). It prints "<n> blocks, <m> written, <k> removed" and answers 0.
      files       the data files of line["table"] that hold the measures of the line (its "keys"): the answer of
                  table.scan(row_filter=In("measure_key", [...])).plan_files(), .file.file_path without "s3://<bucket>/"
                  as "key" and .file.file_size_in_bytes as "bytes", in the order of the keys.
      unchanged   _control/explorer_blocks.json keeps for every block a mark, the sha256 of the line without "checked"
                  and of the keys of its files. With the same mark the values are not read and the file is not written.
                  A block that is no longer in the list loses its file and its mark.
      else        it reads the rows of these measures from line["table"] (measure_key, geography_key, date_key,
                  breakdown_sk).
        measure, publisher, loaded   "id" and "publisher" of the line; the newest line["keys"][key]["checked"]
        definition_en, link, terms   description, link and terms of the entry in meta.catalogue_entry; definition_pl of
                  a KPI from the lists warehouse/seed_rows/kpi/*.csv, "" for a measure
        areas     the places with a value, from gold.dim_geography, in the order country, voivodeship, county, commune,
                  all others, then by key. level as in the list of measures, another level_name as it is; parent is
                  wojewodztwo_key of a county or commune, else ""
        periods   those with a value, by the frequency of the line: "2024", "2024-S1", "2024-Q3", "2024-11", a week, day
                  or hour as the day "2024-11-05"; the newest last
        breakdowns   one for every slot of gold.dim_breakdown_slot that has a code in gold.dim_breakdown for these rows;
                  name is promoted_to, or dimension_id when it is empty; its names from warehouse/seeds/dimension.csv,
                  else the name itself. members: the codes with a value, by code; names of sex from
                  warehouse/seeds/sex.csv by conformed_key, others the label of gold.dim_breakdown_member in both
                  languages. total: the member with is_total, "" when there is none
        keys      the measures of the line, for a KPI those of the first name in "sources", each with ratio of
                  gold.bridge_kpi_measure (1 for a measure, and when ratio is empty)
        combinations   every breakdown_sk of these rows as text to its members by the names above, {} when all slots are
                  empty
        limits    a member that has no value in the first or last period of the measure: "sex=M" to its own first and
                  last period

warehouse/explorer/steps.yaml:
    explorer.blocks_file: {run: "warehouse.explorer.blocks_file:main", after: explorer.measures_file}
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.explorer_gold import BIRTHS, NEWEST, gold
from ops.proof.worlds.explorer_blocks_file import block

PROVES = ["warehouse/explorer/blocks_file.py", "warehouse/explorer/steps.yaml"]


def main() -> int:
    """All scenarios of EXPL-019."""
    cases = Cases()

    def named() -> dict[str, Any]:
        found = block(gold())
        found["areas"], found["periods"] = found["areas"][5], [found["periods"][0], found["periods"][-1]]
        size, key = found["files"][0]["bytes"], found["files"][0]["key"]
        found["files"] = [size, key.startswith("04_gold/curated/BIRTHS/made.") and key.endswith(".parquet")]
        return found

    cases.same(
        "S-EXPL-019-1",
        "every name of the file",
        found=named,
        expected={"measure": BIRTHS, "definition_pl": "", "definition_en": "", "publisher": "GUS", "loaded": NEWEST}
        | {"link": "https://stat.gov.pl", "terms": "Free to use with the name of GUS.", "limits": {}}
        | {"periods": ["2016", "2025"], "files": [1000 + 10 * 320, True]}
        | {
            "breakdowns": [
                {"name": "sex", "name_pl": "Płeć", "name_en": "Sex", "total": ""}
                | {
                    "members": [
                        {"key": "F", "name_pl": "kobiety", "name_en": "female"},
                        {"key": "M", "name_pl": "mężczyźni", "name_en": "male"},
                    ]
                }
            ]
        }
        | {"keys": {BIRTHS: 1}, "combinations": {"2": {"sex": "F"}, "3": {"sex": "M"}}}
        | {
            "areas": {"key": "TERC:12", "name_pl": "Województwo 12", "name_en": "Voivodeship 12"}
            | {"level": "voivodeship", "parent": ""}
        },
    )

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
