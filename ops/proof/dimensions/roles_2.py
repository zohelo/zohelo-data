"""Scenario check of DIM-038: schools, universities, supervised institutions and issuers join gold.dim_organisation.

Written by the architect before the code. The rules, columns and rows of DIM-014 stay (ops/proof/dimensions/
organisation.py). The model reads five more clean tables with ref(), and no table of Gold:

    rspo_institutions          one row per rspo_number and year; the newest reference_year counts
    radon_institutions         institution_uuid, name, regon, nip, krs
    knf_entities_esma_entries  entry_id, entity_name, lei, head_office_lei
    xbrl_filings_filings       lei, issuer_name, period_end; the name of the newest period_end counts
    openalex_institutions_pl   institution_id, display_name

One column more, the last: roles, the role_key of the sources that hold the organisation, in the order of the list
warehouse/dimension_rules/roles.csv (finished, it comes with this check), as '|supervised_by_knf|report_issuer|'; null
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
false. Its name is of the first source in the order radon, knf, esef. The country of all new ones is PL, but null for
one with is_inferred.

The numbers of these registers go into register_numbers, in the order of the alphabet and behind one another:
'|KNF:<entry_id>|OPENALEX:<institution_id>|POLON:<institution_uuid>|RSPO:<rspo_number>|'. The number of a record that
belongs to an organisation is added there too. An organisation without KRS, REGON, NIP and LEI has the first of them as
its organisation_key. other_names goes on in the order gleif, radon, knf, esef, joined by '; ', each different name of a
source once.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.organisations import put_companies, put_institutions
from ops.proof.product import tables
from ops.proof.store import Store
from ops.proof.worlds.dimensions_roles import (
    BANK,
    ESEF,
    GLEIF,
    ISSUER,
    KNF,
    KRS,
    OPENALEX,
    RADON,
    RSPO,
    STRANGER,
    TABLE,
    UK,
    Organisations,
    words,
)

PROVES = ["warehouse/models/gold/dimensions/dim_organisation.sql", "warehouse/dimension_rules/roles.csv"]


def main() -> int:
    cases = Cases()
    with Store() as store:
        put_companies(store, KRS, GLEIF, UK)
        esef = [row for row in ESEF if row[0] != BANK]
        put_institutions(store, RSPO, RADON, KNF, esef, OPENALEX)
        cases.same(
            "S-DIM-038-2",
            "the table is built",
            found=lambda: (
                "built" if tables(store, "dim_organisation") is not None and store.exists(TABLE) else "no table"
            ),
            expected="built",
        )
        found = Organisations(store)
        shape = ("organisation_key", "name", "register_numbers", "roles", "other_names", "is_inferred")
        cases.same(
            "S-DIM-038-2",
            "RSPO only",
            found=lambda: words(found.of("register_numbers", "RSPO:12345")),
            expected="1 row",
        )
        role = "|education_institution|"
        cases.same(
            "S-DIM-038-2",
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
            "S-DIM-038-3",
            "unknown LEI",
            found=lambda: words(found.of("lei", STRANGER), "known"),
            expected='1 row, "unknown"',
        )
        cases.same(
            "S-DIM-038-3",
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
            "S-DIM-038-2",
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
            "S-DIM-038-2",
            "a research organisation with the name of a university stays apart",
            found=lambda: found.told("register_numbers", "OPENALEX:I77", *numbers),
            expected=[
                ("OPENALEX:I77", "Uniwersytet Sam", None, None, "|OPENALEX:I77|", "|research_organisation|", None)
            ],
        )
        put_institutions(store, RSPO, RADON, KNF, ESEF, OPENALEX)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
