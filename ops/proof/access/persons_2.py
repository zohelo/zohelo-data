"""Scenario check of ACCESS-020: fields about private persons are removed before a file is stored.

Written by the architect before the code. ops/access/persons.py holds the agreed names rules, reduce, PersonsError and
check_pull_request; root is the folder of the repository, left out for this one. ops/access/persons.yaml comes
finished from the architect. What reduce does:

  CSV    UTF-8, first row is the header. The named columns go, the other cells keep their text and their order.
  JSON   the named keys go wherever they stand, however deep. The answer is UTF-8 JSON with the other keys in their
         order and with letters such as "ł" as they are.
  a name that is found nowhere in the file: PersonsError("not stored: fields to remove not found"), also when only one
         of several names is missing. A name with "?" at the end is removed where it is found and may be missing.
  a file of a source with something to remove that is neither ".csv" nor ".json", or that cannot be read: the same error
  a source without rules, or with nothing to remove: the same bytes
"""

from __future__ import annotations

import importlib
import json
from typing import Any

from ops.proof.cases import Cases

PROVES = ["ops/access/persons.py", "ops/access/persons.yaml", "ingestion/register/*"]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.access.persons")


def sejm() -> str:
    """The rules of the Sejm on a list of members as its API sends it."""
    member = {
        "id": 1,
        "firstName": "Anna",
        "lastName": "Przykład",
        "club": "X",
        "birthDate": "1970-01-01",
        "birthLocation": "Miasto",
        "educationLevel": "wyższe",
        "email": "a@example.org",
        "profession": "lekarz",
        "secondName": "Maria",
        "waiverDesc": "text",
    }
    plain = {key: value for key, value in member.items() if key not in ("profession", "secondName", "waiverDesc")}
    left = json.loads(program().reduce("sejm", json.dumps([member, plain]).encode(), ".json"))
    names = {"firstName": "first name", "lastName": "last name", "id": "", "club": ""}
    more = sorted({key for person in left for key in person} - set(names))
    if more or any(list(person) != ["id", "firstName", "lastName", "club"] for person in left):
        return f"left: {more or left}"
    return f"kept: {', '.join(names[key] for key in program().rules()['sejm']['persons_kept'])}"


def main() -> int:
    """All scenarios of ACCESS-020."""
    cases = Cases()

    four = "S-ACCESS-020-4"
    cases.same(four, "sejm", found=sejm, expected="kept: first name, last name")
    office = "public office"
    cases.same(four, "the reason", found=lambda: office in program().rules()["sejm"]["persons_reason"], expected=True)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
