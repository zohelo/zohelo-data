"""Scenario check of FETCH-015: ingestion/to_landing/eurostat/extract.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ingestion/to_landing/eurostat/extract.py"
NEW = [
    "ingestion/to_landing/eurostat/read.py",
    "ingestion/to_landing/eurostat/store.py",
    "ingestion/to_landing/eurostat/plan.py",
]
PROVES = [
    "ingestion/to_landing/eurostat/extract.py",
    "ingestion/to_landing/eurostat/read.py",
    "ingestion/to_landing/eurostat/store.py",
    "ingestion/to_landing/eurostat/plan.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("FETCH-015", OLD, NEW, RESULTS))
