"""Scenario check of OPER-041: receipts are read once in a run, and reads of tables are counted.

Written by the architect before the code. The steps of a run are programs of their own, on machines of their own, so
what one step has read reaches the next only through the storage:

- landing_objects(client, bucket, source) of ingestion/common/r2_parts/files.py takes the receipts of a source from one
  file, _control/receipts/<source>.json in the storage STORAGE_LAKEHOUSE_BUCKET_NAME, and reads one by one only those
  that are new or have another "ETag" in the list of the files. It writes the file again when it read one by one. A file
  that is missing or cannot be read costs one reading of all receipts, never an error. RECEIPT_READS counts as today:
  "from_storage" is what was read one by one.
- TABLE_READS in ingestion/common/r2.py: table ("silver.x") to how often this program asked the catalogue for its
  description (GET .../namespaces/<namespace>/tables/<table>).
"""

from __future__ import annotations

from hashlib import sha256
import json
from types import SimpleNamespace
from unittest import mock

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases

PROVES = ["ingestion/common/r2_parts/files.py", "ingestion/common/r2.py"]
STEPS = ["landing.verify", "bronze.load", "bronze.verify", "landing.archive", "archive.prune"]
HOLDER = "_control/receipts/nbp.json"


def receipt(files: Bucket, number: int, text: str = "a") -> None:
    """One original that is in the Archive already; its receipt stays."""
    stem = f"01_landing/nbp/snapshot/data/rates_{number}/20261201T000000Z__20261201T000000Z"
    digest = sha256(f"{number} {text}".encode()).hexdigest()
    about = {"sha256": digest, "size_bytes": 5, "object": {"key": f"{stem}.xml"}}
    files.put("landing", f"{stem}.receipt.json", json.dumps(about).encode())


def step(files: Bucket) -> tuple[int, set[str]]:
    """One step as a program of its own: receipts read one by one, and the originals it knows."""
    from ingestion.common.r2_parts import files as program

    before = files.asked("get_object", ".receipt.json")
    program._receipts.clear()  # a new program has read nothing yet
    program.RECEIPT_READS.update(from_storage=0, from_memory=0)
    known = set(program.landing_objects(files, "landing", "nbp"))
    known = set(program.landing_objects(files, "landing", "nbp"))
    reads = files.asked("get_object", ".receipt.json") - before
    if program.RECEIPT_READS["from_storage"] != reads:
        raise ValueError(f"counted {program.RECEIPT_READS}, read {reads}")
    return reads, known


def whole_run() -> str:
    """Five steps of a source with 300 receipts."""
    with bucket() as files:
        for number in range(300):
            receipt(files, number)
        done = [step(files) for _ in range(5)]
    if {len(known) for _, known in done} != {300}:
        return f"the steps know {[len(known) for _, known in done]}"
    return f"reads {sum(reads for reads, _ in done)}"


def later(change: str) -> str:
    """The second of two steps, after something has changed."""
    with bucket() as files:
        for number in range(3):
            receipt(files, number)
        first = step(files)[1]
        if change == "new":
            receipt(files, 3)
        elif change == "replaced":
            receipt(files, 0, "b")
        elif change == "gone":
            files.delete_object("landing", files.keys("landing")[0])
        else:
            files.put("lake", HOLDER, b"{ cut o")
        reads, known = step(files)
        again = step(files)[0]
    return f"{reads} read, {len(known - first)} new, {len(known)} known, then {again}"


def described(*requests: tuple[str, str]) -> str:
    """What is counted after these requests to the catalogue."""
    from ingestion.common import r2

    r2.CATALOG_CALLS.clear()
    r2.TABLE_READS.clear()
    for method, end in requests:
        url = f"http://127.0.0.1:8181/v1/lake/{end}"
        r2._count_catalog_response(SimpleNamespace(request=SimpleNamespace(method=method, url=url)))
    return ", ".join(f"{table}: {count}" for table, count in sorted(r2.TABLE_READS.items()))


def main() -> int:
    """All scenarios of OPER-041."""
    cases = Cases()
    one, two, three, four = (f"S-OPER-041-{number}" for number in range(1, 5))
    x, y = "namespaces/silver/tables/x", "namespaces/silver/tables/y"
    with mock.patch("time.sleep"):
        cases.same(one, "300 receipts", found=whole_run, expected="reads 300")
        cases.same(two, "1 new receipt", found=lambda: later("new"), expected="1 read, 1 new, 4 known, then 0")
        cases.same(two, "a replaced one", found=lambda: later("replaced"), expected="1 read, 1 new, 3 known, then 0")
        cases.same(two, "one that is gone", found=lambda: later("gone"), expected="0 read, 0 new, 2 known, then 0")
        cases.same(three, "broken file", found=lambda: later("broken"), expected="3 read, 0 new, 3 known, then 0")
    twice = [("GET", f"{x}?snapshots=refs"), ("GET", x)]
    cases.same(four, "silver.x read twice", found=lambda: described(*twice), expected="silver.x: 2")
    others = [("HEAD", y), ("POST", x), ("DELETE", x), ("GET", "namespaces/silver/tables"), ("GET", x), ("GET", y)]
    cases.same(four, "other requests", found=lambda: described(*others), expected="silver.x: 1, silver.y: 1")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
