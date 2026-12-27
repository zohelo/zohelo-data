"""Fields about private persons (ACCESS-003): ops/access/persons.yaml per source.

A name in persons_removed that ends with "?" may be missing in a file."""

from pathlib import Path
from typing import Any


class PersonsError(RuntimeError):
    """The text is "not stored: fields to remove not found"."""


def rules(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """Source to {"persons_reason": text, "persons_removed": [fields], "persons_kept": [fields]}."""


def reduce(source: str, body: bytes, extension: str, root: Path | None = None) -> bytes:
    """The file without the fields to remove. extension: ".csv" or ".json" (keys at any depth).
    The bytes of a source without rules come back unchanged; PersonsError when a named field is not in the file."""


def check_pull_request(root: Path) -> list[str]:
    """The name of every source without a persons_reason: those in persons.yaml and the entries of the register with
    "persons: true"."""
