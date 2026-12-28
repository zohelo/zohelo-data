"""Scenario check of PUBL-001: warehouse/publish.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/publish.py"
NEW = [
    "warehouse/publish_parts/rules.py",
    "warehouse/publish_parts/tables_v1.py",
    "warehouse/publish_parts/files_v1.py",
]
PROVES = [
    "warehouse/publish.py",
    "warehouse/publish_parts/rules.py",
    "warehouse/publish_parts/tables_v1.py",
    "warehouse/publish_parts/files_v1.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("PUBL-001", OLD, NEW, RESULTS))
