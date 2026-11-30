"""Read-only probe 2 for #2922 (gus_psr2020): the header paths and block labels that warehouse/macros/gus_tables.sql
sees in the voivodeship tables of the 'Raport z wyników' annex (and part 1/part 2 where named), with the Poland
value per column; and a raw dump (header rows, label column) of the national tables. Files are decoded in memory by
the Bronze decoders; nothing is written to R2. One request at a time. Never merged."""

from __future__ import annotations

import re
import sys
import time

import duckdb
import jinja2
import requests

from ingestion.common import bulk_bronze, gus_publications
from ingestion.common.report import annotate
from ingestion.to_bronze.mrpips_social_assistance import decode as xls_decode
from ingestion.to_landing.patterns import bulk_file

BASE = "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/"
FILES = {
    "raport_aneks": BASE + "4/1/1/aneks_tabelaryczny_psr_2020_raport_z_wynikow_em.xls",
    "charakterystyka_cz1": BASE + "6/1/1/powszechny_spis_rolny_2020_-_charakterystyka_gospodarstw_rolnych_w_2020_r."
    "_tablice_-_cz._1.xlsx",
}
VOIV = [4, 6, 7, 12, 17, 22, 24, 26, 27, 32, 34]
NATIONAL = {"raport_aneks": ["Tabl_1_LG", "Tabl_9_UG", "Tabl_14_PZ", "Tabl_19_ZW", "Tabl_25_NA", "Tabl_28_MA",
                             "Tabl_33_SD"],
            "charakterystyka_cz1": ["Tabl.1", "Tabl.2"]}


def render_macro() -> str:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    env = jinja2.Environment()
    xm = env.from_string((root / "warehouse/macros/xlsx_cells.sql").read_text()).module
    text = (root / "warehouse/macros/gus_tables.sql").read_text()
    mod = env.from_string(text).make_module({"xlsx_newest_cells": xm.xlsx_newest_cells})
    specs = [{"table": f"t{n}", "title": f"^Tabl\\. ?{n}\\.", "measure": "x", "header": ".", "unit": "u"}
             for n in VOIV]
    return str(mod.gus_table_values("cells", specs))


def short(t: str, n: int = 60) -> str:
    t = re.sub(r"\s+", " ", t or "")
    return t if len(t) <= n else t[: n - 1] + "~"


def main(argv) -> int:
    con = duckdb.connect()
    tables = []
    for entity, url in FILES.items():
        time.sleep(3)
        r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
        r.raise_for_status()
        receipt = {"entity": entity, "sha256": entity, "version_token": "v", "ingested_at": "20261130T000000Z"}
        dec = xls_decode if r.content[:2] != b"PK" else gus_publications.decode
        tables.append(dec(r.content, receipt))
    import pyarrow as pa

    con.register("arrow_cells", pa.concat_tables(tables))
    con.sql("create table cells as select * from arrow_cells")
    out = con.sql(f"""
        with v as ({render_macro()})
        select table_code, block_label, header_path, column_number, count(distinct area_name) n,
            max(value_text) filter (where area_name = 'polska') pl,
            string_agg(distinct cell_status, ',') st
        from v where entity = 'raport_aneks' group by all order by table_code, column_number, block_label""").fetchall()
    lines = {}
    for t, block, path, col, n, pl, st in out:
        lines.setdefault(t, []).append(f"c{col}[{short(block, 25)}]{short(path, 70)}:{n}:{pl}:{st}")
    voiv_lines = [f"{t}: " + " ; ".join(ls) for t, ls in lines.items()]
    raw = []
    for entity, sheets in NATIONAL.items():
        for sheet in sheets:
            rows = con.sql(f"""select row_number, string_agg(column_number || ':' || value_text, '|'
                    order by column_number) from cells where entity = '{entity}' and sheet_name = '{sheet}'
                    group by 1 order by 1""").fetchall()
            head = [f"{r}>{short(t, 90)}" for r, t in rows[:9]]
            labels = [short(t.split("|")[0], 28) for _, t in rows[9:]]
            raw.append(f"{entity}/{sheet}: " + " ".join(head) + " LABELS " + " ; ".join(labels[:45]))

    def emit(title: str, items: list[str], limit: int) -> int:
        chunk, part = [], 0
        for item in items:
            item = item[:3600]
            if sum(len(x) + 3 for x in chunk) + len(item) > 3700 and chunk:
                if part < limit:
                    annotate("notice", f"{title} {part + 1}", chunk)
                part, chunk = part + 1, []
            chunk.append(item)
        if chunk and part < limit:
            annotate("notice", f"{title} {part + 1}", chunk)
            part += 1
        return part

    used = emit("psr layout voiv", voiv_lines, 6)
    emit("psr layout national", raw, 9 - min(used, 6))
    annotate("notice", "psr layout counts", {"rows_from_macro": len(out), "tables": list(lines)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
