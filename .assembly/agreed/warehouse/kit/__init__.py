"""The research kit: files for people who calculate with our data. Each program of this folder makes one file or answers
one question.

A program that makes a file holds `rows(...)`, which makes the rows from given tables and needs no store, and `main()`,
the step that reads the tables and writes the file with `write` below. A ready analysis holds pure functions and
`main(arguments)`, started by hand with a kit file; it prints its sentences, or "refused: <reason>" and answers 1 when a
function raises ValueError(<reason>)."""

from collections.abc import Sequence

import pandas as pd
import pyarrow as pa

FOLDER = "06_published/kit"


def write(name: str, table: pa.Table, description: str) -> list[str]:
    """Writes <FOLDER>/<name>.csv (UTF-8, comma, decimal point) and <name>.md into STORAGE_LAKEHOUSE_BUCKET_NAME;
    answers the two addresses."""


def load(path: str) -> pd.DataFrame:
    """The table of a kit file: "area" (text), "period" (the first day of the period, datetime64) and one column of
    numbers per variable; a cell without a value is NaN. path is a .zip as the portal saves it (table.parquet when it is
    there, else table.csv), or a .csv or .parquet. Periods of a CSV: "2024", "2024-S1", "2024-Q3", "2024-11"."""


def codebook(path: str) -> pd.DataFrame:
    """codebook.csv of a kit file, all columns as text."""


def series(frame: pd.DataFrame, column: str, area: str = "") -> pd.Series:
    """The values of a column by period, in order, without NaN. ValueError "<column> is not in the file"; "2 areas, name
    one" when the file has several and none is named."""


def picture(lines: dict[str, pd.Series], band: tuple[pd.Series, pd.Series] | None = None) -> str:
    """An SVG text: one <polyline> per line with its name as text, before them one <polygon> for the band (low, high),
    and the first and the last period and the smallest and the largest value as text."""


def neighbours(path: str) -> Sequence[tuple[str, str]]:
    """The pairs (area, neighbour) of neighbours.csv, without the areas that have none."""
