"""Read-only probe for #2922: every cell of part 1 (charakterystyka_cz1), xz-compressed and base64-encoded, in chunks
of 3,600 characters, 10 chunks per run (part = the run's index). One request to stat.gov.pl; nothing is written.
Never merged."""

from __future__ import annotations

import base64
import hashlib
import lzma
import sys

import requests

from ingestion.common import gus_publications
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

URL = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/6/1/1/"
       "powszechny_spis_rolny_2020_-_charakterystyka_gospodarstw_rolnych_w_2020_r._tablice_-_cz._1.xlsx")


def run(part: int) -> int:
    r = requests.get(URL, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
    r.raise_for_status()
    t = gus_publications.decode(r.content, {"entity": "charakterystyka_cz1", "sha256": "x", "version_token": "v",
                                            "ingested_at": "20261130T000000Z"})
    lines = []
    for c in t.to_pylist():
        text = c["value_text"].replace("\t", " ").replace("\n", "\\n").replace("\r", "")
        lines.append(f"{c['sheet_name']}\t{c['row_number']}\t{c['column_number']}\t{text}")
    raw = "\n".join(lines).encode()
    blob = base64.b64encode(lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)).decode()
    chunks = [blob[i:i + 3600] for i in range(0, len(blob), 3600)]
    annotate("notice", f"dump{part} meta", {"cells": len(lines), "raw": len(raw), "b64": len(blob),
                                             "chunks": len(chunks), "sha": hashlib.sha256(raw).hexdigest()[:16],
                                             "file_sha": hashlib.sha256(r.content).hexdigest()})
    for i in range(part * 9, min(len(chunks), part * 9 + 9)):
        annotate("notice", f"chunk {i:03d}", chunks[i])
    return 0


if __name__ == "__main__":
    raise SystemExit(run(int(sys.argv[1]) if len(sys.argv) > 1 else 0))
