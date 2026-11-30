"""Read-only probe of the Senate vote XML on dane.gov.pl (#3241, owner route of 30 Nov; test branch only).

1. api.dane.gov.pl: dataset 4648 and its resources (title, format, link, modified, file size) - public metadata.
2. The term XI and term X XML files the publisher registered there: one GET each, the platform's user agent, no
   retry; a 403/429/bot page is reported and nothing else is tried. Prints status, headers, size and the XML's
   element paths with counts and attribute names only (no values). Writes nothing.
"""

from __future__ import annotations

from collections import Counter
import io
import json
import time
import xml.etree.ElementTree as ET

import requests

from ingestion.common.report import annotate
from ingestion.to_landing.patterns.bulk_file import USER_AGENT

S = requests.Session()
S.headers.update({"User-Agent": USER_AGENT})


def get(url: str) -> requests.Response | None:
    time.sleep(3)
    try:
        return S.get(url, timeout=(20, 120))
    except requests.RequestException as exc:
        annotate("warning", "senat xml probe error", {"url": url, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        return None


def shape(body: bytes) -> dict:
    paths, attrs, depth_max = Counter(), {}, 0
    stack: list[str] = []
    for event, el in ET.iterparse(io.BytesIO(body), events=("start", "end")):
        tag = el.tag.split("}")[-1]
        if event == "start":
            stack.append(tag)
            p = "/".join(stack)
            paths[p] += 1
            depth_max = max(depth_max, len(stack))
            attrs.setdefault(p, set()).update(el.attrib)
        else:
            text = (el.text or "").strip()
            if text and not len(el):
                attrs.setdefault("/".join(stack), set()).add("#text")
            stack.pop()
            el.clear()
    return {"paths": dict(paths.most_common(60)), "attributes": {k: sorted(v) for k, v in attrs.items() if v}, "depth": depth_max}


def main() -> int:
    out: dict = {}
    r = get("https://api.dane.gov.pl/1.4/datasets/4648/resources?per_page=50")
    resources = []
    if r is not None and r.status_code == 200:
        for item in r.json().get("data", []):
            a = item.get("attributes") or {}
            resources.append({"id": item.get("id"), **{k: a.get(k) for k in ("title", "format", "link", "download_url",
                              "modified", "data_date", "file_size", "openness_score")}})  # fmt: skip
    out["resources"] = resources
    annotate("notice", "senat xml probe: dane.gov.pl resources", {"status": getattr(r, "status_code", None), "resources": resources})
    r = get("https://api.dane.gov.pl/1.4/datasets/4648")
    if r is not None and r.status_code == 200:
        a = (r.json().get("data") or {}).get("attributes") or {}
        annotate("notice", "senat xml probe: dataset 4648", {k: a.get(k) for k in ("title", "modified", "update_frequency",
                 "license_name", "license_condition_source", "license_condition_modification", "license_chosen")})  # fmt: skip
    for res in resources:
        title = str(res.get("title") or "") + str(res.get("link") or "")
        if not any(t in title for t in ("kadencja_11.", "kadencja_10.")):
            continue
        url = res.get("link") or res.get("download_url")
        if not url:
            continue
        resp = get(url)
        info = {"url": url, "status": getattr(resp, "status_code", None)}
        if resp is not None:
            info.update({"bytes": len(resp.content), "type": resp.headers.get("Content-Type"), "server": resp.headers.get("Server"),
                         "cf_ray": bool(resp.headers.get("CF-RAY")), "last_modified": resp.headers.get("Last-Modified"),
                         "etag": resp.headers.get("ETag"), "final_url": resp.url, "starts": resp.content[:40].decode("utf-8", "replace")})  # fmt: skip
            if resp.status_code == 200 and resp.content.lstrip().startswith(b"<?xml"):
                try:
                    info["xml"] = shape(resp.content)
                except ET.ParseError as exc:
                    info["xml_error"] = str(exc)[:200]
            elif resp.status_code in (401, 403, 429) or b"Just a moment" in resp.content[:3000]:
                info["stopped"] = "bot page or refusal: recorded, nothing else tried"
                annotate("warning", "senat xml probe: refused", info)
                break
        print("FILE", json.dumps(info, ensure_ascii=False, default=str), flush=True)
        annotate("notice", f"senat xml probe: {url.rsplit('/', 1)[-1]}", info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
