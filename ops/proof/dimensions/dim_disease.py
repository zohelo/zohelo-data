"""Scenario check of DIM-021: gold.dim_disease is one shared list with its version.

The list: the causes of death and disease ICD.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_disease.sql. The list
warehouse/dimension_lists/disease.csv is finished. Its source, read on 27 December 2026: Eurostat, code list ICD10, the
91 codes of the table hlth_cd_aro. The codes are those Eurostat writes in its data. The Polish names are our
translation.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/disease.csv",
    "warehouse/models/gold/dimensions/dim_disease.sql",
    "warehouse/models/gold/dimensions/_dim_disease.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-021",
            "disease",
            "10: 91",
            [
                (
                    "ICD C00-D48",
                    "10:C00-D48",
                    '"{name_en}", version {version}',
                    '"Neoplasms", version 10',
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
