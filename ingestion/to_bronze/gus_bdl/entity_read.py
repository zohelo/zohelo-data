"""Small answers about the files to load; nothing here writes."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from typing import Any

import pyarrow as pa

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import req, s3

REJECTED_COLUMN = "dataset_id"  # rejected-files table predates the shared "entity" name

VARIABLES = ("silver", "bdl_variables")

EMPTY = "empty: every part of the download has no rows (published without data)"


def recipe(parts: list[dict[str, Any]]) -> str:
    return sha256("\n".join(sorted(p["sha256"] for p in parts)).encode()).hexdigest()


def variables(cat) -> dict[str, pa.Table]:
    """silver.bdl_variables per subgroup: (dimension_key, variable_id)."""
    table = bf.retry(lambda: cat.load_table(VARIABLES), "variables")
    data = table.scan(selected_fields=("subgroup_id", "dimension_key", "variable_id")).to_arrow()
    out: dict[str, list[dict]] = defaultdict(list)
    for row in data.to_pylist():
        out[row["subgroup_id"]].append({"dimension_key": row["dimension_key"], "variable_id": row["variable_id"]})
    schema = pa.schema([("dimension_key", pa.string()), ("variable_id", pa.int64())])
    return {
        k: pa.Table.from_pylist(
            sorted(v, key=lambda r: (r["dimension_key"] or "", r["variable_id"] or 0)), schema=schema
        )
        for k, v in out.items()
    }


def silver_tag(model: str, mapping: pa.Table | None) -> str:
    """<model digest 6><mapping digest 6>: a changed SQL model redoes every subgroup; a
    changed variable mapping redoes only that subgroup and is a normal refresh, not a rebuild."""
    rows = json.dumps(mapping.to_pylist() if mapping is not None else [], sort_keys=True)
    return sha256(model.encode()).hexdigest()[:6] + sha256(rows.encode()).hexdigest()[:6]


def refused_keys(cat, rejected_id: tuple[str, str], create: bool) -> set[str]:
    """Keys recorded as rejected: a part's Landing SHA-256 (decoder) or <recipe>.<tag> (Silver)."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        table = bf.rejected_table(cat, rejected_id, REJECTED_COLUMN) if create else cat.load_table(rejected_id)
    except NoSuchTableError:
        return set()
    if table.current_snapshot() is None:
        return set()
    rows = table.scan(selected_fields=("raw_sha256", "error")).to_arrow().to_pylist()
    # Empty exports were rejected by the earlier loader; an empty part is valid, not a refusal.
    return {r["raw_sha256"] for r in rows if not str(r.get("error") or "").startswith("BDL export has no rows")}


def empty_keys(cat, rejected_id: tuple[str, str]) -> set[str]:
    """Recipes of downloads whose every part is empty (recorded with EMPTY): no entity, not a refusal."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        table = cat.load_table(rejected_id)
    except NoSuchTableError:
        return set()
    if table.current_snapshot() is None:
        return set()
    rows = table.scan(selected_fields=("raw_sha256", "error")).to_arrow().to_pylist()
    return {r["raw_sha256"] for r in rows if r.get("error") == EMPTY}


def coverage_rows(p: dict[str, Any]) -> list[dict[str, Any]]:
    """gold.coverage rows: every BDL subgroup with variables (the subjects tree) vs Landing and the tables."""
    from ingestion.common import coverage
    from ingestion.to_landing.gus_bdl.web_export import TREE_KEY

    try:
        tree = json.loads(s3().get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=TREE_KEY)["Body"].read())
        names = {s["id"]: s.get("name") for s in tree["subjects"] if s.get("hasVariables")}
    except Exception:  # no tree yet: the landed subgroups are the list
        names = {}
    return coverage.rows(
        "gus_bdl",
        names,
        p["expected"],
        p["expected_silver"],
        p["bronze"],
        p["silver"],
        landed=p["landed"],
        rejected=set(p["rejected"]),
        without_data=set(p["no_data"]),
    )
