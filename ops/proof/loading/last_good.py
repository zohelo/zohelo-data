"""Scenario check of LOAD-001: a bad file never empties a table.

Written by the architect before the code. It starts the steps of the pipeline in the temporary store and reads what
they leave behind, so the names inside the two programs are free. What it relies on:

    bronze.load     prints, when the newest file of an item is not in a table but an older one is, a warning line with
                    "<item>: newest file refused, version of <day the kept file was fetched> stays"
    bronze.verify   prints its summary as JSON; under "latest_only" each table has "superseded" (rows left over, a
                    fault) and "kept" (files that stay because the newest one was refused, no fault)
    latest.prune    decides for each table by the files that this table holds
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = [
    "ingestion/common/latest.py",
    "ingestion/common/lineage.py",
    "ingestion/common/bronze_files.py",
    "ingestion/common/bulk_bronze.py",
]
SOURCE = "nbp_interest_rates"
TABLE = "bronze.nbp_interest_rate_items"
ITEM = "rates_archive"
RATES = ("ref", "lom", "red", "dep")


def rates(rows: int, *, unknown: str = "") -> bytes:
    """An archive of rates with so many rows. `unknown`: an attribute for which the loader refuses it."""
    lines = [
        f'<pozycje obowiazuje_od="{1998 + n // 48}-{n // 4 % 12 + 1:02d}-01">'
        f'<pozycja id="{RATES[n % 4]}" oprocentowanie="{n % 20},{n % 100:02d}"{unknown}/></pozycje>'
        for n in range(rows)
    ]
    return f"<stopy_procentowe_archiwum>{''.join(lines)}</stopy_procentowe_archiwum>".encode()


FILES = {"A": rates(390), "B": rates(391, unknown=' waluta="PLN"'), "C": rates(392)}
DAYS = {"A": "20261217T124000Z", "B": "20261224T124000Z", "C": "20261231T124000Z"}


class Bank:
    """The table of the interest rates after each of the three files was fetched and loaded."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.printed = ""

    def load(self, version: str) -> None:
        """One more file arrives and the step that loads it runs, with the clean-up that belongs to it."""
        self.store.land(SOURCE, ITEM, FILES[version], version=DAYS[version], ingested=DAYS[version], extension="xml")
        self.printed = self.store.step(SOURCE, "bronze.load")

    def rows(self, version: str) -> int:
        """How many rows of this file the table holds."""
        digest = sha256(FILES[version]).hexdigest()
        return sum(row["raw_sha256"] == digest for row in self.store.rows(TABLE, "raw_sha256"))

    def warning(self) -> str:
        """The words of the warning that names the item."""
        lines = [line for line in self.printed.splitlines() if re.match(r"(\[warning\]|::warning)", line)]
        found = [m[0] for line in lines if (m := re.search(rf"{ITEM}: [^\"\\]*?stays", line))]
        return found[0] if found else "none"

    def verified(self) -> str:
        """What the step says that proves the load."""
        printed = self.store.step(SOURCE, "bronze.verify")
        summary = json.loads(
            next(line for line in printed.splitlines() if line.startswith("{") and "latest_only" in line)
        )
        table = summary["latest_only"][TABLE]
        words = "passed" if summary["result"] == "pass" and not table["superseded"] else "failed"
        return f"{words}, kept: {table.get('kept', 'not said')}"


def after_refusal(store: Store, bank: Bank) -> str:
    """Version A is loaded, then version B is refused."""
    bank.load("A")
    if bank.rows("A") != 390:
        return f"A was not loaded: {bank.rows('A')} rows"
    bank.load("B")
    return f'{bank.rows("A")} rows of A, warning "{bank.warning()}"'


def after_repair(bank: Bank) -> str:
    """Version C can be loaded again."""
    before = bank.rows("A")
    bank.load("C")
    after = f"{bank.rows('C')} rows of C, {bank.rows('A')} of A"
    return after if before else f"{after}, but A was gone before C came"


def silent(bank: Bank) -> str:
    """Nothing was refused any more, so no warning is given."""
    return bank.warning() if bank.rows("C") else "C was not loaded"


def two_tables(store: Store) -> str:
    """The newest file is in table 1 and was refused by table 2; both held version A."""
    from ingestion.common import bronze_files, latest

    source, digests = "proof_two_tables", {name: sha256(body).hexdigest() for name, body in FILES.items()}
    for name in ("A", "C"):
        store.land(source, "list", FILES[name], version=DAYS[name], ingested=DAYS[name], extension="xml")
    held = {"bronze.proof_first": ["A", "C"], "bronze.proof_second": ["A"]}
    for table, names in held.items():
        store.put(table, [{"raw_sha256": digests[name], "value": name} for name in names])
    ids = [tuple(table.split(".")) for table in held]
    places: dict[str, Any] = {source: (ids, [("bronze", "proof_rejected_files")])}
    with mock.patch.dict(bronze_files.SOURCE_TABLES, places), contextlib.redirect_stdout(io.StringIO()):
        latest.prune(source, apply=True)
    left = [", ".join(row["value"] for row in store.rows(table, "value")) or "empty" for table in held]
    return f"table 1: {left[0]}, table 2: {left[1]}"


def main() -> int:
    """All scenarios of LOAD-001, in the order in which the files arrive."""
    cases = Cases()
    with Store() as store:
        bank = Bank(store)
        cases.same(
            "S-LOAD-001-1",
            "A: 390 rows, B refused",
            found=lambda: after_refusal(store, bank),
            expected='390 rows of A, warning "rates_archive: newest file refused, version of 2026-12-17 stays"',
        )
        cases.same("S-LOAD-001-3", "A kept", found=bank.verified, expected="passed, kept: 1")
        cases.same("S-LOAD-001-2", "C: 392 rows", found=lambda: after_repair(bank), expected="392 rows of C, 0 of A")
        cases.same("S-LOAD-001-1", "no warning once C is loaded", found=lambda: silent(bank), expected="none")
        cases.same("S-LOAD-001-3", "nothing is kept once C is loaded", found=bank.verified, expected="passed, kept: 0")
        cases.same(
            "S-LOAD-001-4",
            "table 1 has C, table 2 refused C",
            found=lambda: two_tables(store),
            expected="table 1: C, table 2: A",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
