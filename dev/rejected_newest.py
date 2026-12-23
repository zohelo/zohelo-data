"""Read-only check, temporary: did the latest-only prune drop data when a newest file was rejected?"""
from __future__ import annotations

from collections import Counter
import importlib
import json


from ingestion.common.latest import keep_digests
from ingestion.common.r2 import landing_objects, req, s3
from ingestion.common.report import annotate


def main() -> int:
    from ingestion.common import bulk_bronze
    from ingestion.to_landing.patterns import bulk_file

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    cases = {
        "release_calendars": None,
        "rpwdl": ["group_diagnostic_practice_active_2026", "group_diagnostic_practice_inactive_2026"],
    }
    for source, entities in cases.items():
        module = importlib.import_module(f"ingestion.to_bronze.{source}.load")
        meta = landing_objects(client, bucket, source)
        if entities is None:
            entities = sorted({p["entity"] for d in keep_digests(meta) for p in meta[d].get("snapshot_paths", [])})
        out = Counter()
        lost = []
        for entity in entities:
            held = bulk_file.landed(client, bucket, bulk_file.prefix(source, entity, "01_landing"))
            if not held:
                out["no_receipts"] += 1
                continue
            counts = []
            for receipt in held:
                body = bulk_bronze.read_raw(client, bucket, source, receipt)
                try:
                    if source == "release_calendars":
                        counts.append(len(module.decode(body, receipt)))
                    else:
                        counts.append(sum(len(module.decoder(t)(body, receipt)) for t in module.TABLES))
                except Exception as exc:  # report the file, go on
                    counts.append(f"{type(exc).__name__}: {exc}"[:80])
            out["entities"] += 1
            if counts[-1] == 0:
                out["newest_empty"] += 1
                if any(isinstance(c, int) and c > 0 for c in counts[:-1]):
                    lost.append([entity, counts[-6:]])
        annotate("notice", f"older copies: {source}", {**out, "had_rows_before": len(lost), "sample": lost[:12]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
