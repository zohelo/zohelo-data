"""Scenario check of DIM-012: gold.dim_government_function is one shared list with its version.

The list: the functions of government COFOG.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_government_function.sql. The list
warehouse/dimension_lists/government_function.csv is finished. Its source, read on 27 December 2026: EU Publications
Office, http://data.europa.eu/7yx/cofog.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/government_function.csv",
    "warehouse/models/gold/dimensions/dim_government_function.sql",
    "warehouse/models/gold/dimensions/_dim_government_function.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-012",
            "government_function",
            "1999: 188",
            [
                (
                    "COFOG 07",
                    "1999:07",
                    '"{name_en}", version {version}',
                    '"Health", version 1999',
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
