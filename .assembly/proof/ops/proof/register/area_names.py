"""Scenario check of SRC-014: the settings of the sources of borders and of Wikidata name the tables that DIM-017 left.

Written by the architect before the change.

    gugik_prg.yaml   in the list `gold`, gold.bridge_geography_neighbour takes the place of gold.geo_unit and
                     gold.geo_neighbour
    wikidata.yaml    the list `gold` says gold.dim_geography, because the facts of Wikidata are columns there, and the
                     line geo_unit_wikidata of `full_rebuild` goes
    docs/sources/wikidata.md    its text is ready in .assembly/proof/docs/sources/

Everything else in the two files with settings stays.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["geo_unit", "geo_unit_wikidata", "geo_neighbour"]
TEXTS = {
    "ingestion/sources/gugik_prg.yaml": Text(
        ["gold.bridge_geography_neighbour"],
        tables=["gold_stage.build_prg", "gold_stage.prg_address_counts"],
        limits={"prg_units": 200000, "poc_build_prg": 8700, "poc_prg_address_counts": 4400},
    ),
    "ingestion/sources/wikidata.yaml": Text(
        ["gold.dim_geography"],
        limits={"wikidata_statements": 47000, "wikidata_terc_attributes": 40000},
    ),
    "docs/sources/wikidata.md": Text(
        ["gold.dim_geography"],
    ),
}
PROVES = [*TEXTS]
# models that are removed: their limit of rows goes too
GONE = {"ingestion/sources/wikidata.yaml": ["geo_unit_wikidata"]}

if __name__ == "__main__":
    raise SystemExit(prove("SRC-014", OLD, TEXTS, results=("0 matches", "named"), gone=GONE))
