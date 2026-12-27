"""Scenario check of FETCH-017: ingestion/to_landing/gus_bdl/web_export.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/to_landing/gus_bdl/web_export.py"
NEW = ["ingestion/to_landing/gus_bdl/export_plan.py", "ingestion/to_landing/gus_bdl/export_read.py"]
PROVES = [
    "ingestion/to_landing/gus_bdl/web_export.py",
    "ingestion/to_landing/gus_bdl/export_plan.py",
    "ingestion/to_landing/gus_bdl/export_read.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FETCH-017", OLD, NEW, RESULTS))
