"""Proof of SRC-001: every approved source states how often its publisher has news and the longest silence we accept.

Written by the architect before the code. It uses the register only from outside, by its command, on its own folder.

    python -m ingestion.common.register --check [--root FOLDER]
    python -m ingestion.common.register --state [--root FOLDER]

What the command does (`FOLDER` is the root of a repository; without it, this one). Only entries with
`status: approved` are read, in the order of their file names. `--check` prints one line per fault and ends with 1:

    refused: PLS-001: longest_silence_days          the field is missing or its value is not allowed
    refused: PLS-001: 20 days is shorter than a month

Without a fault it prints `<number> approved entries, 0 refused` and ends with 0. `--state` prints one line per
approved entry without a fault: its id, a space and `{"releases":"monthly","silence":45}`.

`releases` is one of the words below; `longest_silence_days` is a whole number from 1. The silence may not be shorter
than the longest usual gap between two releases:

    daily 1 (a day), weekly 7 (a week), monthly 31 (a month), quarterly 92 (a quarter), half-yearly 184 (half a year),
    yearly 366 (a year), five-yearly 1827 (five years), irregular (any number from 1)
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

PROVES = ["ingestion/common/register.py"]
REPOSITORY = Path(__file__).resolve().parents[3]
MONTHLY = "id: PLS-001\nstatus: approved\nreleases: monthly\n"


def register(option: str, *entries: str) -> tuple[int, list[str]]:
    """The exit code and the printed lines of the command on a register that holds only `entries`."""
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root) / "ingestion" / "register"
        folder.mkdir(parents=True)
        for text in entries:
            name = text.split("\n", 1)[0].removeprefix("id: ").lower()
            (folder / f"{name}.yaml").write_text(text, encoding="utf-8")
        command = [sys.executable, "-m", "ingestion.common.register", option, "--root", root]
        done = subprocess.run(command, cwd=REPOSITORY, capture_output=True, text=True, timeout=60, check=False)
    return done.returncode, (done.stdout + done.stderr).splitlines()


CASES = [
    (
        "S-SRC-001-1 an approved entry without the two values is refused",
        ("--check", "id: PLS-001\nstatus: approved\n", "id: PLS-002\nstatus: parked\n"),
        (1, ["refused: PLS-001: releases", "refused: PLS-001: longest_silence_days"]),
    ),
    (
        "S-SRC-001-1 an approved entry without one value is refused",
        ("--check", MONTHLY),
        (1, ["refused: PLS-001: longest_silence_days"]),
    ),
    (
        "S-SRC-001-1 a word that is not in the list is refused",
        ("--check", "id: PLS-001\nstatus: approved\nreleases: sometimes\nlongest_silence_days: 45\n"),
        (1, ["refused: PLS-001: releases"]),
    ),
    (
        "S-SRC-001-2 both values are given to the state",
        ("--state", MONTHLY + "longest_silence_days: 45\n"),
        (0, ['PLS-001 {"releases":"monthly","silence":45}']),
    ),
    (
        "S-SRC-001-2 an entry with a fault is not given to the state",
        (
            "--state",
            "id: PLS-001\nstatus: approved\n",
            "id: PLS-002\nstatus: approved\nreleases: monthly\nlongest_silence_days: 20\n",
            "id: PLS-003\nstatus: approved\nreleases: weekly\nlongest_silence_days: 10\n",
            "id: PLS-004\nstatus: parked\nreleases: weekly\nlongest_silence_days: 10\n",
        ),
        (0, ['PLS-003 {"releases":"weekly","silence":10}']),
    ),
    (
        "S-SRC-001-2 an entry with both values passes",
        ("--check", MONTHLY + "longest_silence_days: 45\n"),
        (0, ["1 approved entries, 0 refused"]),
    ),
    (
        "S-SRC-001-3 a silence shorter than the rhythm is refused",
        ("--check", MONTHLY + "longest_silence_days: 20\n"),
        (1, ["refused: PLS-001: 20 days is shorter than a month"]),
    ),
    (
        "S-SRC-001-3 the same holds for the other rhythms, and an irregular source has no rhythm",
        (
            "--check",
            "id: PLS-001\nstatus: approved\nreleases: half-yearly\nlongest_silence_days: 183\n",
            "id: PLS-002\nstatus: approved\nreleases: yearly\nlongest_silence_days: 366\n",
            "id: PLS-003\nstatus: approved\nreleases: irregular\nlongest_silence_days: 1\n",
        ),
        (1, ["refused: PLS-001: 183 days is shorter than half a year"]),
    ),
]


def main() -> int:
    failed = 0
    for name, (option, *entries), expected in CASES:
        found = register(option, *entries)
        if found == expected:
            print(f"ok {name}")
        else:
            failed += 1
            print(f"FAILED {name}\n  expected {expected}\n  found    {found}")
    print(f"{len(CASES)} cases, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
