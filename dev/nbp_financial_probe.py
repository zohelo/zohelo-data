"""Read-only layout probe (PLG-039, PLG-040): cells of the NBP financial accounts series files and the investment
funds workbook printed to the job log as JSON lines (public statistical tables, no personal data). Big sheets: the
first and last rows in full and the distinct values per column. One request at a time, 4 s apart; nothing written.
Deleted before merge."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
import sys
import time

import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

BASE = "https://static.nbp.pl/dane/statystyka/"
FILES = {
    "krf_series": BASE + "rachunki-finansowe/krf_szeregi.xlsx",
    "krf_wtw_series": BASE + "rachunki-finansowe/KRF_w-t-w_Szeregi.xlsx",
    "rrf_series": BASE + "rachunki-finansowe/rrf_szeregi.xlsx",
    "investment_funds": BASE + "inne/investment-funds-statistics-quaterly-data.xlsx",
}
KEYS = ("sheet_name", "row_number", "column_number", "cell_type", "value_text", "number_format")
FULL = 20000


def main(argv):
    for i, (key, url) in enumerate(FILES.items()):
        if i:
            time.sleep(4)
        r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 180))
        r.raise_for_status()
        cells = list(xlsx_cells.cells(r.content))
        by_sheet = defaultdict(list)
        for c in cells:
            by_sheet[c["sheet_name"]].append(c)
        for sheet, sc in by_sheet.items():
            if len(sc) <= FULL:
                for c in sc:
                    print("CELL\t" + key + "\t" + json.dumps([c[k] for k in KEYS], ensure_ascii=False))
                continue
            maxrow = max(c["row_number"] for c in sc)
            cols = defaultdict(Counter)
            fmts = defaultdict(Counter)
            for c in sc:
                if c["row_number"] <= 40 or c["row_number"] > maxrow - 10:
                    print("CELL\t" + key + "\t" + json.dumps([c[k] for k in KEYS], ensure_ascii=False))
                cols[c["column_number"]][c["value_text"]] += 1
                fmts[c["column_number"]][(c["cell_type"], c["number_format"])] += 1
            for col, cnt in sorted(cols.items()):
                vals = cnt.most_common(400) if len(cnt) <= 400 else cnt.most_common(30)
                print("COL\t" + key + "\t" + json.dumps({"sheet": sheet, "col": col, "distinct": len(cnt),
                      "types": [[list(k), v] for k, v in fmts[col].most_common(8)], "values": vals}, ensure_ascii=False))
            # row-key uniqueness: all columns except the last numeric one
        sheets = Counter(c["sheet_name"] for c in cells)
        annotate("notice", key, {"status": r.status_code, "bytes": len(r.content),
                                 "last_modified": r.headers.get("Last-Modified"), "sheets": dict(sheets)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
