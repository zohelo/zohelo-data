"""Files of sources with private persons are reduced before they are stored (FETCH-021, FETCH-024)."""

from pathlib import Path


def ready(source: str, body: bytes, extension: str, entity: str = "") -> bytes:
    """What may be stored: ops.access.persons.reduce for a source with rules, else the same bytes. entity: the name of
    the file; with "persons_files" in the rules only the files whose name fits one of these patterns are reduced."""


def other_ways(root: Path) -> list[str]:
    """The sources with persons whose own program stores files without `ready`, in the order of their names."""


def check_pull_request(root: Path) -> list[str]:
    """Prints "<names> listed" when there are other_ways. Empty until FETCH-024; from then on their names."""
