"""Temporary probe: does max_table_staleness still show this connection's own writes, and what does it save?"""
import re

from ingestion.common import catalog_budget as cb
from ingestion.common.r2 import catalog, req
from ingestion.common.report import annotate

NS = "r2.zz_dev_probe"


def connect(option: str):
    import duckdb
    con = duckdb.connect(":memory:")
    cb.enable_http_logging(con)
    con.execute("install iceberg; load iceberg; install httpfs; load httpfs")
    con.execute(f"create secret c (type iceberg, token '{req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}')")
    host = req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute(f"create secret f (type s3, key_id '{req('STORAGE_WRITE_ACCESS_KEY')}', "
                f"secret '{req('STORAGE_WRITE_SECRET_KEY')}', endpoint '{host}', region 'auto', url_style 'path')")
    con.execute(f"attach '{req('STORAGE_LAKEHOUSE_CATALOG_NAME')}' as r2 (type iceberg, secret c, "
                f"endpoint '{req('STORAGE_LAKEHOUSE_CATALOG_URL')}'{option})")
    return con


def total(con) -> int:
    return sum(n for _, _, n in con.execute(cb.REQUESTS_SQL, [cb.catalog_host()]).fetchall())


if __name__ == "__main__":
    cat = catalog()
    cat.create_namespace_if_not_exists("zz_dev_probe")
    for label, option in (("plain", ""), ("cached", ", max_table_staleness '1 hour'")):
        con = connect(option)
        other = connect(option)  # a second cursor-like connection is not the same database: not used for reads below
        other.close()
        count = lambda t: con.cursor().execute(f"select count(*) from {NS}.{t}").fetchone()[0]
        try:
            seen = {}
            con.execute(f"create table {NS}.t with ('write.delete.mode'='copy-on-write') as select range id from range(10)")
            seen["created"] = count("t")
            before = total(con)
            for _ in range(20):
                count("t")
            reads = total(con) - before
            con.cursor().execute(f"begin; delete from {NS}.t; insert into {NS}.t select range from range(7); commit;")
            seen["replaced in place"] = count("t")
            con.execute(f"create table {NS}.u as select range id from range(3)")
            con.execute(f"alter table {NS}.t rename to t_old")
            con.execute(f"alter table {NS}.u rename to t")
            seen["swapped"] = count("t")
            con.execute(f"drop table {NS}.t_old")
            con.execute(f"insert into {NS}.t values (99)")
            seen["appended"] = count("t")
            annotate("notice", label, {"seen": seen, "requests for 20 reads": reads})
        except Exception as error:
            annotate("error", label, {"error": str(error)[:400]})
        finally:
            con.close()
            for ident in cat.list_tables("zz_dev_probe"):
                cat.purge_table(ident)
    cat.drop_namespace("zz_dev_probe")
