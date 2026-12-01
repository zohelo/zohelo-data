"""Read-only probe (sources lane, 1 Dec 2026): Centrum e-Zdrowia frozen archives on api.dane.gov.pl for
PLS-038 (COVID-19: datasets 2477 infections/deaths by powiat and day, 2476 gmina vaccination coverage) and
PLS-039 (dataset 3413, outpatient ARI consultation rates by age group and week).

GET only, one request at a time, 2 s apart; nothing is written anywhere. Aggregate files only (the record-level
files of 2538 and 2582 are not downloaded). At most ten compact notices.
"""

import csv
import io
import json
import time
import urllib.request
import zipfile
from collections import Counter

UA = "zohelo-data/1.0 (+https://zohelo.com)"
API = "https://api.dane.gov.pl/1.4/"
LIMIT = 3900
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


def listing(ds):
    rows, url = [], f"{API}datasets/{ds}/resources?per_page=100&page=1"
    while url:
        _, _, body = get(url)
        j = json.loads(body)
        for r in j.get("data", []):
            a = r.get("attributes", {})
            rows.append({"id": str(r.get("id")), "t": " ".join((a.get("title") or "").split()),
                         "f": a.get("format"), "s": a.get("file_size"), "d": str(a.get("data_date") or "")[:10],
                         "u": a.get("file_url")})
        url = (j.get("links") or {}).get("next")
    return rows


def decode(raw):
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def isnum(v):
    v = v.strip().replace(",", ".")
    try:
        float(v)
        return True
    except ValueError:
        return False


def prof(raw, full_cols=True):
    text, enc = decode(raw)
    lines = text.splitlines()
    first = lines[0] if lines else ""
    delim = ";" if first.count(";") > first.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    header, data = (rows[0] if rows else []), rows[1:]
    out = {"enc": enc, "dl": delim, "n": len(data), "w": dict(Counter(len(r) for r in data)), "h": header,
           "r1": data[:2], "rl": data[-1:]}
    if full_cols:
        cols = {}
        for i, name in enumerate(header):
            vals = [r[i] for r in data if len(r) > i]
            c = Counter(vals)
            nn = Counter(v for v in vals if not isnum(v))
            e = {"k": len(c), "mn": min(vals) if vals else None, "mx": max(vals) if vals else None}
            if len(c) <= 25:
                e["v"] = sorted(c)
            elif nn:
                e["nn"] = nn.most_common(4)
            cols[name[:30]] = e
        out["c"] = cols
    return out, header, data


def main():
    lists = {}
    for ds in (2477, 2476, 2538, 3413):
        lists[ds] = listing(ds)
    # listing: full for 2477, 2538, 3413; 2476 summarised
    l2476 = sorted(lists[2476], key=lambda r: r["d"])
    emit("list", {
        "2477": [[r["id"], r["t"][:90], r["f"], r["s"], r["d"], (r["u"] or "")[-60:]] for r in lists[2477]],
        "2538": [[r["id"], r["t"][:60], r["f"], r["s"], r["d"]] for r in lists[2538]],
        "3413": [[r["id"], r["t"][:90], r["f"], r["s"], r["d"], (r["u"] or "")[-50:]] for r in lists[3413]],
        "2476": {"n": len(l2476), "fmt": dict(Counter(r["f"] for r in l2476)),
                 "titles": dict(Counter(r["t"][:70] for r in l2476).most_common(3)),
                 "first": [[r["id"], r["t"][:90], r["d"], (r["u"] or "")[-50:]] for r in l2476[:2]],
                 "last": [[r["id"], r["t"][:90], r["d"], (r["u"] or "")[-50:]] for r in l2476[-3:]],
                 "dup_dates": [d for d, k in Counter(r["d"] for r in l2476).items() if k > 1][:5]},
    })
    # dataset 2477: every file (csv or zip)
    for r in lists[2477]:
        if not r["u"]:
            continue
        st, h, raw = get(r["u"])
        tag = f"2477/{r['id']}"
        if raw[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(raw))
            names = [i.filename for i in z.infolist() if not i.is_dir()]
            heads, encs, rows_total, samples, widths = Counter(), Counter(), 0, {}, Counter()
            dates = []
            for nm in names:
                b = z.read(nm)
                text, enc = decode(b)
                encs[enc] += 1
                lines = text.splitlines()
                hl = lines[0] if lines else ""
                heads[hl[:400]] += 1
                rows_total += max(len(lines) - 1, 0)
                if hl[:400] not in samples:
                    samples[hl[:400]] = [nm, lines[1:3]]
                dates.append(nm)
            emit(tag, {"zip": len(raw), "lm": h.get("Last-Modified"), "members": len(names),
                       "names": names[:3] + names[-3:], "encs": dict(encs), "lines": rows_total,
                       "headers": [[k, v, samples[k]] for k, v in heads.most_common(6)],
                       "nheaders": len(heads)})
        else:
            p, header, data = prof(raw)
            p.update({"bytes": len(raw), "lm": h.get("Last-Modified")})
            emit(tag, p)
    # dataset 2476: newest file
    newest = l2476[-1]
    st, h, raw = get(newest["u"])
    p, header, data = prof(raw)
    p.update({"id": newest["id"], "bytes": len(raw), "lm": h.get("Last-Modified")})
    emit("2476/newest", p)
    # dataset 3413: csv files
    for r in lists[3413]:
        if not r["u"] or not str(r["u"]).lower().endswith(".csv"):
            continue
        st, h, raw = get(r["u"])
        p, header, data = prof(raw)
        p.update({"id": r["id"], "bytes": len(raw), "lm": h.get("Last-Modified")})
        emit(f"3413/{r['id']}", p)


if __name__ == "__main__":
    main()
