"""Scenario check of FACTS-036: the page about the model of Gold names the catalogue tables as CAT-008 calls them.

Written by the architect before the change. The change of the page is finished: it waits beside this check and is put in
place by the assembly line, so no model writes it.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["dim_dataset", "dim_dimension", "open_data_datasets_pl"]
TEXTS = {
    "docs/model.md": Text(["meta.dataset", "meta.dimension_usage", "dim_dane_gov_pl_dataset"]),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-036", OLD, TEXTS, results=("0 matches", "named")))
