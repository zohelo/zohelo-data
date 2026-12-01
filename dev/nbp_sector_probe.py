"""Dev layout probe for PLG-037 (NBP banking sector data) and PLG-042 (monetary policy instruments): downloads each
static.nbp.pl workbook once (one request at a time, 2 s apart, the platform's User-Agent), decodes it with
ingestion/common/xlsx_cells.py and writes the layout (sheets, used rows and columns, headings, first-column labels,
unit notes, number formats, non-numeric markers) as JSON to DEV_OUTPUT_DIR (the run's artifact). Nothing is written to
R2. Aggregate layout only (no record describes a person). Never merged."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re
import sys
import time

import requests

from ingestion.common import xlsx_cells
from ingestion.common.landing_write import USER_AGENT
from ingestion.common.report import annotate

FILES = {
    "banking_sector": "https://static.nbp.pl/dane/sektor-bankowy/dane_sektora_bankowego_EN.xlsx",
    "otc_derivatives": "https://static.nbp.pl/dane/sektor-bankowy/pozycje_pozabilansowe_OTC_EN.xlsx",
    # "loans_1995": "https://static.nbp.pl/dane/sektor-bankowy/Loans_and_advances.xlsx",
    # "liabilities_1995": "https://static.nbp.pl/dane/sektor-bankowy/Liabilities.xlsx",
    # "income_1995": "https://static.nbp.pl/dane/sektor-bankowy/Income_statement.xlsx",
    # "derivatives_1995": "https://static.nbp.pl/dane/sektor-bankowy/Derivatives-otc.xlsx",
    "instruments_26": "https://static.nbp.pl/dane/statystyka/inne/Instrumenty26a.xlsx",
    # "instruments_25": "https://static.nbp.pl/dane/statystyka/inne/Instrumenty25a.xlsx",
    # "instruments_24": "https://static.nbp.pl/dane/statystyka/inne/Instrumenty24a.xlsx",
    "instruments_23": "https://static.nbp.pl/dane/statystyka/inne/Instrumenty23a.xlsx",
    "instruments_22": "https://static.nbp.pl/dane/statystyka/inne/Instrumenty22a.xlsx",
}
NUM = re.compile(r"^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$")


def col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch) - 64
    return n


def layout(cells: list[dict]) -> dict:
    by_sheet = defaultdict(list)
    for c in cells:
        by_sheet[c["sheet_name"]].append(c)
    out = {}
    for sheet, cs in by_sheet.items():
        grid = {}
        for c in cs:
            grid[(int(c["row_number"]), int(c["column_number"]))] = c
        rows = sorted({r for r, _ in grid})
        cols = sorted({k for _, k in grid})
        numeric = [c for c in cs if NUM.match(str(c["value_text"] or ""))]
        text = [c for c in cs if not NUM.match(str(c["value_text"] or ""))]
        # the first 14 rows, first 14 columns as text (headings)
        head = [[str(grid[(r, k)]["value_text"])[:40] if (r, k) in grid else "" for k in cols[:14]] for r in rows[:14]]
        # column A/B/C labels (text cells in the first 4 columns), all rows
        labels = {k: [(r, str(grid[(r, k)]["value_text"])[:70]) for r in rows if (r, k) in grid
                      and not NUM.match(str(grid[(r, k)]["value_text"] or ""))] for k in cols[:4]}
        # last rows
        tail = [[str(grid[(r, k)]["value_text"])[:30] if (r, k) in grid else "" for k in cols[:8]] for r in rows[-4:]]
        # a row that looks like a period header: many cells in one row
        per_row = Counter(r for r, _ in grid)
        widest = per_row.most_common(3)
        header_candidates = {}
        for r, _ in widest:
            vals = [str(grid[(r, k)]["value_text"]) for k in cols if (r, k) in grid]
            header_candidates[r] = vals[:6] + ["..."] + vals[-4:]
        # row with dates in a date format
        date_rows = Counter(int(c["row_number"]) for c in numeric if re.search(r"[ymd]", c.get("number_format") or "")
                            and "General" not in (c.get("number_format") or ""))
        markers = Counter(str(c["value_text"]).strip() for c in text if len(str(c["value_text"]).strip()) <= 4)
        units = sorted({str(c["value_text"])[:120] for c in text if re.search(r"(?i)mln|million|PLN|zł|bn|%|thousand|EUR",
                                                                             str(c["value_text"]))})[:15]
        out[sheet] = {
            "cells": len(cs), "numeric": len(numeric), "rows": [rows[0], rows[-1], len(rows)],
            "cols": [cols[0], cols[-1], len(cols)], "head": head, "tail": tail,
            "labels": {k: v[:200] for k, v in labels.items()}, "labels_count": {k: len(v) for k, v in labels.items()},
            "widest_rows": header_candidates, "date_rows": date_rows.most_common(5),
            "formats": Counter(c.get("number_format") for c in numeric).most_common(8),
            "short_text_markers": markers.most_common(15), "unit_texts": units,
        }
    return out


def main(argv) -> int:
    out_dir = Path(os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    summary = {}
    for name, url in FILES.items():
        time.sleep(2)
        r = session.get(url, timeout=120)
        meta = {"status": r.status_code, "bytes": len(r.content), "last_modified": r.headers.get("Last-Modified"),
                "type": r.headers.get("Content-Type")}
        if r.status_code != 200:
            summary[name] = meta
            continue
        cells = list(xlsx_cells.cells(r.content))
        lay = layout(cells)
        print(f"LAYOUT {name} " + json.dumps({"meta": meta, "layout": lay}, ensure_ascii=False, default=str), flush=True)
        (out_dir / f"{name}.json").write_text(json.dumps({"meta": meta, "layout": lay}, ensure_ascii=False,
                                                         default=str, indent=1))
        meta["sheets"] = {s: [v["cells"], v["numeric"], v["rows"][1], v["cols"][1]] for s, v in lay.items()}
        summary[name] = meta
    annotate("notice", "nbp sector probe files", {k: {kk: vv for kk, vv in v.items() if kk != "sheets"}
                                                  for k, v in summary.items()})
    annotate("notice", "nbp sector probe sheets", {k: v.get("sheets") for k, v in summary.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
