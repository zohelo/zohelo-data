"""One row per key and no empty key in a clean table (CLEAN-001).

The key of a table of dbt is the text of its test `unique` in warehouse/models/silver/**/*.yml, of its first one without
a condition `where`; the tests of the table stand before those of its columns. The columns are the names in that text,
in their order and once each, without the words of SQL (cast, as, date, varchar, coalesce, concat_ws, row) and without
what stands in quotes. A column inside coalesce(...) may be empty. When every test `unique` has a `where`, the first
one counts, and only the rows that meet its condition are looked at.
Tables that are built file by file have no such test. Their loaders look for double rows themselves; for those in KEYS
this rule asks too.
ROOT is read at every call, so a proof can name another folder; the descriptions of one folder are read once, because a
load asks for thousands of parts.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# in the form of a test `unique`; the columns are those of SILVER_KEY in ingestion/to_bronze/gus_dbw/entities.py
KEYS = {
    "silver.dbw_observations": "concat_ws('|', entity_id, indicator_id, section_id, period_id, presentation_id, year, "
    + ", ".join(f"coalesce({part}_{n}_id, 0)" for n in range(1, 10) for part in ("dimension", "position"))
    + ")"
}


def key(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key of the table "silver.x"; empty when it has none."""


def may_be_empty(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key that stand inside coalesce(...)."""


def faults(new: Path, columns: list[str], optional: list[str] | None = None) -> list[str]:
    """The faults of a Parquet file. "empty area: 3 rows" for each column of the key without `optional`, in their order;
    "double: PL, 2024" for each key that is there twice, in the order of the keys; of more than three double keys the
    first three and "double: 5 keys in all". A key with an empty column is no double key, unless it may be empty."""


def check_pull_request(root: Path) -> list[str]:
    """ "silver.x: no test unique" for every table under `models` in warehouse/models/silver/**/*.yml and every file
    warehouse/models/silver/**/*.sql without a test `unique`. No table is exempt and there is no list of such tables."""


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: " and the faults joined by "; "; "yes" for a table outside silver and for one without a key."""
