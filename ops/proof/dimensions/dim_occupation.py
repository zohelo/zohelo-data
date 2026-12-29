"""Scenario check of DIM-011: gold.dim_occupation, the occupations ISCO, is one shared list with its version.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_occupation.sql. The list
warehouse/dimension_lists/occupation.csv is finished. Its source, read on 27 December 2026: the service of ESCO,
https://ec.europa.eu/esco/api, concepts http://data.europa.eu/esco/isco/C<code>.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/occupation.csv",
    "warehouse/models/gold/dimensions/dim_occupation.sql",
    "warehouse/models/gold/dimensions/_dim_occupation.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-011",
            "occupation",
            "2008: 619",
            [
                (
                    "ISCO 2",
                    "2008:2",
                    '"{name_en}", version {version}',
                    '"Professionals", version 2008',
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
