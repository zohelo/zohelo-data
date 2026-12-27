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

from collections.abc import Callable
from datetime import date
import importlib.util
from typing import Any

from ops.proof.cases import Cases
from ops.proof.product import Product, described, key, tables
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/persons.py"
PROVES = [f"{FOLDER}/dim_person.sql", f"{FOLDER}/_dim_person.yml", RULE]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.dim_person"
COLUMNS = [
    "person_sk",
    "person_key",
    "chamber",
    "term",
    "member_number",
    "name",
    "office_from",
    "office_to",
    "in_office",
    "possible_same_as",
    "is_special",
    "is_inferred",
]
# term, number, name and constituency of made-up members of the Sejm
MEMBERS = [
    (9, 11, "Anna", "Próbna", 13, True),
    (10, 27, "Anna", "Próbna", 13, True),
    (9, 12, "Jan", "Wzorowy", 5, True),
    (10, 28, "Jan", "Wzorowy", 6, True),
    (10, 31, "Ewa", "Podwójna", 19, True),
    (10, 32, "Ewa", "Podwójna", 19, False),
    (9, 14, "Ewa", "Podwójna", 19, True),
    (8, 15, "Piotr", "Trzykrotny", 1, True),
    (9, 16, "Piotr", "Trzykrotny", 1, True),
    (10, 17, "Piotr", "Trzykrotny", 1, True),
    (6, 18, "Adam", "Dawny", 2, False),
]
SENATORS = [(1050, "Anna Próbna", None), (1051, "Zofia Skrócona", date(2024, 11, 17))]


def fill(store: Store) -> None:
    basis = {"club": "K", "district_name": "D", "voivodeship": "V", "source_version": "1", "raw_sha256": "0"}
    names = ("term", "mp_id", "first_name", "last_name", "district_num", "is_active")
    store.put("silver.sejm_mps", [{**basis, **dict(zip(names, row, strict=True))} for row in MEMBERS])
    store.put(
        "silver.senat_senators",
        [
            {
                "senator_id": number, "term": 11, "name": name, "slug": "s", "in_office": ended is None,
                "mandate_ended_on": ended, "source_version": "1", "raw_sha256": "0",
            }
            for number, name, ended in SENATORS
        ],
    )  # fmt: skip
    trader = {"name": "Olga Prywatna", "owner_name": "Olga Prywatna", "nip": "0000000000"}
    for table in ("silver.krs_entities", "silver.ceidg_firms"):
        store.put(table, [trader])


def rule(product: Product) -> Callable[[Any], list[str]]:
    if not (product.root / RULE).exists():
        raise ProofError(f"no file {RULE}")
    spec = importlib.util.spec_from_file_location("persons_under_proof", product.root / RULE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check_pull_request  # type: ignore[no-any-return]


class People:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows(TABLE) if store.exists(TABLE) else []

    def named(self, name: str, chamber: str = "sejm") -> list[dict[str, Any]]:
        if not self.rows:
            raise ProofError(f"no table {TABLE}")
        found = [row for row in self.rows if row["name"] == name and row["chamber"] == chamber]
        return sorted(found, key=lambda row: (row["term"], row["member_number"]))

    def count(self, name: str, what: str) -> str:
        rows = self.named(name)
        persons = len({row["person_key"] for row in rows})
        words = f"{persons} person{'s' if persons != 1 else ''}"
        if what == "offices":
            return f"{words}, {len(rows)} offices"
        listed = sum(row["possible_same_as"] is not None for row in rows)
        return f"{words}, {listed} case{'s' if listed != 1 else ''} listed" if what == "cases" else words

    def offices(self, name: str, chamber: str = "sejm") -> list[tuple[Any, ...]]:
        names = ("person_key", "term", "office_from", "office_to", "in_office", "possible_same_as")
        return [tuple(row[name] for name in names) for row in self.named(name, chamber)]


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
            ("S-DIM-007-2", "two in one term and one before, the numbers equal", "Ewa Podwójna", "cases",
             "3 persons, 2 cases listed"),
        ]:  # fmt: skip
            cases.same(scenario, words, found=lambda n=name, w=what: people.count(n, w), expected=result)
        cases.same(
            "S-DIM-007-2",
            "same name, other number",
            found=lambda: f"{len({r['person_key'] for r in people.named('Ewa Podwójna') if r['term'] == 10})} persons",
            expected="2 persons",
        )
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
            "S-DIM-007-2",
            "a senator with the name of a member of the Sejm, and one whose mandate ended",
            found=lambda: people.offices("Anna Próbna", "senat") + people.offices("Zofia Skrócona", "senat"),
            expected=[
                ("senat:11:1050", 11, start, None, True, None),
                ("senat:11:1051", 11, start, date(2024, 11, 17), False, None),
            ],
        )
        cases.same(
            "S-DIM-007-1",
            "a member who left the running term, and a term without dates",
            found=lambda: (people.offices("Ewa Podwójna")[2][2:5], people.offices("Adam Dawny")[0][2:5]),
            expected=((start, None, False), (None, None, False)),
        )
        cases.same(
            "S-DIM-007-1",
            "the columns, the keys and the unknown person",
            found=lambda: (
                list(people.rows[0]),
                {row["person_sk"] for row in people.rows}
                == {key("person", r["chamber"], str(r["term"]), r["member_number"]) for r in people.rows if r["term"]}
                | {key("person", "_U")},
                [(r["person_key"], r["name"], r["in_office"]) for r in people.rows if r["is_special"]],
                any(row["is_inferred"] for row in people.rows),
            ),
            expected=(COLUMNS, True, [("_U", "Unknown", False)], False),
        )
        cases.same(
            "S-DIM-007-1",
            "the description file",
            found=lambda: described(product, "dim_person", "conformed_dimension", COLUMNS, ["person_sk"], 2000),
            expected="complete",
        )
        cases.same(
            "S-DIM-007-4",
            "owner of a company",
            found=lambda: (
                f"{len(people.named('Olga Prywatna') + people.named('Olga Prywatna', 'senat'))} rows"
                f"{'' if len(people.rows) == len(MEMBERS) + len(SENATORS) + 1 else ', but others are missing or added'}"
            ),
            expected="0 rows",
        )
        cases.same(
            "S-DIM-007-3",
            "columns",
            found=lambda: "1 table" if [*rule(product)(product.root)] == [] else rule(product)(product.root),
            expected="1 table",
        )
        gold = "warehouse/models/gold"
        product.write(f"{gold}/dim_x.sql", "{# imie #}\nselect a.owner_name, b.last_name, owner_name_type -- surname\n")
        product.write(f"{gold}/facts/_x.yml", "models:\n  - name: x\n    columns:\n      - name: nazwisko # imie\n")
        product.write(f"{gold}/fine.sql", "select name, first_names, file_name from b\n")
        start_of = "refused: names of persons outside dim_person: warehouse/models/gold"
        cases.same(
            "S-DIM-007-3",
            "two more files with names",
            found=lambda: rule(product)(product.root),
            expected=[f"{start_of}/dim_x.sql (last_name, owner_name)", f"{start_of}/facts/_x.yml (nazwisko)"],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
