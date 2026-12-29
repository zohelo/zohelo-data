"""Scenario check of OPER-025: ingestion/common/r2.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/common/r2.py"
NEW = [
    "ingestion/common/r2_parts/__init__.py",
    "ingestion/common/r2_parts/files.py",
    "ingestion/common/r2_parts/tables.py",
]
PROVES = [
    "ingestion/common/r2.py",
    "ingestion/common/r2_parts/__init__.py",
    "ingestion/common/r2_parts/files.py",
    "ingestion/common/r2_parts/tables.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-025", OLD, NEW, RESULTS))
