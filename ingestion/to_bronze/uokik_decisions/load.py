#!/usr/bin/env python3
"""UOKiK decisions bronze.load: the newest landed export of the view → bronze.uokik_decisions_entries.

A Landing file is the owner's manual export of the Lotus Domino view ``WWW-wszystkie`` of
https://decyzje.uokik.gov.pl/bp/dec_prez.nsf (``?ReadViewEntries&OutputFormat=JSON&ExpandView``; D43 manual drop, O48).
One Bronze row per view entry, source-shaped and as exported: the entry's ``@position`` (``n`` = subject-area category,
``n.m`` = year, ``n.m.k`` = decision), ``@unid``, ``@noteid``, ``@siblings``, ``@children``, ``@descendants``, its one
filled cell (column number, column name, text as exported, Domino pass-thru brackets and HTML included) and the view's
``@timestamp`` and ``@toplevelentries``. The decision cell names the parties (a party can be a natural person): it
stays in Bronze, in the private lake bucket; Silver keeps only the public index fields (O48).

A file of another shape is rejected whole into bronze.uokik_decisions_rejected_files, and the reason never quotes a
cell: other top-level keys, an entry key or cell kind not seen in the export of 30 Nov 2026, an entry with no or two
filled cells, a decision without ``@unid`` or a category or year with one, a depth beyond three, or counts that do not
add up (categories vs ``@toplevelentries``; the decisions of each category and of each year vs their ``@descendants``).
Shared loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from collections import Counter
import json
from typing import Any

import pyarrow as pa

from ingestion.common import bulk_bronze

SOURCE = "uokik_decisions"
TABLE = "uokik_decisions_entries"
TOP_KEYS = {"@timestamp", "@toplevelentries", "viewentry"}
ENTRY_KEYS = {  # by depth, as in the export of 30 Nov 2026 (Dev probe 46453249879)
    1: {"@position", "@noteid", "@siblings", "@children", "@descendants", "entrydata"},
    2: {"@position", "@noteid", "@siblings", "@children", "@descendants", "entrydata"},
    3: {"@position", "@noteid", "@siblings", "@unid", "entrydata"},
}
COLUMN_KEYS = {"@columnnumber", "@name", "@category", "text"}  # @category: "true" on the category and year columns
COLUMNS = [
    ("entity", "VARCHAR"),
    ("position", "VARCHAR"),
    ("unid", "VARCHAR"),
    ("noteid", "VARCHAR"),
    ("siblings", "VARCHAR"),
    ("children", "VARCHAR"),
    ("descendants", "VARCHAR"),
    ("column_number", "VARCHAR"),
    ("column_name", "VARCHAR"),
    ("cell", "VARCHAR"),
    ("view_timestamp", "VARCHAR"),
    ("toplevel_entries", "VARCHAR"),
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),
]


def text(value: Any) -> str | None:
    return None if value is None else str(value)


def entry_row(n: int, entry: dict[str, Any]) -> dict[str, Any]:
    """One view entry as text; a shape not seen before is a ValueError that names keys and counts only."""
    position = str(entry.get("@position", ""))
    parts = position.split(".")
    depth = len(parts)
    if not all(p.isdigit() for p in parts) or depth not in ENTRY_KEYS:
        raise ValueError(f"entry {n}: position of depth {depth} or not numeric")
    unknown = set(entry) - ENTRY_KEYS[depth]
    if unknown:
        raise ValueError(f"entry {n} (depth {depth}): unknown keys {sorted(unknown)}")
    if bool(entry.get("@unid")) != (depth == 3):
        raise ValueError(f"entry {n} (depth {depth}): @unid {'missing' if depth == 3 else 'present'}")
    filled = []
    for column in entry.get("entrydata", []):
        if set(column) - COLUMN_KEYS:
            raise ValueError(f"entry {n}: cell kinds {sorted(set(column) - COLUMN_KEYS)}")
        value = (column.get("text") or {}).get("0")
        if value is not None and str(value).strip():
            filled.append((column, str(value)))
    if len(filled) != 1:
        raise ValueError(f"entry {n} (depth {depth}): {len(filled)} filled cells")
    column, cell = filled[0]
    return {
        "position": position,
        "unid": text(entry.get("@unid")),
        "noteid": text(entry.get("@noteid")),
        "siblings": text(entry.get("@siblings")),
        "children": text(entry.get("@children")),
        "descendants": text(entry.get("@descendants")),
        "column_number": text(column.get("@columnnumber")),
        "column_name": text(column.get("@name")),
        "cell": cell,
    }


def check_counts(rows: list[dict[str, Any]], toplevel: str | None) -> None:
    """Categories vs @toplevelentries, decisions per category and per year vs their @descendants."""
    stated = {r["position"]: int(r["descendants"] or -1) for r in rows if r["unid"] is None}
    found: Counter = Counter()
    for r in rows:
        if r["unid"] is not None:
            parts = r["position"].split(".")
            found[parts[0]] += 1
            found[".".join(parts[:2])] += 1
    categories = [p for p in stated if "." not in p]
    if toplevel is None or int(toplevel) != len(categories):
        raise ValueError(f"{len(categories)} categories, @toplevelentries {toplevel}")
    if not found:
        raise ValueError("export without decisions")
    off = [p for p in set(stated) | set(found) if stated.get(p) != found.get(p, 0)]
    if off:
        raise ValueError(
            f"{len(off)} categories or years whose decisions differ from @descendants, e.g. {sorted(off)[:3]}"
        )


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    doc = json.loads(body)
    if not isinstance(doc, dict) or set(doc) != TOP_KEYS:
        raise ValueError(f"top-level keys {sorted(doc) if isinstance(doc, dict) else type(doc).__name__}")
    entries = doc["viewentry"]
    rows = [entry_row(n, entry) for n, entry in enumerate(entries, start=1)]
    check_counts(rows, text(doc.get("@toplevelentries")))
    base = bulk_bronze.provenance(receipt)
    view = {"view_timestamp": text(doc.get("@timestamp")), "toplevel_entries": text(doc.get("@toplevelentries"))}
    out = [{**base, **row, **view, "source_row_number": n} for n, row in enumerate(rows, start=1)]
    return pa.Table.from_pylist(out, schema=bulk_bronze.arrow_schema(COLUMNS))


def load(landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, f"{SOURCE}_rejected_files"),
        COLUMNS,
        decode,
        "entries",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
    )
