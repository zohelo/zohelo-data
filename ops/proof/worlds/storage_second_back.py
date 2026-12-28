"""What the checks of STORE-009 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
from datetime import UTC, datetime
from hashlib import sha256
import importlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile
from typing import Any
from unittest import mock

import zstandard

from ops.proof.github import GitHub
from ops.proof.google_drive import FOLDER, SETTINGS, GoogleDrive
from ops.proof.memory import Memory

STATE = "_control/state/second_copy.json"
PACK = "pack-20270102T071000Z-1.tar"
NEXT = "pack-20270109T071000Z-1.tar"
JANUARY = datetime(2027, 1, 2, 12, tzinfo=UTC)
FEBRUARY = datetime(2027, 2, 6, 12, tzinfo=UTC)


def program() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.cost.second_back")


def alerts() -> Any:
    """The module of the alerts."""
    return importlib.import_module("ops.alerts.cause")


def key(source: str, number: int, ending: str = "csv") -> str:
    """The place of a file in Landing."""
    return f"01_landing/{source}/snapshot/data/rows/2026010{number}T000000Z__20260110T000000Z.{ending}"


def file(source: str, number: int, body: bytes, zst: bool = False) -> tuple[dict[str, Any], bytes]:
    """The entry of a file and its bytes as they lie in a pack."""
    about = {"key": key(source, number), "source": source, "sha256": sha256(body).hexdigest(), "zst": zst}
    return about, zstandard.ZstdCompressor().compress(body) if zst else body


def receipt(source: str, number: int, body: bytes) -> tuple[dict[str, Any], bytes]:
    """The entry of the receipt that belongs to a file with this content."""
    text = {"sha256": sha256(body).hexdigest(), "size_bytes": len(body), "object": {"key": key(source, number)}}
    about = {"key": key(source, number, "receipt.json"), "source": source, "sha256": None, "zst": False}
    return about, json.dumps(text).encode()


def pack(google: GoogleDrive, name: str, *parts: tuple[dict[str, Any], bytes]) -> None:
    """Puts a pack and its index into the folder of the second copy."""
    folders = [item["id"] for item in google.held.values() if item["mimeType"] == FOLDER]
    folder = folders[0] if folders else google.put("zohelo-data second copy", b"", kind=FOLDER)
    whole = io.BytesIO()
    with tarfile.open(fileobj=whole, mode="w") as tar:
        for about, body in parts:
            member = tarfile.TarInfo(about["key"])
            member.size = len(body)
            tar.addfile(member, io.BytesIO(body))
    whole.seek(0)
    with tarfile.open(fileobj=whole) as tar:
        places = {member.name: member.offset_data for member in tar.getmembers()}
    index = [{**about, "start": places[about["key"]], "size": len(body)} for about, body in parts]
    google.put(name, whole.getvalue(), parent=folder)
    google.put(f"{name}.json", json.dumps(index).encode(), parent=folder)


def run(*arguments: str, day: datetime = JANUARY, part: int = 1000) -> str:
    """The answer of the program and what it prints."""
    printed = io.StringIO()
    with mock.patch.multiple(program(), now=lambda: day, PART=part), redirect_stdout(printed):
        code = program().main(list(arguments))
    return f"{code}, {' | '.join(printed.getvalue().split(chr(10))).strip(' |')}"


def world(proof: Callable[[Memory, GoogleDrive], Any]) -> Any:
    """Runs a proof with GitHub, the storage and an empty Google Drive."""
    state = {"files": 3, "receipts": 3, "missing": 0}
    with GitHub(), Memory({STATE: state}) as store, GoogleDrive() as google, mock.patch.dict(os.environ, SETTINGS):
        return proof(store, google)


def raised() -> str:
    """The open alerts: cause, who, and whether they say what to do."""
    found = []
    for item in alerts().open_alerts():
        words = "bin" in item["to_do"] and (PACK in item["to_do"] or "pack" in item["to_do"])
        named = PACK if PACK in json.dumps(item) else "no pack"
        found.append(f"{item['cause']} ({item['who']}), names {named}, {words}")
    return ", ".join(found) or "no alert"


def three(google: GoogleDrive) -> None:
    """3 files in one pack, one of them as .zst."""
    pack(google, PACK, file("a", 1, b"one " * 900), file("a", 2, b"two " * 900, zst=True), file("b", 1, b"three"))


def monthly(store: Memory, google: GoogleDrive) -> str:
    """The test in three months: what it says, the field, and that each month has another file."""
    three(google)
    said, read = set(), []
    for month in (1, 2, 3):
        said.add(run("test", day=datetime(2027, month, 2, 12, tzinfo=UTC)))
        read.append(store.json(STATE)["test"]["key"])
    found = store.json(STATE)
    field = found["test"]
    other = [found[name] for name in ("files", "receipts", "missing")] == [3, 3, 0]
    told = f"{field['day']}, equal {field['equal']}, {len(set(read))} keys, others kept {other}"
    return f"{' / '.join(said)}, {told}, {raised()}"


def in_turn(store: Memory, google: GoogleDrive) -> int:
    """The place of the entry that January 2027 reads, of 5 entries in two indexes."""
    entries = [file("a", number, bytes([number]) * 50) for number in range(1, 6)]
    pack(google, NEXT, *entries[3:])
    pack(google, PACK, *entries[:3])
    run("test")
    return [about["key"] for about, _ in entries].index(store.json(STATE)["test"]["key"])


def of_receipt(broken: bool) -> Any:
    """The entry in turn is a receipt."""

    def proof(store: Memory, google: GoogleDrive) -> str:
        about, body = receipt("a", 1, b"one")
        pack(google, PACK, (about, body[:-3] if broken else body))
        return f"{run('test')}, equal {store.json(STATE)['test']['equal']}"

    return proof


def small_parts(_: Memory, google: GoogleDrive) -> str:
    """The largest part of the pack that is asked at once."""
    pack(google, PACK, file("a", 1, b"one " * 2_000))
    said = run("test")
    asked = [re.fullmatch(r"bytes=(\d+)-(\d+)", words.get("range", "")) for _method, _path, words in google.asked]
    longest = max(int(part[2]) - int(part[1]) + 1 for part in asked if part)
    return f"{said}, {'at most 1,000 bytes' if longest <= 1000 else longest}"


def changed(store: Memory, google: GoogleDrive) -> str:
    """One byte of the pack is another one; then the owner does what the alert says and the copy runs again."""
    entry = file("a", 1, b"one " * 900)
    pack(google, PACK, entry)
    google.change(PACK, 1000)
    first = f"{run('test')}, {raised()}, equal {store.json(STATE)['test']['equal']}"
    again = f"{run('test', day=FEBRUARY)}, {len(alerts().open_alerts())} alert"
    google.trash(PACK)
    google.trash(f"{PACK}.json")
    pack(google, NEXT, file("a", 3, b"x"), file("a", 4, b"y"), file("a", 5, b"z"), entry)
    third = run("test", day=datetime(2027, 3, 6, tzinfo=UTC))
    field = store.json(STATE)["test"]
    same = field["key"] == entry[0]["key"]
    return f"{first}; {again}; {third}, the same key {same}, {raised()}"


def nothing_there(store: Memory, _: GoogleDrive) -> str:
    """The test before the first copy."""
    return f"{run('test')}, {'test' in store.json(STATE)}, {raised()}"


def key_refused(store: Memory, google: GoogleDrive) -> str:
    """The owner took the right back."""
    google.refused = "invalid_grant"
    return f"{run('test')}, {'test' in store.json(STATE)}, {raised()}"


def alone(proof: Callable[[GoogleDrive, Path], Any]) -> Any:
    """Runs a proof on a computer that has the three settings of the second copy and nothing of Cloudflare."""
    kept = {name: value for name, value in os.environ.items() if not name.startswith(("STORAGE_", "PLATFORM_"))}
    keys = mock.patch.dict(os.environ, {**kept, **SETTINGS}, clear=True)
    with tempfile.TemporaryDirectory() as folder, GoogleDrive() as google, keys:
        return proof(google, Path(folder) / "new")


def back(google: GoogleDrive, folder: Path) -> str:
    """All files and receipts of one source of two."""
    one, two = b"one " * 900, b"two " * 900
    pack(google, PACK, file("a", 1, one), receipt("a", 1, one), file("b", 1, b"three"), receipt("b", 1, b"three"))
    pack(google, NEXT, file("a", 2, two, zst=True), receipt("a", 2, two))
    said = run("back", "a", str(folder))
    names = sorted(str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file())
    wanted = sorted(key("a", number, ending) for number in (1, 2) for ending in ("csv", "receipt.json"))
    right = names == wanted and [(folder / key("a", n)).read_bytes() for n in (1, 2)] == [one, two]
    return f"{said}, right names and bytes {right}"


def shared(google: GoogleDrive, folder: Path) -> str:
    """The same bytes in two sources, sent once with the key of a."""
    pack(google, PACK, file("a", 1, b"one"), receipt("a", 1, b"one"), receipt("b", 7, b"one"))
    said = run("back", "b", str(folder))
    names = sorted(path.name for path in folder.rglob("*") if path.is_file())
    right = (folder / key("b", 7)).read_bytes() == b"one" and len(names) == 2
    return f"{said}, under the key of b {right}"


def without_receipt(google: GoogleDrive, folder: Path) -> str:
    """A file that has no receipt."""
    pack(google, PACK, file("a", 1, b"one"))
    said = run("back", "a", str(folder))
    return f"{said}, {(folder / key('a', 1)).read_bytes().decode()}"


def one_missing(google: GoogleDrive, folder: Path) -> str:
    """The content of one receipt is in no index, the other one is written."""
    pack(google, PACK, file("a", 1, b"one"), receipt("a", 1, b"one"), receipt("a", 2, b"two"))
    said = run("back", "a", str(folder)).replace(key("a", 2), "<key 2>")
    return f"{'missing: <key 2>' in said}, {said[0]}, {(folder / key('a', 1)).read_bytes().decode()}"


def unknown(google: GoogleDrive, folder: Path) -> str:
    """A source that is not there."""
    pack(google, PACK, file("a", 1, b"one"), receipt("a", 1, b"one"))
    return run("back", "nothing", str(folder))
