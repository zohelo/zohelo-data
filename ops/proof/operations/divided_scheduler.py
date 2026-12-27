"""Scenario check of OPER-022: ingestion/common/scheduler.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/common/scheduler.py"
NEW = ["ops/scheduler_parts/due_runs.py", "ops/scheduler_parts/starts.py"]
PROVES = ["ingestion/common/scheduler.py", "ops/scheduler_parts/due_runs.py", "ops/scheduler_parts/starts.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-022", OLD, NEW, RESULTS))
