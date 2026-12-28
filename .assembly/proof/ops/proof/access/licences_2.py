"""Scenario check of ACCESS-027: a script writes the list of licences.

Written by the architect before the code. The functions and the form of ops/access/licences.yaml are described in
.assembly/agreed/ops/access/licences.py.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.access_licences import found, not_new

PROVES = ["ops/access/licences.py", "ops/access/licences.yaml", "portal/app/public/licences.txt"]


def main() -> int:
    """All scenarios of ACCESS-027."""
    cases = Cases()
    copyleft = {"name": "copyleft-sample", "version": "1.0.0", "license": "GPL-3.0-only"}
    refused = ["copyleft-sample 1.0.0: licence GPL-3.0-only is not allowed"]
    cases.same("S-ACCESS-027-3", "a licence outside the list", found=lambda: found(**copyleft), expected=refused)
    four = "S-ACCESS-027-4"
    cases.same(
        four,
        "no licence",
        found=lambda: found(name="sample-lib", version="0.1.1"),
        expected=["sample-lib 0.1.1: no licence is named"],
    )
    stated = {"name": "old-words", "version": "1.0.0", "license": "MIT/X11"}
    cases.same(four, "a licence that is stated", found=lambda: found(**stated), expected=[])
    old = ["licences.txt is not up to date: run python -m ops.access.licences"]
    cases.same("S-ACCESS-027-4", "react 19.3.2 in package-lock.json", found=not_new, expected=old)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
