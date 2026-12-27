"""Scenario check of LOAD-013: the clean values that are built file by file are asked too.

Written by the architect before the code. It builds the parts of dbw_observations with warehouse/entity.py from small
files made here. What it relies on:

    warehouse/build_parts/places.py   before_replace(table, new, source) gives (True, notes) or (False, "<name>:
                                      <reason>"), as agreed for OPER-014; a stand-in answers here
    apply() asks it after its own checks and before it gives its result, with the name "silver.<model>", the path of
    the new part and the list of paths of the files it was made from. All paths are files on this machine: a file of
    the store is copied first, and only when there is something to ask for (places.functions("before_replace")).
    A refusal raises EntityModelError, whose text ends with the words of the function, and the new part is deleted. A
    function that breaks off ("<name> failed: ...") raises EntityRunError, so the file is tried again in the next run.
    A note is printed as "silver.<model>: <note>". The models gold_* are no clean values and are not asked.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/entity.py"]
MODEL = "dbw_observations"
PAIRS = [f"id_{name}_{n}" for n in range(1, 10) for name in ("wymiar", "pozycja")]
Answer = tuple[bool, str]
Asked = Callable[[str, Path, list[Path]], Answer]


def original(folder: Path, name: str, code: str = "1") -> Path:
    """One file of original values with two rows; `code` stands in the column of the missing values."""
    row = dict.fromkeys(["id_zmienna", "id_przekroj", *PAIRS, "id_okres", "id_sposob_prezentacji_miara"], "7")
    more = {"id_daty": "2025", "id_tajnosci": "0", "id_flaga": "0", "precyzja": "1", "source_version": "v1"}
    rows = [
        {"entity_id": name, **row, **more, "id_brak_wartosci": code, "wartosc": value, "raw_sha256": f"{name:>064}"}
        for value in ("12,5", "")
    ]
    path = folder / f"{name}.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    return path


def yes(*_: Any) -> Answer:
    """No function has anything against it."""
    return True, ""


def looks_for_q(_table: str, _new: Path, source: list[Path]) -> Answer:
    """A function that reads the original file and refuses the code q."""
    found = duckdb.execute("SELECT count(*) FROM read_parquet(?) WHERE id_brak_wartosci = 'q'", [str(source[0])])
    return (False, "value_codes: unknown code q") if (found.fetchone() or (0,))[0] else (True, "")


class Parts:
    """Builds parts while the registered functions answer as told."""

    def __init__(self, answer: Asked, registered: bool = True) -> None:
        self.answer, self.registered = answer, registered
        self.asked: list[tuple[str, Path, list[Path]]] = []
        self.printed = ""

    def ask(self, table: str, new: Path, source: list[Path]) -> Answer:
        """What stands in for the functions of the place."""
        self.asked.append((table, new, source))
        return self.answer(table, new, source)

    def build(self, files: list[Path], folder: Path, model: str = MODEL, **more: Any) -> dict[str, str]:
        """The name of each file and how its part ended."""
        ends = {}
        names = {"value_codes": "ops.proof.none:none"} if self.registered else {}
        printed = io.StringIO()
        place = "warehouse.build_parts.places"
        with stand_in(place, before_replace=self.ask, functions=lambda *_, **__: names):
            entity = importlib.import_module("warehouse.entity")
            for file in files:
                part = folder / f"{file.stem}.{model}.new"
                try:
                    with contextlib.redirect_stdout(printed):
                        result = entity.apply(model, str(file), part, **more)
                    ends[file.stem] = f"{result['rows']} rows"
                except (entity.EntityModelError, entity.EntityRunError) as fault:
                    ends[file.stem] = f"{type(fault).__name__}{'' if not part.exists() else ', part left'}: {fault}"
        self.printed = printed.getvalue()
        return ends


def ten_files(folder: Path) -> str:
    """The parts of ten files, of which one holds the code q."""
    files = [original(folder, f"file{n}", "q" if n == 4 else "1") for n in range(10)]
    ends = Parts(looks_for_q).build(files, folder)
    good = [name for name, end in ends.items() if end == "2 rows"]
    bad = [end for end in ends.values() if end.startswith("EntityModelError: ")]
    if ends["file4"] in bad and "unknown code q" in ends["file4"]:
        bad = [f"unknown code q{ends['file4'].split('unknown code q')[1]}"]
    return f"{len(good)} accepted, {len(bad)} refused: {'; '.join(bad)}"


def told(folder: Path) -> str:
    """What the functions were told about the part and its file."""
    parts, file = Parts(yes), original(folder, "file")
    held: list[int] = []

    def answer(_table: str, new: Path, _source: list[Path]) -> Answer:
        held.append(pq.read_table(new).num_rows)
        return True, ""

    parts.answer = answer
    parts.build([file], folder)
    table, new, source = parts.asked[0]
    own = isinstance(new, Path) and [Path(path) for path in source] == [file]
    return f"{len(parts.asked)} time, {table}, new part of {held[0]} rows, {'its own file' if own else source}"


def differences(folder: Path, parts: Parts) -> str:
    """The part and the report beside those of a build that nobody was asked about."""
    file = original(folder, "file")
    sql = Path("warehouse/entity/dbw_observations.sql").read_text(encoding="utf-8")
    with duckdb.connect() as con:
        con.execute(f"CREATE VIEW bronze AS SELECT * FROM read_parquet('{file}')")
        expected = con.sql(sql).to_arrow_table().to_pylist()
    end = parts.build([file], folder)["file"]
    found = pq.read_table(folder / f"file.{MODEL}.new").to_pylist()
    wrong = sum(row not in found for row in expected) + sum(row not in expected for row in found)
    return f"{wrong + (end != '2 rows')} differences"


def stopped(folder: Path) -> str:
    """One function breaks off with an error of its own."""
    parts = Parts(lambda *_: (False, "row_rule failed: division by zero"))
    end = parts.build([original(folder, "file")], folder)["file"]
    kind, _, text = end.partition(": ")
    return f"not accepted: {'row_rule failed' if 'row_rule failed' in text else text} ({kind})"


def note(folder: Path) -> list[str]:
    """What a note leaves in the output."""
    parts = Parts(lambda *_: (True, "2 rows of 2 were read"))
    end = parts.build([original(folder, "file")], folder)["file"]
    return [line for line in parts.printed.splitlines() if "were read" in line] + [end]


def own_check_first(folder: Path) -> str:
    """A part that breaks the rule of its own model is refused as today, and nobody is asked about it."""
    parts = Parts(yes)
    end = parts.build([original(folder, "file")], folder, not_null=("value",))["file"]
    return f"{end}, asked {len(parts.asked)} times"


def gold(folder: Path) -> str:
    """The models of Gold blocks go through the same function, but they are no clean values."""
    parts = Parts(lambda *_: (False, "value_codes: unknown code q"))
    file = folder / "file.parquet"
    pq.write_table(pa.table({"a": [1]}), file)
    with stand_in("warehouse.build_parts.places", before_replace=parts.ask, functions=lambda *_, **__: {"a": "b"}):
        entity = importlib.import_module("warehouse.entity")
        models = folder / "models"
        models.mkdir()
        (models / "gold_proof.sql").write_text("select a from bronze", encoding="utf-8")
        entity.MODELS = models
        result = entity.apply("gold_proof", str(file), folder / "new")
    return f"{result['rows']} row, asked {len(parts.asked)} times"


def asked_at_all(folder: Path) -> str:
    """A yes counts only when the question was asked."""
    parts = Parts(yes)
    end = differences(folder, parts)
    return f"{end}, asked {len(parts.asked)} time"


def main() -> int:
    """All scenarios of LOAD-013."""
    cases = Cases()

    def same(scenario: str, words: str, run: Callable[[Path], Any], expected: Any) -> None:
        with tempfile.TemporaryDirectory() as folder:
            cases.same(scenario, words, found=lambda: run(Path(folder)), expected=expected)

    same("S-LOAD-013-1", "1 of 10 files with code q", ten_files, "9 accepted, 1 refused: unknown code q")
    same(
        "S-LOAD-013-1",
        "what a function is told",
        told,
        "1 time, silver.dbw_observations, new part of 2 rows, its own file",
    )
    same("S-LOAD-013-1", "the check of the model comes first", own_check_first, own_text())
    same(
        "S-LOAD-013-2",
        "dbw_observations, 1 file, no function",
        lambda folder: differences(folder, Parts(yes, registered=False)),
        "0 differences",
    )
    same("S-LOAD-013-2", "dbw_observations, 1 file, answer yes", asked_at_all, "0 differences, asked 1 time")
    same("S-LOAD-013-2", "a note", note, ["silver.dbw_observations: 2 rows of 2 were read", "2 rows"])
    same("S-LOAD-013-2", "a model of Gold", gold, "1 row, asked 0 times")
    same("S-LOAD-013-3", "row_rule stops", stopped, "not accepted: row_rule failed (EntityRunError)")
    return cases.end()


def own_text() -> str:
    """The words with which the model itself refuses a part today."""
    return "EntityModelError: dbw_observations: value null in 1 rows, asked 0 times"


if __name__ == "__main__":
    raise SystemExit(main())
