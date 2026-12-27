"""Scenario check of OPER-040: the shared settings name the tables that DIM-017 and DIM-024 left.

Written by the architect before the change. In warehouse/warehouse.yaml:

    in the list `gold`      gold.bridge_geography_neighbour takes the place of gold.geo_unit and gold.geo_neighbour,
                            and gold_stage.dim_measure that of gold.dim_measure; the comment behind the first says what
                            it is: pairs of neighbouring areas
    in `full_rebuild`       the line geo_unit goes, because the model is removed; geo_neighbour and poc_dim_measure
                            stay, because these are names of model files; the comment of measure_name says
                            gold_stage.dim_measure

Everything else stays. The text of docs/operating.md is ready in .assembly/proof/docs/.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["geo_unit", "geo_neighbour", "gold.dim_measure"]
TEXTS = {
    "warehouse/warehouse.yaml": Text(
        ["gold.bridge_geography_neighbour", "gold_stage.dim_measure"],
        tables=[
            "gold.dim_geography",
            "gold.measure_catalog",
            "gold.dim_indicator",
            "gold.coverage",
            "gold.bridge_kpi_measure",
            "gold.dim_series",
        ],
        limits={"geo_neighbour": 25000, "poc_dim_measure": 40000, "measure_name": 100000},
    ),
    "docs/operating.md": Text(
        ["gold_stage.dim_measure"],
    ),
}
PROVES = [*TEXTS]
GONE = {"warehouse/warehouse.yaml": ["geo_unit"]}  # models that are removed: their limit of rows goes too

if __name__ == "__main__":
    raise SystemExit(prove("OPER-040", OLD, TEXTS, results=("0 matches", "named"), gone=GONE))
