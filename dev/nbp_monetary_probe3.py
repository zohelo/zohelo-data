"""Read-only layout probe 3 (#462, #463): per sheet of every NBP monetary workbook, the title texts, the first data
row (numeric month in column 1), the numbering row above it and the columns with values but no number. One request
at a time, 4 s apart; nothing written. Deleted before merge."""

from __future__ import annotations

from collections import Counter, defaultdict
import io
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
    "miarypieniadza_nowe_en.xlsx",
    "pieniadz_rezerwowy_en.xlsx",
    "bilans_nbp_en.xlsx",
    "bilans_bankow_en.xlsx",
    "bilans_skons_en.xlsx",
    "wsta.xlsx",
    "nalez_zobow_mif_en.zip",
    "nalez_zobow_banki_en.zip",
]


def num(t):
    try:
        return float(t)
    except ValueError:
        return None


def summary(cs):
    datec = [c for c in cs if c["column_number"] == 1 and c["cell_type"] == "n" and "yy" in (c["number_format"] or "").lower()]
    if not datec:
        return {"t": [" ".join(c["value_text"].split())[:90] for c in cs][:12]}
    first = min(c["row_number"] for c in datec)
    last = max(c["row_number"] for c in datec)
    titles = [" ".join(c["value_text"].split())[:110] for c in sorted(cs, key=lambda c: (c["row_number"], c["column_number"]))
              if c["row_number"] < 3 and num(c["value_text"]) is None]
    numbering = {c["column_number"]: c["value_text"] for c in cs if c["row_number"] == first - 1}
    seq = [numbering[k] for k in sorted(numbering)]
    ok_seq = all(num(v) is not None and float(v) == i for i, v in enumerate(seq, 1))
    valcols = Counter(c["column_number"] for c in cs if c["row_number"] >= first and c["column_number"] > 1)
    unnumbered = sorted(k for k in valcols if k not in numbering)
    unnum_kind = {k: Counter("date" if "yy" in (c["number_format"] or "").lower() else "num" if num(c["value_text"]) is not None else "txt"
                             for c in cs if c["column_number"] == k and c["row_number"] >= first).most_common(2) for k in unnumbered}
    gaps = [r for r in range(first, last + 1) if r not in {c["row_number"] for c in datec}]
    mk = Counter(c["value_text"].strip()[:24] for c in cs if c["row_number"] >= first and c["column_number"] > 1
                 and num(c["value_text"]) is None and "yy" not in (c["number_format"] or "").lower())
    after = [" ".join(c["value_text"].split())[:60] for c in cs if c["row_number"] > last][:3]
    out = {"t": titles, "f": first, "l": last, "nc": len(seq), "seq": ok_seq or seq[:30], "unnum": unnum_kind}
    if gaps:
        out["gaps"] = gaps[:5]
    if mk:
        out["mk"] = mk.most_common(4)
    if after:
        out["after"] = after
    return out


def main(argv):
    n = 0
    for i, f in enumerate(FILES):
        if i:
            time.sleep(4)
        r = requests.get(BASE + f, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(20, 180))
        body = r.content
        if f.endswith(".zip"):
            zz = zipfile.ZipFile(io.BytesIO(body))
            body = zz.read(zz.infolist()[0])
        by = defaultdict(list)
        for c in xlsx_cells.cells(body):
            by[c["sheet_name"]].append(c)
        chunk = {}
        for s, cs in by.items():
            if s == "Navigation diagram":
                continue
            chunk[s] = summary(cs)
            if len(str(chunk)) > 3300:
                annotate("notice" if n < 10 else "warning", f"{f} {n}", chunk)
                n += 1
                chunk = {}
        if chunk:
            annotate("notice" if n < 10 else "warning", f"{f} {n}", chunk)
            n += 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
