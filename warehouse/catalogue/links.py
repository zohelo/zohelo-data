"""What is made from what (CAT-002)."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import re
from typing import Any

import pyarrow as pa
import yaml

from ingestion.common import r2

ROOT = Path(__file__).resolve().parents[2]
MODELS = "warehouse/models"
GROUPS = ("silver", "gold", "gold_stage")
SEED_ROWS = "warehouse/seed_rows"
DOMAIN = "warehouse/seeds/domain.csv"
TABLE = "meta.catalogue_link"
SCHEMA = pa.schema([pa.field("from_name", pa.string()), pa.field("to_name", pa.string())])
REF = re.compile(r"\bref\(\s*['\"]([^'\"]+)['\"]\s*\)")
SOURCE = re.compile(r"\bsource\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)")
GROUP_OF_SCHEMA = re.compile(r"schema\s*=\s*var\(\s*'(\w+)_schema'")
ALIAS = re.compile(r"alias\s*=\s*['\"]([^'\"]+)['\"]")
BLOCK = re.compile(r"block_model['\"]\s*:\s*['\"](\w+)['\"]")


def _text(path: Path) -> str:
    """The text of a file, empty when it is not there."""
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _load(path: Path) -> dict[str, Any]:
    """The YAML mapping of a file, empty when it is not there or is no mapping."""
    data: Any = yaml.safe_load(_text(path)) if path.is_file() else None
    return data if isinstance(data, dict) else {}


def _listed(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """The mappings in the list under key, none when there is no list."""
    value = data.get(key)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _csv_rows(path: Path) -> list[dict[str, str]]:
    """The rows of a CSV file with a header line, none when the file is not there."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _list_rows(root: Path, name: str) -> list[dict[str, str]]:
    """The rows of the list name: every CSV file of warehouse/seed_rows/<name>/."""
    rows: list[dict[str, str]] = []
    for path in sorted((root / SEED_ROWS / name).glob("*.csv")):
        rows.extend(_csv_rows(path))
    return rows


def _strip(text: str, suffix: str) -> str:
    """The text without comments: # to the end of a .py line; {# #} and -- to the end of a .sql line."""
    if suffix == ".py":
        return re.sub(r"#[^\n]*", "", text)
    return re.sub(r"--[^\n]*", "", re.sub(r"\{#.*?#\}", "", text, flags=re.DOTALL))


def _model_paths(root: Path) -> list[Path]:
    """The .sql and .py files of the folders silver, gold and gold_stage below root."""
    found: list[Path] = []
    for group in GROUPS:
        found.extend(path for path in (root / MODELS / group).rglob("*") if path.suffix in (".sql", ".py"))
    return sorted(path for path in found if path.is_file())


def _table_name(root: Path, path: Path) -> str:
    """The name of the table of a model file: its group or the schema of its config, and its alias or file name."""
    text = _text(path)
    group = path.relative_to(root / MODELS).parts[0]
    schema = GROUP_OF_SCHEMA.search(text)
    alias = ALIAS.search(text)
    stem = alias.group(1) if alias else path.stem
    return f"{schema.group(1) if schema else group}.{stem}"


def models(root: Path) -> dict[str, str]:
    """The models of the folders silver, gold and gold_stage below root/warehouse/models: path from root to the
    name of its table, {"warehouse/models/silver/x.sql": "silver.x"}."""
    return {path.relative_to(root).as_posix(): _table_name(root, path) for path in _model_paths(root)}


def _by_stem(root: Path) -> dict[str, str]:
    """The table name of each model, by its file name without the suffix."""
    return {Path(rel).stem: name for rel, name in models(root).items()}


def _entries(root: Path) -> list[dict[str, Any]]:
    """The entries under sources of the files warehouse/models/bronze/*.yml."""
    found: list[dict[str, Any]] = []
    for path in sorted((root / MODELS / "bronze").glob("*.yml")):
        found.extend(_listed(_load(path), "sources"))
    return found


def _table_names(entry: dict[str, Any]) -> list[str]:
    """The names of the tables of one source entry."""
    return [table["name"] for table in _listed(entry, "tables") if isinstance(table.get("name"), str)]


def _schemas(root: Path) -> dict[str, str]:
    """The schema of each source entry, by the name of the entry."""
    found: dict[str, str] = {}
    for entry in _entries(root):
        if isinstance(entry.get("name"), str) and isinstance(entry.get("schema"), str):
            found[entry["name"]] = entry["schema"]
    return found


def _source_steps(root: Path) -> list[tuple[str, str]]:
    """Step 1: from the file of the publisher to each bronze table of its source."""
    return [
        (f"source:{entry['name']}", f"bronze.{table}")
        for entry in _entries(root)
        if entry.get("schema") == "bronze" and isinstance(entry.get("name"), str)
        for table in _table_names(entry)
    ]


def _loads(root: Path, entry: dict[str, Any], table: str) -> bool:
    """Whether a Python file in the loading folder of the entry names the table in quotes."""
    meta = entry.get("meta")
    folder = meta.get("loaded_by") if isinstance(meta, dict) else None
    if not isinstance(folder, str):
        return False
    quoted = (f'"{table}"', f"'{table}'")
    return any(any(word in _text(path) for word in quoted) for path in (root / folder).glob("*.py"))


def _loaders(root: Path, bronze: list[dict[str, Any]], table: str) -> list[tuple[str, str]]:
    """The steps from each source whose loading folder names the silver table."""
    return [
        (f"source:{entry['name']}", f"silver.{table}")
        for entry in bronze
        if isinstance(entry.get("name"), str) and _loads(root, entry, table)
    ]


def _bronze_steps(root: Path) -> list[tuple[str, str]]:
    """Step 2: from a bronze table to the silver table of its name, else from its source to that table."""
    entries = _entries(root)
    bronze = [entry for entry in entries if entry.get("schema") == "bronze"]
    twins = {name for entry in bronze for name in _table_names(entry)}
    silver = [table for entry in entries if entry.get("schema") == "silver" for table in _table_names(entry)]
    found = [(f"bronze.{table}", f"silver.{table}") for table in silver if table in twins]
    for table in silver:
        if table not in twins:
            found.extend(_loaders(root, bronze, table))
    return found


def _model_steps(root: Path) -> list[tuple[str, str]]:
    """Step 3: from each table that a model refers to, to the model."""
    stems = _by_stem(root)
    schemas = _schemas(root)
    found: list[tuple[str, str]] = []
    for rel, target in models(root).items():
        text = _strip(_text(root / rel), Path(rel).suffix)
        found.extend((stems[name], target) for name in REF.findall(text) if name in stems)
        found.extend((f"{schemas[entry]}.{table}", target) for entry, table in SOURCE.findall(text) if entry in schemas)
    return [(source, to) for source, to in found if source != to]


def _block_table(root: Path, source: str) -> list[str]:
    """The table of the model that the macro poc_source__<source> names as its block_model."""
    text = _text(root / "warehouse/macros/sources" / f"{source}.sql")
    block = BLOCK.search(text)
    name = _by_stem(root).get(block.group(1)) if block and f"poc_source__{source}" in text else None
    return [name] if name else []


def _observed(root: Path, source: str) -> list[str]:
    """The silver tables that are the keys of gold_observations tables in the source file."""
    gold = _load(root / "ingestion/sources" / f"{source}.yaml").get("gold_observations")
    tables = gold.get("tables") if isinstance(gold, dict) else None
    return [f"silver.{key}" for key in tables] if isinstance(tables, dict) else []


def _fallback(source: str, first: list[tuple[str, str]], second: list[tuple[str, str]]) -> list[str]:
    """The silver tables of step 2 that are made from the bronze tables of the source."""
    bronze = {to for frm, to in first if frm == f"source:{source}" and to.startswith("bronze.")}
    return [to for frm, to in second if frm in bronze]


def _written_tables(root: Path, source: str, first: list[tuple[str, str]], second: list[tuple[str, str]]) -> list[str]:
    """The tables that a source writes into the facts."""
    found = _block_table(root, source)
    if (root / "warehouse/entity" / f"gold_{source}_build.sql").is_file():
        found += _observed(root, source) or _fallback(source, first, second)
    return found


def _written_by(root: Path) -> set[str]:
    """The sources whose rows a program writes into the facts: a build file or a macro of their own."""
    entity = root / "warehouse/entity"
    builds = {path.stem[len("gold_") : -len("_build")] for path in entity.glob("gold_*_build.sql")}
    macros = {path.stem for path in (root / "warehouse/macros/sources").glob("*.sql")}
    return builds | macros


def _subjects(root: Path) -> dict[str, set[str]]:
    """The subject areas that each source gives, through the domain keys of the list indicator_subject."""
    areas = {row.get("domain_key", ""): row.get("subject_area", "") for row in _csv_rows(root / DOMAIN)}
    found: dict[str, set[str]] = {}
    for row in _list_rows(root, "indicator_subject"):
        area = areas.get(row.get("domain_key", ""), "")
        if area:
            found.setdefault(row.get("source_system", ""), set()).add(area)
    return found


def _fact_steps(root: Path, first: list[tuple[str, str]], second: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Step 4: from each table that a source writes to every fact of the subjects the source gives."""
    facts = sorted(name for name in models(root).values() if name.startswith("gold.fact_"))
    subjects = _subjects(root)
    found: list[tuple[str, str]] = []
    for source in sorted(_written_by(root)):
        tables = _written_tables(root, source, first, second)
        for area in subjects.get(source, set()):
            found.extend((table, fact) for fact in facts if fact.startswith(f"gold.fact_{area}_") for table in tables)
    return found


def _fact_of(metric: dict[str, Any]) -> str:
    """The fact named under config and meta of one metric, empty when there is none."""
    config = metric.get("config")
    meta = config.get("meta") if isinstance(config, dict) else None
    fact = meta.get("fact") if isinstance(meta, dict) else None
    return fact if isinstance(fact, str) else ""


def _kpi_steps(root: Path) -> list[tuple[str, str]]:
    """Step 5: from the fact of each metric of a KPI to the KPI."""
    found: list[tuple[str, str]] = []
    for path in sorted((root / "warehouse/semantic_models/kpi").glob("*.yml")):
        for metric in _listed(_load(path), "metrics"):
            fact = _fact_of(metric)
            if fact:
                found.append((f"gold.{fact}", f"kpi:{path.stem}"))
    return found


def _file_steps(root: Path) -> list[tuple[str, str]]:
    """Step 6: from each published KPI to its file latest.json."""
    keys = [row.get("kpi_key", "") for row in _list_rows(root, "kpi") if row.get("status") == "published"]
    return [(f"kpi:{key}", f"file:v1/kpi/{key}/latest.json") for key in keys if key]


def links(root: Path) -> list[tuple[str, str]]:
    """(from, to) of every step between two names, read from the program files under root alone.

    Names: "source:<source_system>", "bronze.<table>", "silver.<table>", "gold_stage.<table>", "gold.<table>",
    "kpi:<kpi>", "file:<path below 06_published>"."""
    first = _source_steps(root)
    second = _bronze_steps(root)
    found = first + second + _model_steps(root) + _fact_steps(root, first, second)
    found += _kpi_steps(root) + _file_steps(root)
    return sorted(set(found))


def _walk(name: str, steps: list[tuple[str, str]], forward: bool) -> list[str]:
    """The names reached from name, the nearest first and by name within one distance; a circle ends."""
    pairs = steps if forward else [(to, frm) for frm, to in steps]
    seen = {name}
    frontier = {name}
    found: list[str] = []
    while frontier:
        frontier = {to for frm, to in pairs if frm in frontier} - seen
        seen |= frontier
        found.extend(sorted(frontier))
    return found


def before(name: str, steps: list[tuple[str, str]]) -> list[str]:
    """Everything it is made from, the nearest first; empty when there is nothing."""
    return _walk(name, steps, forward=False)


def after(name: str, steps: list[tuple[str, str]]) -> list[str]:
    """Everything made from it, the nearest first. The view says "used by nothing" when it is empty."""
    return _walk(name, steps, forward=True)


def used_by(name: str, steps: list[tuple[str, str]]) -> str:
    """after() in numbers, as "12 facts, 9 KPIs, 9 files" (gold.fact_*, kpi:, file:; other tables as "2 tables" at
    the end; a kind without any is left out), or "used by nothing"."""
    found = after(name, steps)
    if not found:
        return "used by nothing"
    facts = [item for item in found if item.startswith("gold.fact_")]
    kpis = [item for item in found if item.startswith("kpi:")]
    files = [item for item in found if item.startswith("file:")]
    tables = [item for item in found if not item.startswith(("gold.fact_", "kpi:", "file:"))]
    counts = [(facts, "fact", "facts"), (kpis, "KPI", "KPIs"), (files, "file", "files"), (tables, "table", "tables")]
    return ", ".join(f"{len(names)} {one if len(names) == 1 else many}" for names, one, many in counts if names)


def _write(steps: list[tuple[str, str]]) -> bool:
    """Writes the steps to meta.catalogue_link when they differ from those there; answers whether it wrote."""
    catalog = r2.catalog()
    catalog.create_namespace_if_not_exists("meta")
    table = catalog.create_table_if_not_exists(TABLE, schema=SCHEMA)
    known = sorted((row["from_name"], row["to_name"]) for row in table.scan().to_arrow().to_pylist())
    if known == steps:
        return False
    rows = pa.Table.from_pylist([{"from_name": frm, "to_name": to} for frm, to in steps], schema=SCHEMA)
    table.overwrite(rows)
    return True


def main() -> int:
    """Writes the steps to meta.catalogue_link."""
    argparse.ArgumentParser(description="Writes what is made from what to meta.catalogue_link.").parse_args()
    steps = links(ROOT)
    written = _write(steps)
    print(f"{len(steps)} steps, {'written' if written else 'no change'}")
    return 0
