"""PLG-032 probe (read-only): sw.gov.pl certificate chain, robots.txt, statistics pages and two monthly workbooks.

Verification is never switched off. The leaf certificate is read with openssl s_client (inspection only, no data
requested), its Authority Information Access "CA Issuers" address names the missing intermediate, which is fetched
from the CA's repository and verified against certifi's roots with openssl verify; every page request then verifies
the chain and host name against certifi + that one certificate. One request at a time, 3 s apart.
"""

from __future__ import annotations

import collections
import hashlib
import os
import re
import subprocess
import tempfile
import time
from urllib.parse import unquote, urljoin
import urllib.robotparser

import certifi
import requests

from ingestion.common import xlsx_cells
from ingestion.common.report import annotate
from ingestion.to_landing.patterns import bulk_file

HOST = "sw.gov.pl"
PAUSE = 3.0
OUT = os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output")


def sh(args: list[str], stdin: bytes | None = None) -> str:
    done = subprocess.run(args, input=stdin or b"", capture_output=True, timeout=60)
    return done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")


def chain(host: str) -> dict:
    text = sh(["openssl", "s_client", "-connect", f"{host}:443", "-servername", host, "-showcerts"])
    pems = re.findall(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", text, re.S)
    subjects = re.findall(r"^\s*\d+ s:(.*)$", text, re.M)
    issuers = re.findall(r"^\s*i:(.*)$", text, re.M)
    verify = re.findall(r"Verify return code: (.*)", text)
    leaf = pems[0] if pems else ""
    info = sh(["openssl", "x509", "-noout", "-text"], leaf.encode()) if leaf else ""
    aia = re.findall(r"CA Issuers - URI:(\S+)", info)
    dates = re.findall(r"Not (?:Before|After)\s*: (.*)", info)
    return {"host": host, "certs_sent": len(pems), "subjects": subjects, "issuers": issuers, "verify": verify,
            "aia": aia, "leaf_dates": dates, "leaf": leaf}


def intermediate(url: str) -> dict:
    body = requests.get(url, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=(30, 60)).content
    if b"BEGIN CERTIFICATE" in body:
        pem = body.decode("ascii")
    else:
        pem = sh(["openssl", "x509", "-inform", "DER", "-outform", "PEM"], body)
        pem = re.search(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", pem, re.S).group(0) + "\n"
    info = sh(["openssl", "x509", "-noout", "-subject", "-issuer", "-enddate", "-fingerprint", "-sha256"], pem.encode())
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as handle:
        handle.write(pem)
    ok = sh(["openssl", "verify", "-CAfile", certifi.where(), handle.name])
    return {"pem": pem, "info": info.strip().splitlines(), "verify_against_certifi": ok.strip()}


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    hosts = {}
    for host in (HOST, "www." + HOST):
        found = chain(host)
        hosts[host] = found
        annotate("notice", f"chain {host}", {k: v for k, v in found.items() if k != "leaf"})
    aia = hosts[HOST]["aia"]
    if not aia:
        annotate("error", "no AIA", "leaf names no CA Issuers address; stop")
        return
    inter = intermediate(aia[0])
    annotate("notice", "intermediate", {"url": aia[0], **{k: v for k, v in inter.items() if k != "pem"}})
    with open(os.path.join(OUT, "intermediate.pem"), "w", encoding="ascii") as handle:
        handle.write(inter["pem"])
    bundle = os.path.join(OUT, "bundle.pem")
    with open(certifi.where(), encoding="ascii") as roots, open(bundle, "w", encoding="ascii") as out:
        out.write(roots.read() + "\n" + inter["pem"])
    leaf_check = sh(["openssl", "verify", "-CAfile", bundle, "-verify_hostname", HOST],
                    hosts[HOST]["leaf"].encode())
    annotate("notice", "leaf verify with bundle", leaf_check.strip()[-300:])

    session = requests.Session()
    session.headers["User-Agent"] = bulk_file.USER_AGENT
    session.verify = bundle

    def get(url: str) -> requests.Response:
        time.sleep(PAUSE)
        return session.get(url, timeout=(30, 120))

    robots = get(f"https://{HOST}/robots.txt")
    annotate("notice", "robots.txt", {"status": robots.status_code, "text": robots.text[:3000]})
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(robots.text.splitlines() if robots.status_code == 200 else [])

    links: dict[str, str] = {}
    pages = {}
    for path in ("/strona/Statystyka", "/strona/statystyka-miesieczna", "/strona/statystyka-roczna"):
        url = f"https://{HOST}{path}"
        allowed = parser.can_fetch(bulk_file.USER_AGENT, url)
        if not allowed:
            pages[path] = "robots disallow"
            continue
        page = get(url)
        hrefs = re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', page.text, re.S)
        files = [(urljoin(url, h), re.sub(r"<[^>]+>|\s+", " ", t).strip()) for h, t in hrefs
                 if re.search(r"\.(xlsx?|csv|zip|ods)(\?|$)", h, re.I)]
        pdfs = [h for h, _ in hrefs if re.search(r"\.pdf(\?|$)", h, re.I)]
        pages[path] = {"status": page.status_code, "bytes": len(page.content), "files": len(files), "pdfs": len(pdfs),
                       "pager": sorted(set(re.findall(r'href="([^"]*page=\d+[^"]*)"', page.text)))[:10]}
        with open(os.path.join(OUT, path.strip("/").replace("/", "_") + ".html"), "w", encoding="utf-8") as h:
            h.write(page.text)
        for href, text in files:
            links.setdefault(href, text)
    annotate("notice", "pages", pages)
    items = list(links.items())
    folders = collections.Counter(re.sub(r"/[^/]+$", "", u.split(HOST, 1)[-1])[:40] for u, _ in items)
    annotate("notice", "file links", {"count": len(items), "first": [[unquote(u.rsplit('/', 1)[-1]), t] for u, t in items[:12]],
                                      "last": [[unquote(u.rsplit('/', 1)[-1]), t] for u, t in items[-6:]],
                                      "folders": folders.most_common(12),
                                      "robots_blocked": sum(not parser.can_fetch(bulk_file.USER_AGENT, u) for u, _ in items)})
    with open(os.path.join(OUT, "links.tsv"), "w", encoding="utf-8") as handle:
        for url, text in items:
            handle.write(f"{url}\t{text}\n")

    picks = []
    if items:
        picks = [items[0], items[len(items) // 2], items[-1]]
    for url, text in picks:
        if not parser.can_fetch(bulk_file.USER_AGENT, url):
            annotate("warning", "robots blocks file", url)
            continue
        response = get(url)
        body = response.content
        summary: dict = {"url": unquote(url.split(HOST, 1)[-1]), "text": text, "status": response.status_code,
                         "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()[:16],
                         "type": response.headers.get("Content-Type"), "last_modified": response.headers.get("Last-Modified")}
        if body[:2] == b"PK":
            sheets: dict[str, dict] = {}
            for cell in xlsx_cells.cells(body):
                s = sheets.setdefault(cell["sheet_name"], {"cells": 0, "max_row": 0, "max_col": 0, "head": []})
                s["cells"] += 1
                s["max_row"] = max(s["max_row"], cell["row_number"])
                s["max_col"] = max(s["max_col"], cell["column_number"])
                if len(s["head"]) < 40 and cell["row_number"] <= 12:
                    s["head"].append(f'{cell["cell_ref"]}={str(cell["value_text"])[:40]}')
            summary["sheets"] = {k: {**v, "head": v["head"][:25]} for k, v in list(sheets.items())[:6]}
            summary["sheet_names"] = list(sheets)
            with open(os.path.join(OUT, f"sample_{len(os.listdir(OUT))}.xlsx"), "wb") as h:
                h.write(body)
        annotate("notice", "sample file", summary)


if __name__ == "__main__":
    main()
