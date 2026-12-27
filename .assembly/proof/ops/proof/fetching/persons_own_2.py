"""Scenario check of FETCH-024: ceidg and ms_krs use the settings about persons, and no other way of writing is left.

Written by the architect before the code. ops/access/persons.py (ACCESS-003) is a stand-in with the agreed names and the
settings of ops/access/persons.yaml. The answers are made up in the shape of the published ones; no person is real. What
it relies on:

    ceidg.fetch       asks for every answer with ".json" and the name "counts" and goes on with what comes back: the
                      whole entry about a firm ("firmy") is gone, the count stays. The document that is stored has the
                      fields of today and its own file is not asked about again
    Api.extract       of ms_krs asks for every answer with ".json" and the name of the part (extracts_01). The settings
                      drop section 2 (board, partners, proxies). What is stored has the fields of today: the settings
                      may leave more than the program needs, and then the program still takes only what it needs
    not stored        an answer in which the settings do not find their fields ends the run with the words
                      "not stored: fields to remove not found"; nothing of it is stored
    the check         persons.check_pull_request(root) gives one text for each source that writes by another way, with
                      its name in it; other_ways (FETCH-021) finds them. "listed" counts them
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.persons import LOST, Settings
from ops.proof.publisher import Publisher, answer
from ops.proof.stand_in import ROOT

PROVES = [
    "ingestion/to_landing/ceidg/extract.py",
    "ingestion/to_landing/ms_krs/extract.py",
    "ingestion/to_landing/patterns/persons.py",
]
KRS = "0000000017"
RULES: dict[str, dict[str, Any]] = {
    "ceidg": {"persons_removed": ["firmy"]},
    "ms_krs": {"persons_removed": ["dzial2", "likwidatorzy?"]},
    "nfz_contracts": {"persons_removed": []},
    "senat": {"persons_removed": []},
    "sejm": {"persons_removed": ["email"], "persons_files": ["term*_members"]},
}
FIRM = {"firmy": [{"nazwa": "Jan Nowak", "nip": "1111111111"}], "count": 2718}
KEPT = {"area", "status", "http", "count", "query"}
EXTRACT = {
    "odpis": {
        "rodzaj": "Aktualny",
        "naglowekA": {"rejestr": "RejP", "numerKRS": KRS, "stanZDnia": "27.12.2026", "numerOstatniegoWpisu": 12},
        "dane": {
            "dzial1": {"danePodmiotu": {"nazwa": "PRÓBA S.A.", "formaPrawna": "SPÓŁKA AKCYJNA"}},
            "dzial2": {"reprezentacja": {"sklad": [{"nazwisko": "Nowak", "identyfikator": {"pesel": "90010112345"}}]}},
            "dzial6": {"likwidacja": [{"likwidatorzy": [{"nazwisko": "Nowak"}], "zakonczenieLikwidacji": "tak"}]},
        },
    }
}


def ceidg(body: dict[str, Any]) -> tuple[Any, Settings, str]:
    """The stored document of a whole run, the settings and what the run said."""
    settings, said = Settings(RULES), io.StringIO()
    with Files() as files, settings.around():
        from ingestion.to_landing.ceidg import extract as program

        os.environ[program.TOKEN_ENV] = "made-up"
        published = [answer(200, json.dumps(body))]
        pages: dict[str, Any] = {program.API + one["query"]: published for one in program.queries()}
        with Publisher(pages), contextlib.redirect_stdout(said):
            program.main(["--mode", "load"])
        keys = [key for key in files.keys("01_landing/ceidg/") if not key.endswith(".receipt.json")]
        return json.loads(files.read(keys[0])) if keys else None, settings, said.getvalue()


def counts() -> str:
    """The document of the 102 answers has the fields of today."""
    document, settings, said = ceidg(FIRM)
    if document is None:
        return said[-300:]
    rows = next(value for value in document.values() if isinstance(value, list) and len(value) == 102)
    more = {key for row in rows for key in row} - KEPT
    if "Nowak" in json.dumps(document) or {row["count"] for row in rows} != {2718} or set(rows[0]) != KEPT:
        return f"other rows: {rows[0]}"
    return settled(settings, "ceidg", 102, len(more))


def settled(settings: Settings, source: str, times: int, more: int) -> str:
    """Were the settings asked for each answer?"""
    if settings.seen != [(source, ".json")] * times:
        return f"asked {len(settings.seen)} times: {settings.seen[:1]}"
    return f"{more} fields more than before"


def court(document: dict[str, Any], removed: list[str] | None = None) -> tuple[Any, Settings, str]:
    """The record of one company, the settings and the error."""
    settings = Settings({"ms_krs": {"persons_removed": removed or RULES["ms_krs"]["persons_removed"]}})
    with settings.around():
        from ingestion.to_landing.ms_krs import extract as program

        url = program.EXTRACT_URL.format(krs=KRS, register="P")
        with Publisher({url: [answer(200, json.dumps(document))]}):
            try:
                record, _ = program.Api(0).extract(KRS, "2026-12-27")
            except Exception as fault:
                return None, settings, str(fault)
        old = program.reduce(KRS, document, "2026-12-27")
        extra = {key for key, value in record.items() if value not in (old.get(key), None)}
        return record, settings, f"{len(set(record) - set(old))} {sorted(extra)}"


def company() -> str:
    """The record of one company has the fields and the values of today."""
    record, settings, said = court(EXTRACT)
    if record is None or said != "0 []" or record["name"] != "PRÓBA S.A." or record["liquidation_ended"] != 1:
        return f"{said}: {record}"
    return "still there" if "Nowak" in json.dumps(record) else settled(settings, "ms_krs", 1, 0)


def more_removed() -> str:
    """The settings also name the legal form: it is not in the record any more."""
    record, _, said = court(EXTRACT, ["dzial2", "formaPrawna"])
    return f"{record['name']}, legal form {record['legal_form']}" if record else said


def both() -> str:
    """The two samples of the issue."""
    found = {counts(), company()}
    return found.pop() if len(found) == 1 else " and ".join(sorted(found))


def lost(run: Callable[[], tuple[Any, Settings, str]]) -> str:
    """An answer without the fields."""
    stored, _, said = run()
    return LOST if stored is None and LOST in said else f"{said[-200:]}, stored {stored is not None}"


def without(name: str) -> dict[str, Any]:
    """The answer of the court register whose section has another name."""
    return json.loads(json.dumps(EXTRACT).replace('"dzial2"', f'"{name}"'))


def refused(change: dict[str, str] | None = None) -> list[str]:
    """What the check says about the programs of today, with these files added."""
    added = {name.split("/")[0]: {"persons_removed": ["name"]} for name in change or {}}
    rules = {**RULES, **added}
    with tempfile.TemporaryDirectory() as folder, Settings(rules).around():
        root = Path(folder)
        shutil.copytree(ROOT / "ingestion/to_landing", root / "ingestion/to_landing")
        for name, text in (change or {}).items():
            file = root / "ingestion/to_landing" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        from ingestion.to_landing.patterns import persons

        with contextlib.redirect_stdout(io.StringIO()):
            found = persons.check_pull_request(root)
            if len(found) != len(persons.other_ways(root)):
                return [f"other_ways gives {persons.other_ways(root)}"]
    return found


def own_upload(line: str) -> str:
    """A new source with this line."""
    found = refused({"new_register/extract.py": f"def land(client, bucket, key, body):\n    {line}\n"})
    return "refused" if len(found) == 1 and "new_register" in found[0] else f"found {found}"


def main() -> int:
    """All scenarios of FETCH-024."""
    cases = Cases()
    one, two, three = (f"S-FETCH-024-{n}" for n in (1, 2, 3))
    cases.same(one, "2 samples", found=both, expected="0 fields more than before")
    cases.same(one, "the settings remove more", found=more_removed, expected="PRÓBA S.A., legal form None")
    cases.same(one, "ceidg without the field", found=lambda: lost(lambda: ceidg({"count": 5})), expected=LOST)
    cases.same(one, "ms_krs without section 2", found=lambda: lost(lambda: court(without("dzialX"))), expected=LOST)
    cases.same(two, "today", found=lambda: f"{len(refused())} listed", expected="0 listed")
    cases.same(
        three,
        "own upload",
        found=lambda: own_upload("client.put_object(Bucket=bucket, Key=key, Body=body)"),
        expected="refused",
    )
    cases.same(
        three,
        "through put_new",
        found=lambda: own_upload("put_new(client, bucket, key, body)"),
        expected="refused",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
