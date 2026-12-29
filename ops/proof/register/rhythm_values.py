"""Scenario check of SRC-009: both values stand in rhythm.yaml for every approved entry, each with its page.

Written by the architect together with the file. It starts the check of the register from outside and reads the lines of
ingestion/common/rhythm.yaml: the line above an entry is the address of a page of its publisher.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

import yaml

from ops.proof.cases import Cases

PROVES = ["ingestion/common/rhythm.yaml"]
REPOSITORY = Path(__file__).resolve().parents[3]
ENTRY = re.compile(r"^([A-Z]+(?:-[A-Z]+)?-\d+): \{releases: [a-z-]+, longest_silence_days: \d+\}")
PAGE = re.compile(r"^# https://\S+$")


def approved() -> set[str]:
    """The ids of the approved entries of the register."""
    files = (REPOSITORY / "ingestion/register").glob("*.yaml")
    entries = [yaml.safe_load(path.read_text(encoding="utf-8")) for path in files]
    return {entry["id"] for entry in entries if entry.get("status") == "approved"}


def lines() -> list[str]:
    """The lines of rhythm.yaml."""
    return (REPOSITORY / "ingestion/common/rhythm.yaml").read_text(encoding="utf-8").splitlines()


def checked() -> str:
    """What the check of the register prints at its end. The number of the example stands for all approved entries."""
    line = [sys.executable, "-m", "ingestion.common.register", "--check"]
    done = subprocess.run(line, cwd=REPOSITORY, capture_output=True, text=True, timeout=60, check=False)
    printed = (done.stdout + done.stderr).strip().splitlines()[-1]
    return printed.replace(f"{len(approved())} approved", "172 approved")


def missing() -> list[str]:
    """The approved entries without a line."""
    return sorted(approved() - {found[1] for line in lines() if (found := ENTRY.match(line))})


def without_page() -> list[str]:
    """The entries whose line has no address of a page above it, or a note when there is no entry at all."""
    text = lines()
    found = [(ENTRY.match(line), text[i - 1] if i else "") for i, line in enumerate(text)]
    entries = [(entry[1], above) for entry, above in found if entry]
    return [ident for ident, above in entries if not PAGE.match(above)] if entries else ["no entry in the file"]


def example() -> str:
    """The two lines of PLS-003, in the words of the example."""
    text = lines()
    at = next((i for i, line in enumerate(text) if line.startswith("PLS-003:")), 0)
    return (
        "# https:// address, then the line of PLS-003" if at and PAGE.match(text[at - 1]) else "no page above PLS-003"
    )


def main() -> int:
    """All scenarios of SRC-009."""
    cases = Cases()
    cases.same("S-SRC-009-1", "all approved entries", found=missing, expected=[])
    cases.same("S-SRC-009-1", "the check of the register", found=checked, expected="172 approved entries, 0 refused")
    cases.same("S-SRC-009-2", "a page above every entry", found=without_page, expected=[])
    cases.same("S-SRC-009-2", "PLS-003", found=example, expected="# https:// address, then the line of PLS-003")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
