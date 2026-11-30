"""Read-only probe for alert #2942: can the runner reach sdi.eea.europa.eu now? No writes."""
import time
import requests

UA = {"User-Agent": "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)",
      "Accept": "application/json"}
URLS = [
    "https://sdi.eea.europa.eu/catalogue/srv/api/records/3b7fe76c-524a-439a-bfd2-a6e4046302a2/related?type=siblings",
    "https://sdi.eea.europa.eu/data/",
    "https://www.eea.europa.eu/en/datahub",
    "https://discodata.eea.europa.eu/",
]
for url in URLS:
    t = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=(20, 60))
        print(f"::notice title=probe::{url} HTTP {r.status_code} {len(r.content)} bytes {time.time()-t:.1f}s")
    except Exception as exc:  # noqa: BLE001 - probe reports any failure
        print(f"::warning title=probe::{url} {type(exc).__name__} after {time.time()-t:.1f}s")
    time.sleep(3)
