"""Read-only probe for alert #3482 (second pass): the bucket bq-public-datastore no longer exists (Dev 46597169770);
what does https://opendata.org/data-download offer now? No writes anywhere."""

from __future__ import annotations

import re
from urllib.parse import urljoin

import requests

from ingestion.common.report import annotate

UA = {"User-Agent": "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"}


def main() -> int:
    r = requests.get("https://opendata.org/data-download", headers=UA, timeout=60)
    text = r.text
    hrefs = sorted({urljoin(r.url, h) for h in re.findall(r'(?:href|src|action)=["\']([^"\']+)', text)})
    urls = sorted(set(re.findall(r'https?://[^"\'<>\s\\]+', text)))
    interesting = [u for u in sorted(set(hrefs) | set(urls)) if not re.search(r"\.(css|png|svg|jpg|woff2?|ico)(\?|$)", u)]
    annotate("notice", "data-download page", {"status": r.status_code, "bytes": len(text), "n": len(interesting)})
    for i in range(0, min(len(interesting), 90), 30):
        annotate("notice", f"data-download urls {i}", interesting[i : i + 30])
    words = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S))
    words = re.sub(r"\s+", " ", words).strip()
    annotate("notice", "data-download text", words[:3500])
    for probe in (
        "https://storage.googleapis.com/opendata-public-datastore/",
        "https://opendata.org/robots.txt",
    ):
        try:
            p = requests.get(probe, headers=UA, timeout=60)
            annotate("notice", f"probe {probe}", {"status": p.status_code, "body": p.text[:600]})
        except requests.RequestException as exc:
            annotate("notice", f"probe {probe}", {"error": type(exc).__name__})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
