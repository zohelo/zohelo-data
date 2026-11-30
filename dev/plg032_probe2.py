"""PLG-032 probe 2 (read-only): the pinned intermediate as text, every workbook link, and the layout of tables 1, 2
and 4 across the history of the monthly workbooks. Verification on (certifi + the AIA intermediate)."""

from __future__ import annotations

import os
import re
import subprocess
import time
from urllib.parse import unquote, urljoin

import certifi
import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

HOST = "https://sw.gov.pl"
AIA = "http://certumovtlsg2r39ca.repository.certum.pl/certumovtlsg2r39ca.cer"
PAUSE = 3.0
MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
          "październik", "listopad", "grudzień"]


def main() -> None:
    der = requests.get(AIA, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=60).content
    pem = subprocess.run(["openssl", "x509", "-inform", "DER", "-outform", "PEM"], input=der, capture_output=True,
                         check=True).stdout.decode("ascii")
    annotate("notice", "intermediate pem", pem)
    bundle = "/tmp/plg032_bundle.pem"
    with open(certifi.where(), encoding="ascii") as roots, open(bundle, "w", encoding="ascii") as out:
        out.write(roots.read() + "\n" + pem)
    session = requests.Session()
    session.headers["User-Agent"] = bulk_file.USER_AGENT
    session.verify = bundle

    def get(url: str) -> requests.Response:
        time.sleep(PAUSE)
        response = session.get(url, timeout=(30, 120))
        response.raise_for_status()
        return response

    page = get(HOST + "/strona/Statystyka").text
    hrefs = re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    links = []
    for href, text in hrefs:
        if re.search(r"\.(xlsx?)(\?|$)", href, re.I):
            links.append((urljoin(HOST, href), " ".join(re.sub(r"<[^>]+>", " ", text).split())))
    texts = [f"{t}|{unquote(u).rsplit('.', 1)[-1]}" for u, t in links]
    annotate("notice", "links 1", texts[:70])
    annotate("notice", "links 2", texts[70:])
    # the heading each link sits under (h2/h3/strong before it)
    heads = re.findall(r"<(h[1-6]|strong)[^>]*>(.*?)</\1>", page, re.S)
    annotate("notice", "headings", [" ".join(re.sub(r"<[^>]+>", " ", t).split())[:60] for _, t in heads][:60])

    def month_key(text: str):
        m = re.match(r"^(\w+) (\d{4})", text.lower())
        if m and m.group(1) in MONTHS and "korekta" not in text.lower():
            return int(m.group(2)) * 100 + MONTHS.index(m.group(1)) + 1
        return None

    monthly = sorted((month_key(t), u, t) for u, t in links if month_key(t))
    picks = [monthly[0], monthly[len(monthly) // 3], monthly[-1]]
    annotate("notice", "monthly", {"count": len(monthly), "first": monthly[0][2], "last": monthly[-1][2],
                                   "picks": [p[2] for p in picks]})

    for key, url, text in picks:
        body = get(url).content
        if body[:2] != b"PK":
            annotate("warning", f"not xlsx {text}", {"bytes": len(body), "head": body[:8].hex()})
            continue
        sheets: dict[str, list[str]] = {}
        for c in xlsx_cells.cells(body):
            sheets.setdefault(c["sheet_name"], []).append(f'{c["cell_ref"]}={" ".join(str(c["value_text"]).split())[:28]}')
        titles = {name: next((v.split("=", 1)[1] for v in vals if v.startswith(("A1=", "B1="))), "") for name, vals in
                  sheets.items()}
        wanted = {re.match(r"TABL\.\s*(\d+)", t).group(1): n for n, t in titles.items()
                  if re.match(r"TABL\.\s*[124]\b", t)}
        if key == picks[-1][0]:
            annotate("notice", f"titles {text}", {n: t[:24] for n, t in titles.items()})
            if "4" in wanted:
                annotate("notice", f"T4 {text}", "|".join(sheets[wanted["4"]])[:3800])
        annotate("notice", f"T1 T2 {text}", {"T1": "|".join(sheets.get(wanted.get("1", ""), []))[:1850],
                                             "T2": "|".join(sheets.get(wanted.get("2", ""), []))[:1850]})

if __name__ == "__main__":
    main()
