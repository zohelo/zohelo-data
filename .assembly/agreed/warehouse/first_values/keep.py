"""The first published values of the main series, table meta.first_published_value (KITS-001). No row is removed."""

from pathlib import Path
from typing import Any

TABLE = "meta.first_published_value"
AREA = "PL"
COLUMNS = ("series", "area", "period", "value", "seen", "replaced", "raw_sha256")
# all are texts but value (double); series is the "code" of series.yaml, period the period_label of Gold, seen and
# replaced "YYYY-MM-DD", replaced "" as long as the value stands


def series(path: Path | None = None) -> list[dict[str, Any]]:
    """The list of series.yaml: {"source", "code", "reason"} and for some "row"."""


def now() -> list[dict[str, Any]]:
    """What stands in Gold for the list, as rows with "" in replaced: from the tables gold.fact_<subject>_<frequency>
    (which ones: gold.dim_indicator, as warehouse/kpi.py does), only AREA and only the total of a measure (is_total of
    gold.dim_series). seen is the day of source_version ("20261229T080000Z"), raw_sha256 the original file. When two
    rows stand for one series and period, neither is taken, and one warning names the series."""


def changes(kept: list[dict[str, Any]], new: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(rows to add, kept rows with the date in "replaced"). The open row of a series, area and period is the one with
    "" in replaced. A new value that differs from it is added, and the open row gets the "seen" of the new one. An equal
    value, and one that was seen before the open row, give nothing."""


def held() -> list[dict[str, Any]]:
    """All rows of the table; [] while there is no table."""


def write(added: list[dict[str, Any]], closed: list[dict[str, Any]]) -> None:
    """Adds the rows and puts "replaced" into the kept rows that have an end now, in one commit; makes the table when it
    is missing. Writes nothing when both lists are empty."""


def main() -> int:
    """The step gold.first_values, daily: writes changes(held(), now()). Answers 0."""
