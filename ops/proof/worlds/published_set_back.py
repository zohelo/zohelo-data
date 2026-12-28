"""What the checks of PUBL-019 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import json
from pathlib import Path
from typing import Any

import jsonschema

from ops.proof.bucket import Bucket

# isort: split
from ops.proof.published.set import FOLDER, LIST, Time, listed, names, there, write

ROOT = Path(__file__).resolve().parents[3]
BEFORE = f"{FOLDER}set-before.json"
WEEK = 168.0
NEXT = "The next publishing run makes a new set. Repair the cause before it."


def two_sets(time: Time, count: int = 40) -> None:
    """Set A, seven days later set B, and one more hour."""
    write("a", count)
    time.hours = WEEK
    write("b", count)
    time.hours = WEEK + 1


def back(program: str = "warehouse.publish_parts.set_back") -> tuple[int, str]:
    """The answer of the step and what it prints."""
    printed = io.StringIO()
    with redirect_stdout(printed):
        code = importlib.import_module(program).main()
    return code, printed.getvalue()


def marks(files: Bucket, key: str) -> str:
    """Of which run the files are that a list names: "40 of a"."""
    found = [files.body("lake", FOLDER + entry["name"])[:1].decode() for entry in content(files, key)["files"]]
    return ", ".join(f"{found.count(mark)} of {mark}" for mark in sorted(set(found)))


def content(files: Bucket, key: str) -> dict[str, Any]:
    """A list as it is stored."""
    return dict(json.loads(files.body("lake", key)))


def fields(files: Bucket) -> str:
    """The times in the two lists; the list for readers follows its schema."""
    schema = json.loads((ROOT / "warehouse/published/schemas/v3/set.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(listed(files), schema)
    now, before = content(files, LIST), content(files, BEFORE)
    return f"made {now['made']}, put back {now.get('put_back')}, before made {before['made']}"


def once(program: str) -> Any:
    """The set before is put back one hour after it was replaced."""

    def proof(files: Bucket, time: Time) -> str:
        two_sets(time)
        code, text = back(program)
        said = "says what comes next" if NEXT in text else text
        return f"{code}, set {marks(files, LIST)}, before {marks(files, BEFORE)}, {said}"

    return proof


def times(files: Bucket, time: Time) -> str:
    """The times after the set before was put back."""
    two_sets(time, 3)
    back()
    return fields(files)


def twice(files: Bucket, time: Time) -> str:
    """The step is taken two times, the second one so late that only "put_back" makes it possible."""
    two_sets(time)
    first = back()[0]
    time.hours = WEEK + 24.5
    second = back()[0]
    return f"{first} {second}, set {marks(files, LIST)}, before {marks(files, BEFORE)}"


def refused(hours: float = 1, take: str = "", cut: str = "", runs: int = 2) -> Any:
    """The answer of the step when it may not be taken, and whether both lists stay as they were."""

    def proof(files: Bucket, time: Time) -> str:
        write("a")
        if runs == 2:
            time.hours = WEEK
            write("b")
        before = content(files, BEFORE)["files"] if runs == 2 else []
        named = {entry["file"]: FOLDER + entry["name"] for entry in before}
        if take:
            del files._files["lake", named[take]]
        if cut:
            files.put("lake", named[cut], b"a")
        time.hours += hours
        lists = [files.body("lake", key) for key in files.keys("lake") if "/set" in key]
        code, text = back()
        same = lists == [files.body("lake", key) for key in files.keys("lake") if "/set" in key]
        gone = [named[part].removeprefix(FOLDER) for part in (take, cut) if part]
        for number, name in enumerate(gone):
            text = text.replace(name, f"file {number + 1}")
        return f"{code}, {text.strip()}, {'nothing changed' if same else 'a list changed'}"

    return proof


def first_run(files: Bucket, _: Time) -> str:
    """What the first run of all leaves."""
    ended = write("a", 3)
    return f"{ended}, {', '.join(key.removeprefix(FOLDER) for key in files.keys('lake') if '/set' in key)}"


def copied(files: Bucket, time: Time) -> str:
    """The copy is the list that was in use, byte for byte."""
    write("a", 3)
    old = files.body("lake", LIST)
    time.hours = 1
    write("b", 3)
    named = [entry["file"] for entry in listed(files)["files"]]
    return f"{'the same' if files.body('lake', BEFORE) == old else 'another content'}, {len(named)} files named"


def kept(files: Bucket, time: Time) -> str:
    """After the set was put back: files of both sets 30 hours later, and those of B after a new run."""
    two_sets(time, 3)
    new = names(files)
    back()
    time.hours += 30
    early = there(files, new)
    write("c", 3)
    old = [entry["name"] for entry in content(files, BEFORE)["files"]]
    return f"B {early}, after a new run A {there(files, old)}, B {there(files, new)}"
