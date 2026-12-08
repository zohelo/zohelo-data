"""kpi_value_range over every defined KPI (as after P1 PR 6, without the models restriction), on production Gold;
read-only, deleted before the PR. Patches the test in this checkout only, then runs it and lists failing rows."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def main() -> int:
    test = Path("warehouse/tests/kpi_value_range.sql")
    text = test.read_text()
    test.write_text(text.replace("{%- if registered.models -%}", "{%- if false -%}"))
    done = subprocess.run(
        ["dbt", "test", "--select", "kpi_value_range", "--target", "prod", "--profiles-dir", "."],
        cwd="warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    print(done.stdout[-3000:])
    compiled = next(Path("warehouse/target/compiled").rglob("kpi_value_range.sql"))
    sql = compiled.read_text()
    summary = (
        "select concept_key, source_system, count(*) as n, min(value) as lo, max(value) as hi, "
        "any_value(value_min) as bmin, any_value(value_max) as bmax from (" + sql + ") group by all order by all"
    )
    probe = subprocess.run(
        ["dbt", "show", "--inline", summary, "--target", "prod", "--profiles-dir", ".", "--limit", "200"],
        cwd="warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    print("FAILS_BEGIN")
    print(probe.stdout[-12000:])
    print("FAILS_END")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
