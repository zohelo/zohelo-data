"""Earlier values of the main series from the original files in the Archive (KITS-002), started by hand."""

from __future__ import annotations

from collections import defaultdict
import gzip
import json
from typing import Any
import zlib

from botocore.exceptions import ClientError

from ingestion.common.r2 import archive_key, landing_objects, req, s3
from warehouse.first_values import keep

Key = tuple[str, str, str]
DIMENSIONS = ("freq", "unit", "s_adj", "na_item", "geo")
ROW_NAMES = ("freq", "unit", "na_item", "s_adj")


def _day(stamp: str) -> str:
    """The day of a version stamp: 20261001T060000Z gives 2026-10-01."""
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"


def _dataset(code: str) -> str:
    """The dataset of a series code: eurostat:NAMQ_10_GDP:CLV_PCH_SM:B1GQ gives namq_10_gdp."""
    return code.split(":")[1].lower()


def _groups(entries: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """The series with a reader, by (source, dataset), so that one dataset is read once."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        if "row" in entry:
            groups[entry["source"], _dataset(entry["code"])].append(entry)
    return groups


def _in_dataset(item: dict[str, Any], dataset: str) -> bool:
    """Whether a Landing file is data of the dataset, by its snapshot paths."""
    return any(path["area"] == "data" and path["entity"] == dataset for path in item.get("snapshot_paths") or [])


def _items(client: Any, bucket: str, source: str, dataset: str) -> list[dict[str, Any]]:
    """The Landing files of a source that hold data of the dataset."""
    meta = landing_objects(client, bucket, source)
    return [item for item in meta.values() if _in_dataset(item, dataset)]


def _values(text: str, entry: dict[str, Any]) -> dict[Key, float]:
    """The values of one series in the text of a Eurostat file, for Poland; ":" is no value."""
    head, *lines = text.splitlines()
    periods = [name.strip() for name in head.split("\t")[1:]]
    wanted = dict(zip(ROW_NAMES, entry["row"], strict=True))
    values: dict[Key, float] = {}
    for line in (row for row in lines if row.strip()):
        dims_text, *cells = line.split("\t")
        dims = dict(zip(DIMENSIONS, dims_text.split(","), strict=True))
        if dims["geo"] != keep.AREA or any(dims[name] != wanted[name] for name in ROW_NAMES):
            continue
        for period, cell in zip(periods, cells, strict=True):
            words = cell.split()
            if words and words[0] != ":":
                values[entry["code"], keep.AREA, period] = float(words[0])
    return values


def _file(client: Any, bucket: str, source: str, item: dict[str, Any], group: list[dict[str, Any]]) -> dict[str, Any]:
    """One original file as history reads it: its day, its digest and its values; raises when it cannot be read."""
    key = item["key"] if item.get("present") else archive_key(source, item["sha256"], item["key"])
    text = gzip.decompress(client.get_object(Bucket=bucket, Key=key)["Body"].read()).decode("utf-8")
    values: dict[Key, float] = {}
    for entry in group:
        values.update(_values(text, entry))
    return {"seen": _day(item["ingested"]), "raw_sha256": item["sha256"], "values": values}


def _first_kept(kept: list[dict[str, Any]]) -> dict[Key, dict[str, Any]]:
    """The earliest kept row of each series, area and period."""
    first: dict[Key, dict[str, Any]] = {}
    for row in kept:
        key = (row["series"], row["area"], row["period"])
        if key not in first or row["seen"] < first[key]["seen"]:
            first[key] = row
    return first


def _rows(key: Key, line: list[tuple[str, float, str]], kept: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The rows of one value line: each ends on the next change, the last one on the first kept row."""
    if kept and line and line[-1][1] == kept["value"]:
        line = line[:-1]
    ends = [seen for seen, _value, _sha in line[1:]] + [kept["seen"] if kept else ""]
    return [
        {
            "series": key[0],
            "area": key[1],
            "period": key[2],
            "value": value,
            "seen": seen,
            "replaced": end,
            "raw_sha256": sha,
        }
        for (seen, value, sha), end in zip(line, ends, strict=True)
    ]


def history(files: list[dict[str, Any]], kept: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows to add, in the form of keep's rows (series, area, period, value, seen, replaced, raw_sha256). files:
    {"seen": "2026-10-01", "raw_sha256": "...", "values": {(series, area, period): value}}, in any order. A row begins
    with the first file that has the value and ends with the first later file that has another one. Only what was seen
    before the first kept row of a series, area and period is added, and the last of these rows ends on the day of that
    kept row. A last row with the same value as the kept one is left out; then the row before it ends on that day."""
    first = _first_kept(kept)
    lines: dict[Key, list[tuple[str, float, str]]] = defaultdict(list)
    for file in sorted(files, key=lambda file: file["seen"]):
        for key, value in file["values"].items():
            if key in first and file["seen"] >= first[key]["seen"]:
                continue
            if not lines[key] or lines[key][-1][1] != value:
                lines[key].append((file["seen"], value, file["raw_sha256"]))
    return [row for key, line in lines.items() for row in _rows(key, line, first.get(key))]


def main() -> int:
    """Reads the files of the series with "row" in series.yaml and writes the rows by keep.write. Answers 0.

    The files: r2.landing_objects(client, STORAGE_LANDING_BUCKET_NAME, "eurostat"), area "data", entity = the dataset of
    the code in small or capital letters ("eurostat:NAMQ_10_GDP:..." -> namq_10_gdp); read at r2.archive_key, or at
    their own key while they are "present". seen is the day of "ingested". A file is the TSV of Eurostat, packed with
    gzip: "freq,unit,s_adj,na_item,geo\\TIME_PERIOD", then the periods; a value may have a flag behind it ("3.7 p"),
    ":" is no value. A file that cannot be read is named and the others are used. At the end one notice "first values
    filled" with {"files": used, "unreadable": [keys], "added": rows, "no reader": [sources of series without
    "row"]}."""
    entries = keep.series()
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    files: list[dict[str, Any]] = []
    unreadable: list[str] = []
    for (source, dataset), group in _groups(entries).items():
        for item in _items(client, bucket, source, dataset):
            try:
                files.append(_file(client, bucket, source, item, group))
            except (ClientError, EOFError, OSError, ValueError, zlib.error):
                unreadable.append(item["key"])
    rows = history(files, keep.held())
    keep.write(rows, [])
    no_reader = sorted({entry["source"] for entry in entries if "row" not in entry})
    report = {"files": len(files), "unreadable": unreadable, "added": len(rows), "no reader": no_reader}
    print(f"first values filled: {json.dumps(report, separators=(',', ':'))}")
    return 0
