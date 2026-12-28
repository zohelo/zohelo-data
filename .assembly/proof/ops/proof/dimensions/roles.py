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

from ops.proof.cases import Cases
from ops.proof.organisations import put_companies, put_institutions
from ops.proof.product import tables
from ops.proof.store import Store
from ops.proof.worlds.dimensions_roles import (
    BANK,
    BRANCH,
    ESEF,
    GLEIF,
    KNF,
    KRS,
    OPENALEX,
    RADON,
    RSPO,
    TABLE,
    UK,
    Organisations,
    names_of_roles,
    words,
)

PROVES = ["warehouse/models/gold/dimensions/dim_organisation.sql"]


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
