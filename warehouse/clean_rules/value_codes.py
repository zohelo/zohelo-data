"""One list of codes for missing and uncertain values (CLEAN-005).

The list is warehouse/clean_rules/value_codes.csv: source_system, publisher_code, code, meaning_en, meaning_pl. `code`
is missing, secret, not_applicable, provisional or estimated; an empty one means that the value is a normal one although
the publisher put a sign beside it (for example a break in the series). No other file holds these codes.

A clean table of dbt says in its description, under `config: meta:`, where its signs stand:
    value_codes: {source: nbp, columns: [flag], value: value, example: [area, year]}
`columns` hold signs of the publisher, `value` is the number, `example` are the columns that name a row to a reader.
For the tables built file by file the same facts stand in FILES, with the columns of the original file, because the
clean table keeps no text that it does not understand.
ROOT is read at every call; the list and the descriptions of one folder are read once.
"""

from __future__ import annotations

import csv
import functools
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
LIST = Path("warehouse/clean_rules/value_codes.csv")
MODELS = Path("warehouse/models")
NORMAL = "normal"
NO_VALUE = ("missing", "secret", "not_applicable")
FILES = {
    "silver.dbw_observations": {
        "source": "gus_dbw",
        "columns": ["id_brak_wartosci", "id_tajnosci", "id_flaga"],
        "value": "wartosc",
        "example": ["entity_id", "id_okres"],
    },
    "silver.bdl_observations": {
        "source": "gus_bdl",
        "columns": ["attribute"],
        "value": "value_text",
        "example": ["subgroup_id", "unit_code", "year"],
    },
    "silver.eurostat_observations": {
        "source": "eurostat",
        "columns": ["status_code"],
        "value": "value_text",
        "example": ["dataset_id", "series_key", "period_key"],
    },
}


class UnknownCodeError(ValueError):
    """The code is not in the list; the text is "unknown code q in gus_dbw"."""


@functools.cache
def _codes(root: Path) -> dict[tuple[str, str], str]:
    """The list by (source, publisher code) to the common code; "normal" where the code is empty."""
    with (root / LIST).open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return {(row["source_system"], row["publisher_code"]): row["code"] or NORMAL for row in rows}


@functools.cache
def _described(root: Path) -> dict[str, dict[str, Any]]:
    """The tables of dbt whose description has value_codes, by "<schema>.<model>"."""
    found: dict[str, dict[str, Any]] = {}
    folder = root / MODELS
    for path in sorted(folder.rglob("*.yml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        schema = path.relative_to(folder).parts[0]
        for model in document.get("models", []):
            codes = model.get("config", {}).get("meta", {}).get("value_codes")
            if codes:
                found[f"{schema}.{model['name']}"] = codes
    return found


def _known(source: str, sign: str) -> bool:
    """Whether the sign of the publisher is in the list."""
    return (source, sign) in _codes(ROOT)


def look_up(source: str, publisher_code: str | None) -> str:
    """The common code of a publisher sign; "normal" for no sign or an empty code; an unknown sign is an error."""
    if not publisher_code:
        return NORMAL
    if not _known(source, publisher_code):
        raise UnknownCodeError(f"unknown code {publisher_code} in {source}")
    return _codes(ROOT)[(source, publisher_code)]


def read(source: str, value: float | None, publisher_code: str | None) -> tuple[float | None, str]:
    """The value and its common code; a missing, secret or not applicable value is None when it is 0 or empty."""
    code = look_up(source, publisher_code)
    if code in NO_VALUE and (value is None or value == 0):
        return None, code
    return value, code


def _unknown_in(row: tuple[Any, ...], width: int, source: str) -> set[str]:
    """The signs among the first width values of a row that are not in the list."""
    signs = {str(value) for value in row[:width] if value is not None and str(value) != ""}
    return {sign for sign in signs if not _known(source, sign)}


def _unknown(spec: dict[str, Any], source: list[Path]) -> list[str]:
    """One text for each sign that is not in the list: its rows and the first example, in the order of the signs."""
    width = len(spec["columns"])
    names = ", ".join(f'"{name}"' for name in [*spec["columns"], *spec["example"]])
    found: dict[str, tuple[int, str]] = {}
    for path in source:
        for row in duckdb.execute(f"select {names} from read_parquet('{path.as_posix()}')").fetchall():
            example = ", ".join(str(value) for value in row[width:])
            for sign in _unknown_in(row, width, spec["source"]):
                count, first = found.get(sign, (0, example))
                found[sign] = (count + 1, min(first, example))
    return [
        f"unknown code {sign} in {spec['source']}: {count} rows, for example {first}"
        for sign, (count, first) in sorted(found.items())
    ]


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: unknown code q in gus_dbw: 3 rows, for example 7_1_2, 282"; "yes" for every table not in
    FILES."""
    spec = FILES.get(table)
    if spec is None:
        return "yes"
    found = _unknown(spec, source)
    return "no: " + "; ".join(found) if found else "yes"


def _stored(db: duckdb.DuckDBPyConnection) -> set[str]:
    """The tables of the store as "<schema>.<table>"."""
    rows = db.execute("select table_schema, table_name from information_schema.tables").fetchall()
    return {f"{schema}.{table}" for schema, table in rows}


def _empty_count(db: duckdb.DuckDBPyConnection, name: str, codes: dict[str, Any]) -> int:
    """The number of rows of the table whose value and signs are all empty."""
    columns = [codes["value"], *codes["columns"]]
    where = " and ".join(f'"{column}" is null' for column in columns)
    (count,) = db.execute(f"select count(*) from {name} where {where}").fetchone()
    return count


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """ "silver.x (nbp): 12 empty values without a code" for each described table that has such rows."""
    stored = _stored(db)
    found: list[str] = []
    for name, codes in _described(ROOT).items():
        count = _empty_count(db, name, codes) if name in stored else 0
        if count:
            found.append(f"{name} ({codes['source']}): {count} empty values without a code")
    return found
