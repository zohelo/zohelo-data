"""The lock of the storage on original files, and the one way to delete a stored file (STORE-001)."""

from typing import Any

PREFIX = "05_archive/"  # in the storage STORAGE_LANDING_BUCKET_NAME
DAYS = 90


def kept(key: str) -> str:
    """Why a file is never deleted by us, whatever its age: "receipt" (a name that ends with ".receipt.json", or a file
    in a folder whose name begins with "landing_receipts_"), "first published value" (a name that holds
    "first_published_value"), else ""."""


def delete(client: Any, bucket: str, keys: list[str]) -> list[str]:
    """Deletes the files with client.delete_objects, at most 1,000 at a time, and answers one text for each that stays:
    "<key>: refused, receipt", "<key>: refused, first published value" or "<key>: refused by the lock". Any other fault
    of the storage is raised as a RuntimeError after the rest was tried."""


def check() -> int:
    """The step storage.lock_check, daily: compares the lock of the storage with PREFIX and DAYS."""


def set_lock() -> int:
    """By hand, "python -m ops.cost.lock": writes the lock and leaves every other rule as it is."""
