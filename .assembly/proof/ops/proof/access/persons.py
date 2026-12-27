"""Scenario check of ACCESS-003: fields about private persons are removed before a file is stored.

Written by the architect before the code. ops/access/persons.py holds the agreed names rules, reduce, PersonsError and
check_pull_request; root is the folder of the repository, left out for this one. ops/access/persons.yaml is agreed as it
stands in .assembly/agreed/ops/access/persons.yaml: copy it. What reduce does:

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
from pathlib import Path
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = ["ops/access/persons.py", "ops/access/persons.yaml", "ingestion/register/*"]
LOST = "not stored: fields to remove not found"
RULES = {
    "sample": {"persons_reason": "a register of offices", "persons_removed": ["name", "pesel"], "persons_kept": []},
    "loose": {"persons_reason": "a register of offices", "persons_removed": ["name", "pesel?"], "persons_kept": []},
    "open": {"persons_reason": "names of office", "persons_removed": [], "persons_kept": ["name"]},
}
TABLE = 'id,name,town,pesel\n1,Jan,"Łódź, centrum",90010112345\n2,Ewa,Płock,91020212345\n'
TREE = {"count": 2, "items": [{"id": 1, "name": "Jan", "more": {"pesel": "90010112345", "town": "Łódź"}}, {"id": 2}]}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.access.persons")


def folder(place: str, rules: dict[str, Any], register: dict[str, Any] | None = None) -> Path:
    """A small repository with these rules and one entry of the register."""
    root = Path(place)
    (root / "ops/access").mkdir(parents=True)
    (root / "ingestion/register").mkdir(parents=True)
    (root / "ops/access/persons.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    entry = register or {"id": "PLG-001", "source_system": "nbp", "status": "approved"}
    (root / "ingestion/register/plg-001.yaml").write_text(yaml.safe_dump(entry), encoding="utf-8")
    return root


def faults(rules: dict[str, Any], register: dict[str, Any] | None = None) -> str:
    """What the check of a pull request refuses, in words."""
    with tempfile.TemporaryDirectory() as place:
        found = program().check_pull_request(folder(place, rules, register))
    return f"refused: {', '.join(found)}" if found else "passed"


def reduced(source: str, text: str, extension: str) -> str:
    """The file that may be stored, or the refusal."""
    with tempfile.TemporaryDirectory() as place:
        try:
            return str(program().reduce(source, text.encode(), extension, folder(place, RULES)).decode())
        except program().PersonsError as refusal:
            return str(refusal)


def absent() -> str:
    """Neither the names of the fields nor what stood in them is in the two stored files."""
    stored = reduced("sample", TABLE, ".csv") + reduced("sample", json.dumps(TREE), ".json")
    found = [word for word in ("name", "pesel", "Jan", "Ewa", "90010112345", "91020212345") if word in stored]
    return f"still there: {found}" if found or "Płock" not in stored else "fields name, pesel: absent"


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
    """All scenarios of ACCESS-003."""
    cases = Cases()
    one = "S-ACCESS-003-1"
    marked = {"id": "PLG-014", "source_system": "ceidg", "status": "approved", "persons": True}
    plain = {**marked, "persons": False}
    cases.same(one, "no rules at all", found=lambda: faults({}, marked), expected="refused: ceidg")
    no_reason = {"ceidg": {"persons_removed": ["firmy"], "persons_kept": []}}
    cases.same(one, "ceidg without persons_reason", found=lambda: faults(no_reason, marked), expected="refused: ceidg")
    cases.same(one, "not marked, no reason", found=lambda: faults(no_reason), expected="refused: ceidg")
    empty = {"ceidg": {**no_reason["ceidg"], "persons_reason": " "}}
    cases.same(one, "an empty reason", found=lambda: faults(empty, marked), expected="refused: ceidg")
    good = {"ceidg": {**no_reason["ceidg"], "persons_reason": "counts only"}}
    cases.same(one, "with a reason", found=lambda: faults(good, marked), expected="passed")
    cases.same(one, "a source without persons", found=lambda: faults({}, plain), expected="passed")
    cases.same(one, "this repository", found=lambda: program().check_pull_request(Path.cwd()), expected=[])
    known = ["ceidg", "ms_krs", "nfz_contracts", "sejm", "senat"]
    cases.same(one, "the sources with rules", found=lambda: sorted(program().rules()), expected=known)

    two = "S-ACCESS-003-2"
    cases.same(two, "stored file", found=absent, expected="fields name, pesel: absent")
    rest = 'id,town\n1,"Łódź, centrum"\n2,Płock\n'
    cases.same(
        two, "the other columns", found=lambda: reduced("sample", TABLE, ".csv").replace("\r\n", "\n"), expected=rest
    )
    tree = {"count": 2, "items": [{"id": 1, "more": {"town": "Łódź"}}, {"id": 2}]}
    cases.same(
        two, "the other keys", found=lambda: json.loads(reduced("sample", json.dumps(TREE), ".json")), expected=tree
    )
    cases.same(two, "letters stay", found=lambda: "Łódź" in reduced("sample", json.dumps(TREE), ".json"), expected=True)
    cases.same(two, "a source without rules", found=lambda: reduced("nbp", TABLE, ".csv"), expected=TABLE)
    cases.same(two, "nothing to remove", found=lambda: reduced("open", TABLE, ".html"), expected=TABLE)

    three = "S-ACCESS-003-3"
    renamed = TABLE.replace("name", "nazwisko").replace("pesel", "numer")
    cases.same(three, "new column names", found=lambda: reduced("sample", renamed, ".csv"), expected=LOST)
    half = TABLE.replace("pesel", "numer")
    cases.same(three, "one of two has a new name", found=lambda: reduced("sample", half, ".csv"), expected=LOST)
    cases.same(
        three, "one that may be missing", found=lambda: reduced("loose", half, ".csv")[:13], expected="id,town,numer"
    )
    cases.same(
        three, "JSON with new keys", found=lambda: reduced("sample", '[{"nazwisko": "Jan"}]', ".json"), expected=LOST
    )
    cases.same(three, "an unknown kind of file", found=lambda: reduced("sample", TABLE, ".xlsx"), expected=LOST)
    cases.same(three, "a file that is cut off", found=lambda: reduced("sample", '[{"name": "J', ".json"), expected=LOST)

    four = "S-ACCESS-003-4"
    cases.same(four, "sejm", found=sejm, expected="kept: first name, last name")
    office = "public office"
    cases.same(four, "the reason", found=lambda: office in program().rules()["sejm"]["persons_reason"], expected=True)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
