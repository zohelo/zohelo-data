"""The one list of everything that exists, table meta.catalogue_entry (CAT-001, CAT-004). Read by CAT-005, EXPL-001."""

from __future__ import annotations

import csv
from datetime import UTC, date, datetime
import json
from pathlib import Path
import re
from typing import Any

from botocore.exceptions import ClientError
import pyarrow as pa
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.expressions import In
from pyiceberg.schema import Schema
from pyiceberg.types import NestedField, StringType
import yaml

from ingestion.common import r2
from warehouse.catalogue.dates import table_dates

ROOT = Path(".")
REPO = Path(__file__).resolve().parents[2]
NAMESPACE = "meta"
TABLE_NAME = "catalogue_entry"
TABLE = f"{NAMESPACE}.{TABLE_NAME}"
HEALTH_KEY = "_control/health.json"
HOLDS_PREFIX = "_control/state/holds/"
GOLD_SHAPE_PATH = REPO / "ops" / "gold_shape.yaml"
MODEL_GROUPS = frozenset(("gold", "gold_stage", "silver"))
SOURCE_LAYERS = ("bronze", "silver", "gold")
COLUMNS = (
    "key",
    "kind",
    "name",
    "name_en",
    "name_pl",
    "description",
    "state",
    "unit",
    "subject",
    "publisher",
    "link",
    "terms",
    "terms_link",
    "details",
    "written",
)
NUMBER_TYPES = ("int", "integer", "long", "bigint", "float", "double", "decimal")


def _row() -> dict[str, str]:
    return {col: "" for col in COLUMNS if col != "written"}


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ("" if value is None else str(value))


def _normalize_space(value: Any) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return data if isinstance(data, dict) else {}


def _read_csv_file(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [{k: _text(v) for k, v in row.items() if k is not None} for row in csv.DictReader(handle)]


def _read_list(base: Path, name: str) -> list[dict[str, str]]:
    folder = base / "warehouse" / "seed_rows" / name
    if folder.is_dir():
        rows: list[dict[str, str]] = []
        for path in sorted(folder.glob("*.csv")):
            rows.extend(_read_csv_file(path))
        return rows
    single = base / "warehouse" / "seeds" / f"{name}.csv"
    if single.is_file():
        return _read_csv_file(single)
    return []


def _index_by(rows: list[dict[str, str]], key: str) -> dict[str, dict[str, str]]:
    return {row[key]: row for row in rows if row.get(key)}


def _health_rows() -> list[dict[str, Any]]:
    try:
        client = r2.storage_client()
        bucket_name = r2.req("STORAGE_LAKEHOUSE_BUCKET_NAME")
        resp = client.get_object(Bucket=bucket_name, Key=HEALTH_KEY)
        data = json.loads(resp["Body"].read().decode("utf-8"))
    except (ClientError, KeyError, OSError, RuntimeError, ValueError):
        return []
    sources = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(sources, list):
        return []
    return [item for item in sources if isinstance(item, dict)]


def _register_by_source(base: Path) -> dict[str, dict[str, Any]]:
    reg_dir = base / "ingestion" / "register"
    if not reg_dir.is_dir():
        return {}
    found: dict[str, dict[str, Any]] = {}
    for path in sorted(reg_dir.glob("*.yaml")):
        data = _read_yaml(path)
        source_key = data.get("source_system")
        if isinstance(source_key, str) and source_key and source_key not in found:
            found[source_key] = data
    return found


def _source_docs(base: Path) -> list[dict[str, Any]]:
    src_dir = base / "ingestion" / "sources"
    if not src_dir.is_dir():
        return []
    return [_read_yaml(path) for path in sorted(src_dir.glob("*.yaml"))]


def _freshness(reg: dict[str, Any], health: list[dict[str, Any]], source_key: str) -> dict[str, Any]:
    info: dict[str, Any] = {}
    released = reg.get("releases")
    if isinstance(released, str) and released:
        info["released"] = released
    silence = reg.get("longest_silence_days")
    if isinstance(silence, (int, float)) and not isinstance(silence, bool):
        info["late_after_days"] = silence
    landing_dates = [
        item["last_good"][:10]
        for item in health
        if item.get("source") == source_key
        and isinstance(item.get("step"), str)
        and item["step"].startswith("landing.")
        and isinstance(item.get("last_good"), str)
        and item["last_good"]
    ]
    if landing_dates:
        info["newest"] = max(landing_dates)
    next_run = _top_health(health, source_key).get("next_run")
    if isinstance(next_run, str) and next_run:
        info["next_run"] = next_run
    return info


def _top_health(health: list[dict[str, Any]], source_key: str) -> dict[str, Any]:
    for item in health:
        if item.get("source") == source_key and item.get("step") == "":
            return item
    return {}


def _source_entries(base: Path, health: list[dict[str, Any]]) -> list[dict[str, str]]:
    sources_by_key = _index_by(_read_list(base, "source"), "source_key")
    licences_by_key = _index_by(_read_list(base, "licence"), "licence_key")
    reg_by_key = _register_by_source(base)
    rows: list[dict[str, str]] = []
    for doc in _source_docs(base):
        source_key = doc.get("source_system")
        if not isinstance(source_key, str) or not source_key:
            continue
        meta = sources_by_key.get(source_key, {})
        licence = licences_by_key.get(meta.get("licence_key", ""), {})
        row = _row()
        row["key"] = f"source:{source_key}"
        row["kind"] = "source"
        row["name"] = source_key
        row["description"] = _text(doc.get("description"))
        row["name_en"] = meta.get("name_en", "")
        row["name_pl"] = meta.get("name_pl", "")
        row["publisher"] = meta.get("publisher", "")
        row["link"] = meta.get("url", "")
        row["terms"] = licence.get("name", "")
        row["terms_link"] = licence.get("url", "")
        row["state"] = _text(_top_health(health, source_key).get("state"))
        fresh = _freshness(reg_by_key.get(source_key, {}), health, source_key)
        row["details"] = json.dumps({"freshness": fresh} if fresh else {}, separators=(",", ":"))
        rows.append(row)
    return rows


def _source_lookup(source_rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {row["name"]: row for row in source_rows}


def _table_sources_from_yaml(base: Path) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    for doc in _source_docs(base):
        source_key = doc.get("source_system")
        if not isinstance(source_key, str) or not source_key:
            continue
        for layer in SOURCE_LAYERS:
            items = doc.get(layer)
            if not isinstance(items, list):
                continue
            for table_name in items:
                if isinstance(table_name, str) and table_name:
                    mapping.setdefault(table_name, set()).add(source_key)
    return mapping


def _fact_frequencies() -> dict[str, str]:
    if not GOLD_SHAPE_PATH.is_file():
        return {}
    raw = _read_yaml(GOLD_SHAPE_PATH).get("subject_fact_frequencies")
    if not isinstance(raw, dict):
        return {}
    result: dict[str, str] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        if len(k) == 1 and len(v) > 1:
            result[v] = k
        else:
            result[k] = v
    return result


def _model_table_name(group: str, model: dict[str, Any]) -> str:
    alias = model.get("alias")
    if isinstance(alias, str) and alias:
        return f"{group}.{alias}"
    name = model.get("name")
    if not isinstance(name, str) or not name:
        return ""
    if name.startswith("poc_"):
        name = name[4:]
    return f"{group}.{name}"


def _record_columns(table_name: str, item: dict[str, Any], col_docs: dict[str, dict[str, str]]) -> None:
    cols = item.get("columns")
    if not isinstance(cols, list):
        return
    bucket = col_docs.setdefault(table_name, {})
    for col in cols:
        if isinstance(col, dict) and isinstance(col.get("name"), str):
            desc = _normalize_space(col.get("description"))
            if desc:
                bucket[col["name"]] = desc


def _descriptions(base: Path) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    models_dir = base / "warehouse" / "models"
    table_docs: dict[str, str] = {}
    col_docs: dict[str, dict[str, str]] = {}
    if not models_dir.is_dir():
        return table_docs, col_docs
    for path in sorted(models_dir.rglob("*.yml")):
        data = _read_yaml(path)
        group = path.relative_to(models_dir).parts[0]
        _collect_models(group, data.get("models"), table_docs, col_docs)
        _collect_sources(data.get("sources"), table_docs, col_docs)
    return table_docs, col_docs


def _collect_models(group: str, models: Any, table_docs: dict[str, str], col_docs: dict[str, dict[str, str]]) -> None:
    if group not in MODEL_GROUPS or not isinstance(models, list):
        return
    for model in models:
        if not isinstance(model, dict):
            continue
        table_name = _model_table_name(group, model)
        if not table_name:
            continue
        desc = _normalize_space(model.get("description"))
        if desc:
            table_docs[table_name] = desc
        _record_columns(table_name, model, col_docs)


def _collect_sources(sources: Any, table_docs: dict[str, str], col_docs: dict[str, dict[str, str]]) -> None:
    if not isinstance(sources, list):
        return
    for src in sources:
        if not isinstance(src, dict) or not isinstance(src.get("schema"), str):
            continue
        schema = src["schema"]
        tables = src.get("tables")
        if not isinstance(tables, list):
            continue
        for tbl in tables:
            if not isinstance(tbl, dict) or not isinstance(tbl.get("name"), str):
                continue
            full_name = f"{schema}.{tbl['name']}"
            desc = _normalize_space(tbl.get("description"))
            if desc:
                table_docs[full_name] = desc
            _record_columns(full_name, tbl, col_docs)


def _row_grain(description: str) -> str:
    if description.startswith("One row per ") or description.startswith("One "):
        head = re.split(r"[.;:]", description, maxsplit=1)[0].strip()
        return head[0].lower() + head[1:]
    return ""


def _map_type(type_str: str) -> str:
    base = type_str.lower().split("(", 1)[0].strip()
    if base in NUMBER_TYPES:
        return "number"
    if base == "date":
        return "date"
    if base.startswith("timestamp"):
        return "time"
    if base == "boolean":
        return "yes or no"
    return "text"


def _indicator_rows(catalog: Any) -> list[dict[str, Any]]:
    try:
        table = catalog.load_table("gold.dim_indicator")
    except NoSuchTableError:
        return []
    return table.scan().to_arrow().to_pylist()


def _table_sources(
    name: str, indicators: list[dict[str, Any]], yaml_sources: dict[str, set[str]], fact_freqs: dict[str, str]
) -> list[str]:
    if name.startswith("gold.fact_"):
        rest = name[len("gold.fact_") :]
        if "_" in rest:
            area, word = rest.rsplit("_", 1)
            letter = fact_freqs.get(word, "")
            if letter:
                marker = f"|{letter}|"
                return sorted(
                    {
                        ind["source_system"]
                        for ind in indicators
                        if not ind.get("is_special")
                        and ind.get("subject_area") == area
                        and marker in _text(ind.get("frequencies"))
                        and isinstance(ind.get("source_system"), str)
                        and ind["source_system"]
                    }
                )
    return sorted(yaml_sources.get(name, set()))


def _snapshot_rows(table: Any) -> int:
    snapshot = table.current_snapshot()
    if snapshot is None or snapshot.summary is None:
        return 0
    raw = snapshot.summary.get("total-records")
    if raw is None:
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def _list_store_tables(catalog: Any) -> list[str]:
    names: list[str] = []
    for namespace in catalog.list_namespaces():
        ns_name = ".".join(namespace)
        if ns_name.startswith("zz_"):
            continue
        for ident in catalog.list_tables(namespace):
            names.append(".".join(ident))
    return sorted(names)


def _snapshot_time(table: Any) -> int | None:
    """The time in milliseconds of the newest snapshot of a table, or None."""
    snapshot = table.current_snapshot()
    return None if snapshot is None else int(snapshot.timestamp_ms)


def _frequency_letters(value: Any) -> set[str]:
    """The letters of a frequency text such as "|M|Q|"."""
    return {part for part in _text(value).split("|") if part}


def _fact_parts(name: str) -> tuple[str, str]:
    """The subject area and the last word of a gold fact name, or two empty texts."""
    rest = name[len("gold.fact_") :] if name.startswith("gold.fact_") else ""
    if "_" not in rest:
        return "", ""
    area, word = rest.rsplit("_", 1)
    return area, word


def _fact_day(
    area: str, word: str, sources: list[str], indicators: list[dict[str, Any]], fact_freqs: dict[str, str]
) -> date | None:
    """The newest last date of the indicators of a fact that hold only its frequency, or None."""
    letter = fact_freqs.get(word, "")
    if not area or not letter:
        return None
    dates = [
        ind["last_date"]
        for ind in indicators
        if ind.get("subject_area") == area
        and ind.get("source_system") in sources
        and _frequency_letters(ind.get("frequencies")) == {letter}
        and isinstance(ind.get("last_date"), date)
    ]
    return max(dates, default=None)


def _hold_files() -> list[dict[str, Any]]:
    """Every hold file below the holds folder of the lakehouse bucket."""
    client = r2.storage_client()
    bucket_name = r2.req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    listing = client.list_objects_v2(Bucket=bucket_name, Prefix=HOLDS_PREFIX)
    holds: list[dict[str, Any]] = []
    for item in listing.get("Contents", []):
        resp = client.get_object(Bucket=bucket_name, Key=item["Key"])
        data = json.loads(resp["Body"].read().decode("utf-8"))
        if isinstance(data, dict):
            holds.append(data)
    return holds


def _coverage_rows(catalog: Any) -> list[dict[str, Any]]:
    """The rows of gold.coverage, none when the table does not exist."""
    try:
        table = catalog.load_table("gold.coverage")
    except NoSuchTableError:
        return []
    return table.scan().to_arrow().to_pylist()


def _table_dates(name: str, table: Any, sources: list[str], ctx: dict[str, Any]) -> dict[str, str]:
    """The three dates of a table: data, last check and last change."""
    area, word = _fact_parts(name)
    versions = [row.get("published_version") for row in ctx["coverage"] if row.get("source") in sources]
    day = _fact_day(area, word, sources, ctx["indicators"], ctx["fact_freqs"])
    changed = None if name == TABLE else _snapshot_time(table)
    return table_dates(versions, day, word, sources, ctx["health"], ctx["holds"], changed)


def _table_entry(name: str, table: Any, ctx: dict[str, Any]) -> dict[str, str]:
    description = ctx["table_docs"].get(name, "")
    sources = _table_sources(name, ctx["indicators"], ctx["yaml_sources"], ctx["fact_freqs"])
    details: dict[str, Any] = {"sources": sources}
    if name != TABLE:
        details["rows"] = _snapshot_rows(table)
    details["dates"] = _table_dates(name, table, sources, ctx)
    grain = _row_grain(description)
    if grain:
        details["row"] = grain
    row = _row()
    row["key"] = f"table:{name}"
    row["kind"] = "table"
    row["name"] = name
    row["name_en"] = name
    row["name_pl"] = name
    row["description"] = description
    if len(sources) == 1:
        info = ctx["src_info"].get(sources[0], {})
        row["state"] = info.get("state", "")
        row["publisher"] = info.get("publisher", "")
    row["details"] = json.dumps(details, separators=(",", ":"))
    return row


def _column_entries(name: str, table: Any, col_docs: dict[str, str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for place, field in enumerate(table.schema().fields, start=1):
        row = _row()
        row["key"] = f"column:{name}.{field.name}"
        row["kind"] = "column"
        row["name"] = f"{name}.{field.name}"
        row["name_en"] = field.name
        row["name_pl"] = field.name
        row["description"] = col_docs.get(field.name, "")
        details = {"table": name, "type": _map_type(str(field.field_type)), "place": place}
        row["details"] = json.dumps(details, separators=(",", ":"))
        rows.append(row)
    return rows


def _table_and_column_entries(catalog: Any, ctx: dict[str, Any]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for name in _list_store_tables(catalog):
        table = catalog.load_table(name)
        rows.append(_table_entry(name, table, ctx))
        rows.extend(_column_entries(name, table, ctx["col_docs"].get(name, {})))
    return rows


def _dimension_entries(base: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for dim in _read_list(base, "dimension"):
        key = dim.get("dimension_key", "")
        if not key:
            continue
        row = _row()
        row["key"] = f"dimension:{key}"
        row["kind"] = "dimension"
        row["name"] = key
        row["name_en"] = dim.get("name_en", "")
        row["name_pl"] = dim.get("name_pl", "")
        row["details"] = json.dumps({}, separators=(",", ":"))
        rows.append(row)
    return rows


def _unit_names(base: Path) -> dict[str, str]:
    return {row["unit_key"]: row["name_en"] for row in _read_list(base, "unit") if row.get("unit_key")}


def _measure_entries(
    indicators: list[dict[str, Any]], units: dict[str, str], src_info: dict[str, dict[str, str]]
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for ind in indicators:
        if ind.get("is_special"):
            continue
        key = _text(ind.get("measure_key"))
        if not key:
            continue
        raw_name = _text(ind.get("measure_name"))
        unit_key = _text(ind.get("conformed_unit_key")) or _text(ind.get("unit_key"))
        source_key = _text(ind.get("source_system"))
        info = src_info.get(source_key, {})
        row = _row()
        row["key"] = f"measure:{key}"
        row["kind"] = "measure"
        row["name"] = key
        row["name_en"] = _text(ind.get("name_en")) or raw_name
        row["name_pl"] = _text(ind.get("name_pl")) or raw_name
        row["unit"] = units.get(unit_key) or unit_key
        row["subject"] = _text(ind.get("domain_key"))
        row["publisher"] = info.get("publisher", "")
        row["terms"] = info.get("terms", "")
        row["terms_link"] = info.get("terms_link", "")
        row["state"] = info.get("state", "")
        row["details"] = json.dumps({"source": source_key}, separators=(",", ":"))
        rows.append(row)
    return rows


def _priority_number(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 9999


def _kpi_source_key(link: dict[str, str]) -> str:
    for col in ("source_system", "source_key", "source"):
        val = link.get(col, "")
        if val:
            return val
    for col in ("measure_key", "series_key", "indicator_key"):
        val = link.get(col, "")
        if val:
            return val.split(":", 1)[0]
    return ""


def _kpi_sources(base: Path) -> dict[str, list[str]]:
    grouped: dict[str, list[tuple[int, str]]] = {}
    for link in _read_list(base, "kpi_measure"):
        kpi_key = link.get("kpi_key", "")
        source_key = _kpi_source_key(link)
        if not kpi_key or not source_key:
            continue
        grouped.setdefault(kpi_key, []).append((_priority_number(link.get("priority", "")), source_key))
    result: dict[str, list[str]] = {}
    for kpi_key, items in grouped.items():
        seen: list[str] = []
        for _, source_key in sorted(items, key=lambda pair: pair[0]):
            if source_key not in seen:
                seen.append(source_key)
        result[kpi_key] = seen
    return result


def _kpi_entries(base: Path, units: dict[str, str], src_info: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    sources_by_kpi = _kpi_sources(base)
    rows: list[dict[str, str]] = []
    for kpi in _read_list(base, "kpi"):
        key = kpi.get("kpi_key", "")
        if not key:
            continue
        unit_key = kpi.get("unit_key", "")
        kpi_srcs = sources_by_kpi.get(key, [])
        primary = src_info.get(kpi_srcs[0], {}) if kpi_srcs else {}
        row = _row()
        row["key"] = f"kpi:{key}"
        row["kind"] = "kpi"
        row["name"] = key
        row["name_en"] = kpi.get("name_en", "")
        row["name_pl"] = kpi.get("name_pl", "")
        row["description"] = kpi.get("definition_en", "")
        row["unit"] = units.get(unit_key) or unit_key
        row["subject"] = kpi.get("subgroup_key", "")
        row["publisher"] = primary.get("publisher", "")
        row["terms"] = primary.get("terms", "")
        row["terms_link"] = primary.get("terms_link", "")
        row["state"] = primary.get("state", "")
        details = {"status": kpi.get("status", ""), "sources": kpi_srcs}
        row["details"] = json.dumps(details, separators=(",", ":"))
        rows.append(row)
    return rows


def entries(catalog: Any, root: Path | None = None) -> list[dict[str, str]]:
    """One row per source, table, column, dimension, measure and KPI."""
    base = root if root is not None else ROOT
    health = _health_rows()
    source_rows = _source_entries(base, health)
    src_info = _source_lookup(source_rows)
    table_docs, col_docs = _descriptions(base)
    indicators = _indicator_rows(catalog)
    units = _unit_names(base)
    ctx: dict[str, Any] = {
        "table_docs": table_docs,
        "col_docs": col_docs,
        "indicators": indicators,
        "yaml_sources": _table_sources_from_yaml(base),
        "fact_freqs": _fact_frequencies(),
        "src_info": src_info,
        "health": health,
        "holds": _hold_files(),
        "coverage": _coverage_rows(catalog),
    }
    rows: list[dict[str, str]] = []
    rows.extend(source_rows)
    rows.extend(_table_and_column_entries(catalog, ctx))
    rows.extend(_dimension_entries(base))
    rows.extend(_measure_entries(indicators, units, src_info))
    rows.extend(_kpi_entries(base, units, src_info))
    return sorted(rows, key=lambda row: row["key"])


def written(kept: list[dict[str, str]], new: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
    """Return (rows of new to write without 'written', keys of kept that no longer exist)."""
    kept_by_key = {row["key"]: {k: v for k, v in row.items() if k != "written"} for row in kept}
    new_by_key = {row["key"]: {k: v for k, v in row.items() if k != "written"} for row in new}
    to_write = [row for key, row in new_by_key.items() if kept_by_key.get(key) != row]
    gone = [key for key in kept_by_key if key not in new_by_key]
    return to_write, gone


def _table_schema() -> Schema:
    fields = [
        NestedField(field_id=idx, name=col, field_type=StringType(), required=False)
        for idx, col in enumerate(COLUMNS, 1)
    ]
    return Schema(*fields)


def _arrow_schema() -> pa.Schema:
    return pa.schema([(col, pa.string()) for col in COLUMNS])


def _ensure_table(catalog: Any) -> Any:
    catalog.create_namespace_if_not_exists(NAMESPACE)
    try:
        return catalog.load_table(TABLE)
    except NoSuchTableError:
        return catalog.create_table(TABLE, schema=_table_schema())


def _read_kept(table: Any) -> list[dict[str, str]]:
    raw_rows = table.scan().to_arrow().to_pylist()
    return [{col: _text(row.get(col)) for col in COLUMNS} for row in raw_rows]


def _apply_changes(table: Any, kept: list[dict[str, str]], to_write: list[dict[str, str]], gone: list[str]) -> None:
    if not to_write and not gone:
        return
    existing_keys = {row["key"] for row in kept}
    keys_to_delete = sorted(({row["key"] for row in to_write} | set(gone)) & existing_keys)
    with table.transaction() as tx:
        if keys_to_delete:
            tx.delete(In("key", keys_to_delete))
        if to_write:
            tx.append(pa.Table.from_pylist(to_write, schema=_arrow_schema()))


def main(now: str = "") -> int:
    """The step catalogue.entries."""
    catalog = r2.catalog()
    table = _ensure_table(catalog)
    kept = _read_kept(table)
    new = entries(catalog, ROOT)
    to_write, gone = written(kept, new)
    stamp = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamped = [{**row, "written": stamp} for row in to_write]
    _apply_changes(table, kept, stamped, gone)
    print(f"{len(new)} entries, {len(to_write)} written, {len(gone)} removed")
    return 0
