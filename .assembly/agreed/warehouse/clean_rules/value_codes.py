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

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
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


def look_up(source: str, publisher_code: str | None) -> str:
    """The common code; "normal" for no code (None or an empty text) and for a sign whose `code` is empty."""


def read(source: str, value: float | None, publisher_code: str | None) -> tuple[float | None, str]:
    """The value and its common code. A value that is missing, secret or not applicable is None when it is 0 or empty;
    another number stays, because no number of a publisher is dropped."""


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: unknown code q in gus_dbw: 3 rows, for example 7_1_2, 282". One such text for each unknown code,
    in the order of the codes, joined by "; "; the example is the first row in the order of its columns, their values
    joined by ", ". The signs are read in the original files. "yes" for every table that is not in FILES."""


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """ "silver.x (nbp): 12 empty values without a code" for each table of dbt with `value_codes` in its description
    that stands in the store and has rows whose value and signs are all empty, by name."""
