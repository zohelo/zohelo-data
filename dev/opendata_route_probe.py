"""Read-only probe for alert #3482 (third pass): opendata.org/data-download answers 404 and the GCS bucket is gone
(Dev 46597169770, 46597454607). Look at opendata.org/data/ and Hugging Face for the current download. No writes."""

from __future__ import annotations

import re
from urllib.parse import urljoin

import requests

from ingestion.common.report import annotate

UA = {"User-Agent": "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"}
SKIP = re.compile(r"\.(css|png|svg|jpg|woff2?|ico|js)(\?|$)|fonts\.|_next/")


def links(url: str) -> tuple[int, list[str], str]:
    r = requests.get(url, headers=UA, timeout=60)
    found = {urljoin(r.url, h) for h in re.findall(r'(?:href|src)=["\']([^"\']+)', r.text)}
    found |= set(re.findall(r'https?://[^"\'<>\s\\]+', r.text))
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", r.text, flags=re.S))
    keep = [u for u in sorted(found) if not SKIP.search(u)]
    hits = [m.group(0) for m in re.finditer(r".{0,160}(download|bucket|s3://|gs://|parquet|senzing|hugging).{0,160}", re.sub(r"\s+", " ", text), re.I)]
    return r.status_code, keep, " | ".join(hits)[:2500]


def main() -> int:
    for url in ("https://opendata.org/data/", "https://opendata.org/membership/"):
        try:
            status, keep, hits = links(url)
            annotate("notice", f"page {url}", {"status": status, "links": keep[:40], "mentions": hits})
        except requests.RequestException as exc:
            annotate("notice", f"page {url}", {"error": type(exc).__name__})
    for api in (
        "https://huggingface.co/api/datasets?search=opendata&limit=20",
        "https://huggingface.co/api/datasets?author=brightquery&limit=20",
        "https://huggingface.co/api/datasets?author=opendata-org&limit=20",
        "https://huggingface.co/api/datasets?search=senzing&limit=20",
    ):
        try:
            r = requests.get(api, headers=UA, timeout=60)
            body = r.json() if r.ok else r.text[:300]
            ids = [{"id": d.get("id"), "modified": d.get("lastModified")} for d in body] if isinstance(body, list) else body
            annotate("notice", f"hf {api.split('?')[1]}", {"status": r.status_code, "datasets": ids})
        except (requests.RequestException, ValueError) as exc:
            annotate("notice", f"hf {api}", {"error": type(exc).__name__})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
