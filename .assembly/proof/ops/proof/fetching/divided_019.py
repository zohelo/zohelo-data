"""Scenario check of FETCH-019: ingestion/common/report_lists.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/common/report_lists.py"
NEW = ["ingestion/common/report_files.py"]
PROVES = ["ingestion/common/report_lists.py", "ingestion/common/report_files.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FETCH-019", OLD, NEW, RESULTS))
