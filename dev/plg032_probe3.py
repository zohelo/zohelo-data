"""PLG-032 probe 3 (read-only): what the correction workbooks hold, and table 4 in the oldest files."""

from __future__ import annotations

import re
import subprocess
import time
from urllib.parse import urljoin

import certifi
import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

HOST = "https://sw.gov.pl"
AIA = "http://certumovtlsg2r39ca.repository.certum.pl/certumovtlsg2r39ca.cer"
WANT = ["grudzień 2020 r. korekta tabl. 4", "grudzień 2020 r.", "kwiecień 2026 r. korekta tabl",
        "maj 2025 r. korekta tabl. 31,32", "wrzesień 2020r.", "grudzień 2021 r. korekta tabl. 3"]


def main() -> None:
    der = requests.get(AIA, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=60).content
    pem = subprocess.run(["openssl", "x509", "-inform", "DER", "-outform", "PEM"], input=der, capture_output=True,
                         check=True).stdout.decode("ascii")
    bundle = "/tmp/plg032_bundle.pem"
    with open(certifi.where(), encoding="ascii") as roots, open(bundle, "w", encoding="ascii") as out:
        out.write(roots.read() + "\n" + pem)
    s = requests.Session()
    s.headers["User-Agent"] = bulk_file.USER_AGENT
    s.verify = bundle
    page = s.get(HOST + "/strona/Statystyka", timeout=60).text
    links = {" ".join(re.sub(r"<[^>]+>", " ", t).split()): urljoin(HOST, h)
             for h, t in re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', page, re.S) if re.search(r"\.xlsx?$", h, re.I)}
    # the HTML around one correction link, to see whether the page says what was corrected
    i = page.find("korekta tabl. 4")
    annotate("notice", "html around correction", re.sub(r"\s+", " ", page[max(0, i - 600): i + 200]))
    for text in WANT:
        time.sleep(3)
        r = s.get(links[text], timeout=120)
        sheets: dict[str, list[str]] = {}
        for c in xlsx_cells.cells(r.content):
            sheets.setdefault(c["sheet_name"], []).append(
                f'{c["cell_ref"]}={" ".join(str(c["value_text"]).split())[:22]}|{c["number_format"] or ""}'[:40])
        titles = {n: next((v.split("=", 1)[1].split("|")[0] for v in vals if v.startswith(("A1=", "B1="))), "")[:12]
                  for n, v in sheets.items() for vals in [v]}
        t4 = next((n for n, t in titles.items() if re.match(r"TABL\.\s*4\b", t)), None)
        t1 = next((n for n, t in titles.items() if re.match(r"TABL\.\s*1\b", t)), None)
        annotate("notice", text, {"bytes": len(r.content), "last_modified": r.headers.get("Last-Modified"),
                                  "titles": list(titles.values()),
                                  "t1_dates": [v for v in sheets.get(t1, []) if re.match(r"[DE]4=", v)],
                                  "t4": [v for v in sheets.get(t4, []) if re.match(r"[A-J]([3-9]|10|11)=", v)][:60]})


if __name__ == "__main__":
    main()
