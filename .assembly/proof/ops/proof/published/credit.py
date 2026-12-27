"""Scenario check of PUBL-004: every published KPI carries its credit.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/kpi_v3.py: copy
that file as it stands and fill in its functions. What is settled here:

- warehouse/publish_parts/steps.yaml gets, before the line of set.py,
      publish.kpi_v3: {run: "warehouse.publish_parts.kpi_v3:main", after: gold.publish}
- content() takes the credit from ops.access.credit.credit(source, taken, changed, dataset), where changed is
  "converted" when a value was changed into another unit ("unit" is not "unit_published") and else ""; "terms" is the
  "url" of ops.access.terms_for.terms_for(source, dataset, area) and "commercial" of a series is its "commercial" for
  the area of the series; "page" is the column url of the list source. Names, definitions and the unit come from the
  list kpi.
- Rows without a value do not count. When every source is without settled terms, NotPublished says "terms". When one
  source with settled terms has no credit line in both languages, no terms link or no page, the KPI is not published.
- "decimals" is the answer of warehouse.kpi_rules.decimals.decimals(values, unit, False), which gets the numbers
  as short texts: "5", "5.1", "4.95".
- sources stand in the order of source and dataset, series in the order of source, dataset, measure and area, those for
  all before the breakdowns; periods from old to new. The frequencies are those of the values: A "2026", Q "2026-Q3",
  M "2026-11", D "2026-11-05".
- main() reads the rows with warehouse/kpi.py and the days of the last check from the table coverage (checked_at), whose
  group it asks from warehouse/build_parts/table_group.py, group("coverage"). It writes with set.part("kpi") and checks
  every file against warehouse/published/schemas/v3/kpi.schema.json before. When a table is missing it breaks off inside
  its part, so that no new list of the set is written.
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

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import Publishing, one_credit, one_terms, rows_of, rules, value
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/publish_parts/kpi_v3.py", "warehouse/publish_parts/steps.yaml"]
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


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three, four, five, six = (f"S-PUBL-004-{number}" for number in range(1, 7))
    with rules():
        cases.same(one, KPI, found=credit_line, expected="credit_pl, credit_en, terms, page")
        cases.same(
            one,
            "the head of the file",
            found=head,
            expected="3, unemployment_rate, ['pct_labour_force'], wrong: [], "
            "sources: [('eurostat', 'UNE_RT_A'), ('eurostat', 'UNE_RT_Q')]",
        )
        cases.same(
            one,
            "the series",
            found=series,
            expected=[
                ["UNE_RT_A", "PL", "A", {}, ["2025", "2026"], [5.0, 5.1], {"2026": "provisional"}],
                ["UNE_RT_A", "PL", "A", {"sex": "F"}, ["2025"], [4.95], {}],
                ["UNE_RT_A", "TR", "A", {}, ["2025"], [8.7], {}],
                ["UNE_RT_A", "US", "A", {}, ["2025"], [4.2], {}],
                ["UNE_RT_Q", "PL", "Q", {}, ["2026-Q3"], [5.2], {}],
            ],
        )
        cases.same(
            one,
            "another unit",
            found=converted,
            expected="Source: eurostat, downloaded 2026-12-23, converted",
        )
        for path in (("sources", 0, "credit_pl"), ("sources", 0, "terms"), ("series", 0, "commercial"), ("decimals",)):
            cases.same(one, f"a file without {path[-1]}", found=lambda path=path: refuses(*path), expected="refused")
    cases.same(two, "no link", found=lambda: left_out(terms=without("url")), expected="left out: terms link")
    cases.same(two, "no page of the publisher", found=no_page, expected="left out: publisher page")
    cases.same(
        two,
        "no Polish credit",
        found=lambda: left_out(credit=lambda *_, **__: {"pl": "", "en": "Source: x"}),
        expected="left out: credit line",
    )
    cases.same(
        two, "terms not settled", found=lambda: left_out(terms=lambda *_, **__: None), expected="left out: terms"
    )
    cases.same(
        two,
        "no value",
        found=lambda: left_out(values=[value("gini", YEAR, "PL", "2025", 1)]),
        expected="left out: values",
    )
    cases.same(
        two,
        "one of two sources without settled terms",
        found=lambda: left_out(terms=only_bank, values=[*VALUES, value(KPI, BANK, "PL", "2025", 3.1)]),
        expected="published: [('world_bank_wdi', 'SL.UEM.TOTL.ZS')]",
    )
    with rules():
        cases.same(three, "TR in Eurostat", found=lambda: commercial("TR"), expected='"commercial": false')
        cases.same(three, "US in Eurostat", found=lambda: commercial("US"), expected='"commercial": false')
        cases.same(three, "PL in Eurostat", found=lambda: commercial("PL"), expected='"commercial": true')
    cases.same(three, "terms of one dataset", found=by_dataset, expected="UNE_RT_Q PL")
    try:
        found: dict[str, Any] = pipeline()
    except (Exception, SystemExit) as fault:
        found = dict.fromkeys(("set", "list", "files", "taken", "text"), f"{type(fault).__name__}: {fault}"[:300])
    cases.same(two, "in the run", found=found["text"], expected="inflation: left out: terms link")
    cases.same(four, "1 run", found=found["set"], expected="found in the set")
    cases.same(four, "the published KPI alone", found=found["files"], expected="kpi/unemployment_rate.json")
    cases.same(
        four, "the day of the last check", found=found["taken"], expected="Source: eurostat, downloaded 2026-12-27"
    )
    cases.same(four, "a table is missing", found=missing_table, expected="broke off, 1, old set")
    cases.same(four, "the table coverage in another group", found=moved_table, expected="found in meta")
    cases.same(five, "gold.publish", found=found["list"], expected="named in v3/set.json")
    with rules():
        cases.same(
            five,
            "the line of the step",
            found=lambda: step(STEPS, "publish.kpi_v3"),
            expected="warehouse.publish_parts.kpi_v3:main, after: gold.publish",
        )
    cases.same(five, "its place", found=order, expected="before set.py")
    with rules():
        cases.same(six, "5.0, 5.1, 4.95", found=lambda: decimals(5.0, 5.1, 4.95), expected='"decimals": 2')
        cases.same(six, "whole numbers", found=lambda: decimals(5.0, 38000000.0), expected='"decimals": 0')
        cases.same(six, "a very small number", found=lambda: decimals(0.00001), expected='"decimals": 5')
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
