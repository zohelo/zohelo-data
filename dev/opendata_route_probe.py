"""Read-only probe for alert #3482: does the public GCS bucket bq-public-datastore still serve OpenData.org?

No writes anywhere. Reads the newest opendata_org Landing receipt (R2, read-only) for the object name, then asks GCS
for the bucket, the listing (with and without prefix) and the object itself (HEAD), and opendata.org's pages for links.
"""

from __future__ import annotations

import json
import re

import requests

from ingestion.common.r2 import req, s3
from ingestion.common.report import annotate

UA = {"User-Agent": "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"}


def short(r: requests.Response) -> dict:
    return {"status": r.status_code, "type": r.headers.get("content-type", ""), "body": r.text[:300]}


def main() -> int:
    client = s3()
    bucket = req("STORAGE_LANDING_BUCKET_NAME")
    names = []
    for prefix in ("01_landing/opendata_org/", "05_archive/opendata_org/"):
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            names += [o["Key"] for o in page.get("Contents", []) if o["Key"].endswith(".receipt.json")]
    receipts = [json.loads(client.get_object(Bucket=bucket, Key=k)["Body"].read()) for k in names]
    receipts.sort(key=lambda r: r.get("ingested_at", ""))
    last = receipts[-1] if receipts else {}
    annotate(
        "notice",
        "opendata receipts",
        {"count": len(receipts), "last": {k: last.get(k) for k in ("source_object", "source_updated", "source_url")}},
    )
    out = {}
    out["bucket_meta"] = short(requests.get("https://storage.googleapis.com/storage/v1/b/bq-public-datastore", headers=UA, timeout=60))
    out["list_prefix"] = short(
        requests.get(
            "https://storage.googleapis.com/storage/v1/b/bq-public-datastore/o",
            params={"prefix": "opendata/", "maxResults": 5},
            headers=UA,
            timeout=60,
        )
    )
    out["list_root"] = short(
        requests.get("https://storage.googleapis.com/storage/v1/b/bq-public-datastore/o", params={"maxResults": 5}, headers=UA, timeout=60)
    )
    out["xml_list"] = short(requests.get("https://storage.googleapis.com/bq-public-datastore?prefix=opendata/&max-keys=5", headers=UA, timeout=60))
    if last.get("source_object"):
        r = requests.head("https://storage.googleapis.com/bq-public-datastore/" + last["source_object"], headers=UA, timeout=60)
        out["head_last_object"] = {"status": r.status_code, "len": r.headers.get("content-length")}
    annotate("notice", "opendata gcs", out)
    pages = {}
    for url in ("https://opendata.org/", "https://opendata.org/download", "https://brightquery.com/opendata"):
        try:
            r = requests.get(url, headers=UA, timeout=60)
            links = sorted(set(re.findall(r'https?://[^"\'<> ]*(?:storage|bucket|download|senzing|s3|gcs|zip)[^"\'<> ]*', r.text, re.I)))[:15]
            pages[url] = {"status": r.status_code, "final": r.url, "links": links}
        except requests.RequestException as exc:
            pages[url] = {"error": type(exc).__name__}
    annotate("notice", "opendata pages", pages)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
