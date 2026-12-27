"""Scenario check of FETCH-022: names and terms of the members of the Sejm are stored.

Written by the architect before the code. It runs the step landing.extract of sejm against a stand-in for the server
(ops/proof/sejm.py) and a store of the check. The settings about persons (ACCESS-003) are a stand-in with the lines of
.assembly/agreed/ops/access/persons.yaml. What it relies on:

    the new names     term9_members and term10_members, from /sejm/term9/MP and /sejm/term10/MP
    what is stored    a JSON list with one entry per member that has the eight fields of the issue and no other; the
                      settings are asked first (persons.ready with this name, FETCH-021), and what they leave beside
                      the eight fields (accusativeName, oathDate and the like) is dropped here
    term 9            is closed: read while no copy of it is stored, then never again
    term10_mps        stays: the same six fields and the same bytes as today
    the pause         of 2 seconds between requests stays, and a list that did not change is not stored again
    fields not found  the settings do not find their fields: the list is not stored and the run fails
"""

from __future__ import annotations

import contextlib
import io
import itertools
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.persons import LOST, Settings
from ops.proof.publisher import Publisher, answer
from ops.proof.sejm import BASE, member, parliament

PROVES = ["ingestion/to_landing/sejm/__init__.py", "ingestion/to_landing/sejm/members.py"]
REMOVED = ["birthDate", "birthLocation", "educationLevel", "email?", "profession?", "secondName?", "waiverDesc?"]
RULES = {"sejm": {"persons_removed": REMOVED, "persons_files": ["term*_members"]}}
EIGHT = ["id", "firstName", "lastName", "active", "club", "districtNum", "districtName", "voivodeship"]
OLD = b'[{"active":true,"club":"KLUB","districtName":"Che\xc5\x82m","districtNum":7,"id":1,"voivodeship":"lubelskie"}]'


def fetched(runs: int = 1, change: dict[str, Any] | None = None, last: Any = None) -> dict[str, Any]:
    """The store after so many runs, the lists asked for in the last one, the end of the last run and its words.
    `last` changes the answers of the last run only."""
    said, code = io.StringIO(), ""
    with Files() as files, Settings(RULES).around():
        from ingestion.to_landing import sejm

        for run in range(runs):
            pages = {**parliament(), **(change or {}), **((last or {}) if run == runs - 1 else {})}
            with Publisher(pages) as publisher, contextlib.redirect_stdout(said):
                try:
                    code = str(sejm.ACTIVITIES["landing.extract"](None))
                except Exception as fault:
                    code = str(fault)
        stored: dict[str, list[bytes]] = {}
        for receipt in files.receipts("sejm"):
            stored.setdefault(receipt["entity"], []).append(files.read(receipt["object"]["key"]))
    lists = [url.removeprefix(f"{BASE}/sejm/") for url in publisher.urls() if url.endswith("/MP")]
    asked = list(itertools.pairwise(publisher.asked))
    pause = min([after.at - before.at for before, after in asked if after.url.endswith("/MP")], default=0)
    return {"stored": stored, "lists": lists, "code": code, "said": said.getvalue(), "pause": pause}


def fields(term: int) -> str:
    """The fields of the only member."""
    end = fetched()
    bodies = end["stored"].get(f"term{term}_members", [])
    if len(bodies) != 1 or end["code"] != "0":
        return f"{len(bodies)} files, {end['code']} {end['said'][-300:]}"
    (entry,) = json.loads(bodies[0])
    if any(entry[name] != member(term, 1)[name] for name in EIGHT if name in entry):
        return f"other values: {entry}"
    return f"{', '.join(name for name in EIGHT if name in entry)}; {len(set(entry) - set(EIGHT))} others"


def second() -> str:
    """The requests of a second run for the list of term 9."""
    end = fetched(runs=2)
    copies = {name: len(bodies) for name, bodies in end["stored"].items() if name.endswith("_members")}
    if copies != {"term9_members": 1, "term10_members": 1} or "term10/MP" not in end["lists"] or end["pause"] < 2:
        return f"stored {copies}, asked {end['lists']}, a pause of {end['pause']} s"
    return f"{end['lists'].count('term9/MP')} requests"


def changed() -> str:
    """A second run finds another club in the list of term 10."""
    page = {f"{BASE}/sejm/term10/MP": [answer(200, json.dumps([member(10, 1, club="NOWY")]))]}
    clubs = [json.loads(body)[0]["club"] for body in fetched(runs=2, last=page)["stored"]["term10_members"]]
    return f"{len(clubs)} files, the last one with {clubs[-1]}"


def old_list() -> str:
    """The list of today beside the new one."""
    end = fetched()
    if "term10_members" not in end["stored"]:
        return "the new list is not there"
    return "0 new fields" if end["stored"].get("term10_mps") == [OLD] else f"{end['stored'].get('term10_mps')}"


def not_found() -> str:
    """The field birthDate has another name in the answer."""
    entry = member(10, 1)
    entry["born"] = entry.pop("birthDate")
    end = fetched(change={f"{BASE}/sejm/term10/MP": [answer(200, json.dumps([entry]))]})
    stored = "term10_members" in end["stored"] or "term9_members" not in end["stored"]
    return LOST if end["code"] != "0" and not stored and LOST in end["code"] + end["said"] else f"{end['code']}"


def server_error() -> str:
    """The server answers 500 for the list of term 9."""
    end = fetched(change={f"{BASE}/sejm/term9/MP": [answer(500)]})
    stored = [name for name in end["stored"] if name.endswith("_members")]
    return f"{'failed' if end['code'] != '0' else 'good'}, stored {stored}"


def main() -> int:
    """All scenarios of FETCH-022."""
    cases = Cases()
    one = "S-FETCH-022-1"
    all_eight = "id, firstName, lastName, active, club, districtNum, districtName, voivodeship; 0 others"
    cases.same(one, "1 member", found=lambda: fields(10), expected=all_eight)
    cases.same(one, "1 member of term 9", found=lambda: fields(9), expected=all_eight)
    cases.same(one, "a field has another name", found=not_found, expected=LOST)
    cases.same("S-FETCH-022-2", "second run", found=second, expected="0 requests")
    cases.same(
        "S-FETCH-022-2", "the list of term 10 changed", found=changed, expected="2 files, the last one with NOWY"
    )
    only = "failed, stored ['term10_members']"
    cases.same("S-FETCH-022-2", "no answer for term 9", found=server_error, expected=only)
    cases.same("S-FETCH-022-3", "term10_mps", found=old_list, expected="0 new fields")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
