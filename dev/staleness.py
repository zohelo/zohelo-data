"""Temporary probe: catalog requests of the ways to replace an Iceberg table from DuckDB."""
import os, re

from ingestion.common import catalog_budget as cb
from ingestion.common.r2 import catalog, req
from ingestion.common.report import annotate


def connect(option: str):
    import duckdb
    con = duckdb.connect(":memory:")
    log = cb.enable_http_logging(con)
    con.execute("load iceberg; load httpfs" if False else "install iceberg; load iceberg; install httpfs; load httpfs")
    con.execute(f"create secret c (type iceberg, token '{req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}')")
    host = req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute(f"create secret f (type s3, key_id '{req('STORAGE_WRITE_ACCESS_KEY')}', "
                f"secret '{req('STORAGE_WRITE_SECRET_KEY')}', endpoint '{host}', region 'auto', url_style 'path')")
    con.execute(f"attach '{req('STORAGE_LAKEHOUSE_CATALOG_NAME')}' as r2 (type iceberg, secret c, "
                f"endpoint '{req('STORAGE_LAKEHOUSE_CATALOG_URL')}'{option})")
    return con


def count(con) -> dict:
    out = {}
    for method, url, n in con.execute(cb.REQUESTS_SQL, [cb.catalog_host()]).fetchall():
        path = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{20,}", "ID", re.sub(r"^.*?/v1/", "", url))
        path = re.sub(r"(tables|views)/\w+", r"\1/T", path)
        key = f"{method} {path.replace('ID/namespaces/zz_dev_probe', 'ns')}"
        out[key] = out.get(key, 0) + n
    return out


NS = "r2.zz_dev_probe"
SELECT = "select range as id from range(10)"
VARIANTS = {
    "rename_swap": [f"create table {NS}.t__tmp as {SELECT}", f"alter table {NS}.t rename to t__backup",
                    f"alter table {NS}.t__tmp rename to t", f"drop table {NS}.t__backup"],
    "drop_rename": [f"create table {NS}.t__tmp as {SELECT}", f"drop table {NS}.t",
                    f"alter table {NS}.t__tmp rename to t"],
    "create_or_replace": [f"create or replace table {NS}.t as {SELECT}"],
    "drop_create": [f"drop table {NS}.t", f"create table {NS}.t as {SELECT}"],
    "delete_insert": ["begin", f"delete from {NS}.t", f"insert into {NS}.t {SELECT}", "commit"],
    "read_twice": [f"select count(*) from {NS}.t", f"select count(*) from {NS}.t"],
}

if __name__ == "__main__":
    cat = catalog()
    cat.create_namespace_if_not_exists("zz_dev_probe")
    con = connect("")
    con.execute(f"create table {NS}.t with ('write.delete.mode'='copy-on-write', 'write.update.mode'='copy-on-write') "
                f"as select range as id, 'x' || range as name from range(300000)")
    annotate("notice", "properties", cat.load_table(("zz_dev_probe", "t")).properties)
    before = count(con)
    con.execute(f"begin; delete from {NS}.t; insert into {NS}.t select range, 'y' from range(300000); commit;")
    after = count(con)
    annotate("notice", "cow requests", {k: v - before.get(k, 0) for k, v in after.items() if v - before.get(k, 0)})
    for i in range(4):
        if i:
            con.execute(f"begin; delete from {NS}.t; insert into {NS}.t select range + {i}, 'y' from range(300000); commit;")
        t = cat.load_table(("zz_dev_probe", "t"))
        summary = t.current_snapshot().summary
        files = t.inspect.files()
        annotate("notice", f"round {i}", {
            "rows": con.execute(f"select count(*), min(id) from {NS}.t").fetchone(),
            "live_files": files.column("content").to_pylist(),
            "summary": {k: summary[k] for k in summary.additional_properties if "total" in k or "deleted" in k},
            "op": str(summary.operation), "snapshots": len(t.metadata.snapshots), "format": t.format_version})
    con.close()
    for ident in cat.list_tables("zz_dev_probe"):
        cat.purge_table(ident)
    cat.drop_namespace("zz_dev_probe")
