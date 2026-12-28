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

from functools import cache
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 1  # percent, for a table that states no other


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes" when nothing is left out, "yes: <text>" or "no: <text>"; "yes" for a table outside silver and for one
    whose description names no reasons."""
    said = _descriptions(ROOT).get(table) or {}
    if not said.get("reasons"):
        return "yes"
    if "left_out_limit" in said and not said.get("reason"):
        return "no: left_out_limit without a reason"
    total, counts = _count(source, said["reasons"])
    return _answer(total, counts, said)


def _answer(total: int, counts: dict[str, int], said: dict[str, Any]) -> str:
    """The answer in the words of this rule."""
    left = sum(counts.values())
    if not left:
        return "yes"
    limit = said.get("left_out_limit", LIMIT)
    share = f"{100 * left / total:.2f}".rstrip("0").rstrip(".")
    named = ", ".join(f"{reason} {count}" for reason, count in counts.items() if count)
    if 100 * left > limit * total:
        return f"no: left out {share} percent, the limit is {limit}: {named}"
    own = f" (the limit is {limit}: {said['reason']})" if "left_out_limit" in said else ""
    return f"yes: left out {share} percent: {named}{own}"


def _count(source: list[Path], reasons: dict[str, str]) -> tuple[int, dict[str, int]]:
    """All rows of the files, and the rows of each reason; a row counts for the first condition that it meets."""
    cases = " ".join(f"when {condition} then {place}" for place, condition in enumerate(reasons.values()))
    counts = ", ".join(f"count(*) filter (where place = {place})" for place in range(len(reasons)))
    with duckdb.connect() as db:
        db.read_parquet([str(path) for path in source]).create_view("rows")
        total, *found = db.execute(
            f"select count(*), {counts} from (select case {cases} end as place from rows)"
        ).fetchall()[0]
    return total, dict(zip(reasons, found, strict=True))


@cache
def _descriptions(root: Path) -> dict[str, dict[str, Any]]:
    """What the tables of silver say in `left_out`, by their name; read once for a folder."""
    models = root / "warehouse/models"
    found = {}
    for path in sorted((models / "silver").rglob("*.yml")):
        for model in _read(path).get("models") or []:
            found[f"silver.{model['name']}"] = (model.get("config") or {}).get("meta") or {}
    for path in sorted((models / "bronze").glob("*.yml")):
        for given in _read(path).get("sources") or []:
            if given.get("schema") == "silver":
                found |= {f"silver.{table['name']}": table.get("meta") or {} for table in given.get("tables") or []}
    return {table: meta["left_out"] for table, meta in found.items() if meta.get("left_out")}


def _read(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
