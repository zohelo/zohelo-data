"""Scenario check of DIM-036: gold.dim_organisation, one list of companies known by the numbers of the registers.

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
    register_numbers  the numbers of registers that have none of the four, as '|GB-COH:01234567|'; null without any
    country           two letters: PL for K, GB for C, else the first two of the legal jurisdiction
    other_names       the names of the later registers when they differ, as 'gleif: Beta S.A.'; else null. Capital
                      letters and the number of spaces make no difference
    registers_differ  true when other_names is not null
    is_current        true
    is_special        true for the unknown organisation alone: key '_U', name 'Unknown', registers_differ false, the
                      numbers and texts null
    is_inferred       false

The description file has table_type conformed_dimension and rows_at_most.

warehouse/dimension_rules/organisation.py has after_build(db). It reads gold.dim_organisation and
silver.gleif_legal_entities and returns, each only when there is something to say, in this order:

    registers differ: 2 organisations             (or: 1 organisation)
    in two organisations: nip 1234567890          one text per number: krs, regon, nip, lei, each in its order
    counted only: 1 sole trader of gleif          (or: 2 sole traders) the records with the category SOLE_PROPRIETOR
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.organisations import NO_ROWS, put_companies, put_institutions
from ops.proof.product import Product, tables
from ops.proof.store import Store
from ops.proof.worlds.dimensions_organisation import GLEIF, KRS, TABLE, UK, Organisations

PROVES = ["{FOLDER}/dim_organisation.sql", "{FOLDER}/_dim_organisation.yml"]


def main() -> int:
    cases = Cases()
    with Store() as store, Product():
        put_companies(store, KRS, GLEIF, UK)
        put_institutions(store, **NO_ROWS)
        cases.same(
            "S-DIM-036-1",
            "the table is built",
            found=lambda: (
                "built" if tables(store, "dim_organisation") is not None and store.exists(TABLE) else "no table"
            ),
            expected="built",
        )
        found = Organisations(store)
        cases.same(
            "S-DIM-036-1",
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
            "S-DIM-036-2",
            "2 names",
            found=lambda: found.differing("BETA SPÓŁKA AKCYJNA", "Beta S.A."),
            expected='1 row, "registers differ"',
        )
        cases.same(
            "S-DIM-036-2",
            "the name that is used, and the other one",
            found=lambda: [(row["name"], row["other_names"]) for row in found.with_name("BETA SPÓŁKA AKCYJNA")],
            expected=[("BETA SPÓŁKA AKCYJNA", "gleif: Beta S.A.")],
        )
        cases.same(
            "S-DIM-036-2",
            "only capital letters and spaces differ",
            found=lambda: found.differing("ALFA SPÓŁKA AKCYJNA"),
            expected='1 row, "registers agree"',
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
