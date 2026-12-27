"""Scenario check of STORE-004: leftovers are cleaned every week, carefully.

Written by the architect before the code. ops/cost/approval.py holds

    code(names) -> str              four signs (A to Z, 0 to 9) for exactly these names, in any order
    refused(names, approved) -> str "" when `approved` is the code of these names, else "not deleted: the list is not
    the
                                    approved one"; for an empty `approved` "not deleted: no approval"

Both programs get the argument --approve <code>. With --delete (ops/orphan_files.py) or --apply
(ops/expire_snapshots.py)
and without the right code they delete nothing, print why and end with 0. Without the right code they always print what
the list holds, as a line of its own:

    ops/orphan_files.py       report: 120 files, 4.2 GB, code to approve A1B2       names: the names of the files
    ops/expire_snapshots.py   report: 3 old versions, code to approve A1B2          names: "<layer>.<table> <number>"

The weekly start in the workflow stays as it is (--delete, --apply): it now only reports. When the files to delete are
more than --max-share of a layer, ops/orphan_files.py prints "stopped: more than half of 03_silver" (for another share
"stopped: more than 60 percent of 03_silver"), also with the right code, deletes nothing and ends with an error as
today. What the programs do else, for example while a stored copy is open, stays; so do the names of ops/orphan_files.py
(catalog, referenced_files, open_copies) and of ops/expire_snapshots.py (catalog).
"""

from __future__ import annotations

import contextlib
import importlib
import io
import re
import tempfile
import time
from types import SimpleNamespace
from typing import Any
from unittest import mock

from pyiceberg.exceptions import NoSuchNamespaceError

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases

PROVES = ["ops/orphan_files.py", "ops/expire_snapshots.py", "ops/cost/approval.py"]
FOLDER = "03_silver/x/data"
LIVE = f"{FOLDER}/live.parquet"
SIGNS = re.compile(r"(code to approve )[A-Z0-9]{4}\b")


def printed_by(work: Any, *arguments: str) -> tuple[str, str]:
    """What a program printed, and how it ended."""
    printed = io.StringIO()
    folder = tempfile.TemporaryDirectory()
    settings = mock.patch.dict("os.environ", {"OPS_OUTPUT_DIR": folder.name})
    with contextlib.redirect_stdout(printed), folder, settings:
        try:
            ended = str(work(list(arguments)))
        except RuntimeError:
            ended = "an error"
    return printed.getvalue(), ended


def said(printed: str) -> str:
    """The lines for a person, with A1B2 for the code."""
    lines = [line for line in printed.splitlines() if re.match(r"(report|not deleted|stopped): ", line)]
    return SIGNS.sub(r"\1A1B2", "; ".join(lines))


def the_code(printed: str) -> str:
    """The code that a report names."""
    found = re.search(r"code to approve ([A-Z0-9]{4})\b", printed)
    return found[1] if found else "none"


class Files:
    """The clean-up of files without a table, with a storage that holds `count` of them and one live file."""

    def __init__(
        self, files: Bucket, count: int = 120, live: float = 10, hours: float = 72, size: float = 0.035
    ) -> None:
        self.files = files
        files.put("lake", LIVE, size=int(live * 1e9), days=30)
        for number in range(count):
            self.add(f"{number:03d}", hours, size)

    def add(self, name: str, hours: float = 72, size: float = 0.035) -> None:
        """One more file without a table."""
        self.files.put("lake", f"{FOLDER}/{name}.parquet", days=hours / 24, size=int(size * 1e9))

    def run(self, *arguments: str) -> tuple[str, str]:
        """One run."""
        from ops import orphan_files

        with (
            mock.patch.object(orphan_files, "catalog", mock.Mock()),
            mock.patch.object(orphan_files, "referenced_files", lambda *_: ({LIVE}, {FOLDER: "silver.x"}, [])),
        ):
            return printed_by(orphan_files.main, *arguments)

    def after(self, *arguments: str) -> str:
        """What one run says, how it ends, and how many files are left."""
        printed, ended = self.run(*arguments)
        return f"{said(printed)} | {ended}, {len(self.files.keys('lake'))} files left"


def files_run(*arguments: str, approve: bool = False, change: str = "", **more: Any) -> Any:
    """One run in a new storage; with the code of a run before it, after which one more file was found."""

    def play() -> str:
        with bucket() as store:
            files = Files(store, **more)
            given = list(arguments)
            if approve:
                given += ["--approve", the_code(files.run()[0])]
            if change:
                files.add(change)
            return files.after(*given)

    return play


class Versions:
    """A catalogue of one table in Silver with a present version and old ones."""

    def __init__(self, old: int) -> None:
        now = int(time.time() * 1000)
        self.held = [SimpleNamespace(snapshot_id=n, timestamp_ms=now - 7_200_000) for n in range(1, old + 1)]
        self.held.append(SimpleNamespace(snapshot_id=99, timestamp_ms=now - 7_200_000))

    def list_tables(self, layer: Any) -> list[tuple[str, str]]:
        """Only Silver has a table."""
        if layer != "silver":
            raise NoSuchNamespaceError(layer)
        return [("silver", "x")]

    def load_table(self, _: Any) -> Any:
        """The table, with the part of pyiceberg that takes versions away."""

        def by_ids(ids: list[int]) -> Any:
            def commit() -> None:
                self.held = [version for version in self.held if version.snapshot_id not in ids]

            return SimpleNamespace(commit=commit)

        about = SimpleNamespace(refs={}, current_snapshot_id=99, snapshots=list(self.held))
        expire = lambda: SimpleNamespace(by_ids=by_ids)  # noqa: E731
        return SimpleNamespace(metadata=about, maintenance=SimpleNamespace(expire_snapshots=expire))


def versions_run(*arguments: str, approve: str = "") -> Any:
    """The clean-up of three old versions; approve: "right" or a code."""

    def play() -> str:
        from ops import expire_snapshots

        tables = Versions(3)
        with bucket(), mock.patch.object(expire_snapshots, "catalog", lambda: tables):
            given = list(arguments)
            if approve:
                right = the_code(printed_by(expire_snapshots.main)[0])
                given += ["--approve", right if approve == "right" else approve]
            printed, ended = printed_by(expire_snapshots.main, *given)
        return f"{said(printed)} | {ended}, {len(tables.held)} versions left"

    return play


def codes() -> str:
    """The code depends on the names and not on their order."""
    code = importlib.import_module("ops.cost.approval").code
    names = [f"{FOLDER}/{number}.parquet" for number in range(300)]
    each = {code(names[:length]) for length in range(1, 301)}
    good = all(re.fullmatch("[A-Z0-9]{4}", found) for found in each)
    return f"{code(names) == code(names[::-1])}, {good}, {len(each) > 290}, {code(['a', 'b']) != code(['ab'])}"


def main() -> int:
    """All scenarios of STORE-004."""
    cases = Cases()
    one = "S-STORE-004-1"
    nothing = "not deleted: no approval; report: 0 files, 0.0 GB, code to approve A1B2 | 0, 2 files left"
    cases.same(
        one,
        "47 h => kept",
        found=files_run("--delete", count=1, hours=47),
        expected=nothing,
    )
    gone = " | 0, 1 files left"
    cases.same(one, "49 h", found=files_run("--delete", count=1, hours=49, approve=True), expected=gone)

    two = "S-STORE-004-2"
    report = "report: 120 files, 4.2 GB, code to approve A1B2"
    cases.same(two, "120 files, 4.2 GB", found=files_run(), expected=f"{report} | 0, 121 files left")
    weekly = f"not deleted: no approval; {report} | 0, 121 files left"
    cases.same(two, "the weekly start", found=files_run("--delete", "--min-age-hours", "48"), expected=weekly)
    old = "report: 3 old versions, code to approve A1B2"
    cases.same(two, "3 old versions", found=versions_run(), expected=f"{old} | 0, 4 versions left")
    start = f"not deleted: no approval; {old} | 0, 4 versions left"
    cases.same(two, "their weekly start", found=versions_run("--apply"), expected=start)

    three = "S-STORE-004-3"
    cases.same(three, "the approved list", found=files_run("--delete", approve=True), expected=gone)
    longer = "report: 121 files, 4.2 GB, code to approve A1B2 | 0, 122 files left"
    changed = f"not deleted: the list is not the approved one; {longer}"
    cases.same(three, "list changed", found=files_run("--delete", approve=True, change="new"), expected=changed)
    cases.same(three, "a code without --delete", found=files_run(approve=True), expected=" | 0, 121 files left")
    right = " | 0, 1 versions left"
    cases.same(three, "the approved versions", found=versions_run("--apply", approve="right"), expected=right)
    wrong = f"not deleted: the list is not the approved one; {old} | 0, 4 versions left"
    cases.same(three, "a wrong code", found=versions_run("--apply", approve="0000"), expected=wrong)
    cases.same(three, "the code", found=codes, expected="True, True, True, True")

    four = "S-STORE-004-4"
    most = "stopped: more than half of 03_silver | an error, 2 files left"
    share = {"count": 1, "live": 0.49, "size": 0.51}
    cases.same(four, "51 percent", found=files_run("--delete", approve=True, **share), expected=most)
    less = {"count": 1, "live": 0.51, "size": 0.49}
    cases.same(four, "49 percent", found=files_run("--delete", approve=True, **less), expected=gone)
    other = {"count": 1, "live": 0.39, "size": 0.61}
    text = "stopped: more than 60 percent of 03_silver | an error, 2 files left"
    named = files_run("--delete", "--max-share", "0.6", approve=True, **other)
    cases.same(four, "61 percent of 60", found=named, expected=text)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
