"""Scenario check of FACTS-001: warehouse/observations.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/observations.py"
NEW = [
    "warehouse/observations_parts/__init__.py",
    "warehouse/observations_parts/settings.py",
    "warehouse/observations_parts/blocks.py",
]
PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/__init__.py",
    "warehouse/observations_parts/settings.py",
    "warehouse/observations_parts/blocks.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-001", OLD, NEW, RESULTS, whole=False))
