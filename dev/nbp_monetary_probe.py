"""Read-only layout probe (#462, #463): the NBP monetary and banking workbooks on static.nbp.pl. One request at a
time, 4 s apart; nothing written. One compact annotation per file. Deleted before merge."""

from __future__ import annotations

from collections import Counter, defaultdict
import io
import re
import sys
import time
import zipfile

import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

BASE = "https://static.nbp.pl/dane/monetarno-finansowa/"
FILES = [
    "podaz_bilansowa_en.xlsx",
    "nalez_zobow_mif_en.zip",
    "nalez_zobow_banki_en.zip",
    "wsta.xlsx",
    "miarypieniadza_nowe_en.xlsx",
    "pieniadz_rezerwowy_en.xlsx",
    "bilans_nbp_en.xlsx",
    "bilans_bankow_en.xlsx",
    "bilans_skons_en.xlsx",
]
DATE_TEXT = re.compile(r"^\s*(19|20)\d\d\s*[-./ ]\s*\d{1,2}\s*$|^\s*\d{1,2}\s*[-./ ]\s*(19|20)\d\d\s*$")


def is_number(t):
    try:
        float(t)
        return True
    except ValueError:
        return False


def is_date(c):
    f = (c["number_format"] or "").lower()
    if c["cell_type"] == "n" and ("yy" in f or "mmm" in f) and "#" not in f:
        return True
    return bool(DATE_TEXT.match(c["value_text"]))


def sheet_summary(name, cs):
    rows = defaultdict(list)
    for c in cs:
        rows[c["row_number"]].append(c)
    maxr = max(rows)
    maxc = max(c["column_number"] for c in cs)
    dates = [c for c in cs if is_date(c)]
    out = {"s": name, "dim": f"{maxr}x{maxc}", "n": len(cs)}
    if not dates:
        out["nodate"] = 1
        return out
    col = Counter(c["column_number"] for c in dates).most_common(1)[0][0]
    rowdates = Counter(c["row_number"] for c in dates).most_common(1)[0]
    dc = sorted((c for c in dates if c["column_number"] == col), key=lambda c: c["row_number"])
    out["dcol"] = col
    out["dn"] = len(dc)
    out["d1"] = [dc[0]["row_number"], dc[0]["value_text"][:12], (dc[0]["number_format"] or "")[:14]]
    out["d2"] = [dc[-1]["row_number"], dc[-1]["value_text"][:12]]
    out["drow"] = list(rowdates)  # the row with the most date cells (dates across columns?)
    first = dc[0]["row_number"]
    out["hdr"] = [r for r in sorted(rows) if r < first and sum(1 for c in rows[r] if not is_number(c["value_text"])) >= 2]
    data = [c for c in cs if c["row_number"] >= first and c["column_number"] > col]
    out["num"] = sum(1 for c in data if is_number(c["value_text"]))
    out["mk"] = Counter(c["value_text"].strip()[:10] for c in data if not is_number(c["value_text"])).most_common(5)
    # data blocks: runs of consecutive date rows in the date column (several tables stacked on one sheet?)
    runs, prev = 0, None
    for c in dc:
        if prev is None or c["row_number"] - prev > 1:
            runs += 1
        prev = c["row_number"]
    out["runs"] = runs
    return out


def main(argv):
    for i, f in enumerate(FILES):
        if i:
            time.sleep(4)
        try:
            r = requests.get(BASE + f, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 180))
        except requests.RequestException as exc:
            annotate("warning", f, {"error": f"{type(exc).__name__}: {str(exc)[:200]}"})
            continue
        info = {"st": r.status_code, "b": len(r.content), "lm": r.headers.get("last-modified")}
        if r.status_code != 200:
            annotate("warning", f, info)
            continue
        body = r.content
        try:
            if f.endswith(".zip"):
                z = zipfile.ZipFile(io.BytesIO(body))
                info["m"] = [m.filename for m in z.infolist()]
                body = z.read(z.infolist()[0])
            by = defaultdict(list)
            for c in xlsx_cells.cells(body):
                by[c["sheet_name"]].append(c)
            info["sheets"] = [sheet_summary(n, cs) for n, cs in by.items()]
        except Exception as exc:  # noqa: BLE001 - a probe reports any failure
            info["err"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        annotate("notice", f, info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
