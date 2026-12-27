"""Stands in for the settings about persons (ops/access/persons.py, ACCESS-003).

    with Settings({"sejm": {"persons_removed": ["birthDate", "email?"]}}).around() as settings:
        run_the_source()
    settings.seen      the source and the extension of every file that was asked about

It removes the named fields of a .csv or .json file at any depth, as the agreed program does. A name that ends with "?"
may be missing; when another one is in no entry, or the file is of another kind, it raises PersonsError.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import csv
import io
import json
from typing import Any

from ops.proof.stand_in import stand_in

LOST = "not stored: fields to remove not found"


class PersonsError(RuntimeError):
    """What the program raises."""


class Settings:
    """The settings of a check."""

    def __init__(self, rules: dict[str, dict[str, Any]]) -> None:
        self.all = rules
        self.seen: list[tuple[str, str]] = []

    def rules(self, *_: Any, **__: Any) -> dict[str, Any]:
        """What the settings file holds."""
        return self.all

    def reduce(self, source: str, body: bytes, extension: str, *_: Any, **__: Any) -> bytes:
        """The file without the named fields."""
        self.seen.append((source, extension))
        names = self.all.get(source, {}).get("persons_removed", [])
        if not names:
            return body
        if extension not in (".csv", ".json"):
            raise PersonsError(LOST)
        found: set[str] = set()
        gone = {name.rstrip("?") for name in names}

        def left(node: Any) -> Any:
            if isinstance(node, list):
                return [left(one) for one in node]
            if not isinstance(node, dict):
                return node
            found.update(gone & set(node))
            return {key: left(value) for key, value in node.items() if key not in gone}

        reduced = left(json.loads(body) if extension == ".json" else list(csv.DictReader(io.StringIO(body.decode()))))
        if any(name not in found for name in names if not name.endswith("?")):
            raise PersonsError(LOST)
        return json.dumps(reduced, ensure_ascii=False).encode() if extension == ".json" else table(reduced)

    @contextmanager
    def around(self) -> Iterator[Settings]:
        """Takes the place of ops/access/persons.py for as long as the block runs."""
        with stand_in("ops.access.persons", rules=self.rules, reduce=self.reduce, PersonsError=PersonsError):
            yield self


def table(rows: list[dict[str, Any]]) -> bytes:
    """The rows as CSV."""
    text = io.StringIO()
    writer = csv.DictWriter(text, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode()
