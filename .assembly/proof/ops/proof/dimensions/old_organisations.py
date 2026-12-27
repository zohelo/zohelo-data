"""Scenario check of DIM-016: the seven old lists of organisations can go, once the shared list has all their rows.

Written by the architect; this file is the whole issue, there is nothing else to write. It builds the seven tables and
gold.dim_organisation (DIM-014, DIM-015) from the same rows, looks for old rows that the shared list lacks and for
program files that still read an old table, and prints what follows for each table. It deletes nothing: a removal needs
the approval of the architect and is an issue of its own."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.organisations import put_companies, put_institutions
from ops.proof.product import Product, tables
from ops.proof.store import ROOT, ProofError, Store

PROVES = ["ops/proof/dimensions/old_organisations.py"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
SHARED = "gold.dim_organisation"
# old table: its key, and the sign of that number in register_numbers, or the column that holds it
OLD = {
    "rspo_institution": ("rspo_number", "RSPO:"),
    "radon_institution": ("institution_uuid", "POLON:"),
    "knf_supervised_entity": ("entry_id", "KNF:"),
    "esef_issuer": ("lei", "lei"),
    "institution_openalex": ("institution_id", "OPENALEX:"),
    "krs_entity": ("krs_number", "krs"),
    "company_uk_poland_origin": ("company_number", "GB-COH:"),
}
KRS = [("0000000001", "BANK PRÓBNY S.A.", "1111111111", "11111111100000", True)]
GLEIF = [("LEI00000000000000B01", "Bank Próbny", "GENERAL", "PL", "PL", "RA000484", "0000000001")]
UK = [("01234567", "ETA LTD")]
RSPO = [(1, 2024, True, "Szkoła"), (1, 2025, True, "Szkoła"), (2, 2023, False, "Biblioteka")]
RADON = [("u-1", "Uczelnia", "555555555", "5555555555", None), ("u-2", "Bank Próbny", None, None, "0000000001")]
KNF = [("ae1", "Bank Próbny", "LEI00000000000000B01", None), ("ae2", "Fundusz", None, "LEI00000000000000B01")]
ESEF = [
    ("LEI00000000000000B01", "Bank Próbny", date(2024, 12, 31)),
    ("LEI00000000000000S02", "Obcy", date(2024, 12, 31)),
]
OPENALEX = [("I1", "Institute"), ("I2", "Uczelnia")]


def missing(table: str, old: Iterable[dict[str, Any]], shared: Iterable[dict[str, Any]]) -> list[str]:
    """The keys of an old table that the shared list does not have."""
    column = OLD[table][0]
    numbers = {number for row in shared for number in numbers_of(row, table)}
    return sorted(str(row[column]) for row in old if str(row[column]) not in numbers)


def numbers_of(row: dict[str, Any], table: str) -> list[str]:
    """The numbers of an organisation in the register of an old table."""
    sign = OLD[table][1]
    if not sign.endswith(":"):
        return [str(row[sign])]
    numbers = (row["register_numbers"] or "").strip("|").split("|")
    return [number.removeprefix(sign) for number in numbers if number.startswith(sign)]


def readers(table: str, root: Path = ROOT) -> list[str]:
    """The program files that read an old table: a model, a test, a program or a setting of the semantic layer."""
    found = []
    pattern = re.compile(rf"ref\(\s*['\"]{table}['\"]\s*\)|\bgold\.{table}\b")
    for part in ("warehouse", "ingestion", "ops"):
        for path in sorted((root / part).rglob("*.*")):
            name = path.relative_to(root).as_posix()
            settings = path.suffix == ".yml" and name.startswith("warehouse/semantic_models/")
            if not (path.suffix in (".sql", ".py") or settings) or name.startswith(("ops/proof/", "warehouse/target/")):
                continue
            text = path.read_text(encoding="utf-8")
            text = re.sub(r"\{#.*?#\}", "", text, flags=re.S) if path.suffix == ".sql" else text
            text = re.sub({".sql": r"--.*", ".py": r"(?m)^\s*#.*"}.get(path.suffix, r"#.*"), "", text)
            if pattern.search(text):
                found.append(name)
    return found


def decided(lacking: list[str], reading: list[str]) -> str:
    """What follows for an old table. Nothing is deleted here."""
    if lacking:
        return f"stays, {len(lacking)} rows missing: {', '.join(lacking[:5])}"
    return f"stays, read by {', '.join(reading)}" if reading else "listed, 0 deleted"


class Lists:
    """The old tables and the shared list, built from the same rows."""

    def __init__(self, store: Store) -> None:
        put_companies(store, KRS, GLEIF, UK)
        put_institutions(store, RSPO, RADON, KNF, ESEF, OPENALEX)
        store.put(
            "gold_stage.map_geography",
            [{"source_system": "radon", "source_code": "none", "geography_key": "PL", "matched": True}],
        )
        tables(store, *OLD)
        self.old = {name: store.rows(f"gold.{name}") for name in OLD}
        self.shared: list[dict[str, Any]] = []
        if (ROOT / "warehouse/models/gold/dimensions/dim_organisation.sql").exists():
            tables(store, "dim_organisation")
            self.shared = store.rows(SHARED)

    def lacks(self, name: str) -> list[str]:
        if not self.shared:
            raise ProofError(f"no table {SHARED}")
        return missing(name, self.old[name], self.shared)

    def without(self, name: str) -> list[str]:
        """What is said when the shared list has lost one organisation."""
        if not self.shared:
            raise ProofError(f"no table {SHARED}")
        last = self.old[name][-1]
        kept = [row for row in self.shared if str(last[OLD[name][0]]) not in numbers_of(row, name)]
        return missing(name, [last], kept)


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        lists = Lists(store)
        cases.same(
            "S-DIM-016-1",
            "7 tables",
            found=lambda: f"{sum(len(lists.lacks(name)) for name in OLD)} rows missing",
            expected="0 rows missing",
        )
        cases.same(
            "S-DIM-016-1",
            "the rows that were compared",
            found=lambda: [len(rows) for rows in lists.old.values()] if lists.shared else "no shared list",
            expected=[2, 2, 2, 2, 2, 1, 1],
        )
        cases.same(
            "S-DIM-016-1",
            "one organisation taken out of the shared list",
            found=lambda: [len(lists.without(name)) for name in OLD],
            expected=[1] * 7,
        )
        name = "institution_openalex"
        cases.same(
            "S-DIM-016-3",
            "0 readers",
            found=lambda: decided(lists.lacks(name), readers(name, product.root)),
            expected="listed, 0 deleted",
        )
        product.write("warehouse/models/gold/asks.sql", f"select * from {{{{ ref('{name}') }}}}\n")
        product.write("warehouse/models/gold/speaks.sql", f"{{# gold.{name} #}}\nselect 1 -- ref('{name}')\n")
        cases.same(
            "S-DIM-016-2",
            "1 reader",
            found=lambda: decided(lists.lacks(name), readers(name, product.root)).split(",")[0],
            expected="stays",
        )
        cases.same(
            "S-DIM-016-2",
            "the reader is named",
            found=lambda: decided(lists.lacks(name), readers(name, product.root)),
            expected="stays, read by warehouse/models/gold/asks.sql",
        )
        cases.same(
            "S-DIM-016-2",
            "a table with a missing row",
            found=lambda: decided(lists.without(name), []),
            expected="stays, 1 rows missing: I2",
        )
        if lists.shared:
            for table in OLD:
                print(f"{table}: {decided(lists.lacks(table), readers(table))}")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
