"""Read-only layout probe 2 (PLG-035, PLG-036): full header and note texts, survey dates. One request at a time,
4 s apart; nothing written. Deleted before merge."""

from __future__ import annotations

from collections import defaultdict
import datetime as dt
import sys
import time

import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

FILES = {
    "core": "https://static.nbp.pl/dane/inflacja/core.xlsx",
    "exp": "https://static.nbp.pl/dane/statystyka/oczekiwania-inflacyjne/oczekiwania-inflacyjne-przedsiebiorstw-en.xlsx",
}


def main(argv):
    for i, (key, url) in enumerate(FILES.items()):
        if i:
            time.sleep(4)
        r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 120))
        by = defaultdict(list)
        for c in xlsx_cells.cells(r.content):
            by[c["sheet_name"]].append(c)
        for s, cs in by.items():
            head = {f"{c['cell_ref']}": c["value_text"] for c in cs if c["cell_type"] != "n" and (c["row_number"] <= 5 or c["column_number"] >= 9 or c["row_number"] > 100 or c["row_number"] in (29, 30, 31, 107, 108, 314, 315))}
            nums5 = [c["value_text"] for c in cs if c["row_number"] == 5]
            a = [c for c in cs if c["column_number"] == 1 and c["row_number"] > 3 and c["cell_type"] == "n"]
            if key == "exp":
                dates = [(dt.date(1899, 12, 30) + dt.timedelta(days=round(float(c["value_text"])))).strftime("%y%m") for c in a]
            else:
                dates = [c["value_text"] for c in a][:3] + [c["value_text"] for c in a][-3:]
            atext = [c["value_text"] for c in cs if c["column_number"] == 1 and c["row_number"] > 3 and c["cell_type"] != "n"]
            atext = atext[:4] + atext[-4:]
            sample = {c["cell_ref"]: (c["value_text"][:12], c["number_format"]) for c in cs if c["row_number"] in (6, 50)}
            annotate("notice", f"{key}/{s}", {"head": head, "r5": nums5, "dates": dates, "atext": atext, "sample": sample,
                                             "empty_in_data": sum(1 for c in cs if c["row_number"] > 3 and c["value_text"].strip() == "")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
