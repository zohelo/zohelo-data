"""Read-only runner reachability for routes found in the owner's browser (30 Nov 2026). One request at a time, 3 s apart;
prints status and size only."""
import time, requests
UA = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
URLS = [
    ("gdos robots", "https://sdi.gdos.gov.pl/robots.txt"),
    ("gdos wfs caps", "https://sdi.gdos.gov.pl/wfs?SERVICE=WFS&REQUEST=GetCapabilities"),
    ("gdos wfs http", "http://sdi.gdos.gov.pl/wfs?SERVICE=WFS&REQUEST=GetCapabilities"),
    ("dane.gov api cez", "https://api.dane.gov.pl/1.4/datasets/3010/resources?per_page=1"),
    ("utk robots", "https://dane.utk.gov.pl/robots.txt"),
    ("sw robots", "https://sw.gov.pl/robots.txt"),
    ("warsaw portal", "https://dane.um.warszawa.pl/robots.txt"),
    ("unido robots", "https://stat.unido.org/robots.txt"),
]
for name, u in URLS:
    try:
        r = requests.get(u, headers={"User-Agent": UA}, timeout=60)
        print(f"::notice title={name}::{r.status_code} {len(r.content)} B {r.headers.get('content-type','')[:40]} {r.content[:80]!r}")
    except Exception as e:
        print(f"::warning title={name}::{type(e).__name__}: {str(e)[:160]}")
    time.sleep(3)
