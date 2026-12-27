"""Scenario check of SRC-016: settings and page of dane.gov.pl name the list of its datasets as CAT-008 calls it.

Written by the architect before the change. Both texts are finished: the settings and the change of the page wait beside
this check and are put in place by the assembly line, so no model writes them. In both gold.dim_dane_gov_pl_dataset
takes the place of gold.open_data_datasets_pl. The limit of rows stays under the name of the model file.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["open_data_datasets_pl"]
TEXTS = {
    "ingestion/sources/dane_gov_pl.yaml": Text(
        ["gold.dim_dane_gov_pl_dataset"],
        tables=["gold_stage.build_dane_gov_pl"],
        limits={"dane_gov_pl_datasets": 15000, "open_data_datasets_pl": 15000, "poc_build_dane_gov_pl": 37000},
    ),
    "docs/sources/dane_gov_pl.md": Text(["gold.dim_dane_gov_pl_dataset"]),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("SRC-016", OLD, TEXTS, results=("0 matches", "named")))
