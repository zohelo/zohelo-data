"""Files of sources with private persons are reduced before they are stored (FETCH-021, FETCH-024)."""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

from ops.access import persons

WRITES = ("put_object", "upload_file", "put_new", "put_landed")


def ready(source: str, body: bytes, extension: str, entity: str = "") -> bytes:
    """What may be stored: ops.access.persons.reduce for a source with rules, else the same bytes. entity: the name of
    the file; with "persons_files" in the rules only the files whose name fits one of these patterns are reduced."""
    patterns = persons.rules().get(source, {}).get("persons_files")
    if patterns and not any(fnmatch(entity, pattern) for pattern in patterns):
        return body
    return persons.reduce(source, body, extension)


def other_ways(root: Path) -> list[str]:
    """The sources with persons whose own program stores files without `ready`, in the order of their names."""
    names: list[str] = []
    for source in sorted(persons.rules(root)):
        folder = root / "ingestion" / "to_landing" / source
        if folder.is_dir() and _writes_alone(folder):
            names.append(source)
    return names


def check_pull_request(root: Path) -> list[str]:
    """Prints "<names> listed" when there are other_ways. Empty until FETCH-024; from then on their names."""
    names = other_ways(root)
    if names:
        print(f"{', '.join(names)} listed", flush=True)
    return names


def _writes_alone(folder: Path) -> bool:
    """Whether the programs of the folder store files and none of them asks ready."""
    texts = [file.read_text(encoding="utf-8") for file in sorted(folder.rglob("*.py"))]
    writes = any(f"{call}(" in text for text in texts for call in WRITES)
    return writes and not any("persons.ready(" in text for text in texts)
