"""One-off owner-approved deletion (1 Dec 2026, owner "Remove this duplicated data" at 22:31 local).

Deletes the Drive-era copy of the UOKiK export that sits outside the snapshot layout:
  01_landing/uokik_decisions/snapshot/data/uokik.json
Only if its exact bytes are already kept in the content-addressed Archive copy
05_archive/uokik_decisions/raw/<sha256>.bin|.zst (its source-sha256 and source-size metadata match). Otherwise nothing is deleted.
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
    arch, archive_key = None, None
    for ext in (".bin", ".zst"):
        key = f"05_archive/uokik_decisions/raw/{sha}{ext}"
        try:
            arch, archive_key = client.head_object(Bucket=bucket, Key=key), key
            break
        except client.exceptions.ClientError:
            continue
    if arch is None:
        print(f"::error::no Archive copy for SHA-256 {sha} (.bin or .zst); legacy object kept ({size} bytes)")
        return 1
    meta = arch.get("Metadata") or {}
    if meta.get("source-sha256") != sha or meta.get("source-size") != str(size):
        print(f"::error::Archive copy metadata does not match ({archive_key}); legacy object kept")
        return 1
    client.delete_object(Bucket=bucket, Key=LEGACY)
    try:
        client.head_object(Bucket=bucket, Key=LEGACY)
        print("::error::legacy object still present after delete")
        return 1
    except client.exceptions.ClientError:
        pass
    print(f"::notice::deleted {LEGACY} ({size} bytes); identical bytes kept at {archive_key} (source-sha256 and source-size match)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
