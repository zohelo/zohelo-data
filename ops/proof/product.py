"""A throwaway copy of the program files, for a proof that needs another list or another model than the product has.

    with Store() as store, Product() as product:
        product.add("warehouse/dimension_lists/activity.csv", ["99.9,2025,99,3,Nic,Nothing,,"])
        printed = store.build("dim_activity", fails=True)

While the block runs, the programs that the store starts are those of the copy. An agreed macro that another issue still
has to write (`STAND_INS`) is put into the copy, so that a proof does not wait for it.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any
from unittest import mock

from ops.proof import store as stores

PARTS = ("warehouse", "ingestion", "ops")
FILES = ("run.py", "portal/portal.yaml")
LEFT_OUT = shutil.ignore_patterns("__pycache__", "target", ".duckdb_tmp", "logs", "samples")
STAND_INS = {
    # OPER-036, in the form of .assembly/agreed/warehouse/macros/rules/operations/list_file.sql
    "warehouse/macros/rules/operations/list_file.sql": (
        "{% macro list_file() %}read_csv('{{ config.get('list_file') }}', header = true, all_varchar = true)"
        "{% endmacro %}\n"
    ),
}


class Product(AbstractContextManager["Product"]):
    """The copy, and short ways to change it."""

    def __init__(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="product-")
        self.root = Path(self._folder.name)
        self._patches: list[Any] = []

    def __enter__(self) -> Product:
        for part in PARTS:
            shutil.copytree(stores.ROOT / part, self.root / part, ignore=LEFT_OUT)
        for path in FILES:
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(stores.ROOT / path, self.root / path)
        for path, text in STAND_INS.items():
            if not (self.root / path).exists():
                self.write(path, text)
        self._patches = [
            mock.patch.object(stores, "ROOT", self.root),
            mock.patch.dict(stores.SETTINGS, {"PYTHONPATH": str(self.root)}),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        for patch in reversed(self._patches):
            patch.stop()
        self._folder.cleanup()

    def write(self, path: str, text: str) -> None:
        """Writes a file of the copy."""
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read(self, path: str) -> str:
        """The text of a file of the copy."""
        return (self.root / path).read_text(encoding="utf-8")

    def add(self, path: str, lines: Iterable[str]) -> None:
        """Adds lines at the end of a file of the copy."""
        self.write(path, self.read(path).rstrip("\n") + "\n" + "".join(f"{line}\n" for line in lines))


def build(store: stores.Store, *models: str, fails: bool = False, **variables: Any) -> str:
    """Builds models with settings that only the plan of a scheduled build gives otherwise (warehouse/build.py):
    `waiting_blocks`, the Gold blocks without a table, and `waiting_models`, the inputs without one."""
    call = f"build.main({' '.join(models)!r}, 'prod', {variables!r})"
    return store.program(
        [sys.executable, "-c", f"import sys; from warehouse import build; sys.exit({call})"], fails=fails
    )


def tables(
    store: stores.Store,
    *models: str,
    tests: bool = False,
    without: Iterable[str] = (),
    fails: bool = False,
    **variables: Any,
) -> str:
    """Builds models without their data tests, or with `tests` but without those named: many tests of a shared list
    look at tables of other models, which a proof does not have."""
    left_out = [*without] if tests else ["resource_type:test"]
    call = f"build.build_once({[*models]!r}, 'prod', {variables!r}, exclude={left_out!r})"
    return store.program(
        [sys.executable, "-c", f"import sys; from warehouse import build; sys.exit({call}[0])"], fails=fails
    )


def key(dimension: str, *parts: str) -> int:
    """The surrogate key of a member, as warehouse/macros/poc_keys.sql (poc_sk) makes it."""
    from hashlib import md5

    number = int(md5("|".join([dimension, *parts]).encode()).hexdigest()[:16], 16)
    return number - 2**64 if number >= 2**63 else number


def listed(store: stores.Store, name: str) -> list[dict[str, Any]]:
    """The rows of a list that dbt loads from a file: it stands in the group meta, before OPER-033 in gold."""
    return store.rows(f"meta.{name}" if store.exists(f"meta.{name}") else f"gold.{name}")


def report(path: str, **found: Iterable[dict[str, Any]]) -> list[str]:
    """What the function after_build of a rule file says about these tables, named as gold__dim_unit=rows."""
    import importlib.util

    import duckdb
    import pyarrow as pa

    spec = importlib.util.spec_from_file_location("rule_under_proof", stores.ROOT / path)
    if spec is None or spec.loader is None or not (stores.ROOT / path).exists():
        raise stores.ProofError(f"no file {path}")
    rule = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rule)
    with duckdb.connect() as db:
        for name, rows in found.items():
            schema, table = name.split("__", 1)
            given = rows if isinstance(rows, pa.Table) else pa.Table.from_pylist(list(rows))
            db.register("given", given)
            db.execute(f"create schema if not exists {schema}")
            db.execute(f"create table {schema}.{table} as select * from given")
            db.unregister("given")
        return list(rule.after_build(db))


def reasons(store: stores.Store, product: Product, macro: str, table: str, rows: Iterable[dict[str, Any]]) -> str:
    """What the rule before_replace__<macro> answers about these new rows of a table, called as OPER-030 calls it."""
    from ingestion.common.r2 import catalog

    group, name = table.split(".")
    store.put("gold_stage.new_copy", rows)
    relation = f"api.Relation.create(database=this.database, schema='{group}', identifier='{name}')"
    product.write(
        "warehouse/models/gold_stage/asked_rule.sql",
        "{{ config(materialized='table') }}\n{% set copy = this.database ~ '.gold_stage.new_copy' %}\n"
        f"select cast(reason as varchar) as reason from ({{{{ before_replace__{macro}({relation}, copy) }}}}) as a\n",
    )
    tables(store, "asked_rule")
    found = [row["reason"] for row in store.rows("gold_stage.asked_rule")]
    catalog().drop_table(("gold_stage", "asked_rule"))
    return "; ".join(found)


def described(product: Product, name: str, kind: str, columns: Iterable[str], keys: Iterable[str], rows: int) -> str:
    """What the description file of a new Gold table lacks: _<name>.yml beside the model, with a text for the table and
    each column, not_null and unique on the keys, and the settings table_type and rows_at_most (OPER-032)."""
    import yaml

    path = f"warehouse/models/gold/dimensions/_{name}.yml"
    if not (product.root / path).exists():
        raise stores.ProofError(f"no file {path}")
    models = {model["name"]: model for model in yaml.safe_load(product.read(path))["models"]}
    model = models[name]
    meta = model.get("config", {}).get("meta", {})
    texts = {column["name"]: column for column in model.get("columns", [])}
    lacks = [column for column in columns if not texts.get(column, {}).get("description")]
    for column in keys:
        tests = texts.get(column, {}).get("tests") or texts.get(column, {}).get("data_tests") or []
        lacks += [f"{test} of {column}" for test in ("not_null", "unique") if test not in tests]
    lacks += [] if meta.get("table_type") == kind else ["table_type"]
    lacks += [] if rows <= meta.get("rows_at_most", 0) <= max(10 * rows, 1_000_000) else ["rows_at_most"]
    lacks += [] if model.get("description") else ["description of the table"]
    return f"lacks {', '.join(lacks)}" if lacks else "complete"
