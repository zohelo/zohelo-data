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
from pathlib import Path
import traceback
from typing import Any

PROOFS = Path(__file__).resolve().parent
ROOT = PROOFS.parents[1]


class Cases:
    """Collects the cases and prints each as soon as it is known."""

    def __init__(self) -> None:
        self.count = 0
        self.failed = 0

    def same(self, scenario: str, words: str, *, found: Any, expected: Any) -> bool:
        """`found` is a value, or a function without arguments that gives it."""
        self.count += 1
        place = ""
        if callable(found):
            found, place = _value(found)
        if found == expected:
            print(f"ok {scenario} {words}", flush=True)
            return True
        self.failed += 1
        print(f"FAILED {scenario} {words}, expected {expected}, found {found}", flush=True)
        if place:
            print(f"    at {place}", flush=True)
        return False

    def end(self) -> int:
        """Prints the count; the exit code is 1 when a case failed or there was none."""
        print(f"{self.count} cases, {self.failed} failed", flush=True)
        return 1 if self.failed or not self.count else 0


def _value(find: Callable[[], Any]) -> tuple[Any, str]:
    """The value, or the error with the line of the product that raised it."""
    try:
        return find(), ""
    except (Exception, SystemExit) as fault:
        frames = traceback.extract_tb(fault.__traceback__)
        # The last line of the product's own code says more than the one inside a library or a proof.
        own = [f for f in frames if ROOT in Path(f.filename).parents and PROOFS not in Path(f.filename).parents]
        where = own[-1] if own else frames[-1]
        place = f"{Path(where.filename).relative_to(ROOT)}, line {where.lineno}: {where.line}" if own else ""
        return f"{type(fault).__name__} in {frames[-1].name}: {str(fault)[-1500:]}", place
