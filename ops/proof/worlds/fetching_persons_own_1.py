"""What the checks of FETCH-023 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
from types import SimpleNamespace
from typing import Any
import zipfile

import requests

from ops.proof.files import Files
from ops.proof.publisher import Publisher, answer
from ops.proof.stand_in import stand_in
from ops.proof.store import BUCKETS

LOST = "not stored: fields to remove not found"
FIELD = b'"pesel": "90010112345", '
PAGE = b'<html><div class="senator-kontener"><span data-pesel="90010112345">Jan</span></div></html>'
HIDDEN = b' data-pesel="90010112345"'
DAY = "01_landing/{source}/snapshot/data/{entity}/20261227T000000Z__20261227T000000Z.{ending}"


class Settings:
    """Stands in for `ready`: the field is removed from .json and .html; it must be there; `asked` is what was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str]] = []

    def ready(self, source: str, body: bytes, extension: str, entity: str = "") -> bytes:
        """What may be stored."""
        self.asked.append((source, extension, entity))
        if source not in {"senat", "nfz_contracts", "sample"}:
            return body
        field = {".json": FIELD, ".html": HIDDEN}.get(extension, b"")
        if not field or field not in body:
            raise RuntimeError(LOST)
        return body.replace(field, b"")


@contextlib.contextmanager
def landing() -> Any:
    """The store and the settings."""
    settings = Settings()
    around = stand_in("ingestion.to_landing.patterns.persons", ready=settings.ready)
    with Files() as files, around:
        yield files, settings


def described(files: Files, source: str) -> str:
    """The only receipt of the source describes the bytes that are stored."""
    receipts = files.receipts(source)
    if len(receipts) != 1:
        return f"{len(receipts)} receipts"
    body = files.read(receipts[0]["object"]["key"])
    right = receipts[0]["sha256"] == sha256(body).hexdigest() and receipts[0]["size_bytes"] == len(body)
    return "" if right else "the receipt describes other bytes"


def senat() -> str:
    """A page of the Senate, fetched twice."""
    page = SimpleNamespace(
        content=PAGE,
        request=SimpleNamespace(url="https://www.senat.gov.pl/x"),
        url="https://www.senat.gov.pl/x",
        headers={},
        status_code=200,
        history=[],
        elapsed=None,
    )
    with landing() as (files, settings):
        from ingestion.to_landing import senat as program

        program.land(files.files, BUCKETS[0], "01_landing", "other", page, None)
        held = next(iter(program.held_receipts(files.files, BUCKETS[0], "01_landing").values()))
        again = program.land(files.files, BUCKETS[0], "01_landing", "other", page, held)
        bodies = [files.read(key) for key in files.keys("") if key.endswith(".html")]
        fault = described(files, "senat")
        if set(settings.asked) != {("senat", ".html", "other")}:
            return f"asked {settings.asked}"
    if again != "unchanged" or bodies != [PAGE.replace(HIDDEN, b"")]:
        return f"{again}, {bodies}"
    return fault or "field absent"


def nfz() -> str:
    """The agreements of one year and branch, in two pages of 1 and in the ZIP file."""
    with landing() as (files, settings):
        from ingestion.to_landing.nfz_contracts import extract as program

        limit = program.PAGE_LIMIT
        rows = [{"id": f"a{n}", "pesel": "90010112345", "name": "Szpital"} for n in range(limit + 1)]
        pages = {}
        for number, part in ((1, rows[:limit]), (2, rows[limit:])):
            url = f"{program.API}/agreements?year=2026&branch=07&page={number}&limit={limit}&{program.QUERY}"
            pages[url] = [answer(200, json.dumps({"meta": {"count": limit + 1}, "data": {"agreements": part}}))]
        with Publisher(pages):
            session = requests.Session()
            said = program.land_entity(files.files, BUCKETS[0], "01_landing", session, "agreements_2026_07", [])
        fault = described(files, "nfz_contracts")
        receipt = files.receipts("nfz_contracts")[0]
        stored = files.read(receipt["object"]["key"])
        with zipfile.ZipFile(io.BytesIO(stored)) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        if set(settings.asked) != {("nfz_contracts", ".json", "agreements_2026_07")}:
            return f"asked {set(settings.asked)}"
    left = [name for name, body in members.items() if b"90010112345" in body or b"pesel" in body]
    listed = {one["member"]: one["sha256"] for one in receipt["members"]}
    if left or listed != {name: sha256(body).hexdigest() for name, body in members.items()}:
        return f"{said}, still in {left}, receipt of the members {listed}"
    return fault or f"{len(members)} pages, field absent"


def written(source: str, body: bytes, ending: str = "json", root: str = "01_landing", **more: Any) -> str:
    """What put_new left in the store, or its error."""
    key = DAY.format(source=source, entity="people", ending=ending).replace("01_landing", root, 1)
    with landing() as (files, settings):
        from ingestion.common.landing_write import put_new

        try:
            for _ in range(2):  # the second time the same bytes are there
                put_new(files.files, BUCKETS[0], key, body, "application/json", **more)
        except RuntimeError as fault:
            return str(fault) if not files.keys() else f"stored, {fault}"
        stored = files.read(key)
        digest = files.files.head_object(Bucket=BUCKETS[0], Key=key)["Metadata"]["sha256"]
        asked = set(settings.asked)
    if digest != sha256(stored).hexdigest():
        return "the digest describes other bytes"
    if asked - {(source, f".{ending}", "people")}:
        return f"asked {asked}"
    return "0 differences" if stored == body else stored.decode()
