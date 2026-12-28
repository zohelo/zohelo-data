"""Scenario check of OPER-048: a version of the portal that does not answer is put back.

Written by the architect before the code. ops/runs/undo_portal.py is described in
.assembly/agreed/ops/runs/undo_portal.py; the workflow is prepared and is not changed here. Cloudflare and the portal
are stand-ins: DEPLOYMENTS shows the form of its answers. After a version was put back it is the one that answers.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_undo_portal import check, closes, deployment, no_key, refused

PROVES = ["ops/runs/undo_portal.py", ".github/workflows/deploy-portal.yml"]


def main() -> int:
    """All scenarios of OPER-048."""
    cases = Cases()
    one = "S-OPER-048-1"
    nothing = "code 0, back [], alerts []"
    cases.same(one, "302 on both, 200 with the key", found=check, expected=nothing)
    cases.same(one, "503 with the key once, then 200", found=lambda: check(behind=[503, 200]), expected=nothing)
    for status in (302, 401, 403):
        words = "code 0, back [], alerts ['portal:key'], the owner"
        cases.same(one, f"{status} with the key", found=lambda status=status: refused(status), expected=words)
    words = f"{nothing}, the portal itself was not asked: no key, 0 questions"
    cases.same(one, "no key set", found=no_key, expected=words)
    cases.same(one, "alerts that a good check closes", found=closes, expected="portal:key, portal:undone")
    (deployment("C"), deployment("B"), deployment("A"))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
