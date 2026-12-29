"""Take out the tables and original files of each source, with a description of their columns.

Started by hand: python -m ops.runs.take_out <folder> [<source> ...]
Writes <folder>/<source>/tables/<group>.<name>.parquet for every table of the source that exists,
<folder>/<source>/originals/ with every original file and its receipt, and <folder>/<source>/description.csv.
A file that is there already is not written again, so a run that stopped goes on.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from pyiceberg.exceptions import NoSuchTableError
import yaml

from ingestion.common.r2 import catalog, req, s3, sources

GROUPS = ("bronze", "silver", "gold")
ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "warehouse" / "models"


def take(source: str, folder: Path) -> None:
    """Write the tables, originals and description of one source into the folder."""
    config = sources()[source]
    base = folder / source
    base.mkdir(parents=True, exist_ok=True)
    write_tables(base, config)
    copy_originals(source, base / "originals")
    write_description(base)


def write_tables(base: Path, config: dict[str, Any]) -> None:
    """Write every table of the source that exists in the catalog."""
    tables = base / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    for group in GROUPS:
        for name in config.get(group, []):
            write_table(name, tables / f"{name}.parquet")


def write_table(name: str, path: Path) -> None:
    """Write one table as a Parquet file, in parts, unless it is there already or does not exist."""
    if path.exists():
        return
    try:
        reader = catalog().load_table(name).scan().to_arrow_batch_reader()
    except NoSuchTableError:
        return
    with pq.ParquetWriter(path, reader.schema) as writer:
        for batch in reader:
            writer.write_batch(batch)


def copy_originals(source: str, target: Path) -> None:
    """Copy every original file of the source, with its receipt, from the landing bucket."""
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    prefix = f"01_landing/{source}/snapshot/"
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            path = target / obj["Key"][len(prefix) :]
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            body = client.get_object(Bucket=bucket, Key=obj["Key"])["Body"]
            with path.open("wb") as handle:
                for block in body.iter_chunks():
                    handle.write(block)


def descriptions() -> dict[tuple[str, str], str]:
    """The column descriptions of the models, by model name and column name."""
    found: dict[tuple[str, str], str] = {}
    for path in sorted(MODELS.rglob("*.yml")):
        body = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for model in body.get("models", []):
            for column in model.get("columns", []):
                found[(model["name"], column["name"])] = column.get("description") or ""
    return found


def write_description(base: Path) -> None:
    """Write one row per column of the tables of the source, unless the file is there already."""
    path = base / "description.csv"
    if path.exists():
        return
    known = descriptions()
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["table", "column", "type", "description"])
        for table in sorted((base / "tables").glob("*.parquet")):
            name = table.stem
            model = name.split(".", 1)[-1]
            schema = pq.read_schema(table)
            for column, kind in zip(schema.names, schema.types, strict=True):
                writer.writerow([name, column, str(kind), known.get((model, column), "")])


def count(base: Path) -> tuple[int, int]:
    """The number of tables and of original files (not receipts) of the source in the folder."""
    tables = len(list((base / "tables").glob("*.parquet")))
    originals = [
        path for path in (base / "originals").rglob("*") if path.is_file() and not path.name.endswith(".receipt.json")
    ]
    return tables, len(originals)


def main(argv: list[str] | None = None) -> int:
    """Take out the given sources, or all of them, and print the counts of each."""
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("sources", nargs="*")
    args = parser.parse_args(argv)
    for source in args.sources or sorted(sources()):
        take(source, args.folder)
        tables, files = count(args.folder / source)
        print(f"{source}: {tables} tables, {files} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
