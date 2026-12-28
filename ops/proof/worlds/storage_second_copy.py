"""What the checks of STORE-008 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import importlib
import json
import os
import re
import tarfile
import tempfile
from typing import Any
from unittest import mock

import zstandard

from ops.proof.github import GitHub
from ops.proof.google_drive import FOLDER, SETTINGS, GoogleDrive
from ops.proof.memory import Memory
from ops.proof.store import BUCKETS

START = datetime(2027, 1, 2, 7, 10, tzinfo=UTC)
FIRST = "pack-20270102T071000Z-1.tar"
STATE = "_control/state/second_copy.json"
TEST = {"day": "2026-12-05", "key": "01_landing/a/x", "equal": True}


def program() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.cost.second_copy")


def alerts() -> Any:
    """The module of the alerts."""
    return importlib.import_module("ops.alerts.cause")


class World:
    """The storage, GitHub and Google Drive of one case, and the clock."""

    def __init__(self, store: Memory, google: GoogleDrive) -> None:
        self.store, self.google, self.hours = store, google, 0.0
        self.clock: Callable[[], datetime] = lambda: START + timedelta(hours=self.hours)

    def land(self, source: str, number: int, body: bytes, **more: Any) -> str:
        """An original file with its receipt; archive: ".zst" or ".bin" when it lies only in the Archive. told: the
        receipt speaks of this content instead. entity: the folder of the file."""
        archive, told, entity = more.get("archive", ""), more.get("told"), more.get("entity", "rows")
        stem = f"01_landing/{source}/snapshot/data/{entity}/2026010{number}T000000Z__20260110T000000Z"
        digest = sha256(body if told is None else told).hexdigest()
        about = {"sha256": digest, "size_bytes": len(body), "object": {"bucket": BUCKETS[0], "key": f"{stem}.csv"}}
        self.store.put(f"{stem}.receipt.json", {"source_id": source, **about})
        if archive:
            stored = zstandard.ZstdCompressor().compress(body) if archive == ".zst" else body
            self.store.put(f"05_archive/{source}/raw/{digest}{archive}", stored)
        else:
            self.store.put(f"{stem}.csv", body)
        return f"{stem}.csv"

    def run(self, **limits: Any) -> int:
        """One run of the copy: its answer."""
        importlib.import_module("ingestion.common.r2_parts.files")._receipts.clear()
        with mock.patch.multiple(program(), now=lambda: self.clock(), **limits):
            return int(program().main(["copy"]))

    def new(self) -> list[str]:
        """The names that came since the last question."""
        found = [name for name in self.google.names() if name not in getattr(self, "seen", [])]
        self.seen = self.google.names()
        return found

    def index(self, name: str) -> list[dict[str, Any]]:
        """The entries of an index."""
        return list(json.loads(self.google.body(f"{name}.json")))

    def state(self) -> dict[str, Any]:
        """The state after a run."""
        found = self.store.json(STATE)
        assert isinstance(found, dict), found
        return found

    def raised(self) -> str:
        """The causes of the open alerts, each with who has to act."""
        return ", ".join(f"{item['cause']} ({item['who']})" for item in alerts().open_alerts()) or "no alert"


def world(proof: Callable[[World], Any], settings: dict[str, str] | None = None, **plan: Any) -> Any:
    """Runs a proof in a new world."""
    keys = SETTINGS if settings is None else settings
    with GitHub(), Memory() as store, GoogleDrive(**plan) as google, mock.patch.dict(os.environ, keys):
        return proof(World(store, google))


def three(here: World) -> None:
    """3 files in 2 sources with their receipts, one of them only in the Archive."""
    here.land("a", 1, b"one " * 100)
    here.land("a", 2, b"two " * 100, archive=".zst")
    here.land("b", 1, b"three " * 100)


def parts(here: World, name: str) -> list[str]:
    """The entries of a pack that do not hold what the storage holds."""
    body, wrong = here.google.body(name), []
    for entry in here.index(name):
        held = body[entry["start"] : entry["start"] + entry["size"]]
        if entry["sha256"] is None:
            right = held == here.store.objects[entry["key"]] and entry["key"].endswith(".receipt.json")
        else:
            plain = zstandard.ZstdDecompressor().decompressobj().decompress(held) if entry["zst"] else held
            right = sha256(plain).hexdigest() == entry["sha256"]
        if not right or not entry["key"].startswith(f"01_landing/{entry['source']}/"):
            wrong.append(entry["key"])
    return wrong


def first_and_second(here: World) -> str:
    """Two runs over the same files."""
    three(here)
    here.store.put(STATE, {"test": TEST})
    codes = [here.run()]
    first = here.new()
    index = here.index(FIRST)
    packed = [entry["key"] for entry in index if entry["zst"]]
    wrong = parts(here, FIRST)
    here.hours = 168
    codes.append(here.run())
    same = here.state().get("test") == TEST
    return (
        f"{codes}, {', '.join(first)}, {len(index)} entries, {len(packed)} zst, {len(wrong)} wrong, {here.raised()}; "
        f"then {len(here.new())} files, test {'as before' if same else 'changed'}"
    )


def order(here: World) -> str:
    """The order of the entries, and the pack as any program reads it."""
    three(here)
    here.land("a", 3, b"long " * 9, entity="a_long_name_" * 10)
    here.run()
    index = here.index(FIRST)
    wanted = sorted(
        index, key=lambda entry: (entry["source"], entry["sha256"] is None, entry["sha256"] or entry["key"])
    )
    with tempfile.NamedTemporaryFile() as file:
        file.write(here.google.body(FIRST))
        file.flush()
        with tarfile.open(file.name, "r:") as pack:
            inside = {member.name: member.size for member in pack.getmembers()}
    named = inside == {entry["key"]: entry["size"] for entry in index}
    wrong = len(parts(here, FIRST))
    return f"in order {index == wanted}, the tar file holds the same names and sizes {named}, {wrong} wrong"


def counted(here: World) -> str:
    """The state after a run, with one source that cannot be read."""
    three(here)
    here.store.put("01_landing/c/snapshot/data/rows/20260101T000000Z__20260110T000000Z.csv", b"no receipt, no sum")
    here.run()
    found = here.state()
    names = {"files", "receipts", "bytes", "missing", "unknown", "start", "end"}
    size = sum(len(here.google.body(name)) for name in here.google.names())
    named = len(found["unknown"]) == 1 and "01_landing/c/" in found["unknown"][0]
    return (
        f"{found['files']} files, {found['receipts']} receipts, {found['missing']} missing, "
        f"bytes {found['bytes'] == size}, unknown named {named}, {found['start']}, fields {names - set(found) or 'all'}"
    )


def large(here: World) -> str:
    """A file that is larger than a pack, in two runs."""
    body = bytes(range(256)) * 500
    here.land("a", 1, body)
    here.run(PACK=100_000)
    digest = sha256(body).hexdigest()
    first = [name.replace(digest, "<sha256>") for name in here.new()]
    [entry] = here.index(f"file-{digest}")
    right = here.google.body(f"file-{digest}") == body and (entry["start"], entry["size"]) == (0, len(body))
    here.hours = 168
    here.run(PACK=100_000)
    return f"{', '.join(first)}, right {right}; then {len(here.new())} files"


def several(here: World) -> str:
    """More than fits into one pack."""
    for number in range(1, 8):
        here.land("a", number, bytes([number]) * 30_000)
    here.run(PACK=110_000)
    packs = [name for name in here.google.names() if name.endswith(".tar")]
    named = [int(re.fullmatch(r"pack-20270102T071000Z-(\d+)\.tar", name)[1]) for name in packs]  # type: ignore[index]
    longest = max(len(here.google.body(name)) for name in packs)
    entries = sum(len(here.index(name)) for name in packs)
    full = "at most the limit" if longest <= 110_000 else str(longest)
    return f"{len(packs)} packs, numbers {sorted(named) == list(range(1, len(packs) + 1))}, {full}, {entries} entries"


def moved(here: World) -> str:
    """A file that went to the Archive after it was copied, and the same content once more in another source."""
    body = b"one " * 100
    key = here.land("a", 1, body)
    here.run()
    here.new()
    del here.store.objects[key]
    packed = zstandard.ZstdCompressor().compress(body)
    here.store.put(f"05_archive/a/raw/{sha256(body).hexdigest()}.zst", packed)
    here.hours = 168
    here.run()
    first = len(here.new())
    here.land("b", 1, body)
    here.hours = 336
    here.run()
    [pack] = [name for name in here.new() if name.endswith(".tar")]
    return f"{first} files sent; same content in b: {[entry['sha256'] for entry in here.index(pack)]}"


def wrong(size: int, archive: str = "") -> Any:
    """A file whose content is not what its receipt says; later it is repaired."""

    def proof(here: World) -> str:
        good, bad = b"x" * size, b"y" * size
        key = here.land("a", 1, bad, archive=archive, told=good)
        here.land("b", 1, b"three")
        here.run(PACK=100_000)
        sums = [entry["sha256"] for name in here.google.names() if name.endswith(".tar") for entry in here.index(name)]
        [issue] = alerts().open_alerts()
        named = key in json.dumps(issue)
        other = sha256(b"three").hexdigest() in sums and sha256(good).hexdigest() not in sums
        not_sent = not any(name.startswith("file-") for name in here.google.names())
        first = f"{issue['cause']}, names the file {named}, only the other one copied {other and not_sent}"
        place = key if not archive else f"05_archive/a/raw/{sha256(good).hexdigest()}{archive}"
        here.store.put(place, zstandard.ZstdCompressor().compress(good) if archive == ".zst" else good)
        here.hours = 168
        here.run(PACK=100_000)
        return f"{first}; repaired: {here.raised()}, {here.state()['missing']} missing"

    return proof


def no_space(here: World) -> str:
    """500 GB and a little are free; later there is more."""
    here.land("a", 1, b"x" * 9_000)
    code = here.run()
    first = f"{code}, {here.raised()}, {len(here.google.names())} files, {here.state()['missing']} missing"
    here.google.usage = 0
    here.hours = 168
    here.run()
    return f"{first}; then {here.raised()}, {here.state()['missing']} missing"


def copy_full(here: World) -> str:
    """The copy holds almost as much as it may."""
    folder = here.google.put("zohelo-data second copy", b"", kind=FOLDER)
    here.google.put("file-0", b"x" * 99_000, parent=folder)
    here.land("a", 1, b"x" * 9_000)
    code = here.run(COPY_LIMIT=100_000)
    return f"{code}, {here.raised()}, {len(here.google.names()) - 1} files"


def cut_off(here: World) -> str:
    """The first run ended after its pack and before the index."""
    three(here)
    here.run()
    here.google.trash(f"{FIRST}.json")
    here.new()
    here.hours = 1
    here.run()
    names = here.new()
    return f"{', '.join(names)}, {len(here.index(names[0]))} entries, {here.state()['missing']} missing"


def five_hours(here: World) -> str:
    """More than 5 hours are over after the first pack; the next run goes on."""
    for number in range(1, 8):
        here.land("a", number, bytes([number]) * 30_000)

    def clock() -> datetime:
        sent = any(name.endswith(".json") for name in here.google.names())
        return START + timedelta(hours=here.hours + (5.1 if sent and not here.hours else 0))

    here.clock = clock
    code = here.run(PACK=110_000)
    packs = sum(name.endswith(".tar") for name in here.google.names())
    left = here.state()["missing"] > 0
    here.hours = 168
    here.run(PACK=110_000)
    return f"{code}, {packs} pack, something left {left}; then {here.state()['missing']} missing, {here.raised()}"


def no_key(word: str = "") -> Any:
    """There are no settings, or Google refuses them; later the owner has made them."""

    def proof(here: World) -> str:
        three(here)
        here.google.refused = word
        code = here.run()
        first = f"{code}, {here.raised()}, {len(here.google.names())} files"
        here.google.refused = ""
        here.hours = 168
        with mock.patch.dict(os.environ, SETTINGS):
            here.run()
        return f"{first}; then {here.raised()}, {here.state()['missing']} missing"

    return proof


def never_deletes(here: World) -> str:
    """Files of the storage and of the folder that a run takes away."""
    three(here)
    before = set(here.store.objects)
    here.run()
    here.hours = 168
    here.run()
    asked = [name for name, _ in here.store.asked if "Delete" in name]
    return f"{len(before - set(here.store.objects))} files gone, {len(asked)} deletions asked"
