"""Scenario check of DIM-022: gold.dim_price_base is one shared list with its version.

The list: the pairs of price base and seasonal adjustment.

Written by the architect before the code. The form of the table, its special members and the way a wrong list stops the
build are agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_price_base.sql. The list
warehouse/dimension_lists/price_base.csv is finished. Its source, read on 27 December 2026: our own list; the codes of
the adjustment are those of Eurostat's code list S_ADJ. A code is <price base>.<adjustment>; the price base alone is
its upper code.
"""

from __future__ import annotations

from ops.proof import code_list

PROVES = [
    "warehouse/dimension_lists/price_base.csv",
    "warehouse/models/gold/dimensions/dim_price_base.sql",
    "warehouse/models/gold/dimensions/_dim_price_base.yml",
    "warehouse/macros/rules/operations/list_file.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

if __name__ == "__main__":
    raise SystemExit(
        code_list.prove(
            "DIM-022",
            "price_base",
            "1: 30",
            [
                (
                    "constant prices, adjusted for season",
                    "1:CON.SA",
                    "{count} row of price_base",
                    "1 row of price_base",
                ),
            ],
            ("stopped, code named", "not matched: 1"),
        )
    )
