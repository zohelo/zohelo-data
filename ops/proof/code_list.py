"""One proof for every shared list of official codes (DIM-009 to DIM-012, DIM-020 to DIM-022).

A list is the file warehouse/dimension_lists/<name>.csv, written by the architect from the official source, and the
model warehouse/models/gold/dimensions/dim_<name>.sql builds gold.dim_<name> from it. All seven tables have the same
form; it is agreed in .assembly/agreed/warehouse/models/gold/dimensions/dim_<name>.sql.
"""

from __future__ import annotations

import csv
from datetime import date
import io
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.product import Product, key
from ops.proof.store import Store

SPECIAL = {
    "_T": ("Razem", "Total"),
    "_U": ("Nieznane", "Unknown"),
    "_X": ("Niedopasowane", "Not matched"),
    "_Z": ("Nie dotyczy", "Not applicable"),
}
MODELS = "warehouse/models/gold/dimensions"


class CodeList:
    """One list and the table made from it."""

    def __init__(self, store: Store, product: Product, name: str) -> None:
        self.store, self.product, self.name = store, product, name
        self.table = f"gold.dim_{name}"
        self.file = f"warehouse/dimension_lists/{name}.csv"
        self.columns = [
            f"{name}_sk", f"{name}_key", "code", "version", "parent_key", "level", "name_pl", "name_en", "valid_from",
            "valid_to", "is_special", "is_inferred",
        ]  # fmt: skip

    def rows(self) -> dict[str, dict[str, Any]]:
        """The rows of the table by their key."""
        return {row[f"{self.name}_key"]: row for row in self.store.rows(self.table)}

    def count(self) -> str:
        """How many codes of each version the table has."""
        self.store.build(f"dim_{self.name}")
        versions = [row["version"] for row in self.rows().values() if row["version"]]
        return ", ".join(f"{version}: {versions.count(version)}" for version in sorted(set(versions)))

    def expected(self) -> dict[str, dict[str, Any]]:
        """What the table holds when it says what the file says."""
        found = {}
        for line in csv.DictReader(io.StringIO(self.product.read(self.file))):
            name = f"{line['version']}:{line['code']}"
            upper = line["parent_code"] and f"{line['version']}:{line['parent_code']}"
            days = [date.fromisoformat(line[day]) if line[day] else None for day in ("valid_from", "valid_to")]
            found[name] = [line["code"], line["version"], upper or None, int(line["level"]), line["name_pl"],
                           line["name_en"], *days, False, False]  # fmt: skip
        for name, words in SPECIAL.items():
            found[name] = [None, None, None, -1, *words, None, None, True, False]
        return {
            name: dict(zip(self.columns, [key(self.name, name), name, *values], strict=True))
            for name, values in found.items()
        }

    def differences(self) -> str:
        """The table against the file, every row and every column."""
        table, wanted = self.rows(), self.expected()
        wrong = sorted(name for name in table.keys() | wanted.keys() if table.get(name) != wanted.get(name))
        named = f": {', '.join(wrong[:3])}" if wrong else ""
        order = list(next(iter(table.values())))
        return f"{len(wrong)} differences{named}" + ("" if order == self.columns else f", columns {', '.join(order)}")

    def says(self, code: str, words: str) -> str:
        """The words with the columns of this code; {count} is the number of codes of its version with its name."""
        rows = self.rows()
        row = rows[code]
        same = [one for one in rows.values() if (one["version"], one["name_en"]) == (row["version"], row["name_en"])]
        return words.format(count=len(same), **row)

    def without_parent(self, version: str) -> str:
        """Two codes with an upper code that only another version, or none, has: the build stops, the rows stay."""
        before, text = self.rows(), self.product.read(self.file)
        self.product.add(
            self.file,
            [f"Q2.1,{version},Q2,2,Próba,Trial,,", f"Q1.1,{version},Q1,2,Próba,Trial,,", "Q1,0,,1,Próba,Trial,,"],
        )
        try:
            printed = self.store.build(f"dim_{self.name}", fails=True)
        finally:
            self.product.write(self.file, text)
        named = f"no upper code: {version}:Q1.1, {version}:Q2.1" in printed.replace("\\n", " ")
        kept = "old content stays" if self.rows() == before else "old content is gone"
        return f"{kept}, {'stopped, code named' if named else 'the codes are not named: ' + printed[-600:]}"

    def not_matched(self, known: str) -> str:
        """Two values of a publisher, one with a code of the list and one without, joined to the table."""
        rows = self.rows()
        placed = [rows.get(code, rows["_X"]) for code in (known, "0:none")]
        missing = [row for row in placed if row["is_special"] and row["name_en"] == "Not matched"]
        return f"{len(placed)} values, not matched: {len(missing)}"

    def description(self) -> str:
        """What the description file lacks."""
        models = yaml.safe_load(self.product.read(f"{MODELS}/_dim_{self.name}.yml"))["models"]
        model = next(model for model in models if model["name"] == f"dim_{self.name}")
        meta = model["config"]["meta"]
        rows, columns = len(self.rows()), {column["name"]: column for column in model["columns"]}
        lacks = [column for column in self.columns if not columns.get(column, {}).get("description")]
        for column in self.columns[:2]:
            tests = columns.get(column, {}).get("tests") or columns.get(column, {}).get("data_tests") or []
            lacks += [f"{test} of {column}" for test in ("not_null", "unique") if test not in tests]
        lacks += [] if meta.get("table_type") == "conformed_dimension" else ["table_type"]
        lacks += [] if rows <= meta.get("rows_at_most", 0) <= 10 * rows else ["rows_at_most"]
        lacks += [] if model.get("description") else ["description of the table"]
        return f"lacks {', '.join(lacks)}" if lacks else "complete"


def prove(
    issue: str, name: str, versions: str, examples: list[tuple[str, str, str, str]], results: tuple[str, str]
) -> int:
    """The whole proof. `examples`: the words of the case, the key, the words of the result with columns in
    braces, and the result."""
    cases = Cases()
    with Store() as store, Product() as product:
        codes = CodeList(store, product, name)
        known = examples[0][1]
        cases.same(f"S-{issue}-1", "codes by version", found=codes.count, expected=versions)
        for case, code, words, result in examples:
            cases.same(f"S-{issue}-1", case, found=lambda c=code, w=words: codes.says(c, w), expected=result)
        cases.same(f"S-{issue}-1", "the table and the list", found=codes.differences, expected="0 differences")
        cases.same(f"S-{issue}-1", "the description file", found=codes.description, expected="complete")
        cases.same(
            f"S-{issue}-2",
            "two codes without a parent",
            found=lambda: codes.without_parent(known.split(":")[0]),
            expected=f"old content stays, {results[0]}",
        )
        cases.same(
            f"S-{issue}-3",
            "a known and an unknown code",
            found=lambda: codes.not_matched(known),
            expected=f"2 values, {results[1]}",
        )
    return cases.end()
