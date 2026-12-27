"""Rules of the parts, found by the name of their function (OPER-037).

A part adds a rule by a Python file outside ops/proof with one or more of the three functions below at its top
level. Files are found by reading their text (ast), and only those with such a function are imported. This file and the
folder warehouse/build_parts hold functions of the same names and are no rules; folders whose name begins with a dot and
node_modules are not searched. A file is imported by its place under root. Of two files with the same name, the second
stands under its path without ".py" in the answers of before_replace and after_build.

ops/runs/steps.yaml starts the three functions at the end of this file:
    rules.pull_request: {run: "ops.runs.find_rules:pull_request", when: a pull request}
    rules.before_replace: {run: "ops.runs.find_rules:one_answer", at: before_replace}
    rules.after_build: {run: "ops.runs.find_rules:end", at: end}
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]  # read at every call by the functions without a root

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


def pull_request() -> int:
    """The step of the check: what check_pull_request finds and the list of rules, in the summary. 1 when it is red."""


def one_answer(table: str, new: Path, source: list[Path]) -> str:
    """The answers of before_replace as one: "yes", "yes: <notes joined by '; '>" or "no: <file>: <reason>"."""


def connect() -> duckdb.DuckDBPyConnection:
    """The tables of the store, for reading only."""


def end(result: dict[str, str]) -> None:
    """After a build: the texts of after_build stand in the summary of the run, under the name of the file."""
