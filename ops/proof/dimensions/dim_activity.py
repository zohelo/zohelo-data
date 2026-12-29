"""Scenario check of DIM-009: gold.dim_activity, the activities PKD and NACE, is one shared list with its version.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_activity.sql. The list
warehouse/dimension_lists/activity.csv is finished. Its source, read on 27 December 2026: EU Publications Office,
http://data.europa.eu/ux2/nace2/nace2 and http://data.europa.eu/ux2/nace2.1/nace2.1. PKD 2007 is NACE Rev. 2 and PKD
2025 is NACE Rev. 2.1 down to the class (four digits); the national subclass (the letter at the end) has no official
English name and is not in the list, its class is its first four digits.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/activity.csv",
    "warehouse/models/gold/dimensions/dim_activity.sql",
    "warehouse/models/gold/dimensions/_dim_activity.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-009",
            "activity",
            "2007: 996, 2025: 1047",
            [
                (
                    "PKD 2007 section C",
                    "2007:C",
                    '"{name_pl}", "{name_en}", version {version}',
                    '"Przetwórstwo przemysłowe", "Manufacturing", version 2007',
                ),
                (
                    "PKD 2025 section C",
                    "2025:C",
                    "a row of its own with version {version}",
                    "a row of its own with version 2025",
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
