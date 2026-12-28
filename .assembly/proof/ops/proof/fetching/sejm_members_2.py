"""Scenario check of FETCH-050: names and terms of the members of the Sejm are stored.

Written by the architect before the code. It runs the step landing.extract of sejm against a stand-in for the server
(ops/proof/sejm.py) and a store of the check. The settings about persons (ACCESS-003) are a stand-in with the lines of
.assembly/proof/ops/access/persons.yaml. What it relies on:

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
from ops.proof.persons import Settings
from ops.proof.publisher import Publisher, answer
from ops.proof.sejm import BASE, member, parliament

PROVES = ["ingestion/to_landing/sejm/__init__.py", "ingestion/to_landing/sejm/members.py"]
REMOVED = ["birthDate", "birthLocation", "educationLevel", "email?", "profession?", "secondName?", "waiverDesc?"]
RULES = {"sejm": {"persons_removed": REMOVED, "persons_files": ["term*_members"]}}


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


def server_error() -> str:
    """The server answers 500 for the list of term 9."""
    end = fetched(change={f"{BASE}/sejm/term9/MP": [answer(500)]})
    stored = [name for name in end["stored"] if name.endswith("_members")]
    return f"{'failed' if end['code'] != '0' else 'good'}, stored {stored}"


def main() -> int:
    """All scenarios of FETCH-050."""
    cases = Cases()
    cases.same("S-FETCH-050-2", "second run", found=second, expected="0 requests")
    cases.same(
        "S-FETCH-050-2", "the list of term 10 changed", found=changed, expected="2 files, the last one with NOWY"
    )
    only = "failed, stored ['term10_members']"
    cases.same("S-FETCH-050-2", "no answer for term 9", found=server_error, expected=only)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
