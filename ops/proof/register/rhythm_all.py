"""Scenario check of SRC-002: a script proposes how often a publisher has news and the longest silence we accept.

Written by the architect before the code. It starts the command from outside and asks two functions.

    python -m ingestion.common.rhythm --propose [--dates FILE] [--root FOLDER]

`--root` is the root of a repository, as in ingestion/common/register.py. `--dates` names a JSON file, the number of an
entry to the days of its original files: {"PLS-001": ["2026-01-01", "2026-01-30"]}. The days may stand in any order and
twice. An entry that is not in the file has 0 dates. Without `--dates` they are the days of "ingested" of all files that
landing_objects gives for the "source_system" of the entry. Printed is one line per approved entry, in the order of the
register, and the exit code is 0. A middle gap longer than five years is "irregular".

    ingestion/common/rhythm.yaml     one line per entry, "PLS-001: {releases: monthly, longest_silence_days: 45}"; a
                                     folder without this file counts like one without a line
    register.entries(root)           an entry without the two values gets those of its line; its own values stay
    rhythm.check_pull_request(root)  "PLS-004: releases" and "PLS-004: longest_silence_days", as rhythm.check() finds
                                     them, in the order of the register

register.py imports rhythm.py already; `from ingestion.common import register` in rhythm.py works all the same.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
from datetime import date, timedelta
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases

PROVES = ["ingestion/common/rhythm.py", "ingestion/common/register.py", "ingestion/common/rhythm.yaml"]
REPOSITORY = Path(__file__).resolve().parents[3]
LINE = "PLS-001: {releases: monthly, longest_silence_days: 45}"


def entry(number: int, status: str = "approved", more: str = "") -> str:
    """The text of one entry of the register."""
    return f"id: PLS-{number:03d}\nstatus: {status}\n{more}"


def with_register(entries: list[str], lines: str | None, work: Callable[[Path], Any]) -> Any:
    """What `work` gives in a repository that holds only these entries and these lines of rhythm.yaml."""
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        (root / "ingestion" / "register").mkdir(parents=True)
        (root / "ingestion" / "common").mkdir()
        for text in entries:
            ident = yaml.safe_load(text)["id"].lower()
            (root / "ingestion" / "register" / f"{ident}.yaml").write_text(text, encoding="utf-8")
        if lines is not None:
            (root / "ingestion" / "common" / "rhythm.yaml").write_text(lines, encoding="utf-8")
        return work(root)


def command(root: Path, module: str, *options: str) -> str:
    """What a command prints, with its exit code when that is not 0."""
    line = [sys.executable, "-m", f"ingestion.common.{module}", *options, "--root", str(root)]
    done = subprocess.run(line, cwd=REPOSITORY, capture_output=True, text=True, timeout=60, check=False)
    printed = "\n".join((done.stdout + done.stderr).strip().splitlines()[-4:])
    return f"{printed} (ended with {done.returncode})" if done.returncode else printed


def days(*gaps: int) -> list[str]:
    """Days with these gaps between them, the newest first and one of them twice."""
    found = [date(2026, 1, 5)]
    for gap in gaps:
        found.append(found[-1] + timedelta(days=gap))
    return [day.isoformat() for day in [*reversed(found), found[0]]]


def proposed(dates: dict[str, list[str]], *entries: str) -> str:
    """The lines the script prints for these dates."""

    def work(root: Path) -> str:
        file = root / "dates.json"
        file.write_text(json.dumps(dates), encoding="utf-8")
        return command(root, "rhythm", "--propose", "--dates", str(file))

    return str(with_register(list(entries), None, work))


def from_storage() -> str:
    """The script without a file of dates: a source with three files, two of them already old."""
    from ops.proof.files import Files

    def work(root: Path) -> str:
        from ingestion.common import rhythm

        printed = io.StringIO()
        with Files() as files, contextlib.redirect_stdout(printed):
            for number, day in enumerate(("20260105", "20260112", "20260119")):
                stamp = f"{day}T100000Z"
                files.land("proof_rhythm", "list", f"file {number}".encode(), version=stamp, ingested=stamp)
            with mock.patch.object(sys, "argv", ["rhythm", "--propose", "--root", str(root)]):
                rhythm.main()
        return printed.getvalue().strip()

    return str(with_register([entry(1, more="source_system: proof_rhythm\n")], None, work))


def faults(lines: str | None, *entries: str) -> str:
    """The faults of check_pull_request, joined."""

    def work(root: Path) -> str:
        from ingestion.common import rhythm

        found = rhythm.check_pull_request(root)
        return "; ".join(found) or "0 faults"

    return str(with_register(list(entries), lines, work))


def own_file() -> str:
    """The file of the repository: a comment about its form at the top, and no line yet or lines without a fault."""
    text = (REPOSITORY / "ingestion" / "common" / "rhythm.yaml").read_text(encoding="utf-8")
    from ingestion.common import rhythm

    start = "comment first" if text.startswith("#") else "no comment first"
    return f"{start}, {len(rhythm.check_pull_request(REPOSITORY))} faults"


def main() -> int:
    """All scenarios of SRC-002."""
    cases = Cases()
    one = entry(1)
    cases.same(
        "S-SRC-002-1",
        "PLS-001, gaps 29, 31, 30, 32",
        found=lambda: proposed({"PLS-001": days(29, 31, 30, 32)}, one),
        expected="PLS-001: {releases: monthly, longest_silence_days: 45}",
    )
    for gaps, line in (
        ((32, 32, 32), "{releases: quarterly, longest_silence_days: 92}"),
        ((92, 91, 92), "{releases: quarterly, longest_silence_days: 135}"),
        ((20, 20), "{releases: monthly, longest_silence_days: 31}"),
        ((7, 7, 7, 7), "{releases: weekly, longest_silence_days: 10}"),
        ((365, 366), "{releases: yearly, longest_silence_days: 545}"),
        ((1900, 1900), "{releases: irregular, longest_silence_days: 2850}"),
    ):
        cases.same(
            "S-SRC-002-1",
            f"gaps {', '.join(map(str, gaps))}",
            found=lambda gaps=gaps: proposed({"PLS-001": days(*gaps)}, one),
            expected=f"PLS-001: {line}",
        )
    cases.same(
        "S-SRC-002-1",
        "the dates come from the storage",
        found=from_storage,
        expected="PLS-001: {releases: weekly, longest_silence_days: 10}",
    )
    cases.same(
        "S-SRC-002-2",
        "PLS-002, gaps 1, 1, 1, 1, 3",
        found=lambda: proposed({"PLS-002": days(1, 1, 1, 1, 3)}, entry(2)),
        expected="PLS-002: {releases: daily, longest_silence_days: 3}",
    )
    cases.same(
        "S-SRC-002-2",
        "one gap of 100 days between months",
        found=lambda: proposed({"PLS-002": days(30, 100, 30)}, entry(2)),
        expected="PLS-002: {releases: monthly, longest_silence_days: 100}",
    )
    cases.same(
        "S-SRC-002-3",
        "PLS-003, 1 date, updates: Once a year in June.",
        found=lambda: proposed({"PLS-003": ["2026-06-01"]}, entry(3, more="updates: Once a year in June.\n")),
        expected="# PLS-003: not measured, 1 date. Once a year in June.",
    )
    cases.same(
        "S-SRC-002-3",
        "2 dates, none, a parked entry and one that is measured",
        found=lambda: proposed(
            {"PLS-001": days(7), "PLS-004": days(7, 7), "PLS-005": days(7, 7)},
            entry(1, more="updates: Weekly.\n"),
            entry(3, more="updates: Never.\n"),
            entry(4),
            entry(5, "parked"),
        ).splitlines(),
        expected=[
            "# PLS-001: not measured, 2 dates. Weekly.",
            "# PLS-003: not measured, 0 dates. Never.",
            "PLS-004: {releases: weekly, longest_silence_days: 10}",
        ],
    )
    cases.same(
        "S-SRC-002-4",
        LINE,
        found=lambda: with_register([one], f"# form\n{LINE}\n", lambda root: command(root, "register", "--state")),
        expected='PLS-001 {"releases":"monthly","silence":45}',
    )
    own = entry(1, more="releases: weekly\nlongest_silence_days: 10\n")
    cases.same(
        "S-SRC-002-4",
        "the values of the entry itself stay, a line of another entry changes nothing",
        found=lambda: with_register([own, entry(2)], f"{LINE}\n", lambda root: command(root, "register", "--state")),
        expected='PLS-001 {"releases":"weekly","silence":10}',
    )
    cases.same("S-SRC-002-5", "0 lines", found=lambda: faults("# form\n", one, entry(4)), expected="0 faults")
    cases.same("S-SRC-002-5", "no file", found=lambda: faults(None, one, entry(4)), expected="0 faults")
    cases.same(
        "S-SRC-002-5",
        "rhythm.yaml without PLS-004",
        found=lambda: faults(f"{LINE}\n", one, entry(4), entry(5, "parked")),
        expected="PLS-004: releases; PLS-004: longest_silence_days",
    )
    cases.same(
        "S-SRC-002-5",
        "a line with too short a silence",
        found=lambda: faults("PLS-001: {releases: monthly, longest_silence_days: 20}\n", one),
        expected="PLS-001: 20 days is shorter than a month",
    )
    cases.same("S-SRC-002-5", "our own file", found=own_file, expected="comment first, 0 faults")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
