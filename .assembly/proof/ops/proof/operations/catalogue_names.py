"""Scenario check of OPER-043: the shared settings name the two tables about our tables as CAT-008 calls them.

Written by the architect before the change. In the list `gold` of warehouse/warehouse.yaml meta.dataset takes the place
of gold.dim_dataset and meta.dimension_usage that of gold.dim_dimension. Everything else stays, also the two lines of
`full_rebuild`: they stand under the names of the model files, and these stay.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["dim_dataset", "dim_dimension"]
TEXTS = {
    "warehouse/warehouse.yaml": Text(
        ["meta.dataset", "meta.dimension_usage"],
        tables=["gold.coverage", "gold.dimension", "gold.dimension_alias", "gold.bridge_kpi_measure"],
        limits={"dim_dataset": 40000, "dim_dimension": 1000, "kpi_dimension": 10000},
    ),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-043", OLD, TEXTS, results=("0 matches", "named")))
