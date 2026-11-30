"""Read-only probe (#2921): download the NSP 2021 housing workbook in memory, list its sheets with their titles and
dump the cells of the voivodeship tables compactly as annotations. Writes nothing. Deleted before merge."""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict

import requests

from ingestion.common import xlsx_cells
from ingestion.to_landing.patterns import bulk_file

URL = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6536/5/2/1/"
       "warunkimieszkaniowewpolscewswietlewynikownarodowegospisupowszechnegoludnosciimieszkan2021."
       "tablicewformaciexlsx.xlsx")
COUNT = 0


def note(title: str, data) -> None:
    global COUNT
    COUNT += 1
    if COUNT > 10:
        return
    msg = json.dumps(data, ensure_ascii=False, separators=(",", ":"))[:3900]
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"{title}: {msg}", flush=True)


def main(argv) -> int:
    r = requests.get(URL, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 120))
    body = r.content
    cells = list(xlsx_cells.cells(body))
    by_sheet = defaultdict(dict)
    for c in cells:
        by_sheet[c["sheet_name"]][(c["row_number"], c["column_number"])] = c["value_text"]
    titles = {}
    for sheet, grid in by_sheet.items():
        t = " ".join(re.sub(r"\s+", " ", grid[k]) for k in sorted(grid) if k[0] <= 4)
        titles[sheet] = t[:110]
    note("housing probe sheets", {"status": r.status_code, "bytes": len(body), "cells": len(cells),
                                  "sheets": [f"{s}: {t}" for s, t in titles.items()]})
    voiv = [s for s, g in by_sheet.items() if re.search(r"(?i)województw", titles[s])]
    budget = 9
    for sheet in voiv:
        grid = by_sheet[sheet]
        lines = []
        for row in sorted({k[0] for k in grid}):
            vals = [f"{col}={re.sub(r'\s+', ' ', grid[(row, col)])[:28]}" for col in sorted(c for (rr, c) in grid if rr == row)]
            lines.append(f"r{row}:" + "|".join(vals))
        text = "\n".join(lines)
        for i in range(0, len(text), 3700):
            if budget <= 0:
                break
            note(f"housing probe {sheet} part {i // 3700 + 1}", text[i:i + 3700])
            budget -= 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
