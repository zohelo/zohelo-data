"""Temporary probe: the new GTFS service-days SQL returns what the old returned, and fits the build's memory."""
import os, shutil, subprocess, tempfile, time
from pathlib import Path

from ingestion.common import catalog_budget as cb
from ingestion.common.r2 import req
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parent.parent
FEEDS = ("gdansk", "poznan", "wroclaw", "krakow")


def compiled(old: bool) -> dict:
    project = Path(tempfile.mkdtemp()) / "warehouse"
    shutil.copytree(ROOT / "warehouse", project, ignore=shutil.ignore_patterns("target", "logs"))
    if old:
        shutil.copy(ROOT / "dev/gtfs_old.sql", project / "macros/sources/gtfs_gdansk.sql")
    out = subprocess.run(["dbt", "compile", "--target", "prod", "--project-dir", str(project), "--profiles-dir",
                          str(project), "--select", *[f"gtfs_{f}_service_days" for f in FEEDS]], cwd=project,
                         env={**os.environ, "PYTHONPATH": str(ROOT)}, text=True, capture_output=True)
    if out.returncode:
        raise RuntimeError(out.stdout[-900:])
    return {f: next(project.glob(f"target/compiled/**/gtfs_{f}_service_days.sql")).read_text() for f in FEEDS}


if __name__ == "__main__":
    import duckdb

    old, new = compiled(True), compiled(False)
    con = duckdb.connect(":memory:")
    con.execute("set memory_limit='10GB'; set preserve_insertion_order=false; set threads=2")
    con.execute("install iceberg; load iceberg; install httpfs; load httpfs")
    con.execute(f"create secret c (type iceberg, token '{req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}')")
    host = req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute(f"create secret f (type s3, key_id '{req('STORAGE_WRITE_ACCESS_KEY')}', "
                f"secret '{req('STORAGE_WRITE_SECRET_KEY')}', endpoint '{host}', region 'auto', url_style 'path')")
    con.execute(f"attach '{req('STORAGE_LAKEHOUSE_CATALOG_NAME')}' as r2 (type iceberg, secret c, "
                f"endpoint '{req('STORAGE_LAKEHOUSE_CATALOG_URL')}', max_table_staleness '1 hour')")
    for feed in FEEDS:
        try:
            start = time.time()
            con.execute(f"create or replace temp table n as {new[feed]}")
            seconds = round(time.time() - start)
            result = {"rows": con.execute("select count(*) from n").fetchone()[0], "seconds_new": seconds}
            if feed != "krakow":
                con.execute(f"create or replace temp table o as {old[feed]}")
                result["rows_old"] = con.execute("select count(*) from o").fetchone()[0]
                result["only_in_old"] = con.execute("select count(*) from (select * from o except select * from n)").fetchone()[0]
                result["only_in_new"] = con.execute("select count(*) from (select * from n except select * from o)").fetchone()[0]
                result["types_equal"] = (con.execute("describe o").fetchall() == con.execute("describe n").fetchall())
            annotate("notice", feed, result)
        except Exception as error:
            annotate("error", feed, {"error": str(error)[:400]})
