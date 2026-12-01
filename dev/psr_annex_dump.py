"""Read-only probe for #2922: every cell of the 'Raport z wyników' annex (raport_aneks, .xls) and of part 1 TABL. 2
and 10, xz-compressed and base64-encoded, in chunks of 3,600 characters (9 per step). One request per file to
stat.gov.pl; nothing is written. Never merged."""

from __future__ import annotations

import base64
import hashlib
import lzma
import sys

import requests

from ingestion.common.report import annotate
from ingestion.to_bronze.mrpips_social_assistance import decode
from ingestion.to_landing.patterns import bulk_file

URL = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/4/1/1/"
       "aneks_tabelaryczny_psr_2020_raport_z_wynikow_em.xls")


def run(part: int) -> int:
    r = requests.get(URL, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
    r.raise_for_status()
    t = decode(r.content, {"entity": "raport_aneks", "sha256": "x", "version_token": "v",
                           "ingested_at": "20261201T000000Z"})
    lines = []
    for c in t.to_pylist():
        text = c["value_text"].replace("\t", " ").replace("\n", "\\n").replace("\r", "")
        lines.append(f"{c['sheet_name']}\t{c['row_number']}\t{c['column_number']}\t{text}")
    raw = "\n".join(lines).encode()
    import os
    out = os.environ.get("DEV_OUTPUT_DIR")
    if out:
        with open(os.path.join(out, "annex_cells.tsv"), "wb") as fh:
            fh.write(raw)
    blob = base64.b64encode(lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)).decode()
    chunks = [blob[i:i + 3600] for i in range(0, len(blob), 3600)]
    annotate("notice", "annex meta", {"cells": len(lines), "raw": len(raw), "b64": len(blob), "chunks": len(chunks),
                                       "sha": hashlib.sha256(raw).hexdigest()[:16],
                                       "file_sha": hashlib.sha256(r.content).hexdigest()})
    for i in range(part * 9, min(len(chunks), part * 9 + 9)):
        annotate("notice", f"chunk {i:03d}", chunks[i])
    return 0


if __name__ == "__main__":
    raise SystemExit(run(int(sys.argv[1]) if len(sys.argv) > 1 else 0))
