"""Dev probe (read-only, no R2): which data.europa.eu request pattern still reads the whole dane-gov-pl catalogue.
Probe 47746707374 found the scroll repeating: 160 pages served, 2,000 distinct ids, the scrollId never changed.
About 40 small requests, a second apart. Writes nothing. Deleted before merge.

python -m dev.dane_gov_pl_route_probe
"""

from __future__ import annotations

import json
import os

from ingestion.to_landing.dane_gov_pl import extract as x


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def scroll(client, base: dict, pages: int) -> dict:
    out = {"pages": [], "ids": set(), "scroll_ids": set()}
    try:
        r = client.call("/search", dict(base, scroll="true"))
        for _ in range(pages):
            ids = [i.get("id") for i in r["results"]]
            new = len(set(ids) - out["ids"])
            out["ids"] |= set(ids)
            out["pages"].append([len(ids), new])
            sid = r.get("scrollId")
            out["scroll_ids"].add((sid or "")[:24])
            if not ids or not sid:
                break
            r = client.call("/scroll", {"scrollId": sid}, waits=())
        return {"pages": out["pages"], "distinct": len(out["ids"]), "scroll_ids": len(out["scroll_ids"])}
    except Exception as exc:
        return {"error": repr(exc)[:300]}


def paging(client, base: dict, pages: list[int], limit: int) -> dict:
    seen, rows = set(), []
    try:
        for page in pages:
            r = client.call("/search", dict(base, limit=limit, page=page))
            ids = [i.get("id") for i in r["results"]]
            rows.append([page, len(ids), len(set(ids) - seen)])
            seen |= set(ids)
        return {"pages": rows, "distinct": len(seen)}
    except Exception as exc:
        return {"error": repr(exc)[:300], "pages": rows}


def main() -> None:
    client = x.Client()
    base = {"filter": "dataset", "facets": x.FACETS, "includes": "id"}
    note("scroll limit 1000 id", scroll(client, dict(base, limit=1000), 4))
    note("scroll limit 100 id", scroll(client, dict(base, limit=100), 4))
    note("scroll limit 1000 full includes", scroll(client, dict(base, limit=1000, includes=x.INCLUDES), 3))
    noinc = {"filter": "dataset", "facets": x.FACETS, "limit": 50}
    note("scroll limit 50 no includes", scroll(client, noinc, 3))
    for sort in ("id+asc", "id asc", "modified+desc"):
        note(f"paging sort {sort}", paging(client, dict(base, sort=sort), [0, 1, 2, 9, 10], 1000))
    note("paging no sort", paging(client, base, [0, 1, 2], 1000))
    for hvd in ("true", "false"):
        try:
            r = client.call("/search", {"filter": "dataset", "limit": 1, "includes": "id",
                                        "facets": json.dumps({"catalog": [x.CATALOGUE], "is_hvd": [hvd]})})
            note(f"count is_hvd {hvd}", {"count": r.get("count")})
        except Exception as exc:
            note(f"count is_hvd {hvd}", repr(exc)[:300], "warning")
    note("totals", {"requests": client.requests, "mb": round(client.bytes / 1e6, 1)})


if __name__ == "__main__":
    main()
