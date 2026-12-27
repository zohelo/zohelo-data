"""Scenario check of PUBL-018: the description of the published files names the tables of areas and measures of now.

Written by the architect before the change. The text of docs/published.md is ready in .assembly/proof/docs/.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["geo_unit", "geo_neighbour", "gold.dim_measure"]
TEXTS = {
    "docs/published.md": Text(
        ["gold.bridge_geography_neighbour", "gold.dim_geography", "gold_stage.dim_measure"],
    ),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("PUBL-018", OLD, TEXTS, results=("0 matches", "named")))
