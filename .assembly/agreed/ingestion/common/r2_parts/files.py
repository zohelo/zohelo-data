"""The files in the storage: objects, receipts and throttling.

Moved here from ingestion/common/r2.py by OPER-025.
Holds, unchanged: SHA_RE, CONTENT_ADDRESSED_RE, SNAPSHOT, MANUAL, RESUMES, KEPT_OLD_FOLDERS, req, THROTTLE_STATUSES,
THROTTLE_CODES, THROTTLE_ATTEMPTS, THROTTLE_BASE_SECONDS, THROTTLE_CAP_SECONDS, THROTTLE_BUDGET_SECONDS,
throttle_code, Throttle, THROTTLE, create_only_landing, storage_client, s3, head_sha256, RECEIPT_SUFFIX, _receipts,
_receipts_lock, RECEIPT_READS, read_receipt, remember_receipt, get_with_backoff, _get_with_backoff, landing_objects,
latest_snapshot, COMPRESSED_FORMATS, archive_key, archived, raw_chunks.
"""
