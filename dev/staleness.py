"""Temporary probe: catalog requests of a small dbt build with and without max_table_staleness."""
import json, os, re, shutil, subprocess, tempfile
from pathlib import Path

from ingestion.common import catalog_budget as cb
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parent.parent
MODELS = {"a": "select 1 as id", "b": "select * from {{ ref('a') }}", "c": "select * from {{ ref('a') }}",
          "d": "select b.id from {{ ref('b') }} b join {{ ref('c') }} c using (id)"}


def trial(label: str, option: str | None) -> None:
    project = Path(tempfile.mkdtemp())
    (project / "models").mkdir()
    (project / "macros").mkdir()
    shutil.copy(ROOT / "warehouse/macros/drop_relation.sql", project / "macros")
    (project / "dbt_project.yml").write_text(
        "name: zohelo\nprofile: zohelo\nversion: '1.0.0'\nmodels:\n  zohelo:\n    +materialized: table\n    +database: r2\n")
    profile = (ROOT / "warehouse/profiles.yml").read_text().replace("zz_dbt_trial", f"zz_dev_stale_{label}")
    if option:
        profile = profile.replace("            endpoint: \"{{ env_var('STORAGE_LAKEHOUSE_CATALOG_URL') }}\"",
                                  "            endpoint: \"{{ env_var('STORAGE_LAKEHOUSE_CATALOG_URL') }}\"\n"
                                  f"            max_table_staleness: \"{option}\"")
    (project / "profiles.yml").write_text(profile)
    for name, sql in MODELS.items():
        (project / "models" / f"stale_{name}.sql").write_text(sql.replace("ref('", "ref('stale_"))
    (project / "models" / "t.yml").write_text(
        "models:\n" + "".join(f"  - name: stale_{n}\n    columns:\n      - name: id\n        data_tests: [not_null]\n"
                              for n in MODELS))
    for round_ in ("create", "replace"):
        log = project / f"log_{round_}"
        log.mkdir()
        env = {**os.environ, "PYTHONPATH": str(ROOT), cb.HTTP_LOG_ENV: str(log)}
        out = subprocess.run(["dbt", "build", "--target", "trial", "--project-dir", str(project), "--profiles-dir",
                              str(project), "--threads", "2"], cwd=project, env=env, text=True, capture_output=True)
        import duckdb
        con = duckdb.connect(":memory:")
        con.execute(cb.http_logging_sql(log))
        shapes: dict[str, int] = {}
        for method, url, n in con.execute(cb.REQUESTS_SQL, [cb.catalog_host()]).fetchall():
            path = re.sub(r"^.*?/v1/", "", url)
            path = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{20,}", "ID", path)
            path = re.sub(r"stale_\w+", "T", path)
            shapes[f"{method} {path}"] = shapes.get(f"{method} {path}", 0) + n
        con.close()
        annotate("notice" if out.returncode == 0 else "error", f"{label} {round_}",
                 {"exit": out.returncode, "total": sum(shapes.values()), "shapes": shapes,
                  "tail": out.stdout[-600:] if out.returncode else out.stdout.strip().splitlines()[-1]})


if __name__ == "__main__":
    trial("plain", None)
    trial("cached", "1 hour")
    from ingestion.common.r2 import catalog
    cat = catalog()
    for ns in ("zz_dev_stale_plain", "zz_dev_stale_cached"):
        for ident in cat.list_tables(ns):
            cat.purge_table(ident)
        cat.drop_namespace(ns)
