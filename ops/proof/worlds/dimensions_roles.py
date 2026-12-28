"""What the checks of DIM-015 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import csv
from datetime import date
import io
from typing import Any

from ops.proof.store import ROOT, ProofError, Store

STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.dim_organisation"
BANK, ISSUER, STRANGER, BRANCH = (f"LEI000000000000000{number}" for number in ("B01", "I02", "S03", "K04"))
KRS = [
    ("0000000001", "BANK PRÓBNY S.A.", "1111111111", "11111111100000", True),
    ("0000000002", "UCZELNIA PRÓBNA SP. Z O.O.", "2222222222", "22222222200000", True),
    ("0000000003", "SPÓŁKA TRZECIA", "3333333333", None, True),
    ("0000000004", "PODWÓJNA A", "4444444444", "44444444400000", True),
    ("0000000005", "PODWÓJNA B", "4444444444", None, True),
]
GLEIF = [
    (BANK, "Bank Próbny S.A.", "GENERAL", "PL", "PL", "RA000484", "0000000001"),
    (ISSUER, "Emitent", "GENERAL", "PL", "PL", "RA000999", "7"),
]
UK = [("01234567", "ETA LTD")]
RSPO = [
    (12345, 2024, True, "Szkoła podstawowa"),
    (12345, 2025, True, "Liceum ogólnokształcące"),
    (12346, 2023, False, "Biblioteka pedagogiczna"),
]
RADON = [
    ("u-1", "Uczelnia Próbna", "222222222", "2222222222", "0000000002"),
    ("u-2", "Uniwersytet Sam", "555555555", "5555555555", None),
    ("u-3", "Spółka Trzecia", "333333333", "3333333333", None),
    ("u-4", "Podwójna Szkoła", None, "4444444444", None),
    ("u-5", "Instytut bez numeru", None, None, None),
    ("u-6", "Podwójna A", "444444444", None, None),
]
KNF = [
    ("ae1", "Bank Próbny S.A.", BANK, None),
    ("ae2", "BANK PRÓBNY Dom Maklerski", BANK, None),
    ("ae3", "Fundusz bez LEI", None, BANK),
    ("ae4", "Oddział", BRANCH, None),
]
ESEF = [
    (ISSUER, "EMITENT", date(2024, 12, 31)),
    (STRANGER, "Stary Obcy", date(2023, 12, 31)),
    (STRANGER, "Obcy", date(2024, 12, 31)),
    (BANK, "BANK PRÓBNY S.A.", date(2024, 12, 31)),
]
OPENALEX = [("I77", "Uniwersytet Sam")]


class Organisations:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows(TABLE) if store.exists(TABLE) else []
        if not self.rows or "roles" not in self.rows[0]:
            self.rows = []

    def of(self, column: str, value: str) -> list[dict[str, Any]]:
        """The organisations with this number; column register_numbers holds several."""
        if not self.rows:
            raise ProofError("no list of organisations with roles")
        if column == "register_numbers":
            return [row for row in self.rows if f"|{value}|" in (row[column] or "")]
        return [row for row in self.rows if row[column] == value]

    def told(self, column: str, value: str, *names: str) -> list[tuple[Any, ...]]:
        return [tuple(row[name] for name in names) for row in self.of(column, value)]


def words(rows: list[dict[str, Any]], what: str = "") -> str:
    said = [f"{len(rows)} row{'s' if len(rows) != 1 else ''}"]
    if what == "roles":
        roles = [role for row in rows for role in (row["roles"] or "").split("|") if role]
        said.append(f"{len(roles)} role{'s' if len(roles) != 1 else ''}")
    if what == "known":
        said.append('"unknown"' if all(row["is_inferred"] for row in rows) else '"known"')
    return ", ".join(said)


def names_of_roles() -> dict[str, str]:
    text = (ROOT / "warehouse/dimension_rules/roles.csv").read_text(encoding="utf-8")
    return {row["role_key"]: row["name_en"] for row in csv.DictReader(io.StringIO(text))}
