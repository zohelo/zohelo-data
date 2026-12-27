"""Scenario check of SRC-011: the settings of the Sejm source name the table with the names of the members.

Written by the architect before the change. bronze.sejm_members comes with LOAD-008; a table that is named here and does
not exist yet stops nothing. What it relies on:

    the limits of rows   the clean table and the old Gold table hold terms 9 and 10 since CLEAN-009: 475 and 499 members
                         on 27 Dec 2026, 974 together; the limit is half as much again, 1,470, for both
    the page             docs/sources/sejm.md names the table and the two files, and no longer says that no names land
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases

PROVES = ["ingestion/sources/sejm.yaml", "docs/sources/sejm.md"]
ROOT = Path(__file__).resolve().parents[3]


def settings() -> dict[str, Any]:
    """The settings of the source; the check of all settings must accept them."""
    run = importlib.import_module("run")
    config = run.load_config()
    faults = [text for text in run.config_problems(config) if text.startswith("sejm:")]
    return {**config["sources"]["sejm"], "faults": faults}


def tables() -> str:
    """The new table beside those of today."""
    found = settings()
    new = [name for name in found["bronze"] if name == "bronze.sejm_members"]
    kept = {"bronze.sejm_mps", "bronze.sejm_votings", "bronze.sejm_rejected_files"} <= set(found["bronze"])
    return f"{len(new)} new table" if kept and not found["faults"] else f"{found['bronze']}, {found['faults']}"


def limits() -> str:
    """The limits of rows of the two tables that grow."""
    found = settings()["full_rebuild"]
    return " and ".join(str(found[name]["rows"]) for name in ("sejm_mps", "parliament_sejm_mps"))


def page() -> str:
    """What the page says about names."""
    text = " ".join((ROOT / "docs/sources/sejm.md").read_text(encoding="utf-8").split())
    missing = [word for word in ("sejm_members", "term9_members", "term10_members") if word not in text]
    wrong = [word for word in ("(no names,", "MP names and other personal data") if word in text]
    return "names are explained" if not missing and not wrong else f"missing {missing}, wrong {wrong}"


def main() -> int:
    """All scenarios of SRC-011."""
    cases = Cases()
    cases.same("S-SRC-011-1", "bronze.sejm_members", found=tables, expected="1 new table")
    cases.same("S-SRC-011-2", "974 members", found=limits, expected="1470 and 1470")
    cases.same("S-SRC-011-3", "docs/sources/sejm.md", found=page, expected="names are explained")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
