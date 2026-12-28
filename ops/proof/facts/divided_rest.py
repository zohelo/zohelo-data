"""Scenario check of FACTS-002: warehouse/observations.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/observations.py"
NEW = [
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/plan.py",
    "warehouse/observations_parts/report.py",
    "warehouse/observations_parts/commit.py",
]
PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/plan.py",
    "warehouse/observations_parts/report.py",
    "warehouse/observations_parts/commit.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-002", OLD, NEW, RESULTS))
