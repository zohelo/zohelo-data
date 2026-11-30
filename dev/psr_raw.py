"""Read-only probe 3 for #2922: raw rows of three annex voivodeship sheets (layout of the 2010 and 2020 rows).
In memory only; nothing written. Never merged."""

from __future__ import annotations

import re
import sys

import requests

from ingestion.common.report import annotate
from ingestion.to_bronze.mrpips_social_assistance import decode as xls_decode
from ingestion.to_landing.patterns import bulk_file

URL = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/4/1/1/"
       "aneks_tabelaryczny_psr_2020_raport_z_wynikow_em.xls")


def main(argv) -> int:
    r = requests.get(URL, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
    r.raise_for_status()
    t = xls_decode(r.content, {"entity": "a", "sha256": "a", "version_token": "v", "ingested_at": "20261130T000000Z"})
    rows: dict[tuple[str, int], list[str]] = {}
    for c in t.to_pylist():
        rows.setdefault((c["sheet_name"], c["row_number"]), []).append(
            f"{c['column_number']}:{re.sub(r'\\s+', ' ', c['value_text'])[:22]}")
    for sheet in ("Tabl_22_ZW", "Tabl_12_UG", "Tabl_4_LG", "Tabl_6_Srednia_UR"):
        lines = [f"{r}>" + "|".join(v) for (s, r), v in sorted(rows.items()) if s == sheet]
        text, part = [], 1
        for line in lines:
            if sum(len(x) + 3 for x in text) + len(line) > 3700:
                annotate("notice", f"{sheet} {part}", text)
                text, part = [], part + 1
            text.append(line[:300])
        annotate("notice", f"{sheet} {part}", text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
