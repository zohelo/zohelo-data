"""Scenario check of DIM-007: gold.dim_person, the members of the Sejm and of the Senate with their offices.

Written by the architect before the code. The model reads silver.sejm_mps (term, mp_id, first_name, last_name,
is_active, district_num ..., as CLEAN-009 makes it) and silver.senat_senators, and nothing else. One row per office,
that is per member and term; the columns in this order:

    person_sk         poc_sk('person', ['chamber', 'term', 'member_number']); for the unknown person of "'_U'" alone
    person_key        the same for all offices of one person: chamber:term:member_number of the first of them
    chamber           'sejm' or 'senat'
    term              integer; the term XI of the Senate is 11
    member_number     text: mp_id or senator_id
    name              first name, a space, last name; the Senate's name as it is
    office_from       first day of the term, from the list below
    office_to         last day of the term, or mandate_ended_on of the Senate; empty in a term without an end
    in_office         is_active or in_office of the source, and the term has no end
    possible_same_as  see below
    is_special        true for the unknown person: key '_U', name 'Unknown', in_office false, the rest empty
    is_inferred       false

Terms (api.sejm.gov.pl/sejm/term, read on 27 December 2026): Sejm 7 from 2011-11-08 to 2015-11-11, 8 from 2015-11-12 to
2019-11-11, 9 from 2019-11-12 to 2023-11-12, 10 from 2023-11-13; Senate 11 from 2023-11-13. A term that is not in the
list has no dates.

Two offices in the Sejm belong to one person when the name and the constituency number are the same, the terms are
different, and no term has two members with this name and number. A name alone proves nothing: the later office of the
same name then stays a person of its own and has in possible_same_as the person_key of the latest office of that name,
held by another person in an earlier term (the first in the order of the keys when that term has several). Members of
the Sejm and senators are not compared.

The description file has table_type conformed_dimension and rows_at_most.

warehouse/dimension_rules/persons.py has check_pull_request(root), root being the folder of the product. It reads the
.sql and .yml files under warehouse/models/gold and gives one text per file, in the order of the paths, with the columns
in the order of the alphabet:

    refused: names of persons outside dim_person: warehouse/models/gold/dim_x.sql (last_name, owner_name)

A column holds the name of a person when it is called first_name, last_name, surname, full_name, person_name,
member_name, senator_name, owner_name, author_name, imie or nazwisko. The two files of dim_person do not count, and
neither do comments ({# #} and -- in .sql, # in .yml) and longer words such as owner_name_type.
"""

from __future__ import annotations

from datetime import date

from ops.proof.cases import Cases
from ops.proof.product import Product, described, tables
from ops.proof.store import Store
from ops.proof.worlds.dimensions_persons import COLUMNS, TABLE, People, fill

PROVES = ["{FOLDER}/dim_person.sql", "{FOLDER}/_dim_person.yml"]


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        fill(store)
        cases.same(
            "S-DIM-007-1",
            "the table is built",
            found=lambda: "built" if tables(store, "dim_person") is not None and store.exists(TABLE) else "no table",
            expected="built",
        )
        people = People(store)
        for scenario, words, name, what, result in [
            ("S-DIM-007-1", "proven", "Anna Próbna", "offices", "1 person, 2 offices"),
            ("S-DIM-007-1", "proven over three terms", "Piotr Trzykrotny", "offices", "1 person, 3 offices"),
            ("S-DIM-007-1", "not proven", "Jan Wzorowy", "cases", "2 persons, 1 case listed"),
        ]:  # fmt: skip
            cases.same(scenario, words, found=lambda n=name, w=what: people.count(n, w), expected=result)
        end, start = date(2023, 11, 12), date(2023, 11, 13)
        nine = date(2019, 11, 12)
        cases.same(
            "S-DIM-007-1",
            "the offices and their dates",
            found=lambda: people.offices("Anna Próbna"),
            expected=[("sejm:9:11", 9, nine, end, False, None), ("sejm:9:11", 10, start, None, True, None)],
        )
        cases.same(
            "S-DIM-007-1",
            "the case that is listed",
            found=lambda: people.offices("Jan Wzorowy"),
            expected=[("sejm:9:12", 9, nine, end, False, None), ("sejm:10:28", 10, start, None, True, "sejm:9:12")],
        )
        cases.same(
            "S-DIM-007-1",
            "the description file",
            found=lambda: described(product, "dim_person", "conformed_dimension", COLUMNS, ["person_sk"], 2000),
            expected="complete",
        )
        gold = "warehouse/models/gold"
        product.write(f"{gold}/dim_x.sql", "{# imie #}\nselect a.owner_name, b.last_name, owner_name_type -- surname\n")
        product.write(f"{gold}/facts/_x.yml", "models:\n  - name: x\n    columns:\n      - name: nazwisko # imie\n")
        product.write(f"{gold}/fine.sql", "select name, first_names, file_name from b\n")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
