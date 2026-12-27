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

from collections.abc import Callable
from contextlib import redirect_stdout
import csv
from functools import cache
from hashlib import sha256
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import Publishing, one_terms, rules, value
from ops.proof.stand_in import stand_in

PROVES = [
    "warehouse/publish_parts/datasets.py",
    "warehouse/publish_parts/describe.py",
    "warehouse/publish_parts/steps.yaml",
    "warehouse/published/datasets.yaml",
]
ROOT = Path(__file__).resolve().parents[3]
STEPS, LIST = "warehouse/publish_parts/steps.yaml", "warehouse/published/datasets.yaml"
KPI, OTHER = "unemployment_rate", "inflation"
YEAR, BANK, MONTH = "eurostat:UNE_RT_A:PC_ACT", "world_bank_wdi:SL.UEM.TOTL.ZS", "eurostat:PRC_HICP_MINR:RCH_A"
VALUES = [
    value(KPI, YEAR, "PL", "2025", 3.1, status="provisional"),
    value(KPI, YEAR, "PL", "2024", 2.9),
    value(KPI, YEAR, "PL", "2025", 3.3, sex="F"),
    value(KPI, YEAR, "TR", "2025", 8.5),
    value(KPI, BANK, "PL", "2025", 3.0),
    value(OTHER, MONTH, "PL", "2026-10", 2.5),
]
ENTRY = {
    "approved_by_owner": "2027-02-01",
    "version": "1.0.0",
    "name_pl": "Bezrobocie",
    "name_en": "Unemployment",
    "kpis": [KPI],
}
NOT_YET = {name: text for name, text in ENTRY.items() if name != "approved_by_owner"}
UNIT = "pct_labour_force"
COLUMNS = ["kpi", "source", "dataset", "area", "period", "members", "value", "unit", "status", "commercial"]


class MixedTerms(ValueError):
    """As in ops/access/same_terms.py."""


def file_terms(keys: list[str], calculated: bool = False) -> str:
    """Stands in for ops/access/same_terms.py."""
    if len(set(keys)) != 1:
        raise MixedTerms("refused: ODbL needs a file of its own")
    return keys[0]


def one_run(
    entries: dict[str, Any] | None, proof: Callable[[Publishing, list[str]], Any], terms: Any = one_terms
) -> Any:
    """A publishing run with this list, None for that of the repository. The proof gets what the run said about it."""
    given = {"file_terms": file_terms, "MixedTerms": MixedTerms}
    with (
        tempfile.TemporaryDirectory() as folder,
        rules(published=(KPI, OTHER), terms=terms),
        stand_in("ops.access.same_terms", **given),
        Publishing(VALUES) as run,
    ):
        path = ROOT / LIST
        if entries is not None:
            path = Path(folder) / "datasets.yaml"
            path.write_text(yaml.safe_dump(entries), encoding="utf-8")
        program = importlib.import_module("warehouse.publish_parts.datasets")
        with mock.patch.object(program, "FILE", path), redirect_stdout(io.StringIO()) as printed:
            ended = run.start()
        said = [line for line in printed.getvalue().splitlines() if line.startswith(tuple(entries or {"-"}))]
        return f"ended with {ended}" if ended else proof(run, said)


def files(run: Publishing) -> list[str]:
    """The plain names of the files of datasets in the set."""
    return [
        entry["file"] for entry in run.json("06_published/v3/set.json")["files"] if entry["file"][:9] == "datasets/"
    ]


def proofs(run: Publishing, said: list[str]) -> dict[str, Any]:
    """Everything that is looked at in one run with a good entry."""
    ends = ("parquet", "datapackage.json")
    return {
        "count": count(run, said),
        "lines": lines(run, said),
        "types": types(run, said),
        "description": description(run, said),
        "set": [run.in_set(f"datasets/work.{ending}") for ending in ends],
    }


@cache
def good() -> dict[str, Any]:
    """One run with one entry."""
    return dict(one_run({"work": ENTRY}, proofs))


def count(run: Publishing, _: list[str]) -> str:
    """How many files are offered."""
    return f"{len(files(run))} files"


def held(run: Publishing) -> pa.Table:
    """The table file of the set."""
    listed = run.json("06_published/v3/set.json")["files"]
    name = next(entry["name"] for entry in listed if entry["file"] == "datasets/work.parquet")
    return pq.read_table(pa.BufferReader(run.body(f"06_published/v3/{name}")))


def lines(run: Publishing, _: list[str]) -> list[Any]:
    """The names of the columns, and the rows."""
    found = held(run)
    return [found.column_names, *([*row.values()] for row in found.to_pylist())]


def types(run: Publishing, _: list[str]) -> list[str]:
    """The kinds of the columns."""
    return [str(kind).replace("large_", "") for kind in held(run).schema.types]


def description(run: Publishing, _: list[str]) -> dict[str, Any]:
    """The description; what must fit the table file is compared here."""
    listed = {entry["file"]: entry["name"] for entry in run.json("06_published/v3/set.json")["files"]}
    found = dict(run.v3("datasets/work.datapackage.json"))
    body = run.body("06_published/v3/" + listed["datasets/work.parquet"])
    (resource,) = found.pop("resources")
    fits = {
        "name": "work",
        "path": listed["datasets/work.parquet"].removeprefix("datasets/"),
        "format": "parquet",
        "bytes": len(body),
        "hash": f"sha256:{sha256(body).hexdigest()}",
    }
    fields = resource.pop("schema")["fields"]
    found["file"] = "fits" if resource == fits else resource
    found["columns"] = [[field["name"], field["type"]] for field in fields]
    found["units"] = [field["units"] for field in fields if "units" in field]
    found["without words"] = [field["name"] for field in fields if len(field.get("description", "")) < 5]
    found["created"] = len(found.get("created", ""))
    return found


def no_terms(open_source: str) -> Callable[..., Any]:
    """Terms that are not settled for this source."""

    def terms(source: str, dataset: str = "", area: str = "", **_: Any) -> dict[str, Any] | None:
        return None if source == open_source else one_terms(source, dataset, area)

    return terms


def other_key(source: str, dataset: str = "", area: str = "", **_: Any) -> dict[str, Any] | None:
    """Two sources with two different terms."""
    found = one_terms(source, dataset, area)
    return found and found | ({"key": "odbl"} if source == "world_bank_wdi" else {})


def refused(terms: Any = one_terms, **change: Any) -> Any:
    """What the run says about an entry that it refuses, beside a good one."""
    good = {**ENTRY, "kpis": [OTHER]}

    def proof(run: Publishing, said: list[str]) -> Any:
        whole = files(run) == ["datasets/zgood.datapackage.json", "datasets/zgood.parquet"]
        return [*said, "the other is there" if whole else files(run)]

    return one_run({"work": {**ENTRY, **change}, "zgood": good}, proof, terms)


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three, four, five, six = (f"S-PUBL-014-{number}" for number in range(1, 7))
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
    cases.same(two, "no approval", found=lambda: one_run({"work": NOT_YET}, count), expected="0 files")
    cases.same(
        two,
        "the line",
        found=lambda: one_run({"work": NOT_YET}, lambda _, said: said),
        expected=["work: not offered: no approval"],
    )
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
    cases.same(four, "0 datasets", found=lambda: one_run(None, count), expected="0 files")
    cases.same(four, "the list of today", found=lambda: yaml.safe_load((ROOT / LIST).read_text("utf-8")), expected={})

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
