"""Temporary probe: the rows behind three failing data tests."""
from ingestion.common.r2 import catalog, req
from ingestion.common.report import annotate

if __name__ == "__main__":
    import duckdb
    import pyarrow  # noqa: F401

    cat = catalog()
    m = cat.load_table(("silver", "mrirw_zsrir_prices")).scan().to_arrow()
    o = cat.load_table(("silver", "owid_observations")).scan(selected_fields=("chart", "indicator", "year")).to_arrow()
    con = duckdb.connect()
    con.register("m", m)
    con.register("o", o)
    annotate("notice", "mrirw null", [str(r) for r in con.execute(
        "select market, product_name, product_code, sheet_name, min(source_row), max(source_row), min(source_column), "
        "max(source_column), count(*), min(value), max(value_flag) from m where period_start is null group by all").fetchall()])
    annotate("notice", "mrirw dup", [str(r) for r in con.execute(
        "select market, product_code, period_start, source_row, source_column, value, value_flag from m where (market, "
        "product_code, period_start) in (select (market, product_code, period_start) from m group by all having count(*) > 1) "
        "order by all limit 12").fetchall()])
    annotate("notice", "owid", [str(r) for r in con.execute(
        "select chart, indicator, max(year), count(*) from o group by all having max(year) >= 2026").fetchall()]
        + [f"charts {con.execute('select count(distinct (chart, indicator)) from o').fetchone()[0]}"])
