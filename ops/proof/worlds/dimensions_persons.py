"""What the checks of DIM-007 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
import importlib.util
from typing import Any

from ops.proof.product import Product
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/persons.py"
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.dim_person"
COLUMNS = [
    "person_sk",
    "person_key",
    "chamber",
    "term",
    "member_number",
    "name",
    "office_from",
    "office_to",
    "in_office",
    "possible_same_as",
    "is_special",
    "is_inferred",
]
# term, number, name and constituency of made-up members of the Sejm
MEMBERS = [
    (9, 11, "Anna", "Próbna", 13, True),
    (10, 27, "Anna", "Próbna", 13, True),
    (9, 12, "Jan", "Wzorowy", 5, True),
    (10, 28, "Jan", "Wzorowy", 6, True),
    (10, 31, "Ewa", "Podwójna", 19, True),
    (10, 32, "Ewa", "Podwójna", 19, False),
    (9, 14, "Ewa", "Podwójna", 19, True),
    (8, 15, "Piotr", "Trzykrotny", 1, True),
    (9, 16, "Piotr", "Trzykrotny", 1, True),
    (10, 17, "Piotr", "Trzykrotny", 1, True),
    (6, 18, "Adam", "Dawny", 2, False),
]
SENATORS = [(1050, "Anna Próbna", None), (1051, "Zofia Skrócona", date(2024, 11, 17))]


def fill(store: Store) -> None:
    basis = {"club": "K", "district_name": "D", "voivodeship": "V", "source_version": "1", "raw_sha256": "0"}
    names = ("term", "mp_id", "first_name", "last_name", "district_num", "is_active")
    store.put("silver.sejm_mps", [{**basis, **dict(zip(names, row, strict=True))} for row in MEMBERS])
    store.put(
        "silver.senat_senators",
        [
            {
                "senator_id": number, "term": 11, "name": name, "slug": "s", "in_office": ended is None,
                "mandate_ended_on": ended, "source_version": "1", "raw_sha256": "0",
            }
            for number, name, ended in SENATORS
        ],
    )  # fmt: skip
    trader = {"name": "Olga Prywatna", "owner_name": "Olga Prywatna", "nip": "0000000000"}
    for table in ("silver.krs_entities", "silver.ceidg_firms"):
        store.put(table, [trader])


def rule(product: Product) -> Callable[[Any], list[str]]:
    if not (product.root / RULE).exists():
        raise ProofError(f"no file {RULE}")
    spec = importlib.util.spec_from_file_location("persons_under_proof", product.root / RULE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check_pull_request  # type: ignore[no-any-return]


class People:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows(TABLE) if store.exists(TABLE) else []

    def named(self, name: str, chamber: str = "sejm") -> list[dict[str, Any]]:
        if not self.rows:
            raise ProofError(f"no table {TABLE}")
        found = [row for row in self.rows if row["name"] == name and row["chamber"] == chamber]
        return sorted(found, key=lambda row: (row["term"], row["member_number"]))

    def count(self, name: str, what: str) -> str:
        rows = self.named(name)
        persons = len({row["person_key"] for row in rows})
        words = f"{persons} person{'s' if persons != 1 else ''}"
        if what == "offices":
            return f"{words}, {len(rows)} offices"
        listed = sum(row["possible_same_as"] is not None for row in rows)
        return f"{words}, {listed} case{'s' if listed != 1 else ''} listed" if what == "cases" else words

    def offices(self, name: str, chamber: str = "sejm") -> list[tuple[Any, ...]]:
        names = ("person_key", "term", "office_from", "office_to", "in_office", "possible_same_as")
        return [tuple(row[name] for name in names) for row in self.named(name, chamber)]
