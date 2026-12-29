"""Scenario check of STORE-011: the storage refuses to delete young originals.

Written by the architect before the code. ops/cost/lock.py holds the agreed names PREFIX, DAYS, kept, delete, check and
set_lock. The lock stands in the settings of the storage, at the address
https://api.cloudflare.com/client/v4/accounts/<PLATFORM_ACCOUNT_ID>/r2/buckets/<STORAGE_LANDING_BUCKET_NAME>/lock with
"Authorization: Bearer <STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN>". GET gives {"result": {"rules": [...]}}, PUT with
{"rules": [...]} replaces all of them. The rule is

    {"id": "originals-90d", "enabled": true, "prefix": "05_archive/", "condition": {"type": "Age", "maxAgeSeconds":
    7776000}}

check() looks for enabled rules of the kind Age, or Indefinite, whose prefix is the beginning of PREFIX ("" or no
prefix is about every file); the longest counts. When the days are not enough it raises the alert "lock:05_archive/"
for the maintainer with the text "the lock on 05_archive/ is missing" or "the lock on 05_archive/ is 30 days, 90 are
written" and ends with 1; else it closes the alert and ends with 0. An answer that is not 200 ends it with 1, and no
alert is closed. A locked file answers a deletion with the code ObjectLockedByBucketPolicy (Cloudflare, "Bucket locks").

ops/cost/steps.yaml starts check as storage.lock_check with "when: daily".
"""

from __future__ import annotations

import importlib
from typing import Any
from unittest import mock

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts

PROVES = ["ops/cost/lock.py", "ops/cost/steps.yaml", "ops/cost/__init__.py", "ingestion/common/archive.py"]
DAY = 86400
OLD = "05_archive/nbp/raw/old.bin"
RECEIPT = "01_landing/nbp/snapshot/data/rates/20240101T000000Z__20240101T000000Z.receipt.json"
FIRST = "meta/first_published_value/data/00001.parquet"


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.cost.lock")


def lock(days: float | None, prefix: str | None = "05_archive/", enabled: bool = True) -> dict[str, Any]:
    """A rule as the storage gives it; None: for ever."""
    condition = {"type": "Indefinite"} if days is None else {"type": "Age", "maxAgeSeconds": int(days * DAY)}
    return {"id": f"r{days}", "enabled": enabled, "condition": condition, **({"prefix": prefix} if prefix else {})}


def asked_to_delete(files: Bucket, key: str) -> str:
    """The answer for one file that is kept for good, next to one that may go."""
    files.put("landing", key, days=900)
    files.put("landing", OLD, days=900)
    said = program().delete(files, "landing", [OLD, key])
    if files.keys("landing") != [key] or len(said) != 1 or not said[0].startswith(f"{key}: refused, "):
        return f"{said}, left {files.keys('landing')}"
    return said[0].removeprefix(f"{key}: ")


def orphans(files: Bucket) -> str:
    """The clean-up of files without a table, asked to delete everything it finds."""
    from ops import orphan_files

    names = [FIRST, RECEIPT.replace("01_landing", "_control/receipts")]
    for key in names:
        files.put("lake", key, days=900)
    nothing: Any = (set(), {}, [])
    unused = mock.patch.object(orphan_files, "catalog", mock.Mock())
    with unused, mock.patch.object(orphan_files, "referenced_files", lambda *_: nothing):
        orphan_files.main(["--delete"])
    return "both stay" if files.keys("lake") == sorted(names) else f"left {files.keys('lake')}"


def in_store(scene: Any, *more: Any) -> Any:
    """The scene with empty storages."""

    def play() -> Any:
        with bucket() as files:
            return scene(files, *more)

    return play


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of STORE-011."""
    lock(90, "05_archive/nbp/")

    four = "S-STORE-011-4"
    cases.same(four, "receipt of 2024", found=in_store(asked_to_delete, RECEIPT), expected="refused, receipt")
    older = "05_archive/eurostat/landing_receipts_v1/nama/1.json"
    cases.same(four, "older receipt", found=in_store(asked_to_delete, older), expected="refused, receipt")
    first = "refused, first published value"
    cases.same(four, "first value of 2026", found=in_store(asked_to_delete, FIRST), expected=first)
    cases.same(four, "files without a table", found=in_store(orphans), expected="both stay")
    cases.same(four, "an original is not kept for good", found=lambda: program().kept(OLD), expected="")


def main() -> int:
    """Runs them; nothing leaves this machine."""
    cases = Cases()
    with alerts() as noted, bucket():
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
