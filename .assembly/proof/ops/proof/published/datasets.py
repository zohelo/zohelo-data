"""Scenario check of PUBL-014: datasets for other people.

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

import yaml

from ops.proof.cases import Cases
from ops.proof.publishing import one_terms
from ops.proof.worlds.published_datasets import KPI, LIST, NOT_YET, ROOT, count, no_terms, one_run, other_key

PROVES = ["warehouse/publish_parts/datasets.py", "warehouse/publish_parts/steps.yaml"]


def main() -> int:
    """All cases."""
    cases = Cases()
    two = "S-PUBL-014-2"
    four = "S-PUBL-014-4"
    cases.same(two, "no approval", found=lambda: one_run({"work": NOT_YET}, count), expected="0 files")
    cases.same(
        two,
        "the line",
        found=lambda: one_run({"work": NOT_YET}, lambda _, said: said),
        expected=["work: not offered: no approval"],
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
    cases.same(four, "0 datasets", found=lambda: one_run(None, count), expected="0 files")
    cases.same(four, "the list of today", found=lambda: yaml.safe_load((ROOT / LIST).read_text("utf-8")), expected={})

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
