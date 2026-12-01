"""Dev probe for PLG-043 (NBP Treasury auction yields, rynki.xlsx) and PLG-048 (NBP trade in services,
mhu-dane-en.xlsx): downloads each static.nbp.pl workbook once (one request at a time, 2 s apart, the platform's
User-Agent) and prints its layout: every cell of rynki.xlsx (a 24 KB table of Treasury lines, no person), the
merged ranges, and for the services workbook every cell of the notes sheet, the first rows and columns of the
Data sheet and, per row, the count and distinct values of its cells. Aggregate statistics only. Nothing is
written to R2. Never merged."""

from __future__ import annotations

from collections import Counter, defaultdict
import io
import json
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

import requests

from ingestion.common import xlsx_cells
from ingestion.common.landing_write import USER_AGENT
from ingestion.common.report import annotate

FILES = {
    "rynki": "https://static.nbp.pl/dane/rynki/rynki.xlsx",
    "mhu": "https://static.nbp.pl/dane/bilans-platniczy/mhu-dane-en.xlsx",
}


def merges(body: bytes) -> dict[str, list[str]]:
    out = {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for name, part in xlsx_cells.sheets(z):
            if part not in z.namelist():
                continue
            root = ET.fromstring(z.read(part))
            out[name] = [m.attrib["ref"] for m in root.iter(xlsx_cells.MAIN + "mergeCell")]
    return out


def p(tag, obj):
    print(f"DUMP {tag} {json.dumps(obj, ensure_ascii=False, default=str)}", flush=True)


def main(argv) -> int:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    summary = {}
    for name, url in FILES.items():
        time.sleep(2)
        r = s.get(url, timeout=180)
        summary[name] = {"status": r.status_code, "bytes": len(r.content), "lm": r.headers.get("Last-Modified")}
        if r.status_code != 200:
            continue
        body = r.content
        p(name + " merges", merges(body))
        by = defaultdict(list)
        for c in xlsx_cells.cells(body):
            by[c["sheet_name"]].append(c)
        summary[name]["sheets"] = {k: len(v) for k, v in by.items()}
        for sheet, cs in by.items():
            if name == "rynki" or sheet.lower().startswith("explan"):
                for c in cs:
                    p(f"{name}|{sheet}|cell", [c["cell_ref"], c["value_text"], c["number_format"]])
                continue
            if sheet.lower().startswith("pivot"):
                for c in cs[:200]:
                    p(f"{name}|{sheet}|cell", [c["cell_ref"], c["value_text"]])
                continue
            rows = defaultdict(list)
            for c in cs:
                rows[c["row_number"]].append(c)
            for rn in sorted(rows):
                rc = sorted(rows[rn], key=lambda c: c["column_number"])
                vals = Counter(c["value_text"] for c in rc)
                p(f"{name}|{sheet}|row", {
                    "row": rn, "n": len(rc), "first_cols": [[c["cell_ref"], c["value_text"], c["number_format"]] for c in rc[:8]],
                    "last": [rc[-1]["cell_ref"], rc[-1]["value_text"]], "distinct": len(vals),
                    "values": [v for v, _ in vals.most_common(300)] if len(vals) <= 300 else "many",
                    "formats": Counter(c["number_format"] for c in rc).most_common(3),
                })
            cols = defaultdict(list)
            for c in cs:
                cols[c["column_number"]].append(c)
            for cn in sorted(cols)[:6] + sorted(cols)[-3:]:
                cc = sorted(cols[cn], key=lambda c: c["row_number"])
                p(f"{name}|{sheet}|col", {"col": cn, "n": len(cc), "cells": [[c["cell_ref"], c["value_text"]] for c in cc]})
    annotate("notice", "nbp markets/services probe", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
