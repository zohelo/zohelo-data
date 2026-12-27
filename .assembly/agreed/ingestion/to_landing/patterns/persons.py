"""Files of sources with private persons are reduced before they are stored (FETCH-021, FETCH-024)."""

from pathlib import Path


def ready(source: str, body: bytes, extension: str) -> bytes:
    """What may be stored: ops.access.persons.reduce for a source with rules, else the same bytes."""


def other_ways(root: Path) -> list[str]:
    """The sources with persons whose program stores files without `ready`, in the order of their names."""


def check_pull_request(root: Path) -> list[str]:
    """Empty until FETCH-024; from then on the names of other_ways."""
