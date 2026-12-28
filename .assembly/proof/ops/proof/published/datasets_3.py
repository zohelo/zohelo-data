"""Scenario check of PUBL-042: datasets for other people.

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

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import one_terms, rules
from ops.proof.worlds.published_datasets import KPI, STEPS, good, no_terms, other_key, refused

PROVES = [
    "warehouse/publish_parts/datasets.py",
    "warehouse/publish_parts/describe.py",
    "warehouse/publish_parts/steps.yaml",
    "warehouse/published/datasets.yaml",
]


def main() -> int:
    """All cases."""
    cases = Cases()
    three = "S-PUBL-042-3"
    five = "S-PUBL-042-5"
    six = "S-PUBL-042-6"
    cases.same(
        three,
        "1 open value",
        found=lambda: refused(no_terms("world_bank_wdi"))[0].split(": ")[1],
        expected="refused",
    )
    texts = {
        "an open source": (
            no_terms("world_bank_wdi"),
            {},
            "the terms of world_bank_wdi SL.UEM.TOTL.ZS are not settled",
        ),
        "two terms": (other_key, {}, "refused: ODbL needs a file of its own"),
        "a draft": (one_terms, {"kpis": [KPI, "gini"]}, "gini is not published"),
    }
    for words, (terms, change, text) in texts.items():
        cases.same(
            three,
            words,
            found=lambda terms=terms, change=change: refused(terms, **change),
            expected=[f"work: refused: {text.removeprefix('refused: ')}", "the other is there"],
        )

    cases.same(
        five,
        "1 run",
        found=lambda: "found in the set" if good()["set"] == ["named in v3/set.json"] * 2 else "not in the set",
        expected="found in the set",
    )
    cases.same(six, "gold.publish", found=lambda: good()["set"][0], expected="named in v3/set.json")
    with rules():
        cases.same(
            six,
            "the line of the step",
            found=lambda: step(STEPS, "publish.datasets"),
            expected="warehouse.publish_parts.datasets:main, after: gold.publish",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
