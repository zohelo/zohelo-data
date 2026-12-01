"""Read-only probe (sources lane, 1 Dec 2026): PLS-040, Centrum e-Zdrowia MZ-06 / MZ-11 statements on api.dane.gov.pl.

GET only, one request at a time, 2 s apart; nothing is written anywhere. Prints every file's layout to the job log
(aggregate statistical tables, no personal data) and a few compact notices. Also lists which landing sources hold a
`manual/` drop folder (read-only list calls).
"""

import csv
import io
import json
import re
import time
import urllib.request
from collections import Counter

from ingestion.common import xlsx_cells

UA = "zohelo-data/1.0 (+https://zohelo.com)"
API = "https://api.dane.gov.pl/1.4/"
LAST = [0.0]
NOTICES = [0]


def emit(title, data):
    if NOTICES[0] >= 10:
        return
    NOTICES[0] += 1
    msg = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    b = msg.encode()
    if len(b) > 3900:
        msg = b[:3896].decode("utf-8", "ignore") + "…"
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}", flush=True)


def get(url, timeout=300):
    wait = 2.0 - (time.time() - LAST[0])
    if wait > 0:
        time.sleep(wait)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    finally:
        LAST[0] = time.time()


def getj(url):
    return json.loads(get(url)[2])


def listing(ds):
    rows, url = [], f"{API}datasets/{ds}/resources?per_page=100&page=1&sort=id"
    while url:
        j = getj(url)
        for r in j.get("data", []):
            a = r.get("attributes", {})
            rows.append({"id": str(r.get("id")), "t": " ".join((a.get("title") or "").split()),
                         "f": a.get("format"), "s": a.get("file_size"), "d": str(a.get("data_date") or "")[:10],
                         "u": a.get("file_url"), "dl": a.get("download_url"), "c": str(a.get("created") or "")[:19],
                         "m": str(a.get("modified") or "")[:19]})
        url = (j.get("links") or {}).get("next")
    return rows


def decode(raw):
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def p(*a):
    print(*a, flush=True)


def csv_layout(raw):
    text, enc = decode(raw)
    lines = text.splitlines()
    first = "\n".join(lines[:5])
    delim = max([";", ",", "\t"], key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    p(f"  csv enc={enc} delim={delim!r} lines={len(lines)} rows={len(rows)} widths={dict(Counter(len(r) for r in rows))}")
    for i, r in enumerate(rows[:14]):
        p(f"  r{i}: {r}")
    p("  ...")
    for r in rows[-4:]:
        p(f"  rl: {r}")
    tokens = Counter()
    for r in rows[1:]:
        for v in r[1:]:
            s = v.strip()
            if not re.fullmatch(r"-?[0-9 ]+([.,][0-9]+)?", s):
                tokens[s[:20]] += 1
    p(f"  non-numeric tokens (cols 2+): {tokens.most_common(25)}")
    return rows


def xlsx_layout(raw):
    cells = list(xlsx_cells.cells(raw))
    sheets = Counter(c["sheet_name"] for c in cells)
    p(f"  xlsx sheets={dict(sheets)} keys={sorted(cells[0].keys()) if cells else None}")
    for sheet in sheets:
        cs = [c for c in cells if c["sheet_name"] == sheet]
        rows = {}
        for c in cs:
            rows.setdefault(c["row_number"], []).append((c["cell_ref"], c["value_text"], c.get("number_format")))
        rn = sorted(rows)
        p(f"  sheet {sheet!r}: rows {rn[0]}..{rn[-1]} ({len(rn)} non-empty), max col {max(c['column_number'] for c in cs)}")
        for r in rn[:14]:
            p(f"   r{r}: {[(col, val) for col, val, _ in rows[r]]}")
        p("   ...")
        for r in rn[-4:]:
            p(f"   r{r}: {[(col, val) for col, val, _ in rows[r]]}")
        fmts = Counter(f for r in rn for _, _, f in rows[r])
        p(f"   formats: {fmts.most_common(6)}")
        tokens = Counter()
        for r in rn:
            for col, val, _ in rows[r][1:]:
                s = str(val).strip()
                if not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?(E-?[0-9]+)?", s):
                    tokens[s[:20]] += 1
        p(f"   non-numeric tokens (cols 2+): {tokens.most_common(25)}")


def manual_drops():
    try:
        from ingestion.common.r2 import req, s3
        client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
        tops, token = [], None
        while True:
            kw = {"Bucket": bucket, "Prefix": "01_landing/", "Delimiter": "/"}
            if token:
                kw["ContinuationToken"] = token
            r = client.list_objects_v2(**kw)
            tops += [x["Prefix"] for x in r.get("CommonPrefixes", [])]
            if not r.get("IsTruncated"):
                break
            token = r["NextContinuationToken"]
        found = {}
        for t in tops:
            r = client.list_objects_v2(Bucket=bucket, Prefix=t + "manual/", MaxKeys=20)
            keys = [o["Key"][len(t):] + f" ({o['Size']})" for o in r.get("Contents", [])]
            if keys:
                found[t] = keys
        return {"sources": len(tops), "with_manual": found}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}


def main():
    # institution 51 datasets with the MZ-06/MZ-11 title
    inst, url = [], f"{API}institutions/51/datasets?per_page=100&page=1"
    while url:
        j = getj(url)
        for d in j.get("data", []):
            a = d.get("attributes", {})
            inst.append((str(d.get("id")), " ".join((a.get("title") or "").split()), str(a.get("modified") or "")[:10],
                         a.get("license_name") or a.get("license_chosen")))
        url = (j.get("links") or {}).get("next")
    match = [d for d in inst if "uczniami" in d[1].lower() or "opieki zdrowotnej" in d[1].lower()]
    p("INSTITUTION 51:", len(inst))
    for d in inst:
        p("  ", d)
    summary = {"inst51": len(inst), "match": match}
    lists = {}
    for ds, *_ in match:
        lists[ds] = listing(ds)
        summary[ds] = [[r["id"], r["t"][:70], r["f"], r["s"], r["d"]] for r in lists[ds]]
    emit("datasets", summary)
    layouts = Counter()
    for ds, rows in lists.items():
        for r in rows:
            p(f"\n=== {ds}/{r['id']} | {r['t']} | {r['f']} | {r['s']} | data_date {r['d']} | created {r['c']} | modified {r['m']}")
            p(f"  file_url {r['u']}")
            if not r["u"]:
                continue
            st, h, raw = get(r["u"])
            p(f"  http {st} bytes {len(raw)} lm {h.get('Last-Modified')} ct {h.get('Content-Type')}")
            try:
                if raw[:2] == b"PK":
                    xlsx_layout(raw)
                    layouts["xlsx"] += 1
                else:
                    rows_ = csv_layout(raw)
                    layouts["csv"] += 1
            except Exception as exc:  # noqa: BLE001
                p(f"  ERROR {type(exc).__name__}: {exc}")
    emit("files", dict(layouts))
    emit("manual drops", manual_drops())


if __name__ == "__main__":
    main()
