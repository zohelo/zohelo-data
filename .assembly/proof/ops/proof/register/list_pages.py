"""Scenario check of SRC-013: the pages of four sources name their lists as DIM-018 calls them.

Written by the architect before the change. The texts of the four pages are ready in .assembly/proof/docs/sources/.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["teryt_locality", "prng_object", "dim_protected_area", "wody_polskie_apgw_planning_unit"]
TEXTS = {
    "docs/sources/gus_teryt.md": Text(
        ["gold.dim_gus_teryt_locality"],
    ),
    "docs/sources/gugik_prng.md": Text(
        ["gold.dim_gugik_prng_object"],
    ),
    "docs/sources/gdos_crfop.md": Text(
        ["gold.dim_gdos_crfop_protected_area"],
    ),
    "docs/sources/wody_polskie_apgw.md": Text(
        ["gold.dim_wody_polskie_apgw_planning_unit"],
    ),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("SRC-013", OLD, TEXTS, results=("0 matches", "named")))
