"""What the checks of PUBL-014 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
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

from ops.proof.publishing import Publishing, one_terms, rules, value
from ops.proof.stand_in import stand_in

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
