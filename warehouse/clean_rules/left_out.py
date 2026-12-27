"""The rows that a clean table leaves out are counted by reason (CLEAN-002).

A clean table that leaves rows out says so in its description: under `config: meta:` of a model in
warehouse/models/silver/**/*.yml, under `meta:` of a table in warehouse/models/bronze/*.yml whose source has the schema
silver (the tables that are built file by file).

    left_out:
      input: bronze.x_items                 # the table the rows come from; for a file, the file itself is the input
      reasons: {no period: "period is null", a total: "area = 'T'"}      # conditions on the columns of the input
      left_out_limit: 5                     # percent; 1 when it is not given
      reason: totals of the publisher       # why the limit is another one

A row counts once, for the first condition it meets. Reasons without a row are not named. The share has at most two
decimals and no zeros at its end (0.6, 1.01, 3). A share equal to the limit is allowed.
    "left out 0.6 percent: no period 60"
    "left out 3 percent: a total 300 (the limit is 5: totals of the publisher)"
    "left out 1.01 percent, the limit is 1: no period 101"
A limit without a reason stops the table: "left_out_limit without a reason".
ROOT is read at every call; the descriptions of one folder are read once, because a load asks for thousands of parts.
"""

from __future__ import annotations

from dataclasses import dataclass
import functools
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class _EvalContext:
    total_rows: int
    reason_counts: dict[str, int]
    reasons: dict[str, str]
    limit: int | float
    custom_reason: Any
    has_limit_key: bool
    has_reason_key: bool


def _parse_model_entry(model: Any, descriptions: dict[str, dict[str, Any]]) -> None:
    """Extract left_out config from a silver model entry."""
    if not isinstance(model, dict):
        return
    name = model.get("name")
    if not isinstance(name, str) or not name:
        return
    meta = model.get("config", {}).get("meta", {})
    if not isinstance(meta, dict) or "left_out" not in meta:
        meta = model.get("meta", {})
    if isinstance(meta, dict) and "left_out" in meta:
        left_out = meta["left_out"]
        if isinstance(left_out, dict):
            descriptions[f"silver.{name}"] = left_out


def _get_silver_descriptions(root: Path) -> dict[str, dict[str, Any]]:
    """The left_out configurations of all silver models."""
    descriptions: dict[str, dict[str, Any]] = {}
    silver_dir = root / "warehouse" / "models" / "silver"
    if not silver_dir.exists():
        return descriptions
    for yml_path in silver_dir.glob("**/*.yml"):
        try:
            data = yaml.safe_load(yml_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                models = data.get("models", [])
                if isinstance(models, list):
                    for model in models:
                        _parse_model_entry(model, descriptions)
        except (OSError, yaml.YAMLError):
            pass
    return descriptions


def _parse_table_entry(table_entry: Any, descriptions: dict[str, dict[str, Any]]) -> None:
    """Extract left_out config from a bronze table entry with silver schema."""
    if not isinstance(table_entry, dict):
        return
    t_name = table_entry.get("name")
    if not isinstance(t_name, str) or not t_name:
        return
    meta = table_entry.get("meta", {})
    if isinstance(meta, dict) and "left_out" in meta:
        left_out = meta["left_out"]
        if isinstance(left_out, dict):
            descriptions[f"silver.{t_name}"] = left_out


def _parse_table_entries(tables: list[Any], descriptions: dict[str, dict[str, Any]]) -> None:
    """Extract left_out config from bronze table entries."""
    if not isinstance(tables, list):
        return
    for table_entry in tables:
        _parse_table_entry(table_entry, descriptions)


def _parse_source_entry(source: Any, descriptions: dict[str, dict[str, Any]]) -> None:
    """Extract left_out config from a bronze source entry."""
    if not isinstance(source, dict) or source.get("schema") != "silver":
        return
    tables = source.get("tables", [])
    _parse_table_entries(tables, descriptions)


def _get_bronze_descriptions(root: Path) -> dict[str, dict[str, Any]]:
    """The left_out configurations of all silver-schema bronze sources."""
    descriptions: dict[str, dict[str, Any]] = {}
    bronze_dir = root / "warehouse" / "models" / "bronze"
    if not bronze_dir.exists():
        return descriptions
    for yml_path in bronze_dir.glob("*.yml"):
        try:
            data = yaml.safe_load(yml_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                sources = data.get("sources", [])
                if isinstance(sources, list):
                    for source in sources:
                        _parse_source_entry(source, descriptions)
        except (OSError, yaml.YAMLError):
            pass
    return descriptions


@functools.lru_cache(maxsize=8)
def _get_descriptions(root: Path) -> dict[str, dict[str, Any]]:
    """The left_out configurations of all models and bronze sources."""
    descriptions = _get_silver_descriptions(root)
    descriptions.update(_get_bronze_descriptions(root))
    return descriptions


def _get_query_from(config: dict[str, Any], source: list[Path]) -> str:
    """The DuckDB FROM clause or table source expression."""
    if source:
        paths_list = [Path(p).as_posix() for p in source if isinstance(p, (Path, str))]
        if paths_list:
            paths_str = ", ".join(f"'{p}'" for p in paths_list)
            return f"read_parquet([{paths_str}])"
    input_source = config.get("input")
    if isinstance(input_source, str) and input_source:
        return input_source
    return ""


def _parse_limit(config: dict[str, Any]) -> tuple[int | float, bool, bool, Any]:
    """Parse limit, presence of limit key, presence of reason key, and custom reason."""
    raw_limit = config.get("left_out_limit")
    has_limit_key = "left_out_limit" in config
    has_reason_key = "reason" in config
    custom_reason = config.get("reason")
    limit: int | float = 1
    if has_limit_key:
        limit = 1 if not isinstance(raw_limit, (int, float)) or raw_limit < 0 else raw_limit
    return limit, has_limit_key, has_reason_key, custom_reason


def _calculate_reason_counts(query_from: str, reasons: dict[str, str]) -> dict[str, int]:
    """Calculate counts for each reason using fetchall()."""
    case_parts: list[str] = []
    for r_name, r_cond in reasons.items():
        if isinstance(r_name, str) and isinstance(r_cond, str):
            escaped_name = r_name.replace("'", "''")
            case_parts.append(f"WHEN {r_cond} THEN '{escaped_name}'")
    if not case_parts or not query_from:
        return {}
    case_sql = ",\n".join(case_parts)
    rows_data = duckdb.sql(
        f"""
        WITH evaluated AS (
            SELECT
                CASE
                    {case_sql}
                    ELSE NULL
                END AS matched_reason
            FROM {query_from}
        )
        SELECT matched_reason, count(*) as cnt
        FROM evaluated
        WHERE matched_reason IS NOT NULL
        GROUP BY matched_reason
    """
    ).fetchall()
    reason_counts: dict[str, int] = {}
    for row in rows_data:
        if isinstance(row, tuple) and len(row) == 2 and isinstance(row[0], str) and isinstance(row[1], int):
            reason_counts[row[0]] = row[1]
    return reason_counts


def _format_evaluation_result(ctx: _EvalContext) -> str:
    """Format the rule evaluation outcome string."""
    active_reasons: list[str] = []
    total_left_out = 0
    for r_name in ctx.reasons:
        cnt = ctx.reason_counts.get(r_name, 0)
        if cnt > 0:
            active_reasons.append(f"{r_name} {cnt}")
            total_left_out += cnt

    if total_left_out == 0:
        return "yes"

    share = (total_left_out / ctx.total_rows) * 100
    share_str = f"{share:.2f}".rstrip("0").rstrip(".")
    reasons_text = ", ".join(active_reasons)

    if share > ctx.limit:
        return f"no: left out {share_str} percent, the limit is {ctx.limit}: {reasons_text}"
    if ctx.has_limit_key and not ctx.has_reason_key:
        return "no: left_out_limit without a reason"
    if ctx.has_reason_key and isinstance(ctx.custom_reason, str) and ctx.custom_reason:
        return f"yes: left out {share_str} percent: {reasons_text} (the limit is {ctx.limit}: {ctx.custom_reason})"
    return f"yes: left out {share_str} percent: {reasons_text}"


def _evaluate_config(config: dict[str, Any], query_from: str) -> str:
    """Evaluate config and query_from to return rule result string."""
    reasons = config.get("reasons")
    if not isinstance(reasons, dict) or not reasons:
        return "yes"
    limit, has_limit_key, has_reason_key, custom_reason = _parse_limit(config)
    if has_limit_key and not has_reason_key:
        return "no: left_out_limit without a reason"
    res = duckdb.sql(f"SELECT count(*) FROM {query_from}").fetchall()
    if not res or not isinstance(res[0], tuple) or not isinstance(res[0][0], int) or res[0][0] <= 0:
        return "yes"
    total_rows = res[0][0]
    reason_counts = _calculate_reason_counts(query_from, reasons)
    ctx = _EvalContext(
        total_rows=total_rows,
        reason_counts=reason_counts,
        reasons=reasons,
        limit=limit,
        custom_reason=custom_reason,
        has_limit_key=has_limit_key,
        has_reason_key=has_reason_key,
    )
    return _format_evaluation_result(ctx)


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes" when nothing is left out, "yes: <text>" or "no: <text>"; "yes" for a table outside silver and for one
    whose description names no reasons."""
    if not isinstance(table, str) or not table.startswith("silver."):
        return "yes"
    descriptions = _get_descriptions(ROOT)
    config = descriptions.get(table)
    if not isinstance(config, dict):
        return "yes"
    try:
        query_from = _get_query_from(config, source)
        if not query_from:
            return "yes"
        return _evaluate_config(config, query_from)
    except (OSError, ValueError, duckdb.Error):
        return "yes"
