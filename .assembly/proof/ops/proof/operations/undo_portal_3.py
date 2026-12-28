"""Scenario check of OPER-077: a version of the portal that does not answer is put back.

Written by the architect before the code. ops/runs/undo_portal.py is described in
.assembly/agreed/ops/runs/undo_portal.py; the workflow is prepared and is not changed here. Cloudflare and the portal
are stand-ins: DEPLOYMENTS shows the form of its answers. After a version was put back it is the one that answers.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.conditions import event, running
from ops.proof.worlds.operations_undo_portal import FILE, by_hand, deployment, none_before, order

PROVES = ["ops/runs/undo_portal.py", ".github/workflows/deploy-portal.yml"]


def main() -> int:
    """All scenarios of OPER-077."""
    cases = Cases()
    (deployment("C"), deployment("B"), deployment("A"))
    five = "code 1, back [], alerts ['portal:undone']: no good version before"
    cases.same("S-OPER-077-5", "only the present version", found=none_before, expected=five)
    six = "S-OPER-077-5"
    cases.same(six, "undo: yes", found=by_hand, expected=["python -m ops.runs.undo_portal now"])
    cases.same(six, "its jobs", found=lambda: running(FILE, event(undo="yes")), expected=["deploy"])
    cases.same(
        six, "a normal start", found=lambda: running(FILE, event(undo="no")), expected=["deploy", "after-deploy"]
    )
    steps = "['pages deploy', 'undo_portal check', 'gh release'], lacks [], issues write"
    cases.same(six, "the step of the check", found=order, expected=steps)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
