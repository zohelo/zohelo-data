"""Read-only probe (sources lane, 1 Dec 2026): is the dane.gov.pl resource listing of dataset 2476 stable across
pages and runs, and does a sort parameter make it so? GET only, one request at a time, 2 s apart. Aggregate
listing attributes only."""

import json
import time
import urllib.request

UA = "zohelo-data/1.0 (+https://zohelo.com)"
LAST = [0.0]


def get(url):
    wait = 2.0 - (time.time() - LAST[0])
    if wait > 0:
        time.sleep(wait)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    finally:
        LAST[0] = time.time()


def listing(extra):
    out, url = [], f"https://api.dane.gov.pl/1.4/datasets/2476/resources?per_page=100&page=1{extra}"
    meta = None
    while url:
        j = get(url)
        meta = j.get("meta", {}).get("count")
        for r in j.get("data", []):
            a = r.get("attributes", {})
            out.append((str(r.get("id")), str(a.get("data_date"))[:10], (a.get("file_url") or "")[-45:]))
        url = (j.get("links") or {}).get("next")
    return meta, out


def main():
    res = {}
    for tag, extra in (("plain1", ""), ("plain2", ""), ("sort_id", "&sort=id"), ("sort_dd", "&sort=-data_date")):
        try:
            count, rows = listing(extra)
        except Exception as exc:  # noqa: BLE001
            res[tag] = str(exc)[:200]
            continue
        ids = [r[0] for r in rows]
        top = sorted(set(rows), key=lambda r: r[1])[-3:]
        res[tag] = {"count": count, "listed": len(rows), "distinct": len(set(ids)),
                    "r37492": sorted({r for r in rows if r[0] == "37492"}), "newest3": top,
                    "first": rows[:2]}
    msg = json.dumps(res, ensure_ascii=False, separators=(",", ":"))[:3900]
    print("::notice title=listing::" + msg.replace("%", "%25").replace("\n", "%0A"))


if __name__ == "__main__":
    main()
