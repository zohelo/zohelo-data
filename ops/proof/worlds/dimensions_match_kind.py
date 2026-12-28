"""What the checks of DIM-013 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
import importlib.util
import io
from typing import Any

from ops.proof.product import Product
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/match_kind.py"
LINKS = "warehouse/dimension_lists/classification_match.csv"
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.bridge_classification_match"
COLUMNS = [
    "list", "from_version", "from_code", "to_version", "to_code", "match_kind", "from_key", "to_key", "for_calculation",
]  # fmt: skip
HEAD = "list,from_version,from_code,to_version,to_code,match_kind\n"
READS = "select * from {{ ref('bridge_classification_match') }}"


def checked(product: Product) -> list[str]:
    if not (product.root / RULE).exists():
        raise ProofError(f"no file {RULE}")
    spec = importlib.util.spec_from_file_location("match_kind_under_proof", product.root / RULE)
    if spec is None or spec.loader is None:
        raise ProofError(f"{RULE} cannot be read")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    check: Callable[[Any], list[str]] = module.check_pull_request
    return check(product.root)


def with_links(product: Product, *lines: str) -> list[str]:
    """What the check says about a list with these lines."""
    kept = product.read(LINKS)
    product.write(LINKS, HEAD + "".join(f"{line}\n" for line in lines))
    try:
        return checked(product)
    finally:
        product.write(LINKS, kept)


def with_program(product: Product, path: str, text: str) -> list[str]:
    """What the check says when the product has this program too."""
    product.write(path, text)
    try:
        return checked(product)
    finally:
        (product.root / path).unlink()


class Links:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows(TABLE) if store.exists(TABLE) else []

    def of(self, code: str, name: str = "activity") -> list[dict[str, Any]]:
        if not self.rows:
            raise ProofError(f"no table {TABLE}")
        rows = [row for row in self.rows if (row["list"], row["from_code"]) == (name, code)]
        return sorted(rows, key=lambda row: row["to_code"])

    def use(self, code: str, name: str = "activity") -> str:
        """What happens with the series of a code: joined with the new one, or only shown beside it."""
        rows = self.of(code, name)
        if [(row["match_kind"], row["for_calculation"]) for row in rows] == [("the same", True)]:
            return "joined"
        similar = all(row["match_kind"] != "the same" and row["for_calculation"] is False for row in rows)
        return "shown, not calculated" if rows and similar else "neither"

    def told(self, code: str, name: str = "activity") -> list[tuple[str, str, str]]:
        return [(row["match_kind"], row["from_key"], row["to_key"]) for row in self.of(code, name)]


def lines_of(product: Product, path: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(product.read(path))))


def strangers(product: Product) -> int:
    """The codes of the links that the shared lists do not have."""
    known = {
        (name, row["version"], row["code"])
        for name in ("activity", "spending_purpose")
        for row in lines_of(product, f"warehouse/dimension_lists/{name}.csv")
    }
    links = lines_of(product, LINKS)
    ends = {(row["list"], row[f"{end}_version"], row[f"{end}_code"]) for row in links for end in ("from", "to")}
    return len(ends - known)
