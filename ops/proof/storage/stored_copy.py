"""Proof of ops/stored_copy: every kind of loss is seen, and every table comes back as it was."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
import io
import json
import os
import tempfile
from typing import Any
from unittest import mock

import pyarrow as pa

from ingestion.common import catalog_budget
from ops import orphan_files, retire_tables, stored_copy
from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["ops/stored_copy.py", "ops/orphan_files.py", "ops/retire_tables.py", "ingestion/common/catalog_budget.yaml"]
NAME = "trial-1"
ROWS = [{"day": f"2026-01-{n:02}", "value": n} for n in range(1, 21)]
DAY = pa.schema([("day", pa.string())])
LOSSES = [
    "bronze.columns: columns are gone: value",
    "bronze.columns: 20 rows became 1",
    "silver.dropped: the table is gone",
    "silver.replaced: columns are gone: day, value",
]
TABLES = ("bronze.columns", "silver.dropped", "silver.replaced", "gold.more", "gold.as_it_was")


def run(program: Any, *args: str) -> tuple[int, str]:
    """The exit code of a program and what it printed."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
        code = program(list(args))
    return code, printed.getvalue()


def copy(action: str) -> tuple[int, dict[str, Any]]:
    """One action of the program: its exit code and its result."""
    code, printed = run(stored_copy.main, action, "--name", NAME)
    return code, json.loads(printed.splitlines()[0])


def harm(store: Store, tables: Any) -> None:
    """What a wrong change can do to stored tables, one kind for each table."""
    one = tables.load_table("bronze.columns")
    with one.update_schema() as change:
        change.delete_column("value")
    one.overwrite(pa.table({"day": ["2026-01-01"]}))
    tables.drop_table("silver.dropped")
    store.put("silver.replaced", [{"other": "x"}] * 20)
    tables.load_table("gold.more").append(pa.table({"day": ["2026-02-01"], "value": [99]}))
    tables.load_table("silver.empty").append(pa.table({"day": ["2026-02-01"]}))
    tables.load_table("silver.never_filled").append(pa.table({"day": ["2026-02-01"]}))
    store.put("silver.new", [{"day": "2026-02-01"}])


def main() -> int:
    cases = Cases()
    with Store() as store:
        from ingestion.common.r2 import catalog, storage_client

        tables = catalog()
        for name in TABLES:
            store.put(name, ROWS)
        store.put("silver.empty", [], schema=DAY)
        tables.create_table("silver.never_filled", schema=DAY)

        now = datetime.now(UTC)
        for _ in range(int(catalog_budget.config()["full_builds_per_day"])):
            catalog_budget.claim_full_build(catalog_budget.R2Store(), now, models=200)
        words = "a copy waits when today's full builds are taken"
        cases.same("COPY-1", words, found=lambda: _refused("waits for tomorrow"), expected=True)
        cases.same("COPY-1", "and marks nothing", found=stored_copy.open_copies, expected=[])
        storage_client().delete_object(Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Key=catalog_budget.STATE_KEY)

        size = {"tables": 7, "rows": 100}
        cases.same("COPY-1", "all tables are marked", found=lambda: copy("save"), expected=(0, size))
        cases.same("COPY-1", "nothing is lost yet", found=lambda: copy("check")[0], expected=0)
        cases.same(
            "COPY-1",
            "a second copy of the same name is refused",
            found=lambda: _refused("exists already"),
            expected=True,
        )

        harm(store, tables)
        code, seen = copy("check")
        cases.same("COPY-2", "a loss ends with 1", found=code, expected=1)
        words = "each loss is named, more rows and new tables are none"
        cases.same("COPY-2", words, found=seen["losses"], expected=LOSSES)
        retired = run(retire_tables.main, "--apply")[0]
        cases.same("COPY-3", "retiring tables is refused", found=retired, expected=1)
        cases.same("COPY-3", "the weekly cleaning deletes nothing", found=_cleaned, expected=(0, True))

        code, done = copy("restore")
        cases.same("COPY-4", "the return ends without a fault", found=(code, done["errors"]), expected=(0, {}))
        cases.same("COPY-4", "the new table is named and stays", found=done["new_tables"], expected=["silver.new"])
        for name in TABLES:
            cases.same("COPY-4", f"{name} is as it was", found=lambda name=name: store.rows(name), expected=ROWS)
        for name in ("silver.empty", "silver.never_filled"):
            cases.same("COPY-4", f"{name} is empty", found=lambda name=name: store.rows(name), expected=[])
        again = copy("restore")[1]
        cases.same("COPY-4", "a second return changes nothing", found=again["restored"], expected={})
        tables.load_table("silver.dropped").append(pa.table({"day": ["2026-02-01"], "value": [99]}))
        count = len(store.rows("silver.dropped"))
        cases.same("COPY-4", "a table that came back takes new rows", found=count, expected=21)

        marked = {"tags_removed": 6}  # the table that never had a row has no state to mark
        cases.same("COPY-5", "the end takes every mark away", found=lambda: copy("end"), expected=(0, marked))
        cases.same("COPY-5", "no copy is open", found=stored_copy.open_copies, expected=[])
        marks = {mark for name in TABLES for mark in tables.load_table(name).metadata.refs}
        cases.same("COPY-5", "only the main branch is left", found=marks, expected={"main"})
        with mock.patch.object(stored_copy, "state", side_effect=OSError("cut off")), contextlib.suppress(OSError):
            copy("save")
        cases.same(
            "COPY-5", "a copy that broke off is ended too", found=lambda: copy("end")[1], expected={"tags_removed": 1}
        )
    return cases.end()


def _refused(why: str) -> bool:
    try:
        copy("save")
    except SystemExit as fault:
        return why in str(fault)
    return False


def _cleaned() -> tuple[int, bool]:
    folder = tempfile.TemporaryDirectory()
    settings = mock.patch.dict(os.environ, {"OPS_OUTPUT_DIR": folder.name})
    with folder, settings, mock.patch.object(orphan_files, "RECHECK_SECONDS", 0):
        code, printed = run(orphan_files.main, "--delete")
    return code, "orphan files kept" in printed and '"deleted":0' in printed


if __name__ == "__main__":
    raise SystemExit(main())
