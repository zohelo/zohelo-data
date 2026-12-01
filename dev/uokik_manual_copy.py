"""One-off owner-approved copy (1 Dec 2026, owner "Yes" at 09:49 local): put the owner's UOKiK export into the
D43 manual-drop folder so the first `landing: extract` of uokik_decisions finds it.

Copies, inside the private Landing bucket only:
  01_landing/uokik_decisions/snapshot/data/uokik.json  ->  01_landing/uokik_decisions/manual/2026-11-30/uokik.json
The source object is left in place. Nothing is published or deleted. Prints key names and sizes only, never content.
"""
import sys

from ingestion.common.r2 import req, s3

SRC = "01_landing/uokik_decisions/snapshot/data/uokik.json"
DST = "01_landing/uokik_decisions/manual/2026-11-30/uokik.json"


def main() -> int:
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    try:
        src = client.head_object(Bucket=bucket, Key=SRC)
    except client.exceptions.ClientError as err:
        print(f"::error::source missing: {SRC} ({err.response['Error'].get('Code')})")
        return 1
    try:
        dst = client.head_object(Bucket=bucket, Key=DST)
        print(f"::notice::destination already exists ({dst['ContentLength']} bytes); nothing copied")
        return 0
    except client.exceptions.ClientError:
        pass
    client.copy_object(Bucket=bucket, Key=DST, CopySource={"Bucket": bucket, "Key": SRC})
    dst = client.head_object(Bucket=bucket, Key=DST)
    same = dst["ContentLength"] == src["ContentLength"] and dst.get("ETag") == src.get("ETag")
    print(f"::notice::copied {SRC} -> {DST}: {src['ContentLength']} -> {dst['ContentLength']} bytes, etag match {same}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
