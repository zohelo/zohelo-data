"""Scenario check of OPER-080: every alert links to its case in docs/repair.md.

Written by the architect before the code; the names are those of .assembly/agreed/ops/alerts/guide.py. Settled here:

- The line "What to do: <link>" is the last visible line of the issue when it is opened. It is no part of the four
  fields: open_alerts gives "to_do" as it was given to raise_alert.
- sync (the alerts of the states) goes through raise_alert, so its alerts have the line too.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_guide import START, fields, of_states, raised

PROVES = ["ops/alerts/cause.py", "ops/alerts/guide.yaml", "ops/alerts/guide.py"]


def main() -> int:
    """All scenarios of OPER-080."""
    cases = Cases()
    one = "S-OPER-080-1"
    two = "S-OPER-080-2"
    refused = f"What to do: {START}#many-refused-sign-ins"
    silent = f"What to do: {START}#a-publisher-does-not-answer"
    cases.same(one, "a whole cause", found=lambda: raised("sign-in:refused"), expected=refused)
    cases.same(one, "a kind", found=lambda: raised("publisher:stat.example"), expected=silent)
    cases.same(one, "from the states", found=of_states, expected=f"What to do: {START}#a-source-fails")
    cases.same(one, "the list of alerts stays as it was", found=fields, expected="look at it")
    cases.same(two, "a kind that is not listed", found=lambda: raised("other:thing"), expected=f"What to do: {START}")
    cases.same(two, "a cause without a kind", found=lambda: raised("other"), expected=f"What to do: {START}")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
