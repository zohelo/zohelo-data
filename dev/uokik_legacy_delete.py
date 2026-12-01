"""One-off owner-approved deletion (1 Dec 2026, owner "Remove this duplicated data" at 22:31 local).

Deletes the Drive-era copy of the UOKiK export that sits outside the snapshot layout:
  01_landing/uokik_decisions/snapshot/data/uokik.json
Only if its exact bytes are already kept in the content-addressed Archive copy
05_archive/uokik_decisions/raw/<sha256> (same SHA-256 and same size). Otherwise nothing is deleted.
Prints key names, sizes and the match result only, never content.
"""
import hashlib
import sys

from ingestion.common.r2 import req, s3

LEGACY = "01_landing/uokik_decisions/snapshot/data/uokik.json"


def main() -> int:
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    try:
        head = client.head_object(Bucket=bucket, Key=LEGACY)
    except client.exceptions.ClientError as err:
        print(f"::notice::legacy object not present ({err.response['Error'].get('Code')}); nothing to delete")
        return 0
    size = head["ContentLength"]
    digest = hashlib.sha256()
    body = client.get_object(Bucket=bucket, Key=LEGACY)["Body"]
    for chunk in iter(lambda: body.read(1 << 20), b""):
        digest.update(chunk)
    sha = digest.hexdigest()
    archive_key = f"05_archive/uokik_decisions/raw/{sha}"
    try:
        arch = client.head_object(Bucket=bucket, Key=archive_key)
    except client.exceptions.ClientError:
        print(f"::error::no Archive copy with the same SHA-256 ({archive_key}); legacy object kept ({size} bytes)")
        return 1
    if arch["ContentLength"] != size:
        print(f"::error::Archive copy size differs ({arch['ContentLength']} vs {size}); legacy object kept")
        return 1
    client.delete_object(Bucket=bucket, Key=LEGACY)
    try:
        client.head_object(Bucket=bucket, Key=LEGACY)
        print("::error::legacy object still present after delete")
        return 1
    except client.exceptions.ClientError:
        pass
    print(f"::notice::deleted {LEGACY} ({size} bytes); identical bytes kept at {archive_key} ({arch['ContentLength']} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
