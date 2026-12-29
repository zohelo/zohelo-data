"""Scenario check of OPER-026: ops/tracker.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ops/tracker.py"
NEW = ["ops/runs/tracker_text.py"]
PROVES = ["ops/tracker.py", "ops/runs/tracker_text.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("OPER-026", OLD, NEW, RESULTS))
