"""Scenario check of FACTS-010: warehouse/facts.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/facts.py"
NEW = ["warehouse/facts_parts/__init__.py", "warehouse/facts_parts/plan.py", "warehouse/facts_parts/write.py"]
PROVES = [
    "warehouse/facts.py",
    "warehouse/facts_parts/__init__.py",
    "warehouse/facts_parts/plan.py",
    "warehouse/facts_parts/write.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-010", OLD, NEW, RESULTS))
