"""Scenario check of SRC-015: two sources of companies no longer name the tables that FACTS-029 removes.

Written by the architect before the change.

    companies_house.yaml   gold.company_uk_poland_origin leaves the list `gold`, and its line leaves `full_rebuild`
    ms_krs.yaml            gold.krs_entity leaves the list `gold`, and its line leaves `full_rebuild`
    docs/sources/companies_house.md, docs/sources/ms_krs.md    their texts are ready in .assembly/proof/docs/sources/

The companies stand in the shared list gold.dim_organisation, which belongs to no single source: warehouse/declared.py
finds it from the program files, so the settings do not name it. Everything else in the two files with settings stays.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["company_uk_poland_origin", "krs_entity"]
TEXTS = {
    "ingestion/sources/companies_house.yaml": Text(
        ["gold_stage.build_companies_house"],
        tables=["gold_stage.build_companies_house"],
        limits={"poc_build_companies_house": 1000},
    ),
    "ingestion/sources/ms_krs.yaml": Text(
        ["gold_stage.build_ms_krs"],
        tables=["gold_stage.build_ms_krs"],
        limits={"ms_krs_entities": 48000, "poc_build_ms_krs": 150000},
    ),
    "docs/sources/companies_house.md": Text(
        ["gold.dim_organisation"],
    ),
    "docs/sources/ms_krs.md": Text(
        ["gold.dim_organisation"],
    ),
}
PROVES = [*TEXTS]
# models that are removed: their limit of rows goes too
GONE = {
    "ingestion/sources/companies_house.yaml": ["company_uk_poland_origin"],
    "ingestion/sources/ms_krs.yaml": ["krs_entity"],
}

if __name__ == "__main__":
    raise SystemExit(prove("SRC-015", OLD, TEXTS, results=("0 matches", "named"), gone=GONE))
