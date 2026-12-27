"""Scenario check of FACTS-032: the texts about Gold name lists, areas, companies and measures as of now.

Written by the architect before the change. The text of docs/model.md is ready in .assembly/proof/docs/. In
the two other files one name changes:

    _gdos_crfop.yml   the description says `Gold dimension dim_gdos_crfop_protected_area`; the name of the model,
                      poc_dim_protected_area, stays
    ms_krs.sql        the comment at the top names gold_stage.build_ms_krs and gold.dim_organisation instead of
                      gold.build_ms_krs and gold.krs_entity
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = [
    "teryt_locality",
    "prng_object",
    "dim_protected_area",
    "wody_polskie_apgw_planning_unit",
    "geo_unit",
    "geo_unit_wikidata",
    "geo_neighbour",
    "krs_entity",
    "company_uk_poland_origin",
    "gold.dim_measure",
    "gold.build_ms_krs",
]
TEXTS = {
    "docs/model.md": Text(
        [
            "bridge_geography_neighbour",
            "dim_gus_teryt_locality",
            "dim_gugik_prng_object",
            "dim_gdos_crfop_protected_area",
            "dim_wody_polskie_apgw_planning_unit",
            "gold_stage.dim_measure",
        ],
    ),
    "warehouse/models/gold/_gdos_crfop.yml": Text(
        ["dim_gdos_crfop_protected_area", "poc_dim_protected_area"],
    ),
    "warehouse/macros/sources/ms_krs.sql": Text(
        ["gold.dim_organisation", "gold_stage.build_ms_krs"],
    ),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-032", OLD, TEXTS, results=("0 matches", "named")))
