"""Scenario check of CLEAN-001: double rows and empty keys stop a table.

Written by the architect before the code. The names and the words are agreed in
.assembly/agreed/warehouse/clean_rules/row_rule.py and .assembly/agreed/warehouse/macros/rules/cleaning/row_rule.sql.
What it relies on:

    OPER-030   the build of a table by dbt asks every macro before_replace__<name> about the new copy and ends with
               the reasons joined by "; "
    LOAD-013   a "no" of the function before_replace refuses the part of one file and the old part stays; that is
               proven there, here the function gives the answer
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
from pathlib import Path
import tempfile
from typing import Any

import duckdb
import yaml

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/clean_rules/row_rule.py", "warehouse/macros/rules/cleaning/row_rule.sql"]
ROOT = Path(__file__).resolve().parents[3]
VOTES = "term || '|' || sitting_number || '|' || day_date"
AREA_YEAR = "concat_ws('|', area, coalesce(cast(year as varchar), '-'))"
OLD = "select 'old' as area, 1 as year, 1 as value"


def rule() -> Any:
    """The rule for files and descriptions."""
    return importlib.import_module("warehouse.clean_rules.row_rule")


def unique(text: str, where: str | None = None) -> dict[str, Any]:
    """A test `unique` as a description file holds it."""
    return {"unique": {"column_name": text} | ({"config": {"where": where}} if where else {})}


def described(folder: str, *models: dict[str, Any]) -> dict[str, str]:
    """The description file of these tables."""
    return {f"{folder}/_x.yml": yaml.safe_dump({"version": 2, "models": list(models)}, sort_keys=False)}


def repository(run: Callable[[Path], Any], *models: dict[str, Any], sql: tuple[str, ...] = ()) -> Any:
    """What `run` answers for a repository with these tables of silver."""
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home) / "warehouse/models/silver/x"
        folder.mkdir(parents=True)
        for name, text in described(".", *models).items():
            (folder / name).write_text(text, encoding="utf-8")
        for name in [*sql, *(m["name"] for m in models)]:
            (folder / f"{name}.sql").write_text("select 1 as a", encoding="utf-8")
        return run(Path(home))


def refused() -> str:
    """The check of a pull request with tables that lack the test."""
    texts = repository(
        lambda root: rule().check_pull_request(root),
        {"name": "x", "columns": [{"name": "a", "tests": ["not_null"]}]},
        {"name": "y", "columns": [{"name": "a", "tests": ["not_null", "unique"]}]},
        {"name": "z", "tests": [unique("a || b")]},
        {"name": "w", "data_tests": [unique("a", where="b > 1")]},
        sql=("z_new",),
    )
    names = [text.partition(": ")[0] for text in texts]
    return f"refused: {', '.join(names)}" if all("unique" in text for text in texts) else str(texts)


def today() -> str:
    """The clean tables of this repository."""
    faults = rule().check_pull_request(ROOT)
    return f"{len(faults)} refused" + "".join(f", {fault}" for fault in faults[:3])


def exempt() -> str:
    """A table that is refused under each name that a list of exceptions could hold: those of all tables today."""
    names = sorted(path.stem for path in (ROOT / "warehouse/models/silver").rglob("*.sql"))
    texts = repository(lambda root: rule().check_pull_request(root), sql=tuple(names))
    return f"{len(names) - len(texts)} tables" if len(names) > 200 else f"only {len(names)} tables in silver"


def columns(*tests: dict[str, Any], of: str = "key", **more: Any) -> str:
    """The key that is read from these tests."""
    model = {"name": "x", "tests": list(tests), **more}
    return ", ".join(repository(lambda root: getattr(rule(), of)("silver.x", root), model))


def nested() -> str:
    """The key in the newer form of a description, with functions inside coalesce."""
    test = {
        "unique": {"arguments": {"column_name": "coalesce(cast(day as varchar), concat_ws('|', a, b)) || '|' || c"}}
    }
    return f"{columns(test)}; may be empty: {columns(test, of='may_be_empty')}"


def three() -> str:
    """The texts for three double keys."""
    with tempfile.TemporaryDirectory() as home:
        new = Path(home) / "new.parquet"
        duckdb.sql("select i // 2 as a from range(6) t(i)").write_parquet(str(new))
        return "; ".join(rule().faults(new, ["a"]))


def part(query: str) -> str:
    """The answer about one part of dbw_observations: two rows as the platform writes them, changed by `query`."""
    empty = ", ".join(f"null::integer as dimension_{n}_id, null::bigint as position_{n}_id" for n in range(2, 10))
    row = (
        "select 'e1' as entity_id, 7 as indicator_id, 1 as section_id, 5 as dimension_1_id, 10 + i as position_1_id,"
        f" {empty}, 282 as period_id, 3 as presentation_id, 2024 as year, 1.5 as value from range(2) t(i)"
    )
    with tempfile.TemporaryDirectory() as home:
        new = Path(home) / "new.parquet"
        duckdb.sql(f"with good as ({row}) {query}").write_parquet(str(new))
        return rule().before_replace("silver.dbw_observations", new, [new])


def one_file() -> str:
    """A part with an empty key and a double row is refused; a good one is not."""
    if (answer := part("from good")) != "yes":
        return f"a good part: {answer}"
    wrong = part("select * replace (null::integer as section_id) from good union all from good union all from good")
    return "refused, old part kept" if wrong.startswith("no: ") else wrong


def words() -> str:
    """The texts for a file with an empty and a double key."""
    return part(
        "select * replace (null::integer as section_id) from good union all from good union all (from good limit 1)"
    )


def gold() -> str:
    """A table outside silver and one without a key."""
    with tempfile.TemporaryDirectory() as home:
        new = Path(home) / "new.parquet"
        duckdb.sql("select 1 as section_id from range(2)").write_parquet(str(new))
        return ", ".join(rule().before_replace(name, new, [new]) for name in ("gold.dbw_observations", "silver.none"))


MODELS = {
    "double": "select 'PL' as area, 2024 as year, i as value from range(2) t(i) union all select 'DE', 2024, 1",
    "many": "select 'A' || (i // 2) as area, 2024 as year, i as value from range(10) t(i)",
    "empty": "select case when i < 3 then null else 'A' || i end as area, 2024 as year, i as value from range(9) t(i)",
    "optional": "select 'A' || i as area, null::integer as year, i as value from range(3) t(i)",
    "outside": "select 'A' || (i // 2) as area, i % 2 as year, i as value from range(6) t(i)",
    "good": "select 'A' || i as area, 2024 as year, i as value from range(3) t(i)",
}


def build(store: Store) -> Callable[[str], str]:
    """Builds the tables twice: the old rows, then the new ones with the rule. Gives how each ended."""
    old = {f"silver/{name}.sql": OLD for name in MODELS} | {"gold/double_gold.sql": OLD}
    with Models(old, rules=["cleaning/row_rule.sql"]) as project:
        project.build()
        for name, text in MODELS.items():
            project.write(f"models/silver/{name}.sql", text)
        project.write("models/gold/double_gold.sql", MODELS["double"])
        models = [{"name": name, "tests": [unique(AREA_YEAR)]} for name in MODELS if name != "outside"]
        models.append({"name": "outside", "tests": [unique("area", where="year = 0")]})
        for name, text in described("models/silver", *models).items():
            project.write(name, text)
        for name, text in described("models/gold", {"name": "double_gold", "tests": [unique("area")]}).items():
            project.write(name.replace("_x", "_y"), text)
        printed = project.build(fails=True)

    def end(name: str) -> str:
        rows = store.rows(f"{'gold' if 'gold' in name else 'silver'}.{name}")
        kept = "old version kept" if [row["area"] for row in rows] == ["old"] else f"{len(rows)} new rows"
        reason = Models.why(printed, name)
        return kept if reason is None else f'{kept}, "{reason}"'

    return end


def main() -> int:
    """All scenarios of CLEAN-001."""
    cases = Cases()
    cases.same(
        "S-CLEAN-001-1",
        "silver.x without a key",
        found=refused,
        expected="refused: silver.x, silver.z_new",
    )
    cases.same("S-CLEAN-001-1", "228 tables of today", found=today, expected="0 refused")
    cases.same("S-CLEAN-001-4", "exempt", found=exempt, expected="0 tables")
    cases.same("S-CLEAN-001-5", VOTES, found=lambda: columns(unique(VOTES)), expected="term, sitting_number, day_date")
    for name, text, expected in (
        (
            "a column inside a cast",
            "outlet || '|' || cast(cast(published_at as date) as varchar)",
            "outlet, published_at",
        ),
        ("a list of columns", "row(publisher, year)", "publisher, year"),
        ("a column that may be empty", AREA_YEAR, "area, year"),
        ("one column", "headline_id", "headline_id"),
    ):
        cases.same("S-CLEAN-001-5", name, found=lambda text=text: columns(unique(text)), expected=expected)
    cases.same(
        "S-CLEAN-001-5",
        "which columns may be empty",
        found=lambda: columns(unique(AREA_YEAR), of="may_be_empty"),
        expected="year",
    )
    cases.same(
        "S-CLEAN-001-5",
        "of several tests the first without a condition",
        found=lambda: columns(unique("a", where="b = 1"), columns=[{"name": "c", "tests": ["not_null", "unique"]}]),
        expected="c",
    )
    cases.same(
        "S-CLEAN-001-5", "functions inside coalesce", found=nested, expected="day, a, b, c; may be empty: day, a, b"
    )
    cases.same(
        "S-CLEAN-001-5",
        "a table of this repository",
        found=lambda: ", ".join(rule().key("silver.sejm_sitting_days")),
        expected="term, sitting_number, day_date",
    )
    cases.same("S-CLEAN-001-6", "three double keys", found=three, expected="double: 0; double: 1; double: 2")
    cases.same("S-CLEAN-001-6", "1 file of gus_dbw", found=one_file, expected="refused, old part kept")
    cases.same(
        "S-CLEAN-001-6",
        "the reasons",
        found=words,
        expected="no: empty section_id: 2 rows; double: e1, 7, 1, 282, 3, 2024, 5, 10" + ", " * 16,
    )
    cases.same("S-CLEAN-001-6", "tables without this rule", found=gold, expected="yes, yes")
    with Store() as store:
        built = once(lambda: build(store))
        for scenario, name, words_, expected in (
            ("S-CLEAN-001-2", "double", "key PL, 2024 twice", 'old version kept, "double: PL, 2024"'),
            (
                "S-CLEAN-001-2",
                "many",
                "five double keys",
                'old version kept, "double: A0, 2024; double: A1, 2024; double: A2, 2024; double: 5 keys in all"',
            ),
            ("S-CLEAN-001-2", "good", "no double key", "3 new rows"),
            ("S-CLEAN-001-2", "outside", "a test with a condition", "6 new rows"),
            ("S-CLEAN-001-2", "double_gold", "a table of gold", "3 new rows"),
            ("S-CLEAN-001-3", "empty", "area empty in 3 rows", 'old version kept, "empty area: 3 rows"'),
            ("S-CLEAN-001-3", "optional", "a column that may be empty", "3 new rows"),
        ):
            cases.same(scenario, words_, found=lambda name=name: built()(name), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
