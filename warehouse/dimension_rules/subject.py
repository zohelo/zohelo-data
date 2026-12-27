"""Checks theme mappings and domain tree rules for dimensions (DIM-006)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import duckdb


def _load_theme_map(root: Path) -> list[dict[str, str]]:
    """Loads the theme map CSV file."""
    path = root / "warehouse" / "dimension_lists" / "theme_map.csv"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    return [row for row in reader]


def _load_domains(root: Path) -> dict[str, str]:
    """Loads the domain tree CSV file mapping domain_key to level."""
    path = root / "warehouse" / "seeds" / "domain.csv"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    return {row["domain_key"]: row.get("level", "") for row in reader if "domain_key" in row}


def _check_theme_places(rows: list[dict[str, str]]) -> list[str]:
    """Checks for themes mapped to multiple places."""
    mapping: dict[tuple[str, str], set[str]] = {}
    for row in rows:
        source = row.get("source_system")
        theme = row.get("theme")
        domain = row.get("domain_key")
        if not isinstance(source, str) or not isinstance(theme, str) or not isinstance(domain, str):
            continue
        mapping.setdefault((source, theme), set()).add(domain)
    errors: list[str] = []
    for (source, theme), domains in sorted(mapping.items()):
        if len(domains) > 1:
            joined = ", ".join(sorted(domains))
            errors.append(f"refused: {len(domains)} places for the theme {theme} of {source}: {joined}")
    return errors


def _check_block_themes(rows: list[dict[str, str]]) -> list[str]:
    """Checks for blocks mapped to multiple themes."""
    mapping: dict[tuple[str, str], set[str]] = {}
    for row in rows:
        source = row.get("source_system")
        theme = row.get("theme")
        block_ids_str = row.get("block_ids")
        if not isinstance(source, str) or not isinstance(theme, str) or not isinstance(block_ids_str, str):
            continue
        for block in block_ids_str.split():
            if block:
                mapping.setdefault((source, block), set()).add(theme)
    errors: list[str] = []
    for (source, block), themes in sorted(mapping.items()):
        if len(themes) > 1:
            joined = ", ".join(sorted(themes))
            errors.append(f"refused: {len(themes)} themes for the block {block} of {source}: {joined}")
    return errors


def _check_domain_validity(rows: list[dict[str, str]], domains: dict[str, str]) -> list[str]:
    """Checks that theme domain keys exist and are not at level domain."""
    mapping: dict[tuple[str, str], str] = {}
    for row in rows:
        source = row.get("source_system")
        theme = row.get("theme")
        domain = row.get("domain_key")
        if not isinstance(source, str) or not isinstance(theme, str) or not isinstance(domain, str):
            continue
        level = domains.get(domain)
        if level not in ("group", "subgroup"):
            mapping[(source, theme)] = domain
    errors: list[str] = []
    for (source, theme), domain in sorted(mapping.items()):
        errors.append(f"refused: no place {domain} in the tree, for the theme {theme} of {source}")
    return errors


def _check_domain_count(domains: dict[str, str]) -> list[str]:
    """Checks that the tree has exactly 12 domains."""
    count = sum(1 for level in domains.values() if level == "domain")
    if count != 12:
        return [f"refused: the tree has {count} domains, not 12"]
    return []


def check_pull_request(root: Path) -> list[str]:
    """Checks pull request rules for theme maps and domain tree."""
    theme_rows = _load_theme_map(root)
    domains = _load_domains(root)
    errors: list[str] = []
    errors.extend(_check_theme_places(theme_rows))
    errors.extend(_check_block_themes(theme_rows))
    errors.extend(_check_domain_validity(theme_rows, domains))
    errors.extend(_check_domain_count(domains))
    return errors


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """Reports indicators without a place after build."""
    try:
        query = (
            "select source_system, count(*) as cnt "
            "from gold.dim_indicator "
            "where not is_special and domain_key = '_U' "
            "group by source_system "
            "order by source_system"
        )
        result = db.execute(query).fetchall()
    except (duckdb.Error, OSError):
        return []
    lines: list[str] = []
    for row in result:
        source, count = row[0], row[1]
        if isinstance(source, str) and isinstance(count, int):
            label = "indicator" if count == 1 else "indicators"
            lines.append(f"without a place: {count} {label} of {source}")
    return lines
