"""Adds up the counts of reads that the door wrote (CAT-009): per name, kind of reader and day, in a table."""

from __future__ import annotations

from datetime import UTC, datetime
import json
import os
from typing import Any

import pyarrow as pa
from pyiceberg.catalog import Catalog
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.schema import Schema
from pyiceberg.types import LongType, NestedField, StringType

from ingestion.common import r2

TABLE = "meta.catalogue_read"
PREFIX = "_control/reads/"
LAKE = "STORAGE_LAKEHOUSE_BUCKET_NAME"
SCHEMA = Schema(
    NestedField(1, "name", StringType()),
    NestedField(2, "reader", StringType()),
    NestedField(3, "day", StringType()),
    NestedField(4, "reads", LongType()),
)
ARROW = pa.schema([("name", pa.string()), ("reader", pa.string()), ("day", pa.string()), ("reads", pa.int64())])


def rows(catalog: Catalog) -> list[dict[str, Any]]:
    """All rows of the table, [] when it does not exist."""
    try:
        table = catalog.load_table(TABLE)
    except NoSuchTableError:
        return []
    return table.scan().to_arrow().to_pylist()


def added(counts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows of the table for these file contents: one per name, reader and day, sorted by them."""
    totals: dict[tuple[str, str, str], int] = {}
    for count in counts:
        key = (count["name"], count["reader"], count["day"])
        totals[key] = totals.get(key, 0) + 1
    return [
        {"name": name, "reader": reader, "day": day, "reads": reads}
        for (name, reader, day), reads in sorted(totals.items())
    ]


def listed(client: Any, bucket: str) -> list[str]:
    """The keys of all read counts in the bucket."""
    keys: list[str] = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        keys.extend(entry["Key"] for entry in page.get("Contents", []))
    return keys


def write(catalog: Catalog, found: list[dict[str, Any]]) -> None:
    """Appends the rows to the table, which is made with its group when they are missing."""
    catalog.create_namespace_if_not_exists("meta")
    table = catalog.create_table_if_not_exists(TABLE, schema=SCHEMA)
    table.append(pa.Table.from_pylist(found, schema=ARROW))


def main(today: str = "") -> int:
    """Adds the counts of the days before today to the table and removes their files; answers 0."""
    today = today or datetime.now(UTC).date().isoformat()
    catalog = r2.catalog()
    client = r2.storage_client()
    bucket = os.environ[LAKE]
    counted = {row["day"] for row in rows(catalog)}
    fresh: list[dict[str, Any]] = []
    stale: list[str] = []
    for key in listed(client, bucket):
        count = json.loads(client.get_object(Bucket=bucket, Key=key)["Body"].read())
        if count["day"] >= today:
            continue
        if count["day"] not in counted:
            fresh.append(count)
        stale.append(key)
    if fresh:
        write(catalog, added(fresh))
    for key in stale:
        client.delete_object(Bucket=bucket, Key=key)
    print(f"{len(fresh)} reads added")
    return 0
