"""The tables that are late because a table failed (OPER-031), kept in _control/state/late_tables.json."""

SHARED_LISTS = ("dim_geography", "dim_unit", "dim_source", "dim_indicator", "dim_calendar", "kpi", "kpi_measure")
STATE = "_control/state/late_tables.json"


def late(failed: list[str], made_from: dict[str, list[str]]) -> dict[str, str]:
    """The failed tables and all made from them, with the reason: "own error" or "waits for <table>".

    made_from: each table with the tables it reads directly. All names in the form "silver.x"."""


def stops(failed: list[str]) -> bool:
    """True when a shared list is among the failed tables."""


def write(tables: dict[str, dict[str, str]]) -> None:
    """Keeps the whole list: table to {"reason": ..., "since": "YYYY-MM-DD"}. An empty list is kept too."""


def read() -> dict[str, dict[str, str]]:
    """The kept list; empty when there is no file."""
