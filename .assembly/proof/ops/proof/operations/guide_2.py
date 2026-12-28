"""Scenario check of OPER-079: every alert links to its case in docs/repair.md.

Written by the architect before the code; the names are those of .assembly/agreed/ops/alerts/guide.py. Settled here:

- The line "What to do: <link>" is the last visible line of the issue when it is opened. It is no part of the four
  fields: open_alerts gives "to_do" as it was given to raise_alert.
- sync (the alerts of the states) goes through raise_alert, so its alerts have the line too.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_guide import LIST, ROOT, faults, guide

PROVES = ["ops/alerts/cause.py", "ops/alerts/guide.yaml", "ops/alerts/guide.py"]


def main() -> int:
    """All scenarios of OPER-079."""
    cases = Cases()
    three = "S-OPER-079-3"
    four = "S-OPER-079-4"
    renamed = ("## A source fails\n", "## A source is broken\n")
    missing = f'{LIST}: heading "A source fails" is missing in docs/repair.md'
    cases.same(three, "a heading that was renamed", found=lambda: faults(renamed), expected=missing)
    call = 'from ops.alerts import cause\n\ncause.raise_alert({}, "x", "2026-12-24", "x", "x")\n'
    unknown = f'ops/x/y.py, line 3: kind "other" is not in {LIST}'
    for words, first in (("as text", '"other:thing"'), ("in an f-string", 'f"other:{cause}"')):
        program = call.format(first)
        cases.same(three, f"a kind {words}", found=lambda program=program: faults(program=program), expected=unknown)
    named = 'raise_alert(cause="other:x", what="x", since="2026-12-24", affected="x", to_do="x")\n'
    line_one = unknown.replace("line 3", "line 1")
    cases.same(three, "a kind given by its name", found=lambda: faults(program=named), expected=line_one)
    for words, first in (("a known kind", 'f"table:{cause}"'), ("a name", "cause.NAME")):
        program = call.format(first)
        cases.same(three, words, found=lambda program=program: faults(program=program), expected="0 faults")
    proof = call.format('"other:thing"')
    found = "0 faults"
    cases.same(three, "a proof", found=lambda: faults(program=proof, place="ops/proof/y.py"), expected=found)
    cases.same(four, "the repository", found=lambda: guide().check_pull_request(ROOT), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
