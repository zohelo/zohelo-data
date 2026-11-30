"""Read-only probe (sources lane, 30 Nov 2026): Centrum e-Zdrowia datasets on api.dane.gov.pl for
PLS-036 (vaccinations in pharmacies, datasets 2592, 3010, 3021) and PLS-037 (pharmacist prescriptions, 3248).

GET only, one request at a time, 2 s apart; nothing is written anywhere. Aggregate statistical files only
(counts by powiat, voivodeship, ATC code, day): no record describes a natural person. Details go to the job
log; at most ten notices.
"""

import csv
import io
import json
import time
import urllib.request
from collections import Counter

UA = "zohelo-data/1.0 (+https://zohelo.com)"
API = "https://api.dane.gov.pl/1.4/"
DATASETS = [2592, 3010, 3021, 3248]
LIMIT = 3800
LAST = [0.0]
NOTICES = [0]


def emit(title, data):
    if NOTICES[0] >= 10:
        return
    NOTICES[0] += 1
    msg = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    b = msg.encode()
    if len(b) > LIMIT:
        msg = b[: LIMIT - 4].decode("utf-8", "ignore") + "…"
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}", flush=True)


def get(url, timeout=180):
    wait = 2.0 - (time.time() - LAST[0])
    if wait > 0:
        time.sleep(wait)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    finally:
        LAST[0] = time.time()


def listing():
    out = {}
    for ds in DATASETS:
        st, _, body = get(f"{API}datasets/{ds}/resources?per_page=100")
        rows = []
        for r in json.loads(body).get("data", []):
            a = r.get("attributes", {})
            rows.append({
                "id": r.get("id"), "title": a.get("title"), "format": a.get("format"), "size": a.get("file_size"),
                "data_date": a.get("data_date"), "created": a.get("created"), "modified": a.get("modified"),
                "file_url": a.get("file_url"), "download_url": a.get("download_url"), "link": a.get("link"),
            })
        print("=== LIST", ds, json.dumps(rows, ensure_ascii=False), flush=True)
        if rows:
            print("=== KEYS", ds, sorted(json.loads(body)["data"][0].get("attributes", {}).keys()), flush=True)
        out[ds] = rows
    return out


def decode(raw):
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def profile(tag, url, sample=6, full=False):
    st, h, raw = get(url)
    text, enc = decode(raw)
    first = text[:400]
    delim = ";" if first.count(";") > first.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    header, data = rows[0], rows[1:]
    widths = Counter(len(r) for r in data)
    cols = {}
    for i, name in enumerate(header):
        vals = [r[i] for r in data if len(r) > i]
        c = Counter(vals)
        nonnum = Counter(v for v in vals if v.strip().replace(",", "").replace(".", "").replace("-", "").isdigit() is False)
        cols[name] = {
            "distinct": len(c), "empty": c.get("", 0),
            "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "top": c.most_common(8) if len(c) <= 40 else c.most_common(3),
            "nonnum": nonnum.most_common(6),
        }
    info = {"tag": tag, "status": st, "bytes": len(raw), "enc": enc, "delim": delim, "lm": h.get("Last-Modified"),
            "ctype": h.get("Content-Type"), "rows": len(data), "widths": dict(widths), "header": header}
    print("=== FILE", tag, json.dumps(info, ensure_ascii=False), flush=True)
    print("=== RAWHEAD", tag, repr(raw[:300]), flush=True)
    for r in (data if full else data[:sample]):
        print("   ROW", tag, r, flush=True)
    if not full:
        for r in data[-3:]:
            print("   LAST", tag, r, flush=True)
    print("=== COLS", tag, json.dumps(cols, ensure_ascii=False), flush=True)
    return info, cols, header, data


def main():
    lists = listing()
    emit("listing", {ds: len(v) for ds, v in lists.items()})
    by_id = {str(r["id"]): r for v in lists.values() for r in v}

    def url(rid):
        r = by_id.get(str(rid))
        return (r or {}).get("file_url") or (r or {}).get("link") or f"https://api.dane.gov.pl/resources/{rid}/file"

    summary = {}
    # newest COVID-19 cumulative file and two older ones around the size drop of March 2023
    for tag, rid in (("covid_new", 2956701), ("covid_2023_02", 45580), ("covid_2023_03", 45884)):
        info, cols, header, data = profile(tag, url(rid))
        summary[tag] = {"rows": info["rows"], "bytes": info["bytes"], "header": header,
                        "ranges": {k: [v["min"], v["max"]] for k, v in cols.items()}}
        if tag == "covid_new":
            # totals per non-numeric column for later spot checks (aggregate counts)
            pass
    emit("covid", summary)
    s2 = {}
    for tag, rid, full in (("flu_new", 48344, False), ("facility", 46308, True), ("rx_woj_new", 2730025, False),
                           ("rx_atc", 49063, False), ("rx_woj_2024_08", 60618, False)):
        info, cols, header, data = profile(tag, url(rid), full=full)
        s2[tag] = {"rows": info["rows"], "bytes": info["bytes"], "enc": info["enc"], "header": header,
                   "ranges": {k: [v["min"], v["max"], v["distinct"], v["empty"]] for k, v in cols.items()}}
    emit("flu rx", s2)


if __name__ == "__main__":
    main()
