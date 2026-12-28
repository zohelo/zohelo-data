"""Scenario check of OPER-034: the group of a table is looked up in one place.

Written by the architect before the code. warehouse/build_parts/table_group.py is described in
.assembly/agreed/warehouse/build_parts/table_group.py. A table has the name that dbt gives it: the alias in the model's
config(), else the name of the file. Its group is the nearest setting "schema": config() of the model, then the
description file beside it, then the deepest folder in dbt_project.yml. A trial names its groups in the environment
variable WAREHOUSE_VARIABLES, the JSON of the dbt variables it builds with: {"gold_schema": "zz_dev_x"}.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases

PROVES = ["warehouse/build_parts/table_group.py", "warehouse/dbt_project.yml", "warehouse/seed_rows.py"]
ROOT = Path(__file__).resolve().parents[3]
PROJECT = ROOT / "warehouse"


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.build_parts.table_group")


def group(name: str, change: str = "", variables: str = "") -> str:
    """The group of a table in a small copy of the project; `change` puts "schema: meta" for licence somewhere."""
    program = module()
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        settings = (PROJECT / "dbt_project.yml").read_text()
        rows = project / "models/gold/seed_rows"
        rows.mkdir(parents=True)
        (project / "models/gold_stage").mkdir()
        (project / "models/silver/nbp").mkdir(parents=True)
        (project / "seeds").mkdir()
        text = "{{ config(meta={'seed_rows': 'licence'}) }}\nselect 1 as a\n"
        if change == "config of the model":
            text = text.replace("config(", "config(schema='meta', ")
        (rows / "licence.sql").write_text(text)
        if change == "description file":
            (rows / "_rows.yml").write_text("models:\n  - name: licence\n    config: {schema: meta}\n")
        if change == "folder":
            settings, changed = re.subn(r"(?m)^    gold:.*$", "    gold:\n      seed_rows: {+schema: meta}", settings)
            assert changed == 1, "dbt_project.yml has another form"
        (project / "models/gold/poc_dim_unit.sql").write_text("{{ config(alias='dim_unit') }}\nselect 1 as a\n")
        (project / "models/gold_stage/map_unit.py").write_text("def model(dbt, session):\n    return None\n")
        (project / "models/silver/nbp/nbp_rates.sql").write_text("select 1 as a\n")
        (project / "seeds/age.csv").write_text("a\n1\n")
        (project / "dbt_project.yml").write_text(settings)
        with mock.patch.dict(os.environ, {"WAREHOUSE_VARIABLES": variables} if variables else {}):
            return str(program.group(name, project))


def stopped(name: str) -> str:
    """The end for a name that nothing builds."""
    program = module()
    try:
        return f"answered {program.group(name)}"
    except program.UnknownTable as error:
        return f"stopped: {error.args[0]}"


def today() -> str:
    """The tables of the lists of today that dbt builds, with a group other than the one in their name."""
    from warehouse import declared

    program = module()
    built = {path.stem for path in (PROJECT / "seeds").glob("*.csv")}
    for path in (PROJECT / "models").glob("gold*/**/*"):
        if path.suffix in (".sql", ".py") and "gold_external" not in path.read_text():
            if re.search(r"\bschema\s*=", path.read_text()):  # it names its own group, as meta.unmatched_code
                continue
            alias = re.search(r"alias\s*=\s*['\"](\w+)", path.read_text())
            built.add(alias.group(1) if alias else path.stem)
    names = [name for name in declared.gold() if name.split(".")[1] in built]
    wrong = [name for name in names if program.table(name.split(".")[1]) != name]
    return f"{len(wrong)} of {'many' if len(names) > 50 else len(names)} differ {wrong[:3] or ''}".strip()


def without_store() -> str:
    """The answer without any setting of the storage and without dbt."""
    with (
        mock.patch.dict(os.environ, {}, clear=True),
        mock.patch.object(shutil, "which", return_value=None),
        mock.patch.object(subprocess, "run", side_effect=AssertionError("a program is started")),
    ):
        return str(module().table("licence"))


def main() -> int:
    """All scenarios of OPER-034."""
    cases = Cases()
    cases.same("S-OPER-034-1", "licence", found=lambda: group("licence"), expected="gold")
    cases.same("S-OPER-034-1", "a model with another name", found=lambda: group("dim_unit"), expected="gold")
    cases.same("S-OPER-034-1", "a program in Python", found=lambda: group("map_unit"), expected="gold_stage")
    cases.same("S-OPER-034-1", "a clean table", found=lambda: group("nbp_rates"), expected="silver")
    cases.same("S-OPER-034-1", "a plain list", found=lambda: group("age"), expected="gold")
    cases.same("S-OPER-034-1", "all tables of today", found=today, expected="0 of many differ")
    cases.same("S-OPER-034-1", "the full name", found=without_store, expected="gold.licence")
    for change in ("folder", "config of the model", "description file"):
        cases.same(
            "S-OPER-034-2",
            f"licence, setting meta ({change})",
            found=lambda change=change: group("licence", change),
            expected="meta",
        )
    trial = '{"gold_schema": "zz_dev_x"}'
    cases.same(
        "S-OPER-034-3",
        "licence, trial zz_dev",
        found=lambda: group("licence", variables='{"gold_schema": "zz_dev group"}'),
        expected="zz_dev group",
    )
    cases.same(
        "S-OPER-034-3",
        "a table that the trial does not move",
        found=lambda: group("map_unit", variables=trial),
        expected="gold_stage",
    )
    cases.same("S-OPER-034-4", "licens", found=lambda: stopped("licens"), expected="stopped: no table licens")
    cases.same(
        "S-OPER-034-4",
        "the name of the file",
        found=lambda: stopped("poc_dim_unit"),
        expected="stopped: no table poc_dim_unit",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
