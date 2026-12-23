"""Temporary probe: the rows behind three failing data tests."""
from ingestion.common.r2 import catalog, req
from ingestion.common.report import annotate

if __name__ == "__main__":
    import duckdb
    import pyarrow  # noqa: F401

    cat = catalog()
    c = cat.load_table(("bronze", "mrirw_zsrir_cells")).scan().to_arrow()
    o = cat.load_table(("silver", "owid_observations")).scan(selected_fields=("chart", "indicator", "year")).to_arrow()
    v = cat.load_table(("bronze", "owid_values")).scan(selected_fields=("entity",)).to_arrow()
    con = duckdb.connect()
    con.register("c", c)
    con.register("o", o)
    con.register("v", v)
    annotate("notice", "pork header", [str(r) for r in con.execute(
        "with p as (select * from c where trim(sheet_name) = 'ZAKUP ŻYWIEC WYKRES MSC' qualify ingested_at = max(ingested_at) over ()) "
        "select row_number, column_number, value_text from p where (row_number between 8 and 14 or row_number in (24,25,26,27)) "
        "and column_number >= 9 order by 1, 2").fetchall()][:60])
    annotate("notice", "owid silver", [str(r) for r in con.execute(
        "select chart, indicator, max(year), count(*) from o group by all").fetchall()])
    annotate("notice", "owid bronze", [str(r) for r in con.execute("select entity, count(*) from v group by 1").fetchall()])
