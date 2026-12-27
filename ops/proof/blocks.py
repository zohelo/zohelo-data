"""One small dataset of GUS on its way into Gold, for proofs of how values are written into the facts.

    with Store() as store, Product() as product:
        put_places(store, {"POLSKA": "PL"})
        done = load(store, [Value("POLSKA", 2024, "37489087")])       # the summary that the loader prints
        rows = in_gold(store)

The dataset is population (indicator 1013), so its values go to gold.fact_population_annual. Each load needs a newer
version than the one before. `answers` puts a stand-in for warehouse/build_parts/places.py into the copy of the product.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import importlib
import io
import json
from pathlib import Path
import sys
from typing import Any, NamedTuple
import zipfile

import pyarrow as pa

from ops.proof.product import Product
from ops.proof.store import ProofError, Store

SOURCE = "gus_dbw"
BLOCK = "1013_396_93_4"
FACT = "gold.fact_population_annual"
MEASURE = f"{SOURCE}:{BLOCK}:93@A"
GROUPS = "77"  # the id of the dimension that `group` belongs to
FIRST_PLACE, FIRST_GROUP = 33617, 9001  # the ids that places and groups get, in the order of their first row
SLOTS = range(1, 10)
VALUE_COLUMNS = [
    "rowNumber", "id_zmienna", "id_przekroj",
    *(f"id_{word}_{slot}" for slot in SLOTS for word in ("wymiar", "pozycja")), "id_okres",
    "id_sposob_prezentacji_miara", "id_daty", "id_brak_wartosci", "id_tajnosci", "id_flaga", "wartosc", "precyzja",
]  # fmt: skip


class Value(NamedTuple):
    """One value as GUS publishes it; the number is text with a comma, and empty for none."""

    place: str
    year: int
    number: str
    group: str = ""


def original(values: Iterable[Value], unit: str) -> bytes:
    """The ZIP file that GUS would publish: the values and the dictionary of their ids."""
    values = list(values)
    places = {name: FIRST_PLACE + n for n, name in enumerate(dict.fromkeys(value.place for value in values))}
    groups = {name: FIRST_GROUP + n for n, name in enumerate(dict.fromkeys(v.group for v in values if v.group))}
    lines = [";".join(VALUE_COLUMNS) + ";"]
    for number, value in enumerate(values, 1):
        cells = {
            "rowNumber": number, "id_zmienna": 1013, "id_przekroj": 396, "id_wymiar_1": 2,
            "id_pozycja_1": places[value.place], "id_okres": 282, "id_sposob_prezentacji_miara": 93,
            "id_daty": value.year, "id_brak_wartosci": 253, "id_tajnosci": 43, "wartosc": value.number, "precyzja": 0,
        }  # fmt: skip
        if value.group:
            cells |= {"id_wymiar_2": GROUPS, "id_pozycja_2": groups[value.group]}
        lines.append(";".join(str(cells.get(column, "")) for column in VALUE_COLUMNS) + ";")
    names = [
        ("id_zmienna", "Zmienna", 1013, "Ludność"),
        ("id_przekroj", "Przekrój", 396, "Polska, województwa"),
        ("id_wymiar_1", "Wymiar", 2, "Polska, województwa"),
        *(("id_pozycja_1", "Pozycja", key, name) for name, key in places.items()),
        *([("id_wymiar_2", "Wymiar", GROUPS, "Grupa")] if groups else []),
        *(("id_pozycja_2", "Pozycja", key, name) for name, key in groups.items()),
        ("id_okres", "Okres", 282, "rok - dane roczne - rok"),
        ("id_sposob_prezentacji_miara", "Sposób prezentacji", 93, unit),
    ]
    words = ["nazwa_kolumny;nazwa_slownika;id_elementu;opis;", *(f"{a};{b};{c};{d};" for a, b, c, d in names)]
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr(f"{BLOCK}_pl.csv", "\n".join(lines) + "\n")
        archive.writestr(f"{BLOCK}_Slowniki.csv", "\n".join(words) + "\n")
    return body.getvalue()


def put_places(store: Store, places: Mapping[str, str]) -> None:
    """The tables of other parts that the loader reads: names of GUS to areas, and the empty lists of sex and age."""
    rows = [{"source_system": SOURCE, "source_code": name, "geography_key": key} for name, key in places.items()]
    store.put("gold_stage.map_geography", rows)
    for name, key in (("map_sex", "sex_key"), ("map_age", "age_key")):
        columns = ("source_system", "source_dimension", "source_code", key, "match_type")
        store.put(f"gold_stage.{name}", [], pa.schema([(column, pa.string()) for column in columns]))


def land(store: Store, values: Iterable[Value], unit: str = "osoba", version: int = 1) -> str:
    """A new original file, loaded as far as the clean table; gives its address in the store."""
    token = f"202501{version:02d}T000000Z"
    body, name = original(values, unit), f"{BLOCK}_pl"
    key = store.land(SOURCE, name, body, version=token, extension="zip", receipt={"schema_version": 2})
    store.step(SOURCE, "bronze.load")
    return key


def program(store: Store, source: str, activity: str, *more: str) -> str:
    """Runs a step of the pipeline; gives what it printed, also when it ended badly, and "exit <number>" at the end."""
    words = ["activity", "--source", source, "--activity", activity, *more]
    code = f"import run, sys\nend = run.main({words!r})\nprint(f'exit {{end}}')"
    return store.program([sys.executable, "-c", code])


def write(store: Store) -> dict[str, Any]:
    """Writes the block into Gold as the pipeline does; gives the summary, with the exit code as "exit"."""
    return summary(program(store, SOURCE, "gold.observations", "--filter", "*"), f"{SOURCE}-gold-observations")


def summary(printed: str, operation: str) -> dict[str, Any]:
    """The summary that a loader prints as one line of JSON."""
    found = [line for line in printed.splitlines() if line.startswith("{") and f'"{operation}"' in line]
    if not found:
        raise ProofError(f"the loader printed no summary\n{printed[-3000:]}")
    return {**json.loads(found[-1]), "exit": int(printed.split("\nexit ")[-1].split()[0])}


def load(store: Store, values: Iterable[Value], unit: str = "osoba", version: int = 1) -> dict[str, Any]:
    """Original file to facts; gives the summary."""
    land(store, values, unit, version)
    return write(store)


def in_gold(store: Store, *columns: str) -> list[dict[str, Any]]:
    """The facts of the dataset, with these columns only when some are named."""
    return store.rows(FACT, *columns) if store.exists(FACT) else []


def reasons(done: Mapping[str, Any]) -> list[str]:
    """Why blocks were refused, or could not be written, in the words of the summary."""
    blocks = [*done.get("rejected_blocks", []), *done.get("excluded_blocks", []), *done.get("failed_blocks", [])]
    return [str(block["error"]) for block in blocks]


STAND_IN = '''"""Stands in for the places of OPER-014 in a proof."""

import json
from pathlib import Path

import duckdb

ANSWER = {answer!r}
ASKED = Path({asked!r})


def functions(place, root=None):
    return {{"unit_rule": "proof:none"}} if ANSWER and place == "before_replace" else {{}}


def before_plan():
    return None


def before_replace(table, new, source):
    if not table.startswith("gold.") or not ANSWER:
        return True, ""

    def rows(files):
        names = [str(file) for file in files]
        return duckdb.execute("select count(*) from read_parquet(?)", [names]).fetchone()[0]

    paths = isinstance(new, Path) and all(isinstance(path, Path) for path in source)
    with ASKED.open("a") as file:
        file.write(json.dumps([table, rows([new]), rows(source), paths]) + "\\n")
    return tuple(ANSWER)


def table_failed(table, error):
    return None


def end(result):
    return None
'''


def answers(product: Product, answer: tuple[bool, str] | None) -> Path:
    """Puts one registered function that gives this answer into the copy, or none; gives the file in which it writes
    for each question about Gold: table, rows of the new block, rows it was made from, both given as paths."""
    asked = product.root / "asked.jsonl"
    package = "warehouse/build_parts/__init__.py"
    if not (product.root / package).exists():
        product.write(package, "")
    product.write("warehouse/build_parts/places.py", STAND_IN.format(answer=answer, asked=str(asked)))
    return asked


def later(column: str) -> str:
    """Kind and place of a column that came later: it must stay out of FACT_COLUMNS, which is part of every recipe."""
    settings = importlib.import_module("warehouse.observations_parts.settings")
    kind = dict(settings.LATER_COLUMNS).get(column, "missing")
    return f"{kind}{', and in FACT_COLUMNS' if column in dict(settings.FACT_COLUMNS) else ''}"


def forget(store: Store) -> list[str]:
    """Makes the table of facts one that was written before the later columns came; gives those it had."""
    from ingestion.common.r2 import catalog

    table = catalog().load_table(FACT)
    names = [field.name for field in table.schema().fields if field.name in ("loaded_at", "common_value")]
    with table.update_schema(allow_incompatible_changes=True) as update:
        for name in names:
            update.delete_column(name)
    return names
