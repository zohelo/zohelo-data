"""Scenario check of OPER-035: tables that grow are asked too.

Written by the architect before the code. warehouse/macros/materializations/incremental.sql replaces the
materialization `incremental` of dbt-duckdb for every model; the macro before_replace (OPER-030) is described in
.assembly/agreed/warehouse/macros/rules/operations/before_replace.sql. The rules get the new rows only, in the memory of
DuckDB, also when the table is built for the first time or anew as a whole (--full-refresh); a stand-in of the macro is
used here while OPER-030 is not written. The strategy silver_units (macros/poc_incremental.sql) stays as it is.
"""

from __future__ import annotations

from pathlib import Path

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = [
    "warehouse/macros/materializations/incremental.sql",
    "warehouse/macros/rules/operations/before_replace.sql",
    "warehouse/macros/poc_incremental.sql",
]
MACRO = Path("warehouse/macros/rules/operations/before_replace.sql")
STAND_IN = """{% macro before_replace(relation, copy) %}
  {% if execute %}
    {% set found = run_query(before_replace__sample(relation, copy)) %}
    {% if found.rows %}{{ exceptions.raise_compiler_error(found.rows[0][0]) }}{% endif %}
  {% endif %}
{% endmacro %}"""
RULE = """{% macro before_replace__sample(relation, copy) %}
{% if relation.identifier.startswith('good') %}
select 'none' as reason where false
{% else %}
select 'double: PL, 2024 in ' || count(*) || ' rows'
  || case when '{{ copy }}' like '%r2%' then ' of the store' else '' end
as reason from {{ copy }} where entity = 'new' having count(*) > 0
{% endif %}
{% endmacro %}"""
MODEL = """{{ config(materialized='incremental', incremental_strategy='silver_units', unique_key='entity',
                     on_schema_change='fail') }}
select 'new' as entity, i as value from range(100) t(i)
{% if not is_incremental() %}union all select 'old', i from range(1000) t(i){% endif %}
"""
OLD = """{{ config(materialized='incremental', incremental_strategy='silver_units', unique_key='entity') }}
select 'old' as entity, i as value from range(1000) t(i)"""
SECOND = MODEL.replace("'new' as entity, i as value from range(100)", "'old' as entity, i as value from range(900)")


class Grown:
    """1,000 old rows in each table, then a build that brings 100 new ones."""

    def __init__(self, store: Store, *, full: bool = False) -> None:
        self.store = store
        macros = {"rule.sql": RULE} | ({} if MACRO.exists() else {"before_replace.sql": STAND_IN})
        with Models({"silver/grows.sql": OLD, "silver/good.sql": OLD, "silver/good_unit.sql": OLD}) as project:
            project.build()
            for name, text in macros.items():
                project.write(f"macros/proof/{name}", text)
            project.write("models/silver/grows.sql", MODEL)
            project.write("models/silver/good.sql", MODEL)
            project.write("models/silver/good_unit.sql", SECOND)
            project.write("models/silver/first.sql", MODEL)
            self.printed = project.build(fails=True, full=full)

    def end(self, name: str) -> str:
        """The rows that stand in the table, and the reason when its build failed."""
        rows = f"{len(self.store.rows(f'silver.{name}')):,} rows" if self.store.exists(f"silver.{name}") else "no table"
        reason = Models.why(self.printed, name)
        return rows if reason is None else f"{rows}, failed: {reason}"


def main() -> int:
    """All scenarios of OPER-035."""
    cases = Cases()
    with Store() as store:
        grown = once(lambda: Grown(store))
        cases.same(
            "S-OPER-035-1",
            "1,000 old rows, 100 new",
            found=lambda: grown().end("grows"),
            expected="1,000 rows, failed: double: PL, 2024 in 100 rows",
        )
        cases.same(
            "S-OPER-035-1",
            "its first build",
            found=lambda: grown().end("first"),
            expected="no table, failed: double: PL, 2024 in 100 rows",
        )
        cases.same(
            "S-OPER-035-2",
            "1,000 old rows, 100 new, asked by the macro of the platform",
            found=lambda: f"{grown().end('good')}, {'the macro is there' if own() else 'nobody asks'}",
            expected="1,100 rows, the macro is there",
        )
        cases.same(
            "S-OPER-035-2",
            "a unit that is there is replaced",
            found=lambda: grown().end("good_unit"),
            expected="900 rows",
        )
    with Store() as store:
        whole = once(lambda: Grown(store, full=True))
        cases.same(
            "S-OPER-035-1",
            "the whole table anew",
            found=lambda: whole().end("grows"),
            expected="1,000 rows, failed: double: PL, 2024 in 100 rows",
        )
        cases.same("S-OPER-035-2", "the whole table anew", found=lambda: whole().end("good"), expected="1,100 rows")
    return cases.end()


def own() -> bool:
    """Does the platform have its own macro for tables that grow, and does it ask?"""
    path = Path("warehouse/macros/materializations/incremental.sql")
    return path.exists() and "before_replace(" in path.read_text()


if __name__ == "__main__":
    raise SystemExit(main())
