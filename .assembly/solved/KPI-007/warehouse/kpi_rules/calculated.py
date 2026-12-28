"""Calculated measures: a formula over measures of the same area and period, defined in calculated.yaml.

``python -m warehouse.kpi_rules.calculated`` writes the model calculated.sql from that list; the check of a pull request
refuses a model that differs from it. A missing input gives no value and the reason names it.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
import csv
import operator
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
RULES = "warehouse/kpi_rules"
MODEL = "warehouse/models/gold_stage/kpi/calculated.sql"
COMMAND = "python -m warehouse.kpi_rules.calculated"
RESULTS = {"change": "(({}) - 1) * 100", "share": "({}) * 100", "value": "{}"}
SIGNS: dict[type[ast.AST], Callable[..., float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}
PART = """{name} as (
    select '{name}' as input, fact.geography_key, fact.date_key, arg_min(fact.value, {order}) as value
    from {{{{ ref('{fact}') }}}} as fact
    inner join {{{{ ref('poc_dim_series') }}}} as series on fact.series_key = series.series_key and series.is_total
    where
        fact.measure_key in ({keys})
        and fact.frequency = '{frequency}'
        and fact.geography_key <> '_X'
        and fact.value is not null
    group by fact.geography_key, fact.date_key
)"""
ROWS = """select
    '{kpi}' as kpi_key,
    geography_key,
    date_key,
    '{frequency}' as frequency,
    case when isfinite(result) then result end as value,
    '{unit}' as unit_key,
    'calculated' as source_system,
    case
        when missing <> '' then 'no value: ' || missing || ' missing'
        when result is null or not isfinite(result) then 'no value: division by zero'
        else ''
    end as reason
from (
    select
        geography_key,
        date_key,
        {result} as result,
        concat_ws(', ', {missing}) as missing
    from (
        select
            geography_key,
            date_key,
            {columns}
        from ({union})
        group by geography_key, date_key
    )
)"""


def _read(root: Path | None, name: str) -> dict[str, Any]:
    text = ((root or ROOT) / RULES / name).read_text(encoding="utf-8")
    return dict(yaml.safe_load(text))


def measures(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """KPI to its lines in calculated.yaml: formula, result, unit, frequency and inputs."""
    return _read(root, "calculated.yaml")


def _count(node: ast.AST, inputs: dict[str, float]) -> float:
    """The number a part of a formula stands for."""
    if isinstance(node, ast.Expression):
        return _count(node.body, inputs)
    if isinstance(node, ast.BinOp):
        return SIGNS[type(node.op)](_count(node.left, inputs), _count(node.right, inputs))
    if isinstance(node, ast.UnaryOp):
        return SIGNS[type(node.op)](_count(node.operand, inputs))
    if isinstance(node, ast.Name):
        return inputs[node.id]
    if isinstance(node, ast.Constant):
        return float(node.value)
    raise ValueError(f"a formula cannot hold {ast.unparse(node)}")


def value(kpi: str, inputs: dict[str, float | None], root: Path | None = None) -> dict[str, Any]:
    """The value, not rounded, or the reason why there is none."""
    entry = measures(root)[kpi]
    held = {name: inputs[name] for name in entry["inputs"] if inputs.get(name) is not None}
    missing = [name for name in entry["inputs"] if name not in held]
    if missing:
        return {"value": None, "reason": f"no value: {', '.join(missing)} missing"}
    try:
        found = _count(ast.parse(RESULTS[entry["result"]].format(entry["formula"]), mode="eval"), held)
    except ZeroDivisionError:
        return {"value": None, "reason": "no value: division by zero"}
    return {"value": found, "reason": ""}


def _rows(root: Path | None, table: str, key: str) -> dict[str, dict[str, str]]:
    """The rows of a list that is kept in parts, by their key."""
    found = {}
    for path in sorted(((root or ROOT) / "warehouse/seed_rows" / table).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as file:
            found |= {row[key]: row for row in csv.DictReader(file)}
    return found


def page(kpi: str, root: Path | None = None) -> dict[str, Any]:
    """What a page shows: the formula, its inputs, the publishers and the strictest terms of the inputs."""
    entry, words = measures(root)[kpi], _read(root, "calculated_source.yaml")
    known = _rows(root, "source", "source_key")
    sources = [known[lines["measures"][0].split(":")[0]] for lines in entry["inputs"].values()]
    publishers = list(dict.fromkeys(row["publisher"] for row in sources))
    licences = _rows(root, "licence", "licence_key")

    def strictness(key: str) -> int:
        row = licences[key]
        fits = [all(row[column] == held for column, held in line["when"].items()) for line in words["terms"]]
        return fits.index(True)

    def named(language: str) -> str:
        names = [words["names"].get(publisher, {}).get(language, publisher) for publisher in publishers]
        return str(words["text"][language].format(names=", ".join(names)))

    return {
        "formula": entry["formula"],
        "inputs": list(entry["inputs"]),
        "count": f"{len(entry['inputs'])} inputs",
        "source": {language: named(language) for language in ("en", "pl")},
        "sources": words["count"]["en"].format(count=len(publishers)),
        "terms": min((row["licence_key"] for row in sources), key=strictness),
    }


def _part(name: str, lines: dict[str, Any], frequency: str) -> str:
    """The values of one input by area and period: the first measure that has one counts."""
    keys = [f"'{key}'" for key in lines["measures"]]
    order = f"list_position([{', '.join(keys)}], fact.measure_key)"
    return PART.format(name=name, order=order, fact=lines["fact"], keys=", ".join(keys), frequency=frequency)


def _model(kpi: str, entry: dict[str, Any]) -> str:
    """The rows of one KPI."""
    names = list(entry["inputs"])
    parts = [_part(name, lines, entry["frequency"]) for name, lines in entry["inputs"].items()]
    rows = ROWS.format(
        kpi=kpi,
        frequency=entry["frequency"],
        unit=entry["unit"],
        result=RESULTS[entry["result"]].format(entry["formula"]),
        missing=", ".join(f"case when {name} is null then '{name}' end" for name in names),
        columns=",\n            ".join(f"max(value) filter (where input = '{name}') as {name}" for name in names),
        union=" union all ".join(f"select * from {name}" for name in names),
    )
    return f"with {', '.join(parts)}\n\n{rows}"


def sql(root: Path | None = None) -> str:
    """The whole text of the model calculated.sql."""
    first = f"-- Written by {COMMAND} from calculated.yaml. Do not change it by hand.\n"
    models = [f"(\n{_model(kpi, entry)}\n)" for kpi, entry in measures(root).items()]
    return first + "{{ config(materialized='table') }}\n\n" + "\nunion all\n".join(models) + "\n"


def _faults(kpi: str, entry: dict[str, Any]) -> list[str]:
    """What is wrong with one entry of the list."""
    tree = ast.walk(ast.parse(entry["formula"], mode="eval"))
    used = list(dict.fromkeys(node.id for node in tree if isinstance(node, ast.Name)))
    inputs = entry["inputs"]
    found = [f"{kpi}: {name} is no input" for name in used if name not in inputs]
    found += [f"{kpi}: the formula does not use {name}" for name in inputs if name not in used]
    mixed = [name for name, lines in inputs.items() if len({key.split(":")[0] for key in lines["measures"]}) > 1]
    return found + [f"{kpi}: {name} mixes sources" for name in mixed]


def check_pull_request(root: Path) -> list[str]:
    """Faults of the list, and calculated.sql when it differs from sql()."""
    found = [fault for kpi, entry in measures(root).items() for fault in _faults(kpi, entry)]
    path = root / MODEL
    if not path.exists() or path.read_text(encoding="utf-8") != sql(root):
        found.append(f"calculated.sql differs from calculated.yaml: run {COMMAND}")
    return found


def main() -> None:
    """Write the model from the list."""
    (ROOT / MODEL).write_text(sql(ROOT), encoding="utf-8")


if __name__ == "__main__":
    main()
