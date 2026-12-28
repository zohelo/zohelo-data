"""Scenario check of ACCESS-028: a script writes the list of licences.

Written by the architect before the code. The functions and the form of ops/access/licences.yaml are described in
.assembly/agreed/ops/access/licences.py.
"""

from __future__ import annotations

from ops.proof.cases import ROOT, Cases
from ops.proof.worlds.access_licences import module

PROVES = ["ops/access/licences.py", "ops/access/licences.yaml", "portal/app/public/licences.txt"]


def main() -> int:
    """All scenarios of ACCESS-028."""
    cases = Cases()
    one = "S-ACCESS-028-1"
    cases.same(one, "the repository", found=lambda: module().check_pull_request(ROOT), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
