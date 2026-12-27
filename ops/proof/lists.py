"""A small copy of the lists of KPIs in a folder of its own, for proofs of the rules about them.

    from ops.proof.lists import kpi, lists

    root = lists({"kpi": [kpi("a"), kpi("b", definition_pl="")], "kpi_measure": [series("a", "gus:A:pct")]})

lists() writes warehouse/seed_rows/<name>/_shared.csv for every named list, and copies warehouse/seeds/domain.csv,
warehouse/seeds/subject_area.csv and the lists unit, unit_decimals and source as they are when they are not named. files
adds other files: a text as it is, anything else as YAML.
"""

from __future__ import annotations

import csv
from pathlib import Path
import shutil
import tempfile
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
COPIED = ("unit", "unit_decimals", "source")


def kpi(key: str, **other: str) -> dict[str, str]:
    """A complete row of the list kpi."""
    row = {"kpi_key": key, "name_en": f"Name of {key}", "name_pl": f"Nazwa {key}", "unit_key": "pct"}
    row |= {"subgroup_key": "economy.prices.consumer_prices", "frequency_default": "M", "status": "draft"}
    return row | {"definition_en": f"What {key} means.", "definition_pl": f"Co znaczy {key}."} | other


def series(key: str, pattern: str, priority: int = 1, **other: str) -> dict[str, str]:
    """A row of the list kpi_measure; the source is the first part of the pattern."""
    row = {"kpi_key": key, "source_system": pattern.split(":")[0], "measure_key_pattern": pattern, "definition": ""}
    return row | {"priority": str(priority), "unit_key": ""} | other


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    """The rows as a CSV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]) if rows else ["kpi_key"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def lists(rows: dict[str, list[dict[str, str]]], files: dict[str, Any] | None = None) -> Path:
    """The folder that stands for the repository."""
    root = Path(tempfile.mkdtemp())
    seeds = root / "warehouse" / "seeds"
    seeds.mkdir(parents=True)
    for name in ("domain", "subject_area"):
        shutil.copy(ROOT / "warehouse" / "seeds" / f"{name}.csv", seeds)
    for name in {*COPIED} - rows.keys():
        shutil.copytree(ROOT / "warehouse" / "seed_rows" / name, root / "warehouse" / "seed_rows" / name)
    for name, held in rows.items():
        write_csv(root / "warehouse" / "seed_rows" / name / "_shared.csv", held)
    for name, body in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = body if isinstance(body, str) else yaml.safe_dump(body, allow_unicode=True, sort_keys=False)
        path.write_text(text, encoding="utf-8")
    return root
