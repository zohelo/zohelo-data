"""Scenario check of OPER-076: a version of the portal that does not answer is put back.

Written by the architect before the code. ops/runs/undo_portal.py is described in
.assembly/agreed/ops/runs/undo_portal.py; the workflow is prepared and is not changed here. Cloudflare and the portal
are stand-ins: DEPLOYMENTS shows the form of its answers. After a version was put back it is the one that answers.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_undo_portal import Portal, check, deployment, undone

PROVES = ["ops/runs/undo_portal.py", ".github/workflows/deploy-portal.yml"]


def main() -> int:
    """All scenarios of OPER-076."""
    cases = Cases()
    two = "S-OPER-076-2"
    three = "S-OPER-076-3"
    back = "code 1, back ['A'], alerts ['portal:undone']"
    cases.same(two, "503 with the key each time", found=undone, expected=f"{back}, its commit is named, 3 questions")
    cases.same(three, "200 at /api/health", found=lambda: check(health=[200]), expected=back)
    cases.same(three, "500 at the start page", found=lambda: check(door=[500]), expected=back)
    good = (deployment("C"), deployment("B"), deployment("A"))
    cases.same(
        "S-OPER-076-4",
        "B is online, C and A are good",
        found=lambda: Portal(*good, now="B").start("now").result(),
        expected="code 0, back ['A'], alerts ['portal:undone']",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
