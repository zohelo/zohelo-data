"""Scenario check of OPER-021: run.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "run.py"
NEW = ["ops/run_parts/__init__.py", "ops/run_parts/arguments.py", "ops/run_parts/check.py"]
PROVES = ["run.py", "ops/run_parts/__init__.py", "ops/run_parts/arguments.py", "ops/run_parts/check.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-021", OLD, NEW, RESULTS))
