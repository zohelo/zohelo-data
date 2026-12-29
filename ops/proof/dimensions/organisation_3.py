"""Scenario check of DIM-037: gold.dim_organisation, one list of companies known by the numbers of the registers.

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
from ops.proof.product import Product, report, tables
from ops.proof.store import Store
from ops.proof.worlds.dimensions_organisation import GLEIF, KRS, RULE, TABLE, UK, Organisations

PROVES = ["{FOLDER}/dim_organisation.sql", "{FOLDER}/_dim_organisation.yml"]


def main() -> int:
    cases = Cases()
    with Store() as store, Product():
        put_companies(store, KRS, GLEIF, UK)
        put_institutions(store, **NO_ROWS)
        cases.same(
            "S-DIM-037-4",
            "the table is built",
            found=lambda: (
                "built" if tables(store, "dim_organisation") is not None and store.exists(TABLE) else "no table"
            ),
            expected="built",
        )
        found = Organisations(store)
        beside = [{"entity_category": name} for name in ("SOLE_PROPRIETOR", "GENERAL")]
        plain = [row for row in found.rows if row["name"] == "ALFA SPÓŁKA AKCYJNA"]
        cases.same(
            "S-DIM-037-4",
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
            "S-DIM-037-4",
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
            "S-DIM-037-4",
            "nothing to report",
            found=lambda: report(RULE, gold__dim_organisation=plain, silver__gleif_legal_entities=beside[1:]),
            expected=[],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
