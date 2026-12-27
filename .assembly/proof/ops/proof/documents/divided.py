"""Scenario check of DOCS-001: ops/repo_check.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ops/repo_check.py"
NEW = ["ops/checks/__init__.py", "ops/checks/gold.py", "ops/checks/sources.py"]
PROVES = ["ops/repo_check.py", "ops/checks/__init__.py", "ops/checks/gold.py", "ops/checks/sources.py"]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("DOCS-001", OLD, NEW, RESULTS, whole=False))
