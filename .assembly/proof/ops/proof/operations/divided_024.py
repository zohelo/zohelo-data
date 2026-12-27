"""Scenario check of OPER-024: warehouse/changed.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "warehouse/changed.py"
NEW = ["warehouse/build_parts/changed_inputs.py", "warehouse/build_parts/changed_rules.py"]
PROVES = ["warehouse/changed.py", "warehouse/build_parts/changed_inputs.py", "warehouse/build_parts/changed_rules.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-024", OLD, NEW, RESULTS))
