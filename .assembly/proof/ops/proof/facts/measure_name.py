"""Scenario check of FACTS-033: the page about loaded sources says where the working list of measures stands.

Written by the architect before the change. The text of docs/gold-coverage.md is ready in .assembly/proof/docs/.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

TEXTS = {"docs/gold-coverage.md": Text(["gold_stage.dim_measure"])}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-033", ["gold.dim_measure"], TEXTS, results=("0 matches", "named")))
