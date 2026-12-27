"""Scenario check of STORE-005: receipts and table descriptions are read once.

Written by the architect before the code. The steps of a run are programs of their own, on machines of their own, so
what one step has read reaches the next only through the storage:

    ingestion/common/r2.py          landing_objects(client, bucket, source) reads the receipts of a source from one
                                    file,
                                    _control/receipts/<source>.json in the storage STORAGE_LAKEHOUSE_BUCKET_NAME, and
                                    one
                                    by one only those that are new or have another "ETag" in the list of the files. It
                                    writes the file again when a receipt was read one by one. A file that is missing or
                                    cannot be read costs one reading of all receipts, never an error.
    ingestion/common/r2.py          TABLE_READS: table ("silver.x") to how often this program asked the catalogue for
                                    its
                                    description (GET .../namespaces/<namespace>/tables/<table>)
    ops/cost/waste.py               twice(reads, step) -> list[str]: "silver.x: 2 reads, bronze.verify" for each table
                                    that was read more than once, the most first
    ingestion/common/catalog_budget.py   finish(source, step) prints at the end of every step
                                    "receipts: 300 read one by one" when there was one, and the lines of twice()
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
import importlib
import io
import json
from types import SimpleNamespace
from typing import Any
from unittest import mock

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases

PROVES = [
    "ops/cost/waste.py",
    "ingestion/common/r2.py",
    "ingestion/common/catalog_budget.py",
    "ops/catalog_maintenance.py",
]
STEPS = ["landing.verify", "bronze.load", "bronze.verify", "landing.archive", "archive.prune"]
HOLDER = "_control/receipts/nbp.json"


def receipt(files: Bucket, number: int, text: str = "a") -> None:
    """One original that is in the Archive already; its receipt stays."""
    stem = f"01_landing/nbp/snapshot/data/rates_{number}/20261201T000000Z__20261201T000000Z"
    digest = sha256(f"{number} {text}".encode()).hexdigest()
    about = {"sha256": digest, "size_bytes": 5, "object": {"key": f"{stem}.xml"}}
    files.put("landing", f"{stem}.receipt.json", json.dumps(about).encode())


def step(files: Bucket, name: str = "bronze.load", tables: Any = ()) -> tuple[int, list[str], set[str]]:
    """One step as a program of its own: receipts read one by one, the lines at the end, and the originals it knows."""
    from ingestion.common import catalog_budget, r2

    before = files.asked("get_object", ".receipt.json")
    r2._receipts.clear()  # a new program has read nothing yet
    r2.RECEIPT_READS.update(from_storage=0, from_memory=0)
    r2.CATALOG_CALLS.clear()
    r2.TABLE_READS.clear()
    known = set(r2.landing_objects(files, "landing", "nbp")) if files.keys("landing") else set()
    known = set(r2.landing_objects(files, "landing", "nbp")) if known else known
    for method, table in tables:
        namespace, short = table.split(".")
        url = f"http://127.0.0.1:8181/v1/lake/namespaces/{namespace}/tables/{short}?snapshots=refs"
        r2._count_catalog_response(SimpleNamespace(request=SimpleNamespace(method=method, url=url)))
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        catalog_budget.finish("nbp", name, store=catalog_budget.MemoryStore())
    lines = [line for line in printed.getvalue().splitlines() if line.startswith("receipts") or " reads, " in line]
    return files.asked("get_object", ".receipt.json") - before, lines, known


def whole_run() -> str:
    """Five steps of a source with 300 receipts."""
    with bucket() as files:
        for number in range(300):
            receipt(files, number)
        done = [step(files, name) for name in STEPS]
    if {len(known) for _, _, known in done} != {300}:
        return f"the steps know {[len(known) for _, _, known in done]}"
    if [lines for _, lines, _ in done] != [["receipts: 300 read one by one"], [], [], [], []]:
        return f"the steps said {[lines for _, lines, _ in done]}"
    return f"reads {sum(reads for reads, _, _ in done)}"


def later(change: str) -> str:
    """The second of two steps, after something has changed."""
    with bucket() as files:
        for number in range(3):
            receipt(files, number)
        first = step(files)[2]
        if change == "new":
            receipt(files, 3)
        elif change == "replaced":
            receipt(files, 0, "b")
        elif change == "gone":
            files.delete_object("landing", files.keys("landing")[0])
        else:
            files.put("lake", HOLDER, b"{ cut o")
        reads, _, known = step(files)
        again = step(files)[0]
    return f"{reads} read, {len(known - first)} new, {len(known)} known, then {again}"


def described(*tables: Any) -> list[str]:
    """What the end of a step says about these requests to the catalogue."""
    with bucket() as files:
        return step(files, "bronze.verify", tables)[1]


def twice(reads: dict[str, int]) -> list[str]:
    """The lines about tables."""
    return list(importlib.import_module("ops.cost.waste").twice(reads, "bronze.verify"))


def main() -> int:
    """All scenarios of STORE-005."""
    cases = Cases()
    with mock.patch("time.sleep"):
        one = "S-STORE-005-1"
        cases.same(one, "300 receipts", found=whole_run, expected="reads 300")
        for change, words in {
            "new": "1 read, 1 new, 4 known, then 0",
            "replaced": "1 read, 1 new, 3 known, then 0",
            "gone": "0 read, 0 new, 2 known, then 0",
            "broken file": "3 read, 0 new, 3 known, then 0",
        }.items():
            cases.same(one, change, found=lambda change=change: later(change), expected=words)

        two = "S-STORE-005-2"
        line = "silver.x: 2 reads, bronze.verify"
        reads = [("GET", "silver.x"), ("GET", "silver.y"), ("GET", "silver.x"), ("HEAD", "silver.y")]
        cases.same(two, "silver.x read twice", found=lambda: described(*reads), expected=[line])
        written = [("GET", "silver.x"), ("POST", "silver.x"), ("DELETE", "silver.x")]
        cases.same(two, "read once and written", found=lambda: described(*written), expected=[])
        many = {"gold.a": 1, "silver.x": 2, "bronze.b": 12}
        cases.same(
            two, "the most first", found=lambda: twice(many), expected=["bronze.b: 12 reads, bronze.verify", line]
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
