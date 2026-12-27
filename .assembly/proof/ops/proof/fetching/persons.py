"""Scenario check of FETCH-021: no file with private persons is stored unreduced.

Written by the architect before the code. It fetches made-up files from a stand-in for the publisher into a store of the
check. ops/access/persons.py (ACCESS-003) is a stand-in with the agreed names. What it relies on:

    ingestion/to_landing/patterns/persons.py   ready, other_ways and check_pull_request, agreed in .assembly/agreed/
    ingestion/to_landing/patterns/bulk_file.py   main(source, "load", specs=...) asks `ready` for each file, with the
                      extension of the address when the format is "raw" (".csv"), else that of the format (".json").
                      It asks before `reduce:` of the file declaration, so that the settings see the file as published.
                      The receipt describes the bytes that are stored, and a file that gives the same bytes again is
                      not stored again
    not stored        the run fails; its words (printed or in the error) hold "not stored: fields to remove not found"
    which files       a source of ops/access/persons.yaml may have "persons_files": patterns for the names of its files
                      with persons ("term*_members"). Its other files are stored as they are. Without the line all are
    another way       a program in ingestion/to_landing/<source>/ of a source with rules that calls put_object,
                      upload_file, put_new or put_landed and never calls persons.ready
    the printed list  check_pull_request prints "<names> listed", the names joined by ", "; nothing when there is none
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import csv
from hashlib import sha256
import importlib
import io
import json
from pathlib import Path
import tempfile
from typing import Any

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.persons import LOST, Settings, table
from ops.proof.publisher import Publisher, answer
from ops.proof.stand_in import stand_in

PROVES = ["ingestion/to_landing/patterns/bulk_file.py", "ingestion/to_landing/patterns/persons.py"]
URL = "https://data.example.org/list"
RULE = {"persons_reason": "a register of offices", "persons_removed": ["name", "pesel"], "persons_kept": []}
RULES = {"sample": RULE, "parted": {**RULE, "persons_files": ["term*_members"]}}
PEOPLE = [{"id": n, "name": f"Kowalski {n}", "pesel": f"900101{n:05d}", "town": "Płock"} for n in range(100)]
SHAPE = {name: RULE for name in ("ceidg", "ms_krs", "nfz_contracts", "senat", "sejm")}


def fetched(body: bytes, *, source: str = "sample", ending: str = "csv", times: int = 1, **spec: Any) -> dict[str, Any]:
    """What the store holds after the file was fetched, and what the run said."""
    settings, said = Settings(RULES), io.StringIO()
    address = f"{URL}.{ending}"
    form = {"entity": "people", "url": address, "format": "json" if ending == "json" else "raw", "wait": 0, **spec}
    with Files() as files, Publisher({address: [answer(200, body)]}), settings.around():
        bulk_file = importlib.import_module("ingestion.to_landing.patterns.bulk_file")
        with contextlib.redirect_stdout(said):
            for _ in range(times):
                try:
                    code = str(bulk_file.main(source, "load", specs=[dict(form)]))
                except Exception as fault:
                    code = str(fault)
        keys = files.keys()
        whole = b"".join(files.read(key) for key in keys)
        stored = [(files.read(r["object"]["key"]), r) for r in files.receipts(source)]
    return {
        "code": code,
        "said": said.getvalue(),
        "keys": keys,
        "whole": whole,
        "stored": stored,
        "asked": settings.seen,
    }


def absent(**more: Any) -> str:
    """Neither the fields nor what stood in them is anywhere in the store."""
    body = json.dumps(PEOPLE).encode() if more.get("ending") == "json" else table(PEOPLE)
    end = fetched(body, **more)
    if len(end["stored"]) != 1 or end["code"] != "0":
        return f"{len(end['stored'])} files, {end['code'][-300:]}"
    stored, receipt = end["stored"][0]
    rows = json.loads(stored) if more.get("ending") == "json" else list(csv.DictReader(io.StringIO(stored.decode())))
    there = [word for word in (b"Kowalski", b"900101", b"pesel") if word in end["whole"]]
    if there or len(rows) != 100 or set(rows[0]) != {"id", "town"}:
        return f"{len(rows)} rows, still there: {there}"
    right = receipt["sha256"] == sha256(stored).hexdigest() and receipt["size_bytes"] == len(stored)
    return "stored, fields absent" if right else "the receipt describes other bytes"


def refused(rows: list[dict[str, Any]], **more: Any) -> str:
    """A file in which the fields cannot be found."""
    end = fetched(table(rows), **more)
    if end["keys"] or end["code"] == "0":
        return f"stored {end['keys']}, {end['code']}"
    return LOST if LOST in end["said"] + end["code"] else end["code"]


def unchanged(source: str, entity: str) -> str:
    """A file without rules."""
    end = fetched(table(PEOPLE), source=source, entity=entity)
    return "as published" if [body for body, _ in end["stored"]] == [table(PEOPLE)] else f"{end['code'][-300:]}"


def own_rule_after() -> str:
    """The file declaration has a rule of its own, which keeps the towns only."""
    keep: Callable[[bytes], bytes] = lambda body: json.dumps([{"town": r["town"]} for r in json.loads(body)]).encode()  # noqa: E731
    with stand_in("ingestion.to_landing.sample", reduce_landing=keep):
        end = fetched(json.dumps(PEOPLE).encode(), ending="json", reduce="sample")
    if len(end["stored"]) != 1:
        return end["code"]
    return f"asked {len(end['asked'])} time, {sorted(json.loads(end['stored'][0][0])[0])}"


def programs(root: Path) -> None:
    """The programs of five sources with rules and one without, as they stand today."""
    ways = {
        "ceidg": "put_new(client, bucket, key, body, kind)",
        "ms_krs": "client.put_object(Bucket=bucket, Key=key, Body=body)",
        "nfz_contracts": "put_new(client, bucket, key, body, kind)",
        "senat": "client.put_object(Bucket=bucket, Key=key, Body=body)",
        "sejm": "bulk_file.main(SOURCE, 'load', specs=specs())",
        "gus_teryt": "client.put_object(Bucket=bucket, Key=key, Body=body)",
    }
    for name, line in ways.items():
        file = root / "ingestion/to_landing" / name / ("__init__.py" if name in {"senat", "sejm"} else "extract.py")
        file.parent.mkdir(parents=True)
        file.write_text(f"def land(client, bucket, key, body, kind):\n    {line}\n", encoding="utf-8")


def ways(change: dict[str, str] | None = None) -> str:
    """The sources that write by another way, as the check prints them."""
    said = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, Settings(SHAPE).around():
        root = Path(folder)
        programs(root)
        for name, text in (change or {}).items():
            (root / "ingestion/to_landing" / name).write_text(text, encoding="utf-8")
        program = importlib.import_module("ingestion.to_landing.patterns.persons")
        with contextlib.redirect_stdout(said):
            program.check_pull_request(root)
        names = program.other_ways(root)
    line = next((line for line in said.getvalue().splitlines() if line.endswith(" listed")), "nothing listed")
    return line if line == f"{', '.join(names)} listed" else f"{line}, but {names}"


def main() -> int:
    """All scenarios of FETCH-021."""
    cases = Cases()
    one, two, three = (f"S-FETCH-021-{n}" for n in (1, 2, 3))
    cases.same(one, "100 rows", found=absent, expected="stored, fields absent")
    cases.same(one, "100 entries of JSON", found=lambda: absent(ending="json"), expected="stored, fields absent")
    cases.same(one, "the same file again", found=lambda: absent(times=2), expected="stored, fields absent")
    cases.same(one, "a rule of its own after it", found=own_rule_after, expected="asked 1 time, ['town']")
    cases.same(one, "a source without rules", found=lambda: unchanged("other", "people"), expected="as published")
    cases.same(
        one, "a file without persons", found=lambda: unchanged("parted", "term10_prints"), expected="as published"
    )
    cases.same(
        one,
        "the file with persons beside it",
        found=lambda: absent(source="parted", entity="term10_members"),
        expected="stored, fields absent",
    )
    renamed = [{("nazwisko" if key == "name" else key): value for key, value in row.items()} for row in PEOPLE]
    cases.same(
        two,
        'column "nazwisko" is gone',
        found=lambda: refused(renamed),
        expected="not stored: fields to remove not found",
    )
    cases.same(two, "a web page", found=lambda: refused(renamed[:1], ending="html"), expected=LOST)
    today = "ceidg, ms_krs, nfz_contracts, senat listed"
    cases.same(three, "today", found=ways, expected=today)
    asks = "def land(client, bucket, key, body, kind):\n    body = persons.ready('senat', body, '.html')\n"
    asks += "    client.put_object(Bucket=bucket, Key=key, Body=body)\n"
    cases.same(
        three,
        "senat asks the settings",
        found=lambda: ways({"senat/__init__.py": asks}),
        expected="ceidg, ms_krs, nfz_contracts listed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
