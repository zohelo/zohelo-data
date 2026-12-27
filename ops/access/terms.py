"""The terms of every source, as one list (ACCESS-005): warehouse/seed_rows/licence and ops/access/credit_terms.csv."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml


def _read_licence_rows(base: Path) -> list[dict[str, str]]:
    """Read licence rows from folder or seed file."""
    folder = base / "warehouse/seed_rows/licence"
    seed_file = base / "warehouse/seeds/licence.csv"
    paths: list[Path] = sorted(folder.glob("*.csv")) if folder.exists() else []
    if not paths and seed_file.exists():
        paths = [seed_file]
    out: list[dict[str, str]] = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as handle:
            out.extend(list(csv.DictReader(handle)))
    return out


def _read_source_rows(base: Path) -> list[dict[str, str]]:
    """Read source rows from folder or seed file."""
    folder = base / "warehouse/seed_rows/source"
    seed_file = base / "warehouse/seeds/source.csv"
    paths: list[Path] = sorted(folder.glob("*.csv")) if folder.exists() else []
    if not paths and seed_file.exists():
        paths = [seed_file]
    out: list[dict[str, str]] = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as handle:
            out.extend(list(csv.DictReader(handle)))
    return out


def _read_credit_map(base: Path) -> dict[str, dict[str, str]]:
    """Read credit terms mapping from csv."""
    credit_path = base / "ops/access/credit_terms.csv"
    credit_map: dict[str, dict[str, str]] = {}
    if credit_path.exists():
        with credit_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                key = row.get("licence_key")
                if isinstance(key, str) and key:
                    credit_map[key] = row
    return credit_map


def _get_settled_keys(licence_rows: list[dict[str, str]]) -> set[str]:
    """Get settled licence keys."""
    settled: set[str] = set()
    for row in licence_rows:
        key = row.get("licence_key")
        if isinstance(key, str) and key and key != "unresolved":
            settled.add(key)
    return settled


def _validate_credit_terms(settled_keys: set[str], credit_map: dict[str, dict[str, str]], errors: list[str]) -> None:
    """Validate that settled licences have credit_pl, credit_en, and valid changes_must_be_stated."""
    for key in settled_keys:
        row = credit_map.get(key)
        if not row:
            errors.append(f"{key}: credit_pl")
            continue
        if not (row.get("credit_pl") or "").strip():
            errors.append(f"{key}: credit_pl")
        if not (row.get("credit_en") or "").strip():
            errors.append(f"{key}: credit_en")
        cms = row.get("changes_must_be_stated", "")
        if cms not in ("true", "false"):
            errors.append(f"{key}: changes_must_be_stated")


def _validate_register_files(root: Path, errors: list[str]) -> None:
    """Validate register YAML files for licence section content."""
    register_dir = root / "ingestion/register"
    if not register_dir.exists():
        return
    for path in register_dir.glob("*.yaml"):
        try:
            with path.open(encoding="utf-8") as handle:
                data = yaml.safe_load(handle)
            if isinstance(data, dict):
                licence_section = data.get("licence")
                if isinstance(licence_section, dict):
                    for k in licence_section:
                        if k != "notes":
                            errors.append(f"{path.name}: write it in the list of terms")
                            break
        except (OSError, yaml.YAMLError):
            pass


def terms(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """Key of terms to all columns of both lists, with credit_pl, credit_en and changes_must_be_stated."""
    base = root or Path.cwd()
    licence_rows = _read_licence_rows(base)
    credit_map = _read_credit_map(base)
    out: dict[str, dict[str, Any]] = {}
    for row in licence_rows:
        licence_key = row.get("licence_key")
        if not isinstance(licence_key, str) or not licence_key or licence_key == "unresolved":
            continue
        credit = credit_map.get(licence_key, {})
        changes_raw = credit.get("changes_must_be_stated", "false")
        changes = bool(changes_must_be_stated_is_true(changes_raw))
        combined: dict[str, Any] = {
            **row,
            "credit_pl": credit.get("credit_pl", ""),
            "credit_en": credit.get("credit_en", ""),
            "changes_must_be_stated": changes,
        }
        out[licence_key] = combined
    return out


def changes_must_be_stated_is_true(value: str) -> bool:
    """True when the string represents a true boolean."""
    return value.strip().lower() == "true"


def of_source(source: str, root: Path | None = None) -> dict[str, Any] | None:
    """The terms of an approved source with its key added, or None when they are not settled."""
    base = root or Path.cwd()
    sources = _read_source_rows(base)
    licence_key: str | None = None
    for row in sources:
        if row.get("source_key") == source:
            lk = row.get("licence_key")
            if isinstance(lk, str):
                licence_key = lk
            break
    if not licence_key or licence_key == "unresolved":
        return None
    all_terms = terms(base)
    t = all_terms.get(licence_key)
    if not isinstance(t, dict):
        return None
    return {"key": licence_key, **t}


def check_pull_request(root: Path) -> list[str]:
    """One text per fault: key: missing column and register file: write it in the list of terms."""
    errors: list[str] = []
    terms(root)
    licence_rows = _read_licence_rows(root)
    settled_keys = _get_settled_keys(licence_rows)
    credit_map = _read_credit_map(root)
    _validate_credit_terms(settled_keys, credit_map, errors)
    _validate_register_files(root, errors)
    return errors
