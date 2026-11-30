"""Read-only probe for #2922 (gus_psr2020): the PSR 2020 results pages' download links, and an index of every sheet
(title, size, voivodeship rows, header text) of part 1, part 2 and the 'Raport z wyników' annex. Downloads into
memory only; writes nothing to R2. One request at a time. Never merged."""

from __future__ import annotations

import re
import sys
import time

import requests

from ingestion.common import gus_publications, xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

RESULTS = "https://stat.gov.pl/spisy-powszechne/powszechny-spis-rolny-2020/wyniki-spisu-psr-2020/"
ANNEX = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/4/1/1/"
         "aneks_tabelaryczny_psr_2020_raport_z_wynikow_em.xls")
PART2 = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/6/1/1/powszechny_spis_rolny"
         "_2020_-_charakterystyka_gospodarstw_rolnych_w_2020_r._tablice_-_cz._2.xlsx")
REGIONS = {"dolnośląskie", "kujawsko-pomorskie", "lubelskie", "lubuskie", "łódzkie", "małopolskie", "mazowieckie",
           "opolskie", "podkarpackie", "podlaskie", "pomorskie", "śląskie", "świętokrzyskie", "warmińsko-mazurskie",
           "wielkopolskie", "zachodniopomorskie"}
OUT: list[tuple[str, object]] = []


def get(url: str) -> requests.Response:
    time.sleep(2)
    r = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
    r.raise_for_status()
    return r


def xls_cells(body: bytes):
    import xlrd

    book = xlrd.open_workbook(file_contents=body, on_demand=True)
    for name in book.sheet_names():
        sh = book.sheet_by_name(name)
        for r in range(sh.nrows):
            for c in range(sh.ncols):
                v = sh.cell_value(r, c)
                if v in ("", None):
                    continue
                if isinstance(v, float):
                    v = str(int(v)) if v.is_integer() else repr(v)
                yield {"sheet_name": name, "row_number": r + 1, "column_number": c + 1, "value_text": str(v)}


def norm(t: str) -> str:
    return " ".join(t.replace("\xa0", " ").replace("–", "-").split())


def index(name: str, body: bytes) -> list[str]:
    cells = list(xls_cells(body)) if body[:2] != b"PK" else list(xlsx_cells.cells(body))
    sheets: dict[str, list[dict]] = {}
    for c in cells:
        sheets.setdefault(c["sheet_name"], []).append(c)
    lines = []
    for sheet, cs in sheets.items():
        rows = max(c["row_number"] for c in cs)
        cols = max(c["column_number"] for c in cs)
        title = " ".join(norm(c["value_text"]) for c in cs if c["row_number"] <= 3)[:90]
        labels = {re.sub(r"\s*-\s*", "-", norm(c["value_text"]).lower()) for c in cs}
        nreg = len(REGIONS & labels)
        pol = any(re.match(r"^(polska|poland)", lab.replace(" ", "")) for lab in labels)
        lines.append(f"{sheet}|{rows}x{cols}|V{nreg}{'P' if pol else ''}|{title}")
    OUT.append((f"{name}: {len(sheets)} sheets, {len(cells)} cells", None))
    return lines


def emit(title: str, lines: list[str]) -> None:
    chunk, part = [], 1
    for line in lines:
        if sum(len(x) + 3 for x in chunk) + len(line) > 3700:
            annotate("notice", f"{title} {part}", chunk)
            chunk, part = [], part + 1
        chunk.append(line)
    if chunk:
        annotate("notice", f"{title} {part}", chunk)


def main(argv) -> int:
    links = gus_publications._links(RESULTS)
    pages = [(h, t) for h, t in links if re.search(r"charakterystyka|raport|wynik|tablic|aneks", t + h, re.I)
             and "stat.gov.pl" in h][:40]
    files = [(h, t) for h, t in links if re.search(r"\.(xlsx?|zip)$", h, re.I)]
    part1 = None
    for h, t in pages:
        if re.search(r"charakterystyka-gospodarstw-rolnych", h, re.I) and not re.search(r"\.(xlsx?|zip|pdf)$", h):
            sub = gus_publications._links(h)
            time.sleep(2)
            files += [(x, y) for x, y in sub if re.search(r"\.(xlsx?|zip)$", x, re.I)]
    for h, t in files:
        if re.search(r"cz\._?1\.xlsx$|cz\.?_1", h, re.I):
            part1 = h
    annotate("notice", "psr probe links", {"pages": [(t[:50], h[-90:]) for h, t in pages[:20]],
                                           "files": [(t[:50], h) for h, t in dict.fromkeys(files)][:20],
                                           "part1": part1})
    lines = {}
    for name, url in (("part1", part1), ("part2", PART2), ("annex", ANNEX)):
        if not url:
            continue
        try:
            r = get(url)
            lines[name] = index(name, r.content)
            OUT.append((f"{name} bytes", len(r.content)))
        except Exception as exc:  # noqa: BLE001
            OUT.append((f"{name} error", str(exc)[:200]))
    annotate("notice", "psr probe summary", [f"{a}={b}" if b is not None else a for a, b in OUT])
    for name, ls in lines.items():
        emit(f"psr {name} sheets", ls)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
