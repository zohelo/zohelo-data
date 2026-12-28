"""Scenario check of PUBL-041: datasets for other people.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/datasets.py and
describe.py: copy these files as they stand and fill in their functions. What is settled here:

- warehouse/published/datasets.yaml is finished; the comment in it shows an entry.
- publish.datasets: {run: "warehouse.publish_parts.datasets:main", after: gold.publish} stands before the line of
set.py.
- main() reads the rows of the KPIs of an entry with read() and rows() of warehouse/kpi.py; an empty list reads nothing.
  For each entry it writes, with set.part("datasets"), "datasets/<name>.parquet" and then
  "datasets/<name>.datapackage.json". A refused entry writes neither, stops no other one and does not fail the run. The
  run prints one line for each entry that is not there:
      births: not offered: no approval          (without approved_by_owner)
      births: refused: <the text of NotOffered>
- NotOffered says "<kpi> is not published" for a KPI outside kpi_rules.status.published(), "no values", "the terms of
  <source> <dataset> are not settled", or the text of file_terms().
- The table has one row for each value; rows without a value do not count. members is the JSON text of the members with
  sorted names and without empty ones, "{}" for all; dataset is the second part of the measure; period and status are
  written as in kpi/<kpi>.json of the set, status "ok" for a plain value.
- The description: "name", "title" (name_en), "title_pl", "version", "created" (the day of the run), "licenses"
[{"name",
  "path"}], "sources" [{"title": the source, "path": its page, "credit_pl", "credit_en"}] in the order of the sources,
  and "resources" with one entry: "name", "path" (file), "format": "parquet", "bytes", "hash" ("sha256:<digest>") and
  "schema": {"fields": [{"name", "type", "description"}]} in the order of COLUMNS, with the type "number" for value,
  "boolean" for commercial, "string" else, and "units" (the sorted units of the rows) with the field value.
"""

from __future__ import annotations

import csv

from ops.proof.cases import Cases
from ops.proof.publishing import one_terms
from ops.proof.worlds.published_datasets import COLUMNS, KPI, ROOT, UNIT, good, no_terms, other_key

PROVES = [
    "warehouse/publish_parts/datasets.py",
    "warehouse/publish_parts/describe.py",
    "warehouse/publish_parts/steps.yaml",
]


def main() -> int:
    """All cases."""
    cases = Cases()
    one = "S-PUBL-041-1"
    cases.same(one, "1 dataset", found=lambda: good()["count"], expected="2 files")
    row = [KPI, "eurostat", "UNE_RT_A", "PL"]
    cases.same(
        one,
        "the table",
        found=lambda: good()["lines"],
        expected=[
            COLUMNS,
            [*row, "2024", "{}", 2.9, UNIT, "ok", True],
            [*row, "2025", '{"sex": "F"}', 3.3, UNIT, "ok", True],
            [*row, "2025", "{}", 3.1, UNIT, "provisional", True],
            [*row[:3], "TR", "2025", "{}", 8.5, UNIT, "ok", False],
            [KPI, "world_bank_wdi", "SL.UEM.TOTL.ZS", "PL", "2025", "{}", 3.0, UNIT, "ok", True],
        ],
    )
    cases.same(
        one,
        "the kinds of the columns",
        found=lambda: good()["types"],
        expected=["string"] * 6 + ["double", "string", "string", "bool"],
    )
    credit = {
        name: {
            "credit_pl": f"Źródło: {name}, pobrano 2026-12-27",
            "credit_en": f"Source: {name}, downloaded 2026-12-27",
        }
        for name in ("eurostat", "world_bank_wdi")
    }
    with (ROOT / "warehouse/seed_rows/source/_shared.csv").open(encoding="utf-8") as text:
        pages = {row["source_key"]: row["url"] for row in csv.DictReader(text) if row["source_key"] in credit}
    cases.same(
        one,
        "the description",
        found=lambda: good()["description"],
        expected={
            "name": "work",
            "title": "Unemployment",
            "title_pl": "Bezrobocie",
            "version": "1.0.0",
            "created": 10,
            "licenses": [{"name": "cc_by_4_0", "path": "https://example.org/terms"}],
            "sources": [{"title": name, "path": pages[name], **credit[name]} for name in credit],
            "file": "fits",
            "columns": [[name, {"value": "number", "commercial": "boolean"}.get(name, "string")] for name in COLUMNS],
            "units": [[UNIT]],
            "without words": [],
        },
    )
    {
        "an open source": (
            no_terms("world_bank_wdi"),
            {},
            "the terms of world_bank_wdi SL.UEM.TOTL.ZS are not settled",
        ),
        "two terms": (other_key, {}, "refused: ODbL needs a file of its own"),
        "a draft": (one_terms, {"kpis": [KPI, "gini"]}, "gini is not published"),
    }

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
