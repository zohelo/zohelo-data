"""Read-only layout probe (PLG-035, PLG-036): structure of core.xlsx and the enterprise inflation-expectations
workbook on static.nbp.pl. One request at a time, 4 s apart; nothing written. Deleted before merge."""

from __future__ import annotations

from collections import defaultdict
import io
import re
import sys
import time
import zipfile

import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

FILES = {
    "core": "https://static.nbp.pl/dane/inflacja/core.xlsx",
    "exp": "https://static.nbp.pl/dane/statystyka/oczekiwania-inflacyjne/oczekiwania-inflacyjne-przedsiebiorstw-en.xlsx",
}
LIMIT = 10
CHUNK = 3700
count = 0


def emit(title, text):
    global count
    for i in range(0, len(text), CHUNK):
        if count >= LIMIT:
            return
        annotate("notice", f"{title} {i // CHUNK}", text[i : i + CHUNK])
        count += 1


def short(v):
    return " ".join(str(v).split())[:28]


def describe(name, cs, merges):
    rows = defaultdict(list)
    for c in cs:
        rows[c["row_number"]].append(c)
    out = [f"S={name} rows={min(rows)}-{max(rows)} cols={max(c['column_number'] for c in cs)} mg={merges[:25]}"]
    fmts = sorted({c["number_format"] for c in cs if c["cell_type"] == "n"})[:12]
    out.append(f"F={fmts}")
    sig_prev, start = None, None
    lines = []
    for r in sorted(rows):
        rc = sorted(rows[r], key=lambda c: c["column_number"])
        nums = [c for c in rc if c["cell_type"] == "n" and c["column_number"] > 2]
        texts = [c for c in rc if c["cell_type"] != "n"]
        a = rc[0]
        datey = a["cell_type"] == "n" and re.search(r"[ymd]", (a["number_format"] or "").lower())
        if len(nums) >= 2 and not any(t["column_number"] > 2 for t in texts):
            cols = f"{nums[0]['column_number']}-{nums[-1]['column_number']}"
            sig = (len(nums), cols, bool(datey), a["column_number"])
            if sig == sig_prev:
                lines[-1][1] = r
                lines[-1][3] = rc
                continue
            sig_prev = sig
            lines.append([r, r, sig, rc, rc])
        else:
            sig_prev = None
            lines.append([r, r, None, rc, rc])
    for first, last, sig, last_rc, first_rc in lines:
        if sig is None:
            out.append(f"{first}:" + "|".join(f"{c['column_number']}={short(c['value_text'])}" for c in first_rc))
        else:
            def cell(rc):
                return ",".join(short(c["value_text"])[:10] for c in rc[:4])
            out.append(f"{first}-{last} n{sig[0]} c{sig[1]} d{int(sig[2])} a{sig[3]} [{cell(first_rc)}]..[{cell(last_rc)}]")
    texts = sorted({short(c["value_text"]) for c in cs if c["cell_type"] != "n" and c["column_number"] > 2 and c["row_number"] > 12})
    out.append(f"T={texts[:30]}")
    return "\n".join(out)


def main(argv):
    for i, (key, url) in enumerate(FILES.items()):
        if i:
            time.sleep(4)
        r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 120))
        if r.status_code != 200:
            emit(key, f"status {r.status_code}")
            continue
        body = r.content
        z = zipfile.ZipFile(io.BytesIO(body))
        parts = dict(xlsx_cells.sheets(z))
        by = defaultdict(list)
        for c in xlsx_cells.cells(body):
            by[c["sheet_name"]].append(c)
        emit(key, f"bytes={len(body)} lm={r.headers.get('Last-Modified')} sheets={list(parts)}")
        for s, cs in by.items():
            x = z.read(parts[s]).decode("utf-8", "replace")
            mg = re.findall(r'<mergeCell ref="([A-Z]+[0-9]+:[A-Z]+[0-9]+)"', x)
            emit(f"{key}/{s}", describe(s, cs, mg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
