"""Scenario check of OPER-023: ingestion/common/catalog_budget.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/common/catalog_budget.py"
NEW = [
    "ingestion/common/budget_parts/__init__.py",
    "ingestion/common/budget_parts/count.py",
    "ingestion/common/budget_parts/stop.py",
]
PROVES = [
    "ingestion/common/catalog_budget.py",
    "ingestion/common/budget_parts/__init__.py",
    "ingestion/common/budget_parts/count.py",
    "ingestion/common/budget_parts/stop.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-023", OLD, NEW, RESULTS))
