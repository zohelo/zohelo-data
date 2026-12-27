"""Scenario check of DIM-014: gold.dim_organisation, one list of companies known by the numbers of the registers.

Written by the architect before the code. The model reads three clean tables and no table of Gold:

    K  ref('ms_krs_entities')      KRS, the rows with has_current_extract
    G  source('silver_entities', 'gleif_legal_entities')      GLEIF
    C  source('companies_house_silver', 'companies_house_poland_origin')      companies in Great Britain

From G it takes the records with the legal jurisdiction PL, the head office in PL, the authority RA000484 (KRS), or the
authority RA000585 with a company number of C. A record with the entity_category SOLE_PROPRIETOR is a private person: it
is never taken. A record belongs to the company of K whose KRS number, or of C whose company number, it names as
registration_authority_entity_id. When several records name one number, or the number is in no other register, each
record is an organisation of its own (with the KRS number it names in the second case, without it in the first). Nothing
is ever joined by a name.

One row per organisation, the columns in this order (DIM-015 adds one at the end):

    organisation_sk   poc_sk('organisation', ['organisation_key']); for the unknown organisation of "'_U'" alone
    organisation_key  the first number it has: 'KRS:<10 digits>', 'REGON:...', 'NIP:...', 'LEI:...', else the first of
                      register_numbers
    name              of the first register in the order K, C, G
    krs, regon, nip, lei   text; a REGON of 14 digits that ends with five zeros is the one of 9 digits before them
    register_numbers  the numbers of registers that have none of the four, as '|GB-COH:01234567|'; empty without any
    country           two letters: PL for K, GB for C, else the first two of the legal jurisdiction
    other_names       the names of the later registers when they differ, as 'gleif: Beta S.A.'; else empty. Capital
                      letters and the number of spaces make no difference
    registers_differ  true when other_names is not empty
    is_current        true
    is_special        true for the unknown organisation alone: key '_U', name 'Unknown', registers_differ false, the
                      numbers and texts empty
    is_inferred       false

The description file has table_type conformed_dimension and rows_at_most.

warehouse/dimension_rules/organisation.py has after_build(db). It reads gold.dim_organisation and
silver.gleif_legal_entities and returns, each only when there is something to say, in this order:

    registers differ: 2 organisations             (or: 1 organisation)
    in two organisations: nip 1234567890          one text per number: krs, regon, nip, lei, each in its order
    counted only: 1 sole trader of gleif          (or: 2 sole traders) the records with the category SOLE_PROPRIETOR
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.organisations import NO_KEYS, NO_ROWS, put_companies, put_institutions
from ops.proof.product import Product, described, key, report, tables
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/organisation.py"
PROVES = [f"{FOLDER}/dim_organisation.sql", f"{FOLDER}/_dim_organisation.yml", RULE]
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


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        put_companies(store, KRS, GLEIF, UK)
        put_institutions(store, **NO_ROWS)
        cases.same(
            "S-DIM-014-1",
            "the table is built",
            found=lambda: "built" if tables(store, "dim_organisation") is not None and store.exists(TABLE) else "none",
            expected="built",
        )
        found = Organisations(store)
        cases.same(
            "S-DIM-014-1",
            "KRS, REGON, NIP, LEI",
            found=lambda: found.numbers("ALFA SPÓŁKA AKCYJNA", "Alfa  Spółka Akcyjna"),
            expected="1 row, 4 numbers",
        )
        cases.same(
            "S-DIM-014-1",
            "the numbers of all",
            found=lambda: found.values("organisation_key", "regon", "nip", "lei", "register_numbers", "country"),
            expected=sorted(
                [
                    ("KRS:0000000001", "111111111", "1111111111", "LEI00000000000000A01", None, "PL"),
                    ("KRS:0000000002", "222222222", "2222222222", "LEI00000000000000B02", None, "PL"),
                    ("KRS:0000000003", "333333333", "3333333333", None, None, "PL"),
                    ("KRS:0000000004", "44444444412345", "4444444444", None, None, "PL"),
                    ("KRS:0000000005", None, None, "LEI00000000000000E05", None, "PL"),
                    ("KRS:0000000006", None, "3333333333", None, None, "PL"),
                    ("LEI:LEI00000000000000C04", None, None, "LEI00000000000000C04", None, "PL"),
                    ("LEI:LEI00000000000000D04", None, None, "LEI00000000000000D04", None, "PL"),
                    ("LEI:LEI00000000000000F06", None, None, "LEI00000000000000F06", None, "DE"),
                    ("LEI:LEI00000000000000G07", None, None, "LEI00000000000000G07", "|GB-COH:01234567|", "GB"),
                    ("GB-COH:07654321", None, None, None, "|GB-COH:07654321|", "GB"),
                ]
            ),
        )
        cases.same(
            "S-DIM-014-2",
            "2 names",
            found=lambda: found.differing("BETA SPÓŁKA AKCYJNA", "Beta S.A."),
            expected='1 row, "registers differ"',
        )
        cases.same(
            "S-DIM-014-2",
            "the name that is used, and the other one",
            found=lambda: [(row["name"], row["other_names"]) for row in found.with_name("BETA SPÓŁKA AKCYJNA")],
            expected=[("BETA SPÓŁKA AKCYJNA", "gleif: Beta S.A.")],
        )
        cases.same(
            "S-DIM-014-2",
            "only capital letters and spaces differ",
            found=lambda: found.differing("ALFA SPÓŁKA AKCYJNA"),
            expected='1 row, "registers agree"',
        )
        cases.same(
            "S-DIM-014-3",
            "same name",
            found=lambda: f"{len(found.with_name('GAMMA SP. Z O.O.'))} rows",
            expected="2 rows",
        )
        beside = [{"entity_category": name} for name in ("SOLE_PROPRIETOR", "GENERAL")]
        plain = [row for row in found.rows if row["name"] == "ALFA SPÓŁKA AKCYJNA"]
        cases.same(
            "S-DIM-014-4",
            "sole trader",
            found=lambda: (
                "counted only"
                if not found.with_name("Jan Prywatny")
                and report(RULE, gold__dim_organisation=plain, silver__gleif_legal_entities=beside)
                == ["counted only: 1 sole trader of gleif"]
                else "taken or not counted"
            ),
            expected="counted only",
        )
        cases.same(
            "S-DIM-014-2",
            "the report after the build",
            found=lambda: report(
                RULE,
                gold__dim_organisation=[*found.rows, {**plain[0], "nip": "2222222222", "registers_differ": True}],
                silver__gleif_legal_entities=[*beside, beside[0]],
            ),
            expected=[
                "registers differ: 2 organisations",
                "in two organisations: krs 0000000001",
                "in two organisations: regon 111111111",
                "in two organisations: nip 2222222222",
                "in two organisations: nip 3333333333",
                "in two organisations: lei LEI00000000000000A01",
                "counted only: 2 sole traders of gleif",
            ],
        )
        cases.same(
            "S-DIM-014-4",
            "nothing to report",
            found=lambda: report(RULE, gold__dim_organisation=plain, silver__gleif_legal_entities=beside[1:]),
            expected=[],
        )
        cases.same(
            "S-DIM-014-1",
            "the columns, the keys and the unknown organisation",
            found=lambda: (
                list(found.rows[0])[: len(COLUMNS)],
                all(row["organisation_sk"] == key("organisation", row["organisation_key"]) for row in found.rows),
                [(r["organisation_key"], r["name"], r["registers_differ"]) for r in found.rows if r["is_special"]],
                {(row["is_current"], row["is_inferred"]) for row in found.rows},
            ),
            expected=(COLUMNS, True, [("_U", "Unknown", False)], {(True, False)}),
        )
        keys = ["organisation_sk", "organisation_key"]
        cases.same(
            "S-DIM-014-1",
            "the description file",
            found=lambda: described(product, "dim_organisation", "conformed_dimension", COLUMNS, keys, 200_000),
            expected="complete",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
