"""Read-only layout probe (PLG-046, PLG-047): every cell of rez_m.xlsx, rez_y.xlsx and pap.xlsx printed to the job
log as JSON lines (public statistical tables, no personal data). One request at a time, 4 s apart; nothing written.
Deleted before merge."""

from __future__ import annotations

from collections import Counter
import json
import sys
import time

import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

FILES = {
    "reserve_assets_monthly": "https://static.nbp.pl/dane/aktywa-rezerwowe/rez_m.xlsx",
    "reserve_assets_annual": "https://static.nbp.pl/dane/aktywa-rezerwowe/rez_y.xlsx",
    "reserves_liquidity": "https://static.nbp.pl/dane/bilans-platniczy/pap.xlsx",
}
KEYS = ("sheet_name", "row_number", "column_number", "cell_type", "value_text", "number_format")


def main(argv):
    for i, (key, url) in enumerate(FILES.items()):
        if i:
            time.sleep(4)
        r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 120))
        r.raise_for_status()
        cells = list(xlsx_cells.cells(r.content))
        for c in cells:
            print("CELL\t" + key + "\t" + json.dumps([c[k] for k in KEYS], ensure_ascii=False))
        sheets = Counter(c["sheet_name"] for c in cells)
        annotate("notice", key, {"status": r.status_code, "bytes": len(r.content),
                                 "last_modified": r.headers.get("Last-Modified"), "sheets": dict(sheets)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
