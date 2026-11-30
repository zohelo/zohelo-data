"""Read-only layout probe 2 (#462, #463): header rows and merged ranges of representative NBP sheets, and the full
sheet lists of the two zip workbooks. One request at a time, 4 s apart; nothing written. Deleted before merge."""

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

BASE = "https://static.nbp.pl/dane/monetarno-finansowa/"
# file -> annotation groups (sheets per annotation); "*list*" = the sheet names
PLAN = {
    "podaz_bilansowa_en.xlsx": [["AM"], ["CK"], ["AM_1M", "AM_12MP"]],
    "nalez_zobow_mif_en.zip": [["*list*", "MIF_Z_REPO"], ["MIF_Z_MIF1", "MIF_N_MIF1"], ["MIF_Z_IRSC"]],
    "nalez_zobow_banki_en.zip": [["*list*", "B_Z_MIF1"]],
    "bilans_skons_en.xlsx": [["MIF_A", "MIF_P"]],
    "pieniadz_rezerwowy_en.xlsx": [["PR_CK"]],
    "miarypieniadza_nowe_en.xlsx": [["Arkusz1"]],
}
LIMIT = 10


def merges(z, part):
    x = z.read(part).decode("utf-8", "replace")
    return re.findall(r'<mergeCell ref="([A-Z]+[0-9]+:[A-Z]+[0-9]+)"', x)


def first_data_row(cs):
    rows = [c["row_number"] for c in cs if c["column_number"] == 1 and "yy" in (c["number_format"] or "").lower()]
    return min(rows) if rows else None


def main(argv):
    count = 0
    for i, (f, groups) in enumerate(PLAN.items()):
        if i:
            time.sleep(4)
        r = requests.get(BASE + f, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 180))
        if r.status_code != 200:
            annotate("warning", f, {"st": r.status_code})
            count += 1
            continue
        body = r.content
        if f.endswith(".zip"):
            zz = zipfile.ZipFile(io.BytesIO(body))
            body = zz.read(zz.infolist()[0])
        z = zipfile.ZipFile(io.BytesIO(body))
        parts = dict(xlsx_cells.sheets(z))
        by = defaultdict(list)
        for c in xlsx_cells.cells(body):
            by[c["sheet_name"]].append(c)
        for group in groups:
            out = {}
            for s in group:
                if s == "*list*":
                    out["list"] = list(by)
                    continue
                cs = by.get(s)
                if cs is None:
                    out[s] = "missing"
                    continue
                first = first_data_row(cs)
                limit = first if first else 40
                head = sorted((c for c in cs if c["row_number"] < limit), key=lambda c: (c["row_number"], c["column_number"]))
                txt = " | ".join(f'{c["row_number"]}.{c["column_number"]}:{" ".join(c["value_text"].split())[:34]}' for c in head)
                row1 = [c["value_text"][:10] for c in cs if c["row_number"] == first][:6] if first else []
                last = max(c["row_number"] for c in cs)
                tail = [f'{c["row_number"]}.{c["column_number"]}:{c["value_text"][:30]}' for c in cs
                        if c["column_number"] == 1 and first and c["row_number"] > first and "yy" not in (c["number_format"] or "")][:4]
                out[s] = {"first": first, "last": last, "mg": merges(z, parts[s])[:40], "h": txt, "r1": row1, "tail": tail}
            if count < LIMIT:
                annotate("notice", f"{f} {'+'.join(group)}", out)
                count += 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
