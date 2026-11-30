"""Read-only probe for alert #2942: why the runner cannot reach sdi.eea.europa.eu, and which other official route
offers the GovReg inventory files. No writes; prints hosts, statuses, sizes and link counts only."""
import json
import re
import socket
import time

import requests

UA = {"User-Agent": "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"}
SERIES = "3b7fe76c-524a-439a-bfd2-a6e4046302a2"
notes = []


def note(text):
    notes.append(text)
    print(text, flush=True)


# 1. DNS and TCP per address family
for host in ("sdi.eea.europa.eu", "www.eea.europa.eu"):
    try:
        infos = sorted({(i[0].name, i[4][0]) for i in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)})
    except Exception as exc:  # noqa: BLE001
        note(f"{host} DNS {type(exc).__name__}")
        continue
    for fam, addr in infos:
        for port in (443, 80):
            t = time.time()
            s = socket.socket(socket.AF_INET6 if fam == "AF_INET6" else socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(10)
            try:
                s.connect((addr, port))
                res = "open"
            except Exception as exc:  # noqa: BLE001
                res = type(exc).__name__
            finally:
                s.close()
            note(f"{host} {fam} {addr}:{port} {res} {time.time()-t:.1f}s")


def get(url, **kw):
    t = time.time()
    try:
        r = requests.get(url, headers={**UA, **kw.pop("headers", {})}, timeout=(15, 60), **kw)
        print(f"GET {url} -> {r.status_code} {len(r.content)} B {time.time()-t:.1f}s", flush=True)
        return r
    except Exception as exc:  # noqa: BLE001
        note(f"GET {url} {type(exc).__name__} {time.time()-t:.1f}s")
        return None
    finally:
        time.sleep(2)


def hosts_of(text):
    links = re.findall(r"https?://[^\s\"'<>\\)]+", text)
    by_host = {}
    for link in links:
        h = link.split("/")[2]
        by_host.setdefault(h, []).append(link)
    return by_host


# 2. EEA Datahub page of the series and of the newest version: where do its download links point?
for url in (f"https://www.eea.europa.eu/en/datahub/datahubitem-view/{SERIES}",):
    r = get(url)
    if r is not None and r.ok:
        hs = hosts_of(r.text)
        note(f"datahub page hosts: {json.dumps({h: len(v) for h, v in hs.items()})[:900]}")
        for h, v in hs.items():
            if "sdi" in h or "datashare" in h or "download" in " ".join(v):
                note(f"datahub links {h}: {' '.join(sorted(set(v))[:4])[:600]}")

# 3. The EEA Datahub search backend (Elasticsearch, used by the Datahub pages)
r = get("https://www.eea.europa.eu/en/datahub/_es/globalsearch/_search",
        params={"q": "GovReg UNFCCC", "size": 3})
if r is not None and r.ok:
    note(f"datahub es: {r.text[:700]}")

# 4. data.europa.eu (official EU portal, harvests EEA records): distributions of the GovReg dataset
r = get("https://data.europa.eu/api/hub/search/search",
        params={"q": "GovReg National emissions reported to the UNFCCC", "filter": "dataset", "limit": 5})
if r is not None and r.ok:
    try:
        results = r.json()["result"]["results"]
        for d in results[:5]:
            title = (d.get("title") or {}).get("en", "")[:90]
            dists = d.get("distributions") or []
            urls = [u for x in dists for u in (x.get("access_url") or []) + (x.get("download_url") or [])]
            note(f"data.europa.eu {d.get('id')}: {title} | {len(dists)} dists | hosts "
                 f"{sorted({u.split('/')[2] for u in urls if '://' in u})} | {' '.join(urls[:3])[:300]}")
    except Exception as exc:  # noqa: BLE001
        note(f"data.europa.eu parse {type(exc).__name__}: {r.text[:300]}")

# 5. UNFCCC data interface (the original inventory submissions)
for url in ("https://di.unfccc.int/api/parties/annexOne", "https://di.unfccc.int/api/variables/annexOne"):
    r = get(url)
    if r is not None:
        note(f"unfccc {url.rsplit('/', 2)[-2]}: HTTP {r.status_code} {len(r.content)} B {r.text[:120]!r}")

# 6. sdi once more over HTTPS (the extractor's first call)
r = get(f"https://sdi.eea.europa.eu/catalogue/srv/api/records/{SERIES}/related?type=siblings",
        headers={"Accept": "application/json"})

print("::notice title=eea route probe::" + " || ".join(n.replace("\n", " ") for n in notes[:12])[:3500])
