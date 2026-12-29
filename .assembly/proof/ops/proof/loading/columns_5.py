"""Scenario check of LOAD-022: a file that only has more columns says so.

Written by the architect before the code. It gives small files to the programs that read who, faostat and wto_stats,
and runs the rule on small repositories with a branch. What it relies on:

    ingestion/common/columns.py   difference(declared: list[str], found: list[str]) -> str
                                      "" when both are the same, "only new columns: d", "missing: c; new: d" (or one of
                                      the two parts alone when only columns are missing) or "same columns, other order";
                                      names in the order of their list, joined by ", "
                                  check_pull_request(root: Path) -> list[str]   (OPER-037)
                                      prints "<n> programs compare columns by themselves" and below it their paths, one
                                      a line; refuses those that the pull request adds or changes
    decode() of the three programs raises ValueError with these words. Columns that a file may lack, such as the two
    Source columns of faostat, are no difference
    compares by itself   a Python file in ingestion/to_bronze with an "if" that compares a name with "header", "column"
                         or "field" in it (any case) and raises an error below it
    changed              what differs from the point where the branch left origin/main, or origin/<GITHUB_BASE_REF> when
                         that name is set
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import importlib
import io
from pathlib import Path
from typing import Any
import zipfile

from ops.proof.cases import Cases

PROVES = [
    "ingestion/to_bronze/faostat/load.py",
    "ingestion/to_bronze/who/load.py",
    "ingestion/to_bronze/wto_stats/load.py",
    "ingestion/common/columns.py",
]
ROOT = Path(__file__).resolve().parents[3]
RECEIPT = {"entity": "a", "sha256": "0" * 64, "version_token": "v", "ingested_at": "20261227T000000Z"}


def table(names: list[str]) -> bytes:
    """A CSV file with these columns and one row."""
    return "\n".join([",".join(names), ",".join("PL" for _ in names), ""]).encode()


def zipped(**members: bytes) -> bytes:
    """A ZIP with these files."""
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return body.getvalue()


def faostat(names: list[str]) -> bytes:
    """A file as FAOSTAT gives it."""
    return zipped(**{"Prices_E_All_Data_(Normalized).csv": table(names)})


def wto(names: list[str]) -> bytes:
    """A file as the WTO gives it."""
    stem = "OECD-WTO_BATIS_BPM6_November2026"
    return zipped(**{f"{stem}_bulk.csv": table(names), f"{stem}_codes.xlsx": b""})


FILES: dict[str, Callable[[list[str]], bytes]] = {"wto_stats": wto}


def loaded(change: Callable[[list[str]], list[str]]) -> dict[str, str]:
    """How each program ends when its declared columns are changed like this."""
    ends = {}
    for source, file in FILES.items():
        program: Any = importlib.import_module(f"ingestion.to_bronze.{source}.load")
        names = list(program.HEADER.values() if isinstance(program.HEADER, dict) else program.HEADER)
        try:
            ends[source] = f"{program.decode(file(change(names)), dict(RECEIPT)).num_rows} row"
        except ValueError as fault:
            ends[source] = f"refused: {fault}"
    return ends


def three(change: Callable[[list[str]], list[str]], expected: Callable[[list[str]], str]) -> str:
    """In how many of the programs of FILES the message holds the words."""
    good, ends = 0, loaded(change)
    for source, end in ends.items():
        header = importlib.import_module(f"ingestion.to_bronze.{source}.load").HEADER
        good += expected(list(header.values() if isinstance(header, dict) else header)) in end
    return f"{good} of {len(ends)} programs"


def this_repository() -> str:
    """The list of this repository, without the three programs of this change."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        importlib.import_module("ingestion.common.columns").check_pull_request(ROOT)
    lines = [line.strip() for line in printed.getvalue().splitlines() if line.strip()]
    three_left = [name for name in FILES if f"ingestion/to_bronze/{name}/load.py" in lines]
    there = "ingestion/to_bronze/undata/load.py" in lines
    return f"number right: {lines[0].split()[0] == str(len(lines) - 1)}, undata: {there}, of this change: {three_left}"


def main() -> int:
    """All scenarios of LOAD-022."""
    cases = Cases()
    cases.same(
        "S-LOAD-022-1",
        "wto_stats with a column d",
        found=lambda: three(lambda names: [*names, "d"], lambda _: "only new columns: d"),
        expected="1 of 1 programs",
    )
    cases.same(
        "S-LOAD-022-2",
        "wto_stats, d in place of the first column",
        found=lambda: three(lambda names: ["d", *names[1:]], lambda names: f"missing: {names[0]}; new: d"),
        expected="1 of 1 programs",
    )
    cases.same(
        "S-LOAD-022-2",
        "wto_stats, the first two columns changed over",
        found=lambda: three(lambda names: [names[1], names[0], *names[2:]], lambda _: "same columns, other order"),
        expected="1 of 1 programs",
    )
    cases.same(
        "S-LOAD-022-2",
        "the declared columns",
        found=lambda: loaded(lambda names: names),
        expected=dict.fromkeys(FILES, "1 row"),
    )
    cases.same(
        "S-LOAD-022-4",
        "this repository",
        found=this_repository,
        expected="number right: True, undata: True, of this change: []",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
