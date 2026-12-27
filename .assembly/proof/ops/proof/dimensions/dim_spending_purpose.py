"""Scenario check of DIM-010: gold.dim_spending_purpose is one shared list with its version.

The list: the purposes of spending COICOP.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_spending_purpose.sql. The list
warehouse/dimension_lists/spending_purpose.csv is finished. Its source, read on 27 December 2026: EU Publications
Office, http://data.europa.eu/ed1/ecoicop/ecoicop and http://data.europa.eu/ed1/ecoicop2/ecoicop2. Both versions are in
use: 1999 (ECOICOP 1) in data up to 2025, 2018 (ECOICOP 2) from 2026 on.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/spending_purpose.csv",
    "warehouse/models/gold/dimensions/dim_spending_purpose.sql",
    "warehouse/models/gold/dimensions/_dim_spending_purpose.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-010",
            "spending_purpose",
            "1999: 479, 2018: 509",
            [
                (
                    "COICOP 01",
                    "2018:01",
                    '"{name_en}", version {version}',
                    '"Food and non-alcoholic beverages", version 2018',
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
