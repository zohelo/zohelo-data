"""Scenario check of STORE-010: the storage refuses to delete young originals.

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

from hashlib import sha256
import importlib
import json
from typing import Any

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts

PROVES = ["ops/cost/lock.py", "ops/cost/steps.yaml", "ops/cost/__init__.py", "ingestion/common/archive.py"]
DAY = 86400
OLD = "05_archive/nbp/raw/old.bin"
YOUNG = "05_archive/nbp/raw/young.bin"


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.cost.lock")


def lock(days: float | None, prefix: str | None = "05_archive/", enabled: bool = True) -> dict[str, Any]:
    """A rule as the storage gives it; None: for ever."""
    condition = {"type": "Indefinite"} if days is None else {"type": "Age", "maxAgeSeconds": int(days * DAY)}
    return {"id": f"r{days}", "enabled": enabled, "condition": condition, **({"prefix": prefix} if prefix else {})}


def cleaned(files: Bucket) -> str:
    """Our own clean-up asks to delete an original of 10 days, and one of 91."""
    files.put("landing", OLD, days=91)
    files.put("landing", YOUNG, days=10)
    files.lock("landing", program().PREFIX, program().DAYS)
    said = program().delete(files, "landing", [YOUNG, OLD])
    return ", ".join(line.removeprefix(f"{YOUNG}: ") for line in said) + f", {len(files.keys('landing'))} left"


def moved(files: Bucket) -> str:
    """The step that moves an original to the Archive, with the lock on, two times."""
    from ingestion.common import archive

    files.lock("landing", program().PREFIX, program().DAYS)
    body = b"<rates/>" * 50
    stem = "01_landing/nbp/snapshot/data/rates/20261201T000000Z__20261201T000000Z"
    about = {"sha256": sha256(body).hexdigest(), "size_bytes": len(body), "object": {"key": f"{stem}.xml"}}
    files.put("landing", f"{stem}.receipt.json", json.dumps(about).encode())
    asked = archive.landing_objects
    done = []
    for _ in range(2):
        files.put("landing", f"{stem}.xml", body)
        item = asked(files, "landing", "nbp")[about["sha256"]]
        done.append(archive.ensure_archive(files, "landing", "nbp", item))
        files.delete_object("landing", item["key"])
    left = files.keys("landing")
    copies = [key for key in left if key.startswith("05_archive/nbp/raw/" + about["sha256"])]
    if done != ["copied", "reused"] or len(copies) != 1:
        return f"{done}, {left}"
    return "moved, receipt kept" if f"{stem}.receipt.json" in left else "moved, receipt gone"


def many(files: Bucket) -> str:
    """More files than the storage takes at once."""
    keys = [f"05_archive/nbp/raw/{number:04d}.bin" for number in range(1001)]
    for key in keys:
        files.put("landing", key, days=200)
    sizes = []
    once = files.delete_objects
    files.delete_objects = lambda **more: sizes.append(len(more["Delete"]["Objects"])) or once(**more)  # type: ignore
    said = program().delete(files, "landing", keys)
    return f"{said}, {len(files.keys('landing'))} left, at most 1000 at once: {max(sizes) <= 1000}"


def broken(files: Bucket) -> str:
    """The storage has another fault with one file."""
    files.put("landing", OLD)
    files.delete_objects = lambda **_: {"Errors": [{"Key": OLD, "Code": "InternalError"}]}  # type: ignore
    try:
        return f"ended with {program().delete(files, 'landing', [OLD])}"
    except RuntimeError:
        return "an error"


def in_store(scene: Any, *more: Any) -> Any:
    """The scene with empty storages."""

    def play() -> Any:
        with bucket() as files:
            return scene(files, *more)

    return play


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of STORE-010."""
    lock(90, "05_archive/nbp/")

    two = "S-STORE-010-2"
    cases.same(two, "10 days and 91 days", found=in_store(cleaned), expected="refused by the lock, 1 left")
    cases.same(two, "1,001 files", found=in_store(many), expected="[], 0 left, at most 1000 at once: True")
    cases.same(two, "another fault", found=in_store(broken), expected="an error")

    cases.same("S-STORE-010-3", "1 file", found=in_store(moved), expected="moved, receipt kept")


def main() -> int:
    """Runs them; nothing leaves this machine."""
    cases = Cases()
    with alerts() as noted, bucket():
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
