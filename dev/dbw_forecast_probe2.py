"""Dev probe 2 (read-only, gold lane #1185): names of DBW blocks that say "projekcj" or "przewid", and the rows of
block 28_1216_142_5 whose year is after the year of the file's version. Writes nothing. Deleted before merge.

python -m dev.dbw_forecast_probe2
"""

from __future__ import annotations

from dev.dbw_forecast_probe import CHUNK, connect, files, note
from ingestion.common.r2 import catalog
from warehouse import observations as obs


def main() -> None:
    cat = catalog()
    blocks = obs.silver_blocks(cat, "gus_dbw")
    con = connect()
    dict_paths = sorted({p for b in blocks.values() for p in b.get("with", {}).get("dictionary", [])})
    con.execute(
        "create macro blk(e) as regexp_replace(regexp_replace(e, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', "
        "'\\1\\2_pl'), '(_[0-9]{4})?_pl$', '')"
    )
    con.execute("create table d (block_id varchar, col varchar, label varchar)")
    for i in range(0, len(dict_paths), CHUNK):
        con.execute(
            f"insert into d select distinct blk(entity_id), lower(nazwa_kolumny), opis from {files(dict_paths[i : i + CHUNK])} "
            "where lower(nazwa_kolumny) in ('id_zmienna', 'id_przekroj') "
            "and (lower(opis) like '%projekcj%' or lower(opis) like '%przewid%')"
        )
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "dbw forecast2 1 names projekcj/przewid (label, column, blocks)",
        q("select left(label, 110), col, count(distinct block_id) from d group by 1, 2 order by 3 desc limit 30"),
    )
    b = blocks.get("28_1216_142_5")
    if b:
        paths = b["paths"]
        dpaths = b.get("with", {}).get("dictionary", [])
        note(
            "dbw forecast2 2 block 28_1216_142_5 (entity, year, period_id, version, flag, rows, min value, max value)",
            {
                "files": [p.rsplit("/", 2)[-2:] for p in paths][:20],
                "rows": q(
                    f"select entity_id, year, period_id, source_version, flag_id, count(*), min(value), max(value) "
                    f"from {files(paths)} where value is not null group by all order by year desc, period_id limit 30"
                ),
                "periods": q(
                    f"select distinct id_elementu, left(opis, 60) from {files(dpaths)} where lower(nazwa_kolumny) = 'id_okres'"
                ) if dpaths else [],
            },
        )
    else:
        note("dbw forecast2 2 block missing", sorted(blocks)[:5])


if __name__ == "__main__":
    main()
