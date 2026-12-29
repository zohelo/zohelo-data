"""The list as one light file for the screens (CAT-005): written to the lakehouse bucket, at most 1 MB compressed."""

from __future__ import annotations

from datetime import UTC, datetime
import gzip
import json
import os
from typing import Any

from ingestion.common import r2
from warehouse.catalogue import reads

FILE = "06_published/portal/v1/catalogue.json"
LIMIT = 1_000_000
DROPPED = ("key", "written", "details")


def entry_of(row: dict[str, Any]) -> dict[str, Any]:
    """One entry of the file: the row without its key and time, its details beside the other names."""
    entry = {name: value for name, value in row.items() if name not in DROPPED and value != ""}
    return entry | json.loads(row["details"] or "{}")


def light_file(entries: list[dict[str, Any]], steps: list[tuple[str, str]], made: str) -> dict[str, Any]:
    """The file as a dict: "made", "entries" in the order of their keys, and "steps" in the order of the alphabet."""
    ordered = sorted(entries, key=lambda row: row["key"])
    listed = [list(pair) for pair in sorted(steps)]
    return {"made": made, "entries": [entry_of(row) for row in ordered], "steps": listed}


def encode(content: dict[str, Any]) -> bytes:
    """The content as plain JSON in bytes."""
    return json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def packed(body: bytes) -> int:
    """The size of the body compressed with gzip, in bytes."""
    return len(gzip.compress(body))


def store(body: bytes) -> int:
    """Writes the body to the lakehouse bucket and answers 0."""
    r2.storage_client().put_object(
        Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"],
        Key=FILE,
        Body=body,
        ContentType="application/json",
    )
    return 0


def reads_of(entries: list[dict[str, Any]], counted: list[dict[str, Any]], today: str) -> None:
    """Gives each table and KPI entry its sentence of reads, where there is one."""
    for entry in entries:
        if entry["kind"] not in ("table", "kpi"):
            continue
        name = entry["name"] if entry["kind"] == "table" else f"kpi:{entry['name']}"
        text = reads.sentence(name, counted, today)
        if text:
            entry["reads"] = text


def main(now: str = "") -> int:
    """Writes the list as one light file; answers 1 when it is too large even without columns."""
    made = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    catalog = r2.catalog()
    entries = catalog.load_table("meta.catalogue_entry").scan().to_arrow().to_pylist()
    links = catalog.load_table("meta.catalogue_link").scan().to_arrow().to_pylist()
    reads_of(entries, reads.rows(catalog), made[:10])
    steps = [(link["from_name"], link["to_name"]) for link in links]
    content = light_file(entries, steps, made)
    body = encode(content)
    size = packed(body)
    if size <= LIMIT:
        return store(body)
    print(f"::warning::catalogue: {size / 1_000_000:.1f} MB, columns left out")
    content["entries"] = [entry for entry in content["entries"] if entry["kind"] != "column"]
    body = encode(content)
    size = packed(body)
    if size <= LIMIT:
        return store(body)
    print(f"::error::catalogue: {size / 1_000_000:.1f} MB without columns, not written")
    return 1
