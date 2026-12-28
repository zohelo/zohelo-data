"""What the checks of PUBL-004 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
import importlib
import io
import json
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from ops.proof.publishing import Publishing, one_credit, one_terms, rows_of, rules, value
from ops.proof.stand_in import stand_in

ROOT = Path(__file__).resolve().parents[3]
STEPS = "warehouse/publish_parts/steps.yaml"
KPI = "unemployment_rate"
YEAR, QUARTER = "eurostat:UNE_RT_A:PC_ACT", "eurostat:UNE_RT_Q:PC_ACT:Y15-74"
BANK = "world_bank_wdi:SL.UEM.TOTL.ZS"
TAKEN = {"eurostat": "2026-12-23", "world_bank_wdi": "2026-12-20"}
PAGE = "https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction"
VALUES = [
    value(KPI, YEAR, "PL", "2026", 5.1, "provisional"),
    value(KPI, YEAR, "PL", "2025", 5.0),
    value(KPI, YEAR, "PL", "2025", 4.95, sex="F"),
    value(KPI, YEAR, "TR", "2025", 8.7),
    value(KPI, YEAR, "US", "2025", 4.2),
    value(KPI, QUARTER, "PL", "2026-Q3", 5.2),
]


def content(values: list[dict], units: dict[str, str] | None = None) -> dict[str, Any]:
    """The file of the KPI for these values."""
    program = importlib.import_module("warehouse.publish_parts.kpi_v3")
    return dict(program.content(KPI, rows_of(KPI, values, units), TAKEN))


def sources(found: dict[str, Any]) -> list[tuple[str, str]]:
    """Source and dataset of every entry."""
    return [(entry["source"], entry["dataset"]) for entry in found["sources"]]


def credit_line() -> str:
    """The four fields of the first source, and what they say."""
    entry = content(VALUES)["sources"][0]
    expected = {
        "credit_pl": "Źródło: eurostat, pobrano 2026-12-23",
        "credit_en": "Source: eurostat, downloaded 2026-12-23",
        "terms": "https://example.org/terms",
        "page": PAGE,
    }
    return ", ".join(name for name in expected if entry[name] == expected[name])


def series() -> list[Any]:
    """Every series, short."""
    names = ("dataset", "area", "frequency", "members", "periods", "values", "status")
    return [[entry[name] for name in names] for entry in content(VALUES)["series"]]


def head() -> str:
    """The fields that come from the list of KPIs."""
    from warehouse.seed_rows import rows

    found = content(VALUES)
    row = next(row for row in rows("kpi") if row["kpi_key"] == KPI)
    wrong = [n for n in ("name_pl", "name_en", "definition_pl", "definition_en") if found[n] != row[n]]
    units = {found["unit"], *(entry["unit"] for entry in found["series"])}
    return f"{found['version']}, {found['kpi']}, {sorted(units)}, wrong: {wrong}, sources: {sources(found)}"


def converted() -> str:
    """The credit of a source whose values were changed into another unit."""
    rows = rows_of(KPI, VALUES[:2])
    for row in rows:
        row["unit_published"] = "share"
    program = importlib.import_module("warehouse.publish_parts.kpi_v3")
    return str(program.content(KPI, rows, TAKEN)["sources"][0]["credit_en"])


def left_out(terms: Any = one_terms, credit: Any = one_credit, values: list[dict] | None = None) -> str:
    """The reason for which the KPI is not published."""
    with rules(terms=terms, credit=credit):
        program = importlib.import_module("warehouse.publish_parts.kpi_v3")
        try:
            found = content(VALUES if values is None else values)
        except program.NotPublished as reason:
            return f"left out: {reason}"
        return f"published: {sources(found)}"


def without(field: str) -> Callable[..., Any]:
    """Terms in which a field is empty."""
    return lambda *names, **more: {**(one_terms(*names, **more) or {}), field: ""}


def no_page() -> str:
    """The source has no page in the list of sources."""
    from unittest import mock

    from warehouse import seed_rows

    real = seed_rows.rows
    with mock.patch.object(
        seed_rows, "rows", lambda name: [{**row, "url": ""} if name == "source" else row for row in real(name)]
    ):
        return left_out()


def only_bank(source: str, *names: Any, **more: Any) -> Any:
    """Only the World Bank has settled terms."""
    return one_terms(source, *names, **more) if source == "world_bank_wdi" else None


def commercial(area: str) -> str:
    """The mark of the series of one area, as it stands in the file."""
    marks = {json.dumps(entry["commercial"]) for entry in content(VALUES)["series"] if entry["area"] == area}
    return " and ".join(f'"commercial": {mark}' for mark in sorted(marks))


def by_dataset() -> str:
    """The terms are asked for the dataset of the measure and the area of the series."""

    def terms(source: str, dataset: str = "", area: str = "", **_: Any) -> dict[str, Any]:
        return {**(one_terms(source) or {}), "commercial": (source, dataset, area) != ("eurostat", "UNE_RT_Q", "PL")}

    with rules(terms=terms):
        return ", ".join(f"{s['dataset']} {s['area']}" for s in content(VALUES)["series"] if not s["commercial"])


def decimals(*numbers: float) -> str:
    """The number of decimals for these values."""
    values = [value(KPI, YEAR, "PL", str(2020 + place), number) for place, number in enumerate(numbers)]
    return f'"decimals": {json.dumps(content(values)["decimals"])}'


def pipeline() -> dict[str, str]:
    """One run of the pipeline with a KPI that is published, one that lacks its link and one draft."""

    def terms(source: str, *names: Any, **more: Any) -> Any:
        return {**(one_terms(source) or {}), "url": "" if source == "world_bank_wdi" else "https://example.org/terms"}

    printed = io.StringIO()
    more = value("inflation", "world_bank_wdi:FP.CPI.TOTL.ZG", "PL", "2025", 3.6)
    with (
        rules(published=(KPI, "inflation"), terms=terms),
        Publishing([*VALUES, more]) as run,
        redirect_stdout(printed),
    ):
        ended = run.start()
        found = run.v3(f"kpi/{KPI}.json")
        listed = [entry["file"] for entry in run.json("06_published/v3/set.json")["files"]]
        schema = json.loads((ROOT / "warehouse/published/schemas/v3/kpi.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(found, schema)
        numbers = [entry["values"] for entry in found["series"] if entry["area"] == "PL"]
        return {
            "set": "found in the set" if ended == 0 and len(numbers) == 3 else f"{ended}, {numbers}",
            "list": run.in_set(f"kpi/{KPI}.json"),
            "files": ", ".join(file for file in listed if file.startswith("kpi/")),
            "taken": found["sources"][0]["credit_en"],
            "text": next((line for line in printed.getvalue().splitlines() if "left out" in line), "no line"),
        }


def missing_table() -> str:
    """A table goes away between the first form and this step."""
    with rules(), Publishing(VALUES) as run:
        run.start()
        before = run.body("06_published/v3/set.json")
        del run.tables.held["gold.dim_series"]
        program = importlib.import_module("warehouse.publish_parts.kpi_v3")
        try:
            ended = "ended well" if program.main() == 0 else "broke off"
        except Exception:
            ended = "broke off"
        last = importlib.import_module("warehouse.publish_parts.set").main()
        same = "old set" if run.body("06_published/v3/set.json") == before else "new set"
        return f"{ended}, {last}, {same}"


def moved_table() -> str:
    """The table coverage stands in another group."""
    names = {"group": lambda name, project=None: "meta" if name == "coverage" else "gold"}
    with rules(), Publishing(VALUES) as run:
        run.start()
        run.tables.held["meta.coverage"] = run.tables.held.pop("gold.coverage")
        with stand_in("warehouse.build_parts.table_group", **names):
            ended = importlib.import_module("warehouse.publish_parts.kpi_v3").main()
        return "found in meta" if ended == 0 else f"ended with {ended}"


def refuses(*path: Any) -> str:
    """Does the schema notice a file without this field?"""
    schema = json.loads((ROOT / "warehouse/published/schemas/v3/kpi.schema.json").read_text(encoding="utf-8"))
    found = json.loads(json.dumps(content(VALUES)))
    jsonschema.validate(found, schema)
    held = found
    for part in path[:-1]:
        held = held[part]
    del held[path[-1]]
    try:
        jsonschema.validate(found, schema)
    except jsonschema.ValidationError:
        return "refused"
    return "taken"


def order() -> str:
    """The new step stands before the list of the set."""
    names = list(yaml.safe_load((ROOT / STEPS).read_text(encoding="utf-8")))
    return "before set.py" if "publish.kpi_v3" in names and names[-1] == "publish.set" else str(names)
