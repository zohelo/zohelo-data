"""The terms of one dataset and area (ACCESS-006): ops/access/terms_exceptions.csv before the terms of the source."""

from pathlib import Path
from typing import Any


def terms_for(source: str, dataset: str = "", area: str = "", root: Path | None = None) -> dict[str, Any] | None:
    """The terms as ops/access/terms.py gives them, with "commercial" (True or False) and "owner" (the owner of the
    data when it is not the source, else ""). None when the terms of the source are not settled. area is the code of
    the publisher, for example "PL" or "TR"."""
