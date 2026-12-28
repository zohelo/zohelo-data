"""Scenario check of OPER-046: every alert links to its case in docs/repair.md.

Written by the architect before the code; the names are those of .assembly/agreed/ops/alerts/guide.py. Settled here:

- The line "What to do: <link>" is the last visible line of the issue when it is opened. It is no part of the four
  fields: open_alerts gives "to_do" as it was given to raise_alert.
- sync (the alerts of the states) goes through raise_alert, so its alerts have the line too.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_guide import every_cause, list_as_written

PROVES = ["ops/alerts/cause.py", "ops/alerts/guide.yaml", "ops/alerts/guide.py"]


def main() -> int:
    """All scenarios of OPER-046."""
    cases = Cases()
    one = "S-OPER-046-1"
    cases.same(one, "every cause of the issue: wrong links", found=every_cause, expected=[])
    cases.same(one, "the list: entries that differ from the issue", found=list_as_written, expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
