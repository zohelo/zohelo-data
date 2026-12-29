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

from __future__ import annotations

import argparse
import ast
import importlib.util
import os
from pathlib import Path
from types import ModuleType
from typing import Any

import duckdb

from ingestion.common import catalog_budget, r2
from ops import gold_keys

ROOT = Path(__file__).resolve().parents[2]  # read at every call by the functions without a root
KINDS = ("check_pull_request", "before_replace", "after_build")
LEFT_OUT = (Path("ops/proof"), Path("ops/runs/find_rules.py"), Path("warehouse/build_parts"))
FAULTS = (
    AttributeError,
    ImportError,
    LookupError,
    OSError,
    RuntimeError,
    SyntaxError,
    TypeError,
    ValueError,
    duckdb.Error,
)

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


def _hidden(rel: Path) -> bool:
    """Folders whose name begins with a dot, and node_modules."""
    return any(part.startswith(".") or part == "node_modules" for part in rel.parts)


def _candidates(root: Path) -> list[Path]:
    """The Python files under root that may hold a rule, as paths from root."""
    found = [path.relative_to(root) for path in sorted(root.rglob("*.py"))]
    return [rel for rel in found if not _hidden(rel) and not any(rel.is_relative_to(folder) for folder in LEFT_OUT)]


def _defined(root: Path, rel: Path) -> list[str]:
    """The functions of KINDS that stand at the top level of the file, in the order of the file."""
    try:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"), filename=rel.as_posix())
    except (OSError, SyntaxError, ValueError) as fault:
        raise RuleError(f"{rel.as_posix()} broke off: {fault}") from fault
    return [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in KINDS]


def _listed(root: Path) -> list[Path]:
    """The files with a rule of any kind, as paths from root."""
    return [rel for rel in _candidates(root) if _defined(root, rel)]


def rules(kind: str, root: Path) -> list[Path]:
    """The files under root that hold the function named kind, as paths from root, in their order."""
    return [rel for rel in _candidates(root) if kind in _defined(root, rel)]


def _keys(files: list[Path]) -> dict[str, Path]:
    """Every file by its name without ".py"; the second file of one name stands under its path without ".py"."""
    keys: dict[str, Path] = {}
    for rel in files:
        name = rel.stem if rel.stem not in keys else rel.with_suffix("").as_posix()
        keys[name] = rel
    return keys


def _load(root: Path, rel: Path) -> ModuleType:
    """The file as a module, under the dotted name of its place under root."""
    try:
        spec = importlib.util.spec_from_file_location(".".join(rel.with_suffix("").parts), root / rel)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except FAULTS as fault:
        raise RuleError(f"{rel.as_posix()} broke off: {fault}") from fault
    return module


def _call(root: Path, rel: Path, kind: str, args: tuple[Any, ...]) -> Any:
    """Starts the function kind of the file with args; a fault of the function is a RuleError with the file's name."""
    module = _load(root, rel)
    try:
        return getattr(module, kind)(*args)
    except FAULTS as fault:
        raise RuleError(f"{rel.as_posix()} broke off: {fault}") from fault


def _each(root: Path, kind: str, args: tuple[Any, ...]) -> dict[str, Any]:
    """The answer of the function kind of every file that holds it, by the name of the file."""
    keys = _keys(rules(kind, root))
    return {name: _call(root, rel, kind, args) for name, rel in keys.items()}


def _plural(count: int) -> str:
    """The number with the word rule, in the plural unless it is one."""
    return f"{count} rule" if count == 1 else f"{count} rules"


def _summary(lines: list[str]) -> None:
    """Adds the lines to the summary of the run; without a summary file they are printed."""
    text = "".join(f"{line}\n" for line in lines)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(text)
    else:
        print(text, end="")


def check_pull_request(root: Path) -> list[str]:
    """Every fault of every rule as "<file>: <text>"; the program prints them after "failed: " and ends with 1."""
    found = [(rel, _call(root, rel, "check_pull_request", (root,))) for rel in rules("check_pull_request", root)]
    return [f"{rel.as_posix()}: {text}" for rel, texts in found for text in texts]


def before_replace(table: str, new: Path, source: list[Path]) -> dict[str, str]:
    """The answer of every rule by the name of its file without ".py"."""
    return _each(ROOT, "before_replace", (table, new, source))


def after_build(db: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """The texts of every rule by the name of its file without ".py"."""
    return _each(ROOT, "after_build", (db,))


def _print_list(root: Path) -> int:
    """Prints the files with a rule of any kind, then how many there are."""
    files = _listed(root)
    for rel in files:
        print(rel.as_posix())
    print(_plural(len(files)))
    return 0


def _print_check(root: Path) -> int:
    """Prints the files with a check and every fault; 1 when there is a fault."""
    files = rules("check_pull_request", root)
    for rel in files:
        print(rel.as_posix())
    faults = check_pull_request(root)
    for fault in faults:
        print(f"failed: {fault}")
    if faults:
        return 1
    print(f"passed, {_plural(len(files))} started")
    return 0


def main(arguments: list[str] | None = None) -> int:
    """`python ops/runs/find_rules.py check_pull_request|list [--root <folder>]`: runs or prints the rules."""
    parser = argparse.ArgumentParser(description="Runs the checks of the parts or lists their rules.")
    parser.add_argument("command", choices=["check_pull_request", "list"])
    parser.add_argument("--root", type=Path, default=None, help="the folder of the repository")
    args = parser.parse_args(arguments)
    root = args.root or ROOT
    try:
        return _print_list(root) if args.command == "list" else _print_check(root)
    except RuleError as error:
        print(f"failed: {error}")
        return 1


def pull_request() -> int:
    """The step of the check: what check_pull_request finds and the list of rules, in the summary. 1 when it is red."""
    try:
        files = rules("check_pull_request", ROOT)
        faults = check_pull_request(ROOT)
    except RuleError as error:
        _summary([f"failed: {error}"])
        return 1
    _summary(["rules started:", *(f"  {rel.as_posix()}" for rel in files), *(f"failed: {fault}" for fault in faults)])
    return 1 if faults else 0


def one_answer(table: str, new: Path, source: list[Path]) -> str:
    """The answers of before_replace as one: "yes", "yes: <notes joined by '; '>" or "no: <file>: <reason>"."""
    notes: list[str] = []
    for name, answer in before_replace(table, new, source).items():
        word, _, text = answer.partition(":")
        if word.strip() == "no":
            return f"no: {name}: {text.strip()}"
        if word.strip() != "yes":
            raise RuleError(f"{name} broke off: answer {answer!r} is neither yes nor no")
        if text.strip():
            notes.append(text.strip())
    return ("yes: " + "; ".join(notes)) if notes else "yes"


def connect() -> duckdb.DuckDBPyConnection:
    """The stored tables, for reading only, under the names silver.x, gold.y and meta.z."""
    db = gold_keys.connect()
    db.execute("USE r2.gold")  # a name such as silver.x is now looked up in the stored tables
    return db


def _after_build() -> dict[str, list[str]]:
    """The texts of after_build over the stored tables; the requests of the reading are counted."""
    db = connect()
    try:
        return after_build(db)
    finally:
        if db:
            r2.add_catalog_calls(catalog_budget.duckdb_requests(db), duckdb=True)
            db.close()


def end(result: dict[str, str]) -> None:
    """After a build: the texts of after_build stand in the summary of the run, under the name of the file."""
    if not rules("after_build", ROOT):
        return  # nothing is asked of the storage without need
    try:
        found = _after_build()
    except duckdb.Error as fault:  # a build that ended well stays good: warehouse/build_parts/places.py warns
        raise RuntimeError(f"the stored tables cannot be read: {fault}") from fault
    _summary([line for name, texts in found.items() for line in (f"{name}:", *texts)])


if __name__ == "__main__":
    raise SystemExit(main())
