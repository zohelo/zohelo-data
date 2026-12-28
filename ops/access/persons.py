"""Fields about private persons (ACCESS-003): ops/access/persons.yaml per source.

A name in persons_removed that ends with "?" may be missing in a file."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import yaml

from ingestion.common import register

ROOT = Path(__file__).resolve().parents[2]
FILE = Path("ops") / "access" / "persons.yaml"
LOST = "not stored: fields to remove not found"


class PersonsError(RuntimeError):
    """The text is "not stored: fields to remove not found"."""


def rules(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """Source to {"persons_reason": text, "persons_removed": [fields], "persons_kept": [fields]}."""
    return yaml.safe_load(((root or ROOT) / FILE).read_text(encoding="utf-8")) or {}


def reduce(source: str, body: bytes, extension: str, root: Path | None = None) -> bytes:
    """The file without the fields to remove. extension: ".csv" or ".json" (keys at any depth).
    The bytes of a source without rules come back unchanged; PersonsError when a named field is not in the file."""
    rule = rules(root).get(source, {})
    removed: list[str] = rule.get("persons_removed") or []
    if not removed:
        return body
    try:
        if extension == ".csv":
            return _reduce_csv(body, removed)
        if extension == ".json":
            return _reduce_json(body, removed)
    except (IndexError, UnicodeDecodeError, ValueError) as fault:
        raise PersonsError(LOST) from fault
    raise PersonsError(LOST)


def check_pull_request(root: Path) -> list[str]:
    """The name of every source without a persons_reason: those in persons.yaml and the entries of the register with
    "persons: true"."""
    found = rules(root)
    marked = {str(entry["source_system"]) for entry in register.entries(root) if entry.get("persons") is True}
    return sorted(name for name in set(found) | marked if not _has_reason(found.get(name)))


def _has_reason(rule: dict[str, Any] | None) -> bool:
    """Whether the rule holds a reason that is more than blanks."""
    reason = rule.get("persons_reason") if rule else None
    return isinstance(reason, str) and reason.strip() != ""


def _names(removed: list[str]) -> set[str]:
    """The names to remove, without the "?" that marks a name which may be missing."""
    return {name.removesuffix("?") for name in removed}


def _check_found(found: list[str], removed: list[str]) -> None:
    """Raises PersonsError when a name that must be found is not among found."""
    if any(name not in found for name in removed if not name.endswith("?")):
        raise PersonsError(LOST)


def _reduce_csv(body: bytes, removed: list[str]) -> bytes:
    """The CSV text without the named columns; the other cells keep their text and their order."""
    rows = list(csv.reader(io.StringIO(body.decode("utf-8"), newline="")))
    header = rows[0]
    _check_found(header, removed)
    drop = _names(removed)
    keep = [index for index, name in enumerate(header) if name not in drop]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow([row[index] for index in keep])
    return out.getvalue().encode("utf-8")


def _reduce_json(body: bytes, removed: list[str]) -> bytes:
    """The JSON text without the named keys at any depth, in UTF-8 with the letters as they are."""
    value = json.loads(body.decode("utf-8"))
    _check_found(_keys(value), removed)
    cut = _without(value, _names(removed))
    return json.dumps(cut, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _keys(value: Any) -> list[str]:
    """Every key of the JSON value, at any depth."""
    if isinstance(value, dict):
        return [key for item, inner in value.items() for key in (item, *_keys(inner))]
    if isinstance(value, list):
        return [key for inner in value for key in _keys(inner)]
    return []


def _without(value: Any, drop: set[str]) -> Any:
    """The JSON value with the keys of drop removed at any depth."""
    if isinstance(value, dict):
        return {item: _without(inner, drop) for item, inner in value.items() if item not in drop}
    if isinstance(value, list):
        return [_without(inner, drop) for inner in value]
    return value
