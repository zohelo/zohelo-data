"""Temporary probe: the project's table materialization on a small build, run three times."""
import os, re, shutil, subprocess, tempfile
from pathlib import Path

from ingestion.common import catalog_budget as cb
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parent.parent
MODELS = {"a": "select range as id, 'x' as v from range(100000)", "b": "select * from {{ ref('stale_a') }}",
          "c": "select id, v, id::decimal(38,0) as d, now() as at, [id] as l from {{ ref('stale_a') }}"}


def build(project: Path, label: str) -> None:
    log = project / f"log_{label}"
    log.mkdir()
    env = {**os.environ, "PYTHONPATH": str(ROOT), cb.HTTP_LOG_ENV: str(log)}
    out = subprocess.run(["dbt", "build", "--target", "trial", "--project-dir", str(project), "--profiles-dir",
                          str(project), "--threads", "1"], cwd=project, env=env, text=True, capture_output=True)
    shapes = cb.logged_requests(log)
    cat = catalog()
    state = {}
    for ident in cat.list_tables("zz_dbt_trial"):
        if ident[1].startswith("stale_"):
            t = cat.load_table(ident)
            s = t.current_snapshot().summary if t.current_snapshot() else None
            state[ident[1]] = s and [s["total-records"], s["total-data-files"], s["total-delete-files"]]
    annotate("notice" if out.returncode == 0 else "error", label, {"exit": out.returncode, "requests": sum(shapes.values()),
             "by_kind": shapes, "state": state, "tail": out.stdout[-900:] if out.returncode else ""})


if __name__ == "__main__":
    project = Path(tempfile.mkdtemp())
    (project / "models").mkdir()
    shutil.copytree(ROOT / "warehouse/macros/materializations", project / "macros")
    shutil.copy(ROOT / "warehouse/macros/drop_relation.sql", project / "macros")
    (project / "dbt_project.yml").write_text("name: zohelo\nprofile: zohelo\nversion: '1.0.0'\nmodels:\n  zohelo:\n"
                                             "    +materialized: table\n    +database: r2\n")
    shutil.copy(ROOT / "warehouse/profiles.yml", project / "profiles.yml")
    for name, sql in MODELS.items():
        (project / "models" / f"stale_{name}.sql").write_text(sql)
    try:
        build(project, "create")
        build(project, "replace in place")
        build(project, "replace again")
        (project / "models" / "stale_b.sql").write_text("select id, case when id > 5 then error('boom') else v end as v from {{ ref('stale_a') }}")
        build(project, "one model fails")
        (project / "models" / "stale_b.sql").write_text("select * from {{ ref('stale_a') }}")
        build(project, "recovered")
    finally:
        cat = catalog()
        for ident in cat.list_tables("zz_dbt_trial"):
            if ident[1].startswith("stale_"):
                cat.purge_table(ident)
