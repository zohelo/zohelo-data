"""Read-only layout probe (PLG-041, PLG-045): every cell of the NBP cash-circulation and payment-card workbooks printed
to the job log as JSON lines (public statistical tables, no personal data). One request at a time, 4 s apart; nothing
written. Deleted before merge."""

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
    "cash_structure": "https://static.nbp.pl/dane/statystyka/obrot-gotowkowy/structure.xlsx",
    "cash_flows": "https://static.nbp.pl/dane/statystyka/obrot-gotowkowy/lodgements-withdrawals.xlsx",
    "cash_return_rate": "https://static.nbp.pl/dane/statystyka/obrot-gotowkowy/frequency-rate.xlsx",
    "cards": "https://static.nbp.pl/systemy/platniczy/cards_number.xlsx",
    "card_transactions_number": "https://static.nbp.pl/systemy/platniczy/transactions_number.xlsx",
    "card_transactions_value": "https://static.nbp.pl/systemy/platniczy/transactions_value.xlsx",
    "atms": "https://static.nbp.pl/systemy/platniczy/ATMs.xlsx",
    "acquiring": "https://static.nbp.pl/systemy/platniczy/aquiring.xlsx",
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
