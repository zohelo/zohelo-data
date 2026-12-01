"""Read-only: list every 01_landing/<source>/manual/ drop folder (list calls only, nothing written)."""

import json

from ingestion.common.r2 import req, s3


def main():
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
        r = client.list_objects_v2(Bucket=bucket, Prefix=t + "manual/", MaxKeys=50)
        keys = [o["Key"][len(t):] + f" ({o['Size']})" for o in r.get("Contents", [])]
        if keys:
            found[t] = keys
    out = {"sources": len(tops), "with_manual": found}
    print(json.dumps(out, indent=1))
    print("::notice title=manual drops::" + json.dumps(out, separators=(",", ":"))[:3900])


if __name__ == "__main__":
    main()
