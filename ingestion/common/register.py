"""The source register: one file per entry, ``ingestion/register/<id lower>.yaml`` (docs/sources.md, D42).

Each file is one entry (a mapping with ``id``, ``status``, ``family``, ``licence`` and the other research fields);
its name is the entry's id in lower case (``PLS-001`` -> ``pls-001.yaml``). Two pull requests that review or
build different sources therefore never edit the same register file. Readers take the entries from ``entries()``,
in file-name order. Reads files only.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
from typing import Any

import yaml

from ingestion.common import rhythm

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path("ingestion") / "register"  # relative to the repository root


def path(ident: str, root: Path = ROOT) -> Path:
    """The file of register entry `ident` (it need not exist yet)."""
    return root / FOLDER / f"{ident.lower()}.yaml"


def files(root: Path = ROOT) -> list[Path]:
    """The register files, in file-name order."""
    return sorted((root / FOLDER).glob("*.yaml"))


def entries(root: Path = ROOT) -> list[dict]:
    """Every register entry, in file-name order; a missing rhythm value comes from its line in rhythm.yaml."""
    known = rhythm.lines(root)
    return [with_line(yaml.safe_load(file.read_text(encoding="utf-8")), known) for file in files(root)]


def with_line(entry: dict, known: dict[str, dict[str, Any]]) -> dict:
    """The entry with the releases and longest_silence_days of its line, where the entry has none of its own."""
    line = known.get(str(entry.get("id")), {})
    for key in ("releases", "longest_silence_days"):
        if key not in entry and key in line:
            entry[key] = line[key]
    return entry


def states(all_entries: list[dict]) -> list[dict[str, str]]:
    """The approved entries that wait for something other than our work, with their state and reason."""
    out = []
    for entry in all_entries:
        if str(entry.get("status")) == "approved" and "waits_for" in entry and "since" in entry:
            out.append(waiting(entry))
    return out


def waiting(entry: dict[str, Any]) -> dict[str, str]:
    """The state of an entry that waits for `waits_for` since its day."""
    since = date.fromisoformat(str(entry["since"]))
    what = str(entry["waits_for"])
    return {
        "source": str(entry.get("source_system", "")),
        "state": "waiting",
        "for": what,
        "since": since.isoformat(),
        "reason": f"waits for {what} since {since.day} {since:%b %Y}",
    }


def wait_errors(entry: dict[str, Any]) -> list[str]:
    """The refusals of an entry that waits for something but gives no day."""
    return ["since"] if "waits_for" in entry and "since" not in entry else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="check approved entries")
    group.add_argument("--state", action="store_true", help="print state of approved entries")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    args = parser.parse_args(argv)
    root: Path = args.root
    all_entries = entries(root)
    if args.check:
        refused = 0
        approved_count = 0
        for entry in all_entries:
            if str(entry.get("status")) != "approved":
                continue
            approved_count += 1
            ident = str(entry.get("id", ""))
            errors = wait_errors(entry) + rhythm.check(entry)
            for error in errors:
                refused += 1
                print(f"refused: {ident}: {error}")
        if refused > 0:
            return 1
        print(f"{approved_count} approved entries, 0 refused")
        return 0
    if args.state:
        for entry in all_entries:
            if str(entry.get("status")) != "approved":
                continue
            ident = str(entry.get("id", ""))
            if rhythm.check(entry):
                continue
            state_dict = rhythm.state(entry)
            print(f"{ident} {json_state(state_dict)}")
        return 0
    return 0


def json_state(data: dict) -> str:
    return json.dumps(data, separators=(",", ":"))


if __name__ == "__main__":
    raise SystemExit(main())
