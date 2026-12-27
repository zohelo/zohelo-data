"""Scenario check of EXPL-002: what exists for a measure.

Written by the architect before the code. For every line of measures() (.assembly/agreed/warehouse/explorer/
measures_file.py) the step writes one file, BLOCKS + line["block"] + ".json", as plain JSON (ensure_ascii=False, no
blanks between the parts, ContentType "application/json"). Its names are those of Block in
.assembly/agreed/portal/app/src/explorer/measure/load.ts. warehouse/explorer/blocks_file.py:

    main() -> int
        Asks for the tables with r2.catalog() and for the files with r2.storage_client() (from ingestion.common import
        r2). It prints "<n> blocks, <m> written, <k> removed" and answers 0.
      files       the data files of line["table"] that hold the measures of the line (its "keys"): the answer of
                  table.scan(row_filter=In("measure_key", [...])).plan_files(), .file.file_path without "s3://<bucket>/"
                  as "key" and .file.file_size_in_bytes as "bytes", in the order of the keys.
      unchanged   _control/explorer_blocks.json keeps for every block a mark, the sha256 of the line without "checked"
                  and of the keys of its files. With the same mark the values are not read and the file is not written.
                  A block that is no longer in the list loses its file and its mark.
      else        it reads the rows of these measures from line["table"] (measure_key, geography_key, date_key,
                  breakdown_sk).
        measure, publisher, loaded   "id" and "publisher" of the line, the newest "checked" of its keys
        definition_en, link, terms   description, link and terms of the entry in meta.catalogue_entry; definition_pl of
                  a KPI from the lists warehouse/seed_rows/kpi/*.csv, "" for a measure
        areas     the places with a value, from gold.dim_geography, in the order country, voivodeship, county, commune,
                  all others, then by key. level as in the list of measures, another level_name as it is; parent is
                  wojewodztwo_key of a county or commune, else ""
        periods   those with a value, by the frequency of the line: "2024", "2024-S1", "2024-Q3", "2024-11", a week, day
                  or hour as the day "2024-11-05"; the newest last
        breakdowns   one for every slot of gold.dim_breakdown_slot that has a code in gold.dim_breakdown for these rows;
                  name is promoted_to, or dimension_id when it is empty; its names from warehouse/seeds/dimension.csv,
                  else the name itself. members: the codes with a value, by code; names of sex from
                  warehouse/seeds/sex.csv by conformed_key, others the label of gold.dim_breakdown_member in both
                  languages. total: the member with is_total, "" when there is none
        keys      the measures of the line, for a KPI those of the first name in "sources", each with ratio of
                  gold.bridge_kpi_measure (1 for a measure, and when ratio is empty)
        combinations   every breakdown_sk of these rows as text to its members by the names above, {} when all slots are
                  empty
        limits    a member that has no value in the first or last period of the measure: "sex=M" to its own first and
                  last period

warehouse/explorer/steps.yaml:
    explorer.blocks_file: {run: "warehouse.explorer.blocks_file:main", after: explorer.measures_file}
"""

from __future__ import annotations

import contextlib
import gzip
import importlib
import io
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.explorer_gold import BIRTHS, KPI, NEWEST, RATE, gold, rules
from ops.proof.small_files import Files, bucket
from ops.proof.step_line import step_line
from ops.proof.tables import tables

PROVES = ["warehouse/explorer/blocks_file.py", "warehouse/explorer/steps.yaml"]
BLOCKS = "06_published/portal/v1/blocks/"
NAMES = ("measure", "definition_en", "periods", "breakdowns", "keys", "combinations")
MANY = 300  # measures beside the three; each stands in a block of its own


def run(held: dict[str, Any], files: Files) -> tuple[str, list[str]]:
    """The step over these files: what it prints and the files that it wrote or changed."""
    before = dict(files)
    out = io.StringIO()
    with bucket(before) as stored, tables(held), rules(), contextlib.redirect_stdout(out):
        code = importlib.import_module("warehouse.explorer.blocks_file").main()
        files.clear()
        files.update(stored)
    if code:
        raise RuntimeError(f"it answers {code}: {out.getvalue()}")
    return out.getvalue().strip(), sorted(name for name in files if files[name] != before.get(name))


def block(held: dict[str, Any], key: str = BIRTHS) -> dict[str, Any]:
    """The file of one measure."""
    files = Files()
    run(held, files)
    return dict(files.json(f"{BLOCKS}{key}.json"))


def counties(count: int) -> dict[str, Any]:
    """Births in so many communes instead of voivodeships: the largest block."""
    held = gold()
    codes = [f"TERC:{2 * (number % 16 + 1):02}{number:05}" for number in range(count)]
    fact = held["gold.fact_population_annual"][0]
    held["gold.fact_population_annual"] = [
        fact | {"geography_key": code, "date_key": fact["date_key"].replace(year=year), "series_key": code}
        for code in codes
        for year in (2016, 2025)
    ]
    held["gold.dim_geography"] += [
        held["gold.dim_geography"][1]
        | {"geography_key": code, "name_pl": f"Gmina wiejska {code}", "name_en": f"Rural commune {code}"}
        | {"level_name": "gmina", "level": 3, "wojewodztwo_key": code[:7]}
        for code in codes
    ]
    return held


def main() -> int:
    """All scenarios of EXPL-002."""
    cases = Cases()

    def counted() -> str:
        found = block(gold())
        members = sum(len(part["members"]) for part in found["breakdowns"])
        numbers = f"{len(found['areas'])} areas, {len(found['periods'])} periods, {members} members"
        return f"{numbers}, {len(found['files'])} file"

    expected = "16 areas, 10 periods, 2 members, 1 file"
    cases.same("S-EXPL-002-1", "16 x 10 x 2", found=counted, expected=expected)

    def named() -> dict[str, Any]:
        found = block(gold())
        found["areas"], found["periods"] = found["areas"][5], [found["periods"][0], found["periods"][-1]]
        size, key = found["files"][0]["bytes"], found["files"][0]["key"]
        found["files"] = [size, key.startswith("04_gold/curated/BIRTHS/made.") and key.endswith(".parquet")]
        return found

    cases.same(
        "S-EXPL-002-1",
        "every name of the file",
        found=named,
        expected={"measure": BIRTHS, "definition_pl": "", "definition_en": "", "publisher": "GUS", "loaded": NEWEST}
        | {"link": "https://stat.gov.pl", "terms": "Free to use with the name of GUS.", "limits": {}}
        | {"periods": ["2016", "2025"], "files": [1000 + 10 * 320, True]}
        | {
            "breakdowns": [
                {"name": "sex", "name_pl": "Płeć", "name_en": "Sex", "total": ""}
                | {
                    "members": [
                        {"key": "F", "name_pl": "kobiety", "name_en": "female"},
                        {"key": "M", "name_pl": "mężczyźni", "name_en": "male"},
                    ]
                }
            ]
        }
        | {"keys": {BIRTHS: 1}, "combinations": {"2": {"sex": "F"}, "3": {"sex": "M"}}}
        | {
            "areas": {"key": "TERC:12", "name_pl": "Województwo 12", "name_en": "Voivodeship 12"}
            | {"level": "voivodeship", "parent": ""}
        },
    )
    cases.same(
        "S-EXPL-002-1",
        "a KPI has its definition",
        found=lambda: [block(gold(), KPI)[name] for name in NAMES],
        expected=[KPI, "Share of the labour force.", ["2024", "2025", "2026"], [], {RATE: 1}, {"1": {}}],
    )

    def without() -> str:
        first, last = block(gold(late_men=2))["limits"]["sex=M"]
        return "no values" if (first, last) == ("2018", "2025") and first > "2015" else f"{first} to {last}"

    cases.same("S-EXPL-002-2", "men, 2015", found=without, expected="no values")

    def again() -> str:
        files, held = Files(), gold(more=MANY)
        first, _ = run(held, files)
        same, nothing = run(held, files)
        changed = tuple(f"gus:M{number:05}:pct" for number in (3, 70, 200))
        said, wrote = run(gold(more=MANY, changed=changed), files)
        blocks = [name for name in wrote if name.startswith(BLOCKS)]
        total = MANY + 4
        wanted = [f"{total} blocks, {count} written, 0 removed" for count in (total, 0, 3)]
        right = [first, same, said] == wanted and not nothing
        right = right and blocks == [f"{BLOCKS}{key}.json" for key in changed]
        return f"{len(blocks)} written" if right else f"{[first, same, said]} {wrote}"[:300]

    cases.same("S-EXPL-002-3", f"3 of {MANY + 4} changed", found=again, expected="3 written")

    def gone() -> tuple[str, bool]:
        files = Files()
        run(gold(more=1), files)
        said, _ = run(gold(), files)
        return said, any("M00000" in name for name in files)

    cases.same(
        "S-EXPL-002-3",
        "a measure that left Gold",
        found=gone,
        expected=("4 blocks, 0 written, 1 removed", False),
    )

    def largest() -> str:
        files = Files()
        run(counties(2477), files)
        body = files[f"{BLOCKS}{BIRTHS}.json"]
        whole = len(json.loads(body)["areas"]) == 2477
        return "under 200 KB" if whole and len(gzip.compress(body)) < 200_000 else f"{whole}, {len(body)} bytes"

    cases.same("S-EXPL-002-4", "the largest, sent compressed", found=largest, expected="under 200 KB")
    cases.same(
        "S-EXPL-002-3",
        "the step in every build",
        found=lambda: step_line("warehouse/explorer/steps.yaml", "explorer.blocks_file"),
        expected="warehouse.explorer.blocks_file:main, after: explorer.measures_file",
    )
    cases.same(
        "S-EXPL-002-2",
        "a measure without a breakdown has no limits",
        found=lambda: block(gold(), RATE)["limits"],
        expected={},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
