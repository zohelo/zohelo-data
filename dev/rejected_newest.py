"""Read-only check, temporary: did the latest-only prune drop data when a newest file was rejected?"""
from __future__ import annotations

from collections import Counter
import importlib
import json


from ingestion.common.latest import keep_digests
from ingestion.common.r2 import catalog, landing_objects, req, s3
from ingestion.common.report import annotate


def main() -> int:
    from ingestion.common import bulk_bronze
    from ingestion.to_landing.patterns import bulk_file

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    cases = {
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
                        per = {}
                        for t in module.TABLES:
                            try:
                                per[t] = len(module.decoder(t)(body, receipt))
                            except (ValueError, KeyError):  # another register type's layout
                                pass
                        counts.append(per)
                except Exception as exc:  # report the file, go on
                    counts.append(f"{type(exc).__name__}: {exc}"[:80])
            out["entities"] += 1
            if source == "rpwdl":
                annotate("notice", f"rpwdl counts {entity}", counts)
            if counts[-1] == 0:
                out["newest_empty"] += 1
                if any(isinstance(c, int) and c > 0 for c in counts[:-1]):
                    lost.append([entity, counts[-6:]])
        annotate("notice", f"older copies: {source}", {**out, "had_rows_before": len(lost), "sample": lost[:12]})
    past = []
    from ingestion.common.bronze_files import SOURCE_TABLES
    from ingestion.common.lineage import accumulating
    from ingestion.common.r2 import sources

    for source in sorted(sources()):
        if accumulating(source) or source not in SOURCE_TABLES:
            continue
        rows = []
        for table_id in SOURCE_TABLES[source][1]:
            try:
                rows += catalog().load_table(table_id).scan().to_arrow().to_pylist()
            except Exception:  # no rejections table
                continue
        if not rows:
            continue
        keep = keep_digests(landing_objects(client, bucket, source))
        past += [[source, str(r.get("entity") or r.get("dataset_id")), str(r.get("error"))[:60],
                  str(r.get("recorded_at"))[:10]] for r in rows if r["raw_sha256"] not in keep]
    annotate("notice", "past rejections", past[:20])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
