"""Scenario check of OPER-030: a table is asked before it replaces the old one.

Written by the architect before the code. The macros are described in
.assembly/agreed/warehouse/macros/rules/operations/before_replace.sql. Every route of materializations/table.sql asks:
the exchange in place, the exchange under another name, the first build, and a model in Python. The copy stands in the
memory of DuckDB, not in the store (its name does not begin with r2), and nothing of it is left in the store. The rules
are found among the macros of the project by their name; the rule of another package does not count.
"""

from __future__ import annotations

import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/macros/materializations/table.sql", "warehouse/macros/rules/operations/before_replace.sql"]
OLD = [{"area": f"A{number}", "value": number} for number in range(10)]
NEW = """select case when i < {empty} then null else 'A' || i end as area, i{type} as value from range(12) t(i)"""
SAMPLE = """{% macro before_replace__sample(relation, copy) %}
select 'area empty: ' || count(*) || ' rows'
  || case when '{{ copy }}' like '%r2%' then ' in the store' else '' end as reason
from {{ copy }} where area is null having count(*) > 0
{% endmacro %}"""
ALSO = """{% macro before_replace__names(relation, copy) %}
{% if relation.identifier == 'two' %}
select 'rows of ' || '{{ relation.schema }}.{{ relation.identifier }}' as reason from {{ copy }} where value < 2
{% else %}
select 'none' as reason where false
{% endif %}
{% endmacro %}"""
PYTHON = """def model(dbt, session):
    dbt.config(materialized="table")
    return session.sql("select null::varchar as area, i as value from range(12) t(i)")
"""
MODELS = {
    "silver/refused.sql": NEW.format(empty=3, type=""),
    "silver/other_columns.sql": NEW.format(empty=3, type="::varchar"),
    "silver/in_python.py": PYTHON,
    "silver/first.sql": NEW.format(empty=3, type=""),
    "silver/first_good.sql": NEW.format(empty=0, type=""),
    "silver/two.sql": NEW.format(empty=1, type=""),
    "silver/good.sql": NEW.format(empty=0, type=""),
    "silver/good_columns.sql": NEW.format(empty=0, type="::varchar"),
}


def table(name: str) -> Any:
    """A table of the store."""
    from ingestion.common.r2 import catalog

    return catalog().load_table(("silver", name))


def names() -> list[str]:
    """The tables of silver."""
    from ingestion.common.r2 import catalog

    return sorted(name for _, name in catalog().list_tables("silver"))


class Built:
    """Two builds of the same models: ten old rows made by the platform, then twelve new ones."""

    def __init__(self, store: Store, macros: dict[str, str], models: dict[str, str], *, fails: bool) -> None:
        old = {name: text.replace("range(12)", "range(10)") for name, text in models.items() if "first" not in name}
        old = {
            name: re.sub(r"case when i < \d+ then null else 'A' \|\| i end", "'A' || i", t) for name, t in old.items()
        }
        old = {
            name: t.replace("null::varchar", "'A' || i").replace("::varchar as value", " as value")
            for name, t in old.items()
        }
        self.store = store
        with Models(old) as project:
            project.build()
            self.before = {name: self._state(name) for name in names()}
            for name, text in macros.items():
                project.write(f"macros/proof/{name}", text)
            for name, text in models.items():
                project.write(f"models/{name}", text)
            self.printed = project.build(fails=fails)
        self.left = names()

    @staticmethod
    def _state(name: str) -> tuple[Any, int]:
        found = table(name).metadata
        return found.table_uuid, len(found.metadata_log)

    def end(self, name: str) -> str:
        """The rows that stand in the table and the reason why the build of it failed."""
        rows = self.store.rows(f"silver.{name}") if name in self.left else None
        count = (
            "no table"
            if rows is None
            else f"{len(rows)} {'old ' if name in self.before and len(rows) == 10 else ''}rows"
        )
        reason = Models.why(self.printed, name)
        return count if reason is None else f'{count}, failed: "{reason}"'

    def commits(self, name: str) -> str:
        """The commits of the second build, and whether it is still the same table."""
        now, before = self._state(name), self.before[name]
        return f"{now[1] - before[1]} commit" if now[0] == before[0] else "another table took its name"


def main() -> int:
    """All scenarios of OPER-030."""
    cases = Cases()
    with Store() as store:
        asked = once(lambda: Built(store, {"sample.sql": SAMPLE, "names.sql": ALSO}, MODELS, fails=True))
        cases.same(
            "S-OPER-030-1",
            "10 old rows, 12 new rows",
            found=lambda: asked().end("refused"),
            expected='10 old rows, failed: "area empty: 3 rows"',
        )
        cases.same(
            "S-OPER-030-1",
            "the new rows have other columns",
            found=lambda: asked().end("other_columns"),
            expected='10 old rows, failed: "area empty: 3 rows"',
        )
        cases.same(
            "S-OPER-030-1",
            "a model in Python",
            found=lambda: asked().end("in_python"),
            expected='10 old rows, failed: "area empty: 12 rows"',
        )
        cases.same(
            "S-OPER-030-1",
            "two rules with three reasons",
            found=lambda: asked().end("two"),
            expected='10 old rows, failed: "rows of silver.two; rows of silver.two; area empty: 1 rows"',
        )
        cases.same(
            "S-OPER-030-2",
            "10 old rows, 12 new rows, a rule without a reason",
            found=lambda: f"{asked().end('good')}, {asked().end('good_columns')}, {asked().end('first_good')}",
            expected="12 rows, 12 rows, 12 rows",
        )
        cases.same("S-OPER-030-3", "same columns", found=lambda: asked().commits("good"), expected="1 commit")
        cases.same("S-OPER-030-3", "refused", found=lambda: asked().commits("refused"), expected="0 commit")
        cases.same(
            "S-OPER-030-4",
            "no old table",
            found=lambda: (
                "no table, failed with the reason"
                if (said := asked().end("first")) == 'no table, failed: "area empty: 3 rows"'
                else said
            ),
            expected="no table, failed with the reason",
        )
        cases.same(
            "S-OPER-030-4",
            "nothing is left of a copy",
            found=lambda: (
                ", ".join(set(asked().left) - {name.split("/")[1].split(".")[0] for name in MODELS}) or "nothing"
            ),
            expected="nothing",
        )
    with Store() as store:
        good = {name: text for name, text in MODELS.items() if "good" in name}
        cases.same(
            "S-OPER-030-2",
            "no such macro",
            found=lambda: (lambda built: f"{built.end('good')}, {built.end('first_good')}")(
                Built(store, {}, good, fails=False)
            ),
            expected="12 rows, 12 rows",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
