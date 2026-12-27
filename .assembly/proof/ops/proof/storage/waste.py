"""Scenario check of STORE-005: a report on what was read twice.

Written by the architect before the code, with the names of .assembly/agreed/ops/cost/waste.py. The numbers come from
the file of the month (OPER-011, OPER-042). ops/catalog_maintenance.py calls waste.main() at the end of its main(); a
report that cannot be made gives a warning and changes nothing else.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import UTC, datetime
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = ["ops/cost/waste.py", "ops/catalog_maintenance.py"]
MONTH = f"_control/cost/requests/{datetime.now(UTC):%Y-%m}.json"
STEPS = {"landing.verify": 300, "bronze.load": 0, "bronze.verify": 0, "landing.archive": 0, "archive.prune": 0}


def lines(month: dict[str, Any]) -> list[str]:
    """The lines of the report."""
    return list(importlib.import_module("ops.cost.waste").report(month))


def receipts(month: dict[str, Any]) -> str:
    """The line of a source about its receipts, without the name of the source."""
    return next(line for line in lines({"receipts": month}) if line.startswith("nbp: ")).removeprefix("nbp: receipts: ")


def maintenance(held: dict[str, Any] | None) -> str:
    """What the weekly step prints about reads, and how it ends."""
    from ops import catalog_maintenance

    good = {"status": 200, "result": {}, "errors": []}
    printed = io.StringIO()
    settings = {"PLATFORM_ACCOUNT_ID": "a", "STORAGE_LAKEHOUSE_BUCKET_NAME": "lake"}
    settings |= {"STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN": "t", "GITHUB_ACTIONS": ""}
    with (
        Memory({MONTH: held} if held else {}),
        redirect_stdout(printed),
        mock.patch.object(catalog_maintenance, "call", lambda *_, **__: good),
        mock.patch.dict("os.environ", settings),
    ):
        ended = catalog_maintenance.main([])
    told = [line for line in printed.getvalue().splitlines() if "read more than once" in line]
    return f"{ended}: {' '.join(told)}"


def main() -> int:
    """All scenarios of STORE-005."""
    cases = Cases()
    one, two = "S-STORE-005-1", "S-STORE-005-2"
    cases.same(one, "300 receipts", found=lambda: receipts({"nbp": STEPS}), expected="reads 300")
    cases.same(one, "no receipts", found=lambda: lines({"receipts": {"nbp": {"bronze.load": 0}}}), expected=[])
    line = "silver.x: 2 reads, bronze.verify"
    twice = {"read_twice": {"nbp": {"bronze.verify": {"silver.x": 2}}}}
    cases.same(
        two,
        "silver.x read twice",
        found=lambda: json.dumps(lines(twice)[0]),
        expected='"silver.x: 2 reads, bronze.verify"',
    )
    many = {
        "receipts": {"nbp": STEPS, "bdl": {"bronze.load": 900}},
        "read_twice": {"nbp": {"bronze.verify": {"silver.x": 2}}, "bdl": {"gold.facts": {"gold.b": 12, "gold.a": 2}}},
    }
    expected = ["bdl: receipts: reads 900", "nbp: receipts: reads 300", "gold.b: 12 reads, gold.facts"]
    expected += ["gold.a: 2 reads, gold.facts", line]
    cases.same(two, "the most first", found=lambda: lines(many), expected=expected)
    cases.same(two, "a month without the two parts", found=lambda: lines({"by_cause": {}}), expected=[])
    words = f"0: [notice] read more than once: {json.dumps({'lines': [line]}, separators=(',', ':'))}"
    cases.same(two, "the weekly step", found=lambda: maintenance(twice), expected=words)
    cases.same(two, "no file of the month", found=lambda: maintenance(None), expected="0: ")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
