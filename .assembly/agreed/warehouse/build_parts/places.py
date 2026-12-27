"""The places of the build where a part can join in (OPER-014).

A steps.yaml of a part names a function for a place with
    <name>: {run: "<module>:<function>", at: before_plan | before_replace | table_failed | end}
"""

from pathlib import Path

PLACES = ("before_plan", "before_replace", "table_failed", "end")


def functions(place: str, root: Path | None = None) -> dict[str, str]:
    """Name to "<module>:<function>" of everything registered for the place, in the order of the names."""


def before_plan() -> None:
    """Starts every function of this place without an input."""


def before_replace(table: str, new: Path, source: list[Path]) -> tuple[bool, str]:
    """Asks every function; each gets the same three things and answers "yes", "yes: <note>" or "no: <reason>".

    (True, "<notes joined by '; '>") when all say yes, else (False, "<name>: <reason>") of the first "no". A function
    that breaks off counts as "no" with the text "<name> failed: <error>"."""


def table_failed(table: str, error: str) -> None:
    """Tells every function of this place the name of the table and the text of the error."""


def end(result: dict[str, str]) -> None:
    """Tells every function of this place how the build ended: table ("silver.x") to "built", "failed" or "skipped"."""
