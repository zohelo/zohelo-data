"""Scenario check of CAT-005: the list as a light file for the screens.

Written by the architect before the code. The names of warehouse/catalogue/light_file.py and the form of the file are
agreed in .assembly/agreed/warehouse/catalogue/light_file.py, the table in the file entries.py beside it. What the coder
also has to know:

    light_file()  Takes the rows of meta.catalogue_entry in the order of their keys. An entry is the row without "key"
                  and "written"; the names inside "details" stand beside the others, and a name whose value is "" is
                  left out. Nothing else is changed: numbers stay numbers, an empty list stays.
                  "steps" are the pairs of meta.catalogue_link (from_name, to_name) in the order of the alphabet.
    main(now: str = "") -> int
                  Reads both tables with r2.catalog() and writes FILE as plain JSON (ensure_ascii=False, no blanks
                  between the parts, ContentType "application/json") with r2.storage_client() to the bucket
                  STORAGE_LAKEHOUSE_BUCKET_NAME (from ingestion.common import r2). "made" is now, the present time in
                  UTC when left out. The size is that of gzip.compress(...). It may be at most LIMIT = 1_000_000 bytes.
                  A larger file is written without the entries of the kind column, and
                  "::warning::catalogue: 1.2 MB, columns left out" is printed (the size with columns, one decimal). When
                  it is still larger it is not written, the old file stays,
                  "::error::catalogue: 1.1 MB without columns, not written" is printed and it answers 1.

warehouse/catalogue/steps.yaml:
    catalogue.light_file: {run: "warehouse.catalogue.light_file:main", after: catalogue.links}
"""

from __future__ import annotations

import contextlib
import gzip
import importlib
import io
import json
import random
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.step_line import step_line
from ops.proof.tables import tables

PROVES = ["warehouse/catalogue/light_file.py", "warehouse/catalogue/steps.yaml"]
FILE = "06_published/portal/v1/catalogue.json"
NOW = "2026-12-27T03:42:00Z"
NAMES = ("key", "kind", "name", "name_en", "name_pl", "description", "state", "unit", "subject", "publisher", "link")
NAMES += ("terms", "terms_link", "details", "written")
STEPS = [["bronze.t", "silver.t"], ["silver.t", "gold.fact_prices_monthly"]]
LINKS = [{"from_name": old, "to_name": new} for old, new in reversed(STEPS)]
CHANCE = random.Random(5)  # the same words in every run


def row(kind: str, name: str, details: dict[str, Any] | None = None, **more: str) -> dict[str, str]:
    """One row of the table."""
    base = dict.fromkeys(NAMES, "") | {"key": f"{kind}:{name}", "kind": kind, "name": name, "written": NOW}
    return base | {"details": json.dumps(details or {})} | more


def rows(columns: int = 60, words: int = 5, sources: int = 1) -> list[dict[str, str]]:
    """The list: sources, one table and its columns; words is the length of each description, in words by chance."""

    def text() -> str:
        return " ".join(f"{CHANCE.getrandbits(40):x}" for _ in range(words))

    table = "gold.fact_prices_monthly"
    dates = {"data": "2026-11", "checked": "2026-12-24", "changed": "2026-12-17"}
    found = [
        row("column", f"{table}.c{n:04}", {"table": table, "type": "text", "place": n}, description=text())
        for n in range(columns)
    ]
    found += [
        row("kpi", f"kpi_{n:02}", {"status": "draft", "sources": ["gus"]}, name_pl="Płaca", unit="zł")
        for n in range(60)
    ]
    found += [
        row("source", f"s{n:04}", {"freshness": {"late_after_days": 21}}, description=text()) for n in range(sources)
    ]
    return [*found, row("table", table, {"rows": 0, "sources": [], "dates": dates}, state="good")]


def run(held: list[dict[str, str]], files: dict[str, Any] | None = None) -> tuple[int, str, Any]:
    """The step: its answer, what it prints and the files."""
    out = io.StringIO()
    with (
        bucket(files) as stored,
        tables({"meta.catalogue_entry": held, "meta.catalogue_link": LINKS}),
        contextlib.redirect_stdout(out),
    ):
        code = importlib.import_module("warehouse.catalogue.light_file").main(NOW)
    return code, out.getvalue(), stored


def differences(count: int) -> str:
    """Entries by chance: the row of the table against the entry of the file."""
    held = rows()
    file = json.loads(run(held)[2][FILE])
    entries = {f"{entry['kind']}:{entry['name']}": entry for entry in file["entries"]}
    wrong = 0
    for one in CHANCE.sample(held, count):
        wanted = {name: text for name, text in one.items() if text and name not in ("key", "written", "details")}
        wrong += entries.get(one["key"]) != wanted | json.loads(one["details"])
    return f"{wrong} differences"


def main() -> int:
    """All scenarios of CAT-005."""
    cases = Cases()

    def whole() -> str:
        held = rows()
        code, said, files = run(held)
        body = files[FILE]
        file = json.loads(body)  # read as any program would, without ours
        whole_list = code == 0 and not said.count("::") and len(file["entries"]) == len(held) and file["made"] == NOW
        whole_list = whole_list and file["steps"] == STEPS
        return "under 1 MB" if whole_list and len(gzip.compress(body)) < 1_000_000 else f"{code} {said} {file}"[:300]

    cases.same("S-CAT-005-1", "all entries", found=whole, expected="under 1 MB")
    cases.same(
        "S-CAT-005-1",
        "small: letters as they are, no blanks",
        found=lambda: [text in run(rows())[2][FILE].decode() for text in ('"name_pl":"Płaca"', '": ', "\\u")],
        expected=[True, False, False],
    )
    cases.same(
        "S-CAT-005-1",
        "the form of the file",
        found=lambda: importlib.import_module("warehouse.catalogue.light_file").light_file(
            [row("source", "s0000", {"freshness": {"late_after_days": 21}}, description="x"), rows()[-1]],
            [("silver.t", "gold.fact_prices_monthly"), ("bronze.t", "silver.t")],
            NOW,
        ),
        expected={
            "made": NOW,
            "entries": [
                {"kind": "source", "name": "s0000", "freshness": {"late_after_days": 21}, "description": "x"},
                {"kind": "table", "name": "gold.fact_prices_monthly", "state": "good", "rows": 0, "sources": []}
                | {"dates": {"data": "2026-11", "checked": "2026-12-24", "changed": "2026-12-17"}},
            ],
            "steps": STEPS,
        },
    )

    def large() -> str:
        code, said, files = run(rows(columns=2000, words=90))
        kinds = {entry["kind"] for entry in json.loads(files[FILE])["entries"]}
        size = said.split("catalogue: ", 1)[-1].split(", ")[0]
        left = "columns left out" if kinds == {"kpi", "source", "table"} and code == 0 else str(kinds)
        return f"{size}: {left}, {said.count('::warning::')} warning"

    cases.same("S-CAT-005-2", "1.2 MB", found=large, expected="1.2 MB: columns left out, 1 warning")

    def too_large() -> Any:
        code, said, files = run(rows(sources=2000, words=105), {FILE: {"made": "old"}})
        return code, said.count("::error::") and "without columns, not written" in said, files.json(FILE)

    cases.same(
        "S-CAT-005-2",
        "too large without columns: the old file stays",
        found=too_large,
        expected=(1, True, {"made": "old"}),
    )
    cases.same("S-CAT-005-3", "100 entries by chance", found=lambda: differences(100), expected="0 differences")
    cases.same(
        "S-CAT-005-3",
        "the step in every build",
        found=lambda: step_line("warehouse/catalogue/steps.yaml", "catalogue.light_file"),
        expected="warehouse.catalogue.light_file:main, after: catalogue.links",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
