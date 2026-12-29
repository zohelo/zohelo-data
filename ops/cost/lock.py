"""The lock of the storage on original files: the daily check that it is written, and writing it by hand (STORE-001)."""

from __future__ import annotations

from datetime import UTC, datetime
import os
from typing import Any

import requests

from ops.alerts import cause

PREFIX = "05_archive/"  # in the storage STORAGE_LANDING_BUCKET_NAME
DAYS = 90
RULE_ID = "originals-90d"
CAUSE = f"lock:{PREFIX}"
DAY_SECONDS = 86400
TIMEOUT = 30
CHUNK = 1000  # the most names the storage deletes in one request
REFUSED = "ObjectLockedByBucketPolicy"  # the code of a file that the lock keeps
RECEIPT_MARKS = (".receipt.", "landing_receipts")  # the names of receipts, which are kept for good
FIRST_MARK = "first_published_value"  # the folder of first published values, which is kept for good


def _address() -> str:
    """The address of the lock of the landing storage."""
    account = os.environ["PLATFORM_ACCOUNT_ID"]
    bucket = os.environ["STORAGE_LANDING_BUCKET_NAME"]
    return f"https://api.cloudflare.com/client/v4/accounts/{account}/r2/buckets/{bucket}/lock"


def _headers() -> dict[str, str]:
    """The key that may write the lock."""
    return {"Authorization": f"Bearer {os.environ['STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN']}"}


def _prefix(rule: dict[str, Any]) -> str:
    """The folder a rule is about; no prefix is every file."""
    return rule.get("prefix") or ""


def _days(rule: dict[str, Any]) -> float:
    """The age in days that a rule keeps a file for; infinity for ever."""
    if rule["condition"]["type"] == "Indefinite":
        return float("inf")
    return rule["condition"]["maxAgeSeconds"] / DAY_SECONDS


def _covers(rule: dict[str, Any]) -> bool:
    """Whether an enabled rule of the kind Age or Indefinite holds the files under PREFIX."""
    return (
        bool(rule.get("enabled"))
        and rule["condition"]["type"] in ("Age", "Indefinite")
        and PREFIX.startswith(_prefix(rule))
    )


def _held(rules: list[dict[str, Any]]) -> float | None:
    """The days that the longest covering rule keeps; None when no rule covers PREFIX."""
    found = [rule for rule in rules if _covers(rule)]
    if not found:
        return None
    longest = max(len(_prefix(rule)) for rule in found)
    return max(_days(rule) for rule in found if len(_prefix(rule)) == longest)


def _verdict(days: float | None) -> int:
    """Closes the alert when the lock is long enough, else raises it with the reason."""
    if days is not None and days >= DAYS:
        cause.close_alert(CAUSE)
        return 0
    if days is None:
        what = f"the lock on {PREFIX} is missing"
    else:
        what = f"the lock on {PREFIX} is {int(days)} days, {DAYS} are written"
    cause.raise_alert(
        CAUSE,
        what,
        datetime.now(UTC).date().isoformat(),
        f"files under {PREFIX}",
        "write the lock with python -m ops.cost.lock",
    )
    return 1


def _delete_batch(client: Any, bucket: str, keys: list[str]) -> list[str]:
    """Deletes these names together; the lines of those the lock refuses, and an error for any other fault."""
    answer = client.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": key} for key in keys]})
    said: list[str] = []
    for item in answer.get("Errors", []):
        if item["Code"] != REFUSED:
            raise RuntimeError(f"{item['Key']}: {item['Code']}")
        said.append(f"{item['Key']}: refused by the lock")
    return said


def kept(key: str) -> str:
    """Why a file is kept for good whatever its age: "receipt" or "first published value"; "" for other files."""
    if any(mark in key for mark in RECEIPT_MARKS):
        return "receipt"
    if FIRST_MARK in key:
        return "first published value"
    return ""


def delete(client: Any, bucket: str, keys: list[str]) -> list[str]:
    """Deletes the names that the lock allows; the lines of those that it refuses."""
    said = [f"{key}: refused, {kept(key)}" for key in keys if kept(key)]
    free = [key for key in keys if not kept(key)]
    for start in range(0, len(free), CHUNK):
        said += _delete_batch(client, bucket, free[start : start + CHUNK])
    return said


def check() -> int:
    """The daily check: the lock of the storage keeps PREFIX for DAYS, else an alert says so; 1 when it is not
    answered."""
    answer = requests.get(_address(), headers=_headers(), timeout=TIMEOUT)
    if answer.status_code != 200:
        return 1
    return _verdict(_held(answer.json()["result"]["rules"]))


def set_lock() -> int:
    """By hand: writes the lock of PREFIX for DAYS and leaves every other rule as it is."""
    answer = requests.get(_address(), headers=_headers(), timeout=TIMEOUT)
    answer.raise_for_status()
    rules = [rule for rule in answer.json()["result"]["rules"] if rule.get("prefix") != PREFIX]
    rules.append(
        {
            "id": RULE_ID,
            "enabled": True,
            "prefix": PREFIX,
            "condition": {"type": "Age", "maxAgeSeconds": DAYS * DAY_SECONDS},
        }
    )
    sent = requests.put(_address(), headers=_headers(), json={"rules": rules}, timeout=TIMEOUT)
    sent.raise_for_status()
    return 0


if __name__ == "__main__":
    raise SystemExit(set_lock())
