"""Scenario check of DIM-020: gold.dim_education_level is one shared list with its version.

The list: the levels of education ISCED.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_education_level.sql. The list
warehouse/dimension_lists/education_level.csv is finished. Its source, read on 27 December 2026: Eurostat, code list
ISCED11 (English), and Regulation (EU) 2015/2003 (Polish names of levels 0 to 8). Levels 0 to 8, and for levels 2 to 5
general (4) and vocational (5) programmes; the Polish names of those are ours.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/education_level.csv",
    "warehouse/models/gold/dimensions/dim_education_level.sql",
    "warehouse/models/gold/dimensions/_dim_education_level.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-020",
            "education_level",
            "2011: 17",
            [
                (
                    "ISCED 3",
                    "2011:3",
                    '"{name_en}", version {version}',
                    '"Upper secondary education", version 2011',
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
