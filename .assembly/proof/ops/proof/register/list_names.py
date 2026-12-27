"""Scenario check of SRC-012: the settings of four sources name their lists as DIM-018 calls them.

Written by the architect before the change. In the list `gold` of each file one name changes:

    gold.teryt_locality                          gold.dim_gus_teryt_locality
    gold.prng_object                             gold.dim_gugik_prng_object
    gold.dim_protected_area                      gold.dim_gdos_crfop_protected_area
    gold.wody_polskie_apgw_planning_unit         gold.dim_wody_polskie_apgw_planning_unit

The comment in gus_teryt.yaml that names the first one gets the new name too. Everything else stays, also the lines of
`full_rebuild`: they stand under the names of the model files, and these stay.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["teryt_locality", "prng_object", "dim_protected_area", "wody_polskie_apgw_planning_unit"]
TEXTS = {
    "ingestion/sources/gus_teryt.yaml": Text(
        ["gold.dim_gus_teryt_locality"],
        tables=["gold_stage.build_gus_teryt"],
        limits={"teryt_simc": 300000, "teryt_terc": 20000, "poc_build_gus_teryt": 27000, "teryt_locality": 153000},
    ),
    "ingestion/sources/gugik_prng.yaml": Text(
        ["gold.dim_gugik_prng_object"],
        tables=["gold_stage.build_gugik_prng"],
        limits={
            "prng_objects": 390000,
            "prng_object_gminas": 400000,
            "poc_build_gugik_prng": 52000,
            "prng_object": 390000,
        },
    ),
    "ingestion/sources/gdos_crfop.yaml": Text(
        ["gold.dim_gdos_crfop_protected_area"],
        limits={"gdos_crfop_protected_areas": 17000, "poc_dim_protected_area": 17000},
    ),
    "ingestion/sources/wody_polskie_apgw.yaml": Text(
        ["gold.dim_wody_polskie_apgw_planning_unit"],
        tables=[
            "gold_stage.build_wody_polskie_apgw",
            "gold.wody_polskie_apgw_surface_water_body",
            "gold.wody_polskie_apgw_groundwater_body",
        ],
        limits={
            "wody_polskie_apgw_surface_water_bodies": 6400,
            "wody_polskie_apgw_groundwater_bodies": 260,
            "wody_polskie_apgw_planning_units": 65,
            "poc_build_wody_polskie_apgw": 170,
            "wody_polskie_apgw_surface_water_body": 6400,
            "wody_polskie_apgw_groundwater_body": 260,
            "wody_polskie_apgw_planning_unit": 65,
        },
    ),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("SRC-012", OLD, TEXTS, results=("0 matches", "named")))
