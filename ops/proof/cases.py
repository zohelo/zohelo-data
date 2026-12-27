"""The cases of a proof, printed the way the check and the assembly line read them.

    from ops.proof.cases import Cases

    cases = Cases()
    cases.same("S-OPER-001-1", "one row in the clean table", found=1, expected=1)
    raise SystemExit(cases.end())

One line per case: `ok S-OPER-001-1 one row in the clean table`, or `FAILED S-OPER-001-1 one row in the clean table,
expected 1, found 2`. The last line counts them. An error in one case is its result, and the other cases still run.
"""

from __future__ import annotations

from collections.abc import Callable
import traceback
from typing import Any


class Cases:
    """Collects the cases and prints each as soon as it is known."""

    def __init__(self) -> None:
        self.count = 0
        self.failed = 0

    def same(self, scenario: str, words: str, *, found: Any, expected: Any) -> bool:
        """`found` is a value, or a function without arguments that gives it."""
        self.count += 1
        if callable(found):
            found = _value(found)
        if found == expected:
            print(f"ok {scenario} {words}", flush=True)
            return True
        self.failed += 1
        print(f"FAILED {scenario} {words}, expected {expected}, found {found}", flush=True)
        return False

    def end(self) -> int:
        """Prints the count; the exit code is 1 when a case failed or there was none."""
        print(f"{self.count} cases, {self.failed} failed", flush=True)
        return 1 if self.failed or not self.count else 0


def _value(find: Callable[[], Any]) -> Any:
    try:
        return find()
    except (Exception, SystemExit) as fault:
        where = traceback.extract_tb(fault.__traceback__)[-1]
        return f"{type(fault).__name__} in {where.name}: {str(fault)[-1500:]}"
