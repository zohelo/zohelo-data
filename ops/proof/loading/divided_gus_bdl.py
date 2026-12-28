"""Scenario check of LOAD-011: ingestion/to_bronze/gus_bdl/entities.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/to_bronze/gus_bdl/entities.py"
NEW = ["ingestion/to_bronze/gus_bdl/entity_read.py"]
PROVES = ["ingestion/to_bronze/gus_bdl/entities.py", "ingestion/to_bronze/gus_bdl/entity_read.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("LOAD-011", OLD, NEW, RESULTS))
