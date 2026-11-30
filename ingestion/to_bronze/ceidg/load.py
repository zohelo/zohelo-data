#!/usr/bin/env python3
"""CEIDG bronze.load: every Landing copy of the counts → bronze.ceidg_counts.

The Landing file (ingestion/to_landing/ceidg/) is one JSON document of the 102 reduced API answers of one read:
``{"api", "read_started", "reduced", "answers": [{"area", "status", "http", "count", "query"}]}``. One Bronze row per
answer, values as text. Each copy is a snapshot of the register on its read day, so every copy is loaded, not only
the newest (``all_versions``; the table is the history of the counts).

A document that is not that shape rejects the file into bronze.ceidg_rejected_files (never guessed): another set of
keys, an area or status outside the extractor's lists, an area x status answered twice or missing, an HTTP status
other than 200 and 204, a count that is not a non-negative integer on a 200 answer or present on a 204 answer, or a
204 for an area's all-status query (the voivodeship name was not recognised, so no count is known).
"""

from __future__ import annotations

import json
from typing import Any

import pyarrow as pa

from ingestion.common import bulk_bronze
from ingestion.to_landing.ceidg import extract

SOURCE = "ceidg"
TABLE = "ceidg_counts"
REJECTED = "ceidg_rejected_files"
VALUE_COLUMNS = ["area_code", "status_code", "http_status", "entry_count", "query", "read_started"]
COLUMNS = [
    ("entity", "VARCHAR"),
    *[(c, "VARCHAR") for c in VALUE_COLUMNS],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),  # position of the answer in the document, from 1
]
ARROW = bulk_bronze.arrow_schema(COLUMNS)
DOC_KEYS = {"api", "read_started", "reduced", "answers"}
ANSWER_KEYS = {"area", "status", "http", "count", "query"}


def rows(doc: Any) -> list[dict[str, Any]]:
    if not isinstance(doc, dict) or set(doc) != DOC_KEYS or not isinstance(doc["answers"], list):
        raise ValueError(f"not a CEIDG counts document: keys {sorted(doc) if isinstance(doc, dict) else type(doc)}")
    expected = {(q["area"], q["status"]) for q in extract.queries()}
    seen: set[tuple[str, str]] = set()
    out = []
    for n, answer in enumerate(doc["answers"], start=1):
        if not isinstance(answer, dict) or set(answer) != ANSWER_KEYS:
            raise ValueError(f"answer {n}: unexpected keys {str(answer)[:200]}")
        key = (answer["area"], answer["status"])
        if key not in expected:
            raise ValueError(f"answer {n}: unknown area or status {key}")
        if key in seen:
            raise ValueError(f"answer {n}: {key} answered twice")
        seen.add(key)
        http, count = answer["http"], answer["count"]
        if http == 200:
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError(f"answer {n}: {key} HTTP 200 without a non-negative integer count")
        elif http == 204:
            if count is not None:
                raise ValueError(f"answer {n}: {key} HTTP 204 with a count")
            if answer["status"] == extract.ALL:
                raise ValueError(f"answer {n}: {key} area total answered 204 (filter not recognised)")
        else:
            raise ValueError(f"answer {n}: {key} HTTP {http}")
        out.append(
            {
                "area_code": answer["area"],
                "status_code": answer["status"],
                "http_status": str(http),
                "entry_count": None if count is None else str(count),
                "query": answer["query"],
                "read_started": doc["read_started"],
                "source_row_number": n,
            }
        )
    if seen != expected:
        raise ValueError(f"answers missing: {sorted(expected - seen)[:5]}")
    return out


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    found = rows(json.loads(body))
    base = bulk_bronze.provenance(receipt)
    data = {c: [base[c]] * len(found) for c in ("entity", "raw_sha256", "source_version", "ingested_at")}
    for column in (*VALUE_COLUMNS, "source_row_number"):
        data[column] = [r[column] for r in found]
    return pa.Table.from_pydict({n: data[n] for n, _ in COLUMNS}, schema=ARROW)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: one document of about 20 KB a read."""
    del budget_minutes
    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        COLUMNS,
        decode,
        "counts",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        all_versions=True,
        specs=[{"entity": extract.ENTITY}],
    )
