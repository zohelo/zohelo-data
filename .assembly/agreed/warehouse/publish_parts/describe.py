"""The description beside a table file, a Data Package (https://datapackage.org, PUBL-014)."""

from typing import Any


class NotOffered(ValueError):
    """The text says why the whole dataset is refused."""


def terms(values: list[dict[str, Any]]) -> dict[str, str]:
    """{"name", "path"}: key and address of the terms under which the file stands, from terms_for() for every source,
    dataset and area of the values and file_terms() for all of their keys. NotOffered when one value has no settled
    terms, or when file_terms() refuses."""


def describe(name: str, entry: dict[str, Any], rows: list[dict[str, Any]], file: str, body: bytes) -> dict[str, Any]:
    """The content of <name>.datapackage.json. entry: the line of the list. rows: the rows of the table file. file: the
    name under which the table file stands in the set, without its folder."""
