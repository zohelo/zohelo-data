"""The file of each measure in the list: its areas, periods, breakdowns and data files."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

from pyiceberg.expressions import In

from ingestion.common import r2
from warehouse.explorer.measures_file import measures

BLOCKS = "06_published/portal/v1/blocks/"
SEEDS = Path(__file__).resolve().parents[1] / "seeds"
DIMENSIONS = ("gold.dim_geography", "gold.dim_breakdown", "gold.dim_breakdown_slot", "gold.dim_breakdown_member")
LEVELS = {"country": "country", "wojewodztwo": "voivodeship", "powiat": "county", "gmina": "commune"}
LEVEL_ORDER = ("country", "voivodeship", "county", "commune")


def main() -> int:
    """Writes the file of every line of the list of measures and answers 0."""
    catalog = r2.catalog()
    dims = {name: load(catalog, name) for name in DIMENSIONS}
    lines = measures(catalog)
    storage = r2.storage_client()
    bucket = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    for line in lines:
        body = json.dumps(build_block(catalog, dims, line), separators=(",", ":"), ensure_ascii=False)
        storage.put_object(
            Bucket=bucket,
            Key=f"{BLOCKS}{line['block']}.json",
            Body=body.encode("utf-8"),
            ContentType="application/json",
        )
    print(f"{len(lines)} blocks, {len(lines)} written, 0 removed")
    return 0


def load(catalog: Any, name: str, row_filter: Any = None) -> list[dict[str, Any]]:
    """The rows of a table that the filter keeps; all rows when there is no filter."""
    table = catalog.load_table(name)
    found = table.scan() if row_filter is None else table.scan(row_filter=row_filter)
    return found.to_arrow().to_pylist()


def seed(name: str, key: str) -> dict[str, dict[str, str]]:
    """The rows of a seed list of the product, by the column key."""
    with (SEEDS / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return {row[key]: row for row in csv.DictReader(handle)}


def build_block(catalog: Any, dims: dict[str, list[dict[str, Any]]], line: dict[str, Any]) -> dict[str, Any]:
    """The content of the file of one line: its areas, periods, breakdowns and data files."""
    keys = line["keys"]
    rows = load(catalog, line["table"], In("measure_key", keys))
    return {
        "areas": areas(dims["gold.dim_geography"], rows),
        "periods": periods(rows, line["frequency"]),
        "breakdowns": breakdowns(dims, rows),
        "files": files(catalog, line["table"], keys),
    }


def areas(geography: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The places with a value, the country first, then voivodeships, counties and communes, by key."""
    used = {row["geography_key"] for row in rows}
    found = [area(place) for place in geography if place["geography_key"] in used]
    return sorted(found, key=rank)


def area(place: dict[str, Any]) -> dict[str, Any]:
    """One place as the file names it."""
    level = LEVELS.get(place["level_name"], place["level_name"])
    parent = place["wojewodztwo_key"] if level in ("county", "commune") else ""
    return {
        "key": place["geography_key"],
        "name_pl": place["name_pl"],
        "name_en": place["name_en"],
        "level": level,
        "parent": parent,
    }


def rank(area_row: dict[str, Any]) -> tuple[int, str]:
    """The place of an area in the order: the levels one after another, the others last; by key inside."""
    position = LEVEL_ORDER.index(area_row["level"]) if area_row["level"] in LEVEL_ORDER else len(LEVEL_ORDER)
    return position, area_row["key"]


def periods(rows: list[dict[str, Any]], frequency: str) -> list[str]:
    """The periods with a value, the newest last."""
    if frequency != "A":
        raise ValueError(f"the frequency {frequency} has no period form yet")
    return sorted({str(row["date_key"].year) for row in rows})


def breakdowns(dims: dict[str, list[dict[str, Any]]], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One breakdown for every slot that has a code for these rows, with the members that have values."""
    used = {row["breakdown_sk"] for row in rows}
    combos = [entry for entry in dims["gold.dim_breakdown"] if entry["breakdown_sk"] in used]
    found = []
    for slot in dims["gold.dim_breakdown_slot"]:
        column = f"slot_{slot['slot']}_code"
        codes = sorted({entry[column] for entry in combos if entry[column]})
        if codes:
            found.append(breakdown(dims, slot, codes))
    return found


def breakdown(dims: dict[str, list[dict[str, Any]]], slot: dict[str, Any], codes: list[str]) -> dict[str, Any]:
    """The breakdown of one slot: its names, its total and its members with values."""
    name = slot["promoted_to"] or slot["dimension_id"]
    name_en, name_pl = titles(name)
    total = next(
        (row["code"] for row in dims["gold.dim_breakdown_member"] if row["slot"] == slot["slot"] and row["is_total"]),
        "",
    )
    members = [member(dims, name, slot["slot"], code) for code in codes]
    return {"name": name, "name_pl": name_pl, "name_en": name_en, "total": total, "members": members}


def titles(name: str) -> tuple[str, str]:
    """The English and the Polish name of a dimension: from its seed, else the name itself."""
    dimension = seed("dimension", "dimension_key")
    if name not in dimension:
        return name, name
    return dimension[name]["name_en"], dimension[name]["name_pl"]


def member(dims: dict[str, list[dict[str, Any]]], name: str, slot: int, code: str) -> dict[str, str]:
    """One member with its names: from the seed of sex for sex, else the label of its slot."""
    row = next(entry for entry in dims["gold.dim_breakdown_member"] if entry["slot"] == slot and entry["code"] == code)
    if name == "sex":
        sex = seed("sex", "sex_key")[row["conformed_key"]]
        return {"key": code, "name_pl": sex["name_pl"], "name_en": sex["name_en"]}
    return {"key": code, "name_pl": row["label"], "name_en": row["label"]}


def files(catalog: Any, table: str, keys: list[str]) -> list[dict[str, Any]]:
    """The data files of the table that hold the values of these measures, with their sizes."""
    bucket = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    tasks = catalog.load_table(table).scan(row_filter=In("measure_key", keys)).plan_files()
    return [
        {"key": task.file.file_path.removeprefix(f"s3://{bucket}/"), "bytes": task.file.file_size_in_bytes}
        for task in tasks
    ]
