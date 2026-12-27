"""Rules of the parts, found by the name of their function (OPER-037).

A part adds a rule by a Python file outside ops/proof with one or more of the three functions below at its top
level. Files are found by reading their text (ast), and only those with such a function are imported. This file and the
folder warehouse/build_parts hold functions of the same names and are no rules.
"""

from pathlib import Path

import duckdb

# What a file with a rule holds:
#   def check_pull_request(root: Path) -> list[str]
#       root: the folder of the repository. One text per fault, an empty list when there is none.
#   def before_replace(table: str, new: Path, source: list[Path]) -> str
#       table: "silver.x" or "gold.y"; new: the new part as a Parquet file; source: the Parquet files it was made from.
#       Answers "yes", "yes: <note>" or "no: <reason>". A rule about other tables answers "yes".
#   def after_build(db: duckdb.DuckDBPyConnection) -> list[str]
#       db: a connection in which the tables stand as silver.x, gold.y, meta.z. One text per line of the summary.


class RuleError(RuntimeError):
    """A rule broke off; the text is "<file> broke off: <error>"."""


def rules(kind: str, root: Path) -> list[Path]:
    """The files under root that hold the function named kind, as paths from root, in their order."""


def check_pull_request(root: Path) -> list[str]:
    """Every fault of every rule as "<file>: <text>"; the program prints them after "failed: " and ends with 1."""


def before_replace(table: str, new: Path, source: list[Path]) -> dict[str, str]:
    """The answer of every rule by the name of its file without ".py"."""


def after_build(db: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """The texts of every rule by the name of its file without ".py"."""


def main(arguments: list[str] | None = None) -> int:
    """`python ops/runs/find_rules.py check_pull_request|list [--root <folder>]`: runs or prints the rules."""
