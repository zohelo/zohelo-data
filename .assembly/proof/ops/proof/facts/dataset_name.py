"""Scenario check of FACTS-037: the page about loaded sources names the list of datasets as CAT-008 calls it.

Written by the architect before the change. The change of the page is finished: it waits beside this check and is put in
place by the assembly line, so no model writes it.
"""

from __future__ import annotations

from ops.proof.old_names import Text, prove

OLD = ["dim_dataset"]
TEXTS = {
    "docs/gold-coverage.md": Text(["meta.dataset"]),
}
PROVES = [*TEXTS]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-037", OLD, TEXTS, results=("0 matches", "named")))
