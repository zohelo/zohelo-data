"""What the checks of DIM-014 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from typing import Any

from ops.proof.organisations import NO_KEYS
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/organisation.py"
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.dim_organisation"
COLUMNS = [
    "organisation_sk",
    "organisation_key",
    "name",
    "krs",
    "regon",
    "nip",
    "lei",
    "register_numbers",
    "country",
    "other_names",
    "registers_differ",
    "is_current",
    "is_special",
    "is_inferred",
]
KRS = [
    ("0000000001", "ALFA SPÓŁKA AKCYJNA", "1111111111", "11111111100000", True),
    ("0000000002", "BETA SPÓŁKA AKCYJNA", "2222222222", "22222222200000", True),
    ("0000000003", "GAMMA SP. Z O.O.", "3333333333", "33333333300000", True),
    ("0000000004", "GAMMA SP. Z O.O.", "4444444444", "44444444412345", True),
    ("0000000005", None, None, None, False),
    ("0000000006", "DELTA", "3333333333", None, True),
]
GLEIF = [
    ("LEI00000000000000A01", "Alfa  Spółka Akcyjna", "GENERAL", "PL", "PL", "RA000484", "0000000001"),
    ("LEI00000000000000B02", "Beta S.A.", "GENERAL", "PL", "PL", "RA000484", "0000000002"),
    ("LEI00000000000000C04", "Gamma One", "GENERAL", "PL", "PL", "RA000484", "0000000004"),
    ("LEI00000000000000D04", "Gamma Two", "GENERAL", "PL", "PL", "RA000484", "0000000004"),
    ("LEI00000000000000E05", "Epsilon", "GENERAL", "PL", "PL", "RA000484", "0000000005"),
    ("LEI00000000000000F06", "Zeta GmbH", "GENERAL", "DE", "PL", "RA000242", "HRB 1"),
    ("LEI00000000000000G07", "ETA LTD", "GENERAL", "GB", "GB", "RA000585", "01234567"),
    ("LEI00000000000000H08", "Jan Prywatny", "SOLE_PROPRIETOR", "PL", "PL", "RA000999", "1"),
    ("LEI00000000000000I09", "Far Away Inc", "GENERAL", "US-DE", "US", "RA000602", "0000000001"),
]  # fmt: skip
UK = [("01234567", "ETA LTD"), ("07654321", "THETA LTD")]


class Organisations:
    def __init__(self, store: Store) -> None:
        rows = store.rows(TABLE) if store.exists(TABLE) else []
        self.rows = [row for row in rows if row["organisation_key"] not in NO_KEYS]  # DIM-015 adds those

    def with_name(self, *names: str) -> list[dict[str, Any]]:
        if not self.rows:
            raise ProofError(f"no table {TABLE}")
        found = [row for row in self.rows if (row["name"] or "").lower() in [name.lower() for name in names]]
        return sorted(found, key=lambda row: str(row["organisation_key"]))

    def numbers(self, *names: str) -> str:
        rows = self.with_name(*names)
        count = sum(rows[0][name] is not None for name in ("krs", "regon", "nip", "lei")) if rows else 0
        return f"{len(rows)} row{'s' if len(rows) != 1 else ''}, {count} numbers"

    def differing(self, *names: str) -> str:
        rows = self.with_name(*names)
        words = "registers differ" if rows and rows[0]["registers_differ"] else "registers agree"
        return f'{len(rows)} row{"s" if len(rows) != 1 else ""}, "{words}"'

    def values(self, *columns: str) -> list[tuple[Any, ...]]:
        rows = [row for row in self.rows if not row["is_special"]]
        return [tuple(row[name] for name in columns) for row in sorted(rows, key=lambda row: row["organisation_key"])]
