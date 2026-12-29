"""Scenario check of SRC-010: nfz_contracts states its speed.

Written by the architect before the change. The terms of the publisher allow 10 requests a second for one address
(docs/sources/nfz_contracts.md), so 8 stay below. It relies on the line requests_per_second at the top level of
ingestion/sources/nfz_contracts.yaml, known since OPER-038, and on nothing else in that file being changed.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import yaml

from ops.proof.cases import Cases

PROVES = ["ingestion/sources/nfz_contracts.yaml"]
ROOT = Path(__file__).resolve().parents[3]
FILE = ROOT / "ingestion/sources/nfz_contracts.yaml"


def stated() -> str:
    """The line as it stands in the file."""
    return f"requests_per_second {yaml.safe_load(FILE.read_text(encoding='utf-8')).get('requests_per_second')}"


def still_valid() -> str:
    """The check of all settings accepts the file, and the source has its activities."""
    run = importlib.import_module("run")
    config = run.load_config()
    faults = [text for text in run.config_problems(config) if text.startswith("nfz_contracts")]
    settings = config["sources"]["nfz_contracts"]
    kept = settings["source_system"] == "nfz_contracts" and "landing.extract" in settings["activities"]
    return f"{len(faults)} refusals" if kept else "other settings are gone"


def main() -> int:
    """All scenarios of SRC-010."""
    cases = Cases()
    cases.same("S-SRC-010-1", "nfz_contracts", found=stated, expected="requests_per_second 8")
    cases.same(
        "S-SRC-010-2",
        "all settings",
        found=lambda: f"{stated()}, {still_valid()}",
        expected="requests_per_second 8, 0 refusals",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
