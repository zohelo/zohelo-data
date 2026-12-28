"""What every value in Gold must have (FACTS-005): a source, a unit, a period and an area, one value per series and
period, a key of the list of areas, and the day of loading.

refusal() names the faults of a block's finished rows; complete() writes the rows with loaded_at and gives an empty
value without a status the status "missing".
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb

NOT_MATCHED = "_X"  # the row of the list of areas for a publisher's area code that has no match

GAPS = (  # the columns a value must have, with the words that name a value without it
    ("source_system is null or source_system = ''", "without a source"),
    ("unit_key is null or unit_key = ''", "without a unit"),
    ("date_key is null", "without a period"),
    ("geography_key is null or geography_key = ''", "without an area"),
)

EMPTY_VALUE = "value is null and (observation_status_key is null or observation_status_key in ('', 'ok'))"

MISSING = "missing"  # the status of an empty value that the publisher gave no reason for

NO_REASON = "no reason given"


def today() -> date:
    """The day of this run in UTC, which becomes loaded_at."""
    return datetime.now(UTC).date()


def refusal(rows: Path, known: dict[str, set[int]]) -> str:
    """ "refused: ..." for a block that may not be written, else "". known: column of a key to the keys of its list."""
    path = _quoted(rows)
    faults = _gaps(path)
    doubled = _doubles(path)
    if doubled:
        faults.append(_first(doubled))
    if "geography_sk" in known:
        unknown = _unknown(path, known["geography_sk"])
        if unknown:
            faults.append(_first(unknown))
    return "refused: " + "; ".join(faults) if faults else ""


def complete(rows: Path, target: Path, day: date) -> dict[str, Any]:
    """Writes the rows with loaded_at (DATE) as the last column; {"not_matched": 1, "missing": 1, "notes": [...]}."""
    path = _quoted(rows)
    not_matched, missing = duckdb.sql(
        f"select count(*) filter (where geography_key = '{NOT_MATCHED}'), count(*) filter (where {EMPTY_VALUE}) "
        f"from read_parquet('{path}')"
    ).fetchone()
    status = f"case when {EMPTY_VALUE} then '{MISSING}' else observation_status_key end"
    duckdb.sql(
        f"copy (select * replace ({status} as observation_status_key), date '{day.isoformat()}' as loaded_at "
        f"from read_parquet('{path}')) to '{_quoted(target)}' (format parquet, compression zstd)"
    )
    notes = [f"missing: {missing} value{_s(missing)}, {NO_REASON}"] if missing else []
    return {"not_matched": not_matched, "missing": missing, "notes": notes}


def _quoted(path: Path) -> str:
    """The path as it stands in a SQL string."""
    return str(path).replace("'", "''")


def _s(number: int) -> str:
    """The plural ending for a count."""
    return "" if number == 1 else "s"


def _count(number: int, words: str) -> str:
    """A count of values with the words that name them, such as "2 values without a unit"."""
    return f"{number} value{_s(number)} {words}"


def _first(items: list[str]) -> str:
    """The first of the faults, and "and N more" when N further ones follow."""
    more = len(items) - 1
    return items[0] + (f" and {more} more" if more else "")


def _gaps(path: str) -> list[str]:
    """The values without a source, unit, period or area, in the order of GAPS."""
    counts = duckdb.sql(
        "select " + ", ".join(f"count(*) filter (where {cond})" for cond, _ in GAPS) + f" from read_parquet('{path}')"
    ).fetchone()
    return [_count(number, words) for number, (_, words) in zip(counts, GAPS, strict=True) if number]


def _doubles(path: str) -> list[str]:
    """The series and periods that have more than one value, as "double <series> <period>"."""
    found = duckdb.sql(
        f"select series_key, min(period_label) from read_parquet('{path}') group by series_key, date_key "
        "having count(*) > 1 order by series_key, date_key"
    ).fetchall()
    return [f"double {series} {label}" for series, label in found]


def _unknown(path: str, known: set[int]) -> list[str]:
    """The keys of the block's areas that the list does not have, lowest first; a row of no match is not compared."""
    found = duckdb.sql(
        f"select distinct geography_sk from read_parquet('{path}') "
        f"where geography_sk is not null and geography_key is distinct from '{NOT_MATCHED}'"
    ).fetchall()
    return [f"unknown key {key}" for key in sorted(value for (value,) in found if value not in known)]
