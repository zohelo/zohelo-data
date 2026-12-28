"""Scenario check of FACTS-007: no table of Gold is called poc_, and a check keeps it so.

Written by the architect before the code. It gives warehouse/observations_parts/names.py a folder with program files,
as a pull request would leave them, and reads the faults.

    check_pull_request(root: Path) -> list[str]
        Reads warehouse/models/gold (group gold) and warehouse/models/gold_stage (group gold_stage) under root, with
        all folders in them. One text per model whose table would begin with poc_, in the order of the paths:
            "<path from root>: the table would be called <table>"
        No folder or no model: an empty list.

The name of a table is, in this order (warehouse/macros/generate_alias_name.sql): `alias` in the config of the .sql
file, or of the .py file (dbt.config(alias=...)); `alias` under `config:` of the model in a .yml file of the two
folders; the name of the file without its ending. A comment ({# #} in .sql, -- in .sql, # in .py) sets no name. The
file may be called poc_ as it likes.

    python -m warehouse.observations_parts.names
prints one line per model of the repository, "<path>: table <group>.<table>", then as the last line the number of
tables that begin with poc_, "0 tables called poc_", and ends with 0, or with 1 when there is one.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

from ops.proof.cases import Cases

ROOT = Path(__file__).resolve().parents[3]
PROVES = ["warehouse/observations_parts/names.py", "warehouse/models/gold/*", "warehouse/models/gold_stage/*"]
GOLD, STAGE = "warehouse/models/gold", "warehouse/models/gold_stage"


def faults(files: dict[str, str]) -> list[str]:
    """What the rule says about a folder with these files."""
    from warehouse.observations_parts.names import check_pull_request

    with tempfile.TemporaryDirectory() as folder:
        for path, text in files.items():
            place = Path(folder) / path
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_text(text, encoding="utf-8")
        return check_pull_request(Path(folder))


def answer(files: dict[str, str]) -> str:
    """The answer for one new model, without its path."""
    found = faults(files)
    if len(found) > 1:
        return f"{len(found)} faults: {found}"
    return f"refused: {found[0].removeprefix(f'{next(iter(files))}: ')}" if found else "passes"


def printed() -> list[str]:
    """What the program prints about the repository, and how it ended."""
    done = subprocess.run(
        [sys.executable, "-m", "warehouse.observations_parts.names"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return [*done.stdout.splitlines(), f"ended with {done.returncode}{done.stderr[-200:]}"]


def all_names() -> str:
    """The number of tables with the prefix, when every model file of the two folders is named once."""
    lines = printed()
    files = sorted(
        str(path.relative_to(ROOT)) for folder in (GOLD, STAGE) for path in (ROOT / folder).rglob("*.[sp][qy]*")
        if path.suffix in (".sql", ".py")
    )  # fmt: skip
    if sorted(line.split(": ")[0] for line in lines[:-2]) != files:
        return f"other files than the {len(files)} models: {lines[-3:]}"
    return lines[-2].removesuffix(" tables called poc_") if lines[-1] == "ended with 0" else str(lines[-3:])


def one_name(file: str) -> str:
    """What the program says about one model of the repository."""
    return next((line.split(": ")[1] for line in printed() if line.split(": ")[0].endswith(f"/{file}")), "not named")


def main() -> int:
    """The three scenarios of FACTS-007."""
    cases = Cases()
    one, two, three = (f"S-FACTS-007-{number}" for number in (1, 2, 3))
    plain = "select 1 as x\n"
    cases.same(
        one,
        "a new model poc_x without a name of its own",
        found=lambda: answer({f"{GOLD}/poc_x.sql": plain}),
        expected="refused: the table would be called poc_x",
    )
    cases.same(
        one,
        "a name of its own with the prefix, in the file and in the description",
        found=lambda: faults(
            {
                f"{GOLD}/facts/a.sql": "{{ config(alias='poc_a') }}\n" + plain,
                f"{GOLD}/b.sql": plain,
                f"{GOLD}/_b.yml": "version: 2\nmodels:\n  - name: b\n    config: {alias: poc_b}\n",
                f"{STAGE}/c.py": 'def model(dbt, session):\n    dbt.config(materialized="table", alias="poc_c")\n',
            }
        ),
        expected=[
            f"{GOLD}/b.sql: the table would be called poc_b",
            f"{GOLD}/facts/a.sql: the table would be called poc_a",
            f"{STAGE}/c.py: the table would be called poc_c",
        ],
    )
    cases.same(
        one,
        "a name that stands only in a comment",
        found=lambda: faults(
            {
                f"{GOLD}/poc_d.sql": "{# config(alias='d') #}\n-- config(alias='d')\n" + plain,
                f"{STAGE}/poc_e.py": 'def model(dbt, session):\n    # dbt.config(alias="e")\n    return None\n',
            }
        ),
        expected=[
            f"{GOLD}/poc_d.sql: the table would be called poc_d",
            f"{STAGE}/poc_e.py: the table would be called poc_e",
        ],
    )
    cases.same(two, "all table names of the repository", found=all_names, expected="0")
    cases.same(three, "poc_dim_unit.sql", found=lambda: one_name("poc_dim_unit.sql"), expected="table gold.dim_unit")
    cases.same(three, "poc_src_dbw.py", found=lambda: one_name("poc_src_dbw.py"), expected="table gold_stage.src_dbw")
    cases.same(
        three,
        "files with the prefix whose table has another name, another folder, and no model at all",
        found=lambda: [
            answer({f"{GOLD}/poc_f.sql": '{{ config(\n    alias = "f"\n) }}\n' + plain}),
            answer({f"{GOLD}/poc_g.sql": plain, f"{GOLD}/_g.yml": "models:\n  - {name: poc_g, config: {alias: g}}\n"}),
            answer({f"{STAGE}/poc_h.py": 'def model(dbt, session):\n    dbt.config(alias="h")\n'}),
            answer({"warehouse/models/silver/a/poc_i.sql": plain}),
            answer({"docs/a.md": "poc_x"}),
        ],
        expected=["passes"] * 5,
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
