"""Scenario check of PUBL-002: warehouse/publish_v2.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/publish_v2.py"
NEW = [
    "warehouse/publish_parts/series_v2.py",
    "warehouse/publish_parts/lists_v2.py",
    "warehouse/publish_parts/files_v2.py",
]
PROVES = [
    "warehouse/publish_v2.py",
    "warehouse/publish_parts/series_v2.py",
    "warehouse/publish_parts/lists_v2.py",
    "warehouse/publish_parts/files_v2.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("PUBL-002", OLD, NEW, RESULTS))
