"""The one list of everything that exists, table meta.catalogue_entry (CAT-001, CAT-004). Read by CAT-005, EXPL-001."""

from pathlib import Path
from typing import Any

TABLE = "meta.catalogue_entry"
COLUMNS = (
    "key",  # "<kind>:<name>", one row each
    "kind",  # "source", "table", "column", "dimension", "measure" or "kpi"
    "name",
    "name_en",
    "name_pl",
    "description",
    "state",
    "unit",
    "subject",
    "publisher",
    "link",
    "terms",
    "terms_link",
    "details",  # JSON: what only this kind has, under the names of light_file.py
    "written",  # "2026-12-27T03:42:00Z", when its content last changed
)


def entries(catalog: Any, root: Path | None = None) -> list[dict[str, str]]:
    """One row per source, table, column, dimension, measure and KPI, sorted by key, with every name of COLUMNS but
    "written". Every value is a text, "" when there is none; "details" is "{}" then."""


def written(kept: list[dict[str, str]], new: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
    """(rows of new to write, keys of kept that no longer exist). A row that did not change is in neither."""


def main(now: str = "") -> int:
    """The step catalogue.entries, in every build."""
