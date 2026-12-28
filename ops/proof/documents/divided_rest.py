"""Scenario check of DOCS-002: ops/repo_check.py is divided and nothing it does changes.

Written by the architect before the code; ops/proof/divided.py says what is compared.
"""

from __future__ import annotations

from ops.proof.divided import prove

OLD = "ops/repo_check.py"
NEW = ["ops/checks/published.py", "ops/checks/briefs.py", "ops/checks/lists.py", "ops/checks/texts.py"]
PROVES = [
    "ops/repo_check.py",
    "ops/checks/published.py",
    "ops/checks/briefs.py",
    "ops/checks/lists.py",
    "ops/checks/texts.py",
]
RESULTS = ["0 differences", "all found", "500 or fewer"]

if __name__ == "__main__":
    raise SystemExit(prove("DOCS-002", OLD, NEW, RESULTS))
