"""Scenario check of DIM-015: schools, universities, supervised institutions and issuers join gold.dim_organisation.

Written by the architect before the code. The rules, columns and rows of DIM-014 stay (ops/proof/dimensions/
organisation.py). The model reads five more clean tables with ref(), and no table of Gold:

    rspo_institutions          one row per rspo_number and year; the newest reference_year counts
    radon_institutions         institution_uuid, name, regon, nip, krs
    knf_entities_esma_entries  entry_id, entity_name, lei, head_office_lei
    xbrl_filings_filings       lei, issuer_name, period_end; the name of the newest period_end counts
    openalex_institutions_pl   institution_id, display_name

One column more, the last: roles, the role_key of the sources that hold the organisation, in the order of the list
warehouse/dimension_rules/roles.csv (finished, it comes with this check), as '|supervised_by_knf|report_issuer|'; empty
for an organisation that is in none of the five.

A record belongs to an organisation only by a number:
- rspo by nothing: each number is an organisation. The list has no names: its name is the institution_type_name, a
  space and 'RSPO <number>'.
- radon by krs; when no organisation has that krs, or the record has none, by regon, then by nip. A number found in two
  organisations decides nothing, the next one is tried. The numbers which the organisation lacks are added.
- knf and esef by lei. An entry of knf without a lei is an organisation of its own; head_office_lei decides nothing.
- openalex by nothing.

A record that belongs to no organisation of DIM-014 makes a new one with its numbers; records of knf and esef with one
lei make one. A new one has is_inferred true when all it has is a LEI, which GLEIF does not know; its other rows keep
false. Its name is of the first source in the order radon, knf, esef. The country of all new ones is PL, but empty for
one with is_inferred.

The numbers of these registers go into register_numbers, in the order of the alphabet and behind one another:
'|KNF:<entry_id>|OPENALEX:<institution_id>|POLON:<institution_uuid>|RSPO:<rspo_number>|'. The number of a record that
belongs to an organisation is added there too. An organisation without KRS, REGON, NIP and LEI has the first of them as
its organisation_key. other_names goes on in the order gleif, radon, knf, esef, joined by '; ', each different name of a
source once.
"""

from __future__ import annotations

import csv
from datetime import date
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.organisations import put_companies, put_institutions
from ops.proof.product import tables
from ops.proof.store import ROOT, ProofError, Store

PROVES = ["warehouse/models/gold/dimensions/dim_organisation.sql", "warehouse/dimension_rules/roles.csv"]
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
    text = (ROOT / PROVES[1]).read_text(encoding="utf-8")
    return {row["role_key"]: row["name_en"] for row in csv.DictReader(io.StringIO(text))}


def main() -> int:
    cases = Cases()
    with Store() as store:
        put_companies(store, KRS, GLEIF, UK)
        esef = [row for row in ESEF if row[0] != BANK]
        put_institutions(store, RSPO, RADON, KNF, esef, OPENALEX)
        cases.same(
            "S-DIM-015-1",
            "the table is built",
            found=lambda: "built" if tables(store, "dim_organisation") is not None and store.exists(TABLE) else "none",
            expected="built",
        )
        found = Organisations(store)
        cases.same(
            "S-DIM-015-1",
            "KRS and KNF",
            found=lambda: words(found.of("lei", BANK), "roles"),
            expected="1 row, 1 role",
        )
        shape = ("organisation_key", "name", "register_numbers", "roles", "other_names", "is_inferred")
        cases.same(
            "S-DIM-015-1",
            "the bank with two entries",
            found=lambda: found.told("lei", BANK, *shape),
            expected=[
                (
                    "KRS:0000000001",
                    "BANK PRÓBNY S.A.",
                    "|KNF:ae1|KNF:ae2|",
                    "|supervised_by_knf|",
                    "knf: BANK PRÓBNY Dom Maklerski",
                    False,
                )
            ],
        )
        cases.same(
            "S-DIM-015-1",
            "the name of the role",
            found=lambda: [
                names_of_roles()[role] for row in found.of("lei", BANK) for role in row["roles"].strip("|").split("|")
            ],
            expected=["supervised by KNF"],
        )
        cases.same(
            "S-DIM-015-1",
            "entries without a LEI, and with one that no company has",
            found=lambda: found.told("register_numbers", "KNF:ae3", *shape) + found.told("lei", BRANCH, *shape),
            expected=[
                ("KNF:ae3", "Fundusz bez LEI", "|KNF:ae3|", "|supervised_by_knf|", None, False),
                (f"LEI:{BRANCH}", "Oddział", "|KNF:ae4|", "|supervised_by_knf|", None, True),
            ],
        )
        cases.same(
            "S-DIM-015-2",
            "RSPO only",
            found=lambda: words(found.of("register_numbers", "RSPO:12345")),
            expected="1 row",
        )
        role = "|education_institution|"
        cases.same(
            "S-DIM-015-2",
            "the school and its number",
            found=lambda: (
                found.told("register_numbers", "RSPO:12345", *shape)
                + found.told("register_numbers", "RSPO:12346", *shape)
            ),
            expected=[
                ("RSPO:12345", "Liceum ogólnokształcące RSPO 12345", "|RSPO:12345|", role, None, False),
                ("RSPO:12346", "Biblioteka pedagogiczna RSPO 12346", "|RSPO:12346|", role, None, False),
            ],
        )
        cases.same(
            "S-DIM-015-3",
            "unknown LEI",
            found=lambda: words(found.of("lei", STRANGER), "known"),
            expected='1 row, "unknown"',
        )
        cases.same(
            "S-DIM-015-3",
            "the unknown issuer and the known one",
            found=lambda: found.told("lei", STRANGER, *shape, "country") + found.told("lei", ISSUER, *shape, "country"),
            expected=[
                (f"LEI:{STRANGER}", "Obcy", None, "|report_issuer|", None, True, None),
                (f"LEI:{ISSUER}", "Emitent", None, "|report_issuer|", None, False, "PL"),
            ],
        )
        numbers = ("organisation_key", "name", "regon", "nip", "register_numbers", "roles", "other_names")
        higher = "|higher_education|"
        cases.same(
            "S-DIM-015-2",
            "universities by KRS, nothing, NIP, a NIP of two companies, without a number, and by REGON",
            found=lambda: [
                row for uuid in range(1, 7) for row in found.told("register_numbers", f"POLON:u-{uuid}", *numbers)
            ],
            expected=[
                ("KRS:0000000002", "UCZELNIA PRÓBNA SP. Z O.O.", "222222222", "2222222222", "|POLON:u-1|", higher,
                 "radon: Uczelnia Próbna"),
                ("REGON:555555555", "Uniwersytet Sam", "555555555", "5555555555", "|POLON:u-2|", higher, None),
                ("KRS:0000000003", "SPÓŁKA TRZECIA", "333333333", "3333333333", "|POLON:u-3|", higher, None),
                ("NIP:4444444444", "Podwójna Szkoła", None, "4444444444", "|POLON:u-4|", higher, None),
                ("POLON:u-5", "Instytut bez numeru", None, None, "|POLON:u-5|", higher, None),
                ("KRS:0000000004", "PODWÓJNA A", "444444444", "4444444444", "|POLON:u-6|", higher, None),
            ],
        )  # fmt: skip
        cases.same(
            "S-DIM-015-2",
            "a research organisation with the name of a university stays apart",
            found=lambda: found.told("register_numbers", "OPENALEX:I77", *numbers),
            expected=[
                ("OPENALEX:I77", "Uniwersytet Sam", None, None, "|OPENALEX:I77|", "|research_organisation|", None)
            ],
        )
        cases.same(
            "S-DIM-015-1",
            "all organisations, those of DIM-014 without a role too",
            found=lambda: (
                len(found.rows),
                len({row["organisation_sk"] for row in found.rows}),
                sorted(row["organisation_key"] for row in found.rows if row["roles"] is None),
                list(found.rows[0])[-1],
            ),
            expected=(17, 17, ["GB-COH:01234567", "KRS:0000000005", "_U"], "roles"),
        )
        put_institutions(store, RSPO, RADON, KNF, ESEF, OPENALEX)
        cases.same(
            "S-DIM-015-1",
            "a bank that also reports",
            found=lambda: (tables(store, "dim_organisation"), found.of("lei", BANK), Organisations(store))[2].told(
                "lei", BANK, "roles", "other_names"
            ),
            expected=[("|supervised_by_knf|report_issuer|", "knf: BANK PRÓBNY Dom Maklerski")],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
