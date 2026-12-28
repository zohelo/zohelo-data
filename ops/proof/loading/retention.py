"""Scenario check of LOAD-009: the older clean-up of original files waits for a yes of the owner.

Written by the architect before the code. It starts main(["--source", ...]) of ingestion/common/retention.py on a
temporary object store. What it relies on:

    YES_FILE              the name in retention.py that holds the path of ingestion/common/retention_yes.yaml; the check
                          puts a file of its own there. Format as in .assembly/agreed: <source>: {yes_on, keep_last}.
                          The file of the repository has no source yet
    without a yes         prints "0 deleted, a yes of the owner is missing" and ends with 0; the summary is printed as
                          today, with "deleted_objects": 0
    a yes                 is a line with a day in yes_on and a number of 1 or more in keep_last. Anything else, also a
                          missing or unreadable file, is no yes
    with a yes            prints "<n> files deleted, 0 receipts"; the settings of the source still count: "prune" must
                          say "delete", and never fewer versions stay than keep_last or keep_latest say
    a receipt             is never deleted, neither one in 01_landing nor one of an older layout in 05_archive
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.files import Files

PROVES = ["ingestion/common/retention.py", "ingestion/common/retention_yes.yaml"]
WORLD = "world_bank_wdi"
YES = "{yes_on: '2026-12-27', keep_last: 1}"


def versions(files: Files, source: str, number: int) -> None:
    """Old versions of one file: the bytes in the Archive, the receipts in Landing; one receipt of an older layout."""
    for n in range(1, number + 1):
        body = f"version {n}".encode()
        digest, moment = sha256(body).hexdigest(), f"2024010{n}T000000Z"
        files.put(f"05_archive/{source}/raw/{digest}.bin", body)
        name = f"01_landing/{source}/snapshot/data/table/{moment}__{moment}"
        receipt = {
            "sha256": digest,
            "size_bytes": len(body),
            "entity": "table",
            "version_token": moment,
            "ingested_at": moment,
            "object": {"key": f"{name}.bin"},
        }
        files.put(f"{name}.receipt.json", json.dumps(receipt).encode())
        if n == 1:
            files.put(f"05_archive/{source}/landing_receipts_old/table/{moment}.json", json.dumps(receipt).encode())


def clean(yes: str | None, source: str = "x", number: int = 3, **policy: Any) -> str:
    """What the clean-up says, checked against what is left in the store."""
    from ingestion.common import retention

    settings = {"retention": {"keep_latest": 1, "keep_days": 1}, "prune": "delete", **policy}
    printed = io.StringIO()
    with Files() as files, tempfile.TemporaryDirectory() as folder:
        versions(files, source, number)
        before, path = files.keys(), Path(folder) / "yes.yaml"
        if yes is not None:
            path.write_text(yes, encoding="utf-8")
        with (
            mock.patch.object(retention, "YES_FILE", path, create=True),
            mock.patch.object(retention, "sources", lambda: {source: {"archive_policy": settings}}),
            mock.patch.object(retention, "bronze_hashes", lambda _: set()),
            contextlib.redirect_stdout(printed),
        ):
            code = retention.main(["--source", source])
        gone = set(before) - set(files.keys())
    receipts = [key for key in gone if key.endswith(".json")]
    if code:
        return f"ended with {code}"
    if receipts:
        return f"{len(receipts)} receipts deleted"
    newest = sha256(f"version {number}".encode()).hexdigest()
    if any(newest in key for key in gone):
        return "the newest version is deleted"
    text = printed.getvalue()
    if not gone:
        said = "0 deleted, a yes of the owner is missing" in text
        return "0 deleted" if said else "nothing deleted, no word about a yes"
    words = f"{len(gone)} files deleted, 0 receipts"
    return words if words in text else f"{words}, but it printed {text[-300:]}"


def own_file() -> str:
    """The file of the repository: readable, and no source has a yes."""
    import yaml

    from ingestion.common import retention

    path = Path(retention.YES_FILE)
    found = yaml.safe_load(path.read_text(encoding="utf-8"))
    return f"{path.parent.name}/{path.name}: {len(found)} sources"


def main() -> int:
    """All scenarios of LOAD-009."""
    cases = Cases()
    cases.same("S-LOAD-009-1", "world_bank_wdi", found=lambda: clean("{}", WORLD), expected="0 deleted")
    for words, yes in {
        "a yes for another source": f"y: {YES}",
        "a line without a day": "x: {keep_last: 1}",
        "a line without a number": "x: {yes_on: '2026-12-27'}",
        "keep nothing": "x: {yes_on: '2026-12-27', keep_last: 0}",
        "an empty file": "",
        "an unreadable file": "x: {yes_on",
        "no file": None,
    }.items():
        cases.same("S-LOAD-009-1", words, found=lambda yes=yes: clean(yes), expected="0 deleted")
    cases.same(
        "S-LOAD-009-1", "the file of the repository", found=own_file, expected="common/retention_yes.yaml: 0 sources"
    )
    two = "2 files deleted, 0 receipts"
    cases.same("S-LOAD-009-2", "3 versions", found=lambda: clean(f"x: {YES}"), expected=two)
    cases.same(
        "S-LOAD-009-2",
        "the yes keeps two",
        found=lambda: clean("x: {yes_on: 2026-12-27, keep_last: 2}", number=4),
        expected=two,
    )
    cases.same(
        "S-LOAD-009-2",
        "the settings keep two",
        found=lambda: clean(f"x: {YES}", number=4, retention={"keep_latest": 2, "keep_days": 1}),
        expected=two,
    )
    cases.same(
        "S-LOAD-009-2",
        "the settings only report",
        found=lambda: clean(f"x: {YES}", prune="report"),
        expected="nothing deleted, no word about a yes",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
