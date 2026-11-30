"""Read-only probe for #2922 (gus_psr2020 part 1 TABL. 2 to 12): the layout of the characteristics matrices.
One request to stat.gov.pl, decoded in memory by the Bronze decoder; nothing is written. Never merged.

args: a regex on the sheet name (default: every sheet of tables 2 to 12)."""

from __future__ import annotations

import re
import sys
import unicodedata

import requests

from ingestion.common import gus_publications
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

URL = ("https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/6479/6/1/1/"
       "powszechny_spis_rolny_2020_-_charakterystyka_gospodarstw_rolnych_w_2020_r._tablice_-_cz._1.xlsx")


def a(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", (t or "").replace("ł", "l").replace("Ł", "L")).strip()
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = t.replace("…", "").rstrip(". ")
    return t if len(t) <= n else t[: n - 1] + "~"


def isnum(t: str) -> bool:
    return bool(re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?", (t or "").strip()))


def main(argv) -> int:
    mode = argv[0] if argv else "dedupe"
    pattern = argv[1] if len(argv) > 1 else r"^Tabl\. ?([2-9]|1[0-2])\b"
    r = requests.get(URL, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=120)
    r.raise_for_status()
    t = gus_publications.decode(r.content, {"entity": "charakterystyka_cz1", "sha256": "x", "version_token": "v",
                                            "ingested_at": "20261130T000000Z"})
    sheets: dict[str, dict[int, dict[int, str]]] = {}
    for c in t.to_pylist():
        if re.search(pattern, c["sheet_name"].strip()):
            sheets.setdefault(c["sheet_name"], {}).setdefault(c["row_number"], {})[c["column_number"]] = c["value_text"]
    items = []
    for sheet, rows in sorted(sheets.items(), key=lambda kv: int(re.search(r"\d+", kv[0]).group()) * 2
                              + ("dok" in kv[0])):
        out, seen, body = [], set(), False
        for rn in sorted(rows):
            cells = rows[rn]
            nums = [c for c, v in cells.items() if isnum(v)]
            if not body and nums and min(cells) == 1 and len(nums) >= 2:
                body = True
            if not body:
                out.append(f"{rn}>" + "|".join(f"{c}:{a(v, 22)}" for c, v in sorted(cells.items())))
                continue
            label = a(cells.get(1, ""), 30)
            if mode == "full":
                rest = "|".join(f"{c}:{a(v, 14)}" for c, v in sorted(cells.items()) if c != 1 and not isnum(v))
                out.append(f"{rn}{'=' if nums else '#'}{label}" + (f"/{len(nums)}" if nums else "")
                           + (f"[{rest}]" if rest else ""))
                continue
            if mode == "head":
                if not nums:
                    out.append(f"{rn}#{a(cells.get(1, ''), 24)}")
                continue
            if nums:
                key = (label, True)
                if key in seen:
                    continue
                seen.add(key)
                first = cells[min(nums)]
                out.append(f"{rn}:{label}={first}/{len(nums)}" + ("" if min(nums) == 2 else f"@{min(nums)}"))
            else:
                extra = "|".join(f"{c}:{a(v, 12)}" for c, v in sorted(cells.items()) if c != 1)
                out.append(f"{rn}#{label}" + (f"[{extra}]" if extra else ""))
        items.append(f"{a(sheet, 14)} rows={len(rows)} :: " + " ; ".join(out))
    chunk, part = [], 0
    for item in items:
        while item:
            piece, item = item[:3500], item[3500:]
            if sum(len(x) + 3 for x in chunk) + len(piece) > 3600 and chunk:
                if part < 10:
                    annotate("notice", f"psr matrix {part + 1}", chunk)
                part, chunk = part + 1, []
            chunk.append(piece)
    if chunk and part < 10:
        annotate("notice", f"psr matrix {part + 1}", chunk)
        part += 1
    print(f"annotations needed: {part}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
