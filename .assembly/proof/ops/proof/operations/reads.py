"""Scenario check of OPER-042: repeated reads stand in the file of the month.

Written by the architect before the code. finish(source, activity) of ingestion/common/catalog_budget.py adds two parts
to the file of the month (MONTH, OPER-011), described in .assembly/agreed/ingestion/common/catalog_budget.py. The
numbers are those of this program: TABLE_READS and RECEIPT_READS["from_storage"] of ingestion/common/r2.py. A step that
sent nothing to the catalogue but read receipts writes the file too; one that did neither writes nothing.
ops.repo_check starts budget_cases() of the same file on a machine without a store: when STORAGE_ENDPOINT_URL is not
set, finish() writes no file of the month and does not fail.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import redirect_stdout
from datetime import UTC, datetime
import io
import json
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = ["ingestion/common/catalog_budget.py"]
DAY = datetime(2026, 11, 15, 12, tzinfo=UTC)
MONTH = "_control/cost/requests/2026-11.json"


def finish(store: Memory, activity: str, tables: dict[str, int], receipts: int = 0, source: str = "nbp") -> None:
    """The end of a step that read these tables and receipts."""
    from ingestion.common import catalog_budget, r2

    calls = {"load_table": sum(tables.values())} if tables else {}
    counts = {"from_storage": receipts, "from_memory": 2 * receipts}
    known = {"CATALOG_CALLS": calls, "DUCKDB_CATALOG_CALLS": {}, "TABLE_READS": tables}
    with (
        store,
        redirect_stdout(io.StringIO()),
        mock.patch.multiple(r2, **known),
        mock.patch.dict(r2.RECEIPT_READS, counts),
    ):
        catalog_budget.finish(source, activity, now=DAY)


def kept(part: str, *steps: tuple[str, dict[str, int], int]) -> str:
    """One part of the file of the month after these steps."""
    store = Memory()
    for step in steps:
        finish(store, *step)
    return json.dumps(store.json(MONTH)[part], separators=(",", ":"), sort_keys=True)


def nothing(steps: Iterable[tuple[str, dict[str, int], int]]) -> str:
    """Is there a file after steps that read nothing?"""
    store = Memory()
    for step in steps:
        finish(store, *step)
    return f"a file with {sorted(store.json(MONTH))}" if MONTH in store.objects else "no file"


def main() -> int:
    """All scenarios of OPER-042."""
    cases = Cases()
    one, two = "S-OPER-042-1", "S-OPER-042-2"
    twice = ("bronze.verify", {"silver.x": 2, "silver.y": 1}, 0)
    line = '{"nbp":{"bronze.verify":{"silver.x":2}}}'
    cases.same(one, "silver.x read twice", found=lambda: kept("read_twice", twice), expected=line)
    again = ("bronze.verify", {"silver.x": 5}, 0)
    more = '{"nbp":{"bronze.verify":{"silver.x":5}}}'
    cases.same(one, "the largest run counts", found=lambda: kept("read_twice", twice, again, twice), expected=more)
    once = ("bronze.verify", {"silver.x": 1}, 0)
    cases.same(one, "read once", found=lambda: kept("read_twice", once), expected="{}")
    cases.same(one, "the count by cause", found=lambda: kept("by_cause", twice), expected='{"nbp":{"bronze.verify":3}}')
    receipts = ("landing.verify", {}, 300)
    first = '{"nbp":{"landing.verify":300}}'
    cases.same(two, "300 receipts", found=lambda: kept("receipts", receipts), expected=first)
    both = '{"nbp":{"landing.verify":301}}'
    next_run = ("landing.verify", {}, 1)
    cases.same(two, "all runs of the month", found=lambda: kept("receipts", receipts, next_run), expected=both)
    cases.same(two, "nothing read", found=lambda: nothing([("landing.verify", {}, 0)]), expected="no file")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
