"""The file of each measure in the list: its names, areas, periods, breakdowns, limits and data files."""

from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from pyiceberg.expressions import In

from ingestion.common import r2
from warehouse.explorer.measures_file import measures

BLOCKS = "06_published/portal/v1/blocks/"
MARKS = "_control/explorer_blocks.json"
SEEDS = Path(__file__).resolve().parents[1] / "seeds"
KPI_SEEDS = Path(__file__).resolve().parents[1] / "seed_rows" / "kpi"
DIMENSIONS = (
    "gold.dim_geography",
    "gold.dim_breakdown",
    "gold.dim_breakdown_slot",
    "gold.dim_breakdown_member",
    "gold.bridge_kpi_measure",
    "meta.catalogue_entry",
)
LEVELS = {"country": "country", "wojewodztwo": "voivodeship", "powiat": "county", "gmina": "commune"}
LEVEL_ORDER = ("country", "voivodeship", "county", "commune")


def main() -> int:
    """Writes the files of the lines that changed, removes those of the lines gone, and answers 0."""
    catalog = r2.catalog()
    dims = {name: load(catalog, name) for name in DIMENSIONS}
    lines = measures(catalog)
    storage = r2.storage_client()
    bucket = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    marks = read_marks(storage, bucket)
    written = 0
    for line in lines:
        found = files(catalog, line["table"], list(line["keys"]))
        mark = fingerprint(line, found)
        if marks.get(line["block"]) != mark:
            put_json(storage, bucket, f"{BLOCKS}{line['block']}.json", build_block(catalog, dims, line, found))
            marks[line["block"]] = mark
            written += 1
    removed = remove_gone(storage, bucket, marks, {line["block"] for line in lines})
    put_json(storage, bucket, MARKS, marks)
    print(f"{len(lines)} blocks, {written} written, {removed} removed")
    return 0


def read_marks(storage: Any, bucket: str) -> dict[str, str]:
    """The mark of each block at its last write; none before the first build."""
    try:
        body = storage.get_object(Bucket=bucket, Key=MARKS)["Body"].read()
    except storage.exceptions.NoSuchKey:
        return {}
    return json.loads(body)


def fingerprint(line: dict[str, Any], found: list[dict[str, Any]]) -> str:
    """The sha256 of the line without the days of its checks, and of its data files."""
    kept = {name: value for name, value in line.items() if name != "keys"}
    kept["keys"] = {key: {n: v for n, v in item.items() if n != "checked"} for key, item in line["keys"].items()}
    text = json.dumps({"line": kept, "files": found}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def put_json(storage: Any, bucket: str, key: str, value: Any) -> None:
    """Writes a value as plain JSON to a key of the bucket."""
    body = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    storage.put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"), ContentType="application/json")


def remove_gone(storage: Any, bucket: str, marks: dict[str, str], current: set[str]) -> int:
    """Removes the file and the mark of each block that is no longer in the list; answers how many."""
    gone = sorted(set(marks) - current)
    for block in gone:
        storage.delete_object(Bucket=bucket, Key=f"{BLOCKS}{block}.json")
        del marks[block]
    return len(gone)


def load(catalog: Any, name: str, row_filter: Any = None) -> list[dict[str, Any]]:
    """The rows of a table that the filter keeps; all rows when there is no filter."""
    table = catalog.load_table(name)
    found = table.scan() if row_filter is None else table.scan(row_filter=row_filter)
    return found.to_arrow().to_pylist()


def seed(name: str, key: str) -> dict[str, dict[str, str]]:
    """The rows of a seed list of the product, by the column key."""
    with (SEEDS / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return {row[key]: row for row in csv.DictReader(handle)}


def build_block(
    catalog: Any,
    dims: dict[str, list[dict[str, Any]]],
    line: dict[str, Any],
    found: list[dict[str, Any]],
) -> dict[str, Any]:
    """The content of the file of one line: its names, areas, periods, breakdowns, limits and data files."""
    keys = list(line["keys"])
    rows = load(catalog, line["table"], In("measure_key", keys))
    return {
        **names(dims, line),
        "areas": areas(dims["gold.dim_geography"], rows),
        "periods": periods(rows, line["frequency"]),
        "breakdowns": breakdowns(dims, rows),
        "limits": limits(dims, rows, line["frequency"]),
        "keys": ratios(dims, line),
        "combinations": combinations(dims, rows),
        "files": found,
    }


def names(dims: dict[str, list[dict[str, Any]]], line: dict[str, Any]) -> dict[str, Any]:
    """The names of a line: its measure, publisher, day of loading, definitions, link and terms."""
    found = next(row for row in dims["meta.catalogue_entry"] if row["name"] == line["id"])
    return {
        "measure": line["id"],
        "publisher": line["publisher"],
        "loaded": max(str(item["checked"]) for item in line["keys"].values()),
        "definition_pl": kpi_definition(line["id"]),
        "definition_en": found["description"],
        "link": found["link"],
        "terms": found["terms"],
    }


def kpi_definition(key: str) -> str:
    """The Polish definition of a KPI of the lists of the product; "" for a measure."""
    for path in sorted(KPI_SEEDS.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["kpi_key"] == key:
                    return row["definition_pl"]
    return ""


def ratios(dims: dict[str, list[dict[str, Any]]], line: dict[str, Any]) -> dict[str, float]:
    """Each measure key of the line with the number its values are multiplied by; 1 when the bridge gives none."""
    given = {
        row["measure_key"]: row["ratio"] for row in dims["gold.bridge_kpi_measure"] if row["kpi_key"] == line["id"]
    }
    return {key: 1.0 if given.get(key) is None else float(given[key]) for key in line["keys"]}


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


def period_of(row: dict[str, Any]) -> str:
    """The period of one value of the annual frequency: its year."""
    return str(row["date_key"].year)


def periods(rows: list[dict[str, Any]], frequency: str) -> list[str]:
    """The periods with a value, the newest last."""
    if frequency != "A":
        raise ValueError(f"the frequency {frequency} has no period form yet")
    return sorted({period_of(row) for row in rows})


def limits(dims: dict[str, list[dict[str, Any]]], rows: list[dict[str, Any]], frequency: str) -> dict[str, list[str]]:
    """Each member without a value in the first or the last period of the measure, with its own first and last."""
    whole = periods(rows, frequency)
    if not whole:
        return {}
    spans: dict[str, list[str]] = {}
    found = combinations(dims, rows)
    for row in rows:
        for name, code in found[str(row["breakdown_sk"])].items():
            spans.setdefault(f"{name}={code}", []).append(period_of(row))
    return {
        key: [min(values), max(values)]
        for key, values in spans.items()
        if min(values) != whole[0] or max(values) != whole[-1]
    }


def combinations(dims: dict[str, list[dict[str, Any]]], rows: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Every breakdown of the rows as text to its members, by the names of the breakdowns."""
    used = {row["breakdown_sk"] for row in rows}
    names_by_slot = {
        slot["slot"]: slot["promoted_to"] or slot["dimension_id"] for slot in dims["gold.dim_breakdown_slot"]
    }
    found: dict[str, dict[str, str]] = {}
    for entry in dims["gold.dim_breakdown"]:
        if entry["breakdown_sk"] in used:
            picked = {
                names_by_slot[number]: entry[f"slot_{number}_code"]
                for number in names_by_slot
                if entry[f"slot_{number}_code"]
            }
            found[str(entry["breakdown_sk"])] = picked
    return found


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
