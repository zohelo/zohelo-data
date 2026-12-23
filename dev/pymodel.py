"""Temporary probe: a Python and a SQL table model, built twice on the trial target."""
import os, shutil, subprocess, tempfile
from pathlib import Path

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    project = Path(tempfile.mkdtemp())
    (project / "models").mkdir()
    shutil.copytree(ROOT / "warehouse/macros/materializations", project / "macros")
    shutil.copy(ROOT / "warehouse/macros/drop_relation.sql", project / "macros")
    shutil.copy(ROOT / "warehouse/profiles.yml", project / "profiles.yml")
    (project / "dbt_project.yml").write_text("name: zohelo\nprofile: zohelo\nversion: '1.0.0'\nmodels:\n  zohelo:\n"
                                             "    +materialized: table\n    +database: r2\n")
    (project / "models/stale_sql.sql").write_text("with x as (select range as id from range(10)) select * from x")
    (project / "models/stale_py.py").write_text(
        "def model(dbt, session):\n    dbt.config(materialized='table')\n    return dbt.ref('stale_sql')\n")
    try:
        for label in ("create", "again"):
            out = subprocess.run(["dbt", "build", "--target", "trial", "--project-dir", str(project), "--profiles-dir",
                                  str(project)], cwd=project, env={**os.environ, "PYTHONPATH": str(ROOT)},
                                 text=True, capture_output=True)
            annotate("notice" if out.returncode == 0 else "error", label, {"exit": out.returncode, "tail": out.stdout[-900:]})
    finally:
        cat = catalog()
        for ident in cat.list_tables("zz_dbt_trial"):
            if ident[1].startswith("stale_"):
                cat.purge_table(ident)
