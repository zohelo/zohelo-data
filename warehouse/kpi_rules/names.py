"""The names of KPIs in plain words (KPI-005)."""

from __future__ import annotations

import csv
from pathlib import Path

KPI_SEED_DIR = "warehouse/seed_rows/kpi"


def plain(name: str) -> bool:
    """False for an empty name and for one that is only a code, such as "UNE_RT_M"."""
    text = name.strip()
    if not text or "_" in text:
        return False
    if " " not in text:
        if any(char.isdigit() for char in text):
            return False
        if not any(char.islower() for char in text):
            return False
    return True


def find_kpi_paths(root: Path) -> list[Path]:
    """The CSV paths of KPI seed rows."""
    seed_dir = root / KPI_SEED_DIR
    if not seed_dir.is_dir():
        return []
    return sorted(seed_dir.rglob("*.csv"))


def check_kpi_row(kpi: str, name_en: str | None, name_pl: str | None) -> list[str]:
    """Errors for the English and Polish names of a KPI."""
    errors: list[str] = []
    if not isinstance(name_en, str) or not name_en.strip():
        errors.append(f"{kpi}: no name in English")
    elif not plain(name_en):
        errors.append(f"{kpi}: the name {name_en.strip()} is only a code")

    if not isinstance(name_pl, str) or not name_pl.strip():
        errors.append(f"{kpi}: no name in Polish")
    elif not plain(name_pl):
        errors.append(f"{kpi}: the name {name_pl.strip()} is only a code")
    return errors


def check_kpi_file(path: Path) -> list[str]:
    """Errors from a KPI CSV file."""
    errors: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            kpi_key = row.get("kpi_key")
            if not isinstance(kpi_key, str) or not kpi_key.strip():
                continue
            name_en = row.get("name_en")
            name_pl = row.get("name_pl")
            errors.extend(check_kpi_row(kpi_key.strip(), name_en, name_pl))
    return errors


def check_pull_request(root: Path) -> list[str]:
    """ "<kpi>: the name <name> is only a code" and "<kpi>: no name in Polish", also "in English"."""
    errors: list[str] = []
    for path in find_kpi_paths(root):
        errors.extend(check_kpi_file(path))
    return errors
