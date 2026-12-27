"""The research kit: files for people who calculate with our data. Each program of this folder makes one file.

A program holds `rows(...)`, which makes the rows from given tables and needs no store, and `main()`, the step that
reads the tables and writes the file with `write` below."""

import pyarrow as pa

FOLDER = "06_published/kit"


def write(name: str, table: pa.Table, description: str) -> list[str]:
    """Writes <FOLDER>/<name>.csv (UTF-8, comma, decimal point) and <name>.md; answers the two addresses."""
