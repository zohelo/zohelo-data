"""Read-only probe (1 Dec 2026, sources lane): layouts of the three Centrum e-Zdrowia registers on dane.gov.pl
(PLS-041 pharmacies, dataset 1925; PLS-042 medicinal products, dataset 397; PLS-043 pharmaceutical wholesalers,
dataset 2134). GET only, one request at a time, 3 s apart; nothing is written anywhere. Column samples are shown only
for columns whose name does not suggest a natural person; at most ten notices.
"""

import csv
import io
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict

UA = "zohelo-data/1.0 (+https://zohelo.com; data@zohelo.com)"
API = "https://api.dane.gov.pl/1.4/datasets/{d}/resources?per_page=100&page=1&sort=id"
DATASETS = {1925: "pharmacies", 397: "products", 2134: "wholesalers"}
PERSON = re.compile(r"imi|nazwisk|osob|kierown|wlascic|właścic|farmaceut|person|owner|manager|pesel|telefon|phone|mail|fax", re.I)
LIMIT = 3800
NOTICES = 0
LAST = [0.0]


def emit(title, data):
    global NOTICES
    NOTICES += 1
    if NOTICES > 10:
        print(title, json.dumps(data, default=str, ensure_ascii=False)[:4000])
        return
    msg = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    b = msg.encode("utf-8")
    if len(b) > LIMIT:
        msg = b[: LIMIT - 4].decode("utf-8", "ignore") + "…"
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}", flush=True)


def get(url, timeout=300):
    wait = 3.0 - (time.time() - LAST[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                LAST[0] = time.time()
                return body, dict(r.headers), r.geturl()
        except Exception as exc:  # noqa: BLE001
            LAST[0] = time.time()
            print("retry", url, exc, flush=True)
            if attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))


def listing(d):
    out, url = [], API.format(d=d)
    while url:
        body, _, _ = get(url, 120)
        j = json.loads(body)
        for it in j.get("data", []):
            a = it.get("attributes") or {}
            out.append({
                "id": it.get("id"), "t": " ".join((a.get("title") or "").split())[:60], "f": a.get("format"),
                "dd": str(a.get("data_date") or "")[:10], "mod": str(a.get("modified") or "")[:16],
                "size": a.get("file_size"), "url": a.get("file_url") or a.get("link"),
            })
        url = (j.get("links") or {}).get("next")
    return out


def decode(b):
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return b.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1"), "latin-1"


def csv_profile(b):
    text, enc = decode(b)
    first = text.split("\n", 1)[0]
    delim = max([";", ",", "\t", "|"], key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    head, data = rows[0], rows[1:]
    widths = Counter(len(r) for r in data)
    cols = []
    for i, h in enumerate(head):
        vals = [r[i].strip() for r in data if len(r) > i]
        ne = [v for v in vals if v]
        c = Counter(ne)
        entry = {"c": h[:40], "ne": len(ne), "nd": len(c), "ml": max((len(v) for v in ne), default=0)}
        if not PERSON.search(h):
            if len(c) <= 25:
                entry["v"] = {k[:28]: n for k, n in c.most_common(12)}
            else:
                entry["s"] = [v[:28] for v, _ in c.most_common(2)] + [ne[len(ne) // 2][:28]]
        cols.append(entry)
    return {"enc": enc, "delim": delim, "rows": len(data), "widths": dict(widths.most_common(4)), "cols": cols}


def xml_profile(b, max_paths=70):
    paths, samples, attrs = OrderedDict(), {}, {}
    stack = []
    for ev, el in ET.iterparse(io.BytesIO(b), events=("start", "end")):
        tag = el.tag.split("}")[-1]
        if ev == "start":
            stack.append(tag)
            p = "/".join(stack[-4:])
            if p not in paths and len(paths) >= max_paths:
                continue
            paths[p] = paths.get(p, 0) + 1
            if el.attrib and p not in attrs:
                attrs[p] = {k.split("}")[-1]: ("…" if PERSON.search(k) else str(v)[:24]) for k, v in list(el.attrib.items())[:12]}
        else:
            p = "/".join(stack[-4:])
            if p in paths and p not in samples and (el.text or "").strip() and not PERSON.search(tag):
                samples[p] = el.text.strip()[:24]
            stack.pop()
            el.clear()
    return {"paths": [[p, n, samples.get(p, "")] for p, n in paths.items()], "attrs": attrs}


def main():
    lists = {}
    for d in DATASETS:
        lists[d] = listing(d)
    emit("cez registers: resource lists", {DATASETS[d]: [{k: v for k, v in r.items() if k != "url"} | {"u": (r["url"] or "")[-70:]} for r in rs] for d, rs in lists.items()})
    for d, name in DATASETS.items():
        rs = [r for r in lists[d] if r["url"]]
        csvs = sorted([r for r in rs if (r["f"] or "").lower() == "csv"], key=lambda r: (r["dd"], r["mod"]))
        xmls = sorted([r for r in rs if (r["f"] or "").lower() == "xml"], key=lambda r: (r["dd"], r["mod"]))
        if csvs:
            r = csvs[-1]
            b, h, final = get(r["url"])
            prof = csv_profile(b)
            emit(f"cez {name}: csv {r['id']}", {"bytes": len(b), "lm": h.get("Last-Modified"), "ct": h.get("Content-Type"), "final": final[-80:], **prof})
        if xmls and name != "products":
            r = xmls[-1]
            b, h, final = get(r["url"])
            emit(f"cez {name}: xml {r['id']}", {"bytes": len(b), "lm": h.get("Last-Modified"), "final": final[-80:], **xml_profile(b)})
        elif xmls:
            r = xmls[-1]
            b, h, final = get(r["url"])
            emit(f"cez {name}: xml {r['id']}", {"bytes": len(b), "lm": h.get("Last-Modified"), "final": final[-80:], **xml_profile(b, 90)})


if __name__ == "__main__":
    main()
