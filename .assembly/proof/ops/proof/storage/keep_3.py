"""Scenario check of STORE-015: how long each layer is kept, and what a rule would free.

Written by the architect before the code. ops/cost/keep.py holds the agreed names rule, yes, frees and main;
ops/cost/keep.yaml comes finished from the architect. The versions of the originals of a
source come from landing_objects and archived of ingestion/common/r2.py: each entry of "snapshot_paths" is one version
("version", then "ingested") of an item ("area" and "entity"). "keep the last 12" keeps the 12 newest versions of each
item; a file with the same content as a kept version stays, one that no receipt names stays too.

main() takes every source of sources() (ingestion/common/r2.py) and prints one line for each that has originals:
    without a yes   "nbp: keep the last 12 => 28 versions, 1.4 GB, no yes"                nothing is deleted
    with a yes      "nbp: keep the last 12 => 28 versions, 1.4 GB, 27 deleted"
The number of the yes ("keep_last") counts, without one report_keep_last of keep.yaml. Files younger than young_days are
in the first number and stay ("LastModified" of the file in the Archive); so do receipts, for which nothing is asked. It
deletes with delete of ops/cost/lock.py (agreed; a stand-in here) and ends with 0; when that answers a text, the text is
printed too. ops/cost/steps.yaml starts main as storage.keep with "when: weekly".
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases
from ops.proof.parts import alerts
from ops.proof.stand_in import stand_in

PROVES = ["ops/cost/keep.py", "ops/cost/keep.yaml", "ops/cost/steps.yaml"]
SOURCE = "world_bank_wdi"
YES = {"yes_on": "2026-12-27", "keep_last": 12}
FIRST = "meta/first_published_value/data/00001.parquet"
KINDS = ["receipts", "first values", "decisions", "comparisons"]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.cost.keep")


def version(files: Bucket, number: int, days: float, *, item: str = "wdi", body: str = "") -> str:
    """One version of an original of 50 MB, in the Archive, with its receipt; gives the name of the file."""
    when = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y%m%dT%H%M%SZ")
    stem = f"01_landing/{SOURCE}/snapshot/data/{item}/{when}__{when}"
    digest = sha256((body or f"{item} {number}").encode()).hexdigest()
    about = {"sha256": digest, "size_bytes": 50_000_000, "object": {"key": f"{stem}.zip"}}
    files.put("landing", f"{stem}.receipt.json", json.dumps(about).encode(), days=days)
    key = f"05_archive/{SOURCE}/raw/{digest}.bin"
    files.put("landing", key, size=50_000_000, days=days)
    return key


REFUSED: list[str] = []


def delete(client: Bucket, place: str, keys: list[str]) -> list[str]:
    """Stands in for ops/cost/lock.py; REFUSED holds the texts of a storage that keeps the files."""
    if REFUSED:
        return list(REFUSED)
    for key in keys:
        client.delete_object(place, key)
    return []


def cleaned(files: Bucket, yes: dict[str, Any]) -> list[str]:
    """The weekly step: what it says about the source, and how it ends."""
    printed = io.StringIO()
    with mock.patch.object(program(), "yes", lambda *_: yes), contextlib.redirect_stdout(printed):
        ended = program().main()
    lines = [line for line in printed.getvalue().splitlines() if line.startswith((SOURCE, "a text"))]
    return [*lines, *([f"ended with {ended}"] if ended else [])]


def weekly(yes: dict[str, Any], count: int = 40, every: float = 7) -> str:
    """The step for a source with a version every week; the 14th is 91 days old."""
    with bucket() as files:
        keys = [version(files, number, number * every + 0.1) for number in range(count)]
        files.put("landing", FIRST, days=900)
        said = cleaned(files, yes)
        left = files.keys("landing")
    receipts = sum(1 for key in left if key.endswith(".receipt.json"))
    stay = [number for number, key in enumerate(keys) if key in left]
    good = stay == list(range(len(stay))) and receipts == count and FIRST in left
    return f"{'; '.join(said)} | {count - len(stay)} deleted" + ("" if good else f", left {stay}, {receipts} receipts")


def shared() -> str:
    """Files that must stay although an older version names them, two items, and a file without a receipt."""
    with bucket() as files:
        first = version(files, 0, 100, body="same")
        old = [version(files, number, 200 + number) for number in range(1, 5)]
        again = version(files, 9, 300, body="same")
        files.put("landing", again, size=50_000_000, days=300)
        other = version(files, 1, 400, item="other")
        alone = f"05_archive/{SOURCE}/raw/{'a' * 64}.bin"
        files.put("landing", alone, days=900)
        said = cleaned(files, {SOURCE: {**YES, "keep_last": 1}})
        left = set(files.keys("landing"))
    if any(key in left for key in old) or not {first, other, alone} <= left:
        return f"{said}, left {[key[-12:] for key in left if key.startswith('05_')]}"
    return "; ".join(said).partition("=> ")[2]


def refusal() -> list[str]:
    """The storage keeps a file."""
    with bucket() as files:
        for number in range(2):
            version(files, number, 100 + number)
        REFUSED.append("a text")
        said = cleaned(files, {SOURCE: {**YES, "keep_last": 1}})
        REFUSED.clear()
    return said


def scenarios(cases: Cases) -> None:
    """All scenarios of STORE-015."""
    line = f"{SOURCE}: keep the last 12 => 28 versions, 1.4 GB"

    lambda: weekly({"nbp": YES})

    three = "S-STORE-015-3"
    text = f"{line}, 27 deleted | 27 deleted"
    cases.same(three, "40 versions => at most 28 deleted", found=lambda: weekly({SOURCE: YES}), expected=text)
    old = lambda: weekly({SOURCE: YES}, every=100)  # noqa: E731
    cases.same(three, "all of them old", found=old, expected=f"{line}, 28 deleted | 28 deleted")
    cases.same(three, "what a kept version needs", found=shared, expected="4 versions, 0.2 GB, 4 deleted")
    stays = [f"{SOURCE}: keep the last 1 => 1 versions, 0.1 GB, 0 deleted", "a text"]
    cases.same(three, "the storage refuses", found=refusal, expected=stays)

    four = "S-STORE-015-4"
    cases.same(four, "for good => 4 kinds", found=lambda: list(program().rule()["for_good"]), expected=KINDS)
    layers = ["01_landing", "02_bronze", "03_silver", "04_gold", "05_archive"]
    cases.same(four, "every layer has a rule", found=lambda: sorted(program().rule()["layers"]), expected=layers)


def main() -> int:
    """Runs them; no alert goes out."""
    cases = Cases()
    with alerts(), stand_in("ops.cost.lock", delete=delete):
        scenarios(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
