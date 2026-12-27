"""Scenario check of DOCS-010: the rule on names looks at the table, not at the file.

Written by the architect before the code. The two functions keep their names and what they take and answer:
gold_shape_violations in ops/checks/texts.py and seed_rows_problems in ops/checks/lists.py. Settled here for the coder:

- The name that is judged is the alias of a model, else the name of its file. A file may begin with poc_; a table whose
  name begins with poc_ is of none of the four types ("untyped"). `details` then says for the name of the file, also for
  any other untyped model: "the table is gold.poc_x".
- A model whose own settings give a schema other than gold, in config(schema='meta') or under "config" in its properties
  file, breaks none of the rules here and stands in none of the lists. The same holds for a code list of
  warehouse/seeds with "config: {schema: meta}" in a properties file of that folder. The settings of
  warehouse/dbt_project.yml for a whole folder do not count here.
- A file of a list kept as rows is named after a declared source or subject_<name>.csv, the name in small letters,
  digits and _. In a file of a subject the column with the source may hold any declared source, and no other; in the
  file of a source it holds that source, as before.
- The type of a table may also stand in the program file, config(meta={'table_type': ...}); the properties file wins
  when both name one. A renamed table then breaks no rule, and the line with its old name in the list of old exceptions
  may stay until FACTS-023: it has no effect.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases

PROVES = ["ops/checks/texts.py", "ops/checks/lists.py"]
SPEC = {"conformed_dimensions": ["unit", "sex"], "per_block_tables": [], "official_identifiers": ["lei"]}
GOLD, SEEDS = "warehouse/models/gold", "warehouse/seeds"
SOURCES = {"eurostat", "gus_dbw", "nbp"}
HEADER = "kpi_key,source_system,measure_key_pattern\n"
KPI = "kpi_key,name_en\n"


def broken(name: str, sql: str = "select 1", folder: str = GOLD, source: str = "nbp", **properties: Any) -> str:
    """The rules that one file of Gold breaks, by its name."""
    texts = importlib.import_module("ops.checks.texts")
    suffix, kind = (".csv", "seeds") if folder == SEEDS else (".sql", "models")
    entry = {"name": name, "columns": [{"name": "unit_key"}], **properties}
    with tempfile.TemporaryDirectory() as place:
        root = Path(place)
        file, settings = Path(folder) / f"{name}{suffix}", Path(folder) / "_its.yml"
        (root / folder).mkdir(parents=True)
        (root / file).write_text(sql)
        (root / settings).write_text(yaml.safe_dump({"version": 2, kind: [entry]}))
        with mock.patch.object(texts, "ROOT", root):
            files = [file, settings, Path(f"ingestion/sources/{source}.yaml")]
            found = texts.gold_shape_violations(files, SPEC["official_identifiers"], {}, {}, SPEC)
    rules = sorted(rule for rule, names in found.items() if name in names)
    return f"refused: {', '.join(rules)}" if rules else "passes"


def words() -> str:
    """What the rule says about a file whose table has another name."""
    texts = importlib.import_module("ops.checks.texts")
    file, details = Path(GOLD) / "dim_unit.sql", {}
    with tempfile.TemporaryDirectory() as place:
        (Path(place) / GOLD).mkdir(parents=True)
        (Path(place) / file).write_text(alias("poc_x"))
        with mock.patch.object(texts, "ROOT", Path(place)):
            found = texts.gold_shape_violations([file], SPEC["official_identifiers"], {}, details, SPEC)
    return f"{'refused' if 'dim_unit' in found['untyped'] else 'passes'}, {details.get('dim_unit')}"


def alias(name: str) -> str:
    """The settings line of a model that writes to another table than its file says."""
    return f"{{{{ config(alias='{name}') }}}}\nselect 1"


def rows(name: str, **texts: str) -> str:
    """What is refused in a list kept as rows, with these files beside the shared one."""
    lists = importlib.import_module("ops.checks.lists")
    header = KPI if name == "kpi" else HEADER
    where = f"warehouse/models/gold/seed_rows/{name}.sql"
    model = f"{{{{ config(meta={{'seed_rows': '{name}'}}) }}}} select * from read_csv('seed_rows/{name}/*.csv')"
    given = {"_shared": header, **{file: header + text for file, text in texts.items()}}
    found = [text for text in lists.seed_rows_problems(name, given, SOURCES, (where, model)) if ".sql:" not in text]
    return "refused" if found else "passes"


def main() -> int:
    """All scenarios of DOCS-010."""
    cases = Cases()
    first, second, third, fourth, fifth = (f"S-DOCS-010-{number}" for number in range(1, 6))
    unit = {"meta": {"table_type": "conformed_dimension"}}
    cases.same(first, "dim_unit", found=lambda: broken("poc_dim_unit", alias("dim_unit"), **unit), expected="passes")
    cases.same(
        first,
        "the other name in the properties file",
        found=lambda: broken("poc_dim_unit", config={"alias": "dim_unit"}, **unit),
        expected="passes",
    )
    cases.same(
        first,
        "a bridge",
        found=lambda: broken("poc_bridge", alias("bridge_kpi_measure"), meta={"table_type": "bridge"}),
        expected="passes",
    )
    cases.same(
        first,
        "without its type",
        found=lambda: broken("poc_dim_unit", alias("dim_unit")),
        expected="refused: table_type",
    )
    cases.same(second, "gold.poc_x", found=lambda: broken("dim_unit", alias("poc_x"), **unit)[:7], expected="refused")
    cases.same(second, "its words", found=words, expected="refused, the table is gold.poc_x")
    cases.same(second, "poc_x.sql without another name", found=lambda: broken("poc_x"), expected="refused: untyped")
    cases.same(
        second,
        "poc_dim_unit as the table",
        found=lambda: broken("dim_unit", alias("poc_dim_unit"), **unit),
        expected="refused: untyped",
    )
    cases.same(third, "subject_economy.csv", found=lambda: rows("kpi", subject_economy="a,A\n"), expected="passes")
    cases.same(third, "fruit.csv", found=lambda: rows("kpi", fruit="a,A\n"), expected="refused")
    cases.same(third, "a file of a source", found=lambda: rows("kpi", nbp="a,A\n"), expected="passes")
    for name in ("subject_", "subject_Economy", "my_subject_economy", "subject-economy"):
        cases.same(third, f"{name}.csv", found=lambda name=name: rows("kpi", **{name: "a,A\n"}), expected="refused")
    cases.same(
        third,
        "the same row in two subjects",
        found=lambda: rows("kpi", subject_economy="a,A\n", subject_labour="a,A\n"),
        expected="refused",
    )
    meta = "{{ config(schema='meta') }}\nselect 1"
    cases.same(fourth, "unmatched_code, group meta", found=lambda: broken("unmatched_code", meta), expected="passes")
    cases.same(
        fourth,
        "in the properties file",
        found=lambda: broken("unmatched_code", config={"schema": "meta"}),
        expected="passes",
    )
    cases.same(
        fourth,
        "a name of the old facts",
        found=lambda: broken("fact_monthly", meta),
        expected="passes",
    )
    cases.same(
        fourth,
        "a code list in meta",
        found=lambda: broken("word_list", "a\n", SEEDS, config={"schema": "meta"}),
        expected="passes",
    )
    cases.same(
        fourth, "a code list in gold", found=lambda: broken("word_list", "a\n", SEEDS), expected="refused: seeds"
    )
    cases.same(
        fourth,
        "group gold said aloud",
        found=lambda: broken("dim_colour", "{{ config(schema='gold') }}\nselect 1"),
        expected="refused: untyped",
    )
    both = "a,eurostat,x\na,gus_dbw,y\n"
    cases.same(
        fifth,
        "subject_economy.csv with eurostat and gus_dbw",
        found=lambda: rows("kpi_measure", subject_economy=both),
        expected="passes",
    )
    cases.same(
        fifth,
        "eurostat.csv with a row of gus_dbw",
        found=lambda: rows("kpi_measure", eurostat=both),
        expected="refused",
    )
    cases.same(
        fifth,
        "a subject with a source that nobody declared",
        found=lambda: rows("kpi_measure", subject_economy="a,fruit,x\n"),
        expected="refused",
    )
    cases.same(fifth, "a source with its own", found=lambda: rows("kpi_measure", nbp="a,nbp,x\n"), expected="passes")
    kind = "{{{{ config(alias='{}', meta={{'table_type': '{}'}}) }}}}\nselect 1"
    new, own, sixth = "dim_cez_registers_pharmacy", {"columns": [{"name": "lei"}]}, "S-DOCS-010-6"
    cases.same(
        sixth,
        "cez_pharmacy renamed to dim_cez_registers_pharmacy, old line still there",
        found=lambda: broken("cez_pharmacy", kind.format(new, "source_dimension"), source="cez_registers", **own),
        expected="passes",
    )
    cases.same(
        sixth,
        "table_type: source_dimension only in the .sql",
        found=lambda: broken("dim_nbp_table", "{{ config(meta={'table_type': 'source_dimension'}) }}\nselect 1"),
        expected="passes",
    )
    cases.same(
        sixth,
        "another type than the name has",
        found=lambda: broken("dim_nbp_table", kind.format("dim_nbp_table", "bridge")),
        expected="refused: table_type",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
