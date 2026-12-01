"""Dev header dump for PLG-037 (NBP banking sector data) and PLG-042 (central bank interest rates): downloads each
static.nbp.pl workbook once (one request at a time, 2 s apart, the platform's User-Agent) and prints, per sheet, every
text cell above the first period row (full text), the sheet's merged ranges, the first and last period labels, the
count of numeric and non-numeric cells in period rows (with the distinct non-numeric values, at most 12 characters)
and the text cells below the last period row. Aggregate banking statistics only (no record describes a person).
Nothing is written to R2. Never merged."""

from __future__ import annotations

from collections import Counter, defaultdict
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

import requests

from ingestion.common import xlsx_cells
from ingestion.common.landing_write import USER_AGENT
from ingestion.common.report import annotate

BASE = "https://static.nbp.pl/dane/"
FILES = {
    "banking_sector": "sektor-bankowy/dane_sektora_bankowego_EN.xlsx",
    "otc_derivatives": "sektor-bankowy/pozycje_pozabilansowe_OTC_EN.xlsx",
    "loans_1995": "sektor-bankowy/Loans_and_advances.xlsx",
    "liabilities_1995": "sektor-bankowy/Liabilities.xlsx",
    "income_1995": "sektor-bankowy/Income_statement.xlsx",
    "derivatives_1995": "sektor-bankowy/Derivatives-otc.xlsx",
    "instruments_25": "statystyka/inne/Instrumenty25a.xlsx",
    "instruments_24": "statystyka/inne/Instrumenty24a.xlsx",
}
NUM = re.compile(r"^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$")
PERIOD = re.compile(r"^\s*(19|20)[0-9]{2}\s*-\s*[0-9]{2}")


def merges(body: bytes) -> dict[str, list[str]]:
    out = {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for name, part in xlsx_cells.sheets(z):
            if part not in z.namelist():
                continue
            root = ET.fromstring(z.read(part))
            out[name] = [m.attrib["ref"] for m in root.iter(xlsx_cells.MAIN + "mergeCell")]
            dim = root.find(xlsx_cells.MAIN + "dimension")
            out[name + "#dim"] = [dim.attrib.get("ref", "") if dim is not None else ""]
    return out


def dump(name: str, body: bytes) -> dict:
    cells = list(xlsx_cells.cells(body))
    mr = merges(body)
    by_sheet = defaultdict(list)
    for c in cells:
        by_sheet[c["sheet_name"]].append(c)
    summary = {}
    for sheet, cs in by_sheet.items():
        prow = sorted({c["row_number"] for c in cs if c["column_number"] == 1 and PERIOD.match(str(c["value_text"]))})
        first, last = (prow[0], prow[-1]) if prow else (10**9, -1)
        head = [[c["cell_ref"], c["value_text"]] for c in cs if c["row_number"] < first]
        tail = [[c["cell_ref"], c["value_text"][:160]] for c in cs if c["row_number"] > last]
        body_cells = [c for c in cs if first <= c["row_number"] <= last and c["column_number"] > 1]
        nonnum = Counter(str(c["value_text"])[:12] for c in body_cells if not NUM.match(str(c["value_text"])))
        labels = [c["value_text"] for c in cs if c["column_number"] == 1 and first <= c["row_number"] <= last]
        bad_labels = [x for x in labels if not re.match(r"^(19|20)[0-9]{2}-[0-9]{2}$", x)]
        formats = Counter(c["number_format"] for c in body_cells)
        info = {
            "head": head, "merges": mr.get(sheet, []), "dim": mr.get(sheet + "#dim"),
            "period_rows": [first, last, len(prow)], "first_last": [labels[:1], labels[-1:]],
            "odd_period_labels": bad_labels[:20], "numeric": sum(1 for c in body_cells if NUM.match(str(c["value_text"]))),
            "non_numeric": nonnum.most_common(12), "formats": formats.most_common(4),
            "columns": sorted({c["column_number"] for c in body_cells})[-1:] if body_cells else [], "tail": tail,
        }
        print(f"DUMP {name} {json.dumps({'sheet': sheet, **info}, ensure_ascii=False)}", flush=True)
        summary[sheet] = [info["numeric"], sum(n for _, n in info["non_numeric"]), len(info["merges"]), len(prow)]
    return summary


def main(argv) -> int:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    out = {}
    for name, path in FILES.items():
        time.sleep(2)
        r = session.get(BASE + path, timeout=120)
        if r.status_code != 200:
            out[name] = {"status": r.status_code}
            continue
        out[name] = {"lm": r.headers.get("Last-Modified"), "bytes": len(r.content), "sheets": dump(name, r.content)}
    annotate("notice", "nbp header dump", {k: {s: v for s, v in (d.get("sheets") or {}).items()} for k, d in out.items()})
    annotate("notice", "nbp header dump files", {k: {kk: vv for kk, vv in d.items() if kk != "sheets"} for k, d in out.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
