"""Check that SOURCE_CEIDG_API_TOKEN is accepted by the CEIDG API v2 (owner, 30 Nov 2026).

Prints only HTTP status, top-level JSON keys and record counts: no record content (CEIDG covers natural persons).
Three requests at most, one at a time, 2 s apart.
"""
import json
import os
import time
import urllib.error
import urllib.request

UA = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
token = os.environ.get("SOURCE_CEIDG_API_TOKEN", "").strip()
print(f"::notice title=ceidg token::present={bool(token)} length={len(token)}")
if not token:
    raise SystemExit(2)

probes = [
    ("prod firmy pkd", "https://dane.biznes.gov.pl/api/ceidg/v2/firmy?pkd=6201Z&page=0"),
    ("prod firmy status", "https://dane.biznes.gov.pl/api/ceidg/v2/firmy?status=AKTYWNY&page=0"),
    ("test firmy pkd", "https://test-dane.biznes.gov.pl/api/ceidg/v2/firmy?pkd=6201Z&page=0"),
]
for name, url in probes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read()
    except Exception as e:  # network
        print(f"::warning title={name}::{type(e).__name__}: {str(e)[:150]}")
        time.sleep(2)
        continue
    info = {"status": status, "bytes": len(body)}
    try:
        doc = json.loads(body)
        if isinstance(doc, dict):
            info["keys"] = sorted(doc)[:12]
            for k in ("count", "total", "liczba"):
                if k in doc:
                    info[k] = doc[k]
            for k, v in doc.items():
                if isinstance(v, list):
                    info[f"len_{k}"] = len(v)
            if status >= 400:
                info["error"] = {k: str(doc[k])[:150] for k in doc if k.lower() in ("message", "error", "title", "detail", "status")}
    except ValueError:
        info["text"] = body[:120].decode("utf-8", "replace").replace("\n", " ")
    print(f"::notice title={name}::{json.dumps(info, ensure_ascii=False)}")
    time.sleep(2)
