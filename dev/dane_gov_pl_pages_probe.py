"""Dev probe (read-only, no R2): page sizes of the data.europa.eu scroll for the dane-gov-pl catalogue (runs
46919073356, 46923738755, 46924260662 stopped with "more than 100 pages"). One scroll with includes=id (small), then
one first page with the extractor's own includes. Same pause as the extractor. Writes nothing. Deleted before merge.

python -m dev.dane_gov_pl_pages_probe
"""

from __future__ import annotations

import json
import os
import time

from ingestion.to_landing.dane_gov_pl import extract as x


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def main() -> None:
    client = x.Client()
    first = {"filter": "dataset", "facets": x.FACETS, "limit": x.PAGE_SIZE, "scroll": "true", "includes": "id"}
    result = client.call("/search", first)
    count = result.get("count")
    sizes, ids, served, ids_changed = [], set(), 0, 0
    last_scroll = None
    for _ in range(160):
        n = len(result["results"])
        sizes.append(n)
        for raw in result["results"]:
            served += 1
            ids.add(raw.get("id"))
        sid = result.get("scrollId")
        if sid != last_scroll and last_scroll is not None:
            ids_changed += 1
        last_scroll = sid
        if not n or not sid:
            break
        result = client.call("/scroll", {"scrollId": sid}, waits=())
    note("scroll includes=id", {"count": count, "pages": len(sizes), "sizes_first": sizes[:5],
                                "sizes_last": sizes[-5:], "distinct": len(ids), "served": served,
                                "scroll_id_changed": ids_changed, "mb": round(client.bytes / 1e6, 1)})
    before = client.bytes
    full = dict(first, includes=x.INCLUDES)
    r2 = client.call("/search", full)
    note("first page full includes", {"results": len(r2["results"]), "count": r2.get("count"),
                                      "mb": round((client.bytes - before) / 1e6, 1),
                                      "limit_asked": x.PAGE_SIZE})
    for limit in (100, 500):
        before = client.bytes
        r3 = client.call("/search", dict(first, limit=limit))
        nxt = client.call("/scroll", {"scrollId": r3.get("scrollId")}, waits=()) if r3.get("scrollId") else None
        note(f"limit {limit}", {"first": len(r3["results"]), "second": len(nxt["results"]) if nxt else None})
        time.sleep(1)


if __name__ == "__main__":
    main()
