"""CEIDG API v3 shape probe (#3049). Prints statuses, counts, key NAMES and a few non-personal enum values only.

No record content is printed (CEIDG covers natural persons): only status, wojewodztwo, powiat and gmina values of
the address and the record's key names. One request at a time, 4 s apart (published limit: 50 / 180 s).
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
BASE = "https://dane.biznes.gov.pl/api/ceidg/v3/"
token = os.environ.get("SOURCE_CEIDG_API_TOKEN", "").strip()
if not token:
    raise SystemExit("no token")
lines: list[str] = []


def get(path: str, timeout: int = 120):
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": UA})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        out = e.code, e.read(), dict(e.headers)
    except Exception as e:
        out = 0, f"{type(e).__name__}: {e}".encode()[:200], {}
    time.sleep(4)
    return (*out, round(time.monotonic() - started, 1))


def keys(obj, prefix=""):
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            out += [prefix + k] + keys(v, prefix + k + ".")
        return out
    if isinstance(obj, list) and obj:
        return keys(obj[0], prefix + "[]")
    return []


SAFE = ("status", "wojewodztwo", "powiat", "gmina", "kraj", "terc", "simc")


def safe_values(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                out.update(safe_values(v, prefix + k + "."))
            elif any(s == k.lower() for s in SAFE) or k.lower().startswith("pkd") or k.lower().startswith("data"):
                out[prefix + k] = v if not k.lower().startswith("data") else str(v)[:10]
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            out.update(safe_values(v, prefix + f"[{i}]."))
    return out


def report(name, path, show_keys=False):
    status, body, headers, secs = get(path)
    info = {"q": path, "http": status, "s": secs}
    try:
        doc = json.loads(body)
    except ValueError:
        info["text"] = body[:160].decode("utf-8", "replace")
        doc = None
    if isinstance(doc, dict):
        info["top"] = sorted(doc)[:10]
        if "count" in doc:
            info["count"] = doc["count"]
        if status >= 400:
            info["err"] = json.dumps(doc, ensure_ascii=False)[:300]
        firms = doc.get("firmy") or doc.get("firma")
        if isinstance(firms, list) and firms:
            info["n"] = len(firms)
            info["safe"] = safe_values(firms[0])
            if show_keys:
                info["keys"] = keys(firms[0])
        for k in ("links", "properties"):
            if k in doc:
                info[k] = json.dumps(doc[k], ensure_ascii=False)[:400]
    line = f"{name}: {json.dumps(info, ensure_ascii=False)}"
    print(line, flush=True)
    lines.append(line)
    return doc


q = urllib.parse.urlencode
report("all", "firmy?" + q({"page": 0, "limit": 1}), show_keys=True)
for st in ("AKTYWNY", "WYKRESLONY", "ZAWIESZONY", "OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI", "WYLACZNIE_W_FORMIE_SPOLKI", "XYZ"):
    report(f"status {st}", "firmy?" + q({"status": st, "page": 0, "limit": 1}))
for w in ("mazowieckie", "MAZOWIECKIE", "14", "dolnośląskie", "dolnoslaskie", "nieistniejace"):
    report(f"woj {w}", "firmy?" + q({"wojewodztwo": w, "status": "AKTYWNY", "page": 0, "limit": 1}))
for p in ("62", "62.01.Z", "6201Z", "J"):
    report(f"pkd {p}", "firmy?" + q({"pkd": p, "status": "AKTYWNY", "page": 0, "limit": 1}))
report("dates", "firmy?" + q({"dataod": "2026-10-01", "datado": "2026-10-31", "page": 0, "limit": 1}))
report("powiat", "firmy?" + q({"wojewodztwo": "mazowieckie", "powiat": "Warszawa", "status": "AKTYWNY", "page": 0, "limit": 1}))
report("two statuses", "firmy?" + q([("status", "AKTYWNY"), ("status", "ZAWIESZONY"), ("page", 0), ("limit", 1)]))
for spec in ("v3/api-docs", "openapi.json", "swagger.json", "api-docs"):
    status, body, headers, secs = get(spec)
    info = {"http": status, "ct": headers.get("Content-Type"), "bytes": len(body)}
    try:
        doc = json.loads(body)
        if isinstance(doc, dict) and "paths" in doc:
            info["paths"] = list(doc["paths"])[:20]
            for path, ops in doc["paths"].items():
                if path.rstrip("/").endswith("firmy"):
                    for op in ops.values():
                        info["firmy_params"] = [
                            {k: p.get(k) for k in ("name", "in", "required")} | {"schema": json.dumps(p.get("schema"))[:160]}
                            for p in op.get("parameters", [])
                        ]
            os.makedirs(os.environ.get("DEV_OUTPUT_DIR", "/tmp"), exist_ok=True)
            with open(os.path.join(os.environ.get("DEV_OUTPUT_DIR", "/tmp"), "ceidg_spec.json"), "wb") as f:
                f.write(body)
    except ValueError:
        pass
    line = f"spec {spec}: {json.dumps(info, ensure_ascii=False)[:3000]}"
    print(line, flush=True)
    lines.append(line)
    if "paths" in info:
        break
print("::notice title=ceidg probe::" + " | ".join(l[:200] for l in lines[:12]).replace("\n", " "))
