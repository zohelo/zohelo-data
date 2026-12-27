"""Scenario check of FETCH-014: ingestion/to_landing/patterns/bulk_file.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/to_landing/patterns/bulk_file.py"
NEW = ["ingestion/to_landing/patterns/file_check.py", "ingestion/to_landing/patterns/file_list.py"]
PROVES = [
    "ingestion/to_landing/patterns/bulk_file.py",
    "ingestion/to_landing/patterns/file_check.py",
    "ingestion/to_landing/patterns/file_list.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FETCH-014", OLD, NEW, RESULTS))
